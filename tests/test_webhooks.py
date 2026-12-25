"""Webhook verification contract tests / Тесты контракта проверки webhook."""

import hashlib
import hmac
import json
import unittest
from unittest.mock import patch

from xrocket_pay.webhooks import (
    WebhookVerificationError,
    verify_webhook,
    webhook_delivery_id,
)


TEST_SECRET = "test-webhook-secret"
NOW_MS = 1_767_000_000_000


def event_body(**updates):
    """Build a signed-envelope fixture / Сформировать тестовый конверт."""
    event = {
        "id": "delivery-123",
        "type": "invoice",
        "timestamp": "2025-12-29T08:00:00.000Z",
        "data": {"event": "invoice_status_changed", "text": "Привет"},
    }
    event.update(updates)
    return json.dumps(event, ensure_ascii=False, indent=2).encode("utf-8")


def headers_for(raw_body, *, secret=TEST_SECRET, timestamp=NOW_MS):
    # Sign the exact wire body / Подписываем исходные байты, не объект JSON.
    timestamp = str(timestamp)
    secret_bytes = secret.encode("utf-8") if isinstance(secret, str) else secret
    signature = hmac.new(
        secret_bytes,
        timestamp.encode("ascii") + b"." + raw_body,
        hashlib.sha256,
    ).hexdigest()
    return {
        "Signature": signature,
        "Signature-Version": "v1",
        "Signature-Timestamp": timestamp,
    }


