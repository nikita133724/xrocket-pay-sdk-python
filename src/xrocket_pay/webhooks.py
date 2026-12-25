"""Authenticated Current Pay API webhook parsing / Проверка webhook Pay API.

Official specification / Официальная спецификация:
https://docs.xrocket.exchange/api/pay/webhooks/signature
https://docs.xrocket.exchange/api/pay/webhooks/delivery
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
import hashlib
import hmac
import json
import math
import re
import time
from typing import Any, Literal


class WebhookVerificationError(ValueError):
    """Invalid or unauthenticated webhook / Некорректный или неподлинный webhook."""


_SIGNATURE_HEADERS = frozenset({"signature", "signature-version", "signature-timestamp"})
_HEX_SIGNATURE = re.compile(r"[0-9a-fA-F]{64}", flags=re.ASCII)
_TIMESTAMP = re.compile(r"[0-9]{1,20}", flags=re.ASCII)
DEFAULT_MAX_BODY_BYTES = 1_048_576


def _signature_headers(headers: Mapping[str, str]) -> dict[str, str]:
    """Collect header values without ambiguity / Получить однозначные заголовки."""
    if not isinstance(headers, Mapping):
        raise WebhookVerificationError("Invalid webhook headers")
    result: dict[str, str] = {}
    for key, value in headers.items():
        if not isinstance(key, str):
            continue
        name = key.lower()
        if name not in _SIGNATURE_HEADERS:
            continue
        # Reject case-insensitive duplicates / Не принимаем дубликаты с иным регистром.
        if name in result or not isinstance(value, str) or not value:
            raise WebhookVerificationError("Invalid or duplicate signature header")
        result[name] = value
    if result.keys() != _SIGNATURE_HEADERS:
        raise WebhookVerificationError("Missing webhook signature headers")
    return result


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject ambiguous JSON keys / Отклонить неоднозначные ключи JSON."""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise WebhookVerificationError("Duplicate key in webhook JSON")
        result[key] = value
    return result


def _invalid_constant(_: str) -> Any:
    """Reject JSON extensions NaN/Infinity / Отклонить NaN и Infinity."""
    raise WebhookVerificationError("Invalid numeric value in webhook JSON")


def _finite_float(value: str) -> float:
    """Reject float overflow / Отклонить переполнение при чтении числа."""
    result = float(value)
    if not math.isfinite(result):
        raise WebhookVerificationError("Non-finite number in webhook JSON")
    return result


def webhook_delivery_id(event: Mapping[str, Any]) -> str:
    """Return the stable delivery ID / Вернуть устойчивый ID доставки.

    The caller must enforce deduplication durably (e.g. a database unique
    constraint scoped to the app) and commit the event before acknowledging it.
    This helper intentionally has no in-memory state.

    Дедупликацию выполняет вызывающий код (например, уникальный ключ БД
    приложения). Сохраните событие до ответа HTTP 200. Функция не хранит
    состояние в памяти.
    """
    if not isinstance(event, Mapping):
        raise WebhookVerificationError("Invalid webhook event")
    delivery_id = event.get("id")
    if not isinstance(delivery_id, str) or not delivery_id.strip():
        raise WebhookVerificationError("Missing or invalid webhook delivery ID")
    # Keep the original value, not a normalized ID / Сохраняем исходный ID.
    return delivery_id


