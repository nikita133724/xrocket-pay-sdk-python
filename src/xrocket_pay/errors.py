"""Public SDK exceptions / Публичные исключения SDK.

Exception messages never include request bodies, authorization headers or raw
response bodies. / Сообщения не содержат тела запросов и токены.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any


class XRocketError(Exception):
    """Base SDK exception / Базовое исключение SDK."""


class AuthenticationError(XRocketError):
    """An authenticated request has no token / Не указан токен."""


class ProtocolError(XRocketError):
    """Unexpected redirect or invalid JSON response / Ошибка протокола."""

    def __init__(self, *, status_code: int, reason: str, ambiguous: bool = False) -> None:
        self.status_code = status_code
        self.reason = reason
        self.ambiguous = ambiguous
        # The reason is supplied internally, not the server's response body.
        # Причина формируется SDK, а не берётся из тела ответа.
        super().__init__(f"xRocket protocol error (HTTP {status_code}): {reason}")


class TransportError(XRocketError):
    """Network failure; a write may have reached server / Сетевая ошибка.

    A true ambiguous flag means do not blindly repeat the operation.
    True означает, что повтор операции без сверки небезопасен.
    """

    def __init__(self, *, ambiguous: bool = False) -> None:
        self.ambiguous = ambiguous
        message = "xRocket transport error"
        if ambiguous:
            message += "; write outcome unknown"
        super().__init__(message)


_SENSITIVE_KEYS = frozenset({
    "authorization", "proxyauthorization", "token", "bearertoken",
    "accesstoken", "refreshtoken", "apikey", "apisecret", "password",
    "secret", "webhooktoken", "privatekey", "seedphrase", "cookie",
    "setcookie", "signature",
})


def _redact(value: Any, token: str | None, budget: list[int], depth: int = 0) -> Any:
    """Sanitize structured errors / Очистка данных ошибки от секретов.

    All fields share one budget, not one limit per branch. Recursion, node
    count, text sizes and retained container sizes are bounded.
    """
    if depth >= 12 or budget[0] < 16:
        budget[0] = max(0, budget[0] - 16)
        return "[truncated]"
    budget[0] -= 16
    if isinstance(value, str):
        limit = min(8192, budget[0])
        # Include enough lookahead to mask a token straddling the cut.
        # Запас на границу токена не позволяет оставить токен целиком.
        prefix = value[:limit + (len(token) if token else 0)]
        redacted = prefix.replace(token, "[redacted]") if token else prefix
        truncated = len(prefix) < len(value) or len(redacted) > limit
        redacted = redacted[:limit]
        budget[0] -= len(redacted)
        return redacted + "[truncated]" if truncated else redacted
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for index, (key, entry) in enumerate(value.items()):
            if index >= 256 or budget[0] < 32:
                result["[truncated]"] = True
                break
            if not isinstance(key, str):
                continue
            safe_key = _redact(key, token, budget, depth + 1)
            normalized = "".join(c for c in key[:128].lower() if c.isalnum())
            if normalized in _SENSITIVE_KEYS:
                result[safe_key] = "[redacted]"
                budget[0] = max(0, budget[0] - 16)
            else:
                result[safe_key] = _redact(entry, token, budget, depth + 1)
        return result
    if isinstance(value, (list, tuple)):
        entries: list[Any] = []
        for index, entry in enumerate(value):
            if index >= 256 or budget[0] < 16:
                entries.append("[truncated]")
                break
            entries.append(_redact(entry, token, budget, depth + 1))
        return entries
    if isinstance(value, int) and not isinstance(value, bool):
        cost = max(1, value.bit_length() // 3 + 2)
        if cost > budget[0]:
            return "[truncated]"
        budget[0] -= cost
        return value
    if value is None or isinstance(value, (bool, float)):
        return value
    return "[unsupported]"


class APIError(XRocketError):
    """Non-2xx response with optional RFC9457 attributes / Ошибка API.

    status is the actual HTTP status, not an untrusted body field.
    status — фактический HTTP-статус, а не значение из тела.
    """

    type: object
    title: object
    detail: object
    instance: object
    kind: object
    info: object

    def __init__(self, *, status_code: int,
                 problem: Mapping[str, Any] | None = None,
                 retry_after: float | None = None,
                 token: str | None = None,
                 ambiguous: bool = False) -> None:
        self.status_code = self.status = status_code
        self.retry_after = retry_after
        self.ambiguous = ambiguous
        problem = problem or {}
        # Prioritize the documented fields and share a 32 Ki-unit budget.
        # Приоритет полям RFC9457, общий лимит независимо от вложенности.
        budget = [32768]
        for name in ("type", "title", "detail", "instance", "kind", "info"):
            setattr(self, name, _redact(problem.get(name), token, budget))
        # No raw response/body/token is retained by this exception.
        # Исключение не хранит исходный ответ или токен.
        super().__init__(f"xRocket API error (HTTP {status_code})")
