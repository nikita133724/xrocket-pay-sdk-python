"""Two extra sandbox coupons for manual redemption only.

Только два отдельных тестовых чека; не запускает предыдущие тесты выплат.
After manual redemption verify the signed webhook and read the run-owned IDs.
If not redeemed within 30 minutes, arrange cancellation of the active fixtures
using this run's private journal; no automatic deletion or redemption.
"""
from __future__ import annotations
import argparse
from decimal import Decimal
import httpx
from xrocket_pay import XRocketPay
from tools.testnet_fixture_checks import (
    ROOT, SMALL, CAPS, Budget, FixtureBlocked, CheckFailure, AmbiguousWrite,
    FixtureGuard, FixtureTransport, Manifest, Runner, fixture_id,
    load_live_settings, money,
)

GROUPS={"multi_cheque": ("multi-cheques", "multi-cheque"),
        "cheque": ("cheques", "cheque")}

class ExtraChequeGuard(FixtureGuard):
    """Narrower than the general fixture runner; one creation per type."""
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self._attempted=set()

    def _validate(self, op):
        allowed_reads={
            ("get_balances","/api/v1/balances"),
            ("list_currencies","/api/v1/currencies"),
            ("get_cheque","/api/v1/cheque"),
            ("get_multi_cheque","/api/v1/multi-cheque")}
        if op.method=="GET" and (op.name,op.path) in allowed_reads:
            return super()._validate(op)
        for group,(plural,singular) in GROUPS.items():
            path="/api/v1/"+plural
            if op.method=="DELETE" and op.path==path and op.name=="delete_"+group:
                return super()._validate(op)
            if op.method=="POST" and op.path==path and op.name=="create_"+group:
                if group in self._attempted:
                    raise FixtureBlocked("only one create attempt per group")
                if not isinstance(op.body,dict):
                    raise FixtureBlocked("missing fixture body")
                asset=op.body.get("asset")
                amount=money(op.body.get("amountPerUser" if group=="multi_cheque" else "amount"))
                if asset not in SMALL or amount!=SMALL[asset]:
                    raise FixtureBlocked("only small fixed sandbox amount")
                super()._validate(op)
                self._attempted.add(group)
                return
        raise FixtureBlocked("extra cheque allowlist denied")

def create_extra(runner, group, asset, amount):
    plural,singular=("/api/v1/"+s for s in GROUPS[group])
    fid=fixture_id()
    op="create_"+group
    body={"clientChequeId":fid,"asset":asset,"description":"SDK test manual fixture",
          "callback":{"payload":{"fixture_id":fid}}}
    if group=="multi_cheque":
        body.update(amountPerUser=str(amount),users=1)
    else:
        body.update(amount=str(amount),targetType="telegram_user_id",target=runner.settings.recipient)
    item=runner.post(op,plural,body,fid)
    ident=runner.own(group,item,fid,"chequeId","clientChequeId",op)
    cleanup=True
    try:
        got=runner.get_owned("get_"+group,singular,"chequeId","cheque_id",ident)
        if got.get("asset")!=asset or got.get("state")!="active" or got.get("deleted"):
            raise CheckFailure("manual fixture not confirmed active")
        # Record the private run-owned identifier before presenting the link.
        print("Manual fixture:",group)
        if runner._link(item):
            cleanup=False
            runner.manifest.record(op,fid,ident,"manual")
        else:
            print("SKIP "+group+" manual link (official testnet link not returned)")
    except AmbiguousWrite:
        cleanup=False
        raise
    finally:
        if cleanup:
            runner.cleanup(group,fid,ident,singular,plural,"chequeId","cheque_id")

def run_extra_cheques(client,guard,manifest,settings):
    runner=Runner(client,guard,manifest,settings)
    try:
        balances=runner.read("get_balances","/api/v1/balances")
        currencies=runner.read("list_currencies","/api/v1/currencies")
        if not isinstance(balances,dict) or not isinstance(currencies,list):
            raise CheckFailure("testnet preflight failed")
        balance={i["asset"]:money(i["available"]) for i in balances.get("balances",[])
                 if isinstance(i,dict) and i.get("asset") in CAPS}
        supported={i["code"] for i in currencies if isinstance(i,dict) and i.get("kind")=="crypto"
                   and i.get("code") in CAPS}
        def choose():
            for asset in ("USDT","TRX"):
                amount=SMALL[asset]
                if asset in supported and min(balance.get(asset,Decimal(0)),guard.budget.remaining(asset))>=amount:
                    balance[asset]-=amount
                    return asset,amount
            raise FixtureBlocked("funded supported sandbox asset missing")
        for group in GROUPS:
            runner.group(group+" manual sandbox fixture",lambda g=group:create_extra(runner,g,*choose()))
        print("Manual links expire by service policy; cancel only still-active fixtures from this private run if unused after 30 minutes.")
        return 1 if runner.failures else 0
    except AmbiguousWrite:
        print("STOP: sandbox mutation outcome unknown; manual reconciliation required; no retries.")
        return 1
    except Exception:
        print("FAIL extra sandbox checks; no further actions")
        return 1

def main(argv=None):
    parser=argparse.ArgumentParser(description="Two manual testnet cheque fixtures only")
    parser.add_argument("--confirm-testnet",action="store_true")
    options=parser.parse_args(argv)
    if not options.confirm_testnet:
        print("SKIP: pass --confirm-testnet for manual sandbox cheque fixtures")
        return 2
    try:
        settings=load_live_settings(False,True)
        guard=ExtraChequeGuard(settings.recipient,settings.token,Budget(),funds_tests=False)
        with Manifest(ROOT/".xrocket-testnet-runs") as manifest:
            transport=FixtureTransport(httpx.HTTPTransport(trust_env=False),guard)
            with XRocketPay(settings.token,environment="testnet",timeout=15,max_read_retries=0,transport=transport) as client:
                return run_extra_cheques(client,guard,manifest,settings)
    except Exception:
        print("FAIL extra sandbox fixture initialization")
        return 1

if __name__=="__main__":
    raise SystemExit(main())
