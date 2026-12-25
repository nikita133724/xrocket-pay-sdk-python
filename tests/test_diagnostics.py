"""Offline diagnostics tests / Офлайн-тесты безопасных логов."""
from __future__ import annotations

import asyncio
import logging

import httpx
import pytest

from xrocket_pay import APIError, AsyncXRocketPay, ProtocolError, TransportError, XRocketPay


def call(variant, handler, sync, asynchronous, **options):
    if variant == "sync":
        with XRocketPay("fixture-secret-marker", transport=httpx.MockTransport(handler), **options) as client:
            return sync(client)

    async def run():
        async with AsyncXRocketPay("fixture-secret-marker", transport=httpx.MockTransport(handler), **options) as client:
            return await asynchronous(client)
    return asyncio.run(run())


def events(caplog):
    return [record for record in caplog.records if record.name == "xrocket_pay"]


def assert_safe(records):
    assert records
    for record in records:
        assert record.exc_info is None
        assert record.stack_info is None
        assert "marker" not in repr(record.__dict__)
        assert type(record.attempt) is int and record.attempt > 0
        assert type(record.retry) is bool
        assert record.duration_ms >= 0
        assert type(record.ambiguous) is bool


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_diagnostics_default_warning_level_is_silent(variant, caplog):
    with caplog.at_level(logging.WARNING, logger="xrocket_pay"):
        with pytest.raises(APIError):
            call(variant, lambda _: httpx.Response(403, json={"type": "x"}),
                 lambda c: c.create_invoice({"priceCurrency": "USDT", "priceAmount": "1"}),
                 lambda c: c.create_invoice({"priceCurrency": "USDT", "priceAmount": "1"}))
    assert not events(caplog)


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_logs_do_not_contain_query_path_body_or_credentials(variant, caplog):
    async def asynchronous(c):
        return await c.get_swap(id="provider-id-marker")

    with caplog.at_level(logging.DEBUG, logger="xrocket_pay"):
        call(variant, lambda _: httpx.Response(200, json={"id": "provider-id-marker"}),
             lambda c: c.get_swap(id="provider-id-marker"), asynchronous)
        call(variant, lambda _: httpx.Response(200, json={"id": "response-marker"}),
             lambda c: c.get_invoice(client_invoice_id="client-id-marker"),
             lambda c: c.get_invoice(client_invoice_id="client-id-marker"))
        call(variant, lambda _: httpx.Response(201, json={"id": "new-invoice-marker", "status": "active", "priceCurrency": "USDT", "priceAmount": "1"}),
             lambda c: c.create_invoice({"priceCurrency": "USDT", "priceAmount": "1", "description": "body-marker"}),
             lambda c: c.create_invoice({"priceCurrency": "USDT", "priceAmount": "1", "description": "body-marker"}))
    records = events(caplog)
    assert len(records) == 3
    assert_safe(records)
    assert [(r.method, r.endpoint, r.status) for r in records] == [
        ("GET", "/api/v1/swap/{id}", 200), ("GET", "/api/v1/invoice", 200),
        ("POST", "/api/v1/invoices", 201),
    ]
    assert all(not r.ambiguous and r.error_category is None for r in records)


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_unknown_route_never_logged_verbatim(variant, caplog):
    # Private transport also restricts diagnostics to known public path templates.
    with caplog.at_level(logging.DEBUG, logger="xrocket_pay"):
        call(variant, lambda _: httpx.Response(200, json={}),
             lambda c: c._request("GET", "/api/v1/unknown-resource/record-marker"),
             lambda c: c._request("GET", "/api/v1/unknown-resource/record-marker"))
    records = events(caplog)
    assert len(records) == 1
    assert_safe(records)
    assert records[0].endpoint == "/api/v1/<redacted>"


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_read_retry_logs_attempts_without_request_details(variant, caplog, monkeypatch):
    monkeypatch.setattr("xrocket_pay._transport._delay", lambda *args: 0.0)
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(429, json={}) if len(calls) == 1 else httpx.Response(200, json={"id": "invoice-marker"})

    with caplog.at_level(logging.DEBUG, logger="xrocket_pay"):
        call(variant, handler,
             lambda c: c.get_invoice(invoice_id="invoice-marker"),
             lambda c: c.get_invoice(invoice_id="invoice-marker"), max_read_retries=1)
    records = events(caplog)
    assert len(calls) == len(records) == 2
    assert_safe(records)
    assert [(r.attempt, r.retry, r.status, r.error_category) for r in records] == [
        (1, True, 429, "http_status"), (2, False, 200, None)
    ]


@pytest.mark.parametrize("variant", ["sync", "async"])
@pytest.mark.parametrize("failure,exception,category,status", [
    ("api", APIError, "http_status", 500),
    ("protocol", ProtocolError, "protocol", 201),
    ("transport", TransportError, "transport", None),
])
def test_write_failure_is_ambiguous_without_replay_or_raw_exception(
    variant, failure, exception, category, status, caplog
):
    calls = []

    def handler(request):
        calls.append(request)
        if failure == "api":
            return httpx.Response(500, json={"detail": "api-error-marker"})
        if failure == "protocol":
            return httpx.Response(201, json={"invalid": "response-marker"})
        raise httpx.ReadTimeout("network-error-marker", request=request)

    body = {"priceCurrency": "USDT", "priceAmount": "1", "description": "body-marker"}
    with caplog.at_level(logging.DEBUG, logger="xrocket_pay"):
        with pytest.raises(exception) as err:
            call(variant, handler, lambda c: c.create_invoice(body), lambda c: c.create_invoice(body))
    assert err.value.ambiguous
    records = events(caplog)
    assert len(calls) == len(records) == 1
    assert_safe(records)
    record = records[0]
    assert record.ambiguous and not record.retry
    assert (record.status, record.error_category) == (status, category)


@pytest.mark.parametrize("variant", ["sync", "async"])
def test_misconfigured_diagnostic_handler_does_not_change_operation(variant):
    class BrokenHandler(logging.Handler):
        def emit(self, record):
            raise RuntimeError("local logging handler failed")

    logger = logging.getLogger("xrocket_pay")
    handler = BrokenHandler()
    previous_level = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG)
    try:
        body = {"priceCurrency": "USDT", "priceAmount": "1"}
        response = {"id": "safe-id", "status": "active", "priceCurrency": "USDT", "priceAmount": "1"}
        actual = call(variant, lambda _: httpx.Response(201, json=response),
                      lambda c: c.create_invoice(body), lambda c: c.create_invoice(body))
        assert actual == response
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous_level)
        handler.close()
