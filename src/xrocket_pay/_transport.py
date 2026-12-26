"""Shared HTTP transport / Общий HTTP-транспорт.

The host is selected only from the documented Pay environment. The caller
receives the original JSON structure; monetary strings are not coerced.
Хост выбирается из официальных окружений. Строки денежных сумм сохраняются.
"""
from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timezone
from decimal import Decimal
from email.utils import parsedate_to_datetime
from fractions import Fraction
import json as jsonlib
import logging
import math
import random
import re
import time
from typing import Any, Literal, Self, TypedDict

import httpx

from .errors import APIError, AuthenticationError, ProtocolError, TransportError


Environment = Literal["testnet", "production"]
_BASE_URLS = {
    "testnet": "https://pay.api.testnet.xrocket.exchange",
    "production": "https://pay.api.xrocket.exchange",
}
_PUBLIC_ROUTES = frozenset({
    ("GET", "/health"), ("GET", "/api/v1/currencies"), ("GET", "/api/v1/rates"),
})
_SEGMENT = re.compile(r"[A-Za-z0-9._~-]+\Z", re.ASCII)
_TOKEN = re.compile(r"[!-~]+\Z", re.ASCII)
_RETRY_NETWORK = (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError)
_MAX_RETRY_DELAY = 30.0
_DEFAULT_RESPONSE_BYTES = 8 * 1024 * 1024
_MAX_RESPONSE_BYTES = 128 * 1024 * 1024

_LOG = logging.getLogger("xrocket_pay")
# Log only fixed documented paths, never arbitrary IDs or path/query values.
# В логах только известные пути; неизвестные значения маскируются.
_LOG_STATIC_PATHS = frozenset({
    "/health", "/api/v1/app-info", "/api/v1/balances",
    "/api/v1/invoices", "/api/v1/invoice", "/api/v1/invoice/payments",
    "/api/v1/invoices/payments/address", "/api/v1/cheques", "/api/v1/cheque",
    "/api/v1/personal-cheques", "/api/v1/personal-cheque",
    "/api/v1/multi-cheques", "/api/v1/multi-cheque", "/api/v1/payouts",
    "/api/v1/payout", "/api/v1/mass-payouts", "/api/v1/withdrawals",
    "/api/v1/withdrawal", "/api/v1/withdrawal-quotas", "/api/v1/withdrawal-link",
    "/api/v1/currencies", "/api/v1/rates", "/api/v1/swap", "/api/v1/swap/estimate",
    "/api/v1/swaps", "/api/v1/swap/assets-in", "/api/v1/swap/assets-out",
    "/api/v1/swap/params",
})


def _log_endpoint(path: str) -> str:
    if path in _LOG_STATIC_PATHS:
        return path
    if path.startswith("/api/v1/swap/") and path.count("/") == 4:
        return "/api/v1/swap/{id}"
    return "/api/v1/<redacted>"


_DEPRECATED_CHEQUE_ROUTES = frozenset({
    ("POST", "/api/v1/cheques"), ("GET", "/api/v1/cheques"),
    ("GET", "/api/v1/cheque"), ("PUT", "/api/v1/cheques"),
    ("DELETE", "/api/v1/cheques"),
})
_DEPRECATION_GUIDE = "https://docs.xrocket.exchange/api/pay/migration-cheques"


def _deprecation_metadata(method: str, path: str, response: httpx.Response
                          ) -> tuple[int | None, int | None, str | None]:
    """Only parse documented legacy-cheque headers; never emit raw headers."""
    if (method, path) not in _DEPRECATED_CHEQUE_ROUTES:
        return None, None, None
    deprecated_at = sunset_at = None
    raw = response.headers.get("Deprecation", "").strip()
    if re.fullmatch(r"@[0-9]{1,12}", raw, re.ASCII):
        deprecated_at = int(raw[1:])
    if method == "POST":
        sunset = response.headers.get("Sunset", "")
        if 0 < len(sunset) <= 64 and sunset.isascii():
            try:
                dt = parsedate_to_datetime(sunset)
                if dt.tzinfo is not None and dt.utcoffset() is not None:
                    stamp = int(dt.timestamp())
                    if 0 <= stamp <= 253402300799:
                        sunset_at = stamp
            except (TypeError, ValueError, OverflowError, OSError):
                pass
    link = response.headers.get("Link", "").strip()
    guide = _DEPRECATION_GUIDE if link == f'<{_DEPRECATION_GUIDE}>; rel="deprecation"' else None
    # Sunset is a published date, not permission to stop processing requests.
    # Sunset — дата из документации, а не автоматическое отключение операции.
    return deprecated_at, sunset_at, guide


def _log_attempt(method: str, path: str, started_ns: int | None, *,
                 status: int | None, attempt: int, retry: bool,
                 error_category: str | None, ambiguous: bool,
                 deprecation: tuple[int | None, int | None, str | None]) -> None:
    if started_ns is None:
        return
    try:
        # Only known categories and numeric metadata; no raw exceptions.
        # Никаких заголовков, параметров, тел или текста исключений.
        _LOG.debug("xRocket HTTP attempt", extra={
            "method": method, "endpoint": _log_endpoint(path),
            "status": status, "attempt": attempt, "retry": retry,
            "duration_ms": (time.perf_counter_ns() - started_ns) / 1_000_000,
            "error_category": error_category, "ambiguous": ambiguous,
            "deprecated_at_unix": deprecation[0], "sunset_at_unix": deprecation[1],
            "deprecation_guide": deprecation[2],
        })
    except Exception:
        # An application logging handler must not change a payment outcome.
        # Сбой обработчика логов приложения не меняет результат операции.
        pass

