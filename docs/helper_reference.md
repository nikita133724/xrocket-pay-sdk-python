# Helper reference / Справочник вспомогательных методов

**xrocket-pay-sdk 0.4.2 · 78 helpers.** These are conveniences in the Python SDK, not additional xRocket REST endpoints. Each entry gives the public import path, parameters, defaults, result type, and network effect. / Это инструменты Python SDK, не дополнительные методы REST API. У каждой записи есть путь импорта, точная сигнатура, тип результата и отметка о сетевом действии.

[README / Главная](../README.md) · [REST reference / 42 REST-метода](api_reference.md) · [Official xRocket Pay API / Официальный API](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api) · [SDK integration / Интеграция](ai-integration.md) · [Offline CLI / Справка CLI](cli.md) · [Testnet](testnet.md) · [Production](production.md)

**Using the reference / Как читать.** The signatures reproduce the installed CLI manifest (including its quoted annotations and symbolic default functions); they are reference text, not executable definitions. Import functions/classes from the indicated modules. For instance methods use an object, not an explicit `self`. `await` is marked where required. The executable examples use synthetic data only. / Сигнатуры взяты из установленной версии: не копируйте их как объявления функций. Параметр `self` отдельно не передаётся. Примеры ниже исполняются без сети и без токенов.

**Environment and writes / Среда и записи.** A client created with the defaults uses testnet. Explicitly configure production and its own app token when you intend to use real funds. The two checkout write helpers (and their async versions) make real changes in the chosen environment. Building a body, quote or Telegram message does not send anything. Neither local helpers nor read-only previews implement durable deduplication or business settlement. / По умолчанию клиент работает в testnet. Для production явно выберите среду и её токен. Создание счёта или его адреса изменяет данные в выбранной среде. Расчёт цены, сборка тела запроса и оформление сообщения — не оплата и не перевод. Учёт заказа и защита от повторной выдачи услуги остаются у приложения.

