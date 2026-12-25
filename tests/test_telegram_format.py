"""Synthetic DTOs; no network, bot tokens or real transactions."""
from html import unescape
import re

import pytest

from xrocket_pay.telegram import (
    invoice_message, payment_message, cheque_message, personal_cheque_message, multi_cheque_message,
    payout_message, withdrawal_message, withdrawal_link_message, swap_message,
)


def button(message):
    [[result]] = message["reply_markup"]["inline_keyboard"]
    return result


T = "https://t.me/xrocket_testnet_bot"
P = "https://t.me/xRocket"
B = T + "?start=inv_fixture"
MINI = T + "/app?startapp=mc_fixture"


def invoice(**updates):
    return {"id": "merchant-only-id", "priceAmount": "0.10000000",
            "priceCurrency": "USDT", "status": "active",
            "links": {"telegramBotLink": B}, **updates}


def cheque(**updates):
    return {"asset": "TRX", "amount": "5.000", "state": "active", "deleted": False,
            "links": {"telegramBotLink": T + "?start=t_fixture"}, **updates}


def test_invoice_ready_is_one_copyable_bot_api_payload():
    card = invoice_message(invoice(description='Кофе <&>'), merchant_name='A & B')
    assert set(card) == {"text", "parse_mode", "reply_markup"}
    assert card["parse_mode"] == "HTML"
    assert "Счёт к оплате" in card["text"] and "0,1 USDT" in card["text"]
    assert 'A &amp; B' in card["text"] and 'Кофе &lt;&amp;&gt;' in card["text"]
    assert "Тестовая сеть" in card["text"]
    assert button(card) == {"text": "Оплатить", "url": B}


@pytest.mark.parametrize(("status", "heading"), [
    ("paid", "Invoice paid"), ("partially_paid", "Invoice partially paid"),
    ("cancelled", "Invoice cancelled"), ("expired", "Invoice expired"),
    ("new-enum", "Invoice status unavailable"), (None, "Invoice status unavailable"),
])
def test_invoice_does_not_offer_payment_from_a_non_active_snapshot(status, heading):
    card = invoice_message(invoice(status=status), language="en")
    assert heading in card["text"]
    assert "reply_markup" not in card


def test_open_amount_shows_a_minimum_not_an_exact_charge_or_receipt():
    data = invoice(minPayment="0.00000001", priceCurrency="BTC")
    data.pop("priceAmount")
    assert "Minimum: <b>0.00000001 BTC</b>" in invoice_message(data, language="en")["text"]
    assert "Минимум:" in invoice_message({**data, "status": "paid"})["text"]


def test_decimal_string_is_not_rounded_or_converted_to_float():
    card = payout_message({"status":"finished", "asset":"TRX", "amount":"123456789012345678.00000001"}, language="en")
    assert "123456789012345678.00000001 TRX" in card["text"]


@pytest.mark.parametrize("unsafe", [
    "http://t.me/xrocket_testnet_bot?start=test", "https://t.me.evil.org/xrocket_testnet_bot?start=x",
    "https://t.me@evil.org/xrocket_testnet_bot?start=test", "https://user:pw@t.me/xrocket_testnet_bot?start=x",
    "https://t.me:443/xrocket_testnet_bot?start=x", "https://t.me/not_xrocket?start=x",
    T + "?start=foo&foo=evil", T + "?start=a&start=b", T + "?start=wrong%26stuff",
    T + "?start=foo#fragment", T + "?start=foo\n", T + "/app?startapp=mc_fixture",
    T + "?start=foo\\bar", P + "?start=only_production", None,
])
def test_no_payment_button_for_unverified_destination(unsafe):
    result = invoice_message(invoice(links={"telegramBotLink": unsafe, "webLink": B}))
    assert "reply_markup" not in result and "https://" not in result["text"]


