"""Offline contract regression: independent response identity variants."""
from __future__ import annotations

import asyncio
import httpx
import pytest

from xrocket_pay import APIError, AsyncXRocketPay, ProtocolError, XRocketPay


def call(variant, handler, method, *args, **kwargs):
    if variant == "sync":
        with XRocketPay("fixture-only", transport=httpx.MockTransport(handler)) as client:
            return getattr(client, method)(*args, **kwargs)
    async def run():
        async with AsyncXRocketPay("fixture-only", transport=httpx.MockTransport(handler)) as client:
            return await getattr(client, method)(*args, **kwargs)
    return asyncio.run(run())


def reject(variant, method, result, *args, expected_ambiguous=True, **kwargs):
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(200 if request.method == "GET" else 201, json=result)
    with pytest.raises(ProtocolError) as err:
        call(variant, handler, method, *args, **kwargs)
    assert err.value.ambiguous is expected_ambiguous
    assert len(calls) == 1


def single():
    return {"target": "123", "targetType": "telegram_user_id", "amount": "1",
            "asset": "TRX", "clientPayoutId": "p1"}


def payout_response(**changes):
    result = {"payoutId": "remote-p1", "target": "123", "targetType": "telegram_user_id",
              "asset": "TRX", "amount": "1.00", "status": "finished", "clientPayoutId": "p1"}
    result.update(changes)
    return result


@pytest.mark.parametrize("variant", ["sync", "async"])
@pytest.mark.parametrize("result", [
    payout_response(),
    payout_response(target="opaque-resolved", targetType="user_id"),
    {k: v for k, v in payout_response().items() if k != "clientPayoutId"},
])
def test_single_payout_accepts_exact_telegram_target_or_opaque_resolved_id(variant, result):
    assert call(variant, lambda _: httpx.Response(201, json=result), "create_payout", single()) == result


@pytest.mark.parametrize("variant", ["sync", "async"])
@pytest.mark.parametrize("result", [
    payout_response(target="124"),
    payout_response(targetType="telegram_username"),
    payout_response(target="123", clientPayoutId="different-payout"),
])
def test_single_payout_echoed_identity_mismatch_remains_ambiguous(variant, result):
    reject(variant, "create_payout", result, single())


def batch():
    return {"asset": "TRX", "payouts": [
        {"target": "123", "targetType": "telegram_user_id", "amount": "1", "clientPayoutId": "p1"},
        {"target": "124", "targetType": "telegram_user_id", "amount": "1", "clientPayoutId": "p2"},
        {"target": "125", "targetType": "telegram_user_id", "amount": "2", "clientPayoutId": "p3"},
    ]}


def batch_result():
    return {"successPayouts": [
        payout_response(target="123"),
        payout_response(payoutId="remote-p2", target="opaque-resolved", targetType="user_id",
                        clientPayoutId="p2"),
    ], "errorPayouts": [
        {"target": "125", "targetType": "telegram_user_id", "amount": "2", "clientPayoutId": "p3",
         "reason": {"type": "/api/problems/test", "title": "Rejected", "kind": "validation",
                    "status": 400, "detail": "", "instance": ""}}
    ]}


@pytest.mark.parametrize("variant", ["sync", "async"])
@pytest.mark.parametrize("with_ids", [True, False])
def test_mixed_batch_telegram_echo_and_resolved_id_bijection(variant, with_ids):
    result = batch_result()
    if not with_ids:
        for item in result["successPayouts"] + result["errorPayouts"]:
            item.pop("clientPayoutId")
    # Reverse the order; correspondence must not assume result order.
    result["successPayouts"].reverse()
    assert call(variant, lambda _: httpx.Response(201, json=result), "create_mass_payouts", batch()) == result


