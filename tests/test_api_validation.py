"""Offline regression checks for endpoint inputs and public DTO hints."""
from __future__ import annotations

import asyncio
from collections import UserList
from decimal import Decimal
from typing import get_type_hints

import httpx
import pytest

from xrocket_pay import AsyncXRocketPay, XRocketPay
from xrocket_pay._api import AsyncEndpoints, SyncEndpoints
from xrocket_pay.types import InvoiceBlockchainTransactionDto, InvoiceInternalTransactionDto


class SyncRecorder(SyncEndpoints):
    def __init__(self):
        self.calls = []

    def _request(self, method, path, **kwargs):
        self.calls.append((method, path, kwargs))


class AsyncRecorder(AsyncEndpoints):
    def __init__(self):
        self.calls = []

    async def _request(self, method, path, **kwargs):
        self.calls.append((method, path, kwargs))


@pytest.fixture(params=["sync", "async"])
def endpoint(request):
    if request.param == "sync":
        recorder = SyncRecorder()

        def run(method, *args, **kwargs):
            return getattr(recorder, method)(*args, **kwargs)
    else:
        recorder = AsyncRecorder()

        def run(method, *args, **kwargs):
            return asyncio.run(getattr(recorder, method)(*args, **kwargs))

    return recorder.calls, run


@pytest.mark.parametrize("asynchronous", [False, True])
def test_query_sequences_actual_transport(asynchronous):
    calls = []

    def handler(request):
        calls.append(request)
        page = {"items": [], "pagination": {"total": 0, "next": None}}
        return httpx.Response(200, json=page if request.url.path.endswith("invoices") else [])

    values = [None, ["USDT", "TON"], ("USDT", "TON"), UserList(["USDT", "TON"])]
    bad = [[], (), UserList(), [""], ["  "], ["TON", None], [1], [True],
           "USDT", b"USDT", bytearray(b"USDT"), range(2), {"USDT"}]
    expected = [[], ["USDT", "TON"], ["USDT", "TON"], ["USDT", "TON"]]

    if asynchronous:
        async def run():
            async with AsyncXRocketPay("synthetic-token", transport=httpx.MockTransport(handler)) as client:
                for value in values:
                    await client.get_rates(assets=value)
                    await client.list_invoices(ids=value)
                for value in bad:
                    with pytest.raises(ValueError, match="assets"):
                        await client.get_rates(assets=value)
                    with pytest.raises(ValueError, match="ids"):
                        await client.list_invoices(ids=value)
        asyncio.run(run())
    else:
        with XRocketPay("synthetic-token", transport=httpx.MockTransport(handler)) as client:
            for value in values:
                client.get_rates(assets=value)
                client.list_invoices(ids=value)
            for value in bad:
                with pytest.raises(ValueError, match="assets"):
                    client.get_rates(assets=value)
                with pytest.raises(ValueError, match="ids"):
                    client.list_invoices(ids=value)

    assert len(calls) == 2 * len(values)
    assert [r.url.params.get_list("assets") for r in calls[::2]] == expected
    assert [r.url.params.get_list("ids") for r in calls[1::2]] == expected


