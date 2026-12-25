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
        return httpx.Response(200, json={"fixture": True})
    cfg = ClientConfig(token="synthetic-token", environment=environment, timeout=7.25,
                       max_read_retries=0, max_response_bytes=1000)
    with cfg.create_sync(transport=httpx.MockTransport(handler)) as cli:
        assert isinstance(cli, XRocketPay) and cli.environment == environment and not seen
        assert cli.get_balances() == {"fixture": True}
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
        return httpx.Response(200, json={})
    cnf1 = ClientConfig("fixture-token-1")
    cnf2 = ClientConfig("fixture-token-2", environment="production")
    with cnf1.create_sync(transport=httpx.MockTransport(handler)) as c1:
        with cnf2.create_sync(transport=httpx.MockTransport(handler)) as c2:
            c2.get_balances()
            c1.get_balances()
    assert seen == [
        ("pay.api.xrocket.exchange", "Bearer fixture-token-2"),
        ("pay.api.testnet.xrocket.exchange", "Bearer fixture-token-1"),
    ]
