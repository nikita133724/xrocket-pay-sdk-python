"""Offline Current Pay event fixtures / Автономные примеры событий."""
import hashlib
import hmac
import json

import pytest

from xrocket_pay.webhooks import WebhookVerificationError, verify_webhook_event

NOW = 1_767_000_000_000
KEY = b"unit-test-only"


def fixture(kind, data, **extra):
    raw = json.dumps(dict(id="evt_private", timestamp="2025-01-01T10:00:00Z",
                          type=kind, data=data, **extra)).encode()
    stamp = str(NOW).encode()
    auth = hmac.new(KEY, stamp + b"." + raw, hashlib.sha256).hexdigest().encode()
    return raw, [(b"signature", auth), (b"Signature-Timestamp", stamp),
                 (b"Signature-Version", b"v1")]


def event(kind, data):
    raw, headers = fixture(kind, data)
    return verify_webhook_event(raw, headers, KEY, now_ms=NOW)


@pytest.mark.parametrize(("kind", "data", "route", "resource", "status", "client"), [
    ("invoice", {"event": "invoice_status_changed", "invoice": {"id": "i", "status": "paid",
        "clientInvoiceId": "order"}}, "invoice.invoice_status_changed", "i", "paid", "order"),
    ("invoice", {"event": "payment_status_changed", "invoice": {"id": "i", "status": "active"},
        "payment": {"status": "paid"}}, "invoice.payment_status_changed", "i", "active", None),
    *((kind, {"chequeId": "q", "state": "completed", "clientChequeId": "mine"},
       kind, "q", "completed", "mine") for kind in ("personal_cheque", "multi_cheque", "cheque")),
    ("payout", {"payoutId": "p", "clientPayoutId": "mine", "status": "finished"},
     "payout", "p", "finished", "mine"),
    ("withdrawal", {"withdrawalId": "w", "clientWithdrawalId": "never documented",
                    "status": "FAIL", "address": "private"}, "withdrawal", "w", "FAIL", None),
    ("swap", {"event": "swap_status_changed", "swap": {"id": "s", "status": "failed",
      "clientOrderId": "mine"}}, "swap.swap_status_changed", "s", "failed", "mine"),
])
def test_documented_routes(kind, data, route, resource, status, client):
    meta = event(kind, data)
    assert (meta.route, meta.resource_id, meta.resource_status, meta.client_id) == (
        route, resource, status, client)
    assert (meta.event_type, meta.delivery_id, meta.timestamp) == (
        kind, "evt_private", "2025-01-01T10:00:00Z")
    assert meta.payment_status == ("paid" if route == "invoice.payment_status_changed" else None)


def test_invoice_payment_metadata_and_safe_repr():
    meta = event("invoice", {"event": "payment_status_changed",
        "invoice": {"id": "inv_private", "status": "active", "clientInvoiceId": "customer@example.org"},
        "payment": {"id": "pay_private", "status": "paid", "payer": {"telegramId": "private"}}})
    assert (meta.subtype, meta.payment_id, meta.resource_status) == (
        "payment_status_changed", "pay_private", "active")
    assert repr(meta) == "VerifiedWebhookEvent(route='invoice.payment_status_changed')"


@pytest.mark.parametrize(("kind", "data"), [
    ("unreleased@example.org", {"id": "not-a-resource-id"}),
    ("invoice", {"event":"new_thing", "invoice":{"id":"i","status":"paid"}}),
    ("swap", {"event":"swap_status_changed", "swap":[]}),
    ("payout", {"event":"new_kind","payoutId":"p","status":"finished"}),
    ("withdrawal", {"withdrawalId":1,"status":"COMPLETED"}),
    ("invoice", {"event":"payment_status_changed","invoice":{"id":"i","status":"paid"}})
])
def test_unknown_or_incomplete_is_unroutable(kind, data):
    result = event(kind, data)
    assert result.route == "unknown"
    assert result.event_type == kind
    assert repr(result) == "VerifiedWebhookEvent(route='unknown')"


def test_raw_headers_preserve_duplicates_and_verify_signature():
    body, headers = fixture("new_kind", {})
    for malformed in (headers + [(b"SIGNATURE", headers[0][1])], headers[1:],
                      headers + [("invalid",)], headers + [(b"x", b"ignored")] * 300,
                      [(b"signature", b"ff"*32), *headers[1:]]):
        with pytest.raises(WebhookVerificationError):
            verify_webhook_event(body, malformed, KEY, now_ms=NOW)
    with pytest.raises(WebhookVerificationError):
        verify_webhook_event(body, headers, KEY, now_ms=NOW + 300_001)
    with pytest.raises(WebhookVerificationError):
        verify_webhook_event(body, headers, KEY, now_ms=NOW, max_body_bytes=5)
    assert verify_webhook_event(body, iter(headers + [(b"x", b"1"), (b"x", b"2")]),
                                KEY, now_ms=NOW).route == "unknown"
    mapping = {k.decode(): v.decode() for k,v in headers}
    assert verify_webhook_event(body, mapping, KEY, now_ms=NOW).route == "unknown"
