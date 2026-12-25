"""Configuration tests with synthetic values and no network / Только фикстуры."""
import asyncio
import inspect
from dataclasses import FrozenInstanceError

import httpx
import pytest

from xrocket_pay import AsyncXRocketPay, XRocketPay
from xrocket_pay.config import ClientConfig


def test_defaults_match_both_raw_clients_and_no_implicit_environment(monkeypatch):
    monkeypatch.setenv("XROCKET_TOKEN", "unused-fixture")
    monkeypatch.setenv("XROCKET_ENVIRONMENT", "production")
    cfg = ClientConfig.from_mapping({})
    assert cfg.token is None
    assert cfg.environment == "testnet"
    for constructor in [XRocketPay, AsyncXRocketPay]:
        signature = inspect.signature(constructor)
        assert cfg.safe_dict() == {
            k: v.default for k, v in signature.parameters.items() if k not in ("token", "transport")
        }


def test_frozen_copies_mapping_and_excludes_token_from_diagnostics():
    data = {"token": "synthetic-secret", "timeout": 7.5}
    cfg = ClientConfig.from_mapping(data)
    data["token"] = "mutated"
    assert cfg.token == "synthetic-secret" and cfg.timeout == 7.5
    with pytest.raises(FrozenInstanceError):
        cfg.environment = "production"
    safe = cfg.safe_dict()
    assert "token" not in safe and cfg.token not in repr(cfg)
    assert cfg.token not in str(cfg)
    assert cfg.token not in repr(safe)
    safe["timeout"] = 1
    assert cfg.timeout == 7.5


@pytest.mark.parametrize("data", [
    {"token": "fixture secret"}, {"token": ""}, {"token": "ёж"},
    {"token": 18}, {"token": ["fixture"]},
    {"environment": None}, {"environment": ["synthetic"]},
    {"environment": "prod"}, {"environment": "https://example.invalid"},
    {"timeout": 0}, {"timeout": -1}, {"timeout": True}, {"timeout": "30"},
    {"timeout": float("inf")}, {"timeout": float("nan")}, {"timeout": 10**400},
    {"max_read_retries": -1}, {"max_read_retries": 9}, {"max_read_retries": False},
    {"max_read_retries": 2.0}, {"max_read_retries": "2"},
    {"max_response_bytes": 0}, {"max_response_bytes": 134217729},
    {"max_response_bytes": True}, {"max_response_bytes": 1024.0},
])
def test_both_constructors_reject_invalid_settings(data):
    with pytest.raises(ValueError) as err1:
        ClientConfig.from_mapping(data)
    with pytest.raises(ValueError) as err2:
        ClientConfig(**data)
    assert str(err1.value) == str(err2.value)


@pytest.mark.parametrize("data", [
    {"SECRET-IN-UNKNOWN-KEY": "secret-value"},
    {"token": "secret-value", "transport": None}, {"base_url": "https://example.invalid"},
    {"testnet_telegram_user_id": 37}, {3: "secret-value"}, None,
    [("token", "secret-value")],
])
def test_strict_mapping_rejects_unknown_fields_without_echo(data):
    with pytest.raises(ValueError) as err:
        ClientConfig.from_mapping(data)
    message = str(err.value)
    for private in ["secret-value", "SECRET-IN-UNKNOWN-KEY", "https://example.invalid"]:
        assert private not in message


def test_invalid_values_not_echoed_in_error():
    for field in ("token", "environment", "timeout", "max_read_retries", "max_response_bytes"):
        value = "secret-malformed fixture"
        with pytest.raises(ValueError) as err:
            ClientConfig.from_mapping({field: value})
        assert value not in str(err.value)


@pytest.mark.parametrize("environment,host", [
    ("testnet", "pay.api.testnet.xrocket.exchange"),
    ("production", "pay.api.xrocket.exchange"),
])
def test_sync_factory_explicit_transport_no_implicit_request(environment, host):
    seen = []
    def handler(req):
        seen.append(req)
        assert req.method == "GET" and req.url.host == host
        assert req.headers["Authorization"] == "Bearer synthetic-token"
        assert req.extensions["timeout"] == dict.fromkeys(("connect","read","write","pool"), 7.25)
        return httpx.Response(200, json={"balances": [], "fixture": True})
    cfg = ClientConfig(token="synthetic-token", environment=environment, timeout=7.25,
                       max_read_retries=0, max_response_bytes=1000)
    with cfg.create_sync(transport=httpx.MockTransport(handler)) as cli:
        assert isinstance(cli, XRocketPay) and cli.environment == environment and not seen
        assert cli.get_balances() == {"balances": [], "fixture": True}
    assert len(seen) == 1


def test_async_factory_and_no_token_on_public_route():
    async def exercise():
        seen = []
        def handler(req):
            seen.append(req)
            assert req.url.host == "pay.api.testnet.xrocket.exchange"
            assert "authorization" not in req.headers
            return httpx.Response(200, json={"status": "ok"})
        cfg = ClientConfig.from_mapping({"token": "unused-fixture"})
        async with cfg.create_async(transport=httpx.MockTransport(handler)) as cli:
            assert isinstance(cli, AsyncXRocketPay) and not seen
            assert await cli.health() == {"status": "ok"}
        assert len(seen) == 1
    asyncio.run(exercise())


def test_independent_configuration_and_clients():
    seen = []
    def handler(req):
        seen.append((req.url.host, req.headers["Authorization"]))
        return httpx.Response(200, json={"balances": []})
    cnf1 = ClientConfig("fixture-token-1")
    cnf2 = ClientConfig("fixture-token-2", environment="production")
    with cnf1.create_sync(transport=httpx.MockTransport(handler)) as c1:
        with cnf2.create_sync(transport=httpx.MockTransport(handler)) as c2:
            assert c2.get_balances() == {"balances": []}
            assert c1.get_balances() == {"balances": []}
    assert seen == [
        ("pay.api.xrocket.exchange", "Bearer fixture-token-2"),
        ("pay.api.testnet.xrocket.exchange", "Bearer fixture-token-1"),
    ]


