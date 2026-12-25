"""Offline HTTPX routing and serialization contracts / HTTPX без сети.

Fixtures use selected documented fields and opaque future values to exercise
routing, authentication header presence, serialization and response forwarding.
They are not exhaustive DTO schema validation or live provider evidence.
Проверяем транспорт и сохранение данных ответа, а не все поля DTO и не работу
реального сервиса.
"""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from test_endpoint_contract import CASES
from xrocket_pay import AsyncXRocketPay, XRocketPay

# Synthetic credentials only / Только синтетический токен.
TOKEN = "integration-synthetic-test-token"
ORIGIN = "https://pay.api.testnet.xrocket.exchange"
RESPONSE = {"opaque_future_field": ["preserved"], "amount": "0.100000000000000001"}
CASE_IDS = [case["name"] for case in CASES]

# Selected response identity fields for routing / Выборочные поля ответа.
# Successful payouts echo the resolved xRocket user, not the Telegram user ID.
# Успешная выплата возвращает внутреннего пользователя xRocket.
CREATE_RESPONSES = {
    "/api/v1/invoices": {"id": "invoice-id", "status": "active",
                          "priceCurrency": "USD", "priceAmount": "1.25",
                          "clientInvoiceId": "sdk-invoice"},
    "/api/v1/cheques": {"chequeId": "cheque-id", "asset": "USDT",
                        "amount": "1.0", "clientChequeId": "sdk-cheque"},
    "/api/v1/personal-cheques": {"chequeId": "personal-id", "state": "active",
                                  "asset": "USDT", "amount": "0.5",
                                  "target": "123", "targetType": "telegram_user_id",
                                  "clientChequeId": "sdk-personal"},
    "/api/v1/multi-cheques": {"chequeId": "multi-id", "state": "active",
                               "asset": "USDT", "amount": "1.0",
                               "users": 2, "amountPerUser": "0.5",
                               "clientChequeId": "sdk-multi"},
    "/api/v1/payouts": {
        "payoutId": "payout-id", "status": "finished", "asset": "USDT",
        "amount": "0.1", "target": "456", "targetType": "user_id",
        "clientPayoutId": "sdk-payout",
    },
    "/api/v1/withdrawals": {"withdrawalId": "withdrawal-id", "network": "TON",
                            "address": "fake-test-address", "asset": "USDT", "amount": "0.1"},
    "/api/v1/withdrawal-link": {
        "telegramMiniAppLink": "https://t.me/xrocket_testnet_bot/app?startapp=send_fixture",
    },
    "/api/v1/invoices/payments/address": {"address": "synthetic-address",
                                          "payCurrency": "USDT", "payNetwork": "TON",
                                          "expiresAt": "2027-01-01T00:00:00Z"},
    "/api/v1/swap/estimate": {"fromAsset": "USDT", "toAsset": "GRAM",
                               "fromAmount": "2", "toAmount": "1", "rate": "0.5"},
    "/api/v1/swap": {
        "id": "swap-id", "status": "completed", "fromAsset": "USDT",
        "toAsset": "GRAM", "fromAmount": "1", "toAmount": "0.5",
        "rate": "0.5", "clientOrderId": "sdk-swap",
    },
    "/api/v1/mass-payouts": {
        "successPayouts": [{
            "payoutId": "batch-payout-id", "status": "finished", "asset": "USDT",
            "amount": "0.1", "target": "456", "targetType": "user_id",
            "clientPayoutId": "sdk-mass-1",
        }],
        "errorPayouts": [],
    },
}


def _response_fixture(case):
    if case["method"] == "DELETE":
        return None
    if case["method"] == "GET" and case["path"] == "/api/v1/currencies":
        return [{"code": "USDT", "title": "Tether", "kind": "crypto",
                 "networks": [{"code": "TRX"}], **RESPONSE}]
    if case["method"] == "GET" and case["path"] == "/api/v1/rates":
        return [{"currency": currency, "rate": "1.000000000000000001", **RESPONSE}
                for currency in case["params"]["assets"]]
    # Pinned literals are independent of implementation and request serialisation.
    # Заглушки фиксируют идентификаторы, а не вычисляют их из запроса.
    resource_responses = {
        "get_balances": {"balances": [{"asset": "USDT", "balance": "1",
                                      "available": "0.8", "holds": "0.2"}]},
        "get_invoice": {"id": "sdk-invoiceId"},
        "get_cheque": {"chequeId": "sdk-chequeId"},
        "get_personal_cheque": {"chequeId": "sdk-chequeId"},
        "get_multi_cheque": {"chequeId": "sdk-chequeId"},
        "update_cheque": {"chequeId": "sdk-chequeId"},
        "update_personal_cheque": {"chequeId": "sdk-chequeId"},
        "update_multi_cheque": {"chequeId": "sdk-chequeId"},
        "get_payout": {"payoutId": "sdk-payoutId"},
        "get_withdrawal": {"withdrawalId": "sdk-withdrawalId"},
        "get_swap": {"id": "sdk-test-id"},
    }
    extra = (CREATE_RESPONSES.get(case["path"], {}) if case["method"] == "POST"
             else resource_responses.get(case["name"], {}))
    return {**RESPONSE, **extra}


def _make_handler(case, requests):
    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.url.scheme == "https"
        assert request.url.host == "pay.api.testnet.xrocket.exchange"
        assert request.url.port is None
        assert request.url.username == ""
        assert request.url.password == ""
        assert str(request.url).startswith(ORIGIN + "/")
        assert request.method == case["method"]
        assert request.url.raw_path.split(b"?", 1)[0].decode("ascii") == case["path"]
        # QueryParams normalizes scalar wire representations and preserves arrays.
        # QueryParams нормализует скалярные значения и сохраняет массивы.
        assert request.url.params == httpx.QueryParams(case["params"] or {})
        assert (json.loads(request.content) if request.content else None) == case["body"]
        if case["auth"]:
            assert request.headers["Authorization"] == f"Bearer {TOKEN}"
        else:
            assert "Authorization" not in request.headers
        payload = _response_fixture(case)
        if payload is None:
            return httpx.Response(204)
        return httpx.Response(200, json=payload)

    return handler


@pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
def test_sync_httpx_contract(case):
    requests = []
    transport = httpx.MockTransport(_make_handler(case, requests))
    with XRocketPay(TOKEN, environment="testnet", transport=transport) as client:
        result = getattr(client, case["name"])(*case["args"], **case["kwargs"])
    assert result == _response_fixture(case)
    assert len(requests) == 1


@pytest.mark.parametrize("case", CASES, ids=CASE_IDS)
def test_async_httpx_contract(case):
    requests = []
    transport = httpx.MockTransport(_make_handler(case, requests))

    async def run():
        async with AsyncXRocketPay(TOKEN, environment="testnet", transport=transport) as client:
            return await getattr(client, case["name"])(*case["args"], **case["kwargs"])

    assert asyncio.run(run()) == _response_fixture(case)
    assert len(requests) == 1
