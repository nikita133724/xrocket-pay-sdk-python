"""Mock-only checkout tests / Только MockTransport."""
import asyncio
from datetime import datetime, timezone
from decimal import Decimal as D
import json

import httpx
import pytest

from xrocket_pay import XRocketPay, AsyncXRocketPay
from xrocket_pay.checkout import (
    CheckoutError, prepare_checkout, create_checkout, async_create_checkout,
    Checkout, verify_checkout_payment, check_checkout, async_check_checkout,
    verify_internal_payment, check_internal_payment, async_check_internal_payment,
)
from xrocket_pay.pricing import calculate_fee_quote

NOW=datetime(2026,12,25,12,0,tzinfo=timezone.utc)
EXP="2026-12-25T13:00:00Z"


def terms(**over):
    options=dict(client_invoice_id="order-571",asset="USDT",amount="0.1",
                 network="TRX",expires_in_ms=3600000)
    options.update(over)
    return prepare_checkout(**options)


def invoice(status="active",**over):
    row=dict(id="invoice-test-42",clientInvoiceId="order-571",status=status,priceAmount="0.1",
             priceCurrency="USDT",payCurrencies=["USDT"],createdAt=NOW.isoformat(),
             expiresAt=EXP,links={"telegramBotLink":"https://example.invalid/private"})
    row.update(over)
    return row


def address(**over):
    row=dict(address="TMockAddressOnly",payCurrency="USDT",payNetwork="TRX",
             expiresAt="2026-12-25T12:50:00Z",minAmount="0.01")
    row.update(over)
    return row


def payment(**over):
    row=dict(id="payment-test-1",status="paid",payAmount="0.1",payCurrency="USDT",
             receiveAmount="0.0985",receiveCurrency="USDT",finalizedAt=NOW.isoformat(),
             transactions=[dict(id="txid-test-1",type="blockchain",status="confirmed",
                                payAmount="0.1",payCurrency="USDT",
                                tx=dict(network="TRX",txHash="hash-test-1",amount="0.1",
                                        currency="USDT",status="confirmed"),payer={"telegramId":"999999"})])
    row.update(over)
    return row


def page(*items, next_=None, total=None):
    pagination = {"next": next_}
    if total is not None:
        pagination["total"] = total
    return {"items": list(items), "pagination": pagination}


def fake(req, **kw):
    if req.url.path=="/api/v1/currencies":
        assert req.method=="GET" and req.url.params["kind"]=="crypto"
        assert "authorization" not in req.headers
        return httpx.Response(200,json=[{"code":"USDT","kind":"crypto","networks":[{"code":"TRX"}]}])
    if req.url.path=="/api/v1/invoices":
        b=json.loads(req.content)
        assert req.method=="POST"
        assert b["priceAmount"]=="0.1" and "minPayment" not in b
        assert b["priceCurrency"]==b["payoutCurrency"]=="USDT"
        assert b["payCurrencies"]==["USDT"] and b["clientInvoiceId"]=="order-571"
        assert b["expiresIn"]==3600000 and b["numPayments"]==1
        return httpx.Response(201,json=kw.get("invoice",invoice()))
    if req.url.path=="/api/v1/invoices/payments/address":
        assert req.method=="POST"
        assert req.url.params["invoiceId"]=="invoice-test-42"
        assert json.loads(req.content)=={"payNetwork":"TRX"}
        return httpx.Response(201,json=kw.get("address",address()))
    if req.url.path=="/api/v1/invoice":
        assert req.method=="GET" and req.url.params["invoiceId"]=="invoice-test-42"
        return httpx.Response(200,json=invoice("paid"))
    if req.url.path=="/api/v1/invoice/payments":
        assert req.method=="GET" and req.url.params["invoiceId"]=="invoice-test-42"
        return httpx.Response(200,json=page(payment()))
    pytest.fail("unexpected path")


def fixture_checkout(**over):
    with XRocketPay("synthetic-example",transport=httpx.MockTransport(fake)) as client:
        return create_checkout(client,terms(**over),now=lambda:NOW)


