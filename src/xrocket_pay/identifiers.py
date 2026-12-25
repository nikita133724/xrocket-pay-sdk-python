"""Stable merchant operation IDs / Стабильные идентификаторы операций продавца."""
from __future__ import annotations

import base64
import hashlib
import json
import re
from typing import Literal

__all__ = [
    "OperationKind", "make_client_id", "validate_client_id",
    "client_id_field", "client_id_payload", "client_id_lookup",
]

OperationKind = Literal[
    "invoice", "payout", "mass_payout_entry", "personal_cheque", "multi_cheque",
    "deprecated_cheque", "withdrawal", "swap",
]
# Payouts share the same namespace; deprecated Current cheques share multi-cheque
# IDs. / Совместимые операции используют одно пространство идентификаторов.
_KINDS = {
    "invoice": ("iv", "clientInvoiceId", "get_invoice", "client_invoice_id"),
    "payout": ("po", "clientPayoutId", "get_payout", "client_payout_id"),
    "mass_payout_entry": ("po", "clientPayoutId", "get_payout", "client_payout_id"),
    "personal_cheque": ("pc", "clientChequeId", "get_personal_cheque", "client_cheque_id"),
    "multi_cheque": ("mc", "clientChequeId", "get_multi_cheque", "client_cheque_id"),
    "deprecated_cheque": ("mc", "clientChequeId", "get_multi_cheque", "client_cheque_id"),
    "withdrawal": ("wd", "clientWithdrawalId", "get_withdrawal", "client_withdrawal_id"),
    "swap": ("sw", "clientOrderId", None, None),
}
# Conservative common SDK profile, not a claim that every API uses this limit.
# Консервативный общий формат SDK; API отдельных методов может быть шире.
_CLIENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._~-]{0,49}", re.ASCII)
_PREFIX = re.compile(r"[a-z0-9][a-z0-9-]{0,11}", re.ASCII)
_NAMESPACE = re.compile(r"[a-z0-9][a-z0-9._~-]{0,127}", re.ASCII)
_REFERENCE = re.compile(r"[!-~]{1,4096}", re.ASCII)


def _kind(operation: OperationKind) -> tuple[str, str, str | None, str | None]:
    if not isinstance(operation, str) or operation not in _KINDS:
        raise ValueError("unsupported operation kind")
    return _KINDS[operation]


def validate_client_id(value: str) -> str:
    """Validate a portable merchant-supplied ID / Проверить собственный ID."""
    if not isinstance(value, str) or not _CLIENT.fullmatch(value):
        raise ValueError("client ID must be 1..50 safe ASCII characters")
    return value


def make_client_id(
    namespace: str, operation: OperationKind, reference: str, *,
    environment: Literal["testnet", "production"], prefix: str = "xr",
) -> str:
    """Build a stable, opaque ID; no API requests / Генерация ID без запросов.

    Use a nonsecret, stable namespace for each application and merchant tenant.
    Reference must uniquely identify the intended operation within its resource.
    Case is preserved for references; use lowercase namespaces/prefixes.
    Persist the generated ID before a write; never change it to retry.
    """
    code = _kind(operation)[0]
    if not isinstance(namespace, str) or not _NAMESPACE.fullmatch(namespace):
        raise ValueError("namespace must be 1..128 lowercase safe ASCII characters")
    if not isinstance(prefix, str) or not _PREFIX.fullmatch(prefix):
        raise ValueError("prefix must be 1..12 lowercase letters, digits or hyphens")
    if environment not in ("testnet", "production"):
        raise ValueError("environment must be testnet or production")
    if not isinstance(reference, str) or not _REFERENCE.fullmatch(reference):
        raise ValueError("reference must be 1..4096 printable non-space ASCII characters")
    # JSON array prevents delimiter ambiguity; version is immutable.
    # Массив JSON исключает неоднозначность разделителей.
    canonical = json.dumps(
        ["xrocket-client-id-v1", namespace, environment, code, prefix, reference],
        ensure_ascii=True, separators=(",", ":"),
    ).encode("ascii")
    digest = base64.b32encode(hashlib.sha256(canonical).digest()[:20]).decode("ascii").lower()
    return validate_client_id(f"{prefix}-{code}-{digest}")


def client_id_field(operation: OperationKind) -> str:
    """Documented request field name / Имя поля запроса по документации."""
    return _kind(operation)[1]


def client_id_payload(operation: OperationKind, client_id: str) -> dict[str, str]:
    """One body field, not a complete payment request / Одно поле JSON."""
    return {client_id_field(operation): validate_client_id(client_id)}


def client_id_lookup(operation: OperationKind, client_id: str) -> tuple[str, dict[str, str]]:
    """Get read method and Python kwargs; never calls it / Метод сверки без вызова."""
    _, _, method, param = _kind(operation)
    value = validate_client_id(client_id)
    if method is None or param is None:
        raise ValueError("no direct client-ID lookup; reconcile swap via provider ID/list/webhook")
    return method, {param: value}
