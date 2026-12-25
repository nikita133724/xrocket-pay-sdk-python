"""Offline testnet withdrawal harness contract / Только фальшивый HTTP и ключ."""
import json
import os
import stat
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from tools import testnet_withdrawal_checks as w

ADDR = "T" + "A" * 33  # Fake passed solely by injected wallet; no real wallet access.
FAKE_KEY = "3a" * 32
TOKEN = "fixture-testnet-token"
BASE = "https://pay.api.testnet.xrocket.exchange"
LINK = "https://t.me/xrocket_testnet_bot/app?startapp=withdraw-fixture"
QUOTA = {"withdrawMinSize": "0.000001", "withdrawFee": "5", "withdrawFeeAsset": "TRX", "precision": 6}
BAL = {"balances": [{"asset": "TRX", "available": "500"}]}


class Simulation:
    def __init__(self, path, *, mutation=None, status="COMPLETED"):
        self.area, self.mutation, self.status = path, mutation, status
        self.requests = []
        self.post_bodies = []
        self.count_quotas = 0

    def request(self, req):
        self.requests.append((req.method, req.url.path))
        p = req.url.path
        assert req.headers["authorization"] == "Bearer " + TOKEN
        if p == "/api/v1/balances":
            return httpx.Response(200, json=BAL)
        if p == "/api/v1/withdrawal-quotas":
            self.count_quotas += 1
            q = dict(QUOTA)
            if self.mutation == "fee_changed" and self.count_quotas > 1:
                q["withdrawFee"] = "9"
            if self.mutation == "bad_quota":
                q["withdrawFeeAsset"] = "BTC"
            return httpx.Response(200, json=q)
        if req.method == "POST":
            body = json.loads(req.content)
            self.post_bodies.append(body)
            assert body["address"] == ADDR and body["asset"] == body["network"] == "TRX"
            assert Decimal(body["amount"]) == Decimal("0.01")
            if p == "/api/v1/withdrawals":
                saved = json.loads((self.area / "direct-intent.json").read_text())
                assert body["clientWithdrawalId"] == saved["client_id"]
                if self.mutation == "timeout":
                    raise httpx.ReadTimeout("fake network token", request=req)
                if self.mutation == "suspended":
                    return httpx.Response(400, json={"type": "/api/problems/network_is_suspended"})
                if self.mutation == "redirect":
                    return httpx.Response(307, headers={"Location": "https://pay.api.xrocket.exchange/"})
            else:
                assert p == "/api/v1/withdrawal-link"
                assert (self.area / "link-intent.json").is_file()
                assert "clientWithdrawalId" not in body
                if self.mutation == "link_timeout":
                    raise httpx.ReadTimeout("unknown", request=req)
                u = "https://t.me/xRocket?start=bad" if self.mutation == "bad_link" else LINK
                return httpx.Response(201, json={"telegramMiniAppLink": u, "webLink": "https://unrelated.invalid/x"})
        else:
            assert p == "/api/v1/withdrawal"
            assert req.url.params["clientWithdrawalId"].startswith("sdk-wd-")
        addr = "T" + "B" * 33 if self.mutation == "mismatch" else ADDR
        data = {"withdrawalId": "27", "network": "TRX", "asset": "TRX", "address": addr,
                "amount": "0.010000", "txHash": "deadc0de"}
        if self.status is not None:
            data["status"] = self.status
        return httpx.Response(201 if req.method == "POST" else 200, json=data)

    def perform(self, *, reconcile=False):
        return w.perform(TOKEN, self.area, reconcile=reconcile, inner=httpx.MockTransport(self.request),
                         wallet=lambda: (ADDR, FAKE_KEY))


def test_fixture_uses_actual_sdk_exact_requests_and_durable_nonreplay(tmp_path):
    s = Simulation(tmp_path / "run")
    report = s.perform()
    assert report["direct_status"] == "COMPLETED" and report["withdrawal_id"] == "27"
    assert report["link_status"] == "AWAITING_HUMAN" and report["link_fee_ceiling_trx"] == "6.98"
    assert w.read_link(s.area) == LINK
    assert s.requests.count(("GET", "/api/v1/withdrawal-quotas")) == 2
    assert s.requests.count(("GET", "/api/v1/balances")) == 2
    assert len(s.post_bodies) == 2 and ("GET", "/api/v1/withdrawals") not in s.requests
    assert FAKE_KEY not in str(report) and TOKEN not in str(report) and LINK not in str(report)
    for p in s.area.iterdir():
        assert stat.S_IMODE(p.stat().st_mode) == 0o600
        if p.name != "testnet-tron.key":
            assert FAKE_KEY not in p.read_text()
    assert stat.S_IMODE(s.area.stat().st_mode) == 0o700
    with pytest.raises(w.Halt):
        s.perform()
    assert len(s.post_bodies) == 2
    assert s.perform(reconcile=True)["direct_status"] == "COMPLETED"
    assert len(s.post_bodies) == 2