def test_fixed_checkout_invoice_address_and_checkpoint():
    calls=[]
    def handler(req):
        calls.append(req.url.path)
        return fake(req)
    def checkpoint(info):
        assert info.invoice_id=="invoice-test-42" and info.client_invoice_id=="order-571"
        calls.append("checkpoint")
    with XRocketPay("synthetic-example",transport=httpx.MockTransport(handler)) as client:
        ch=create_checkout(client,terms(),on_invoice_created=checkpoint,now=lambda:NOW)
    assert calls==["/api/v1/currencies","/api/v1/invoices","checkpoint","/api/v1/invoices/payments/address"]
    assert ch.amount==D("0.1") and ch.expires_at.isoformat()=="2026-12-25T12:50:00+00:00"
    public=ch.public_details(now=NOW)
    assert public["amount"]=="0.1" and public["address"]=="TMockAddressOnly"
    assert public["network"]=="TRX" and public["status"]=="active"
    assert public["wallet_network_fee"] is None and public["invoice_fee_percent"] is None
    assert "private" not in str(public) and "synthetic" not in str(public)


@pytest.mark.parametrize("changes",[{"amount":True},{"amount":0},{"amount":0.1},
    {"network":"fake"},{"asset":"US DT"},{"expires_in_ms":0},{"expected_net":"1"},
    {"client_invoice_id":""},{"expires_in_ms":True}])
def test_bad_order_parameters(changes):
    with pytest.raises((ValueError,TypeError)):
        terms(**changes)


def test_fee_quote_terms_preserve_exact_disclosed_gross():
    q=calculate_fee_quote("0.1",asset="USDT",fee_percent="1.5",mode="preserve_net",places=6)
    t=terms(amount=q)
    assert t.amount==D("0.101523") and t.expected_net==D("0.1")
    assert t.fee_percent==D("1.5")
    with pytest.raises(ValueError):
        terms(amount=q,asset="BTC")


@pytest.mark.parametrize("row",[invoice(priceAmount="0.2"),invoice(priceCurrency="BTC"),
    invoice(status="paid"),invoice(minPayment="0.01"),invoice(payCurrencies=["USDT","BTC"]),
    invoice(clientInvoiceId="wrong"),invoice(expiresAt="2026-12-25T11:00:00Z")])
def test_invalid_invoice_never_creates_address(row):
    seen=[]
    def handler(req):
        seen.append(req.url.path)
        return fake(req,invoice=row)
    with XRocketPay("synthetic-example",transport=httpx.MockTransport(handler)) as c:
        with pytest.raises(CheckoutError) as err:
            create_checkout(c,terms(),now=lambda:NOW)
    assert seen==["/api/v1/currencies","/api/v1/invoices"]
    assert err.value.invoice_id=="invoice-test-42" and err.value.stage=="invoice_validate"


@pytest.mark.parametrize("row",[address(minAmount="0.11"),address(payNetwork="TON"),
    address(payCurrency="BTC"),address(expiresAt="2026-12-25T11:00:00Z"),
    address(address="https://malicious.test/path"),address(minAmount="NaN")])
def test_address_validation_does_not_reprice_or_retry(row):
    seen=[]
    def handler(req):
        seen.append(req.url.path)
        return fake(req,address=row)
    with XRocketPay("synthetic-example",transport=httpx.MockTransport(handler)) as c:
        with pytest.raises(CheckoutError) as err:
            create_checkout(c,terms(),now=lambda:NOW)
    assert seen==["/api/v1/currencies","/api/v1/invoices","/api/v1/invoices/payments/address"]
    assert err.value.invoice_id=="invoice-test-42" and err.value.stage=="address_validate"


def test_api_address_failure_preserves_created_id_without_retries():
    seen=[]
    def handler(req):
        seen.append(req.url.path)
        if req.url.path.endswith("/address"):
            raise httpx.ReadTimeout("private text")
        return fake(req)
    with XRocketPay("synthetic-example",transport=httpx.MockTransport(handler)) as c:
        with pytest.raises(CheckoutError) as err:
            create_checkout(c,terms(),now=lambda:NOW)
    assert len(seen)==3 and err.value.ambiguous
    assert err.value.stage=="address_create" and err.value.invoice_id=="invoice-test-42"
    assert "private text" not in str(err.value)


def test_checkpoint_failure_never_creates_address():
    seen=[]
    def handler(req):
        seen.append(req.url.path)
        return fake(req)
    def drop(_):
        raise RuntimeError("db unavailable")
    with XRocketPay("synthetic-example",transport=httpx.MockTransport(handler)) as c:
        with pytest.raises(CheckoutError) as err:
            create_checkout(c,terms(),now=lambda:NOW,on_invoice_created=drop)
    assert seen==["/api/v1/currencies","/api/v1/invoices"] and err.value.stage=="checkpoint"
    assert err.value.invoice_id=="invoice-test-42"


