# Local CLI reference / Локальная справка

xRocket Pay SDK **0.4.1** includes a local reference for its 42 REST operations and public helpers. It is not a payment shell: it does not instantiate clients, load credentials, read `.env` files, call the network, open links or execute a listed method.

В xRocket Pay SDK **0.4.1** есть локальная справка по 42 REST-операциям и публичным помощникам. Это не платёжная консоль: CLI не создаёт клиент, не загружает ключи и `.env`, не выполняет запросы в сеть, не открывает ссылки и не запускает указанный метод.

## Getting started / Начало работы

```bash
pip install xrocket-pay-sdk==0.4.1
xrocket-pay --version
xrocket-pay --help
python -m xrocket_pay --help
```

The two forms `xrocket-pay` and `python -m xrocket_pay` use the same implementation. No credentials or working-directory files are necessary. The reference comes from the installed package's bundled manifest and inspected Python signatures, not a live service.

Обе формы — `xrocket-pay` и `python -m xrocket_pay` — используют одну реализацию. Секреты и файлы рабочего каталога не нужны. Справка берётся из манифеста установленного пакета и реальных сигнатур Python, а не с сайта в реальном времени.

## Commands / Команды

| Command / Команда | Output / Результат |
|---|---|
| `xrocket-pay --help` | Available subcommands and categories / Команды и категории |
| `xrocket-pay --version` | Installed SDK version / Версия установленного SDK |
| `xrocket-pay list` | Documented REST operations grouped by category / Документированные REST-методы по категориям |
| `xrocket-pay list --category invoices` | One selected category / Одна категория |
| `xrocket-pay describe get_invoice` | Python sync/async signatures, HTTP verb/path, authorization, body DTO and query/path mapping / Сигнатуры, HTTP-метод и путь, авторизация, тип тела и соответствие параметров |
| `xrocket-pay helpers` | Exported helper functions and documented helper classes/methods / Экспортированные функции и документированные методы классов |
| `xrocket-pay describe METHOD_OR_HELPER --json` | One machine-readable descriptor / Одна запись в JSON |
| `xrocket-pay manifest` | Complete packaged REST manifest with actual Python signatures and helper references / Полный встроенный манифест с сигнатурами Python и помощниками |

Categories / Категории: `public`, `app`, `invoices`, `cheques`, `payouts`, `withdrawals`, `swaps`. The CLI also accepts `other` as a fallback category; it has no entries in the current 42-operation manifest. / CLI также принимает резервную категорию `other`; в текущем манифесте из 42 операций записей в ней нет.

The names are case-sensitive. Deprecated Current cheque endpoints are marked explicitly. A documented method may still be disabled in an app or unavailable on a selected network. Use the actual provider catalog, limits and responses in your application.

Имена чувствительны к регистру. Устаревшие методы чеков, входящие в Current API, отмечены отдельно. Документированный метод всё ещё может быть выключен в конкретном приложении либо недоступен в выбранной сети. В рабочем приложении ориентируйтесь на реальные каталоги, лимиты и ответы xRocket.

## Examples / Примеры

See the [complete REST API reference / справочник 42 методов](api_reference.md) and [helper reference / справочник 78 помощников](helper_reference.md) for worked examples and operation-specific constraints.

```bash
xrocket-pay describe create_invoice
xrocket-pay describe list_invoice_payments
xrocket-pay describe get_rates
xrocket-pay describe create_withdrawal
xrocket-pay describe prepare_checkout
xrocket-pay describe Checkout.from_record
xrocket-pay describe ClientConfig.from_mapping
xrocket-pay describe FiatPricer.quote_with_fee
xrocket-pay describe MassPayoutPlan.payout_body
xrocket-pay describe SwapQuote.swap_body
xrocket-pay describe verify_webhook_event
xrocket-pay describe invoice_message
```

For raw API methods, inspect the displayed `Request body` DTO in `xrocket_pay.types` and consult the official endpoint documentation for provider-side business constraints. Python query arguments use snake_case; JSON bodies and wire query names follow the API contract.

Для REST-методов смотрите тип DTO из поля `Request body` в `xrocket_pay.types`, а ограничения операции сверяйте по официальной документации. Python-аргументы query-параметров пишутся в snake_case, а имена JSON-полей и query-параметров на стороне API соответствуют контракту.

## Machine-readable reference / Машиночитаемая справка

