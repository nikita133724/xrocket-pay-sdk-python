# Application configuration / Настройки приложения

Configuration belongs to the integrating application. The SDK needs no prescribed `.env` file, variable name, Telegram bot, chat ID or configuration framework. It never searches for credentials automatically. Supply the Pay application token explicitly when calling authenticated routes.

Конфигурацией владеет приложение разработчика. SDK не требует определённого `.env`, имён переменных окружения, Telegram-бота, chat ID или отдельной библиотеки настроек. Он не ищет ключи самостоятельно. Токен Pay-приложения передаётся явно для авторизованных методов.

## Testnet and production / Тестнет и боевая среда

| Environment / Окружение | API origin / Адрес API |
|---|---|
| `testnet` (default / по умолчанию) | `https://pay.api.testnet.xrocket.exchange` |
| `production` | `https://pay.api.xrocket.exchange` |

Create the token for the selected xRocket Pay application with API Version **Current**. Do not mix testnet and production credentials. The separate webhook secret is passed to the verifier, not to the REST client or `ClientConfig`. Only public health, currencies and rates can be called without a token.

Создайте токен выбранного приложения xRocket Pay с версией API **Current**. Не смешивайте ключи тестнета и production. Отдельный секрет вебхуков передаётся в функцию проверки подписи, а не REST-клиенту или `ClientConfig`. Без токена доступны только публичные health, currencies и rates.

## Direct client configuration / Прямая настройка клиента

```python
import os
from xrocket_pay import XRocketPay

with XRocketPay(
    token=os.environ["MY_XROCKET_TESTNET_TOKEN"],
    environment="testnet",
    timeout=20,
    operation_timeouts={"get_balances": 5},
    max_read_retries=2,
    max_response_bytes=8 * 1024 * 1024,
) as pay:
    balances = pay.get_balances()
```

This example reads an environment variable in application code. The name is not an SDK convention. No secret value is embedded in the example.

Здесь переменную окружения читает код приложения. Имя не является требованием SDK. Значение секрета в примере отсутствует.

## Optional immutable settings / Необязательный объект настроек

Reuse the same settings for constructing either kind of client. `ClientConfig.from_mapping` accepts a supplied mapping, validates it and copies the values. You can also construct `ClientConfig(...)` directly. Both styles have the same defaults and validation rules.

Для создания любого из двух видов клиента можно переиспользовать один набор настроек. `ClientConfig.from_mapping` принимает переданный словарь, проверяет его и копирует значения. Также поддерживается прямой вызов `ClientConfig(...)`. Правила проверки и значения по умолчанию совпадают.

```python
import os
from xrocket_pay import ClientConfig

config = ClientConfig.from_mapping({
    "token": os.environ["MY_XROCKET_TESTNET_TOKEN"],
    "environment": "testnet",
    "timeout": 20,
    "operation_timeouts": {"list_currencies": 5},
    "max_read_retries": 2,
})

print(config.safe_dict())  # Safe settings only / Только параметры без токена.

def read_currencies():
    with config.create_sync() as pay:
        return pay.list_currencies(kind="crypto")

async def read_currencies_async():
    async with config.create_async() as pay:
        return await pay.list_currencies(kind="crypto")
```

Each factory constructs an independent ordinary SDK client without issuing a request. `create_async()` is a synchronous constructor, so do not `await` it. The methods on the returned async client are awaited. Use one long-lived client where practical and close it with the context manager, `close()` or `await aclose()` respectively.

Каждая фабрика создаёт отдельный обычный клиент SDK без сетевого запроса. `create_async()` — синхронный конструктор, его не нужно вызывать с `await`. Ожидать нужно методы полученного асинхронного клиента. Переиспользуйте один клиент в приложении и закрывайте его через контекстный менеджер, `close()` либо `await aclose()` соответственно.

## Supported settings / Поддерживаемые параметры

