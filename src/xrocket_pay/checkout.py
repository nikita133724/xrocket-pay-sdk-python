"""Fixed-price on-chain website checkout / Фиксированный счёт сайта с оплатой по адресу.

Explicit writes only: one invoice, then one payment address. Verification is
read-only, and never fulfils an order by itself.
Явные операции: один счёт, один адрес. Проверка не выдаёт товар сама.
"""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, fields, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction
import inspect
import json
import math
import re
from typing import Any, Literal, cast

from .errors import APIError, XRocketError
from .pricing import FeeQuote, FiatQuote, _exact, _number
from .types import (InvoiceCallbackRequestDto, InvoiceCreateRequestDto, InvoiceCustomerRequestDto,
                    InvoiceCreatePaymentAddressRequestDto, InvoiceUrlRequestDto)

from . import AsyncXRocketPay, XRocketPay

__all__ = [
    "CheckoutTerms", "Checkout", "InvoiceCreated", "CheckoutError", "CheckoutVerification",
    "prepare_checkout", "create_checkout", "async_create_checkout", "verify_checkout_payment",
    "check_checkout", "async_check_checkout", "get_checkout_networks", "async_get_checkout_networks",
    "CheckoutNetworkUnavailable", "underpayment_message",
    "verify_internal_payment", "check_internal_payment", "async_check_internal_payment",
]
Network = Literal["TON", "BSC", "ETH", "BTC", "TRX", "SOL", "LTC"]
_NETWORKS = frozenset({"TON", "BSC", "ETH", "BTC", "TRX", "SOL", "LTC"})
_CODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", re.ASCII)
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._~-]{0,255}", re.ASCII)
_ADDRESS = re.compile(r"(?:[A-Za-z0-9][A-Za-z0-9_-]{0,511}|-?[0-9]{1,10}:[A-Fa-f0-9]{64})", re.ASCII)
_HASH = re.compile(r"[A-Za-z0-9+/=_-]{1,512}", re.ASCII)
_Clock = Callable[[], datetime]
_PROBLEM_TYPE = re.compile(r"/api/problems/[a-z][a-z0-9_]{0,80}", re.ASCII)
_MAX_PAYMENT_PAGES = 100
_MAX_PAYMENT_ITEMS = 10_000
_MAX_PAYMENT_EVIDENCE_BYTES = 16 * 1024 * 1024  # Conservative aggregate estimate.
_EVM_HEX = re.compile(r"[0-9a-fA-F]+", re.ASCII)
_PAYMENT_PAGE_SIZE = 100
_RECORD_VERSION = 1
_RECORD_MONEY_FIELDS = frozenset({
    "amount", "expected_net", "base_amount", "fee_percent",
    "estimated_invoice_fee", "estimated_receive_amount", "fiat_amount",
})


def _utc() -> datetime:
    return datetime.now(timezone.utc)


