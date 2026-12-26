"""Read-only mass payout planning / План массовых выплат без отправки."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, localcontext
import re
from typing import Literal

from ._transport import _valid_mass_payout
from .identifiers import validate_client_id
from .types import MassPayoutsCreateRequestDto, MassPayoutsPayoutRequestDto, Money

from . import AsyncXRocketPay, XRocketPay

_CODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", re.ASCII)
_TARGET = re.compile(r"[1-9][0-9]{0,31}", re.ASCII)
_AMOUNT = re.compile(r"[0-9]+(?:\.[0-9]+)?", re.ASCII)
_MAX_DIGITS = 256  # Conservative helper bound, not an API currency limit.
PayoutStatus = Literal["finished", "pending", "failed", "rejected", "manual"]
PayoutIssue = Literal["inconsistent_response", "missing_client_id", "unrecognized_status", "description_mismatch"]


class PayoutPlanningError(ValueError):
    """Malformed inputs or unready plan / Неверные параметры или неготовый план."""


def _asset(value: str) -> str:
    if type(value) is not str or not _CODE.fullmatch(value):
        raise PayoutPlanningError("invalid asset code")
    return value


def _amount(value: object, *, balance: bool = False) -> Decimal:
    # Bounded exact decimal arithmetic; never round money / Без округления.
    if type(value) is str and len(value) <= _MAX_DIGITS and _AMOUNT.fullmatch(value):
        d = Decimal(value)
    elif type(value) is Decimal and not balance:
        d = value
    else:
        raise PayoutPlanningError("invalid exact decimal amount")
    if not d.is_finite() or d < 0 or (not balance and not d):
        raise PayoutPlanningError("amount must be finite and positive; balance nonnegative")
    _, digits, exp = d.as_tuple()
    if not isinstance(exp, int) or len(digits) + abs(exp) > _MAX_DIGITS:
        raise PayoutPlanningError("amount exceeds helper digit limit")
    return d.copy_abs()


@dataclass(frozen=True, slots=True)
class PayoutEntry:
    """One explicit Telegram recipient; ID identifies this intended payout.

    Одна выплата по Telegram ID; отдельный устойчивый client ID.
    """
    target: str = field(repr=False)
    amount: Money = field(repr=False)
    client_payout_id: str = field(repr=False)
    description: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if type(self.target) is not str or not _TARGET.fullmatch(self.target):
            raise PayoutPlanningError("target must be a positive decimal Telegram user ID string")
        try:
            validate_client_id(self.client_payout_id)
        except ValueError:
            raise PayoutPlanningError("invalid stable client payout ID") from None
        if type(self.client_payout_id) is not str:
            raise PayoutPlanningError("invalid stable client payout ID")
        object.__setattr__(self, "amount", _amount(self.amount))
        if self.description is not None and (type(self.description) is not str or len(self.description) > 8192):
            raise PayoutPlanningError("invalid payout description")

    def _body(self) -> MassPayoutsPayoutRequestDto:
        body: MassPayoutsPayoutRequestDto = {
            "target": self.target, "targetType": "telegram_user_id",
            "amount": format(self.amount, "f"), "clientPayoutId": self.client_payout_id,
        }
        if self.description is not None:
            body["description"] = self.description
        return body


def _entries(values: Sequence[PayoutEntry]) -> tuple[PayoutEntry, ...]:
    if not isinstance(values, Sequence) or not 1 <= len(values) <= 500:
        raise PayoutPlanningError("mass payout needs 1..500 entries")
    rows = tuple(values)
    if not 1 <= len(rows) <= 500 or not all(type(v) is PayoutEntry for v in rows):
        raise PayoutPlanningError("invalid mass payout entries")
    if len({v.client_payout_id for v in rows}) != len(rows):
        raise PayoutPlanningError("duplicate client payout IDs")
    return rows


@dataclass(frozen=True, slots=True)
class MassPayoutPlan:
    """Snapshot of nominal amounts, not a balance reservation or fee quote.

    Снимок сумм и доступного остатка; не резервирование и не гарантия комиссии.
    """
    asset: str = field(repr=False)
    entries: tuple[PayoutEntry, ...] = field(repr=False)
    available: Decimal | None = field(repr=False)
    quoted_at: datetime | None = field(default=None, repr=False)
    total: Decimal = field(init=False, repr=False)
    fee_estimate: None = field(default=None, init=False)

    def __post_init__(self) -> None:
        _asset(self.asset)
        object.__setattr__(self, "entries", _entries(self.entries))
        if self.available is not None:
            # Snapshot parsing happened already. Use the same exact bound here,
            # allowing Decimal(0) for direct dataclass construction.
            if type(self.available) is not Decimal or not self.available.is_finite() or self.available < 0:
                raise PayoutPlanningError("invalid available balance")
            _, digits, exp = self.available.as_tuple()
            if not isinstance(exp, int) or len(digits) + abs(exp) > _MAX_DIGITS:
                raise PayoutPlanningError("available balance exceeds helper digit limit")
        # Bounds of every summand fit exactly even for 500 entries.
        # Не зависим от точности Decimal в приложении.
        with localcontext() as ctx:
            ctx.prec = 1024
            ctx.Emax, ctx.Emin = 999999, -999999
            total = sum((Decimal(e.amount) for e in self.entries), Decimal(0))
        object.__setattr__(self, "total", total)

    @property
    def balance_sufficient(self) -> bool:
        return self.available is not None and self.available >= self.total

    def _body(self) -> MassPayoutsCreateRequestDto:
        return {"asset": self.asset, "payouts": [entry._body() for entry in self.entries]}

    def payout_body(self, *, confirm: bool = False) -> MassPayoutsCreateRequestDto:
        """Build data only after explicit app confirmation / Только тело запроса."""
        if confirm is not True:
            raise PayoutPlanningError("explicit confirmation of recipients, amounts and fee uncertainty required")
        if not self.balance_sufficient:
            raise PayoutPlanningError("available balance is unknown or below nominal total")
        return self._body()

    def __repr__(self) -> str:
        return (f"MassPayoutPlan(entry_count={len(self.entries)}, "
                f"balance_sufficient={self.balance_sufficient}, fee_estimate=None)")


def _available(balances: object, asset: str) -> Decimal | None:
    rows = balances.get("balances") if isinstance(balances, Mapping) else None
    if not isinstance(rows, list) or not all(isinstance(row, Mapping) for row in rows):
        raise PayoutPlanningError("invalid application balance snapshot")
    matches = [row for row in rows if row.get("asset") == asset]
    if not matches:
        return None
    if len(matches) != 1:
        raise PayoutPlanningError("duplicate asset balance")
    # Total balance includes holds; only 'available' is spendable.
    # Не подменяем доступную сумму общим балансом.
    return _amount(matches[0].get("available"), balance=True)


def calculate_mass_payout_plan(*, asset: str, payouts: Sequence[PayoutEntry],
                              balances: object) -> MassPayoutPlan:
    """Pure plan with supplied balance snapshot / План на основе готовых данных."""
    asset, rows = _asset(asset), _entries(payouts)
    return MassPayoutPlan(asset, rows, _available(balances, asset))


def plan_mass_payouts(client: XRocketPay, *, asset: str,
                      payouts: Sequence[PayoutEntry]) -> MassPayoutPlan:
    """Only GET balances; no payment submission / Только чтение баланса."""
    asset, rows = _asset(asset), _entries(payouts)
    available = _available(client.get_balances(), asset)
    return MassPayoutPlan(asset, rows, available, datetime.now(timezone.utc))


async def async_plan_mass_payouts(client: AsyncXRocketPay, *, asset: str,
                                 payouts: Sequence[PayoutEntry]) -> MassPayoutPlan:
    """Only GET balances; no background tasks / Чтение баланса без фоновых задач."""
    asset, rows = _asset(asset), _entries(payouts)
    available = _available(await client.get_balances(), asset)
    return MassPayoutPlan(asset, rows, available, datetime.now(timezone.utc))


@dataclass(frozen=True, slots=True)
class PayoutOutcome:
    """One explicitly identified entry's observed outcome / Результат одной записи."""
    client_payout_id: str = field(repr=False)
    status: PayoutStatus
    payout_id: str | None = field(default=None, repr=False)
    provider_target: str | None = field(default=None, repr=False)
    provider_status: str | None = field(default=None, repr=False)
    provider_error_kind: str | None = field(default=None, repr=False)
    issue: PayoutIssue | None = None
    provider_target_type: Literal["telegram_user_id", "user_id"] | None = None


