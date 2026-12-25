# Swap preview and reconciliation / Предварительная оценка обмена

## 1. Предварительный расчёт / Preview

**RU.** Помощник предварительно проверяет обмен одной валюты приложения на
другую, не создавая обмен. Укажите строго одну точную сторону: `amount`
(exact-in, сколько потратить) либо `receive_amount` (exact-out, сколько
получить). Можно использовать десятичную строку, целое число или Decimal,
но не float. Исходный и целевой активы должны отличаться.

**EN.** The helper validates a proposed app-balance asset conversion without
creating a swap. Specify exactly one side: `amount` (exact-in, what to spend)
or `receive_amount` (exact-out, what to receive). Use an exact decimal string,
integer or Decimal, not a binary float. Source and target must differ.

```python
from xrocket_pay.swaps import quote_swap, async_quote_swap

# Existing open client, read-only estimate / Открытый клиент, только оценка.
def preview_exact_in(client):
    return quote_swap(client, from_asset="USDT", to_asset="BTC", amount="100.25")

def preview_exact_out(client):
    return quote_swap(client, from_asset="USDT", to_asset="BTC",
                      receive_amount="0.00125")

async def async_preview_exact_in(client):
    return await async_quote_swap(client, from_asset="USDT", to_asset="BTC",
                                  amount="100.25")

def show_preview(q):
    print(q.from_amount, q.to_amount, q.rate)
    print(q.minimum, q.maximum, q.available, q.issues, q.ready)
```

**RU.** Для выбора пары в интерфейсе используйте существующие
`get_swap_assets_in(asset_out=...)` и `get_swap_assets_out(asset_in=...)`.
Помощник делает `get_swap_params(asset_in=..., asset_out=...)` для выбранной
пары, безопасную оценку `POST /api/v1/swap/estimate` и `get_balances()`.
POST оценки в данном API не создаёт обмен и не резервирует деньги.
При exact-in за пределами лимитов проверка остановится до запроса оценки.
Лимиты пары выражены в исходном активе даже для exact-out. Из баланса
учитывается `available`, а не общая сумма вместе с удержаниями. 
`SwapPreflightError` означает некорректные или противоречивые параметры/данные.
В валидной оценке могут быть `below_minimum`, `above_maximum`,
`balance_unavailable`, `insufficient_balance`. Они устанавливают ready=False.
Обычные сетевые/API ошибки передаются приложению.

**EN.** Discover UI pairs with the raw `get_swap_assets_in(asset_out=...)`
or `get_swap_assets_out(asset_in=...)` methods. The helper calls the exact
pair's `get_swap_params(asset_in=..., asset_out=...)`, the documented
non-mutating `POST /api/v1/swap/estimate` and `get_balances()`.
The estimate POST creates no swap and reserves no money. An exact-in request
outside route limits is rejected before the estimate call. Limits are
denominated in the source asset even for exact-out. Check the spendable
`available` balance, not total plus holds. Invalid or contradictory data
raises `SwapPreflightError`. Valid snapshots may have issues
`below_minimum`, `above_maximum`, `balance_unavailable`,
`insufficient_balance`, making ready false. Network/API errors propagate.

```python
from decimal import Decimal
from xrocket_pay.swaps import calculate_swap_quote

# Synthetic quantities/rate, not a market quote / Условная оценка без сети.
route = {"assetIn": {"code": "USDT"}, "assetOut": {"code": "BTC"},
         "params": {"minAmount": "10", "maxAmount": "500"}}
estimate = {"fromAsset": "USDT", "toAsset": "BTC", "fromAmount": "100",
            "toAmount": "0.00125", "rate": "0.0000125"}
balances = {"balances": [{"asset": "USDT", "available": "200"}]}
q = calculate_swap_quote(from_asset="USDT", to_asset="BTC", amount="100",
                         route=route, estimate=estimate, balances=balances)
assert q.ready and q.from_amount == Decimal("100")
assert q.to_amount == Decimal("0.00125")
assert q.quoted_at is None and q.environment is None
```

**RU.** `calculate_swap_quote` — чистый расчёт по ранее полученным данным.
`SwapQuote` хранит точную выбранную сторону, суммы ответа, курс, лимиты,
доступный баланс и причины неготовности. Для сетевого расчёта `quoted_at` —
UTC-время завершения локальных запросов, `environment` — окружение клиента;
для чистого расчёта оба поля None. Не пересчитывайте итоговые суммы API
умножением на округлённый отображаемый курс.

**EN.** `calculate_swap_quote` uses previously supplied responses with no I/O.
`SwapQuote` exposes the chosen exact side, returned amounts, rate, pair limits,
available balance and issues. An online preview contains local UTC completion
time `quoted_at` and the client's `environment`; both are None for pure
calculation. Do not replace quoted monetary totals by multiplying the
provider's rounded display rate.

## 2. Нет фиксации курса / No rate lock

