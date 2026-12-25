# Integrating the SDK with AI coding assistants / Интеграция SDK с ИИ

This guide is public reference material for developers and coding assistants. It describes **xRocket Pay SDK 0.4.1**, an independent Python SDK for **xRocket Current Pay API v1.0.0**. It is not a request to create transactions, change application settings or disclose credentials.

Это открытая документация для разработчиков и ИИ-помощников. Она относится к **xRocket Pay SDK 0.4.1** — независимой Python-библиотеке для **xRocket Current Pay API v1.0.0**. Это не запрос на выполнение денежных операций, изменение параметров приложения или раскрытие ключей.

[Complete REST API reference / Все 42 REST-метода](api_reference.md) · [Complete helper reference / 78 помощников](helper_reference.md) · [Official xRocket API / Официальное API xRocket](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api)

## Discover the installed API / Найти точный метод установленного SDK

Install the published SDK release from [PyPI](https://pypi.org/project/xrocket-pay-sdk/0.4.1/). Use the [GitHub tag](https://github.com/nikita133724/xrocket-pay-sdk-python/releases/tag/v0.4.1) if a version-pinned source reference is needed.

Установите опубликованную версию SDK с PyPI. При необходимости посмотреть исходники именно этой версии используйте тег GitHub по ссылке выше.

```bash
pip install xrocket-pay-sdk==0.4.1
python -m xrocket_pay --version
xrocket-pay list
xrocket-pay helpers
xrocket-pay describe create_invoice --json
xrocket-pay manifest
```

The packaged CLI provides the 42 documented endpoints, actual Python sync/async signatures, query/path arguments, request DTO references, response schemas and authentication information. It performs no network calls, reads no credentials and never invokes the method being described. Prefer a targeted `describe` for one method. See [CLI guide](cli.md) and [llms.txt](../llms.txt) for structured navigation.

Встроенный CLI содержит 42 документированные операции, фактические синхронные и асинхронные сигнатуры, аргументы query/path, имена DTO запросов, схемы ответов и требования авторизации. Сеть и секреты не используются, описываемый метод не выполняется. Для одной операции достаточно `describe`. Структура справки описана в [руководстве CLI](cli.md) и [llms.txt](../llms.txt).

For request bodies, refer to the public DTOs in `xrocket_pay.types`. Use official JSON field names for bodies and Python snake_case for named method arguments. The provider's [Current Pay REST API documentation](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api) and actual enabled application responses determine current constraints, not speculation from SDK symbol names. Legacy and the separate Exchange trading API are not supported.

Для тела запроса используйте публичные типы из `xrocket_pay.types`, официальные имена JSON-полей, а для именованных Python-аргументов — snake_case. Текущие ограничения определяются [официальной документацией Current Pay API](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api) и фактическими ответами включённого приложения, а не догадками по названиям функций. Legacy и отдельный торговый Exchange API не поддерживаются.

## Integration choices / Выбор подходящей реализации

Choose only the functionality an application actually needs. All named methods/classes below exist in 0.4.1. The optional helper layer does not replace the ordinary REST clients.

Выбирайте только необходимый приложению функционал. Все приведённые ниже методы и классы есть в 0.4.1. Необязательные помощники дополняют обычных REST-клиентов.

| Goal / Задача | Public API and boundaries / Публичное API и ограничения |
|---|---|
| Client setup / Настройка клиента | `XRocketPay`, `AsyncXRocketPay`, optional `ClientConfig`: use explicit application configuration, reuse a long-lived client / Настройки задаются явно; клиент переиспользуется. [Config](config.md) |
| Fiat-priced crypto / Цена в фиате | `FiatPricer`, `AsyncFiatPricer`, `calculate_fiat_quote`, `calculate_fee_quote`; store the agreed quote, fee mode and amount / Сохраняйте курс, режим комиссии и сумму. [Pricing](pricing.md) |
| Fixed-price on-chain order / Фиксированный счёт с адресом | `prepare_checkout`, `create_checkout`, `async_create_checkout`, then `check_checkout` / `async_check_checkout`; creation is explicit, verification is read-only / Создание явное, проверка только читает API. [Checkout](checkout.md) |
| One invoice, two methods / Один счёт, два способа оплаты | `invoice_payment_link` formats the documented official Telegram link from trusted response; `attach_payment_address` / `async_attach_payment_address` creates an address for that same invoice, not a second order / Ссылка из доверенного ответа и адрес для того же счёта. [Invoice options](invoice_options.md) |
| Internal balance payment / Оплата с баланса xRocket | `check_internal_payment(client, terms, invoice_id, environment=saved_environment)` or `async_check_internal_payment`; separate from blockchain evidence / Отдельная проверка от on-chain оплаты. [Checkout](checkout.md) |
| Partial and general payment records / Частичная оплата и общая сводка | `underpayment_message` formats confirmed shortfall evidence under checkout rules; `get_invoice_summary`, `async_get_invoice_summary`, `summarize_invoice_payments` report observed amounts per currency, not fulfillment / Сообщение о подтверждённой недоплате и сведения по валютам, без выдачи услуги. [Summary](invoice_summary.md) |
| Multiple payouts / Массовые выплаты | `calculate_mass_payout_plan`, `plan_mass_payouts`, `async_plan_mass_payouts`, `reconcile_mass_payouts`. Planning and reconciliation never submit funds; only explicit REST operation `create_mass_payouts` does / План и сверка не отправляют средства. [Payouts](payouts.md) |
| Withdrawal / Вывод | `calculate_withdrawal_quote`, `quote_withdrawal`, `async_quote_withdrawal`, then optional `WithdrawalQuote.withdrawal_body(..., confirm=True)` produces data only. `create_withdrawal` is separate / Проверка и тело запроса не выводят средства. [Withdrawals](withdrawals.md) |
| Swap / Обмен | `calculate_swap_quote`, `quote_swap`, `async_quote_swap`; preview does not reserve price; `SwapQuote.swap_body` creates data only; `find_swap_by_client_id` / `async_find_swap_by_client_id` bounded lookup / Оценка не фиксирует цену; тело запроса не выполняет обмен; сверка ограничена. [Swaps](swaps.md) |
| Identifiers / Идентификаторы | `make_client_id`, `validate_client_id`, `client_id_field`, `client_id_payload`, `client_id_lookup`; use stable IDs and persist them before writes / Устойчивый ID сохраняется до операции. [IDs](identifiers.md) |
| Paginated reads / Постраничные списки | `iter_pages`, `async_iter_pages`, `collect_items`, `async_collect_items`; limits and invalid cursor are errors, never silently assume a complete result / При сбое или превышении лимита результат не считается полным. [Pagination](pagination.md) |
| Webhook / Вебхук | `verify_webhook` (full authenticated envelope), `verify_webhook_event` (safe typed routing metadata), `webhook_delivery_id`. Neither processes financial transitions / Проверка событий не выполняет денежные действия. [Webhooks](webhooks.md) |
| Telegram messages / Сообщения Telegram | Nine formatters in `xrocket_pay.telegram` such as `invoice_message`; produce HTML and optional inline keyboard JSON without sending a message / Готовый HTML и кнопки без отправки. [Telegram](telegram.md) |
| Diagnostics / Диагностика | Opt-in standard logger `xrocket_pay`; no raw traffic or secret dumps / Стандартный логгер, без вывода трафика и секретов. [Logging](logging.md) |

Use the installed CLI to obtain exact signatures before composing an integration. For example, `xrocket-pay describe MassPayoutPlan.payout_body`, `xrocket-pay describe SwapQuote.swap_body`, and `xrocket-pay describe Checkout.from_record` show documented helpers with their real arguments. No arbitrary Python names are evaluated.

Перед написанием интеграции получайте точные сигнатуры через установленный CLI. Например, команды `xrocket-pay describe MassPayoutPlan.payout_body`, `xrocket-pay describe SwapQuote.swap_body` и `xrocket-pay describe Checkout.from_record` покажут фактические аргументы. Произвольные Python-имена не исполняются.

## Example: prepare an order locally / Пример локальной подготовки заказа

This example prepares an immutable merchant reference and fixed checkout terms. It makes no API call or payment. The namespace and reference are illustrative, not account information.

Пример подготавливает неизменяемый идентификатор продавца и условия фиксированного заказа. Нет вызовов API или платежей. Пространство имён и ID условные и не относятся к аккаунту.

```python
from xrocket_pay import make_client_id, prepare_checkout

environment = "testnet"
client_id = make_client_id(
    namespace="example.merchant",
    operation="invoice",
    reference="order-123",
    environment=environment,
)
terms = prepare_checkout(
    client_invoice_id=client_id,
    asset="USDT",
    amount="0.1",
    network="TRX",
    expires_in_ms=3_600_000,
)
local_request = terms.invoice_body()
```

The application must select the network from the actual supported catalog and persist the approved terms before any explicit invoice creation. If one already exists, use the same invoice ID instead of generating another. Recovery uses a trusted server-side `Checkout.to_record()` / `Checkout.from_record` record followed by an authenticated status check. SDK serialization is not an entitlement database.

Приложение должно выбрать сеть из реального каталога и сохранить согласованные условия до явного создания счёта. Если счёт уже есть, используйте его ID, а не новый. Для восстановления предусмотрена доверенная серверная запись `Checkout.to_record()` / `Checkout.from_record` и последующая авторизованная сверка. Сериализация SDK не заменяет БД выдачи услуг.

## Financial and operational boundaries / Границы денежных операций

- **Credentials:** never place real tokens, addresses, user IDs, webhook signatures or personal financial records in prompts, source examples, logs or release archives. Pass the REST token from protected application configuration; pass the separate webhook secret only to the verifier. / **Ключи:** не помещайте реальные токены, адреса, ID пользователей, подписи и платёжные данные в промпты, исходники, логи и релизные архивы. REST-токен получайте из защищённых настроек, отдельный секрет — только в проверку вебхука.
- **Environments:** testnet by default. Choose production explicitly with the matching application token. / **Окружение:** testnet по умолчанию. Production включается явно с соответствующим ключом.
- **Amounts:** use decimal strings or Decimal, not float. Rate and fee quotes are snapshots, not guarantees. Never increase an already accepted price silently. / **Суммы:** только точные десятичные значения. Оценка курса и комиссии не является гарантией; не повышайте согласованную цену без явного решения.
- **Intent:** preserve one stable merchant ID per approved operation and the provider ID after a successful creation. A timeout or ambiguous error does not prove a failed write; reconcile the original operation and never generate a fresh ID merely to retry it. / **Намерение:** одна согласованная операция — один ID. Сохраняйте также ID провайдера. Тайм-аут не доказывает отказ; сначала сверяйте исходную операцию и не создавайте новый ID для повтора.
- **Finality:** successful HTTP means only a successful response, not necessarily funds settled. Invoice expiry has no webhook. Swap `failed` means manual review and can later become `completed` or `cancelled`; unknown statuses require conservative handling. / **Завершение:** 2xx не означает окончательного перевода денег. При истечении счёта вебхук не приходит. `failed` у обмена требует ручной проверки, возможен последующий `completed` или `cancelled`; неизвестные статусы требуют осторожной сверки.
- **Delivery:** receive exact raw webhook bytes, verify the signature before processing, save the app-scoped delivery ID atomically and acknowledge independently from merchant entitlement. Re-read authoritative provider status and make fulfillment unique per order. / **Доставка:** проверяйте подпись исходных байтов, атомарно сохраняйте ID события в пределах приложения, подтверждайте доставку отдельно от выдачи услуги. До выдачи сверяйте провайдера и исключайте двойную выдачу.
- **Scope:** explicit financial writes are separately authorized decisions by the integrating application. The SDK has no mandatory database, background polling, delivery scheduler, automatic swaps/refunds/payouts or restart recovery. It retries only eligible reads within the configured limit. / **Область SDK:** денежные записи допускаются только по явному разрешению приложения. Нет обязательной БД, фонового опроса, расписания выплат, автоматических обменов/возвратов/выплат или восстановления после рестарта. Ограниченно повторяется только допустимое чтение.

For application-side integration, follow the [production checklist](production.md) and use `httpx.MockTransport` for isolated tests. Review the [test report](test_report.md) before asserting that a specific live asset, network or payment method was tested. Mocks and testnet behavior cannot establish universal production availability.

Для интеграции приложения смотрите [чек-лист production](production.md) и используйте `httpx.MockTransport` для изолированных тестов. Перед заявлением о проверенной реальной валюте, сети или способе оплаты изучите [отчёт тестирования](test_report.md). Моки и testnet не гарантируют одинаковую доступность во всех production-приложениях.
