"""Read-only synthetic payment fixtures / Только искусственные данные."""
import asyncio
from copy import deepcopy
from decimal import Decimal, localcontext

import httpx
import pytest

from xrocket_pay import AsyncXRocketPay, XRocketPay
from xrocket_pay.invoice_summary import (
    async_get_invoice_summary, get_invoice_summary, summarize_invoice_payments,
)
from xrocket_pay.pagination import PaginationError

STAMP = "2026-03-01T10:00:00Z"


def invoice(**updates):
    return {"id": "inv-A", "status": "active", "minPayment": "2",
            "priceCurrency": "USDT", **updates}


def paid(num=1, onchain=False, amount="12.345678901", net="2", asset="TRX"):
    tx = {"id": f"tx-{num}", "type": "blockchain" if onchain else "internal",
          "status": "confirmed", "payAmount": amount, "payCurrency": asset,
          "finalizedAt": STAMP, "createdAt": STAMP}
    if onchain:
        tx["tx"] = {"network": "TRX", "txHash": f"hash-{num}", "status": "confirmed",
                    "amount": amount, "currency": asset}
    return {"status": "paid", "finalizedAt": STAMP, "payAmount": amount,
            "payCurrency": asset, "receiveAmount": net, "receiveCurrency": "USDT",
            "transactions": [tx]}


def page(*rows, nxt=None, **meta):
    return {"items": list(rows), "pagination": {"next": nxt, **meta}}


def summary(p, inv=None):
    return summarize_invoice_payments(invoice() if inv is None else inv, p, queried_invoice_id="inv-A")


def test_multi_currency_by_side_optional_payment_id_and_exact_sum():
    with localcontext() as ctx:
        ctx.prec = 3
        s = summary(page(paid(), paid(2, True), paid(3, amount="3", net="2.9", asset="USDT")))
    assert s.complete and s.confirmed_paid == 3 and s.finalized_rows == 3
    assert dict(s.gross_by_currency) == {"TRX": Decimal("24.691357802"), "USDT": Decimal("3")}
    assert dict(s.net_by_currency) == {"USDT": Decimal("6.9")}
    assert s.price_mode == "open" and s.min_payment == 2 and s.price_amount is None


def test_empty_terminal_no_fabricated_payment_count_or_fee():
    s = summary(page(), {"id":"inv-A","status":"expired","priceAmount":"100","priceCurrency":"RUB"})
    assert s.complete and s.price_mode == "fixed" and s.price_amount == 100
    assert s.num_payments is None and s.observed_rows == 0 and not s.gross_by_currency


def test_status_is_distinct_from_finalization_and_unknown_never_credited():
    state = lambda k, i, f: dict(paid(i), id=f"p-{i}", status=k, finalizedAt=f, transactions=[])
    s = summary(page(paid(), state("pending",2,None), state("failed",3,STAMP),
                     state("expired",4,STAMP), state("cancelled",5,STAMP),
                     state("next_state",6,STAMP)))
    assert dict(s.status_counts) == {"paid":1,"pending":1,"failed":1,"expired":1,"cancelled":1,"unknown":1}
    assert (s.finalized_rows,s.unfinalized_rows,s.missing_finality_rows) == (5,1,0)
    assert not s.complete and not s.gross_by_currency and "unknown_payment_status" in s.issues


@pytest.mark.parametrize("kind", ["payment","transaction","hash"])
def test_duplicate_excludes_every_total(kind):
    a,b = paid(1,True),paid(2,True)
    if kind == "payment":
        a["id"] = b["id"] = "pay-A"
    elif kind == "transaction":
        b["transactions"][0]["id"] = a["transactions"][0]["id"]
    else:
        b["transactions"][0]["tx"]["txHash"] = a["transactions"][0]["tx"]["txHash"]
    s = summary(page(a,b))
    assert not s.complete and not s.net_by_currency and not s.gross_by_currency