def test_operation_timeout_names_cover_current_manifest():
    import json
    from importlib.resources import files
    from xrocket_pay._transport import _OPERATION_TIMEOUT_ROUTES
    operations = json.loads(files("xrocket_pay").joinpath("endpoint_manifest.json").read_text())["operations"]
    assert _OPERATION_TIMEOUT_ROUTES == {
        o["name"]: (o["method"], o["path"]) for o in operations
    }


@pytest.mark.parametrize("bad", [
    [], {"unknown-private-key": 1}, {"get_balances": 0}, {"get_balances": True},
    {"get_balances": -1}, {"get_balances": "5"}, {"get_balances": float("inf")},
    {"get_balances": float("nan")}, {"get_balances": 10**400},
    {7: 1}, {"get_balances": None}, {"GET /api/v1/balances": 4},
])
def test_bad_operation_timeout_settings_fail_closed(bad):
    for factory in (ClientConfig, XRocketPay, AsyncXRocketPay):
        with pytest.raises(ValueError) as err:
            factory(operation_timeouts=bad)
        assert "unknown-private-key" not in str(err.value)


def test_operation_config_frozen_snapshot_and_safe_dictionary():
    options={"get_balances": 2.5}
    cfg=ClientConfig.from_mapping({"operation_timeouts":options})
    options["get_balances"]=8
    assert cfg.operation_timeouts["get_balances"] == 2.5
    with pytest.raises(TypeError):
        cfg.operation_timeouts["get_balances"]=9
    exposed=cfg.safe_dict()
    exposed["operation_timeouts"]["get_balances"]=10
    assert cfg.operation_timeouts["get_balances"]==2.5


def _timeout_fixture(req, seen):
    names={
        ("GET","/health"): ("health", 30),
        ("GET","/api/v1/balances"): ("get_balances", 2.5),
        ("GET","/api/v1/invoices"): ("list_invoices", 4),
        ("POST","/api/v1/invoices"): ("create_invoice", 7),
        ("GET","/api/v1/swap/fixture"): ("get_swap", 6),
        ("GET","/api/v1/swap/params"): ("get_swap_params", 30),
    }
    op,timeout=names[(req.method,req.url.path)]
    seen.append(op)
    assert req.extensions["timeout"]==dict.fromkeys(("connect","read","write","pool"),timeout)
    if op=="health":
        data={"status":"ok"}
    elif op=="get_balances":
        data={"balances":[]}
    elif op=="list_invoices":
        data={"items":[],"pagination":{"next":None,"total":0}}
    elif op=="create_invoice":
        data={"id":"fixture","status":"active","priceCurrency":"USDT","priceAmount":"1"}
    elif op=="get_swap":
        data={"id":"fixture"}
    else:
        data={"fixture":True}
    return httpx.Response(200,json=data)


def test_operation_timeouts_distinct_http_methods_dynamic_route_and_default():
    seen=[]
    overrides={"get_balances":2.5,"list_invoices":4,"create_invoice":7,"get_swap":6}
    with XRocketPay("fixture",operation_timeouts=overrides,
                    transport=httpx.MockTransport(lambda r:_timeout_fixture(r,seen))) as c:
        overrides["get_balances"]=99
        c.health()
        c.get_balances()
        c.list_invoices()
        c.create_invoice({"priceCurrency":"USDT","priceAmount":"1"})
        c.get_swap("fixture")
        c.get_swap_params(asset_in="USDT", asset_out="BTC")
    assert len(seen)==6


def test_operation_timeouts_async_factory_match_and_sync_factory():
    seen=[]
    cfg=ClientConfig(operation_timeouts={"get_balances":2.5,"list_invoices":4,
                                        "create_invoice":7,"get_swap":6},token="fixture")
    async def exercise():
        async with cfg.create_async(transport=httpx.MockTransport(lambda r:_timeout_fixture(r,seen))) as cli:
            await cli.health()
            await cli.get_balances()
            await cli.list_invoices()
            await cli.create_invoice({"priceCurrency":"USDT","priceAmount":"1"})
            await cli.get_swap("fixture")
            await cli.get_swap_params(asset_in="USDT",asset_out="BTC")
    asyncio.run(exercise())
    with cfg.create_sync(transport=httpx.MockTransport(lambda r:_timeout_fixture(r,seen))) as cli:
        cli.get_balances()
    assert len(seen)==7


@pytest.mark.parametrize("is_async",[False,True])
def test_operation_timeout_does_not_retry_write(is_async):
    from xrocket_pay import TransportError
    seen=[]
    def handler(req):
        seen.append(req.method)
        assert req.extensions["timeout"]["read"]==3
        raise httpx.ReadTimeout("fixture",request=req)
    kwargs={"max_read_retries":8,"operation_timeouts":{"create_invoice":3},
            "transport":httpx.MockTransport(handler)}
    if is_async:
        async def exercise():
            async with AsyncXRocketPay("fixture",**kwargs) as c:
                with pytest.raises(TransportError) as e:
                    await c.create_invoice({"priceCurrency":"USDT","priceAmount":"1"})
                assert e.value.ambiguous
        asyncio.run(exercise())
    else:
        with XRocketPay("fixture",**kwargs) as c, pytest.raises(TransportError) as e:
            c.create_invoice({"priceCurrency":"USDT","priceAmount":"1"})
        assert e.value.ambiguous
    assert seen==["POST"]
