"""Read-only blockchain withdrawal planning / Расчёт вывода без отправки.

Uses Current Pay REST API currency catalogue, withdrawal quotas and application
available balances. Quotes are an estimate, never a fee lock or a transfer.
No funds-moving operation is called by any helper in this module.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, localcontext
import re
from typing import Any, Literal, cast

from .types import WithdrawalCreateRequestDto

from . import AsyncXRocketPay, XRocketPay

__all__ = [
    "WithdrawalDebit", "WithdrawalIssue", "WithdrawalPreflightError",
    "WithdrawalQuote", "calculate_withdrawal_quote", "quote_withdrawal",
    "async_quote_withdrawal",
]

Number = Decimal | str | int
WithdrawalIssue = Literal[
    "precision_exceeded", "api_minimum_not_met", "recipient_minimum_not_met",
    "balance_unavailable", "insufficient_balance",
]
_CODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z", re.ASCII)
_MONEY = re.compile(r"\+?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z", re.ASCII)
_WIRE_MONEY = re.compile(r"[0-9]+(?:\.[0-9]+)?\Z", re.ASCII)
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:~-]{0,99}\Z", re.ASCII)
_ADDRESS = re.compile(r"[!-~]{1,100}\Z", re.ASCII)
_MAX_DIGITS = 256


class WithdrawalPreflightError(ValueError):
    """Unsafe or malformed withdrawal preflight / Проверка не позволяет продолжить."""


def _code(value: object, field: str) -> str:
    if type(value) is not str or not _CODE.fullmatch(value):
        raise WithdrawalPreflightError(f"invalid {field} code")
    return value


def _number(value: object, field: str, *, allow_zero: bool = False,
            wire: bool = False) -> Decimal:
    """Parse bounded exact numbers; API values must be decimal strings.

    Не принимаем числа с плавающей точкой и не исправляем данные сервера.
    """
    if wire and (type(value) is not str or len(value) > _MAX_DIGITS or not _WIRE_MONEY.fullmatch(value)):
        raise WithdrawalPreflightError(f"invalid or missing API {field}")
    if isinstance(value, bool) or not isinstance(value, (str, Decimal, int)):
        raise WithdrawalPreflightError(f"{field} must be a decimal string, Decimal or int, not a float/bool")
    if isinstance(value, str) and (len(value) > _MAX_DIGITS or not _MONEY.fullmatch(value)):
        raise WithdrawalPreflightError(f"invalid {field} decimal")
    if isinstance(value, int) and value.bit_length() > 900:
        raise WithdrawalPreflightError(f"{field} is too large")
    try:
        d = Decimal(value)
    except (InvalidOperation, ValueError):
        raise WithdrawalPreflightError(f"invalid {field} decimal") from None
    if not d.is_finite() or d < 0 or (not allow_zero and not d):
        raise WithdrawalPreflightError(f"{field} must be finite and {'nonnegative' if allow_zero else 'positive'}")
    _, digits, exp = d.as_tuple()
    if not isinstance(exp, int) or len(digits) + abs(exp) > _MAX_DIGITS:
        raise WithdrawalPreflightError(f"{field} has too many digits or too large an exponent")
    return d.copy_abs()  # Canonical positive zero / Без отрицательного нуля.


def _sum(a: Decimal, b: Decimal) -> Decimal:
    # Each input is bounded to 256 coefficient+exponent digits. A local context
    # more than twice that size preserves exact arithmetic independently of user context.
    # Не используем точность Decimal пользователя для денежных расчётов.
    with localcontext() as ctx:
        ctx.prec = 1024
        ctx.Emax, ctx.Emin = 999999, -999999
        return a + b


def _precision(value: object) -> int:
    if type(value) is not int or not 0 <= value <= 64:
        raise WithdrawalPreflightError("invalid withdrawal precision")
    # Current withdrawal response contract truncates beyond nine fractional places.
    # Даже если квота сообщает больше, не разрешаем потерю точности при записи.
    return min(value, 9)


def _places(value: Decimal) -> int:
    _, digits, exponent = value.as_tuple()
    if not isinstance(exponent, int):
        raise WithdrawalPreflightError("amount must be finite")
    i = len(digits) - 1
    while i >= 0 and digits[i] == 0:
        i -= 1
        exponent += 1
    return max(0, -exponent) if i >= 0 else 0


def _canonical(value: Decimal) -> str:
    # format(f) expands the bounded numeric value exactly; strip only insignificant zeros.
    s = format(value, "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


def _pair(currencies: object, asset: str, network: str) -> None:
    if not isinstance(currencies, list):
        raise WithdrawalPreflightError("currency catalogue is not an array")
    rows = [r for r in currencies if isinstance(r, Mapping) and r.get("code") == asset]
    if len(rows) != 1 or rows[0].get("kind") != "crypto":
        raise WithdrawalPreflightError("requested crypto asset is unavailable or ambiguous")
    nets = rows[0].get("networks")
    if not isinstance(nets, list) or not all(isinstance(n, Mapping) for n in nets):
        raise WithdrawalPreflightError("asset network catalogue is missing or malformed")
    codes = [_code(n.get("code"), "network") for n in nets]
    if len(set(codes)) != len(codes) or network not in codes:
        raise WithdrawalPreflightError("requested asset/network pair is unsupported or ambiguous")


def _balance(balances: object, relevant: tuple[str, ...]) -> dict[str, Decimal | None]:
    rows = balances.get("balances") if isinstance(balances, Mapping) else None
    if not isinstance(rows, list) or not all(isinstance(r, Mapping) for r in rows):
        raise WithdrawalPreflightError("application balance snapshot is missing or malformed")
    result: dict[str, Decimal | None] = {asset: None for asset in relevant}
    seen: set[str] = set()
    for r in rows:
        a = _code(r.get("asset"), "balance asset")
        if a not in result:
            continue
        if a in seen:
            raise WithdrawalPreflightError("duplicate balance for required asset")
        seen.add(a)
        # Do not use total balance or holds in place of funds available to spend.
        result[a] = _number(r.get("available"), "available balance", allow_zero=True, wire=True)
    return result


@dataclass(frozen=True, slots=True)
class WithdrawalDebit:
    """Estimated debit for one currency / Расчёт списания одной валюты."""
    asset: str
    required: Decimal
    available: Decimal | None

    @property
    def sufficient(self) -> bool:
        return self.available is not None and self.available >= self.required

    @property
    def shortfall(self) -> Decimal | None:
        if self.available is None:
            return None
        return max(Decimal(0), _sum(self.required, self.available.copy_negate()))


@dataclass(frozen=True, slots=True)
class WithdrawalQuote:
    """A read-only snapshot of a proposed withdrawal / Не подтверждение платежа.

    amount is the exact proposed API withdrawal amount, not guaranteed final
    received amount. debits estimate amount plus the currently quoted fee.
    quoted_at is the local UTC completion time of the reads, not an atomic
    server snapshot. Pure calculation leaves it None.
    """
    asset: str
    network: str
    amount: Decimal
    minimum: Decimal
    fee: Decimal
    fee_asset: str
    precision: int
    minimum_received: Decimal | None
    debits: tuple[WithdrawalDebit, ...]
    issues: tuple[WithdrawalIssue, ...]
    quoted_at: datetime | None = None

    @property
    def ready(self) -> bool:
        """Local snapshot checks passed (not server authorization) / Только локальная готовность."""
        return not self.issues and bool(self.debits) and all(d.sufficient for d in self.debits)

    def withdrawal_body(self, *, address: str, client_withdrawal_id: str,
                        confirm: bool = False) -> WithdrawalCreateRequestDto:
        """Build data only; never submit or alter the destination.

        confirm=True means the integrating application has presented amount,
        estimated debits/fee and checked the exact destination, chain and any
        recipient deposit/memo policy with its authorized operator. It does NOT
        guarantee that the server will accept the operation or hold the fee.
        confirm=True не запускает вывод; подтверждение осуществляется приложением.
        """
        if not self.ready or _places(self.amount) > min(self.precision, 9):
            raise WithdrawalPreflightError("withdrawal preflight is not ready; resolve the listed issues")
        if confirm is not True:
            raise WithdrawalPreflightError("explicit confirmation of recipient, amounts and estimated fee is required")
        if type(address) is not str or not _ADDRESS.fullmatch(address):
            raise WithdrawalPreflightError("provide the exact nonempty ASCII blockchain address (max 100 characters)")
        if type(client_withdrawal_id) is not str or not _ID.fullmatch(client_withdrawal_id):
            raise WithdrawalPreflightError("provide a stable nonempty merchant withdrawal ID (max 100 characters)")
        # Use the network advertised by the API catalogue, including new codes.
        # TypedDict holds the currently documented enum; no alteration of selected network.
        return cast(WithdrawalCreateRequestDto, {
            "network": self.network, "asset": self.asset, "amount": _canonical(self.amount),
            "address": address, "clientWithdrawalId": client_withdrawal_id,
        })


def calculate_withdrawal_quote(amount: Number, *, asset: str, network: str,
                               currencies: object, quotas: object, balances: object,
                               minimum_received: Number | None = None) -> WithdrawalQuote:
    """Pure preflight using supplied Current Pay responses / Чистая проверка.

    Malformed/unsupported snapshots raise WithdrawalPreflightError; valid
    snapshots with unmet minima, precision or balances return a non-ready quote
    for inspection. Its body builder refuses until all checks pass. Never
    silently reduce/truncate amount to precision or make up a balance.
    """
    asset, network = _code(asset, "asset"), _code(network, "network")
    value = _number(amount, "amount")
    recipient_min = None if minimum_received is None else _number(
        minimum_received, "recipient minimum", allow_zero=True)
    _pair(currencies, asset, network)
    if not isinstance(quotas, Mapping):
        raise WithdrawalPreflightError("withdrawal quotas are missing or malformed")
    minimum = _number(quotas.get("withdrawMinSize"), "API withdrawal minimum", allow_zero=True, wire=True)
    fee = _number(quotas.get("withdrawFee"), "withdrawal fee", allow_zero=True, wire=True)
    fee_asset = _code(quotas.get("withdrawFeeAsset"), "fee asset")
    precision = _precision(quotas.get("precision"))

    required = [(asset, _sum(value, fee) if fee_asset == asset else value)]
    if fee_asset != asset and fee != 0:
        required.append((fee_asset, fee))
    available = _balance(balances, tuple(a for a, _ in required))
    debits = tuple(WithdrawalDebit(a, debit, available[a]) for a, debit in required)
    issues: list[WithdrawalIssue] = []
    if _places(value) > precision:
        issues.append("precision_exceeded")
    if value < minimum:
        issues.append("api_minimum_not_met")
    if recipient_min is not None and value < recipient_min:
        issues.append("recipient_minimum_not_met")
    if any(d.available is None for d in debits):
        issues.append("balance_unavailable")
    if any(d.available is not None and d.available < d.required for d in debits):
        issues.append("insufficient_balance")
    return WithdrawalQuote(asset, network, value, minimum, fee, fee_asset, precision,
                           recipient_min, debits, tuple(issues))


def _normalize_request(amount: Number, asset: str, network: str,
                       minimum_received: Number | None) -> tuple[Decimal, str, str, Decimal | None]:
    return (
        _number(amount, "amount"), _code(asset, "asset"), _code(network, "network"),
        None if minimum_received is None else _number(minimum_received, "recipient minimum", allow_zero=True),
    )


def quote_withdrawal(api: XRocketPay, amount: Number, *, asset: str, network: str,
                     minimum_received: Number | None = None) -> WithdrawalQuote:
    """Read three documented endpoints with the supplied reusable client; no writes."""
    from dataclasses import replace
    value, asset, network, recipient_min = _normalize_request(amount, asset, network, minimum_received)
    currencies = api.list_currencies(kind="crypto")
    _pair(currencies, asset, network)
    quotas = api.get_withdrawal_quotas(network=network, asset=asset)
    balances = api.get_balances()
    q = calculate_withdrawal_quote(value, asset=asset, network=network, currencies=currencies,
                                  quotas=quotas, balances=balances, minimum_received=recipient_min)
    return replace(q, quoted_at=datetime.now(timezone.utc))


async def async_quote_withdrawal(api: AsyncXRocketPay, amount: Number, *, asset: str, network: str,
                                 minimum_received: Number | None = None) -> WithdrawalQuote:
    """Await the same read-only checks with the supplied async client; no background tasks."""
    from dataclasses import replace
    value, asset, network, recipient_min = _normalize_request(amount, asset, network, minimum_received)
    currencies = await api.list_currencies(kind="crypto")
    _pair(currencies, asset, network)
    quotas = await api.get_withdrawal_quotas(network=network, asset=asset)
    balances = await api.get_balances()
    q = calculate_withdrawal_quote(value, asset=asset, network=network, currencies=currencies,
                                  quotas=quotas, balances=balances, minimum_received=recipient_min)
    return replace(q, quoted_at=datetime.now(timezone.utc))