@dataclass(frozen=True, slots=True)
class MassPayoutResult:
    """Never authorizes a retry / Не является разрешением на повтор."""
    outcomes: tuple[PayoutOutcome, ...] = field(repr=False)

    @property
    def all_finished(self) -> bool:
        return bool(self.outcomes) and all(o.status == "finished" for o in self.outcomes)

    @property
    def requires_reconciliation(self) -> bool:
        return not self.all_finished


def reconcile_mass_payouts(plan: MassPayoutPlan, response: object) -> MassPayoutResult:
    """Pure correlation; untrusted or ambiguous outcomes never trigger another payout.

    Сопоставление по устойчивому ID, не по позиции, сумме или догадке об адресате.
    """
    # Reuse actual transport contract: it checks multiplicity, amounts, asset
    # and recipient kind. An echoed Telegram ID must match exactly, an internal
    # xRocket ID remains opaque, and client-ID correlation is mandatory here.
    # Telegram ID сверяем точно, внутренний user_id не угадываем.
    if not isinstance(response, Mapping) or not _valid_mass_payout(response, plan._body()):
        return MassPayoutResult(tuple(PayoutOutcome(e.client_payout_id, "manual",
                                                   issue="inconsistent_response") for e in plan.entries))
    found: dict[str, PayoutOutcome] = {}
    expected = {e.client_payout_id: e for e in plan.entries}
    for group, rejected in ((response["successPayouts"], False), (response["errorPayouts"], True)):
        for row in group:
            key = row.get("clientPayoutId")
            if key is None:
                continue  # Never infer an identity from unlabelled rows.
            entry = expected[key]
            if rejected:
                out = PayoutOutcome(key, "rejected", provider_error_kind=row["reason"]["kind"])
            else:
                status = row["status"]
                if status == "finished":
                    state: PayoutStatus = "finished"
                elif status == "pending":
                    state = "pending"
                elif status == "failed":
                    state = "failed"
                else:
                    state = "manual"
                out = PayoutOutcome(key, state, payout_id=row["payoutId"],
                                    provider_target=row["target"], provider_status=status,
                                    provider_target_type=row["targetType"],
                                    issue="unrecognized_status" if state == "manual" else None)
            # Description is optional. If echoed for an explicit input, compare it.
            if entry.description is not None and "description" in row and row["description"] != entry.description:
                out = PayoutOutcome(key, "manual", payout_id=out.payout_id,
                                    provider_target=out.provider_target, provider_status=out.provider_status,
                                    provider_target_type=out.provider_target_type,
                                    issue="description_mismatch")
            found[key] = out
    return MassPayoutResult(tuple(found.get(e.client_payout_id,
                                           PayoutOutcome(e.client_payout_id, "manual", issue="missing_client_id"))
                                  for e in plan.entries))


__all__ = [
    "PayoutEntry", "PayoutPlanningError", "MassPayoutPlan", "PayoutOutcome", "MassPayoutResult",
    "calculate_mass_payout_plan", "plan_mass_payouts", "async_plan_mass_payouts", "reconcile_mass_payouts",
]
