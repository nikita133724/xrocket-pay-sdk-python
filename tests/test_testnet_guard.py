"""Offline guards for the testnet harness / Офлайн-тесты защитных ограничений."""
import asyncio
from collections import Counter

import httpx
import pytest

from tools.testnet_readonly import (
    GuardError, GuardTransport, AsyncGuardTransport, Settings,
    build_checks, load_settings, run_checks, run_checks_async,
)

HOST = "https://pay.api.testnet.xrocket.exchange"


@pytest.mark.parametrize("url", [
    "https://pay.api.xrocket.exchange/health",
    "http://pay.api.testnet.xrocket.exchange/health",
    "https://pay.api.testnet.xrocket.exchange.evil.example/health",
    "https://pay.api.testnet.xrocket.exchange:8443/health",
    "https://evil@pay.api.testnet.xrocket.exchange/health",
    "https://pay.api.testnet.xrocket.exchange/health#fragment",
])
def test_guard_rejects_noncanonical_hosts_before_transport(url):
    calls = []
    transport = GuardTransport(httpx.MockTransport(lambda req: calls.append(req)), Settings())
    try:
        with httpx.Client(transport=transport, follow_redirects=False) as client:
            with pytest.raises(GuardError):
                client.get(url)
        assert not calls
    finally:
        transport.close()


@pytest.mark.parametrize(("method", "path"), [
    ("POST", "/api/v1/payouts"),
    ("POST", "/api/v1/mass-payouts"),
    ("POST", "/api/v1/withdrawals"),
    ("POST", "/api/v1/withdrawal-link"),
    ("POST", "/api/v1/invoices"),
    ("DELETE", "/api/v1/invoice"),
    ("POST", "/api/v1/cheques"),
    ("DELETE", "/api/v1/cheques"),
    ("PUT", "/api/v1/personal-cheques"),
    ("POST", "/api/v1/multi-cheques"),
    ("POST", "/api/v1/swap"),
    ("POST", "/api/v1/invoices/payments/address"),
    ("POST", "/api/v1/swap/estimate"),
    ("GET", "/api/v1/unknown"),
])
def test_guard_blocks_mutation_and_unknown_paths_even_with_credentials(method, path):
    calls = []
    transport = GuardTransport(httpx.MockTransport(lambda req: calls.append(req)),
                               Settings(authenticated=True, token="fixture-token"))
    with httpx.Client(transport=transport) as client:
        with pytest.raises(GuardError):
            client.request(method, HOST + path)
    assert not calls


def test_public_transport_permits_public_read_blocks_private_and_public_auth():
    calls = []
    def handler(req):
        calls.append(req)
        return httpx.Response(200, json={"status": "ok"})
    with httpx.Client(transport=GuardTransport(httpx.MockTransport(handler), Settings())) as client:
        assert client.get(HOST + "/health").status_code == 200
        with pytest.raises(GuardError):
            client.get(HOST + "/api/v1/balances")
        with pytest.raises(GuardError):
            client.get(HOST + "/health", headers={"Authorization": "Bearer fixture-token"})
    assert len(calls) == 1


def test_redirect_cannot_send_secret_or_follow_unapproved_path():
    calls = []
    def handler(req):
        calls.append(req)
        return httpx.Response(302, headers={"Location": "https://pay.api.xrocket.exchange/health"})
    with httpx.Client(transport=GuardTransport(httpx.MockTransport(handler), Settings()),
                      follow_redirects=True) as client:
        with pytest.raises(GuardError):
            client.get(HOST + "/health")
    assert len(calls) == 1


def test_dynamic_swap_id_requires_exact_fixture():
    settings = Settings(authenticated=True, token="fixture-token", fixtures={"swap": "abc-123"})
    transport = GuardTransport(httpx.MockTransport(lambda req: httpx.Response(200)), settings)
    with httpx.Client(transport=transport) as client:
        assert client.get(HOST + "/api/v1/swap/abc-123").status_code == 200
        with pytest.raises(GuardError):
            client.get(HOST + "/api/v1/swap/other")
        with pytest.raises(GuardError):
            client.get(HOST + "/api/v1/swap/abc-123/extra")


