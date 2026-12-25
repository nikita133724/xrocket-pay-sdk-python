# xRocket Pay SDK (Python)

Независимый лёгкий клиент для xRocket **Current Pay API v1.0.0**. / An independent, lightweight client for the current xRocket Pay API v1.0.0.
Python 3.11+, HTTPX. No official affiliation with xRocket. / Неофициальная библиотека.

Полный набор из 42 документированных REST-операций Pay Current, синхронные и асинхронные клиенты, безопасные проверки и опциональные помощники. SDK не хранит данные клиентов и не совершает фоновых действий с деньгами. / The SDK exposes all 42 documented Current Pay REST operations, matching synchronous and asynchronous clients, and opt-in validation helpers. It never maintains customer state or moves funds in the background.

[Changelog / История изменений](CHANGELOG.md) · [Security / Безопасность](SECURITY.md) · [PyPI](https://pypi.org/project/xrocket-pay-sdk/)

## Установка / Installation

SDK опубликован на [PyPI](https://pypi.org/project/xrocket-pay-sdk/0.4.0/). Обычная установка через pip — рекомендуемый способ. / The package is available on PyPI; use pip for the stable release.

```bash
pip install xrocket-pay-sdk==0.4.0
# latest published release / последняя опубликованная версия
pip install --upgrade xrocket-pay-sdk
```

Альтернативно из GitHub или для разработки / Alternatively, install a tagged source or develop locally:

```bash
# проверенный тег / verified release tag
python -m pip install git+https://github.com/nikita133724/xrocket-pay-sdk-python.git@v0.4.0

# после клонирования исходников / from local source
python -m pip install .
# для разработки / for development
python -m pip install -e '.[dev]'
# optional isolated TRON testnet lab only / только для лаборатории вывода
# python -m pip install -e '.[dev,testnet]'
python -m pytest
```

Current API, not the old Legacy API. Exchange trading API is a separate API and is not included. The default environment is testnet; use `environment="production"` **only** when integrating a real application.

## CLI-справка / Local CLI reference

After installation / После установки:

```bash
xrocket-pay --help
python -m xrocket_pay --help
xrocket-pay list
xrocket-pay describe create_invoice
xrocket-pay manifest
```

The CLI describes documented methods and helper modules locally. It does not read tokens, start network requests or move funds. / CLI — локальная справка; доступ к API и секретам не нужен. See [CLI guide](docs/cli.md), [AI-readable reference](llms.txt) and [AI integration guide](docs/ai-integration.md).

## Быстрый старт / Quick start

Public methods need no token. / Публичные методы не требуют токена.

```python
from xrocket_pay import XRocketPay

with XRocketPay() as pay:
    print(pay.health())
    currencies = pay.list_currencies()
```

Authenticated calls use an application Bearer token. Never hard-code it. / Ключ приложения берите из переменных окружения, не храните в коде.

```python
import os
from xrocket_pay import XRocketPay

with XRocketPay(os.environ["XROCKET_PAY_TOKEN"], environment="testnet") as pay:
    balances = pay.get_balances()
```

You may also pass credentials from your own application's configuration. No particular environment variable name or Telegram ID is required by the core SDK; it does not read .env files on import. See [client configuration / Конфигурация](docs/config.md). Testnet fixture settings are separate.

The async client has the same method names. / Асинхронный клиент использует те же имена методов.

```python
import asyncio
from xrocket_pay import AsyncXRocketPay

async def main():
    async with AsyncXRocketPay(environment="testnet") as pay:
        print(await pay.health())

asyncio.run(main())
```

## Функциональность / Coverage

- App information, health, balances, currencies and exchange rates.
- Invoices: create, list, get, delete, payment records, payment address.
- Personal, multi- and deprecated Current cheques: create, list, get, update, delete.
- Payouts and mass payouts: create, list, get.
- Withdrawals: create, list, get, quotas, withdrawal links.
- Swaps: assets, route parameters, quotes, create, list and get.
- Authenticated webhook signature verification and delivery ID extraction.

The API methods use the official JSON field names for request bodies (camelCase); list and lookup methods map Python keyword arguments to the official query parameters. Returned JSON is not wrapped into invented status objects.

Для денежных сумм используйте строки либо `decimal.Decimal`, а не числа с плавающей точкой. The transport serializes Decimal to exact strings; avoid floating-point amounts. Responses preserve decimal strings and unknown fields. Always check resource status: a successful HTTP request does not prove a payout or withdrawal has settled.

## Рубли и криптовалютные счета / Fiat-priced crypto invoices

Use `FiatPricer` or `AsyncFiatPricer` with the **same long-lived client**. / Переиспользуйте один клиент и один кеш курсов.

```python
from xrocket_pay import XRocketPay, FiatPricer

with XRocketPay(environment="testnet") as client:
    pricer = FiatPricer(client, ttl_seconds=60, margin_percent="0.5")
    quote = pricer.quote("100", fiat="RUB", asset="USDT", places=6)
    body = quote.invoice_body(client_invoice_id="your-order-id")
    # Explicitly call authenticated client.create_invoice(body) when intended.
    # Создание счёта — только явным вызовом.
```

[Pricing helper, caching, rounding and examples / Курсы, кеш, округление](docs/pricing.md).
The default 0.5% rate uplift benefits the payer. It does not change directly supplied crypto payments.

## Оплата на адрес блокчейна / On-chain invoice payment

The API can issue a payment address for a specific invoice and supported network. / Это адрес оплаты конкретного счёта, а не произвольный постоянный кошелёк приложения.

See [payment address example / Пример получения адреса](docs/payment_address.md). Choose the currency on the invoice; use the network identifier returned by `list_currencies()`. The response contains the actual currency, network, address, expiry and optional minimum.

For a website service order with a fixed price, use the [fixed-price address checkout / checkout с фиксированной суммой](docs/checkout.md). It returns the amount, address, asset, network and expiry to display; verify the settled invoice and payment records on your server before granting the service. It never silently raises a price to match a network minimum. See [invoice payment options / один счёт, два способа оплаты](docs/invoice_options.md) for attaching an address to an existing invoice and a validated xRocket link.

The pricing helper also supports explicit fee handling; see [pricing](docs/pricing.md). Never assume a fixed fee applies to all applications.

## Вывод и идентификаторы / Withdrawal and merchant IDs

See [withdrawal preflight / Проверка вывода](docs/withdrawals.md) for read-only quotes of supported network, minimum amount, fee, precision and available balance before a separately authorized withdrawal.

See [merchant operation IDs / Идентификаторы операций](docs/identifiers.md) for deterministic namespace-based client IDs and official ID-field mapping. Persist operation intent and provider resource ID in your application, not in the SDK.

For optional cursor traversal, see [pagination helpers](docs/pagination.md). For safe technical diagnostics see [logging](docs/logging.md). For signed webhook metadata and delivery recovery see [webhook guide](docs/webhooks.md).

The SDK has no background tasks, permanent database, restart recovery, automatic payouts or refunds. The developer controls scheduling and durable business state. Safe read retries are bounded; money-moving writes are not replayed automatically.

## Дополнительные API-помощники / API-derived helpers

- [Mass payout preflight / Подготовка массовых выплат](docs/payouts.md): exact amounts, available balance and input/result reconciliation without sending a payout.
- [Swap quote / Расчёт обмена](docs/swaps.md): current route and estimate, explicit exact-in/out request preparation and bounded lookup. An estimate does not reserve the price.
- [Invoice payment summary / Сведения о платежах](docs/invoice_summary.md): report confirmed amounts by currency and observed payment states, without deciding service fulfillment.

## Telegram: готовые карточки / Optional message cards

Use the nine formatting helpers in `xrocket_pay.telegram` to obtain HTML text and optional inline keyboard JSON, without starting a bot or sending a message. The API client does not require Telegram.

```python
from xrocket_pay.telegram import invoice_message
# invoice = existing authenticated API result
# card = invoice_message(invoice, language="ru", environment="testnet")
# Your Telegram framework sends **card to your verified recipient.
```

The developer may use the returned DTO to construct completely custom cards instead. / Разработчик вправе использовать собственный текст и кнопки. [Telegram examples / Примеры](docs/telegram.md).

## Безопасность / Safety

The published wheel contains only SDK package files and metadata; synthetic tests and optional testnet tools are separate source-level materials, not installed functionality. / В установленной библиотеке нет тестовых стендов, аккаунтов или ключей; исходники содержат только отдельные обезличенные материалы для воспроизводимости. See [post-publication verification](docs/test_report.md) and [private vulnerability reporting](SECURITY.md).

- Default to the sandbox. Never reuse the production token in testnet or the reverse.
- Do not commit `.env*`, tokens, each user's financial data, or testnet replies containing secrets.
- No automatic retries of state-changing calls. Retry of safe reads is bounded. An ambiguous timeout is not proof of failure; reconcile the original operation by its stable client ID and check the status before deciding whether to resend.
- Use explicit client operation IDs where supported. Do not generate a different operation ID merely to retry a payment. Use a unique ID per intended operation.
- Do not assume a created object is settled. Handle pending, finished, failed and future statuses according to the response and webhook.
- Responses are read with a configurable size limit and identity compression policy. Never enable verbose HTTP logging or traceback-local dumps with real credentials.
- Real withdrawals and payouts can be irreversible. Validate recipient, asset, amount and network at the application boundary. Check withdrawal quotas and precision: the service can truncate extra decimal places. Compare the returned amount/status; quoted fees are not a guaranteed server-side fee cap.
- Verify webhooks before processing raw request content. Use a distinct webhook token and persist app-scoped delivery IDs atomically before acknowledgment. An in-memory set is not durable deduplication.

See [production integration checklist / интеграция в production](docs/production.md), [release checklist](docs/release.md) and [testnet instructions / тестнет](docs/testnet.md). A separate Telegram bot is not required for SDK tests. Human confirmation and an owned sandbox account may be needed for redemption, invoice payment or on-chain withdrawal scenarios.

## Документация / References

Official sources, checked 2026-12-25:
- https://docs.xrocket.exchange/api/pay/reference/pay-rest-api
- https://docs.xrocket.exchange/api/pay/webhooks
- https://docs.xrocket.exchange/api/pay/webhooks/signature
- https://pay.api.testnet.xrocket.exchange/api/docs-json

This project is distributed under the MIT license. It is not affiliated with or endorsed by xRocket. No production service is modified or operated by this package's test suite.