LOOKUPS = [
    ("get_invoice", "invoice_id", "client_invoice_id", "invoiceId", "clientInvoiceId", ()),
    ("delete_invoice", "invoice_id", "client_invoice_id", "invoiceId", "clientInvoiceId", ()),
    ("list_invoice_payments", "invoice_id", "client_invoice_id", "invoiceId", "clientInvoiceId", ()),
    ("create_invoice_payment_address", "invoice_id", "client_invoice_id", "invoiceId", "clientInvoiceId",
     ({"payNetwork": "TON"},)),
    ("get_cheque", "cheque_id", "client_cheque_id", "chequeId", "clientChequeId", ()),
    ("update_cheque", "cheque_id", "client_cheque_id", "chequeId", "clientChequeId", ({"description": None},)),
    ("delete_cheque", "cheque_id", "client_cheque_id", "chequeId", "clientChequeId", ()),
    ("get_personal_cheque", "cheque_id", "client_cheque_id", "chequeId", "clientChequeId", ()),
    ("update_personal_cheque", "cheque_id", "client_cheque_id", "chequeId", "clientChequeId", ({"description": None},)),
    ("delete_personal_cheque", "cheque_id", "client_cheque_id", "chequeId", "clientChequeId", ()),
    ("get_multi_cheque", "cheque_id", "client_cheque_id", "chequeId", "clientChequeId", ()),
    ("update_multi_cheque", "cheque_id", "client_cheque_id", "chequeId", "clientChequeId", ({"description": None},)),
    ("delete_multi_cheque", "cheque_id", "client_cheque_id", "chequeId", "clientChequeId", ()),
    ("get_payout", "payout_id", "client_payout_id", "payoutId", "clientPayoutId", ()),
    ("get_withdrawal", "withdrawal_id", "client_withdrawal_id", "withdrawalId", "clientWithdrawalId", ()),
]


@pytest.mark.parametrize("method,provider,client,pwire,cwire,args", LOOKUPS)
def test_explicit_id_validation_and_priority(endpoint, method, provider, client, pwire, cwire, args):
    calls, run = endpoint
    with pytest.raises(ValueError):
        run(method, *args)
    for value in ("", " ", "\t", 0, False, [], {"x": "y"}):
        for bad, good in ((provider, client), (client, provider)):
            with pytest.raises(ValueError, match="resource identifier"):
                run(method, *args, **{bad: value, good: "ok"})
    assert not calls
    run(method, *args, **{provider: "provider", client: "client"})
    assert calls[-1][2]["params"] == {pwire: "provider", cwire: "client"}
    run(method, *args, **{provider: "provider"})
    assert calls[-1][2]["params"] == {pwire: "provider"}
    run(method, *args, **{client: "client"})
    assert calls[-1][2]["params"] == {cwire: "client"}


@pytest.mark.parametrize("value", ["assets-in", "assets-out", "params", "ASSETS-IN", "Params"])
def test_swap_reserved_routes_are_not_ids(endpoint, value):
    calls, run = endpoint
    with pytest.raises(ValueError, match="resource identifier"):
        run("get_swap", value)
    assert not calls
    run("get_swap", "valid-id")
    assert calls[-1][1] == "/api/v1/swap/valid-id"


@pytest.mark.parametrize("method,types", [
    ("list_personal_cheques", ["telegram_user_id"]),
    ("list_cheques", ["telegram_user_id", "user_id", "telegram_username"]),
])
def test_target_filter_pairs(endpoint, method, types):
    calls, run = endpoint
    for bad in ({"target": "123"}, {"target_type": types[0]},
                {"target": " ", "target_type": types[0]},
                {"target": 123, "target_type": types[0]},
                {"target": "123", "target_type": "bogus"},
                {"target": "123", "target_type": []},
                {"target": "x"*101, "target_type": types[0]}):
        with pytest.raises(ValueError):
            run(method, **bad)
    if method == "list_personal_cheques":
        for unsupported in ("user_id", "telegram_username"):
            with pytest.raises(ValueError):
                run(method, target="123", target_type=unsupported)
    assert not calls
    run(method)
    assert calls[-1][2]["params"] is None
    for target_type in types:
        run(method, target="123", target_type=target_type)
        assert calls[-1][2]["params"] == {"target": "123", "targetType": target_type}


