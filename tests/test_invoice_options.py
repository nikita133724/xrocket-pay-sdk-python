"""Single-invoice payment options / Проверка вариантов оплаты одного счёта.

All transport calls use MockTransport, never live credentials or funds.
"""
from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
import json

import httpx
import pytest

from xrocket_pay import XRocketPay, AsyncXRocketPay
from xrocket_pay.checkout import CheckoutError, prepare_checkout
from xrocket_pay.invoice_options import (
    attach_payment_address, async_attach_payment_address, invoice_payment_link,
)

NOW = datetime(2026, 12, 25, 12, tzinfo=timezone.utc)
ID = "invoice-test-42"
ORDER = "order-571"
TOKEN = "fixture-only-not-real-secret"
CATALOG = [{"code": "USDT", "kind": "crypto", "networks": [{"code": "TRX"}]}]
GET_CATALOG = ("GET", "/api/v1/currencies")
GET_INVOICE = ("GET", "/api/v1/invoice")
CREATE_ADDRESS = ("POST", "/api/v1/invoices/payments/address")


def terms():
    return prepare_checkout(client_invoice_id=ORDER, asset="USDT",
                            amount="0.1", network="TRX", expires_in_ms=3600000)


def invoice(**changes):
    row = {
        "id": ID, "clientInvoiceId": ORDER, "status": "active",
        "priceAmount": "0.1", "priceCurrency": "USDT", "payCurrencies": ["USDT"],
        "createdAt": NOW.isoformat(), "expiresAt": "2026-12-25T13:00:00Z",
        "links": {"telegramBotLink": "https://t.me/xrocket_testnet_bot?start=inv_fixture"},
    }
    row.update(changes)
    return row


def address(**changes):
    row = {
        "address": "TMockAddressOnly", "payCurrency": "USDT", "payNetwork": "TRX",
        "expiresAt": "2026-12-25T12:50:00Z", "minAmount": "0.01",
    }
    row.update(changes)
    return row


def handler(calls, *, row=None, addr=None, catalog=None, fail_address=False, lookup_error=False):
    def handle(req):
        entry = (req.method, req.url.path)
        calls.append(entry)
        if entry == GET_CATALOG:
            assert req.url.params["kind"] == "crypto"
            return httpx.Response(200, json=CATALOG if catalog is None else catalog)
        if entry == GET_INVOICE:
            assert req.url.params["invoiceId"] == ID
            if lookup_error:
                return httpx.Response(404, json={"type": "/problems/not_found", "status": 404})
            return httpx.Response(200, json=invoice() if row is None else row)
        if entry == CREATE_ADDRESS:
            assert dict(req.url.params) == {"invoiceId": ID}
            assert json.loads(req.content) == {"payNetwork": "TRX"}
            if fail_address:
                raise httpx.ReadTimeout("private provider details must not leak")
            return httpx.Response(201, json=address() if addr is None else addr)
        pytest.fail(f"Unexpected method/path: {entry}")
    return handle


def test_attach_existing_invoice_once():
    calls = []
    order = terms()
    with XRocketPay(TOKEN, transport=httpx.MockTransport(handler(calls))) as client:
        checkout = attach_payment_address(client, order, ID, now=lambda: NOW)
    assert calls == [GET_CATALOG, GET_INVOICE, CREATE_ADDRESS]
    assert checkout.invoice_id == ID and checkout.terms == order
    assert checkout.environment == "testnet"
    assert checkout.amount == Decimal("0.1") and checkout.min_amount == Decimal("0.01")
    assert checkout.address == "TMockAddressOnly"
    assert checkout.expires_at.isoformat() == "2026-12-25T12:50:00+00:00"


def test_async_attach_existing_invoice_once():
    async def run():
        calls = []
        async with AsyncXRocketPay(TOKEN, transport=httpx.MockTransport(handler(calls))) as client:
            checkout = await async_attach_payment_address(client, terms(), ID, now=lambda: NOW)
        assert calls == [GET_CATALOG, GET_INVOICE, CREATE_ADDRESS]
        assert checkout.invoice_id == ID and checkout.terms == terms()
    asyncio.run(run())


