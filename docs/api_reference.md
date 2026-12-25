# REST API reference / Полный справочник REST API

[README / Главная](../README.md) · [Helper reference / Помощники](helper_reference.md) · [CLI / Локальная справка](cli.md) · [AI integration / Интеграция ИИ](ai-integration.md) · [Official xRocket Current Pay API / Официальный API xRocket](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api)

**SDK 0.4.1 · Current Pay API v1.0.0 · Python 3.11+ · 42 operations · sync & async.** This reference describes the published SDK, not all possible provider-side capabilities. The provider determines current asset/network availability, quotas and app permissions.

**SDK 0.4.1 · Current Pay API v1.0.0 · Python 3.11+ · 42 операции · sync и async.** Справочник описывает опубликованную библиотеку, а не гарантирует доступность всех операций на стороне провайдера. Актуальные валюты, сети, лимиты и права определяются xRocket.

## Setup and safe examples / Настройка и безопасные примеры

```bash
pip install xrocket-pay-sdk==0.4.1
xrocket-pay --version
xrocket-pay list
xrocket-pay describe create_invoice --json
```

All examples below are **illustrations**, not instructions to execute monetary operations. Variables such as invoice IDs, recipient IDs, addresses, tokens and amounts are placeholders: supply actual approved values in the integrating application. The SDK does not search for your configuration. Tokens for testnet and production are distinct.

Все примеры ниже **иллюстративные**, а не команды для выполнения денежных операций. ID счетов, получателей, адреса, ключи и суммы в примерах условны: приложение передаёт собственные согласованные значения. SDK не ищет конфиг самостоятельно. Для testnet и production используются разные токены.

```python
import os
from xrocket_pay import XRocketPay, AsyncXRocketPay

# Read-only API examples / Примеры чтения API.
with XRocketPay(token=os.environ["MY_TESTNET_TOKEN"], environment="testnet") as pay:
    info = pay.get_app_info()

def read_production():
    with XRocketPay(token=os.environ["MY_PRODUCTION_TOKEN"], environment="production") as pay:
        return pay.get_app_info()

async def read_testnet_async():
    async with AsyncXRocketPay(token=os.environ["MY_TESTNET_TOKEN"], environment="testnet") as pay:
        return await pay.get_app_info()
```

The methods in this reference have the same names in both clients: call them directly on a synchronous client, or await them on an asynchronous client. Reuse clients and close them. JSON names in bodies are the provider's camelCase; named Python query arguments use snake_case. Monetary amounts use exact strings or Decimal, not float. Responses are ordinary JSON-compatible structures (typed DTO annotations describe known fields).

Методы одинаково называются у обоих клиентов: у синхронного вызывайте их напрямую, у асинхронного — через await. Переиспользуйте и закрывайте клиенты. Имена полей тела соответствуют camelCase провайдера, аргументы query в Python — snake_case. Суммы задавайте строками или Decimal, не float. Ответы — обычные JSON-совместимые структуры; типизированные DTO описывают известные поля.

> **Money safety / Денежные операции.** A successful HTTP response is not proof of settlement. Persist a stable merchant operation ID and approved terms before writing; if a write has an ambiguous result, reconcile the original operation without automatically repeating or generating a new ID. Unknown statuses require conservative handling. The application's own authorization, persistent storage, accounting and idempotent fulfillment remain its responsibility. / Успешный HTTP-ответ не доказывает завершение расчётов. Сохраните устойчивый ID и согласованные условия до запроса; при неоднозначном результате сверяйте исходную операцию без автоматического повтора или нового ID. Неизвестные статусы требуют осторожной сверки. Авторизация, БД, учёт и однократная выдача услуги остаются ответственностью приложения.

> **Errors / Ошибки.** SDK uses `XRocketError` subclasses: `APIError`, `TransportError`, `ProtocolError`, `AuthenticationError`. For `APIError`, use `status_code`, `type`, `retry_after` and `ambiguous` where present. It automatically retries only eligible reads within the configured limit; do not assume a write failed on timeout or 5xx. / SDK использует указанные наследники `XRocketError`. Для `APIError` смотрите названные поля. Автоматически повторяются только допустимые чтения в пределах настроенного лимита; тайм-аут или 5xx не означают, что денежная операция не состоялась.

