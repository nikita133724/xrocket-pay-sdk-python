"""Optional fiat pricing / Необязательный пересчёт фиата в криптовалюту.

No money-moving operations. Currency rates come from the client's public
get_rates() method. Fee-aware quotes explicitly read this app's fee via
get_app_info(). / Не двигает деньги; курсы из публичного API, комиссия
конкретного приложения — из get_app_info() только по явному запросу.
"""
from __future__ import annotations

import asyncio
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Mapping
from concurrent.futures import Future
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import math
import re
from threading import Lock
from time import monotonic
from typing import Literal

from .errors import XRocketError
from .types import InvoiceCreateRequestDto

from . import AsyncXRocketPay, XRocketPay

__all__ = ["AsyncFiatPricer", "FiatPricer", "FiatQuote", "RateUnavailable", "calculate_fiat_quote",
           "FeeQuote", "FeeMode", "FeeUnavailable", "calculate_fee_quote"]
FeeMode = Literal["merchant_absorbs", "preserve_net"]
_Number = Decimal | str | int
_Pair = tuple[str, str]
_FIAT = re.compile(r"[A-Za-z]{3}", re.ASCII)
_ASSET = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", re.ASCII)
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", re.ASCII)


class RateUnavailable(XRocketError):
    """No unambiguous positive rate for this pair / Нет надёжного курса пары."""


class FeeUnavailable(XRocketError):
    """Missing/invalid feePercents for this app / Нет достоверной комиссии приложения."""


def _asset_code(asset: object) -> str:
    if not isinstance(asset, str) or not _ASSET.fullmatch(asset):
        raise ValueError("asset must be a crypto currency code")
    return asset


def _pair(fiat: str, asset: str) -> _Pair:
    if not isinstance(fiat, str) or not _FIAT.fullmatch(fiat):
        raise ValueError("fiat must be a three-letter currency code")
    if fiat.upper() == _asset_code(asset).upper():
        raise ValueError("asset must be a distinct crypto currency code")
    return fiat.upper(), asset


def _number(value: _Number, name: str, *, allow_zero: bool = False) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (str, Decimal, int)):
        raise TypeError(f"{name} must be a decimal string, Decimal or int, not a float/bool")
    if isinstance(value, str) and (len(value) > 256 or not _NUMBER.fullmatch(value)):
        raise ValueError(f"{name} is not a supported decimal")
    if isinstance(value, int) and value.bit_length() > 900:
        raise ValueError(f"{name} is too large")
    try:
        result = Decimal(value)
    except InvalidOperation:
        raise ValueError(f"{name} is not a supported decimal") from None
    if not result.is_finite() or result < 0 or (not allow_zero and not result):
        raise ValueError(f"{name} must be finite and {'non-negative' if allow_zero else 'positive'}")
    # Limit work before expanding exponents / Ограничиваем расчёт до разворота экспоненты.
    _, digits, exp = result.as_tuple()
    if not isinstance(exp, int) or len(digits) + abs(exp) > 256:
        raise ValueError(f"{name} has too many digits or too large an exponent")
    return result


def _places(value: int | None) -> int | None:
    if value is not None and (type(value) is not int or not 0 <= value <= 64):
        raise ValueError("places must be None or an integer between 0 and 64")
    return value


def _scaled(coefficient: int, places: int) -> Decimal:
    # Construct exactly, even with a low ambient Decimal precision.
    # Конструктор не зависит от текущей точности decimal.Context.
    return Decimal((0, Decimal(coefficient).as_tuple().digits, -places))


def _exact(value: Fraction, *, rounding_direction: str = "down") -> Decimal:
    den = value.denominator
    twos = (den & -den).bit_length() - 1
    den >>= twos
    fives = 0
    while den % 5 == 0:
        den //= 5
        fives += 1
    if den != 1:
        raise ValueError(f"non-terminating result: specify places to round {rounding_direction} explicitly")
    places = max(twos, fives)
    return _scaled(value.numerator * 2 ** (places - twos) * 5 ** (places - fives), places)