# Current Pay API v1.0.0, official OpenAPI response types; all other
# documented operations return top-level objects. / Форматы ответа Current.
_ARRAY_RESPONSE_ROUTES = frozenset({
    ("GET", "/api/v1/currencies"), ("GET", "/api/v1/rates"),
})
_VOID_RESPONSE_ROUTES = frozenset({
    ("DELETE", "/api/v1/invoice"), ("DELETE", "/api/v1/cheques"),
    ("DELETE", "/api/v1/personal-cheques"), ("DELETE", "/api/v1/multi-cheques"),
})
# Documented resource lookups use provider ID precedence when both selectors are present.
# Не сопоставляем необязательный client ID вопреки приоритету provider ID.
_RESOURCE_LOOKUP_ROUTES = {
    ("GET", "/api/v1/invoice"): ("invoiceId", "id", "clientInvoiceId"),
    ("GET", "/api/v1/cheque"): ("chequeId", "chequeId", "clientChequeId"),
    ("GET", "/api/v1/personal-cheque"): ("chequeId", "chequeId", "clientChequeId"),
    ("GET", "/api/v1/multi-cheque"): ("chequeId", "chequeId", "clientChequeId"),
    ("GET", "/api/v1/payout"): ("payoutId", "payoutId", "clientPayoutId"),
    ("GET", "/api/v1/withdrawal"): ("withdrawalId", "withdrawalId", "clientWithdrawalId"),
    ("PUT", "/api/v1/cheques"): ("chequeId", "chequeId", "clientChequeId"),
    ("PUT", "/api/v1/personal-cheques"): ("chequeId", "chequeId", "clientChequeId"),
    ("PUT", "/api/v1/multi-cheques"): ("chequeId", "chequeId", "clientChequeId"),
}


def _is_write(method: str, path: str) -> bool:
    # Estimate is the documented non-mutating POST; do not imply a financial write.
    return method != "GET" and (method, path) != ("POST", "/api/v1/swap/estimate")



def _validate_config(token: str | None, environment: Environment,
                     timeout: float, max_read_retries: int, max_response_bytes: int) -> str:
    if environment not in _BASE_URLS:
        raise ValueError("environment must be testnet or production")
    if token is not None and (not isinstance(token, str) or not _TOKEN.fullmatch(token)):
        raise ValueError("token must contain nonempty printable ASCII without whitespace")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise ValueError("timeout must be a positive finite number")
    try:
        valid_timeout = timeout > 0 and math.isfinite(timeout)
    except OverflowError:
        valid_timeout = False
    if not valid_timeout:
        raise ValueError("timeout must be a positive finite number")
    if type(max_read_retries) is not int or not 0 <= max_read_retries <= 8:
        raise ValueError("max_read_retries must be an integer from 0 to 8")
    if type(max_response_bytes) is not int or not 1 <= max_response_bytes <= _MAX_RESPONSE_BYTES:
        raise ValueError("max_response_bytes must be an integer from 1 to 134217728")
    return _BASE_URLS[environment]


# Exact raw SDK method names from the bundled Current Pay manifest.
# Таблица публичных методов; тесты сверяют её с манифестом.
_OPERATION_TIMEOUT_ROUTES = {
    "health": ("GET", "/health"),
    "get_app_info": ("GET", "/api/v1/app-info"),
    "get_balances": ("GET", "/api/v1/balances"),
    "create_invoice": ("POST", "/api/v1/invoices"),
    "list_invoices": ("GET", "/api/v1/invoices"),
    "get_invoice": ("GET", "/api/v1/invoice"),
    "delete_invoice": ("DELETE", "/api/v1/invoice"),
    "list_invoice_payments": ("GET", "/api/v1/invoice/payments"),
    "create_cheque": ("POST", "/api/v1/cheques"),
    "list_cheques": ("GET", "/api/v1/cheques"),
    "update_cheque": ("PUT", "/api/v1/cheques"),
    "delete_cheque": ("DELETE", "/api/v1/cheques"),
    "get_cheque": ("GET", "/api/v1/cheque"),
    "create_personal_cheque": ("POST", "/api/v1/personal-cheques"),
    "list_personal_cheques": ("GET", "/api/v1/personal-cheques"),
    "update_personal_cheque": ("PUT", "/api/v1/personal-cheques"),
    "delete_personal_cheque": ("DELETE", "/api/v1/personal-cheques"),
    "get_personal_cheque": ("GET", "/api/v1/personal-cheque"),
    "create_multi_cheque": ("POST", "/api/v1/multi-cheques"),
    "list_multi_cheques": ("GET", "/api/v1/multi-cheques"),
    "update_multi_cheque": ("PUT", "/api/v1/multi-cheques"),
    "delete_multi_cheque": ("DELETE", "/api/v1/multi-cheques"),
    "get_multi_cheque": ("GET", "/api/v1/multi-cheque"),
    "create_payout": ("POST", "/api/v1/payouts"),
    "list_payouts": ("GET", "/api/v1/payouts"),
    "get_payout": ("GET", "/api/v1/payout"),
    "create_withdrawal": ("POST", "/api/v1/withdrawals"),
    "list_withdrawals": ("GET", "/api/v1/withdrawals"),
    "get_withdrawal": ("GET", "/api/v1/withdrawal"),
    "get_withdrawal_quotas": ("GET", "/api/v1/withdrawal-quotas"),
    "create_withdrawal_link": ("POST", "/api/v1/withdrawal-link"),
    "create_mass_payouts": ("POST", "/api/v1/mass-payouts"),
    "list_currencies": ("GET", "/api/v1/currencies"),
    "get_rates": ("GET", "/api/v1/rates"),
    "create_invoice_payment_address": ("POST", "/api/v1/invoices/payments/address"),
    "create_swap": ("POST", "/api/v1/swap"),
    "estimate_swap": ("POST", "/api/v1/swap/estimate"),
    "list_swaps": ("GET", "/api/v1/swaps"),
    "get_swap_assets_in": ("GET", "/api/v1/swap/assets-in"),
    "get_swap_assets_out": ("GET", "/api/v1/swap/assets-out"),
    "get_swap_params": ("GET", "/api/v1/swap/params"),
    "get_swap": ("GET", "/api/v1/swap/{id}"),
}
_DOCUMENTED_TIMEOUT_ROUTES = frozenset(_OPERATION_TIMEOUT_ROUTES.values())