@pytest.mark.parametrize("changes", [
    {"id": "wrong"}, {"clientInvoiceId": "wrong"}, {"priceCurrency": "BTC"},
    {"priceAmount": "0.11"}, {"priceAmount": 0.1}, {"status": "paid"},
    {"status": "partially_paid"}, {"status": "cancelled"}, {"status": "expired"},
    {"status": "future_unknown"}, {"minPayment": "0.01"},
    {"payCurrencies": ["USDT", "BTC"]}, {"payCurrencies": None},
    {"payoutCurrency": "BTC"}, {"expiresAt": "2026-12-25T12:00:00Z"},
    {"expiresAt": "2026-12-25T13:00:00"}, {"expiresAt": None},
])
def test_invoice_mismatch_stops_before_address(changes):
    calls = []
    def run():
        with XRocketPay(TOKEN, transport=httpx.MockTransport(handler(calls, row=invoice(**changes)))) as client:
            attach_payment_address(client, terms(), ID, now=lambda: NOW)
    with pytest.raises(CheckoutError) as err:
        run()
    assert calls == [GET_CATALOG, GET_INVOICE]
    assert err.value.invoice_id == ID and err.value.client_invoice_id == ORDER
    # The raw GET response now validates the provider-ID selector first.
    expected_stage = "invoice_lookup" if changes.get("id") == "wrong" else "invoice_validate"
    assert err.value.stage == expected_stage and not err.value.ambiguous


def test_network_not_advertised():
    calls = []
    with XRocketPay(TOKEN, transport=httpx.MockTransport(handler(calls, catalog=[]))) as client:
        with pytest.raises(CheckoutError) as err:
            attach_payment_address(client, terms(), ID, now=lambda: NOW)
    assert calls == [GET_CATALOG]
    assert err.value.invoice_id == ID and err.value.stage == "network_validate"


def test_bad_input_makes_no_requests():
    calls = []
    with XRocketPay(TOKEN, transport=httpx.MockTransport(handler(calls))) as client:
        with pytest.raises(ValueError):
            attach_payment_address(client, terms(), "../bad")
        with pytest.raises(ValueError):
            attach_payment_address(client, replace(terms(), expected_net=Decimal("100")), ID)
    assert not calls


def test_missing_existing_invoice_never_creates_a_new_one():
    calls = []
    with XRocketPay(TOKEN, transport=httpx.MockTransport(handler(calls, lookup_error=True))) as client:
        with pytest.raises(CheckoutError) as err:
            attach_payment_address(client, terms(), ID, now=lambda: NOW)
    assert calls == [GET_CATALOG, GET_INVOICE]
    assert err.value.invoice_id == ID
    assert err.value.stage == "invoice_lookup" and not err.value.ambiguous


def test_expiration_between_validation_and_write_stops():
    calls = []
    clock = iter((NOW, datetime(2026, 12, 25, 13, tzinfo=timezone.utc)))
    with XRocketPay(TOKEN, transport=httpx.MockTransport(handler(calls))) as client:
        with pytest.raises(CheckoutError) as err:
            attach_payment_address(client, terms(), ID, now=lambda: next(clock))
    assert calls == [GET_CATALOG, GET_INVOICE]
    assert err.value.reason == "invoice_expired" and not err.value.ambiguous


@pytest.mark.parametrize("changes", [
    {"payNetwork": "TON"}, {"payCurrency": "SOL"}, {"minAmount": "0.2"}, {"minAmount": "NaN"},
    {"address": "https://example.invalid"}, {"expiresAt": "2026-12-25T11:00:00Z"},
])
def test_address_validation_does_not_repeat_or_reprice(changes):
    calls = []
    with XRocketPay(TOKEN, transport=httpx.MockTransport(handler(calls, addr=address(**changes)))) as client:
        with pytest.raises(CheckoutError) as err:
            attach_payment_address(client, terms(), ID, now=lambda: NOW)
    assert calls == [GET_CATALOG, GET_INVOICE, CREATE_ADDRESS]
    # Exact network mismatch and invalid amount syntax are already rejected by
    # the transport's successful-address receipt contract.
    expected_stage = "address_create" if (changes.get("payNetwork") == "TON" or
                                           changes.get("minAmount") == "NaN") else "address_validate"
    assert err.value.invoice_id == ID and err.value.stage == expected_stage
    assert err.value.ambiguous
    if changes.get("minAmount") == "0.2":
        assert err.value.minimum == Decimal("0.2")


