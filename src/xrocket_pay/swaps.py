"""Swap preflight, preview, and lookup / Расчёт обмена и сверка статуса.

No helper executes a swap. The documented estimate POST never touches balances;
the create-swap endpoint remains an explicit call by the integrating application.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from decimal import Decimal
import re
from typing import TYPE_CHECKING, Any, Literal, cast

from .identifiers import validate_client_id
from .pagination import PaginationError, PaginationLimitError, async_iter_pages, iter_pages
from .pricing import _asset_code, _number
from .types import SwapCreateRequestDto, SwapEstimateRequestDto

if TYPE_CHECKING:
    from . import AsyncXRocketPay, XRocketPay

__all__ = [
    "SwapMode", "SwapIssue", "SwapStatus", "SwapPreflightError", "SwapQuote",
    "calculate_swap_quote", "quote_swap", "async_quote_swap", "SwapObservation",
    "SwapLookup", "find_swap_by_client_id", "async_find_swap_by_client_id",
]

Number = Decimal | str | int
SwapMode = Literal["exact_in", "exact_out"]
SwapIssue = Literal["below_minimum", "above_maximum", "balance_unavailable", "insufficient_balance"]
SwapStatus = Literal["pending", "completed", "cancelled", "failed", "paused", "unknown"]
LookupResult = Literal["found", "not_seen", "incomplete"]
_STATUS_CODES = frozenset({"pending", "completed", "cancelled", "failed", "paused"})
_PROVIDER_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._~-]{0,255}", re.ASCII)


class SwapPreflightError(ValueError):
    """Malformed or unsafe preview / Некорректные данные расчёта."""


def _asset(value: object) -> str:
    try:
        return _asset_code(value)
    except ValueError:
        raise SwapPreflightError("invalid asset code") from None


def _amount(value: object, name: str, *, wire: bool = False, allow_zero: bool = False) -> Decimal:
    # Preserve exact money; never silently accept JSON numeric floats.
    # Значения денег в ответе API должны быть десятичными строками.
    if wire and not isinstance(value, str):
        raise SwapPreflightError(f"invalid or missing API {name}")
    if isinstance(value, bool) or not isinstance(value, (str, Decimal, int)):
        raise SwapPreflightError(f"invalid {name}")
    try:
        return _number(value, name, allow_zero=allow_zero)
    except (ValueError, TypeError):
        raise SwapPreflightError(f"invalid {name}") from None


def _object(value: object) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise SwapPreflightError("expected an API object")
    return value


def _input(from_asset: str, to_asset: str, amount: Number | None,
           receive_amount: Number | None) -> tuple[str, str, SwapMode, Decimal]:
    source, target = _asset(from_asset), _asset(to_asset)
    if source.casefold() == target.casefold():
        raise SwapPreflightError("source and target asset must differ")
    if (amount is None) == (receive_amount is None):
        raise SwapPreflightError("supply exactly one of amount and receive_amount")
    if amount is not None:
        return source, target, "exact_in", _amount(amount, "amount")
    return source, target, "exact_out", _amount(receive_amount, "receive_amount")


def _route_limits(route: object, source: str, target: str) -> tuple[Decimal, Decimal]:
    row = _object(route)
    if (_object(row.get("assetIn")).get("code") != source
            or _object(row.get("assetOut")).get("code") != target):
        raise SwapPreflightError("route asset pair mismatch")
    params = _object(row.get("params"))
    minimum = _amount(params.get("minAmount"), "route minimum", wire=True, allow_zero=True)
    maximum = _amount(params.get("maxAmount"), "route maximum", wire=True)
    if minimum > maximum:
        raise SwapPreflightError("inconsistent route limits")
    return minimum, maximum


def _available_balance(balances: object, source: str) -> Decimal | None:
    rows = _object(balances).get("balances")
    if not isinstance(rows, list) or not all(isinstance(row, Mapping) for row in rows):
        raise SwapPreflightError("invalid application balance snapshot")
    relevant = [row for row in rows if row.get("asset") == source]
    if len(relevant) > 1:
        raise SwapPreflightError("duplicate source balance")
    if not relevant:
        return None
    # The total balance includes holds; only available is spendable.
    return _amount(relevant[0].get("available"), "available balance", wire=True, allow_zero=True)


def _estimate_body(source: str, target: str, mode: SwapMode,
                   value: Decimal) -> SwapEstimateRequestDto:
    body: SwapEstimateRequestDto = {"fromAsset": source, "toAsset": target}
    if mode == "exact_in":
        body["amount"] = format(value, "f")
    else:
        body["receiveAmount"] = format(value, "f")
    return body


@dataclass(frozen=True, slots=True)
class SwapQuote:
    """Preview; never a rate reservation / Предварительная оценка без фиксации курса."""

    from_asset: str
    to_asset: str
    mode: SwapMode
    requested_amount: Decimal
    from_amount: Decimal
    to_amount: Decimal
    rate: Decimal
    minimum: Decimal
    maximum: Decimal
    available: Decimal | None
    issues: tuple[SwapIssue, ...]
    quoted_at: datetime | None = None
    environment: str | None = None

    @property
    def ready(self) -> bool:
        """Local snapshot checks passed, not execution approval / Только проверка снимка."""
        return (not self.issues and self.available is not None
                and self.minimum <= self.from_amount <= self.maximum
                and self.available >= self.from_amount)

    def swap_body(self, *, client_order_id: str, confirm: bool = False) -> SwapCreateRequestDto:
        """Build only the documented request; never submit it / Только данные запроса."""
        if confirm is not True:
            raise SwapPreflightError("explicit confirmation of a fresh estimate is required")
        if not self.ready:
            raise SwapPreflightError("swap preview is not ready; resolve its issues")
        if self.mode not in ("exact_in", "exact_out"):
            raise SwapPreflightError("invalid swap mode")
        value = _amount(self.requested_amount, "requested amount")
        if value != (self.from_amount if self.mode == "exact_in" else self.to_amount):
            raise SwapPreflightError("preview no longer matches request")
        # No slippage field: create_swap recalculates at the current market rate.
        # Post only the exact side the caller selected, not the estimated other side.
        result: SwapCreateRequestDto = {
            "fromAsset": _asset(self.from_asset), "toAsset": _asset(self.to_asset),
            "clientOrderId": validate_client_id(client_order_id),
        }
        if self.mode == "exact_in":
            result["amount"] = format(value, "f")
        else:
            result["receiveAmount"] = format(value, "f")
        return result


def calculate_swap_quote(*, from_asset: str, to_asset: str, amount: Number | None = None,
                         receive_amount: Number | None = None, route: object, estimate: object,
                         balances: object) -> SwapQuote:
    """Check supplied route, estimate and balance data / Чистая проверка ответа API."""
    source, target, mode, requested = _input(from_asset, to_asset, amount, receive_amount)
    minimum, maximum = _route_limits(route, source, target)
    data = _object(estimate)
    if data.get("fromAsset") != source or data.get("toAsset") != target:
        raise SwapPreflightError("estimate asset pair mismatch")
    spent = _amount(data.get("fromAmount"), "estimated fromAmount", wire=True)
    received = _amount(data.get("toAmount"), "estimated toAmount", wire=True)
    rate = _amount(data.get("rate"), "estimated rate", wire=True)
    if (spent if mode == "exact_in" else received) != requested:
        raise SwapPreflightError("estimate does not match the requested exact amount")
    # Use provider's two monetary totals, not multiplication by its potentially
    # rounded display rate. Route limits are always in the source currency.
    available = _available_balance(balances, source)
    issues: list[SwapIssue] = []
    if spent < minimum:
        issues.append("below_minimum")
    if spent > maximum:
        issues.append("above_maximum")
    if available is None:
        issues.append("balance_unavailable")
    elif available < spent:
        issues.append("insufficient_balance")
    return SwapQuote(source, target, mode, requested, spent, received, rate,
                     minimum, maximum, available, tuple(issues))


def _precheck_route(route: object, source: str, target: str, mode: SwapMode,
                    value: Decimal) -> None:
    minimum, maximum = _route_limits(route, source, target)
    if mode == "exact_in" and not minimum <= value <= maximum:
        raise SwapPreflightError("requested source amount is outside route limits")


def quote_swap(client: XRocketPay, *, from_asset: str, to_asset: str,
               amount: Number | None = None, receive_amount: Number | None = None) -> SwapQuote:
    """GET exact pair limits, POST non-mutating estimate, GET available balance.

    No separate discovery GET is necessary: get_swap_params is pair-specific.
    """
    source, target, mode, value = _input(from_asset, to_asset, amount, receive_amount)
    route = client.get_swap_params(asset_in=source, asset_out=target)
    _precheck_route(route, source, target, mode, value)
    estimate = client.estimate_swap(_estimate_body(source, target, mode, value))
    balances = client.get_balances()
    quote = calculate_swap_quote(from_asset=source, to_asset=target, amount=amount,
                                 receive_amount=receive_amount, route=route,
                                 estimate=estimate, balances=balances)
    return replace(quote, quoted_at=datetime.now(timezone.utc), environment=client.environment)


async def async_quote_swap(client: AsyncXRocketPay, *, from_asset: str, to_asset: str,
                           amount: Number | None = None,
                           receive_amount: Number | None = None) -> SwapQuote:
    """Async preview with no background tasks / Асинхронный расчёт без фоновых задач."""
    source, target, mode, value = _input(from_asset, to_asset, amount, receive_amount)
    route = await client.get_swap_params(asset_in=source, asset_out=target)
    _precheck_route(route, source, target, mode, value)
    estimate = await client.estimate_swap(_estimate_body(source, target, mode, value))
    balances = await client.get_balances()
    quote = calculate_swap_quote(from_asset=source, to_asset=target, amount=amount,
                                 receive_amount=receive_amount, route=route,
                                 estimate=estimate, balances=balances)
    return replace(quote, quoted_at=datetime.now(timezone.utc), environment=client.environment)


@dataclass(frozen=True, slots=True)
class SwapObservation:
    """Read-only swap observation / Наблюдение статуса существующего обмена."""

    provider_id: str = field(repr=False)
    client_order_id: str = field(repr=False)
    status: SwapStatus
    from_asset: str
    to_asset: str
    from_amount: Decimal
    to_amount: Decimal
    rate: Decimal

    @property
    def terminal(self) -> bool:
        # Officially, failed means manual review and can still complete.
        # failed не конечный статус; pending/paused/unknown тоже.
        return self.status in ("completed", "cancelled")


@dataclass(frozen=True, slots=True)
class SwapLookup:
    """Bounded scan observation; not_seen does not establish nonexistence."""

    result: LookupResult
    record: SwapObservation | None
    scanned_pages: int
    scanned_items: int
    reason: str | None = None


def _observation(data: Mapping[str, object], order_id: str) -> SwapObservation:
    provider_id = data.get("id")
    if not isinstance(provider_id, str) or not _PROVIDER_ID.fullmatch(provider_id):
        raise SwapPreflightError("invalid swap provider ID")
    if data.get("clientOrderId") != order_id:
        raise SwapPreflightError("swap client order ID mismatch")
    status = data.get("status")
    if not isinstance(status, str) or not status.strip():
        raise SwapPreflightError("missing swap status")
    known: SwapStatus = cast(SwapStatus, status) if status in _STATUS_CODES else "unknown"
    source, target = _asset(data.get("fromAsset")), _asset(data.get("toAsset"))
    if source.casefold() == target.casefold():
        raise SwapPreflightError("swap observation asset pair mismatch")
    return SwapObservation(provider_id, order_id, known, source, target,
                           _amount(data.get("fromAmount"), "fromAmount", wire=True),
                           _amount(data.get("toAmount"), "toAmount", wire=True),
                           _amount(data.get("rate"), "rate", wire=True))


def _page_match(items: tuple[dict[str, Any], ...], order_id: str) -> SwapObservation | None:
    matches = []
    for row in items:
        identifier = row.get("clientOrderId")
        if not isinstance(identifier, str) or not identifier.strip():
            raise SwapPreflightError("missing clientOrderId in swap list")
        if identifier == order_id:
            matches.append(row)
    if len(matches) > 1:
        raise SwapPreflightError("duplicate clientOrderId in swap list")
    return _observation(matches[0], order_id) if matches else None


def find_swap_by_client_id(client: XRocketPay, client_order_id: str, *, limit: int = 100,
                           max_pages: int = 20, max_items: int = 2000) -> SwapLookup:
    """Look up a saved clientOrderId in bounded GET pages; never retry a write."""
    order_id = validate_client_id(client_order_id)
    pages = items = 0
    try:
        for page in iter_pages(client, "list_swaps", limit=limit, max_pages=max_pages, max_items=max_items):
            pages, items = pages + 1, items + len(page.items)
            record = _page_match(page.items, order_id)
            if record is not None:
                return SwapLookup("found", record, pages, items)
    except PaginationLimitError:
        return SwapLookup("incomplete", None, pages, items, "scan_limit")
    except (PaginationError, SwapPreflightError):
        return SwapLookup("incomplete", None, pages, items, "invalid_records")
    return SwapLookup("not_seen", None, pages, items, "not_proof_of_absence")


async def async_find_swap_by_client_id(client: AsyncXRocketPay, client_order_id: str, *,
                                      limit: int = 100, max_pages: int = 20,
                                      max_items: int = 2000) -> SwapLookup:
    """Async bounded lookup; same rules / Асинхронная сверка по страницам."""
    order_id = validate_client_id(client_order_id)
    pages = items = 0
    try:
        async for page in async_iter_pages(client, "list_swaps", limit=limit,
                                          max_pages=max_pages, max_items=max_items):
            pages, items = pages + 1, items + len(page.items)
            record = _page_match(page.items, order_id)
            if record is not None:
                return SwapLookup("found", record, pages, items)
    except PaginationLimitError:
        return SwapLookup("incomplete", None, pages, items, "scan_limit")
    except (PaginationError, SwapPreflightError):
        return SwapLookup("incomplete", None, pages, items, "invalid_records")
    return SwapLookup("not_seen", None, pages, items, "not_proof_of_absence")
