# Merchant operation identifiers / Идентификаторы операций продавца

[Русский](#русский) · [English](#english) · [Соответствие API / API mapping](#соответствие-api--api-mapping) · [Примеры / Examples](#примеры--examples)

## Русский

Помощники `make_client_id`, `validate_client_id`, `client_id_field`, `client_id_payload`, `client_id_lookup` необязательны, не требуют токена и не вызывают API. Они помогают генерировать и хранить стабильный ID операции для сверки и защиты от повторных денежных действий. Сам ID не выполняет запрос и не гарантирует безопасность/идемпотентность любой операции.

- `make_client_id(namespace, operation, reference, *, environment, prefix="xr")` возвращает открытый префикс, код ресурса и 160-битный отпечаток SHA-256 в Base32 нижнего регистра, максимум 48 ASCII-символов. В отпечаток входят версия формата, namespace, среда, код ресурса, префикс и точный reference.
- Namespace — стабильная непустая метка отдельного приложения xRocket и организации/tenant (1–128 безопасных ASCII-символов нижнего регистра, начало с буквы/цифры; допустимы `._~-`). Префикс — 1–12 символов нижнего регистра (буквы/цифры/дефис, начало с буквы/цифры). Reference состоит из 1–4096 печатных ASCII-символов без пробелов, регистр учитывается. Среда строго `testnet` или `production`, они дают разные ID. Не меняйте эти значения ради повтора.
- Для одного и того же ресурса и исходных значений ID воспроизводим. `payout` и `mass_payout_entry` имеют одинаковый код/пространство; аналогично `multi_cheque` и `deprecated_cheque`. Одинаковый reference при одинаковых остальных параметрах даёт тот же ID в каждой паре. Personal cheque независим. Используйте отдельный reference для **каждой предназначенной выплаты**, в том числе каждой записи batch.
- Собственный ID тоже допустим: `validate_client_id(value)` проверяет консервативный формат SDK из 1–50 ASCII-символов (первый буквенно-цифровой, остальные буквенно-цифровые или `._~-`). Это не универсальный лимит xRocket; исходные REST-методы остаются доступны для других документированных ID. `client_id_field(kind)` возвращает имя поля API; `client_id_payload(kind, id)` — только одно поле JSON, не полноценное тело платёжного запроса.
- `client_id_lookup(kind, id)` возвращает имя read-only REST-метода и словарь Python kwargs, а не вызывает его. Для swap прямого чтения по clientOrderId нет: функция выдаёт ValueError. Используйте сохранённый provider swap ID, ограниченное чтение списка или авторизованный вебхук.
- SHA-256 — не шифрование, не авторизация; предсказуемые ссылки можно угадывать. Не включайте токены, пароли, chat IDs, email и личные данные в ID или исходные параметры. Используйте непрозрачный внутренний reference.

### Надёжное использование в production

1. До записи сохраните tenant/app, окружение, тип ресурса, client ID и неизменяемые параметры запроса; уникальность в пространстве провайдера проверяйте атомарно в БД. Сохраните возвращённый ID xRocket. Новый ID создаёт потенциально другую финансовую операцию, не «безопасный повтор».
2. При неоднозначной ошибке или duplicate сверяйте уже существующую операцию через авторизованный REST: ID, сумму, актив, существенные условия и состояние. Для выплаты успешный ответ может содержать исходный Telegram ID либо resolved xRocket user ID; сверяйте Telegram ID точно, а внутренний ID связывайте по сохранённому clientPayoutId или доверенному callback.payload, не сравнивайте разные пространства ID. Дубликат ID сам по себе не доказывает совпадение исходного запроса или завершение. Не меняйте ID ради повторной попытки.
3. Callback payload может содержать не секретную ссылку на заказ только там, где такой объект предусмотрен схемой, и не заменяет авторизацию. В вебхуке вывода нет clientWithdrawalId; используйте сохранённый withdrawalId либо ваш callback reference и подтвердите REST. У swap только общий вебхук приложения, отдельного callback у ресурса нет. Swap статус failed **не окончательный**: ждите сверки/конечного completed или cancelled; не создавайте новый swap.
4. Проверяйте подпись вебхука, отдельно сохраняйте delivery ID, допускайте повтор и перестановку событий. Дедупликацию побочных эффектов по заказу/ресурсу делайте в вашей durable транзакции. Даже зная ID, клиент не получает права доступа к записи: проверяйте владельца/tenant, приложение и окружение.

## English

The optional helpers `make_client_id`, `validate_client_id`, `client_id_field`, `client_id_payload`, and `client_id_lookup` require no token and make no API calls. They help generate and maintain stable operation IDs for reconciliation and duplicate-write protection. An ID does not execute a request or guarantee idempotency/safety for every operation.

- `make_client_id(namespace, operation, reference, *, environment, prefix="xr")` returns a public prefix, resource code and a 160-bit SHA-256 digest in lowercase Base32, at most 48 ASCII characters. The digest includes the encoding version, namespace, environment, resource code, prefix, and exact reference.
- Namespace is a stable nonempty label for a separate xRocket app and merchant tenant (1–128 lowercase safe ASCII characters, starting with a letter/digit; `._~-` permitted). Prefix is 1–12 lowercase letters/digits/hyphens, starting with a letter/digit. Reference is 1–4096 printable non-space ASCII characters, case-sensitive. Environment must be `testnet` or `production`, which yield different IDs. Do not change these values to retry.
- For the same resource and inputs, the ID is reproducible. `payout` and `mass_payout_entry` share a resource code/namespace; likewise `multi_cheque` and `deprecated_cheque`. An otherwise identical reference yields the same ID in each pair. Personal cheques are independent. Use a distinct reference for **each intended payout**, including every batch entry.
- Your own ID can be used: `validate_client_id(value)` enforces a conservative 1–50-character ASCII SDK profile (first alphanumeric, then alphanumeric or `._~-`). This is not a universal xRocket limit; raw endpoints remain available for other documented valid identifiers. `client_id_field(kind)` returns the wire field name; `client_id_payload(kind, id)` returns only that one JSON field, not a complete payment request.
- `client_id_lookup(kind, id)` returns a read-only REST method name and Python kwargs, without invoking it. There is no direct swap read by clientOrderId; the function raises ValueError for swap. Use the saved provider swap ID, a bounded list lookup or authenticated verified webhook.
- SHA-256 is neither encryption nor authorization; predictable references can be guessed. Never include API keys, passwords, chat IDs, email or personal data in identifiers or generator inputs. Use an opaque merchant order reference.

### Reliable production use

1. Persist tenant/app, environment, resource kind, client ID and immutable request parameters before a write; enforce database uniqueness in the provider resource namespace. Store the returned provider ID. A new ID may create a different financial operation, not a safe retry.
2. On ambiguity or duplicate, reconcile the original operation through authenticated REST: ID, amount, asset, material terms, and state. A successful payout may echo the Telegram ID or return a resolved xRocket user ID; require an exact Telegram ID match when echoed, and correlate opaque xRocket IDs using persisted clientPayoutId or trusted callback.payload, not by comparing different ID namespaces. A duplicate alone does not prove that the original request matches or settled. Never generate a new ID simply to retry.
3. Callback payload may carry a nonsecret merchant reference only on resources that define it; it is not authorization. Withdrawal webhooks omit clientWithdrawalId; match the stored withdrawalId or your callback reference and verify REST. Swaps have application-level webhooks only, not a per-swap callback. Swap failed is **not terminal**; reconcile until completed or cancelled, do not initiate another swap.
4. Verify webhook signatures, persist delivery IDs separately, allow delivery duplicates/reordering. Deduplicate order/resource effects in your own durable transaction. Knowledge of an ID does not authorize access: check owner/tenant, app and environment.

## Соответствие API / API mapping

| Operation kind / Тип | Request field / Поле запроса | Read/reconciliation / Сверка |
|---|---|---|
| invoice | clientInvoiceId | get_invoice(client_invoice_id=...) |
| payout | clientPayoutId | get_payout(client_payout_id=...) |
| mass_payout_entry | clientPayoutId | per entry / по записи: get_payout(client_payout_id=...) |
| personal_cheque | clientChequeId | get_personal_cheque(client_cheque_id=...) |
| multi_cheque | clientChequeId | get_multi_cheque(client_cheque_id=...) |
| deprecated_cheque | clientChequeId | get_multi_cheque(client_cheque_id=...) |
| withdrawal | clientWithdrawalId | get_withdrawal(client_withdrawal_id=...) |
| swap | clientOrderId | get_swap(provider_id), list_swaps or verified webhook / без clientOrderId query |

Legacy API and Exchange are separate and not covered here. The deprecated cheque is a deprecated resource **within Current**; migrate to personal or multi-cheques as appropriate. / Legacy API и Exchange здесь не поддерживаются; deprecated cheque — это старый ресурс именно Current. Переходите на personal или multi-cheque.

## Примеры / Examples

This block is pure and can be run without credentials or network. / Код ниже чистый: ключи и сеть не нужны.

```python
from xrocket_pay.identifiers import (
    make_client_id, validate_client_id, client_id_field,
    client_id_payload, client_id_lookup,
)

order_id = make_client_id(
    "shop.tenant-a", "invoice", "order-2026-001",
    environment="testnet", prefix="checkout",
)
assert validate_client_id(order_id) == order_id
assert client_id_field("invoice") == "clientInvoiceId"
body = {"priceAmount": "1.25", "priceCurrency": "USDT",
        **client_id_payload("invoice", order_id)}
method, kwargs = client_id_lookup("invoice", order_id)
assert method == "get_invoice" and kwargs == {"client_invoice_id": order_id}
# Persist order_id + immutable body before submitting any approved write.

single = make_client_id("shop.tenant-a", "payout", "payout-001", environment="testnet")
batch_entry = make_client_id("shop.tenant-a", "mass_payout_entry", "payout-001",
                             environment="testnet")
assert single == batch_entry  # Shared provider namespace / общее пространство ID.

# Stable v1 test vector / Зафиксированный вектор v1.
assert make_client_id(
    "merchant.app", "invoice", "order-1",
    environment="testnet", prefix="checkout",
) == "checkout-iv-wbjqgfxgavky4edurfku3cjfxlw2stw7"
```

When reconciling, use the matching authenticated read method (here `client.get_invoice(**kwargs)`), never create a new invoice merely because it was not immediately found. / При сверке вызовите подходящий read-only метод авторизованного клиента, здесь `client.get_invoice(**kwargs)`. Не создавайте другой счёт только потому, что предыдущий не сразу найден.

## Sources / Первоисточники

- [REST and idempotency](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api)
- [Cheque identifier namespaces](https://docs.xrocket.exchange/api/pay/migration-cheques)
- [Payout events](https://docs.xrocket.exchange/api/pay/webhooks/payout)
- [Withdrawal events](https://docs.xrocket.exchange/api/pay/webhooks/withdrawal)
- [Swap events](https://docs.xrocket.exchange/api/pay/webhooks/swap)
- [Webhooks](https://docs.xrocket.exchange/api/pay/webhooks)
