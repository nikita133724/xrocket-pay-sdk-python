"""Bounded opt-in traversal of Current Pay cursor lists / Обход списков по курсору."""
from __future__ import annotations

from collections.abc import AsyncIterator, Iterator, Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Literal, get_args

from ._api import AsyncEndpoints, SyncEndpoints
from .errors import XRocketError

CursorEndpoint = Literal[
    "list_invoices", "list_invoice_payments", "list_cheques", "list_personal_cheques",
    "list_multi_cheques", "list_payouts", "list_withdrawals", "list_swaps",
]
# Explicit allowlist of GET methods; checked against the bundled manifest in CI.
# Список разрешённых GET проверяют тесты по манифесту.
PAGINATED_ENDPOINTS: frozenset[str] = frozenset(get_args(CursorEndpoint))


class PaginationError(XRocketError):
    """Invalid or inconsistent list data / API вернул неполные или противоречивые данные."""


class PaginationLimitError(PaginationError):
    """Traversal exceeded a caller bound / Нельзя подтвердить конец в пределах лимита."""


@dataclass(frozen=True, slots=True)
class CursorPage:
    """One validated page, no deduplication / Страница без удаления повторов."""

    # Explicit access still returns raw data; do not dump it in logs.
    # Явный доступ возвращает данные API, но repr их не раскрывает.
    items: tuple[dict[str, Any], ...] = field(repr=False)
    next_cursor: str | None = field(repr=False)
    total: int | None

    def __repr__(self) -> str:
        return (f"CursorPage(item_count={len(self.items)}, "
                f"has_next={self.next_cursor is not None}, total={self.total})")


def _valid_cursor(value: Any) -> bool:
    # Treat a valid token as opaque; never interpret it as a URL / Это не URL.
    return isinstance(value, str) and bool(value.strip())


class _Walk:
    """Shared state for sync/async; never persists a cursor / Курсор лишь в памяти."""

    def __init__(self, endpoint: CursorEndpoint, cursor: str | None, limit: int,
                 max_pages: int, max_items: int, filters: dict[str, Any]) -> None:
        endpoint_type: type = type(endpoint)
        if endpoint_type is not str or endpoint not in PAGINATED_ENDPOINTS:
            raise ValueError("Not a documented GET cursor list endpoint")
        if cursor is not None and not _valid_cursor(cursor):
            raise ValueError("cursor must be a non-blank string or None")
        for key, value in (("limit", limit), ("max_pages", max_pages), ("max_items", max_items)):
            if type(value) is not int or value < 1:
                raise ValueError(f"{key} must be a positive integer")
        if limit > 1000:
            raise ValueError("limit must not exceed 1000 for this helper")
        self.endpoint = endpoint
        self.cursor = cursor
        self.resumed = cursor is not None
        self.visited = set() if cursor is None else {cursor}
        self.max_pages, self.max_items = max_pages, max_items
        self.pages = self.items = 0
        self.filters = deepcopy(filters)
        self.limit = limit

    def params(self) -> dict[str, Any]:
        if self.pages >= self.max_pages:
            raise PaginationLimitError("Continuation exists beyond the configured page budget")
        # Never request more than the remaining budget. At zero remaining,
        # one extra bounded GET can prove a terminal empty page.
        # При исчерпанном лимите разрешён только один контрольный запрос.
        limit = max(1, min(self.limit, self.max_items - self.items))
        return {**self.filters, "cursor": self.cursor, "limit": limit}

    def accept(self, result: Any) -> CursorPage:
        if not isinstance(result, Mapping):
            raise PaginationError("Expected a list response object")
        rows, meta = result.get("items"), result.get("pagination")
        if not isinstance(rows, list) or not isinstance(meta, Mapping) or "next" not in meta:
            raise PaginationError("Expected items array and pagination.next")
        if self.items + len(rows) > self.max_items:
            raise PaginationLimitError("Page exceeds the remaining item budget")
        if not all(isinstance(row, dict) and row for row in rows):
            raise PaginationError("Expected non-empty record objects in items")
        nxt = meta["next"]
        if nxt is not None:
            if not _valid_cursor(nxt):
                raise PaginationError("Invalid pagination.next")
            if nxt in self.visited:
                raise PaginationError("Repeated continuation cursor")
            self.visited.add(nxt)
        # A probe cannot yield extra records or lead to another probe.
        # Если контрольная страница не конечная, лимит не подтверждён.
        if self.items == self.max_items and nxt is not None:
            raise PaginationLimitError("Continuation remains after the terminal-page probe")
        # Payment lists only promise 'next' / Для платежей total необязателен.
        total = meta.get("total")
        if self.endpoint != "list_invoice_payments" or "total" in meta:
            # Swagger uses JSON number; accept bounded integral floats only.
            # Целое число в JSON может быть записано как 1.0; дроби и bool запрещены.
            if type(total) is float and 0 <= total <= 2**53 - 1 and total.is_integer():
                total = int(total)
            if type(total) is not int or total < 0:
                raise PaginationError("Missing or invalid pagination.total")
        self.pages += 1
        self.items += len(rows)
        if nxt is None and not self.resumed and total is not None and self.items < total:
            # Even a legitimate concurrent edit cannot establish completeness here.
            # При меняющихся данных полнота такого результата не доказана.
            raise PaginationError("Terminal page has fewer observed records than its declared total")
        self.cursor = nxt
        return CursorPage(tuple(rows), nxt, total)


def iter_pages(client: SyncEndpoints, endpoint: CursorEndpoint, *, cursor: str | None = None,
               limit: int = 100, max_pages: int = 20, max_items: int = 2000,
               **filters: Any) -> Iterator[CursorPage]:
    """Copy filters immediately and fetch lazily / Копируем фильтры сразу, запрашиваем лениво."""
    walk = _Walk(endpoint, cursor, limit, max_pages, max_items, filters)
    fetch = getattr(client, walk.endpoint)

    def pages() -> Iterator[CursorPage]:
        while True:
            page = walk.accept(fetch(**walk.params()))
            yield page
            if page.next_cursor is None:
                return

    return pages()


def async_iter_pages(client: AsyncEndpoints, endpoint: CursorEndpoint, *,
                           cursor: str | None = None, limit: int = 100, max_pages: int = 20,
                           max_items: int = 2000, **filters: Any) -> AsyncIterator[CursorPage]:
    """Construct eagerly, await one GET at a time / Создаём итератор сразу, без фоновых задач."""
    walk = _Walk(endpoint, cursor, limit, max_pages, max_items, filters)
    fetch = getattr(client, walk.endpoint)

    async def pages() -> AsyncIterator[CursorPage]:
        while True:
            page = walk.accept(await fetch(**walk.params()))
            yield page
            if page.next_cursor is None:
                return

    return pages()


def collect_items(client: SyncEndpoints, endpoint: CursorEndpoint, **options: Any) -> list[dict[str, Any]]:
    """Return all traversed rows or raise / Все полученные записи либо ошибка."""
    return [row for page in iter_pages(client, endpoint, **options) for row in page.items]


async def async_collect_items(client: AsyncEndpoints, endpoint: CursorEndpoint,
                              **options: Any) -> list[dict[str, Any]]:
    """Async all-or-error materialization / Асинхронно: результат целиком либо ошибка."""
    return [row async for page in async_iter_pages(client, endpoint, **options) for row in page.items]


__all__ = [
    "CursorEndpoint", "PAGINATED_ENDPOINTS", "CursorPage", "PaginationError",
    "PaginationLimitError", "iter_pages", "async_iter_pages", "collect_items", "async_collect_items",
]