def _validate_operation_timeouts(settings: Mapping[str, float] | None) -> dict[str, float] | None:
    """Copy known per-operation timeout overrides; no user input in errors."""
    if settings is None:
        return None
    if not isinstance(settings, Mapping) or len(settings) > len(_OPERATION_TIMEOUT_ROUTES):
        raise ValueError("operation_timeouts must be a mapping of documented method names")
    result: dict[str, float] = {}
    for key, value in settings.items():
        if type(key) is not str or key not in _OPERATION_TIMEOUT_ROUTES:
            raise ValueError("unknown operation_timeouts method")
        if type(value) not in (int, float):
            raise ValueError("operation timeout must be a positive finite number")
        try:
            number = float(value)
        except OverflowError:
            raise ValueError("operation timeout must be a positive finite number") from None
        if not math.isfinite(number) or number <= 0:
            raise ValueError("operation timeout must be a positive finite number")
        result[key] = number
    return result


def _operation_timeout_routes(settings: Mapping[str, float] | None) -> dict[tuple[str, str], float]:
    return {_OPERATION_TIMEOUT_ROUTES[key]: value
            for key, value in (_validate_operation_timeouts(settings) or {}).items()}


class _TimeoutOptions(TypedDict, total=False):
    timeout: float


def _request_timeout_options(overrides: Mapping[tuple[str, str], float],
                             method: str, path: str) -> _TimeoutOptions:
    if not overrides:
        return {}
    route = (method, path)
    # Match fixed routes first; dynamic swap ID must not shadow GET swap params/assets.
    # Статические маршруты имеют приоритет перед параметризованным ID.
    if (route not in _DOCUMENTED_TIMEOUT_ROUTES and method == "GET"
            and path.startswith("/api/v1/swap/") and path.count("/") == 4):
        route = ("GET", "/api/v1/swap/{id}")
    timeout = overrides.get(route)
    # No override: preserve HTTPX client's original timeout behavior.
    return {} if timeout is None else {"timeout": timeout}


def _validate_route(method: str, path: str) -> str:
    """Use only canonical relative API paths / Только относительные API-пути."""
    if not isinstance(method, str):
        raise ValueError("invalid HTTP method")
    method = method.upper()
    if method not in {"GET", "POST", "PUT", "DELETE"}:
        raise ValueError("invalid HTTP method")
    if not isinstance(path, str):
        raise ValueError("invalid API path")
    if path == "/health":
        if method != "GET":
            raise ValueError("invalid health method")
        return method
    if not path.startswith("/api/v1/"):
        raise ValueError("invalid API path")
    # Reject dot traversal, encoded separators, query/fragments, empty segments,
    # non-ASCII and direct URLs. / Отклоняем неоднозначные и чужие URL.
    for segment in path.split("/")[1:]:
        if not _SEGMENT.fullmatch(segment) or segment in (".", ".."):
            raise ValueError("invalid API path")
    return method


def _amount(value: Decimal) -> str:
    if not value.is_finite():
        raise ValueError("nonfinite Decimal is not supported")
    # Avoid huge exponent expansion; this limit far exceeds typical asset precision.
    # Не разворачиваем экстремально большие экспоненты в гигантские строки.
    parts = value.as_tuple()
    if not isinstance(parts.exponent, int) or len(parts.digits) + abs(parts.exponent) > 8192:
        raise ValueError("Decimal representation is too long")
    return format(value, "f")


def _normalize(value: Any) -> Any:
    """Convert Decimal exactly, permit finite JSON numbers / Точный Decimal."""
    if isinstance(value, Decimal):
        return _amount(value)
    if isinstance(value, float):
        # Monetary fields are validated by endpoint methods. Arbitrary JSON
        # metadata can legitimately contain finite binary floating-point numbers.
        # Денежные поля проверяют методы API; метаданные могут содержать float.
        if not math.isfinite(value):
            raise ValueError("nonfinite float is not supported")
        return value
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, Mapping):
        if not all(isinstance(key, str) for key in value):
            raise ValueError("JSON object keys must be strings")
        return {key: _normalize(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normalize(item) for item in value]
    raise ValueError("unsupported request value type")


def _query(params: Any) -> list[tuple[str, Any]] | None:
    if params is None:
        return None
    pairs: Iterable[Any]
    if isinstance(params, httpx.QueryParams):
        pairs = params.multi_items()
    elif isinstance(params, Mapping):
        pairs = params.items()
    elif isinstance(params, Sequence) and not isinstance(params, (str, bytes)):
        pairs = params
    else:
        raise ValueError("query parameters must be a mapping or sequence of pairs")
    result = []
    for pair in pairs:
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            raise ValueError("invalid query parameter")
        key, value = pair
        if not isinstance(key, str):
            raise ValueError("query parameter names must be strings")
        values = value if isinstance(value, (tuple, list)) else (value,)
        for item in values:
            if item is None:
                continue
            normalized = _normalize(item)
            if isinstance(normalized, (dict, list)):
                raise ValueError("query parameter values must be scalar")
            result.append((key, normalized))
    return result


def _prepare(method: str, path: str, token: str | None, auth: bool,
             params: Any, json: Any) -> tuple[str, dict[str, str], Any, Any]:
    method = _validate_route(method, path)
    # Public GETs never inherit Authorization, even if auth defaults to True.
    # Публичные GET не получают токен даже при auth=True.
    # Request identity encoding and reject compressed responses: no decompression
    # bomb can allocate before the stream-size guard. / Запрет распаковки.
    headers = {"Accept": "application/json", "Accept-Encoding": "identity"}
    if (method, path) not in _PUBLIC_ROUTES:
        if not auth or token is None:
            raise AuthenticationError("xRocket authentication required")
        headers["Authorization"] = "Bearer " + token
    try:
        query = _query(params)
        body = _normalize(json)
    except RecursionError:
        pass
    else:
        return method, headers, query, body
    raise ValueError("request contains cyclic or excessively nested values")


def _retry_after(response: httpx.Response) -> float | None:
    """Parse delta seconds or HTTP-date / Разбор Retry-After."""
    raw = response.headers.get("Retry-After")
    if raw is None:
        return None
    raw = raw.strip()
    try:
        if re.fullmatch(r"[0-9]+", raw, flags=re.ASCII):
            # Handle arbitrarily large delays without integer/float overflow.
            # Большие задержки приводят к остановке ретраев.
            if len(raw.lstrip("0")) > 12:
                return math.inf
            return float(int(raw.lstrip("0") or "0"))
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.0, (dt - datetime.now(timezone.utc)).total_seconds())
    except (ValueError, TypeError, OverflowError):
        return None


