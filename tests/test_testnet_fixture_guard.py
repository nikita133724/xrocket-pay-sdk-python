"""Offline testnet fixture guards / Офлайн-тесты контролируемого стенда."""
import json
from decimal import Decimal
import os

import httpx
import pytest

from tools.testnet_fixture_checks import (
    Budget, FixtureBlocked, FixtureGuard, FixtureTransport, Manifest,
    Operation, fixture_id, run_fixture_checks, FixtureSettings,
)
from xrocket_pay import XRocketPay

HOST = "https://pay.api.testnet.xrocket.exchange"
RECIPIENT = "123456789"   # synthetic, never a real credential


def test_budget_does_not_restore_after_cancellation():
    budget = Budget()
    budget.reserve("USDT", Decimal("1.9"))
    assert budget.remaining("USDT") == Decimal("0.1")
    with pytest.raises(FixtureBlocked):
        budget.reserve("USDT", Decimal("0.2"))
    with pytest.raises(FixtureBlocked):
        budget.reserve("BTC", Decimal("0.001"))
    with pytest.raises(FixtureBlocked):
        budget.reserve("TRX", Decimal("-1"))


def payout(target=RECIPIENT, amount="0.1"):
    fid = fixture_id()
    return Operation("create_payout", "POST", "/api/v1/payouts",
                     body={"asset": "USDT", "amount": amount,
                           "targetType": "telegram_user_id", "target": target,
                           "clientPayoutId": fid,
                           "callback": {"payload": {"fixture_id": fid}}}, client_id=fid)


@pytest.mark.parametrize("operation", [
    payout(target="9999999"),
    payout(amount="20"),
    Operation("withdraw", "POST", "/api/v1/withdrawals", body={}),
    Operation("withdrawal_link", "POST", "/api/v1/withdrawal-link", body={}),
    Operation("unexpected", "POST", "/api/v1/other", body={}),
    Operation("delete_invoice", "DELETE", "/api/v1/invoice", query={"invoiceId": "foreign"}),
])
def test_guard_rejects_unauthorised_mutations(operation):
    guard = FixtureGuard(RECIPIENT, "synthetic-token", Budget(), funds_tests=True)
    with pytest.raises(FixtureBlocked):
        with guard.arm(operation):
            pytest.fail("guard should reject before any HTTP request")


def test_payout_requires_separate_funds_switch():
    guard = FixtureGuard(RECIPIENT, "synthetic-token", Budget(), funds_tests=False)
    with pytest.raises(FixtureBlocked):
        with guard.arm(payout()):
            pytest.fail("payout not permitted")


def test_single_use_transport_blocks_wrong_hosts_and_replay():
    operation = payout()
    guard = FixtureGuard(RECIPIENT, "synthetic-token", Budget(), funds_tests=True)
    hits = []
    def handler(req):
        hits.append(req)
        return httpx.Response(201, json={})
    with httpx.Client(transport=FixtureTransport(httpx.MockTransport(handler), guard)) as c:
        with guard.arm(operation):
            for bad in ("https://pay.api.xrocket.exchange", "http://pay.api.testnet.xrocket.exchange",
                        "https://pay.api.testnet.xrocket.exchange.evil.example"):
                with pytest.raises(FixtureBlocked):
                    c.post(bad + operation.path, json=operation.body)
            headers = {"Authorization": "Bearer synthetic-token"}
            assert c.post(HOST + operation.path, json=operation.body, headers=headers).status_code == 201
            with pytest.raises(FixtureBlocked):
                c.post(HOST + operation.path, json=operation.body, headers=headers)
    assert len(hits) == 1


def test_journal_private_and_minimal(tmp_path):
    with Manifest(tmp_path / "runs") as manifest:
        fid = fixture_id()
        manifest.record("create_invoice", fid, None, "planned")
        manifest.record("create_invoice", fid, "fixture-response-id", "active")
        data = [json.loads(l) for l in manifest.path.read_text().splitlines()]
        assert data[0]["status"] == "planned"
        assert data[1]["resource_id"] == "fixture-response-id"
        assert set(data[0]) <= {"operation", "client_id", "resource_id", "status"}
        assert os.stat(manifest.path).st_mode & 0o777 == 0o600
        assert os.stat(manifest.path.parent).st_mode & 0o777 == 0o700