def test_uncertain_address_outcome_never_replayed():
    calls = []
    with XRocketPay(TOKEN, transport=httpx.MockTransport(handler(calls, fail_address=True))) as client:
        with pytest.raises(CheckoutError) as err:
            attach_payment_address(client, terms(), ID, now=lambda: NOW)
    assert calls == [GET_CATALOG, GET_INVOICE, CREATE_ADDRESS]
    assert err.value.invoice_id == ID and err.value.ambiguous and err.value.stage == "address_create"
    assert "private provider" not in str(err.value)


def test_async_address_failure_never_replayed():
    async def run():
        calls = []
        async with AsyncXRocketPay(TOKEN, transport=httpx.MockTransport(handler(calls, fail_address=True))) as client:
            with pytest.raises(CheckoutError) as err:
                await async_attach_payment_address(client, terms(), ID, now=lambda: NOW)
        assert calls == [GET_CATALOG, GET_INVOICE, CREATE_ADDRESS]
        assert err.value.invoice_id == ID and err.value.ambiguous and err.value.stage == "address_create"
    asyncio.run(run())


def test_cancellation_keeps_async_cancellation_without_replay():
    async def run():
        calls = []
        entered = asyncio.Event()
        async def hold(req):
            if (req.method, req.url.path) == CREATE_ADDRESS:
                calls.append(CREATE_ADDRESS)
                entered.set()
                await asyncio.Future()
            return handler(calls)(req)
        async with AsyncXRocketPay(TOKEN, transport=httpx.MockTransport(hold)) as client:
            task = asyncio.create_task(async_attach_payment_address(client, terms(), ID, now=lambda: NOW))
            await asyncio.wait_for(entered.wait(), 2)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        assert calls == [GET_CATALOG, GET_INVOICE, CREATE_ADDRESS]
    asyncio.run(run())


def test_payment_url_accepts_only_official_environment_specific_link():
    assert invoice_payment_link(invoice(), now=lambda: NOW) == invoice()["links"]["telegramBotLink"]
    prod = "https://t.me/xRocket?start=inv_fixture"
    assert invoice_payment_link(invoice(links={"telegramBotLink": prod}), environment="production",
                                now=lambda: NOW) == prod
    assert invoice_payment_link(invoice(links={"telegramBotLink": prod}), now=lambda: NOW) is None


@pytest.mark.parametrize("link", [
    "https://t.me/xrocket?start=fixture", "https://example.invalid/?start=fixture",
    "https://t.me@evil.invalid/xrocket_testnet_bot?start=fixture",
    "https://t.me:443/xrocket_testnet_bot?start=fixture",
    "https://t.me/xrocket_testnet_bot?start=fixture&start=other",
    "https://t.me/xrocket_testnet_bot?start=fixture#fragment",
    "https://t.me/xrocket_testnet_bot?start=fi%78ture",
    "https://t.me/xrocket_testnet_bot?start=fixture\n",
    "http://t.me/xrocket_testnet_bot?start=fixture",
    None, 123, "javascript:alert(1)",
])
def test_payment_url_never_rewrites_or_accepts_untrusted_link(link):
    assert invoice_payment_link(invoice(links={"telegramBotLink": link}),
                                now=lambda: NOW) is None


@pytest.mark.parametrize("changes", [
    {"status": "paid"}, {"status": "expired"}, {"status": "future"},
    {"expiresAt": "2026-12-25T11:00:00Z"}, {"expiresAt": "invalid"},
    {"links": {"webLink": "https://example.invalid"}}, {"links": "invalid"},
])
def test_payment_url_must_be_useful_and_active(changes):
    assert invoice_payment_link(invoice(**changes), now=lambda: NOW) is None


def test_payment_url_unknown_environment_rejected():
    with pytest.raises(ValueError):
        invoice_payment_link(invoice(), environment="wrong", now=lambda: NOW)