def test_verified_payment_satisfies_fixed_amount_and_expected_net():
    c=fixture_checkout(expected_net="0.0985")
    result=verify_checkout_payment(c,invoice("paid"),page(payment()),queried_invoice_id=c.invoice_id)
    assert result.verified and result.gross_paid==D("0.1") and result.net_received==D("0.0985")
    assert "999999" not in str(result)


def test_unverified_payment_conditions():
    c=fixture_checkout(expected_net="0.0985")
    bad_tx=payment()["transactions"][0]
    cases=[
        (invoice("partially_paid"),page(payment())),
        (invoice("paid",id="wrong"),page(payment())),
        (invoice("paid",priceCurrency="BTC"),page(payment())),
        (invoice("paid",priceAmount="0.09"),page(payment())),
        (invoice("paid"),page(payment(status="pending"))),
        (invoice("paid"),page(payment(finalizedAt=None))),
        (invoice("paid"),page(payment(receiveAmount="0.09"))),
        (invoice("paid"),page(payment(payAmount="0.09"))),
        (invoice("paid"),page(payment(payAmount="0.11"))),
        (invoice("paid"),page(payment(),payment())),
        (invoice("paid"),page(payment(),next_="page-2")),
        (invoice("paid"),page(payment(transactions=[dict(bad_tx,type="internal")]))),
        (invoice("paid"),page(payment(transactions=[dict(bad_tx,status="confirming")]))),
        (invoice("paid"),page(payment(transactions=[dict(bad_tx,tx=dict(bad_tx["tx"],network="TON"))]))),
        (invoice("paid"),page(payment(transactions=[dict(bad_tx,tx=dict(bad_tx["tx"],amount="0.09"))]))),
        (invoice("paid"),page(payment(transactions=[bad_tx,bad_tx]))),
    ]
    for inv,p in cases:
        assert not verify_checkout_payment(c,inv,p,queried_invoice_id=c.invoice_id).verified
    assert not verify_checkout_payment(c,invoice("paid"),page(payment()),queried_invoice_id="wrong").verified


def test_status_read_scopes_query_to_checkout_id():
    ch=fixture_checkout()
    with XRocketPay("synthetic-example",transport=httpx.MockTransport(fake)) as cli:
        assert check_checkout(cli,ch).verified


def test_async_checkout_async_checkpoint_and_status():
    async def run():
        seen=[]
        async def handler(req):
            seen.append(req.url.path)
            return fake(req)
        async def checkpoint(info):
            assert info.invoice_id=="invoice-test-42"
            seen.append("persist")
        async with AsyncXRocketPay("synthetic-example",transport=httpx.MockTransport(handler)) as cli:
            ch=await async_create_checkout(cli,terms(),on_invoice_created=checkpoint,now=lambda:NOW)
            assert (await async_check_checkout(cli,ch)).verified
        assert seen==["/api/v1/currencies","/api/v1/invoices","persist","/api/v1/invoices/payments/address",
                      "/api/v1/invoice","/api/v1/invoice/payments"]
    asyncio.run(run())


def test_network_options_from_live_catalog_mock():
    from xrocket_pay.checkout import get_checkout_networks, async_get_checkout_networks, CheckoutNetworkUnavailable
    def handler(req):
        assert req.url.path=="/api/v1/currencies" and req.url.params["kind"]=="crypto"
        assert "authorization" not in req.headers
        return httpx.Response(200,json=[
            {"code":"USDT","kind":"crypto","networks":[{"code":"TRX"},{"code":"TON"},{"code":"TRX"},{"code":"FUTURE"}]},
            {"code":"BTC","kind":"crypto","networks":[{"code":"BTC"}]},
        ])
    with XRocketPay(transport=httpx.MockTransport(handler)) as cli:
        assert get_checkout_networks(cli,asset="USDT")==("TRX","TON")
        assert get_checkout_networks(cli,asset="BTC")==("BTC",)
        with pytest.raises(CheckoutNetworkUnavailable):
            get_checkout_networks(cli,asset="MISSING")
    async def run():
        async with AsyncXRocketPay(transport=httpx.MockTransport(handler)) as cli:
            assert await async_get_checkout_networks(cli,asset="USDT")==("TRX","TON")
    asyncio.run(run())


def test_minimum_exceeds_price_reports_safe_reason():
    with XRocketPay("synthetic-example",transport=httpx.MockTransport(
            lambda req:fake(req,address=address(minAmount="0.11")))) as cli:
        with pytest.raises(CheckoutError) as err:
            create_checkout(cli,terms(),now=lambda:NOW)
        assert err.value.reason=="network_minimum_exceeds_price" and err.value.minimum==D(".11")


