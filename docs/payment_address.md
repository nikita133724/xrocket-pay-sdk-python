# Payment address / Адрес оплаты

[Русский](#русский) · [English](#english) · [Примеры / Examples](#примеры--examples) · [Checkout](checkout.md) · [Два способа оплаты / Payment choices](invoice_options.md)

## Русский

При поддержке актива и сети xRocket может выдать блокчейн-адрес для оплаты **конкретного счёта** из внешнего кошелька. Это не постоянный депозитный кошелёк клиента и не реквизиты вашего SDK.

- Сначала согласуйте сумму, валюту, ID заказа и среду. Для нового единовременного фиксированного счёта используйте [checkout](checkout.md). Если счёт уже создан для Telegram, рекомендуем [attach_payment_address](invoice_options.md): он не создаёт другой счёт.
- Получайте актуальный каталог через `list_currencies(kind="crypto")` или `get_checkout_networks(client, asset=...)`. Например, метка API сети TRON — `TRX`, а валюта счёта может быть USDT; не путайте валюту и сеть. Поддержка конкретной пары может меняться, даже если сеть включена в перечисление API.
- Низкоуровневый метод `client.create_invoice_payment_address({"payNetwork": selected_network}, invoice_id=invoice_id)` (или `await` на AsyncXRocketPay) — явный POST, а не простой GET адреса. При прямом использовании ответственность за проверку существующего счёта, валюты, сети, цены и срока остаётся на приложении. Выбор монеты определяется счётом, а не этим запросом. В ответе `address`, `payCurrency`, `payNetwork`, `expiresAt` и необязательный `minAmount`; этот минимум — ограничение провайдера/сети, не цена.
- Сохраните адрес, соответствующий счёту, и показывайте только возвращённую валюту, сеть, адрес, фиксированную сумму и сроки; проверьте, что минимум не выше цены. Отсутствие минимума не означает нулевого ограничения. Не пересчитывайте согласованную цену. Экранируйте адрес как текст, не создавайте URL/HTML из произвольного значения. Не требуйте реальные средства для testnet.
- Не создавайте второй адрес при каждом обновлении страницы. Переиспользуйте вернувшийся сохранённый Checkout, не повторяйте POST при неизвестном результате. SDK не отправляет деньги, не открывает кошелёк и не выдаёт товар. Сверяйте авторизованные записи платежей и подписанные вебхук-уведомления с заказом. Подтверждённая сумма, валюта, сеть и итоговый статус должны соответствовать ожидаемым; скриншот/редирект/адрес сами по себе ничего не подтверждают. Не пытайтесь добрать недостающую сумму автоматически на истёкший или неподтверждённый адрес; см. [проверка оплаты](checkout.md#проверка-оплаты-и-недоплата).

### Что проверяли

В тестовой сети успешно получен адрес USDT/TRX; внешний вывод в проверенном testnet был недоступен. Оплату с внутреннего баланса testnet подтвердили отдельно. В отдельно авторизованной проверке production счёт GRAM/TON получил реальный on-chain платёж: запись, подтверждённая транзакция, комиссия и чистое поступление совпали. В этом примере адрес имел минимум 0,01 GRAM, выше минимальной суммы счёта 0,0001 GRAM. Это факты конкретных проверок, **не гарантия** доступности любой валюты/сети/минимума сегодня. Всегда считывайте возвращённые живые ограничения; testnet не доказывает все сценарии production.

## English

Where the asset and network are supported, xRocket can generate a blockchain payment address for **a specific invoice** from an external wallet. It is not a permanent customer deposit wallet or an address owned by the SDK.

- First agree on the amount, currency, order ID and environment. For a new one-time fixed invoice use [checkout](checkout.md). For an existing Telegram-payment invoice prefer [attach_payment_address](invoice_options.md); it does not create another invoice.
- Fetch the live catalog using `list_currencies(kind="crypto")` or `get_checkout_networks(client, asset=...)`. For example TRON has API network code `TRX`, while the invoice asset might be USDT; do not confuse asset and network. Actual support may change even if the network is part of the enumerated API codes.
- Low-level `client.create_invoice_payment_address({"payNetwork": selected_network}, invoice_id=invoice_id)` (or `await` with AsyncXRocketPay) is an explicit POST, not an address lookup. Direct callers must verify existing invoice state, currency, network, fixed price and deadline themselves. The asset is determined by the invoice, not this request. The response includes `address`, `payCurrency`, `payNetwork`, `expiresAt`, and optional `minAmount`, which is a provider/network minimum, not the invoice price.
- Persist the address associated with the invoice and show only the returned asset, network, address, agreed amount and deadlines; verify the minimum does not exceed the price. An omitted minimum does not guarantee zero minimum. Do not reprice a confirmed order. Render an escaped plain-text address, not an arbitrary URL or HTML. Never request real funds for testnet.
- Do not create a second address on each page refresh. Reuse the persisted checkout and do not repeat a POST with an unknown outcome. The SDK does not send money, open a wallet or fulfill an order. Reconcile authenticated payment records and signed webhook signals against the persisted order. Confirmed amount, currency, network, and ultimate invoice state must match; screenshots, redirects and an address alone prove nothing. Never automatically solicit a top-up against an expired or unconfirmed address; see [payment verification](checkout.md#payment-verification-and-shortfalls).

### What has been tested

Testnet address creation succeeded for USDT/TRX; external withdrawal was unavailable in the tested testnet. Internal balance invoice settlement on testnet was verified separately. A separately authorized production GRAM/TON invoice then received an actual on-chain payment: the receipt, confirmed blockchain transaction, fee and net balance matched. The returned address minimum in that example was 0.01 GRAM, higher than the invoice minimum of 0.0001 GRAM. These are specific verified observations, **not a guarantee** of availability for every asset/network/minimum today. Always consult live returned limits; testnet does not prove every production scenario.

## Примеры / Examples

Use a stored, already-created invoice and exact saved terms. Call only when the payer has explicitly selected a network and your app has checked for a previously stored checkout. / Используйте ранее созданный счёт и сохранённые точные условия. Вызывайте после выбора сети и проверки отсутствия ранее сохранённого адреса.

```python
from dataclasses import replace
from xrocket_pay.checkout import get_checkout_networks, async_get_checkout_networks
from xrocket_pay.invoice_options import attach_payment_address, async_attach_payment_address

def issue_address(client, saved_terms, invoice_id, selected_network):
    if selected_network not in get_checkout_networks(client, asset=saved_terms.asset):
        raise ValueError("Selected network is not advertised")
    return attach_payment_address(
        client, replace(saved_terms, network=selected_network), invoice_id,
    )

async def issue_address_async(async_client, saved_terms, invoice_id, selected_network):
    if selected_network not in await async_get_checkout_networks(async_client, asset=saved_terms.asset):
        raise ValueError("Selected network is not advertised")
    return await async_attach_payment_address(
        async_client, replace(saved_terms, network=selected_network), invoice_id,
    )
```

The functions make one explicit address write each for the supplied invoice, never a new invoice. Persist the returned `Checkout`, then use its `public_details()` as presentation data. For payment verification, see [checkout](checkout.md). / Функции создают адрес для того же счёта, а не новый счёт. Сохраните Checkout; для показа и проверки используйте его методы и [checkout](checkout.md).

## Sources / Первоисточники

- [Current Pay REST API and currency catalog](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api)
- [Create invoice payment address](https://docs.xrocket.exchange/api/pay/reference/http/invoice-payment-controller-create-invoice-payment-address)
- [Invoice events](https://docs.xrocket.exchange/api/pay/webhooks/invoice)
