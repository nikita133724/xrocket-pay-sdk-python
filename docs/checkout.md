# Website checkout / Оплата на сайте

[Русский](#русский) · [English](#english) · [Примеры / Examples](#примеры--examples) · [Адрес существующего счёта / Existing invoice](invoice_options.md) · [Сводка платежей / Payment summary](invoice_summary.md)

## Русский

### Для чего подходит

Этот помощник выпускает **один фиксированный криптовалютный счёт на один платёж** и один адрес для внешнего кошелька. Он подходит для заказа товара/услуги с заранее согласованной ценой; открытые суммы (`minPayment`), многоразовые счета и отдельные валюты цены/выплаты доступны через самостоятельные REST-методы, а для отчёта по ним используйте [сводку платежей](invoice_summary.md). Оплату из баланса xRocket проверяйте отдельно. Если счёт уже создан для оплаты через Telegram, не создавайте новый: [подключите адрес существующего счёта](invoice_options.md).

SDK устанавливается из PyPI: `python -m pip install xrocket-pay-sdk`. Используйте `XRocketPay` или `AsyncXRocketPay` в доверенном backend, с токеном нужного приложения, средой `testnet` или `production` (по умолчанию testnet). Не используйте реальные средства для счёта testnet. SDK не хранит ключи, базу заказов, не выдает товары, не посылает уведомления и не производит дополнительный платёж или возврат сам.

### Подготовка и согласование цены

1. Получите актуальные сети выбранной монеты через `get_checkout_networks(client, asset=...)` или асинхронный аналог. Покажите варианты покупателю, не угадывайте сеть по названию монеты.
2. `prepare_checkout` принимает точную криптосумму строкой/Decimal и `asset`, либо `FiatQuote`/`FeeQuote`; требуется стабильный `client_invoice_id`, согласованная сеть и положительное `expires_in_ms` в миллисекундах. Суммы не передавайте float. Для устойчивых ID см. [идентификаторы](identifiers.md).
3. `FiatPricer.quote_with_fee` получает курс и комиссию приложения, с кэшем. Режим `merchant_absorbs` оставляет цену клиента неизменной; `preserve_net` увеличивает сумму к оплате, чтобы по расчёту осталось не меньше базовой цены. В последнем случае SDK сохраняет порог поступления `expected_net`; можно задать дополнительный минимум явно. Согласуйте режим до оплаты. Фактическое поступление зависит от процессора; расчёт не гарантия.
4. `terms.public_details()` показывает согласованные сумму, сеть, оценки комиссии и чистого поступления; это только данные представления, не запись условий заказа: в них нет `client_invoice_id` и точного порога `expected_net`. Комиссия сети/кошелька, которую покупателю отдельно показывает его кошелёк, SDK не известна (`wallet_network_fee=None`): это не нулевая комиссия. Сумма, поступившая на адрес, должна соответствовать счёту после учёта возможных удержаний кошелька.
5. Сохраните точные исходные условия, ID заказа и среду в своей БД **до** отправки запроса, получите подтверждение покупателя и сериализуйте запросы на тот же заказ. Не пересчитывайте цену автоматически после согласования при движении курса.

### Выпуск счёта и адреса

`create_checkout(client, terms, ...)` (или `await async_create_checkout(...)`) сначала повторно читает каталог, затем выполняет `POST /api/v1/invoices` с `priceAmount`, `numPayments=1`, одинаковыми `priceCurrency`, `payoutCurrency` и одним кодом `payCurrencies`, конечным сроком и сохранённым `clientInvoiceId`. `minPayment` не передается. Сверив ответ, вызывает необязательный `on_invoice_created(info)` до запроса адреса; callback должен записать `info.invoice_id`, `info.client_invoice_id` и `info.environment` в вашу БД (в async он асинхронный). Для синхронного checkout callback должен быть обычной синхронной функцией: `async def` отклоняется до запросов, а скрытый awaitable результат останавливает checkout на стадии `checkpoint` с известным ID счёта, до POST адреса. Если запись не удалась, SDK останавливается. Потом выполняется один `POST /api/v1/invoices/payments/address` с `invoiceId` и телом `{"payNetwork": ...}`.

SDK проверяет соответствие суммы и валюты счёта/ID, статус active, сеть, валюту и форму адреса, сроки обоих объектов и возвращённый `minAmount` (если есть). Если минимум больше цены, `CheckoutError.reason == "network_minimum_exceeds_price"`, `minimum` содержит минимум: SDK не меняет цену и не создаёт другой счёт. Отсутствие `minAmount` не доказывает нулевого минимума. После успеха сохраните `Checkout` и возвращайте покупателю только необходимые поля `public_details()`. Если API вернул `expiresIn` или `payCurrencies`, они должны совпасть с согласованным сроком и одной валютой; их отсутствие допустимо. SDK ограничивает срок счёта оригинальным `createdAt` + согласованная продолжительность и локальным моментом начала POST + эта продолжительность, не превышая возвращённый `expiresAt`; при отсутствии `createdAt` у нового счёта используется момент начала POST. Эффективный срок равен более раннему из такого ограниченного срока счёта и срока адреса. Поле `status` этого представления относится к сроку показа, а не к факту оплаты; адрес отображайте экранированным текстом, а не произвольным URL/HTML.

### Дополнительные поля счёта

У `terms.invoice_body(...)`, `create_checkout(client, terms, ...)` и `async_create_checkout(client, terms, ...)` одинаковые необязательные именованные аргументы:

- `description` — описание, до 1000 символов.
- `callback={"callbackUrl": ..., "payload": {...}}` — индивидуальный URL вебхука (до 500 символов) может переопределять общий URL приложения, payload — объект JSON.
- `url={"successUrl": ..., "cancelUrl": ...}` — URL перенаправления (до 500 символов каждый).
- `customer` — объект с необязательными `id`, `email`, `telegramId`, `telegramUsername` (без @), все значения строки. Передавайте только необходимые сведения.
- `data` — произвольный объект JSON. `callback.payload` и `data` — независимые объекты не более 4096 байт UTF-8 каждый, текстовые ключи, обычные JSON-значения; точные десятичные значения при необходимости передавайте строкой.
- `platform_id` — поле API `platformId`; указывайте только если идентификатор предоставил xRocket.

Перед запросом (в async до первого await) данные копируются и проверяются. Неизвестные вложенные DTO-поля, недопустимые типы, циклические, неограниченные или невалидные JSON-данные отклоняются до первого запроса. Допустимость конкретных URL и бизнес-ограничения проверяет xRocket; выбирайте только доверенные backend адреса, не принимайте произвольные callback/redirect/customer из браузера. Цена, валюта и ID не могут быть изменены этими опциями. Метаданные не сохраняются в `CheckoutTerms`/`Checkout`, не входят в `public_details()` или `to_record()`; храните их отдельно в своей БД. Редирект не подтверждает оплату.

### Надёжность и повтор

При `CheckoutError` SDK предоставляет `client_invoice_id`, известный `invoice_id`, `stage`, `reason`, `ambiguous` и (для APIError, когда доступны) фактический HTTP `status_code`, безопасный `problem_type` вида `/api/problems/operation_disabled` и `retry_after` в секундах. Сырые ответы, произвольные поля ошибки и секреты не сохраняются в обёрнутой ошибке. Если результат записи неизвестен, сверяйте уже созданный счёт через `get_invoice(client_invoice_id=...)` или `get_invoice(invoice_id=...)`; никогда не делайте слепой повтор/новый ID. Создание адреса не гарантированно идемпотентно: потерянный ответ требует явной сверки. Отмена async-задачи остаётся отменой, а не доказательством отказа операции. В пояснении исключения есть стадия и указание сверить сохранённую запись, но нет ID заказов.

Сохраните `checkout.to_record()` в своей доверенной БД, восстановите через `Checkout.from_record(record)`. Версия 1 — JSON-совместима, хранит исходные условия, точные десятичные строки, оба ID, среду, адрес, ограниченный срок счёта и срок адреса. Восстановление проверяет структуру/согласованность, а не подлинность; записи нельзя принимать от клиента или смешивать между приложениями. Можно восстановить истёкший счёт для сверки ранее отправленного платежа. Никакие запросы, фоновые задачи и выдача товара при этом не запускаются.

### Проверка оплаты и недоплата

`check_checkout(client, checkout)` и `async_check_checkout` выполняют только авторизованные GET. Для `verified=True` необходимы: исходные ID/фиксированная цена/валюта; статус счёта `paid`; полностью завершённые оплаченные записи; только подтверждённые транзакции согласованной блокчейн-сети/валюты; совпадение сумм и уникальность ID транзакций/хэшей (hex-хэши EVM в ETH/BSC сравниваются без учёта регистра и наличия `0x`, регистр других сетей сохраняется); если у blockchain-транзакции есть `finalizedAt`, он должен быть корректным, явный null/ошибка отклоняются, отсутствие необязательного поля допускается при confirmed и финализированном платеже; точная валовая сумма **равна** цене, а `receiveAmount` не ниже заданного `expected_net`, если он есть. Фактическое чистое поступление берётся из API, не из расчётной комиссии. Переплата, неизвестные/неоплаченные/неоднозначные записи и несовпадения не разрешают выдачу или автоматический возврат. Завершённая отказанная попытка (`failed`, `cancelled`, `expired`, корректная ненулевая отметка finalizedAt, нулевые payAmount/receiveAmount, правильные валюты и пустые transactions) не блокирует другой полностью подтверждённый платёж.

Проверяющий обходит курсоры по 100 платежей, максимум 100 страниц и 10 000 записей. Дополнительно ограничен совокупный объём платежных данных (консервативная оценка памяти, 16 MiB по умолчанию и жёсткий максимум); во всех шести sync/async/чистых checkout-проверках `max_evidence_bytes` позволяет снизить этот порог, не повышать его. При превышении возвращается `payment_evidence_limit`, без денежного итога и дальнейшего чтения страниц; на финальной странице `pagination.next=None`, допустима пустая последняя страница. `total` необязателен, если присутствует, должен согласовываться с числом записей. Циклы, незавершённые страницы, противоречивые totals и лимиты дают отрицательный результат; ошибки API/сети при чтении остаются исключениями SDK. Чтения не атомарны: повторяйте только сверку при изменении данных, а не запись. Чистый `verify_checkout_payment(checkout, invoice, payment_page, queried_invoice_id=checkout.invoice_id)` требует полной авторитетной истории от начала курсора из того же приложения/среды (объединённые `items`, `pagination.next=None`). Не используйте JSON покупателя или последнюю страницу без предыдущих.

При полной и подтверждённой недоплате результат `reason="underpaid"` содержит `confirmed_gross`, `remaining_amount`, `asset`. `underpayment_message(checkout, result, language="ru")` лишь формирует текст, ничего не отправляет. По умолчанию он просит не отправлять дополнительные средства до подтверждения дальнейших действий. Только если получена свежая авторитетная информация, что тот же активный и не истёкший адрес принимает остаток по этому счёту, допустимо `additional_payment_confirmed=True`. Документация не гарантирует, что произвольный второй перевод закроет счёт. SDK не выдаёт новый адрес, не запрашивает доплату сам и не включает неизвестные сетевые сборы в недостающую сумму.

Для оплаты **с баланса xRocket** выберите отдельный `check_internal_payment(client, terms, invoice_id, environment=saved_environment)` (async-аналог или чистый `verify_internal_payment(terms, invoice_id, invoice, payment_page, queried_invoice_id=invoice_id)`). Требуются исходные ID, те же условия/среда/приложение, итоговый счёт paid, только завершённые подтверждённые `internal` транзакции, точные суммы/валюта/минимальный net. Блокчейн-хэш здесь не нужен. Смешанные типы и неопределённые статусы не подтверждаются. `internal_underpaid` не является указанием дополнить платёж на адрес. Не применяйте on-chain проверяющий к внутренней оплате.

Проверяйте подпись вебхука, используйте его как сигнал сверить REST, учитывайте возможные повторы и перемену порядка. Истечение срока не порождает вебхук, а ранее отправленная транзакция может завершиться позже локального таймера. `verified=True` — решение помощника по полученным данным, **не автоматическая выдача**: ваша БД должна атомарно проверять заказ, владельца/среду и уникальность исполнения. Не выдавайте услугу по скриншоту, адресу, ссылке, редиректу или неизвестному статусу.

## English

### Scope

This helper issues **one fixed crypto invoice for one payment** and one external-wallet payment address. It is suitable for a pre-agreed service/order price. Open amounts (`minPayment`), multi-payment invoices, and distinct price/payout currencies are available via the original REST methods; use the [payment summary](invoice_summary.md) to report those. Verify internal xRocket-balance payments separately. If a Telegram-payment invoice already exists, do not create another; [attach an address to the existing invoice](invoice_options.md).

Install the published package from PyPI with `python -m pip install xrocket-pay-sdk`. Use `XRocketPay` or `AsyncXRocketPay` only in a trusted backend, with the correct application token and environment `testnet` or `production` (default testnet). Never request real funds for a testnet invoice. The SDK does not own your credential storage, order database, fulfillment, notifications, additional payments or refunds.

### Prepare and agree on the price

1. Fetch the asset's advertised networks using `get_checkout_networks(client, asset=...)` or its async twin. Present these choices to the payer; never guess a network from an asset name.
2. `prepare_checkout` accepts an exact crypto amount as a string/Decimal plus `asset`, or a `FiatQuote`/`FeeQuote`. A stable `client_invoice_id`, agreed network, and positive millisecond `expires_in_ms` are required. Do not pass floating-point amounts. See [merchant identifiers](identifiers.md).
3. `FiatPricer.quote_with_fee` fetches cached rates and the application's invoice commission. With `merchant_absorbs` the payer's price stays unchanged; `preserve_net` increases the gross amount to target at least the agreed base receipt. The latter preserves an `expected_net` threshold; an additional minimum can be supplied explicitly. Disclose the pricing mode before payment. The quote is an estimate, not guaranteed final receipt.
4. `terms.public_details()` displays the agreed amount, network, estimated fee and net receipt. This is presentation data only, not a persisted set of order terms: it omits `client_invoice_id` and the exact `expected_net` threshold. The payer's wallet/network fee is unknown (`wallet_network_fee=None`), not zero. The actual amount arriving at the address must match the invoice after accounting for any deductions by the external wallet.
5. Durably store exact agreed terms, order ID and environment **before** submission, obtain the buyer's confirmation, serialize concurrent requests for that order. Never automatically reprice an agreed order when a rate changes.

### Issue the invoice and address

`create_checkout(client, terms, ...)` (or `await async_create_checkout(...)`) rechecks the public catalog, then sends one `POST /api/v1/invoices` with `priceAmount`, `numPayments=1`, identical `priceCurrency`, `payoutCurrency` and a single `payCurrencies` code, the finite deadline and persisted `clientInvoiceId`. It does not send `minPayment`. After validation it calls optional `on_invoice_created(info)` before requesting an address. This callback must persist `info.invoice_id`, `info.client_invoice_id` and `info.environment` in your own database (async requires an awaitable callback). The sync checkpoint must be a synchronous callable: `async def` is rejected before I/O, and an unexpectedly returned awaitable stops at the `checkpoint` stage with the known invoice ID, before the address POST. Failure to persist stops the helper. It then sends one explicit `POST /api/v1/invoices/payments/address` with the invoice ID and `{"payNetwork": ...}`.

The SDK checks invoice IDs/price/currency, active status, returned network/currency/address form, both deadlines and optional returned `minAmount`. If the minimum exceeds the fixed price, `CheckoutError.reason == "network_minimum_exceeds_price"` and `minimum` carries the returned minimum: the SDK does not reprice or create another invoice. An omitted `minAmount` does not mean zero minimum. Persist the returned `Checkout` and expose only needed `public_details()` fields. When `expiresIn` or `payCurrencies` are echoed, they must match the agreed lifetime and single currency; omission is allowed. The invoice deadline is capped by the original `createdAt` plus the agreed duration, and by local POST start plus that duration, without exceeding the returned `expiresAt`. If creation time is missing on a fresh invoice, the local POST start is used. The effective deadline is the earlier of that capped invoice expiry and the address expiry. Its display `status` concerns the countdown, not payment settlement; render the address as escaped plain text, never arbitrary HTML or URL.

### Optional invoice metadata

`terms.invoice_body(...)`, `create_checkout(client, terms, ...)`, and `async_create_checkout(client, terms, ...)` support the same keyword-only options:

- `description`: up to 1000 characters.
- `callback={"callbackUrl": ..., "payload": {...}}`: per-invoice webhook URL (up to 500 characters), may override the app-wide webhook; optional JSON-object payload.
- `url={"successUrl": ..., "cancelUrl": ...}`: redirect URLs (up to 500 characters each).
- `customer`: optional `id`, `email`, `telegramId`, `telegramUsername` (without @), all strings. Include only necessary details.
- `data`: custom JSON object. `callback.payload` and `data` are separate objects, each at most 4096 UTF-8 bytes, with string keys and ordinary JSON values; encode exact decimals as strings where needed.
- `platform_id`: maps to wire `platformId`; only supply an identifier provided by xRocket.

Metadata is detached and validated before the first request (before the first await for async). Unknown nested DTO fields, invalid types, cyclic, oversized or non-JSON values fail locally. The provider still governs business constraints and accepted URLs; choose trusted backend URLs and never accept arbitrary callback/redirect/customer values from a buyer. These options cannot change the agreed price, asset or ID. Metadata is not retained in `CheckoutTerms`/`Checkout`, `public_details()`, or `to_record()`; persist it separately when needed. A redirect is not payment confirmation.

### Recovery and retries

`CheckoutError` contains `client_invoice_id`, known `invoice_id`, `stage`, `reason`, `ambiguous` and (for APIError, when safely available) actual HTTP `status_code`, fixed-form `problem_type` such as `/api/problems/operation_disabled`, and `retry_after` in seconds. Arbitrary error details, raw response bodies and secrets are not retained in the wrapped exception. When a write's outcome is uncertain, reconcile the original invoice with `get_invoice(client_invoice_id=...)` or `get_invoice(invoice_id=...)`; never blindly repeat a write or change its ID. Address creation is not guaranteed idempotent: a lost response needs explicit reconciliation. Async cancellation remains cancellation, not proof that the operation was rejected. Its exception note contains the stage and an instruction to reconcile your trusted checkpoint, not order IDs.

Persist `checkout.to_record()` in your trusted database, restore with `Checkout.from_record(record)`. Version 1 is JSON-compatible and contains original terms, exact decimal strings, both IDs, environment, address, the capped invoice deadline, and the address deadline. Restoration validates shape/consistency, not authenticity. Never accept these records from customers or mix records of different applications. You may restore expired records for reconciliation of earlier transfers. Restoration starts no requests, background jobs or fulfillment.

### Payment verification and shortfalls

`check_checkout(client, checkout)` and `async_check_checkout` perform authenticated GETs only. `verified=True` requires original IDs/fixed price/currency, invoice status `paid`, finalized paid payment records, only confirmed transactions of the agreed blockchain network and currency, matching amounts and unique transaction IDs/hashes. EVM hex hashes (ETH/BSC) are compared without case or optional `0x` differences; other networks' encoding remains case-sensitive. If a blockchain transaction exposes `finalizedAt`, explicit null or malformed timestamps are rejected; an omitted optional field is allowed when the transaction is confirmed and the payment finalized. Gross must equal the price **exactly**, and actual `receiveAmount` must meet optional `expected_net` (not the estimated invoice fee). Overpayment, unknown/pending/ambiguous evidence and mismatches never authorize fulfillment or an automatic refund. A finalized unsuccessful attempt (`failed`, `cancelled`, `expired` with a valid finalizedAt, zero gross/net, correct currencies and an empty transactions list) does not block another fully confirmed payment.

The checkers traverse 100 payments per request, at most 100 pages and 10,000 payment records. Aggregate evidence is also bounded by a conservative object-size estimate (16 MiB by default and hard maximum); the optional `max_evidence_bytes` on all six sync/async/pure checkout verifiers can lower this safety limit but cannot raise it. Overflow returns `payment_evidence_limit` without monetary totals or additional page reads. Final page needs `pagination.next=None`; an empty terminal page is valid. `total` is optional, but when supplied it must agree with the collected count. Cycles, incomplete pages, inconsistent totals and safety-limit overruns fail closed; authenticated API/network read errors remain SDK exceptions. Reads are not atomic: repeat reconciliation, not writes, if data changes. Pure `verify_checkout_payment(checkout, invoice, payment_page, queried_invoice_id=checkout.invoice_id)` requires the entire authoritative history from the initial cursor of the same invoice/app/environment (merged `items`, `pagination.next=None`). Never use customer JSON or just the final page of a multi-page history.

A complete, confirmed shortfall returns `reason="underpaid"`, `confirmed_gross`, `remaining_amount`, `asset`. `underpayment_message(checkout, result, language="en")` only formats text; it sends nothing. By default it advises against paying more until next steps are confirmed. Set `additional_payment_confirmed=True` **only** after fresh authoritative confirmation that the same still-active, unexpired address accepts the remainder for this invoice. Arbitrary second transfers are not guaranteed to settle the fixed invoice. The SDK never creates a replacement address, requests a top-up automatically, or includes unknown wallet fees in the remainder.

For payment **from the xRocket balance**, opt in to `check_internal_payment(client, terms, invoice_id, environment=saved_environment)` (async twin or pure `verify_internal_payment(terms, invoice_id, invoice, payment_page, queried_invoice_id=invoice_id)`). It requires original IDs, exact terms, app/environment, fully paid invoice, only finalized confirmed `internal` transactions, matching currencies/gross/minimum net. No blockchain hash is needed. Mixed transaction types and uncertain states are not verified. `internal_underpaid` is not an instruction to top up a blockchain address. Do not use the on-chain verifier for an internal payment.

Verify webhook signatures and treat events as a signal to reconcile REST, allowing duplicates and reordering. Expiry does not generate an event; a previously started transfer may settle after the local timer. `verified=True` is a decision about received evidence, **not automatic fulfillment**: your own database must atomically enforce order ownership, app/environment and exactly-once delivery. Never fulfill from a screenshot, address, link, redirect or unknown state.

## Примеры / Examples

These shared server-side functions are not executed automatically. Import them and call only from your application's explicit order flow. / Общие функции backend: примеры ничего не вызывают автоматически. Запись условий, подтверждение покупателя и сохранение ID принадлежат вашему приложению.

### 1. Prepare terms / Согласовать условия

```python
from xrocket_pay.checkout import get_checkout_networks, prepare_checkout
from xrocket_pay.pricing import FiatPricer

def prepare_order(client, order_id, selected_network):
    if selected_network not in get_checkout_networks(client, asset="USDT"):
        raise ValueError("Selected network is not advertised")
    price = FiatPricer(client).quote_with_fee(
        "100", fiat="RUB", asset="USDT", places=6,
        fee_mode="merchant_absorbs",
    )
    return prepare_checkout(
        client_invoice_id=order_id, amount=price,
        network=selected_network, expires_in_ms=30 * 60 * 1000,
    )
```

For a directly agreed crypto amount use `prepare_checkout(client_invoice_id=order_id, asset="USDT", amount="0.1", network=selected_network, expires_in_ms=1800000)`. Persist the full agreed terms, including client ID and expected net threshold, in your backend; disclose `terms.public_details()` before writing. / Для цены сразу в криптовалюте используйте эту же форму; сохраните полные согласованные условия, ID и порог чистого поступления в backend, покупателю покажите `terms.public_details()`.

### 2. Issue exactly once for an approved order / Явное создание

```python
from xrocket_pay.checkout import create_checkout, async_create_checkout

def issue_order(client, terms, persist_invoice_id, trusted_metadata=None):
    # Caller already persisted the agreed terms, received approval and serialized the order.
    return create_checkout(
        client, terms, on_invoice_created=persist_invoice_id,
        **(trusted_metadata or {}),
    )

async def issue_order_async(async_client, terms, persist_invoice_id, trusted_metadata=None):
    # persist_invoice_id is async here.
    return await async_create_checkout(
        async_client, terms, on_invoice_created=persist_invoice_id,
        **(trusted_metadata or {}),
    )

def example_metadata(order_id, merchant_customer_id):
    # Replace the example URLs with the merchant's trusted configured URLs.
    return {
        "description": "Order for a service",
        "callback": {"callbackUrl": "https://merchant.example/webhooks/xrocket",
                     "payload": {"order": order_id}},
        "url": {"successUrl": "https://merchant.example/paid",
                "cancelUrl": "https://merchant.example/cancelled"},
        "customer": {"id": merchant_customer_id},
        "data": {"order": order_id},
    }
```

`trusted_metadata` must come from the backend, not from an HTTP buyer request. Persist the returned checkout before showing its address. If the invoice already exists, **do not call issue_order again**: use [existing invoice options](invoice_options.md). / Данные только из backend; сохраните Checkout перед показом адреса. Повторно счёт не создавайте.

### 3. Persist and reconcile, no fulfillment / Сохранение и сверка

```python
from xrocket_pay.checkout import (
    Checkout, check_checkout, async_check_checkout,
    check_internal_payment, async_check_internal_payment,
    underpayment_message,
)

def restore_checkout(stored_record):
    return Checkout.from_record(stored_record)

def inspect_address_payment(client, checkout):
    result = check_checkout(client, checkout)
    notice = underpayment_message(checkout, result, language="ru")
    return result, notice  # The application decides what to display/do.

async def inspect_address_payment_async(async_client, checkout):
    result = await async_check_checkout(async_client, checkout)
    return result

def inspect_balance_payment(client, terms, invoice_id, saved_environment):
    return check_internal_payment(client, terms, invoice_id,
                                  environment=saved_environment)

async def inspect_balance_payment_async(async_client, terms, invoice_id, saved_environment):
    return await async_check_internal_payment(async_client, terms, invoice_id,
                                              environment=saved_environment)
```

Save the server-only `checkout.to_record()`. The functions above return evidence, not a financial or fulfillment action. / Сохраните запись на backend; функции возвращают доказательные данные, ничего не отправляют и не выдают.

## Sources / Первоисточники

- [Current Pay REST API and currency catalog](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api)
- [Create invoice](https://docs.xrocket.exchange/api/pay/reference/http/invoice-controller-create-invoice)
- [Create invoice payment address](https://docs.xrocket.exchange/api/pay/reference/http/invoice-payment-controller-create-invoice-payment-address)
- [Invoice events and REST reconciliation](https://docs.xrocket.exchange/api/pay/webhooks/invoice)