class WebhookTests(unittest.TestCase):
    def verify(self, body, headers=None, secret=TEST_SECRET, **kwargs):
        return verify_webhook(
            body,
            headers if headers is not None else headers_for(body),
            secret,
            **{"now_ms": NOW_MS, **kwargs},
        )

    def assert_rejected(self, body, headers=None, **kwargs):
        with self.assertRaises(WebhookVerificationError):
            self.verify(body, headers, **kwargs)

    def test_exact_utf8_body(self):
        body = event_body()
        self.assertEqual(self.verify(body), json.loads(body))
        # Formatting alone must invalidate the old signature / Даже пробелы важны.
        changed = json.dumps(json.loads(body), separators=(",", ":")).encode()
        self.assert_rejected(changed, headers_for(body))

    def test_case_insensitive_header_names_and_hex(self):
        body = event_body()
        headers = {key.lower(): value for key, value in headers_for(body).items()}
        headers["signature"] = headers["signature"].upper()
        self.assertEqual(self.verify(body, headers, secret=TEST_SECRET.encode()), json.loads(body))

    def test_wrong_secret(self):
        self.assert_rejected(event_body(), secret="different-secret")

    def test_empty_secret_never_authenticates(self):
        body = event_body()
        self.assert_rejected(body, headers_for(body, secret=b""), secret=b"")

    def test_missing_signature_headers(self):
        body = event_body()
        for key in headers_for(body):
            with self.subTest(key=key):
                headers = headers_for(body)
                del headers[key]
                self.assert_rejected(body, headers)

    def test_duplicate_case_insensitive_signature_header(self):
        body = event_body()
        headers = headers_for(body)
        headers["signature"] = headers["Signature"]
        self.assert_rejected(body, headers)

    def test_invalid_signature_headers(self):
        body = event_body()
        for key, value in (
            ("Signature", "x" * 64),
            ("Signature", "ab" * 31),
            ("Signature", "00" * 32),
            ("Signature", "а" * 64),
            ("Signature", ""),
            ("Signature-Version", "V1"),
            ("Signature-Version", "v2"),
            ("Signature-Version", ""),
            ("Signature-Timestamp", "NaN"),
            ("Signature-Timestamp", "1.767e12"),
            ("Signature-Timestamp", "+1767000000000"),
            ("Signature-Timestamp", "1767000000000 "),
            ("Signature-Timestamp", "\u0661\u0662"),
            ("Signature-Timestamp", "9" * 10000),
        ):
            with self.subTest(key=key, preview=value[:100]):
                headers = headers_for(body)
                headers[key] = value
                self.assert_rejected(body, headers)

    def test_signature_timestamp_preserved_verbatim(self):
        body = event_body()
        headers = headers_for(body, timestamp=f"0{NOW_MS}")
        self.assertEqual(self.verify(body, headers), json.loads(body))

    def test_past_and_future_tolerance_inclusive_boundaries(self):
        body = event_body()
        for delta in (-300_000, 0, 300_000):
            with self.subTest(delta=delta):
                self.assertEqual(
                    self.verify(body, headers_for(body, timestamp=NOW_MS + delta)),
                    json.loads(body),
                )
        for delta in (-300_001, 300_001):
            with self.subTest(delta=delta):
                self.assert_rejected(body, headers_for(body, timestamp=NOW_MS + delta))

    def test_custom_tolerance(self):
        body = event_body()
        self.assertEqual(
            self.verify(body, headers_for(body, timestamp=NOW_MS - 1), tolerance_ms=1),
            json.loads(body),
        )
        self.assert_rejected(body, headers_for(body, timestamp=NOW_MS - 1), tolerance_ms=0)

    def test_malformed_signed_json_rejected(self):
        for body in (b"{broken", b"[]", b"123", b"null", b'"string"', b"\xff", b""):
            with self.subTest(body=body):
                self.assert_rejected(body)

    def test_invalid_envelope(self):
        for updates in (
            {"id": ""},
            {"id": 123},
            {"type": None},
            {"type": " "},
            {"timestamp": None},
            {"timestamp": "not-a-timestamp"},
            {"timestamp": "2025-12-29"},
            {"data": []},
        ):
            with self.subTest(updates=updates):
                self.assert_rejected(event_body(**updates))
        body = json.dumps({"id": "x", "type": "invoice", "data": {}}).encode()
        self.assert_rejected(body)

    def test_ambiguous_envelope_duplicate_keys_rejected(self):
        body = event_body().replace(b'"delivery-123",', b'"delivery-123", "id": "other",')
        self.assert_rejected(body)

    def test_nonstandard_json_nan_and_infinite_float_rejected(self):
        for value in (b"NaN", b"Infinity", b"-Infinity", b"1e9999"):
            with self.subTest(value=value):
                body = event_body().replace(b'"invoice_status_changed"', value)
                self.assert_rejected(body)

    def test_unknown_future_event_type_preserved(self):
        body = event_body(type="future_event_type", data={"future": [1, 2]}, newField=42)
        self.assertEqual(self.verify(body), json.loads(body))

    def test_old_body_timestamp_with_fresh_signature_not_rejected(self):
        # A retry may deliver an older event / Повтор может доставить старое событие.
        body = event_body(timestamp="2025-01-01T00:00:00Z")
        self.assertEqual(self.verify(body), json.loads(body))

    def test_delivery_id_helper_defers_dedup_to_caller(self):
        body = event_body()
        first = self.verify(body)
        repeated = self.verify(body)
        self.assertEqual(webhook_delivery_id(first), "delivery-123")
        self.assertEqual(webhook_delivery_id(repeated), webhook_delivery_id(first))
        other = self.verify(event_body(id="delivery-124"))
        self.assertNotEqual(webhook_delivery_id(first), webhook_delivery_id(other))
        for bad in ({}, {"id": ""}, {"id": " "}, {"id": 1}):
            with self.subTest(bad=bad), self.assertRaises(WebhookVerificationError):
                webhook_delivery_id(bad)

    def test_malformed_json_errors_do_not_retain_body_in_error_context(self):
        for body in (
            b'{"private-marker": "sensitive body",',
            b'\xffsensitive body',
            b'{"id":"x","id":"y","private-marker":"sensitive body"}',
        ):
            with self.subTest(body=body[:15]), self.assertRaises(WebhookVerificationError) as caught:
                self.verify(body)
            self.assertIsNone(caught.exception.__context__)
            self.assertIsNone(caught.exception.__cause__)
            self.assertNotIn("sensitive body", str(caught.exception))

    def test_invalid_unicode_secret_error_does_not_retain_secret(self):
        body = event_body()
        headers = headers_for(body)
        with self.assertRaises(WebhookVerificationError) as caught:
            self.verify(body, headers, secret="dummy-secret-marker-\ud800")
        self.assertIsNone(caught.exception.__context__)
        self.assertIsNone(caught.exception.__cause__)
        self.assertNotIn("dummy-secret-marker", str(caught.exception))

    def test_invalid_event_timestamp_error_does_not_retain_payload_value(self):
        body = event_body(timestamp="private-timestamp-marker")
        with self.assertRaises(WebhookVerificationError) as caught:
            self.verify(body)
        self.assertIsNone(caught.exception.__context__)
        self.assertIsNone(caught.exception.__cause__)
        self.assertNotIn("private-timestamp-marker", str(caught.exception))

    def test_default_body_cap_checked_before_hmac(self):
        body = event_body(data={"large": "a" * 1_048_576})
        headers = headers_for(body)
        with patch("xrocket_pay.webhooks.hmac.new", side_effect=AssertionError("oversized body hashed")):
            self.assert_rejected(body, headers)

    def test_configurable_body_cap_boundary_and_invalid_limit(self):
        body = event_body()
        headers = headers_for(body)
        self.assertEqual(self.verify(body, headers, max_body_bytes=len(body)), json.loads(body))
        with patch("xrocket_pay.webhooks.hmac.new", side_effect=AssertionError("oversized body hashed")):
            self.assert_rejected(body, headers, max_body_bytes=len(body) - 1)
        for limit in (0, -1, True, None, 1.5):
            with self.subTest(limit=limit):
                self.assert_rejected(body, headers, max_body_bytes=limit)