def _delay(retry_index: int, response: httpx.Response | None = None) -> float | None:
    delay = min(_MAX_RETRY_DELAY, 0.25 * 2 ** retry_index + random.uniform(0.0, 0.25))
    if response is not None:
        server_delay = _retry_after(response)
        if server_delay is not None:
            if server_delay > _MAX_RETRY_DELAY:
                return None
            delay = max(delay, server_delay)
    return delay


def _is_retryable_status(response: httpx.Response) -> bool:
    return response.status_code == 429 or 500 <= response.status_code <= 599


def _response_guard(response: httpx.Response, limit: int) -> str | None:
    # Respect only identity encoding. Raw network bytes are then decoded bytes.
    # При identity размер сетевых байтов равен размеру исходного JSON.
    encoding = response.headers.get("Content-Encoding", "").strip().lower()
    if encoding and any(part.strip() != "identity" for part in encoding.split(",")):
        return "unexpected compressed response"
    length = response.headers.get("Content-Length", "").strip()
    if re.fullmatch(r"[0-9]+", length, flags=re.ASCII):
        digits = length.lstrip("0") or "0"
        if len(digits) > 12 or int(digits) > limit:
            return "response size limit exceeded"
    return None


def _read_sync(response: httpx.Response, limit: int) -> tuple[bytes | bytearray, str | None]:
    if 300 <= response.status_code <= 399:
        return b"", None
    reason = _response_guard(response, limit)
    if reason is not None:
        return b"", reason
    # Custom/mock transports may already have populated content. Production
    # streams are consumed incrementally. / Заглушки могут вернуть готовое тело.
    if response.is_stream_consumed:
        content = response.content
        if len(content) > limit:
            return b"", "response size limit exceeded"
        return content, None
    body = bytearray()
    for chunk in response.iter_raw(chunk_size=min(65536, limit + 1)):
        if len(chunk) > limit - len(body):
            return b"", "response size limit exceeded"
        body.extend(chunk)
    return body, None


async def _read_async(response: httpx.Response, limit: int) -> tuple[bytes | bytearray, str | None]:
    if 300 <= response.status_code <= 399:
        return b"", None
    reason = _response_guard(response, limit)
    if reason is not None:
        return b"", reason
    if response.is_stream_consumed:
        content = response.content
        if len(content) > limit:
            return b"", "response size limit exceeded"
        return content, None
    body = bytearray()
    async for chunk in response.aiter_raw(chunk_size=min(65536, limit + 1)):
        if len(chunk) > limit - len(body):
            return b"", "response size limit exceeded"
        body.extend(chunk)
    return body, None


def _finite_json_float(raw: str) -> float:
    value = float(raw)
    if not math.isfinite(value):
        raise ValueError("nonfinite JSON value")
    return value


def _reject_json_constant(_: str) -> Any:
    raise ValueError("invalid JSON numeric constant")


