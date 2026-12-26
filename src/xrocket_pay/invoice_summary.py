"""Read-only invoice facts / Сводка фактов xRocket без действий приложения."""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
import re
from types import MappingProxyType
from typing import Any

from ._api import AsyncEndpoints, SyncEndpoints
from .checkout import _currency, _identifier, _money, _timestamp
from .pagination import CursorPage, PaginationError, async_iter_pages, iter_pages
from .pricing import _exact

__all__ = ["InvoicePaymentSummary", "summarize_invoice_payments", "get_invoice_summary",
           "async_get_invoice_summary"]

_STATES = ("paid", "pending", "expired", "failed", "cancelled")
_INVOICE_STATES = ("active", "partially_paid", "paid", "expired", "cancelled")
_MAX_ROWS = 10000
_HEX_NETWORKS = frozenset({"BSC", "ETH", "BTC", "TRX", "LTC"})
_NETWORK_CODES = _HEX_NETWORKS | {"TON", "SOL"}
_HASH_HEX = re.compile(r"(?:0[xX])?([A-Fa-f0-9]{64})", re.ASCII)


@dataclass(frozen=True, slots=True)
class InvoicePaymentSummary:
    """Complete means consistent evidence, not that an invoice/order is paid.

    Полнота выборки не означает готовность заказа к выдаче.
    """
    invoice_id: str = field(repr=False)
    invoice_status: str = field(repr=False)
    price_mode: str
    price_currency: str | None = field(repr=False)
    price_amount: Decimal | None = field(repr=False)
    min_payment: Decimal | None = field(repr=False)
    num_payments: int | None
    observed_rows: int
    status_counts: Mapping[str, int]
    finalized_rows: int
    unfinalized_rows: int
    missing_finality_rows: int
    confirmed_paid: int | None
    gross_by_currency: Mapping[str, Decimal] = field(repr=False)
    net_by_currency: Mapping[str, Decimal] = field(repr=False)
    issues: tuple[str, ...]

    @property
    def complete(self) -> bool:
        return not self.issues


def _finality(row: Mapping[str, Any]) -> str:
    if "finalizedAt" not in row:
        return "missing"
    if row["finalizedAt"] is None:
        return "unfinalized"
    try:
        _timestamp(row["finalizedAt"])
    except (ValueError, TypeError, OverflowError):
        return "missing"
    return "finalized"


def _identity(value: object, *, max_length: int = 256) -> str:
    if not isinstance(value, str) or not (0 < len(value) <= max_length
                                         and value.isprintable() and value.strip() == value):
        raise ValueError("invalid identity")
    return value


def _remember(seen: set, key: object, issues: set[str], reason: str) -> None:
    if key in seen:
        issues.add(reason)
    seen.add(key)


def _payment(row: Mapping[str, Any], paid: bool, payment_ids: set, tx_ids: set,
             hashes: set, issues: set[str], price_currency: str | None,
             allowed_pay: str | None, currency_codes: dict[str, str]) -> tuple[str, Fraction, str, Fraction] | None:
    """A payment amount is an aggregate, never add it to transaction amounts."""
    if "id" in row:
        _remember(payment_ids, _identity(row["id"]), issues, "duplicate_payment_id")
    txs = row.get("transactions")
    if not isinstance(txs, list) or len(txs) > _MAX_ROWS or len(tx_ids) + len(txs) > _MAX_ROWS:
        raise ValueError("missing or oversized transactions")
    pay = _currency(row.get("payCurrency"))
    receive = _currency(row.get("receiveCurrency"))
    # Current Pay: payment.receiveCurrency is the exact invoice priceCurrency.
    # Не подменяем валюту зачисления или допустимую валюту оплаты.
    if receive != price_currency:
        issues.add("payment_receive_currency_mismatch")
    if allowed_pay is not None and pay != allowed_pay:
        issues.add("payment_pay_currency_mismatch")
    for code in (pay, receive):
        # Do not silently normalize unknown asset codes or split ambiguous aliases.
        if currency_codes.setdefault(code.casefold(), code) != code:
            issues.add("ambiguous_currency_code")
    gross = Fraction(_money(row.get("payAmount"), allow_zero=not paid))
    net = Fraction(_money(row.get("receiveAmount"), allow_zero=True))
    subtotal = Fraction(0)
    if paid and (not txs or (receive == pay and net > gross)):
        raise ValueError("inconsistent amounts/evidence")
    for tx in txs:
        if not isinstance(tx, Mapping):
            raise ValueError("missing transaction")
        _remember(tx_ids, _identity(tx.get("id")), issues, "duplicate_transaction_id")
        kind, state = tx.get("type"), tx.get("status")
        if kind not in ("internal", "blockchain") or state not in ("pending","confirming","confirmed","failed"):
            issues.add("unknown_transaction")
        detail = tx.get("tx")
        if kind == "blockchain" and detail is not None:
            if not isinstance(detail, Mapping):
                raise ValueError("invalid transaction details")
            network = _currency(detail.get("network"))
            digest = _identity(detail.get("txHash"), max_length=512)
            # EVM hex is case-insensitive; do not case-fold base58/base64.
            # Регистр важен для base58/base64, но не для hex-хешей EVM.
            canonical_network = network.upper()
            if canonical_network in _NETWORK_CODES:
                network = canonical_network
            match = _HASH_HEX.fullmatch(digest) if network in _HEX_NETWORKS else None
            if match is not None:
                digest = match.group(1).lower()
            elif network in ("ETH","BSC") and digest.lower().startswith("0x"):
                digest = digest.lower()
            _remember(hashes, (network,digest), issues, "duplicate_chain_hash")
        if not paid:
            if state == "confirmed":
                issues.add("confirmed_transaction_on_nonpaid_payment")
            continue
        if state != "confirmed" or _finality(tx) != "finalized" or tx.get("payCurrency") != pay:
            raise ValueError("unconfirmed transaction or currency mismatch")
        amt = Fraction(_money(tx.get("payAmount")))
        if kind == "internal" and detail is not None:
            raise ValueError("unexpected transaction details")
        if kind == "blockchain" and (not isinstance(detail, Mapping)
                or detail.get("status") != "confirmed" or detail.get("currency") != pay
                or Fraction(_money(detail.get("amount"))) != amt):
            raise ValueError("blockchain evidence mismatch")
        subtotal += amt
    if paid:
        if gross != subtotal:
            raise ValueError("transaction sum mismatch")
        return pay, gross, receive, net
    return None