def test_checkout_status_after_deadline_still_can_verify():
    ch=fixture_checkout()
    assert ch.public_details(now=datetime(2026,12,25,14,tzinfo=timezone.utc))["status"]=="expired"
    # A tx finalized by the provider after presentation expiry can be legitimate.
    paid=payment(finalizedAt="2026-12-25T13:02:15Z")
    assert verify_checkout_payment(ch,invoice("paid"),page(paid),queried_invoice_id=ch.invoice_id).verified


def test_underpayment_message_requires_complete_confirmed_evidence_and_live_address():
    from xrocket_pay.checkout import underpayment_message
    ch=fixture_checkout()
    part=payment(payAmount="0.04",receiveAmount="0.0394")
    tx=part["transactions"][0]
    tx["payAmount"]="0.04"
    tx["tx"]["amount"]="0.04"
    p=page(part)
    result=verify_checkout_payment(ch,invoice("active"),p,queried_invoice_id=ch.invoice_id)
    assert not result.verified and result.reason=="underpaid"
    assert result.confirmed_gross==D(".04") and result.remaining_amount==D(".06")
    assert result.asset=="USDT"
    msg=underpayment_message(ch,result,now=NOW)
    assert "0.06 USDT" in msg and "Не отправляйте" in msg
    assert "Можно доплатить" in underpayment_message(ch,result,now=NOW,additional_payment_confirmed=True)
    assert "Do not send" in underpayment_message(ch,result,language="en",now=ch.expires_at,additional_payment_confirmed=True)
    expired=verify_checkout_payment(ch,invoice("expired"),p,queried_invoice_id=ch.invoice_id)
    assert "Не отправляйте" in underpayment_message(ch,expired,now=NOW,additional_payment_confirmed=True)
    for partial in [page(part,next_="cursor"),page(dict(part,status="pending"))]:
        bad=verify_checkout_payment(ch,invoice("active"),partial,queried_invoice_id=ch.invoice_id)
        assert bad.remaining_amount is None and underpayment_message(ch,bad,now=NOW) is None
    paid=verify_checkout_payment(ch,invoice("paid"),page(payment()),queried_invoice_id=ch.invoice_id)
    assert paid.verified and paid.remaining_amount==0 and underpayment_message(ch,paid,now=NOW) is None


def test_catalog_mismatch_prevents_all_writes():
    requests=[]
    def handler(req):
        requests.append(req.method)
        return fake(req)
    with XRocketPay("synthetic-example",transport=httpx.MockTransport(handler)) as cli:
        with pytest.raises(CheckoutError) as err:
            create_checkout(cli,terms(network="TON"),now=lambda:NOW)
    assert requests==["GET"] and err.value.stage=="network_validate"
    assert err.value.reason=="network_not_advertised_for_asset" and err.value.invoice_id is None


def test_payment_id_optional_but_transaction_ids_hashes_dedupe():
    c=fixture_checkout()
    p=payment()
    del p["id"]
    ok=verify_checkout_payment(c,invoice("paid"),page(p),queried_invoice_id=c.invoice_id)
    assert ok.verified
    duplicate=verify_checkout_payment(c,invoice("paid"),page(p,p),queried_invoice_id=c.invoice_id)
    assert not duplicate.verified

def _zero_attempt(**over):
    row = payment(id="previous-attempt", status="failed", payAmount="0", receiveAmount="0", transactions=[])
    row.update(over)
    return row


@pytest.mark.parametrize("state", ["failed", "expired", "cancelled"])
def test_terminal_zero_attempt_does_not_hide_settled_payment(state):
    ch = fixture_checkout()
    other = _zero_attempt(status=state)
    result = verify_checkout_payment(ch, invoice("paid"), page(other, payment()), queried_invoice_id=ch.invoice_id)
    assert result.verified and result.gross_paid == D("0.1")
    empty = verify_checkout_payment(ch, invoice("active"), page(other), queried_invoice_id=ch.invoice_id)
    assert not empty.verified and empty.reason == "invoice_not_paid" and empty.remaining_amount is None


@pytest.mark.parametrize("changes", [
    {"status": "pending"}, {"status": "new-unknown-status"}, {"finalizedAt": None},
    {"receiveAmount": "0.001"}, {"payAmount": "0.001"}, {"transactions": [{"id": "maybe"}]},
    {"payCurrency": "BTC"}, {"id": "payment-test-1"},
])
def test_ambiguous_prior_attempt_remains_fail_closed(changes):
    ch = fixture_checkout()
    result = verify_checkout_payment(ch, invoice("paid"), page(_zero_attempt(**changes), payment()),
                                     queried_invoice_id=ch.invoice_id)
    assert not result.verified and result.remaining_amount is None