@pytest.mark.parametrize("edit", [
    lambda p: p.pop("finalizedAt"), lambda p:p.update(finalizedAt=None),
    lambda p:p.update(finalizedAt="bogus"), lambda p:p.update(transactions=[]),
    lambda p:p["transactions"][0].update(status="confirming"),
    lambda p:p["transactions"][0].update(type="future"),
    lambda p:p["transactions"][0].pop("id"),
    lambda p:p["transactions"][0]["tx"].update(status="pending"),
    lambda p:p["transactions"][0]["tx"].pop("txHash"),
    lambda p:p["transactions"][0].update(payAmount="99"),
    lambda p:p.update(receiveAmount=2.1),lambda p:p.update(payAmount="NaN"),
])
def test_paid_with_missing_or_ambiguous_evidence_is_never_counted(edit):
    p=paid(1,True)
    edit(p)
    s=summary(page(p))
    assert not s.complete and not s.net_by_currency and not s.gross_by_currency


@pytest.mark.parametrize("p", [page(nxt="another"),{"items":[],"pagination":{}},page(total=True),
    page(total=2),{"items":[None],"pagination":{"next":None}}])
def test_bad_pages_raise_instead_of_partial_totals(p):
    with pytest.raises(PaginationError):
        summary(p)


def test_invoice_mismatch_and_conflicting_pricing_fail_closed():
    with pytest.raises(ValueError):
        summary(page(paid()), invoice(id="other"))
    s = summary(page(paid()),invoice(priceAmount="2"))
    assert not s.complete and s.price_mode=="unknown"


def test_raw_data_unchanged_and_not_in_repr():
    p = paid()
    p["id"] = "payment-private"
    p["transactions"][0]["payer"]={"telegramUsername":"secret-person"}
    src=page(p); before=deepcopy(src)
    s=summary(src)
    assert src == before
    for private in ["inv-A","payment-private","secret-person","12.345678901"]:
        assert private not in repr(s)
    with pytest.raises(TypeError):
        s.gross_by_currency["NEW"]=Decimal(1)


def test_bounded_sync_async_native_get_pagination():
    def exercise(bad=False):
        seen=[]
        def http(r):
            assert r.method=="GET" and r.url.params["invoiceId"] == "inv-A"
            seen.append((r.url.path,r.url.params.get("cursor")))
            seq=[invoice(),page(paid(),nxt="next",total=2),page(paid(2),total=3 if bad else 2)]
            return httpx.Response(200,json=seq[len(seen)-1])
        return seen,httpx.MockTransport(http)
    calls,transport=exercise()
    with XRocketPay("fixture",transport=transport) as c:
        expected=get_invoice_summary(c,"inv-A",limit=1)
    assert expected.complete and [x[1] for x in calls] == [None,None,"next"]
    async def once():
        calls,transport=exercise()
        async with AsyncXRocketPay("fixture",transport=transport) as c:
            assert await async_get_invoice_summary(c,"inv-A",limit=1) == expected
        assert len(calls)==3
    asyncio.run(once())
    for bad,cap in [(False,1),(True,3)]:
        calls,transport=exercise(bad)
        with XRocketPay("fixture",transport=transport) as c, pytest.raises(PaginationError):
            get_invoice_summary(c,"inv-A",limit=1,max_pages=cap)


def test_ordinary_pending_or_zero_failed_row_not_money_or_settled():
    attempt=dict(paid(),status="pending",finalizedAt=None,transactions=[],payAmount="0",receiveAmount="0")
    failed=dict(attempt,status="failed",finalizedAt=STAMP,id="f")
    s=summary(page(paid(),attempt,failed))
    assert s.complete and s.confirmed_paid==1 and s.unfinalized_rows==1
    assert s.gross_by_currency=={"TRX":Decimal("12.345678901")}
    assert s.status_counts=={"pending":1,"failed":1,"paid":1}


def test_missing_finality_separate_from_explicit_null_and_future_status():
    p=paid()
    p.pop("finalizedAt")
    s=summary(page(p))
    assert not s.complete and s.missing_finality_rows==1 and s.unfinalized_rows==0


def test_underpayment_not_inferred_from_open_amount_or_requested_payments():
    s=summary(page(paid()),invoice(minPayment="500",numPayments=12))
    assert s.complete and s.num_payments==12 and s.confirmed_paid==1
    assert not hasattr(s,"remaining") and not hasattr(s,"eligible")


def test_declared_invoice_ownership_must_match_and_no_foreign_currency_sum():
    s=summary(page(dict(paid(),invoiceId="another")))
    assert not s.complete and "payment_invoice_mismatch" in s.issues
    assert not s.gross_by_currency