def _terminal_rows(page: object) -> list:
    if not isinstance(page, Mapping):
        raise PaginationError("Expected complete invoice payment page")
    rows, meta = page.get("items"), page.get("pagination")
    if (not isinstance(rows, list) or len(rows) > _MAX_ROWS
            or not isinstance(meta, Mapping) or "next" not in meta or meta["next"] is not None
            or not all(isinstance(row, Mapping) and row for row in rows)):
        raise PaginationError("Missing or incomplete invoice payment page")
    if "total" in meta and (type(meta["total"]) is not int or meta["total"] != len(rows)):
        raise PaginationError("Inconsistent invoice payment total")
    return rows


def summarize_invoice_payments(invoice: Mapping[str, Any], payment_page: Mapping[str, Any],
                               *, queried_invoice_id: str) -> InvoicePaymentSummary:
    """Summarize trusted REST responses for the same invoice and app/environment.

    Supply the whole list from the initial cursor, not a resumed final page.
    Передавайте полную выдачу с начала, не последнюю страницу многостраничного ответа.
    """
    _identifier(queried_invoice_id, "invoice id")
    if not isinstance(invoice, Mapping) or invoice.get("id") != queried_invoice_id:
        raise ValueError("Invoice does not match the payment query")
    rows = _terminal_rows(payment_page)
    issues: set[str] = set()
    invoice_state = invoice.get("status")
    if invoice_state not in _INVOICE_STATES:
        issues.add("unknown_invoice_status")
    mode, asset, price, minimum = "unknown", None, None, None
    try:
        asset = _currency(invoice.get("priceCurrency"))
        if ("priceAmount" in invoice) == ("minPayment" in invoice):
            raise ValueError("ambiguous price mode")
        if "priceAmount" in invoice:
            price = _money(invoice["priceAmount"])
            mode = "fixed"
        else:
            minimum = _money(invoice["minPayment"])
            mode = "open"
    except (ValueError, TypeError):
        issues.add("invalid_invoice_terms")
    # If specified, current API payCurrencies contains exactly the price code.
    # Absence is allowed; do not invent a restriction that the response did not give.
    allowed_pay = None
    if "payCurrencies" in invoice:
        currencies = invoice["payCurrencies"]
        if asset is None or not isinstance(currencies, list) or currencies != [asset]:
            issues.add("invalid_invoice_pay_currencies")
        else:
            allowed_pay = asset
    # numPayments is a creation field, not guaranteed on reads. Never infer it.
    # Не подставляем число строк вместо заданного при создании лимита.
    n = invoice.get("numPayments")
    if "numPayments" in invoice and (type(n) is not int or not 1 <= n <= 1_000_000):
        n = None
        issues.add("invalid_num_payments")

    statuses: Counter[str] = Counter()
    finality: Counter[str] = Counter()
    gross: dict[str, Fraction] = defaultdict(Fraction)
    net: dict[str, Fraction] = defaultdict(Fraction)
    payment_ids: set[str] = set()
    tx_ids: set[str] = set()
    hashes: set[tuple[str, str]] = set()
    currency_codes = {asset.casefold(): asset} if asset is not None else {}
    count = transaction_count = 0
    for row in rows:
        if "invoiceId" in row and row["invoiceId"] != queried_invoice_id:
            issues.add("payment_invoice_mismatch")
        if ("clientInvoiceId" in row and "clientInvoiceId" in invoice
                and row["clientInvoiceId"] != invoice["clientInvoiceId"]):
            issues.add("payment_invoice_mismatch")
        transactions = row.get("transactions")
        if isinstance(transactions, list):
            transaction_count += len(transactions)
            if transaction_count > _MAX_ROWS:
                raise PaginationError("Invoice transactions exceed the summary budget")
        state = row.get("status")
        if state not in _STATES:
            state = "unknown"
            issues.add("unknown_payment_status")
        statuses[state] += 1
        final = _finality(row)
        finality[final] += 1
        if final == "missing":
            issues.add("missing_or_invalid_finality")
        elif state in ("paid","failed","expired","cancelled") and final != "finalized":
            issues.add("terminal_status_not_finalized")
        elif state == "pending" and final == "finalized":
            issues.add("pending_status_finalized")
        try:
            amounts = _payment(row, state == "paid", payment_ids, tx_ids, hashes, issues,
                               asset, allowed_pay, currency_codes)
        except (ValueError, TypeError, OverflowError):
            issues.add("invalid_payment_evidence")
            continue
        if amounts is not None and final == "finalized":
            pc, pg, rc, rn = amounts
            gross[pc] += pg
            net[rc] += rn
            count += 1
    if invoice_state == "paid" and count == 0:
        issues.add("paid_invoice_without_confirmed_payment")
    return InvoicePaymentSummary(
        queried_invoice_id, invoice_state if isinstance(invoice_state,str) else "unknown", mode,
        asset, price, minimum, n, len(rows), MappingProxyType(dict(statuses)),
        finality["finalized"], finality["unfinalized"], finality["missing"], None if issues else count,
        MappingProxyType({c:_exact(v) for c,v in sorted(gross.items())} if not issues else {}),
        MappingProxyType({c:_exact(v) for c,v in sorted(net.items())} if not issues else {}),
        tuple(sorted(issues)),
    )


