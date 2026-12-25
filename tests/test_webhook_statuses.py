"""Documented provider status categories; no network or financial action."""
import pytest

from test_webhook_events import event
from xrocket_pay.webhooks import WebhookStatus


@pytest.mark.parametrize(("kind", "status", "state", "terminal"), [
    ("invoice", "active", "active", False),
    ("invoice", "partially_paid", "partial", False),
    ("invoice", "paid", "successful", True),
    ("invoice", "expired", "expired", True),
    ("invoice", "cancelled", "cancelled", True),
    ("payout", "pending", "pending", False),
    ("payout", "finished", "successful", True),
    ("payout", "failed", "failed", True),
    ("withdrawal", "CREATED", "pending", False),
    ("withdrawal", "COMPLETED", "successful", True),
    ("withdrawal", "FAIL", "failed", True),
    ("swap", "pending", "pending", False),
    ("swap", "paused", "paused", False),
    ("swap", "failed", "manual_review", False),
    ("swap", "completed", "successful", True),
    ("swap", "cancelled", "cancelled", True),
    ("withdrawal", "completed", "unknown", None),
    ("swap", "finished", "unknown", None),
    ("invoice", "future-value", "unknown", None),
    ("payout", "future-value", "unknown", None),
    ("payout", "FINISHED", "unknown", None),
])
def test_resource_status(kind, status, state, terminal):
    if kind in ("invoice", "swap"):
        data = {"event": kind + "_status_changed", kind: {"id": "id", "status": status}}
    else:
        data = {kind + "Id": "id", "status": status}
    meta = event(kind, data)
    assert meta.resource_classification == WebhookStatus(state, terminal)
    assert meta.payment_classification is None


@pytest.mark.parametrize("kind", ["personal_cheque", "multi_cheque", "cheque"])
@pytest.mark.parametrize(("status", "deleted", "state", "terminal"), [
    ("active", False, "active", False),
    ("completed", False, "successful", True),
    ("active", True, "cancelled", True),
    ("completed", True, "unknown", None),
    ("completed", None, "unknown", None),
    ("active", 1, "unknown", None),
    ("future-value", False, "unknown", None),
])
def test_cheque_disposition(kind, status, deleted, state, terminal):
    meta = event(kind, {"chequeId": "id", "state": status, "deleted": deleted})
    assert meta.resource_classification == WebhookStatus(state, terminal)


@pytest.mark.parametrize(("kind", "status", "deleted", "expected"), [
    ("personal_cheque", "error", False, WebhookStatus("unknown", None)),
    ("multi_cheque", "error", False, WebhookStatus("paused", False)),
    ("cheque", "error", False, WebhookStatus("paused", False)),
    ("multi_cheque", "error", True, WebhookStatus("cancelled", True)),
    ("cheque", "draft", False, WebhookStatus("draft", False)),
    ("multi_cheque", "draft", False, WebhookStatus("unknown", None)),
])
def test_specific_cheque_states(kind, status, deleted, expected):
    meta = event(kind, {"chequeId": "id", "state": status, "deleted": deleted})
    assert meta.resource_classification == expected


STAMP = "2026-12-25T10:00:00Z"


@pytest.mark.parametrize(("status", "finality", "expected"), [
    ("paid", STAMP, WebhookStatus("successful", True)),
    ("failed", STAMP, WebhookStatus("failed", True)),
    ("cancelled", STAMP, WebhookStatus("cancelled", True)),
    ("expired", STAMP, WebhookStatus("expired", True)),
    ("pending", None, WebhookStatus("pending", False)),
    ("paid", None, WebhookStatus("unknown", False)),
    ("pending", STAMP, WebhookStatus("unknown", True)),
    ("future-value", STAMP, WebhookStatus("unknown", True)),
    ("future-value", None, WebhookStatus("unknown", False)),
    ("paid", "invalid-date", WebhookStatus("unknown", None)),
    ("paid", "2026-12-25T10:00:00", WebhookStatus("unknown", None)),
    ("paid", True, WebhookStatus("unknown", None)),
])
def test_payment_state_independent_of_invoice_state(status, finality, expected):
    meta = event("invoice", {
        "event": "payment_status_changed", "invoice": {"id": "i", "status": "active"},
        "payment": {"status": status, "finalizedAt": finality},
    })
    assert meta.payment_classification == expected
    assert meta.resource_classification == WebhookStatus("active", False)
    assert meta.payment_id is None  # no-quote payments legitimately lack ID


def test_missing_finalized_field_distinguished_from_explicit_null():
    data = {"event": "payment_status_changed", "invoice": {"id": "i", "status": "paid"},
            "payment": {"status": "paid"}}
    meta = event("invoice", data)
    assert meta.payment_finalized is None
    assert meta.payment_classification == WebhookStatus("unknown", None)
    data["payment"]["finalizedAt"] = None
    meta = event("invoice", data)
    assert meta.payment_finalized is False
    assert meta.payment_classification == WebhookStatus("unknown", False)


@pytest.mark.parametrize(("kind", "data"), [
    ("swap", {"event": "future-subtype", "swap": {"id": "i", "status": "completed"}}),
    ("invoice", {"event": "future-subtype", "invoice": {"id": "i", "status": "paid"}}),
    ("new-event", {"id": "i", "status": "paid"}),
    ("payout", {"event": "future-subtype", "payoutId": "i", "status": "finished"}),
    ("withdrawal", {"status": "COMPLETED"}),
])
def test_unroutable_event_remains_unknown(kind, data):
    meta = event(kind, data)
    assert meta.route == "unknown"
    assert meta.resource_classification == WebhookStatus("unknown", None)
    assert meta.payment_classification is None
