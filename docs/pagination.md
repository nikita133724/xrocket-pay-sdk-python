# Cursor pagination / Постраничный обход

**RU.** Для одной страницы оставьте обычный вызов `client.list_invoices(...)`:
его поведение не менялось. Если нужны несколько страниц, импортируйте помощники
из `xrocket_pay.pagination`. Они лишь читают данные, не создают переводов и
не запускают таймеры. Курсор передаётся как параметр исходного GET-метода
в том же клиенте, а не как адрес нового HTTP-запроса.

**EN.** Keep using the raw list method for a single page. These opt-in helpers
walk the same authenticated GET method with fixed filters and an opaque cursor.
They do not change the client, poll in the background or issue writes.

```python
from xrocket_pay.pagination import (
    iter_pages, async_collect_items, PaginationError, PaginationLimitError,
)

# client: an open XRocketPay; async_client: an open AsyncXRocketPay.
# Each call requests only the page currently needed / Без предзагрузки.
for page in iter_pages(client, "list_invoices", status="paid", limit=50, max_pages=10):
    for invoice in page.items:
        print(invoice["id"])
    # Save next_cursor yourself only after processing all rows, if desired.
    # Курсор можно записать после обработки всей страницы.

# Inside async def / Внутри async def:
try:
    payments = await async_collect_items(
        async_client, "list_invoice_payments", invoice_id="your-invoice-id",
        max_pages=20, max_items=1000,
    )
except PaginationLimitError:
    # Not a complete list; choose bounds explicitly, or stream pages/checkpoint.
    # Полнота не доказана: пересмотрите лимит или сохраняйте страницы.
    raise
except PaginationError:
    # Malformed/inconsistent provider response, e.g. a repeated cursor.
    # Ответ некорректен. Не считать пустым списком или подтверждением оплаты.
    raise
```

**API.** `iter_pages` / `async_iter_pages` yield `CursorPage(items, next_cursor,
total)`. `items` is a tuple of unchanged record dictionaries.
`collect_items` / `async_collect_items` return one list only on successful
exhaustion. All four accept the list method’s Python keyword filters, plus
`cursor=None`, `limit=100`, `max_pages=20`, `max_items=2000`. Use a positive
integer for each bound. The helper uses a fixed page size of
`min(limit, max_items)`, up to 1000 per page. An unknown filter is not ignored:
the underlying SDK method rejects it. A known cursor may be passed to resume
**the same endpoint and filters**. Never reuse another user’s or another
query’s cursor. Budget counters start over on an explicit resume.

**Конец и ошибки.** Конец подтверждён только при явном `pagination.next: null`.
Пустая страница с новым курсором не завершает обход. Все списки, кроме
платежей счёта, должны также вернуть целое неотрицательное `pagination.total`.
Без стартового курсора конечная страница, чей `total` больше числа полученных
записей, считается противоречивой. Формат строки и содержимое полей не заменяют
отдельную проверку конкретного платежа. Цикл курсоров, неверный ответ или лимит
не превращаются в «больше данных нет»; исходные ошибки транспорта и API также
передаются вызывающему. При ручном выходе из итератора страницы уже могли быть
обработаны: следующий курсор ненулевой означает, что продолжение ещё есть.
Никаких запросов после остановки итерации не запускается.

**Logging / Логи.** `repr(page)` and `str(page)` show only a row count,
the presence of a continuation cursor, and the reported total. Record contents
and the cursor remain accessible intentionally but may be private. Do not log
`page.items`, `page.next_cursor`, the result of `collect_items`, or a serialized
page. / Содержимое строк и курсор доступны явно, но писать их в логи не следует.

**Consistency / Согласованность.** Данные не являются единым атомарным
снимком. Записи (включая совпадающие ID) намеренно не удаляются:
сделки могут изменяться между страницами; даже успешный обход не доказывает
полноту истории или отсутствие платежа.

 Reaching a documented null cursor is not a transactional
snapshot. Concurrent inserts/updates can cause repeats or gaps. Never treat
the page count, a provider total, or the absence of an ID here as proof of
non-payment. The traversal does not deduplicate equal records or equal IDs.
Applications that fulfill orders should verify the immutable payment/order
identity and handle repeat delivery on their side. SDK persistence across
process restarts is intentionally out of scope.

**Разрешённые методы / Supported methods:** `list_invoices`,
`list_invoice_payments`, `list_cheques` (deprecated Current endpoint),
`list_personal_cheques`, `list_multi_cheques`, `list_payouts`,
`list_withdrawals`, `list_swaps`. Discovery: `sorted(PAGINATED_ENDPOINTS)`.
`list_currencies` and other non-cursor methods remain ordinary one-shot calls.

[Current Pay OpenAPI](https://pay.api.xrocket.exchange/api/docs-json) ·
[Bundled endpoint manifest](../src/xrocket_pay/endpoint_manifest.json)
