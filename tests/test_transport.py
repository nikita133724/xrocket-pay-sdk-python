"""Transport contract tests / Тесты контракта транспорта.

Every request uses HTTPX MockTransport; no network or credentials are required.
Все запросы используют заглушку, без сети и реальных ключей.
"""
from __future__ import annotations

import asyncio
from decimal import Decimal
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from xrocket_pay._transport import SyncTransport, AsyncTransport
from xrocket_pay.errors import APIError, AuthenticationError, ProtocolError, TransportError

TOKEN = "sdk-test-example-secret"
TESTNET = "pay.api.testnet.xrocket.exchange"
PRODUCTION = "pay.api.xrocket.exchange"
PRIVATE = "/api/v1/balances"
PUBLIC = "/health"


class TimeoutValidationTests(unittest.TestCase):
    def test_oversized_integer_timeout(self):
        for client in (SyncTransport, AsyncTransport):
            with self.subTest(client=client), self.assertRaisesRegex(ValueError, "timeout"):
                client(timeout=10**400)



class SyncTests(unittest.TestCase):
    def test_public_and_private_auth_and_hosts(self):
        seen = []

        def handler(request):
            seen.append(request)
            payload = [] if request.url.path == "/api/v1/rates" else {"future_field": "kept"}
            if request.url.path == PRIVATE:
                payload["balances"] = []
            return httpx.Response(200, json=payload)

        with SyncTransport(TOKEN, transport=httpx.MockTransport(handler)) as client:
            self.assertEqual(client._request("GET", PUBLIC, auth=False), {"future_field": "kept"})
            client._request("GET", PRIVATE)
            client._request("GET", "/api/v1/rates")
        self.assertEqual([r.url.host for r in seen], [TESTNET] * 3)
        self.assertEqual([r.headers.get("authorization") for r in seen], [None, "Bearer " + TOKEN, None])
        with SyncTransport(TOKEN, environment="production", transport=httpx.MockTransport(handler)) as client:
            client._request("GET", PRIVATE)
        self.assertEqual(seen[-1].url.host, PRODUCTION)

    def test_unauthorized_private_request_stops_before_transport(self):
        def forbidden(_request):
            self.fail("network transport must not be called")

        with SyncTransport(transport=httpx.MockTransport(forbidden)) as client:
            with self.assertRaises(AuthenticationError):
                client._request("GET", PRIVATE)
            with self.assertRaises(AuthenticationError):
                client._request("GET", PRIVATE, auth=False)
        for token in ("bad\r\nAuthorization: Bearer something", "", "two words"):
            with self.assertRaises(ValueError):
                SyncTransport(token)

    def test_rejects_unsafe_urls_and_environment(self):
        def forbidden(_request):
            self.fail("unsafe route must not reach transport")

        with self.assertRaises(ValueError):
            SyncTransport(environment="invalid")
        with SyncTransport(TOKEN, transport=httpx.MockTransport(forbidden)) as client:
            for path in ("https://example.test/a", "//example.test/a", "/api/v1/../secret",
                         "/api/v1/%2e%2e/x", "/api/v1/x?q=y", "/api/v1/x#fragment",
                         "/api/v1/a\\b", "/different/path", "health", "/api/v1//x"):
                with self.subTest(path=path):
                    with self.assertRaises(ValueError):
                        client._request("GET", path)

    def test_decoder_preserves_amount_strings_and_unknown_fields(self):
        response = {"balances": [{"asset": "TRX", "available": "0.000000000000012345678901"}],
                    "future": {"enabled": True}}
        def handler(_request):
            return httpx.Response(200, json=response)
        with SyncTransport(TOKEN, transport=httpx.MockTransport(handler)) as client:
            self.assertEqual(client._request("GET", PRIVATE), response)

    def test_decimal_and_nested_json_query(self):
        def handler(request):
            self.assertEqual(json.loads(request.content), {
                "priceCurrency": "TON", "priceAmount": "0.00000000000000000001",
                "entries": [{"amount": "12.3400", "client": "id"}]})
            self.assertEqual(request.url.params.get_list("asset"), ["TON", "USDT"])
            self.assertEqual(request.url.params["amount"], "1.20")
            return httpx.Response(201, json={ "id": "test", "status": "active",
                "priceCurrency": "TON", "priceAmount": "0.00000000000000000001"})
        with SyncTransport(TOKEN, transport=httpx.MockTransport(handler)) as client:
            self.assertEqual(client._request("POST", "/api/v1/invoices",
                params={"asset": ["TON", "USDT"], "amount": Decimal("1.20")},
                json={"priceCurrency": "TON", "priceAmount": Decimal("1E-20"),
                      "entries": [{"amount": Decimal("12.3400"), "client": "id"}]}),
                {"id": "test", "status": "active", "priceCurrency": "TON",
                 "priceAmount": "0.00000000000000000001"})

    def test_finite_float_metadata_and_query_pass(self):
        def handler(request):
            self.assertEqual(json.loads(request.content), {
                "data": {"measurement": 0.1, "values": [1.5, 2.25]},
                "callback": {"payload": {"score": 0.75}},
                "priceCurrency": "TON", "priceAmount": "12.30"})
            self.assertEqual(request.url.params["measurement"], "1.5")
            return httpx.Response(200, json={"id": "test", "status": "active", "ok": True,
                                              "priceCurrency": "TON", "priceAmount": "12.30"})

        with SyncTransport(TOKEN, transport=httpx.MockTransport(handler)) as client:
            result = client._request("POST", "/api/v1/invoices", 
                params={"measurement": 1.5}, json={
                    "data": {"measurement": 0.1, "values": [1.5, 2.25]},
                    "callback": {"payload": {"score": 0.75}},
                    "priceCurrency": "TON", "priceAmount": Decimal("12.30")})
        self.assertEqual(result, {"id": "test", "status": "active", "ok": True,
                                  "priceCurrency": "TON", "priceAmount": "12.30"})

    def test_nonfinite_input_rejected_before_io(self):
        def forbidden(_request):
            self.fail("nonfinite data must not reach transport")
        with SyncTransport(TOKEN, transport=httpx.MockTransport(forbidden)) as client:
            for bad in (float("nan"), float("inf"), float("-inf"),
                        Decimal("Infinity"), Decimal("NaN")):
                with self.subTest(bad=bad):
                    with self.assertRaises(ValueError):
                        client._request("POST", "/api/v1/invoices", json={"data": {"value": bad}})
                    with self.assertRaises(ValueError):
                        client._request("GET", PRIVATE, params={"value": bad})

    def test_structured_error_and_redaction(self):
        def handler(_request):
            return httpx.Response(400, json={
                "type": "invalid_amount", "title": "Bad request", "status": 400,
                "detail": f"token={TOKEN}", "instance": "/api/v1/invoices",
                "kind": "validation", "info": {"authorization": "Bearer " + TOKEN,
                                                "safe": [TOKEN, "value"]}})
        with SyncTransport(TOKEN, transport=httpx.MockTransport(handler)) as client:
            with self.assertRaises(APIError) as caught:
                client._request("POST", "/api/v1/invoices")
        error = caught.exception
        self.assertEqual(error.status_code, 400)
        self.assertEqual(error.status, 400)
        self.assertEqual(error.type, "invalid_amount")
        self.assertEqual(error.title, "Bad request")
        self.assertEqual(error.instance, "/api/v1/invoices")
        self.assertEqual(error.kind, "validation")
        for value in (str(error), repr(error), repr(error.detail), repr(error.info), repr(vars(error))):
            self.assertNotIn(TOKEN, value)

    def test_empty_success_and_malformed_response(self):
        responses = iter([httpx.Response(204), httpx.Response(200, content=b""),
                          httpx.Response(200, text="invalid JSON " + TOKEN),
                          httpx.Response(502, text="Bad Gateway " + TOKEN)])
        with SyncTransport(TOKEN, max_read_retries=0,
                           transport=httpx.MockTransport(lambda _: next(responses))) as client:
            self.assertIsNone(client._request("DELETE", "/api/v1/invoice"))
            with self.assertRaises(ProtocolError):
                client._request("GET", PRIVATE)
            with self.assertRaises(ProtocolError) as caught:
                client._request("GET", PRIVATE)
            self.assertNotIn(TOKEN, str(caught.exception))
            with self.assertRaises(APIError) as caught:
                client._request("GET", PRIVATE)
            self.assertEqual(caught.exception.status_code, 502)
            self.assertNotIn(TOKEN, repr(vars(caught.exception)))

    def test_redirect_is_never_followed(self):
        seen = []
        def handler(request):
            seen.append(request)
            return httpx.Response(302, headers={"location": "https://example.test/other"})
        with SyncTransport(TOKEN, transport=httpx.MockTransport(handler)) as client:
            with self.assertRaises(ProtocolError):
                client._request("GET", PRIVATE)
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0].url.host, TESTNET)

    @patch("xrocket_pay._transport.time.sleep")
    def test_read_retry_respects_retry_after_and_transient_failures(self, sleep):
        responses = iter([httpx.Response(429, headers={"Retry-After": "2"}),
                          httpx.Response(503), httpx.Response(200, json={"ok": True, "balances": []})])
        with SyncTransport(TOKEN, transport=httpx.MockTransport(lambda _: next(responses))) as client:
            self.assertEqual(client._request("GET", PRIVATE), {"ok": True, "balances": []})
        self.assertEqual(sleep.call_count, 2)
        self.assertGreaterEqual(sleep.call_args_list[0].args[0], 2)

    @patch("xrocket_pay._transport.time.sleep")
    def test_retry_after_above_cap_stops(self, sleep):
        seen = []
        def handler(request):
            seen.append(request)
            return httpx.Response(429, headers={"Retry-After": "3600"})
        with SyncTransport(TOKEN, transport=httpx.MockTransport(handler)) as client:
            with self.assertRaises(APIError) as caught:
                client._request("GET", PRIVATE)
        self.assertEqual(caught.exception.retry_after, 3600)
        self.assertEqual(len(seen), 1)
        sleep.assert_not_called()

    @patch("xrocket_pay._transport.time.sleep")
    def test_safe_read_network_retry(self, sleep):
        seen = []
        def handler(request):
            seen.append(request)
            if len(seen) == 1:
                raise httpx.ReadTimeout("fake " + TOKEN, request=request)
            return httpx.Response(200, json={"ok": True, "balances": []})
        with SyncTransport(TOKEN, transport=httpx.MockTransport(handler)) as client:
            self.assertEqual(client._request("GET", PRIVATE), {"ok": True, "balances": []})
        self.assertEqual(len(seen), 2)
        self.assertEqual(sleep.call_count, 1)

    @patch("xrocket_pay._transport.time.sleep")
    def test_no_write_retry_even_when_ambiguous(self, sleep):
        for method in ("POST", "PUT", "DELETE"):
            seen = []
            def handler(request):
                seen.append(request)
                raise httpx.ReadTimeout("fake token " + TOKEN, request=request)
            with SyncTransport(TOKEN, transport=httpx.MockTransport(handler)) as client:
                with self.assertRaises(TransportError) as caught:
                    client._request(method, "/api/v1/invoices")
            self.assertEqual(len(seen), 1)
            self.assertTrue(caught.exception.ambiguous)
            self.assertNotIn(TOKEN, repr(caught.exception))
            self.assertIsNone(caught.exception.__context__)
        sleep.assert_not_called()

    @patch("xrocket_pay._transport.time.sleep")
    def test_no_write_retry_on_429_or_503(self, sleep):
        for code in (429, 503):
            seen = []
            def handler(request):
                seen.append(request)
                return httpx.Response(code, headers={"Retry-After": "1"})
            with SyncTransport(TOKEN, transport=httpx.MockTransport(handler)) as client:
                with self.assertRaises(APIError):
                    client._request("POST", "/api/v1/payouts")
            self.assertEqual(len(seen), 1)
        sleep.assert_not_called()