def _poll_pages(ch, responses, *, internal=False, is_async=False):
    seen = []
    def handler(req):
        assert req.method == "GET" and req.url.params["invoiceId"] == ch.invoice_id
        if req.url.path == "/api/v1/invoice":
            return httpx.Response(200, json=invoice("paid"))
        assert req.url.path == "/api/v1/invoice/payments"
        assert req.url.params["limit"] == "100"
        cursor = req.url.params.get("cursor")
        seen.append(cursor)
        return httpx.Response(200, json=responses[cursor])
    if is_async:
        async def run():
            async with AsyncXRocketPay("synthetic-example", transport=httpx.MockTransport(handler)) as cli:
                if internal:
                    return await async_check_internal_payment(cli, ch.terms, ch.invoice_id,
                                                              environment=ch.environment)
                return await async_check_checkout(cli, ch)
        result = asyncio.run(run())
    else:
        with XRocketPay("synthetic-example", transport=httpx.MockTransport(handler)) as cli:
            result = (check_internal_payment(cli, ch.terms, ch.invoice_id, environment=ch.environment)
                      if internal else check_checkout(cli, ch))
    return result, seen


@pytest.mark.parametrize("is_async", [False, True])
def test_complete_page_walk_verifies_without_any_write(is_async):
    ch = fixture_checkout()
    result, seen = _poll_pages(ch, {
        None: page(_zero_attempt(), next_="page=2+/", total=2),
        "page=2+/": page(payment(), total=2),
    }, is_async=is_async)
    assert seen == [None, "page=2+/"] and result.verified


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("case", [
    "repeat", "cycle", "cursor_missing", "bad_cursor", "total_null", "bad_total",
    "total_change", "missing_tail", "empty_advance", "duplicates", "limit",
])
def test_pagination_malformed_incomplete_loop_and_duplicates_fail_closed(case, is_async):
    ch = fixture_checkout()
    first = page(_zero_attempt(), next_="second", total=3)
    second = page(payment(), total=3)
    third = page(payment(), total=3)
    cases = {
        "repeat": (first, page(payment(), next_="second", total=3), third),
        "cycle": (page(_zero_attempt(), next_="second", total=4),
                  page(payment(), next_="third", total=4), page(payment(), next_="second", total=4)),
        "cursor_missing": (first, {"items": [payment()], "pagination": {"total": 3}}, third),
        "bad_cursor": (page(_zero_attempt(), next_=["second"], total=3), second, third),
        "total_null": ({"items": [], "pagination": {"next": None, "total": None}}, second, third),
        "bad_total": (page(payment(), total=True), second, third),
        "total_change": (first, page(payment(), total=2), third),
        "missing_tail": (first, second, third),
        "empty_advance": (page(next_="second", total=3), second, third),
        "duplicates": (page(payment(), next_="second", total=2), page(payment(), total=2), third),
        "limit": (page(payment(), total=10001), second, third),
    }
    one, two, three = cases[case]
    result, seen = _poll_pages(ch, {None: one, "second": two, "third": three}, is_async=is_async)
    assert not result.verified and result.remaining_amount is None and len(seen) <= 3


@pytest.mark.parametrize("is_async", [False, True])
def test_bounded_page_count(is_async, monkeypatch):
    from xrocket_pay import checkout as mod
    monkeypatch.setattr(mod, "_MAX_PAYMENT_PAGES", 2)
    ch = fixture_checkout()
    result, seen = _poll_pages(ch, {
        None: page(_zero_attempt(), next_="second", total=3),
        "second": page(payment(), next_="third", total=3),
    }, is_async=is_async)
    assert seen == [None, "second"] and result.reason == "payment_page_limit"


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("error_type,expected_type", [
    ("/api/problems/operation_disabled", "/api/problems/operation_disabled"),
    ("https://bad.invalid/private", None),
    ("/api/problems/info?field=synthetic-value", None),
])
def test_checkout_error_retains_only_safe_structured_metadata(is_async, error_type, expected_type):
    seen = []
    def handler(req):
        seen.append(req.url.path)
        if req.url.path.endswith("/address"):
            return httpx.Response(503, headers={"Retry-After": "17"}, json={
                "type": error_type, "status": 418, "detail": "synthetic-secret",
                "info": {"token": "synthetic-secret"}, "title": "synthetic-secret",
            })
        return fake(req)
    if is_async:
        async def run():
            async with AsyncXRocketPay("synthetic-example", transport=httpx.MockTransport(handler)) as cli:
                return await async_create_checkout(cli, terms(), now=lambda: NOW)
        with pytest.raises(CheckoutError) as err:
            asyncio.run(run())
    else:
        with XRocketPay("synthetic-example", transport=httpx.MockTransport(handler)) as cli:
            with pytest.raises(CheckoutError) as err:
                create_checkout(cli, terms(), now=lambda: NOW)
    exc = err.value
    assert exc.invoice_id == "invoice-test-42" and exc.stage == "address_create"
    assert exc.status_code == 503 and exc.problem_type == expected_type and exc.retry_after == 17
    assert exc.ambiguous and len(seen) == 3
    assert "synthetic-secret" not in repr(exc.__dict__) and "synthetic-secret" not in str(exc)
    assert exc.__context__ is None and exc.__cause__ is None