@pytest.mark.parametrize(("mutation", "posts", "word"), [
    ("timeout", 1, "UNKNOWN"), ("redirect", 1, "UNKNOWN"),
    ("suspended", 1, "SKIP"), ("mismatch", 1, "UNKNOWN"),
    # The SDK now rejects a malformed 2xx link at the transport boundary.
    # A POST was attempted, so outcome is ambiguous rather than a usable link.
    ("bad_link", 2, r"UNKNOWN withdrawal link outcome.*never resend"), ("link_timeout", 2, "UNKNOWN"),
    ("fee_changed", 1, "SKIP"), ("bad_quota", 0, "SKIP"),
])
def test_fail_closed_and_never_resubmit(tmp_path, mutation, posts, word):
    s = Simulation(tmp_path / "run", mutation=mutation)
    with pytest.raises(w.Halt, match=word):
        s.perform()
    assert len(s.post_bodies) == posts
    if mutation == "bad_link":
        assert (s.area / "link-intent.json").is_file()
        assert not (s.area / "confirmation-link.private").exists()
    if posts:
        with pytest.raises(w.Halt):
            s.perform()
        assert len(s.post_bodies) == posts


def test_reconcile_after_lost_reply_is_read_only(tmp_path):
    s = Simulation(tmp_path / "run", mutation="timeout")
    with pytest.raises(w.Halt):
        s.perform()
    s.mutation = None
    r = s.perform(reconcile=True)
    assert r["withdrawal_id"] == "27" and r["direct_status"] == "COMPLETED"
    assert len(s.post_bodies) == 1
    assert not (s.area / "link-intent.json").exists()


@pytest.mark.parametrize("status", ["CREATED", "FAIL", None, "unknown-future-status"])
def test_sandbox_status_report_never_claims_chain_settlement(tmp_path, status):
    s = Simulation(tmp_path / "run", status=status)
    if status == "FAIL":
        with pytest.raises(w.Halt, match="FAIL"):
            s.perform()
        assert len(s.post_bodies) == 1
    else:
        r = s.perform()
        assert r["direct_status"] == (status if status == "CREATED" else "NOT_CONFIRMED")
        assert "chain" not in {k for k in r if k == "chain_confirmed" and r[k] is True}


@pytest.mark.parametrize("q,b", [
    ({**QUOTA, "precision": True}, BAL), ({**QUOTA, "precision": 1}, BAL),
    ({**QUOTA, "withdrawMinSize": "0.02"}, BAL), ({**QUOTA, "withdrawFee": "6.0"}, BAL),
    ({**QUOTA, "withdrawFee": "NaN"}, BAL), ({**QUOTA, "withdrawMinSize": "-1"}, BAL),
    ({**QUOTA, "withdrawFeeAsset": "ETH"}, BAL), (QUOTA, {"balances": []}),
    (QUOTA, {"balances": [BAL["balances"][0], BAL["balances"][0]]}),
    (QUOTA, {"balances": [{"asset": "TRX", "available": "5.009"}]}),
])
def test_unusable_quota_or_balance_blocks(q,b):
    with pytest.raises(w.Halt, match="SKIP"):
        w.fee_for(q, b, reserved=Decimal("0"), remaining_actions=2)


@pytest.mark.parametrize("url", [
    "https://t.me/xrocket?start=abc", "https://t.me/other?start=abc", "http://t.me/xrocket_testnet_bot?start=abc",
    "https://t.me:443/xrocket_testnet_bot?start=abc", "https://u@t.me/xrocket_testnet_bot?start=abc",
    "https://t.me/xrocket_testnet_bot?start=abc&redirect=not-ok", "https://t.me/xrocket_testnet_bot?start=abc#f",
    "https://t.me/xrocket_testnet_bot?start=%0A", "https://t.me/xrocket_testnet_bot?start=abc\n",
])
def test_unsafe_payment_link_is_never_output(url):
    assert w.safe_link({"telegramBotLink": url}) is None


@pytest.mark.parametrize("url,method", [
    ("https://pay.api.xrocket.exchange/api/v1/balances", "GET"),
    (BASE + "/api/v1/withdrawals", "GET"), (BASE + "/api/v1/withdrawals", "POST"),
    (BASE + "/api/v1/withdrawal?withdrawalId=foreign", "GET"),
    (BASE + "/api/v1/withdrawal-quotas?asset=BTC&network=TRX", "GET"),
    (BASE + "/api/v1/balances?p=secret", "GET"), (BASE + "/api/v1/%62alances", "GET"),
    (BASE + "/api/v1/balances", "DELETE"), (BASE.replace("https:", "http:") + "/api/v1/balances", "GET"),
])
def test_transport_rejects_noncanonical_operation(url, method):
    g = w.Guard(httpx.MockTransport(lambda r: pytest.fail("passed guard")))
    with pytest.raises(w.Halt):
        g.handle_request(httpx.Request(method, url, headers={"Authorization":"Bearer stub"}))