def verify_webhook(
    raw_body: bytes,
    headers: Mapping[str, str],
    secret: str | bytes,
    *,
    now_ms: int | None = None,
    tolerance_ms: int = 300_000,
    max_body_bytes: int = DEFAULT_MAX_BODY_BYTES,
) -> dict[str, Any]:
    """Verify a v1 signature, then parse the event / Проверить подпись v1 и разобрать событие.

    Pass the exact HTTP request body bytes, not a re-serialized JSON object.
    Use the dedicated webhook secret, never the REST Bearer token. The result
    preserves the complete envelope, including unfamiliar future event types.
    Raise WebhookVerificationError for invalid input, signature, or envelope.
    Enforce a configurable body limit before HMAC computation (default 1 MiB).

    Передавайте исходные байты HTTP-запроса, а не заново сериализованный JSON.
    Используйте отдельный секрет webhook, не Bearer-токен REST API.
    Возвращается полный конверт, включая неизвестные новые типы событий.
    При ошибке возбуждается WebhookVerificationError.
    Размер тела ограничен до вычисления HMAC (по умолчанию 1 МиБ).

    The replay window is based on the authenticated signature header;
    the body's event timestamp may be older on redelivery.
    Окно свежести основано на подписанном заголовке; при повторной доставке
    время самого события может быть более ранним.
    """
    if not isinstance(raw_body, bytes):
        raise WebhookVerificationError("Webhook body must be bytes")
    if type(max_body_bytes) is not int or max_body_bytes <= 0:
        raise WebhookVerificationError("Invalid webhook body limit")
    if len(raw_body) > max_body_bytes:
        raise WebhookVerificationError("Webhook body exceeds size limit")
    if not isinstance(secret, (str, bytes)) or not secret:
        raise WebhookVerificationError("Missing or invalid webhook secret")
    if isinstance(secret, str):
        try:
            encoded_secret = secret.encode("utf-8")
        except UnicodeError:
            encoded_secret = None
        # Raise outside except: Unicode errors retain the input in .object.
        # Исключение вне except: Unicode-ошибка сохраняет исходный секрет.
        if encoded_secret is None:
            raise WebhookVerificationError("Invalid webhook secret")
        secret = encoded_secret

    if now_ms is None:
        now_ms = time.time_ns() // 1_000_000
    if type(now_ms) is not int or now_ms < 0:
        raise WebhookVerificationError("Invalid current time")
    if type(tolerance_ms) is not int or tolerance_ms < 0:
        raise WebhookVerificationError("Invalid replay tolerance")

    values = _signature_headers(headers)
    if values["signature-version"] != "v1":
        raise WebhookVerificationError("Unsupported webhook signature version")
    timestamp = values["signature-timestamp"]
    if _TIMESTAMP.fullmatch(timestamp) is None:
        raise WebhookVerificationError("Malformed webhook signature timestamp")
    if abs(now_ms - int(timestamp)) > tolerance_ms:
        raise WebhookVerificationError("Webhook signature timestamp outside tolerance")

    signature = values["signature"]
    if _HEX_SIGNATURE.fullmatch(signature) is None:
        raise WebhookVerificationError("Malformed webhook signature")
    # Sign the original header string including the dot and original wire bytes.
    # Подписывается исходный заголовок, точка и исходные байты тела запроса.
    # Update incrementally to avoid a second full body copy / Без копии тела.
    mac = hmac.new(secret, digestmod=hashlib.sha256)
    mac.update(timestamp.encode("ascii"))
    mac.update(b".")
    mac.update(raw_body)
    expected = mac.digest()
    if not hmac.compare_digest(expected, bytes.fromhex(signature)):
        raise WebhookVerificationError("Webhook signature mismatch")

    # Parse only after authentication / Парсим только после проверки подписи.
    parse_failed = False
    try:
        event = json.loads(
            raw_body.decode("utf-8"),
            object_pairs_hook=_unique_pairs,
            parse_constant=_invalid_constant,
            parse_float=_finite_float,
        )
    except (ValueError, RecursionError, OverflowError):
        # JSON and Unicode exceptions retain .doc/.object with incoming data.
        # JSON- и Unicode-исключения могут хранить исходное тело запроса.
        parse_failed = True
    if parse_failed:
        # Raise outside except instead of merely suppressing __context__.
        # Исключение вне except, чтобы не сохранять исходную ошибку в __context__.
        raise WebhookVerificationError("Malformed webhook JSON")
    if not isinstance(event, dict):
        raise WebhookVerificationError("Webhook event must be a JSON object")
    webhook_delivery_id(event)
    event_type = event.get("type")
    if not isinstance(event_type, str) or not event_type.strip():
        raise WebhookVerificationError("Missing or invalid webhook event type")
    event_timestamp = event.get("timestamp")
    if not isinstance(event_timestamp, str):
        raise WebhookVerificationError("Missing or invalid webhook event timestamp")
    try:
        iso_timestamp = (
            event_timestamp[:-1] + "+00:00"
            if event_timestamp.endswith("Z") else event_timestamp
        )
        valid_event_timestamp = datetime.fromisoformat(iso_timestamp).tzinfo is not None
    except ValueError:
        valid_event_timestamp = False
    if not valid_event_timestamp:
        raise WebhookVerificationError("Invalid webhook event timestamp")
    if not isinstance(event.get("data"), dict):
        raise WebhookVerificationError("Webhook event data must be a JSON object")
    # Unknown event types remain valid / Неизвестные будущие типы не отклоняются.
    return event


WebhookState = Literal[
    "active", "partial", "draft", "pending", "paused", "manual_review",
    "successful", "failed", "cancelled", "expired", "unknown",
]


@dataclass(frozen=True, slots=True)
class WebhookStatus:
    """Provider status metadata, not permission to fulfil / Статус API, не выдача услуги.

    terminal=None means finality is not established by this payload. False
    means nonterminal, True terminal; neither proves merchant settlement.
    """
    state: WebhookState
    terminal: bool | None


_UNKNOWN_STATUS = WebhookStatus("unknown", None)
_ACTIVE = WebhookStatus("active", False)
_PENDING = WebhookStatus("pending", False)
_PAUSED = WebhookStatus("paused", False)
_SUCCESS = WebhookStatus("successful", True)
_FAILED = WebhookStatus("failed", True)
_CANCELLED = WebhookStatus("cancelled", True)
_EXPIRED = WebhookStatus("expired", True)

