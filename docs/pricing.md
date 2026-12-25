# Crypto invoices from a fiat price / Счёт в крипте для цены в фиате

## 1. Как рассчитывается цена / How pricing works

**RU.** Услуга стоит 100 ₽, а клиент платит USDT. Наличие фиатного `priceCurrency`
и криптовалютных `payCurrencies`/`payoutCurrency` в схеме API не гарантирует
поддержку любой комбинации вашим приложением. Помощник предлагает другой
путь: получить публичный курс → рассчитать фиксированную сумму в крипте →
подготовить обычный счёт в одной выбранной криптовалюте. Он не выставляет счёт,
не обменивает валюты и ничего не списывает. Для цены, сразу заданной в крипте,
этот модуль необязателен. Валюту и допустимую точность выбирает разработчик.

**EN.** A service costs 100 RUB and the buyer pays in USDT. The invoice DTO permits
fiat/crypto price currencies and crypto payment/payout currencies, but that
does not guarantee permission for a particular combination in your app.
The helper reads a public rate, calculates a fixed crypto amount, and prepares
a crypto-only invoice body. It does not create an invoice, exchange assets or
move funds. A crypto-priced shop can use the raw invoice API directly. Choose
the permitted asset, precision and minimum amount for your use case.

`GET /api/v1/rates?base=RUB&assets=USDT` returns the rate in RUB per one USDT
(фиат за одну монету). For an illustrative rate of 80 RUB/USDT:

```python
from decimal import Decimal
from xrocket_pay.pricing import calculate_fiat_quote

# Pure example / Чистый расчёт без сети.
q = calculate_fiat_quote("100", fiat="RUB", asset="USDT",
                         fiat_per_asset="80", margin_percent="0.5", places=6)
assert q.effective_rate == Decimal("80.4")
assert q.crypto_amount == Decimal("1.243781")
body = q.invoice_body(client_invoice_id="order-571")
assert body == {
    "priceAmount": "1.243781", "priceCurrency": "USDT",
    "payoutCurrency": "USDT", "payCurrencies": ["USDT"],
    "clientInvoiceId": "order-571",
}
```

**RU.** Поправка `margin_percent="0.5"` означает повышение курса на 0,5% в пользу
покупателя: `80 × 1.005 = 80.4`, `100 / 80.4 = 1.243781… USDT`. Без поправки
было бы 1.25 USDT. Это не дополнительная комиссия и не обещание рыночного
курса исполнения. Для нулевой поправки задайте `margin_percent="0"`. Денежные
входы: десятичные строки, целые числа или `Decimal`, не binary float. Без
`places` допускается только точный конечный десятичный результат; в иных
случаях — `ValueError`. При `places=0..64` сумма округляется вниз в пользу
клиента. Нулевая итоговая цена отклоняется. Это диапазон SDK, а не заявление
о точности всех монет. Результат `FiatQuote` содержит `fiat`, `asset`,
`fiat_amount`, `market_rate`, `margin_percent`, `effective_rate`,
`crypto_amount`, `places`, `rounded_down`, `rate_received_at`. Последнее поле
указывает локальное UTC-время получения ответа, а не биржевой тик; у чистого
расчёта оно `None`.

**EN.** The 0.5% rate uplift is customer-favourable: an example 80 RUB/USDT
becomes 80.4, and 100 RUB costs 1.243781 USDT with six chosen decimals, rather
than 1.25 without the adjustment. It is not a surcharge or an executable rate
guarantee. Set `margin_percent="0"` for no adjustment. Use decimal strings,
integers or Decimal for amounts, never binary floats. With `places=None` only
exact terminating results are accepted; otherwise the helper raises
`ValueError`. Explicit `places=0..64` opts into floor rounding; a zero payment
is rejected. This range describes the helper, not actual asset precision.
`FiatQuote` exposes the fiat and asset codes, original fiat amount, market and
effective rates, margin, crypto amount, requested places, `rounded_down` and
`rate_received_at`. The latter is local UTC response receipt time rather than
a market tick; it is None for pure calculations.

## 2. Клиенты и кэш / Clients and cache

```python
from xrocket_pay import XRocketPay, AsyncXRocketPay
from xrocket_pay.pricing import FiatPricer, AsyncFiatPricer

# Supply an existing open testnet/production client.
# Передайте открытый клиент своего окружения.
def sync_pricer(client: XRocketPay):
    return FiatPricer(client, ttl_seconds=60, margin_percent="0.5", max_pairs=128)

def quote_body(pricer: FiatPricer):
    q = pricer.quote("100", fiat="RUB", asset="USDT", places=6)
    return q.invoice_body(client_invoice_id="order-571")

def async_pricer(client: AsyncXRocketPay):
    return AsyncFiatPricer(client, ttl_seconds=60, margin_percent="0.5")

async def async_quote_body(pricer: AsyncFiatPricer):
    await pricer.refresh(fiat="RUB", asset="USDT")  # Optional / Необязательно.
    q = await pricer.quote("100", fiat="RUB", asset="USDT", places=6)
    return q.invoice_body(client_invoice_id="order-572")
```

