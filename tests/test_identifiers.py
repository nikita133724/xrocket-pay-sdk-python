"""Pure, offline ID contract tests / Локальные тесты идентификаторов."""
import inspect
import re

import pytest

from xrocket_pay import XRocketPay, AsyncXRocketPay
from xrocket_pay.identifiers import (
    client_id_field, client_id_lookup, client_id_payload, make_client_id, validate_client_id,
)


def make(reference="order-1", **changes):
    args = dict(namespace="merchant.app", operation="invoice", reference=reference,
                environment="testnet", prefix="checkout")
    return make_client_id(**(args | changes))


def test_deterministic_and_opaque():
    assert make() == make()
    # Version 1 format is durable; any accidental algorithm change breaks this vector.
    assert make() == "checkout-iv-wbjqgfxgavky4edurfku3cjfxlw2stw7"
    assert re.fullmatch(r"checkout-iv-[a-z2-7]{32}", make())
    assert "order-1" not in make()
    assert "merchant.app" not in make()


@pytest.mark.parametrize("changes", [
    {"namespace": "other.app"}, {"operation": "payout"},
    {"environment": "production"}, {"prefix": "custom"},
    {"reference": "Order-1"}, {"reference": "order-2"},
])
def test_domain_separation(changes):
    assert make(**changes) != make()


def test_aliases_share_provider_id_namespace():
    assert make(operation="payout") == make(operation="mass_payout_entry")
    assert make(operation="multi_cheque") == make(operation="deprecated_cheque")
    assert make(operation="personal_cheque") != make(operation="multi_cheque")


def test_long_reference_and_large_sample():
    assert len(make("x" * 4096, prefix="a" * 12)) == 48
    assert len({make(f"ref-{i}") for i in range(1000)}) == 1000


@pytest.mark.parametrize("value", ["", "a" * 51, " bad", "x/y", "x:y", "abc\n",
                                  "é", "a?b", True, None, 123])
def test_invalid_client_id(value):
    with pytest.raises(ValueError):
        validate_client_id(value)


def test_user_id_preserved():
    for value in ("A", "A" * 50, "Order-123.test_4~a"):
        assert validate_client_id(value) == value


@pytest.mark.parametrize("changes", [
    {"namespace": "Merchant"}, {"namespace": ""}, {"namespace": "x" * 129},
    {"operation": "unknown"}, {"operation": []}, {"reference": "а"},
    {"reference": "x" * 4097}, {"reference": "x y"}, {"reference": ""},
    {"reference": 3}, {"prefix": "UPPER"}, {"prefix": "a" * 13},
    {"environment": "prod"}, {"environment": None},
])
def test_invalid_components(changes):
    with pytest.raises(ValueError):
        make(**changes)


@pytest.mark.parametrize("kind,field,method,param", [
    ("invoice", "clientInvoiceId", "get_invoice", "client_invoice_id"),
    ("payout", "clientPayoutId", "get_payout", "client_payout_id"),
    ("mass_payout_entry", "clientPayoutId", "get_payout", "client_payout_id"),
    ("personal_cheque", "clientChequeId", "get_personal_cheque", "client_cheque_id"),
    ("multi_cheque", "clientChequeId", "get_multi_cheque", "client_cheque_id"),
    ("deprecated_cheque", "clientChequeId", "get_multi_cheque", "client_cheque_id"),
    ("withdrawal", "clientWithdrawalId", "get_withdrawal", "client_withdrawal_id"),
    ("swap", "clientOrderId", None, None),
])
def test_documented_mapping(kind, field, method, param):
    assert client_id_field(kind) == field
    assert client_id_payload(kind, "custom-1") == {field: "custom-1"}
    if method is None:
        with pytest.raises(ValueError):
            client_id_lookup(kind, "custom-1")
    else:
        assert client_id_lookup(kind, "custom-1") == (method, {param: "custom-1"})
        for client in (XRocketPay, AsyncXRocketPay):
            assert param in inspect.signature(getattr(client, method)).parameters
