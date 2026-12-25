"""Offline receiver tests / Офлайн-тесты временного приёмника тестнета."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr
import hashlib
import hmac
from http.client import HTTPConnection
from io import StringIO
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from tools.testnet_webhook_receiver import (
    MAX_BODY_BYTES,
    create_server,
    load_testnet_secret,
    main,
)


DUMMY_SECRET = "local-webhook-test-only"


def signed(body, *, secret=DUMMY_SECRET):
    timestamp = str(time.time_ns() // 1_000_000)
    signature = hmac.new(
        secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256
    ).hexdigest()
    return {
        "Content-Type": "application/json",
        "Signature": signature,
        "Signature-Version": "v1",
        "Signature-Timestamp": timestamp,
    }


def body_for(delivery_id="event-1", event_type="invoice"):
    return json.dumps(
        {
            "id": delivery_id,
            "type": event_type,
            "timestamp": "2026-12-25T10:00:00Z",
            "data": {
                "event": "invoice_status_changed",
                "invoice": {
                    "status": "paid",
                    "callback": {
                        "payload": {
                            "fixture_id": "sdk-test-8e02cd7b-d2fe-4772-a254-367407a0843a",
                            "unrelated": "private text must never be stored",
                        }
                    },
                    "customer": {"telegramId": "123456789", "username": "PRIVATE"},
                },
                "token": "hidden-test-secret",
            },
        },
        ensure_ascii=False,
    ).encode()


class ReceiverTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db_path = Path(self.temp.name) / "private-runtime" / "events.sqlite3"
        self.server = create_server(DUMMY_SECRET, self.db_path, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop_server)

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)

    def request(self, method, path, body=None, headers=None):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        try:
            connection.request(method, path, body=body, headers=headers or {})
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def rows(self):
        with sqlite3.connect(self.db_path) as db:
            return db.execute(
                "SELECT delivery_id, event_type, event_state, fixture_id FROM events ORDER BY delivery_id"
            ).fetchall()

    def test_loopback_and_health_only(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertEqual(self.request("GET", "/health")[0], 200)
        for path in ("/", "/xrocket-testnet", "/health?query=1"):
            with self.subTest(path=path):
                self.assertEqual(self.request("GET", path)[0], 404)

    def test_signed_root_and_explicit_callback_path(self):
        for path, delivery_id in (("/", "evt-1"), ("/xrocket-testnet", "evt-2")):
            body = body_for(delivery_id)
            self.assertEqual(self.request("POST", path, body, signed(body))[0], 200)
        self.assertEqual(
            self.rows(),
            [
                ("evt-1", "invoice", "paid", "sdk-test-8e02cd7b-d2fe-4772-a254-367407a0843a"),
                ("evt-2", "invoice", "paid", "sdk-test-8e02cd7b-d2fe-4772-a254-367407a0843a"),
            ],
        )

    def test_wrong_signature_or_unsigned_body_never_stored(self):
        body = body_for()
        self.assertEqual(self.request("POST", "/", body, signed(body, secret="wrong"))[0], 401)
        self.assertEqual(self.request("POST", "/", body, {"Content-Type": "application/json"})[0], 401)
        self.assertEqual(self.rows(), [])

    def test_malformed_authenticated_payload_never_stored(self):
        body = b"{broken json"
        self.assertEqual(self.request("POST", "/", body, signed(body))[0], 401)
        self.assertEqual(self.rows(), [])

    def test_duplicate_signature_headers_rejected(self):
        body = body_for()
        headers = signed(body)
        headers["signature"] = headers["Signature"]
        self.assertEqual(self.request("POST", "/", body, headers)[0], 401)
        self.assertEqual(self.rows(), [])

    def test_unknown_post_route_and_unsupported_methods(self):
        body = body_for()
        self.assertEqual(self.request("POST", "/other", body, signed(body))[0], 404)
        for method in ("PUT", "DELETE", "OPTIONS", "HEAD", "PATCH"):
            with self.subTest(method=method):
                self.assertEqual(self.request(method, "/health")[0], 405)
        self.assertEqual(self.rows(), [])

    def test_wrong_content_type_rejected(self):
        body = body_for()
        headers = signed(body)
        headers["Content-Type"] = "text/plain"
        self.assertEqual(self.request("POST", "/", body, headers)[0], 415)
        self.assertEqual(self.rows(), [])

    def test_body_limit_and_invalid_lengths(self):
        oversized = b"x" * (MAX_BODY_BYTES + 1)
        self.assertEqual(
            self.request("POST", "/", b"", {"Content-Type": "application/json", "Content-Length": str(len(oversized))})[0],
            413,
        )
        for length in ("-10", "10.0", "99999999999999999999999999"):
            with self.subTest(length=length):
                self.assertEqual(
                    self.request("POST", "/", b"", {"Content-Type": "application/json", "Content-Length": length})[0],
                    400,
                )
        self.assertEqual(self.rows(), [])

    def test_transfer_encoding_rejected(self):
        self.assertEqual(
            self.request("POST", "/", b"", {"Content-Type": "application/json", "Transfer-Encoding": "chunked"})[0],
            400,
        )
        self.assertEqual(self.rows(), [])

    def test_concurrent_retries_are_atomically_deduplicated(self):
        body = body_for("retry-id")
        headers = signed(body)
        with ThreadPoolExecutor(max_workers=8) as pool:
            statuses = list(pool.map(lambda _: self.request("POST", "/", body, headers)[0], range(12)))
        self.assertEqual(statuses, [200] * 12)
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.rows()[0][0], "retry-id")

    def test_dedup_survives_receiver_restart(self):
        body = body_for("persistent-id")
        self.assertEqual(self.request("POST", "/", body, signed(body))[0], 200)
        self.stop_server()
        self.server = create_server(DUMMY_SECRET, self.db_path, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.assertEqual(self.request("POST", "/", body, signed(body))[0], 200)
        self.assertEqual(len(self.rows()), 1)

    def test_unknown_event_acknowledged_and_minimal(self):
        body = body_for("unknown-id", "future_event")
        self.assertEqual(self.request("POST", "/", body, signed(body))[0], 200)
        self.assertEqual(self.rows(), [("unknown-id", "future_event", None, None)])

    def test_unrelated_personal_data_not_stored(self):
        body = body_for("privacy-id")
        self.assertEqual(self.request("POST", "/", body, signed(body))[0], 200)
        with sqlite3.connect(self.db_path) as db:
            schema = {
                row[1] for row in db.execute("PRAGMA table_info(events)").fetchall()
            }
        self.assertEqual(schema, {"delivery_id", "event_type", "event_state", "fixture_id"})
        raw_db = self.db_path.read_bytes()
        for value in (b"PRIVATE", b"hidden-test-secret", b"123456789", b"private text", DUMMY_SECRET.encode()):
            self.assertNotIn(value, raw_db)
        self.assertEqual(os.stat(self.db_path).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(self.db_path.parent).st_mode & 0o777, 0o700)

    def test_invalid_fixture_reference_not_stored(self):
        event = json.loads(body_for())
        event["data"]["invoice"]["callback"]["payload"]["fixture_id"] = "telegram_user_123456789"
        body = json.dumps(event).encode()
        self.assertEqual(self.request("POST", "/", body, signed(body))[0], 200)
        self.assertEqual(self.rows()[0][-1], None)


class StartupTests(unittest.TestCase):
    def test_testnet_flag_required_before_startup(self):
        with patch("tools.testnet_webhook_receiver.load_testnet_secret") as load:
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                main([])
        load.assert_not_called()

    def test_env_file_reads_only_exact_variable_without_evaluation(self):
        with tempfile.TemporaryDirectory() as directory:
            fake = Path(directory) / "dummy.env"
            fake.write_text(
                "OTHER_TOKEN=unrelated\n"
                "XROCKET_WEBHOOK_TOKEN=wrong\n"
                "XROCKET_TESTNET_WEBHOOK_TOKEN='local-test-$literal'\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, {}, clear=True):
                self.assertEqual(load_testnet_secret(fake), "local-test-$literal")

    def test_duplicate_and_empty_tokens_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            fake = Path(directory) / "dummy.env"
            for value in (
                "XROCKET_TESTNET_WEBHOOK_TOKEN=a\nXROCKET_TESTNET_WEBHOOK_TOKEN=b\n",
                "XROCKET_TESTNET_WEBHOOK_TOKEN=''\n",
            ):
                fake.write_text(value, encoding="utf-8")
                with patch.dict(os.environ, {}, clear=True):
                    with self.assertRaises(ValueError):
                        load_testnet_secret(fake)

    def test_explicit_environment_token_precedence(self):
        with patch.dict(os.environ, {"XROCKET_TESTNET_WEBHOOK_TOKEN": DUMMY_SECRET}, clear=True):
            self.assertEqual(load_testnet_secret(Path("/no/such/path")), DUMMY_SECRET)
