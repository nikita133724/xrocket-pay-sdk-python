"""Explicit synchronous and asynchronous Current Pay REST endpoints.

Методы синхронного и асинхронного REST-клиента Current Pay.
Only call operations explicitly requested by the caller / Только явные операции.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal
import re
from typing import TYPE_CHECKING, Any

from . import types as dto


def _query(**values: Any) -> dict[str, Any] | None:
    """Omit None but preserve false/zero / Убираем None, сохраняем false и ноль."""
    params = {name: value for name, value in values.items() if value is not None}
    return params or None


def _require_id(*values: str | None) -> None:
    """Validate all supplied IDs; preserve server precedence when both are valid."""
    if all(value is None for value in values):
        raise ValueError("Supply at least one resource identifier")
    if any(value is not None and (not isinstance(value, str) or not value.strip())
           for value in values):
        raise ValueError("Each supplied resource identifier must be a nonblank string")


def _query_strings(value: Sequence[str] | None, field: str) -> list[str] | None:
    """None omits a filter; an explicit empty filter must never broaden a query."""
    if value is None:
        return None
    if isinstance(value, (str, bytes, bytearray)) or not isinstance(value, Sequence):
        raise ValueError(f"{field} must be a nonempty sequence of strings or None")
    items = list(value)
    if not items or any(not isinstance(item, str) or not item.strip() for item in items):
        raise ValueError(f"{field} must contain at least one nonblank string and no invalid elements")
    return items


def _validate_target_pair(target_type: object, target: object, *, legacy: bool = False,
                          optional: bool = False) -> None:
    """Match the documented target/targetType pairing; legacy keeps its three types."""
    if optional and target_type is None and target is None:
        return
    if target_type is None or target is None:
        raise ValueError("Supply target and targetType together")
    allowed = ("user_id", "telegram_user_id", "telegram_username") if legacy else ("telegram_user_id",)
    if not isinstance(target_type, str) or target_type not in allowed:
        raise ValueError("targetType must be " + " or ".join(allowed))
    if not isinstance(target, str) or not target.strip() or len(target) > 100:
        raise ValueError("target must be a nonblank string of at most 100 characters")


def _validate_client_ids(payload: Mapping[str, Any]) -> None:
    """Do not silently remove or coerce an explicitly supplied operation identifier."""
    for field in ("clientInvoiceId", "clientChequeId", "clientPayoutId",
                  "clientWithdrawalId", "clientOrderId"):
        if field in payload and (not isinstance(payload[field], str) or not payload[field].strip()):
            raise ValueError(f"{field} must be a nonblank string when supplied")


_MONEY_FIELDS = {"amount", "amountPerUser", "priceAmount", "minPayment", "receiveAmount"}
_MAX_DECIMAL_CHARS = 8192
_MONEY_NOTATION = re.compile(r"-?[0-9]+(?:\.[0-9]+)?", re.ASCII)
_RESOURCE_SEGMENT = re.compile(r"[A-Za-z0-9._~-]+", re.ASCII)


def _decimal_text(value: Decimal) -> str:
    """Bound fixed-point expansion before formatting / Ограничиваем длину до форматирования."""
    if not value.is_finite():
        raise ValueError("Decimal values must be finite")
    sign, digits, exponent = value.as_tuple()
    # Decimal('0E+N') formats as '0' (or '-0'), whereas a negative
    # exponent preserves its fractional zeros. / Учитываем нули и знак.
    if not isinstance(exponent, int):
        raise ValueError("Decimal values must be finite")
    if exponent >= 0:
        length = 1 if value.is_zero() else len(digits) + exponent
    else:
        length = max(len(digits) + 1, 2 - exponent)
    if length + sign > _MAX_DECIMAL_CHARS:
        raise ValueError("Fixed-point Decimal representation is too long")
    return format(value, "f")



def _normalize(value: Any, seen: set[int] | None = None) -> Any:
    """Copy JSON-compatible values and keep Decimal exact / Копируем без потери точности."""
    if isinstance(value, Decimal):
        return _decimal_text(value)
    if isinstance(value, (Mapping, list, tuple)):
        # Track the active recursion path, not all visited nodes: repeated
        # shared objects are legal, actual cycles are not.
        # Повторное использование объекта допустимо; циклическая ссылка — нет.
        if seen is None:
            seen = set()
        identity = id(value)
        if identity in seen:
            raise ValueError("Request body contains cyclic JSON metadata")
        seen.add(identity)
        try:
            if isinstance(value, Mapping):
                return {key: _normalize(item, seen) for key, item in value.items()}
            return [_normalize(item, seen) for item in value]
        finally:
            seen.remove(identity)
    return value


def _validate_money_fields(payload: Mapping[str, Any]) -> None:
    # Validate designated API amounts, not arbitrary business payload fields.
    # Проверяем суммы API, не поля произвольных данных.
    for key in _MONEY_FIELDS:
        if key not in payload:
            continue
        value = payload[key]
        if not isinstance(value, (str, Decimal)):
            raise TypeError("Monetary amounts must be decimal strings or Decimal")
        if isinstance(value, str):
            if len(value) > _MAX_DECIMAL_CHARS:
                raise ValueError("Monetary amount string is too long")
            if not _MONEY_NOTATION.fullmatch(value):
                raise ValueError("Monetary amounts must use finite fixed-point decimal notation")
            # Signed zero equals zero; keep the exact lexical representation.
            # Знаковый ноль равен нулю; исходный формат сохраняется.
            if value.startswith("-") and any(ch in "123456789" for ch in value):
                raise ValueError("Monetary amounts must be non-negative")
        elif not value.is_finite() or (value.is_signed() and not value.is_zero()):
            raise ValueError("Monetary amounts must be finite and non-negative")


def _body(payload: Mapping[str, Any], *, required: tuple[str, ...] = (),
          swap: bool = False, telegram_target: bool = False,
          mass_payout: bool = False, legacy_cheque: bool = False,
          multi_cheque: bool = False) -> dict[str, Any]:
    """Minimal local validation; the server decides business limits / Основная валидация на сервере."""
    if not isinstance(payload, Mapping):
        raise TypeError("Request body must be a mapping")
    missing = [key for key in required if key not in payload or payload[key] is None]
    if missing:
        raise ValueError("Required request fields: " + ", ".join(missing))
    _validate_money_fields(payload)
    _validate_client_ids(payload)
    if swap and sum(payload.get(key) is not None for key in ("amount", "receiveAmount")) != 1:
        raise ValueError("Supply exactly one of amount and receiveAmount")
    if telegram_target:
        _validate_target_pair(payload.get("targetType"), payload.get("target"))
    if legacy_cheque and ("target" in payload or "targetType" in payload):
        _validate_target_pair(payload.get("targetType"), payload.get("target"), legacy=True)
    if multi_cheque:
        users = payload.get("users")
        if type(users) is not int or not 1 <= users <= 4_294_967_295:
            raise ValueError("users must be an integer from 1 to 4294967295")
        if Decimal(payload["amountPerUser"]).is_zero():
            raise ValueError("amountPerUser must be positive")
    if mass_payout:
        entries = payload.get("payouts")
        if not isinstance(entries, (list, tuple)) or not 1 <= len(entries) <= 500:
            raise ValueError("Mass payouts require 1 to 500 entries")
        seen_client_ids: set[str] = set()
        for entry in entries:
            if not isinstance(entry, Mapping) or any(entry.get(key) is None for key in
                                                     ("target", "targetType", "amount")):
                raise ValueError("Invalid mass payout entry")
            _validate_money_fields(entry)
            _validate_client_ids(entry)
            _validate_target_pair(entry.get("targetType"), entry.get("target"))
            # An optional client ID identifies one intended payout, not a batch.
            # Необязательный ID клиента относится к одной выплате, не к пакету.
            client_id = entry.get("clientPayoutId")
            if isinstance(client_id, str) and client_id.strip():
                if client_id in seen_client_ids:
                    raise ValueError("Duplicate clientPayoutId in mass payouts")
                seen_client_ids.add(client_id)
    try:
        return _normalize(payload)
    except RecursionError:
        raise ValueError("Request JSON metadata is nested too deeply") from None


def _invoice_body(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Enforce documented invoice combinations / Проверяем сочетания полей инвойса."""
    body = _body(payload, required=("priceCurrency",))
    if sum(body.get(key) is not None for key in ("priceAmount", "minPayment")) != 1:
        raise ValueError("Supply exactly one of priceAmount and minPayment")
    currency = body["priceCurrency"]
    if not isinstance(currency, str) or not currency.strip():
        raise ValueError("priceCurrency must be a nonempty currency code")
    if "payCurrencies" in body:
        allowed = body["payCurrencies"]
        # The API currently supports only one payment currency matching the
        # invoice price code. Fiat pricing and distinct payoutCurrency remain
        # valid fields, so no asset allowlist or conversion rules are imposed.
        # Сейчас поддерживается одна валюта оплаты; конвертацию не ограничиваем.
        if (not isinstance(allowed, list) or len(allowed) != 1
                or not isinstance(allowed[0], str)
                or allowed[0].casefold() != currency.casefold()):
            raise ValueError("payCurrencies must contain exactly the priceCurrency code")
    if "numPayments" in body:
        count = body["numPayments"]
        if type(count) is not int or not 1 <= count <= 1_000_000:
            raise ValueError("numPayments must be an integer from 1 to 1000000")
    return body


