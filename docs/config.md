# Application-owned configuration / Настройки разработчика

The library does not require a fixed environment file, Telegram bot, chat ID
or external configuration framework. Supply a token directly to
`XRocketPay(...)` / `AsyncXRocketPay(...)` as before, or use the optional
`ClientConfig` wrapper when keeping settings in your own application.

SDK не требует файла `.env`, тестового Telegram ID, бота или конкретного
загрузчика настроек. Файл `.env.example` в репозитории предназначен для
отдельных тестовых инструментов. Разработчик решает, откуда получить свой
токен: из настроек приложения, переменной окружения или хранилища секретов.
Сам SDK не открывает эти источники.

```python
from xrocket_pay.config import ClientConfig

# settings / настройки из собственного приложения (не реальные секреты в коде).
config = ClientConfig.from_mapping({
    "token": app_settings.pay_token,
    "environment": "testnet",
    "timeout": 20,
    "max_read_retries": 2,
})

print(config.safe_dict())  # Only safe options / Без токена.

with config.create_sync() as client:
    print(client.health())  # Explicit request / Явный запрос.

# Or use an async function / Либо в асинхронном приложении:
async def fetch_currencies():
    async with config.create_async() as client:
        return await client.list_currencies()
```

`ClientConfig(token=..., environment="testnet")` is equally valid. Each factory
returns an independent ordinary SDK client without issuing a request.
`create_async()` constructs the client immediately, so no `await` is needed
for construction. Use a single long-lived client where practical and close
it via the context manager or the normal client close method.

The caller may explicitly pass an HTTPX transport with
`config.create_sync(transport=...)` or `config.create_async(transport=...)`,
for example an offline `httpx.MockTransport` in tests. Transport instances are
not accepted in the mapping. A supplied custom transport is trusted application
code and may handle credentials; do not inject an untrusted transport.

## Settings / Параметры

| Python key | Default | Accepted values |
|---|---|---|
| `token` | `None` | Non-empty printable ASCII string without whitespace, or None for public endpoints |
| `environment` | `"testnet"` | Exactly `"testnet"` or `"production"` |
| `timeout` | `30` | Positive finite number, seconds |
| `max_read_retries` | `2` | Integer 0–8 (read requests only) |
| `max_response_bytes` | `8388608` | Integer 1–134217728 bytes |

`from_mapping` accepts only these names; extra keys and incorrect types raise
`ValueError`. No implicit type conversion from strings takes place: an app
that reads settings from strings should explicitly parse them first.
Production must be explicitly selected. Token may be absent only when
calling public routes; authenticated requests require a token as usual.

Созданная конфигурация неизменяема. Числовые строки не преобразуются
автоматически, произвольные ключи и адреса API не принимаются.
Боевой режим выбирается явным `environment="production"`. Нет скрытого
переключения окружения и автоматических финансовых операций.

## Diagnostics and secrets / Диагностика

`repr(config)`, `str(config)`, and `config.safe_dict()` omit the token.
Validation error messages do not echo supplied values or unknown key names.
This is diagnostic redaction, not encrypted storage. The actual token is
accessible via `config.token` and is still present in ordinary object
serialization (e.g. `dataclasses.asdict(config)`, pickling or memory dumps).
Never log or publish those, the source mapping, or the real settings file.
The application is responsible for access control, secure secret storage
and separating testnet/production.

Для диагностики используйте `safe_dict()`; он возвращает новый словарь
только с окружением и числовыми параметрами. Не логируйте `asdict(config)`,
токен или исходный словарь: обычная сериализация не скрывает секреты.
Настройки клиентов и секреты проекта остаются под контролем разработчика.