def _identifier(value: object, name: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValueError(f"{name} must be a non-empty safe identifier")
    return value


def _currency(value: object) -> str:
    if not isinstance(value, str) or not _CODE.fullmatch(value):
        raise ValueError("invalid crypto currency code")
    return value


def _timestamp(value: object) -> datetime:
    if not isinstance(value, str) or len(value) > 64:
        raise ValueError("missing or malformed API timestamp")
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("timestamp must have a timezone")
    return parsed.astimezone(timezone.utc)


def _money(value: object, *, allow_zero: bool = False) -> Decimal:
    # Preserve decimal strings at the response boundary / Суммы ответа — строки.
    if not isinstance(value, str):
        raise ValueError("API money fields must be decimal strings")
    return _number(value, "money", allow_zero=allow_zero)


def _map(value: object) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise ValueError("expected an API object")
    return value


class CheckoutNetworkUnavailable(XRocketError):
    """No known advertised checkout network for asset / Нет доступной сети."""


def _networks(asset: str, rows: object) -> tuple[Network, ...]:
    if not isinstance(rows, list):
        raise CheckoutNetworkUnavailable("invalid currency catalog")
    matches = [r for r in rows if isinstance(r, Mapping) and r.get("code") == asset
               and r.get("kind") == "crypto"]
    if len(matches) != 1 or not isinstance(matches[0].get("networks"), list):
        raise CheckoutNetworkUnavailable("missing or ambiguous crypto asset")
    codes: dict[Network, None] = {}
    for entry in matches[0]["networks"]:
        code = entry.get("code") if isinstance(entry, Mapping) else None
        if isinstance(code, str) and code in _NETWORKS:
            codes[cast(Network, code)] = None
    if not codes:
        raise CheckoutNetworkUnavailable("no supported network advertised for this asset")
    return tuple(codes)


def get_checkout_networks(client: XRocketPay, *, asset: str) -> tuple[Network, ...]:
    """Read the public crypto catalog; no guessed network / Сети из текущего каталога."""
    asset = _currency(asset)
    return _networks(asset, client.list_currencies(kind="crypto"))


async def async_get_checkout_networks(client: AsyncXRocketPay, *, asset: str) -> tuple[Network, ...]:
    """Read advertised networks asynchronously / Асинхронно получить сети."""
    asset = _currency(asset)
    return _networks(asset, await client.list_currencies(kind="crypto"))


_METADATA_LIMIT = 4096  # Documented per-object 4 KB: callback.payload and data.


def _metadata_text(value: object, field: str, max_length: int | None = None) -> str:
    # Field name is fixed, never include the supplied value in an error.
    # Не вставляем данные клиента в сообщение исключения.
    if not isinstance(value, str) or (max_length is not None and len(value) > max_length):
        raise ValueError(f"{field} must be a string within the API length limit")
    try:
        value.encode("utf-8")
    except UnicodeError:
        pass
    else:
        return value
    raise ValueError(f"{field} is not valid UTF-8 text") from None


def _snapshot_json_object(value: object, field: str) -> dict[str, Any]:
    """Copy the documented <=4 KB JSON payload without retaining input containers."""
    if not isinstance(value, Mapping):
        raise TypeError(f"{field} must be a JSON object")
    seen: set[int] = set()
    budget = [_METADATA_LIMIT + 1]

    def copy(item: Any, depth: int) -> Any:
        budget[0] -= 1
        if depth > 32 or budget[0] < 0:
            raise ValueError()
        if item is None or type(item) is bool:
            return item
        if type(item) is str:
            # Avoid building an oversized serialized string before size check.
            if len(item) > _METADATA_LIMIT:
                raise ValueError()
            return item
        if type(item) is int:
            if item.bit_length() > _METADATA_LIMIT * 3:
                raise ValueError()
            return item
        if type(item) is float:
            if not math.isfinite(item):
                raise ValueError()
            return item
        if isinstance(item, (Mapping, list, tuple)):
            ident = id(item)
            if ident in seen:
                raise ValueError()
            seen.add(ident)
            try:
                if isinstance(item, Mapping):
                    out = {}
                    for key, entry in item.items():
                        if type(key) is not str or len(key) > _METADATA_LIMIT:
                            raise ValueError()
                        out[key] = copy(entry, depth + 1)
                    return out
                return [copy(entry, depth + 1) for entry in item]
            finally:
                seen.remove(ident)
        raise TypeError()

    try:
        result = copy(value, 0)
        encoded = json.dumps(result, ensure_ascii=False, allow_nan=False,
                             separators=(",", ":")).encode("utf-8")
        if len(encoded) > _METADATA_LIMIT:
            raise ValueError()
    except (ValueError, TypeError, RecursionError, UnicodeError, OverflowError):
        pass
    else:
        return cast(dict[str, Any], result)
    raise ValueError(f"{field} must be valid JSON within 4096 UTF-8 bytes") from None


def _checkout_metadata(*, description: str | None,
                       callback: InvoiceCallbackRequestDto | None,
                       url: InvoiceUrlRequestDto | None,
                       customer: InvoiceCustomerRequestDto | None,
                       data: Mapping[str, Any] | None,
                       platform_id: str | None) -> dict[str, Any]:
    """Snapshot only documented metadata, never overwrite agreed price fields."""
    result: dict[str, Any] = {}
    if description is not None:
        result["description"] = _metadata_text(description, "description", 1000)
    if callback is not None:
        if not isinstance(callback, Mapping) or not set(callback).issubset({"callbackUrl", "payload"}):
            raise ValueError("callback must be an InvoiceCallbackRequestDto")
        cb: dict[str, Any] = {}
        if "callbackUrl" in callback:
            cb["callbackUrl"] = _metadata_text(callback["callbackUrl"], "callback.callbackUrl", 500)
        if "payload" in callback:
            cb["payload"] = _snapshot_json_object(callback["payload"], "callback.payload")
        result["callback"] = cb
    for name, value, keys, max_length in (
        ("url", url, ("successUrl", "cancelUrl"), 500),
        ("customer", customer, ("id", "email", "telegramId", "telegramUsername"), None),
    ):
        if value is not None:
            if not isinstance(value, Mapping) or not set(value).issubset(keys):
                raise ValueError(f"{name} must use documented metadata fields")
            result[name] = {key: _metadata_text(cast(Mapping[str, object], value)[key], f"{name}.{key}", max_length)
                            for key in keys if key in value}
    if data is not None:
        result["data"] = _snapshot_json_object(data, "data")
    if platform_id is not None:
        result["platformId"] = _metadata_text(platform_id, "platformId")
    return result


@dataclass(frozen=True, slots=True)
class CheckoutTerms:
    """Persist and disclose before creating; no request yet / Согласованная цена до запроса."""
    client_invoice_id: str
    asset: str
    network: Network
    amount: Decimal
    expires_in_ms: int
    expected_net: Decimal | None = None
    base_amount: Decimal | None = None
    fee_percent: Decimal | None = None
    estimated_invoice_fee: Decimal | None = None
    estimated_receive_amount: Decimal | None = None
    fee_mode: str | None = None
    fiat: str | None = None
    fiat_amount: Decimal | None = None

    def invoice_body(self, *, description: str | None = None,
                     callback: InvoiceCallbackRequestDto | None = None,
                     url: InvoiceUrlRequestDto | None = None,
                     customer: InvoiceCustomerRequestDto | None = None,
                     data: Mapping[str, Any] | None = None,
                     platform_id: str | None = None) -> InvoiceCreateRequestDto:
        """Build a fixed crypto invoice with optional trusted server metadata.

        Detached snapshot, no network or order mutation / Копия с фиксированной ценой.
        """
        metadata = _checkout_metadata(description=description, callback=callback, url=url,
                                      customer=customer, data=data, platform_id=platform_id)
        return cast(InvoiceCreateRequestDto, {
            "priceAmount": format(self.amount, "f"),
            "priceCurrency": self.asset, "payCurrencies": [self.asset],
            "payoutCurrency": self.asset, "clientInvoiceId": self.client_invoice_id,
            "expiresIn": self.expires_in_ms, "numPayments": 1,
            **metadata,
        })

    def public_details(self) -> dict[str, str | int | None]:
        """Safe monetary presentation, not a payment confirmation / Только раскрытие цены."""
        def fmt(x: Decimal | None) -> str | None:
            return format(x, "f") if x is not None else None
        return {
            "asset": self.asset, "network": self.network, "amount": fmt(self.amount),
            "base_amount": fmt(self.base_amount), "fee_mode": self.fee_mode,
            "invoice_fee_percent": fmt(self.fee_percent),
            "estimated_invoice_fee": fmt(self.estimated_invoice_fee),
            "estimated_receive_amount": fmt(self.estimated_receive_amount),
            "wallet_network_fee": None,  # Uncontrolled wallet/network fee; not included.
            "fiat": self.fiat, "fiat_amount": fmt(self.fiat_amount),
            "expires_in_ms": self.expires_in_ms,
        }


def prepare_checkout(*, client_invoice_id: str, amount: str | Decimal | FiatQuote | FeeQuote,
                     network: Network, asset: str | None = None, expires_in_ms: int,
                     expected_net: str | Decimal | None = None) -> CheckoutTerms:
    """Pure price preparation / Чистая подготовка цены; сеть не используется."""
    order_id = _identifier(client_invoice_id, "client_invoice_id")
    if network not in _NETWORKS:
        raise ValueError("unsupported network code")
    if type(expires_in_ms) is not int or not 1 <= expires_in_ms <= 2**53 - 1:
        raise ValueError("expires_in_ms must be a positive safe integer in milliseconds")
    quote = amount if isinstance(amount, FeeQuote) else None
    fiat_quote: FiatQuote | None = (
        amount if isinstance(amount, FiatQuote) else quote.fiat_quote if quote else None
    )
    if isinstance(amount, (FeeQuote, FiatQuote)):
        if asset is not None and asset != amount.asset:
            raise ValueError("asset must match quote")
        asset = amount.asset
        amount = amount.gross_amount if isinstance(amount, FeeQuote) else amount.crypto_amount
    asset = _currency(asset)
    if not isinstance(amount, (str, Decimal)):
        raise TypeError("amount must be a decimal string, Decimal or a price quote")
    gross = _number(amount, "amount")
    if expected_net is not None and not isinstance(expected_net, (str, Decimal)):
        raise TypeError("expected_net must be a decimal string or Decimal")
    threshold = _number(expected_net, "expected_net", allow_zero=True) if expected_net is not None else None
    if quote is not None and quote.mode == "preserve_net":
        # Explicit additional minimum may increase but never silently override
        # the agreed net target. / Согласованный минимум нельзя уменьшить.
        threshold = max(threshold if threshold is not None else Decimal(0), quote.base_amount)
    if threshold is not None and threshold > gross:
        raise ValueError("expected_net must not exceed the gross amount")
    return CheckoutTerms(
        order_id, asset, network, gross, expires_in_ms, threshold,
        quote.base_amount if quote else None, quote.fee_percent if quote else None,
        quote.estimated_fee if quote else None, quote.estimated_net if quote else None,
        quote.mode if quote else None, fiat_quote.fiat if fiat_quote else None,
        fiat_quote.fiat_amount if fiat_quote else None,
    )


@dataclass(frozen=True, slots=True)
class InvoiceCreated:
    """Durably store after first write / Сохранить после создания счёта."""
    invoice_id: str
    client_invoice_id: str
    environment: str


@dataclass(frozen=True, slots=True)
class Checkout:
    terms: CheckoutTerms
    invoice_id: str
    environment: str
    address: str
    invoice_expires_at: datetime
    address_expires_at: datetime
    min_amount: Decimal | None

    @property
    def amount(self) -> Decimal:
        return self.terms.amount

    @property
    def expires_at(self) -> datetime:
        return min(self.invoice_expires_at, self.address_expires_at)

    def public_details(self, *, now: datetime | None = None) -> dict[str, str | int | None]:
        # Only known checkout facts, never raw xRocket payload or payment links.
        # Никаких токенов, плательщика, служебных ссылок.
        return {
            **self.terms.public_details(), "address": self.address,
            "expires_at": self.expires_at.isoformat(),
            # Display-only state; authoritative status requires check_checkout().
            "status": "active" if (now if now is not None else _utc()) < self.expires_at else "expired",
        }


    def to_record(self) -> dict[str, object]:
        """Serialize for trusted server-side persistence, never a browser token.

        Запись для доверенного серверного хранилища. Не является доказательством оплаты.
        """
        terms = {f.name: getattr(self.terms, f.name) for f in fields(CheckoutTerms)}
        for key in _RECORD_MONEY_FIELDS:
            if terms[key] is not None:
                if not isinstance(terms[key], Decimal):
                    raise ValueError("stored monetary terms must be Decimal")
                terms[key] = str(terms[key])
        if self.min_amount is not None and not isinstance(self.min_amount, Decimal):
            raise ValueError("stored minimum must be Decimal")
        record = {
            "version": _RECORD_VERSION, "terms": terms, "invoice_id": self.invoice_id,
            "environment": self.environment, "address": self.address,
            "invoice_expires_at": self.invoice_expires_at.isoformat(),
            "address_expires_at": self.address_expires_at.isoformat(),
            "min_amount": str(self.min_amount) if self.min_amount is not None else None,
        }
        # The public dataclass can be constructed directly; reject invalid records.
        type(self).from_record(record)
        return record

    @classmethod
    def from_record(cls, record: object) -> Checkout:
        """Restore versioned data from the application's own database only.

        Validates shape, not authenticity. / Проверка структуры, не подлинности.
        """
        row = _map(record)
        expected = {"version", "terms", "invoice_id", "environment", "address",
                    "invoice_expires_at", "address_expires_at", "min_amount"}
        if set(row) != expected or type(row["version"]) is not int or row["version"] != _RECORD_VERSION:
            raise ValueError("unsupported checkout record schema or version")
        raw: Mapping[str, Any] = _map(row["terms"])
        if set(raw) != {f.name for f in fields(CheckoutTerms)}:
            raise ValueError("invalid checkout terms record schema")
        money = {key: _money(raw[key], allow_zero=key not in {"amount", "base_amount", "fiat_amount"})
                 if raw[key] is not None else None for key in _RECORD_MONEY_FIELDS}
        base = prepare_checkout(client_invoice_id=raw["client_invoice_id"], asset=raw["asset"],
                                network=raw["network"], amount=raw["amount"],
                                expires_in_ms=raw["expires_in_ms"], expected_net=money["expected_net"])
        fee_keys = {"base_amount", "fee_percent", "estimated_invoice_fee", "estimated_receive_amount"}
        mode = raw["fee_mode"]
        if mode is None:
            if any(money[k] is not None for k in fee_keys):
                raise ValueError("incomplete checkout fee disclosure")
        else:
            if mode not in ("merchant_absorbs", "preserve_net"):
                raise ValueError("invalid checkout fee disclosure")
            nominal, pct = money["base_amount"], money["fee_percent"]
            fee, receive = money["estimated_invoice_fee"], money["estimated_receive_amount"]
            if not (pct is not None and nominal is not None and fee is not None
                    and receive is not None and pct < 100 and nominal <= base.amount
                    and Fraction(fee) + Fraction(receive) == Fraction(base.amount)
                    and Fraction(fee) == Fraction(base.amount) * Fraction(pct) / 100):
                raise ValueError("inconsistent checkout fee disclosure")
            if mode == "merchant_absorbs" and nominal != base.amount:
                raise ValueError("merchant-absorbed price mismatch")
            if mode == "preserve_net" and (base.expected_net is None or base.expected_net < nominal
                                            or receive < nominal):
                raise ValueError("missing preserved minimum receipt")
        fiat = raw["fiat"]
        if fiat is None:
            if money["fiat_amount"] is not None:
                raise ValueError("incomplete fiat disclosure")
        elif (not isinstance(fiat, str) or not re.fullmatch(r"[A-Z]{3}", fiat)
              or fiat == base.asset.upper() or money["fiat_amount"] is None):
            raise ValueError("invalid fiat disclosure")
        restored = replace(base, base_amount=money["base_amount"], fee_percent=money["fee_percent"],
                           estimated_invoice_fee=money["estimated_invoice_fee"],
                           estimated_receive_amount=money["estimated_receive_amount"],
                           fee_mode=mode, fiat=fiat, fiat_amount=money["fiat_amount"])
        invoice_id = _identifier(row["invoice_id"], "invoice id")
        env = row["environment"]
        address = row["address"]
        if env not in ("production", "testnet"):
            raise ValueError("invalid checkout environment")
        if not isinstance(address, str) or not _ADDRESS.fullmatch(address):
            raise ValueError("malformed stored payment address")
        minimum = None if row["min_amount"] is None else _money(row["min_amount"], allow_zero=True)
        if minimum is not None and minimum > base.amount:
            raise ValueError("minimum exceeds checkout price")
        # Expired orders can be restored for reconciliation; never renew their address.
        return cls(restored, invoice_id, env, address, _timestamp(row["invoice_expires_at"]),
                   _timestamp(row["address_expires_at"]), minimum)


class _ValidationFailure(ValueError):
    def __init__(self, reason: str, minimum: Decimal | None = None) -> None:
        self.reason, self.minimum = reason, minimum
        super().__init__(reason)


class CheckoutError(XRocketError):
    """No automatic replay; reconcile existing IDs / Без повторной записи, нужна сверка."""
    def __init__(self, *, client_invoice_id: str, invoice_id: str | None,
                 stage: str, ambiguous: bool, reason: str = "reconcile_required",
                 minimum: Decimal | None = None, status_code: int | None = None,
                 problem_type: str | None = None, retry_after: float | None = None) -> None:
        self.client_invoice_id = client_invoice_id
        self.invoice_id = invoice_id
        self.stage = stage
        self.ambiguous = ambiguous
        self.reason = reason
        self.minimum = minimum
        self.status_code = status_code
        self.problem_type = problem_type
        self.retry_after = retry_after
        super().__init__(f"checkout stopped at {stage} ({reason}); reconcile the order before any retry")


def _same_invoice(terms: CheckoutTerms, invoice_id: str, data: object) -> Mapping[str, object]:
    row = _map(data)
    if row.get("id") != invoice_id or row.get("clientInvoiceId") != terms.client_invoice_id:
        raise ValueError("invoice or client order ID mismatch")
    if row.get("priceCurrency") != terms.asset or _money(row.get("priceAmount")) != terms.amount:
        raise ValueError("invoice price does not match the fixed checkout")
    if row.get("minPayment") is not None:
        raise ValueError("open-amount invoice is not a fixed checkout")
    # The field is optional on Current Pay responses. Its absence is not a
    # multi-currency invoice; a present value must match the one agreed asset.
    if "payCurrencies" in row and row["payCurrencies"] != [terms.asset]:
        raise ValueError("invoice payment currency mismatch")
    if "payoutCurrency" in row and row["payoutCurrency"] != terms.asset:
        raise ValueError("invoice payout currency mismatch")
    if "expiresIn" in row:
        lifetime = row["expiresIn"]
        if type(lifetime) not in (int, float) or lifetime != terms.expires_in_ms:
            raise ValueError("invoice lifetime mismatch")
    return row


def _validated_invoice(terms: CheckoutTerms, invoice_id: str, data: object,
                       now: datetime, *, request_started_at: datetime | None = None) -> datetime:
    row = _same_invoice(terms, invoice_id, data)
    if row.get("status") != "active":
        raise ValueError("new invoice is not active")
    expires_at = _timestamp(row.get("expiresAt"))
    if "createdAt" in row:
        # createdAt is required by InvoiceDto. Do not restart the lifetime when
        # attaching an address to an existing invoice later.
        created_at = _timestamp(row["createdAt"])
    elif request_started_at is not None:
        # For a fresh POST the locally captured request start is a conservative
        # fallback. An existing invoice without its creation time is ambiguous.
        created_at = request_started_at
    else:
        raise ValueError("missing existing invoice creation time")
    starts = min(created_at, now)
    if request_started_at is not None:
        starts = min(starts, request_started_at)
    lifetime = timedelta(milliseconds=terms.expires_in_ms)
    # Subtract first: a huge agreed duration could exceed datetime.max, but
    # the returned expiry itself is already bounded by the timestamp parser.
    if expires_at - starts > lifetime:
        expires_at = starts + lifetime
    if expires_at <= now:
        raise ValueError("invoice expired before address creation")
    return expires_at


def _validated_address(terms: CheckoutTerms, invoice_id: str, environment: str,
                       invoice_expiry: datetime, data: object, now: datetime) -> Checkout:
    row = _map(data)
    raw_address = row.get("address")
    # Opaque blockchain address, not executable markup or an untrusted URL.
    # Не интерпретируем адрес как URL; проверяем лишь безопасный формат.
    if not isinstance(raw_address, str) or not _ADDRESS.fullmatch(raw_address):
        raise ValueError("malformed payment address")
    if row.get("payNetwork") != terms.network or row.get("payCurrency") != terms.asset:
        raise ValueError("address network or currency mismatch")
    expiry = _timestamp(row.get("expiresAt"))
    if min(expiry, invoice_expiry) <= now:
        raise ValueError("payment address or invoice already expired")
    minimum = _money(row["minAmount"], allow_zero=True) if "minAmount" in row else None
    if minimum is not None and minimum > terms.amount:
        raise _ValidationFailure("network_minimum_exceeds_price", minimum)
    return Checkout(terms, invoice_id, environment, raw_address, invoice_expiry, expiry, minimum)


def _error(terms: CheckoutTerms, stage: str, invoice_id: str | None, exc: BaseException,
           *, unknown: bool = False) -> CheckoutError:
    reason = exc.reason if isinstance(exc, _ValidationFailure) else "reconcile_required"
    minimum = exc.minimum if isinstance(exc, _ValidationFailure) else None
    status_code = problem_type = retry_after = None
    if isinstance(exc, APIError):
        if type(exc.status_code) is int and 100 <= exc.status_code <= 599:
            status_code = exc.status_code
        if isinstance(exc.type, str) and _PROBLEM_TYPE.fullmatch(exc.type):
            problem_type = exc.type
        retry = exc.retry_after
        if retry is not None and type(retry) in (int, float) and 0 <= retry <= 2**53 and math.isfinite(retry):
            retry_after = retry
    # No raw response/body, original exception, or free-form provider message.
    return CheckoutError(client_invoice_id=terms.client_invoice_id, invoice_id=invoice_id,
                         stage=stage, ambiguous=unknown or bool(getattr(exc, "ambiguous", False)),
                         reason=reason, minimum=minimum, status_code=status_code,
                         problem_type=problem_type, retry_after=retry_after)


def _checked_terms(terms: CheckoutTerms) -> None:
    if not isinstance(terms, CheckoutTerms):
        raise TypeError("prepare terms with prepare_checkout first")
    # Dataclasses can be deserialized or fabricated; revalidate core request.
    prepare_checkout(client_invoice_id=terms.client_invoice_id, asset=terms.asset,
                     network=terms.network, amount=terms.amount, expires_in_ms=terms.expires_in_ms,
                     expected_net=terms.expected_net)


def create_checkout(client: XRocketPay, terms: CheckoutTerms, *,
                    on_invoice_created: Callable[[InvoiceCreated], None] | None = None,
                    now: _Clock = _utc, description: str | None = None,
                    callback: InvoiceCallbackRequestDto | None = None,
                    url: InvoiceUrlRequestDto | None = None,
                    customer: InvoiceCustomerRequestDto | None = None,
                    data: Mapping[str, Any] | None = None,
                    platform_id: str | None = None) -> Checkout:
    """Two explicit writes; no replay/repricing / Две явные операции без повторов.

    Optional metadata uses the exact invoice DTO fields and is snapshotted
    before any request. It is not retained in the returned checkout.
    """
    _checked_terms(terms)
    invoice_body = terms.invoice_body(description=description, callback=callback, url=url,
                                     customer=customer, data=data, platform_id=platform_id)
    if on_invoice_created is not None:
        if not callable(on_invoice_created):
            raise TypeError("on_invoice_created must be callable")
        if (inspect.iscoroutinefunction(on_invoice_created)
                or inspect.isasyncgenfunction(on_invoice_created)
                or inspect.iscoroutinefunction(getattr(on_invoice_created, "__call__", None))
                or inspect.isasyncgenfunction(getattr(on_invoice_created, "__call__", None))):
            raise TypeError("synchronous checkout requires a synchronous checkpoint")
    invoice_id = None
    stage = "network_validate"
    try:
        if terms.network not in get_checkout_networks(client, asset=terms.asset):
            raise _ValidationFailure("network_not_advertised_for_asset")
        stage = "invoice_create"
        request_started_at = now()
        row = client.create_invoice(invoice_body)
        stage = "invoice_validate"
        invoice_id = _identifier(_map(row).get("id"), "invoice id")
        expiry = _validated_invoice(terms, invoice_id, row, now(), request_started_at=request_started_at)
        if on_invoice_created is not None:
            stage = "checkpoint"
            checkpoint_result = on_invoice_created(InvoiceCreated(invoice_id, terms.client_invoice_id, client.environment))
            if inspect.isawaitable(checkpoint_result) or inspect.isasyncgen(checkpoint_result):
                # Never await/schedule a hidden async callback. Close only an
                # unstarted coroutine to avoid a lost-coroutine warning.
                if (inspect.iscoroutine(checkpoint_result)
                        and inspect.getcoroutinestate(checkpoint_result) == inspect.CORO_CREATED):
                    checkpoint_result.close()
                raise _ValidationFailure("checkpoint_must_be_sync")
        stage = "invoice_validate"
        if expiry <= now():
            raise _ValidationFailure("invoice_expired")
        stage = "address_create"
        request: InvoiceCreatePaymentAddressRequestDto = {"payNetwork": terms.network}
        address = client.create_invoice_payment_address(request, invoice_id=invoice_id)
        stage = "address_validate"
        return _validated_address(terms, invoice_id, client.environment, expiry, address, now())
    except Exception as exc:
        error = _error(terms, stage, invoice_id, exc,
                       unknown=stage in ("invoice_validate", "address_validate")
                       and not (isinstance(exc, _ValidationFailure) and exc.reason == "invoice_expired"))
    # Exit the exception context: suppressing a cause alone would still retain
    # the original API exception under __context__. / Не сохраняем исходную ошибку.
    raise error from None


async def async_create_checkout(client: AsyncXRocketPay, terms: CheckoutTerms, *,
                                on_invoice_created: Callable[[InvoiceCreated], Awaitable[None]] | None = None,
                                now: _Clock = _utc, description: str | None = None,
                                callback: InvoiceCallbackRequestDto | None = None,
                                url: InvoiceUrlRequestDto | None = None,
                                customer: InvoiceCustomerRequestDto | None = None,
                                data: Mapping[str, Any] | None = None,
                                platform_id: str | None = None) -> Checkout:
    """Async equivalent; snapshot metadata before the first await / Снимок до await."""
    _checked_terms(terms)
    invoice_body = terms.invoice_body(description=description, callback=callback, url=url,
                                     customer=customer, data=data, platform_id=platform_id)
    if on_invoice_created is not None and not callable(on_invoice_created):
        raise TypeError("on_invoice_created must be callable")
    invoice_id = None
    stage = "network_validate"
    try:
        if terms.network not in await async_get_checkout_networks(client, asset=terms.asset):
            raise _ValidationFailure("network_not_advertised_for_asset")
        stage = "invoice_create"
        request_started_at = now()
        row = await client.create_invoice(invoice_body)
        stage = "invoice_validate"
        invoice_id = _identifier(_map(row).get("id"), "invoice id")
        expiry = _validated_invoice(terms, invoice_id, row, now(), request_started_at=request_started_at)
        if on_invoice_created is not None:
            stage = "checkpoint"
            await on_invoice_created(InvoiceCreated(invoice_id, terms.client_invoice_id, client.environment))
        stage = "invoice_validate"
        if expiry <= now():
            raise _ValidationFailure("invoice_expired")
        stage = "address_create"
        request: InvoiceCreatePaymentAddressRequestDto = {"payNetwork": terms.network}
        address = await client.create_invoice_payment_address(request, invoice_id=invoice_id)
        stage = "address_validate"
        return _validated_address(terms, invoice_id, client.environment, expiry, address, now())
    except asyncio.CancelledError as exc:
        # Keep structured cancellation semantics. Durable pre-request order ID
        # and checkpoint remain necessary for recovery from a process crash.
        exc.add_note(f"checkout cancelled at {stage}; reconcile the original order using your trusted durable checkpoint")
        raise
    except Exception as exc:
        error = _error(terms, stage, invoice_id, exc,
                       unknown=stage in ("invoice_validate", "address_validate")
                       and not (isinstance(exc, _ValidationFailure) and exc.reason == "invoice_expired"))
    raise error from None


@dataclass(frozen=True, slots=True)
class CheckoutVerification:
    """Conservative verification; only verified=True is eligible for fulfillment."""
    verified: bool
    invoice_status: str
    reason: str
    gross_paid: Decimal | None = None
    net_received: Decimal | None = None
    remaining_amount: Decimal | None = None
    asset: str | None = None
    checkout_invoice_id: str | None = None

    @property
    def confirmed_gross(self) -> Decimal | None:
        return self.gross_paid


def underpayment_message(checkout: Checkout, evidence: CheckoutVerification, *,
                         language: Literal["ru", "en"] = "ru",
                         additional_payment_confirmed: bool = False,
                         now: datetime | None = None) -> str | None:
    """No outbound send. Only confirmed shortfall; no instruction on pending evidence.

    The caller may set additional_payment_confirmed only after a fresh server
    check that the same address remains active and accepts an additional payment.
    """
    if language not in ("ru", "en"):
        raise ValueError("language must be ru or en")
    if type(additional_payment_confirmed) is not bool:
        raise TypeError("additional_payment_confirmed must be a bool")
    if (evidence.reason != "underpaid" or evidence.confirmed_gross is None
            or evidence.remaining_amount is None or evidence.asset != checkout.terms.asset
            or evidence.checkout_invoice_id != checkout.invoice_id):
        return None
    if (evidence.confirmed_gross <= 0 or evidence.remaining_amount <= 0
            or Fraction(evidence.confirmed_gross) + Fraction(evidence.remaining_amount) != Fraction(checkout.amount)):
        return None
    can_top_up = (additional_payment_confirmed and evidence.invoice_status in ("active", "partially_paid")
                  and (now if now is not None else _utc()) < checkout.expires_at)
    paid = format(evidence.confirmed_gross, "f")
    missing = format(evidence.remaining_amount, "f")
    asset = checkout.terms.asset
    if language == "ru":
        head = f"Подтверждена оплата {paid} {asset}. Не хватает {missing} {asset}."
        return head + (" Можно доплатить на ранее подтверждённый адрес до истечения срока."
                       if can_top_up else " Не отправляйте дополнительные средства до подтверждения дальнейших действий.")
    head = f"Confirmed payment: {paid} {asset}. Remaining: {missing} {asset}."
    return head + (" You may send the remaining amount to the previously confirmed address before expiry."
                   if can_top_up else " Do not send additional funds until the next steps are confirmed.")


class _PageFailure(ValueError):
    """Malformed/incomplete read-only evidence / Неполные данные сверки."""


def _parse_payment_page(page: object) -> tuple[list[object], int | None, str | None]:
    try:
        row = _map(page)
        pagination = _map(row.get("pagination"))
        items, cursor = row.get("items"), pagination["next"]
        # The invoice-payment pagination DTO has only next, unlike most lists.
        # Если сервер дополнительно вернул total, проверяем его, но не требуем.
        total = pagination.get("total")
        if not isinstance(items, list) or (total is None and "total" in pagination):
            raise ValueError()
        if total is not None and (type(total) is not int or total < 0):
            raise ValueError()
        if (total is not None and total > _MAX_PAYMENT_ITEMS) or len(items) > _MAX_PAYMENT_ITEMS:
            raise _PageFailure("payment_list_limit")
        if cursor is not None and (not isinstance(cursor, str) or not cursor.strip()
                                   or len(cursor) > 4096 or not cursor.isprintable()):
            raise ValueError()
        if total is not None and len(items) > total:
            raise ValueError()
        return items, total, cursor
    except _PageFailure:
        raise
    except (ValueError, KeyError, TypeError):
        raise _PageFailure("invalid_payment_page") from None


def _checked_evidence_budget(max_evidence_bytes: int) -> int:
    if type(max_evidence_bytes) is not int or not 1 <= max_evidence_bytes <= _MAX_PAYMENT_EVIDENCE_BYTES:
        raise ValueError("max_evidence_bytes must be an integer within the checkout safety ceiling")
    return max_evidence_bytes


def _charge_payment_evidence(rows: list[object], remaining: int) -> int:
    """Conservative aggregate object-size estimate without converting private data.

    Raw REST pages can contain large opaque metadata. Count container slots,
    scalar storage, strings and every nested value, without serializing them.
    Repeated references are charged each time; excessive depth also fails closed.
    """
    def charge(value: object, depth: int) -> None:
        nonlocal remaining
        if depth > 64:
            raise _PageFailure("payment_evidence_limit")
        if isinstance(value, Mapping):
            remaining -= 128 + 96 * len(value)
            if remaining < 0:
                raise _PageFailure("payment_evidence_limit")
            for key, entry in value.items():
                if not isinstance(key, str):
                    raise _PageFailure("invalid_payment_page")
                charge(key, depth + 1)
                charge(entry, depth + 1)
        elif isinstance(value, (list, tuple)):
            remaining -= 64 + 8 * len(value)
            if remaining < 0:
                raise _PageFailure("payment_evidence_limit")
            for entry in value:
                charge(entry, depth + 1)
        elif isinstance(value, str):
            remaining -= 64 + 4 * len(value)
        elif type(value) is int:
            remaining -= 64 + (value.bit_length() + 3) // 4
        elif value is None or type(value) in (bool, float):
            remaining -= 64
        else:
            raise _PageFailure("invalid_payment_page")
        if remaining < 0:
            raise _PageFailure("payment_evidence_limit")

    charge(rows, 0)
    return remaining


class _PaymentPageWalk:
    """Bounded cursor collection; never changes the invoice or creates a payment."""
    def __init__(self, max_evidence_bytes: int) -> None:
        self.items: list[object] = []
        self.remaining_evidence_bytes = max_evidence_bytes
        self.total: int | None = None
        self.seen: set[str] = set()

    def add(self, page: object) -> str | None:
        items, total, cursor = _parse_payment_page(page)
        if total is not None:
            if self.total is not None and self.total != total:
                raise _PageFailure("payment_list_changed")
            self.total = total
        if len(self.items) + len(items) > _MAX_PAYMENT_ITEMS:
            raise _PageFailure("payment_list_limit")
        self.remaining_evidence_bytes = _charge_payment_evidence(items, self.remaining_evidence_bytes)
        self.items.extend(items)
        if self.total is not None and len(self.items) > self.total:
            raise _PageFailure("payment_list_changed")
        if cursor is None:
            if self.total is not None and len(self.items) != self.total:
                raise _PageFailure("incomplete_payment_page")
        else:
            if cursor in self.seen:
                raise _PageFailure("repeated_payment_cursor")
            if not items:
                raise _PageFailure("incomplete_payment_page")
            self.seen.add(cursor)
        return cursor

    def complete(self) -> dict[str, object]:
        pagination: dict[str, object] = {"next": None}
        if self.total is not None:
            pagination["total"] = self.total
        return {"items": self.items, "pagination": pagination}


def _collect_payment_pages(client: XRocketPay, invoice_id: str, max_evidence_bytes: int) -> dict[str, object]:
    cursor = None
    walk = _PaymentPageWalk(max_evidence_bytes)
    for _ in range(_MAX_PAYMENT_PAGES):
        cursor = walk.add(client.list_invoice_payments(invoice_id=invoice_id, cursor=cursor,
                                                        limit=_PAYMENT_PAGE_SIZE))
        if cursor is None:
            return walk.complete()
    raise _PageFailure("payment_page_limit")


async def _async_collect_payment_pages(client: AsyncXRocketPay, invoice_id: str,
                                       max_evidence_bytes: int) -> dict[str, object]:
    cursor = None
    walk = _PaymentPageWalk(max_evidence_bytes)
    for _ in range(_MAX_PAYMENT_PAGES):
        cursor = walk.add(await client.list_invoice_payments(invoice_id=invoice_id, cursor=cursor,
                                                              limit=_PAYMENT_PAGE_SIZE))
        if cursor is None:
            return walk.complete()
    raise _PageFailure("payment_page_limit")


def verify_checkout_payment(checkout: Checkout, invoice: object, payment_page: object,
                            *, queried_invoice_id: str,
                            max_evidence_bytes: int = _MAX_PAYMENT_EVIDENCE_BYTES) -> CheckoutVerification:
    """Verify authenticated, complete invoice-scoped REST results, on-chain only.

    Caller must supply the complete authoritative payment list for exactly this
    invoice, from the same app/environment. Unknown/partial data fails closed.
    """
    _checked_evidence_budget(max_evidence_bytes)
    return _verify_payment(checkout.terms, checkout.invoice_id, invoice, payment_page,
                           queried_invoice_id=queried_invoice_id, internal=False,
                           max_evidence_bytes=max_evidence_bytes)


def verify_internal_payment(terms: CheckoutTerms, invoice_id: str, invoice: object,
                            payment_page: object, *, queried_invoice_id: str,
                            max_evidence_bytes: int = _MAX_PAYMENT_EVIDENCE_BYTES) -> CheckoutVerification:
    """Explicit opt-in verification of payment from xRocket balance, not a transfer.

    Use trusted persisted terms/ID from the same application and environment,
    and authoritative complete REST payment rows, not any customer JSON.
    Отдельная проверка оплаты с баланса по тому же счёту; без блокчейн-адреса.
    """
    _checked_terms(terms)
    _identifier(invoice_id, "invoice id")
    _checked_evidence_budget(max_evidence_bytes)
    return _verify_payment(terms, invoice_id, invoice, payment_page,
                           queried_invoice_id=queried_invoice_id, internal=True,
                           max_evidence_bytes=max_evidence_bytes)


def _verify_payment(t: CheckoutTerms, invoice_id: str, invoice: object, payment_page: object,
                    *, queried_invoice_id: str, internal: bool,
                    max_evidence_bytes: int) -> CheckoutVerification:
    status = "unknown"
    if queried_invoice_id != invoice_id:
        return CheckoutVerification(False, status, "payment_query_mismatch")
    try:
        row = _same_invoice(t, invoice_id, invoice)
        s = row.get("status")
        if s in ("active", "paid", "partially_paid", "expired", "cancelled"):
            status = str(s)
        if status not in ("paid", "active", "partially_paid", "expired"):
            return CheckoutVerification(False, status, "invoice_not_paid")
        items, total, next_cursor = _parse_payment_page(payment_page)
        if next_cursor is not None or (total is not None and len(items) != total):
            return CheckoutVerification(False, status, "incomplete_payment_page")
        if not items:
            return CheckoutVerification(False, status, "invoice_not_paid")
        _charge_payment_evidence(items, max_evidence_bytes)
        pay_ids: set[str] = set()
        tx_ids: set[str] = set()
        hashes: set[str] = set()
        gross = Fraction(0)
        net = Fraction(0)
        for raw in items:
            payment = _map(raw)
            # No-quote payments may omit payment.id. Transaction IDs and hashes
            # below still provide global deduplication / Уникальность транзакций.
            if "id" in payment:
                pay_id = _identifier(payment.get("id"), "payment id")
                if pay_id in pay_ids:
                    raise ValueError("duplicate payment")
                pay_ids.add(pay_id)
            _timestamp(payment.get("finalizedAt"))
            state = payment.get("status")
            if payment.get("payCurrency") != t.asset or payment.get("receiveCurrency") != t.asset:
                raise ValueError("payment currencies mismatch")
            pg = Fraction(_money(payment.get("payAmount"), allow_zero=True))
            pn = Fraction(_money(payment.get("receiveAmount"), allow_zero=True))
            txs = payment.get("transactions")
            if state in ("expired", "failed", "cancelled") and pg == pn == 0 and txs == []:
                # A terminal attempt with explicit zero amounts and no transfers
                # is not evidence of payment. Everything else stays ambiguous.
                # Нулевая завершённая неудачная попытка не мешает другому платежу.
                continue
            if state != "paid" or not pg or pn > pg:
                raise ValueError("payment not paid or amount inconsistent")
            if not isinstance(txs, list) or not txs or len(txs) > _MAX_PAYMENT_ITEMS:
                raise ValueError("missing or oversized transactions")
            subtotal = Fraction(0)
            for raw_tx in txs:
                tx = _map(raw_tx)
                tx_id = _identifier(tx.get("id"), "transaction id")
                if tx_id in tx_ids or len(tx_ids) >= _MAX_PAYMENT_ITEMS:
                    raise ValueError("duplicate or oversized transactions")
                tx_ids.add(tx_id)
                expected_type = "internal" if internal else "blockchain"
                if (tx.get("type") != expected_type or tx.get("status") != "confirmed"
                        or tx.get("payCurrency") != t.asset):
                    raise ValueError("unconfirmed or wrong payment transaction")
                tx_amount = Fraction(_money(tx.get("payAmount")))
                if internal:
                    # Internal transfers use the same confirmed status, but have
                    # no blockchain tx details. Require a finalized transaction.
                    _timestamp(tx.get("finalizedAt"))
                    if tx.get("tx") is not None:
                        raise ValueError("unexpected blockchain detail for internal payment")
                else:
                    # Optional field may be absent on confirmed provider rows;
                    # explicit null/invalid finalization contradicts confirmation.
                    if "finalizedAt" in tx:
                        _timestamp(tx["finalizedAt"])
                    detail = _map(tx.get("tx"))
                    if (detail.get("status") != "confirmed" or detail.get("network") != t.network
                            or detail.get("currency") != t.asset or Fraction(_money(detail.get("amount"))) != tx_amount):
                        raise ValueError("blockchain transaction mismatch")
                    tx_hash = detail.get("txHash")
                    if not isinstance(tx_hash, str) or not _HASH.fullmatch(tx_hash):
                        raise ValueError("missing blockchain hash")
                    if t.network in ("ETH", "BSC"):
                        # EVM hex encodes the same bytes in either case. Other
                        # networks may use case-sensitive base58/base64 encodings.
                        digest = tx_hash[2:] if tx_hash[:2].lower() == "0x" else tx_hash
                        if _EVM_HEX.fullmatch(digest):
                            tx_hash = "0x" + digest.lower()
                    if tx_hash in hashes:
                        raise ValueError("duplicate blockchain hash")
                    hashes.add(tx_hash)
                subtotal += tx_amount
            if subtotal != pg:
                raise ValueError("transaction total mismatch")
            gross += pg
            net += pn
        paid_amount, received = _exact(gross), _exact(net)
        if not paid_amount:
            return CheckoutVerification(False, status, "invoice_not_paid")
        if paid_amount < t.amount:
            remaining = _exact(Fraction(t.amount) - gross)
            return CheckoutVerification(False, status, "internal_underpaid" if internal else "underpaid",
                                        paid_amount, received, remaining, t.asset, invoice_id)
        if paid_amount > t.amount:
            return CheckoutVerification(False, status, "overpaid", paid_amount, received, None, t.asset, invoice_id)
        if status != "paid":
            return CheckoutVerification(False, status, "invoice_not_paid", paid_amount, received, None, t.asset)
        if t.expected_net is not None and received < t.expected_net:
            return CheckoutVerification(False, status, "net_amount_below_minimum", paid_amount, received, None, t.asset)
        return CheckoutVerification(True, status, "verified", paid_amount, received, Decimal(0), t.asset, invoice_id)
    except _PageFailure as exc:
        return CheckoutVerification(False, status, str(exc))
    except (ValueError, TypeError, ArithmeticError, OverflowError):
        return CheckoutVerification(False, status, "invalid_or_ambiguous_payment")


def _safe_invoice_status(row: object) -> str:
    s = row.get("status") if isinstance(row, Mapping) else None
    return str(s) if s in ("paid", "active", "partially_paid", "expired", "cancelled") else "unknown"


def _read_payment_evidence(client: XRocketPay, terms: CheckoutTerms, invoice_id: str,
                           *, internal: bool, max_evidence_bytes: int) -> CheckoutVerification:
    row = client.get_invoice(invoice_id=invoice_id)
    status = _safe_invoice_status(row)
    if status not in ("paid", "active", "partially_paid", "expired"):
        return CheckoutVerification(False, status, "invoice_not_paid")
    try:
        _same_invoice(terms, invoice_id, row)
    except (ValueError, TypeError, ArithmeticError):
        return CheckoutVerification(False, status, "invalid_or_ambiguous_payment")
    try:
        page = _collect_payment_pages(client, invoice_id, max_evidence_bytes)
    except _PageFailure as exc:
        return CheckoutVerification(False, status, str(exc))
    return _verify_payment(terms, invoice_id, row, page, queried_invoice_id=invoice_id,
                           internal=internal, max_evidence_bytes=max_evidence_bytes)


async def _async_read_payment_evidence(client: AsyncXRocketPay, terms: CheckoutTerms, invoice_id: str,
                                       *, internal: bool, max_evidence_bytes: int) -> CheckoutVerification:
    row = await client.get_invoice(invoice_id=invoice_id)
    status = _safe_invoice_status(row)
    if status not in ("paid", "active", "partially_paid", "expired"):
        return CheckoutVerification(False, status, "invoice_not_paid")
    try:
        _same_invoice(terms, invoice_id, row)
    except (ValueError, TypeError, ArithmeticError):
        return CheckoutVerification(False, status, "invalid_or_ambiguous_payment")
    try:
        page = await _async_collect_payment_pages(client, invoice_id, max_evidence_bytes)
    except _PageFailure as exc:
        return CheckoutVerification(False, status, str(exc))
    return _verify_payment(terms, invoice_id, row, page, queried_invoice_id=invoice_id,
                           internal=internal, max_evidence_bytes=max_evidence_bytes)


def check_checkout(client: XRocketPay, checkout: Checkout, *,
                   max_evidence_bytes: int = _MAX_PAYMENT_EVIDENCE_BYTES) -> CheckoutVerification:
    """Authoritative status via bounded read-only cursor walk / Только чтение."""
    _checked_evidence_budget(max_evidence_bytes)
    if client.environment != checkout.environment:
        return CheckoutVerification(False, "unknown", "environment_mismatch")
    return _read_payment_evidence(client, checkout.terms, checkout.invoice_id, internal=False,
                                  max_evidence_bytes=max_evidence_bytes)


async def async_check_checkout(client: AsyncXRocketPay, checkout: Checkout, *,
                               max_evidence_bytes: int = _MAX_PAYMENT_EVIDENCE_BYTES) -> CheckoutVerification:
    """Async equivalent / Асинхронная сверка."""
    _checked_evidence_budget(max_evidence_bytes)
    if client.environment != checkout.environment:
        return CheckoutVerification(False, "unknown", "environment_mismatch")
    return await _async_read_payment_evidence(client, checkout.terms, checkout.invoice_id, internal=False,
                                              max_evidence_bytes=max_evidence_bytes)


def check_internal_payment(client: XRocketPay, terms: CheckoutTerms, invoice_id: str,
                           *, environment: str,
                           max_evidence_bytes: int = _MAX_PAYMENT_EVIDENCE_BYTES) -> CheckoutVerification:
    """Verify the same invoice paid from xRocket balance; only API reads."""
    _checked_evidence_budget(max_evidence_bytes)
    _checked_terms(terms)
    _identifier(invoice_id, "invoice id")
    if client.environment != environment:
        return CheckoutVerification(False, "unknown", "environment_mismatch")
    return _read_payment_evidence(client, terms, invoice_id, internal=True,
                                  max_evidence_bytes=max_evidence_bytes)


async def async_check_internal_payment(client: AsyncXRocketPay, terms: CheckoutTerms, invoice_id: str,
                                       *, environment: str,
                                       max_evidence_bytes: int = _MAX_PAYMENT_EVIDENCE_BYTES) -> CheckoutVerification:
    """Async equivalent / Асинхронная сверка оплаты с баланса."""
    _checked_evidence_budget(max_evidence_bytes)
    _checked_terms(terms)
    _identifier(invoice_id, "invoice id")
    if client.environment != environment:
        return CheckoutVerification(False, "unknown", "environment_mismatch")
    return await _async_read_payment_evidence(client, terms, invoice_id, internal=True,
                                              max_evidence_bytes=max_evidence_bytes)