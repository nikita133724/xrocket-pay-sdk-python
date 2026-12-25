# Logging / Журнал SDK

## Русский

SDK не настраивает глобальный logging, не создаёт файлы журналов и по умолчанию не выводит диагностику. Чтобы включить безопасную диагностику HTTP, настройте стандартный Python logger `xrocket_pay` на уровне DEBUG. Например, для отдельного потока вывода:

```python
import logging

log = logging.getLogger("xrocket_pay")
log.setLevel(logging.DEBUG)
handler = logging.StreamHandler()
handler.setFormatter(logging.Formatter(
    "%(asctime)s %(name)s %(method)s %(endpoint)s "
    "status=%(status)s attempt=%(attempt)s retry=%(retry)s "
    "duration_ms=%(duration_ms).2f error=%(error_category)s ambiguous=%(ambiguous)s"
))
log.addHandler(handler)
log.propagate = False  # не дублировать записи в root logger
```

Каждая фактически начатая HTTP-попытка синхронного или асинхронного клиента даёт одну диагностическую запись по завершении. Ошибки локальной проверки до HTTP не создают запись. Поля `endpoint` содержат только известный шаблон пути, а не идентификаторы; `status=None` означает, что HTTP-ответ не был получен. `attempt` считается с 1; `retry=True` означает запланированный безопасный повтор чтения, если функция не отменена. Длительность в миллисекундах исключает ожидание между попытками. `error_category` — категория ошибки (`http_status`, `transport`, `protocol`, `request_validation`, `cancelled`, `interrupted`) или `None`. `ambiguous=True` предупреждает о неизвестном результате записи: журнал **не подтверждает** финансовую операцию. Сверяйте её исходным идентификатором.

В записи нет тел запросов/ответов, заголовков, токенов, параметров запроса, реальных идентификаторов, адресов и текста исключений. Это относится только к logger SDK; собственные журналы приложения и зависимости HTTPX/httpcore следует настраивать отдельно, учитывая возможность записи полных URL. Не включайте глобальный DEBUG ради SDK при обработке реальных платежей.

## English

The SDK does not configure global logging, create log files, or emit diagnostic records by default. Configure the standard Python `xrocket_pay` logger at DEBUG level explicitly. The example above uses a dedicated console handler; substitute a handler/formatter appropriate to your application.

Each completed HTTP attempt emits one diagnostic record in the synchronous and asynchronous clients. Pre-HTTP validation failures are not logged. The fields are `method`, `endpoint` (known route template only), `status` (or None if no HTTP response arrived), one-based `attempt`, `retry` (a scheduled safe read retry), `duration_ms` (per attempt, excluding retry sleep), `error_category`, and `ambiguous`. An ambiguous write requires reconciliation; logs alone do not prove settlement.

Request/response bodies, authorization, query values, resource IDs, blockchain addresses, raw exception text and other personal data are not included. Other loggers, such as HTTPX/httpcore or the application's own logger, have independent configurations and may include full URLs. Enable only the SDK logger to avoid accidental disclosure.

## Deprecation diagnostics / Устаревшие методы

For the documented deprecated cheque routes only, a debug record can also include safe fields `deprecated_at_unix`, `sunset_at_unix` and `deprecation_guide` when valid official response headers are present. No raw headers are logged. These fields are information for developers; the SDK does not switch endpoints or disable a financial operation automatically.

Official guide: https://docs.xrocket.exchange/api/pay/migration-cheques#deprecation-headers
