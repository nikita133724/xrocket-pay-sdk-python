# Cursor pagination / Постраничный обход

## 1. Назначение / Purpose

**RU.** Для одной страницы оставьте обычный метод (`client.list_invoices(...)`).
Необязательные helpers для нескольких страниц вызывают те же авторизованные
GET-методы с фиксированными фильтрами и непрозрачным курсором.
Курсор передаётся параметром, а не адресом нового HTTP-запроса. Они не
выполняют записи, не создают переводов и не запускают фоновые таймеры.

**EN.** For a single page, use the existing raw method
(`client.list_invoices(...)`). The opt-in multi-page helpers call the same
authenticated GET endpoint with fixed filters and an opaque cursor argument,
never interpreted as a destination URL. They issue no writes, transfers,
polling loops in the background or timers.

## 2. Примеры / Examples

```python
from xrocket_pay.pagination import (
    iter_pages, async_iter_pages, collect_items, async_collect_items,
    PaginationError, PaginationLimitError,
)

# Supply an existing open XRocketPay client / Открытый XRocketPay.
def invoice_pages(client):
    for page in iter_pages(client, "list_invoices", status="paid",
                           limit=50, max_pages=10):
        print(len(page.items))
        # Persist records and the checkpoint only after processing all rows.
        # Записывайте курсор только после обработки всей страницы.

def collect_payments(client, invoice_id):
    return collect_items(client, "list_invoice_payments", invoice_id=invoice_id,
                         max_pages=20, max_items=1000)

# Supply an existing AsyncXRocketPay / Открытый AsyncXRocketPay.
async def async_invoice_pages(client):
    async for page in async_iter_pages(client, "list_invoices", status="paid",
                                      limit=50, max_pages=10):
        print(len(page.items))

async def async_collect_payments(client, invoice_id):
    try:
        return await async_collect_items(
            client, "list_invoice_payments", invoice_id=invoice_id,
            max_pages=20, max_items=1000,
        )
    except PaginationLimitError:
        # Continuation or a page exceeded the budget / Лимит исчерпан.
        raise
    except PaginationError:
        # Invalid or contradictory data / Некорректный ответ.
        raise
```

**RU.** Итераторы `iter_pages` / `async_iter_pages` возвращают
`CursorPage(items, next_cursor, total)`: items — кортеж исходных словарей
записей. Помощники `collect_items` / `async_collect_items` возвращают один
список только после успешного исчерпания итератора. Фильтры — именованные
аргументы Python обычного list-метода; они копируются уже при создании
итератора, до первого чтения (запросов в этот момент ещё нет). К ним добавляются `cursor=None`, `limit=100`, `max_pages=20`,
`max_items=2000`. Все три числовых ограничения должны быть положительными
целыми. Запрос использует меньшую из заданного limit и оставшегося
числа записей до max_items (не выше 1000). Если max_items ровно исчерпан,
но остался курсор и max_pages ещё позволяет запрос, выполняется один
контрольный GET с limit=1. Только пустая конечная страница завершит обход.
Лишняя запись или ещё один курсор в контрольном ответе дают ошибку лимита;
общий бюджет записей не превышается, лишние записи не выдаются. Неподдерживаемые фильтры отвергает исходный
метод. Сохранившийся курсор можно передать для продолжения **того же**
метода, приложения, окружения и фильтров. Счётчики ограничений начинаются
заново при явном продолжении, прежний курсор не меняет запрос.

**EN.** `iter_pages` / `async_iter_pages` yield
`CursorPage(items, next_cursor, total)`; items is a tuple of unchanged record
dictionaries. `collect_items` / `async_collect_items` return one list only
after successful exhaustion. Pass the original list method's Python keyword
filters, which are copied when constructing the iterator, before the first
read (no I/O on construction), plus `cursor=None`, `limit=100`,
`max_pages=20`, `max_items=2000`. All three numeric bounds must be positive
integers. Each request uses the lesser of the requested limit and the
remaining item budget (at most 1000). At exactly max_items with a continuation
cursor and page budget remaining, one probing GET with limit=1 is allowed.
Only an empty terminal page completes traversal; an extra record or extra
continuation raises a limit error without yielding over-budget records. Unknown filters are
rejected by the raw method. A saved cursor may resume **the same** method,
app, environment and filters. An explicit resume resets budget counters;
do not reuse cursors for another query or owner.