class ResponseShapeTests(unittest.TestCase):
    def test_payout_invalid_2xx_objects_are_ambiguous_without_retry(self):
        for content in (b"", b"null", b"[]", b"{}", b'{"payoutId":"p"}',
                        b'{"payoutId":"","status":"pending"}',
                        b'{"payoutId":"p","status":null}'):
            with self.subTest(content=content):
                seen = []
                def handler(request):
                    seen.append(request)
                    return httpx.Response(201, content=content)
                with SyncTransport(TOKEN, transport=httpx.MockTransport(handler)) as client:
                    with self.assertRaises(ProtocolError) as caught:
                        client._request("POST", "/api/v1/payouts")
                self.assertEqual(caught.exception.status_code, 201)
                self.assertTrue(caught.exception.ambiguous)
                self.assertEqual(len(seen), 1)

    def test_unknown_status_and_future_fields_remain_compatible(self):
        body = {"asset": "TRX", "amount": "1", "target": "123", "targetType": "telegram_user_id"}
        payload = {"payoutId": "p", "status": "future-status", "newField": [123],
                   "asset": "TRX", "amount": "1.0", "target": "resolved-user", "targetType": "user_id"}
        with SyncTransport(TOKEN, transport=httpx.MockTransport(
                lambda _: httpx.Response(201, json=payload))) as client:
            self.assertEqual(client._request("POST", "/api/v1/payouts", json=body), payload)

    def test_read_arrays_and_objects_and_void_delete(self):
        responses = iter([httpx.Response(200, json=[]), httpx.Response(200, json={}),
                          httpx.Response(200, json=[]), httpx.Response(204),
                          httpx.Response(200, content=b"null"),
                          httpx.Response(200, json={"unexpected": True})])
        with SyncTransport(TOKEN, transport=httpx.MockTransport(lambda _: next(responses))) as client:
            self.assertEqual(client._request("GET", "/api/v1/rates"), [])
            with self.assertRaises(ProtocolError) as caught:
                client._request("GET", "/api/v1/currencies")
            self.assertFalse(caught.exception.ambiguous)
            with self.assertRaises(ProtocolError):
                client._request("GET", "/api/v1/balances")
            self.assertIsNone(client._request("DELETE", "/api/v1/invoice"))
            self.assertIsNone(client._request("DELETE", "/api/v1/cheques"))
            with self.assertRaises(ProtocolError) as caught:
                client._request("DELETE", "/api/v1/multi-cheques")
            self.assertTrue(caught.exception.ambiguous)

    def test_mass_payout_requires_both_outcome_arrays_and_known_success_identity(self):
        body = {"asset": "TRX", "payouts": [
            {"target": "1", "targetType": "telegram_user_id", "amount": "1", "clientPayoutId": "a"},
            {"target": "2", "targetType": "telegram_user_id", "amount": "2", "clientPayoutId": "b"}]}
        success = {"payoutId": "p", "status": "pending", "clientPayoutId": "a",
                   "target": "resolved-xrocket-id", "targetType": "user_id",
                   "asset": "TRX", "amount": "1"}
        error = {"target": "2", "targetType": "telegram_user_id", "amount": "2",
                 "clientPayoutId": "b", "reason": {"type": "future-type", "title": "Rejected",
                     "status": 400, "detail": "", "instance": "", "kind": "future-kind"}}
        for data in ({}, {"successPayouts": [], "errorPayouts": {}},
                     {"successPayouts": [{"status": "finished"}], "errorPayouts": []},
                     {"successPayouts": [], "errorPayouts": []},
                     {"successPayouts": [success], "errorPayouts": []},
                     {"successPayouts": [success], "errorPayouts": [error, error]},
                     {"successPayouts": [success], "errorPayouts": [{}]},
                     {"successPayouts": [success], "errorPayouts": [dict(error, reason="bad")]},
                     {"successPayouts": [success], "errorPayouts": [dict(error, amount=2)]},
                     {"successPayouts": [success], "errorPayouts": [dict(error, clientPayoutId="c")]},
                     {"successPayouts": [success], "errorPayouts": [dict(error, clientPayoutId="a")]}):
            seen = []
            def handler(request):
                seen.append(request)
                return httpx.Response(201, json=data)
            with self.subTest(data=data):
                with SyncTransport(TOKEN, transport=httpx.MockTransport(handler)) as client:
                    with self.assertRaises(ProtocolError) as caught:
                        client._request("POST", "/api/v1/mass-payouts", json=body)
                self.assertTrue(caught.exception.ambiguous)
                self.assertEqual(len(seen), 1)
        for data in ({"successPayouts": [success], "errorPayouts": [error]},
                     {"successPayouts": [success], "errorPayouts": [{k: v for k, v in error.items()
                                                                    if k != "clientPayoutId"}]}):
            with SyncTransport(TOKEN, transport=httpx.MockTransport(
                    lambda _: httpx.Response(201, json=data))) as client:
                self.assertEqual(client._request("POST", "/api/v1/mass-payouts", json=body), data)


