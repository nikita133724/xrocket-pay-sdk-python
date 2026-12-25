"""Offline single financial-response correlation / Сверка отдельных денежных операций."""
from __future__ import annotations

import asyncio
import logging
from decimal import Decimal

import httpx
import pytest

from xrocket_pay import AsyncXRocketPay, ProtocolError, XRocketPay


def call(variant, handler, method, body, *, environment="testnet"):
    options = dict(transport=httpx.MockTransport(handler), environment=environment)
    if variant == "sync":
        with XRocketPay("fixture-only", **options) as client:
            return getattr(client, method)(body)
    async def run():
        async with AsyncXRocketPay("fixture-only", **options) as client:
            return await getattr(client, method)(body)
    return asyncio.run(run())


def request_and_response(method):
    if method == "create_payout":
        return (
            {"target": "123", "targetType": "telegram_user_id", "asset": "USDT",
             "amount": "0.1", "clientPayoutId": "payout-order"},
            {"payoutId": "p1", "target": "456", "targetType": "user_id", "asset": "USDT",
             "amount": "0.100", "clientPayoutId": "payout-order", "status": "future-status"},
        )
    if method == "create_withdrawal":
        return (
            {"network": "TON", "address": "fixture-address", "asset": "GRAM",
             "amount": Decimal("0.1"), "clientWithdrawalId": "withdrawal-order"},
            {"withdrawalId": "w1", "network": "TON", "address": "fixture-address", "asset": "GRAM",
             "amount": "0.100", "status": "future-status"},
        )
    if method == "create_swap":
        return (
            {"fromAsset": "USDT", "toAsset": "GRAM", "amount": Decimal("0.1"),
             "clientOrderId": "swap-order"},
            {"id": "s1", "fromAsset": "USDT", "toAsset": "GRAM", "fromAmount": "0.100",
             "toAmount": "0.065", "rate": "0.65", "clientOrderId": "swap-order", "status": "failed"},
        )
    if method == "create_withdrawal_link":
        return (
            {"network": "TON", "address": "fixture-address", "asset": "GRAM", "amount": "0.1"},
            {"telegramMiniAppLink": "https://t.me/xrocket_testnet_bot/app?startapp=send_fixture"},
        )
    raise AssertionError("unknown fixture")


@pytest.mark.parametrize("variant", ["sync", "async"])
@pytest.mark.parametrize("method", ["create_payout", "create_withdrawal", "create_swap", "create_withdrawal_link"])
def test_correlated_single_financial_response_preserves_wire_values(variant, method):
    body, result = request_and_response(method)
    assert call(variant, lambda _: httpx.Response(201, json=result), method, body) == result


@pytest.mark.parametrize("variant", ["sync", "async"])
@pytest.mark.parametrize("method,field", [
    ("create_payout", "target"), ("create_payout", "targetType"), ("create_payout", "asset"),
    ("create_payout", "amount"), ("create_payout", "status"),
    ("create_withdrawal", "network"), ("create_withdrawal", "address"), ("create_withdrawal", "asset"),
    ("create_withdrawal", "amount"), ("create_withdrawal", "withdrawalId"),
    ("create_swap", "fromAsset"), ("create_swap", "toAsset"), ("create_swap", "fromAmount"),
    ("create_swap", "toAmount"), ("create_swap", "rate"), ("create_swap", "clientOrderId"),
    ("create_withdrawal_link", "telegramMiniAppLink"),
])
def test_single_financial_response_requires_documented_critical_fields(variant, method, field):
    body, result = request_and_response(method)
    del result[field]
    assert_rejected(variant, method, body, result)


def assert_rejected(variant, method, body, result, *, environment="testnet"):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(201, json=result)

    with pytest.raises(ProtocolError) as err:
        call(variant, handler, method, body, environment=environment)
    assert err.value.ambiguous
    assert len(calls) == 1


