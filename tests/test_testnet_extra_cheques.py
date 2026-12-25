"""Only synthetic local tests; never use real credentials."""
import json
from decimal import Decimal
import httpx
import pytest
from tools.testnet_fixture_checks import Budget, FixtureBlocked, FixtureSettings, FixtureTransport, Manifest, Operation
from tools.testnet_extra_cheques import ExtraChequeGuard, run_extra_cheques, main
from xrocket_pay import XRocketPay

@pytest.mark.parametrize("fail_first,valid_link,expected_posts,expected_manual", [
    (False, True, 2, 2), (False, False, 2, 0), (True, True, 1, 0),
])
def test_extra_run(tmp_path, capsys, fail_first, valid_link, expected_posts, expected_manual):
    settings = FixtureSettings("fake-token", "123", False, True)
    guard = ExtraChequeGuard(settings.recipient, settings.token, Budget(), funds_tests=False)
    calls, fixtures = [], {}
    with Manifest(tmp_path / "runs") as manifest:
        def mock(req):
            method, path = req.method, req.url.path
            calls.append((method,path))
            if path == "/api/v1/balances":
                return httpx.Response(200,json={"balances":[{"asset":"USDT","available":"500"}]})
            if path == "/api/v1/currencies":
                return httpx.Response(200,json=[{"code":"USDT","kind":"crypto"}])
            if method == "POST":
                assert path in ("/api/v1/cheques","/api/v1/multi-cheques")
                assert json.loads(manifest.path.read_text().splitlines()[-1])["status"] == "planned"
                b=json.loads(req.content)
                if fail_first:
                    return httpx.Response(500,json={"type":"/api/problems/internal"})
                if path.endswith("multi-cheques"):
                    assert b["users"] == 1 and b["amountPerUser"] == "0.1"
                else:
                    assert b["target"] == "123" and b["amount"] == "0.1"
                ident="res-"+b["clientChequeId"]
                item={"chequeId":ident, **b, "state":"active","deleted":False,
                    "links":({"telegramMiniAppLink":"https://t.me/xrocket_testnet_bot/app?startapp=mc_fake"} if valid_link and path.endswith("multi-cheques") else {"telegramBotLink":("https://t.me/xrocket_testnet_bot?start=fake" if valid_link else "https://t.me/xrocket_bot?start=fake")})}
                if path.endswith("multi-cheques"):
                    item["amount"] = format(Decimal(b["amountPerUser"]) * b["users"], "f")
                fixtures[ident]=item
                return httpx.Response(201,json=item)
            ident=req.url.params.get("chequeId")
            if method == "DELETE":
                fixtures[ident]["deleted"]=True
                return httpx.Response(204)
            if ident:
                return httpx.Response(200,json=fixtures[ident])
            raise AssertionError("Unexpected endpoint")
        with XRocketPay(settings.token, environment="testnet", max_read_retries=0,
            transport=FixtureTransport(httpx.MockTransport(mock),guard)) as client:
            code=run_extra_cheques(client,guard,manifest,settings)
        journal=[json.loads(line) for line in manifest.path.read_text().splitlines()]
        assert sum(r["status"]=="manual" for r in journal)==expected_manual
        assert sum(m=="POST" for m,p in calls)==expected_posts
        assert sum(m=="DELETE" for m,p in calls)==(2 if not valid_link else 0)
        assert code==(1 if fail_first else 0)
    out=capsys.readouterr().out
    assert out.count("PRIVATE TESTNET FIXTURE LINK")==expected_manual
    assert "fake-token" not in out
    assert "https://t.me/xrocket_bot?" not in out

def test_missing_confirmation_does_not_read_env(monkeypatch):
    def forbidden(*args): raise AssertionError("must not read env")
    monkeypatch.setattr("tools.testnet_extra_cheques.load_live_settings", forbidden)
    assert main([]) == 2

def test_extra_guard_rejects_noncheque():
    guard=ExtraChequeGuard("123","fake-token",Budget(),funds_tests=False)
    with pytest.raises(FixtureBlocked), guard.arm(Operation("get_balances","GET","/api/v1/app-info")):
        pytest.fail("unrelated endpoint allowed")
@pytest.mark.parametrize("key,link,valid", [
    ("telegramBotLink","https://t.me/xrocket_testnet_bot?start=t_abc",True),
    ("telegramMiniAppLink","https://t.me/xrocket_testnet_bot/app?startapp=mc_abc",True),
    ("telegramMiniAppLink","https://t.me/xRocket/app?startapp=mc_abc",False),
    ("telegramMiniAppLink","https://t.me/xrocket_testnet_bot/other?startapp=mc_abc",True),
    ("telegramMiniAppLink","https://t.me/xrocket_testnet_bot/other/path?startapp=mc_abc",False),
    ("telegramMiniAppLink","https://user@t.me/xrocket_testnet_bot/app?startapp=mc_abc",False),
    ("telegramMiniAppLink","https://t.me/xrocket_testnet_bot/app?startapp=mc_abc#frag",False),
    ("telegramMiniAppLink","https://t.me/xrocket_testnet_bot/app?startapp=mc_abc&foo=",False),
    ("telegramMiniAppLink","https://t.me/xrocket_testnet_bot/app?startapp=mc_abc&startapp=mc_abc",False),
    ("telegramMiniAppLink","https://t.me/xrocket_testnet_bot/app?startapp=mc_%61bc",False),
    ("telegramMiniAppLink","https://t.me.evil.org/xrocket_testnet_bot/app?startapp=mc_abc",False),
    ("telegramMiniAppLink","https://t.me/xrocket_testnet_bot/app?start=mc_abc",False),
    ("telegramMiniAppLink","https://t.me/xrocket_testnet_bot/app?startapp=mc_abc\n",False),
])
def test_exact_link(key,link,valid,capsys):
    from tools.testnet_fixture_checks import Runner
    result=Runner(None,None,None,None)._link({"links":{key:link}})
    assert result is valid
    out=capsys.readouterr().out
    assert (link in out) is valid