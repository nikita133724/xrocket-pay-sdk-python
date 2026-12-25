"""Mock-only swap preview and reconciliation / Локальные тесты обмена."""
from __future__ import annotations

import asyncio
from decimal import Decimal as D, localcontext
import json

import httpx
import pytest

from xrocket_pay import XRocketPay, AsyncXRocketPay
from xrocket_pay.swaps import (
    SwapPreflightError, calculate_swap_quote, quote_swap, async_quote_swap,
    find_swap_by_client_id, async_find_swap_by_client_id,
)

TOKEN = "fixture-only"
ORDER = "order-swap-1"
ROUTE = {"assetIn": {"code": "USDT"}, "assetOut": {"code": "BTC"},
         "params": {"minAmount": "10", "maxAmount": "1000"}}
ESTIMATE = {"fromAsset": "USDT", "toAsset": "BTC",
            "fromAmount": "100.25", "toAmount": "0.00125", "rate": "0.0000124"}
BALANCES = {"balances": [{"asset": "USDT", "balance": "1000", "available": "500", "holds": "500"}]}


def preview(**kwargs):
    opts = {"from_asset": "USDT", "to_asset": "BTC", "amount": "100.25",
            "route": ROUTE, "estimate": ESTIMATE, "balances": BALANCES}
    opts.update(kwargs)
    return calculate_swap_quote(**opts)


@pytest.mark.parametrize("exact_out", [False, True])
def test_exact_side_and_body(exact_out):
    q = preview(**({"amount": None, "receive_amount": "0.00125"} if exact_out else {}))
    assert q.ready and q.from_amount == D("100.25") and q.to_amount == D("0.00125")
    assert q.rate == D("0.0000124")
    assert q.mode == ("exact_out" if exact_out else "exact_in")
    with pytest.raises(SwapPreflightError):
        q.swap_body(client_order_id=ORDER)
    body = q.swap_body(client_order_id=ORDER, confirm=True)
    assert body == {"fromAsset": "USDT", "toAsset": "BTC", "clientOrderId": ORDER,
                    **({"receiveAmount": "0.00125"} if exact_out else {"amount": "100.25"})}
    assert q.quoted_at is None


def test_route_bounds_are_in_source_asset_even_for_exact_out():
    q = preview(amount=None, receive_amount="0.00125",
                route={**ROUTE, "params": {"minAmount": "101", "maxAmount": "1000"}})
    assert q.issues == ("below_minimum",) and not q.ready
    q = preview(amount=None, receive_amount="0.00125",
                route={**ROUTE, "params": {"minAmount": "10", "maxAmount": "99"}})
    assert "above_maximum" in q.issues and not q.ready


def test_available_not_total_balance_and_no_implicit_zero():
    q = preview(balances={"balances": [{"asset": "USDT", "balance": "1000", "available": "100"}]})
    assert q.issues == ("insufficient_balance",) and not q.ready
    q = preview(balances={"balances": [{"asset": "BTC", "available": "1000"}]})
    assert q.issues == ("balance_unavailable",) and q.available is None and not q.ready
    with pytest.raises(SwapPreflightError):
        q.swap_body(client_order_id=ORDER, confirm=True)


@pytest.mark.parametrize("changes", [
    {"amount": None}, {"receive_amount": "1"}, {"amount": 1.0}, {"amount": True},
    {"amount": "0"}, {"amount": "1e9999"}, {"to_asset": "USDT"},
    {"route": {**ROUTE, "assetIn": {"code": "BTC"}}},
    {"route": {**ROUTE, "params": {"minAmount": "3", "maxAmount": "1"}}},
    {"route": {**ROUTE, "params": {"minAmount": 1, "maxAmount": "10"}}},
    {"estimate": {**ESTIMATE, "fromAmount": "100.26"}},
    {"estimate": {**ESTIMATE, "fromAmount": 100.25}},
    {"estimate": {**ESTIMATE, "toAsset": "ETH"}},
    {"estimate": {**ESTIMATE, "toAmount": "NaN"}},
    {"estimate": {**ESTIMATE, "rate": "0"}},
    {"balances": {"balances": [{"asset": "USDT", "balance": "1000"}]}},
    {"balances": {"balances": [{"asset": "USDT", "available": "500"}] * 2}},
])
def test_invalid_or_mismatched_data_rejected(changes):
    with pytest.raises(SwapPreflightError):
        preview(**changes)


def test_decimal_precision_and_id_validation():
    with localcontext() as ctx:
        ctx.prec = 2
        q = preview()
        assert q.from_amount == D("100.25")
        assert q.swap_body(client_order_id=ORDER, confirm=True)["amount"] == "100.25"
    with pytest.raises((ValueError, SwapPreflightError)):
        q.swap_body(client_order_id="", confirm=True)


def handler(calls, route=ROUTE):
    def handle(req):
        calls.append((req.method, req.url.path))
        if req.url.path == "/api/v1/swap/params":
            assert req.method == "GET"
            assert dict(req.url.params) == {"assetIn": "USDT", "assetOut": "BTC"}
            return httpx.Response(200, json=route)
        if req.url.path == "/api/v1/swap/estimate":
            assert req.method == "POST"
            body = json.loads(req.content)
            assert body in (
                {"fromAsset": "USDT", "toAsset": "BTC", "amount": "100.25"},
                {"fromAsset": "USDT", "toAsset": "BTC", "receiveAmount": "0.00125"},
            )
            return httpx.Response(200, json=ESTIMATE)
        if req.url.path == "/api/v1/balances":
            assert req.method == "GET"
            return httpx.Response(200, json=BALANCES)
        pytest.fail("No actual swap creation or unexpected call")
    return handle


