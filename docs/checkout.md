# Website checkout / Оплата на сайте

## Русский

SDK поддерживает два явных варианта оплаты фиксированной цены:

1. Обычная ссылка xRocket/Telegram, полученная при вызове `create_invoice`.
2. Внешний кошелёк: счёт + адрес xRocket для конкретной криптовалюты и сети. Адрес принадлежит процессору, не SDK. Не переводите средства на иной адрес и не преобразуйте его в произвольную ссылку.

Для одного заказа создавайте **один** фиксированный счёт. Ссылка и адрес могут относиться к тому же счёту; не создавайте два только для выбора способа оплаты. Нельзя считать оплатой открытие ссылки, страницу успеха, запрос с фронтенда или создание адреса.

### Подготовить сумму и показать клиенту

```python
from xrocket_pay.checkout import get_checkout_networks, prepare_checkout, create_checkout, check_checkout
from xrocket_pay.pricing import FiatPricer

# Authenticated client lives only in the backend.
# Use the same app and environment throughout the order.
networks = get_checkout_networks(client, asset="USDT")  # public API catalog
# Display these network choices and wait for the user's selection.

p = FiatPricer(client)
price = p.quote_with_fee("100", fiat="RUB", asset="USDT", places=6,
                         fee_mode="merchant_absorbs")  # or preserve_net when disclosed
terms = prepare_checkout(client_invoice_id=order_id, amount=price,
                         network=selected_network, expires_in_ms=30 * 60 * 1000)
print(terms.public_details())   # Show before confirmation.
# Persist terms/order_id durably and obtain buyer confirmation before submitting.
```

Если цена сразу в криптовалюте, передайте `asset="USDT", amount="0.1"` в `prepare_checkout`. Если уже получили `FiatQuote` или `FeeQuote`, передайте её как `amount`: фиксированная итоговая криптосумма сохранится. Для `FeeQuote` видны исходная сумма, комиссия получения, итоговая оплата и ожидаемое поступление. Комиссия сети/кошелька, которую покупателю отдельно показывает его кошелёк, SDK не известна (`wallet_network_fee=None`): её нельзя считать нулевой или включать в расчёт произвольным числом. Отправляемая **сумма** должна соответствовать счёту после учёта возможных удержаний при выводе из кошелька.

`merchant_absorbs` оставляет цену клиента неизменной; `preserve_net` увеличивает сумму к оплате, чтобы по расчёту осталось не меньше согласованной базовой цены. Требование к подтверждённому чистому поступлению при этом сохраняется как `expected_net`. Можно задать дополнительный минимум явно. Счёт не пересчитывается после согласования заказа даже при изменении курса/комиссии.

### Выпустить именно один счёт и один адрес

```python
def checkpoint(info):
    # Store info.invoice_id + info.client_invoice_id + environment atomically.
    # This is your own durable DB operation, not a second API call.
    store_created_invoice(info)

checkout = create_checkout(client, terms, on_invoice_created=checkpoint)
# At first persist Checkout and order mapping server-side.
store_checkout(checkout)
print(checkout.public_details())  # address, amount, network, expiry and fee estimate
```

Сначала SDK повторно проверяет публичный каталог `list_currencies(kind="crypto")`: выбранная монета действительно поддерживает указанную сеть. Только затем выполняется `POST /api/v1/invoices` с `priceAmount`, **без** `minPayment`, `numPayments=1`, с одинаковыми `priceCurrency`, `payoutCurrency` и единственным кодом `payCurrencies`. После проверки возвращённого счёта вызывается `POST /api/v1/invoices/payments/address?invoiceId=…` с `payNetwork`. SDK проверяет валюту, сеть, безопасную форму адреса, срок действия обоих объектов и при наличии `minAmount` проверяет, не превышает ли он фиксированную сумму. Если `minAmount` не указан, это неизвестное ограничение, не нулевая гарантия. Если минимальная сумма оказалась выше фиксированной цены, `CheckoutError.reason == "network_minimum_exceeds_price"`, `minimum` содержит указанную минимальную сумму; цена **не** меняется и повторный счёт не выпускается.