def test_unexplained_paid_empty_and_mixed_nonpaid_transaction():
    assert not summary(page(),invoice(status="paid")).complete
    s=summary(page(dict(paid(),status="failed")))
    assert not s.complete and not s.net_by_currency


def test_changed_total_across_pages_even_if_last_matches_actual():
    replies=[invoice(),page(paid(),nxt="B",total=3),page(paid(2),total=2)]
    def handle(req):
        assert req.method=="GET"
        return httpx.Response(200,json=replies.pop(0))
    with XRocketPay("fixture",transport=httpx.MockTransport(handle)) as c, pytest.raises(PaginationError):
        get_invoice_summary(c,"inv-A")
    assert replies==[]


@pytest.mark.parametrize("receive", ["TON", "USD", "usdt"])
def test_invoice_receive_currency_mismatch_suppresses_totals(receive):
    s = summary(page(paid(), dict(paid(2), receiveCurrency=receive)))
    assert not s.complete and s.confirmed_paid is None
    assert "payment_receive_currency_mismatch" in s.issues
    assert not s.gross_by_currency and not s.net_by_currency


@pytest.mark.parametrize("allowed", [[], ["TRX"], ["USDT","TRX"], ["usdt"], "USDT", None])
def test_invalid_explicit_pay_currency_list_is_incomplete(allowed):
    assert "invalid_invoice_pay_currencies" in summary(
        page(paid()), invoice(payCurrencies=allowed)
    ).issues


def test_explicit_pay_currency_must_match_each_payment_exactly():
    inv = invoice(payCurrencies=["USDT"])
    s = summary(page(paid(3, asset="USDT")), inv)
    assert s.complete and s.net_by_currency == {"USDT": Decimal("2")}
    for bad in [paid(), paid(2, asset="usdt")]:
        s = summary(page(bad), inv)
        assert not s.complete and "payment_pay_currency_mismatch" in s.issues
    # Without the optional payCurrencies field, observed gross codes are retained.
    assert summary(page(paid())).complete
    s = summary(page(paid(asset="usdt"), paid(2, asset="USDT")))
    assert not s.complete and "ambiguous_currency_code" in s.issues


def test_payment_client_invoice_id_conflict_is_incomplete():
    s = summary(page(dict(paid(), clientInvoiceId="other")), invoice(clientInvoiceId="known"))
    assert not s.complete and "payment_invoice_mismatch" in s.issues


@pytest.mark.parametrize("network", ["ETH", "BSC", "TRX", "BTC", "LTC"])
def test_known_hex_tx_hash_duplicates_across_case_and_prefix(network):
    a,b = paid(1,True),paid(2,True)
    h = "abcdeffedcba0123" * 4
    a["transactions"][0]["tx"].update(network=network,txHash="0x"+h)
    b["transactions"][0]["tx"].update(network=network.lower(),txHash=h.upper())
    s = summary(page(a,b))
    assert not s.complete and "duplicate_chain_hash" in s.issues


def test_hashes_on_distinct_networks_and_case_sensitive_nonhex_not_combined():
    a,b = paid(1,True),paid(2,True)
    a["transactions"][0]["tx"].update(network="ETH",txHash="a" * 64)
    b["transactions"][0]["tx"].update(network="BSC",txHash="a" * 64)
    assert summary(page(a,b)).complete
    a["transactions"][0]["tx"].update(network="SOL",txHash="abcdEF")
    b["transactions"][0]["tx"].update(network="SOL",txHash="abcdef")
    assert summary(page(a,b)).complete


def test_currency_mismatch_sync_async_get_helpers():
    def handle(req):
        assert req.method == "GET"
        return httpx.Response(200, json=invoice() if req.url.path.endswith("/invoice")
                              else page(dict(paid(), receiveCurrency="TON")))
    with XRocketPay("fixture",transport=httpx.MockTransport(handle)) as c:
        s=get_invoice_summary(c, "inv-A")
        assert "payment_receive_currency_mismatch" in s.issues and not s.complete
    async def once():
        async with AsyncXRocketPay("fixture",transport=httpx.MockTransport(handle)) as c:
            a = await async_get_invoice_summary(c,"inv-A")
            assert a==s and not a.net_by_currency
    asyncio.run(once())