def test_production_and_testnet_never_cross():
    good = P + "?start=inv_fixture"
    prod = invoice_message(invoice(links={"telegramBotLink": good}), environment="production", language="en")
    assert button(prod) == {"text": "Pay invoice", "url": good}
    assert "Testnet" not in prod["text"]
    assert "reply_markup" not in invoice_message(invoice(), environment="production")


@pytest.mark.parametrize("fn", [personal_cheque_message, multi_cheque_message, cheque_message])
def test_deleted_cancels_only_documented_cancellable_states(fn):
    for status in ("active", "completed", "error", "draft", "future"):
        card = fn(cheque(deleted=True, state=status), language="en")
        if status == "active" or (status == "error" and fn != personal_cheque_message):
            assert "cancelled" in card["text"].lower()
        else:
            assert "status unavailable" in card["text"].lower()
            assert "cancelled" not in card["text"].lower()
        assert "reply_markup" not in card
    for status in ("completed", "error", "new"):
        assert "reply_markup" not in fn(cheque(state=status))
    for flag in (None, 1, 0, "true", "false"):
        message = fn(cheque(deleted=flag), language="en")
        assert "status unavailable" in message["text"] and "reply_markup" not in message


def test_personal_and_multi_cheques_link_to_correct_experience():
    personal = personal_cheque_message(cheque(), language="en")
    assert "5 TRX" in personal["text"]
    assert button(personal) == {"text": "Claim cheque", "url": T + "?start=t_fixture"}
    multi = multi_cheque_message(cheque(amountPerUser="0.25", users=20, links={"telegramMiniAppLink": MINI}), language="en")
    assert "0.25 TRX" in multi["text"] and "20" in multi["text"] and "5 TRX" in multi["text"]
    assert button(multi) == {"text": "Claim my share", "url": MINI}
    assert "reply_markup" not in multi_cheque_message(cheque())
    assert "reply_markup" not in personal_cheque_message(cheque(links={"telegramMiniAppLink": MINI}))


@pytest.mark.parametrize(("status", "heading"), [
    ("finished", "Перевод выполнен"), ("pending", "Перевод обрабатывается"),
    ("failed", "Перевод не выполнен"), ("other", "Статус перевода неизвестен")])
def test_payout_is_a_status_not_a_claim(status, heading):
    card = payout_message(cheque(status=status, target="@private", callback={"payload": "secret"}))
    assert set(card) == {"parse_mode", "text"}
    assert heading in card["text"] and "@private" not in card["text"] and "secret" not in card["text"]


@pytest.mark.parametrize(("status", "title"), [
    ("CREATED", "Withdrawal requested"), ("COMPLETED", "Withdrawal completed"),
    ("FAIL", "Withdrawal failed"), ("new", "Withdrawal status unavailable"),
    ("completed", "Withdrawal status unavailable"), (None, "Withdrawal status unavailable")])
def test_withdrawal_status_is_exact_and_safe(status, title):
    card = withdrawal_message({"status": status, "amount":"1", "asset":"TRX",
        "network":"TRX", "address":"some-wallet", "txLink":"https://evil.invalid"}, language="en")
    assert title in card["text"] and "Network: TRX" in card["text"]
    assert "some-wallet" not in card["text"] and "reply_markup" not in card


def test_distinct_withdrawal_link_is_not_a_completed_withdrawal():
    url = P + "/app?startapp=send_fixture"
    card = withdrawal_link_message({"telegramMiniAppLink":url}, language="en", environment="production")
    assert button(card) == {"text": "Review withdrawal", "url": url}
    assert "Review" in card["text"] and "completed" not in card["text"]
    assert "reply_markup" not in withdrawal_link_message({"telegramBotLink": T + "?start=x"})
    assert "reply_markup" not in withdrawal_link_message({"telegramMiniAppLink":url})


@pytest.mark.parametrize(("status", "word"), [
    ("pending","processing"),("completed","completed"),("paused","paused"),
    ("failed","manual review"),("cancelled","cancelled"), ("never_seen","unavailable")])