def test_wrong_recipient_and_double_post_cannot_pass_transport():
    calls = []
    g = w.Guard(httpx.MockTransport(lambda r: (calls.append(1), httpx.Response(201))[1]))
    cid = "sdk-wd-" + "7"*32
    g.bind(ADDR, cid)
    g.permit("direct")
    payload = {"address":ADDR,"asset":"TRX","network":"TRX","amount":"0.01","clientWithdrawalId":cid}
    def send(data):
        return g.handle_request(httpx.Request("POST", BASE + "/api/v1/withdrawals",json=data,
                                              headers={"Authorization":"Bearer stub"}))
    for changes in ({"address": "T"+"B"*33}, {"asset":"USDT"}, {"amount":"1"}, {"comment":"extra"}):
        with pytest.raises(w.Halt):
            send(dict(payload, **changes))
    send(payload)
    with pytest.raises(w.Halt):
        send(payload)
    assert calls == [1]


def test_no_opt_in_no_environment_or_http(monkeypatch, capsys):
    monkeypatch.setattr(w, "load_settings", lambda **kw: pytest.fail("read real config"))
    for args in ([], ["--confirm-testnet"], ["--submit", "--confirm-testnet"]):
        assert w.main(args) != 0
    assert "Bearer" not in capsys.readouterr().out


def test_symlink_dir_and_unprotected_journal_blocked(tmp_path):
    real = tmp_path / "dir"
    real.mkdir(mode=0o700)
    alias = tmp_path / "alias"
    alias.symlink_to(real, target_is_directory=True)
    with pytest.raises(w.Halt):
        Simulation(alias).perform(reconcile=True)
    p = real / "direct-intent.json"
    p.write_text("{}")
    p.chmod(0o644)
    with pytest.raises(w.Halt):
        Simulation(real).perform(reconcile=True)


def test_optional_tronpy_generates_a_valid_offline_address_not_an_external_account():
    keys = pytest.importorskip("tronpy.keys")
    a,k = w.make_wallet()
    assert keys.PrivateKey.fromhex(k).public_key.to_base58check_address() == a


def test_guard_rejects_pair_array_masquerading_as_json_object():
    g = w.Guard(httpx.MockTransport(lambda r: pytest.fail("array forwarded")))
    g.bind(ADDR, "sdk-wd-"+"d"*32)
    g.permit("direct")
    req = httpx.Request("POST", BASE+"/api/v1/withdrawals", json=list(g.body("direct").items()),
                        headers={"Authorization":"Bearer stub"})
    with pytest.raises(w.Halt):
        g.handle_request(req)


def test_nonstring_error_type_is_not_used_as_a_diagnostic():
    from xrocket_pay.errors import APIError
    e = APIError(status_code=400, problem={"type": {"detail": "unknown"}})
    msg = str(w.failure("direct withdrawal", e))
    assert "REJECTED" in msg and "unknown" not in msg


class LinkRecovery(Simulation):
    def __init__(self, path, *, mutation=None, absent_status=404, absent_type="/api/problems/app_withdrawal_not_found"):
        super().__init__(path, mutation=mutation)
        self.absent_status, self.absent_type = absent_status, absent_type

    def request(self, req):
        if req.method == "GET" and req.url.path == "/api/v1/withdrawal":
            self.requests.append((req.method, req.url.path))
            m = json.loads((self.area / "direct-intent.json").read_text())
            assert req.url.params.multi_items() == [("clientWithdrawalId", m["client_id"])]
            if self.absent_status == 200:
                return httpx.Response(200, json={"withdrawalId":"27", "network":"TRX", "asset":"TRX", "address":ADDR, "amount":"0.01", "status":"CREATED"})
            if self.absent_status is None:
                raise httpx.ReadTimeout("fake network token", request=req)
            return httpx.Response(self.absent_status, json={"type": self.absent_type, "detail": "secret-must-not-log"})
        if req.method == "POST" and req.url.path == "/api/v1/withdrawal-link" and self.mutation == "link_rejected":
            self.requests.append((req.method, req.url.path))
            self.post_bodies.append(json.loads(req.content))
            assert (self.area / "link-intent.json").is_file()
            return httpx.Response(400, json={"type":"/api/problems/withdrawal_asset_not_allowed", "detail":"secret-must-not-log"})
        return super().request(req)

    def recovery(self):
        return w.perform(TOKEN, self.area, link_only_after_rejected=True, inner=httpx.MockTransport(self.request),
                         wallet=lambda: pytest.fail("new recipient or wallet generated"))