def test_checkout_record_roundtrip_full_quote_and_expired_reconciliation():
    from dataclasses import replace
    # Re-use the canonical fee quote to verify all disclosed exact amounts.
    q = calculate_fee_quote("0.1", asset="USDT", fee_percent="1.5", mode="preserve_net", places=6)
    ch = replace(fixture_checkout(), terms=terms(amount=q), min_amount=D("0.01"))
    record = json.loads(json.dumps(ch.to_record()))
    assert record["version"] == 1 and isinstance(record["terms"]["amount"], str)
    assert Checkout.from_record(record) == ch
    assert Checkout.from_record(record).public_details(now=datetime(2026, 12, 26, tzinfo=timezone.utc))["status"] == "expired"
    # Exact trailing zeros and decimals are not converted through floating point.
    plain = replace(fixture_checkout(), terms=terms(amount="0.10000000000000000001"))
    assert Checkout.from_record(plain.to_record()).amount.as_tuple() == plain.amount.as_tuple()


@pytest.mark.parametrize("change", [
    ("version", 2), ("version", True), ("environment", "other"), ("invoice_id", " "),
    ("address", "https://invalid"), ("invoice_expires_at", "2026-02-01"),
    ("min_amount", "5"), ("min_amount", 0.001), ("token", "unexpected"),
])
def test_checkout_record_rejects_malformed_top_level(change):
    row = fixture_checkout().to_record()
    row[change[0]] = change[1]
    with pytest.raises((ValueError, TypeError)):
        Checkout.from_record(row)


@pytest.mark.parametrize("change", [
    ("amount", 0.1), ("amount", "NaN"), ("network", "other"),
    ("client_invoice_id", ""), ("expected_net", "1"), ("fee_percent", "1.5"),
    ("fiat", "RUB"), ("fiat_amount", "10"), ("expires_in_ms", True),
    ("unexpected", "field"),
])
def test_checkout_record_rejects_malformed_terms(change):
    row = fixture_checkout().to_record()
    row["terms"][change[0]] = change[1]
    with pytest.raises((ValueError, TypeError)):
        Checkout.from_record(row)


def _internal_payment(**over):
    p = payment(transactions=[{"id": "internal-tx", "type": "internal", "status": "confirmed",
                               "payAmount": "0.1", "payCurrency": "USDT",
                               "createdAt": NOW.isoformat(), "finalizedAt": NOW.isoformat()}])
    p.update(over)
    return p


@pytest.mark.parametrize("is_async", [False, True])
def test_opt_in_internal_payment_verification_is_separate(is_async):
    ch = fixture_checkout(expected_net="0.0985")
    p = _internal_payment()
    assert verify_internal_payment(ch.terms, ch.invoice_id, invoice("paid"), page(p),
                                   queried_invoice_id=ch.invoice_id).verified
    result, seen = _poll_pages(ch, {None: page(p)}, internal=True, is_async=is_async)
    assert result.verified and seen == [None]
    assert not verify_checkout_payment(ch, invoice("paid"), page(p), queried_invoice_id=ch.invoice_id).verified
    assert not verify_internal_payment(ch.terms, ch.invoice_id, invoice("paid"), page(payment()),
                                       queried_invoice_id=ch.invoice_id).verified


