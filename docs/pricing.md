# Crypto invoices from a fiat price / Счёт в крипте для цены в фиате

## Русский

Пример: услуга стоит **100 ₽**, клиент платит **USDT**. Не передавайте xRocket комбинацию «цена в RUB, валюта оплаты USDT» в расчёте на поддержку этой пары вашим приложением. В официальной схеме `priceCurrency` может быть фиатной или криптовалютой, а `payoutCurrency` и `payCurrencies` описывают криптовалюты. Это **не** гарантия, что конкретная комбинация разрешена. Для фиксированной цены в рублях этот SDK предлагает другой путь: публичный курс → расчёт суммы → обычный счёт целиком в выбранной криптовалюте. Продавец задаёт валюту и точность. Бот может вообще не использовать этот модуль и сразу выставлять цену в крипте.

```python
from xrocket_pay import XRocketPay
from xrocket_pay.pricing import FiatPricer

# Обычно один client и один pricer на всё время жизни приложения.
# Keep both for the lifetime of the app, not one instance per checkout.
with XRocketPay(environment="testnet") as client:
    pricer = FiatPricer(client, ttl_seconds=60, margin_percent="0.5")
    quote = pricer.quote("100", fiat="RUB", asset="USDT", places=6)
    body = quote.invoice_body(client_invoice_id="order-571")
    print(body["priceAmount"], body["priceCurrency"])
    # Pricing is public: nothing is created or paid here.
    # На этом этапе НИЧЕГО не создано и не оплачено.
```

Чтобы выставить счёт, вызывающий код **явно** передаёт `body` в аутентифицированный `client.create_invoice(body)` в **том же** окружении. Для бота допускается сразу построить `FiatPricer` поверх его обычного клиента: вызов `get_rates` публичный и не передаёт ключ. У `body` цена, разрешённая валюта оплаты и валюта получения совпадают: `priceCurrency="USDT"`, `payCurrencies=["USDT"]`, `payoutCurrency="USDT"`. Для BTC или TRX поменяйте `asset` и выберите подходящую точность. Генерируйте стабильный уникальный `client_invoice_id` **на заказ**, а не на каждый сетевой повтор. Сохраняйте итоговую сумму/курс заказа и не создавайте новый счёт по другому курсу только из-за тайм-аута.

**Направление курса.** У `GET /api/v1/rates?base=RUB&assets=USDT` ответом служит массив записей `{"currency":"USDT","rate":"…"}`. Значение здесь обозначает **рубли за одну USDT**, а не USDT за рубль. При условном курсе 80 ₽/USDT и надбавке к курсу 0,5% считаем `80 × 1.005 = 80.4`, затем `100 / 80.4 = 1.243781… USDT`. При точности 6 клиент платит 1.243781 USDT, а без запаса заплатил бы 1.25 USDT. Это **не** комиссия в пользу магазина и не рыночный курс, гарантированный к исполнению. `margin_percent="0"` отключает запас. В передаче денежных значений используйте десятичные строки, целые числа или `Decimal`, не `float`. У `places=None` только точные, конечные десятичные результаты допустимы; для бесконечной дроби получите явный `ValueError`. Задание `places=0..64` означает **округление суммы вниз в пользу клиента**, не выдуманное ограничение монеты. Если после округления остаётся ноль, счёт не предлагается.

**Кэш и ошибки.** По умолчанию успешно полученный курс пары переиспользуется 60 секунд (если запись не была вытеснена из кэша). Это TTL снимка ответа, а не гарантия возраста биржевого тика. Одинаковая пара в разных окружениях/экземплярах не делит кэш. Для каждой цены сумма пересчитывается заново; кэшируется только рыночный курс. TTL измеряется монотонными часами от получения ответа, кэш ограничен (`max_pairs=128` валютных пар по умолчанию). Истёкшие записи не выдаются при ошибках, прерванном обновлении, отсутствии пары/положительного курса или неверном ответе: отложите выставление счёта. Если ваша политика разрешает повтор безопасного чтения, соблюдайте `Retry-After` и не спамьте запросами. Успешная котировка не подтверждает оплату: статус счёта проверяется отдельно. `rate_received_at` у котировки содержит UTC-время **локального** получения ответа. У чистого расчёта оно `None`.

- `pricer.refresh(fiat="RUB", asset="USDT")` прогревает или принудительно обновляет одну пару и возвращает рыночный курс.
- `pricer.quote(..., force_refresh=True)` обновляет эту пару сразу. Одновременные запросы одной пары делят одно сетевое чтение. С `ttl_seconds=0` результат не сохраняется между расчётами.
- Периодического фонового потока/таймера в библиотеке нет. Если нужны плановые обновления, вызывайте `refresh` своим планировщиком. При обновлениях раньше TTL обычные заказы не запрашивают курс заново. При внешнем сбое библиотека не использует просроченную цену.
- На уровне бота задавайте разумный срок действия уже предложенной цены и сохраняйте выданный инвойс: изменение курса не изменяет ранее выписанный счёт.