При сбое `CheckoutError` содержит `client_invoice_id`, `invoice_id`, если известен, `stage`, `reason` и флаг `ambiguous`. При `APIError` также доступны фактический HTTP `status_code`, безопасное `problem_type` (только код вида `/api/problems/operation_disabled`, иначе `None`) и `retry_after` в секундах при наличии. Исходные тела ответов, заголовки и произвольная информация об ошибке не сохраняются. Сохраните их и сверьте статус существующего заказа/счёта через `get_invoice(client_invoice_id=...)` или `get_invoice(invoice_id=...)`. Никогда не повторяйте создание слепо после тайм-аута. `on_invoice_created` вызывается до запроса адреса; если запись в БД не удалась, SDK останавливается. Для защиты от аварийного завершения устойчиво сохраните стабильный уникальный ID заказа **до** начала операции. Конкурентные запросы на тот же заказ сериализуйте в своей БД/приложении; этот помощник не создаёт распределённую блокировку.

Эффективный срок для показа адреса — более ранний из срока счёта и адреса. Поле `status` в `public_details()` отражает только доступность показа по времени, не факт оплаты; используйте `check_checkout` для авторитетного статуса. Вставляйте адрес простым текстом (не HTML/URI), никогда не передавайте на фронтенд API-токен, исходные API-объекты, данные платящего или произвольные ссылки из ответа.

#### Дополнительные поля счёта

У `terms.invoice_body(...)`, `create_checkout(client, terms, ...)` и `async_create_checkout(client, terms, ...)` доступны одинаковые необязательные именованные аргументы:

```python
checkout = create_checkout(
    client, terms,
    description="Оплата услуги",
    callback={"callbackUrl": "https://merchant.example/webhooks/xrocket",
              "payload": {"order": order_id}},
    url={"successUrl": "https://merchant.example/paid",
         "cancelUrl": "https://merchant.example/cancelled"},
    customer={"id": merchant_customer_id},
    data={"order": order_id},
)
# platform_id передавайте только если идентификатор выдал сам xRocket; поле API platformId.
```

Все поля соответствуют `InvoiceCreateRequestDto`. Описание — до 1000 символов, callback/redirect URL — до 500 символов каждый. `customer` допускает `id`, `email`, `telegramId`, `telegramUsername` (без @), передавайте только нужные сведения. `callback.payload` и `data` — это независимые JSON-объекты до 4096 байт UTF-8 **каждый**, с текстовыми ключами и обычными JSON-значениями; если нужна точная десятичная сумма, передавайте её строкой. Недопустимые поля вложенных DTO, неправильные типы, нечисловые/циклические/слишком большие данные отклоняются до первого запроса. Бизнес-ограничения и допустимость URL проверяет также xRocket.

Callback может переопределять общий вебхук приложения. Указывайте только заранее выбранные доверенные сервером URL и данные, не принимайте callback/redirect и чужие персональные поля из произвольного запроса покупателя. При создании SDK делает отдельный снимок метаданных до первого запроса или первого `await`; согласованная цена, валюта, срок, идентификатор и один платёж не могут быть изменены этими опциями. Метаданные не сохраняются в `CheckoutTerms`/`Checkout`, не входят в `public_details()` и версию 1 `to_record()` — при необходимости храните их в своей БД. Перенаправление клиента на страницу успеха не является доказательством платежа.

### Если удобнее оплачивать через Telegram вместо адреса

Используйте обычный API метод без дополнительного счёта, например:

```python
body = {
    "priceAmount": "0.1", "priceCurrency": "USDT",
    "payoutCurrency": "USDT", "payCurrencies": ["USDT"],
    "clientInvoiceId": order_id, "numPayments": 1,
    "expiresIn": 30 * 60 * 1000,
}
# After durable order record and buyer's acceptance:
invoice = client.create_invoice(body)
# Persist invoice["id"] and the successful order mapping.
telegram_link = invoice["links"]["telegramBotLink"]
# Present validated xRocket Telegram link to the buyer.
```