**RU.** Храните один экземпляр pricer на используемый клиент в приложении,
для async — в одном event loop. Каждый экземпляр хранит свой LRU-кэш пар
(по умолчанию 128 пар) с монотонным TTL 60 секунд от получения ответа.
Кэшируется курс, а не сумма заказа; цены пересчитываются отдельно. Testnet и
production должны использовать отдельные клиенты и экземпляры pricer. TTL=0
отключает кэш между вызовами. Одновременные обновления одной пары используют
одно сетевое чтение; другие пары независимы. Не выдаются истёкшие записи после
сбоя. Отсутствующий, повторный, неположительный или некорректный курс вызывает
`RateUnavailable`; исходные HTTP/API ошибки передаются приложению.
`refresh(fiat=..., asset=...)` принудительно обновляет одну пару, возвращает курс;
`quote(..., force_refresh=True)` обходит TTL. Нет фоновых таймеров. При
необходимости приложение вызывает refresh собственным планировщиком,
останавливает его при завершении и соблюдает ограничения API/`Retry-After`.
Публичный `get_rates` не передаёт Bearer ключ даже с авторизованным клиентом.

**EN.** Reuse one pricer instance per reusable client; keep an async pricer
within one event loop. Each instance has its own bounded LRU rate cache
(default 128 pairs), with monotonic TTL (60 seconds by default) from response
receipt, not a quote age guarantee for an exchange tick. Only rates are
cached: each order amount is recalculated. Do not mix testnet and production
clients or caches. TTL=0 disables reuse between calculations. Concurrent
refreshes for the same pair share one lookup; other pairs remain independent.
Expired entries are never used after a failed refresh. An absent, duplicate,
nonpositive or malformed rate raises `RateUnavailable`; underlying HTTP/API
errors propagate. `refresh(fiat=..., asset=...)` forces a rate lookup;
`quote(..., force_refresh=True)` bypasses TTL. The helper has no periodic
task. If needed, schedule refresh in the app, stop it on shutdown and
respect rate limits/`Retry-After`. The public rates request never sends the
Bearer token even when using an authenticated client.

## 3. Комиссия получения / Receiving fee

**RU.** Поправка к курсу и комиссия за приём оплаты — разные вещи.
`GET /api/v1/app-info` возвращает `feePercents` текущего приложения.
Фиксированная комиссия 1,5%, 3% и т.п. не предполагается. Это авторизованное
чтение; обычный `quote()` его не делает. Есть две явные политики:
- `merchant_absorbs`: клиент оплачивает исходную криптоцену, продавец принимает
  удержание.
- `preserve_net`: клиентская сумма увеличивается, чтобы сохранить расчётную
  чистую сумму продавца. Покажите изменённую цену до выставления счёта.

**EN.** Receiving fees are independent of rate adjustment. The authenticated
`GET /api/v1/app-info` returns `feePercents` for the actual app, not an assumed
constant. A normal public `quote()` does not read or apply this fee. Choose
one explicit policy:
- `merchant_absorbs`: keep the payer's nominal crypto price; merchant absorbs
  the estimated deduction.
- `preserve_net`: increase the payable amount so the calculation preserves a
  desired net receipt; clearly disclose that higher payment before invoicing.

```python
from decimal import Decimal
from xrocket_pay.pricing import calculate_fee_quote

# Illustrative percentage, not an actual app fee / Пример, не актуальная комиссия.
absorbed = calculate_fee_quote("0.1", asset="USDT", fee_percent="1.5",
                               mode="merchant_absorbs")
assert absorbed.gross_amount == Decimal("0.1")
assert absorbed.estimated_fee == Decimal("0.0015")
assert absorbed.estimated_net == Decimal("0.0985")

preserved = calculate_fee_quote("0.1", asset="USDT", fee_percent="1.5",
                                mode="preserve_net", places=6)
assert preserved.gross_amount == Decimal("0.101523")
assert preserved.estimated_net >= Decimal("0.1")
```

