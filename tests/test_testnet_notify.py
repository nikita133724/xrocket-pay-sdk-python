from tools.testnet_notify import build_message, send_testnet_link
import httpx
import pytest


def test_only_testnet_bot_links():
    valid = "https://t.me/xrocket_testnet_bot?start=some_test_id"
    assert valid not in build_message("invoice", valid)
    for link in ("https://t.me/xrocket?start=x", "https://evil.example/xrocket_testnet_bot?start=x",
                 "https://t.me/xrocket_testnet_bot?start=x&bad=1", "http://t.me/xrocket_testnet_bot?start=x"):
        with pytest.raises(ValueError):
            build_message("invoice", link)


def test_one_private_telegram_message():
    called = []
    def handler(req):
        called.append(req)
        assert req.url.host == "api.telegram.org"
        assert req.url.path == "/bot123456:synthetic_token/sendMessage"
        import json
        b = json.loads(req.content)
        assert b["chat_id"] == 123456789
        assert "testnet" in b["text"].lower()
        assert b["link_preview_options"]["is_disabled"] is True
        assert "https://t.me/" not in b["text"]
        assert b["reply_markup"]["inline_keyboard"][0][0]["url"] == "https://t.me/xrocket_testnet_bot?start=test"
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert send_testnet_link(client, "123456:synthetic_token", 123456789,
                                 "invoice", "https://t.me/xrocket_testnet_bot?start=test") is True
    assert len(called) == 1


def test_multi_and_withdrawal_testnet_miniapp_link():
    link = "https://t.me/xrocket_testnet_bot/app?startapp=mc_test_123"
    assert link not in build_message("multi-cheque", link)
    assert link not in build_message("withdrawal-link", link)
    for bad in ("https://t.me/xrocket/app?startapp=mc_test", 
                "https://t.me/xrocket_testnet_bot/app/extra?startapp=mc_test",
                "https://t.me/xrocket_testnet_bot/app?startapp=x&extra=y",
                "https://t.me/xrocket_testnet_bot/app?startapp=mc_test#x"):
        with pytest.raises(ValueError):
            build_message("multi-cheque", bad)
