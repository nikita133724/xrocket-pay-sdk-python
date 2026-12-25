"""Optional application-owned settings / Необязательная конфигурация клиента."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Self

import httpx

from ._transport import (Environment, _DEFAULT_RESPONSE_BYTES, _validate_config,
                         _validate_operation_timeouts)

from . import AsyncXRocketPay, XRocketPay


_KEYS = frozenset({"token", "environment", "timeout", "max_read_retries", "max_response_bytes",
                   "operation_timeouts"})


@dataclass(frozen=True, slots=True)
class ClientConfig:
    """Immutable client settings; nothing is loaded implicitly / Настройки задаёт приложение.

    Token is private; only safe_dict() is intended for diagnostics.
    Токен скрыт в repr, для логов используйте safe_dict().
    """

    token: str | None = field(default=None, repr=False)
    environment: Environment = "testnet"
    timeout: float = 30
    max_read_retries: int = 2
    max_response_bytes: int = _DEFAULT_RESPONSE_BYTES
    operation_timeouts: Mapping[str, float] | None = field(default=None, hash=False)

    def __post_init__(self) -> None:
        # Reject malformed input before dictionary lookups or numeric conversions.
        # Некорректные типы и числа не должны вызывать утечки в сообщениях ошибок.
        if self.token is not None and type(self.token) is not str:
            raise ValueError("token must contain nonempty printable ASCII without whitespace")
        if type(self.environment) is not str:
            raise ValueError("environment must be testnet or production")
        if type(self.timeout) not in (int, float):
            raise ValueError("timeout must be a positive finite number")
        # A very large integer would overflow float conversion in the common validator.
        # Избегаем OverflowError при проверке очень больших чисел.
        if type(self.timeout) is int and self.timeout.bit_length() > 1024:
            raise ValueError("timeout must be a positive finite number")
        try:
            _validate_config(self.token, self.environment, self.timeout,
                             self.max_read_retries, self.max_response_bytes)
        except OverflowError:
            raise ValueError("timeout must be a positive finite number") from None
        options = _validate_operation_timeouts(self.operation_timeouts)
        object.__setattr__(self, "operation_timeouts", None if options is None else MappingProxyType(options))

    @classmethod
    def from_mapping(cls, settings: Mapping[str, Any]) -> Self:
        """Read only the supplied mapping; reject unknown keys / Не читаем файлы и env."""
        if not isinstance(settings, Mapping):
            raise ValueError("client settings must be a mapping")
        # Copy first, never attach the caller's mutable configuration.
        # Копируем словарь, не сохраняем объект настроек приложения.
        values = dict(settings)
        if any(type(key) is not str or key not in _KEYS for key in values):
            raise ValueError("unknown client configuration option")
        return cls(**values)

    def safe_dict(self) -> dict[str, Any]:
        """Fresh diagnostic dictionary without the token / Словарь для логов без токена."""
        return {
            "environment": self.environment, "timeout": self.timeout,
            "max_read_retries": self.max_read_retries,
            "max_response_bytes": self.max_response_bytes,
            "operation_timeouts": None if self.operation_timeouts is None else dict(self.operation_timeouts),
        }

    def create_sync(self, *, transport: httpx.BaseTransport | None = None) -> XRocketPay:
        """Create an independent client, no request / Создаём клиент без запроса."""
        from . import XRocketPay

        return XRocketPay(token=self.token, environment=self.environment, timeout=self.timeout,
                          max_read_retries=self.max_read_retries,
                          max_response_bytes=self.max_response_bytes,
                          operation_timeouts=self.operation_timeouts, transport=transport)

    def create_async(self, *, transport: httpx.AsyncBaseTransport | None = None) -> AsyncXRocketPay:
        """Construct an async client, no await needed / Создаём клиент без await."""
        from . import AsyncXRocketPay

        return AsyncXRocketPay(token=self.token, environment=self.environment, timeout=self.timeout,
                               max_read_retries=self.max_read_retries,
                               max_response_bytes=self.max_response_bytes,
                          operation_timeouts=self.operation_timeouts, transport=transport)


__all__ = ["ClientConfig"]