Можно также взять `body = price.invoice_body(client_invoice_id=order_id)` у котировки, дописать срок и количество платежей. Если этот счёт уже создан, адрес для него можно создать при явном выборе сети вызовом `create_invoice_payment_address({"payNetwork": selected_network}, invoice_id=invoice["id"])`, проверив сеть по каталогу, валюту, точную сумму счёта, минимальную сумму и сроки; не создавайте новый счёт для того же заказа. Для платежа из баланса xRocket транзакция `internal` не совпадает с заданной блокчейн-сетью; используйте отдельную проверку ниже.

### Статус оплаты, недоплата и выдача товара

```python
from xrocket_pay.checkout import underpayment_message

result = check_checkout(client, checkout)  # Authenticated GET invoice + payment records.
if result.verified:
    # Atomic, durable, idempotent fulfilment owned by your application:
    fulfil_once(order_id, checkout.invoice_id)
elif result.reason == "underpaid":
    print(result.confirmed_gross, result.remaining_amount, result.asset)
    notice = underpayment_message(checkout, result, language="ru")
    # Render or send via your own consented notification flow.
```

Для специального checkout на внешний адрес проверка требует совпадения ID заказа/счёта, фиксированной цены и валюты; итогового статуса `paid`; подтверждённых и завершённых записей платежей; блокчейн-транзакций именно согласованной сети/монеты; совпадения сумм, уникальных идентификаторов транзакций и хэшей; полной пагинации без циклов и пропущенных страниц. `verified=True` только если итоговая валовая сумма **точно** равна цене, а подтверждённое чистое поступление не ниже заданного минимума (если задан). Переплата — отдельная ручная проверка, без автоповтора, автовозврата и автоматической выдачи.

При завершённой подтверждённой недоплате с целыми данными у `CheckoutVerification` есть `reason="underpaid"`, `confirmed_gross`, `remaining_amount` и `asset`. Помощник `underpayment_message` формирует уведомление о подтверждённом платеже и недостающей части, но **не** посылает его сам. По умолчанию сообщает не отправлять дополнительные средства до подтверждения дальнейших действий. Только если ваше приложение получило свежую достоверную информацию от xRocket, что тот же активный и не истёкший адрес принимает дополнительную оплату для того же счёта, можно передать `additional_payment_confirmed=True`: остальная сумма не считается безопасной к доплате при истёкшем адресе, завершённом/отменённом счёте, ожидающихся транзакциях, неопределённом статусе или недоступных/неполных данных. Документация не гарантирует, что произвольный второй перевод будет засчитан в тот же фиксированный счёт, поэтому SDK не выдаёт новый адрес и не просит доплату автоматически. Сетевые сборы в недостающую сумму не включаются.

Проверяйте события вебхука штатным проверяющим модулем SDK; подписанное событие служит сигналом повторить сверку через API. Истечение срока не генерирует вебхук, а завершение ранее начатой блокчейн-транзакции возможно позже даты, показанной пользователю. Не прекращайте сверку только из-за локального таймера. `verify_checkout_payment(checkout, invoice, payment_page, queried_invoice_id=checkout.invoice_id)` — чистая функция для серверных данных из правильного приложения/счёта, никогда для JSON, присланного покупателем. Незавершённая пагинация блокирует выдачу; необычные подтверждения проверяет оператор. `receiveAmount` родной записи API является фактической чистой суммой, не оценка комиссии дома. SDK возвращает решение, а не изменяет заказ.

#### Как проверять оплату многостраничной истории