```python
# Use pricers bound to authenticated clients / Авторизованные клиенты.
def quote_with_actual_fee(pricer):
    q = pricer.quote_with_fee("100", fiat="RUB", asset="USDT", places=6,
                              margin_percent="0.5", fee_mode="merchant_absorbs")
    return q.invoice_body(client_invoice_id="order-574")

async def async_quote_with_actual_fee(pricer):
    q = await pricer.quote_with_fee("100", fiat="RUB", asset="USDT", places=6,
                                    fee_mode="preserve_net", force_fee_refresh=True)
    return q.invoice_body(client_invoice_id="order-575")
```

**RU.** Комиссия должна быть в диапазоне `[0,100)` процентов. Помощник
`calculate_fee_quote(amount, asset=..., fee_percent=..., mode=..., places=...)`
принимает заранее заданную точную криптоцену или `FiatQuote` (в последнем
случае asset можно не передавать). `quote_with_fee` сначала рассчитывает
криптоцену с выбранным округлением и поправкой к курсу, затем применяет
комиссионную политику к этой цене. При `merchant_absorbs` точность не должна
менять сумму; при `preserve_net` сумма `base/(1-fee_percent/100)` округляется
вверх, только если заданы places; иначе допустим точный конечный десятичный
результат. `estimated_fee`, `estimated_net` и `fee_received_at` — это
оценки/локальные сведения, а не подтверждение платежа. Фактические сетевые
сборы, конвертация и округление могут отличаться. Для реального учёта нужна
подтверждённая сумма `receiveAmount`.

**EN.** Fee percentages must be in `[0,100)`. `calculate_fee_quote` accepts
an exact crypto amount plus asset, or a `FiatQuote` (which already determines
the asset). `quote_with_fee` first calculates the nominal crypto amount
including the selected rate adjustment and rounding, then applies the
fee policy to that amount. Merchant-absorbs never changes the nominal
payment for rounding. Preserve-net divides by `1 - fee_percent/100` and,
if places is specified, rounds upward; without places it requires an exact
terminating result. `estimated_fee` and `estimated_net` are calculation
estimates; `fee_received_at` is local response timing. Processor rounding,
network costs and conversion may differ. Reconcile actual confirmed
`receiveAmount`; do not book an estimated net as a received payment.

**RU.** У каждого pricer отдельный кэш комиссии на приложение:
`fee_ttl_seconds=300` (0 — отключить). `get_fee_percent(force_refresh=True)`
или `quote_with_fee(..., force_fee_refresh=True)` обновляют комиссию,
`force_refresh=True` обновляет курс. Одновременные чтения комиссии объединяются.
Испорченный/отсутствующий `feePercents` вызывает `FeeUnavailable`, при сбое не
применяется старое значение или придуманный процент. Для новой пары ключа и
окружения создайте новый pricer.

**EN.** Each pricer has a separate app fee cache: `fee_ttl_seconds=300`
(default; zero disables reuse). `get_fee_percent(force_refresh=True)` or
`quote_with_fee(..., force_fee_refresh=True)` refreshes the fee; `force_refresh=True`
refreshes the rate. Concurrent fee lookups coalesce. Missing or invalid
`feePercents` raises `FeeUnavailable`, with no stale or hard-coded fallback.
Create a new pricer if you replace the app credentials or environment.

## 4. Передача в оплату / Submission and accounting

**RU.** Для реального счёта после согласия покупателя сохраните цену, курс,
комиссионную политику, итоговую сумму, окружение и уникальный
`clientInvoiceId` на заказ в БД. Лишь затем явно вызовите
`client.create_invoice(body)` либо `await client.create_invoice(body)`
на авторизованном клиенте того же приложения и окружения. Получив тайм-аут
или неопределённый ответ, ищите прежний счёт методом `get_invoice(client_invoice_id=...)`;
не меняйте сумму/ID и не повторяйте создание вслепую. Данные калькуляции
не доказывают оплату; её проверяет приложение по подтверждённым данным API.
SDK не хранит реестр заказов и не меняет ранее выданный счёт при обновлении курса.

**EN.** Once the buyer accepts the price, persist the exact invoice intent:
rate, fee policy, amount, environment and unique client invoice ID per order.
Only then explicitly submit the body to authenticated
`client.create_invoice(body)` (or its async equivalent) in the same app and
environment. After a timeout or unknown outcome, reconcile the original ID
with `get_invoice(client_invoice_id=...)`; never create a new invoice blindly
with a recalculated price or different ID. A quote is not evidence that an
invoice is paid. The merchant owns durable records and payment verification;
refreshing market rates never changes previously issued invoices.

**Sources / Источники:** [Current REST API](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api),
[invoice events](https://docs.xrocket.exchange/api/pay/webhooks/invoice),
[bundled endpoint manifest](../src/xrocket_pay/endpoint_manifest.json).