## English

**Price a service at 100 RUB and issue a fixed crypto invoice**, without assuming xRocket supports RUB→USDT directly for your app. Native invoice `priceCurrency` can be fiat or crypto in the schema; this does not mean every combination of invoice price, accepted payment currencies and payout currency is supported. If your use case is a native fiat-priced invoice, consult xRocket's current restrictions and your app settings. The helper does not create that invoice, perform a swap, submit a withdrawal or pay anything. For crypto-only shops no helper is required.

The rate endpoint takes the fiat code as `base` and the crypto asset as `assets`: the asset's returned `rate` is fiat per one crypto unit. An illustrative 80 RUB/USDT becomes 80.4 after a customer-favourable **0.5% rate uplift**, reducing the amount owed at 100 RUB from 1.25 to 1.243781 USDT with six chosen decimals. It is not a surcharge or an executable exchange guarantee. Set `margin_percent="0"` for no adjustment. No implicit rounding takes place. Without `places`, only exact terminating results are accepted. Opt in to floor rounding with `places` (0–64); a zero payable amount is rejected. Choose supported asset precision and check minimums with the processor. No binary floats for money. The result exposes `market_rate`, `effective_rate`, `fiat_amount`, `crypto_amount`, `margin_percent`, `places`, `rounded_down` and `rate_received_at`. Only the latter is local fetch time, not the market tick time.

```python
from xrocket_pay import AsyncXRocketPay
from xrocket_pay.pricing import AsyncFiatPricer, calculate_fiat_quote

async def example():
    async with AsyncXRocketPay(environment="testnet") as client:
        pricer = AsyncFiatPricer(client, ttl_seconds=60)
        await pricer.refresh(fiat="RUB", asset="USDT")  # Optional warm-up.
        q = await pricer.quote("100", fiat="RUB", asset="USDT", places=6)
        body = q.invoice_body(client_invoice_id="order-572")
        # No write. To really create an invoice use an authenticated client
        # and explicitly call await client.create_invoice(body).
        return body

# Pure offline calculation, no HTTP / Чистый расчёт без сети:
q = calculate_fiat_quote("100", fiat="RUB", asset="USDT", fiat_per_asset="80",
                         margin_percent="0.5", places=6)
assert str(q.crypto_amount) == "1.243781"
```

Reuse one pricer **per client** (one event loop for the async version). Testnet and production must have separate clients and caches. Rates are cached by pair, not by order amount, using a monotonic TTL, default 60s; `ttl_seconds=0` disables reuse. Bounded LRU, default 128 pairs. Simultaneous refreshes for one pair share one HTTP request; other pairs remain independent. Expired rates are never used as a fallback. xRocket HTTP/transport errors propagate; `RateUnavailable` signals an absent, duplicate, non-positive or malformed asset rate. The default runs no background tasks. To prefetch regularly, schedule an explicit `refresh(...)` (or `await pricer.refresh(...)`) in the app, stopping it on shutdown and respecting `Retry-After`. An explicit `force_refresh=True` on a quote bypasses TTL without changing existing invoices. Persist the original price, quote, ID and amount for each order; applying a new market rate to the same payment because of a timeout is unsafe.