`check_checkout` и `async_check_checkout` запрашивают по 100 платежей со стабильным ID того же счёта, максимум 100 страниц и 10 000 записей. В актуальном API для списка платежей инвойса обязательным продолжением служит `pagination.next`; `pagination.total` необязателен. Если сервер его всё же вернул, значение проверяется на согласованность между страницами и совпадение с итоговым количеством. Курсоры не могут повторяться. Если сервер вернул противоречивое количество записей во время чтения, не прислал явно завершённую пагинацию, ответил неоднозначно или превысил лимит, выдача заказа блокируется; повторите **только сверку** позднее. Ошибки сети/API при чтении остаются обычными ошибками SDK, а не подтверждением платежа. Окончательно неудачная попытка (`failed`, `cancelled` или `expired` с ненулевым `finalizedAt`, нулевыми `payAmount` и `receiveAmount`, корректными валютами и пустыми транзакциями) не мешает другому подтверждённому платежу. Неизвестные/незавершённые статусы и неоднозначное движение средств по-прежнему блокируют выдачу. Чистым функциям проверки передавайте целиком завершённый список: `{"items": [...], "pagination": {"next": None}}` (при наличии также `total`), а не первую страницу. Если на предыдущей странице получен курсор, даже пустая следующая страница с `next=None` является допустимым завершением.

#### Сохранение после перезапуска

```python
from xrocket_pay.checkout import Checkout

# Save only in your own trusted database, linked to the order and app.
record = checkout.to_record()  # version=1, JSON-compatible, exact decimal strings
store_record(order_id, record)
# After a restart:
restored = Checkout.from_record(load_record(order_id))
result = check_checkout(client, restored)  # use the same xRocket app/environment
```

Запись содержит условия заказа, стабильный client ID и ID счёта, окружение, адрес, сроки и точные суммы. В ней нет токена, сырого ответа, статуса фактической оплаты и признака выдачи товара. Не принимайте эти записи от покупателей, не раскрывайте их как токен фронтенду и не смешивайте записи разных приложений xRocket. Обеспечьте защиту и целостность своей БД. Проверка структуры не доказывает подлинность записи. Даже истёкший адрес можно восстановить исключительно для сверки ранее отправленного платежа. SDK не восстанавливает фоновые задачи и не создаёт повторный счёт при загрузке записи.

#### Оплата с баланса xRocket

```python
from xrocket_pay.checkout import check_internal_payment

# Persist these terms and invoice ID when issuing the single invoice.
# No address checkout or second invoice is required for internal payment.
result = check_internal_payment(client, terms, invoice_id, environment=stored_environment)
if result.verified:
    fulfil_once(order_id, invoice_id)
```

Используйте условия той же фиксированной криптоцены, тот же app, окружение, ID заказа и ID счёта. Проверка отдельная: требует `type="internal"`, `status="confirmed"`, завершённую транзакцию и завершённый платёж со статусом `paid`, совпадающую валюту и валовую сумму, заданное чистое поступление, уникальные ID транзакций и итоговый статус счёта `paid`. Она не требует блокчейн-адреса/хэша; смешанные internal и blockchain записи не подтверждает. Незнакомые статусы, незавершённые операции, переплата и недоплата остаются основанием для сверки/ручной проверки. Для внутренней недоплаты причина `internal_underpaid` (это не приглашение доплатить на блокчейн-адрес). `async_check_internal_payment` даёт ту же проверку асинхронно; `verify_internal_payment(terms, invoice_id, invoice, payment_page, queried_invoice_id=invoice_id)` принимает авторитетный полным образом собранный список платежей без сетевых вызовов.

## English

Choose one method for an agreed fixed-price order: the xRocket Telegram payment link from `create_invoice`, or an xRocket-managed blockchain address on a chosen supported network. Do not create two invoices for the same order. Use the actual `get_checkout_networks(client, asset="USDT")` result for network selection. Address checkout rechecks the public catalog immediately before creation, then uses exactly one `priceAmount` invoice (not `minPayment`, one payment, identical price/pay/payout currency) and one explicit payment-address request. No hidden swaps, payouts, repricing, write retries or refunds. The optional fee quote explicitly distinguishes who pays the application's receiving commission; the payer's separate wallet/network fees are unknown, not zero.