# Exact documented values only / Только точные значения из документации.
# Statuses not delivered by today's webhook may be documented for REST.
# They are classified if present but do not imply that delivery is guaranteed.
_RESOURCE_STATUSES: dict[str, dict[str, WebhookStatus]] = {
    "invoice": {
        "active": _ACTIVE, "partially_paid": WebhookStatus("partial", False),
        "paid": _SUCCESS, "cancelled": _CANCELLED, "expired": _EXPIRED,
    },
    "personal_cheque": {"active": _ACTIVE, "completed": _SUCCESS},
    "multi_cheque": {"active": _ACTIVE, "completed": _SUCCESS, "error": _PAUSED},
    "cheque": {
        "active": _ACTIVE, "completed": _SUCCESS, "error": _PAUSED,
        "draft": WebhookStatus("draft", False),
    },
    "payout": {"pending": _PENDING, "finished": _SUCCESS, "failed": _FAILED},
    "withdrawal": {"CREATED": _PENDING, "COMPLETED": _SUCCESS, "FAIL": _FAILED},
    "swap": {
        "pending": _PENDING, "paused": _PAUSED,
        # The provider explicitly says failed is NOT final.
        # failed означает ручную проверку, а не окончательный отказ.
        "failed": WebhookStatus("manual_review", False),
        "completed": _SUCCESS, "cancelled": _CANCELLED,
    },
}
_CHEQUE_TYPES = frozenset({"cheque", "personal_cheque", "multi_cheque"})
_PAYMENT_OUTCOMES = {
    "paid": _SUCCESS, "failed": _FAILED, "cancelled": _CANCELLED, "expired": _EXPIRED,
}


@dataclass(frozen=True, slots=True, repr=False)
class VerifiedWebhookEvent:
    """Verified routing metadata only / Только проверенные метаданные доставки.

    No raw payload, payer, destination address, or callback secrets are retained.
    Клиентские ID могут включать личные данные: не журналируйте поля целиком.
    """

    delivery_id: str
    event_type: str
    timestamp: str
    subtype: str | None
    resource_id: str | None
    resource_status: str | None
    client_id: str | None
    payment_id: str | None
    payment_status: str | None
    # Extra status evidence is optional to preserve older construction calls.
    # None = missing or malformed, False = explicit false/null in the payload.
    resource_deleted: bool | None = None
    payment_finalized: bool | None = None

    @property
    def resource_classification(self) -> WebhookStatus:
        """Classify the resource itself (invoice != payment) / Статус ресурса."""
        if self.route == "unknown":
            return _UNKNOWN_STATUS
        state = _RESOURCE_STATUSES.get(self.event_type, {}).get(self.resource_status or "", _UNKNOWN_STATUS)
        if self.event_type in _CHEQUE_TYPES:
            # Cheque cancellation is a flag, not a new state. Missing flags and
            # contradictions are not confirmation. / Отмена — отдельный флаг.
            if self.resource_deleted is False:
                return state
            if self.resource_deleted is True and state in (_ACTIVE, _PAUSED):
                return _CANCELLED
            return _UNKNOWN_STATUS
        return state

    @property
    def payment_classification(self) -> WebhookStatus | None:
        """Payment-specific finality from finalizedAt, separate from invoice state.

        Unknown values remain unknown even if finality is established by the
        provider. None for other event kinds. / Отдельно от состояния инвойса.
        """
        if self.route != "invoice.payment_status_changed":
            return None
        if self.payment_finalized is True:
            # Doc: finalizedAt is the finality marker, including future statuses.
            return _PAYMENT_OUTCOMES.get(self.payment_status or "", WebhookStatus("unknown", True))
        if self.payment_finalized is False:
            return _PENDING if self.payment_status == "pending" else WebhookStatus("unknown", False)
        return _UNKNOWN_STATUS

    @property
    def route(self) -> str:
        """A bounded dispatch label, not a financial decision / Метка, не решение об оплате."""
        if not self.resource_id or not self.resource_status:
            return "unknown"
        if self.event_type == "invoice":
            if self.subtype == "invoice_status_changed":
                return "invoice.invoice_status_changed"
            if self.subtype == "payment_status_changed" and self.payment_status:
                return "invoice.payment_status_changed"
        elif self.event_type == "swap" and self.subtype == "swap_status_changed":
            return "swap.swap_status_changed"
        elif self.subtype is None and self.event_type in (
                "cheque", "personal_cheque", "multi_cheque", "payout", "withdrawal"):
            return self.event_type
        return "unknown"

    def __repr__(self) -> str:
        return f"VerifiedWebhookEvent(route={self.route!r})"


