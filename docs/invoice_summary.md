# Invoice payment summary / Сводка платежей по счёту

Read-only reporting of one xRocket Pay invoice, including open-amount and
multi-payment invoices. No ledger, customer data, storage, notifications,
automatic retries of writes or settlement/fulfilment decisions.

Сводка показывает, **что вернул xRocket**, а не «кому выдать подписку».
Метод ничего не оплачивает и не выводит. База заказов, защита от повторной
выдачи и восстановление после перезапуска остаются в приложении разработчика.

```python
from xrocket_pay.invoice_summary import get_invoice_summary, async_get_invoice_summary

summary = get_invoice_summary(client, invoice_id, max_pages=20, max_items=2000)
# Async: summary = await async_get_invoice_summary(async_client, invoice_id)
print(summary.invoice_status, summary.status_counts, summary.finalized_rows)
if summary.complete:
    # Each dict is independent; don't add or compare different currencies.
    print(dict(summary.gross_by_currency), dict(summary.net_by_currency))
else:
    print(summary.issues)  # fixed, nonsensitive diagnostic codes
```

- **Pricing:** `price_mode` is `fixed` (`priceAmount`) or `open` (`minPayment`);
  these describe the invoice, not the amount paid. `numPayments` is a create
  option, not guaranteed by the invoice read schema. `num_payments` is
  `None` if not returned. No attempt to infer limits, future payments or a
  debt from the number of rows. An empty terminal list is valid for an active
  unpaid invoice; an invoice already marked paid with no confirmed rows is
  inconsistent.
- **Две суммы:** `gross_by_currency` группирует `payAmount` по валюте
  плательщика, а `net_by_currency` группирует `receiveAmount` по валюте
  получателя. В каждой сумме только строки `paid` с отметкой завершения и
  подтверждёнными транзакциями. Суммы транзакций служат сверкой, повторно не
  прибавляются. Конвертации по курсу и проверки суммы заказа нет.
- **Statuses vs evidence:** `status_counts` counts **observed rows**, not
  unique payers. Pending/failed/expired/cancelled have separate counts; future
  states count under `unknown`. `finalized_rows`, `unfinalized_rows` and
  `missing_finality_rows` mean valid timestamp, explicit null, and
  missing/invalid timestamp respectively. Pending attempts without confirmed
  money can coexist with a consistent summary. `complete` does **not** mean
  paid, closed, irreversible, or ready to fulfil. A new status is not success.
- **Проверки:** идентификатор платежа необязателен. Для подтверждённого
  платежа нужны уникальные идентификаторы его транзакций, а для перевода
  по сети также проверяется пара «сеть + хеш». Повтор, конфликт сумм,
  неподтверждённая транзакция или неизвестный статус дают
  `complete=False`, `confirmed_paid=None` и **пустые** денежные итоги.
  Счётчики остаются диагностикой наблюдавшихся строк, не доказательством оплаты.
- **Reads and limits:** one GET for the invoice, then bounded sequential GETs
  for its payments. A repeated cursor, changing total, malformed page or a
  page/item/transaction bound raises `PaginationError` (or its subtype);
  there is no partial result. `pagination.next` is required; `total` is
  optional. Valid traversals may end on an empty page. `limit` (default 100)
  and `max_pages` (default 20) allow 1–1,000; `max_items` (default 2,000)
  allows 1–10,000. Transaction safety ceiling: 10,000 across all rows.
  These GETs are **not an atomic snapshot**: xRocket can change between
  calls. Decide when to read again in your application.
- **Чистая функция:** `summarize_invoice_payments(invoice, payment_page,
  queried_invoice_id=invoice_id)` не обращается в сеть. Передавайте доверенный
  полный ответ для **того же счёта, приложения и среды**; при нескольких
  страницах обойдите их с самого начала (проще использовать GET-хелпер).
  По одной последней странице функция не может узнать, были ли перед ней
  другие. Не подавайте туда JSON от браузера или одиночное вебхук-событие.
  Идентификаторы, ссылки, кошельки и плательщики не печатаются в repr.

Official reference / первоисточники:
[Create invoice](https://docs.xrocket.exchange/api/pay/reference/http/invoice-controller-create-invoice),
[Get invoice payments](https://docs.xrocket.exchange/api/pay/reference/http/invoice-controller-get-invoice-payments),
[Invoice, payment and transaction fields](https://docs.xrocket.exchange/api/pay/webhooks/invoice).