def fake_server(manifest, fail_first_write=False):
    calls, fixtures = [], {}
    def handle(req):
        method, path = req.method, req.url.path
        calls.append((method, path))
        if method != "GET" and path != "/api/v1/swap/estimate":
            records = [json.loads(line) for line in manifest.path.read_text().splitlines()]
            assert records[-1]["status"] == "planned"   # fsynced journal before request
            if method in ("PUT", "DELETE"):
                assert records[-1]["resource_id"] in (req.url.params.get("invoiceId"),
                                                       req.url.params.get("chequeId"))
                assert records[-1]["resource_id"] is not None
            if fail_first_write:
                return httpx.Response(500, json={"type": "/api/problems/internal"})
        if path == "/api/v1/balances":
            return httpx.Response(200, json={"balances": [
                {"asset": a, "available": "500", "balance": "500", "holds": "0"}
                for a in ("USDT", "TRX")]})
        if path == "/api/v1/currencies":
            return httpx.Response(200, json=[
                {"code": a, "title": a, "kind": "crypto", "networks": [{"code": "TRX"}]}
                for a in ("USDT", "TRX")])
        if path == "/api/v1/app-info":
            return httpx.Response(200, json={"id": "test-app", "name": "test", "feePercents": 0})
        if path == "/api/v1/swap/assets-in" or path == "/api/v1/swap/assets-out":
            return httpx.Response(200, json={"items": [{"code": "TRX"}, {"code": "USDT"}]})
        if path == "/api/v1/swap/params":
            return httpx.Response(200, json={"params": {"minAmount": "0.1", "maxAmount": "100"}})
        if path == "/api/v1/swap/estimate":
            b = json.loads(req.content)
            return httpx.Response(201, json={"fromAsset": b["fromAsset"], "toAsset": b["toAsset"],
                                             "fromAmount": b["amount"], "toAmount": "0.1", "rate": "0.1"})
        if method == "POST" and path == "/api/v1/swap":
            b = json.loads(req.content)
            item = {"id": "res-swap", "status": "completed", "fromAsset": b["fromAsset"],
                    "toAsset": b["toAsset"], "fromAmount": b["amount"], "toAmount": "0.1",
                    "rate": "0.1", "clientOrderId": b["clientOrderId"]}
            fixtures["res-swap"] = item
            return httpx.Response(201, json=item)
        if method == "POST" and path in ("/api/v1/payouts", "/api/v1/mass-payouts"):
            b = json.loads(req.content)
            if path.endswith("mass-payouts"):
                b = dict(b["payouts"][0], asset=b["asset"])
            assert b["target"] == RECIPIENT
            item = {"payoutId": "res-" + b["clientPayoutId"], "clientPayoutId": b["clientPayoutId"],
                    "status": "finished", "asset": b["asset"], "amount": b["amount"],
                    "target": "resolved-user", "targetType": "user_id"}
            fixtures[item["payoutId"]] = item
            response = {"successPayouts": [item], "errorPayouts": []} if path.endswith("mass-payouts") else item
            return httpx.Response(201, json=response)
        if method == "POST" and path == "/api/v1/invoices/payments/address":
            b = json.loads(req.content)
            invoice = fixtures[req.url.params["invoiceId"]]
            return httpx.Response(201, json={"address": "synthetic-test-address",
                                             "payCurrency": invoice["priceCurrency"],
                                             "payNetwork": b["payNetwork"],
                                             "expiresAt": "2027-01-01T00:00:00Z"})
        if method == "POST":
            b = json.loads(req.content)
            fid = b.get("clientInvoiceId", b.get("clientChequeId"))
            ident = "res-" + fid
            if "invoices" in path:
                item = {"id": ident, "clientInvoiceId": fid, "status": "active", "priceCurrency": b["priceCurrency"],
                        "priceAmount": b["priceAmount"], "links": {}}
            else:
                item = {"chequeId": ident, "clientChequeId": fid, "asset": b["asset"], "state": "active",
                        "amount": b.get("amount", b.get("amountPerUser")), "users": b.get("users", 1),
                        "deleted": False, "description": b.get("description"), "links": {}}
                if "amountPerUser" in b:
                    item["amountPerUser"] = b["amountPerUser"]
                    item["amount"] = format(Decimal(b["amountPerUser"]) * b["users"], "f")
            fixtures[ident] = item
            return httpx.Response(201, json=item)
        ident = next((req.url.params.get(k) for k in ("invoiceId", "chequeId", "payoutId")
                      if req.url.params.get(k)), None)
        if path.startswith("/api/v1/swap/res-"):
            ident = path.rsplit("/", 1)[-1]
        if path == "/api/v1/invoice/payments":
            return httpx.Response(200, json={"items": [], "pagination": {"total": 0, "next": None}})
        if ident is not None:
            item = fixtures[ident]
            if method == "PUT":
                item["description"] = json.loads(req.content)["description"]
            if method == "DELETE":
                if "invoiceId" in req.url.params:
                    item["status"] = "cancelled"
                else:
                    item["deleted"] = True
                return httpx.Response(204)
            return httpx.Response(200, json=item)
        return httpx.Response(200, json={"items": [], "pagination": {"total": 0, "next": None}})
    return handle, calls