@pytest.mark.parametrize("is_async", [False, True])
def test_attaching_preserves_safe_metadata_without_raw_exception_context(is_async):
    calls = []
    def inspect_error(req):
        entry = (req.method, req.url.path)
        if entry == CREATE_ADDRESS:
            calls.append(entry)
            return httpx.Response(503, headers={"Retry-After": "9"}, json={
                "type": "/api/problems/internal_error", "detail": "private fixture detail",
                "info": {"note": "private fixture detail"},
            })
        return handler(calls)(req)
    if is_async:
        async def run():
            async with AsyncXRocketPay(TOKEN, transport=httpx.MockTransport(inspect_error)) as cli:
                return await async_attach_payment_address(cli, terms(), ID, now=lambda: NOW)
        with pytest.raises(CheckoutError) as err:
            asyncio.run(run())
    else:
        with XRocketPay(TOKEN, transport=httpx.MockTransport(inspect_error)) as cli:
            with pytest.raises(CheckoutError) as err:
                attach_payment_address(cli, terms(), ID, now=lambda: NOW)
    assert calls == [GET_CATALOG, GET_INVOICE, CREATE_ADDRESS]
    exc = err.value
    assert exc.invoice_id == ID and exc.stage == "address_create" and exc.ambiguous
    assert exc.status_code == 503 and exc.retry_after == 9
    assert exc.problem_type == "/api/problems/internal_error"
    assert exc.__context__ is None and exc.__cause__ is None
    assert "private fixture detail" not in repr(exc.__dict__)

@pytest.mark.parametrize("is_async", [False, True])
def test_existing_invoice_attach_caps_deadline_from_original_creation_not_lookup(is_async):
    calls = []
    row = invoice(createdAt="2026-12-25T11:30:00Z", expiresAt="2026-12-25T16:00:00Z")
    # Both optional fields can be absent, even from a genuinely fixed invoice.
    del row["payCurrencies"]
    addr = address(expiresAt="2026-12-25T17:00:00Z")
    if is_async:
        async def run():
            async with AsyncXRocketPay(TOKEN, transport=httpx.MockTransport(handler(calls, row=row, addr=addr))) as cli:
                return await async_attach_payment_address(cli, terms(), ID, now=lambda: NOW)
        ch = asyncio.run(run())
    else:
        with XRocketPay(TOKEN, transport=httpx.MockTransport(handler(calls, row=row, addr=addr))) as cli:
            ch = attach_payment_address(cli, terms(), ID, now=lambda: NOW)
    assert calls == [GET_CATALOG, GET_INVOICE, CREATE_ADDRESS]
    assert ch.invoice_expires_at.isoformat() == "2026-12-25T12:30:00+00:00"
    assert ch.expires_at == ch.invoice_expires_at


@pytest.mark.parametrize("case", ["missing-created", "expired-original", "echo-mismatch", "malformed-created"])
def test_existing_invoice_does_not_restart_expiry_or_accept_wrong_lifetime(case):
    calls = []
    row = invoice(expiresAt="2026-12-26T14:00:00Z")
    if case == "missing-created":
        del row["createdAt"]
    elif case == "expired-original":
        row["createdAt"] = "2026-12-25T10:00:00Z"
    elif case == "echo-mismatch":
        row["expiresIn"] = 3600001
    else:
        row["createdAt"] = None
    with XRocketPay(TOKEN, transport=httpx.MockTransport(handler(calls, row=row))) as cli:
        with pytest.raises(CheckoutError) as err:
            attach_payment_address(cli, terms(), ID, now=lambda: NOW)
    assert err.value.stage == "invoice_validate" and not err.value.ambiguous
    assert calls == [GET_CATALOG, GET_INVOICE]


def test_async_attach_cancellation_note_has_stage_not_ids():
    async def run():
        calls = []
        entered = asyncio.Event()
        async def hold(req):
            if (req.method, req.url.path) == CREATE_ADDRESS:
                calls.append(CREATE_ADDRESS)
                entered.set()
                await asyncio.Future()
            return handler(calls)(req)
        async with AsyncXRocketPay(TOKEN, transport=httpx.MockTransport(hold)) as cli:
            task = asyncio.create_task(async_attach_payment_address(cli, terms(), ID, now=lambda: NOW))
            await asyncio.wait_for(entered.wait(), 2)
            task.cancel()
            with pytest.raises(asyncio.CancelledError) as err:
                await task
            note = " ".join(err.value.__notes__)
            assert "address_create" in note and "durable checkpoint" in note
            assert ORDER not in note and ID not in note
        assert calls == [GET_CATALOG, GET_INVOICE, CREATE_ADDRESS]
    asyncio.run(run())