@pytest.mark.parametrize("variant", ["sync", "async"])
@pytest.mark.parametrize("method,changes", [
    ("create_payout", {"amount": "0.100000000000000001"}),
    ("create_payout", {"amount": 0.1}),
    ("create_payout", {"asset": "GRAM"}),
    ("create_payout", {"targetType": "telegram_user_id"}),
    ("create_payout", {"clientPayoutId": "different-order"}),
    ("create_withdrawal", {"network": "TRX"}),
    ("create_withdrawal", {"address": "other-address"}),
    ("create_withdrawal", {"asset": "USDT"}),
    ("create_withdrawal", {"amount": "0.100000000000000001"}),
    ("create_withdrawal", {"clientWithdrawalId": "different-order"}),
    ("create_withdrawal", {"status": 7}),
    ("create_swap", {"fromAsset": "GRAM"}),
    ("create_swap", {"toAsset": "USDT"}),
    ("create_swap", {"fromAmount": "0.100000000000000001"}),
    ("create_swap", {"toAmount": "0"}),
    ("create_swap", {"rate": "NaN"}),
    ("create_swap", {"clientOrderId": "other-swap"}),
    ("create_withdrawal_link", {"telegramMiniAppLink": ""}),
    ("create_withdrawal_link", {"telegramMiniAppLink": "https://example.test/withdraw"}),
    ("create_withdrawal_link", {"telegramMiniAppLink": "https://t.me/xRocket/app?startapp=send_fixture"}),
    ("create_withdrawal_link", {"telegramMiniAppLink": "https://t.me/xrocket_testnet_bot?start=send_fixture"}),
])
def test_single_financial_response_correlation_failure_is_ambiguous(variant, method, changes):
    body, result = request_and_response(method)
    assert_rejected(variant, method, body, dict(result, **changes))


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_optional_payout_and_withdrawal_metadata_can_be_absent(variant):
    body, result = request_and_response("create_payout")
    del result["clientPayoutId"]
    assert call(variant, lambda _: httpx.Response(201, json=result), "create_payout", body) == result

    body, result = request_and_response("create_withdrawal")
    del result["status"]
    assert call(variant, lambda _: httpx.Response(201, json=result), "create_withdrawal", body) == result


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_exact_out_verifies_receive_amount_not_variable_spend_amount(variant):
    body, result = request_and_response("create_swap")
    del body["amount"]
    body["receiveAmount"] = Decimal("0.065")
    # The source amount is calculated by xRocket for exact-out.
    result["fromAmount"] = "0.101"
    assert call(variant, lambda _: httpx.Response(201, json=result), "create_swap", body) == result
    assert_rejected(variant, "create_swap", body, dict(result, toAmount="0.064999999999999999"))


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_production_withdrawal_link_preserves_official_link(variant):
    body, _ = request_and_response("create_withdrawal_link")
    result = {"telegramMiniAppLink": "https://t.me/xRocket/app?startapp=send_fixture"}
    assert call(variant, lambda _: httpx.Response(201, json=result), "create_withdrawal_link",
                body, environment="production") == result
    assert_rejected(variant, "create_withdrawal_link", body,
                    {"telegramMiniAppLink": "https://t.me/xrocket_testnet_bot/app?startapp=send_fixture"},
                    environment="production")


