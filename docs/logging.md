# HTTP diagnostics / Журнал SDK

[Русский](#русский) · [English](#english) · [Example / Пример](#example)

## Русский

SDK не настраивает root logger и не создаёт файлы журналов. Он добавляет `NullHandler` и использует стандартный Python logger `xrocket_pay`. Записи HTTP-диагностики создаются при включённом DEBUG. При обычном уровне WARNING они выключены. Настройте вывод и хранение на стороне своего приложения; не включайте глобальный DEBUG ради SDK.

Каждая фактически начатая HTTP-попытка синхронного или асинхронного клиента даёт запись по завершении при включённой диагностике. Ошибки локальной проверки до HTTP не создают запись. SDK журналирует проверенные шаблоны пути, не реальные URL. `retry=True` — запланированная повторная попытка чтения, которая ещё может быть отменена. Длительность попытки не включает ожидание до следующей. При `ambiguous=True` запись могла выполниться, а доказательств результата недостаточно: сверьте по исходному идентификатору, прежде чем решать, что делать. Не считайте успешный HTTP-статус доказательством завершения финансовой операции.

Тела запросов/ответов, заголовки авторизации, значения параметров, идентификаторы ресурсов, адреса и тексты оригинальных ошибок не входят в эти SDK records. Поля удобны для метрик: статус, количество попыток, время ответа, категория ошибки. Это не журнал платежей и не БД.

**Важно:** Httpx/httpcore, Telegram Bot API, фреймворк веб-сервера и собственные логи имеют независимую конфигурацию. Они могут записывать полные URL, к примеру запросы с идентификатором заказа или бот-токеном. Настройте их отдельно. Не выводите полные DTO, callback, signed body, ссылку чека/оплаты, ключи или персональные данные. `ClientConfig.safe_dict()` возвращает настройки без токена; не делайте `asdict(config)`, так как это извлечёт и скрытое в repr поле. Аналогично не сериализуйте все поля `VerifiedWebhookEvent` или исключений ради отладки. Атрибуты `APIError` предназначены для обработки, а не для безусловного логирования.

Для устаревших Current cheque API SDK распознаёт документированные заголовки deprecation и добавляет безопасные поля `deprecated_at_unix`, `sunset_at_unix`, `deprecation_guide`. Необработанные заголовки не журналируются, без распознанного значения поле равно None. Sunset рассматривается для операции создания старого чека. Информация о сроке устаревания не меняет автоматически маршруты, не отключает операции и не принимает решений за разработчика. Планируйте миграцию по официальной документации.

## English

The SDK does not configure the root logger or create log files. It adds a `NullHandler` and uses the standard Python `xrocket_pay` logger. HTTP diagnostics are emitted when DEBUG is enabled; under the ordinary WARNING level they are off. Configure output and retention in your own application. Do not enable global DEBUG solely to observe SDK activity.

Each HTTP attempt begun by the synchronous or asynchronous client emits one record on completion while diagnostics are enabled. Pre-HTTP local validation failures are not logged. The record uses bounded route templates, not full URLs. `retry=True` means a safe read retry was scheduled and may still be cancelled. Attempt duration excludes the delay before the next retry. `ambiguous=True` signals an unknown write outcome; reconcile with the original identifier before deciding what to do. A successful HTTP status does not establish financial completion.

These SDK records contain no request/response bodies, authorization, query values, actual resource identifiers, blockchain addresses or original exception messages. The fields support application metrics such as response times, retry counts and error categories. They are not a payment ledger or DB.

**Important:** HTTPX/httpcore, your Telegram Bot API client, web framework and application loggers have separate configurations. They can log full URLs, including merchant order identifiers or Telegram bot tokens. Configure them separately. Never log entire DTOs, callback values, signed bodies, live invoice/cheque links, credentials or personal data. Use `ClientConfig.safe_dict()` for settings diagnostics; do not dump `asdict(config)`, since that accesses fields hidden from repr. Similarly avoid dumping all fields of `VerifiedWebhookEvent` or exceptions. `APIError` attributes are for controlled error handling, not indiscriminate logging.

For deprecated Current cheque routes, the SDK recognizes documented deprecation headers and reports safe `deprecated_at_unix`, `sunset_at_unix` and `deprecation_guide` values. Raw headers are never logged and absent/unrecognized fields are None. Sunset is considered on the deprecated creation operation. This is diagnostic information, not an automatic route migration, operation blocking or business decision. Consult the official migration guide.

## Fields / Поля

| Field / Поле | Meaning (English) | Значение (русский) |
|---|---|---|
| method | HTTP method | Метод HTTP |
| endpoint | Known path template; unknown paths masked | Шаблон пути, неизвестные маскируются |
| status | HTTP status or None | HTTP-статус или None |
| attempt | Attempt number, starting at 1 | Номер попытки, начиная с 1 |
| retry | Read retry scheduled | Планируется повтор чтения |
| duration_ms | Elapsed time of attempt | Длительность попытки в мс |
| error_category | Bounded category or None | Ограниченная категория или None |
| ambiguous | Unknown write outcome requiring reconciliation | Неизвестный результат записи, нужна сверка |
| deprecated_at_unix | Parsed Unix timestamp or None | Unix-время или None |
| sunset_at_unix | Parsed Unix timestamp or None | Unix-время или None |
| deprecation_guide | Recognized official migration guide or None | Официальная ссылка миграции или None |

`error_category`: `http_status`, `transport`, `protocol`, `request_validation`, `cancelled`, `interrupted` or `None`. Depending on the response and stage, a retry or error may be reported; this is not proof of settlement. Категории относятся к HTTP-попытке, а не к результату финансовой операции.

## Example

Set up a dedicated console handler once during application startup. The example uses an in-memory HTTPX mock; no authenticated or external requests are sent. The dependency logger levels are chosen by this application example, not imposed by the SDK.

Настройте обработчик один раз на старте приложения. Пример использует локальный HTTPX mock, никаких реальных запросов. Уровни логов зависимостей задаёт ваш код, не SDK.

```python
import logging
import httpx
from xrocket_pay import ClientConfig

def configure_sdk_logging():
    log = logging.getLogger("xrocket_pay")
    log.setLevel(logging.DEBUG)
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(
        "%(asctime)s %(name)s %(method)s %(endpoint)s "
        "status=%(status)s attempt=%(attempt)s retry=%(retry)s "
        "duration_ms=%(duration_ms).2f error=%(error_category)s "
        "ambiguous=%(ambiguous)s deprecated=%(deprecated_at_unix)s "
        "sunset=%(sunset_at_unix)s"
    ))
    log.addHandler(handler)
    log.propagate = False
    # Application choice: suppress dependency DEBUG/INFO URL diagnostics.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

configure_sdk_logging()
config = ClientConfig(environment="testnet", max_read_retries=0)
transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"status": "ok"}))
with config.create_sync(transport=transport) as pay:
    assert pay.health() == {"status": "ok"}
```

For production, choose your own log sink, retention, access and monitoring policies. For asynchronous use the logger is the same. In case of outages use the guidance in [production](production.md) and [webhooks](webhooks.md). В production настройте ротацию, срок хранения и доступ к логам в своём приложении.

Official xRocket migration guide / Документация: [deprecation headers](https://docs.xrocket.exchange/api/pay/migration-cheques#deprecation-headers).
