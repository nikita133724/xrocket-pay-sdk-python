# One invoice, two payment choices / Два способа оплаты одного счёта

## Русский

Пользователь выбирает оплату через Telegram или по блокчейн-адресу в поддерживаемой сети. Для обеих возможностей используйте **один сохранённый invoiceId** в том же приложении xRocket и в том же окружении. SDK не создаёт второй счёт, не меняет согласованную цену и не отправляет деньги.

Пример ниже — две независимые точки входа приложения. `client` — уже настроенный экземпляр `XRocketPay` вашего приложения. Хранение записей, выбор пользователя, сериализацию конкурентных запросов и выдачу услуги реализует разработчик.

```python
from xrocket_pay.checkout import prepare_checkout, get_checkout_networks
from xrocket_pay.invoice_options import invoice_payment_link, attach_payment_address

# Один раз создайте счёт из уже записанного согласованного заказа.
# Persist its unique merchant ID before POST.
order_id, asset, amount = "order-123", "USDT", "0.1"
invoice = client.create_invoice({
    "clientInvoiceId": order_id,
    "priceCurrency": asset,
    "priceAmount": amount,
    "payCurrencies": [asset],
    "payoutCurrency": asset,
    "expiresIn": 3_600_000,
    "numPayments": 1,
})
invoice_id = invoice["id"]
# Сохраните invoice_id до показа ссылки / Persist this ID before showing the link.
telegram_link = invoice_payment_link(invoice, environment=client.environment)

# Отдельный пользовательский выбор: оплатить тот же счёт по адресу.
# First read your saved order, amount, fee terms, environment and invoice_id.
networks = get_checkout_networks(client, asset=asset)
# Когда клиент явно выбрал доступную сеть, например "TRX":
selected_network = "TRX"
if selected_network in networks:
    terms = prepare_checkout(client_invoice_id=order_id, asset=asset,
                             amount=amount, network=selected_network,
                             expires_in_ms=3_600_000)
    checkout = attach_payment_address(client, terms, invoice_id)
    # Сохраните checkout перед выдачей адреса / Persist before displaying the address.
    address_details = checkout.public_details()
```

Если изначальные условия включают `FiatQuote`, `FeeQuote` и минимальную чистую сумму, сохраняйте исходные согласованные `CheckoutTerms` и при необходимости меняйте **только** выбранную сеть (`dataclasses.replace(terms, network=selected_network)`). Не пересчитывайте курс или цену при подключении адреса.

При создании этого единственного счёта можно вместо ручного словаря передать результат `terms.invoice_body(description=..., callback=..., url=..., customer=..., data=..., platform_id=...)` в `client.create_invoice`. Дополнительные поля проверяются и копируются, а фиксированные сумма, валюта и ID остаются прежними. См. [подробности дополнительных полей](checkout.md#дополнительные-поля-счёта). Передавайте только доверенные сервером метаданные; `attach_payment_address` уже существующего счёта не изменяет callback, redirect, данные клиента или описание. Метаданные сохраняйте отдельно в своей БД.

`attach_payment_address` читает актуальный каталог сетей и только затем запрашивает существующий счёт через `GET /api/v1/invoice`. Сверяет два ID, точную сумму, валюты, фиксированный тип счёта, статус `active` и срок. Делает один явный `POST /api/v1/invoices/payments/address` для того же invoice ID и проверяет валюту, сеть, минимум и срок полученного адреса. Если минимум выше суммы счёта, операция останавливается без повышения суммы. Для такого checkout необходим конечный срок счёта.

`invoice_payment_link` только проверяет возвращённую официальным API ссылку на нужного Telegram-бота и состояние счёта. Нельзя брать произвольный URL от браузера покупателя; ссылка с корректным доменом сама по себе не доказывает принадлежность счёта вашему приложению. Передавайте доверенный результат create/get из своего приложения, связанный с сохранённым заказом. В настоящий момент документированная рабочая ссылка — `links.telegramBotLink`, другие поля ссылок могут быть пустыми.

Создание адреса не является гарантированно идемпотентной операцией. Если адрес уже получен, используйте сохранённый `Checkout`; не создавайте новый адрес при каждом обновлении страницы. При `CheckoutError` сохраняйте его `stage`, `invoice_id`, `ambiguous` и сверяйте существующий заказ; не повторяйте слепо даже если произошла ошибка, особенно после POST. Если адрес мог быть создан, но ответ потерян, API не документирует безопасное автоматическое восстановление адреса без ещё одной операции; нужна явная сверка, а не новый счёт.

Пользователь должен выбрать один способ оплаты, не оплачивать оба сразу. Параллельная оплата через Telegram и перевод на адрес возможны из-за действий пользователя; SDK не блокирует внешний платёж. Перед выдачей услуги сверяйте приход по текущему счёту и сохраняйте уникальную отметку выдачи в своей БД. Для разных типов транзакций используйте соответствующую серверную проверку: `check_checkout(client, checkout)` предназначен именно для on-chain checkout. Обычный платёж с баланса xRocket имеет тип `internal`. Для него используйте `check_internal_payment(client, terms, invoice_id, environment=saved_environment)` (либо асинхронный аналог `async_check_internal_payment`). `saved_environment` должен быть заранее сохранён в записи заказа. Не выдавайте товар лишь на основании ссылки, сообщения Telegram или успешного редиректа.

## English

Create one fixed-price invoice with a stable merchant order ID, one payment, agreed asset/amount and finite expiration. Persist the provider invoice ID before displaying its Telegram link. Later, after the payer explicitly chooses an available network, `attach_payment_address(client, terms, invoice_id)` validates the existing invoice against the saved fixed terms and attaches an address to that **same** invoice.

- For the original invoice, `terms.invoice_body(description=..., callback=..., url=..., customer=..., data=..., platform_id=...)` supplies the exact documented optional invoice fields while keeping fixed order terms unchanged. Pass the resulting body to `client.create_invoice` once. The existing-invoice address helper does not rewrite these values; persist metadata separately if needed. See [optional invoice metadata](checkout.md#optional-invoice-metadata).
- `async_attach_payment_address` is the async equivalent.
- `invoice_payment_link(invoice, environment=client.environment)` returns a validated Telegram bot link from a trusted active invoice response, or `None`. A syntactically valid official link is not proof of invoice ownership. Use authenticated responses from your own app and persisted order.
- Both address helpers use the existing checkout validation and return the normal `Checkout` record. The selected asset/network, exact price, minimum and deadline are checked before exposing the address.
- Do not replay ambiguous writes, replace a lost address automatically, recalculate quoted prices, or open a second invoice because the payer changed payment method. Reuse an already stored checkout and serialize concurrent requests. The SDK supplies no storage, automated payment, refund or fulfillment.
- Use `check_checkout(client, checkout)` for blockchain evidence and `check_internal_payment(client, terms, invoice_id, environment=saved_environment)` (or its async counterpart) for internal xRocket balance payments. Use the environment saved with the order. Reconcile the payment against the persisted invoice ID and deliver each order only once; do not encourage simultaneous payment via both options.

Official references:

- [Current Pay REST API](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api)
- [Create invoice payment address](https://docs.xrocket.exchange/api/pay/reference/http/invoice-payment-controller-create-invoice-payment-address)
- [Invoice events and payment evidence](https://docs.xrocket.exchange/api/pay/webhooks/invoice)