@pytest.mark.parametrize("change", [
    {"status": "pending"}, {"status": "confirming"}, {"status": "failed"},
    {"status": "unknown"}, {"finalizedAt": None}, {"payAmount": "0.09"},
    {"payCurrency": "BTC"}, {"tx": {"network": "TRX"}},
])
def test_internal_payment_transaction_mismatch_is_not_verified(change):
    ch = fixture_checkout()
    p = _internal_payment()
    p["transactions"][0].update(change)
    assert not verify_internal_payment(ch.terms, ch.invoice_id, invoice("paid"), page(p),
                                       queried_invoice_id=ch.invoice_id).verified


def test_internal_payment_invoice_scope_net_pending_and_duplicates():
    ch = fixture_checkout(expected_net="0.0985")
    _, inv, pid = ch.terms, invoice("paid"), ch.invoice_id
    cases = [
        (inv, page(_internal_payment(receiveAmount="0.09")), pid),
        (inv, page(_internal_payment(), _internal_payment()), pid),
        (invoice("active"), page(_internal_payment()), pid),
        (invoice("paid", clientInvoiceId="different"), page(_internal_payment()), pid),
        (inv, page(_internal_payment()), "different"),
        (inv, page(_internal_payment(status="pending")), pid),
    ]
    for row, rows, queried_id in cases:
        assert not verify_internal_payment(ch.terms, ch.invoice_id, row, rows,
                                           queried_invoice_id=queried_id).verified


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("with_total", [False, True])
@pytest.mark.parametrize("internal", [False, True])
def test_actual_wire_pagination_next_only_full_page_and_empty_terminal(is_async, with_total, internal):
    ch = fixture_checkout()
    receipt = _internal_payment() if internal else payment()
    optional = {"total": 1} if with_total else {}
    first = page(receipt, next_="opaque-token", **optional)
    last = page(**optional)
    result, seen = _poll_pages(ch, {None: first, "opaque-token": last}, is_async=is_async, internal=internal)
    assert seen == [None, "opaque-token"] and result.verified
    if internal:
        # The real Current receipt schema has pagination.next only. An
        # otherwise correct receipt is not complete until the cursor is null.
        assert not verify_internal_payment(ch.terms, ch.invoice_id, invoice("paid"), first,
                                           queried_invoice_id=ch.invoice_id).verified
    else:
        assert not verify_checkout_payment(ch, invoice("paid"), first, queried_invoice_id=ch.invoice_id).verified

def _metadata_options():
    # Synthetic merchant/order fields, never real customer data.
    return {
        "description": "Услуга: тест",
        "callback": {"callbackUrl": "https://example.invalid/webhook",
                     "payload": {"order": "fixture-order", "nested": [1, {"ok": True}]}},
        "url": {"successUrl": "https://example.invalid/success", "cancelUrl": "https://example.invalid/cancel"},
        "customer": {"id": "merchant-fixture", "email": "fixture@example.invalid",
                     "telegramId": "123", "telegramUsername": "fixture"},
        "data": {"custom": {"items": ["fixture", None, 1.5]}, "priceAmount": "99"},
        "platform_id": "platform-fixture",
    }