def test_swap_handles_both_legs_and_never_asks_to_pay(status, word):
    card = swap_message({"status":status, "fromAmount":"0.1", "fromAsset":"USDT", "toAmount":"0.2", "toAsset":"TRX"}, language="en")
    assert word in card["text"] and "0.1 USDT" in card["text"] and "0.2 TRX" in card["text"]
    assert "reply_markup" not in card


def test_bounded_text_safe_html_and_no_callback_pii():
    data = invoice(description='<a href="javascript:">boom</a>\u202e\n' + "💚"*5000,
                   customer={"telegramId":"LEAK", "email":"NOT-SHOWN"}, callback={"payload":"SECRET"})
    card = invoice_message(data, merchant_name="x"*9000)
    text = card["text"]
    assert "<a" not in text and "\u202e" not in text and "LEAK" not in text
    assert "NOT-SHOWN" not in text and "SECRET" not in text and "merchant-only-id" not in text
    assert len(unescape(re.sub(r"<[^>]*>", "", text)).encode("utf-16-le")) // 2 <= 4096


def test_invalid_money_never_becomes_a_different_amount_and_unknown_not_executed():
    for bad in (True, 1.1, "NaN", "1e99999", "123e-3", "<b>999</b>"):
        card = payout_message({"amount":bad, "asset":"USDT", "status": []})
        assert "неизвестен" in card["text"] and str(bad) not in card["text"]
    assert "<script>" not in invoice_message(invoice(priceCurrency="<script>"))["text"]


def test_invalid_environment_or_language_fails_closed():
    with pytest.raises(ValueError):
        invoice_message(invoice(), language="fr")
    with pytest.raises(ValueError):
        invoice_message(invoice(), environment="live")


@pytest.mark.parametrize(("status", "heading"), [
    ("paid", "Payment received"), ("pending", "Payment processing"), ("failed", "Payment failed"),
    ("expired", "Payment expired"), ("cancelled", "Payment cancelled"), ("other", "Payment status unavailable"),
])
def test_payment_is_one_payment_gross_and_net_not_the_invoice_price(status, heading):
    card = payment_message({"status":status, "payAmount":"2.50", "payCurrency":"USDT",
                            "receiveAmount":"2.48", "receiveCurrency":"USDT",
                            "finalizedAt": None if status == "pending" else "2026-01-01T10:00:00Z",
                            "transactions":[{"payer":{"telegramId":"SECRET_ID"}}]}, language="en")
    assert heading in card["text"] and "2.5 USDT" in card["text"]
    assert "SECRET_ID" not in card["text"] and "reply_markup" not in card
    if status == "paid":
        assert "Net received: <b>2.48 USDT</b>" in card["text"]
    else:
        assert "Net received" not in card["text"]


@pytest.mark.parametrize("language", ["en", "ru"])
@pytest.mark.parametrize("status", ["paid", "failed", "expired", "cancelled"])
@pytest.mark.parametrize("finalized", [{}, {"finalizedAt": None}, {"finalizedAt": "bad"},
    {"finalizedAt": "2026-01-01T10:00:00"}, {"finalizedAt": True}, {"finalizedAt": []},
    {"finalizedAt": "x"*65}])
def test_payment_without_reliable_finality_is_neutral(status, finalized, language):
    card = payment_message({"status": status, "payAmount": "1", "payCurrency": "USDT",
                            "receiveAmount": "0.9", "receiveCurrency": "USDT", **finalized},
                           language=language)
    assert ("reconciliation needed" if language == "en" else "требуется сверка") in card["text"]
    assert "Net received" not in card["text"] and "Зачислено" not in card["text"]
    assert "✅" not in card["text"] and "❌" not in card["text"] and "🚫" not in card["text"]
    assert "reply_markup" not in card


@pytest.mark.parametrize("finalized", [{}, {"finalizedAt": "2026-01-01T10:00:00Z"},
                                       {"finalizedAt": "bad"}])