```python
from xrocket_pay.checkout import (
    async_get_checkout_networks, prepare_checkout, async_create_checkout,
    async_check_checkout, underpayment_message,
)

# async_client is authenticated server-side. Use a single app/environment.
networks = await async_get_checkout_networks(async_client, asset="USDT")
# Select one advertised network, disclose terms, persist order and get consent.
terms = prepare_checkout(client_invoice_id=order_id, asset="USDT", amount="0.1",
                         network=selected_network, expires_in_ms=1_800_000)

async def checkpoint(info):
    await persist_invoice_id(info)  # durable application DB write

checkout = await async_create_checkout(async_client, terms, on_invoice_created=checkpoint)
await persist_checkout(checkout)
print(checkout.public_details())
result = await async_check_checkout(async_client, checkout)
if result.verified:
    await fulfil_once(order_id, checkout.invoice_id)
elif result.reason == "underpaid":
    print(underpayment_message(checkout, result, language="en"))
```

The example requires your own order persistence, checkout persistence and fulfillment functions. A fixed crypto string/Decimal, `FiatQuote`, or `FeeQuote` can be used to prepare a price. After obtaining buyer approval, retain those exact agreed terms, not an automatic fresh rate. A preserving-net fee quote also retains its minimum net target. The optional address `minAmount` is a network/provider minimum, not the invoice amount; when it exceeds the fixed price the checkout stops, returns the known invoice ID and minimum, and does not change the price. When omitted, the SDK makes no guarantee about the minimum. The effective deadline is the earlier of invoice and address expiry. Display the address as escaped plain text and show the chosen network; do not expose credentials, payer data, raw payloads or unvalidated links.

For Telegram payment, call the original `create_invoice` method and render the validated `links.telegramBotLink` from that invoice. You may create an address for the same persisted invoice through the original payment-address endpoint after checking the chosen network, fixed price, minimum and expiry. The on-chain checker deliberately does not treat an internal xRocket-balance transaction as an external blockchain transaction. Use the separate opt-in verifier described below.

A creation/address failure stops the flow. `CheckoutError` provides the stage, reason, ambiguity, stable client order ID and known invoice ID. Wrapped API errors retain the HTTP `status_code`, a safe fixed-format `problem_type` when available, and `retry_after` in seconds if present; never raw provider bodies or arbitrary error text. Reconcile before retrying. Persist the order ID before any HTTP request and the returned invoice ID at the optional checkpoint before address creation. Use durable idempotency/concurrency control on your order and fulfillment records. Async cancellation remains cancellation, and the documentation does not promise exactly-once writes across process crashes.

`verify_checkout_payment` consumes authoritative, complete invoice-scoped REST results, not customer input. `check_checkout`/ `async_check_checkout` perform those read-only calls. Only exact fixed price, paid state, finalized matching payments, confirmed matching network and currency, unique transaction identifiers/hashes, and the optional minimum net amount allow fulfillment. Incomplete pagination, pending/ambiguous data, partial payments, unexpected or mismatched currencies, overpayment, or wrong network block fulfillment. Terminal zero-fund attempts with a valid finalization time, zero gross and net, correct currencies, and no transaction records do not block other fully settled payments. If the returned receipt meets the expected conditions, your application may perform idempotent delivery; never rely on a success redirect. Reconcile from verified webhook notifications plus REST reads.

For a **fully evidenced underpayment**, `reason="underpaid"`, `confirmed_gross`, `remaining_amount`, and `asset` are returned separately. Pending or incomplete data never provides a top-up amount. `underpayment_message` is pure formatting; it does not send anything. It tells the payer how much was confirmed and the remaining amount, with a default instruction not to transfer more until next steps are confirmed. Explicit `additional_payment_confirmed=True` requires recent authoritative confirmation that the same still-active address will accept the remainder of this invoice; it is not permission to guess or create another invoice. Expiration, paid status, unknown states and inconsistent/pending evidence never prompt an additional transfer. Provider support for a second transfer against a fixed invoice is not assumed. Overpayments require manual review, not automatic refunds. The address countdown itself cannot invalidate a payment the processor later confirms.

### Optional invoice metadata

All three high-level entry points support the same keyword-only options: `terms.invoice_body(...)`, `create_checkout(client, terms, ...)`, and `async_create_checkout(client, terms, ...)`.

