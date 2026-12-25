"""Read-only withdrawal quote — no live transfers / Никаких живых переводов."""
import asyncio
from dataclasses import FrozenInstanceError
from datetime import timezone
from decimal import Decimal, localcontext
import json

import httpx
import pytest

from xrocket_pay import XRocketPay, AsyncXRocketPay, APIError
from xrocket_pay.withdrawals import (
    WithdrawalPreflightError, WithdrawalQuote, calculate_withdrawal_quote,
    quote_withdrawal, async_quote_withdrawal,
)

D = Decimal
ROWS = [
    {"code":"GRAM", "title":"GRAM", "kind":"crypto","networks":[{"code":"TON"}]},
    {"code":"USDT", "title":"Tether","kind":"crypto","networks":[{"code":"TRX"},{"code":"TON"},{"code":"ETH"}]},
    {"code":"TRX", "title":"TRON","kind":"crypto","networks":[{"code":"TRX"}]},
]
GR_QUOTA = {"withdrawMinSize":"0.000000001","withdrawFee":"0.15","withdrawFeeAsset":"GRAM","precision":9}
GR_BALANCE = {"balances":[{"asset":"GRAM","available":"0.05","balance":"1000","holds":"999.95"}]}
U_QUOTA = {"withdrawMinSize":"0.1","withdrawFee":"5","withdrawFeeAsset":"TRX","precision":6}
U_BALANCE = {"balances":[{"asset":"USDT","available":"1"},{"asset":"TRX","available":"5"}]}


def gram(*, amount="0.01", quota=GR_QUOTA, balances=GR_BALANCE, minimum_received="0.01", rows=ROWS):
    return calculate_withdrawal_quote(amount, asset="GRAM", network="TON", currencies=rows,
                                      quotas=quota, balances=balances,
                                      minimum_received=minimum_received)


def usdt(*, amount="1", quota=U_QUOTA, balances=U_BALANCE):
    return calculate_withdrawal_quote(amount, asset="USDT", network="TRX", currencies=ROWS,
                                      quotas=quota, balances=balances)


def test_report_example_balance_below_fee_and_show_recipient_vs_api_min():
    q = gram()
    assert isinstance(q, WithdrawalQuote)
    assert q.minimum == D("0.000000001")
    assert q.minimum_received == D(".01") and q.amount == D(".01")
    assert q.fee == D(".15") and q.fee_asset == "GRAM"
    assert len(q.debits) == 1
    assert q.debits[0].required == D(".16") and q.debits[0].available == D(".05")
    assert q.debits[0].shortfall == D(".11")
    assert not q.ready and "insufficient_balance" in q.issues
    with pytest.raises(WithdrawalPreflightError):
        q.withdrawal_body(address="EQ-example-not-validated", client_withdrawal_id="merchant-order-1", confirm=True)
    with pytest.raises(FrozenInstanceError):
        q.amount = D("0.5")
    assert q.quoted_at is None


def test_separate_fee_asset_and_exact_request_without_payment():
    q = usdt()
    assert q.ready and q.issues == ()
    assert [(d.asset,d.required,d.available,d.shortfall) for d in q.debits] == [
        ("USDT",D(1),D(1),D(0)), ("TRX",D(5),D(5),D(0))]
    dest = "T-EXACT-PLACEHOLDER"  # This helper neither verifies the blockchain nor submits a transfer.
    with pytest.raises(WithdrawalPreflightError):
        q.withdrawal_body(address=dest, client_withdrawal_id="merchant-order-1")
    body = q.withdrawal_body(address=dest, client_withdrawal_id="merchant-order-1", confirm=True)
    assert body == {"asset":"USDT","network":"TRX","amount":"1","address":dest,"clientWithdrawalId":"merchant-order-1"}
    assert body == q.withdrawal_body(address=dest, client_withdrawal_id="merchant-order-1", confirm=True)
    body["address"] = "modified locally"
    assert q.withdrawal_body(address=dest, client_withdrawal_id="merchant-order-1", confirm=True)["address"] == dest