def test_pending_without_explicit_nonterminal_timestamp_needs_reconciliation(finalized):
    card = payment_message({"status": "pending", **finalized}, language="en")
    assert "reconciliation needed" in card["text"] and "Payment processing" not in card["text"]


def test_payment_finality_for_non_dict_mapping():
    from types import MappingProxyType
    data = MappingProxyType({"status":"paid", "finalizedAt":"2026-01-01T10:00:00+00:00",
                             "payAmount":"1", "payCurrency":"USDT", "receiveAmount":"0.9",
                             "receiveCurrency":"USDT"})
    card = payment_message(data, language="en")
    assert "Payment received" in card["text"] and "Net received" in card["text"]


def old_cheque(**overrides):
    """Deprecated Current API DTO: amount is absent, not zero."""
    return {"chequeId": "fixture", "asset":"USDT", "state":"active", "deleted":False,
            "links":{"telegramMiniAppLink":MINI}, "target":"PRIVATE",
            "targetType":"telegram_user_id", **overrides}


def test_deprecated_current_cheque_uses_miniapp_link_without_inventing_amount():
    card = cheque_message(old_cheque(amount="7.5"), merchant_name="Bookshop")
    assert "Чек доступен" in card["text"] and "Сумма: не указана" in card["text"]
    assert "USDT" in card["text"] and "7.5" not in card["text"]
    assert "PRIVATE" not in card["text"] and "<a" not in card["text"]
    assert "https://" not in card["text"] and MINI not in card["text"]
    assert button(card) == {"text": "Получить чек", "url": MINI}


def test_deprecated_current_cheque_can_show_known_amount_from_local_record():
    card = cheque_message(old_cheque(description="<note>"), amount="0.123456789012345678", language="en")
    assert "Recorded amount: <b>0.123456789012345678 USDT</b>" in card["text"]
    assert "&lt;note&gt;" in card["text"] and button(card)["url"] == MINI


@pytest.mark.parametrize("amount",[None, True, 1.2, "NaN", "1e9", "2 BTC", "-1"])
def test_deprecated_current_cheque_unknown_or_invalid_amount_does_not_invent_zero(amount):
    card = cheque_message(old_cheque(), amount=amount, language="en")
    assert "Amount: unavailable" in card["text"]
    assert button(card)["url"] == MINI
    assert "0 USDT" not in card["text"]


@pytest.mark.parametrize(("state","deleted","heading"),[
    ("draft",False,"Cheque draft"),("completed",False,"Cheque fully claimed"),
    ("error",False,"Cheque claims paused"),("active",True,"Cheque cancelled"),
    ("completed",True,"Cheque status unavailable"),("active",None,"Cheque status unavailable"),
    ("future",False,"Cheque status unavailable")])
def test_deprecated_current_cheque_never_claim_action_on_inactive_or_deleted(state, deleted, heading):
    card = cheque_message(old_cheque(state=state, deleted=deleted), language="en")
    assert heading in card["text"] and "reply_markup" not in card


@pytest.mark.parametrize("links", [
    {"telegramMiniAppLink":P + "/app?startapp=mc_fixture"},
    {"telegramMiniAppLink":T + "/app?startapp=mc_fixture&oops=1"},
    {"telegramMiniAppLink":"javascript:alert(1)"},
    {"webLink":MINI}, None])
def test_deprecated_current_cheque_never_inserts_an_unverified_link(links):
    card = cheque_message(old_cheque(links=links))
    assert "reply_markup" not in card and "https://" not in card["text"]


def test_deprecated_current_cheque_prefers_miniapp_and_accepts_explicit_safe_bot_link():
    bot = T + "?start=t_fixture"
    both = {"telegramBotLink":bot, "telegramMiniAppLink":MINI}
    assert button(cheque_message(old_cheque(links=both)))["url"] == MINI
    assert button(cheque_message(old_cheque(links={"telegramBotLink":bot})))["url"] == bot
    assert "reply_markup" not in cheque_message(old_cheque(links={"telegramBotLink":P + "?start=t_fixture"}))