@dataclass(frozen=True, slots=True)
class FiatQuote:
    """Immutable quote; both rates are fiat per asset / Оба курса: фиат за одну монету."""
    fiat: str
    asset: str
    fiat_amount: Decimal
    market_rate: Decimal
    margin_percent: Decimal
    effective_rate: Decimal
    crypto_amount: Decimal
    places: int | None
    rounded_down: bool
    rate_received_at: datetime | None = None  # Local UTC receipt / время получения, не биржевого тика.

    def invoice_body(self, *, client_invoice_id: str | None = None) -> InvoiceCreateRequestDto:
        """Build a fixed crypto-only request, without sending it / Создать только тело запроса."""
        return _invoice_body(self.asset, self.crypto_amount, client_invoice_id)


def _invoice_body(asset: str, amount: Decimal, client_invoice_id: str | None) -> InvoiceCreateRequestDto:
    body: InvoiceCreateRequestDto = {
        "priceCurrency": asset, "priceAmount": format(amount, "f"),
        "payoutCurrency": asset, "payCurrencies": [asset],
    }
    if client_invoice_id is not None:
        if not isinstance(client_invoice_id, str) or not client_invoice_id.strip():
            raise ValueError("client_invoice_id must be a non-empty string")
        body["clientInvoiceId"] = client_invoice_id
    return body


def calculate_fiat_quote(fiat_amount: _Number, *, fiat: str, asset: str, fiat_per_asset: _Number,
                         margin_percent: _Number = "0.5", places: int | None = None) -> FiatQuote:
    """Pure: divide fiat by rate × (1 + percent/100). No implicit rounding.
    Чистый расчёт: положительная надбавка к курсу уменьшает платёж клиента.
    """
    fiat, asset = _pair(fiat, asset)
    amount = _number(fiat_amount, "fiat_amount")
    rate = _number(fiat_per_asset, "fiat_per_asset")
    margin = _number(margin_percent, "margin_percent", allow_zero=True)
    places = _places(places)
    adjusted = Fraction(rate) * (1 + Fraction(margin) / 100)
    units = Fraction(amount) / adjusted
    rounded = False
    if places is None:
        payment = _exact(units)
    else:
        coefficient, remainder = divmod(units.numerator * 10**places, units.denominator)
        payment, rounded = _scaled(coefficient, places), bool(remainder)
        if not payment:
            raise ValueError("rounding to the requested places would produce a zero payment")
    return FiatQuote(fiat, asset, amount, rate, margin, _exact(adjusted), payment, places, rounded)



def _fee_percent(value: _Number) -> Decimal:
    fee = _number(value, "fee_percent", allow_zero=True)
    if fee >= 100:
        raise ValueError("fee_percent must be less than 100")
    return fee


def _fee_mode(mode: FeeMode) -> FeeMode:
    if mode not in ("merchant_absorbs", "preserve_net"):
        raise ValueError("mode must explicitly be merchant_absorbs or preserve_net")
    return mode


@dataclass(frozen=True, slots=True)
class FeeQuote:
    """Estimated invoice outcome, not a payment confirmation / Расчёт, не подтверждение оплаты."""
    asset: str
    base_amount: Decimal  # Nominal price before fee / Цена без учёта комиссии.
    fee_percent: Decimal
    mode: FeeMode
    gross_amount: Decimal  # Payer sends this amount / Сумма к оплате.
    estimated_fee: Decimal
    estimated_net: Decimal  # Actual receiveAmount is authoritative.
    places: int | None
    rounded_up: bool
    fiat_quote: FiatQuote | None = None
    fee_received_at: datetime | None = None  # Local UTC fee lookup time.

    def invoice_body(self, *, client_invoice_id: str | None = None) -> InvoiceCreateRequestDto:
        """Build a fixed crypto-only request; no submission / Только тело запроса."""
        return _invoice_body(self.asset, self.gross_amount, client_invoice_id)


