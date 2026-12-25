# Invoice payment summary / Сводка платежей по счёту

[Русский](#русский) · [English](#english) · [Примеры / Examples](#примеры--examples) · [Checkout](checkout.md)

## Русский

Сводка показывает факты по одному счёту, возвращённые xRocket Pay, в том числе по счёту с открытой суммой (`minPayment`) или несколькими платежами. Это **отчёт, а не решение о выдаче товара**. Она не хранит данные клиента, не ведёт бухгалтерию, не отправляет сообщения, не создаёт операции и не повторяет записи. База заказов, авторизация клиента, сверка с учётом оплаты и атомарная дедупликация выдачи — ответственность приложения.

### Вызовы и результат

- `get_invoice_summary(client, invoice_id, *, limit=100, max_pages=20, max_items=2000)` и `await async_get_invoice_summary(async_client, invoice_id, ...)` выполняют один GET счёта и ограниченную последовательность GET его платежей. Используйте авторизованный клиент того же приложения и среды.
- Чистая `summarize_invoice_payments(invoice, payment_page, queried_invoice_id=invoice_id)` не обращается в сеть. Передайте полный список от начального курсора, объединённый в `{"items": [...], "pagination": {"next": None}}` (при наличии согласованный `total`). Одной последней страницы недостаточно: функция не может узнать, были ли перед ней другие. Передавайте доверенные REST-ответы именно того же счёта и приложения/среды; не данные из браузера и не одиночное вебхук-событие.
- `InvoicePaymentSummary` содержит `invoice_id`, `invoice_status`, `price_mode`, `price_currency`, `price_amount`, `min_payment`, `num_payments`, `observed_rows`, `status_counts`, три счётчика финализации, `confirmed_paid`, `gross_by_currency`, `net_by_currency`, `issues` и свойство `complete`. Суммы — точные Decimal, денежные словари неизменяемые. Сырые адреса, плательщики и записи платежей не сохраняются в объекте; его repr не показывает ID и денежные суммы.

### Как читать отчёт

- **Цена:** `price_mode` — `fixed` для `priceAmount` или `open` для `minPayment`, а не сумма оплаты. Неизвестный/невалидный тип цены даёт issue. `numPayments` — параметр при создании и может не приходить при чтении: `num_payments=None` в таком случае. SDK не выводит лимит, долг или число ожидаемых платежей из числа строк. Пустая конечная история допустима для неоплаченного active; счёт paid без подтверждённых записей — несогласованность.
- **Валовая и чистая суммы:** `gross_by_currency` группирует `payAmount` по валюте плательщика, а `net_by_currency` — `receiveAmount` по валюте получателя. Валюта получателя в каждой строке должна точно совпадать с `invoice.priceCurrency`. При наличии `payCurrencies` текущий API допускает только список из этого одного кода и оплата должна ему соответствовать; отсутствие поля допустимо. Разный регистр обозначения одной валюты не объединяется автоматически: противоречие скрывает итоги. В итог входят только строки paid с корректным finalizedAt и завершёнными подтверждёнными транзакциями. Суммы транзакций сверяются с агрегатом и не прибавляются повторно. Не суммируйте и не сравнивайте разные валюты. Конвертации по курсу, проверки цены заказа и автоматической доплаты нет.
- **Статусы:** `status_counts` — число наблюдавшихся строк, не уникальных людей. Известные статусы paid/pending/expired/failed/cancelled считаются отдельно, новые — как unknown. `finalized_rows` — корректная отметка завершения, `unfinalized_rows` — явный null, `missing_finality_rows` — отсутствует или некорректна. Ожидающая попытка без подтверждённого движения средств может сосуществовать с согласованным отчётом. Ненулевой finalizedAt не всегда означает успешную оплату; неизвестный статус не является успехом.
- **Проверки:** ID платежа необязателен. Для подтверждённых записей проверяются уникальные ID транзакций, статусы confirmed, финализация, валюта и согласованность сумм. Для blockchain также проверяются сеть и хэш (пара сеть+хэш; EVM hex регистронезависим), соответствие данных tx. Подтверждённая транзакция на неоплаченной записи, дубли, неизвестные статусы, конфликт сумм, неполная или неоднозначная информация дают `complete=False`, `confirmed_paid=None` и пустые денежные итоги; счётчики и фиксированные `issues` остаются диагностикой.
- **Полнота не оплата:** `complete=True` означает, что отчёт по наблюдавшимся данным согласован; `confirmed_paid` — число подтверждённых платёжных строк, не гарантия достаточности средств. Не закрывайте заказ автоматически. Для фиксированного заказа используйте соответствующую [проверку checkout](checkout.md) и свою атомарную бизнес-проверку.

### Пагинация и ошибки

`limit` и `max_pages` принимают целые от 1 до 1000, `max_items` — от 1 до 10 000. Максимум транзакций во всех строках — 10 000. `pagination.next` обязателен, `total` необязателен, но если предоставлен — проверяется. Пустая последняя страница допустима. Цикл курсоров, нестабильный total, malformed/incomplete page и выход за ограничения приводят к `PaginationError` (или его подтипу), а не к частичному денежному отчёту. Несовпадающий ID счёта даёт ValueError. Ошибки сети/API передаются вызывающему. Чтения **не атомарный снимок**: данные могут измениться между GET. Решайте в приложении, когда повторить только сверку. SDK не запускает постоянный опрос, не сохраняет прогресс и не повторяет записи.

## English

The summary reports facts xRocket Pay returned for one invoice, including open-amount (`minPayment`) and multi-payment invoices. It is **reporting, not a fulfillment decision**. It does not retain customer data, provide a ledger, send messages, create operations or replay writes. Your application owns order storage, customer authorization, reconciliation against business rules, and atomic fulfillment deduplication.

### Calls and result

- `get_invoice_summary(client, invoice_id, *, limit=100, max_pages=20, max_items=2000)` and `await async_get_invoice_summary(async_client, invoice_id, ...)` make one invoice GET and a bounded sequential payment-page GET traversal. Use the authenticated client for the same application and environment.
- Pure `summarize_invoice_payments(invoice, payment_page, queried_invoice_id=invoice_id)` makes no network calls. Supply the entire history from the initial cursor, merged into `{"items": [...], "pagination": {"next": None}}` (with a consistent `total` if present). The final page alone is insufficient: the function cannot know whether earlier pages existed. Provide trusted REST results for the same invoice/app/environment; not browser data or a single webhook event.
- `InvoicePaymentSummary` contains `invoice_id`, `invoice_status`, `price_mode`, `price_currency`, `price_amount`, `min_payment`, `num_payments`, `observed_rows`, `status_counts`, three finality counters, `confirmed_paid`, `gross_by_currency`, `net_by_currency`, `issues`, and the `complete` property. Amounts are exact Decimal values, monetary maps read-only. Raw addresses, payers and payment rows are not retained; its repr omits IDs and amounts.

### Interpreting the report

- **Price:** `price_mode` is `fixed` for `priceAmount` or `open` for `minPayment`, not the amount paid. An unknown/invalid price mode yields an issue. `numPayments` is a creation field and may be absent on reads; then `num_payments=None`. The SDK does not infer a limit, debt or future expected payments from the number of rows. An empty terminal history can be valid for an active unpaid invoice; a paid invoice without confirmed rows is inconsistent.
- **Gross and net:** `gross_by_currency` aggregates `payAmount` by payer currency, while `net_by_currency` aggregates `receiveAmount` by recipient currency. Each row’s receive currency must exactly match `invoice.priceCurrency`. When `payCurrencies` is present, Current Pay documents one allowed code equal to the price currency and every payment must respect it; the field may be absent. Ambiguous case variants of a currency code suppress totals instead of silently merging them. Only paid rows with valid finalizedAt and finalized confirmed transactions contribute. Transaction sums cross-check the aggregate; they are not added a second time. Do not combine or compare different currencies. There is no exchange-rate conversion, order-price verification or automatic top-up.
- **Statuses:** `status_counts` counts observed rows, not unique people. Known paid/pending/expired/failed/cancelled statuses are counted separately, new states under unknown. `finalized_rows` means a valid finalization timestamp, `unfinalized_rows` explicit null, and `missing_finality_rows` absent/invalid. A pending attempt without confirmed money can coexist with a consistent report. Non-null finalizedAt is not necessarily success; an unknown status is not success.
- **Checks:** payment ID is optional. Confirmed rows require unique transaction IDs, confirmed statuses, finalization, currency and amount consistency. For blockchain the network/hash pair is also checked (known 64-digit hexadecimal network hashes ignore case and optional 0x prefix; other opaque hashes stay case-sensitive), as are the tx details. A confirmed transfer on a nonpaid row, duplicates, unknown statuses, amount conflicts, incomplete or ambiguous evidence produce `complete=False`, `confirmed_paid=None` and empty monetary totals; counters and fixed `issues` remain diagnostics.
- **Completeness is not payment:** `complete=True` means observations are internally consistent; `confirmed_paid` counts confirmed payment rows, not whether the price is covered. Never close an order automatically. For a fixed-price order use the appropriate [checkout verifier](checkout.md) plus your own atomic business verification.

### Pagination and failures

`limit` and `max_pages` accept integers 1–1,000, `max_items` 1–10,000. The transaction safety ceiling across all rows is 10,000. `pagination.next` is required; `total` is optional but checked when supplied. A terminal empty page is valid. Cursor cycles, changing totals, malformed/incomplete pages or traversals exceeding limits raise `PaginationError` (or its subtype), not partial monetary totals. A mismatched invoice ID raises ValueError. Network/API errors propagate. Reads are **not an atomic snapshot**: xRocket may change between GETs. Decide when to repeat only reconciliation in your application. The SDK runs no continuous polling, progress storage or replay of writes.

## Примеры / Examples

### Read-only reads / Чтение API

```python
from xrocket_pay.invoice_summary import get_invoice_summary, async_get_invoice_summary

def report_invoice(client, invoice_id):
    return get_invoice_summary(client, invoice_id, limit=100, max_pages=20, max_items=2000)

async def report_invoice_async(async_client, invoice_id):
    return await async_get_invoice_summary(async_client, invoice_id, limit=100,
                                           max_pages=20, max_items=2000)
```

The functions only return a summary. If `summary.complete` is false, report `summary.issues` instead of monetary totals. / Функции возвращают сводку; при неполноте проверяйте `summary.issues`, а не денежные итоги.

### Pure synthetic example / Пример без сети на синтетических данных

```python
from decimal import Decimal
from xrocket_pay.invoice_summary import summarize_invoice_payments

invoice = {
    "id": "invoice-example", "status": "paid",
    "priceCurrency": "USDT", "priceAmount": "0.1",
}
history = {
    "items": [{
        "id": "payment-example", "status": "paid",
        "finalizedAt": "2026-01-01T10:00:00Z",
        "payAmount": "0.1", "payCurrency": "USDT",
        "receiveAmount": "0.0985", "receiveCurrency": "USDT",
        "transactions": [{
            "id": "transaction-example", "type": "internal", "status": "confirmed",
            "createdAt": "2026-01-01T09:59:59Z",
            "finalizedAt": "2026-01-01T10:00:00Z",
            "payAmount": "0.1", "payCurrency": "USDT",
        }],
    }],
    "pagination": {"next": None},
}
summary = summarize_invoice_payments(invoice, history, queried_invoice_id="invoice-example")
assert summary.complete and summary.confirmed_paid == 1
assert summary.gross_by_currency["USDT"] == Decimal("0.1")
assert summary.net_by_currency["USDT"] == Decimal("0.0985")
```

These synthetic rows demonstrate arithmetic/contract only, not a real paid order or evidence for fulfillment. / Это только синтетический пример формата и расчёта, а не реальный платёж и не основание выдачи товара.

## Sources / Первоисточники

- [Create invoice](https://docs.xrocket.exchange/api/pay/reference/http/invoice-controller-create-invoice)
- [Get invoice payments](https://docs.xrocket.exchange/api/pay/reference/http/invoice-controller-get-invoice-payments)
- [Invoice, payment and transaction fields](https://docs.xrocket.exchange/api/pay/webhooks/invoice)