def _unique_json_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject ambiguous objects, including nested data / Отклонить неоднозначные ключи."""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key in REST JSON")
        result[key] = value
    return result


def _parse_json(body: bytes | bytearray) -> tuple[Any, bool]:
    try:
        data = jsonlib.loads(body, parse_float=_finite_json_float,
                             parse_constant=_reject_json_constant,
                             object_pairs_hook=_unique_json_pairs)
    except (ValueError, RecursionError):
        # Do not expose JSONDecodeError.doc or its context. / Не выдаём исходник.
        return None, False
    return data, True


def _has_identifiers(data: Any, fields: tuple[str, ...]) -> bool:
    return isinstance(data, Mapping) and all(
        isinstance(data.get(field), str) and bool(data[field].strip())
        for field in fields
    )


_PAYOUT_AMOUNT = re.compile(r"-?[0-9]+(?:\.[0-9]+)?", re.ASCII)


def _batch_amount(value: Any) -> Decimal | None:
    # Amounts on both sides of the REST boundary are bounded decimal strings.
    # Не сравниваем деньги через float и не округляем значения сервера.
    if not isinstance(value, str) or len(value) > 8192 or not _PAYOUT_AMOUNT.fullmatch(value):
        return None
    amount = Decimal(value)
    return amount if amount >= 0 else None


def _valid_mass_payout(data: Mapping, request_body: Any) -> bool:
    # Each input requires one outcome, even if the operation partially failed.
    # Каждой исходной выплате соответствует один результат, даже при частичном отказе.
    if not _has_identifiers(request_body, ("asset",)):
        return False
    asset = request_body["asset"]
    requested = request_body.get("payouts")
    success, errors = data.get("successPayouts"), data.get("errorPayouts")
    if (not isinstance(requested, list) or not 1 <= len(requested) <= 500
            or not isinstance(success, list) or not isinstance(errors, list)):
        return False
    if len(success) + len(errors) != len(requested):
        return False

    # Merchant IDs correlate responses without assuming their order.
    # Идентификаторы продавца связывают результаты независимо от порядка.
    known: dict[str, int] = {}
    remaining: dict[int, tuple[str, Decimal]] = {}
    for i, item in enumerate(requested):
        if not _has_identifiers(item, ("target", "targetType")) or item["targetType"] != "telegram_user_id":
            return False
        amount = _batch_amount(item.get("amount"))
        if amount is None:
            return False
        remaining[i] = (item["target"], amount)
        identifier = item.get("clientPayoutId")
        if isinstance(identifier, str) and identifier.strip():
            if identifier in known:
                return False
            known[identifier] = i

    provider_ids: set[str] = set()
    unmatched_targets: list[tuple[str, Decimal]] = []
    unmatched_opaque: list[Decimal] = []
    for group, is_error in ((success, False), (errors, True)):
        for item in group:
            if is_error:
                if not _has_identifiers(item, ("target", "targetType", "amount")):
                    return False
                # ErrorPayoutResponseDto echoes the original Telegram target.
                # Ошибка возвращает исходный Telegram ID, а не ID xRocket.
                if item["targetType"] != "telegram_user_id":
                    return False
                reason = item.get("reason")
                if not isinstance(reason, Mapping) or not _has_identifiers(reason, ("type", "title", "kind")):
                    return False
                if not isinstance(reason.get("detail"), str) or not isinstance(reason.get("instance"), str):
                    return False
                if type(reason.get("status")) not in (int, float):
                    return False
            else:
                if not _has_identifiers(item, ("payoutId", "status", "target", "targetType", "asset", "amount")):
                    return False
                # Current schemas allow either an echoed Telegram target or an opaque xRocket ID.
                # Telegram ID сверяем с исходным, внутренний xRocket ID не угадываем.
                if item["targetType"] not in ("telegram_user_id", "user_id") or item["asset"] != asset:
                    return False
                if item["payoutId"] in provider_ids:
                    return False
                provider_ids.add(item["payoutId"])

            amount = _batch_amount(item.get("amount"))
            if amount is None or (not is_error and amount == 0):
                return False

            identifier = item.get("clientPayoutId")
            if identifier is not None:
                if not isinstance(identifier, str) or not identifier.strip():
                    return False
                index = known.get(identifier)
                if index is None or index not in remaining:
                    return False
                expected_target, expected_amount = remaining.pop(index)
                if amount != expected_amount or (
                        item["targetType"] == "telegram_user_id" and item["target"] != expected_target):
                    return False
            elif item["targetType"] == "telegram_user_id":
                unmatched_targets.append((item["target"], amount))
            else:
                unmatched_opaque.append(amount)

    # Optional missing client IDs remain legal. Check one-to-one amount/target
    # feasibility, never infer a particular recipient from a resolved user ID.
    # Без clientPayoutId проверяем кратности сумм/ошибок, но не угадываем получателя.
    by_target_amount = Counter(remaining.values())
    by_amount = Counter(amount for _, amount in remaining.values())
    for target, amount in unmatched_targets:
        if by_target_amount[(target, amount)] <= 0:
            return False
        by_target_amount[(target, amount)] -= 1
        by_amount[amount] -= 1
    for amount in unmatched_opaque:
        if by_amount[amount] <= 0:
            return False
        by_amount[amount] -= 1

    # Status strings are preserved. A valid envelope is not proof of settlement.
    # Статусы сохраняем: корректный ответ не доказывает завершение выплаты.
    return not any(by_amount.values())


def _same_amount(data: Mapping, field: str, request_body: Mapping, request_field: str) -> bool:
    actual = _batch_amount(data.get(field))
    expected = _batch_amount(request_body.get(request_field))
    return actual is not None and actual > 0 and actual == expected


def _optional_client_id_matches(data: Mapping, request_body: Mapping, field: str) -> bool:
    # Optional or undocumented echo fields can be absent (withdrawals normally do not echo it).
    # Отсутствие необязательного ID допустимо; другой присланный ID — нет.
    value = data.get(field)
    return value is None or (
        isinstance(value, str) and bool(value.strip()) and value == request_body.get(field)
    )


def _valid_payout_response(data: Mapping, request_body: Any) -> bool:
    if (not _has_identifiers(data, ("payoutId", "status", "target", "targetType", "asset", "amount"))
            or not _has_identifiers(request_body, ("asset", "target", "targetType", "amount"))):
        return False
    # Telegram IDs are exact echoes; internal user IDs remain opaque.
    # Внутренний ID xRocket сравнивать с Telegram ID нельзя.
    return (request_body["targetType"] == "telegram_user_id"
            and (data["targetType"] == "user_id" or (
                data["targetType"] == "telegram_user_id" and data["target"] == request_body["target"]))
            and data["asset"] == request_body["asset"]
            and _same_amount(data, "amount", request_body, "amount")
            and _optional_client_id_matches(data, request_body, "clientPayoutId"))


def _valid_withdrawal_response(data: Mapping, request_body: Any) -> bool:
    if (not _has_identifiers(data, ("withdrawalId", "network", "address", "asset", "amount"))
            or not _has_identifiers(request_body, ("network", "address", "asset", "amount",
                                                  "clientWithdrawalId"))):
        return False
    # status and transaction hash may be absent from the creation response.
    # Не требуем досрочного статуса или хеша: создание не подтверждает завершение.
    if "status" in data and not _has_identifiers(data, ("status",)):
        return False
    return (all(data[field] == request_body[field] for field in ("network", "address", "asset"))
            and _same_amount(data, "amount", request_body, "amount")
            and _optional_client_id_matches(data, request_body, "clientWithdrawalId")
            and _echo_matches_if_present(data, request_body, "comment"))


_RATE_NUMBER = re.compile(r"[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]{1,5})?", re.ASCII)


def _valid_rate(value: object) -> bool:
    # Preserve the wire rate; scientific notation is valid if bounded and positive.
    # Научная запись курса допустима без разворачивания больших экспонент.
    if not isinstance(value, str) or len(value) > 8192 or not _RATE_NUMBER.fullmatch(value):
        return False
    rate = Decimal(value)
    parts = rate.as_tuple()
    return (isinstance(parts.exponent, int) and rate > 0
            and len(parts.digits) + abs(parts.exponent) <= 8192)


def _valid_swap_amounts(data: Mapping, request_body: Any) -> bool:
    if (not _has_identifiers(data, ("fromAsset", "toAsset", "fromAmount", "toAmount", "rate"))
            or not _has_identifiers(request_body, ("fromAsset", "toAsset"))):
        return False
    if not all(data[key] == request_body[key] for key in ("fromAsset", "toAsset")):
        return False
    for field in ("fromAmount", "toAmount"):
        amount = _batch_amount(data[field])
        if amount is None or amount <= 0:
            return False
    if not _valid_rate(data["rate"]):
        return False
    if (request_body.get("amount") is None) == (request_body.get("receiveAmount") is None):
        return False
    if request_body.get("amount") is not None:
        return _same_amount(data, "fromAmount", request_body, "amount")
    return _same_amount(data, "toAmount", request_body, "receiveAmount")


def _valid_swap_response(data: Mapping, request_body: Any) -> bool:
    return (_valid_swap_amounts(data, request_body)
            and _has_identifiers(data, ("id", "status", "clientOrderId"))
            and _has_identifiers(request_body, ("clientOrderId",))
            and data["clientOrderId"] == request_body["clientOrderId"])


def _echo_matches_if_present(data: Mapping, request_body: Mapping, field: str) -> bool:
    # Optional fields are not required to be returned by every representation.
    actual, expected = data.get(field), request_body.get(field)
    return actual is None or expected is None or (
        type(actual) is type(expected) and actual == expected
    )


def _valid_invoice_response(data: Mapping, request_body: Any) -> bool:
    if (not _has_identifiers(data, ("id", "status", "priceCurrency"))
            or not _has_identifiers(request_body, ("priceCurrency",))):
        return False
    fixed = request_body.get("priceAmount") is not None
    opened = request_body.get("minPayment") is not None
    if fixed == opened or data["priceCurrency"] != request_body["priceCurrency"]:
        return False
    amount_field, other_field = ("priceAmount", "minPayment") if fixed else ("minPayment", "priceAmount")
    actual, expected = _batch_amount(data.get(amount_field)), _batch_amount(request_body.get(amount_field))
    return (actual is not None and actual == expected and (not fixed or actual > 0)
            and data.get(other_field) is None
            and all(_echo_matches_if_present(data, request_body, field)
                    for field in ("clientInvoiceId", "payCurrencies", "payoutCurrency")))


def _valid_cheque_response(path: str, data: Mapping, request_body: Any) -> bool:
    if (not _has_identifiers(data, ("chequeId", "asset"))
            or not _has_identifiers(request_body, ("asset",))
            or data["asset"] != request_body["asset"]
            or not _echo_matches_if_present(data, request_body, "clientChequeId")):
        return False
    if path == "/api/v1/cheques":
        # Deprecated representation normally omits amount entirely.
        return data.get("amount") is None or _same_amount(data, "amount", request_body, "amount")
    if not _has_identifiers(data, ("state",)):
        return False
    if path == "/api/v1/personal-cheques":
        # Personal cheque response may omit optional target fields. If echoed,
        # the namespace and target must match the submitted Telegram recipient.
        return (_same_amount(data, "amount", request_body, "amount")
                and request_body.get("targetType") == "telegram_user_id"
                and _has_identifiers(request_body, ("target",))
                and _echo_matches_if_present(data, request_body, "targetType")
                and _echo_matches_if_present(data, request_body, "target"))
    count = data.get("users")
    total = _batch_amount(data.get("amount"))
    per_user = _batch_amount(data.get("amountPerUser"))
    # On a newly created multi-cheque the provider documents the full total.
    # Do not impose this relationship on GET or other historical representations.
    return (type(count) is int and count > 0 and count == request_body.get("users")
            and _same_amount(data, "amountPerUser", request_body, "amountPerUser")
            and total is not None and per_user is not None
            and Fraction(total) == Fraction(per_user) * count)


def _valid_invoice_address(data: Mapping, request_body: Any) -> bool:
    if (not _has_identifiers(data, ("address", "payCurrency", "payNetwork", "expiresAt"))
            or not _has_identifiers(request_body, ("payNetwork",))
            or data["payNetwork"] != request_body["payNetwork"]):
        return False
    # The request specifies network, not currency. Never invent an expected asset.
    stamp = data["expiresAt"]
    if len(stamp) > 64:
        return False
    try:
        if datetime.fromisoformat(stamp).utcoffset() is None:
            return False
    except (ValueError, TypeError, OverflowError):
        return False
    if "minAmount" in data and _batch_amount(data["minAmount"]) is None:
        return False
    return True


def _valid_lookup_response(route: tuple[str, str], data: Mapping,
                           query: list[tuple[str, Any]] | None) -> bool:
    provider_key, provider_field, client_key = _RESOURCE_LOOKUP_ROUTES[route]
    if not _has_identifiers(data, (provider_field,)):
        return False
    wanted = {key: value for key, value in (query or []) if key in (provider_key, client_key)}
    if provider_key in wanted:
        return data[provider_field] == wanted[provider_key]
    if client_key in wanted:
        # Some response DTOs, notably withdrawal, omit the merchant ID entirely.
        return _echo_matches_if_present(data, wanted, client_key)
    return True


def _valid_balances(data: Mapping) -> bool:
    rows = data.get("balances")
    if not isinstance(rows, list):
        return False
    return all(_has_identifiers(row, ("asset",)) and all(
        _batch_amount(row[k]) is not None for k in ("balance", "available", "holds") if k in row
    ) for row in rows)


def _valid_error_problem(data: Any, status: int) -> bool:
    # A stable documented problem type is the minimum usable evidence. Optional
    # details may be omitted, but a conflicting HTTP/body status is not evidence.
    if not isinstance(data, Mapping) or not isinstance(data.get("type"), str):
        return False
    if not re.fullmatch(r"/api/problems/[A-Za-z0-9._-]{1,256}", data["type"], re.ASCII):
        return False
    if "status" in data and (type(data["status"]) not in (int, float) or data["status"] != status):
        return False
    return all(isinstance(data[key], str) for key in ("title", "detail", "instance", "kind") if key in data)


def _valid_withdrawal_link(data: Mapping, environment: Environment) -> bool:
    # Current API always returns the mini-app confirmation link. It is opaque;
    # validating the origin does not verify its amount/address or execute it.
    # Ссылка — только переход для проверки и подтверждения самим пользователем.
    from .telegram import _action_link
    return _action_link(data, environment, mini=True) is not None


def _success_shape(method: str, path: str, status: int, data: Any, request_body: Any,
                   environment: Environment, query: list[tuple[str, Any]] | None) -> Any:
    """Reject malformed 2xx envelopes without rejecting new fields/statuses.

    Некорректный успешный ответ на запись не подтверждает её выполнение.
    """
    route = (method, path)
    valid = True
    if route in _VOID_RESPONSE_ROUTES:
        valid = data is None
    elif route in _ARRAY_RESPONSE_ROUTES:
        valid = isinstance(data, list)
    else:
        valid = isinstance(data, Mapping)
        if valid and route in _RESOURCE_LOOKUP_ROUTES:
            valid = _valid_lookup_response(route, data, query)
        elif valid and route == ("GET", "/api/v1/balances"):
            valid = _valid_balances(data)
        elif (valid and method == "GET" and path.startswith("/api/v1/swap/")
              and path.count("/") == 4 and path not in _LOG_STATIC_PATHS):
            valid = data.get("id") == path.rsplit("/", 1)[-1]
        elif valid and method == "POST":
            if path == "/api/v1/invoices":
                valid = _valid_invoice_response(data, request_body)
            elif path in ("/api/v1/cheques", "/api/v1/personal-cheques", "/api/v1/multi-cheques"):
                valid = _valid_cheque_response(path, data, request_body)
            elif path == "/api/v1/invoices/payments/address":
                valid = _valid_invoice_address(data, request_body)
            elif path == "/api/v1/swap/estimate":
                valid = _valid_swap_amounts(data, request_body)
            elif path == "/api/v1/mass-payouts":
                valid = _valid_mass_payout(data, request_body)
            elif path == "/api/v1/payouts":
                valid = _valid_payout_response(data, request_body)
            elif path == "/api/v1/withdrawals":
                valid = _valid_withdrawal_response(data, request_body)
            elif path == "/api/v1/swap":
                valid = _valid_swap_response(data, request_body)
            elif path == "/api/v1/withdrawal-link":
                valid = _valid_withdrawal_link(data, environment)
    if not valid:
        # A write may have succeeded even if its response is unexpected.
        # Не повторять запись автоматически; сначала сверить её состояние.
        raise ProtocolError(status_code=status, reason="unexpected success response shape",
                            ambiguous=_is_write(method, path))
    return data


def _decode(response: httpx.Response, method: str, path: str, token: str | None,
            received: tuple[bytes | bytearray, str | None], request_body: Any,
            environment: Environment, query: list[tuple[str, Any]] | None) -> Any:
    status = response.status_code
    is_write = _is_write(method, path)
    body, reason = received
    if 300 <= status <= 399:
        # Never pass an authenticated request to a redirect target.
        # Не следуем за перенаправлением с секретом.
        raise ProtocolError(status_code=status, reason="redirect refused", ambiguous=is_write)
    if 200 <= status <= 299:
        if reason is not None:
            raise ProtocolError(status_code=status, reason=reason, ambiguous=is_write)
        if not body:
            return _success_shape(method, path, status, None, request_body, environment, query)
        data, parsed = _parse_json(body)
        if not parsed:
            raise ProtocolError(status_code=status, reason="invalid JSON", ambiguous=is_write)
        return _success_shape(method, path, status, data, request_body, environment, query)
    data, parsed = _parse_json(body) if reason is None else (None, False)
    raise APIError(
        status_code=status,
        problem=data if isinstance(data, Mapping) else None,
        token=token,
        retry_after=_retry_after(response),
        ambiguous=is_write and (not parsed or not _valid_error_problem(data, status)
                                or status == 408 or 500 <= status <= 599),
    )


class SyncTransport:
    """Synchronous Pay HTTP transport / Синхронный транспорт Pay."""

    def __init__(self, token: str | None = None, *,
                 environment: Environment = "testnet", timeout: float = 30,
                 max_read_retries: int = 2,
                 max_response_bytes: int = _DEFAULT_RESPONSE_BYTES,
                 operation_timeouts: Mapping[str, float] | None = None,
                 transport: httpx.BaseTransport | None = None) -> None:
        base_url = _validate_config(token, environment, timeout, max_read_retries, max_response_bytes)
        self._operation_timeouts = _operation_timeout_routes(operation_timeouts)
        self._environment = environment
        self._token = token
        self._max_read_retries = max_read_retries
        self._max_response_bytes = max_response_bytes
        self._client = httpx.Client(
            base_url=base_url, timeout=timeout, verify=True,
            follow_redirects=False, trust_env=False, transport=transport,
        )

    @property
    def environment(self) -> Environment:
        """Selected immutable environment / Выбранное неизменяемое окружение."""
        return self._environment

    def _request(self, method: str, path: str, *, params: Any = None,
                 json: Any = None, auth: bool = True) -> Any:
        method, headers, params, json = _prepare(method, path, self._token, auth, params, json)
        read_retries = self._max_read_retries if method == "GET" else 0
        timeout_options = _request_timeout_options(self._operation_timeouts, method, path)
        for attempt in range(read_retries + 1):
            delay = None
            error: Exception | None = None
            started_ns = time.perf_counter_ns() if _LOG.isEnabledFor(logging.DEBUG) else None
            status = None
            category = None
            ambiguous = False
            deprecation: tuple[int | None, int | None, str | None] = (None, None, None)
            try:
                with self._client.stream(method, path, params=params, json=json,
                                         headers=headers, **timeout_options) as response:
                    status = response.status_code
                    if started_ns is not None:
                        try:
                            deprecation = _deprecation_metadata(method, path, response)
                        except Exception:
                            # Optional diagnostics must never change the request outcome.
                            # Ошибка диагностического разбора не влияет на операцию.
                            pass
                    if attempt < read_retries and _is_retryable_status(response):
                        delay = _delay(attempt, response)
                    if delay is not None:
                        category = "http_status"
                    if delay is None:
                        return _decode(response, method, path, self._token,
                                       _read_sync(response, self._max_response_bytes), json, self.environment, params)
                    # Close the retryable response before delaying.
                    # Закрываем ответ перед ожиданием повторного запроса.
            except httpx.RequestError as exc:
                category, ambiguous = "transport", _is_write(method, path)
                if attempt < read_retries and isinstance(exc, _RETRY_NETWORK):
                    delay = _delay(attempt)
                else:
                    error = TransportError(ambiguous=ambiguous)
            except (APIError, ProtocolError) as exc:
                category = "http_status" if isinstance(exc, APIError) else "protocol"
                ambiguous = exc.ambiguous
                raise
            except (ValueError, TypeError):
                category = "request_validation"
                error = ValueError("invalid HTTP request")
            except BaseException as exc:
                category = "cancelled" if isinstance(exc, asyncio.CancelledError) else "interrupted"
                ambiguous = _is_write(method, path)
                raise
            finally:
                _log_attempt(method, path, started_ns, status=status, attempt=attempt + 1,
                             retry=delay is not None and error is None
                             and category in ("transport", "http_status"),
                             error_category=category, ambiguous=ambiguous,
                             deprecation=deprecation)
            # Raise outside the except block: no hidden raw HTTPX request
            # (with Authorization) in exception.__context__.
            # Не сохраняем исходное исключение с заголовками в __context__.
            if error is not None:
                raise error
            if delay is not None:
                time.sleep(delay)
                continue
        raise AssertionError("unreachable retry loop")

    def close(self) -> None:
        """Release HTTP resources / Закрыть соединения."""
        self._client.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()


class AsyncTransport:
    """Asynchronous Pay HTTP transport / Асинхронный транспорт Pay."""

    def __init__(self, token: str | None = None, *,
                 environment: Environment = "testnet", timeout: float = 30,
                 max_read_retries: int = 2,
                 max_response_bytes: int = _DEFAULT_RESPONSE_BYTES,
                 operation_timeouts: Mapping[str, float] | None = None,
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
        base_url = _validate_config(token, environment, timeout, max_read_retries, max_response_bytes)
        self._operation_timeouts = _operation_timeout_routes(operation_timeouts)
        self._environment = environment
        self._token = token
        self._max_read_retries = max_read_retries
        self._max_response_bytes = max_response_bytes
        self._client = httpx.AsyncClient(
            base_url=base_url, timeout=timeout, verify=True,
            follow_redirects=False, trust_env=False, transport=transport,
        )

    @property
    def environment(self) -> Environment:
        """Selected immutable environment / Выбранное неизменяемое окружение."""
        return self._environment

    async def _request(self, method: str, path: str, *, params: Any = None,
                       json: Any = None, auth: bool = True) -> Any:
        method, headers, params, json = _prepare(method, path, self._token, auth, params, json)
        read_retries = self._max_read_retries if method == "GET" else 0
        timeout_options = _request_timeout_options(self._operation_timeouts, method, path)
        for attempt in range(read_retries + 1):
            delay = None
            error: Exception | None = None
            started_ns = time.perf_counter_ns() if _LOG.isEnabledFor(logging.DEBUG) else None
            status = None
            category = None
            ambiguous = False
            deprecation: tuple[int | None, int | None, str | None] = (None, None, None)
            try:
                async with self._client.stream(method, path, params=params, json=json,
                                               headers=headers, **timeout_options) as response:
                    status = response.status_code
                    if started_ns is not None:
                        try:
                            deprecation = _deprecation_metadata(method, path, response)
                        except Exception:
                            # Optional diagnostics must never change the request outcome.
                            # Ошибка диагностического разбора не влияет на операцию.
                            pass
                    if attempt < read_retries and _is_retryable_status(response):
                        delay = _delay(attempt, response)
                    if delay is not None:
                        category = "http_status"
                    if delay is None:
                        return _decode(response, method, path, self._token,
                                       await _read_async(response, self._max_response_bytes), json, self.environment, params)
            except httpx.RequestError as exc:
                category, ambiguous = "transport", _is_write(method, path)
                if attempt < read_retries and isinstance(exc, _RETRY_NETWORK):
                    delay = _delay(attempt)
                else:
                    error = TransportError(ambiguous=ambiguous)
            except (APIError, ProtocolError) as exc:
                category = "http_status" if isinstance(exc, APIError) else "protocol"
                ambiguous = exc.ambiguous
                raise
            except (ValueError, TypeError):
                category = "request_validation"
                error = ValueError("invalid HTTP request")
            except BaseException as exc:
                category = "cancelled" if isinstance(exc, asyncio.CancelledError) else "interrupted"
                ambiguous = _is_write(method, path)
                raise
            finally:
                _log_attempt(method, path, started_ns, status=status, attempt=attempt + 1,
                             retry=delay is not None and error is None
                             and category in ("transport", "http_status"),
                             error_category=category, ambiguous=ambiguous,
                             deprecation=deprecation)
            # Cancellation is not swallowed. Errors are raised after except.
            # Отмена asyncio не подавляется, ошибки поднимаются после except.
            if error is not None:
                raise error
            if delay is not None:
                await asyncio.sleep(delay)
                continue
        raise AssertionError("unreachable retry loop")

    async def aclose(self) -> None:
        """Release HTTP resources / Закрыть соединения."""
        await self._client.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.aclose()