@pytest.mark.parametrize("is_async", [False, True])
def test_checkout_optional_metadata_exact_wire_snapshot_and_private_record(is_async):
    opts = _metadata_options()
    t = terms()
    expected = t.invoice_body(**opts)
    # Nested free-form metadata cannot overwrite the fixed top-level request.
    assert expected["priceAmount"] == "0.1" and expected["priceCurrency"] == "USDT"
    assert expected["payoutCurrency"] == "USDT" and expected["payCurrencies"] == ["USDT"]
    assert expected["clientInvoiceId"] == t.client_invoice_id and expected["numPayments"] == 1
    assert expected["expiresIn"] == t.expires_in_ms and "minPayment" not in expected
    assert expected["data"]["priceAmount"] == "99"
    assert expected["platformId"] == "platform-fixture" and "platform_id" not in expected
    assert all(expected[key] == opts[key] for key in ("description", "callback", "url", "customer", "data"))
    assert expected["callback"] is not opts["callback"]
    assert expected["data"]["custom"] is not opts["data"]["custom"]

    seen = []
    def handler(req):
        seen.append((req.method, req.url.path))
        if req.url.path == "/api/v1/currencies":
            # Simulate mutation between the start of checkout and first write.
            opts["callback"]["payload"]["nested"][1]["ok"] = False
            opts["data"]["custom"]["items"].append("later-mutation")
            opts["url"]["successUrl"] = "not-original"
            opts["customer"]["email"] = "not-original"
            return fake(req)
        if req.url.path == "/api/v1/invoices":
            wire = json.loads(req.content)
            assert wire == expected
            return httpx.Response(201, json=invoice(
                callback=expected["callback"], customer=expected["customer"],
                description=expected["description"], data=expected["data"], url=expected["url"],
            ))
        return fake(req)

    if is_async:
        async def run():
            async with AsyncXRocketPay("synthetic-example", transport=httpx.MockTransport(handler)) as cli:
                return await async_create_checkout(cli, t, now=lambda: NOW, **opts)
        ch = asyncio.run(run())
    else:
        with XRocketPay("synthetic-example", transport=httpx.MockTransport(handler)) as cli:
            ch = create_checkout(cli, t, now=lambda: NOW, **opts)
    assert seen == [("GET", "/api/v1/currencies"), ("POST", "/api/v1/invoices"),
                    ("POST", "/api/v1/invoices/payments/address")]
    assert ch.terms == t and ch.amount == D("0.1")
    assert ch.to_record()["version"] == 1
    assert Checkout.from_record(ch.to_record()) == ch
    for private in (expected["description"], "merchant-fixture", "fixture@example.invalid",
                    "platform-fixture", "https://example.invalid/webhook", "fixture-order"):
        assert private not in repr(ch)
        assert private not in repr(ch.public_details())
        assert private not in repr(ch.to_record())


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("bad", [
    {"description": 10}, {"description": "a" * 1001}, {"description": "\ud800"},
    {"platform_id": True}, {"callback": {"callbackUrl": "x" * 501}},
    {"callback": {"unexpected": "x"}}, {"callback": {"payload": []}},
    {"callback": {"payload": {"x": "a" * 4096}}},
    {"callback": {"payload": {"x": "я" * 2048}}},
    {"url": {"successUrl": "x" * 501}}, {"url": {"cancelUrl": None}}, {"url": ["invalid"]},
    {"customer": {"telegramId": 123}}, {"customer": {"unexpected": "x"}},
    {"data": ["invalid"]}, {"data": {1: "not-string-key"}}, {"data": {"x": D("0.1")}},
    {"data": {"x": float("nan")}}, {"data": {"x": float("inf")}},
    {"data": {"x": "я" * 2048}}, {"data": {"x": "\ud800"}},
])
def test_invalid_metadata_zero_requests_and_safe_errors(bad, is_async):
    def never(req):
        pytest.fail("Bad metadata must stop before any API request")
    if is_async:
        async def run():
            async with AsyncXRocketPay("synthetic-example", transport=httpx.MockTransport(never)) as cli:
                return await async_create_checkout(cli, terms(), **bad)
        with pytest.raises((ValueError, TypeError)) as caught:
            asyncio.run(run())
    else:
        with XRocketPay("synthetic-example", transport=httpx.MockTransport(never)) as cli:
            with pytest.raises((ValueError, TypeError)) as caught:
                create_checkout(cli, terms(), **bad)
    assert caught.value.__context__ is None


def test_metadata_cyclic_depth_and_exact_utf8_bound():
    t = terms()
    cyclic = {}
    cyclic["itself"] = cyclic
    with pytest.raises(ValueError):
        t.invoice_body(data=cyclic)
    deep = {}
    for _ in range(34):
        deep = {"nested": deep}
    with pytest.raises(ValueError):
        t.invoice_body(callback={"payload": deep})
    fit = {"x": "a" * (4096 - len('{"x":""}'))}
    too_large = {"x": fit["x"] + "a"}
    assert len(json.dumps(fit, separators=(",", ":"), ensure_ascii=False).encode()) == 4096
    assert t.invoice_body(data=fit, callback={"payload": fit})["data"] == fit
    with pytest.raises(ValueError):
        t.invoice_body(data=too_large)
    with pytest.raises(ValueError):
        t.invoice_body(callback={"payload": too_large})


def test_metadata_optional_and_mapping_snapshot():
    from types import MappingProxyType
    t = terms()
    assert set(t.invoice_body()) == {"priceAmount", "priceCurrency", "payCurrencies", "payoutCurrency",
                                     "clientInvoiceId", "expiresIn", "numPayments"}
    assert t.invoice_body(description="", callback={}, url={}, customer={}, data={})["description"] == ""
    proxy = MappingProxyType({"payload": MappingProxyType({"nested": (True, "value")})})
    body = t.invoice_body(callback=proxy)
    assert body["callback"] == {"payload": {"nested": [True, "value"]}}
    # No **options escape hatch that could replace fixed fields.
    with pytest.raises(TypeError):
        t.invoice_body(priceAmount="999")