def rejected_fixture(tmp_path):
    s = Simulation(tmp_path / "run", mutation="suspended")
    with pytest.raises(w.Halt):
        s.perform()
    assert len(s.post_bodies) == 1
    assert (s.area / "direct-intent.json").exists()
    assert not (s.area / "link-intent.json").exists()
    return s.area


def test_recovery_with_same_owned_recipient_one_link_post_after_confirmed_404(tmp_path):
    area = rejected_fixture(tmp_path)
    original_key = (area/"testnet-tron.key").read_text()
    original_intent = (area/"direct-intent.json").read_text()
    s = LinkRecovery(area)
    report = s.recovery()
    assert report["link_status"] == "AWAITING_HUMAN"
    assert report["direct_status"] == "NOT_FOUND_AFTER_REJECTION"
    assert report["direct_lookup_http"] == 404 and report["recipient"] == ADDR
    assert report["link_fee_ceiling_trx"] == "6.98" and report["chain_confirmed"] is False
    assert s.requests == [("GET","/api/v1/withdrawal"),("GET","/api/v1/withdrawal-quotas"),("GET","/api/v1/balances"),("POST","/api/v1/withdrawal-link")]
    assert w.read_link(area) == LINK
    assert (area/"testnet-tron.key").read_text() == original_key
    assert (area/"direct-intent.json").read_text() == original_intent
    with pytest.raises(w.Halt):
        s.recovery()
    assert len(s.post_bodies) == 1


@pytest.mark.parametrize("http_status,kind", [
    (200, None), (400, "/api/problems/app_withdrawal_not_found"),
    (401, "/api/problems/unauthorized"), (404, "/api/problems/network_not_found"),
    (404, None), (502, "/api/problems/app_withdrawal_not_found"), (None, None)
])
def test_recovery_must_receive_typed_not_found_from_exact_get(tmp_path, http_status, kind):
    s = LinkRecovery(rejected_fixture(tmp_path), absent_status=http_status, absent_type=kind)
    with pytest.raises(w.Halt) as e:
        s.recovery()
    assert "secret-must-not-log" not in str(e.value)
    assert not s.post_bodies and not (s.area/"link-intent.json").exists()


def test_recovery_banned_if_direct_receipt_exists_even_when_lookup_returns_404(tmp_path):
    old = Simulation(tmp_path / "run", mutation="link_timeout")
    with pytest.raises(w.Halt):
        old.perform()
    s = LinkRecovery(old.area)
    with pytest.raises(w.Halt):
        s.recovery()
    assert s.requests == []


@pytest.mark.parametrize("mutation",["link_timeout","link_rejected","bad_link"])
def test_failed_recovery_is_not_replayed_and_only_safe_type_is_reported(tmp_path, mutation):
    s = LinkRecovery(rejected_fixture(tmp_path), mutation=mutation)
    with pytest.raises(w.Halt) as e:
        s.recovery()
    if mutation == "link_rejected":
        assert "/api/problems/withdrawal_asset_not_allowed" in str(e.value)
    assert "secret-must-not-log" not in str(e.value)
    assert len(s.post_bodies) == 1
    with pytest.raises(w.Halt):
        s.recovery()
    assert len(s.post_bodies) == 1


@pytest.mark.parametrize("typ", ["/api/problems/withdrawal_incorrect_address","/api/problems/network_is_suspended"])
def test_api_diagnostic_includes_only_sanitized_type(typ):
    from xrocket_pay.errors import APIError
    e = APIError(status_code=400, problem={"type":typ, "detail":"private-example", "instance":"private-id"})
    note = str(w.failure("withdrawal link", e))
    assert typ in note
    assert "private" not in note


@pytest.mark.parametrize("typ", ["/api/problems/a-secret", "/api/problems/a/\nb", "/api/problems/"+"a"*300, "https://nonofficial.invalid/a", 123, {"secret":"private"}])
def test_unsafe_type_is_not_reported(typ):
    from xrocket_pay.errors import APIError
    e = APIError(status_code=400, problem={"type":typ, "detail":"private-example"})
    assert "/api/problems/" not in str(w.failure("withdrawal link", e))


def test_recovery_requires_explicit_quoted_fee_optin(monkeypatch, capsys):
    monkeypatch.setattr(w, "load_settings", lambda **kw: pytest.fail("read real config"))
    assert w.main(["--confirm-testnet","--link-only-after-rejected"]) != 0
    assert w.main(["--accept-quoted-fees","--link-only-after-rejected"]) != 0
    assert "Bearer" not in capsys.readouterr().out