| Field / Поле | Default / По умолчанию | Accepted values and purpose / Допустимые значения и назначение |
|---|---:|---|
| `token` | `None` | Non-empty printable ASCII without whitespace, or None for public endpoints / Непустая ASCII-строка без пробелов или None для публичных методов |
| `environment` | `"testnet"` | Exactly `"testnet"` or `"production"` / Только эти два значения |
| `timeout` | `30` | Positive finite number of seconds, passed to HTTPX / Положительное конечное число секунд для HTTPX |
| `max_read_retries` | `2` | Integer 0–8, extra retry attempts on eligible GET failures / Целое 0–8, число дополнительных попыток для подходящих ошибок GET |
| `max_response_bytes` | `8388608` | Integer 1–134217728, response body limit in bytes / Целое 1–134217728, лимит размера тела ответа в байтах |
| `operation_timeouts` | `None` | Optional mapping of raw SDK method names to positive finite seconds / Необязательный словарь имён REST-методов SDK и положительных конечных секунд |

`ClientConfig.from_mapping` accepts only these six field names. Extra keys and invalid types raise `ValueError`. Numeric strings, e.g. `"20"`, are not implicitly converted; parse them first in your settings layer. Boolean values are not accepted as numeric settings. This object is immutable. No setting provides a custom external base URL, a webhook receiver or automatic environment switching.

`ClientConfig.from_mapping` принимает только эти шесть имён. Лишние ключи и некорректные типы вызывают `ValueError`. Числа из строк, например `"20"`, не преобразуются неявно: разберите их в своём слое настроек. Булевы значения не считаются числовыми параметрами. Объект неизменяем. Настройки не предоставляют произвольный внешний URL API, приёмник вебхуков или автоматическое переключение среды.

A scalar timeout is forwarded to HTTPX for connect, read, write and pool phases; it is not a guaranteed wall-clock deadline for a request or a multi-request helper with retries. The response limit is enforced while reading the body. The built-in transport requires identity content encoding, verifies TLS certificates, does not follow redirects, and uses `trust_env=False`: HTTPX does not implicitly load proxy or certificate settings from environment variables. Only eligible GET failures are retried; the documented estimate POST and all other non-GET operations are not automatically repeated.

Числовой тайм-аут передаётся в HTTPX для фаз connect, read, write и ожидания пула (pool); он не является общим гарантированным сроком выполнения запроса или многоэтапного помощника с повторами. Размер ответа ограничивается при чтении тела. Штатный транспорт требует identity content encoding, проверяет TLS-сертификаты, не следует перенаправлениям и использует `trust_env=False`: HTTPX не подхватывает параметры прокси и сертификатов из окружения автоматически. Повторяются только подходящие сбои GET; оценка обмена через POST и другие не-GET операции автоматически не отправляются повторно.

## Per-operation timeout overrides / Тайм-ауты отдельных методов

```python
import httpx
from xrocket_pay import ClientConfig

def mock(request):
    if request.url.path == "/health":
        assert request.extensions["timeout"]["read"] == 2
        return httpx.Response(200, json={"status": "ok"})
    assert request.url.path == "/api/v1/balances"
    assert request.extensions["timeout"]["read"] == 30
    return httpx.Response(200, json={"balances": []})

config = ClientConfig(token="fixture", timeout=30, operation_timeouts={"health": 2})
with config.create_sync(transport=httpx.MockTransport(mock)) as pay:
    assert pay.health()["status"] == "ok"
    assert pay.get_balances()["balances"] == []
```

**EN.** The same optional `operation_timeouts` mapping works directly with
`XRocketPay(...)` and `AsyncXRocketPay(...)`, or through `ClientConfig`.
Keys are exactly the documented Python method names (see the [endpoint
manifest](../src/xrocket_pay/endpoint_manifest.json), for example
`get_balances`, `list_invoices`, `create_invoice`, `get_swap`). Helper names,
URLs and unknown keys are rejected; specify positive finite numbers, not
strings, booleans or None per method. An omitted method keeps the client's
ordinary scalar `timeout` (30 seconds by default). Overrides apply to each
HTTP request in that operation, also during any eligible GET retry. They do
not increase retry limits, enable write retries, reserve fees or establish
an overall deadline. The supplied mapping is copied and stored as a read-only
configuration snapshot, so changing the original mapping does not change an
existing client. `safe_dict()` returns a fresh diagnostic copy.