@pytest.mark.parametrize("variant", ["sync", "async"])
@pytest.mark.parametrize("with_ids", [True, False])
def test_mixed_batch_incorrect_telegram_target_even_equal_amount_rejected(variant, with_ids):
    result = batch_result()
    result["successPayouts"][0]["target"] = "999"
    if not with_ids:
        for item in result["successPayouts"] + result["errorPayouts"]:
            item.pop("clientPayoutId")
    reject(variant, "create_mass_payouts", result, batch())


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_batch_id_omissions_cannot_spend_same_telegram_match_twice(variant):
    result = batch_result()
    result["successPayouts"][1] = {
        **result["successPayouts"][0], "payoutId": "remote-p2",
    }
    for item in result["successPayouts"] + result["errorPayouts"]:
        item.pop("clientPayoutId")
    reject(variant, "create_mass_payouts", result, batch())


def create_invoice_case(open_=False):
    field = "minPayment" if open_ else "priceAmount"
    return (
        {"priceCurrency": "USDT", field: "1.25", "clientInvoiceId": "o1"},
        {"id": "i1", "status": "active", "priceCurrency": "USDT", field: "1.250"},
    )


@pytest.mark.parametrize("variant", ["sync", "async"])
@pytest.mark.parametrize("open_", [False, True])
def test_invoice_creation_preserves_fixed_or_open_exact_amount(variant, open_):
    body, result = create_invoice_case(open_)
    assert call(variant, lambda _: httpx.Response(201, json=result), "create_invoice", body) == result


@pytest.mark.parametrize("variant", ["sync", "async"])
@pytest.mark.parametrize("changes", [
    {"priceCurrency": "TRX"}, {"priceAmount": "1.25000000000001"},
    {"priceAmount": None, "minPayment": "1.25"}, {"clientInvoiceId": "other-id"},
])
def test_invoice_creation_rejects_mismatched_response(variant, changes):
    body, result = create_invoice_case()
    reject(variant, "create_invoice", dict(result, **changes), body)


def personal_case():
    return (
        {"asset": "TRX", "amount": "1", "clientChequeId": "pc1",
         "target": "123", "targetType": "telegram_user_id"},
        {"chequeId": "c1", "asset": "TRX", "amount": "1.00", "state": "active",
         "target": "123", "targetType": "telegram_user_id", "clientChequeId": "pc1"},
    )


@pytest.mark.parametrize("variant", ["sync", "async"])
@pytest.mark.parametrize("changes", [
    {"asset": "USDT"}, {"amount": "1.0000000001"}, {"target": "124"},
    {"targetType": "user_id"}, {"clientChequeId": "other-cheque"},
])
def test_personal_cheque_rejects_wrong_echo(variant, changes):
    body, result = personal_case()
    reject(variant, "create_personal_cheque", dict(result, **changes), body)


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_personal_cheque_optional_target_echo_and_deprecated_amount_omission(variant):
    body, result = personal_case()
    for key in ("target", "targetType", "clientChequeId"):
        result.pop(key)
    assert call(variant, lambda _: httpx.Response(201, json=result), "create_personal_cheque", body) == result
    legacy = {"chequeId": "legacy", "asset": "TRX"}
    assert call(variant, lambda _: httpx.Response(201, json=legacy), "create_cheque",
                {"asset": "TRX", "amount": "1"}) == legacy


def multi_case():
    return (
        {"asset": "USDT", "amountPerUser": "0.1", "users": 3, "clientChequeId": "mc1"},
        {"chequeId": "m1", "state": "active", "asset": "USDT",
         "amountPerUser": "0.10", "users": 3, "amount": "0.300"},
    )


@pytest.mark.parametrize("variant", ["sync", "async"])
@pytest.mark.parametrize("changes", [
    {"asset": "TRX"}, {"amountPerUser": "0.11"}, {"users": 2}, {"amount": "0.31"}
])
def test_multi_cheque_creation_matches_requested_distribution(variant, changes):
    body, result = multi_case()
    reject(variant, "create_multi_cheque", dict(result, **changes), body)


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_multi_cheque_creation_accepts_exact_decimal_distribution(variant):
    body, result = multi_case()
    assert call(variant, lambda _: httpx.Response(201, json=result), "create_multi_cheque", body) == result


def address_case(**changes):
    return {"address": "fixture-address", "payCurrency": "USDT", "payNetwork": "TON",
            "expiresAt": "2026-12-26T00:00:00Z", **changes}


