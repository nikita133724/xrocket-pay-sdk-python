# Webhook routing / Маршрутизация webhook

**EN.** For xRocket **Current Pay API** (not Legacy), use `verify_webhook_event`
when you only need routing and correlation. For the entire verified JSON object,
use the existing `verify_webhook`. The two entry points are alternatives: neither
starts a server, creates an order, acknowledges a request or sends money.

**RU.** Для **Current Pay API** новая функция проверяет доставку и возвращает
только сведения для выбора обработчика. Старая `verify_webhook` возвращает
полный проверенный конверт. Подпись не означает, что заказ оплачен: состояние
счёта и состояние отдельного платежа отличаются.

```python
from xrocket_pay.webhooks import WebhookVerificationError, verify_webhook_event

def accept(app_key, raw_body, header_pairs, webhook_secret, inbox):
    """Framework-neutral example. inbox is your persistent application adapter."""
    try:
        meta = verify_webhook_event(raw_body, header_pairs, webhook_secret)
    except WebhookVerificationError:
        return 400  # Do not log request content, keys, or the signature.

    # One committing transaction: insert if absent, unique on (app_key, delivery_id).
    # Persist the exact authenticated bytes only if needed; protect them as private data.
    # A committed duplicate is safe. Propagate DB failure as 5xx, never as success.
    inbox.put_once_and_commit(app_key, meta.delivery_id, meta.route, raw_body)
    return 200
```

Select `app_key`, the webhook secret and the server-side order mapping from your
trusted endpoint configuration. Limit the streamed HTTP body *before* reading it
all into memory; the SDK's default 1 MiB check applies to the bytes handed to
it. Pass the original body, not reformatted JSON, and the dedicated webhook
secret, not an API token. ASGI `scope["headers"]` works directly with
`verify_webhook_event`; do not convert it to a dictionary first: a duplicate
signature field would disappear. A mapping is supported where duplicate names
have already been rejected at the boundary. Raw input: at most 256 header pairs;
duplicate signature fields are rejected, ordinary repeated headers are allowed.

Секрет и приложение выбираются по локальной конфигурации, не по телу запроса.
Публикуйте конечный HTTPS-адрес без редиректа. Возвращайте 200 после фиксации
в БД/надёжной очереди; повтор подтверждайте только если запись уже зафиксирована.
Не сохраняйте тело и заголовки в отладочном логе. Если нужны исходные данные для
отложенной обработки, ограничьте срок и права доступа к записи.

## Fields and routes / Поля и метки

`delivery_id` is the envelope ID, stable across retries. `resource_id` is the
provider's underlying entity ID; `client_id` is an optional ID supplied by the
merchant. They are **not interchangeable**. `timestamp` is the event creation
time; the authenticated delivery header controls freshness. `repr(meta)` prints
only a bounded route label, never merchant IDs, owner data or addresses. Do not
dump fields wholesale (e.g. `asdict`), as merchant identifiers may be sensitive.

| Route | Resource ID | Resource status | Client correlation |
| --- | --- | --- | --- |
| `invoice.invoice_status_changed` | `invoice.id` | `invoice.status` | `invoice.clientInvoiceId` |
| `invoice.payment_status_changed` | `invoice.id` | `invoice.status` | `invoice.clientInvoiceId` |
| `personal_cheque`, `multi_cheque`, `cheque` (deprecated type) | `chequeId` | `state` | `clientChequeId` |
| `payout` | `payoutId` | `status` | `clientPayoutId` |
| `withdrawal` | `withdrawalId` | `status` (e.g. `COMPLETED`) | Not delivered; map the provider ID at creation |
| `swap.swap_status_changed` | `swap.id` | `swap.status` | `swap.clientOrderId` |

Paths in the table are relative to `data`. For invoice payment events, also use
`payment_id` (optional even on an authentic payment) and `payment_status`.
A valid delivery with an unknown family, unknown subtype, or missing routing
fields gets `route == "unknown"`, not a guessed handler. `event_type` and
`subtype` preserve new string values. Status strings are not coerced or
interpreted; compare only known values explicitly. Never turn route/subtype
strings into dynamic imports or method calls.

**Пример для заказа.** Уведомления `payment_status_changed` и
`invoice_status_changed` могут прийти об одном платеже с **разными**
`delivery_id`. Дедупликации доставок мало: одна выдача услуги должна иметь
свой уникальный ключ в БД. Сопоставьте счёт с заказом приложения, проверьте
актуальный статус, сумму и валюту, а затем атомарно зафиксируйте выдачу.
Не считайте любой `payment_status == "paid"` разрешением выдать весь заказ.
У неизвестного статуса не запускайте денежные действия. Если состояние спорное
или уведомления пришли не по порядку, сверьтесь с соответствующим REST-ресурсом.

## Provider status classification / Классификация статусов

