"""Only offline, synthetic cursor responses / Только фикстуры, без сети."""
import asyncio
import json
from importlib.resources import files

import httpx
import pytest

from xrocket_pay import AsyncXRocketPay, XRocketPay
from xrocket_pay.pagination import (
    PAGINATED_ENDPOINTS, PaginationError, PaginationLimitError,
    iter_pages, async_iter_pages, collect_items, async_collect_items,
)


def page(ids=(), nxt=None, total=2):
    pagination = {"next": nxt}
    if total is not None:
        pagination["total"] = total
    return {"items": [{"id": i} for i in ids], "pagination": pagination}


def responses(*pages):
    seen = []
    def handler(req):
        assert req.method == "GET"
        seen.append(req)
        assert len(seen) <= len(pages), "unexpected extra request"
        return httpx.Response(200, json=pages[len(seen)-1])
    return seen, httpx.MockTransport(handler)


def test_manifest_coverage():
    operations = json.loads(files("xrocket_pay").joinpath("endpoint_manifest.json").read_text())["operations"]
    expected = {o["name"] for o in operations if o["method"] == "GET"
                and any(q["python"] == "cursor" for q in o["query"])}
    assert expected == PAGINATED_ENDPOINTS


@pytest.mark.parametrize("endpoint", sorted(PAGINATED_ENDPOINTS))
def test_all_endpoints_exhaustion_and_no_prefetch(endpoint):
    filt = {"invoice_id": "test-inv"} if endpoint == "list_invoice_payments" else {}
    seen, mock = responses(page(["one"], "next/+?&"), page(["one"]))
    with XRocketPay("fixture", transport=mock) as cli:
        itr = iter_pages(cli, endpoint, limit=1, **filt)
        assert not seen
        first = next(itr)
        assert first.next_cursor == "next/+?&" and len(seen) == 1
        second = next(itr)
        assert first.items == second.items  # Duplicate IDs stay visible.
        assert second.next_cursor is None and second.total == 2
        with pytest.raises(StopIteration):
            next(itr)
        assert len(seen) == 2
        assert seen[0].url.params.get("cursor") is None
        assert seen[1].url.params["cursor"] == "next/+?&"
        assert seen[0].url.path == seen[1].url.path
        if filt:
            assert all(r.url.params["invoiceId"] == "test-inv" for r in seen)


def test_mutable_filter_snapshot_abandoned_iteration_and_resume():
    ids = ["first", "second"]
    seen, mock = responses(page(["a"], "CONT"), page(["b"]))
    with XRocketPay("fixture", transport=mock) as cli:
        itr = iter_pages(cli, "list_invoices", ids=ids, cursor="resume", status="paid", limit=1)
        ids.append("before-first-next")
        first = next(itr)
        ids.append("changed")
        assert next(itr).items == ({"id": "b"},)
        assert len(seen) == 2 and first.total == 2
    for r in seen:
        assert r.url.params.get_list("ids") == ["first","second"]
        assert r.url.params["limit"] == "1"
        assert r.url.params["status"] == "paid"
    assert seen[0].url.params["cursor"] == "resume"


def test_empty_page_with_new_cursor_and_duplicate_rows_preserved():
    seen, mock = responses(page([], "x", None), page(["a","a"], total=None))
    with XRocketPay("fixture", transport=mock) as cli:
        assert collect_items(cli, "list_invoice_payments", client_invoice_id="owner") == [{"id":"a"},{"id":"a"}]
    assert len(seen) == 2


@pytest.mark.parametrize("bad", [
    {}, {"items": []}, {"items": [], "pagination": []},
    {"items": [], "pagination": {"total": 0}},
    {"items": [], "pagination": {"next": False,"total": 0}},
    {"items": [], "pagination": {"next": "  ","total": 0}},
    {"items": {}, "pagination": {"next": None,"total": 0}},
    {"items": [None], "pagination": {"next": None,"total": 1}},
    {"items": [{}], "pagination": {"next": None,"total": 1}},
    page([], None, None), page([], None, True), page([], None, -1),
    page(["fewer-than-total"], None, 2),
])
def test_bad_page_not_a_success(bad):
    _, mock = responses(bad)
    with XRocketPay("fixture", transport=mock) as cli, pytest.raises(PaginationError):
        collect_items(cli, "list_invoices")


def test_resume_not_compared_with_full_total():
    _, mock = responses(page(["last"], total=20))
    with XRocketPay("fixture", transport=mock) as cli:
        assert collect_items(cli, "list_payouts", cursor="from-earlier") == [{"id":"last"}]


@pytest.mark.parametrize("endpoint", ["__dict__", "create_payout", "delete_invoice",
                                       "_request", "list_currencies"])
def test_endpoint_allowlist(endpoint):
    seen, mock = responses()
    with XRocketPay("fixture", transport=mock) as cli, pytest.raises(ValueError):
        collect_items(cli, endpoint)
    assert not seen


@pytest.mark.parametrize("opts", [
    {"cursor":False}, {"cursor":" "}, {"max_pages":True}, {"max_pages":0},
    {"max_items":0}, {"limit":-1}, {"limit":1001},
])
def test_invalid_options_cause_no_request(opts):
    seen, mock = responses()
    with XRocketPay("fixture", transport=mock) as cli, pytest.raises(ValueError):
        collect_items(cli, "list_swaps", **opts)
    assert not seen