def _merge(pages: Sequence[CursorPage]) -> dict[str, Any]:
    totals = {p.total for p in pages if p.total is not None}
    if not pages or pages[-1].next_cursor is not None or len(totals) > 1:
        raise PaginationError("Incomplete or changing invoice payment list")
    return {"items": [r for p in pages for r in p.items],
            "pagination": {"next": None, **({"total":totals.pop()} if totals else {})}}


def _options(invoice_id: str, limit: int, max_pages: int, max_items: int) -> dict[str, Any]:
    _identifier(invoice_id, "invoice id")
    for value, maximum in ((limit,1000),(max_pages,1000),(max_items,_MAX_ROWS)):
        if type(value) is not int or not 1 <= value <= maximum:
            raise ValueError("Invalid invoice summary pagination bound")
    return dict(invoice_id=invoice_id,limit=limit,max_pages=max_pages,max_items=max_items)


def get_invoice_summary(client: SyncEndpoints, invoice_id: str, *, limit: int = 100,
                        max_pages: int = 20, max_items: int = 2000) -> InvoicePaymentSummary:
    """GET invoice then payment pages once / Только чтение, без фонового опроса."""
    options = _options(invoice_id,limit,max_pages,max_items)
    inv = client.get_invoice(invoice_id=invoice_id)
    if not isinstance(inv, Mapping) or inv.get("id") != invoice_id:
        raise ValueError("Invoice does not match the payment query")
    pages = list(iter_pages(client,"list_invoice_payments",**options))
    return summarize_invoice_payments(inv,_merge(pages),queried_invoice_id=invoice_id)


async def async_get_invoice_summary(client: AsyncEndpoints, invoice_id: str, *, limit: int = 100,
                                    max_pages: int = 20, max_items: int = 2000) -> InvoicePaymentSummary:
    """Async twin: bounded sequential reads / Последовательные ограниченные GET."""
    options = _options(invoice_id,limit,max_pages,max_items)
    inv = await client.get_invoice(invoice_id=invoice_id)
    if not isinstance(inv, Mapping) or inv.get("id") != invoice_id:
        raise ValueError("Invoice does not match the payment query")
    pages = [p async for p in async_iter_pages(client,"list_invoice_payments",**options)]
    return summarize_invoice_payments(inv,_merge(pages),queried_invoice_id=invoice_id)
