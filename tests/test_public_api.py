"""Public import and end-to-end mocked API contract / Публичный интерфейс."""
from __future__ import annotations

import asyncio
import httpx
import pytest


def test_public_sync_health():
    from xrocket_pay import XRocketPay

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://pay.api.testnet.xrocket.exchange/health"
        assert "Authorization" not in request.headers
        return httpx.Response(200, json={"status": "ok"})

    with XRocketPay(transport=httpx.MockTransport(handler)) as client:
        assert client.health() == {"status": "ok"}


def test_public_async_health():
    from xrocket_pay import AsyncXRocketPay

    async def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://pay.api.testnet.xrocket.exchange/health"
        assert "Authorization" not in request.headers
        return httpx.Response(200, json={"status": "ok"})

    async def run():
        async with AsyncXRocketPay(transport=httpx.MockTransport(handler)) as client:
            assert await client.health() == {"status": "ok"}

    asyncio.run(run())


def test_package_exports():
    from xrocket_pay import APIError, AuthenticationError, ProtocolError, TransportError, WebhookVerificationError, verify_webhook

    assert issubclass(APIError, Exception)
    assert issubclass(AuthenticationError, Exception)
    assert issubclass(ProtocolError, Exception)
    assert issubclass(TransportError, Exception)
    assert issubclass(WebhookVerificationError, Exception)
    assert callable(verify_webhook)


def test_all_public_exports_and_reference_metadata():
    import xrocket_pay as sdk
    from importlib.resources import files
    import json
    assert len(sdk.__all__) == len(set(sdk.__all__))
    assert all(hasattr(sdk, name) for name in sdk.__all__)
    assert files("xrocket_pay").joinpath("py.typed").is_file()
    assert json.loads(files("xrocket_pay").joinpath("endpoint_manifest.json").read_text(encoding="utf-8"))
    for name in ("create_checkout", "verify_internal_payment", "attach_payment_address",
                 "verify_webhook_event", "quote_withdrawal", "make_client_id",
                 "iter_pages", "async_collect_items"):
        assert callable(getattr(sdk, name))
