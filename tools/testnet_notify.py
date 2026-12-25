"""Only a private testnet fixture notification / Только сообщение владельцу тестнета."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import shlex
from urllib.parse import parse_qs, urlsplit

import httpx

ROOT = Path(__file__).resolve().parents[1]


ACTIONS = {
    "invoice": ("💳 Тестовый счёт", "Оплатить счёт"),
    "personal-cheque": ("🎁 Тестовый персональный чек", "Получить чек"),
    "multi-cheque": ("🎁 Тестовый мультичек", "Получить чек"),
    "cheque": ("🎁 Тестовый обычный чек", "Получить чек"),
    "withdrawal-link": ("🧪 Тестовая ссылка вывода", "Проверить условия"),
}


def validate_link(link: str) -> str:
    """Accept an official testnet link only / Только ссылка официального тестнета."""
    url = urlsplit(link)
    q = parse_qs(url.query, keep_blank_values=True)
    if url.scheme != "https" or url.netloc.lower() != "t.me" or url.fragment:
        raise ValueError("Not an official testnet link")
    if url.path.lower() == "/xrocket_testnet_bot":
        key = "start"
    elif re.fullmatch(r"/xrocket_testnet_bot/[A-Za-z0-9_]{1,64}", url.path, re.I):
        key = "startapp"
    else:
        raise ValueError("Not an official testnet bot/app")
    value = q.get(key, [])
    if set(q) != {key} or len(value) != 1 or not re.fullmatch(r"[A-Za-z0-9_-]{1,150}", value[0]):
        raise ValueError("Invalid testnet start parameter")
    return f"https://t.me{url.path}?{key}={value[0]}"


def build_message(kind: str, link: str) -> str:
    """No naked URLs in the text / Ссылка только в кнопке."""
    if kind not in ACTIONS:
        raise ValueError("Unsupported testnet fixture kind")
    validate_link(link)
    text = ACTIONS[kind][0] + "\n\nxRocket TESTNET · Только тестовые средства."
    if kind == "withdrawal-link":
        text += "\nНе подтверждай, если тестовая комиссия превышает 6,98 TRX или адрес/сумма не совпадают."
    return text


def send_testnet_link(client: httpx.Client, token: str, chat_id: int, kind: str, link: str) -> bool:
    """Send exactly once; never log URL/token / Одна попытка, токен не логируется."""
    if not re.fullmatch(r"[0-9]{5,15}:[A-Za-z0-9_-]{8,100}", token) or type(chat_id) is not int or chat_id <= 0:
        raise ValueError("Invalid bot configuration")
    text = build_message(kind, link)
    try:
        r = client.post("https://api.telegram.org/bot" + token + "/sendMessage",
                        json={"chat_id": chat_id, "text": text,
                              "reply_markup": {"inline_keyboard": [[{"text": ACTIONS[kind][1], "url": validate_link(link)}]]},
                              "link_preview_options": {"is_disabled": True}},
                        follow_redirects=False)
        return r.status_code == 200 and r.json().get("ok") is True
    except (httpx.HTTPError, ValueError, TypeError, AttributeError):
        return False


def settings() -> tuple[str, int]:
    """Only read the two test settings / Читаем только две переменные."""
    names = {"BOT_TOKEN", "XROCKET_TESTNET_TELEGRAM_USER_ID"}
    vals = {}
    file = ROOT / ".env"
    if file.is_symlink():
        raise ValueError("Unsafe environment file")
    if file.is_file():
        for line in file.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", line)
            if not m or m[1] not in names:
                continue
            fields = shlex.split(m[2], comments=True, posix=True)
            if len(fields) != 1:
                raise ValueError("Invalid environment value")
            vals[m[1]] = fields[0]
    for name in names:
        if name in os.environ:
            vals[name] = os.environ[name]
    return vals["BOT_TOKEN"], int(vals["XROCKET_TESTNET_TELEGRAM_USER_ID"])


def main(argv=None):
    ap = argparse.ArgumentParser(description="Send one official testnet fixture link to the configured owner")
    ap.add_argument("--confirm-testnet", action="store_true")
    ap.add_argument("--kind", choices=("invoice", "personal-cheque", "multi-cheque", "cheque", "withdrawal-link"), required=True)
    ap.add_argument("--link", required=True)
    args = ap.parse_args(argv)
    if not args.confirm_testnet:
        print("SKIP: explicit testnet notification required")
        return 2
    try:
        token, recipient = settings()
        with httpx.Client(timeout=10, trust_env=False, follow_redirects=False) as client:
            success = send_testnet_link(client, token, recipient, args.kind, args.link)
    except Exception:
        print("FAIL: invalid notification configuration")
        return 1
    print("PASS: sent private testnet fixture" if success else "FAIL: Telegram did not confirm delivery; no retry")
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