@pytest.mark.parametrize("method,types", [
    ("create_personal_cheque", ["telegram_user_id"]),
    ("create_cheque", ["telegram_user_id", "user_id", "telegram_username"]),
])
def test_cheque_target_pairs(endpoint, method, types):
    calls, run = endpoint
    base = {"asset": "USDT", "amount": "1"}
    for bad in ({"target": "123"}, {"targetType": types[0]},
                {"target": " ", "targetType": types[0]},
                {"target": 123, "targetType": types[0]},
                {"target": "123", "targetType": "bogus"},
                {"target": None, "targetType": None},
                {"target": "x"*101, "targetType": types[0]}):
        with pytest.raises(ValueError):
            run(method, {**base, **bad})
    if method == "create_personal_cheque":
        for bad in ({}, {"target": "123", "targetType": "user_id"},
                    {"target": "123", "targetType": "telegram_username"}):
            with pytest.raises(ValueError):
                run(method, {**base, **bad})
    assert not calls
    if method == "create_cheque":
        run(method, base)
        assert calls[-1][2]["json"] == base
    for target_type in types:
        body = {**base, "target": "123", "targetType": target_type}
        run(method, body)
        assert calls[-1][2]["json"] == body


def test_multi_cheque_positive_integer_bounds(endpoint):
    calls, run = endpoint
    base = {"asset": "USDT", "amountPerUser": "0.001"}
    for users in (0, -1, 4_294_967_296, "2", 2.0, False, True, None, Decimal("2")):
        with pytest.raises(ValueError):
            run("create_multi_cheque", {**base, "users": users})
    for amount in ("0", "0.00", "-0", Decimal("0"), "-1"):
        with pytest.raises(ValueError):
            run("create_multi_cheque", {**base, "users": 1, "amountPerUser": amount})
    assert not calls
    for users in (1, 4_294_967_295):
        payload = {**base, "users": users}
        run("create_multi_cheque", payload)
        assert calls[-1][2]["json"] == payload


@pytest.mark.parametrize("schema", [InvoiceBlockchainTransactionDto, InvoiceInternalTransactionDto])
def test_unknown_transaction_amounts_and_currencies_nullable(schema):
    hints = get_type_hints(schema)
    for field in ("payAmount", "payCurrency", "receiveAmount", "receiveCurrency", "finalizedAt"):
        assert hints[field] == str | None
        assert field not in schema.__required_keys__


@pytest.mark.parametrize("method,field,base", [
    ("create_invoice", "clientInvoiceId", {"priceCurrency": "USDT", "priceAmount": "1"}),
    ("create_cheque", "clientChequeId", {"asset": "USDT", "amount": "1"}),
    ("create_personal_cheque", "clientChequeId", {"asset": "USDT", "amount": "1", "target": "123", "targetType": "telegram_user_id"}),
    ("create_multi_cheque", "clientChequeId", {"asset": "USDT", "amountPerUser": "1", "users": 2}),
    ("create_payout", "clientPayoutId", {"asset": "USDT", "amount": "1", "target": "123", "targetType": "telegram_user_id"}),
    ("create_withdrawal", "clientWithdrawalId", {"asset": "USDT", "amount": "1", "network": "TON", "address": "synthetic-address"}),
    ("create_swap", "clientOrderId", {"fromAsset": "USDT", "toAsset": "TON", "amount": "1"}),
])
def test_explicit_creation_ids(endpoint, method, field, base):
    calls, run = endpoint
    for value in ("", " ", None, 123, False, [], {"x": "y"}):
        with pytest.raises(ValueError):
            run(method, {**base, field: value})
    assert not calls
    payload = {**base, field: "stable-id"}
    run(method, payload)
    assert calls[-1][2]["json"] == payload


def test_mass_payout_explicit_client_id_and_metadata(endpoint):
    calls, run = endpoint
    row = {"target": "123", "targetType": "telegram_user_id", "amount": "1"}
    for value in ("", " ", None, 123, False, [], {"x": "y"}):
        with pytest.raises(ValueError):
            run("create_mass_payouts", {"asset": "USDT", "payouts": [{**row, "clientPayoutId": value}]})
    assert not calls
    row["callback"] = {"payload": {"clientPayoutId": " ", "clientInvoiceId": 2}}
    for item in (row, {**row, "clientPayoutId": "stable-id"}):
        payload = {"asset": "USDT", "payouts": [item]}
        run("create_mass_payouts", payload)
        assert calls[-1][2]["json"] == payload
