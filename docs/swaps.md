# Swap preview and reconciliation / Предварительная оценка обмена

## Русский

SDK умеет предварительно проверить обмен одной монеты вашего приложения на другую. Помощник только запрашивает допустимые параметры пары, оценку обмена и доступный баланс. Он **не создаёт обмен**.

```python
from xrocket_pay.swaps import quote_swap

# exact-in: указываем, сколько хотим потратить.
preview = quote_swap(client, from_asset="USDT", to_asset="BTC", amount="100.25")
print(preview.from_amount, preview.to_amount, preview.rate)
print(preview.minimum, preview.maximum, preview.available, preview.issues)
```

Другой вариант — exact-out, когда нужно получить выбранную сумму:

```python
preview = quote_swap(client, from_asset="USDT", to_asset="BTC",
                     receive_amount="0.00125")
```

Укажите строго один из двух аргументов: `amount` или `receive_amount`. Для загруженных ранее ответов используйте чистую функцию `calculate_swap_quote(..., route=..., estimate=..., balances=...)`, а в асинхронном приложении — `await async_quote_swap(...)`.

Для отображения доступных направлений в интерфейсе используйте существующие низкоуровневые методы `get_swap_assets_in` и `get_swap_assets_out`. Самому расчёту достаточно точного `get_swap_params` для выбранной пары, без повторного запроса списков. Лимиты этой пары всегда выражены в исходной монете (`fromAsset`), в том числе для exact-out. Из баланса учитывается `available`, а не общая сумма вместе с удержаниями. Некорректный или противоречивый ответ вызывает `SwapPreflightError`. Для exact-in вне лимитов предварительная проверка остановится до запроса оценки. У допустимой оценки возможны `issues`: `below_minimum`, `above_maximum`, `balance_unavailable`, `insufficient_balance`. `ready` означает только успешную локальную проверку этого снимка.

**Оценка не фиксирует курс.** По документации xRocket метод `POST /api/v1/swap/estimate` не создаёт обмен и не резервирует деньги. Действительный обмен заново рассчитывается по текущему курсу. Поле `quoted_at` — время завершения локальных запросов, не гарантированный срок действия. SDK не вычисляет комиссию по выдуманным данным: ответ оценки содержит `fromAmount`, `toAmount` и `rate`, но не отдельную комиссию или срок фиксации курса. Не пересчитывайте серверные суммы по округлённому отображаемому курсу.

Если пользователь подтвердил конкретное намерение и ознакомился с этим ограничением, сохраните стабильный `clientOrderId` в собственной базе. `preview.swap_body(client_order_id=stored_order_id, confirm=True)` только создаёт структуру данных для низкоуровневого `create_swap`. Она включает одну точную сторону, но не выдуманные параметры slippage/лимита цены. В документации нет поля максимального расхода для exact-out или минимального результата для exact-in; предварительная оценка не может гарантировать эти пределы. Приложение само принимает решение о явном вызове `create_swap` и сверяет возвращённые суммы, статус, активы, ID. Только результат принятого обмена резервирует обещанный `toAmount`; деньги зачисляются после `completed`.

### Сверка после неизвестного результата

```python
from xrocket_pay.swaps import find_swap_by_client_id

result = find_swap_by_client_id(client, stored_order_id,
                                max_pages=5, max_items=500)
if result.result == "found":
    print(result.record.status, result.record.terminal)
    # Сопоставьте активы, точную выбранную сумму и ID с исходным заказом.
else:
    print(result.result, result.reason)
```

Для async используйте `async_find_swap_by_client_id`. В Current API прямого GET по `clientOrderId` для обмена нет: запрос `get_swap` принимает ID xRocket. По сохранённому ID клиента помощник ограниченно просматривает страницы `list_swaps`, не выполняя ни одной операции записи.

- `found`: найдено наблюдение совпадающей записи. Сверяйте его с сохранённым намерением.
- `incomplete`: лимит обхода, противоречивый ответ или некорректная запись.
- `not_seen`: идентификатор не встретился при просмотре доступных страниц; даже завершение списка не доказывает отсутствия операции (данные могут обновляться). Не повторяйте создание слепо.
- Ошибки авторизации/сети/сервера передаются вызывающему приложению, не маскируются как отсутствие обмена.

Обратите внимание: у обменов статус `failed` **не конечный**, он означает ручное рассмотрение. Конечные состояния — только `completed` и `cancelled`. `pending`, `paused`, `failed` и неизвестные будущие значения требуют дальнейшей сверки. Webhook обменов использует общую настройку приложения, отдельного callback для обмена API не предлагает.

## English

Use `quote_swap` or `async_quote_swap` to validate an exact-in or exact-out request against the pair-specific route limits, the official side-effect-free estimate POST and the available source-asset balance. `calculate_swap_quote` performs the same checks from supplied snapshots without I/O. Use the existing asset discovery methods for UI choices. Limits apply to the source asset, including exact-out. Monetary fields are exact Decimals; the provider's displayed rate is not multiplied to replace its quoted totals.

`SwapQuote.ready` indicates local snapshot checks only. The preview does not reserve price or funds; a create request recomputes quantities. There is no documented slippage cap, max-spend field, fee breakdown, estimate expiry or minimum-output field for exact-in. The optional helper `swap_body(client_order_id=..., confirm=True)` builds exactly the selected side and a validated stable ID. It does not execute a swap. Persist the intended operation and that ID before explicitly submitting through the normal API.

For reconciliation, `find_swap_by_client_id` and its async equivalent search the existing GET list under caller-supplied page/item bounds. A found observation is not permission to move funds. Missing or incomplete observations never authorize replay; transport failures are raised, not turned into "not found". `failed` is nonterminal manual review; only `completed` and `cancelled` are terminal. Unknown statuses are conservatively nonterminal.

Official documentation:

- [Estimate swap](https://docs.xrocket.exchange/api/pay/reference/http/swap-controller-estimate)
- [Get pair limits](https://docs.xrocket.exchange/api/pay/reference/http/swap-controller-get-params)
- [Create swap](https://docs.xrocket.exchange/api/pay/reference/http/swap-controller-create-swap)
- [Swap event and state semantics](https://docs.xrocket.exchange/api/pay/webhooks/swap)