**Official references / Первоисточники:** [Rates](https://docs.xrocket.exchange/api/pay/reference/http/rate-controller-get-rates), [invoices](https://docs.xrocket.exchange/api/pay/reference/http/invoice-controller-create-invoice), [testnet OpenAPI specification](https://pay.api.testnet.xrocket.exchange/api/docs-json).

## Комиссия получения / Receiving fee

Комиссия приложения **не равна** поправке к курсу. SDK не предполагает универсальные 1,5%, 3% или любое другое фиксированное значение. В актуальном Pay API метод `GET /api/v1/app-info` возвращает `feePercents` для того приложения, чьим ключом выполнен запрос. Это приватный метод; `get_fee_percent()` требует аутентифицированного клиента. Публичный расчёт `quote()` по-прежнему не обращается к нему.

При условной цене 0,1 USDT и комиссии 1,5% есть два явных режима:

- `merchant_absorbs` — покупатель платит 0,1 USDT, ожидаемая комиссия 0,0015 USDT, ожидаемое поступление 0,0985 USDT. Цена клиента не меняется.
- `preserve_net` — продавец хочет получить ранее рассчитанные 0,1 USDT. Покупатель платит `0.1 / (1 - 0.015)`; при шести знаках округляем **вверх** до 0,101523 USDT. Это другая политика оплаты, которую следует явно показать покупателю до выставления счёта. Комиссия не переводится как отдельная операция.

```python
# Use an authenticated XRocketPay client for the selected environment.
from xrocket_pay.pricing import FiatPricer, calculate_fee_quote

p = FiatPricer(client, ttl_seconds=60, fee_ttl_seconds=300)
q = p.quote_with_fee("100", fiat="RUB", asset="USDT", places=6,
                     margin_percent="0.5", fee_mode="merchant_absorbs")
print(q.gross_amount, q.fee_percent, q.estimated_fee, q.estimated_net)
request = q.invoice_body(client_invoice_id="order-574")
# Nothing submitted here. Only explicit client.create_invoice(request) creates an invoice.

# A fixed crypto price requires no exchange-rate lookup:
fee = p.get_fee_percent()
direct = calculate_fee_quote("0.1", asset="USDT", fee_percent=fee,
                             mode="merchant_absorbs")
assert str(direct.gross_amount) == "0.1"
```

Комиссия берётся отдельно от курса (`fee_ttl_seconds=300` по умолчанию, ноль отключает сохранение; один кэш на клиент и приложение). `get_fee_percent(force_refresh=True)` или `quote_with_fee(..., force_fee_refresh=True)` принудительно обновляют комиссию. `force_refresh=True` обновляет именно курс. Истёкшие/сброшенные данные комиссии не используются в случае сетевой ошибки; отсутствие или недопустимое значение `feePercents` вызывает `FeeUnavailable`. Действительная комиссия лежит в диапазоне от 0 включительно до 100% исключительно. Приватный запрос выполняется только при явном использовании функции комиссии; фоновых задач нет. Синхронный и асинхронный клиенты объединяют одновременные запросы комиссии.

При расчёте `quote_with_fee` сначала применяется поправка к курсу и выбранное округление итоговой базовой цены в крипте, затем отдельная политика комиссии. `preserve_net` сохраняет именно эту уже рассчитанную сумму, а не неокруглённое отношение фиата к курсу. Сохраните параметры котировки и покажите клиенту окончательную цену. В чистом помощнике `calculate_fee_quote` числовые параметры комиссии и цены передаются как Decimal, десятичные строки или целые; бинарные float не принимаются. Указывать `places` требуется, если сумма оплаты не представима точной десятичной дробью. При `merchant_absorbs` явная точность не должна менять цену. При `preserve_net` округление вверх позволяет не занизить вычисленную чистую сумму, но не гарантирует фактическое поступление: обработка, дополнительные сетевые сборы, конвертация и округление на стороне xRocket могут отличаться. Для реального учёта берите подтверждённый `receiveAmount` оплаченного платежа, а не `estimated_net`.

**English.** The app's current invoice receiving fee is separate from the optional customer-friendly exchange-rate adjustment. The authenticated `GET /api/v1/app-info` reports `feePercents` for that app; use `get_fee_percent()` and never assume a fee fixed across all apps. Public-only `quote()` remains unchanged. `quote_with_fee(..., fee_mode="merchant_absorbs", places=6)` leaves the customer amount unchanged and estimates the deducted fee. `fee_mode="preserve_net"` grosses up the chosen nominal crypto amount by dividing it by `1 - fee_percent/100`; explicitly disclose the resulting higher payment to the buyer. Specify decimal places to round that payment upwards where necessary. Given a nominal 0.1 USDT and illustrative 1.5%, merchant-absorbs estimates net receipt of 0.0985 USDT. Preserve-net at six places asks the payer for 0.101523 USDT. Estimated net is exact arithmetic, not xRocket's actual rounded receipt or a promise of net earnings. Reconcile against a confirmed payment's `receiveAmount`. For an already crypto-denominated price, call `calculate_fee_quote("0.1", asset="USDT", fee_percent=fee, mode="merchant_absorbs")` instead.

The independent per-client app-fee cache has configurable `fee_ttl_seconds` (default 300s, 0 to disable reuse), separate from the public rate cache. Normal quotes never silently apply fees or call authenticated fee endpoints. Expired fees are not reused after a failed refresh, and no constant fallback is applied. Explicit invalid/unavailable fee values raise errors. Use the same app/client for quoting and invoice creation, recreate the pricer when replacing that client, and retain the original quote and invoice ID in your order record. The async variant mirrors the same methods:

```python
# With an authenticated AsyncXRocketPay client:
p = AsyncFiatPricer(async_client, fee_ttl_seconds=300)
q = await p.quote_with_fee("100", fiat="RUB", asset="USDT", places=6,
                           fee_mode="preserve_net")
body = q.invoice_body(client_invoice_id="example-1")
# No invoice submitted; explicitly call await async_client.create_invoice(body)
# only when the buyer accepts the resulting payment amount.
```

Official API references: [REST API](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api), [invoice events](https://docs.xrocket.exchange/api/pay/webhooks/invoice), [testnet OpenAPI](https://pay.api.testnet.xrocket.exchange/api/docs-json).
