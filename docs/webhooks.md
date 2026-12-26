# Webhooks / Вебхуки

[Русский](#русский) · [English](#english) · [Shared examples / Примеры](#examples)

This guide covers the independent Python SDK for [Current xRocket Pay API](https://docs.xrocket.exchange/api/pay/webhooks), not the deprecated Legacy API. Install the published [xrocket-pay-sdk 0.4.2](https://pypi.org/project/xrocket-pay-sdk/0.4.2/) on Python 3.11+.

## Русский

### 1. Приём и проверка

- В настройках приложения xRocket выберите Current API и задайте конечный HTTPS callback URL. Не используйте редиректы и не принимайте вместо POST произвольный GET.
- У события ровно один адрес назначения: при постановке события в очередь xRocket выбирает непустой `callback.callbackUrl` ресурса (если он был задан при создании), иначе общий webhook URL приложения. Персональный callback поддерживают инвойсы, чеки, трансферы, выводы; у массового трансфера он задаётся отдельно каждому элементу. У swap индивидуального callback нет: работает только общий URL приложения. Пустая строка callbackUrl не отключает общий URL. Если подходящий URL не задан, событие не ставится в очередь и не доставляется. Изменение общего URL не перенаправляет уже поставленные в очередь события и их повторы.
- Используйте **секрет webhook своего приложения**, не Bearer-токен REST API. Выбирайте приложение и секрет по доверенной серверной конфигурации, не по телу входящего запроса.
- Ограничьте размер входящего HTTP-тела при чтении потока (SDK по умолчанию проверяет размер уже полученных байтов: 1 МиБ). Передайте исходное тело точно как пришло; повторная сериализация JSON изменяет подписываемые байты.
- Проверяются `Signature`, `Signature-Version` и `Signature-Timestamp`. Поддерживается v1, HMAC-SHA256. Окно свежести подписанного timestamp по умолчанию 300 000 мс, не путайте его с временем события `timestamp`. Часы сервера должны быть синхронизированы.
- `verify_webhook(raw_body, headers, secret)` принимает словарь заголовков и возвращает полный проверенный JSON-конверт. Некорректная подпись, тело или конверт вызывают `WebhookVerificationError`.
- `verify_webhook_event(...)` выполняет ту же проверку и возвращает метаданные `VerifiedWebhookEvent`, без исходного payload. Для ASGI передавайте `scope["headers"]` как сырые пары: не преобразовывайте их в dict. Повторные поля подписи отклоняются без учёта регистра. Функция допускает до 256 пар; обычные повторяющиеся несигнатурные заголовки разрешены. Если используете mapping, отклоните дубли на уровне HTTP-сервера до его создания.

### 2. Сохранение и повторная доставка

xRocket ожидает ответ 10 секунд. При невалидной подписи верните HTTP 401 без обработки события. Проверьте подпись, сохраните событие в надёжном хранилище (или очередь с подтверждённой записью), **только потом** ответьте HTTP 200. Провайдер считает любой 2xx успешной доставкой (включая 204), поэтому не возвращайте 2xx до надёжного сохранения. Не отправляйте средства и не выполняйте медленную бизнес-логику внутри HTTP-обработчика. При ошибке хранилища не подтверждайте доставку.

Дедупликация выполняется приложением, уникальный ключ — (идентификатор приложения, `delivery_id`). Повтор уже надёжно сохранённого события можно принять без повторного исполнения. Если нужна оригинальная информация для дальнейшей обработки, сохраните проверенный конверт или нужные поля в защищённом хранилище, ограничьте срок хранения. Не записывайте тела запросов и подписи в отладочный лог. SDK не предоставляет БД, сервер, отправку сообщений, автоматический ACK, обработку очереди или расписание.

После 84 неудачных попыток доставки одного события (около 3 суток с учётом задержек) оно окончательно помечается неудачным, и xRocket останавливает доставку всему приложению: новые и уже стоящие в очереди события сразу отклоняются. Исправьте причину и включите доставку из уведомления или настроек Pay API. При этом неудачные события, **созданные** в пределах предыдущих 48 часов (не события, чья последняя попытка была в этот период), снова ставятся в очередь со сбросом счётчика попыток; возможен всплеск доставок. Восстановите более старые события, в том числе исходное исчерпавшее попытки событие, через REST и собственные записи. Доставка может быть не по порядку, и истечение инвойса само по себе не отправляет webhook.

### 3. Метаданные

`delivery_id` — стабильный ID доставки; `resource_id` — ID сущности в xRocket; `client_id` — необязательная корреляция из приложения. Это разные идентификаторы. Сопоставляйте запись с собственным заказом. У вывода в событии нет `clientWithdrawalId`: сохраните привязку к `withdrawalId` из ответа или используйте собственные проверенные данные корреляции. Подписанный `callback.payload` можно читать через полный конверт, но SDK не пытается угадывать по нему идентификатор.

Общая таблица маршрутов и полей находится [ниже](#routes--маршруты). `event_type` и `subtype` сохраняют новые строковые значения; при неизвестном типе или неполной/неизвестной структуре `route == "unknown"`. У уведомления о платеже ID отдельного платежа необязателен. `repr(meta)` выводит только ограниченную метку маршрута, но отдельные ID и другие поля могут быть чувствительными. Не журналируйте целиком `asdict(meta)` и произвольный payload.

### 4. Состояния провайдера и сверка заказа

Свойства `resource_classification` и `payment_classification` возвращают `WebhookStatus(state, terminal)`. Второе относится только к `invoice.payment_status_changed`, иначе равно `None`. `terminal=True` — конечное состояние ресурса по сообщению провайдера; False — не конечное, None — неизвестно. Оно **не означает**, что можно выдавать ваш товар, возвращать деньги, начислять клиенту баланс или считать заказ закрытым.

- Состояния ресурса и отдельного платежа различаются. Для платежа проверяется корректный timezone-aware `finalizedAt`. Явный null — ещё не финальный; отсутствующий или некорректный timestamp — неизвестная финальность. У неизвестного либо противоречивого статуса исход остаётся неизвестным. Проверка подписанного события сама не подтверждает сумму заказа.
- `swap.failed` — ручная проверка, не терминальный отказ. Дальше возможны completed или cancelled. `multi_cheque.error` и `cheque.error` — пауза выплат, допускается возврат в active.
- При отмене чека используется документированный флаг `deleted`, а не выдуманный статус cancelled. Отсутствующий флаг или противоречивое сочетание полей не подтверждает исход.
- Не считайте один `payment.status == "paid"` полным погашением счёта. Уведомления payment_status_changed и invoice_status_changed могут прийти с разными ID для одной оплаты; проверяйте актуальный счёт и полные записи платежей через REST, цену, валюту, состояние, полученную сумму и привязку к заказу. Для строго фиксированных условий используйте соответствующий helper проверки [checkout](checkout.md). Отдельно установите уникальный ключ выдачи услуги в собственной бизнес-логике. У неизвестных событий/статусов не делайте финансовых выводов; сохраняйте и сверяйте.

Смотрите [production](production.md) и [logging](logging.md). Ни один webhook helper не выполняет бизнес-действие.

## English

### 1. Receive and authenticate

- Configure your own xRocket app for Current Pay and configure a final HTTPS callback endpoint, without redirects or GET substitutes for POST.
- Each event has one destination, selected at enqueue time: a nonempty resource-level `callback.callbackUrl` supplied at creation takes priority; otherwise xRocket uses the application-level webhook URL. Individual callbacks apply to invoices, cheques, payouts and withdrawals, with separate callbacks per mass-payout entry. Swaps have no resource callback and use only the app-level URL. An empty callbackUrl falls back to the app URL. With no applicable URL, the event is not enqueued or delivered. Changing the application-level URL does not reroute previously queued events or their retries.
- Use that application's **dedicated webhook secret**, not its REST Bearer token. Select the app and secret from trusted local endpoint configuration, never the incoming JSON.
- Limit HTTP body size while reading the stream. The SDK's default 1 MiB check applies only to the bytes handed to it. Verify the exact raw bytes received; parsing and re-serializing JSON changes the signed input.
- The verifier uses the `Signature`, `Signature-Version`, and `Signature-Timestamp` headers, supporting only the documented v1 HMAC-SHA256 scheme. Default timestamp tolerance is 300,000 ms and applies to the authenticated header, not the event creation timestamp. Keep the receiver's clock synchronized.
- `verify_webhook(raw_body, headers, secret)` accepts a mapping and returns the complete verified envelope. Invalid input, signature or envelope raises `WebhookVerificationError`.
- `verify_webhook_event(...)` authenticates and returns `VerifiedWebhookEvent` routing metadata without the original payload. In ASGI, pass raw `scope["headers"]` pairs directly; converting to a dictionary loses duplicate evidence. Signature-field duplicates are rejected case-insensitively. The helper accepts at most 256 pairs and tolerates repeated unrelated headers. A mapping is suitable when the HTTP boundary has already rejected duplicate signature fields.

### 2. Persistence and delivery recovery

xRocket allows 10 seconds for a delivery response. Reject an invalid signature with HTTP 401 before processing the event. Authenticate the request, commit the event to your durable store or queue, then return HTTP 200. Any 2xx (including 204) counts as successful delivery, so do not return 2xx before the durable commit. Do not send funds or execute slow business logic in the receiving HTTP handler. Never acknowledge a failed persistence attempt.

Your application must deduplicate on (app ID, `delivery_id`) with a durable uniqueness constraint. A previously committed duplicate can be acknowledged without new side effects. Keep the verified envelope or required fields in protected storage when needed for later processing, subject to retention and access limits. Avoid logging webhook bodies and signature headers. The SDK supplies no server, DB, ACK handling, background worker, notifications or scheduler.

After 84 unsuccessful attempts for one event (approximately three days of retries), it becomes permanently failed and xRocket pauses delivery for the entire application: subsequent events, including queued ones, are immediately rejected. Fix the issue and resume in the xRocket failure notification or Pay app settings. Failed events **created** during the preceding 48 hours (not events whose last attempt fell in that period) are requeued with reset attempt counters, so expect a burst. Recover older events, including the original exhausted event, using authenticated REST reads and your own persisted orders. Events may arrive out of order. Invoice expiry does not itself produce a webhook.

### 3. Metadata

`delivery_id` identifies the delivery, `resource_id` identifies the provider resource, and optional `client_id` is the merchant's correlation ID. These are not interchangeable. Bind them to your saved order. Withdrawal events omit `clientWithdrawalId`; keep the mapping to the returned `withdrawalId` when creating the withdrawal or rely on your own verified correlation metadata. A custom `callback.payload` is available via the complete verified envelope, but the SDK never guesses resource identifiers from it.

See the shared [route table](#routes--маршруты) below. `event_type` and `subtype` preserve new string values. Unknown families/subtypes or an incomplete routing structure give `route == "unknown"`. Invoice payment IDs are optional. `repr(meta)` displays only a bounded route label; individual identifier fields may be sensitive, so never dump `asdict(meta)` or full payloads into logs.

### 4. Provider states and order reconciliation

`resource_classification` and `payment_classification` expose `WebhookStatus(state, terminal)`. The second property applies only to the invoice payment event, otherwise it is `None`. A terminal value of True means a provider resource's final state, False means nonterminal, and None means finality is not established by the event. **None of these values directs fulfillment, credits a merchant's internal ledger, issues a refund or closes an order.**

- The resource and individual payment have independent states. Payment finality comes from a valid timezone-aware `finalizedAt`; explicit null means nonterminal, missing or malformed means unknown finality. Unknown and contradictory states have no known outcome. Signature verification alone is not proof of the order's amount.
- Swap `failed` means manual review and is nonterminal; completed or cancelled can follow. Multi-cheque and deprecated cheque `error` means claims are paused and may resume to active.
- Cheque cancellation is indicated by the documented `deleted` flag, not a fictional cancelled state. Missing deletion evidence or contradictory states cannot prove the outcome.
- Never equate one payment's paid state with the entire invoice being paid. Payment and invoice events may have different delivery IDs for one settlement. Read the current invoice and complete payment list, verify price, currency, received amounts, status and your persisted order association. For fixed-price requirements use the appropriate verification helper in [checkout](checkout.md). Enforce a separate durable fulfillment uniqueness key. Store and reconcile unknown events without making financial decisions from them.

See [production](production.md) and [logging](logging.md). No webhook helper performs a business action.

## Routes / Маршруты

Fields are relative to `data`. Поля указаны относительно `data`.

| `route` | `resource_id` | `resource_status` | `client_id` |
|---|---|---|---|
| `invoice.invoice_status_changed` | invoice.id | invoice.status | invoice.clientInvoiceId |
| `invoice.payment_status_changed` | invoice.id | invoice.status | invoice.clientInvoiceId |
| `personal_cheque` | chequeId | state | clientChequeId |
| `multi_cheque` | chequeId | state | clientChequeId |
| `cheque` (deprecated / устаревший) | chequeId | state | clientChequeId |
| `payout` | payoutId | status | clientPayoutId |
| `withdrawal` | withdrawalId | status | Not delivered / Не передаётся |
| `swap.swap_status_changed` | swap.id | swap.status | swap.clientOrderId |

Invoice payment events also expose `payment_id`, `payment_status` and `payment_finalized`. Для события платежа дополнительно доступны эти поля. Cheques expose `resource_deleted` when present and boolean / Для чеков доступен флаг удаления.

## Provider classification / Классификация

These labels describe the documented status fields; not all states produce a webhook today. Таблица описывает документированные статусы, но не гарантирует доставку события для каждого.

| Resource / Ресурс | Raw status / Статус API | state | terminal |
|---|---|---|---|
| Invoice / Инвойс | active | active | False |
| Invoice | partially_paid | partial | False |
| Invoice | paid | successful | True |
| Invoice | expired / cancelled | expired / cancelled | True |
| All cheque families / Чеки | active, deleted=false | active | False |
| All cheques | completed, deleted=false | successful | True |
| All cheques | active, deleted=true | cancelled | True |
| Multi-cheque, deprecated cheque | error, deleted=false | paused | False |
| Multi-cheque, deprecated cheque | error, deleted=true | cancelled | True |
| Deprecated cheque | draft, deleted=false | draft | False |
| Payout / Трансфер | pending / finished / failed | pending / successful / failed | False / True / True |
| Withdrawal / Вывод | CREATED / COMPLETED / FAIL | pending / successful / failed | False / True / True |
| Swap / Обмен | pending / paused | pending / paused | False |
| Swap | failed | manual_review | False |
| Swap | completed / cancelled | successful / cancelled | True |

For invoice **payment** events, the independent classification with valid non-null `finalizedAt` maps paid/failed/cancelled/expired to successful/failed/cancelled/expired. With explicit null and status pending it returns pending, False; other nonfinal states return unknown, False. Unknown status with valid finalizedAt is unknown, True. Missing/malformed finalizedAt gives unknown, None. Для платежа отдельно проверяется finality; неизвестный исход не разрешает действие.

## Examples

### Offline signed fixture / Автономный синтетический пример

This test fixture performs no I/O. The local fixture key is not a real credential. В реальном приложении получайте байты и заголовки из HTTP-запроса, а секрет из своей конфигурации; не создавайте входящее событие сами.

```python
import hashlib
import hmac
import json
from xrocket_pay import verify_webhook, verify_webhook_event, webhook_delivery_id

fixture_key = b"documentation-only"
now = 1767000000000
raw = json.dumps({
    "id": "delivery-example",
    "type": "swap",
    "timestamp": "2025-12-29T08:00:00Z",
    "data": {"event": "swap_status_changed",
             "swap": {"id": "swap-example", "status": "failed"}},
}).encode("utf-8")
stamp = str(now).encode("ascii")
signature = hmac.new(fixture_key, stamp + b"." + raw, hashlib.sha256).hexdigest()
raw_pairs = [
    (b"Signature", signature.encode("ascii")),
    (b"Signature-Version", b"v1"),
    (b"Signature-Timestamp", stamp),
]

meta = verify_webhook_event(raw, raw_pairs, fixture_key, now_ms=now)
assert meta.route == "swap.swap_status_changed"
assert meta.resource_classification.state == "manual_review"
assert meta.resource_classification.terminal is False
# Original mapping-based verifier; convert only these duplicate-free fixture pairs.
envelope = verify_webhook(raw, {k.decode(): v.decode() for k, v in raw_pairs},
                          fixture_key, now_ms=now)
assert webhook_delivery_id(envelope) == meta.delivery_id
```

### Framework-neutral receiver contract / Контракт приёмника

Use your own durable inbox adapter. The example defines a handler but doesn't start a listener, call an API or create a storage backend. The server must convert its return value to an HTTP status. Storage errors must propagate as non-2xx at the server boundary. Никаких фоновых действий или автоматической выдачи.

```python
from xrocket_pay import WebhookVerificationError, verify_webhook_event

def accept(app_key, raw_body, header_pairs, verification_key, inbox):
    try:
        meta = verify_webhook_event(raw_body, header_pairs, verification_key)
    except WebhookVerificationError:
        return 401
    # Application adapter contract / Контракт вашего адаптера:
    # atomic insert-if-absent; commit, unique(app_key, delivery_id).
    # Persist exact authenticated bytes only if needed for later processing.
    inbox.put_once_and_commit(app_key, meta.delivery_id, meta.route, raw_body)
    return 200
```

## Official references / Первоисточники

[Overview](https://docs.xrocket.exchange/api/pay/webhooks) · [Signature](https://docs.xrocket.exchange/api/pay/webhooks/signature) · [Delivery](https://docs.xrocket.exchange/api/pay/webhooks/delivery) · [Invoice](https://docs.xrocket.exchange/api/pay/webhooks/invoice) · [Personal cheque](https://docs.xrocket.exchange/api/pay/webhooks/personal-cheque) · [Multi-cheque](https://docs.xrocket.exchange/api/pay/webhooks/multi-cheque) · [Deprecated cheque](https://docs.xrocket.exchange/api/pay/webhooks/cheque) · [Payout](https://docs.xrocket.exchange/api/pay/webhooks/payout) · [Withdrawal](https://docs.xrocket.exchange/api/pay/webhooks/withdrawal) · [Swap](https://docs.xrocket.exchange/api/pay/webhooks/swap).
