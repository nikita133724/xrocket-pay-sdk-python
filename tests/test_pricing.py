"""Real SDK clients, synthetic transports only / Без сети, ключей и платежей."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D, localcontext
from threading import Event

import httpx
import pytest

from xrocket_pay import AsyncXRocketPay, XRocketPay
from xrocket_pay.errors import APIError, ProtocolError
from xrocket_pay.pricing import AsyncFiatPricer, FiatPricer, RateUnavailable, calculate_fiat_quote


def calc(amount="100", rate="80", **kwargs):
    return calculate_fiat_quote(amount, fiat="RUB", asset="USDT", fiat_per_asset=rate, **kwargs)


def ok(request, rate="80", asset="USDT", fiat="RUB"):
    assert request.method == "GET"
    assert request.url.path == "/api/v1/rates"
    assert request.url.params.get_list("assets") == [asset]
    assert request.url.params["base"] == fiat
    assert "authorization" not in request.headers
    return httpx.Response(200, json=[{"currency": asset, "rate": rate}])


@pytest.mark.parametrize("cls", [FiatPricer, AsyncFiatPricer])
@pytest.mark.parametrize("key", ["ttl_seconds", "fee_ttl_seconds"])
def test_unrepresentable_cache_duration(cls, key):
    with pytest.raises(ValueError, match="ttl_seconds"):
        cls(None, **{key: 10**400})


def test_customer_margin_and_invoice_body():
    q = calc("100.50", "100")
    assert (q.market_rate, q.effective_rate, q.margin_percent, q.crypto_amount) == (
        D("100"), D("100.5"), D("0.5"), D("1"))
    assert not q.rounded_down and q.places is None and q.rate_received_at is None
    assert q.invoice_body(client_invoice_id="order-12") == {
        "priceCurrency": "USDT", "priceAmount": "1", "payCurrencies": ["USDT"],
        "payoutCurrency": "USDT", "clientInvoiceId": "order-12"}
    assert calc("100.50", "100", margin_percent="0").crypto_amount == D("1.005")


def test_no_implicit_rounding_or_decimal_context_dependence():
    with pytest.raises(ValueError, match="places"):
        calc("100", "3", margin_percent=0)
    with localcontext() as ctx:
        ctx.prec = 2
        q = calc("100", "3", places=12, margin_percent="0")
        assert q.crypto_amount == D("33.333333333333") and q.rounded_down
        assert calc("100.00000000000000000001", "1", margin_percent=0).crypto_amount == D("100.00000000000000000001")
        assert calc("20", "2", places=3, margin_percent=0).invoice_body()["priceAmount"] == "10.000"


@pytest.mark.parametrize("value", [0, -1, "NaN", "Infinity", "", "1e1000000000", D("-Infinity"), True, 2.5])
def test_bad_value_or_rate(value):
    with pytest.raises((ValueError, TypeError)):
        calc(value)
    with pytest.raises((ValueError, TypeError)):
        calc(rate=value)


@pytest.mark.parametrize("kwargs", [{"places": -1}, {"places": True}, {"places": 2.1},
                                     {"margin_percent": "-0.01"}, {"margin_percent": True},
                                     {"margin_percent": D("NaN")}])
def test_bad_options(kwargs):
    with pytest.raises((ValueError, TypeError)):
        calc(**kwargs)


def test_nonzero_payable_rounding_and_codes():
    with pytest.raises(ValueError, match="zero"):
        calc("0.001", "5", places=1)
    with pytest.raises(ValueError):
        calculate_fiat_quote(100, fiat="RUB", asset="RUB", fiat_per_asset="1")


def test_sync_ttl_force_refresh_and_distinct_pairs_clients():
    t = [20.0]
    seen = []
    def handler(req):
        seen.append((req.url.host, req.url.params["base"], req.url.params["assets"]))
        return ok(req, str(80 + len(seen)), *reversed(seen[-1][1:]))
    with XRocketPay(transport=httpx.MockTransport(handler)) as cli, XRocketPay(transport=httpx.MockTransport(handler)) as other:
        p = FiatPricer(cli, clock=lambda:t[0])
        def quote(**kw):
            return p.quote("100", fiat="rub", asset="USDT", places=6, **kw)
        a = quote()
        assert a.rate_received_at is not None and a.rate_received_at.utcoffset().total_seconds() == 0
        t[0] += 59
        assert quote().market_rate == a.market_rate and len(seen) == 1
        t[0] += 1
        assert quote().market_rate != a.market_rate and len(seen) == 2
        forced = quote(force_refresh=True)
        assert len(seen) == 3 and quote().market_rate == forced.market_rate
        p.refresh(fiat="USD", asset="BTC")
        p.quote("100", fiat="USD", asset="BTC", places=6)
        assert len(seen) == 4
        FiatPricer(other).quote("100", fiat="RUB", asset="USDT", places=6)
        assert len(seen) == 5


def test_ttl_zero_and_bounded_cache():
    requests = []
    def handler(req):
        a = req.url.params["assets"]
        requests.append(a)
        return ok(req, asset=a)
    with XRocketPay(transport=httpx.MockTransport(handler)) as cli:
        no_cache = FiatPricer(cli, ttl_seconds=0)
        for _ in range(2):
            no_cache.quote("100", fiat="RUB", asset="USDT", places=2)
        p = FiatPricer(cli, max_pairs=1)
        for asset in ["USDT", "TRX", "USDT"]:
            p.quote("100", fiat="RUB", asset=asset, places=2)
    assert requests == ["USDT","USDT","USDT","TRX","USDT"]


@pytest.mark.parametrize("rows", [[], [{"currency":"BTC","rate":"100"}],
    [{"currency":"USDT","rate":"0"}],[{"currency":"USDT","rate":"NaN"}],
    [{"currency":"USDT","rate":100}],[{"currency":"USDT","rate":"100"}]*2])
def test_missing_bad_or_ambiguous_rate_fails_closed(rows):
    with XRocketPay(transport=httpx.MockTransport(lambda req:httpx.Response(200,json=rows))) as cli:
        with pytest.raises(RateUnavailable):
            FiatPricer(cli).quote(100, fiat="RUB", asset="USDT", places=6)


def test_expired_failure_never_charges_old_rate():
    t = [0.0]
    responses = iter([200,503,200])
    def handler(req):
        status = next(responses)
        return ok(req) if status == 200 else httpx.Response(status, json={})
    with XRocketPay(max_read_retries=0, transport=httpx.MockTransport(handler)) as cli:
        p = FiatPricer(cli, ttl_seconds=2, clock=lambda:t[0])
        p.refresh(fiat="RUB", asset="USDT")
        t[0] = 2.0
        with pytest.raises(APIError):
            p.quote(100, fiat="RUB", asset="USDT", places=6)
        assert p.quote(100, fiat="RUB", asset="USDT", places=6).market_rate == 80


def test_threads_share_one_request():
    started, release = Event(), Event()
    calls = []
    def handler(req):
        calls.append(req.url.path)
        started.set()
        assert release.wait(5)
        return ok(req)
    with XRocketPay(transport=httpx.MockTransport(handler)) as cli, ThreadPoolExecutor(8) as pool:
        p = FiatPricer(cli)
        def run():
            return p.quote(100, fiat="RUB", asset="USDT", places=4)
        work = [pool.submit(run) for _ in range(8)]
        assert started.wait(5)
        release.set()
        result = [f.result(timeout=5) for f in work]
    assert len(calls) == 1 and len({q.rate_received_at for q in result}) == 1


def test_async_single_flight_and_independent_cancellation():
    async def run():
        started, release = asyncio.Event(), asyncio.Event()
        calls = []
        async def handler(req):
            calls.append(1)
            started.set()
            await release.wait()
            return ok(req, str(79 + len(calls)))
        async with AsyncXRocketPay(transport=httpx.MockTransport(handler)) as cli:
            p = AsyncFiatPricer(cli)
            async def quote(**kw):
                return await p.quote("100",fiat="RUB",asset="USDT",places=6,**kw)
            first = asyncio.create_task(quote())
            await started.wait()
            other = [asyncio.create_task(quote(force_refresh=True)) for _ in range(6)]
            cancelled = asyncio.create_task(quote())
            await asyncio.sleep(0)
            cancelled.cancel()
            with pytest.raises(asyncio.CancelledError):
                await cancelled
            release.set()
            quotes = await asyncio.gather(first, *other)
            assert all(q.market_rate == 80 for q in quotes) and len(calls)==1
            assert (await quote()).market_rate == 80 and len(calls)==1
            assert await p.refresh(fiat="RUB", asset="USDT") == 81 and len(calls)==2
    asyncio.run(run())


def test_async_ttl_fail_and_recover():
    async def run():
        t=[0.0]
        statuses=iter([200,503,200])
        def handler(req):
            s=next(statuses)
            return ok(req) if s==200 else httpx.Response(s,json={})
        async with AsyncXRocketPay(max_read_retries=0, transport=httpx.MockTransport(handler)) as cli:
            p=AsyncFiatPricer(cli, clock=lambda:t[0], ttl_seconds=1)
            await p.refresh(fiat="RUB", asset="USDT")
            t[0]=1.0
            with pytest.raises(APIError):
                await p.quote(100,fiat="RUB",asset="USDT",places=6)
            assert (await p.quote(100,fiat="RUB",asset="USDT",places=6)).market_rate==80
    asyncio.run(run())

def test_excessive_decimal_exponent_is_a_validation_error():
    with pytest.raises(ValueError):
        calc(rate="1e9999999999999999999999999")


def test_force_failure_discards_an_unexpired_price():
    statuses=iter([200,503,200])
    count=[]
    def handler(req):
        count.append(req.url.path)
        status=next(statuses)
        return ok(req, str(79 + len(count))) if status == 200 else httpx.Response(status, json={})
    with XRocketPay(max_read_retries=0, transport=httpx.MockTransport(handler)) as cli:
        p = FiatPricer(cli)
        assert p.refresh(fiat="RUB",asset="USDT") == 80
        with pytest.raises(APIError):
            p.refresh(fiat="RUB",asset="USDT")
        assert p.quote(100,fiat="RUB",asset="USDT",places=6).market_rate == 82
    assert len(count)==3


def test_separate_pairs_can_progress_in_parallel():
    started, release = Event(), Event()
    def handler(req):
        asset = req.url.params["assets"]
        if asset == "USDT":
            started.set()
            assert release.wait(5)
        return ok(req, asset=asset)
    with XRocketPay(transport=httpx.MockTransport(handler)) as cli, ThreadPoolExecutor(2) as pool:
        p = FiatPricer(cli)
        one = pool.submit(p.refresh, fiat="RUB",asset="USDT")
        assert started.wait(5)
        try:
            assert pool.submit(p.refresh, fiat="RUB", asset="TRX").result(timeout=3) == 80
        finally:
            release.set()
        assert one.result(timeout=3) == 80


def test_cancelled_async_leader_can_refresh_again():
    async def run():
        entered=asyncio.Event()
        sequence=[]
        async def handler(req):
            sequence.append(1)
            if len(sequence)==1:
                entered.set()
                await asyncio.Event().wait()
            return ok(req)
        async with AsyncXRocketPay(transport=httpx.MockTransport(handler)) as cli:
            p=AsyncFiatPricer(cli)
            owner=asyncio.create_task(p.refresh(fiat="RUB",asset="USDT"))
            await entered.wait()
            waiter=asyncio.create_task(p.refresh(fiat="RUB",asset="USDT"))
            await asyncio.sleep(0)
            owner.cancel()
            for task in (owner, waiter):
                with pytest.raises(asyncio.CancelledError):
                    await task
            assert await p.refresh(fiat="RUB",asset="USDT") == 80 and len(sequence)==2
    asyncio.run(run())

# Explicit app-specific invoice commission / Комиссия приложения задаётся явно.
from xrocket_pay.pricing import FeeUnavailable, calculate_fee_quote


def test_fee_merchant_absorbs_or_preserve_net():
    q=calc("100", "100", margin_percent=0, places=4)
    absorb=calculate_fee_quote(q,fee_percent="1.5",mode="merchant_absorbs")
    assert absorb.gross_amount==D("1.0000")
    assert absorb.estimated_fee==D(".015")
    assert absorb.estimated_net==D(".985")
    assert absorb.invoice_body(client_invoice_id="fee-1")["priceAmount"]=="1.0000"
    assert absorb.fiat_quote is q
    preserve=calculate_fee_quote(q,fee_percent="1.5",mode="preserve_net",places=4)
    assert preserve.gross_amount==D("1.0153") and preserve.rounded_up
    assert preserve.estimated_net==D("1.0000705")
    assert preserve.invoice_body()["priceAmount"]=="1.0153"
    assert preserve.estimated_net>=q.crypto_amount
    assert preserve.fee_received_at is None


def test_fee_on_crypto_only_and_zero_fee():
    absorb=calculate_fee_quote("0.1",asset="USDT",fee_percent="1.5",mode="merchant_absorbs")
    assert absorb.estimated_net==D("0.0985") and absorb.estimated_fee==D(".0015")
    assert absorb.fiat_quote is None
    preserve=calculate_fee_quote("0.1",asset="USDT",fee_percent="0",mode="preserve_net",places=2)
    assert preserve.gross_amount==preserve.estimated_net==D(".10") and not preserve.rounded_up


def test_fee_precision_and_validation():
    q=calc("100.5","100")
    with pytest.raises(ValueError,match="places"):
        calculate_fee_quote(q,fee_percent="1.5",mode="preserve_net")
    with pytest.raises(ValueError,match="places"):
        calculate_fee_quote("1.001",asset="USDT",fee_percent="1.5",mode="merchant_absorbs",places=2)
    with pytest.raises(ValueError):
        calculate_fee_quote(q,fee_percent="1.5",mode="something-else")
    # Explicit customer discount via exchange rate is distinct from invoice fee.
    with localcontext() as ctx:
        ctx.prec=2
        a=calculate_fee_quote(q,fee_percent="1.5",mode="preserve_net",places=12)
        assert a.gross_amount==D("1.015228426396") and a.estimated_net>=1


@pytest.mark.parametrize("fee", ["100", "-1", 1.5, True, "Infinity", "NaN"])
def test_invalid_fee_percent(fee):
    with pytest.raises((TypeError,ValueError)):
        calculate_fee_quote("1",asset="USDT",fee_percent=fee,mode="merchant_absorbs")


def fee_response(req, fee=1.5):
    assert req.method=="GET"
    assert req.url.path=="/api/v1/app-info"
    assert req.headers.get("authorization")=="Bearer synthetic-example"
    return httpx.Response(200,json={"id":"fake-app","name":"example app","feePercents":fee})


def test_fee_ttl_separate_from_rates_and_explicit_fee():
    t=[0.0]
    calls=[]
    def handler(req):
        calls.append(req.url.path)
        return fee_response(req, 0.5 + calls.count("/api/v1/app-info")) if req.url.path=="/api/v1/app-info" else ok(req)
    with XRocketPay("synthetic-example",transport=httpx.MockTransport(handler)) as cli:
        p=FiatPricer(cli,clock=lambda:t[0],ttl_seconds=60,fee_ttl_seconds=20)
        normal=p.quote("100",fiat="RUB",asset="USDT",places=6)
        assert calls==["/api/v1/rates"]
        first=p.quote_with_fee("100",fiat="RUB",asset="USDT",places=6,fee_mode="merchant_absorbs")
        assert first.gross_amount==normal.crypto_amount and first.fee_percent==D("1.5")
        assert first.fee_received_at is not None
        assert p.get_fee_percent()==D("1.5")
        t[0]=20.0
        second=p.quote_with_fee("100",fiat="RUB",asset="USDT",places=6,fee_mode="preserve_net")
        assert second.fee_percent==D("2.5") and second.estimated_net>=normal.crypto_amount
        assert p.get_fee_percent(force_refresh=True)==D("3.5")
        assert calls==["/api/v1/rates","/api/v1/app-info","/api/v1/app-info","/api/v1/app-info"]
        t[0]=60
        p.quote("100",fiat="RUB",asset="USDT",places=6)
        assert calls[-1]=="/api/v1/rates"


@pytest.mark.parametrize("fee",[100,-0.01,True,None,"not-a-number",float("inf")])
def test_bad_app_fee_fails_closed(fee):
    # JSON infinity is deliberately handled via malformed record, not encoding.
    def handler(req):
        if req.url.path=="/api/v1/app-info":
            if isinstance(fee,float) and fee==float("inf"):
                return httpx.Response(200,content=b'{"feePercents":1e999}')
            return fee_response(req,fee)
        pytest.fail("A failed fee read must not return a quote")
    with XRocketPay("synthetic-example",transport=httpx.MockTransport(handler)) as c:
        with pytest.raises((FeeUnavailable,ProtocolError)):
            p=FiatPricer(c)
            p.quote_with_fee(100,fiat="RUB",asset="USDT",places=4,fee_mode="merchant_absorbs")


def test_failed_fee_refresh_no_stale():
    a=iter([200,503,200])
    def handler(req):
        return fee_response(req) if next(a)==200 else httpx.Response(503,json={})
    with XRocketPay("synthetic-example",transport=httpx.MockTransport(handler),max_read_retries=0) as c:
        p=FiatPricer(c)
        assert p.get_fee_percent()==D("1.5")
        with pytest.raises(APIError):
            p.get_fee_percent(force_refresh=True)
        assert p.get_fee_percent()==D("1.5")


def test_fee_thread_singleflight():
    trigger, release=Event(), Event()
    calls=[]
    def handler(req):
        calls.append(1)
        trigger.set()
        assert release.wait(5)
        return fee_response(req)
    with XRocketPay("synthetic-example",transport=httpx.MockTransport(handler)) as c,ThreadPoolExecutor(8) as pool:
        p=FiatPricer(c)
        fs=[pool.submit(p.get_fee_percent) for _ in range(8)]
        assert trigger.wait(3)
        release.set()
        assert [x.result(timeout=3) for x in fs]==[D("1.5")]*8
        assert len(calls)==1


def test_async_fee_ttl_singleflight_and_failure():
    async def run():
        clock=[0.0]
        calls=[]
        entered, release=asyncio.Event(),asyncio.Event()
        async def handler(req):
            calls.append(req.url.path)
            if req.url.path=="/api/v1/app-info":
                if calls.count("/api/v1/app-info")==1:
                    entered.set()
                    await release.wait()
                if calls.count("/api/v1/app-info")==2:
                    return httpx.Response(503,json={})
                return fee_response(req,1.5)
            return ok(req)
        async with AsyncXRocketPay("synthetic-example",transport=httpx.MockTransport(handler),max_read_retries=0) as c:
            p=AsyncFiatPricer(c,clock=lambda:clock[0],fee_ttl_seconds=10)
            leader=asyncio.create_task(p.get_fee_percent())
            await entered.wait()
            waiters=[asyncio.create_task(p.get_fee_percent(force_refresh=True)) for _ in range(6)]
            await asyncio.sleep(0)
            release.set()
            assert await asyncio.gather(leader,*waiters)==[D("1.5")]*7
            assert calls==["/api/v1/app-info"]
            clock[0]=10.0
            with pytest.raises(APIError):
                await p.get_fee_percent()
            q=await p.quote_with_fee(100,fiat="RUB",asset="USDT",places=6,fee_mode="preserve_net")
            assert q.estimated_net>=q.fiat_quote.crypto_amount
            assert calls==["/api/v1/app-info","/api/v1/app-info","/api/v1/app-info","/api/v1/rates"]
    asyncio.run(run())