@pytest.mark.parametrize("variant", ["sync", "async"])
@pytest.mark.parametrize("changes", [
    {"payNetwork": "TRX"}, {"expiresAt": "not-a-date"}, {"expiresAt": "2026-12-26"},
    {"payCurrency": None}, {"minAmount": "-1"}, {"minAmount": "NaN"},
])
def test_raw_invoice_address_rejects_malformed_or_wrong_network(variant, changes):
    reject(variant, "create_invoice_payment_address", address_case(**changes),
           {"payNetwork": "TON"}, invoice_id="invoice-1")


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_raw_invoice_address_valid_with_optional_minimum(variant):
    result = address_case()
    assert call(variant, lambda _: httpx.Response(201, json=result), "create_invoice_payment_address",
                {"payNetwork": "TON"}, invoice_id="invoice-1") == result


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_withdrawal_comment_echo_mismatch_is_ambiguous(variant):
    body = {"network": "TON", "address": "fixture-address", "asset": "GRAM", "amount": "1",
            "clientWithdrawalId": "w1", "comment": "one"}
    result = {"withdrawalId": "w2", "network": "TON", "address": "fixture-address",
              "asset": "GRAM", "amount": "1.00", "comment": "two"}
    reject(variant, "create_withdrawal", result, body)


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_scientific_swap_rate_is_accepted_but_amount_mismatch_not_accepted(variant):
    body = {"fromAsset": "USDT", "toAsset": "GRAM", "amount": "1", "clientOrderId": "s1"}
    result = {"id": "s2", "fromAsset": "USDT", "toAsset": "GRAM", "fromAmount": "1",
              "toAmount": "0.00001", "rate": "1e-5", "clientOrderId": "s1", "status": "pending"}
    assert call(variant, lambda _: httpx.Response(201, json=result), "create_swap", body) == result
    estimate_body = {k: v for k, v in body.items() if k != "clientOrderId"}
    estimate = {k: v for k, v in result.items() if k not in {"id", "status", "clientOrderId"}}
    assert call(variant, lambda _: httpx.Response(201, json=estimate), "estimate_swap", estimate_body) == estimate
    reject(variant, "estimate_swap", dict(estimate, fromAmount="2"), estimate_body, expected_ambiguous=False)
    reject(variant, "estimate_swap", dict(estimate, rate="1e99999"), estimate_body, expected_ambiguous=False)


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_resource_get_and_update_match_provider_id_precedence(variant):
    reject(variant, "get_invoice", {"id": "other"}, invoice_id="wanted", expected_ambiguous=False)
    reject(variant, "get_swap", {"id": "another"}, "wanted", expected_ambiguous=False)
    reject(variant, "update_multi_cheque", {"chequeId": "other"}, {"description": "d"},
           cheque_id="wanted")
    result = {"chequeId": "wanted", "clientChequeId": "another-client"}
    assert call(variant, lambda _: httpx.Response(200, json=result), "get_multi_cheque",
                cheque_id="wanted", client_cheque_id="ignored-client") == result
    reject(variant, "get_payout", {"payoutId": "p1", "clientPayoutId": "other"},
           client_payout_id="wanted", expected_ambiguous=False)
    withdrawal = {"withdrawalId": "w1"}
    assert call(variant, lambda _: httpx.Response(200, json=withdrawal), "get_withdrawal",
                client_withdrawal_id="wanted") == withdrawal


@pytest.mark.parametrize("variant", ["sync", "async"])
@pytest.mark.parametrize("result", [{}, {"balances": {}}, {"balances": [1]}, {"balances": [{"asset": ""}]}])
def test_balances_reject_malformed_list(variant, result):
    reject(variant, "get_balances", result, expected_ambiguous=False)


@pytest.mark.parametrize("variant", ["sync", "async"])
@pytest.mark.parametrize("problem", [None, [], {}, {"type": None}, {"type": "/api/problems/test", "status": 200}])
def test_malformed_write_error_shape_has_unknown_outcome(variant, problem):
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(400, json=problem)
    with pytest.raises(APIError) as err:
        call(variant, handler, "create_payout", single())
    assert err.value.ambiguous
    assert len(calls) == 1
