"""Temporary local testnet webhook receiver / Временный приёмник webhook тестнета.

Run explicitly in testnet mode / Запуск только в явном режиме testnet.
This tool makes no outgoing requests and moves no funds.
Утилита не выполняет исходящих запросов и не перемещает средства.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping
from contextlib import closing
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
import sqlite3
import stat
from typing import Any

from xrocket_pay.webhooks import (
    WebhookVerificationError,
    verify_webhook,
    webhook_delivery_id,
)


MAX_BODY_BYTES = 1_048_576
DEFAULT_PORT = 18987
PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = PROJECT_ROOT / "runtime" / "webhook_receiver" / "events.sqlite3"
TOKEN_NAME = "XROCKET_TESTNET_WEBHOOK_TOKEN"
_SIGNATURES = ("Signature", "Signature-Version", "Signature-Timestamp")
_LENGTH_PATTERN = re.compile(r"[0-9]{1,10}", re.ASCII)
_SAFE_ID = re.compile(r"[0-9A-Za-z._:-]{1,200}", re.ASCII)
_SAFE_TYPE = re.compile(r"[a-z][a-z0-9_]{0,63}", re.ASCII)
_FIXTURE_ID = re.compile(
    r"sdk-test-(?:[0-9a-fA-F]{32}|[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})",
    re.ASCII,
)
_EVENT_STATES = frozenset({
    "active", "completed", "error", "cancelled", "pending", "finished",
    "failed", "paid", "partially_paid", "expired", "rejected", "confirmed",
    "unconfirmed", "created", "COMPLETED", "FAIL", "CREATED",
})
_CALLBACK_TYPES = frozenset({
    "cheque", "personal_cheque", "multi_cheque", "payout", "withdrawal",
})


def _validate_secret(value: str) -> str:
    """Validate without exposing token / Проверить, не раскрывая токен."""
    if not value or len(value) > 4000 or any(char.isspace() or not char.isprintable() for char in value):
        raise ValueError("Invalid testnet webhook token setting")
    return value


def load_testnet_secret(env_path: Path) -> str:
    """Read only the testnet webhook token / Прочитать только токен webhook тестнета.

    Environment variable wins. The local file is parsed as literal key/value
    text, never executed, expanded or imported into the process environment.
    Переменная окружения имеет приоритет; файл читается как буквальный текст,
    без исполнения, подстановки переменных и импорта других значений.
    """
    from_env = os.environ.get(TOKEN_NAME)
    if from_env is not None:
        return _validate_secret(from_env)
    selected: str | None = None
    with env_path.open(encoding="utf-8") as file:
        for line in file:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            key, separator, value = stripped.partition("=")
            if not separator or key.strip() != TOKEN_NAME:
                continue
            if selected is not None:
                raise ValueError("Duplicate testnet webhook token setting")
            value = value.strip()
            if value.startswith(("'", '"')):
                if len(value) < 2 or value[-1] != value[0]:
                    raise ValueError("Malformed quoted testnet webhook token")
                value = value[1:-1]
            selected = _validate_secret(value)
    if selected is None:
        raise ValueError("Missing testnet webhook token setting")
    return selected


def _safe_id(delivery_id: str) -> str:
    """Keep normal opaque IDs; hash unusual ones / Хешировать необычные ID."""
    # Do not let a raw ID collide with the reserved hash namespace.
    # Не допускаем совпадение исходного ID с префиксом хеша.
    if _SAFE_ID.fullmatch(delivery_id) and not delivery_id.startswith("sha256:"):
        return delivery_id
    return "sha256:" + hashlib.sha256(delivery_id.encode("utf-8", "surrogatepass")).hexdigest()


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _safe_fields(event: Mapping[str, Any]) -> tuple[str, str, str | None, str | None]:
    """Select the minimal safe record / Выбрать минимальные безопасные поля."""
    delivery_id = _safe_id(webhook_delivery_id(event))
    event_type = event["type"]
    if not isinstance(event_type, str) or not _SAFE_TYPE.fullmatch(event_type):
        event_type = "unknown"
    data = _mapping(event.get("data"))
    state: Any = None
    callback: Mapping[str, Any] = {}
    if event_type == "invoice":
        invoice = _mapping(data.get("invoice"))
        payment = _mapping(data.get("payment"))
        if data.get("event") == "payment_status_changed":
            state = payment.get("status")
        else:
            state = invoice.get("status")
        callback = _mapping(invoice.get("callback"))
    elif event_type in _CALLBACK_TYPES:
        state = data.get("status", data.get("state"))
        callback = _mapping(data.get("callback"))
    elif event_type == "swap":
        state = data.get("status", data.get("state"))
    if not isinstance(state, str) or state not in _EVENT_STATES:
        state = None
    payload = _mapping(callback.get("payload"))
    fixture_id = payload.get("fixture_id")
    if not isinstance(fixture_id, str) or not _FIXTURE_ID.fullmatch(fixture_id):
        fixture_id = None
    return delivery_id, event_type, state, fixture_id


def _initialize_db(path: Path) -> None:
    """Create a private database / Создать закрытую БД."""
    if path.parent.is_symlink() or path.is_symlink():
        raise ValueError("Runtime path must not be a symlink")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    descriptor = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise ValueError("Runtime database is not a regular file")
        os.fchmod(descriptor, 0o600)
    finally:
        os.close(descriptor)
    with closing(sqlite3.connect(path, timeout=5)) as connection, connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS events (
                delivery_id TEXT PRIMARY KEY NOT NULL,
                event_type TEXT NOT NULL,
                event_state TEXT,
                fixture_id TEXT
            )
            """
        )