def test_only_opted_in_estimate_passes_async_transport():
    calls = []
    async def handler(req):
        calls.append(req)
        return httpx.Response(201, json={"fromAsset": "USDT"})
    settings = Settings(authenticated=True, token="fixture-token", quote=True,
                        swap_from="USDT", swap_to="TON", amount="1.25")
    async def check():
        async with httpx.AsyncClient(
            transport=AsyncGuardTransport(httpx.MockTransport(handler), settings)
        ) as client:
            assert (await client.post(HOST + "/api/v1/swap/estimate",
                json={"fromAsset": "USDT", "toAsset": "TON", "amount": "1.25"})).status_code == 201
            with pytest.raises(GuardError):
                await client.post(HOST + "/api/v1/swap", json={"amount": "1"})
            with pytest.raises(GuardError):
                await client.post("https://pay.api.xrocket.exchange/api/v1/swap/estimate")
    asyncio.run(check())
    assert len(calls) == 1


def test_env_load_only_when_authenticated(tmp_path):
    path = tmp_path / "synthetic.env"
    path.write_text("XROCKET_TESTNET_TOKEN='mock-token'\nXROCKET_TESTNET_SWAP_ID=abc\n")
    public = load_settings(authenticated=False, quote=False, environ={}, env_path=path)
    assert public.token is None and public.fixtures == {}
    private = load_settings(authenticated=True, quote=False,
                            environ={"XROCKET_TESTNET_TOKEN": "override"}, env_path=path)
    assert private.token == "override" and private.fixtures["swap"] == "abc"
    assert "override" not in repr(private)
    assert "abc" not in repr(private)


def test_quote_requires_auth_and_exactly_one_positive_decimal_amount(tmp_path):
    env_file = tmp_path / "missing"
    with pytest.raises(ValueError):
        load_settings(authenticated=False, quote=True, environ={}, env_path=env_file)
    env = {"XROCKET_TESTNET_SWAP_FROM_ASSET": "USDT", "XROCKET_TESTNET_SWAP_TO_ASSET": "TON"}
    for invalid in (
        {}, {"XROCKET_TESTNET_SWAP_AMOUNT": "-1"},
        {"XROCKET_TESTNET_SWAP_AMOUNT": "NaN"},
        {"XROCKET_TESTNET_SWAP_AMOUNT": "1", "XROCKET_TESTNET_SWAP_RECEIVE_AMOUNT": "2"},
    ):
        with pytest.raises(ValueError):
            load_settings(authenticated=True, quote=True, environ=env | invalid, env_path=env_file)


def test_plan_has_all_safe_operations_and_no_autodiscovered_lookups():
    public = build_checks(Settings())
    assert len(public) == 25
    assert {c.name for c in public if c.skip_reason is None} == {
        "health", "list_currencies", "get_rates"}
    private = build_checks(Settings(authenticated=True, token="fixture-token"))
    checks = {c.name: c for c in private}
    assert checks["list_invoices"].kwargs == {"limit": 1}
    assert checks["get_invoice"].skip_reason
    assert checks["list_invoice_payments"].skip_reason
    assert checks["get_swap"].skip_reason
    assert checks["estimate_swap"].skip_reason
    assert not checks["get_balances"].skip_reason


def test_run_results_not_leaking_exception_or_response(capsys):
    class Stub:
        def health(self):
            return {"status": "ok", "secret": "DO-NOT-PRINT"}
        def list_currencies(self):
            raise RuntimeError("PRIVATE-TOKEN-DO-NOT-PRINT")
        def get_rates(self):
            return []
    counts = run_checks(Stub(), build_checks(Settings()))
    output = capsys.readouterr().out
    assert counts == Counter({"PASS": 2, "FAIL": 1, "SKIP": 22})
    assert "DO-NOT-PRINT" not in output
    assert "FAIL list_currencies" in output


def test_async_run_reports_same_without_private_access(capsys):
    class AsyncStub:
        async def health(self): return {"status": "ok"}
        async def list_currencies(self): return []
        async def get_rates(self): return []
    counts = asyncio.run(run_checks_async(AsyncStub(), build_checks(Settings())))
    assert counts == Counter({"PASS": 3, "SKIP": 22})
    assert "FAIL" not in capsys.readouterr().out


