"""Synthetic payout planning/reconciliation, entirely offline / Без реальных выплат."""
import asyncio
from dataclasses import FrozenInstanceError
from decimal import Decimal as D, localcontext

import httpx
import pytest

from xrocket_pay import AsyncXRocketPay, XRocketPay
from xrocket_pay.payouts import (
    PayoutEntry, MassPayoutPlan, PayoutPlanningError, calculate_mass_payout_plan,
    plan_mass_payouts, async_plan_mass_payouts, reconcile_mass_payouts,
)


def entry(i=1, **over):
    fields = dict(target=str(10000000+i), amount="0.1", client_payout_id=f"fixture-{i}",
                  description=f"private-description-{i}")
    fields.update(over)
    return PayoutEntry(**fields)


def balance(available="1"):
    return {"balances":[{"asset":"USDT", "available":available, "balance":"100", "holds":"99"}]}


def plan(*entries, available="10"):
    return calculate_mass_payout_plan(asset="USDT", payouts=entries or [entry()], balances=balance(available))


def success(e, *, status="finished", **over):
    row = dict(payoutId=f"provider-{e.client_payout_id}", clientPayoutId=e.client_payout_id,
               target="42", targetType="user_id", asset="USDT", amount=str(e.amount), status=status)
    row.update(over)
    return row


def rejection(e, **over):
    row = dict(clientPayoutId=e.client_payout_id, target=e.target, targetType="telegram_user_id",
               amount=str(e.amount), reason={"type":"fixture", "title":"fixture", "status":400,
               "detail":"private-detail", "instance":"private-instance", "kind":"validation"})
    row.update(over)
    return row


@pytest.mark.parametrize("bad", [
    {"amount": 0.1}, {"amount": True}, {"amount":"0"}, {"amount":D("-0")},
    {"amount":"-0.1"}, {"amount":D("sNaN")}, {"amount":D("Infinity")},
    {"amount":"1e-2"}, {"amount":" 1"}, {"amount":D("1e100000")},
    {"target":123}, {"target":"-100123"}, {"target":"@name"}, {"target":""},
    {"client_payout_id":None}, {"client_payout_id":"invalid space"},
    {"description":{}},
])
def test_bad_entry_no_echo(bad):
    with pytest.raises(PayoutPlanningError):
        entry(**bad)


def test_empty_many_duplicate_before_reads():
    for rows in ([], [entry(),entry()], [entry(i) for i in range(501)]):
        with pytest.raises(PayoutPlanningError):
            plan_mass_payouts(object(), asset="USDT", payouts=rows)


def test_big_batch_exact_arithmetic_and_no_rounding_under_small_context():
    rows = [entry(i,amount="123456789.123456789") for i in range(500)]
    with localcontext() as ctx:
        ctx.prec = 3
        q = plan(*rows, available="61728394561.728394500")
        assert q.total == D("61728394561.728394500")
        assert q.balance_sufficient
        assert len(q.payout_body(confirm=True)["payouts"]) == 500


def test_plan_frozen_no_private_repr_confirmed_body_independent():
    row = entry()
    rows = [row]
    q = calculate_mass_payout_plan(asset="USDT", payouts=rows, balances=balance())
    rows.clear()
    assert q.balance_sufficient and q.total == D("0.1") and q.fee_estimate is None
    with pytest.raises(FrozenInstanceError):
        q.asset = "TRX"
    for secret in (row.target,row.client_payout_id,row.description):
        assert secret not in repr(q) and secret not in repr(row)
    with pytest.raises(PayoutPlanningError):
        q.payout_body()
    body = q.payout_body(confirm=True)
    assert body == {"asset":"USDT","payouts":[{"target":row.target,"targetType":"telegram_user_id",
        "clientPayoutId":row.client_payout_id,"amount":"0.1","description":row.description}]}
    body["payouts"].clear()
    assert len(q.payout_body(confirm=True)["payouts"]) == 1


@pytest.mark.parametrize("data", [
    {"balances":[]}, balance("0.09"),
])
def test_unavailable_or_insufficient_nominal_balance(data):
    q = calculate_mass_payout_plan(asset="USDT", payouts=[entry()], balances=data)
    assert not q.balance_sufficient
    with pytest.raises(PayoutPlanningError):
        q.payout_body(confirm=True)


@pytest.mark.parametrize("bad", [
    {}, [], balance(1.0), balance("-1"), balance("NaN"), balance(None),
    {"balances":[{"asset":"USDT","available":"1"}]*2},
    {"balances":[{"asset":"USDT","balance":"100"}]},
])
def test_malformed_balance_no_assumption(bad):
    with pytest.raises(PayoutPlanningError):
        calculate_mass_payout_plan(asset="USDT", payouts=[entry()], balances=bad)


def test_mock_sync_async_only_get_balances():
    seen = []
    def handler(req):
        seen.append((req.method,req.url.path))
        assert req.method == "GET" and req.url.path == "/api/v1/balances"
        return httpx.Response(200,json=balance("2"))
    rows = [entry(1),entry(2)]
    with XRocketPay("fixture",transport=httpx.MockTransport(handler)) as cli:
        q = plan_mass_payouts(cli,asset="USDT",payouts=rows)
        assert q.balance_sufficient and q.total == D("0.2") and q.quoted_at is not None
    async def exercise():
        async with AsyncXRocketPay("fixture",transport=httpx.MockTransport(handler)) as cli:
            q = await async_plan_mass_payouts(cli,asset="USDT",payouts=rows)
            assert q.balance_sufficient and q.total == D("0.2")
    asyncio.run(exercise())
    assert seen == [("GET","/api/v1/balances")]*2


