# One invoice, two payment choices / Два способа оплаты одного счёта

[Русский](#русский) · [English](#english) · [Примеры / Examples](#примеры--examples) · [Checkout](checkout.md) · [Payment address / Адрес оплаты](payment_address.md)

## Русский

Покупатель может выбрать оплату с баланса xRocket через Telegram или перевод на блокчейн-адрес. В обеих случаях используйте **один фиксированный счёт** в одном приложении xRocket и одной среде. Не создавайте второй счёт из-за смены способа оплаты. Приложение хранит ID, согласованные условия и состояние заказа, а также сериализует запросы на адрес и исключает повторную выдачу.

**Сначала счёт:** получив согласие покупателя и записав точную цену и уникальный ID заказа в свою БД, вызовите `client.create_invoice` один раз. Для фиксированного криптосчёта используйте `priceAmount`, `priceCurrency`, `payoutCurrency` и единственный код `payCurrencies`, `clientInvoiceId`, положительный `expiresIn` (мс) и `numPayments=1`. Можно получить тело методом `terms.invoice_body(...)`; [необязательные metadata](checkout.md#дополнительные-поля-счёта) не меняют цену. Сохраните возвращённый `invoice["id"]` до показа ссылки.

**Вариант Telegram:** `invoice_payment_link(invoice, environment=client.environment)` возвращает проверенную официальную ссылку `links.telegramBotLink` активного счёта или `None` (неверная/неподдерживаемая ссылка, неподходящий статус или истёкший срок). В текущем API другие поля ссылок счета не гарантированно заполнены. Передавайте доверенный авторизованный результат собственного create/get, сверенный с сохранённым заказом: корректный URL не доказывает принадлежность счёта. Этот помощник проверяет срок API-ответа; если исходный заказ имеет более ранний сохранённый срок, ваше приложение обязано учитывать его до показа ссылки. Помощник только возвращает строку, не открывает ссылку, не платит и не отправляет сообщение.

**Вариант внешнего адреса:** после явного выбора сети из актуального `get_checkout_networks(client, asset=...)` используйте `attach_payment_address(client, saved_terms, invoice_id)` или `await async_attach_payment_address(...)`. Помощник повторно читает каталог, получает сохранённый счёт `GET /api/v1/invoice`, сверяет оба ID, точную сумму, валюты, фиксированный тип, статус active и конечный срок. Если `payCurrencies` или `expiresIn` возвращены, они должны совпадать с согласованными условиями (отсутствие допустимо). Срок ограничивается исходным `createdAt` + согласованная длительность и возвращённым `expiresAt`: получение адреса не запускает новый таймер. Для существующего счёта отсутствие или некорректный `createdAt` делает эту проверку неоднозначной, запрос адреса останавливается. Затем делает один явный POST адреса для того же счёта и проверяет валюту/сеть/форму адреса/срок/минимум. При минимуме выше цены останавливается без её увеличения. У существующего счёта не изменяются описание, callback, redirects, customer и data. При сохранённых `FiatQuote`/`FeeQuote` меняйте только выбранную сеть через `dataclasses.replace(saved_terms, network=selected_network)`, не меняйте цену/ожидаемую чистую сумму.

Выдайте адрес только после записи `Checkout.to_record()` в доверенную БД. Используйте `public_details()`; поле status там относится к сроку, не к оплате. При повторном открытии того же заказа используйте сохранённый адрес того же счёта, а не новый POST. Адрес не гарантированно идемпотентен: при неизвестном результате сохраните `CheckoutError.stage`, `invoice_id`, `ambiguous` и при наличии `status_code`, `problem_type`, `retry_after`. Сверяйте существующий счёт; потерянный ответ адреса не разрешает слепой повтор. При отмене async-задачи пояснение содержит только стадию и рекомендацию сверить доверенную сохранённую запись, не ID заказа/счёта. В SDK нет автоповтора денежных операций, автоматического заказа/вывода/возврата или распределённой блокировки. Смотри [сверку и восстановление](checkout.md#надёжность-и-повтор).

Просите оплачивать одним способом, не обоими одновременно: SDK не может запретить внешний перевод. Для блокчейна используйте `check_checkout(client, checkout)`, для баланса xRocket — `check_internal_payment(client, saved_terms, invoice_id, environment=saved_environment)` (и async аналоги). Сеть/ID/среда и цены должны относиться к тому же приложению и заказу. Обе проверки требуют завершённой оплаты и точной суммы; неопределённые, смешанные, неполные данные и переплата не разрешают выдачу. Подписанный вебхук — сигнал для авторитетной REST-сверки. Не выдавайте товар лишь по редиректу, адресу, ссылке, скриншоту или сообщению Telegram. Выдачу и дедупликацию реализуйте атомарно в своей БД.

## English

The payer can choose either an xRocket-balance payment through Telegram or an external blockchain transfer to an invoice address. Both options use **one fixed-price invoice** in the same xRocket application and environment. Do not issue another invoice because the payer changes method. The application stores IDs, agreed terms and order state, serializes address requests and prevents duplicate fulfillment.

**Invoice first:** upon buyer confirmation and durable persistence of the exact price and unique order ID, call `client.create_invoice` once. For a fixed crypto invoice, use `priceAmount`, `priceCurrency`, `payoutCurrency`, the single matching `payCurrencies` code, `clientInvoiceId`, a positive `expiresIn` (ms), and `numPayments=1`. You may construct its body with `terms.invoice_body(...)`; [optional metadata](checkout.md#optional-invoice-metadata) cannot change the price. Persist the returned `invoice["id"]` before presenting a link.

**Telegram choice:** `invoice_payment_link(invoice, environment=client.environment)` returns a validated official `links.telegramBotLink` from an active invoice, or `None` for invalid/unsupported links, incompatible status or expiry. Other invoice link fields are not currently guaranteed to be populated. Use your own trusted authenticated create/get response, matched to a saved order: a valid URL does not prove invoice ownership. This link helper uses the response expiry; if your saved order has an earlier deadline, your application must also enforce that before presenting the link. The helper merely returns text; it does not open the link, pay or send a message.

**External address choice:** when the payer explicitly selects an advertised network from `get_checkout_networks(client, asset=...)`, call `attach_payment_address(client, saved_terms, invoice_id)` or `await async_attach_payment_address(...)`. The helper rechecks the catalog, reads the saved invoice via `GET /api/v1/invoice`, verifies both IDs, exact price, currencies, fixed mode, active state and finite deadline. When `payCurrencies` or `expiresIn` are returned, they must match the agreed terms (omission is allowed). The deadline is capped at original `createdAt` plus the agreed duration and the returned `expiresAt`: attachment never restarts the invoice lifetime. Missing or invalid `createdAt` on an existing invoice prevents address creation because the original deadline cannot be established. It then makes one explicit address POST for that same invoice and validates currency/network/address form/deadline/minimum. A minimum above the price stops the operation without repricing. The existing invoice's description, callback, redirects, customer and data are not changed. For saved `FiatQuote`/`FeeQuote` terms, change only the chosen network with `dataclasses.replace(saved_terms, network=selected_network)`, not the original price or expected net receipt.

Expose the address only after persisting `Checkout.to_record()` in your trusted database. Use `public_details()`; its status reflects the deadline, not payment. Reuse an existing checkout when the same order is opened again, rather than send a second POST. Address generation is not guaranteed idempotent: for an ambiguous result retain `CheckoutError.stage`, `invoice_id`, `ambiguous` and available `status_code`, `problem_type`, `retry_after`. Reconcile the original invoice; a lost address response is not permission for blind retry. Async cancellation notes contain the stage and trusted-checkpoint reconciliation instruction, not order/invoice IDs. The SDK provides no automatic write replay, orders, payouts, refunds or distributed lock. See [recovery and retries](checkout.md#recovery-and-retries).

Instruct the payer to use one method, not both at once: the SDK cannot prevent external transfers. For blockchain evidence use `check_checkout(client, checkout)`; for balance payment use `check_internal_payment(client, saved_terms, invoice_id, environment=saved_environment)` (or async counterparts). Network, IDs, environment and terms must correspond to the same persisted order and application. Both checks require a settled payment and exact amount; ambiguous, mixed, incomplete evidence or overpayment does not authorize fulfillment. A signed webhook signals authoritative REST reconciliation. Never fulfill merely on a redirect, address, link, screenshot or Telegram message. Implement atomic fulfillment/deduplication in your own database.

## Примеры / Examples

These shared server-side functions are not called automatically. The application persists approved terms and order ID before the first write, and the provider ID after it. / Общие функции backend не вызываются автоматически. Приложение сохраняет согласованные условия и ID до записи и ID xRocket после неё.

```python
from dataclasses import replace
from xrocket_pay.checkout import get_checkout_networks
from xrocket_pay.invoice_options import (
    invoice_payment_link, attach_payment_address, async_attach_payment_address,
)

def create_approved_invoice_once(client, saved_terms, trusted_metadata=None):
    """Call only for the already-persisted approved order."""
    return client.create_invoice(saved_terms.invoice_body(**(trusted_metadata or {})))

def telegram_choice(client, trusted_invoice_response):
    """Match the authenticated invoice response to your order before this call."""
    return invoice_payment_link(trusted_invoice_response, environment=client.environment)

def external_choice(client, saved_terms, invoice_id, selected_network):
    if selected_network not in get_checkout_networks(client, asset=saved_terms.asset):
        raise ValueError("Selected network is not advertised")
    terms = replace(saved_terms, network=selected_network)
    # Caller must serialize and reuse any previously persisted checkout first.
    return attach_payment_address(client, terms, invoice_id)

async def external_choice_async(async_client, saved_terms, invoice_id, selected_network):
    from xrocket_pay.checkout import async_get_checkout_networks
    if selected_network not in await async_get_checkout_networks(async_client, asset=saved_terms.asset):
        raise ValueError("Selected network is not advertised")
    terms = replace(saved_terms, network=selected_network)
    return await async_attach_payment_address(async_client, terms, invoice_id)
```

`saved_terms` comes from `prepare_checkout` with pre-agreed exact price, a supported network, and stable client order ID. Never run `create_approved_invoice_once` again for an already issued invoice; save its result's ID and use the choice functions instead. / Условия создаёт `prepare_checkout`; не запускайте создание повторно, используйте сохранённый ID и функции выбора.

## Sources / Первоисточники

- [Current Pay REST API](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api)
- [Create invoice](https://docs.xrocket.exchange/api/pay/reference/http/invoice-controller-create-invoice)
- [Create invoice payment address](https://docs.xrocket.exchange/api/pay/reference/http/invoice-payment-controller-create-invoice-payment-address)
- [Invoice events and payment evidence](https://docs.xrocket.exchange/api/pay/webhooks/invoice)