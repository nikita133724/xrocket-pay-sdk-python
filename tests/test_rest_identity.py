"""Offline regression checks for REST response ambiguity and batch identity."""
from __future__ import annotations

import asyncio
from collections.abc import Callable

import httpx
import pytest

from xrocket_pay import APIError, AsyncXRocketPay, ProtocolError, XRocketPay


def run_case(variant: str, handler: Callable, sync: Callable, asynchronous: Callable):
    """Exercise both public clients without a network or real credentials."""
    if variant == "sync":
        with XRocketPay("fixture-only", transport=httpx.MockTransport(handler)) as client:
            return sync(client)

    async def run():
        async with AsyncXRocketPay("fixture-only", transport=httpx.MockTransport(handler)) as client:
            return await asynchronous(client)
    return asyncio.run(run())


def batch(*ids: str | None):
    payouts = []
    for i, identifier in enumerate(ids, 1):
        row = {"target": str(i), "targetType": "telegram_user_id", "amount": "1"}
        if identifier is not None:
            row["clientPayoutId"] = identifier
        payouts.append(row)
    return {"asset": "TRX", "payouts": payouts}


def invoke_batch(variant, handler, body):
    return run_case(variant, handler, lambda client: client.create_mass_payouts(body),
                    lambda client: client.create_mass_payouts(body))


def outcomes(ids, provider_ids):
    result = []
    for identifier, provider in zip(ids, provider_ids):
        row = {"payoutId": provider, "status": "pending", "target": "resolved-user",
               "targetType": "user_id", "asset": "TRX", "amount": "1"}
        if identifier is not None:
            row["clientPayoutId"] = identifier
        result.append(row)
    return {"successPayouts": result, "errorPayouts": []}


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_duplicate_batch_client_id_is_rejected_before_io(variant):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(201, json=outcomes(["order-a", "order-a"], ["p1", "p2"]))

    with pytest.raises(ValueError):
        invoke_batch(variant, handler, batch("order-a", "order-a"))
    assert not calls


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_duplicate_provider_batch_id_is_ambiguous_without_replay(variant):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(201, json=outcomes(["a", "b"], ["provider-id", "provider-id"]))

    with pytest.raises(ProtocolError) as err:
        invoke_batch(variant, handler, batch("a", "b"))
    assert err.value.ambiguous
    assert len(calls) == 1


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_distinct_batch_outcomes_with_optional_client_ids(variant):
    calls = []
    result = outcomes([None, None, "a"], ["p1", "p2", "p3"])

    def handler(request):
        calls.append(request)
        return httpx.Response(201, json=result)

    assert invoke_batch(variant, handler, batch(None, None, "a")) == result
    assert len(calls) == 1


@pytest.mark.parametrize("variant", ["sync", "async"])
@pytest.mark.parametrize("content", [
    b'{"id":"invoice-1","status":"active","status":"paid"}',
    b'{"id":"invoice-1","status":"active","metadata":{"amount":"1","amount":"2"}}',
])
def test_duplicate_rest_object_keys_are_rejected_after_write(variant, content):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(201, content=content)

    body = {"priceCurrency": "USDT", "priceAmount": "1"}
    with pytest.raises(ProtocolError) as err:
        run_case(variant, handler, lambda client: client.create_invoice(body),
                 lambda client: client.create_invoice(body))
    assert err.value.ambiguous
    assert len(calls) == 1


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_duplicate_rest_keys_are_rejected_on_read(variant):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, content=b'{"id":"invoice-1","status":"active","status":"paid"}')

    with pytest.raises(ProtocolError) as err:
        run_case(variant, handler, lambda client: client.get_invoice(invoice_id="invoice-1"),
                 lambda client: client.get_invoice(invoice_id="invoice-1"))
    assert not err.value.ambiguous
    assert len(calls) == 1


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_duplicate_keys_in_error_keep_status_and_retry_after(variant):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(429, headers={"Retry-After": "9"},
                              content=b'{"type":"a","info":{"detail":"one","detail":"two"}}')

    body = {"priceCurrency": "USDT", "priceAmount": "1"}
    with pytest.raises(APIError) as err:
        run_case(variant, handler, lambda client: client.create_invoice(body),
                 lambda client: client.create_invoice(body))
    assert err.value.status_code == 429
    assert err.value.retry_after == 9
    assert err.value.ambiguous
    assert err.value.info is None
    assert len(calls) == 1


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_same_keys_in_distinct_nested_objects_are_accepted(variant):
    data = {"id": "invoice-1", "status": "active", "a": {"status": "one"}, "b": {"status": "two"}}

    def handler(request):
        return httpx.Response(200, json=data)

    assert run_case(variant, handler, lambda client: client.get_invoice(invoice_id="invoice-1"),
                    lambda client: client.get_invoice(invoice_id="invoice-1")) == data