## 3. Ошибки, неполнота и данные / Errors, partial results and data

**RU.** Только явно возвращённый `pagination.next: null` означает заявленный
поставщиком конец списка. Пустая страница с новым курсором не завершает
обход. Все методы, кроме платежей конкретного счёта, должны возвращать
целое неотрицательное `pagination.total`; у списка платежей оно необязательно.
Число JSON вроде 1.0 нормализуется в int только при целом неотрицательном
значении не выше 2⁵³−1; bool, дроби и некорректные типы отклоняются.
При обходе от начала конечная страница, чей total больше числа наблюдённых
записей, считается противоречивой (при продолжении с известного курсора
total может охватывать всю историю). Неверные записи/формат, повтор
курсора и противоречивые данные дают `PaginationError`, превышение
заданных границ — `PaginationLimitError`. Исходные HTTP/API ошибки
передаются вызывающему. Нельзя подавлять эти ошибки и выдавать частичную
выборку за полную. Итератор может уже вернуть страницы до ошибки; при
ручной остановке ненулевой next_cursor означает возможное продолжение.
Ни один новый запрос не стартует после остановки итерации.

**EN.** Only explicit `pagination.next: null` denotes the provider's end of
the traversal. An empty page with a new cursor does not end it. All list
methods except invoice payments require a nonnegative integer
`pagination.total`; that field is optional for invoice payments. Integral
JSON floats such as 1.0 are normalized to int only within the nonnegative
safe integer range (up to 2⁵³−1); booleans, fractions and invalid types fail.
A terminal page's total greater than the number of records observed from
the beginning is treated as inconsistent (a resumed traversal may see
only part of the full total). Invalid records/shape, repeated cursors and
contradictory data raise `PaginationError`; exceeded bounds raise
`PaginationLimitError`. Original HTTP/API failures propagate. Never
suppress these errors and treat partial results as complete. An iterator
can have yielded pages before an error; if stopped early, a non-null
next_cursor indicates possible continuation. No request starts after
iteration stops.

**RU.** Ни полный обход, ни совпадение счётчиков не являются единым атомарным
снимком данных. Обновления между страницами могут приводить к дубликатам
или пробелам. Одинаковые записи, в том числе с совпадающими ID, намеренно
не удаляются. Отсутствие ID не доказывает отсутствия платежа. Для выдачи
услуги подтвердите конкретный платёж/заказ, проверяйте повторную доставку
и ведите идемпотентный учёт в своей БД. SDK не хранит курсоры и бизнес-статусы
между рестартами. `repr(page)` / `str(page)` выводят лишь число записей,
наличие курсора и total. Не публикуйте данные page.items, page.next_cursor
или результат collect_items и обычной сериализации: там могут быть
личные сведения.

**EN.** Exhaustion and matching counters do not establish an atomic snapshot.
Updates between pages may introduce duplicates or gaps. Identical records
or identical IDs are deliberately not deduplicated. Absence of an ID is not
proof that a payment did not occur. Verify the particular order/payment,
handle repeat delivery and persist idempotent accounting in your own DB.
The SDK does not retain cursors or business states across process restarts.
`repr(page)` and `str(page)` show only a row count, cursor presence and total.
Do not publish page.items, page.next_cursor, collect_items results or ordinary
serialization because these can contain private information.

## 4. Разрешённые методы / Supported methods

`list_invoices`,
`list_invoice_payments`,
`list_cheques` (deprecated Current endpoint / устаревший метод Current),
`list_personal_cheques`,
`list_multi_cheques`,
`list_payouts`,
`list_withdrawals`,
`list_swaps`.

```python
from xrocket_pay.pagination import PAGINATED_ENDPOINTS

assert len(PAGINATED_ENDPOINTS) == 8
print(sorted(PAGINATED_ENDPOINTS))
```

Only these documented cursor GET operations are supported; non-cursor methods
(e.g. `list_currencies`) remain ordinary one-shot calls. /
Поддерживаются только указанные GET с курсором; методы без курсора
(например `list_currencies`) остаются обычными одностраничными вызовами.

**Sources / Источники:** [Current REST API](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api),
[bundled endpoint manifest](../src/xrocket_pay/endpoint_manifest.json).