Both commands below write exactly one JSON object to stdout; the redirections use the local shell only. / Обе команды выводят ровно один объект JSON в stdout; перенаправление выполняет обычная локальная оболочка.

```bash
xrocket-pay manifest > xrocket-pay-manifest.json
xrocket-pay describe list_invoice_payments --json > invoice-payments-reference.json
```

`manifest` includes the packaged endpoint contract, enriched with Python signatures. `describe ... --json` emits one compact endpoint/helper descriptor plus reference metadata. Use the latter when an integration only needs one selected operation.

`manifest` содержит встроенный контракт, дополненный Python-сигнатурами. `describe ... --json` возвращает компактное описание одного метода или помощника и служебные поля справки. Для точечного вопроса не нужно читать полный манифест.

### Metadata / Метаданные

- `manifest_format_version`: JSON format version, currently `1`. / Версия формата JSON, сейчас `1`.
- `sdk_version`: installed SDK version, `0.4.1` for this release. / Версия установленного SDK; у этой версии `0.4.1`.
- `version`: Pay API version in the full manifest, `1.0.0`; not the SDK version. / Версия Pay API в полном манифесте, `1.0.0`, а не версия SDK.
- `default_environment`: default client environment, `testnet`. CLI does not read the user's actual settings. / Окружение клиента по умолчанию, `testnet`; настройки приложения CLI не читает.
- `offline_reference`: always `true` for this reference. / Всегда `true` для этой справки.

### Endpoint and helper records / Записи методов и помощников

- `operations`: 42 endpoint records with `kind="endpoint"`; original contract fields include `name`, `method`, `path`, `query`, `pathParams`, `body`, `response`, `response_code`, `auth` and `deprecated`. CLI adds `category` and `python.sync` / `python.async`. / 42 записи REST-операций с указанными полями встроенного контракта, категорией и описаниями синхронного и асинхронного Python-методов.
- Python descriptors include `qualified_name`, `signature`, and the boolean field `async`. Signatures are inspected without instantiation, so `self` is present where applicable. / Описания Python содержат полное имя, сигнатуру и признак `async`. Экземпляры не создаются; у методов, где нужно, виден `self`.
- `helpers`: records with `kind="helper"`, `name`, `qualified_name`, `signature`, `async` and `summary`. They include exported functions and a curated selection of documented class methods, not arbitrary private attributes. / Записи публичных помощников с указанными полями, включая выборку документированных методов классов, но не произвольные приватные атрибуты.
- Annotations are not evaluated. Callable defaults are descriptive and omit nondeterministic memory addresses in JSON output. Do not execute signatures as code. / Аннотации не вычисляются. Callable-значения по умолчанию описаны текстом без непостоянных адресов памяти в JSON. Не выполняйте сигнатуры как код.

A simple local inspection of the saved JSON / Пример локального чтения сохранённого JSON:

```python
import json
from pathlib import Path

reference = json.loads(Path("xrocket-pay-manifest.json").read_text(encoding="utf-8"))
assert reference["offline_reference"] is True
print(reference["sdk_version"])
operation = next(item for item in reference["operations"] if item["name"] == "get_invoice")
print(operation["method"], operation["path"])
print(operation["python"]["async"]["signature"])
```

This manifest is a versioned **reference**, not a runtime capability check, a live OpenAPI download or authorization to perform an operation. It can contain DTO names rather than every expanded model constraint. For actual request shapes use `xrocket_pay.types` and the official REST docs. New metadata fields may be added; do not rely on key order.

Это версионируемая **справка**, а не проверка доступности операции, актуальная скачанная OpenAPI-схема или разрешение на выполнение действий. Встроенный контракт может содержать имена DTO вместо полного раскрытия ограничений моделей. Для тел запросов смотрите `xrocket_pay.types` и официальную документацию. Новые поля могут добавляться; не полагайтесь на порядок ключей.

## Errors and limits / Ошибки и ограничения

Unknown commands, arguments or names return exit code `2`. An unreadable local manifest returns exit code `1`; reinstall the package if its bundled data is missing. This CLI has no token option and does not report account balances or authorize money transfers.

Неизвестные команды, аргументы или имена завершаются кодом `2`. Если локальный манифест не читается, возвращается код `1`; попробуйте переустановить пакет. CLI не принимает токены, не выводит баланс приложения и не выполняет переводы.

[Main README / Основное руководство](../README.md) · [AI integration / Интеграция с ИИ](ai-integration.md) · [Current Pay REST API / Официальная документация](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api)