@pytest.mark.parametrize("mode", ["sync", "async"])
def test_full_sdk_plan_with_mock_server(mode, capsys):
    from xrocket_pay import XRocketPay, AsyncXRocketPay

    # Synthetic endpoints independently derived from official testnet schema.
    settings = Settings(
        authenticated=True, token="fixture-secret-token",
        fixtures={name: "fixture-" + name for name in (
            "invoice", "cheque", "personal_cheque", "multi_cheque",
            "payout", "withdrawal", "swap",
        )},
        asset="TON", network="TON", swap_from="TON", swap_to="USDT",
        quote=True, amount="1.25",
    )
    page = {"items": [], "pagination": {"total": 0, "next": None}}
    expected = {
        ("GET", "/health"): {"status": "ok"},
        ("GET", "/api/v1/currencies"): [{"code": "TON", "title": "Toncoin",
                                        "kind": "crypto", "networks": []}],
        ("GET", "/api/v1/rates"): [{"currency": "TON", "rate": "1"}],
        ("GET", "/api/v1/app-info"): {"id": "test-app", "name": "test", "feePercents": 0},
        ("GET", "/api/v1/balances"): {"balances": []},
        ("GET", "/api/v1/invoices"): page,
        ("GET", "/api/v1/invoice"): {"id": "fixture-invoice", "priceCurrency": "TON", "status": "active"},
        ("GET", "/api/v1/invoice/payments"): page,
        ("GET", "/api/v1/cheques"): page,
        ("GET", "/api/v1/cheque"): {"chequeId": "fixture-cheque", "asset": "TON", "links": [], "deleted": False},
        ("GET", "/api/v1/personal-cheques"): page,
        ("GET", "/api/v1/personal-cheque"): {"chequeId": "fixture-personal_cheque", "asset": "TON",
                                             "amount": "1", "state": "active"},
        ("GET", "/api/v1/multi-cheques"): page,
        ("GET", "/api/v1/multi-cheque"): {"chequeId": "fixture-multi_cheque", "asset": "TON",
                                          "amount": "1", "users": 1, "state": "active"},
        ("GET", "/api/v1/payouts"): page,
        ("GET", "/api/v1/payout"): {"payoutId": "fixture-payout", "asset": "TON", "amount": "1", "status": "finished"},
        ("GET", "/api/v1/withdrawals"): page,
        ("GET", "/api/v1/withdrawal"): {"withdrawalId": "fixture-withdrawal", "asset": "TON", "network": "TON"},
        ("GET", "/api/v1/withdrawal-quotas"): {"withdrawMinSize": "0.1", "withdrawFee": "0.01",
                                                "withdrawFeeAsset": "TON", "precision": 9},
        ("GET", "/api/v1/swaps"): page,
        ("GET", "/api/v1/swap/fixture-swap"): {"id": "fixture-swap", "status": "completed",
                                               "fromAsset": "TON", "toAsset": "USDT"},
        ("GET", "/api/v1/swap/assets-in"): {"items": []},
        ("GET", "/api/v1/swap/assets-out"): {"items": []},
        ("GET", "/api/v1/swap/params"): {"assetIn": {"code": "TON"}, "assetOut": {"code": "USDT"},
                                         "params": {"minAmount": "0.1", "maxAmount": "10"}},
        ("POST", "/api/v1/swap/estimate"): {"fromAsset": "TON", "toAsset": "USDT",
                                            "fromAmount": "1.25", "toAmount": "1", "rate": "0.8"},
    }
    calls = []
    def handler(req):
        calls.append((req.method, req.url.path))
        if req.url.path in ("/health", "/api/v1/rates", "/api/v1/currencies"):
            assert "Authorization" not in req.headers
        else:
            assert req.headers["Authorization"] == "Bearer fixture-secret-token"
        assert req.url.host == "pay.api.testnet.xrocket.exchange"
        return httpx.Response(200, json=expected[(req.method, req.url.path)])

    if mode == "sync":
        with XRocketPay(settings.token, environment="testnet",
                        transport=GuardTransport(httpx.MockTransport(handler), settings),
                        max_read_retries=0) as client:
            counts = run_checks(client, build_checks(settings))
    else:
        async def run():
            async with AsyncXRocketPay(settings.token, environment="testnet",
                                      transport=AsyncGuardTransport(httpx.MockTransport(handler), settings),
                                      max_read_retries=0) as client:
                return await run_checks_async(client, build_checks(settings))
        counts = asyncio.run(run())
    assert counts == Counter({"PASS": 25})
    assert Counter(calls) == Counter(expected.keys())
    output = capsys.readouterr().out
    assert "fixture-secret-token" not in output
    assert "fixture-invoice" not in output