class _SyncChunks(httpx.SyncByteStream):
    def __init__(self, chunks):
        self.chunks = chunks
        self.read_count = 0
        self.closed = False

    def __iter__(self):
        for chunk in self.chunks:
            self.read_count += 1
            yield chunk

    def close(self):
        self.closed = True


class _AsyncChunks(httpx.AsyncByteStream):
    def __init__(self, chunks):
        self.chunks = chunks
        self.read_count = 0
        self.closed = False

    async def __aiter__(self):
        for chunk in self.chunks:
            self.read_count += 1
            yield chunk

    async def aclose(self):
        self.closed = True


class BoundedResponseTests(unittest.TestCase):
    def test_write_oversize_stream_closes_without_full_read(self):
        stream = _SyncChunks([b"x" * 50] * 10000)
        def handler(request):
            self.assertEqual(request.headers["accept-encoding"], "identity")
            return httpx.Response(200, stream=stream)
        with SyncTransport(TOKEN, max_response_bytes=100,
                           transport=httpx.MockTransport(handler)) as client:
            with self.assertRaises(ProtocolError) as caught:
                client._request("POST", "/api/v1/invoices")
        self.assertEqual(caught.exception.status_code, 200)
        self.assertTrue(caught.exception.ambiguous)
        self.assertLess(stream.read_count, 10000)
        self.assertTrue(stream.closed)

    def test_unexpected_compression_rejected_before_stream_consumed(self):
        stream = _SyncChunks([b"not real gzip"] * 100)
        with SyncTransport(TOKEN, transport=httpx.MockTransport(
                lambda _: httpx.Response(200, headers={"content-encoding": "gzip"}, stream=stream))) as client:
            with self.assertRaises(ProtocolError):
                client._request("GET", PRIVATE)
        self.assertEqual(stream.read_count, 0)
        self.assertTrue(stream.closed)

    @patch("xrocket_pay._transport.time.sleep")
    def test_retry_429_closes_without_reading_and_preserves_retry_after(self, sleep):
        first = _SyncChunks([b"huge"] * 10000)
        final = _SyncChunks([b"also huge"] * 10000)
        responses = iter([
            httpx.Response(429, headers={"Retry-After": "1"}, stream=first),
            httpx.Response(429, headers={"Retry-After": "3600"}, stream=final)])
        with SyncTransport(TOKEN, max_response_bytes=16, max_read_retries=2,
                           transport=httpx.MockTransport(lambda _: next(responses))) as client:
            with self.assertRaises(APIError) as caught:
                client._request("GET", PRIVATE)
        self.assertEqual(caught.exception.status_code, 429)
        self.assertEqual(caught.exception.retry_after, 3600)
        self.assertEqual(first.read_count, 0)
        self.assertTrue(first.closed)
        self.assertTrue(final.closed)
        self.assertLess(final.read_count, 10000)
        self.assertEqual(sleep.call_count, 1)

    def test_write_malformed_or_deep_json_uncertain(self):
        malformed = [b'"\xff"', b"[" * 2000 + b"0" + b"]" * 2000,
                     b'{"value":NaN}', b'{"value":1e400}']
        for content in malformed:
            with self.subTest(content_length=len(content)):
                with SyncTransport(TOKEN, transport=httpx.MockTransport(
                        lambda _: httpx.Response(200, content=content))) as client:
                    with self.assertRaises(ProtocolError) as caught:
                        client._request("POST", "/api/v1/invoices")
                self.assertTrue(caught.exception.ambiguous)

    def test_error_fields_have_global_redaction_budget(self):
        info = {str(i): ["x" * 256] * 64 for i in range(64)}
        response = {"type": "sample_problem", "info": info}
        with SyncTransport(TOKEN, transport=httpx.MockTransport(
                lambda _: httpx.Response(400, json=response))) as client:
            with self.assertRaises(APIError) as caught:
                client._request("POST", "/api/v1/invoices")
        self.assertEqual(caught.exception.type, "sample_problem")
        self.assertLess(len(repr(vars(caught.exception))), 100000)

    def test_malformed_error_body_retains_http_status_and_write_ambiguity(self):
        content = b"[" * 2000 + b"0" + b"]" * 2000
        with SyncTransport(TOKEN, max_read_retries=0, transport=httpx.MockTransport(
                lambda _: httpx.Response(503, content=content))) as client:
            with self.assertRaises(APIError) as caught:
                client._request("POST", "/api/v1/invoices")
        self.assertEqual(caught.exception.status_code, 503)
        self.assertTrue(caught.exception.ambiguous)


class AsyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_async_payout_invalid_and_valid_2xx_parity(self):
        seen = []
        body = {"asset": "TRX", "amount": "1", "target": "123", "targetType": "telegram_user_id"}
        payload = {"payoutId": "p", "status": "unknown", "asset": "TRX", "amount": "1.0",
                   "target": "resolved-user", "targetType": "user_id"}
        responses = iter([httpx.Response(201, content=b"null"), httpx.Response(201, json=payload)])
        async def handler(request):
            seen.append(request)
            return next(responses)
        async with AsyncTransport(TOKEN, transport=httpx.MockTransport(handler)) as client:
            with self.assertRaises(ProtocolError) as caught:
                await client._request("POST", "/api/v1/payouts", json=body)
            self.assertTrue(caught.exception.ambiguous)
            self.assertEqual(len(seen), 1)
            self.assertEqual(await client._request("POST", "/api/v1/payouts", json=body), payload)

    async def test_async_mass_payout_missing_outcome_is_ambiguous_without_retry(self):
        seen = []
        async def handler(request):
            seen.append(request)
            return httpx.Response(201, json={"successPayouts": [], "errorPayouts": []})
        body = {"asset": "TRX", "payouts": [{"target": "1",
                 "targetType": "telegram_user_id", "amount": "1"}]}
        async with AsyncTransport(TOKEN, transport=httpx.MockTransport(handler)) as client:
            with self.assertRaises(ProtocolError) as caught:
                await client._request("POST", "/api/v1/mass-payouts", json=body)
        self.assertTrue(caught.exception.ambiguous)
        self.assertEqual(len(seen), 1)

    async def test_async_write_oversize_closes_without_full_read(self):
        stream = _AsyncChunks([b"x" * 50] * 10000)
        async def handler(request):
            self.assertEqual(request.headers["accept-encoding"], "identity")
            return httpx.Response(200, stream=stream)
        async with AsyncTransport(TOKEN, max_response_bytes=100,
                                  transport=httpx.MockTransport(handler)) as client:
            with self.assertRaises(ProtocolError) as caught:
                await client._request("POST", "/api/v1/invoices")
        self.assertTrue(caught.exception.ambiguous)
        self.assertTrue(stream.closed)
        self.assertLess(stream.read_count, 10000)

    async def test_async_parity_and_context_manager(self):
        seen = []
        async def handler(request):
            seen.append(request)
            payload = {"amount": "1.23", "future": 42}
            if request.method == "POST":
                payload.update(id="test", status="active", priceCurrency="TON", priceAmount="3.140")
            return httpx.Response(200, json=payload)
        async with AsyncTransport(TOKEN, transport=httpx.MockTransport(handler)) as client:
            self.assertEqual(await client._request("GET", PUBLIC, auth=False), {"amount": "1.23", "future": 42})
            await client._request("POST", "/api/v1/invoices", json={"priceCurrency": "TON", "priceAmount": Decimal("3.140")})
        self.assertIsNone(seen[0].headers.get("authorization"))
        self.assertEqual(seen[1].headers.get("authorization"), "Bearer " + TOKEN)
        self.assertEqual(json.loads(seen[1].content), {"priceCurrency": "TON", "priceAmount": "3.140"})
        self.assertEqual(seen[1].url.host, TESTNET)

    @patch("xrocket_pay._transport.asyncio.sleep", new_callable=unittest.mock.AsyncMock)
    async def test_async_read_retry_and_write_nonretry(self, sleep):
        responses = iter([httpx.Response(429, headers={"Retry-After": "3"}),
                          httpx.Response(200, json={"ok": True, "balances": []}),
                          httpx.Response(503)])
        async def handler(_request):
            return next(responses)
        async with AsyncTransport(TOKEN, transport=httpx.MockTransport(handler)) as client:
            self.assertEqual(await client._request("GET", PRIVATE), {"ok": True, "balances": []})
            with self.assertRaises(APIError):
                await client._request("POST", "/api/v1/payouts")
        self.assertEqual(sleep.await_count, 1)
        self.assertGreaterEqual(sleep.await_args.args[0], 3)

    async def test_async_cancellation_propagates(self):
        async def handler(_request):
            raise asyncio.CancelledError
        async with AsyncTransport(TOKEN, transport=httpx.MockTransport(handler)) as client:
            with self.assertRaises(asyncio.CancelledError):
                await client._request("GET", PRIVATE)


if __name__ == "__main__":
    unittest.main(verbosity=2)