def calculate_fee_quote(amount: FiatQuote | _Number, *, fee_percent: _Number,
                        mode: FeeMode, places: int | None = None,
                        asset: str | None = None) -> FeeQuote:
    """Calculate invoice fee explicitly / Явный учёт комиссии при выставлении счёта.

    merchant_absorbs: payer amount stays unchanged.
    preserve_net: nominal amount becomes target receipt; payer bears fee.
    Actual rounding, additional fees and receipt depend on the payment processor.
    """
    fiat_quote = None
    if isinstance(amount, FiatQuote):
        fiat_quote = amount
        if asset is not None and asset != fiat_quote.asset:
            raise ValueError("asset must match fiat quote")
        asset, amount = fiat_quote.asset, fiat_quote.crypto_amount
    asset = _asset_code(asset)
    base = _number(amount, "amount")
    fee = _fee_percent(fee_percent)
    mode = _fee_mode(mode)
    places = _places(places)
    fraction_kept = 1 - Fraction(fee) / 100
    rounded_up = False
    if mode == "merchant_absorbs":
        gross = base
        if places is not None:
            coefficient, remainder = divmod(Fraction(gross).numerator * 10**places,
                                            Fraction(gross).denominator)
            if remainder:
                raise ValueError("merchant_absorbs cannot change payer amount; choose more places")
            gross = _scaled(coefficient, places)
    else:
        gross_exact = Fraction(base) / fraction_kept
        if places is None:
            gross = _exact(gross_exact, rounding_direction="up")
        else:
            coefficient, remainder = divmod(gross_exact.numerator * 10**places,
                                            gross_exact.denominator)
            rounded_up = bool(remainder)
            gross = _scaled(coefficient + int(rounded_up), places)
    estimated_net = Fraction(gross) * fraction_kept
    return FeeQuote(asset, base, fee, mode, gross, _exact(Fraction(gross) - estimated_net),
                    _exact(estimated_net), places, rounded_up, fiat_quote)


@dataclass(frozen=True, slots=True)
class _Sample:
    rate: Decimal
    received: datetime


def _from_rows(pair: _Pair, rows: object) -> _Sample:
    # The response does not echo the fiat base. Never swap base and asset.
    # Ответ не повторяет фиатную базу; принимаем строго одну запись нужной монеты.
    if not isinstance(rows, list):
        raise RateUnavailable("rates must be an array")
    hits = [r for r in rows if isinstance(r, Mapping) and r.get("currency") == pair[1]]
    if len(hits) != 1 or not isinstance(hits[0].get("rate"), str):
        raise RateUnavailable("missing, duplicate or invalid rate for requested asset")
    try:
        rate = _number(hits[0]["rate"], "rate")
    except (ValueError, TypeError):
        raise RateUnavailable("requested asset has no valid positive rate") from None
    return _Sample(rate, datetime.now(timezone.utc))


def _from_app_info(data: object) -> _Sample:
    # Only the documented JSON number, never a fixed percentage. The REST
    # decoder may return float for a JSON number; convert through its text.
    # Число API переводим через str, не переносим двоичную ошибку float в Decimal.
    raw = data.get("feePercents") if isinstance(data, Mapping) else None
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise FeeUnavailable("app info has no valid numeric feePercents")
    try:
        fee = _fee_percent(str(raw))
    except (ValueError, TypeError):
        raise FeeUnavailable("app fee is absent or not in [0, 100)") from None
    return _Sample(fee, datetime.now(timezone.utc))


_FEE_KEY: _Pair = ("", "")


class _RateCache:
    """A bounded LRU per client; the lock never spans HTTP or await.
    Ограниченный кэш одного клиента; блокировка не удерживается при запросе.
    """
    def __init__(self, ttl_seconds: float, max_pairs: int, clock: Callable[[], float]) -> None:
        try:
            valid = (isinstance(ttl_seconds, (int, float)) and not isinstance(ttl_seconds, bool)
                     and ttl_seconds >= 0 and math.isfinite(ttl_seconds))
        except OverflowError:
            valid = False
        if not valid:
            raise ValueError("ttl_seconds must be finite and non-negative")
        if type(max_pairs) is not int or not 1 <= max_pairs <= 65536:
            raise ValueError("max_pairs must be an integer from 1 to 65536")
        if not callable(clock):
            raise ValueError("clock must be a monotonic seconds callable")
        self.ttl, self.limit, self.clock = ttl_seconds, max_pairs, clock
        self.entries: OrderedDict[_Pair, tuple[float, _Sample]] = OrderedDict()
        self.pending: dict[_Pair, Future[_Sample]] = {}
        self.lock = Lock()

    def begin(self, key: _Pair, force: bool) -> tuple[_Sample | Future[_Sample], bool]:
        if not isinstance(force, bool):
            raise TypeError("force_refresh must be a bool")
        with self.lock:
            if key in self.pending:
                return self.pending[key], False
            item = self.entries.get(key)
            if item and not force and self.clock() < item[0]:
                self.entries.move_to_end(key)
                return item[1], False
            self.entries.pop(key, None)  # No stale fallback after a failed refresh.
            job: Future[_Sample] = Future()
            self.pending[key] = job
            return job, True

    def success(self, key: _Pair, job: Future[_Sample], sample: _Sample) -> None:
        with self.lock:
            if self.ttl:
                self.entries[key] = (self.clock() + self.ttl, sample)
                if len(self.entries) > self.limit:
                    self.entries.popitem(last=False)
            del self.pending[key]
        job.set_result(sample)

    def fail(self, key: _Pair, job: Future[_Sample], error: BaseException) -> None:
        with self.lock:
            del self.pending[key]
        job.set_exception(error)