_EventHeaders = Mapping[str, str] | Iterable[tuple[str | bytes, str | bytes]]
# (nested object, provider ID, state, merchant ID); never infer IDs from arbitrary payload.
# В withdrawal приходит только ID провайдера; свою привязку сохраните при создании.
_EVENT_FIELDS = {
    "invoice": ("invoice", "id", "status", "clientInvoiceId"),
    "swap": ("swap", "id", "status", "clientOrderId"),
    "personal_cheque": (None, "chequeId", "state", "clientChequeId"),
    "multi_cheque": (None, "chequeId", "state", "clientChequeId"),
    "cheque": (None, "chequeId", "state", "clientChequeId"),
    "payout": (None, "payoutId", "status", "clientPayoutId"),
    "withdrawal": (None, "withdrawalId", "status", None),
}


def _event_header_values(headers: _EventHeaders) -> dict[str, str]:
    # Only three signed-protocol fields are copied. Other repeated headers are fine.
    # Не превращайте сырые пары в dict: так теряются дубли значимых заголовков.
    pairs = headers.items() if isinstance(headers, Mapping) else headers
    if isinstance(pairs, (bytes, str)) or not isinstance(pairs, Iterable):
        raise WebhookVerificationError("Invalid webhook headers")
    selected: dict[str, str] = {}
    for index, pair in enumerate(pairs):
        if index >= 256:
            raise WebhookVerificationError("Too many webhook headers")
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            raise WebhookVerificationError("Invalid webhook header pair")
        key, value = pair
        if not isinstance(key, (str, bytes)) or not 1 <= len(key) <= 256 or not key.isascii():
            raise WebhookVerificationError("Invalid webhook header name")
        name = (key.decode("ascii") if isinstance(key, bytes) else key).lower()
        if name not in _SIGNATURE_HEADERS:
            continue
        if (name in selected or not isinstance(value, (str, bytes))
                or not 1 <= len(value) <= 128 or not value.isascii()):
            raise WebhookVerificationError("Invalid or duplicate signature header")
        selected[name] = value.decode("ascii") if isinstance(value, bytes) else value
    return selected


def _optional_text(obj: Any, key: str | None) -> str | None:
    value = obj.get(key) if isinstance(obj, dict) and key is not None else None
    return value if isinstance(value, str) and value.strip() else None


def _payment_finality(payment: Any) -> bool | None:
    if not isinstance(payment, dict) or "finalizedAt" not in payment:
        return None
    timestamp = payment["finalizedAt"]
    if timestamp is None:
        return False
    if isinstance(timestamp, str) and len(timestamp) <= 64:
        try:
            if datetime.fromisoformat(timestamp).utcoffset() is not None:
                return True
        except (ValueError, OverflowError):
            pass
    return None


def verify_webhook_event(
    raw_body: bytes,
    headers: _EventHeaders,
    secret: str | bytes,
    *,
    now_ms: int | None = None,
    tolerance_ms: int = 300_000,
    max_body_bytes: int = DEFAULT_MAX_BODY_BYTES,
) -> VerifiedWebhookEvent:
    """Authenticate and classify one delivery, without dispatching or acknowledging.

    Accepts a mapping or raw header pairs (e.g. ASGI scope["headers"]).
    Missing optional fields remain None; new subtypes return route="unknown".
    Status strings are open and case-sensitive. Use verify_webhook for a full
    authenticated envelope instead. No external I/O, retries or deduplication.

    Принимает заголовки или сырые пары ASGI. Возвращает метаданные, а не
    результат оплаты. Сверку заказа и постоянную запись выполняет приложение.
    """
    event = verify_webhook(raw_body, _event_header_values(headers), secret,
                           now_ms=now_ms, tolerance_ms=tolerance_ms,
                           max_body_bytes=max_body_bytes)
    kind, data = event["type"], event["data"]
    subtype = _optional_text(data, "event")
    fields = _EVENT_FIELDS.get(kind)
    resource_id = status = client_id = None
    if fields is not None:
        nested, id_key, state_key, client_key = fields
        source = data if nested is None else data.get(nested)
        # A present but malformed subtype must not become a routable flat event.
        if "event" not in data or subtype is not None:
            resource_id = _optional_text(source, id_key)
            status = _optional_text(source, state_key)
            client_id = _optional_text(source, client_key)
    payment = data.get("payment") if (kind, subtype) == ("invoice", "payment_status_changed") else None
    deleted = data.get("deleted") if kind in _CHEQUE_TYPES else None
    return VerifiedWebhookEvent(
        delivery_id=event["id"], event_type=kind, timestamp=event["timestamp"],
        subtype=subtype, resource_id=resource_id, resource_status=status, client_id=client_id,
        payment_id=_optional_text(payment, "id"), payment_status=_optional_text(payment, "status"),
        resource_deleted=deleted if type(deleted) is bool else None,
        payment_finalized=_payment_finality(payment),
    )