def _path_id(value: str) -> str:
    """Validate one canonical path segment / Проверяем безопасный ID ресурса."""
    if (not isinstance(value, str) or not _RESOURCE_SEGMENT.fullmatch(value)
            or value.casefold() in {".", "..", "assets-in", "assets-out", "params"}):
        raise ValueError("Invalid resource identifier: expected a safe ASCII path segment")
    return value



class SyncEndpoints:
    """Sync endpoint mixin / Синхронные методы."""

    if TYPE_CHECKING:
        def _request(self, method: str, path: str, *, params: Any = None,
                           json: Any = None, auth: bool = True) -> Any: ...

    def health(self) -> dto.HealthResponse:
        """GET /health / Запрос Pay API."""
        return self._request("GET", "/health", auth=False)

    def get_app_info(self) -> dto.AppResponseDto:
        """GET /api/v1/app-info / Запрос Pay API."""
        return self._request("GET", "/api/v1/app-info", auth=True)

    def get_balances(self) -> dto.AppBalancesResponseDto:
        """GET /api/v1/balances / Запрос Pay API."""
        return self._request("GET", "/api/v1/balances", auth=True)

    def create_invoice(self, body: dto.InvoiceCreateRequestDto) -> dto.InvoiceDto:
        """POST /api/v1/invoices / Запрос Pay API. Опасные повторы исключены: используйте стабильный client ID."""
        return self._request("POST", "/api/v1/invoices", json=_invoice_body(body), auth=True)

    def list_invoices(self, *, asset: str | None = None, fiat: str | None = None, ids: Sequence[str] | None = None, status: str | None = None, cursor: str | None = None, limit: int | None = None) -> dto.InvoiceListResponseDto:
        """GET /api/v1/invoices / Запрос Pay API."""
        return self._request("GET", "/api/v1/invoices", params=_query(asset=asset, fiat=fiat, ids=_query_strings(ids, "ids"), status=status, cursor=cursor, limit=limit), auth=True)

    def get_invoice(self, *, invoice_id: str | None = None, client_invoice_id: str | None = None) -> dto.InvoiceDto:
        """GET /api/v1/invoice / Запрос Pay API."""
        _require_id(invoice_id, client_invoice_id)
        return self._request("GET", "/api/v1/invoice", params=_query(invoiceId=invoice_id, clientInvoiceId=client_invoice_id), auth=True)

    def delete_invoice(self, *, invoice_id: str | None = None, client_invoice_id: str | None = None) -> None:
        """DELETE /api/v1/invoice / Запрос Pay API."""
        _require_id(invoice_id, client_invoice_id)
        return self._request("DELETE", "/api/v1/invoice", params=_query(invoiceId=invoice_id, clientInvoiceId=client_invoice_id), auth=True)

    def list_invoice_payments(self, *, invoice_id: str | None = None, client_invoice_id: str | None = None, cursor: str | None = None, limit: int | None = None) -> dto.InvoicePaymentListResponseDto:
        """GET /api/v1/invoice/payments / Запрос Pay API."""
        _require_id(invoice_id, client_invoice_id)
        return self._request("GET", "/api/v1/invoice/payments", params=_query(invoiceId=invoice_id, clientInvoiceId=client_invoice_id, cursor=cursor, limit=limit), auth=True)

    def create_cheque(self, body: dto.ChequeCreateRequestDto) -> dto.ChequeResponseDto:
        """POST /api/v1/cheques / Запрос Pay API. Deprecated Current API / Устаревший метод Current API. Опасные повторы исключены: используйте стабильный client ID."""
        return self._request("POST", "/api/v1/cheques", json=_body(body, required=("asset", "amount"), legacy_cheque=True), auth=True)

    def list_cheques(self, *, from_date: str | None = None, to_date: str | None = None, target_type: str | None = None, target: str | None = None, state: str | None = None, cursor: str | None = None, limit: int | None = None) -> dto.ChequeListResponseDto:
        """GET /api/v1/cheques / Запрос Pay API. Deprecated Current API / Устаревший метод Current API."""
        _validate_target_pair(target_type, target, legacy=True, optional=True)
        return self._request("GET", "/api/v1/cheques", params=_query(fromDate=from_date, toDate=to_date, targetType=target_type, target=target, state=state, cursor=cursor, limit=limit), auth=True)

    def update_cheque(self, body: dto.ChequeUpdateRequestDto, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> dto.ChequeResponseDto:
        """PUT /api/v1/cheques / Запрос Pay API. Deprecated Current API / Устаревший метод Current API."""
        _require_id(cheque_id, client_cheque_id)
        return self._request("PUT", "/api/v1/cheques", params=_query(chequeId=cheque_id, clientChequeId=client_cheque_id), json=_body(body), auth=True)

    def delete_cheque(self, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> None:
        """DELETE /api/v1/cheques / Запрос Pay API. Deprecated Current API / Устаревший метод Current API."""
        _require_id(cheque_id, client_cheque_id)
        return self._request("DELETE", "/api/v1/cheques", params=_query(chequeId=cheque_id, clientChequeId=client_cheque_id), auth=True)

    def get_cheque(self, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> dto.ChequeResponseDto:
        """GET /api/v1/cheque / Запрос Pay API. Deprecated Current API / Устаревший метод Current API."""
        _require_id(cheque_id, client_cheque_id)
        return self._request("GET", "/api/v1/cheque", params=_query(chequeId=cheque_id, clientChequeId=client_cheque_id), auth=True)

    def create_personal_cheque(self, body: dto.PersonalChequeCreateRequestDto) -> dto.PersonalChequeResponseDto:
        """POST /api/v1/personal-cheques / Запрос Pay API. Опасные повторы исключены: используйте стабильный client ID."""
        return self._request("POST", "/api/v1/personal-cheques", json=_body(body, required=("asset", "amount", "targetType", "target"), telegram_target=True), auth=True)

    def list_personal_cheques(self, *, from_date: str | None = None, to_date: str | None = None, target_type: str | None = None, target: str | None = None, state: str | None = None, cursor: str | None = None, limit: int | None = None) -> dto.PersonalChequeListResponseDto:
        """GET /api/v1/personal-cheques / Запрос Pay API."""
        _validate_target_pair(target_type, target, optional=True)
        return self._request("GET", "/api/v1/personal-cheques", params=_query(fromDate=from_date, toDate=to_date, targetType=target_type, target=target, state=state, cursor=cursor, limit=limit), auth=True)

    def update_personal_cheque(self, body: dto.ChequeUpdateRequestDto, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> dto.PersonalChequeResponseDto:
        """PUT /api/v1/personal-cheques / Запрос Pay API."""
        _require_id(cheque_id, client_cheque_id)
        return self._request("PUT", "/api/v1/personal-cheques", params=_query(chequeId=cheque_id, clientChequeId=client_cheque_id), json=_body(body), auth=True)

    def delete_personal_cheque(self, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> None:
        """DELETE /api/v1/personal-cheques / Запрос Pay API."""
        _require_id(cheque_id, client_cheque_id)
        return self._request("DELETE", "/api/v1/personal-cheques", params=_query(chequeId=cheque_id, clientChequeId=client_cheque_id), auth=True)

    def get_personal_cheque(self, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> dto.PersonalChequeResponseDto:
        """GET /api/v1/personal-cheque / Запрос Pay API."""
        _require_id(cheque_id, client_cheque_id)
        return self._request("GET", "/api/v1/personal-cheque", params=_query(chequeId=cheque_id, clientChequeId=client_cheque_id), auth=True)

    def create_multi_cheque(self, body: dto.MultiChequeCreateRequestDto) -> dto.MultiChequeResponseDto:
        """POST /api/v1/multi-cheques / Запрос Pay API. Опасные повторы исключены: используйте стабильный client ID."""
        return self._request("POST", "/api/v1/multi-cheques", json=_body(body, required=("asset", "amountPerUser", "users"), multi_cheque=True), auth=True)

    def list_multi_cheques(self, *, from_date: str | None = None, to_date: str | None = None, state: str | None = None, cursor: str | None = None, limit: int | None = None) -> dto.MultiChequeListResponseDto:
        """GET /api/v1/multi-cheques / Запрос Pay API."""
        return self._request("GET", "/api/v1/multi-cheques", params=_query(fromDate=from_date, toDate=to_date, state=state, cursor=cursor, limit=limit), auth=True)

    def update_multi_cheque(self, body: dto.MultiChequeUpdateRequestDto, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> dto.MultiChequeResponseDto:
        """PUT /api/v1/multi-cheques / Запрос Pay API."""
        _require_id(cheque_id, client_cheque_id)
        return self._request("PUT", "/api/v1/multi-cheques", params=_query(chequeId=cheque_id, clientChequeId=client_cheque_id), json=_body(body), auth=True)

    def delete_multi_cheque(self, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> None:
        """DELETE /api/v1/multi-cheques / Запрос Pay API."""
        _require_id(cheque_id, client_cheque_id)
        return self._request("DELETE", "/api/v1/multi-cheques", params=_query(chequeId=cheque_id, clientChequeId=client_cheque_id), auth=True)

    def get_multi_cheque(self, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> dto.MultiChequeResponseDto:
        """GET /api/v1/multi-cheque / Запрос Pay API."""
        _require_id(cheque_id, client_cheque_id)
        return self._request("GET", "/api/v1/multi-cheque", params=_query(chequeId=cheque_id, clientChequeId=client_cheque_id), auth=True)

    def create_payout(self, body: dto.AppPayoutCreateRequestDto) -> dto.AppPayoutResponseDto:
        """POST /api/v1/payouts / Запрос Pay API. Опасные повторы исключены: используйте стабильный client ID."""
        return self._request("POST", "/api/v1/payouts", json=_body(body, required=("target", "targetType", "asset", "amount"), telegram_target=True), auth=True)

    def list_payouts(self, *, from_date: str | None = None, to_date: str | None = None, cursor: str | None = None, limit: int | None = None) -> dto.AppPayoutListResponseDto:
        """GET /api/v1/payouts / Запрос Pay API."""
        return self._request("GET", "/api/v1/payouts", params=_query(fromDate=from_date, toDate=to_date, cursor=cursor, limit=limit), auth=True)

    def get_payout(self, *, payout_id: str | None = None, client_payout_id: str | None = None) -> dto.AppPayoutResponseDto:
        """GET /api/v1/payout / Запрос Pay API."""
        _require_id(payout_id, client_payout_id)
        return self._request("GET", "/api/v1/payout", params=_query(payoutId=payout_id, clientPayoutId=client_payout_id), auth=True)

    def create_withdrawal(self, body: dto.WithdrawalCreateRequestDto) -> dto.WithdrawalResponseDto:
        """POST /api/v1/withdrawals / Запрос Pay API. Опасные повторы исключены: используйте стабильный client ID."""
        return self._request("POST", "/api/v1/withdrawals", json=_body(body, required=("clientWithdrawalId", "network", "address", "asset", "amount")), auth=True)

    def list_withdrawals(self, *, from_date: str | None = None, to_date: str | None = None, status: str | None = None, cursor: str | None = None, limit: int | None = None) -> dto.WithdrawalListResponseDto:
        """GET /api/v1/withdrawals / Запрос Pay API."""
        return self._request("GET", "/api/v1/withdrawals", params=_query(fromDate=from_date, toDate=to_date, status=status, cursor=cursor, limit=limit), auth=True)

    def get_withdrawal(self, *, withdrawal_id: str | None = None, client_withdrawal_id: str | None = None) -> dto.WithdrawalResponseDto:
        """GET /api/v1/withdrawal / Запрос Pay API."""
        _require_id(withdrawal_id, client_withdrawal_id)
        return self._request("GET", "/api/v1/withdrawal", params=_query(withdrawalId=withdrawal_id, clientWithdrawalId=client_withdrawal_id), auth=True)

    def get_withdrawal_quotas(self, *, network: str, asset: str) -> dto.WithdrawalQuotasResponseDto:
        """GET /api/v1/withdrawal-quotas / Запрос Pay API."""
        return self._request("GET", "/api/v1/withdrawal-quotas", params=_query(network=network, asset=asset), auth=True)

    def create_withdrawal_link(self, body: dto.WithdrawalLinkRequestDto) -> dto.WithdrawalLinkResponseDto:
        """POST /api/v1/withdrawal-link / Запрос Pay API. Опасные повторы исключены: используйте стабильный client ID."""
        return self._request("POST", "/api/v1/withdrawal-link", json=_body(body, required=("network", "address", "asset", "amount")), auth=True)

    def create_mass_payouts(self, body: dto.MassPayoutsCreateRequestDto) -> dto.MassPayoutsCreateResponseDto:
        """POST /api/v1/mass-payouts / Запрос Pay API. Опасные повторы исключены: используйте стабильный client ID."""
        return self._request("POST", "/api/v1/mass-payouts", json=_body(body, required=("asset", "payouts"), mass_payout=True), auth=True)

    def list_currencies(self, *, kind: str | None = None) -> list[dto.CurrencyResponseDto]:
        """GET /api/v1/currencies / Запрос Pay API."""
        return self._request("GET", "/api/v1/currencies", params=_query(kind=kind), auth=False)

    def get_rates(self, *, base: str | None = None, assets: Sequence[str] | None = None) -> list[dto.RateResponseDto]:
        """GET /api/v1/rates / Запрос Pay API."""
        return self._request("GET", "/api/v1/rates", params=_query(base=base, assets=_query_strings(assets, "assets")), auth=False)

    def create_invoice_payment_address(self, body: dto.InvoiceCreatePaymentAddressRequestDto, *, invoice_id: str | None = None, client_invoice_id: str | None = None) -> dto.InvoicePaymentAddressResponseDto:
        """POST /api/v1/invoices/payments/address / Запрос Pay API. Опасные повторы исключены: используйте стабильный client ID."""
        _require_id(invoice_id, client_invoice_id)
        return self._request("POST", "/api/v1/invoices/payments/address", params=_query(invoiceId=invoice_id, clientInvoiceId=client_invoice_id), json=_body(body, required=("payNetwork",)), auth=True)

    def create_swap(self, body: dto.SwapCreateRequestDto) -> dto.SwapResponseDto:
        """POST /api/v1/swap / Запрос Pay API. Опасные повторы исключены: используйте стабильный client ID."""
        return self._request("POST", "/api/v1/swap", json=_body(body, required=("fromAsset", "toAsset", "clientOrderId"), swap=True), auth=True)

    def estimate_swap(self, body: dto.SwapEstimateRequestDto) -> dto.SwapEstimateResponseDto:
        """POST /api/v1/swap/estimate / Запрос Pay API."""
        return self._request("POST", "/api/v1/swap/estimate", json=_body(body, required=("fromAsset", "toAsset"), swap=True), auth=True)

    def list_swaps(self, *, cursor: str | None = None, limit: int | None = None) -> dto.SwapListResponseDto:
        """GET /api/v1/swaps / Запрос Pay API."""
        return self._request("GET", "/api/v1/swaps", params=_query(cursor=cursor, limit=limit), auth=True)

    def get_swap_assets_in(self, *, asset_out: str | None = None) -> dto.SwapAssetsListResponseDto:
        """GET /api/v1/swap/assets-in / Запрос Pay API."""
        return self._request("GET", "/api/v1/swap/assets-in", params=_query(assetOut=asset_out), auth=True)

    def get_swap_assets_out(self, *, asset_in: str | None = None) -> dto.SwapAssetsListResponseDto:
        """GET /api/v1/swap/assets-out / Запрос Pay API."""
        return self._request("GET", "/api/v1/swap/assets-out", params=_query(assetIn=asset_in), auth=True)

    def get_swap_params(self, *, asset_in: str, asset_out: str) -> dto.SwapRouteResponseDto:
        """GET /api/v1/swap/params / Запрос Pay API."""
        return self._request("GET", "/api/v1/swap/params", params=_query(assetIn=asset_in, assetOut=asset_out), auth=True)

    def get_swap(self, id: str) -> dto.SwapResponseDto:
        """GET /api/v1/swap/{id} / Запрос Pay API."""
        return self._request("GET", f"/api/v1/swap/{_path_id(id)}", auth=True)


class AsyncEndpoints:
    """Async endpoint mixin / Асинхронные методы."""

    if TYPE_CHECKING:
        async def _request(self, method: str, path: str, *, params: Any = None,
                           json: Any = None, auth: bool = True) -> Any: ...

    async def health(self) -> dto.HealthResponse:
        """GET /health / Запрос Pay API."""
        return await self._request("GET", "/health", auth=False)

    async def get_app_info(self) -> dto.AppResponseDto:
        """GET /api/v1/app-info / Запрос Pay API."""
        return await self._request("GET", "/api/v1/app-info", auth=True)

    async def get_balances(self) -> dto.AppBalancesResponseDto:
        """GET /api/v1/balances / Запрос Pay API."""
        return await self._request("GET", "/api/v1/balances", auth=True)

    async def create_invoice(self, body: dto.InvoiceCreateRequestDto) -> dto.InvoiceDto:
        """POST /api/v1/invoices / Запрос Pay API. Опасные повторы исключены: используйте стабильный client ID."""
        return await self._request("POST", "/api/v1/invoices", json=_invoice_body(body), auth=True)

    async def list_invoices(self, *, asset: str | None = None, fiat: str | None = None, ids: Sequence[str] | None = None, status: str | None = None, cursor: str | None = None, limit: int | None = None) -> dto.InvoiceListResponseDto:
        """GET /api/v1/invoices / Запрос Pay API."""
        return await self._request("GET", "/api/v1/invoices", params=_query(asset=asset, fiat=fiat, ids=_query_strings(ids, "ids"), status=status, cursor=cursor, limit=limit), auth=True)

    async def get_invoice(self, *, invoice_id: str | None = None, client_invoice_id: str | None = None) -> dto.InvoiceDto:
        """GET /api/v1/invoice / Запрос Pay API."""
        _require_id(invoice_id, client_invoice_id)
        return await self._request("GET", "/api/v1/invoice", params=_query(invoiceId=invoice_id, clientInvoiceId=client_invoice_id), auth=True)

    async def delete_invoice(self, *, invoice_id: str | None = None, client_invoice_id: str | None = None) -> None:
        """DELETE /api/v1/invoice / Запрос Pay API."""
        _require_id(invoice_id, client_invoice_id)
        return await self._request("DELETE", "/api/v1/invoice", params=_query(invoiceId=invoice_id, clientInvoiceId=client_invoice_id), auth=True)

    async def list_invoice_payments(self, *, invoice_id: str | None = None, client_invoice_id: str | None = None, cursor: str | None = None, limit: int | None = None) -> dto.InvoicePaymentListResponseDto:
        """GET /api/v1/invoice/payments / Запрос Pay API."""
        _require_id(invoice_id, client_invoice_id)
        return await self._request("GET", "/api/v1/invoice/payments", params=_query(invoiceId=invoice_id, clientInvoiceId=client_invoice_id, cursor=cursor, limit=limit), auth=True)

    async def create_cheque(self, body: dto.ChequeCreateRequestDto) -> dto.ChequeResponseDto:
        """POST /api/v1/cheques / Запрос Pay API. Deprecated Current API / Устаревший метод Current API. Опасные повторы исключены: используйте стабильный client ID."""
        return await self._request("POST", "/api/v1/cheques", json=_body(body, required=("asset", "amount"), legacy_cheque=True), auth=True)

    async def list_cheques(self, *, from_date: str | None = None, to_date: str | None = None, target_type: str | None = None, target: str | None = None, state: str | None = None, cursor: str | None = None, limit: int | None = None) -> dto.ChequeListResponseDto:
        """GET /api/v1/cheques / Запрос Pay API. Deprecated Current API / Устаревший метод Current API."""
        _validate_target_pair(target_type, target, legacy=True, optional=True)
        return await self._request("GET", "/api/v1/cheques", params=_query(fromDate=from_date, toDate=to_date, targetType=target_type, target=target, state=state, cursor=cursor, limit=limit), auth=True)

    async def update_cheque(self, body: dto.ChequeUpdateRequestDto, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> dto.ChequeResponseDto:
        """PUT /api/v1/cheques / Запрос Pay API. Deprecated Current API / Устаревший метод Current API."""
        _require_id(cheque_id, client_cheque_id)
        return await self._request("PUT", "/api/v1/cheques", params=_query(chequeId=cheque_id, clientChequeId=client_cheque_id), json=_body(body), auth=True)

    async def delete_cheque(self, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> None:
        """DELETE /api/v1/cheques / Запрос Pay API. Deprecated Current API / Устаревший метод Current API."""
        _require_id(cheque_id, client_cheque_id)
        return await self._request("DELETE", "/api/v1/cheques", params=_query(chequeId=cheque_id, clientChequeId=client_cheque_id), auth=True)

    async def get_cheque(self, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> dto.ChequeResponseDto:
        """GET /api/v1/cheque / Запрос Pay API. Deprecated Current API / Устаревший метод Current API."""
        _require_id(cheque_id, client_cheque_id)
        return await self._request("GET", "/api/v1/cheque", params=_query(chequeId=cheque_id, clientChequeId=client_cheque_id), auth=True)

    async def create_personal_cheque(self, body: dto.PersonalChequeCreateRequestDto) -> dto.PersonalChequeResponseDto:
        """POST /api/v1/personal-cheques / Запрос Pay API. Опасные повторы исключены: используйте стабильный client ID."""
        return await self._request("POST", "/api/v1/personal-cheques", json=_body(body, required=("asset", "amount", "targetType", "target"), telegram_target=True), auth=True)

    async def list_personal_cheques(self, *, from_date: str | None = None, to_date: str | None = None, target_type: str | None = None, target: str | None = None, state: str | None = None, cursor: str | None = None, limit: int | None = None) -> dto.PersonalChequeListResponseDto:
        """GET /api/v1/personal-cheques / Запрос Pay API."""
        _validate_target_pair(target_type, target, optional=True)
        return await self._request("GET", "/api/v1/personal-cheques", params=_query(fromDate=from_date, toDate=to_date, targetType=target_type, target=target, state=state, cursor=cursor, limit=limit), auth=True)

    async def update_personal_cheque(self, body: dto.ChequeUpdateRequestDto, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> dto.PersonalChequeResponseDto:
        """PUT /api/v1/personal-cheques / Запрос Pay API."""
        _require_id(cheque_id, client_cheque_id)
        return await self._request("PUT", "/api/v1/personal-cheques", params=_query(chequeId=cheque_id, clientChequeId=client_cheque_id), json=_body(body), auth=True)

    async def delete_personal_cheque(self, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> None:
        """DELETE /api/v1/personal-cheques / Запрос Pay API."""
        _require_id(cheque_id, client_cheque_id)
        return await self._request("DELETE", "/api/v1/personal-cheques", params=_query(chequeId=cheque_id, clientChequeId=client_cheque_id), auth=True)

    async def get_personal_cheque(self, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> dto.PersonalChequeResponseDto:
        """GET /api/v1/personal-cheque / Запрос Pay API."""
        _require_id(cheque_id, client_cheque_id)
        return await self._request("GET", "/api/v1/personal-cheque", params=_query(chequeId=cheque_id, clientChequeId=client_cheque_id), auth=True)

    async def create_multi_cheque(self, body: dto.MultiChequeCreateRequestDto) -> dto.MultiChequeResponseDto:
        """POST /api/v1/multi-cheques / Запрос Pay API. Опасные повторы исключены: используйте стабильный client ID."""
        return await self._request("POST", "/api/v1/multi-cheques", json=_body(body, required=("asset", "amountPerUser", "users"), multi_cheque=True), auth=True)

    async def list_multi_cheques(self, *, from_date: str | None = None, to_date: str | None = None, state: str | None = None, cursor: str | None = None, limit: int | None = None) -> dto.MultiChequeListResponseDto:
        """GET /api/v1/multi-cheques / Запрос Pay API."""
        return await self._request("GET", "/api/v1/multi-cheques", params=_query(fromDate=from_date, toDate=to_date, state=state, cursor=cursor, limit=limit), auth=True)

    async def update_multi_cheque(self, body: dto.MultiChequeUpdateRequestDto, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> dto.MultiChequeResponseDto:
        """PUT /api/v1/multi-cheques / Запрос Pay API."""
        _require_id(cheque_id, client_cheque_id)
        return await self._request("PUT", "/api/v1/multi-cheques", params=_query(chequeId=cheque_id, clientChequeId=client_cheque_id), json=_body(body), auth=True)

    async def delete_multi_cheque(self, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> None:
        """DELETE /api/v1/multi-cheques / Запрос Pay API."""
        _require_id(cheque_id, client_cheque_id)
        return await self._request("DELETE", "/api/v1/multi-cheques", params=_query(chequeId=cheque_id, clientChequeId=client_cheque_id), auth=True)

    async def get_multi_cheque(self, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> dto.MultiChequeResponseDto:
        """GET /api/v1/multi-cheque / Запрос Pay API."""
        _require_id(cheque_id, client_cheque_id)
        return await self._request("GET", "/api/v1/multi-cheque", params=_query(chequeId=cheque_id, clientChequeId=client_cheque_id), auth=True)

    async def create_payout(self, body: dto.AppPayoutCreateRequestDto) -> dto.AppPayoutResponseDto:
        """POST /api/v1/payouts / Запрос Pay API. Опасные повторы исключены: используйте стабильный client ID."""
        return await self._request("POST", "/api/v1/payouts", json=_body(body, required=("target", "targetType", "asset", "amount"), telegram_target=True), auth=True)

    async def list_payouts(self, *, from_date: str | None = None, to_date: str | None = None, cursor: str | None = None, limit: int | None = None) -> dto.AppPayoutListResponseDto:
        """GET /api/v1/payouts / Запрос Pay API."""
        return await self._request("GET", "/api/v1/payouts", params=_query(fromDate=from_date, toDate=to_date, cursor=cursor, limit=limit), auth=True)

    async def get_payout(self, *, payout_id: str | None = None, client_payout_id: str | None = None) -> dto.AppPayoutResponseDto:
        """GET /api/v1/payout / Запрос Pay API."""
        _require_id(payout_id, client_payout_id)
        return await self._request("GET", "/api/v1/payout", params=_query(payoutId=payout_id, clientPayoutId=client_payout_id), auth=True)

    async def create_withdrawal(self, body: dto.WithdrawalCreateRequestDto) -> dto.WithdrawalResponseDto:
        """POST /api/v1/withdrawals / Запрос Pay API. Опасные повторы исключены: используйте стабильный client ID."""
        return await self._request("POST", "/api/v1/withdrawals", json=_body(body, required=("clientWithdrawalId", "network", "address", "asset", "amount")), auth=True)

    async def list_withdrawals(self, *, from_date: str | None = None, to_date: str | None = None, status: str | None = None, cursor: str | None = None, limit: int | None = None) -> dto.WithdrawalListResponseDto:
        """GET /api/v1/withdrawals / Запрос Pay API."""
        return await self._request("GET", "/api/v1/withdrawals", params=_query(fromDate=from_date, toDate=to_date, status=status, cursor=cursor, limit=limit), auth=True)

    async def get_withdrawal(self, *, withdrawal_id: str | None = None, client_withdrawal_id: str | None = None) -> dto.WithdrawalResponseDto:
        """GET /api/v1/withdrawal / Запрос Pay API."""
        _require_id(withdrawal_id, client_withdrawal_id)
        return await self._request("GET", "/api/v1/withdrawal", params=_query(withdrawalId=withdrawal_id, clientWithdrawalId=client_withdrawal_id), auth=True)

    async def get_withdrawal_quotas(self, *, network: str, asset: str) -> dto.WithdrawalQuotasResponseDto:
        """GET /api/v1/withdrawal-quotas / Запрос Pay API."""
        return await self._request("GET", "/api/v1/withdrawal-quotas", params=_query(network=network, asset=asset), auth=True)

    async def create_withdrawal_link(self, body: dto.WithdrawalLinkRequestDto) -> dto.WithdrawalLinkResponseDto:
        """POST /api/v1/withdrawal-link / Запрос Pay API. Опасные повторы исключены: используйте стабильный client ID."""
        return await self._request("POST", "/api/v1/withdrawal-link", json=_body(body, required=("network", "address", "asset", "amount")), auth=True)

    async def create_mass_payouts(self, body: dto.MassPayoutsCreateRequestDto) -> dto.MassPayoutsCreateResponseDto:
        """POST /api/v1/mass-payouts / Запрос Pay API. Опасные повторы исключены: используйте стабильный client ID."""
        return await self._request("POST", "/api/v1/mass-payouts", json=_body(body, required=("asset", "payouts"), mass_payout=True), auth=True)

    async def list_currencies(self, *, kind: str | None = None) -> list[dto.CurrencyResponseDto]:
        """GET /api/v1/currencies / Запрос Pay API."""
        return await self._request("GET", "/api/v1/currencies", params=_query(kind=kind), auth=False)

    async def get_rates(self, *, base: str | None = None, assets: Sequence[str] | None = None) -> list[dto.RateResponseDto]:
        """GET /api/v1/rates / Запрос Pay API."""
        return await self._request("GET", "/api/v1/rates", params=_query(base=base, assets=_query_strings(assets, "assets")), auth=False)

    async def create_invoice_payment_address(self, body: dto.InvoiceCreatePaymentAddressRequestDto, *, invoice_id: str | None = None, client_invoice_id: str | None = None) -> dto.InvoicePaymentAddressResponseDto:
        """POST /api/v1/invoices/payments/address / Запрос Pay API. Опасные повторы исключены: используйте стабильный client ID."""
        _require_id(invoice_id, client_invoice_id)
        return await self._request("POST", "/api/v1/invoices/payments/address", params=_query(invoiceId=invoice_id, clientInvoiceId=client_invoice_id), json=_body(body, required=("payNetwork",)), auth=True)

    async def create_swap(self, body: dto.SwapCreateRequestDto) -> dto.SwapResponseDto:
        """POST /api/v1/swap / Запрос Pay API. Опасные повторы исключены: используйте стабильный client ID."""
        return await self._request("POST", "/api/v1/swap", json=_body(body, required=("fromAsset", "toAsset", "clientOrderId"), swap=True), auth=True)

    async def estimate_swap(self, body: dto.SwapEstimateRequestDto) -> dto.SwapEstimateResponseDto:
        """POST /api/v1/swap/estimate / Запрос Pay API."""
        return await self._request("POST", "/api/v1/swap/estimate", json=_body(body, required=("fromAsset", "toAsset"), swap=True), auth=True)

    async def list_swaps(self, *, cursor: str | None = None, limit: int | None = None) -> dto.SwapListResponseDto:
        """GET /api/v1/swaps / Запрос Pay API."""
        return await self._request("GET", "/api/v1/swaps", params=_query(cursor=cursor, limit=limit), auth=True)

    async def get_swap_assets_in(self, *, asset_out: str | None = None) -> dto.SwapAssetsListResponseDto:
        """GET /api/v1/swap/assets-in / Запрос Pay API."""
        return await self._request("GET", "/api/v1/swap/assets-in", params=_query(assetOut=asset_out), auth=True)

    async def get_swap_assets_out(self, *, asset_in: str | None = None) -> dto.SwapAssetsListResponseDto:
        """GET /api/v1/swap/assets-out / Запрос Pay API."""
        return await self._request("GET", "/api/v1/swap/assets-out", params=_query(assetIn=asset_in), auth=True)

    async def get_swap_params(self, *, asset_in: str, asset_out: str) -> dto.SwapRouteResponseDto:
        """GET /api/v1/swap/params / Запрос Pay API."""
        return await self._request("GET", "/api/v1/swap/params", params=_query(assetIn=asset_in, assetOut=asset_out), auth=True)

    async def get_swap(self, id: str) -> dto.SwapResponseDto:
        """GET /api/v1/swap/{id} / Запрос Pay API."""
        return await self._request("GET", f"/api/v1/swap/{_path_id(id)}", auth=True)

