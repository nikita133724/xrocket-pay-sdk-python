# Local CLI reference / Локальная справка

## Русский

После установки SDK доступны обе формы запуска:

```bash
python -m xrocket_pay --help
xrocket-pay --help
```

Команда **не вызывает API**, не создаёт клиентов, не запрашивает токены и не читает `.env`. Она только показывает справку из установленной версии SDK. Список операций берётся из встроенного манифеста Current Pay API, а сигнатуры — из фактических Python-методов.

```bash
xrocket-pay --version
xrocket-pay list
xrocket-pay list --category invoices
xrocket-pay describe get_invoice
xrocket-pay describe list_invoice_payments
xrocket-pay describe create_withdrawal
xrocket-pay helpers
xrocket-pay describe prepare_checkout
xrocket-pay describe FiatPricer.quote_with_fee
xrocket-pay describe invoice_message
xrocket-pay manifest
xrocket-pay describe create_invoice --json
xrocket-pay describe Checkout.from_record --json
```

Категории REST: `public`, `app`, `invoices`, `cheques`, `payouts`, `withdrawals`, `swaps`. Наличие метода в справке не означает, что операция разрешена в приложении или доступна в конкретной сети. Устаревшие методы чеков (в составе Current API) отмечены отдельно.

`describe` показывает синхронную и асинхронную сигнатуры, HTTP-метод и путь, необходимость Bearer-токена, тип тела запроса при его наличии и соответствие имён аргументов Python параметрам JSON API. Для утилит SDK выводятся представление сигнатуры и документация. Команда с неизвестным методом завершится с кодом 2.

### Машиночитаемая справка для ИИ и инструментов

Команды `xrocket-pay manifest` (или `python -m xrocket_pay manifest`) и `xrocket-pay describe METHOD_OR_HELPER --json` выводят ровно один JSON-объект в stdout, без поясняющего текста. Первый содержит полный встроенный контракт, дополненный фактическими сигнатурами установленного SDK; второй компактно описывает выбранную операцию или помощник.

- `manifest_format_version`: версия формата CLI-справки (начиная с 1).
- `sdk_version`: версия установленного Python-пакета, а `version` в полном манифесте относится к версии Pay API.
- `default_environment`: среда клиента по умолчанию (`testnet`); настройки текущего приложения CLI не читает.
- `operations`: все 42 операции из встроенного контракта, включая `method`, `path`, `auth`, `deprecated`, аргументы, тела запросов и схемы ответов. Поля `category` и `python.sync` / `python.async` добавлены CLI; у каждой сигнатуры есть `qualified_name`, `signature` и логический признак `async`.
- `helpers`: имена публичных функций и документированных методов классов, полное Python-имя, сигнатура, признак `async` и краткое описание. Callable defaults описаны текстом без адресов памяти; это не исполняемые выражения.

У записи операции `kind="endpoint"`, у помощника `kind="helper"`. Сигнатуры методов клиента представлены без создания экземпляра (включают `self`), аннотации не вычисляются. Не воспринимайте сведения справки как разрешение на выполнение действий: доступность валют, сетей, права приложения, комиссии и состояние операции определяются xRocket. Новые поля справки могут добавляться; не полагайтесь на порядок ключей.

Справка не отправляет платежи, не создаёт счета, не выполняет запросы баланса и не отправляет сообщения в Telegram. Для использования методов приложения смотрите [основную документацию](../README.md) и [официальный REST API](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api).

## English

After installing the package, run either `python -m xrocket_pay --help` or `xrocket-pay --help`. Both invoke the same **offline** reference.

- `xrocket-pay --version` prints the installed SDK version.
- `xrocket-pay list` lists all documented REST operations in the packaged manifest, grouped by API category.
- `xrocket-pay list --category withdrawals` narrows the list.
- `xrocket-pay describe METHOD` displays exact installed client signatures, HTTP method and path, authorization requirements, request-body DTO name where applicable, and Python-to-wire parameter names.
- `xrocket-pay helpers` lists exported helper functions and documented helper methods, e.g. `xrocket-pay describe FiatPricer.quote_with_fee`.
- `xrocket-pay manifest` emits one compact, deterministic JSON object, preserving the complete embedded 42-operation API contract and augmenting it with actual installed signatures for sync and async Python methods, plus exported helper references.
- `xrocket-pay describe METHOD_OR_HELPER --json` emits one JSON descriptor from the same reference. Use it when the whole manifest is unnecessary.

For consumption by AI or other tooling, the manifest includes `manifest_format_version` (initially 1), `sdk_version`, `default_environment` (testnet), `offline_reference`, the embedded API metadata and operations, and a `helpers` array. API `version` is separate from the Python package version. Each endpoint preserves its embedded contract fields and adds `kind="endpoint"`, `category`, and `python.sync` / `python.async` descriptors (`qualified_name`, `signature`, `async`). Helpers use `kind="helper"`, `name`, `qualified_name`, `signature`, `async`, and `summary`. Signatures describe methods without instantiating the client; `self` is present where applicable. Callable defaults are descriptive and omit memory addresses. Annotations are not evaluated. Treat this as local reference data, not permission to execute operations or proof that a given application/network supports a feature. New fields may be added; do not rely on property order.

No internet, API credentials, database or external executable is required. This tool is a reference, not a financial or operational shell. It neither instantiates clients nor invokes any listed function. The [official Current Pay REST API](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api) remains the source for server rules, limits and supported operations.