class _Pricer:
    def __init__(self, ttl_seconds: float, margin_percent: _Number, max_pairs: int,
                 clock: Callable[[], float], fee_ttl_seconds: float) -> None:
        self._rates = _RateCache(ttl_seconds, max_pairs, clock)
        self._fees = _RateCache(fee_ttl_seconds, 1, clock)
        self._margin = _number(margin_percent, "margin_percent", allow_zero=True)

    def _options(self, amount: _Number, fiat: str, asset: str, margin: _Number | None,
                 places: int | None) -> tuple[Decimal, _Pair, Decimal, int | None]:
        return (_number(amount, "fiat_amount"), _pair(fiat, asset),
                self._margin if margin is None else _number(margin, "margin_percent", allow_zero=True),
                _places(places))

    @staticmethod
    def _quote(amount: Decimal, pair: _Pair, margin: Decimal, places: int | None,
               sample: _Sample) -> FiatQuote:
        result = calculate_fiat_quote(amount, fiat=pair[0], asset=pair[1],
                                      fiat_per_asset=sample.rate, margin_percent=margin, places=places)
        return replace(result, rate_received_at=sample.received)


class FiatPricer(_Pricer):
    """Reusable per-client, thread-safe quotes / Один экземпляр на клиента, потокобезопасен."""
    def __init__(self, client: XRocketPay, *, ttl_seconds: float = 60,
                 margin_percent: _Number = "0.5", max_pairs: int = 128,
                 fee_ttl_seconds: float = 300,
                 clock: Callable[[], float] = monotonic) -> None:
        super().__init__(ttl_seconds, margin_percent, max_pairs, clock, fee_ttl_seconds)
        self._client = client

    def _cached_sample(self, cache: _RateCache, key: _Pair, force: bool,
                       loader: Callable[[], _Sample]) -> _Sample:
        result, owner = cache.begin(key, force)
        if isinstance(result, _Sample):
            return result
        if not owner:
            return result.result()
        try:
            sample = loader()
            cache.success(key, result, sample)
        except BaseException as exc:
            cache.fail(key, result, exc)
            raise
        return sample

    def _sample(self, key: _Pair, force: bool) -> _Sample:
        return self._cached_sample(self._rates, key, force,
                                   lambda: _from_rows(key, self._client.get_rates(base=key[0], assets=[key[1]])))

    def _fee_sample(self, force: bool) -> _Sample:
        return self._cached_sample(self._fees, _FEE_KEY, force,
                                   lambda: _from_app_info(self._client.get_app_info()))

    def get_fee_percent(self, *, force_refresh: bool = False) -> Decimal:
        """Read this app's invoice commission (auth required) / Комиссия приложения."""
        return self._fee_sample(force_refresh).rate

    def quote_with_fee(self, fiat_amount: _Number, *, fiat: str, asset: str,
                       fee_mode: FeeMode, places: int | None = None,
                       margin_percent: _Number | None = None, force_refresh: bool = False,
                       force_fee_refresh: bool = False) -> FeeQuote:
        """Explicit fee-bearing quote; authenticated app info, no write / Расчёт с комиссией."""
        _fee_mode(fee_mode)
        amount, pair, margin, places = self._options(fiat_amount, fiat, asset, margin_percent, places)
        fee = self._fee_sample(force_fee_refresh)
        quote = self._quote(amount, pair, margin, places, self._sample(pair, force_refresh))
        return replace(calculate_fee_quote(quote, fee_percent=fee.rate, mode=fee_mode, places=places),
                       fee_received_at=fee.received)

    def refresh(self, *, fiat: str, asset: str) -> Decimal:
        """Warm up or force refresh; no invoice / Принудительно обновить курс."""
        return self._sample(_pair(fiat, asset), True).rate

    def quote(self, fiat_amount: _Number, *, fiat: str, asset: str,
              margin_percent: _Number | None = None, places: int | None = None,
              force_refresh: bool = False) -> FiatQuote:
        """Get a quote only / Рассчитать цену, не создавая счёт."""
        amount, pair, margin, places = self._options(fiat_amount, fiat, asset, margin_percent, places)
        return self._quote(amount, pair, margin, places, self._sample(pair, force_refresh))