See [configuration / настройки](config.md), [production / боевое применение](production.md), [webhooks / вебхуки](webhooks.md), [pricing / курсы и комиссии](pricing.md), and [verification report / отчёт проверок](test_report.md). Official specifications: [production Swagger](https://pay.api.xrocket.exchange/api/docs/), [testnet Swagger](https://pay.api.testnet.xrocket.exchange/api/docs/), [webhook signature](https://docs.xrocket.exchange/api/pay/webhooks/signature).

## Method index / Оглавление методов

**[Public / Публичные методы](#public--публичные-методы)** (3): [`health`](#health), [`list_currencies`](#list_currencies), [`get_rates`](#get_rates).

**[App / Приложение](#app--приложение)** (2): [`get_app_info`](#get_app_info), [`get_balances`](#get_balances).

**[Invoices / Счета](#invoices--счета)** (6): [`create_invoice`](#create_invoice), [`list_invoices`](#list_invoices), [`get_invoice`](#get_invoice), [`delete_invoice`](#delete_invoice), [`list_invoice_payments`](#list_invoice_payments), [`create_invoice_payment_address`](#create_invoice_payment_address).

**[Cheques / Чеки](#cheques--чеки)** (15): [`create_cheque`](#create_cheque), [`list_cheques`](#list_cheques), [`update_cheque`](#update_cheque), [`delete_cheque`](#delete_cheque), [`get_cheque`](#get_cheque), [`create_personal_cheque`](#create_personal_cheque), [`list_personal_cheques`](#list_personal_cheques), [`update_personal_cheque`](#update_personal_cheque), [`delete_personal_cheque`](#delete_personal_cheque), [`get_personal_cheque`](#get_personal_cheque), [`create_multi_cheque`](#create_multi_cheque), [`list_multi_cheques`](#list_multi_cheques), [`update_multi_cheque`](#update_multi_cheque), [`delete_multi_cheque`](#delete_multi_cheque), [`get_multi_cheque`](#get_multi_cheque).

**[Payouts / Выплаты](#payouts--выплаты)** (4): [`create_payout`](#create_payout), [`list_payouts`](#list_payouts), [`get_payout`](#get_payout), [`create_mass_payouts`](#create_mass_payouts).

**[Withdrawals / Выводы](#withdrawals--выводы)** (5): [`create_withdrawal`](#create_withdrawal), [`list_withdrawals`](#list_withdrawals), [`get_withdrawal`](#get_withdrawal), [`get_withdrawal_quotas`](#get_withdrawal_quotas), [`create_withdrawal_link`](#create_withdrawal_link).

**[Swaps / Обмен](#swaps--обмен)** (7): [`create_swap`](#create_swap), [`estimate_swap`](#estimate_swap), [`list_swaps`](#list_swaps), [`get_swap_assets_in`](#get_swap_assets_in), [`get_swap_assets_out`](#get_swap_assets_out), [`get_swap_params`](#get_swap_params), [`get_swap`](#get_swap).

## Public / Публичные методы

Use `pay` for an already-open `XRocketPay` (sync) or `AsyncXRocketPay` (async); method arguments and **resolved** result types are identical. In an async function, use `await pay.method(...)`. The examples define functions without calling them. / В примерах `pay` — уже открытый клиент; сигнатуры и типы полученного результата одинаковы для sync и async. В асинхронном коде используйте `await`. Определения функций ниже сами по себе ничего не отправляют.

No credentials required. Data belongs to the selected environment; a testnet asset or rate does not prove availability in production. / Токен не нужен. Ответ относится к выбранной среде и не гарантирует ту же доступность в другой.

### `health`

[GET /health](https://docs.xrocket.exchange/api/pay/reference/http/health-controller-health) · Public / Без токена.

```text
XRocketPay.health() -> HealthResponse
await AsyncXRocketPay.health() -> HealthResponse
```

Service availability in the chosen environment; no arguments or token. It does **not** check your token, balance or ability to accept payments. / Доступность API в выбранной среде; без параметров и токена. Не проверяет права приложения, баланс или работоспособность оплаты.

Returns / Ответ: `status: str` (`ok`, `error`, `shutting_down`). The SDK allows missing `info` (healthy components), `error` (unhealthy components) and `details` (component details); if supplied, these are lists of objects with `name: str`, `status: up | down` and optional `message: str`. / В SDK списки исправных компонентов, ошибок и подробностей необязательны; внутри имя, состояние и необязательное сообщение. Unknown/missing statuses or an HTTP/network error are not a successful check. / Неизвестный статус либо сетевая ошибка не означают, что проверка прошла.

```python
def example(pay):
    return pay.health()
```

### `list_currencies`

[GET /api/v1/currencies](https://docs.xrocket.exchange/api/pay/reference/http/currencies-controller-get-currencies) · Public / Без токена.

```text
XRocketPay.list_currencies(*, kind: str | None = None) -> list[CurrencyResponseDto]
await AsyncXRocketPay.list_currencies(*, kind: str | None = None) -> list[CurrencyResponseDto]
```

Discover assets and valid network codes, not a balance or fee quote. / Каталог валют и сетей, а не баланс и не расчёт комиссии.

**Query / Параметры:** optional `kind: str`: `crypto` or `fiat`; omit for the unfiltered catalog. / Необязательный фильтр по типу; без него запрашиваются все виды.

**Returns / Ответ:** list of objects / список объектов: `code: str` (ticker / код), `title: str` (display name / название), `kind: crypto | fiat` (category / вид), `networks: list` of objects with `code: str` (network code / код сети). The current DTO enumerates `TON, BSC, ETH, BTC, TRX, SOL, LTC`; select from the actual row for that asset, not the global enum. Catalog membership alone does not ensure every operation is enabled. / Выбирайте сеть из строки конкретной монеты; наличие в каталоге не гарантирует разрешение на каждую операцию.

```python
def example(pay):
    return pay.list_currencies(kind="crypto")
```

### `get_rates`

[GET /api/v1/rates](https://docs.xrocket.exchange/api/pay/reference/http/rate-controller-get-rates) · Public / Без токена.

```text
XRocketPay.get_rates(*, base: str | None = None, assets: Sequence[str] | None = None) -> list[RateResponseDto]
await AsyncXRocketPay.get_rates(*, base: str | None = None, assets: Sequence[str] | None = None) -> list[RateResponseDto]
```

**Query / Параметры:** optional `base: str` = fiat quote currency (provider default `USD`); optional `assets: Sequence[str]` = asset tickers; omit to leave the filter unset. Pass e.g. `["USDT"]`, not a bare string or empty list. / Базовая фиатная валюта по умолчанию USD; тикеры передаются непустым списком, пропуск снимает фильтр.

**Returns / Ответ:** list of `{currency: str, rate: str}`, one row per returned asset, not a dictionary keyed by ticker. With `base="RUB"`, USDT's `rate` means **rubles per one USDT**; select by `currency`, ensure a positive `Decimal`, then divide the ruble price by the rate. A missing row or unsupported base/asset (may be 404) is not a zero price. / Ответ содержит строки, а не словарь курсов. Найдите строку с нужным тикером; сумма в монетах = цена в рублях / курс. Пустая выборка или ошибка не равны нулю. This reads xRocket’s reference rate, not an invoice, exchange or locked quote. / Это справочный курс xRocket, а не счёт или гарантированный курс обмена.

```python
def example(pay):
    return pay.get_rates(base="RUB", assets=["USDT"])
```

## App / Приложение

Private reads: a Bearer token of the same xRocket application and environment is required. 401 means verify the token/environment, not retry with a different account. / Для этих методов нужен API-токен выбранного приложения и среды. При 401 проверьте токен и среду.

### `get_app_info`

[GET /api/v1/app-info](https://docs.xrocket.exchange/api/pay/reference/http/app-controller-get-app) · Bearer required / Нужен токен.

```text
XRocketPay.get_app_info() -> AppResponseDto
await AsyncXRocketPay.get_app_info() -> AppResponseDto
```

No arguments. Returns the app identified by the environment-specific API token: `id: str` (app ID), `name: str` (display name), `feePercents: int | float` (the provider's percentage on incoming transactions, not a fraction or withdrawal network fee). / Без параметров. Ответ содержит ID, название приложения и входящую комиссию в процентах. Например, значение 3 означает 3%, а не 0,03%. Метод только читает комиссию; менять её в xRocket он не может. No fee change is performed.

```python
def example(pay):
    return pay.get_app_info()
```

### `get_balances`

[GET /api/v1/balances](https://docs.xrocket.exchange/api/pay/reference/http/app-controller-get-app-balances) · Bearer required / Нужен токен.

```text
XRocketPay.get_balances() -> AppBalancesResponseDto
await AsyncXRocketPay.get_balances() -> AppBalancesResponseDto
```

No arguments. Returns `{"balances": [...]}` for **this app**, not the payer's balance. Each row has `asset: str` (ticker), `balance: str` (total), `available: str` (available), `holds: str` (reserved). / Без параметров. Для каждой монеты: код, общий баланс, доступно и зарезервировано. Это баланс приложения, не кошелька клиента. Use decimal arithmetic, not float; absence of an asset row is not a reservation or payment confirmation. / Суммы читайте через Decimal; ответ не резервирует деньги и не подтверждает оплату.

```python
def example(pay):
    return pay.get_balances()
```

## Invoices / Счета

Private methods; use a token for the app and environment that owns the invoice. / Все методы требуют API-токен того приложения и среды, где создан счёт.

#### Invoice identifiers / Идентификаторы счёта

`invoice_id` is xRocket's string `invoiceId`; `client_invoice_id` is your string `clientInvoiceId` (provider query limit: 100 characters each). At least one nonblank ID is required for get, delete, payment history and address creation. If both are passed, both must be valid; xRocket prioritizes `invoiceId`. They are **not** a pair of equality guards. / Нужен непустой ID xRocket либо сохранённый ID вашего заказа. При передаче обоих приоритет у ID xRocket: сервер не обещает проверять их совпадение. Bind the returned resource to the original order in the same environment / сверяйте ответ с записью заказа и средой.

#### Invoice resource / Структура счёта

Used by create, get and list. Fields required in the documented response DTO are listed below. The runtime validates selected identities and financial values rather than every possible DTO field; GET is not a full-schema validator. / Используется при создании, чтении и в списке. Ниже поля, обязательные в описании DTO. В рантайме SDK проверяет отдельные идентификаторы и денежные значения, а не все поля DTO; GET не является полной проверкой схемы.

- `id: str` provider invoice ID / ID xRocket; `priceCurrency: str` invoice price currency / валюта цены; `createdAt: str` timestamp / время создания.
- `status: str` — `active` accepting payment / принимает оплату; `paid` paid / оплачен; `partially_paid` partial / неполная оплата; `expired` expired / истёк; `cancelled` cancelled / отменён. Unknown values do not mean success / неизвестные значения не означают успех.
- `links: object`: `telegramBotLink: str` Telegram bot payment link; optional `telegramMiniAppLink: str` Mini App link and `webLink: str` web link. / Ссылка оплаты в боте; ссылки Mini App и сайта могут отсутствовать.

Optional response fields / Возможные дополнительные поля:

- `priceAmount: str` fixed price / фиксированная цена; `minPayment: str` open-amount minimum / минимум для произвольной суммы; `payCurrencies: list[str]` permitted payment currencies / допустимые валюты оплаты.
- `clientInvoiceId: str` your order ID / ваш ID; `description: str` invoice text / описание; `expiresIn: int` lifetime in ms / срок в мс; `expiresAt: str | None` absolute expiry, null for no expiry / момент истечения, null без срока.
- `callback, url, customer` are optional objects with the same nested field names/types described under `create_invoice`. / Вложенные поля как в теле создания счёта. Do not rely on every create option being echoed, e.g. `numPayments`; store the agreed terms. / Не ждите полного эха запроса; условия заказа храните сами.

#### Payment resource / Структура платежа

One invoice can have multiple payment attempts. Pay attention to three separate states: invoice, payment, transaction. / У счёта могут быть разные попытки оплаты. У счёта, платежа и транзакции разные состояния.

- **Payment / Платёж:** required `status: str` (`pending, paid, expired, failed, cancelled`), `payAmount: str` gross payer total / всего заплатил клиент, `payCurrency: str` payer currency / валюта оплаты, `receiveAmount: str` merchant total **after** fees / зачислено после комиссии, `receiveCurrency: str` merchant currency (invoice price currency) / валюта зачисления, `transactions: list`. Optional `id: str` identifies this payment; `finalizedAt: str | None` marks finalization, not necessarily success / момент завершения сам по себе не означает успешную оплату.
- **Transaction / Транзакция:** required `id: str` provider ID, `createdAt: str` timestamp, `type: internal | blockchain` xRocket balance or on-chain, `status: pending | confirming | confirmed | failed`. / Обязательны ID, время, источник (баланс или блокчейн), состояние. Optional `payAmount, payCurrency, receiveAmount, receiveCurrency` are strings or null / суммы до и после комиссии и их валюты могут отсутствовать или быть null. Optional `finalizedAt: str | None`, `comment: str` payer's note / комментарий плательщика, and `payer: object` with optional `email, telegramId, telegramUsername` strings / необязательные данные плательщика.
- **On-chain / Блокчейн:** optional `tx: object` for `type="blockchain"` only; when present it contains `network: str`, `txHash: str`, `amount: str` (this transaction only), `currency: str`, `status: pending | confirming | confirmed | failed`. / В блокчейн-деталях находятся сеть, хеш, сумма именно этой транзакции, валюта и состояние в сети. No `tx` is required for an internal payment. An unknown status must never trigger automated fulfillment. / Для внутреннего платежа блокчейн-данных не требуется; неизвестный статус не основание выдавать услугу.

### `create_invoice`

[POST /api/v1/invoices](https://docs.xrocket.exchange/api/pay/reference/http/invoice-controller-create-invoice) · Bearer required / Нужен токен.

```text
XRocketPay.create_invoice(body: InvoiceCreateRequestDto) -> InvoiceDto
await AsyncXRocketPay.create_invoice(body: InvoiceCreateRequestDto) -> InvoiceDto
```

Creates **one invoice**, not a transfer and not proof of payment. / Создаёт **один счёт**; не списывает деньги с клиента и не подтверждает оплату.

**Body / Тело запроса:** wire keys below are case-sensitive; only `priceCurrency` and **exactly one** of the two amount fields are mandatory in the SDK. Other fields are optional. / Ключи чувствительны к регистру; кроме валюты нужна ровно одна из двух сумм, остальные поля необязательны.

| Field / Поле | Type / Тип | Meaning / Назначение |
|---|---|---|
| `priceCurrency` | `str`, required / обязательно | Currency of invoice price / валюта цены. A fiat ticker in the schema does not guarantee a RUB-only invoice or conversion; use [fiat pricing](pricing.md) for a RUB quote billed in crypto. Наличие фиата в схеме не гарантирует оплату в рублях. |
| `priceAmount` **or** `minPayment` | `str │ Decimal`, one / одно | Fixed price **or** lower bound of a payer-selected amount / фиксированная цена **или** минимум для свободной суммы. Use exact decimal notation; no floats / без float. |
| `numPayments` | `int` | Number of payments allowed (1…1,000,000); set 1 for single-use / допустимое число оплат, 1 для разового счёта. |
| `payoutCurrency` | `str` | Requested settlement crypto asset; provider decides availability / желаемая монета зачисления, возможность определяет xRocket. |
| `payCurrencies` | `list[str]` | If supplied, one element equal to `priceCurrency` (SDK compares case-insensitively); does not offer multi-asset checkout / только один код валюты цены, не список альтернатив. |
| `clientInvoiceId` | `str` | Application’s unique, nonblank reference, e.g. local order ID / уникальный непустой ID заказа. Store before sending; reuse to reconcile, not to create a different order. Сохраните до запроса. |
| `description` | `str` | Payer-facing invoice description, ≤1000 characters / описание, которое видит плательщик, до 1000 символов. Not the webhook payload / не payload. |
| `expiresIn` | `int` | Lifetime **in milliseconds**. Provider default 3,600,000; 0 means no expiry. / Срок в миллисекундах: по умолчанию 1 час, 0 без срока. |
| `callback` | `object` | Optional `callbackUrl: str` (≤500 characters; overrides app webhook for this invoice) and `payload: object` (custom callback data, ≤4 KB). / Переопределение webhook для счёта и свои данные для него. |
| `url` | `object` | Optional `successUrl: str`, `cancelUrl: str`, ≤500 characters each: return URLs, **not** proof of payment / перенаправления после успеха или отмены, не доказательство оплаты. |
| `customer` | `object` | Optional strings: `id` (your customer reference / ваш ID клиента), `email`, `telegramId` (Telegram ID as text / строкой), `telegramUsername` (no @ / без @). |
| `data` | `object` | Your metadata for callbacks/webhooks (≤4 KB); not a secret store / ваши данные для уведомлений, не хранилище секретов. |
| `platformId` | `str` | Platform identifier, if your integration uses one / идентификатор платформы, если нужен вашей интеграции. |

**RUB-only caveat / Ограничение для RUB.** In a controlled testnet run, a fixed invoice of 100 RUB with `priceCurrency="RUB"` and no crypto asset returned HTTP 404 `/api/problems/asset_not_found`; no invoice was created. This does not establish support or non-support for every production app. For RUB pricing that settles in USDT, read `get_rates` or use `FiatPricer` and create a crypto-denominated invoice. / В отдельном тесте счёт ровно на 100 RUB без криптовалюты не создался: 404 `asset_not_found`. Для товара за рубли рассчитайте сумму в выбранной монете и выставьте счёт в ней. Не переносите результат теста на все приложения production.

The `description` of an invoice was visible in xRocket’s Telegram payment interface in a test. It is not generic metadata; do not infer that every operation (e.g. a payout) renders notes the same way. / Описание счёта было видно в интерфейсе оплаты xRocket; это не гарантия отображения комментария к переводу.

**Returns / Ответ:** the [invoice resource](#invoice-resource--структура-счёта) with provider `id` and payment links. In a successful create response the SDK also requires the exact selected `priceAmount` or `minPayment` and no conflicting opposite amount; a mismatch is an ambiguous `ProtocolError`, not proof that no invoice was created. / В успешном ответе создания SDK также требует точное совпадение выбранной суммы и отсутствие конфликтующей второй суммы. Несовпадение приводит к неоднозначному `ProtocolError`, а не доказывает, что счёт не создан. Save the ID in the originating environment. If the response is lost, look up the saved `clientInvoiceId` with `get_invoice` before deciding anything; do not generate a fresh ID or auto-repeat. The duplicate-ID problem calls for reconciliation, not an automatic second invoice. / Сохраните ID и среду. При обрыве связи или занятом ID сверьте первоначальный счёт по своему идентификатору, а не заводите новый.

```python
def example(pay):
    return pay.create_invoice({"priceAmount": "1.25", "priceCurrency": "USDT", "numPayments": 1, "expiresIn": 1_800_000, "clientInvoiceId": "example-order-42", "description": "Order 42"})
```

### `list_invoices`

[GET /api/v1/invoices](https://docs.xrocket.exchange/api/pay/reference/http/invoice-controller-get-invoices) · Bearer required / Нужен токен.

```text
XRocketPay.list_invoices(*, asset: str | None = None, fiat: str | None = None, ids: Sequence[str] | None = None, status: str | None = None, cursor: str | None = None, limit: int | None = None) -> InvoiceListResponseDto
await AsyncXRocketPay.list_invoices(*, asset: str | None = None, fiat: str | None = None, ids: Sequence[str] | None = None, status: str | None = None, cursor: str | None = None, limit: int | None = None) -> InvoiceListResponseDto
```

**Query (all optional) / Параметры (все необязательные):** `asset: str` crypto ticker / монета; `fiat: str` fiat ticker / фиат; `ids: Sequence[str]` provider invoice IDs to filter (nonempty, not a single string) / список ID счетов xRocket, не одна строка; `status: str` exact invoice state / состояние счёта; `cursor: str` previous opaque page token / непрозрачный курсор из прошлого ответа; `limit: int` page size, max 1000 / размер страницы, до 1000.

**Returns / Ответ:** `items: list[InvoiceDto]` of [invoices](#invoice-resource--структура-счёта); `pagination.total: int` total matching records and `pagination.next: str | None` token for next page (null = done). / Список счетов, общее количество и следующий курсор; null означает конец. Call again only for another page, preserving filters. / При запросе следующей страницы сохраняйте фильтры.

```python
def example(pay):
    return pay.list_invoices(asset="USDT", status="active", limit=20)
```

### `get_invoice`

[GET /api/v1/invoice](https://docs.xrocket.exchange/api/pay/reference/http/invoice-controller-get-invoice) · Bearer required / Нужен токен.

```text
XRocketPay.get_invoice(*, invoice_id: str | None = None, client_invoice_id: str | None = None) -> InvoiceDto
await AsyncXRocketPay.get_invoice(*, invoice_id: str | None = None, client_invoice_id: str | None = None) -> InvoiceDto
```

**Query / Параметры:** use the [invoice ID rule](#invoice-identifiers--идентификаторы-счёта): `invoice_id` or `client_invoice_id`. No body. / Необходим один из двух ID, без тела запроса.

**Returns / Ответ:** one [InvoiceDto](#invoice-resource--структура-счёта). Check `id`, your `clientInvoiceId`, status, amount and currency against the original order; 404 is not a successful or paid invoice. / Возвращает данные одного счёта. Проверяйте ID, сумму, валюту и состояние в той же среде и приложении.

```python
def example(pay):
    return pay.get_invoice(client_invoice_id="example-order-42")
```

### `delete_invoice`

[DELETE /api/v1/invoice](https://docs.xrocket.exchange/api/pay/reference/http/invoice-controller-delete-invoice) · Bearer required / Нужен токен.

```text
XRocketPay.delete_invoice(*, invoice_id: str | None = None, client_invoice_id: str | None = None) -> None
await AsyncXRocketPay.delete_invoice(*, invoice_id: str | None = None, client_invoice_id: str | None = None) -> None
```

**Query / Параметры:** `invoice_id` or `client_invoice_id` ([ID rule](#invoice-identifiers--идентификаторы-счёта)); no body / один ID, тело не требуется. **Write:** deletes/cancels the specified invoice, not a refund. Expected result is `None` with an empty success body. On timeout, check current state rather than automatically deleting again; an inaccessible invoice does not prove a refund. / Отменяет указанный счёт, но не возвращает деньги. Ожидается пустой успешный ответ (`None`); при неизвестном результате перепроверьте состояние, не повторяйте удаление вслепую.

```python
def example(pay):
    return pay.delete_invoice(client_invoice_id="example-order-42")
```

### `list_invoice_payments`

[GET /api/v1/invoice/payments](https://docs.xrocket.exchange/api/pay/reference/http/invoice-controller-get-invoice-payments) · Bearer required / Нужен токен.

```text
XRocketPay.list_invoice_payments(*, invoice_id: str | None = None, client_invoice_id: str | None = None, cursor: str | None = None, limit: int | None = None) -> InvoicePaymentListResponseDto
await AsyncXRocketPay.list_invoice_payments(*, invoice_id: str | None = None, client_invoice_id: str | None = None, cursor: str | None = None, limit: int | None = None) -> InvoicePaymentListResponseDto
```

**Query / Параметры:** `invoice_id` or `client_invoice_id` ([ID rule](#invoice-identifiers--идентификаторы-счёта)); optional `cursor: str` (previous page token) and `limit: int` (page size, max 1000). / Нужен ID счёта или вашего заказа, дополнительно курсор и размер страницы (до 1000).

**Returns / Ответ:** `items: list[InvoicePaymentDto]` ([payment fields](#payment-resource--структура-платежа)); `pagination.next: str | None` only. No `total` promised here. / Список платежей и следующий курсор, без гарантированного общего количества. A payment can have several transactions. Read all pages for reconciliation; never add transaction amounts to their own payment total. / Для сверки прочитайте все страницы; суммы операций уже входят в итог платежа.

```python
def example(pay):
    return pay.list_invoice_payments(client_invoice_id="example-order-42", limit=20)
```

### `create_invoice_payment_address`

[POST /api/v1/invoices/payments/address](https://docs.xrocket.exchange/api/pay/reference/http/invoice-payment-controller-create-invoice-payment-address) · Bearer required / Нужен токен.

```text
XRocketPay.create_invoice_payment_address(body: InvoiceCreatePaymentAddressRequestDto, *, invoice_id: str | None = None, client_invoice_id: str | None = None) -> InvoicePaymentAddressResponseDto
await AsyncXRocketPay.create_invoice_payment_address(body: InvoiceCreatePaymentAddressRequestDto, *, invoice_id: str | None = None, client_invoice_id: str | None = None) -> InvoicePaymentAddressResponseDto
```

**Query / Параметры:** `invoice_id` or `client_invoice_id` ([ID rule](#invoice-identifiers--идентификаторы-счёта)). **Body / Тело:** required `payNetwork: str` = network from the currency catalog. The invoice sets the asset; this request does not accept a payable amount or an arbitrary wallet. / Укажите сеть из каталога; монету и цену определяет существующий счёт, не этот запрос.

**Returns / Ответ:** `address: str` (deposit address / адрес оплаты), `payCurrency: str` (asset / монета), `payNetwork: str` (network / сеть), `expiresAt: str` (address expiry timestamp / срок действия); optional `minAmount: str` (provider's minimum deposit, not order price / минимум провайдера, не цена покупки).

**Write, not lookup / Создание, а не поиск:** persist the result for this invoice and chosen network; reuse it rather than repeating the POST on page refresh. Check both invoice and address expiry; do not offer a fixed-price address if its minimum exceeds the price. Confirm settlement separately. 403 can mean the operation is not enabled. / Сохраните адрес для этого счёта; не создавайте новый при обновлении страницы. Сверьте сеть, монету, минимальную сумму и оба срока. Получение адреса не подтверждает перевод; возможность зависит от сети, приложения и среды.

```python
def example(pay):
    return pay.create_invoice_payment_address({"payNetwork": "TRX"}, client_invoice_id="example-order-42")
```

## Cheques / Чеки

**Choose by recipient, not by amount.** A personal cheque reserves money for one named Telegram user to claim once. A multi-cheque reserves equal shares for different claimants; even with one share it does not restrict *who* may claim. Neither is an instant payout or an invoice. New integrations should not create cheques with the deprecated `/cheques` resource of the **Current** Pay API. That resource is not the separate Legacy API.

**Выбирайте по получателю.** Для одного известного Telegram ID нужен персональный чек. Для раздачи по одинаковой сумме разным людям нужен мультичек: даже при одном месте получатель заранее не задан. Это не счёт на оплату и не мгновенная выплата. Устаревший ресурс `/cheques` относится к **Current** API; это не отдельный Legacy API. [Migration / Переход](https://docs.xrocket.exchange/api/pay/migration-cheques).

**Conventions / Условные обозначения.** All operations below require the application's Bearer token for the selected environment; the SDK supplies it. Every example is an uncalled function: no request or money movement on import. `pay` means an already configured `XRocketPay`; inside an async function, use `await pay.method(...)` with `AsyncXRocketPay`. Signature DTO names below refer to `xrocket_pay.types`; results are ordinary dictionaries, not objects with attributes. / Все методы ниже требуют токен приложения соответствующей среды. Примеры только определяют функции и ничего не отправляют. `pay` — настроенный клиент; в async-коде передайте асинхронный клиент и добавьте `await`. DTO из `xrocket_pay.types` описывают словари: обращайтесь по ключам.

**Input keys and result shapes referenced below / Параметры и формы ответов:**

- **Selector / Выбор чека:** `cheque_id: str` = xRocket's `chequeId`; `client_cheque_id: str` = your stored `clientChequeId`. At least one nonblank value is required for GET-one, PUT and DELETE; prefer one unambiguous ID (documented maximum 100 characters). / Передайте хотя бы один непустой ID: от сервиса или из своей БД. Для ясности используйте один.
- **Page / Страница:** all list filters are optional; `from_date`/`to_date` are ISO 8601 date-time strings (e.g. `"2026-01-01T00:00:00Z"`); `state` selects a resource-specific state; `target_type` + `target` filter by recipient namespace and value where supported; `limit` is the requested number of items (cheques: 1–1000); `cursor` takes the previous result's opaque `pagination["next"]` unchanged with the same filters. Return: `items: list[resource]`, `pagination: {"total": int, "next": str | None}`; stop at `None`. / Даты ограничивают период, состояние и получатель сужают выборку, лимит задаёт размер страницы. Следующий курсор не вычисляйте; сохраняйте те же фильтры. `total` — число результатов, `next=None` — конец.
- **Creation / Создание:** `asset: str` is the currency code; `amount` or `amountPerUser` is denominated in that asset, supplied as a fixed-point decimal string or `Decimal`, never a float. Use supported asset precision; the provider checks limits and available balance. Optional `clientChequeId: str` is your durable, unique business-operation ID; persist it *before* submission. / Валюта и сумма задаются в единицах выбранного актива, без `float`. Ограничения проверяет сервис. Сохраните собственный уникальный ID до запроса.
- **Metadata / Дополнительные поля:** optional `description: str` describes the cheque. Optional `callback` is an object with optional `callbackUrl: str` (server webhook destination) and `payload: dict` (your JSON metadata); do not put secrets in metadata. Where supported, optional `password: str` is the redemption password, not an API credential. / Описание относится к чеку; callback передаёт событие приложению, а не сообщение пользователю. Пароль, где он разрешён, защищает активацию чека.
- **Response common fields / Общие поля чека:** `chequeId: str` (provider ID), `asset: str`, `deleted: bool` (cancellation marker), `links: dict` (redemption links). Optional `clientChequeId: str`, `description: str`, `callback: dict` have the meanings above. / Серверный ID, валюта, признак отмены и ссылки; собственный ID, описание и данные callback могут отсутствовать. Inspect optional fields with `.get()`.
- **Personal result / Ответ персонального чека:** common fields plus `amount: str` (original amount), `state: "active" | "completed"`; `targetType` and `target` if present identify the original Telegram user (`"telegram_user_id"`, string ID); use `links.telegramBotLink` if supplied. `description` is shown to the recipient at redemption. Cancelled cheques can still read as `active` with `deleted: true`, so check both. / Исходная сумма, состояние и Telegram-получатель; ссылка ведёт в бот xRocket, описание видно при получении. Один лишь статус `active` не значит, что чек можно забрать.
- **Multi result / Ответ мультичека:** common fields plus `amount: str` (original total), `amountPerUser: str` (share), `users: int` (original number of recipients), `links.telegramMiniAppLink: str`, and `state: "active" | "completed" | "error"`. These original amounts/count are **not** the unclaimed balance or remaining shares. `error` can recover. No recipient is returned; the description is merchant metadata, not visible to recipients in the mini app. / Исходные суммы и количество не говорят, сколько осталось. Чек открывается в мини-приложении; описание не показывается получателям, `error` может вернуться к `active`.
- **Deprecated result / Устаревший ответ:** common fields, optional `state: "active" | "completed" | "draft" | "error"`, `targetType: "user_id" | "telegram_user_id" | "telegram_username"`, `target: str`, `url: {successUrl?, cancelUrl?}` (strings). `links` may include `telegramBotLink`, `telegramMiniAppLink`, `webLink` (strings). The documented shape **does not guarantee an amount**: store the original request; do not assume a stray extra field in a fixture or response exists. / Сумма не входит в контракт старого ответа. Сохраняйте исходную сумму; ссылки, адресат, описание и состояние могут отсутствовать.
- **Failure / Ошибки:** local `ValueError`/`TypeError` can reject malformed input before a request. Check the provider's problem type on API errors (e.g. insufficient balance, permissions, cheque already used); respect `Retry-After` on 429. If a financial write's outcome is unknown or its client ID is reported duplicate, read the resource by the original ID and compare before deciding what to do. Never replay a write with a new ID just to obtain a successful response. / Некорректные данные могут быть отклонены самим SDK. При отказе проверяйте код проблемы; при неоднозначном результате сначала сверьте исходную операцию. Дубликат ID сам по себе не подтверждает сумму, адресата или завершение. [API errors / Ошибки API](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api#errors).

### `create_personal_cheque`

[POST `/api/v1/personal-cheques` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/personal-cheque-controller-create-personal-cheque)

```text
XRocketPay.create_personal_cheque(body: PersonalChequeCreateRequestDto) -> PersonalChequeResponseDto
async AsyncXRocketPay.create_personal_cheque(body: PersonalChequeCreateRequestDto) -> PersonalChequeResponseDto
```

**EN.** Reserve one redeemable amount for a specified Telegram user; that user need not have an xRocket account at creation. Required body keys: `asset`, `amount`, `targetType="telegram_user_id"`, `target` (decimal Telegram user ID as a string, 1–4503599627370495). Optional: `clientChequeId`, `description` (up to 1000 characters), `callback`. No `url` or `password`. Returns the personal result, not a transfer receipt.

**RU.** Резервирует сумму до активации конкретным пользователем. Обязательны валюта, сумма, тип и цифровой ID; получателю не обязательно иметь аккаунт xRocket на момент выпуска. Остальные перечисленные поля необязательны. Возвращается персональный чек, не подтверждение выплаты.

```python
def example(pay):
    return pay.create_personal_cheque({"asset": "USDT", "amount": "0.10", "targetType": "telegram_user_id", "target": "123", "clientChequeId": "demo-personal-001", "description": "Order 001"})
```

### `list_personal_cheques`

[GET `/api/v1/personal-cheques` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/personal-cheque-controller-get-personal-cheques)

```text
XRocketPay.list_personal_cheques(*, from_date: str | None = None, to_date: str | None = None, target_type: str | None = None, target: str | None = None, state: str | None = None, cursor: str | None = None, limit: int | None = None) -> PersonalChequeListResponseDto
async AsyncXRocketPay.list_personal_cheques(*, from_date: str | None = None, to_date: str | None = None, target_type: str | None = None, target: str | None = None, state: str | None = None, cursor: str | None = None, limit: int | None = None) -> PersonalChequeListResponseDto
```

**EN.** Filter by `from_date`, `to_date`, `target_type` (`telegram_user_id`), `target`, `state` (`active`/`completed`), `cursor`, `limit`; none is required. Returns a page of personal results, newest first, excluding cancelled cheques.

**RU.** Все фильтры необязательны. Возвращает страницу персональных чеков от новых к старым, без отменённых. Объект выбранного чека можно прочитать отдельно.

```python
def example(pay):
    return pay.list_personal_cheques(state="active", limit=20)
```

### `get_personal_cheque`

[GET `/api/v1/personal-cheque` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/personal-cheque-controller-get-personal-cheque)

```text
XRocketPay.get_personal_cheque(*, cheque_id: str | None = None, client_cheque_id: str | None = None) -> PersonalChequeResponseDto
async AsyncXRocketPay.get_personal_cheque(*, cheque_id: str | None = None, client_cheque_id: str | None = None) -> PersonalChequeResponseDto
```

**EN.** Use the cheque selector. Returns one personal result including amount, recipient if returned and bot link if returned. A cancelled personal cheque is still readable with `deleted=True`; old generic cheques are read using `get_multi_cheque`, not this endpoint.

**RU.** Нужен ID сервиса или свой ID. Можно проверить сумму, адресата и ссылку, если они возвращены, и признак отмены. Старые общие чеки читайте через `get_multi_cheque`, не этот метод.

```python
def example(pay):
    return pay.get_personal_cheque(client_cheque_id="demo-personal-001")
```

### `update_personal_cheque`

[PUT `/api/v1/personal-cheques` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/personal-cheque-controller-update-personal-cheque)

```text
XRocketPay.update_personal_cheque(body: ChequeUpdateRequestDto, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> PersonalChequeResponseDto
async AsyncXRocketPay.update_personal_cheque(body: ChequeUpdateRequestDto, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> PersonalChequeResponseDto
```

**EN.** Cheque selector + body: only `description: str | None` is mutable, up to 1000 characters. An empty string or null clears it; omission preserves it. Only an active, unredeemed cheque is editable. Returns the updated personal result.

**RU.** Передайте ID и тело обновления. Изменить можно только описание активного неполученного чека: пустая строка или `None` очищает его, отсутствие поля оставляет как есть. Сумма и получатель неизменны.

```python
def example(pay):
    return pay.update_personal_cheque({"description": "Order 001, corrected"}, client_cheque_id="demo-personal-001")
```

### `delete_personal_cheque`

[DELETE `/api/v1/personal-cheques` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/personal-cheque-controller-delete-personal-cheque)

```text
XRocketPay.delete_personal_cheque(*, cheque_id: str | None = None, client_cheque_id: str | None = None) -> None
async AsyncXRocketPay.delete_personal_cheque(*, cheque_id: str | None = None, client_cheque_id: str | None = None) -> None
```

**EN.** Cheque selector, no body. Cancel before redemption and release the reserved amount. SDK signature returns `None`; do not test it for truthiness. To reconcile, use `get_personal_cheque` and inspect `deleted`.

**RU.** Нужен один ID, тела нет. Отменяет ещё не полученный чек и освобождает резерв. Не ждите от `None` флага успеха: после сомнительного ответа проверьте чек по ID.

```python
def example(pay):
    return pay.delete_personal_cheque(client_cheque_id="demo-personal-001")
```

### `create_multi_cheque`

[POST `/api/v1/multi-cheques` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/multi-cheque-controller-create-multi-cheque)

```text
XRocketPay.create_multi_cheque(body: MultiChequeCreateRequestDto) -> MultiChequeResponseDto
async AsyncXRocketPay.create_multi_cheque(body: MultiChequeCreateRequestDto) -> MultiChequeResponseDto
```

**EN.** Required body: `asset`, `amountPerUser` (positive exact share), `users` (integer 1…4294967295). Optional: `clientChequeId`, `password`, `description` (up to 1000 characters), `callback`. **Do not** send `amount`, `target`, `targetType` or `url`. xRocket computes and reserves `amountPerUser × users` once and returns the multi result. The total must fit the service's limit in minimal asset units.

**RU.** Обязательны актив, доля и число получателей. Итог рассчитывает xRocket; баланс должен покрыть весь резерв, а не только одну долю. Ссылку берите из `links.telegramMiniAppLink`, а не конструируйте сами.

```python
def example(pay):
    return pay.create_multi_cheque({"asset": "USDT", "amountPerUser": "0.10", "users": 2, "clientChequeId": "demo-multi-001"})
```

### `list_multi_cheques`

[GET `/api/v1/multi-cheques` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/multi-cheque-controller-get-multi-cheques)

```text
XRocketPay.list_multi_cheques(*, from_date: str | None = None, to_date: str | None = None, state: str | None = None, cursor: str | None = None, limit: int | None = None) -> MultiChequeListResponseDto
async AsyncXRocketPay.list_multi_cheques(*, from_date: str | None = None, to_date: str | None = None, state: str | None = None, cursor: str | None = None, limit: int | None = None) -> MultiChequeListResponseDto
```

**EN.** Optional `from_date`, `to_date`, `state` (`active`/`completed`/`error`), `cursor`, `limit`. Returns a page of multi results, newest first, including supported old cheques but excluding cancelled ones. No recipient filter.

**RU.** Все фильтры необязательны. В список также попадают старые чеки приложения; отменённых чеков нет. Фильтровать по получателю нельзя.

```python
def example(pay):
    return pay.list_multi_cheques(state="active", limit=20)
```

### `get_multi_cheque`

[GET `/api/v1/multi-cheque` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/multi-cheque-controller-get-multi-cheque)

```text
XRocketPay.get_multi_cheque(*, cheque_id: str | None = None, client_cheque_id: str | None = None) -> MultiChequeResponseDto
async AsyncXRocketPay.get_multi_cheque(*, cheque_id: str | None = None, client_cheque_id: str | None = None) -> MultiChequeResponseDto
```

**EN.** Cheque selector; `cheque_id` takes precedence if both are sent. Returns the multi result even for a cancelled cheque belonging to this application (`deleted=True`). Can also read supported historical cheques; the original total is not the remaining reserve.

**RU.** По одному из ID возвращает чек приложения, в том числе отменённый или старый. `amount` не означает остаток резерва.

```python
def example(pay):
    return pay.get_multi_cheque(client_cheque_id="demo-multi-001")
```

### `update_multi_cheque`

[PUT `/api/v1/multi-cheques` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/multi-cheque-controller-update-multi-cheque)

```text
XRocketPay.update_multi_cheque(body: MultiChequeUpdateRequestDto, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> MultiChequeResponseDto
async AsyncXRocketPay.update_multi_cheque(body: MultiChequeUpdateRequestDto, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> MultiChequeResponseDto
```

**EN.** Cheque selector + body with optional `description: str | None` (maximum 1000 characters). Use a new string to replace, empty string/null to clear, omit to preserve. Returns the multi result; completed cheques cannot be edited.

**RU.** Нужен ID. Разрешено только описание активного, неотменённого чека. После очистки поле может отсутствовать в ответе. Нельзя менять сумму доли или число мест.

```python
def example(pay):
    return pay.update_multi_cheque({"description": None}, client_cheque_id="demo-multi-001")
```

### `delete_multi_cheque`

[DELETE `/api/v1/multi-cheques` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/multi-cheque-controller-delete-multi-cheque)

```text
XRocketPay.delete_multi_cheque(*, cheque_id: str | None = None, client_cheque_id: str | None = None) -> None
async AsyncXRocketPay.delete_multi_cheque(*, cheque_id: str | None = None, client_cheque_id: str | None = None) -> None
```

**EN.** Cheque selector, no body. Cancel a cancellable `active`/`error` cheque. Returns only the undistributed reserve; already paid shares stay with users. SDK result: `None` for an empty success response. A repeated cancellation can return 404. No cancellation webhook is promised; read by ID if uncertain.

**RU.** Нужен ID, тела нет. Отменяются дальнейшие активации, не прошлые выплаты. При неопределённом исходе проверьте `deleted` через GET; не повторяйте DELETE ради подтверждения.

```python
def example(pay):
    return pay.delete_multi_cheque(client_cheque_id="demo-multi-001")
```

### `create_cheque`

[POST `/api/v1/cheques` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/cheque-controller-create-cheque)

```text
XRocketPay.create_cheque(body: ChequeCreateRequestDto) -> ChequeResponseDto
async AsyncXRocketPay.create_cheque(body: ChequeCreateRequestDto) -> ChequeResponseDto
```

**EN.** **Deprecated Current resource.** Required body: `asset`, `amount`. Optional: `clientChequeId`, `password`, `description`, `callback`, `url` (optional `successUrl: str`, `cancelUrl: str`), and the pair `targetType` + `target` together. Allowed `targetType`: `user_id`, `telegram_user_id`, `telegram_username`. Without a target pair the cheque is not bound to a specific recipient. Returns the deprecated result; storing redirect URLs does not guarantee a mini-app redirect.

**RU.** Устаревший метод. Требует актив и сумму; при ограничении получателя передайте одновременно тип и значение. Поле `url` бывает в ответе, но редирект мини-приложением не гарантирован. Для нового проекта используйте персональный чек либо мультичек.

```python
def example(pay):
    return pay.create_cheque({"asset": "USDT", "amount": "0.10", "clientChequeId": "demo-old-001", "targetType": "telegram_user_id", "target": "123"})
```

### `list_cheques`

[GET `/api/v1/cheques` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/cheque-controller-get-cheques)

```text
XRocketPay.list_cheques(*, from_date: str | None = None, to_date: str | None = None, target_type: str | None = None, target: str | None = None, state: str | None = None, cursor: str | None = None, limit: int | None = None) -> ChequeListResponseDto
async AsyncXRocketPay.list_cheques(*, from_date: str | None = None, to_date: str | None = None, target_type: str | None = None, target: str | None = None, state: str | None = None, cursor: str | None = None, limit: int | None = None) -> ChequeListResponseDto
```

**EN.** **Deprecated.** Optional `from_date`, `to_date`, `target_type`, `target`, `state`, `cursor`, `limit`; allowed target types and states are listed under Deprecated result above. Returns a page of deprecated results. Use the matching get method, not list absence, to investigate a cancellation.

**RU.** Устаревший список: все фильтры необязательны. Для нового чтения старых чеков ориентируйтесь на `list_multi_cheques`; отсутствие позиции в списке не доказывает выплату.

```python
def example(pay):
    return pay.list_cheques(state="active", limit=20)
```

### `get_cheque`

[GET `/api/v1/cheque` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/cheque-controller-get-cheque)

```text
XRocketPay.get_cheque(*, cheque_id: str | None = None, client_cheque_id: str | None = None) -> ChequeResponseDto
async AsyncXRocketPay.get_cheque(*, cheque_id: str | None = None, client_cheque_id: str | None = None) -> ChequeResponseDto
```

**EN.** **Deprecated.** Select by service or client cheque ID. Returns the deprecated result. No API-guaranteed `amount` field. For supported old resources the new `get_multi_cheque` response includes amounts.

**RU.** Устаревшее чтение по одному из ID. Исходную сумму нельзя требовать от старого ответа. Для поддерживаемых старых чеков используйте представление мультичека.

```python
def example(pay):
    return pay.get_cheque(client_cheque_id="demo-old-001")
```

### `update_cheque`

[PUT `/api/v1/cheques` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/cheque-controller-update-cheque)

```text
XRocketPay.update_cheque(body: ChequeUpdateRequestDto, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> ChequeResponseDto
async AsyncXRocketPay.update_cheque(body: ChequeUpdateRequestDto, *, cheque_id: str | None = None, client_cheque_id: str | None = None) -> ChequeResponseDto
```

**EN.** **Deprecated.** Cheque selector + body with optional `description: str | None`. Change only the description of an active, unredeemed cheque, or clear with an empty string/null. Returns the deprecated result.

**RU.** Устаревшее изменение по ID. Изменяется только описание активного непогашенного чека. Для поддерживаемых старых чеков используйте `update_multi_cheque`.

```python
def example(pay):
    return pay.update_cheque({"description": "Updated note"}, client_cheque_id="demo-old-001")
```

### `delete_cheque`

[DELETE `/api/v1/cheques` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/cheque-controller-delete-cheque)

```text
XRocketPay.delete_cheque(*, cheque_id: str | None = None, client_cheque_id: str | None = None) -> None
async AsyncXRocketPay.delete_cheque(*, cheque_id: str | None = None, client_cheque_id: str | None = None) -> None
```

**EN.** **Deprecated.** Cheque selector, no body. Cancel the outstanding cheque and release the remaining reserve; not a reversal of a settled payment. SDK signature returns `None`.

**RU.** Устаревшая отмена по ID без тела. Возвращает нераспределённый резерв на доступный баланс; деньги, уже полученные людьми, не списываются обратно.

```python
def example(pay):
    return pay.delete_cheque(client_cheque_id="demo-old-001")
```

## Payouts / Выплаты

**When to use / Когда использовать.** An internal payout credits a user in xRocket; a withdrawal sends money to a blockchain address; a cheque is claimed by the recipient. Choose `create_payout` only for the first case. / Выплата внутри xRocket, вывод в блокчейн и чек с активацией — три разные операции. Для первого случая нужен `create_payout`.

**Payout result / Ответ выплаты** (`AppPayoutResponseDto`): `payoutId: str` identifies xRocket's operation; optional `clientPayoutId: str` identifies your intent. `asset: str`, `amount: str` (exact decimal), `target: str`, `targetType: str` and `status: str` are returned. Optional `description: str` is sender metadata; optional `callback` contains `callbackUrl: str` and/or `payload: dict` for your webhook. There is no separate API field for customizing xRocket's Telegram notification or forcing it to display the description. / Ответ содержит серверный ID, актив, точную сумму, тип и значение получателя, состояние. Собственный ID, описание и callback могут отсутствовать. Текст сообщения в Telegram контролирует xRocket; callback не отправляет сообщение пользователю.

- **Identity / Идентификаторы:** a new request accepts only `telegram_user_id`, not `telegram_username` or xRocket's `user_id`. The current guide describes successes returning a resolved `user_id`; consumers should also handle an exact `telegram_user_id` echo. SDK read typing preserves historical/testnet `telegram_username`; this never makes it a valid create target. Don't compare the numeric strings across namespaces. / В новом запросе передаётся только ID пользователя Telegram. В ответе может быть ID пользователя **xRocket**; это другое пространство имён. Не сравнивайте эти числа напрямую и не подставляйте внутренний ID в новый запрос. При ответе с типом Telegram проверяйте точное совпадение исходного ID.
- **State / Состояние:** `pending` = not settled yet; `finished` = provider reports completion; `failed` = unsuccessful. If state is missing, unrecognized, or the response is ambiguous, keep it unresolved and reconcile. An HTTP success is not a settlement event. / При `pending` или неизвестном состоянии не помечайте заказ исполненным. `failed` — отказ, `finished` — подтверждённое завершение у сервиса.
- **Batch result / Ответ пакета:** `successPayouts: list[AppPayoutResponseDto]` (each item's `status` still matters) and `errorPayouts: list[MassPayoutsErrorResponseDto]`. Each failure includes `target: str`, `targetType: str`, `amount: str`, optional `clientPayoutId: str`, optional `description: str` and `reason: dict`. The reason has `type: str` (problem URI), `kind: str` (category), `status: number` (HTTP-style code), `title: str` (summary), `detail: str` (explanation), `instance: str` (occurrence ID). Branch on stable problem type, not human text. Correlate by the per-row client ID, not array order or amount. The client ID itself may be absent from a response: equal amounts and resolved internal xRocket user IDs may be insufficient to identify a row uniquely. Leave unresolvable entries ambiguous and reconcile rather than guessing. There is no batch-wide success flag or guarantee that all recipients were paid. / Обе группы нужно проверить поштучно. В ошибке возвращаются исходные сведения получателя и отдельная причина. Сверяйте каждую запись по собственному ID, который тоже может отсутствовать в ответе. Одинаковые суммы и внутренние ID xRocket не всегда позволяют однозначно определить строку; не угадывайте, оставляйте её неоднозначной до сверки. Успешные строки не посылайте заново из-за отказа соседней.
- **Safe handling / Безопасная обработка:** persist each intended payment and its expected receiver, asset and amount before submission. A timeout, duplicate-ID response or unexpected batch count requires lookup and reconciliation, not a new payment or a replay of the entire batch. Your app handles persistence, deduplication and business effects. / До отправки сохраните намерение, адресата, сумму и актив. Если результат неясен, сверяйте по ID; за хранение и выдачу услуги отвечает приложение. [Payout events / События](https://docs.xrocket.exchange/api/pay/webhooks/payout) · [SDK batch planning & reconciliation / Сверка пакетов](payouts.md).

### `create_payout`

[POST `/api/v1/payouts` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/payout-controller-payout)

```text
XRocketPay.create_payout(body: AppPayoutCreateRequestDto) -> AppPayoutResponseDto
async AsyncXRocketPay.create_payout(body: AppPayoutCreateRequestDto) -> AppPayoutResponseDto
```

**EN.** Required body: `target` (recipient's Telegram ID as a string), `targetType="telegram_user_id"`, `asset`, `amount`. Optional: `clientPayoutId`, `description`, `callback`. This sends funds inside xRocket without a cheque claim; not an on-chain withdrawal. Match by your original ID, the amount, asset and returned namespace; see the payout result above.

**RU.** Без подтверждения чека перечисляет средства получателю внутри xRocket, не на адрес в блокчейне. Обязательны Telegram ID, его тип, актив и сумма; собственный ID, описание и webhook необязательны. Совпадение ID нужно проверять вместе с параметрами операции.

```python
def example(pay):
    return pay.create_payout({"targetType": "telegram_user_id", "target": "123", "asset": "USDT", "amount": "0.10", "clientPayoutId": "demo-payout-001", "description": "Order 001 refund"})
```

### `list_payouts`

[GET `/api/v1/payouts` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/payout-controller-get-list-payouts)

```text
XRocketPay.list_payouts(*, from_date: str | None = None, to_date: str | None = None, cursor: str | None = None, limit: int | None = None) -> AppPayoutListResponseDto
async AsyncXRocketPay.list_payouts(*, from_date: str | None = None, to_date: str | None = None, cursor: str | None = None, limit: int | None = None) -> AppPayoutListResponseDto
```

**EN.** Optional `from_date`, `to_date`, `cursor`, `limit` (integer page size). Returns a page of payout results: `items` + `pagination` as described above; there is no status or recipient filter in this SDK method. The bundled manifest does not declare the cheque-specific 1–1000 limit for payout lists.

**RU.** Все четыре параметра необязательны. Для сверки конкретной операции лучше использовать `get_payout`, чем искать её по сумме на страницах списка. Фильтра статуса или получателя у метода нет.

```python
def example(pay):
    return pay.list_payouts(limit=20)
```

### `get_payout`

[GET `/api/v1/payout` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/payout-controller-get-payout)

```text
XRocketPay.get_payout(*, payout_id: str | None = None, client_payout_id: str | None = None) -> AppPayoutResponseDto
async AsyncXRocketPay.get_payout(*, payout_id: str | None = None, client_payout_id: str | None = None) -> AppPayoutResponseDto
```

**EN.** Pass at least one nonblank `payout_id` (xRocket's ID) or `client_payout_id` (your ID), strings up to 100 characters per the documented query. No body. Returns the payout result. `pending` is not proof of settlement; a GET is safe for reconciliation but a single 404 after a timeout is not proof no payout can appear.

**RU.** Нужен `payout_id` от xRocket или сохранённый `client_payout_id`; тела нет. Проверяйте `status`, а не факт ответа HTTP. После сбоя чтение по стабильному ID предпочтительнее повторной отправки денег.

```python
def example(pay):
    return pay.get_payout(client_payout_id="demo-payout-001")
```

### `create_mass_payouts`

[POST `/api/v1/mass-payouts` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/mass-payouts-controller-create-mass-payouts)

```text
XRocketPay.create_mass_payouts(body: MassPayoutsCreateRequestDto) -> MassPayoutsCreateResponseDto
async AsyncXRocketPay.create_mass_payouts(body: MassPayoutsCreateRequestDto) -> MassPayoutsCreateResponseDto
```

**EN.** Required body: `asset` once for the whole batch; `payouts` = 1–500 entries. Each entry **requires** `targetType="telegram_user_id"`, `target: str`, `amount`; **optionally** `clientPayoutId: str`, `description: str`, `callback`. Use separate stable client IDs for the rows, no per-entry `asset`. Invalid rows can reject the entire request; accepted batches can still contain both successes and errors. See the batch result above.

**RU.** Одна валюта на пакет и от 1 до 500 записей. У каждой выплаты свои адресат, сумма, ID и при необходимости описание/вебхук. Ошибка в формате может отклонить весь запрос; успешный HTTP-ответ не означает успех каждой выплаты.

```python
def example(pay):
    return pay.create_mass_payouts({"asset": "USDT", "payouts": [{"targetType": "telegram_user_id", "target": "123", "amount": "0.10", "clientPayoutId": "demo-batch-row-001"}]})
```

## Withdrawals / Выводы

These endpoints require an application token for the selected environment. Use the same environment for lookup as for creation. Testnet may disable blockchain withdrawals even for funded apps; do not silently switch to production. All examples in these two sections **define functions only**. They assume an open SDK client named `pay`. / Требуется ключ приложения выбранной среды. Создание и поиск выполняются в одной среде. В testnet вывод в блокчейн может быть отключён даже при наличии баланса; не переключайтесь автоматически на production. Все примеры ниже только **определяют функции**; `pay` означает открытый клиент SDK.

**Withdrawal record / Запись вывода** (`WithdrawalResponseDto`): `withdrawalId: str` identifies the provider record; keep it separately from your request's `clientWithdrawalId`. `network: str`, `address: str`, `asset: str`, `amount: str` give the transfer network, destination, asset and amount. / Сохраните ID операции из ответа отдельно от своего ID запроса; остальные поля указывают сеть, адрес назначения, актив и сумму. The current provider schema requires `status: str`; SDK 0.4.1's type and some fixtures allow it to be absent. `CREATED` is registered, not completed; `COMPLETED` is success at xRocket; `FAIL` is a reported failure. A missing or unfamiliar status is not a success or a reason to submit again. / Провайдер помечает статус обязательным, но тип SDK 0.4.1 допускает его отсутствие. `CREATED` означает регистрацию, `COMPLETED` — выполнение у xRocket, `FAIL` — сообщение о неудаче. Неизвестный либо отсутствующий статус требует сверки, не повторной отправки.

Optional / Необязательно: `comment: str` (withdrawal comment / комментарий); `txHash: str`, `txLink: str` (transaction hash and explorer URL, if available after sending / хеш и ссылка после отправки, если доступны); `callback: dict` may contain `callbackUrl: str` and `payload: dict` (webhook destination and custom metadata / адрес уведомлений и данные приложения). An explorer link alone does not confirm credit at the destination. / Ссылка на транзакцию не подтверждает зачисление у получателя.

**Amounts, network and errors / Суммы, сеть и ошибки.** Raw money fields accept fixed-point decimal strings or `Decimal`; not float or int. Convert returned decimal strings with `Decimal` when calculating. Supported network codes in this contract: `TON`, `BSC`, `ETH`, `BTC`, `TRX`, `SOL`, `LTC`. This is not a guarantee of any specific asset/network pair. / Для денежных полей низкоуровневых методов передавайте десятичную строку без экспоненты или `Decimal`, не float и не int. Поддержку конкретной монеты в выбранной сети проверяйте по каталогу и квоте. Across both sections: a 401 means verify the environment and token; a 429 means observe `Retry-After` on reads. A connection loss, 5xx or unreadable success response after a write is **an unknown result** until reconciled, not evidence that the balance was untouched. / Для обоих разделов: при 401 проверьте среду и ключ; при 429 выдерживайте `Retry-After` перед новым чтением. Обрыв соединения, 5xx или нечитаемый ответ после записи не доказывают, что операции не было.

### `create_withdrawal`

[POST `/api/v1/withdrawals` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/withdrawal-controller-create-withdrawal)

```text
XRocketPay.create_withdrawal(body: WithdrawalCreateRequestDto) -> WithdrawalResponseDto
await AsyncXRocketPay.create_withdrawal(body: WithdrawalCreateRequestDto) -> WithdrawalResponseDto
```

**Write: withdraw from your application to a blockchain address. / Запись: вывести с баланса приложения на адрес блокчейна.**

Required body / Обязательные поля: `clientWithdrawalId: str` (persist a unique, stable ID **before** sending; create allows up to 150 characters but lookup allows 100, so use ≤100 / заранее сохранённый уникальный ID; для последующего поиска используйте ≤100 символов); `network: str` (exact chain / сеть); `address: str` (confirmed destination, ≤100 / проверенный адрес); `asset: str` (asset code / код монеты); `amount: Money` (amount to withdraw, excluding any separately charged fee / сумма самого вывода, не полное списание с комиссией). Optional / Необязательно: `comment: str` (≤50, not a universal routing tag / комментарий, не универсальный memo/tag), `callback: dict` with optional `callbackUrl: str` (≤500; overrides the app URL / заменяет URL вебхука приложения) and `payload: dict` (≤4 KB; private correlation data, **no secrets** / данные привязки без секретов).

Returns the **withdrawal record** above. Require a verified destination, network, recipient's deposit minimum and any required memo support. Use `get_withdrawal_quotas` or [withdrawal preflight](withdrawals.md); neither reserves funds. / Возвращает **запись вывода**, описанную выше. До запроса проверьте сеть, адрес, минимум зачисления и поддержку memo при необходимости. Проверка квоты не резервирует деньги. A duplicate (`withdrawal_duplicate`), timeout or unknown result calls for a lookup with the original client ID, not a fresh ID; 403 may mean withdrawals disabled. / При дубликате, тайм-ауте или неясном результате ищите исходную операцию, не создавайте новый ID; 403 может означать запрет вывода.

```python
def submit_approved_withdrawal(pay, approved_address, stored_client_id):
    return pay.create_withdrawal({
        "clientWithdrawalId": stored_client_id, "network": "TON",
        "address": approved_address, "asset": "USDT", "amount": "0.1",
    })
```

### `list_withdrawals`

[GET `/api/v1/withdrawals` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/withdrawal-controller-get-withdrawals)

```text
XRocketPay.list_withdrawals(*, from_date: str | None = None, to_date: str | None = None, status: str | None = None, cursor: str | None = None, limit: int | None = None) -> WithdrawalListResponseDto
await AsyncXRocketPay.list_withdrawals(*, from_date: str | None = None, to_date: str | None = None, status: str | None = None, cursor: str | None = None, limit: int | None = None) -> WithdrawalListResponseDto
```

List withdrawals owned by this application. All filters are optional: `from_date` / `to_date` are ISO 8601 date-time strings (wire names `fromDate` / `toDate`); `status` is one of `CREATED`, `COMPLETED`, `FAIL`; `limit` is the requested integer page size; `cursor` is the opaque next-page token. / Список выводов этого приложения. Можно задать начало/конец периода в ISO 8601 (предпочтительно UTC), статус, размер страницы и курсор. Omit the cursor on page one; preserve the filters and stop when `pagination["next"] is None`. / На первой странице курсор не нужен; дальше не меняйте фильтры, остановитесь при `next = None`.

Returns / Ответ: `items: list[WithdrawalResponseDto]` of **withdrawal records** above / список описанных выше выводов; `pagination: dict` with `total: int` (total matching / всего записей) and `next: str | None` (opaque cursor / курсор продолжения).

```python
def completed_page(pay):
    return pay.list_withdrawals(status="COMPLETED", limit=20)
```

### `get_withdrawal`

[GET `/api/v1/withdrawal` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/withdrawal-controller-get-withdrawal)

```text
XRocketPay.get_withdrawal(*, withdrawal_id: str | None = None, client_withdrawal_id: str | None = None) -> WithdrawalResponseDto
await AsyncXRocketPay.get_withdrawal(*, withdrawal_id: str | None = None, client_withdrawal_id: str | None = None) -> WithdrawalResponseDto
```

Look up one **withdrawal record** (same fields as above). Provide at least one nonblank ID, max 100 characters: `withdrawal_id` = xRocket's returned `withdrawalId`; `client_withdrawal_id` = your stored `clientWithdrawalId`. Prefer one unambiguous key per lookup. / Возвращает **запись вывода** по одному из двух ключей: ID xRocket из ответа либо вашему сохранённому ID. Без обоих идентификаторов SDK выдаст `ValueError`. A 404 just after a write is not proof it will never appear; verify app and environment, retain the original intent. / При 404 после отправки не меняйте ID: сначала проверьте приложение, среду и сверяйте исходную операцию.

```python
def reconcile_withdrawal(pay, stored_client_id):
    return pay.get_withdrawal(client_withdrawal_id=stored_client_id)
```

### `get_withdrawal_quotas`

[GET `/api/v1/withdrawal-quotas` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/withdrawal-controller-get-withdrawal-fees)

```text
XRocketPay.get_withdrawal_quotas(*, network: str, asset: str) -> WithdrawalQuotasResponseDto
await AsyncXRocketPay.get_withdrawal_quotas(*, network: str, asset: str) -> WithdrawalQuotasResponseDto
```

Read quotas for one pair; both `network` (chain code) and `asset` (asset code) are required. / Чтение квоты: обязательны код сети и код монеты. Returns / Ответ: `withdrawMinSize: str` (minimum withdrawal in the chosen asset / минимум вывода в выбранном активе), `withdrawFee: str` and `withdrawFeeAsset: str` (fee amount and **its** asset / сумма комиссии и **её** актив), `precision: int` (allowed decimal places / разрешённое число знаков после запятой). The withdrawal schema documents at most 9 fractional digits in the resulting amount: validate against both limits; don't truncate silently. A quota is not a balance check, reservation or guarantee of a future fee. / Проверяйте точность также по пределу в 9 знаков ответа; не отрезайте цифры молча. Квота не проверяет остаток, не резервирует средства и не фиксирует комиссию.

```python
def quotas(pay):
    return pay.get_withdrawal_quotas(network="TON", asset="USDT")
```

### `create_withdrawal_link`

[POST `/api/v1/withdrawal-link` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/withdrawal-links-controller-create-withdrawal-link)

```text
XRocketPay.create_withdrawal_link(body: WithdrawalLinkRequestDto) -> WithdrawalLinkResponseDto
await AsyncXRocketPay.create_withdrawal_link(body: WithdrawalLinkRequestDto) -> WithdrawalLinkResponseDto
```

Create a **user-confirmed withdrawal link**, not a direct app-balance withdrawal. / Создаёт **ссылку для подтверждения вывода пользователем**; не списывает деньги с баланса приложения как прямой вывод. Required / Обязательно: `network: str` (chain / сеть), `address: str` (destination, ≤100 / адрес), `asset: str` (currency / монета), `amount: Money` (amount / сумма). Optional / Необязательно: `comment: str` (≤50), `platform: str` (only an identifier specifically supplied by xRocket / только идентификатор, предоставленный xRocket). No documented client ID or callback for this operation. / Собственные ID и callback для этого запроса не описаны.

Returns a mapping of optional URL strings: `telegramBotLink` (bot / бот), `telegramMiniAppLink` (Mini App), `webLink` (web / веб). The OpenAPI marks all three optional, but SDK 0.4.1's transport requires an environment-matched `telegramMiniAppLink` on success; a bot/web link alone yields `ProtocolError` (unknown write outcome). Do not synthesize a replacement URL. No withdrawal status or expiry field is promised here. A returned URL does not prove that the user followed it, confirmed or paid. / Схема допускает отсутствие ссылок, но SDK 0.4.1 принимает успешный ответ только с корректной `telegramMiniAppLink` для выбранной среды. Одна лишь bot/web-ссылка приводит к `ProtocolError`; не собирайте ссылку вручную. Генерация ссылки не подтверждает, что пользователь перешёл по ней или выполнил вывод.

```python
def build_confirmation_link(pay, approved_address):
    return pay.create_withdrawal_link({
        "network": "TON", "address": approved_address,
        "asset": "USDT", "amount": "0.1",
    })
```

## Swaps / Обмен

A swap converts one asset of the **application balance** to another. It is not a fiat invoice or a blockchain withdrawal. / Обмен меняет один актив **баланса приложения** на другой, а не выставляет счёт и не отправляет монету в блокчейн.

**Swap record / Запись обмена** (`SwapResponseDto`, required / поля обязательны): `id: str` provider's track ID / ID xRocket; `clientOrderId: str` your original order ID / ID вашей операции; `fromAsset: str`, `toAsset: str` source and destination asset codes / исходный и целевой активы; `fromAmount: str`, `toAmount: str` applied amounts in those assets / фактические суммы в соответствующих активах; `rate: str` applied exchange rate / применённый курс; `status: str` processing state / состояние. For an accepted order the provider reserves the returned output while pending and settles on completion. Do not book a cached estimate. / Резервируется результат **принятого** обмена, а не предварительного расчёта; учитывайте зачисление после завершения.

`pending` = processing / в работе; `paused` = paused / приостановлен; `failed` = manual review, **not terminal** / ручная проверка, **не конец обработки**; `completed` = settled / завершён; `cancelled` = cancelled / отменён. Only the last two are terminal. Reconcile any unknown future value, do not release goods or repeat the swap based on it. / Конечны только последние два. При неизвестном статусе сверяйте операцию, не подтверждайте выдачу и не создавайте новый обмен. [Provider webhook statuses / Статусы у провайдера](https://docs.xrocket.exchange/api/pay/webhooks/swap).

### `create_swap`

[POST `/api/v1/swap` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/swap-controller-create-swap)

```text
XRocketPay.create_swap(body: SwapCreateRequestDto) -> SwapResponseDto
await AsyncXRocketPay.create_swap(body: SwapCreateRequestDto) -> SwapResponseDto
```

**Write: exchange funds. / Запись: обмен средств.** Required / Обязательно: `fromAsset: str` asset to spend / что списать; `toAsset: str` asset to receive / что получить; `clientOrderId: str` unique, nonblank merchant ID (≤64), stored before submitting / заранее сохранённый ID операции. Set **exactly one** of `amount: Money` (exact amount of `fromAsset` to spend) or `receiveAmount: Money` (exact amount of `toAsset` to receive). / Укажите **ровно одно**: сумму списания либо сумму получения. No documented callback, maximum spend or slippage field; the estimate does not lock a price. / Отдельного callback, максимальной суммы списания или поля проскальзывания в этом DTO нет. Предварительный курс не фиксируется.

Returns the **swap record** above. If timing out, or receiving `client_swap_id_duplicate`, do not create a second order. Reconcile by provider ID, or page through `list_swaps` to match the original `clientOrderId`; a missing record in one page proves nothing. / Ответ — **запись обмена**. При неопределённом исходе или конфликте ID не создавайте новый обмен; найдите исходный через `get_swap` либо по списку и своему ID.

```python
def submit_approved_swap(pay, stored_order_id):
    return pay.create_swap({
        "fromAsset": "USDT", "toAsset": "GRAM",
        "amount": "1", "clientOrderId": stored_order_id,
    })
```

### `estimate_swap`

[POST `/api/v1/swap/estimate` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/swap-controller-estimate)

```text
XRocketPay.estimate_swap(body: SwapEstimateRequestDto) -> SwapEstimateResponseDto
await AsyncXRocketPay.estimate_swap(body: SwapEstimateRequestDto) -> SwapEstimateResponseDto
```

**Read-only quote**, despite using POST. Required / Обязательно: `fromAsset: str` (asset spent / что списывается), `toAsset: str` (asset received / что зачисляется), and **exactly one** of `amount: Money` (exact input in `fromAsset`) or `receiveAmount: Money` (exact output in `toAsset`). / Это **только оценка**. Укажите ровно одну сторону: сумму списания или сумму получения. No client order ID. / ID заказа здесь не нужен.

Returns the following required strings: `fromAsset`, `toAsset` (codes / коды), `fromAmount`, `toAmount` (estimated input/output / предполагаемое списание и получение), `rate` (estimated exchange rate / расчётный курс). The response contains no order ID, execution status, guaranteed expiry or separate fee amount. A quote is not settlement or a price reservation. Use the actual quoted amounts rather than reconstructing them from a display rate. / Ответ не содержит ID обмена, статуса, гарантированного срока курса или отдельной комиссии. Оценка не меняет баланс; используйте суммы из ответа, не вычисляйте их по округлённому курсу.

```python
def preview_exact_output(pay):
    return pay.estimate_swap({
        "fromAsset": "USDT", "toAsset": "GRAM", "receiveAmount": "1",
    })
```

### `list_swaps`

[GET `/api/v1/swaps` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/swap-controller-get-swaps)

```text
XRocketPay.list_swaps(*, cursor: str | None = None, limit: int | None = None) -> SwapListResponseDto
await AsyncXRocketPay.list_swaps(*, cursor: str | None = None, limit: int | None = None) -> SwapListResponseDto
```

List application swaps newest first. Optional: `cursor: str` (opaque continuation), `limit: int` (page size, max 1000). / Показывает обмены приложения от новых к старым; необязательны курсор продолжения и размер страницы (не более 1000). Returns / Ответ: `items: list[SwapResponseDto]` of **swap records** above / список описанных выше обменов; `pagination.total: int` total / общее количество; `pagination.next: str | None` next cursor or end / курсор или конец. For a lookup by merchant ID compare each record’s `clientOrderId` exactly; do not pass it as the `id` to `get_swap`. / Ищите свой номер по точному совпадению `clientOrderId`, не передавайте его в `get_swap` вместо ID провайдера.

```python
def swaps_page(pay):
    return pay.list_swaps(limit=20)
```

### `get_swap_assets_in`

[GET `/api/v1/swap/assets-in` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/swap-controller-get-assets-in)

```text
XRocketPay.get_swap_assets_in(*, asset_out: str | None = None) -> SwapAssetsListResponseDto
await AsyncXRocketPay.get_swap_assets_in(*, asset_out: str | None = None) -> SwapAssetsListResponseDto
```

List permitted source assets. Optional `asset_out: str` (wire: `assetOut`) narrows the list to assets that can be exchanged **into** that target; omit to list without this filter. / Список активов списания. Фильтр `asset_out` оставит монеты, **из которых** можно получить указанный актив. Returns / Ответ: `items: list[SwapAssetResponseDto]`; each object has `code: str` (source asset code / код исходной монеты). An empty list means no candidates in that response, not a balance of zero. / Пустой список — нет вариантов в ответе, не нулевой баланс.

```python
def sources_for_gram(pay):
    return pay.get_swap_assets_in(asset_out="GRAM")
```

### `get_swap_assets_out`

[GET `/api/v1/swap/assets-out` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/swap-controller-get-assets-out)

```text
XRocketPay.get_swap_assets_out(*, asset_in: str | None = None) -> SwapAssetsListResponseDto
await AsyncXRocketPay.get_swap_assets_out(*, asset_in: str | None = None) -> SwapAssetsListResponseDto
```

List permitted destination assets. Optional `asset_in: str` (wire: `assetIn`) narrows results to assets obtainable **from** the given source; omit for an unfiltered list. / Список активов получения. Фильтр `asset_in` оставит монеты, которые можно **получить из** указанного актива. Returns / Ответ: `items: list[SwapAssetResponseDto]`; each item has `code: str` (destination code / код получаемой монеты). Availability is not a quote or a guarantee of liquidity. / Наличие маршрута не гарантирует курс или достаточную ликвидность.

```python
def destinations_for_usdt(pay):
    return pay.get_swap_assets_out(asset_in="USDT")
```

### `get_swap_params`

[GET `/api/v1/swap/params` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/swap-controller-get-params)

```text
XRocketPay.get_swap_params(*, asset_in: str, asset_out: str) -> SwapRouteResponseDto
await AsyncXRocketPay.get_swap_params(*, asset_in: str, asset_out: str) -> SwapRouteResponseDto
```

Read one directed route. Both `asset_in: str` (wire: `assetIn`, spend) and `asset_out: str` (wire: `assetOut`, receive) are required. / Обязательны исходная и целевая монеты; порядок важен. Returns three required objects: `assetIn.code: str` and `assetOut.code: str` (effective pair / фактическая пара); `params.minAmount: str` and `params.maxAmount: str` (route limits **in assetIn**, even for an exact-output order / границы **в исходном активе**, даже если задаётся сумма получения). A 404 may indicate an unavailable route; do not substitute a different pair. / При отсутствии маршрута не подменяйте пару молча.

```python
def route_limits(pay):
    return pay.get_swap_params(asset_in="USDT", asset_out="GRAM")
```

### `get_swap`

[GET `/api/v1/swap/{id}` · xRocket](https://docs.xrocket.exchange/api/pay/reference/http/swap-controller-get-swap)

```text
XRocketPay.get_swap(id: str) -> SwapResponseDto
await AsyncXRocketPay.get_swap(id: str) -> SwapResponseDto
```

Read one **swap record** (fields above) by `id: str`, the provider's swap ID. Pass the original safe path segment, not a URL, a merchant ID or a reserved route such as `params`. / Возвращает **запись обмена** по ID из поля `id` xRocket, не URL, не `clientOrderId` и не служебное имя маршрута. A 404 can mean wrong ID, token scope or environment; an unrecognized `status` must not trigger another swap. / При 404 проверьте ID и приложение/среду; незнакомый статус не означает, что обмен нужно повторить.

```python
def swap_status(pay, provider_swap_id):
    return pay.get_swap(provider_swap_id)
```