**RU.** Оценка не фиксирует цену и не резервирует средства. Реальный обмен
снова рассчитывается по текущему курсу. В DTO создания нет поля максимального
расхода для exact-out, ограничения slippage или минимального результата для
exact-in; ответ оценки не содержит отдельной комиссии и срока фиксации.
Не считайте это нулевой комиссией. Гарантия возвратного `toAmount` относится
к уже принятому обмену, не предварительному расчёту; зачисление происходит
после `completed`. Перед отдельной отправкой покажите оператору точные
условия, ограничения цены и свежую оценку и получите согласие.

**EN.** A preview does not lock the price or reserve funds. The create call
recomputes at the current market rate. The request DTO has no documented
max-spend field for exact-out, slippage limit or minimum output for exact-in,
and the estimate response provides neither a separate fee breakdown nor
an expiry/lock time. This does not imply a zero fee. The guarantee for
returned `toAmount` refers to an accepted swap, not a preview; funds are
credited on `completed`. Show the authorized operator the exact intent,
price limitations and fresh estimate before obtaining separate approval.

```python
def build_approved_swap(preview, stored_order_id):
    # Application has confirmed a fresh estimate; this returns data only.
    # Приложение подтвердило свежую оценку; возвращаются только данные.
    return preview.swap_body(client_order_id=stored_order_id, confirm=True)
```

**RU.** `swap_body` отклоняет неготовую или неподтверждённую оценку и формирует
только выбранную точную сторону с устойчивым clientOrderId. Сохраните
уникальный ID и исходное намерение (режим, активы, сумма, согласие,
приложение и окружение) в собственной БД до отдельного явного
`client.create_swap(body)`. Сверяйте ответные фактические суммы, статусы и
ID. SDK не выполняет финансовые операции автоматически.

**EN.** `swap_body` rejects a non-ready or unconfirmed preview, builds only
the selected exact side and a stable client order ID. Persist the unique
ID and original intent (mode, assets, amount, approval, app, environment)
in your own database before a separate explicit `client.create_swap(body)`.
Reconcile actual amounts, statuses and IDs. The SDK performs no automatic
financial operations.

## 3. Сверка после неизвестного результата / Reconciliation after uncertainty

```python
from xrocket_pay.swaps import find_swap_by_client_id, async_find_swap_by_client_id

def lookup(client, stored_order_id):
    return find_swap_by_client_id(client, stored_order_id, max_pages=5, max_items=500)

async def async_lookup(client, stored_order_id):
    return await async_find_swap_by_client_id(
        client, stored_order_id, max_pages=5, max_items=500
    )

def show_lookup(result):
    if result.result == "found":
        print(result.record.status, result.record.terminal)
    else:
        print(result.result, result.reason)
```

**RU.** Current Pay не предоставляет прямой GET по clientOrderId для обмена:
`get_swap(swap_id)` принимает ID xRocket. Помощник ищет сохранённый ID
клиента ограниченным обходом `list_swaps`, не выполняя операций записи.
Сканирование возвращает:
- `found`: встретилась совпадающая запись; сверяйте её активы, выбранную
  точную сумму и ID с исходным намерением.
- `incomplete`: лимит обхода, противоречивые данные или неверная запись.
- `not_seen`: запись не встретилась. Даже полный обход не доказывает
  отсутствие операции; список может меняться.

**EN.** Current Pay has no direct swap GET by clientOrderId:
`get_swap(swap_id)` requires xRocket's provider ID. The bounded lookup scans
`list_swaps` for the persisted client ID with no writes:
- `found`: a matching observation was encountered; verify assets, the chosen
  exact amount, and IDs against the retained intent.
- `incomplete`: scan bounds, inconsistent response or invalid record.
- `not_seen`: no matching record was observed. Even a completed scan does
  not prove nonexistence; data may change.

**RU.** Авторизация, сеть и ошибки сервера передаются вызывающему приложению,
а не превращаются в not_seen. Отсутствие результата и тайм-аут не разрешают
повторно создавать обмен. Только `completed` и `cancelled` — конечные
состояния. `failed` означает ручное рассмотрение и не является конечным;
`pending`, `paused` и неизвестные статусы требуют дальнейшей сверки.
Webhook обменов использует общую настройку приложения, отдельного callback
API не предоставляет. Проверяйте подпись и идемпотентно учитывайте операции
в своей базе, в том числе после перезапуска.

**EN.** Authentication, transport and server errors propagate rather than
masquerading as not_seen. Missing observations or timeouts never authorize
blind replay. Only `completed` and `cancelled` are terminal. `failed`
means manual review and is not terminal; `pending`, `paused` and unknown
statuses require reconciliation. Swap events use application-level webhook
configuration, without a per-swap callback in the request API. Verify signatures
and maintain idempotent application accounting including recovery after restart.

**Sources / Источники:** [Current REST API](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api),
[swap estimate](https://docs.xrocket.exchange/api/pay/reference/http/swap-controller-estimate),
[swap status semantics](https://docs.xrocket.exchange/api/pay/webhooks/swap),
[bundled schema](../src/xrocket_pay/endpoint_manifest.json).