@pytest.mark.parametrize("balance,code",[
    ({"balances":[{"asset":"USDT","available":"1"},{"asset":"TRX","available":"4.999999"}]}, "insufficient_balance"),
    ({"balances":[{"asset":"USDT","available":"1"}]}, "balance_unavailable"),
    ({"balances":[{"asset":"USDT","available":"0.99"},{"asset":"TRX","available":"5"}]}, "insufficient_balance"),
])
def test_each_required_asset_balance_is_checked(balance,code):
    q = usdt(balances=balance)
    assert code in q.issues and not q.ready
    with pytest.raises(WithdrawalPreflightError):
        q.withdrawal_body(address="recipient",client_withdrawal_id="id",confirm=True)


def test_same_asset_exact_debit_under_low_decimal_context_and_zero_fee():
    quota = {"withdrawMinSize":"0.000000000001","withdrawFee":"1234567890123456789.123456789012345678","withdrawFeeAsset":"GRAM","precision":18}
    balance = {"balances":[{"asset":"GRAM","available":"1234567890123456789.123456789012345679"}]}
    with localcontext() as ctx:
        ctx.prec = 3
        q = gram(amount="0.000000000001", quota=quota, balances=balance, minimum_received=None)
        assert not q.ready
        assert q.debits[0].required == D("1234567890123456789.123456789013345678")
        assert q.debits[0].shortfall == D("0.000000000000999999")
    quota["withdrawFee"] = "0"
    q = gram(amount="0.01", quota=quota)
    assert q.ready
    q = usdt(quota={**U_QUOTA,"withdrawFee":"0"}, balances={"balances":[{"asset":"USDT","available":"1"}]})
    assert q.ready and q.fee == D(0) and len(q.debits) == 1


def test_precision_exactness_and_minima_separately():
    q = gram(amount="0.0100000000", balances={"balances":[{"asset":"GRAM","available":"0.16"}]})
    assert q.ready and q.withdrawal_body(address="target",client_withdrawal_id="fixture",confirm=True)["amount"]=="0.01"
    q = gram(amount="0.0100000001")
    assert "precision_exceeded" in q.issues
    q = gram(amount="0.000000001")
    assert "recipient_minimum_not_met" in q.issues and "api_minimum_not_met" not in q.issues
    q = gram(amount="0.0000000001")
    assert "api_minimum_not_met" in q.issues and "precision_exceeded" in q.issues
    q = gram(amount="0.01", minimum_received=None)
    assert q.minimum_received is None


@pytest.mark.parametrize("x",[0,"0","-1",True,1.1,D("NaN"),D("Infinity"),"1\\n2","2,01","9"*257,D("1e1000"),D("1e-1000")])
def test_invalid_amount_is_rejected(x):
    with pytest.raises((ValueError,TypeError)):
        gram(amount=x)


@pytest.mark.parametrize("changes",[
    {"precision":True},{"precision":"9"},{"precision":-1},{"precision":999},
    {"withdrawMinSize":None},{"withdrawMinSize":"-0.01"},{"withdrawFee":"NaN"},{"withdrawFeeAsset":""},
    {"withdrawFeeAsset":None},{"withdrawFee":0.1},{"withdrawMinSize":"1e-9999"},
])
def test_malformed_quota_fails_closed(changes):
    with pytest.raises(WithdrawalPreflightError):
        gram(quota={**GR_QUOTA,**changes})


@pytest.mark.parametrize("balance",[
    {}, {"balances":"not array"}, {"balances":[{"asset":"GRAM","available":None}]},
    {"balances":[{"asset":"GRAM","available":"Infinity"}]}, {"balances":[{"asset":"GRAM","available":"-1"}]},
    {"balances":[{"asset":"GRAM","available":"1"},{"asset":"GRAM","available":"1"}]},
    {"balances":[{"asset":"GRAM","balance":"999"}]}, {"balances":[{"asset":"GRAM","available":True}]}
])
def test_invalid_snapshot_not_confused_with_a_single_available_balance(balance):
    with pytest.raises(WithdrawalPreflightError):
        gram(balances=balance)


@pytest.mark.parametrize("rows",[
    [], [{"code":"GRAM","kind":"crypto","networks":[{"code":"ETH"}]}],
    [{"code":"GRAM","kind":"fiat","networks":[{"code":"TON"}]}],
    [ROWS[0],ROWS[0]], [{"code":"GRAM","kind":"crypto","networks":[]}],
    [{"code":"GRAM","kind":"crypto","networks":["TON"]}],
    [{"code":"GRAM","kind":"crypto","networks":[{"code":"TON"},{"code":"TON"}]}],
])
def test_catalogue_proves_requested_pair(rows):
    with pytest.raises(WithdrawalPreflightError):
        gram(rows=rows)


