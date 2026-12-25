# Merchant operation identifiers / Идентификаторы операций продавца

The helpers are optional and perform no network calls. / Помощники необязательны, сетевых запросов нет.

```python
from xrocket_pay.identifiers import make_client_id, client_id_payload, client_id_lookup

order_id = make_client_id(
    "shop.tenant-a", "invoice", "order-2026-001",
    environment="testnet", prefix="checkout",
)
body = {
    "priceAmount": "1.25", "priceCurrency": "USDT",
    **client_id_payload("invoice", order_id),
}
method, kwargs = client_id_lookup("invoice", order_id)
# Persist order_id and immutable body before submitting the request.
# Сохраните order_id и неизменяемые параметры до отправки.
# For reconciliation use the existing authenticated client:
# existing_invoice = getattr(client, method)(**kwargs)
```

The generated ID contains a public prefix, operation code and 160-bit SHA-256 digest encoded in lowercase Base32. Namespace, exact reference, operation, prefix, environment and encoding version are included in the hash. It is reproducible and at most 48 ASCII characters. A stable prefix up to 12 characters can identify a product or feature. Namespace must separate merchant tenants and xRocket applications. Keep it stable. Testnet and production produce different identifiers. References are case-sensitive; prefixes and namespaces are lower-case. Changing any input creates a new ID, not a retry. Preserve the issued ID and original operation parameters durably; do not generate a new ID after a timeout.

Готовый ID имеет открытый префикс, код операции и 160-битный отпечаток SHA-256 в Base32. Длина не превышает 48 ASCII-символов. Для каждой организации и приложения задавайте отдельный стабильный namespace. Ссылка reference учитывает регистр. Префикс длиной до 12 символов позволяет различать продукты или сценарии. Изменение любого исходного значения создаёт другую операцию, а не повтор. Сохраняйте итоговый ID и параметры операции в постоянном хранилище до отправки. После таймаута не меняйте ID.

You may also supply your own stable ASCII ID. `validate_client_id` enforces a conservative 1–50-character SDK profile. This is not a universal provider limit; raw endpoint methods remain available for other documented valid identifiers. Never put passwords, API keys, chat IDs, emails or personal details in public prefixes or references. A hash is not encryption or authentication; predictable inputs can be guessed. Use an opaque merchant order reference, not personal data.

Можно использовать свой устойчивый ID. `validate_client_id` проверяет консервативный формат SDK из 1–50 ASCII-символов; отдельные методы API могут допускать другие значения. SHA-256 не шифрует и не авторизует. Не включайте пароли, токены, личные данные в ID или исходные параметры генератора. Используйте непрозрачный идентификатор заказа.

## Current Pay API mapping / Поля текущего Pay API

| Kind | Request field | Reconciliation / Сверка |
|---|---|---|
| invoice | clientInvoiceId | get_invoice(client_invoice_id=...) |
| payout | clientPayoutId | get_payout(client_payout_id=...) |
| mass_payout_entry | clientPayoutId | per entry, get_payout(client_payout_id=...) |
| personal_cheque | clientChequeId | get_personal_cheque(client_cheque_id=...) |
| multi_cheque | clientChequeId | get_multi_cheque(client_cheque_id=...) |
| deprecated_cheque | clientChequeId | get_multi_cheque(client_cheque_id=...) |
| withdrawal | clientWithdrawalId | get_withdrawal(client_withdrawal_id=...) |
| swap | clientOrderId | get_swap(provider_id), list_swaps or verified webhook; no clientOrderId query |

Mass payout entries need a different reference for each intended payout. Their namespace is the same as individual payouts. Deprecated Current cheques and multi-cheques share their namespace; personal cheques are independent. Legacy API is not supported by these helpers. The swap ID is mandatory for creation but cannot be passed as a client-ID query to Get swap. Persist provider swap ID, or reconcile via bounded authenticated list lookup and signed webhook.

Для каждой выплаты в массовом запросе требуется свой reference. Пространство ID совпадает с обычными выплатами. Устаревший Current cheque и multi-cheque используют общие ID, personal-cheque имеет отдельное пространство. Legacy не поддерживается. Для swap ID клиента обязателен при создании, но Get swap принимает только ID xRocket.

## Production integration / Интеграция

1. Save tenant, environment, operation kind, client ID and immutable request parameters before a write; enforce database uniqueness in the appropriate provider resource namespace. Store the returned provider ID too.
2. On ambiguous failure or duplicate error, reconcile the original operation through authenticated REST. A duplicate is not proof that the original request matches; verify amount, asset, target/recipient, and other relevant immutable fields. Do not retry with a newly generated ID.
3. Callback payload can carry a nonsecret order reference on endpoints whose schema defines callback. It is optional and is not authentication. Withdrawals omit clientWithdrawalId from webhooks: match the persisted provider withdrawalId or callback reference and verify authoritative REST. Swap events use application-level callback; don't invent a callback field.
4. Verify webhook signatures, persist delivery IDs, deduplicate effects by merchant order / provider resource identity inside a durable transaction; multiple events may relate to one operation. Tenant-scoped authorized lookup is required even if someone knows an ID. Do not return private records solely by client ID.

1. До отправки сохраните окружение, организацию, тип, ID и неизменяемые параметры запроса; уникальность обеспечьте в БД. Сохраните ответный ID xRocket.
2. При неоднозначной ошибке или дубликате выполните сверку существующей операции через авторизованный REST, включая сумму, актив, получателя и другие существенные параметры. Новый ID создаёт новый запрос с отдельными последствиями.
3. Callback payload может содержать не секретную ссылку на заказ. При выводах webhook не содержит clientWithdrawalId; сопоставьте withdrawalId или ссылку с подтверждёнными данными. Для swap используется webhook приложения, не поле callback запроса.
4. Проверяйте подпись webhook и атомарно исключайте повторные побочные эффекты по идентификатору ресурса/заказа; ID доставки отдельно. ID не даёт прав доступа, проверяйте владельца на сервере.

Official sources / Документация:
- [REST and idempotency](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api)
- [Cheque identifier namespaces](https://docs.xrocket.exchange/api/pay/migration-cheques)
- [Withdrawal events](https://docs.xrocket.exchange/api/pay/webhooks/withdrawal)
- [Swap events](https://docs.xrocket.exchange/api/pay/webhooks/swap)
- [Webhooks](https://docs.xrocket.exchange/api/pay/webhooks)