def test_full_fixture_run_synthetic_only(tmp_path, capsys):
    with Manifest(tmp_path / "runs") as manifest:
        handler, calls = fake_server(manifest)
        settings = FixtureSettings("synthetic-token", RECIPIENT, True, False)
        guard = FixtureGuard(RECIPIENT, settings.token, Budget(), funds_tests=True)
        with XRocketPay(settings.token, environment="testnet",
                        max_read_retries=0,
                        transport=FixtureTransport(httpx.MockTransport(handler), guard)) as client:
            code = run_fixture_checks(client, guard, manifest, settings)
        assert code == 0
        assert ("POST", "/api/v1/payouts") in calls
        assert ("POST", "/api/v1/mass-payouts") in calls
        assert ("POST", "/api/v1/swap") in calls
        assert ("POST", "/api/v1/invoices/payments/address") in calls
        assert ("DELETE", "/api/v1/invoice") in calls
        assert guard.budget.remaining("USDT") >= 0
        assert guard.budget.remaining("TRX") >= 0
        assert not any(path in ("/api/v1/withdrawals", "/api/v1/withdrawal-link")
                       for method, path in calls if method == "POST")
        journal = manifest.path.read_text()
        assert "synthetic-token" not in journal and RECIPIENT not in journal
    output = capsys.readouterr().out
    assert "synthetic-token" not in output and RECIPIENT not in output


def test_ambiguous_write_stops_all_mutations(tmp_path):
    with Manifest(tmp_path / "runs") as manifest:
        handler, calls = fake_server(manifest, fail_first_write=True)
        settings = FixtureSettings("synthetic-token", RECIPIENT, True, False)
        guard = FixtureGuard(RECIPIENT, settings.token, Budget(), funds_tests=True)
        with XRocketPay(settings.token, environment="testnet", max_read_retries=0,
                        transport=FixtureTransport(httpx.MockTransport(handler), guard)) as client:
            code = run_fixture_checks(client, guard, manifest, settings)
        assert code != 0
        assert len([m for m, p in calls if m != "GET"]) == 1
        assert "ambiguous" in manifest.path.read_text()


def test_duplicate_400_stops_all_mutations(tmp_path):
    with Manifest(tmp_path / "runs") as manifest:
        handler, calls = fake_server(manifest)
        writes = []
        def duplicate(req):
            if req.method != "GET":
                writes.append(req)
                return httpx.Response(400, json={"type": "/api/problems/client_id_already_taken",
                                                  "kind": "conflict"})
            return handler(req)
        settings = FixtureSettings("synthetic-token", RECIPIENT, True, False)
        guard = FixtureGuard(RECIPIENT, settings.token, Budget(), funds_tests=True)
        with XRocketPay(settings.token, environment="testnet", max_read_retries=0,
                        transport=FixtureTransport(httpx.MockTransport(duplicate), guard)) as client:
            code = run_fixture_checks(client, guard, manifest, settings)
        assert code != 0 and len(writes) == 1
        assert "ambiguous" in manifest.path.read_text()


def test_swap_read_only_alternative_route_when_first_exceeds_cap(tmp_path):
    with Manifest(tmp_path / "runs") as manifest:
        handler, calls = fake_server(manifest)
        chosen = []
        def route(req):
            if req.url.path == "/api/v1/swap/params" and req.url.params.get("assetIn") == "TRX":
                return httpx.Response(200, json={"params": {"minAmount": "100", "maxAmount": "1000"}})
            if req.url.path == "/api/v1/swap" and req.method == "POST":
                chosen.append(json.loads(req.content)["fromAsset"])
            return handler(req)
        settings = FixtureSettings("synthetic-token", RECIPIENT, True, False)
        guard = FixtureGuard(RECIPIENT, settings.token, Budget(), funds_tests=True)
        with XRocketPay(settings.token, environment="testnet", max_read_retries=0,
                        transport=FixtureTransport(httpx.MockTransport(route), guard)) as client:
            code = run_fixture_checks(client, guard, manifest, settings)
        assert code == 0 and chosen == ["USDT"]