def test_response_out_of_order_resolved_xrocket_id_and_partial_rejection():
    a,b,c = entry(1),entry(2),entry(3)
    q = plan(a,b,c)
    result = reconcile_mass_payouts(q,{"successPayouts":[success(c),success(a)],"errorPayouts":[rejection(b)]})
    assert [o.status for o in result.outcomes] == ["finished","rejected","finished"]
    assert result.requires_reconciliation and not result.all_finished
    assert result.outcomes[0].provider_target == "42"
    assert result.outcomes[0].provider_target_type == "user_id"
    assert result.outcomes[0].payout_id == f"provider-{a.client_payout_id}"
    assert a.target not in repr(result.outcomes[0]) and a.client_payout_id not in repr(result)
    assert "private-detail" not in repr(result)


def test_missing_client_id_and_unknown_status_require_reconciliation():
    a,b = entry(1),entry(2)
    item = success(a)
    item.pop("clientPayoutId")
    r = reconcile_mass_payouts(plan(a,b),{"successPayouts":[item,success(b,status="future")],"errorPayouts":[]})
    assert [o.status for o in r.outcomes] == ["manual","manual"]
    assert not r.all_finished and r.requires_reconciliation
    assert r.outcomes[0].payout_id is None and r.outcomes[1].provider_status == "future"


@pytest.mark.parametrize("status",["pending","failed","finished"])
def test_known_provider_statuses(status):
    e=entry()
    r=reconcile_mass_payouts(plan(e),{"successPayouts":[success(e,status=status)],"errorPayouts":[]})
    assert r.all_finished == (status=="finished") and r.outcomes[0].status==status


@pytest.mark.parametrize("kind", ["amount", "asset", "targetType", "duplicate_provider", "duplicate_id",
                                  "unknown_id", "error_target", "missing_row", "malformed"])
def test_inconsistent_response_never_marks_finished(kind):
    a,b = entry(1),entry(2)
    x,y=success(a),success(b)
    data = {"successPayouts":[x,y],"errorPayouts":[]}
    if kind=="amount": x["amount"]="0.2"
    elif kind=="asset": x["asset"]="TRX"
    elif kind=="targetType": x["targetType"]="telegram_user_id"
    elif kind=="duplicate_provider": y["payoutId"]=x["payoutId"]
    elif kind=="duplicate_id": y["clientPayoutId"]=x["clientPayoutId"]
    elif kind=="unknown_id": y["clientPayoutId"]="unknown"
    elif kind=="error_target":
        data["successPayouts"]=[x]
        data["errorPayouts"]=[rejection(b,target="999")]
    elif kind=="missing_row": data["successPayouts"]=[x]
    else: data=[]
    result = reconcile_mass_payouts(plan(a,b),data)
    assert all(o.status=="manual" for o in result.outcomes) and result.requires_reconciliation


def test_missing_id_does_not_infer_match_with_identical_amounts():
    a,b = entry(1),entry(2)
    item = success(a)
    item.pop("clientPayoutId")
    result = reconcile_mass_payouts(plan(a,b),{"successPayouts":[success(b),item],"errorPayouts":[]})
    assert [o.status for o in result.outcomes] == ["manual","finished"]
    assert result.outcomes[0].issue == "missing_client_id"
    assert result.outcomes[0].payout_id is None


def test_echoed_description_conflict_is_manual():
    a = entry()
    result = reconcile_mass_payouts(plan(a),{"successPayouts":[success(a,description="wrong")],"errorPayouts":[]})
    assert result.outcomes[0].status == "manual"
    assert result.outcomes[0].issue == "description_mismatch"


def test_invalid_asset_before_balance_read_and_no_batching():
    for value in (None, [], "", "USDT,TRX", ["USDT","TRX"]):
        with pytest.raises(PayoutPlanningError):
            plan_mass_payouts(object(),asset=value,payouts=[entry()])


@pytest.mark.parametrize("target_type",["telegram_user_id","user_id"])
def test_legitimate_success_target_kinds_keep_namespace(target_type):
    e=entry()
    returned=e.target if target_type=="telegram_user_id" else "opaque-provider-user"
    response={"successPayouts":[success(e,targetType=target_type,target=returned)],"errorPayouts":[]}
    result=reconcile_mass_payouts(plan(e),response)
    outcome=result.outcomes[0]
    assert result.all_finished and outcome.provider_target==returned
    assert outcome.provider_target_type==target_type


@pytest.mark.parametrize("kind",["telegram_user_id","telegram_username"])
def test_wrong_or_unsupported_target_never_finishes(kind):
    e=entry()
    response={"successPayouts":[success(e,targetType=kind,target="wrong")],"errorPayouts":[]}
    result=reconcile_mass_payouts(plan(e),response)
    assert result.outcomes[0].status=="manual" and result.requires_reconciliation


def test_matching_telegram_target_without_client_id_not_guessed():
    e=entry()
    item=success(e,targetType="telegram_user_id",target=e.target)
    item.pop("clientPayoutId")
    result=reconcile_mass_payouts(plan(e),{"successPayouts":[item],"errorPayouts":[]})
    assert result.outcomes[0].status=="manual" and result.outcomes[0].issue=="missing_client_id"