class AsyncFiatPricer(_Pricer):
    """Async equivalent for one event loop / Асинхронный вариант для одного цикла событий."""
    def __init__(self, client: AsyncXRocketPay, *, ttl_seconds: float = 60,
                 margin_percent: _Number = "0.5", max_pairs: int = 128,
                 fee_ttl_seconds: float = 300,
                 clock: Callable[[], float] = monotonic) -> None:
        super().__init__(ttl_seconds, margin_percent, max_pairs, clock, fee_ttl_seconds)
        self._client = client
        self._loop: asyncio.AbstractEventLoop | None = None

    async def _cached_sample(self, cache: _RateCache, key: _Pair, force: bool,
                             loader: Callable[[], Awaitable[_Sample]]) -> _Sample:
        loop = asyncio.get_running_loop()
        if self._loop is None:
            self._loop = loop
        elif loop is not self._loop:
            raise RuntimeError("AsyncFiatPricer belongs to a different event loop")
        result, owner = cache.begin(key, force)
        if isinstance(result, _Sample):
            return result
        if not owner:
            # One request per pair. Cancelling a waiter must not cancel the owner.
            # Отмена ожидающей задачи не отменяет общий запрос.
            wait = asyncio.wrap_future(result, loop=loop)
            wait.add_done_callback(lambda f: None if f.cancelled() else f.exception())
            return await asyncio.shield(wait)
        try:
            sample = await loader()
            cache.success(key, result, sample)
        except BaseException as exc:
            cache.fail(key, result, exc)
            raise
        return sample

    async def _sample(self, key: _Pair, force: bool) -> _Sample:
        async def load() -> _Sample:
            return _from_rows(key, await self._client.get_rates(base=key[0], assets=[key[1]]))
        return await self._cached_sample(self._rates, key, force, load)

    async def _fee_sample(self, force: bool) -> _Sample:
        async def load() -> _Sample:
            return _from_app_info(await self._client.get_app_info())
        return await self._cached_sample(self._fees, _FEE_KEY, force, load)

    async def get_fee_percent(self, *, force_refresh: bool = False) -> Decimal:
        """Read this app's invoice commission (auth required) / Комиссия приложения."""
        return (await self._fee_sample(force_refresh)).rate

    async def quote_with_fee(self, fiat_amount: _Number, *, fiat: str, asset: str,
                             fee_mode: FeeMode, places: int | None = None,
                             margin_percent: _Number | None = None, force_refresh: bool = False,
                             force_fee_refresh: bool = False) -> FeeQuote:
        """Explicit fee-bearing quote; no write / Расчёт с комиссией."""
        _fee_mode(fee_mode)
        amount, pair, margin, places = self._options(fiat_amount, fiat, asset, margin_percent, places)
        fee = await self._fee_sample(force_fee_refresh)
        quote = self._quote(amount, pair, margin, places, await self._sample(pair, force_refresh))
        return replace(calculate_fee_quote(quote, fee_percent=fee.rate, mode=fee_mode, places=places),
                       fee_received_at=fee.received)

    async def refresh(self, *, fiat: str, asset: str) -> Decimal:
        """Refresh from the public endpoint / Принудительно обновить курс."""
        return (await self._sample(_pair(fiat, asset), True)).rate

    async def quote(self, fiat_amount: _Number, *, fiat: str, asset: str,
                    margin_percent: _Number | None = None, places: int | None = None,
                    force_refresh: bool = False) -> FiatQuote:
        """Quote only; no background tasks, invoice or transfer / Только расчёт."""
        amount, pair, margin, places = self._options(fiat_amount, fiat, asset, margin_percent, places)
        return self._quote(amount, pair, margin, places, await self._sample(pair, force_refresh))