@pytest.mark.parametrize("caps,response", [
    ({"max_pages":1},page(["1"],"z",2)),
    ({"max_items":1, "max_pages":1},page(["1"],"z",2)),
    ({"max_items":1},page(["1","2"],None,2)),
])
def test_limits_never_return_partial_collection(caps, response):
    seen, mock = responses(response)
    with XRocketPay("fixture", transport=mock) as cli, pytest.raises(PaginationLimitError):
        collect_items(cli,"list_multi_cheques",**caps)
    assert len(seen) == 1


def test_exact_limits_on_final_page_ok():
    _, mock = responses(page(["done"], total=1))
    with XRocketPay("fixture", transport=mock) as cli:
        assert collect_items(cli,"list_invoices",max_pages=1,max_items=1) == [{"id":"done"}]


def test_empty_history():
    _, mock = responses(page([],total=0))
    with XRocketPay("fixture", transport=mock) as cli:
        assert collect_items(cli,"list_invoices") == []


@pytest.mark.parametrize("first,more", [(None,["a","b","a"]),("private-cursor",["private-cursor"])])
def test_cycles_detected_including_resume(first, more):
    seen, mock = responses(*(page([], nxt,0) for nxt in more))
    with XRocketPay("fixture", transport=mock) as cli, pytest.raises(PaginationError) as err:
        collect_items(cli,"list_swaps",cursor=first)
    assert len(seen) == len(more) and "private-cursor" not in str(err.value)


def test_async_parity_lazy_and_bounded():
    async def exercise():
        seen, mock = responses(page(["a"],"next",None), page(["b"],None,None))
        async with AsyncXRocketPay("fixture",transport=mock) as cli:
            data = await async_collect_items(cli,"list_invoice_payments",invoice_id="test",limit=1)
        assert [x["id"] for x in data] == ["a","b"]
        assert [r.url.params.get("cursor") for r in seen] == [None,"next"]
        seen, mock = responses(page(["one"],"more",2))
        async with AsyncXRocketPay("fixture",transport=mock) as cli:
            itr = async_iter_pages(cli,"list_payouts",max_pages=1)
            assert not seen
            await anext(itr)
            with pytest.raises(PaginationLimitError):
                await anext(itr)
        assert len(seen) == 1
    asyncio.run(exercise())


def test_stop_after_first_page_leaks_no_background_requests():
    seen, mock = responses(page(["a"],"more",2))
    with XRocketPay("fixture",transport=mock) as cli:
        itr = iter_pages(cli,"list_withdrawals")
        next(itr)
        itr.close()
    assert len(seen) == 1

def test_page_repr_never_exposes_customer_data_or_cursor():
    private = {"id": "test-invoice-private", "payer": "synthetic-payer",
               "depositAddress": "synthetic-address", "link": "https://example.invalid/secret"}
    opaque = "private-cursor-fixture"
    seen, mock = responses({"items": [private], "pagination": {"next": opaque, "total": 2}})
    with XRocketPay("fixture", transport=mock) as cli:
        itr = iter_pages(cli, "list_invoices", max_pages=1)
        result = next(itr)
        assert result.items == (private,)
        assert result.next_cursor == opaque
        assert repr(result) == "CursorPage(item_count=1, has_next=True, total=2)"
        assert str(result) == repr(result)
        for value in [*private.values(), opaque]:
            assert value not in str(result)
        itr.close()
    assert len(seen) == 1


@pytest.mark.parametrize("total", [1.5, -1.0, 9007199254740992.0, "1.0", False])
def test_invalid_numeric_totals(total):
    _, mock = responses(page(["one"], total=total))
    with XRocketPay("fixture", transport=mock) as cli, pytest.raises(PaginationError):
        collect_items(cli, "list_invoices")


def test_integral_numeric_total_is_normalized():
    _, mock = responses(page(["one"], total=1.0))
    with XRocketPay("fixture", transport=mock) as cli:
        result = next(iter_pages(cli, "list_invoices"))
    assert type(result.total) is int and result.total == 1


def test_remaining_item_budget_reduces_next_query_and_terminal_probe():
    seen, mock = responses(page(["a","b"],"next",3), page(["c"],"probe",3), page([],None,3))
    with XRocketPay("fixture", transport=mock) as cli:
        data = collect_items(cli, "list_swaps", limit=2, max_items=3, max_pages=3)
    assert [r["id"] for r in data] == ["a","b","c"]
    assert [r.url.params["limit"] for r in seen] == ["2","1","1"]


@pytest.mark.parametrize("probe",[
    page(["extra"],None,2),
    page([],"more",1),
])
def test_exact_budget_probe_does_not_yield_extra_data_or_continue(probe):
    seen, mock = responses(page(["a"],"probe",1), probe)
    with XRocketPay("fixture", transport=mock) as cli:
        itr = iter_pages(cli, "list_invoices", max_items=1, max_pages=3)
        assert next(itr).items == ({"id":"a"},)
        with pytest.raises(PaginationLimitError):
            next(itr)
    assert len(seen)==2 and seen[1].url.params["limit"]=="1"


def test_async_snapshot_before_first_next_and_probe():
    async def exercise():
        ids=["original"]
        seen,mock=responses(page(["a"],"probe",1.0),page([],None,1.0))
        async with AsyncXRocketPay("fixture",transport=mock) as cli:
            itr=async_iter_pages(cli,"list_invoices",ids=ids,max_items=1,max_pages=2)
            ids.append("changed-before-await")
            assert not seen
            assert (await anext(itr)).items == ({"id":"a"},)
            assert (await anext(itr)).next_cursor is None
            with pytest.raises(StopAsyncIteration):
                await anext(itr)
        assert all(r.url.params.get_list("ids")==["original"] for r in seen)
        assert [r.url.params["limit"] for r in seen]==["1","1"]
    asyncio.run(exercise())