**RU.** Необязательный словарь `operation_timeouts` работает с обоими
обычными конструкторами и `ClientConfig`. Ключи — точные Python-имена методов
из [манифеста SDK](../src/xrocket_pay/endpoint_manifest.json), например
`get_balances`, `list_invoices`, `create_invoice`, `get_swap`. Имена
вспомогательных функций, URL и неизвестные ключи отклоняются; значения —
положительные конечные числа (не строки, bool или None для конкретного
метода). Если переопределение не указано, действует общий `timeout`
(по умолчанию 30 секунд). Параметр применяется к каждому HTTP-запросу
этого метода, в том числе допустимой повторной попытке GET. Он не меняет
число повторов, не разрешает повтор финансовой операции, не резервирует
комиссии и не задаёт общий дедлайн. Словарь копируется в неизменяемые
настройки при создании клиента; изменение исходного словаря не затрагивает
уже созданный клиент. `safe_dict()` возвращает отдельную копию.

## Custom transport for offline tests / Собственный транспорт для офлайн-тестов

An explicit HTTPX `transport` can be passed to either direct client constructor or either `ClientConfig` factory. It is not accepted as a key in `from_mapping`. A custom transport is trusted application code and can handle credentials; never use an untrusted implementation.

Параметр HTTPX `transport` можно явно передать в обычный конструктор клиента или фабрику `ClientConfig`, но не как ключ словаря в `from_mapping`. Собственный транспорт — доверенный код приложения, который может обрабатывать авторизацию. Не используйте непроверенную реализацию.

Example without external calls / Пример без сетевых обращений:

```python
import httpx
from xrocket_pay import ClientConfig

def mock_health(request):
    assert request.method == "GET" and request.url.path == "/health"
    return httpx.Response(200, json={
        "status": "ok",
        "info": [],
        "error": [],
        "details": [],
    })

with ClientConfig().create_sync(transport=httpx.MockTransport(mock_health)) as pay:
    assert pay.health()["status"] == "ok"
```

## Secrets and diagnostics / Секреты и диагностика

`repr(config)`, `str(config)` and `config.safe_dict()` omit the token. Validation errors avoid echoing supplied values and unknown key names. This is diagnostic redaction, not encrypted storage. The actual token is accessible through `config.token` and can be exposed by object inspection, serialization or memory dumps. Some generic serializers cannot serialize a read-only override mapping; use `safe_dict()` for diagnostic serialization instead. Never log the full input settings, source mapping, raw HTTP data, traceback-local variables or serialization of the settings object.

`repr(config)`, `str(config)` и `config.safe_dict()` скрывают токен. Сообщения проверки не повторяют переданные значения и неизвестные имена ключей. Это маскирование диагностики, а не шифрование. Настоящий токен доступен через `config.token` и может раскрыться при инспекции, сериализации или дампе памяти. Некоторые универсальные сериализаторы не поддерживают неизменяемый словарь тайм-аутов; для диагностической сериализации используйте `safe_dict()`. Не журналируйте полные входные настройки, исходный словарь, сырые HTTP-данные, локальные переменные traceback или сериализацию объекта.

Keep credentials in protected server-side configuration, separate environments and control operator access. After token rotation, construct a client with the new token and close the previous client. Do not hot-edit its internals. SDK configuration does not store orders or recover financial operations after a process restart.

Храните ключи в защищённой серверной конфигурации, разделяйте среды и ограничивайте доступ операторов. После перевыпуска токена создайте клиент с обновлённым ключом и закройте прежний. Не меняйте внутреннее состояние клиента вручную. Конфигурация SDK не сохраняет заказы и не восстанавливает денежные операции после перезапуска.

[Quick start / Быстрый старт](../README.md) · [Logging / Журналирование](logging.md) · [Production checklist / Production](production.md) · [Webhooks / Вебхуки](webhooks.md)