- [Client setup / Настройка клиента](#client-setup--настройка-клиента)
- [Merchant IDs / Идентификаторы приложения](#merchant-ids--идентификаторы-приложения)
- [Prices and fees / Курс и комиссии](#prices-and-fees--курс-и-комиссии)
- [Address checkout / Счёт с адресом](#address-checkout--счёт-с-адресом)
- [Histories and reporting / История и отчётность](#histories-and-reporting--история-и-отчётность)
- [Mass payouts / Массовые выплаты](#mass-payouts--массовые-выплаты)
- [Swaps / Обмен](#swaps--обмен)
- [Withdrawals / Выводы](#withdrawals--выводы)
- [Webhook receipts / Входящие вебхуки](#webhook-receipts--входящие-вебхуки)
- [Telegram presentation / Сообщения Telegram](#telegram-presentation--сообщения-telegram)

## Client setup / Настройка клиента

[Detailed guide / Подробное руководство](config.md)

Use `ClientConfig.from_mapping` for app-owned configuration: the keys in your environment can be named anything. Do not mix credentials or saved operation IDs between environments. / Читайте ENV или свой конфиг в приложении и передавайте значения в `ClientConfig`. Для testnet и production используйте разные токены и разные записи операций.

**Offline example / Пример без сети**

```python
from xrocket_pay import ClientConfig

config = ClientConfig.from_mapping({"environment": "testnet", "timeout": 15})
assert config.safe_dict()["timeout"] == 15
assert "token" not in config.safe_dict()
with config.create_sync() as client:
    assert client.environment == "testnet"       # No request / Без запроса
```

### `ClientConfig`

`xrocket_pay.ClientConfig` · **Local setup / Локальная настройка**

```text
ClientConfig(token: 'str | None' = None, environment: 'Environment' = 'testnet', timeout: 'float' = 30, max_read_retries: 'int' = 2, max_response_bytes: 'int' = 8388608, operation_timeouts: 'Mapping[str, float] | None' = None) -> None
```

Immutable client settings. Set the environment, token, timeout, read retries and size limit explicitly; nothing is loaded from disk or ENV. / Неизменяемые настройки клиента; значения из файлов или ENV не подставляются сами.

### `ClientConfig.from_mapping`

`xrocket_pay.ClientConfig.from_mapping` · **Local setup / Локальная настройка**

```text
ClientConfig.from_mapping(settings: 'Mapping[str, Any]') -> 'Self'
```

Validate only a mapping supplied by the app. Unknown setting names are rejected. / Проверяет только переданный словарь; незнакомые параметры отклоняются.

### `ClientConfig.safe_dict`

`xrocket_pay.ClientConfig.safe_dict` · **Local setup / Локальная настройка**

```text
ClientConfig.safe_dict(self) -> 'dict[str, Any]'
```

Return a fresh diagnostic settings dictionary without exposing the token. / Возвращает новый словарь настроек для диагностики, не раскрывая токен.

### `ClientConfig.create_sync`

`xrocket_pay.ClientConfig.create_sync` · **Local setup / Локальная настройка**

```text
ClientConfig.create_sync(self, *, transport: 'httpx.BaseTransport | None' = None) -> 'XRocketPay'
```

Construct an independent synchronous client; use it in a `with` block or close it. No initial request. / Создаёт отдельный синхронный клиент без запроса; закройте его или используйте `with`.

### `ClientConfig.create_async`

`xrocket_pay.ClientConfig.create_async` · **Local setup / Локальная настройка**

```text
ClientConfig.create_async(self, *, transport: 'httpx.AsyncBaseTransport | None' = None) -> 'AsyncXRocketPay'
```

Construct an async client without awaiting the constructor. Close with `async with` or `aclose()`. / Создаёт async-клиент без `await` и отправки запроса. Для закрытия используйте `async with` или `aclose()`.

## Merchant IDs / Идентификаторы приложения

[Detailed guide / Подробное руководство](identifiers.md)

Supported `OperationKind` values: `invoice`, `payout`, `mass_payout_entry`, `personal_cheque`, `multi_cheque`, `deprecated_cheque`, `withdrawal`, `swap`. An ID is for correlation, not an unconditional provider guarantee against duplication. / ID связывает операцию с вашим заказом, но сам по себе не гарантирует, что произвольный повтор запроса безопасен.

**Offline example / Пример без сети**

```python
from xrocket_pay import make_client_id, client_id_payload, client_id_lookup

cid = make_client_id("example.shop", "invoice", "order-17", environment="testnet")
assert client_id_payload("invoice", cid) == {"clientInvoiceId": cid}
assert client_id_lookup("invoice", cid) == ("get_invoice", {"client_invoice_id": cid})
```

### `make_client_id`

`xrocket_pay.make_client_id` · **Local only / Без сети**

```text
make_client_id(namespace: 'str', operation: 'OperationKind', reference: 'str', *, environment: "Literal['testnet', 'production']", prefix: 'str' = 'xr') -> 'str'
```

Derive the same opaque ID from the same namespace, operation, business reference, environment and prefix. Persist it per logical operation. / Строит устойчивый ID по пространству имён, операции, ключу вашего заказа, среде и префиксу; сохраните его вместе с заказом.

### `validate_client_id`

`xrocket_pay.validate_client_id` · **Local only / Без сети**

```text
validate_client_id(value: 'str') -> 'str'
```

Check the format of a merchant-supplied ID and return the validated string. Does not check remote uniqueness. / Проверяет формат вашего ID и возвращает строку, но не проверяет уникальность у провайдера.

### `client_id_field`

`xrocket_pay.client_id_field` · **Local only / Без сети**

```text
client_id_field(operation: 'OperationKind') -> 'str'
```

Map an operation kind to the documented JSON field for its merchant ID. / Возвращает имя JSON-поля для вашего ID по типу операции.

### `client_id_payload`

`xrocket_pay.client_id_payload` · **Local only / Без сети**

```text
client_id_payload(operation: 'OperationKind', client_id: 'str') -> 'dict[str, str]'
```

Return just the validated ID as a single JSON field to merge into the full request. / Возвращает только одно поле с проверенным ID, а не готовый платёжный запрос.

### `client_id_lookup`

`xrocket_pay.client_id_lookup` · **Local only / Без сети**

```text
client_id_lookup(operation: 'OperationKind', client_id: 'str') -> 'tuple[str, dict[str, str]]'
```

Return the read method name and Python arguments for supported direct lookups. No network request; swap has no direct lookup. / Для доступного прямого поиска возвращает имя метода чтения и аргументы. Для обмена используйте `find_swap_by_client_id`.

## Prices and fees / Курс и комиссии

[Detailed guide / Подробное руководство](pricing.md)

Rates are fiat units per one crypto unit. Rate margin is separate from the provider fee: `merchant_absorbs` leaves the invoice price unchanged; `preserve_net` adjusts gross to target a net amount. `FiatQuote` and `FeeQuote` hold amounts as `Decimal`. Quotes do not reserve rates. / Курс — количество единиц фиата за монету. Поправка к курсу и комиссия приложения считаются раздельно. Котировка ничего не бронирует. Для денег передавайте строки или `Decimal`.

**Offline example / Пример без сети**

```python
from decimal import Decimal
from xrocket_pay import calculate_fiat_quote, calculate_fee_quote

# Fixture rate, not today's market price / Условный курс, не рыночная цена.
q = calculate_fiat_quote("100", fiat="RUB", asset="USDT",
                         fiat_per_asset="80", margin_percent="0", places=6)
assert q.crypto_amount == Decimal("1.25")
fee = calculate_fee_quote(q, fee_percent="2", mode="merchant_absorbs", places=6)
assert fee.invoice_body(client_invoice_id="order-17")["priceCurrency"] == "USDT"
```

### `calculate_fiat_quote`

`xrocket_pay.calculate_fiat_quote` · **Local only / Без сети**

```text
calculate_fiat_quote(fiat_amount: '_Number', *, fiat: 'str', asset: 'str', fiat_per_asset: '_Number', margin_percent: '_Number' = '0.5', places: 'int | None' = None) -> 'FiatQuote'
```

Convert fiat to crypto with a supplied rate in fiat units per coin. Divide fiat by the adjusted rate; a positive margin reduces the customer's crypto amount. `places` allows rounding down. / Делит цену в фиате на скорректированный курс за монету; положительная поправка уменьшает платёж. `places` задаёт округление вниз.

### `FiatQuote.invoice_body`

`xrocket_pay.FiatQuote.invoice_body` · **Local only / Без сети**

```text
FiatQuote.invoice_body(self, *, client_invoice_id: 'str | None' = None) -> 'InvoiceCreateRequestDto'
```

Build a fixed crypto-only invoice body from the quote, optionally with a merchant invoice ID. No invoice is created. / Собирает тело счёта в криптовалюте по котировке, при необходимости с ID заказа. Счёт не создаётся.

### `calculate_fee_quote`

`xrocket_pay.calculate_fee_quote` · **Local only / Без сети**

```text
calculate_fee_quote(amount: 'FiatQuote | _Number', *, fee_percent: '_Number', mode: 'FeeMode', places: 'int | None' = None, asset: 'str | None' = None) -> 'FeeQuote'
```

Apply an explicitly supplied fee to a crypto amount or fiat quote. Choose `merchant_absorbs` or `preserve_net`; inspect gross, fee and estimated net. / Применяет переданный процент комиссии; торговец либо несёт её сам, либо рассчитывает сумму к оплате для сохранения чистого дохода.

### `FeeQuote.invoice_body`

`xrocket_pay.FeeQuote.invoice_body` · **Local only / Без сети**

```text
FeeQuote.invoice_body(self, *, client_invoice_id: 'str | None' = None) -> 'InvoiceCreateRequestDto'
```

Build the fixed crypto invoice body using the quoted gross amount. / Формирует тело криптосчёта по рассчитанной полной сумме, без отправки.

### `FiatPricer`

`xrocket_pay.FiatPricer` · **Local setup / Локальная настройка**

```text
FiatPricer(client: 'XRocketPay', *, ttl_seconds: 'float' = 60, margin_percent: '_Number' = '0.5', max_pairs: 'int' = 128, fee_ttl_seconds: 'float' = 300, clock: 'Callable[[], float]' = <built-in function monotonic>) -> 'None'
```

Create a reusable rate/fee cache for one client; it is thread-safe. Construction does not fetch prices. / Создаёт потокобезопасный кэш курсов и комиссии для одного клиента. При создании курсы не запрашиваются.

### `AsyncFiatPricer`

`xrocket_pay.AsyncFiatPricer` · **Local setup / Локальная настройка**

```text
AsyncFiatPricer(client: 'AsyncXRocketPay', *, ttl_seconds: 'float' = 60, margin_percent: '_Number' = '0.5', max_pairs: 'int' = 128, fee_ttl_seconds: 'float' = 300, clock: 'Callable[[], float]' = <built-in function monotonic>) -> 'None'
```

Create a reusable async client's cache for a single event loop. Construction does not fetch prices. / Создаёт кэш для одного асинхронного клиента и его цикла событий; без запроса при создании.

### `FiatPricer.quote`

`xrocket_pay.FiatPricer.quote` · **Cache or remote read / Кэш или запрос на чтение**

```text
FiatPricer.quote(self, fiat_amount: '_Number', *, fiat: 'str', asset: 'str', margin_percent: '_Number | None' = None, places: 'int | None' = None, force_refresh: 'bool' = False) -> 'FiatQuote'
```

Use a cached or freshly fetched public rate; return a fiat-to-asset quote, not an invoice. `force_refresh` bypasses the cached rate. / Использует кэш или запрашивает курс; возвращает расчёт, не счёт. `force_refresh` обновляет курс.

### `AsyncFiatPricer.quote`

`xrocket_pay.AsyncFiatPricer.quote` · **Cache or remote read / Кэш или запрос на чтение** · `await`

```text
AsyncFiatPricer.quote(self, fiat_amount: '_Number', *, fiat: 'str', asset: 'str', margin_percent: '_Number | None' = None, places: 'int | None' = None, force_refresh: 'bool' = False) -> 'FiatQuote'
```

Use a cached or freshly fetched public rate; return a fiat-to-asset quote, not an invoice. `force_refresh` bypasses the cached rate. / Использует кэш или запрашивает курс; возвращает расчёт, не счёт. `force_refresh` обновляет курс.

### `FiatPricer.refresh`

`xrocket_pay.FiatPricer.refresh` · **Remote read / Запрос без изменения**

```text
FiatPricer.refresh(self, *, fiat: 'str', asset: 'str') -> 'Decimal'
```

Fetch the public pair rate and update the cache; return fiat per unit of asset. / Обновляет кэш запрошенной пары и возвращает цену единицы монеты в фиате.

### `AsyncFiatPricer.refresh`

`xrocket_pay.AsyncFiatPricer.refresh` · **Remote read / Запрос без изменения** · `await`

```text
AsyncFiatPricer.refresh(self, *, fiat: 'str', asset: 'str') -> 'Decimal'
```

Fetch the public pair rate and update the cache; return fiat per unit of asset. / Обновляет кэш запрошенной пары и возвращает цену единицы монеты в фиате.

### `FiatPricer.get_fee_percent`

`xrocket_pay.FiatPricer.get_fee_percent` · **Cache or remote read / Кэш или запрос на чтение**

```text
FiatPricer.get_fee_percent(self, *, force_refresh: 'bool' = False) -> 'Decimal'
```

Use cached commission or read authenticated app info; return the invoice fee percentage, not a monetary amount. / Возвращает процент комиссии из кэша или настроек приложения через авторизованный запрос; это не абсолютная сумма.

### `AsyncFiatPricer.get_fee_percent`

`xrocket_pay.AsyncFiatPricer.get_fee_percent` · **Cache or remote read / Кэш или запрос на чтение** · `await`

```text
AsyncFiatPricer.get_fee_percent(self, *, force_refresh: 'bool' = False) -> 'Decimal'
```

Use cached commission or read authenticated app info; return the invoice fee percentage, not a monetary amount. / Возвращает процент комиссии из кэша или настроек приложения через авторизованный запрос; это не абсолютная сумма.

### `FiatPricer.quote_with_fee`

`xrocket_pay.FiatPricer.quote_with_fee` · **Cache or remote read / Кэш или запрос на чтение**

```text
FiatPricer.quote_with_fee(self, fiat_amount: '_Number', *, fiat: 'str', asset: 'str', fee_mode: 'FeeMode', places: 'int | None' = None, margin_percent: '_Number | None' = None, force_refresh: 'bool' = False, force_fee_refresh: 'bool' = False) -> 'FeeQuote'
```

Return a quote including the chosen fee policy. May read both the public rate and authenticated app commission, each with its own cache. / Рассчитывает сумму с выбранным режимом комиссии; курс и комиссия имеют отдельные кэши.

### `AsyncFiatPricer.quote_with_fee`

`xrocket_pay.AsyncFiatPricer.quote_with_fee` · **Cache or remote read / Кэш или запрос на чтение** · `await`

```text
AsyncFiatPricer.quote_with_fee(self, fiat_amount: '_Number', *, fiat: 'str', asset: 'str', fee_mode: 'FeeMode', places: 'int | None' = None, margin_percent: '_Number | None' = None, force_refresh: 'bool' = False, force_fee_refresh: 'bool' = False) -> 'FeeQuote'
```

Return a quote including the chosen fee policy. May read both the public rate and authenticated app commission, each with its own cache. / Рассчитывает сумму с выбранным режимом комиссии; курс и комиссия имеют отдельные кэши.

## Address checkout / Счёт с адресом

[Detailed guide / Подробное руководство](checkout.md)

See also [invoice metadata](invoice_options.md) and [payment addresses](payment_address.md). `CheckoutTerms` is the price agreement; `Checkout` adds the provider invoice/address and expiry; `CheckoutVerification` describes the observed outcome. Persist terms and provider IDs on the server. / Условия заказа, выставленный счёт и подтверждение оплаты — три разные сущности. Храните их на сервере. Текст сообщения, ссылка или отправленное клиентом JSON-тело не доказывают оплату.

**Offline example / Пример без сети**

```python
from xrocket_pay import prepare_checkout, invoice_payment_link

# Synthetic terms only; in a real app select a currently advertised network.
# Только пример; в приложении выберите сеть из актуального каталога.
terms = prepare_checkout(client_invoice_id="order-17", amount="1.25", asset="USDT",
                         network="TRX", expires_in_ms=30 * 60 * 1000)
body = terms.invoice_body(description="Order 17", data={"order": "17"})
assert body["clientInvoiceId"] == "order-17"
assert invoice_payment_link({"status": "expired"}) is None
```

### `get_checkout_networks`

`xrocket_pay.get_checkout_networks` · **Remote read / Запрос без изменения**

```text
get_checkout_networks(client: 'XRocketPay', *, asset: 'str') -> 'tuple[Network, ...]'
```

Read the current crypto catalog for one asset. Use an offered network rather than inferring it from a symbol or address. / Читает каталог для одной монеты. Выбирайте сеть из ответа, не угадывайте по тикеру или адресу.

### `async_get_checkout_networks`

`xrocket_pay.async_get_checkout_networks` · **Remote read / Запрос без изменения** · `await`

```text
async_get_checkout_networks(client: 'AsyncXRocketPay', *, asset: 'str') -> 'tuple[Network, ...]'
```

Read the current crypto catalog for one asset. Use an offered network rather than inferring it from a symbol or address. / Читает каталог для одной монеты. Выбирайте сеть из ответа, не угадывайте по тикеру или адресу.

### `prepare_checkout`

`xrocket_pay.prepare_checkout` · **Local only / Без сети**

```text
prepare_checkout(*, client_invoice_id: 'str', amount: 'str | Decimal | FiatQuote | FeeQuote', network: 'Network', asset: 'str | None' = None, expires_in_ms: 'int', expected_net: 'str | Decimal | None' = None) -> 'CheckoutTerms'
```

Validate the chosen amount or quote, asset, network and expiry in milliseconds. Returns agreed terms, not an address or invoice. / Проверяет сумму либо котировку, монету, сеть и срок в миллисекундах. Результат — условия заказа, ещё не счёт и не адрес.

### `CheckoutTerms.public_details`

`xrocket_pay.CheckoutTerms.public_details` · **Local only / Без сети**

```text
CheckoutTerms.public_details(self) -> 'dict[str, str | int | None]'
```

Return displayable monetary terms; the result does not prove a payment. / Возвращает денежные условия для интерфейса, не подтверждение платежа.

### `CheckoutTerms.invoice_body`

`xrocket_pay.CheckoutTerms.invoice_body` · **Local only / Без сети**

```text
CheckoutTerms.invoice_body(self, *, description: 'str | None' = None, callback: 'InvoiceCallbackRequestDto | None' = None, url: 'InvoiceUrlRequestDto | None' = None, customer: 'InvoiceCustomerRequestDto | None' = None, data: 'Mapping[str, Any] | None' = None, platform_id: 'str | None' = None) -> 'InvoiceCreateRequestDto'
```

Build a fixed crypto invoice request from the terms plus optional server-controlled metadata. Does not submit it. / Собирает тело фиксированного криптосчёта с необязательными метаданными сервера. Не отправляет запрос.

### `create_checkout`

`xrocket_pay.create_checkout` · **Remote write / Изменяет данные у провайдера**

```text
create_checkout(client: 'XRocketPay', terms: 'CheckoutTerms', *, on_invoice_created: 'Callable[[InvoiceCreated], None] | None' = None, now: '_Clock' = <function _utc>, description: 'str | None' = None, callback: 'InvoiceCallbackRequestDto | None' = None, url: 'InvoiceUrlRequestDto | None' = None, customer: 'InvoiceCustomerRequestDto | None' = None, data: 'Mapping[str, Any] | None' = None, platform_id: 'str | None' = None) -> 'Checkout'
```

Create a fixed invoice and then its network payment address. Persist the first ID via `on_invoice_created`; if a stage fails, reconcile instead of submitting both writes again. / Создаёт счёт, затем адрес для него. Сохраните ID через `on_invoice_created`; при сбое выясните состояние, не повторяйте оба действия.

### `async_create_checkout`

`xrocket_pay.async_create_checkout` · **Remote write / Изменяет данные у провайдера** · `await`

```text
async_create_checkout(client: 'AsyncXRocketPay', terms: 'CheckoutTerms', *, on_invoice_created: 'Callable[[InvoiceCreated], Awaitable[None]] | None' = None, now: '_Clock' = <function _utc>, description: 'str | None' = None, callback: 'InvoiceCallbackRequestDto | None' = None, url: 'InvoiceUrlRequestDto | None' = None, customer: 'InvoiceCustomerRequestDto | None' = None, data: 'Mapping[str, Any] | None' = None, platform_id: 'str | None' = None) -> 'Checkout'
```

Create a fixed invoice and then its network payment address. Persist the first ID via `on_invoice_created`; if a stage fails, reconcile instead of submitting both writes again. / Создаёт счёт, затем адрес для него. Сохраните ID через `on_invoice_created`; при сбое выясните состояние, не повторяйте оба действия.

### `attach_payment_address`

`xrocket_pay.attach_payment_address` · **Remote write / Изменяет данные у провайдера**

```text
attach_payment_address(client: 'XRocketPay', terms: 'CheckoutTerms', invoice_id: 'str', *, now: '_Clock' = <function _utc>) -> 'Checkout'
```

Validate a known invoice and selected network, then request its address. No new invoice; a failed/ambiguous response may follow a successful address creation. / Проверяет существующий счёт и сеть, затем создаёт адрес. При неоднозначном исходе не запрашивайте второй адрес вслепую.

### `async_attach_payment_address`

`xrocket_pay.async_attach_payment_address` · **Remote write / Изменяет данные у провайдера** · `await`

```text
async_attach_payment_address(client: 'AsyncXRocketPay', terms: 'CheckoutTerms', invoice_id: 'str', *, now: '_Clock' = <function _utc>) -> 'Checkout'
```

Validate a known invoice and selected network, then request its address. No new invoice; a failed/ambiguous response may follow a successful address creation. / Проверяет существующий счёт и сеть, затем создаёт адрес. При неоднозначном исходе не запрашивайте второй адрес вслепую.

### `Checkout.public_details`

`xrocket_pay.Checkout.public_details` · **Local only / Без сети**

```text
Checkout.public_details(self, *, now: 'datetime | None' = None) -> 'dict[str, str | int | None]'
```

Return customer-facing terms, address, expiry and display-only status. Check payment separately. / Возвращает условия, адрес, срок и отображаемый статус; сам факт оплаты проверяется отдельно.

### `Checkout.to_record`

`xrocket_pay.Checkout.to_record` · **Local only / Без сети**

```text
Checkout.to_record(self) -> 'dict[str, object]'
```

Create a versioned server-side record without writing it anywhere. Your application stores it. / Создаёт версионированное представление для хранения; запись в БД выполняет приложение.

### `Checkout.from_record`

`xrocket_pay.Checkout.from_record` · **Local only / Без сети**

```text
Checkout.from_record(record: 'object') -> 'Checkout'
```

Restore a checkout from the trusted application's record. Never use a browser-supplied record for settlement. / Восстанавливает объект из сохранённой записи доверенного сервера. Не используйте запись от клиента как подтверждение оплаты.

### `invoice_payment_link`

`xrocket_pay.invoice_payment_link` · **Local only / Без сети**

```text
invoice_payment_link(invoice: 'Mapping[str, object]', *, environment: 'Environment' = 'testnet', now: '_Clock' = <function _utc>) -> 'str | None'
```

Validate the provider invoice's Telegram link for the selected environment; return a URL or `None`. Never fetches it. / Проверяет ссылку оплаты для выбранного окружения; возвращает URL или `None`, не открывая ссылку.

### `verify_checkout_payment`

`xrocket_pay.verify_checkout_payment` · **Local only / Без сети**

```text
verify_checkout_payment(checkout: 'Checkout', invoice: 'object', payment_page: 'object', *, queried_invoice_id: 'str', max_evidence_bytes: 'int' = 16777216) -> 'CheckoutVerification'
```

Check a stored checkout against complete, trusted, invoice-scoped REST evidence for on-chain payments only. Inspect `verified` and `reason`; unknown evidence is not success. / Сверяет заказ с полной доверенной историей данного счёта только для оплаты по адресу. Проверяйте `verified` и `reason`.

### `check_checkout`

`xrocket_pay.check_checkout` · **Remote read / Запрос без изменения**

```text
check_checkout(client: 'XRocketPay', checkout: 'Checkout', *, max_evidence_bytes: 'int' = 16777216) -> 'CheckoutVerification'
```

Fetch invoice and bounded payment evidence for a stored checkout, then verify its on-chain payment. No auto-fulfilment. / Читает счёт и ограниченную по объёму историю для проверки оплаты по адресу; не выдаёт услугу.

### `async_check_checkout`

`xrocket_pay.async_check_checkout` · **Remote read / Запрос без изменения** · `await`

```text
async_check_checkout(client: 'AsyncXRocketPay', checkout: 'Checkout', *, max_evidence_bytes: 'int' = 16777216) -> 'CheckoutVerification'
```

Fetch invoice and bounded payment evidence for a stored checkout, then verify its on-chain payment. No auto-fulfilment. / Читает счёт и ограниченную по объёму историю для проверки оплаты по адресу; не выдаёт услугу.

### `verify_internal_payment`

`xrocket_pay.verify_internal_payment` · **Local only / Без сети**

```text
verify_internal_payment(terms: 'CheckoutTerms', invoice_id: 'str', invoice: 'object', payment_page: 'object', *, queried_invoice_id: 'str', max_evidence_bytes: 'int' = 16777216) -> 'CheckoutVerification'
```

Verify complete trusted REST evidence of payment from xRocket balance against the stored invoice and terms. Not an internal payout. / По полным данным счёта проверяет именно оплату с баланса xRocket; это не выплата по Chat ID.

### `check_internal_payment`

`xrocket_pay.check_internal_payment` · **Remote read / Запрос без изменения**

```text
check_internal_payment(client: 'XRocketPay', terms: 'CheckoutTerms', invoice_id: 'str', *, environment: 'str', max_evidence_bytes: 'int' = 16777216) -> 'CheckoutVerification'
```

Read invoice/payment evidence for the given environment, then check balance-funded payment. / Читает счёт и историю, сверяет оплату с баланса в заданном окружении.

### `async_check_internal_payment`

`xrocket_pay.async_check_internal_payment` · **Remote read / Запрос без изменения** · `await`

```text
async_check_internal_payment(client: 'AsyncXRocketPay', terms: 'CheckoutTerms', invoice_id: 'str', *, environment: 'str', max_evidence_bytes: 'int' = 16777216) -> 'CheckoutVerification'
```

Read invoice/payment evidence for the given environment, then check balance-funded payment. / Читает счёт и историю, сверяет оплату с баланса в заданном окружении.

### `underpayment_message`

`xrocket_pay.underpayment_message` · **Local only / Без сети**

```text
underpayment_message(checkout: 'Checkout', evidence: 'CheckoutVerification', *, language: "Literal['ru', 'en']" = 'ru', additional_payment_confirmed: 'bool' = False, now: 'datetime | None' = None) -> 'str | None'
```

Return text only for a confirmed shortfall; may return `None`. Only allow top-up instructions after a fresh check confirms the same address accepts a top-up. / Возвращает текст при подтверждённой недоплате или `None`. Просить доплату можно только после проверки, что адрес её принимает.

## Histories and reporting / История и отчётность

[Detailed guide / Подробное руководство](pagination.md)

See [invoice summaries](invoice_summary.md). `CursorPage` has `items` and `next_cursor`. Only cursor-backed list operations from `PAGINATED_ENDPOINTS` are supported; unsupported filters or malformed pagination can fail. The cash-flow summary is not a settlement policy. / Итераторы предназначены для списков с курсором, а не для любого запроса. Для отчёта нужны все строки счёта в одной среде; не суммируйте разные монеты.

**Offline example / Пример без сети**

```python
from xrocket_pay import collect_items

class OfflineList:
    def list_invoices(self, **filters):
        return {"items": [{"id": "sample-1"}], "pagination": {"next": None, "total": 1}}

assert collect_items(OfflineList(), "list_invoices", max_items=1) == [{"id": "sample-1"}]
```

### `iter_pages`

`xrocket_pay.iter_pages` · **Remote read / Запрос без изменения**

```text
iter_pages(client: 'SyncEndpoints', endpoint: 'CursorEndpoint', *, cursor: 'str | None' = None, limit: 'int' = 100, max_pages: 'int' = 20, max_items: 'int' = 2000, **filters: 'Any') -> 'Iterator[CursorPage]'
```

Return a lazy cursor iterator: copy filters now and fetch one page on iteration. Caps prevent unbounded scans; store a checkpoint only after consuming its page. / Сразу копирует фильтры, запрашивает по одной странице только при обходе. Сохраняйте курсор после обработки страницы.

### `async_iter_pages`

`xrocket_pay.async_iter_pages` · **Remote read / Запрос без изменения** · `async for` (not `await` / без `await`)

```text
async_iter_pages(client: 'AsyncEndpoints', endpoint: 'CursorEndpoint', *, cursor: 'str | None' = None, limit: 'int' = 100, max_pages: 'int' = 20, max_items: 'int' = 2000, **filters: 'Any') -> 'AsyncIterator[CursorPage]'
```

Return a lazy cursor iterator: copy filters now and fetch one page on iteration. Caps prevent unbounded scans; store a checkpoint only after consuming its page. / Сразу копирует фильтры, запрашивает по одной странице только при обходе. Сохраняйте курсор после обработки страницы.

### `collect_items`

`xrocket_pay.collect_items` · **Remote read / Запрос без изменения**

```text
collect_items(client: 'SyncEndpoints', endpoint: 'CursorEndpoint', **options: 'Any') -> 'list[dict[str, Any]]'
```

Consume the bounded cursor iterator and return its rows as a list, or raise on a limit/error. Never interpret a failed walk as the whole history. / Собирает записи до конца в пределах лимитов либо выдаёт исключение; ошибка не означает полную историю.

### `async_collect_items`

`xrocket_pay.async_collect_items` · **Remote read / Запрос без изменения** · `await`

```text
async_collect_items(client: 'AsyncEndpoints', endpoint: 'CursorEndpoint', **options: 'Any') -> 'list[dict[str, Any]]'
```

Consume the bounded cursor iterator and return its rows as a list, or raise on a limit/error. Never interpret a failed walk as the whole history. / Собирает записи до конца в пределах лимитов либо выдаёт исключение; ошибка не означает полную историю.

### `summarize_invoice_payments`

`xrocket_pay.summarize_invoice_payments` · **Local only / Без сети**

```text
summarize_invoice_payments(invoice: 'Mapping[str, Any]', payment_page: 'Mapping[str, Any]', *, queried_invoice_id: 'str') -> 'InvoicePaymentSummary'
```

Aggregate trusted complete history for this invoice into counts and separate gross/net by asset. If incomplete, inspect issues rather than treating totals as authoritative. / Из полной истории одного счёта собирает количества и суммы до и после комиссий по валютам; при неполноте смотрите `issues`.

### `get_invoice_summary`

`xrocket_pay.get_invoice_summary` · **Remote read / Запрос без изменения**

```text
get_invoice_summary(client: 'SyncEndpoints', invoice_id: 'str', *, limit: 'int' = 100, max_pages: 'int' = 20, max_items: 'int' = 2000) -> 'InvoicePaymentSummary'
```

Fetch one invoice and bounded sequential pages; return a summary, not an instruction to fulfil. / Читает счёт и страницы истории; результат — отчёт, не команда выдать услугу.

### `async_get_invoice_summary`

`xrocket_pay.async_get_invoice_summary` · **Remote read / Запрос без изменения** · `await`

```text
async_get_invoice_summary(client: 'AsyncEndpoints', invoice_id: 'str', *, limit: 'int' = 100, max_pages: 'int' = 20, max_items: 'int' = 2000) -> 'InvoicePaymentSummary'
```

Fetch one invoice and bounded sequential pages; return a summary, not an instruction to fulfil. / Читает счёт и страницы истории; результат — отчёт, не команда выдать услугу.

## Mass payouts / Массовые выплаты

[Detailed guide / Подробное руководство](payouts.md)

`PayoutEntry` supplies target, amount and stable client payout ID. A plan checks the nominal balance; it does not reserve funds or guarantee all rows succeed. Review per-entry outcomes. / В каждой строке задайте получателя, сумму и свой ID. План не резервирует деньги и не гарантирует успех каждой выплаты.

**Offline example / Пример без сети**

```python
from decimal import Decimal
from xrocket_pay import PayoutEntry, calculate_mass_payout_plan

entry = PayoutEntry(target="12345678", amount="0.10", client_payout_id="payout-17")
plan = calculate_mass_payout_plan(asset="USDT", payouts=[entry],
    balances={"balances": [{"asset":"USDT", "available":"1.00"}]})
assert plan.total == Decimal("0.10") and plan.balance_sufficient
```

### `calculate_mass_payout_plan`

`xrocket_pay.calculate_mass_payout_plan` · **Local only / Без сети**

```text
calculate_mass_payout_plan(*, asset: 'str', payouts: 'Sequence[PayoutEntry]', balances: 'object') -> 'MassPayoutPlan'
```

Validate individual payout records and check the supplied available-balance snapshot. Return the plan, not transfers. / Проверяет строки выплат и предоставленный остаток; создаёт план, но не переводы.

### `plan_mass_payouts`

`xrocket_pay.plan_mass_payouts` · **Remote read / Запрос без изменения**

```text
plan_mass_payouts(client: 'XRocketPay', *, asset: 'str', payouts: 'Sequence[PayoutEntry]') -> 'MassPayoutPlan'
```

Read balances and calculate the whole plan for one asset and its recipient entries. / Читает балансы и рассчитывает план выплат по одной монете и переданным получателям.

### `async_plan_mass_payouts`

`xrocket_pay.async_plan_mass_payouts` · **Remote read / Запрос без изменения** · `await`

```text
async_plan_mass_payouts(client: 'AsyncXRocketPay', *, asset: 'str', payouts: 'Sequence[PayoutEntry]') -> 'MassPayoutPlan'
```

Read balances and calculate the whole plan for one asset and its recipient entries. / Читает балансы и рассчитывает план выплат по одной монете и переданным получателям.

### `MassPayoutPlan.payout_body`

`xrocket_pay.MassPayoutPlan.payout_body` · **Local only / Без сети**

```text
MassPayoutPlan.payout_body(self, *, confirm: 'bool' = False) -> 'MassPayoutsCreateRequestDto'
```

Produce a batch request body only when the plan satisfies checks and the application explicitly confirms. Does not send the batch. / Возвращает данные пакета после проверок и явного подтверждения; не перечисляет деньги.

### `reconcile_mass_payouts`

`xrocket_pay.reconcile_mass_payouts` · **Local only / Без сети**

```text
reconcile_mass_payouts(plan: 'MassPayoutPlan', response: 'object') -> 'MassPayoutResult'
```

Match the response to planned entries by stable client payout ID, not order or amount. Ambiguous results never initiate retries. / Сопоставляет ответ со строками по устойчивому ID выплат, не по позиции или сумме. Не повторяет спорные операции.

## Swaps / Обмен

[Detailed guide / Подробное руководство](swaps.md)

Choose `amount` (spend) **or** `receive_amount` (receive), never both. `SwapQuote.ready` is preflight, not a held rate; the actual swap is a separate API operation. / Выберите входную либо выходную сумму. Готовность оценки не фиксирует курс и не создаёт обмен.

**Offline example / Пример без сети**

```python
from xrocket_pay import calculate_swap_quote

q = calculate_swap_quote(from_asset="USDT", to_asset="BTC", amount="100",
    route={"assetIn":{"code":"USDT"}, "assetOut":{"code":"BTC"},
           "params":{"minAmount":"10", "maxAmount":"500"}},
    estimate={"fromAsset":"USDT", "toAsset":"BTC", "fromAmount":"100",
              "toAmount":"0.00125", "rate":"0.0000125"},
    balances={"balances":[{"asset":"USDT", "available":"200"}]})
assert q.ready  # Synthetic preview only / Только расчёт на условных данных
```

### `calculate_swap_quote`

`xrocket_pay.calculate_swap_quote` · **Local only / Без сети**

```text
calculate_swap_quote(*, from_asset: 'str', to_asset: 'str', amount: 'Number | None' = None, receive_amount: 'Number | None' = None, route: 'object', estimate: 'object', balances: 'object') -> 'SwapQuote'
```

Use a supplied route, estimate and balance snapshot to validate one exact-input or exact-output quote. Inspect `ready` and `issues`. / Проверяет направление, прогноз и остаток для заданной суммы входа либо выхода. Результат — оценка, а не размещённый обмен.

### `quote_swap`

`xrocket_pay.quote_swap` · **Remote read / Запрос без изменения**

```text
quote_swap(client: 'XRocketPay', *, from_asset: 'str', to_asset: 'str', amount: 'Number | None' = None, receive_amount: 'Number | None' = None) -> 'SwapQuote'
```

Read the pair limits, request a non-mutating estimate (POST) and read balance. Set exactly one of `amount` or `receive_amount`. / Читает ограничения пары, получает оценку через POST без размещения обмена и читает баланс. Укажите либо входную, либо выходную сумму.

### `async_quote_swap`

`xrocket_pay.async_quote_swap` · **Remote read / Запрос без изменения** · `await`

```text
async_quote_swap(client: 'AsyncXRocketPay', *, from_asset: 'str', to_asset: 'str', amount: 'Number | None' = None, receive_amount: 'Number | None' = None) -> 'SwapQuote'
```

Read the pair limits, request a non-mutating estimate (POST) and read balance. Set exactly one of `amount` or `receive_amount`. / Читает ограничения пары, получает оценку через POST без размещения обмена и читает баланс. Укажите либо входную, либо выходную сумму.

### `SwapQuote.swap_body`

`xrocket_pay.SwapQuote.swap_body` · **Local only / Без сети**

```text
SwapQuote.swap_body(self, *, client_order_id: 'str', confirm: 'bool' = False) -> 'SwapCreateRequestDto'
```

Build the exchange request from a ready quote, stored client order ID and explicit confirmation. No swap is submitted. / Формирует тело заявки из готовой оценки, вашего ID и явного подтверждения; не отправляет заявку.

### `find_swap_by_client_id`

`xrocket_pay.find_swap_by_client_id` · **Remote read / Запрос без изменения**

```text
find_swap_by_client_id(client: 'XRocketPay', client_order_id: 'str', *, limit: 'int' = 100, max_pages: 'int' = 20, max_items: 'int' = 2000) -> 'SwapLookup'
```

Search bounded swap-history pages for the stored client order ID. Inspect the result, reason and scan counts; do not retry an uncertain order. / Ищет заданный ID в пределах лимита страниц и записей. Смотрите результат и причину; не повторяйте обмен при неопределённости.

### `async_find_swap_by_client_id`

`xrocket_pay.async_find_swap_by_client_id` · **Remote read / Запрос без изменения** · `await`

```text
async_find_swap_by_client_id(client: 'AsyncXRocketPay', client_order_id: 'str', *, limit: 'int' = 100, max_pages: 'int' = 20, max_items: 'int' = 2000) -> 'SwapLookup'
```

Search bounded swap-history pages for the stored client order ID. Inspect the result, reason and scan counts; do not retry an uncertain order. / Ищет заданный ID в пределах лимита страниц и записей. Смотрите результат и причину; не повторяйте обмен при неопределённости.

## Withdrawals / Выводы

[Detailed guide / Подробное руководство](withdrawals.md)

`WithdrawalQuote` exposes fee asset, per-asset debits, shortfall and `issues`; spendable balance can change before approval. Read current network/asset limits rather than copying the example. / Объект показывает валюту комиссии, списания по монетам, нехватку средств и причины отказа. Комиссии и минимумы из примера условные.

**Offline example / Пример без сети**

```python
from decimal import Decimal
from xrocket_pay import calculate_withdrawal_quote

q = calculate_withdrawal_quote("0.01", asset="GRAM", network="TON",
    currencies=[{"code":"GRAM", "kind":"crypto", "networks":[{"code":"TON"}]}],
    quotas={"withdrawMinSize":"0.000000001", "withdrawFee":"0.15",
            "withdrawFeeAsset":"GRAM", "precision":9},
    balances={"balances":[{"asset":"GRAM", "available":"0.05"}]})
assert not q.ready and q.debits[0].shortfall == Decimal("0.11")
```

### `calculate_withdrawal_quote`

`xrocket_pay.calculate_withdrawal_quote` · **Local only / Без сети**

```text
calculate_withdrawal_quote(amount: 'Number', *, asset: 'str', network: 'str', currencies: 'object', quotas: 'object', balances: 'object', minimum_received: 'Number | None' = None) -> 'WithdrawalQuote'
```

Use supplied asset/network catalog, quota and balance snapshots to check fees, precision, minimums and available funds. `ready=False` is a possible valid result. / По снимкам каталога, лимитов и балансов проверяет комиссию, точность, минимум и доступные средства. `ready=False` — нормальный результат проверки.

### `quote_withdrawal`

`xrocket_pay.quote_withdrawal` · **Remote read / Запрос без изменения**

```text
quote_withdrawal(api: 'XRocketPay', amount: 'Number', *, asset: 'str', network: 'str', minimum_received: 'Number | None' = None) -> 'WithdrawalQuote'
```

Read the crypto catalog, withdrawal quotas and balances to preflight one amount and network. No funds are reserved or moved. / Читает каталог, лимиты и остатки для проверки суммы и сети; не резервирует и не выводит деньги.

### `async_quote_withdrawal`

`xrocket_pay.async_quote_withdrawal` · **Remote read / Запрос без изменения** · `await`

```text
async_quote_withdrawal(api: 'AsyncXRocketPay', amount: 'Number', *, asset: 'str', network: 'str', minimum_received: 'Number | None' = None) -> 'WithdrawalQuote'
```

Read the crypto catalog, withdrawal quotas and balances to preflight one amount and network. No funds are reserved or moved. / Читает каталог, лимиты и остатки для проверки суммы и сети; не резервирует и не выводит деньги.

### `WithdrawalQuote.withdrawal_body`

`xrocket_pay.WithdrawalQuote.withdrawal_body` · **Local only / Без сети**

```text
WithdrawalQuote.withdrawal_body(self, *, address: 'str', client_withdrawal_id: 'str', confirm: 'bool' = False) -> 'WithdrawalCreateRequestDto'
```

Build the request from a ready quote, exact address, merchant withdrawal ID and explicit confirmation. Does not send it or correct the address. / Собирает тело вывода по готовой оценке, точному адресу и вашему ID после подтверждения. Не исправляет адрес и не отправляет деньги.

## Webhook receipts / Входящие вебхуки

[Detailed guide / Подробное руководство](webhooks.md)

Use the configured webhook secret for the same app/environment and the bytes exactly as received. Signature verification authenticates the delivery, not order fulfilment. Durably deduplicate before applying the business effect; authenticate, store, then acknowledge. / Проверяйте исходные байты, не пересобирайте JSON. После проверки сохраните ID доставки и примените бизнес-действие идемпотентно; SDK не хранит состояние. See [official signature specification](https://docs.xrocket.exchange/api/pay/webhooks/signature).

**Offline example / Пример без сети**

```python
from xrocket_pay import webhook_delivery_id

# Already authenticated envelope in real use; fake ID for this local example.
# В реальном приложении сначала проверьте подпись; здесь условный ID.
assert webhook_delivery_id({"id": "delivery-example"}) == "delivery-example"
```

### `verify_webhook`

`xrocket_pay.verify_webhook` · **Local only / Без сети**

```text
verify_webhook(raw_body: 'bytes', headers: 'Mapping[str, str]', secret: 'str | bytes', *, now_ms: 'int | None' = None, tolerance_ms: 'int' = 300000, max_body_bytes: 'int' = 1048576) -> 'dict[str, Any]'
```

Authenticate v1 signature and freshness from the unmodified request bytes and headers, then parse the envelope. Failure raises `WebhookVerificationError`; no business action. / Проверяет подпись v1 и время по исходным байтам и заголовкам, затем разбирает событие; при ошибке — `WebhookVerificationError`. Бизнес-действий нет.

### `verify_webhook_event`

`xrocket_pay.verify_webhook_event` · **Local only / Без сети**

```text
verify_webhook_event(raw_body: 'bytes', headers: '_EventHeaders', secret: 'str | bytes', *, now_ms: 'int | None' = None, tolerance_ms: 'int' = 300000, max_body_bytes: 'int' = 1048576) -> 'VerifiedWebhookEvent'
```

Authenticate and classify one delivery; accepts mappings or raw header pairs. An unrecognized event stays unknown. No database update, dispatch or HTTP acknowledgement. / Проверяет и классифицирует доставку, в том числе по сырым парам заголовков. Незнакомое событие остаётся неизвестным. Не сохраняет, не вызывает обработчик и не отвечает HTTP.

### `webhook_delivery_id`

`xrocket_pay.webhook_delivery_id` · **Local only / Без сети**

```text
webhook_delivery_id(event: 'Mapping[str, Any]') -> 'str'
```

Read the original stable ID from an authenticated envelope. It is not a payment/merchant ID; durable deduplication belongs to the app. / Из проверенного события извлекает ID доставки, а не счёта или заказа; защиту от повторной обработки реализует приложение.

## Telegram presentation / Сообщения Telegram

[Detailed guide / Подробное руководство](telegram.md)

Import formatters from `xrocket_pay.telegram`, not from the package root. They return a Telegram-compatible dictionary (text, parse mode, optional markup) and never call Telegram. Set `language` (`ru`/`en`) separately from the payment environment. Your bot can instead render its own text and buttons. / Форматтеры возвращают словарь для вашего бота; они ничего не отправляют. Можно полностью заменить оформление и кнопки. Ссылка провайдера и наличие кнопки зависят от типа операции, состояния и доступных данных.

**Offline example / Пример без сети**

```python
from xrocket_pay.telegram import invoice_message

card = invoice_message({"priceAmount": "0.1", "priceCurrency": "USDT", "status": "active"},
                       language="ru", environment="testnet")
assert card["parse_mode"] == "HTML" and "0,1 USDT" in card["text"]
assert "reply_markup" not in card  # No link supplied / Ссылки нет
```

### `invoice_message`

`xrocket_pay.telegram.invoice_message` · **Local markup / Только оформление**

```text
invoice_message(data: 'DTO', *, language: 'Language' = 'ru', environment: 'Environment' = 'testnet', merchant_name: 'str | None' = None) -> 'TelegramMessage'
```

Format an invoice DTO and, when suitable, its provider pay link. This is a bill, not a receipt. / Оформляет счёт и подходящую ссылку провайдера; само сообщение не подтверждает оплату.

### `payment_message`

`xrocket_pay.telegram.payment_message` · **Local markup / Только оформление**

```text
payment_message(data: 'DTO', *, language: 'Language' = 'ru', environment: 'Environment' = 'testnet', merchant_name: 'str | None' = None) -> 'TelegramMessage'
```

Format one actual payment row, including its available gross/net information, not the whole invoice. / Оформляет один платёж, включая доступные суммы до и после удержаний, а не весь счёт.

### `payout_message`

`xrocket_pay.telegram.payout_message` · **Local markup / Только оформление**

```text
payout_message(data: 'DTO', *, language: 'Language' = 'ru', environment: 'Environment' = 'testnet', merchant_name: 'str | None' = None) -> 'TelegramMessage'
```

Format a direct payout to a user; a completed transfer needs no claim link. / Оформляет выплату пользователю: кнопка получения для уже выполненного перевода не нужна.

### `personal_cheque_message`

`xrocket_pay.telegram.personal_cheque_message` · **Local markup / Только оформление**

```text
personal_cheque_message(data: 'DTO', *, language: 'Language' = 'ru', environment: 'Environment' = 'testnet', merchant_name: 'str | None' = None) -> 'TelegramMessage'
```

Format a personal cheque as a claim invitation or receipt according to supplied data. / Оформляет персональный чек как приглашение получить либо как квитанцию по переданным данным.

### `multi_cheque_message`

`xrocket_pay.telegram.multi_cheque_message` · **Local markup / Только оформление**

```text
multi_cheque_message(data: 'DTO', *, language: 'Language' = 'ru', environment: 'Environment' = 'testnet', merchant_name: 'str | None' = None) -> 'TelegramMessage'
```

Format a multi-cheque including total, share per recipient and capacity when provided. / Оформляет мультичек: общая сумма, доля на одного и число получателей из данных чека.

### `cheque_message`

`xrocket_pay.telegram.cheque_message` · **Local markup / Только оформление**

```text
cheque_message(data: 'DTO', *, amount: 'str | None' = None, language: 'Language' = 'ru', environment: 'Environment' = 'testnet', merchant_name: 'str | None' = None) -> 'TelegramMessage'
```

Format the deprecated cheque DTO. Its response omits amount; optionally pass a verified amount from your own record, never guess. / Оформляет устаревший вид чека. Если в ответе нет суммы, передайте известную из своей записи либо опустите её.

### `withdrawal_link_message`

`xrocket_pay.telegram.withdrawal_link_message` · **Local markup / Только оформление**

```text
withdrawal_link_message(data: 'DTO', *, language: 'Language' = 'ru', environment: 'Environment' = 'testnet', merchant_name: 'str | None' = None) -> 'TelegramMessage'
```

Format a provider's withdrawal review link; this is not a successful-withdrawal receipt. / Оформляет ссылку для подтверждения вывода, не сообщение об успешном выводе.

### `withdrawal_message`

`xrocket_pay.telegram.withdrawal_message` · **Local markup / Только оформление**

```text
withdrawal_message(data: 'DTO', *, language: 'Language' = 'ru', environment: 'Environment' = 'testnet', merchant_name: 'str | None' = None) -> 'TelegramMessage'
```

Format the withdrawal status without displaying raw addresses or hashes. / Оформляет статус вывода без публикации адресов и хешей.

### `swap_message`

`xrocket_pay.telegram.swap_message` · **Local markup / Только оформление**

```text
swap_message(data: 'DTO', *, language: 'Language' = 'ru', environment: 'Environment' = 'testnet', merchant_name: 'str | None' = None) -> 'TelegramMessage'
```

Format an exchange order DTO, not an estimate of a proposed trade. / Оформляет реальную заявку на обмен, не предварительную оценку.
