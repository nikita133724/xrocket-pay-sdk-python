# xRocket Pay SDK (Python)

**PyPI / Установка:** [xrocket-pay-sdk](https://pypi.org/project/xrocket-pay-sdk/)

**Official xRocket Pay API / Официальный API xRocket:** [Current Pay REST API](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api)

**Full SDK reference / Полный справочник SDK:** [42 REST methods](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/docs/api_reference.md) · [78 helper entries](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/docs/helper_reference.md)

**Independent, typed Python 3.11+ SDK for xRocket Current Pay API v1.0.0.** Version 0.4.2 exposes all 42 documented REST operations through matching synchronous and asynchronous clients. The sole runtime dependency is HTTPX.

**Независимый типизированный Python SDK для актуального xRocket Current Pay API v1.0.0.** Версия 0.4.2 охватывает все 42 документированные REST-операции через синхронный и асинхронный клиенты. Для работы нужны Python 3.11+ и HTTPX.

[PyPI](https://pypi.org/project/xrocket-pay-sdk/0.4.2/) · [GitHub release v0.4.2](https://github.com/nikita133724/xrocket-pay-sdk-python/releases/tag/v0.4.2) · [Changelog / Изменения](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/CHANGELOG.md) · [Security / Безопасность](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/SECURITY.md)

Not affiliated with or endorsed by xRocket. Current Pay API only: the deprecated Legacy API and the separate Exchange trading API are outside scope. The SDK has no merchant database, background payment jobs or mandatory Telegram bot.

Неофициальная библиотека, не связанная с xRocket. Устаревший Legacy API и отдельный торговый Exchange API не входят в область SDK. В библиотеке нет БД продавца, фоновых денежных операций или обязательной привязки к Telegram-боту.

## Installation / Установка

Recommended installation of the published release / Рекомендуемая установка опубликованной версии:

```bash
pip install xrocket-pay-sdk==0.4.2
```

With a virtual environment activated, use `python -m pip` instead of `pip` if you need to select a specific Python interpreter. Verify the installed distribution without connecting to xRocket:

Если нужно выбрать конкретный интерпретатор Python в активном виртуальном окружении, используйте `python -m pip` вместо `pip`. Проверка установленной версии не требует подключения к xRocket:

```bash
python -m xrocket_pay --version
xrocket-pay --help
```

The PyPI distribution is called `xrocket-pay-sdk`, but the import name is `xrocket_pay`. You can optionally install the same release's tagged source from GitHub:

Имя пакета на PyPI — `xrocket-pay-sdk`, а имя при импорте — `xrocket_pay`. При необходимости можно установить исходники того же тега из GitHub:

```bash
python -m pip install git+https://github.com/nikita133724/xrocket-pay-sdk-python.git@v0.4.2
```

## Quick start / Быстрый старт

### Public endpoints / Публичные методы

The default environment is testnet. Public health, currency catalog and rates do not require a Pay API token. These example calls use the network, unlike the CLI.

По умолчанию используется testnet. Проверка доступности API, каталог валют и курсы не требуют токена Pay API. В отличие от CLI, эти вызовы обращаются к сети.

```python
from xrocket_pay import XRocketPay

with XRocketPay() as pay:
    health = pay.health()
    currencies = pay.list_currencies(kind="crypto")
    rates = pay.get_rates(base="RUB", assets=["USDT"])
```

Currency and network availability are determined by the current provider response. Do not hard-code universal lists of supported pairs.

Доступность валют и сетей определяется текущим ответом провайдера. Не считайте фиксированный список пар универсальным.

### Authenticated sync or async calls / Авторизованные синхронные или асинхронные вызовы

Create an application in xRocket with API Version **Current** and use its REST Bearer token. A testnet token is valid only on testnet. The environment variable below is an example of application-owned configuration, not a required SDK variable. The package does not read `.env` files or credentials implicitly.

В xRocket создайте приложение и убедитесь, что версия API — **Current**. Для закрытых методов нужен REST Bearer-токен именно этого приложения. Токен тестнета подходит только для testnet. Имя переменной ниже условное: источник настроек выбирает разработчик. SDK не читает `.env` или ключи неявно.

```python
import os
from xrocket_pay import XRocketPay, AsyncXRocketPay

def read_balances():
    with XRocketPay(
        token=os.environ["MY_XROCKET_TESTNET_TOKEN"],
        environment="testnet",
    ) as pay:
        return pay.get_balances()

async def read_balances_async():
    async with AsyncXRocketPay(
        token=os.environ["MY_XROCKET_TESTNET_TOKEN"],
        environment="testnet",
    ) as pay:
        return await pay.get_balances()
```

The methods have the same names in both clients. Reuse a long-lived client in real applications; close it using a context manager, `close()` or `await aclose()`. For production, explicitly set `environment="production"` and supply the correct application token from secure storage. For reusable settings, see [ClientConfig / Конфигурация](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/docs/config.md).

Имена методов одинаковы в обоих клиентах. В рабочем приложении переиспользуйте клиент и закрывайте его через контекстный менеджер, `close()` или `await aclose()`. Для production явно выберите `environment="production"` и передайте соответствующий токен из защищённого хранилища. Повторно используемые настройки описаны в руководстве ClientConfig выше.

### Request and response types / Типы запросов и ответов

REST method bodies use official JSON names such as `clientInvoiceId` and `priceAmount`; Python query arguments use names such as `client_invoice_id`. Request and response definitions are available in `xrocket_pay.types`. Values remain plain JSON structures, including unknown response fields. Use decimal strings or `decimal.Decimal` for amounts, never binary floats.

Тела запросов используют официальные имена JSON, например `clientInvoiceId` и `priceAmount`; аргументы Python для query-параметров имеют вид `client_invoice_id`. Типы находятся в `xrocket_pay.types`. Ответы остаются обычными JSON-совместимыми структурами с сохранением неизвестных полей. Для сумм используйте десятичные строки или `decimal.Decimal`, а не float.

## Local reference / Локальная справка

You can inspect all 42 REST operations and exported helper functions without a token or network connection. The reference is generated from the installed SDK's embedded endpoint manifest and actual Python signatures.

Можно посмотреть все 42 REST-операции и функции-помощники без токена и интернета. Справка берёт контракт из манифеста установленного пакета, а сигнатуры — из фактического Python-кода.

```bash
xrocket-pay list
xrocket-pay list --category invoices
xrocket-pay describe create_invoice
xrocket-pay helpers
xrocket-pay describe FiatPricer.quote_with_fee
xrocket-pay describe create_invoice --json
xrocket-pay manifest
```

All commands are informational. No supplied method name is executed. See the [CLI guide / Справочник CLI](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/docs/cli.md) and [AI integration guide / Интеграция с ИИ](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/docs/ai-integration.md).

Все команды информационные: указанное имя API-метода или помощника не запускается. Подробнее — в руководствах CLI и интеграции с ИИ по ссылкам выше.

## Working with payments / Работа с оплатами

### Fiat prices, crypto invoices and fees / Цена в фиате, счёт в крипте, комиссии

`FiatPricer` and `AsyncFiatPricer` cache public exchange rates with a configurable TTL. The default 0.5% rate adjustment benefits the payer; it is not the application commission. Use `quote_with_fee(..., fee_mode="merchant_absorbs")` or `fee_mode="preserve_net"` when you need an explicit, app-specific fee calculation. This quote helper also needs authenticated app information.

`FiatPricer` и `AsyncFiatPricer` кешируют публичные курсы с настраиваемым TTL. Корректировка курса по умолчанию на 0,5% сделана в пользу плательщика и не является комиссией приложения. При необходимости учесть комиссию приложения используйте `quote_with_fee` с режимом `merchant_absorbs` (комиссия за счёт продавца) или `preserve_net` (расчёт цены для целевой чистой суммы). Для расчёта с комиссией также нужно прочитать авторизованную информацию о приложении.

```python
from xrocket_pay import XRocketPay, FiatPricer

with XRocketPay(environment="testnet") as pay:
    pricer = FiatPricer(pay, ttl_seconds=60, margin_percent="0.5")
    quote = pricer.quote("100", fiat="RUB", asset="USDT", places=6)
    body = quote.invoice_body(client_invoice_id="example-order-001")
    # body is data only. / Только данные запроса.
```

Persist the agreed amount, currency, rate and expected net amount when applicable. Do not silently reprice an existing order. The authenticated method `create_invoice(body)` is a separate explicit operation, which the example does not call. See [pricing / Курсы и комиссии](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/docs/pricing.md).

Сохраняйте согласованные сумму, валюту, курс и при необходимости ожидаемую чистую сумму. Не меняйте цену существующего заказа автоматически. `create_invoice(body)` — отдельная явная авторизованная операция, которая не запускается в примере.

### Fixed orders and payment methods / Фиксированные заказы и способ оплаты

Use `prepare_checkout` to prepare terms locally. After saving the order reference, the application may explicitly create the invoice and its payment address with `create_checkout`, or create one invoice using the normal invoice endpoint, show the validated `invoice_payment_link` and attach the address to that **same** invoice using `attach_payment_address`. Async counterparts are provided.

`prepare_checkout` подготавливает условия без сетевых обращений. После сохранения идентификатора заказа приложение может явно создать счёт и адрес через `create_checkout` либо создать один счёт обычным методом API, показать проверенную ссылку `invoice_payment_link` и подключить адрес для **того же счёта** через `attach_payment_address`. Есть асинхронные аналоги.

```python
from xrocket_pay import prepare_checkout

# Illustrative network; use the current catalog in your application.
# Пример сети; в приложении используйте актуальный каталог.
terms = prepare_checkout(
    client_invoice_id="example-order-002",
    asset="USDT",
    amount="0.1",
    network="TRX",
    expires_in_ms=3_600_000,
)
body = terms.invoice_body()
```

A payment address belongs to an invoice, not to an arbitrary permanent application wallet. An address or a minimum from the API is not proof of settlement and does not permit increasing the agreed price. Persist the returned `Checkout.to_record()` in trusted server-side storage; restore with `Checkout.from_record(...)` and recheck the provider before granting paid service.

Адрес создаётся для счёта, а не как произвольный постоянный кошелёк приложения. Сам адрес и указанный API минимум не подтверждают оплату и не разрешают повышать согласованную цену. Сохраняйте `Checkout.to_record()` в защищённом серверном хранилище, восстанавливайте через `Checkout.from_record(...)` и сверяйте состояние провайдера до выдачи услуги.

Use `check_checkout` / `async_check_checkout` for blockchain checkout and `check_internal_payment` / `async_check_internal_payment` for payment from an xRocket balance. You can report a confirmed underpayment; instruct the payer to send the remainder only after explicit confirmation that the same invoice still accepts additional funds. Overpayment, pending, expired, unknown and conflicting evidence require reconciliation. These helpers neither issue the service nor refund money.

Для оплаты по адресу используйте `check_checkout` / `async_check_checkout`, а для оплаты с баланса xRocket — `check_internal_payment` / `async_check_internal_payment`. О подтверждённой недоплате можно уведомить плательщика; просить доплату следует лишь при явной проверке, что тот же счёт всё ещё принимает дополнительный платёж. Переплата, ожидающие операции, истечение срока, неизвестные и противоречивые данные требуют сверки. Помощники не выдают услугу и не возвращают деньги.

[Checkout / Проверка оплаты](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/docs/checkout.md) · [Invoice payment options / Один счёт, два способа оплаты](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/docs/invoice_options.md) · [Payment address / Адрес оплаты](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/docs/payment_address.md)

## API coverage and integration guides / Операции API и руководства

| Area / Область | What is included / Что доступно |
|---|---|
| Application / Приложение | Health, app info, balances, currency catalog, rates / Доступность API, приложение, баланс, валюты, курсы |
| Invoices / Счета | Create, get, list, delete, payment records and addresses / Создание, получение, список, отмена, записи оплат, адреса |
| Cheques / Чеки | Personal, multi and deprecated Current cheque methods / Персональные, мульти- и устаревшие чеки Current API |
| Payouts / Трансферы | Single and mass payouts, status and lists / Одиночные и массовые выплаты, статусы и списки |
| Withdrawals / Выводы | Network, quotas, creation, lookup, lists and links / Сети, лимиты, создание, сверка, списки и ссылки |
| Swaps / Обмен | Asset discovery, route, estimate, creation, status and lists / Направления, лимиты, оценка, создание, статус и список |
| Webhooks / Вебхуки | HMAC verification, raw event and typed routing metadata / Проверка HMAC, исходное событие, типизированные метаданные |

Optional helpers complement the low-level REST methods without owning application state / Опциональные помощники дополняют REST-методы, не владея состоянием приложения:

- [Mass payout planning / Подготовка массовых выплат](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/docs/payouts.md): `plan_mass_payouts`, `async_plan_mass_payouts`, `reconcile_mass_payouts`. Exact nominal requirement, available balance and per-entry reconciliation / Точные суммы, доступный баланс и сверка каждой записи.
- [Withdrawal preflight / Проверка вывода](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/docs/withdrawals.md): `quote_withdrawal`, `async_quote_withdrawal`. Network, minimum, fee asset, precision and available balance / Сеть, минимум, валюта комиссии, точность и доступные средства.
- [Swap quote / Расчёт обмена](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/docs/swaps.md): `quote_swap`, `async_quote_swap`, `find_swap_by_client_id`. Exact-in, exact-out, current limits and bounded reconciliation; estimate is not a reservation / Обе стороны расчёта, актуальные лимиты и ограниченная сверка; курс не фиксируется.
- [Invoice payment summary / Сводка оплат](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/docs/invoice_summary.md): `get_invoice_summary`, `async_get_invoice_summary`, `summarize_invoice_payments`. Observed gross and net totals by currency, no entitlement decision / Подтверждённые денежные данные по валютам, без решения о выдаче услуги.
- [Identifier helper / Идентификаторы](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/docs/identifiers.md): `make_client_id`, `client_id_field`, `client_id_payload`, `client_id_lookup`. Persist IDs before writes; reuse the original ID during reconciliation / Сохраняйте ID до изменения средств и используйте исходный ID при сверке.
- [Pagination / Постраничное чтение](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/docs/pagination.md): `iter_pages`, `async_iter_pages`, `collect_items`, `async_collect_items`. Bounded traversal without hidden polling / Ограниченный обход списков без скрытого опроса.
- [Webhooks / Вебхуки](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/docs/webhooks.md): `verify_webhook`, `verify_webhook_event`, `webhook_delivery_id`. Authenticate exact incoming bytes before processing; route and reconcile separately / Проверяйте исходные байты, затем маршрутизируйте событие и сверяйте отдельно.
- [Telegram templates / Шаблоны Telegram](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/docs/telegram.md): nine optional pure formatting helpers for HTML message text and inline buttons / Девять функций оформления HTML-сообщений и кнопок. No client or message sending / Без запуска клиента и отправки сообщений.
- [Logging / Журналирование](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/docs/logging.md): opt-in technical diagnostics / Необязательная безопасная техническая диагностика.

## Production integration / Интеграция в рабочее приложение

The SDK performs no background payment, polling, payout, refund, retry of unsafe writes, or persistence. It provides bounded retries for safe reads, configurable timeouts, response size limits and explicit request methods. Your application owns scheduling, secrets, transactional storage, authorization, idempotency and recovery.

SDK не запускает денежные действия, опрос, выплаты, возвраты, повтор опасных записей или постоянное хранение в фоне. Предусмотрены ограниченные повторы безопасного чтения, тайм-ауты, лимит размера ответа и явные запросы. Расписание, секреты, транзакционное хранилище, разрешения, идемпотентность и восстановление остаются за приложением.

- Persist an immutable intended operation ID, app/environment, approved amounts and returned provider IDs. An ambiguous timeout is not a failed payment. Reconcile the original operation before considering another call. / Сохраняйте неизменяемый ID операции, приложение, окружение, согласованные суммы и ID провайдера. Неизвестный результат тайм-аута не означает отказ. Сначала сверяйте исходную операцию.
- HTTP success is not settlement. Check the resource's documented status and relevant evidence. A swap in `failed` needs manual review: only `completed` and `cancelled` are terminal. / Успешный HTTP-ответ не подтверждает завершение расчётов. Проверяйте статус и доказательства. `failed` у обмена означает ручную проверку; конечны `completed` и `cancelled`.
- Use the dedicated webhook secret; keep it separate from the REST token. Atomically persist app-scoped delivery IDs and make fulfillment idempotent. / Секрет вебхука должен быть отдельным от REST-токена. Атомарно сохраняйте ID доставки в пределах приложения и исключайте повторную выдачу услуги.
- Quotes are snapshots, not guarantees of price, network support, authorization or future fees. Validate exact recipient, address, asset, network and approved amount before financial writes. / Оценка — снимок, а не гарантия цены, сети, разрешения или будущей комиссии. Перед денежной записью проверяйте получателя, адрес, валюту, сеть и согласованную сумму.
- Never commit credential files or personal payment records, log raw HTTP bodies or dump traceback locals containing secrets. Use private security reporting. / Не публикуйте секреты и личные платёжные данные, не записывайте сырые тела HTTP и локальные переменные traceback с секретами. Сообщайте о проблемах безопасности приватно.

Normal SDK method failures use `XRocketError` subclasses: `APIError`, `TransportError`, `ProtocolError`, `AuthenticationError`. Inspect the documented problem type on `APIError.type` and the real HTTP status on `APIError.status_code`; respect `retry_after`. Where present, `ambiguous=True` means the outcome may be unknown. Helper validation errors may also be `ValueError` or dedicated helper exceptions. Never log the entire provider error object or assume a retry is safe from HTTP status alone.

Ошибки обычных запросов представлены наследниками `XRocketError`: `APIError`, `TransportError`, `ProtocolError`, `AuthenticationError`. Тип ошибки провайдера доступен в `APIError.type`, фактический HTTP-статус — в `APIError.status_code`; учитывайте `retry_after`. При наличии `ambiguous=True` результат операции может быть неизвестен. Проверки помощников могут вернуть `ValueError` или специализированные исключения. Не записывайте полный объект ошибки и не определяйте безопасность повтора только по HTTP-коду.

See the [production checklist / Чек-лист production](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/docs/production.md), [configuration / Настройки](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/docs/config.md), [test report / Проверенные сценарии](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/docs/test_report.md) and [testnet guide / Тестнет](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/docs/testnet.md). Offline mock coverage is not proof that each currency/network combination works in an enabled production application.

Офлайн-тесты не доказывают, что каждая пара валюта/сеть доступна в конкретном production-приложении; проверенные сценарии и ограничения указаны в отчёте.

## Development and references / Разработка и источники

For repository contributors only / Только для работы с исходниками:

```bash
python -m pip install -e '.[dev]'
python -m pytest
```

The source distribution's optional isolated testnet lab has separate requirements; installing the core SDK does not install those tools or require access to any test account. See the [release checklist / Проверка публикации](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/docs/release.md). Do not run live tests against real funds.

Отдельный исходный стенд тестнета имеет свои зависимости; для основного SDK они и доступ к тестовым аккаунтам не нужны. Не запускайте живые тесты с реальными средствами.

- [Official Current Pay API / Официальный REST API](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api)
- [Official webhook documentation / Вебхуки](https://docs.xrocket.exchange/api/pay/webhooks)
- [Webhook signature / Подпись](https://docs.xrocket.exchange/api/pay/webhooks/signature)
- [Machine-readable SDK reference / Справка для ИИ](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/llms.txt)
- [License / Лицензия MIT](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/LICENSE)

## API contract monitoring / Мониторинг API

The repository checks the public xRocket API daily; learn how to review changes in the [maintainer guide](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/.github/API_WATCH.md). / Репозиторий ежедневно сверяет открытый API xRocket; порядок проверки изменений описан в [руководстве сопровождающего](https://github.com/nikita133724/xrocket-pay-sdk-python/blob/main/.github/API_WATCH.md).