CALLS = [("GET", "/api/v1/swap/params"), ("POST", "/api/v1/swap/estimate"), ("GET", "/api/v1/balances")]


def test_sync_quote_calls_only_preview_endpoints():
    calls = []
    with XRocketPay(TOKEN, transport=httpx.MockTransport(handler(calls))) as client:
        q = quote_swap(client, from_asset="USDT", to_asset="BTC", amount="100.25")
    assert calls == CALLS
    assert q.ready and q.quoted_at is not None and q.environment == "testnet"


def test_async_quote_calls_only_preview_endpoints():
    async def run():
        calls = []
        async with AsyncXRocketPay(TOKEN, transport=httpx.MockTransport(handler(calls))) as client:
            q = await async_quote_swap(client, from_asset="USDT", to_asset="BTC",
                                     receive_amount="0.00125")
        assert calls == CALLS and q.ready and q.mode == "exact_out"
        assert q.quoted_at is not None
    asyncio.run(run())


def test_out_of_bounds_exact_in_stops_before_estimate():
    calls = []
    with XRocketPay(TOKEN, transport=httpx.MockTransport(handler(calls))) as client:
        with pytest.raises(SwapPreflightError):
            quote_swap(client, from_asset="USDT", to_asset="BTC", amount="3")
    assert calls == [CALLS[0]]


def swap(client_id=ORDER, status="completed", **changes):
    row = {**ESTIMATE, "id": "provider-42", "clientOrderId": client_id, "status": status}
    row.update(changes)
    return row


def listing(calls, pages):
    def handle(req):
        assert req.method == "GET" and req.url.path == "/api/v1/swaps"
        token = req.url.params.get("cursor")
        calls.append(token)
        return httpx.Response(200, json=pages[token])
    return handle


def page(items, cursor=None, total=2):
    return {"items": items, "pagination": {"next": cursor, "total": total}}


@pytest.mark.parametrize("status,terminal", [
    ("completed", True), ("cancelled", True), ("failed", False),
    ("paused", False), ("pending", False), ("future_status", False),
])
def test_lookup_checks_status_and_never_treats_failed_as_terminal(status, terminal):
    calls = []
    pages = {None: page([swap("other")], "more"),
             "more": page([swap(status=status)])}
    with XRocketPay(TOKEN, transport=httpx.MockTransport(listing(calls, pages))) as client:
        result = find_swap_by_client_id(client, ORDER)
    assert calls == [None, "more"]
    assert result.result == "found" and result.record.provider_id == "provider-42"
    assert result.record.terminal is terminal
    assert result.record.status == ("unknown" if status == "future_status" else status)


def test_lookup_not_seen_is_not_proof_of_nonexistence():
    calls = []
    with XRocketPay(TOKEN, transport=httpx.MockTransport(listing(calls,
                   {None: page([swap("other")], total=1)}))) as client:
        result = find_swap_by_client_id(client, ORDER)
    assert result.result == "not_seen" and result.record is None and result.scanned_items == 1


@pytest.mark.parametrize("pages,max_pages", [
    ({None: page([swap("other")], "more")}, 1),
    ({None: page([swap("other")], "more"), "more": page([swap("else")], "more")}, 4),
    ({None: page([swap("other")], total=2)}, 4),
    ({None: page([swap(), swap()], total=2)}, 4),
    ({None: page([swap(fromAmount="bad")], total=1)}, 4),
    ({None: page([{"id": "unknown"}], total=1)}, 4),
])
def test_unknown_or_inconsistent_lookup_is_explicitly_incomplete(pages, max_pages):
    calls = []
    with XRocketPay(TOKEN, transport=httpx.MockTransport(listing(calls, pages))) as client:
        result = find_swap_by_client_id(client, ORDER, max_pages=max_pages)
    assert result.result == "incomplete" and result.record is None
    assert len(calls) <= max_pages


def test_async_lookup_found_and_bound():
    async def run():
        calls = []
        pages = {None: page([swap("other")], "more"), "more": page([swap()])}
        async with AsyncXRocketPay(TOKEN, transport=httpx.MockTransport(listing(calls, pages))) as client:
            assert (await async_find_swap_by_client_id(client, ORDER, max_pages=1)).result == "incomplete"
            result = await async_find_swap_by_client_id(client, ORDER)
        assert result.result == "found" and result.record.terminal
    asyncio.run(run())

def test_bounded_decimal_scientific_rate_remains_exact():
    q = preview(estimate={**ESTIMATE, "rate": "1.24e-5"})
    assert q.rate == D("0.0000124") and q.ready


def test_invalid_route_stops_before_estimate():
    calls = []
    route = {**ROUTE, "assetOut": {"code": "ETH"}}
    with XRocketPay(TOKEN, transport=httpx.MockTransport(handler(calls, route))) as client:
        with pytest.raises(SwapPreflightError):
            quote_swap(client, from_asset="USDT", to_asset="BTC", amount="100.25")
    assert calls == [CALLS[0]]


def test_lookup_rejects_malformed_provider_id():
    calls = []
    pages = {None: page([swap(id="../other")], total=1)}
    with XRocketPay(TOKEN, transport=httpx.MockTransport(listing(calls, pages))) as client:
        assert find_swap_by_client_id(client, ORDER).result == "incomplete"


def test_api_failure_is_not_an_absent_order():
    from xrocket_pay import XRocketError

    with XRocketPay(TOKEN, transport=httpx.MockTransport(
        lambda req: httpx.Response(401, json={"status": 401, "type": "unauthorized"})
    )) as client:
        with pytest.raises(XRocketError):
            find_swap_by_client_id(client, ORDER)
