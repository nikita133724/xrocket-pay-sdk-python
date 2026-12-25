"""Runtime type introspection is part of the public, py.typed SDK surface."""
from __future__ import annotations

import inspect
import pickle
from typing import get_type_hints

import pytest

import xrocket_pay as sdk


@pytest.mark.parametrize("name", [name for name in sdk.__all__ if inspect.isfunction(getattr(sdk, name))])
def test_exported_function_type_hints_resolve(name):
    function = getattr(sdk, name)
    hints = get_type_hints(function)
    # Client-taking helpers must resolve to the original public class object,
    # not a substitute protocol or a string that breaks schema generation.
    for field, raw in function.__annotations__.items():
        if raw == "XRocketPay":
            assert hints[field] is sdk.XRocketPay
        elif raw == "AsyncXRocketPay":
            assert hints[field] is sdk.AsyncXRocketPay


@pytest.mark.parametrize("member,field,expected", [
    (sdk.FiatPricer.__init__, "client", sdk.XRocketPay),
    (sdk.AsyncFiatPricer.__init__, "client", sdk.AsyncXRocketPay),
    (sdk.ClientConfig.create_sync, "return", sdk.XRocketPay),
    (sdk.ClientConfig.create_async, "return", sdk.AsyncXRocketPay),
])
def test_client_type_hints_on_methods(member, field, expected):
    assert get_type_hints(member)[field] is expected


def test_client_import_and_pickle_names_unchanged():
    from xrocket_pay import checkout, config, invoice_options, payouts, pricing, swaps, withdrawals

    for module in (checkout, config, invoice_options, payouts, pricing, swaps, withdrawals):
        assert module.XRocketPay is sdk.XRocketPay
        assert module.AsyncXRocketPay is sdk.AsyncXRocketPay

    for client in (sdk.XRocketPay, sdk.AsyncXRocketPay):
        assert client.__module__ == "xrocket_pay"
        assert client.__qualname__ == client.__name__
        assert pickle.loads(pickle.dumps(client)) is client