@pytest.mark.parametrize("environment,host", [
    ("testnet", "pay.api.testnet.xrocket.exchange"), ("production", "pay.api.xrocket.exchange"),
])
@pytest.mark.parametrize("variant", ["sync", "async"])
def test_client_environment_cannot_be_relabelled(variant, environment, host):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json={})

    options = dict(environment=environment, transport=httpx.MockTransport(handler))
    other = "production" if environment == "testnet" else "testnet"
    if variant == "sync":
        with XRocketPay(**options) as client:
            with pytest.raises(AttributeError):
                client.environment = other
            assert client.environment == environment
            client.health()
    else:
        async def run():
            async with AsyncXRocketPay(**options) as client:
                with pytest.raises(AttributeError):
                    client.environment = other
                assert client.environment == environment
                await client.health()
        asyncio.run(run())
    assert len(calls) == 1 and calls[0].url.host == host


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_deprecation_headers_emit_filtered_metadata_without_raw_values(variant, caplog):
    # Current documented header shapes, synthetic values.
    headers = {"Deprecation": "@1761724800", "Sunset": "Wed, 05 Nov 2025 08:00:00 GMT",
               "Link": '<https://docs.xrocket.exchange/api/pay/migration-cheques>; rel="deprecation"',
               "X-Other": "private-header-marker"}
    with caplog.at_level(logging.DEBUG, logger="xrocket_pay"):
        call(variant, lambda _: httpx.Response(201, headers=headers, json={"chequeId": "c1", "asset": "TRX"}),
             "create_cheque", {"asset": "TRX", "amount": "1"})
    records = [r for r in caplog.records if r.name == "xrocket_pay"]
    assert len(records) == 1
    assert records[0].deprecated_at_unix == 1761724800
    assert type(records[0].sunset_at_unix) is int
    assert records[0].deprecation_guide == "https://docs.xrocket.exchange/api/pay/migration-cheques"
    assert "private-header-marker" not in repr(records[0].__dict__)


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_untrusted_deprecation_header_values_are_ignored(variant, caplog):
    headers = {"Deprecation": "private-header-marker", "Sunset": "private-header-marker",
               "Link": '<https://example.test/private-header-marker>; rel="deprecation"'}
    with caplog.at_level(logging.DEBUG, logger="xrocket_pay"):
        call(variant, lambda _: httpx.Response(201, headers=headers, json={"chequeId": "c1", "asset": "TRX"}),
             "create_cheque", {"asset": "TRX", "amount": "1"})
    records = [r for r in caplog.records if r.name == "xrocket_pay"]
    assert len(records) == 1
    assert records[0].deprecated_at_unix is None
    assert records[0].sunset_at_unix is None
    assert records[0].deprecation_guide is None
    assert "private-header-marker" not in repr(records[0].__dict__)

@pytest.mark.parametrize("variant", ["sync", "async"])
def test_deprecation_scoped_to_legacy_cheques_only(variant, caplog):
    headers = {"Deprecation": "@1761724800", "Sunset": "Wed, 05 Nov 2025 08:00:00 GMT",
               "Link": '<https://docs.xrocket.exchange/api/pay/migration-cheques>; rel="deprecation"'}
    def handler(request):
        return httpx.Response(200, headers=headers, json={})
    with caplog.at_level(logging.DEBUG, logger="xrocket_pay"):
        if variant == "sync":
            with XRocketPay("fixture-only", transport=httpx.MockTransport(handler)) as client:
                client.list_cheques()
                client.list_multi_cheques()
        else:
            async def run():
                async with AsyncXRocketPay("fixture-only", transport=httpx.MockTransport(handler)) as client:
                    await client.list_cheques()
                    await client.list_multi_cheques()
            asyncio.run(run())
    records = [r for r in caplog.records if r.name == "xrocket_pay"]
    assert len(records) == 2
    assert records[0].deprecated_at_unix == 1761724800
    assert records[0].sunset_at_unix is None  # Only the deprecated POST publishes Sunset.
    assert records[0].deprecation_guide is not None
    assert records[1].deprecated_at_unix is records[1].sunset_at_unix is records[1].deprecation_guide is None


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_deprecation_metadata_failure_does_not_change_success(variant, caplog, monkeypatch):
    def broken(*args):
        raise RuntimeError("local diagnostics failed")
    monkeypatch.setattr("xrocket_pay._transport._deprecation_metadata", broken)
    data = {"chequeId": "c1", "asset": "TRX"}
    with caplog.at_level(logging.DEBUG, logger="xrocket_pay"):
        assert call(variant, lambda _: httpx.Response(201, json=data),
                    "create_cheque", {"asset": "TRX", "amount": "1"}) == data