def _store_event(path: Path, fields: tuple[str, str, str | None, str | None]) -> None:
    """Commit a delivery at most once / Атомарно сохранить доставку один раз."""
    # The unique constraint rather than process memory handles concurrency.
    # Дедупликация при конкурентных запросах обеспечивается ключом БД.
    with closing(sqlite3.connect(path, timeout=5)) as connection, connection:
        connection.execute(
            """
            INSERT INTO events (delivery_id, event_type, event_state, fixture_id)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(delivery_id) DO NOTHING
            """,
            fields,
        )
    # Commit succeeded before returning / Возвращаемся после успешного commit.


class _ReceiverHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request: Any, client_address: Any) -> None:
        # Never log untrusted request contents or traceback with context.
        # Не журналируем содержимое запроса или исключение с контекстом.
        return


def create_server(secret: str, db_path: Path, *, port: int = DEFAULT_PORT) -> ThreadingHTTPServer:
    """Construct a server bound only to IPv4 loopback / Создать сервер только на 127.0.0.1.

    Construction binds a socket but does not serve requests until the caller
    explicitly starts serve_forever. Importing this module has no side effects.
    Создание связывает сокет, но обработка начинается лишь при явном запуске
    serve_forever. Импорт модуля не запускает ничего.
    """
    secret = _validate_secret(secret)
    db_path = Path(db_path)
    _initialize_db(db_path)

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"
        server_version = "TestnetWebhookReceiver"
        sys_version = ""

        def setup(self) -> None:
            super().setup()
            self.connection.settimeout(8)

        def log_message(self, format: str, *args: Any) -> None:
            # Paths and headers can carry untrusted data; no access log.
            # Не записываем URL или заголовки запросов.
            return

        def _reply(self, status: int, body: bytes = b"") -> None:
            self.close_connection = True
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            if body and self.command != "HEAD":
                self.wfile.write(body)

        def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
            # Ignore BaseHTTPRequestHandler's message/explain, which can include
            # request data. Не включаем данные запроса в ответ об ошибке.
            self._reply(code)

        def do_GET(self) -> None:
            if self.path == "/health":
                self._reply(200, b'{"status":"ok"}')
            else:
                self._reply(404)

        def _method_not_allowed(self) -> None:
            self._reply(405)

        do_HEAD = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_TRACE = do_CONNECT = _method_not_allowed

        def do_POST(self) -> None:
            if self.path not in ("/", "/xrocket-testnet"):
                self._reply(404)
                return
            # Do not accept conflicting framing / Отклонить неоднозначную длину.
            if self.headers.get_all("Transfer-Encoding"):
                self._reply(400)
                return
            content_types = self.headers.get_all("Content-Type", [])
            if len(content_types) != 1 or self.headers.get_content_type() != "application/json":
                self._reply(415)
                return
            lengths = self.headers.get_all("Content-Length", [])
            if len(lengths) != 1:
                self._reply(400 if lengths else 411)
                return
            if _LENGTH_PATTERN.fullmatch(lengths[0]) is None:
                self._reply(400)
                return
            length = int(lengths[0])
            if not 0 < length <= MAX_BODY_BYTES:
                self._reply(413 if length > MAX_BODY_BYTES else 400)
                return
            # HTTPMessage handles case-insensitive header lookup, but duplicate
            # values must not be collapsed into a dict / Не схлопывать дубликаты.
            signatures: dict[str, str] = {}
            for name in _SIGNATURES:
                values = self.headers.get_all(name, [])
                if len(values) != 1:
                    self._reply(401)
                    return
                signatures[name] = values[0]
            try:
                raw_body = self.rfile.read(length)
            except OSError:
                self._reply(400)
                return
            if len(raw_body) != length:
                self._reply(400)
                return
            try:
                event = verify_webhook(raw_body, signatures, secret)
                fields = _safe_fields(event)
            except WebhookVerificationError:
                self._reply(401)
                return
            try:
                _store_event(db_path, fields)
            except sqlite3.Error:
                # A non-2xx triggers a retry; don't acknowledge a failed commit.
                # Не подтверждаем доставку без успешного сохранения.
                self._reply(503)
                return
            self._reply(200, b'{"received":true}')

    return _ReceiverHTTPServer(("127.0.0.1", port), Handler)


def main(argv: list[str] | None = None) -> int:
    """Explicit testnet entry point / Явная точка входа для тестнета."""
    parser = argparse.ArgumentParser(description="Local webhook receiver (TESTNET only)")
    parser.add_argument("--testnet", action="store_true", help="Required explicit testnet opt-in")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--env-file", type=Path, default=PROJECT_ROOT / ".env")
    options = parser.parse_args(argv)
    if not options.testnet:
        parser.error("--testnet is required; this receiver is not for production")
    if not 1 <= options.port <= 65535:
        parser.error("port must be in the range 1..65535")
    try:
        secret = load_testnet_secret(options.env_file)
        server = create_server(secret, DEFAULT_DB_PATH, port=options.port)
    except (OSError, ValueError, sqlite3.Error):
        # Do not print exception details: paths or token content may be sensitive.
        # Не выводим подробности исключений, чтобы не раскрыть секреты.
        parser.error("could not initialize testnet receiver; check testnet settings and port")
    print(f"Testnet webhook receiver listening on 127.0.0.1:{options.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