```python
checkout = create_checkout(
    client, terms,
    description="Order for a service",
    callback={"callbackUrl": "https://merchant.example/webhooks/xrocket",
              "payload": {"order": order_id}},
    url={"successUrl": "https://merchant.example/paid",
         "cancelUrl": "https://merchant.example/cancelled"},
    customer={"id": merchant_customer_id},  # optional, include only what is needed
    data={"order": order_id},
)
# platform_id is optional; use it only if supplied by xRocket (wire: platformId).
```

These map to the documented Current `InvoiceCreateRequestDto` keys. `description` is at most 1000 characters; the callback and redirect URLs are at most 500 each; `customer` may contain `id`, `email`, `telegramId`, and `telegramUsername` (without @). Both `callback.payload` and `data` are JSON objects limited to 4096 UTF-8 bytes **each**. Pass JSON-compatible values and string keys, with monetary or other exact decimals explicitly encoded as strings. Unknown nested DTO fields, cyclic/non-finite/oversized JSON, and invalid input types fail locally before any API request. xRocket still decides business rules, allowed URLs, address eligibility, etc.

The callback URL may override the app-wide webhook URL. Keep these options in your trusted backend, never accept arbitrary callback URLs or customer fields from the buyer; use only the customer details required for the operation. Explicit optional values are snapshotted before the first request (before the first await for async). No metadata is retained in `CheckoutTerms` or `Checkout`, returned by `public_details()`, or included in the unchanged v1 `to_record()`. Persist extra order or callback metadata yourself if needed. The price, same-currency payment/payout, expiry, one-payment count and client ID are never overridden through this API. A redirect is not a payment receipt; always reconcile authenticated payment records.

### Pagination, persistence, and payment from xRocket balance

The sync and async checkers walk the invoice payments cursor (100 items per request, max 100 pages and 10,000 payment records). Every page must use the same invoice ID. The actual invoice-payment pagination DTO requires `next`, not `total`: when a total is supplied, all observed totals must agree and the final count must equal it. The final page must have `next=None`; an empty terminal page is valid after a non-null cursor. Cycles, malformed/empty advancing pages, inconsistent supplied totals, and limit overruns fail closed. Authenticated read errors propagate as SDK exceptions; the caller can retry reconciliation, never recreate the invoice. Pure verifiers expect the complete list with `pagination={"next": None}` (and `total` when available).

Durably save `checkout.to_record()` in the application's trusted database, mapped to the same order and xRocket app. Restore it using `Checkout.from_record(record)`. Version 1 is JSON-compatible and preserves environment, invoice/client IDs, fixed amounts (decimal strings), address, and both deadlines. Restoration validates structure and monetary consistency, not authenticity. Keep these records server-side, do not accept customer-supplied records, and retain your own durable fulfillment state. Expired records may be restored for reconciliation; restoration does not create invoices/addresses or replay payments.

For an invoice paid from the xRocket balance, separately opt in to `check_internal_payment(client, terms, invoice_id, environment=stored_environment)` (or `await async_check_internal_payment(...)`). The pure version is `verify_internal_payment(terms, invoice_id, invoice, payment_page, queried_invoice_id=invoice_id)`. Both require the original fixed price, invoice and client order IDs, same app/environment, fully settled payment and invoice, exact gross amount, optional net minimum, and only finalized confirmed `internal` transactions in the agreed crypto asset. No blockchain hash is needed. Mixed internal/on-chain or pending/unknown states remain ambiguous; this does not broaden the default on-chain verifier. The `internal_underpaid` result is not a request to top up a blockchain address.

**Sources / Документация**:

- [Create invoice](https://docs.xrocket.exchange/api/pay/reference/http/invoice-controller-create-invoice)
- [Create invoice payment address](https://docs.xrocket.exchange/api/pay/reference/http/invoice-payment-controller-create-invoice-payment-address)
- [Invoice events and REST reconciliation](https://docs.xrocket.exchange/api/pay/webhooks/invoice)
- [REST API and public currency catalog](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api)