def success_row(client_id=None, **changes):
    row = {"payoutId": "p1", "status": "future-status", "target": "resolved-xrocket-user",
           "targetType": "user_id", "asset": "TRX", "amount": "1"}
    if client_id is not None:
        row["clientPayoutId"] = client_id
    row.update(changes)
    return row


def error_row(client_id=None, **changes):
    row = {"target": "2", "targetType": "telegram_user_id", "amount": "2",
           "reason": {"type": "future-type", "title": "Rejected", "kind": "future-kind",
                      "status": 400, "detail": "", "instance": ""}}
    if client_id is not None:
        row["clientPayoutId"] = client_id
    row.update(changes)
    return row


def result_rows(**changes):
    result = {"successPayouts": [success_row("a")], "errorPayouts": [error_row("b")]}
    result.update(changes)
    return result


def two_intents():
    body = batch("a", "b")
    body["payouts"][1]["amount"] = "2"
    return body


def assert_ambiguous_batch(variant, body, result):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(201, json=result)

    with pytest.raises(ProtocolError) as err:
        invoke_batch(variant, handler, body)
    assert err.value.ambiguous
    assert len(calls) == 1


@pytest.mark.parametrize("variant", ["sync", "async"])
@pytest.mark.parametrize("field", ["payoutId", "status", "target", "targetType", "asset", "amount"])
def test_mass_payout_success_requires_authoritative_schema_fields(variant, field):
    success = success_row("a")
    del success[field]
    assert_ambiguous_batch(variant, two_intents(), result_rows(successPayouts=[success]))


@pytest.mark.parametrize("variant", ["sync", "async"])
@pytest.mark.parametrize("changes", [
    {"amount": "1.000000000000000001"}, {"amount": 1}, {"amount": "NaN"},
    {"asset": "USDT"}, {"targetType": "telegram_user_id"}, {"target": ""},
])
def test_mass_payout_rejects_mismatched_asset_amount_or_invalid_resolved_target(variant, changes):
    assert_ambiguous_batch(variant, two_intents(),
                           result_rows(successPayouts=[success_row("a", **changes)]))


@pytest.mark.parametrize("variant", ["sync", "async"])
@pytest.mark.parametrize("changes", [
    {"target": "another-original-user"}, {"targetType": "user_id"}, {"amount": "2.000000000000000001"},
    {"amount": "not-money"}, {"amount": -2},
])
def test_mass_payout_error_must_match_original_intent(variant, changes):
    assert_ambiguous_batch(variant, two_intents(),
                           result_rows(errorPayouts=[error_row("b", **changes)]))


@pytest.mark.parametrize("variant", ["sync", "async"])
@pytest.mark.parametrize("include_ids", [True, False])
def test_mixed_mass_payout_preserves_actual_wire_status_and_resolved_id(variant, include_ids):
    result = {"successPayouts": [success_row("a" if include_ids else None, amount="1.000")],
              "errorPayouts": [error_row("b" if include_ids else None, amount="2.00")]}
    # The success target is an internal xRocket identifier, not the input Telegram ID.
    assert invoke_batch(variant, lambda _: httpx.Response(201, json=result), two_intents()) == result


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_missing_client_ids_do_not_allow_unmatched_amounts(variant):
    result = {"successPayouts": [success_row(amount="2")], "errorPayouts": [error_row(amount="2")]}
    assert_ambiguous_batch(variant, two_intents(), result)


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_missing_client_ids_do_not_allow_wrong_error_target(variant):
    result = {"successPayouts": [success_row()], "errorPayouts": [error_row(target="other-user")]}
    assert_ambiguous_batch(variant, two_intents(), result)


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_unknown_echoed_client_id_is_not_an_identity_proof(variant):
    result = {"successPayouts": [success_row("not-requested")], "errorPayouts": []}
    assert_ambiguous_batch(variant, batch(None), result)


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_unidentified_successes_match_amount_multiset_after_identified_outcomes(variant):
    body = batch(None, "b", None)
    body["payouts"][1]["amount"] = "3"
    body["payouts"][2]["amount"] = "2"
    result = {
        "successPayouts": [success_row(payoutId="p2", amount="2"),
                           success_row(payoutId="p1", amount="1.0")],
        "errorPayouts": [error_row("b", amount="3")],
    }
    assert invoke_batch(variant, lambda _: httpx.Response(201, json=result), body) == result