@pytest.mark.parametrize(("address","cid","confirm"),[
    ("","id",True),(" target","id",True),("target\n","id",True),("a"*101,"id",True),
    ("тест","id",True),("target","",True),("target","id\n",True),("target","i"*101,True),
    ("target","id",1),("target","id",False)
])
def test_explicit_exact_address_and_stable_client_id_required(address,cid,confirm):
    with pytest.raises((ValueError,TypeError,WithdrawalPreflightError)):
        usdt().withdrawal_body(address=address,client_withdrawal_id=cid,confirm=confirm)


def test_sync_and_async_helpers_make_only_same_three_read_requests():
    got = []
    def handler(req):
        assert req.method == "GET"
        assert not req.content
        assert req.url.host == "pay.api.testnet.xrocket.exchange"
        path = req.url.path
        got.append(path)
        if path == "/api/v1/currencies":
            assert req.url.params.multi_items() == [("kind","crypto")]
            assert "authorization" not in req.headers
            return httpx.Response(200,json=ROWS)
        assert req.headers["authorization"] == "Bearer mock"
        if path == "/api/v1/withdrawal-quotas":
            assert dict(req.url.params) == {"network":"TRX","asset":"USDT"}
            return httpx.Response(200,json=U_QUOTA)
        assert path == "/api/v1/balances"
        assert not req.url.params
        return httpx.Response(200,json=U_BALANCE)
    with XRocketPay("mock", environment="testnet", transport=httpx.MockTransport(handler)) as api:
        q = quote_withdrawal(api, "1", asset="USDT",network="TRX")
        assert q.ready and q.quoted_at.tzinfo == timezone.utc
    async def run():
        async with AsyncXRocketPay("mock", environment="testnet", transport=httpx.MockTransport(handler)) as api:
            return await async_quote_withdrawal(api, "1", asset="USDT", network="TRX")
    aq = asyncio.run(run())
    assert aq.debits == q.debits and aq.quoted_at.tzinfo == timezone.utc
    assert got == ["/api/v1/currencies","/api/v1/withdrawal-quotas","/api/v1/balances"]*2


def test_catalogue_negative_blocks_quota_and_no_write_and_api_error_propagates():
    calls=[]
    def handler(req):
        calls.append(req.url.path)
        if req.url.path == "/api/v1/currencies":
            return httpx.Response(200,json=ROWS)
        pytest.fail("quota or mutation attempted for an unsupported pair")
    with XRocketPay("mock", transport=httpx.MockTransport(handler),max_read_retries=0) as api:
        with pytest.raises(WithdrawalPreflightError):
            quote_withdrawal(api, "1", asset="GRAM",network="ETH")
    assert calls == ["/api/v1/currencies"]
    def failure(req):
        assert req.method == "GET"
        return httpx.Response(429,json={"type":"/api/problems/rate_limit_exceeded"})
    with XRocketPay("mock",transport=httpx.MockTransport(failure),max_read_retries=0) as api:
        with pytest.raises(APIError):
            quote_withdrawal(api, "1", asset="USDT",network="TRX")


def test_api_request_cap_is_nine_places_even_when_quota_reports_more():
    quota={**GR_QUOTA,"precision":18,"withdrawFee":"0"}
    balances={"balances":[{"asset":"GRAM","available":"1"}]}
    fine=gram(amount="0.010000001000000",quota=quota,balances=balances)
    assert fine.precision==9 and fine.ready
    assert fine.withdrawal_body(address="fixture",client_withdrawal_id="fixture",confirm=True)["amount"]=="0.010000001"
    excessive=gram(amount="0.0100000001",quota=quota,balances=balances)
    assert excessive.precision==9 and not excessive.ready
    assert excessive.amount==D("0.0100000001") and "precision_exceeded" in excessive.issues
    with pytest.raises(WithdrawalPreflightError):
        excessive.withdrawal_body(address="fixture",client_withdrawal_id="fixture",confirm=True)
    lower=gram(amount="0.01001",quota={**quota,"precision":3},balances=balances)
    assert lower.precision==3 and "precision_exceeded" in lower.issues