The verified metadata exposes two independent read-only properties:
`resource_classification` (the invoice, cheque, payout, withdrawal or swap)
and `payment_classification` (only for an invoice's payment event). Each
`WebhookStatus` carries a bounded `state` label and `terminal`:
`True`, `False`, or `None` if finality cannot be established. This is a
description of the signed event, not an instruction to close an order.
Use exact API status strings, not translations. The original metadata fields
remain unchanged. 

| Family / Тип | Known statuses and classification | Terminal |
| --- | --- | --- |
| Invoice | active, partially_paid | No |
| Invoice | paid, cancelled, expired | Yes |
| Personal cheque, multi-cheque, deprecated cheque | active; not deleted | No |
| Cheques | completed; not deleted | Yes |
| Cheques | active/error (as defined by the family) with deleted=true | Yes: cancelled |
| Multi-cheque, deprecated cheque | error; not deleted | No: paused, may resume |
| Deprecated cheque | draft; not deleted | No |
| Payout | pending / finished / failed | No / Yes / Yes |
| Withdrawal | CREATED / COMPLETED / FAIL | No / Yes / Yes |
| Swap | pending, paused, **failed** | No; failed means manual review |
| Swap | completed, cancelled | Yes |

For payments use `payment_classification`: a valid timezone-aware
`payment.finalizedAt` establishes provider finality. Explicit null means
nonterminal. Missing or malformed values give unknown finality. Only a
finalized payment with a documented paid/failed/cancelled/expired state gets
a corresponding outcome category; unknown or contradictory status stays
unknown even when finality is established. A completed payment does not
necessarily complete its invoice. Some documented states occur only in REST
today. The table does not promise that xRocket sends events on every state.
Unknown types, subtypes and unrecognized resource states have unknown
classification and finality. Missing or contradictory cheque deletion evidence
is also unknown.

```python
# Use the metadata from a verified delivery already persisted by the caller.
resource = meta.resource_classification
payment = meta.payment_classification
# UI-safe bounded categories; no money-moving operation or completion decision.
summary = {"resource": resource.state, "terminal": resource.terminal}
if payment is not None:
    summary["payment"] = payment.state
    summary["payment_terminal"] = payment.terminal
```

RU: `terminal=True` означает только конечное состояние ресурса по данным
провайдера; не подтверждение права на выдачу услуги. У платежа
`finalizedAt` отдельно от состояния самого инвойса. При `swap.failed`
обмен ждёт ручной проверки, а затем может стать `completed` или
`cancelled`; не закрывайте заявку на failed. Мультичек в `error` может
вернуться в active. Отмена чека обозначается `deleted`, а не выдуманным
статусом. Если пришли неизвестные значения либо противоречивые данные,
сверьтесь с провайдером; SDK не пытается сделать вывод о выдаче, повторе
или возврате средств.

Official status references:
[invoice/payment](https://docs.xrocket.exchange/api/pay/webhooks/invoice),
[personal cheque](https://docs.xrocket.exchange/api/pay/webhooks/personal-cheque),
[multi-cheque](https://docs.xrocket.exchange/api/pay/webhooks/multi-cheque),
[deprecated cheque](https://docs.xrocket.exchange/api/pay/webhooks/cheque),
[payout](https://docs.xrocket.exchange/api/pay/webhooks/payout),
[withdrawal](https://docs.xrocket.exchange/api/pay/webhooks/withdrawal),
[swap](https://docs.xrocket.exchange/api/pay/webhooks/swap).

## Delivery recovery / Что делать при сбое

xRocket waits up to 10 seconds for a response. After 84 failed attempts (roughly
three days), **all** webhook deliveries for the app pause. Fix the endpoint and
resume in the xRocket notification or app settings. On resume, only failed
events **created** within the previous 48 hours are requeued. The permanently
failed original may already be too old. Reconcile older periods from REST and
your persisted orders. There is no guaranteed delivery order. Don't run slow
jobs in the HTTP handler or rely on process memory for deduplication.

Через ~3 дня неудач может остановиться доставка всего приложения, а не одного
счёта. После исправления включите доставку снова в xRocket. Граница повтора
48 часов считается от **создания** события, не от ошибки или последней попытки.
Историю за пределами окна и ещё открытые заказы сверяйте по REST. Истечение
срока инвойса само по себе не приводит к webhook: проверяйте такие заказы
отдельно. Повторные, запоздалые или новые типы событий не должны приводить к
повторной выдаче услуги.

Official reference / Первоисточник: [types and payload pages](https://docs.xrocket.exchange/api/pay/webhooks),
[v1 signature](https://docs.xrocket.exchange/api/pay/webhooks/signature),
[delivery, retries and recovery](https://docs.xrocket.exchange/api/pay/webhooks/delivery),
[invoice](https://docs.xrocket.exchange/api/pay/webhooks/invoice),
[withdrawal](https://docs.xrocket.exchange/api/pay/webhooks/withdrawal),
[swap](https://docs.xrocket.exchange/api/pay/webhooks/swap).
