# Production integration / Интеграция в production

[Русский](#русский) · [English](#english) · [Example / Пример](#example)

[SDK on PyPI](https://pypi.org/project/xrocket-pay-sdk/0.4.2/) · Python 3.11+ · Current Pay API v1.0.0. This independent SDK is not affiliated with xRocket, and its tests do not guarantee that any given payment or network is available.

## Русский

### Граница ответственности

SDK предоставляет явные синхронные и асинхронные REST-вызовы, сериализацию, валидацию и диагностику, расчёты сумм, подготовку параметров, проверку подписи webhook, классификацию состояния, пагинацию и проверку полученных фактов. Он не ведёт вашу БД, не хранит клиентские балансы или заказы, не выдаёт услуги, не планирует автоматически уведомления, повторы, компенсации или переводы денег. Реальные записи в API происходят только при вызове соответствующего метода приложением. Владелец приложения отвечает за свои финансовые правила, выбор получателя, доступ к операциям, хранение и восстановление состояния.

### 1. Конфигурация и эксплуатация

- Установите опубликованный релиз; зафиксируйте проверенную версию для своего приложения, отдельно проверяйте обновления. Пакеты текущего релиза опубликованы в PyPI с provenance. Это подтверждает происхождение артефакта, но не гарантирует отсутствия дефектов.
- Разделите testnet/production, используйте отдельные приложения и секреты. По умолчанию клиент обращается к testnet; для production явно передавайте `environment="production"`. Загружайте Bearer-токен из вашей защищённой конфигурации, не из браузера/клиентского JS. SDK не ищет самостоятельно .env и не получает ключи из окружения: параметры передаёт вызывающий код. `ClientConfig` — необязательный контейнер настроек, не сервер секретов.
- Переиспользуйте один долгоживущий клиент в своём приложении, настройте timeout, ограничение размеров ответа и число повторов чтения; закрывайте клиент при остановке через контекстный менеджер или close/aclose. Синхронный клиент для синхронного приложения, AsyncXRocketPay для асинхронного. Импорт библиотеки не создаёт постоянного соединения или фоновых задач.
- Автоматический bounded retry применяется к чтению при определённых сетевых/временных ошибках. Записи SDK не повторяет автоматически. Если сервер указывает Retry-After сверх допустимого ожидания, обработайте ошибку по правилам приложения, соблюдая ограничения провайдера.
- Включайте [диагностику](logging.md) только в нужном logger; не записывайте реальные токены, заголовки, callback bodies и ссылки. При любых проблемах с утечкой см. [Security policy](../SECURITY.md).

### 2. Checkout / оплата услуги

- До первого запроса сохраните стабильный уникальный ID заказа, согласованную gross-сумму и валюту, выбранное окружение, предполагаемый net при необходимости и согласованные условия. `make_client_id` и другие helpers в [identifiers](identifiers.md) помогают подготовить корреляцию, но не заменяют уникальные ключи БД.
- Для одного заказа используйте один инвойс. Возможны официальная ссылка xRocket и адрес блокчейн-оплаты к этому же инвойсу. `invoice_payment_link` проверяет ссылку активного счёта; `attach_payment_address` — явная операция работы с существующим счётом. Не создавайте второй инвойс, чтобы предложить альтернативную оплату.
- Получайте допустимые сети из `list_currencies(kind="crypto")` или `get_checkout_networks`. При отображении адреса покажите точные currency/network/address, цену, актуальный minimum и срок действия из API. Минимум блокчейн-адреса может отличаться от суммы счёта.
- Для фиатной цены подготовьте расчёт через [pricing](pricing.md), зафиксируйте условия перед созданием счёта, отдельно сообщайте сумму пользователя и ожидаемую полученную сумму после комиссии. Комиссия внешнего кошелька/блокчейна может не быть известна xRocket Pay. Используйте Decimal или десятичные строки, не float. `prepare_checkout` чистая функция, никакой записи сама не создаёт.
- Для повторного запуска после перезапуска храните возвращённый `Checkout.to_record()` в своей БД; `Checkout.from_record()` проверяет структуру, не подпись или подлинность записи. Храните trusted backend record, не принимайте его от пользователя. Истёкший адрес не используйте как инструкцию для дополнительного перевода. Возобновляйте только после сверки исходного инвойса.
- Для ошибки создания с неизвестным результатом используйте исходный client ID для сверки; не меняйте идентификатор ради попытки «ещё раз». При получении нового адреса сериализуйте запросы на стороне своего приложения; после неясного результата не создавайте адрес повторно вслепую. Подробности и различия helper и raw API см. [checkout](checkout.md), [payment address](payment_address.md).

### 3. Сверка и уведомления

- Сохранённые в БД ID, agreed amount, currency, окружение и идентичность заказа не должны исходить из произвольного клиента. Скриншот, редирект браузера, нажатие кнопки и подпись webhook сами не подтверждают полную оплату.
- Для сверки прочитайте текущий счёт и полный набор записей платежей. SDK предоставляет `get_invoice_summary` / `async_get_invoice_summary` (сводка наблюдаемых данных, не признак того, что заказ оплачен), `check_checkout` / `async_check_checkout` для строго фиксированного on-chain checkout и `check_internal_payment` / `async_check_internal_payment` для оплаты с баланса. Выбирайте соответствующий helper, учитывайте определённые им условия. Указанная операция может быть частью отдельной бизнес-логики: result `verified=True` сам ничего не выдаёт.
- Сопоставьте подтверждённую gross сумму с ценой, валюту, статус, заказ; net сравнивайте с согласованным минимумом, если он предусмотрен. Не складывайте величины разных валют и не учитывайте дважды aggregate payment и его отдельные транзакции.
- Для подтверждённой недоплаты можно отобразить остаток через `underpayment_message`. Не просите отправить ещё деньги, если есть pending транзакция, неполные данные, истёкший адрес или неясно, принимает ли он доплату. Установление того, что тот же адрес можно использовать, требует свежей авторитетной проверки; SDK сам этого не решает. Для переплаты нужна отдельная политика приложения; нет автоматического refund.
- Используйте уникальный ключ выдачи услуги в собственной БД, независимо от дедупликации доставки webhook. Переупорядочение уведомлений не должно ухудшать сохранённое состояние. Для внешних переводов и обменов используйте актуальный статус соответствующего ресурса; `swap.failed` требует ручной проверки, не окончательный отказ; `multi_cheque.error` может пройти и вернуться в active.
- [Telegram formatters](telegram.md) готовят словарь отправки сообщения, но не отправляют его. Решения о получателе, повторной доставке, бизнес-уведомлениях и хранении принимает интегрирующее приложение.

### 4. Webhook и восстановление

Проверяйте HMAC исходного тела до обработки. У каждого приложения свой webhook secret, не REST ключ. Надёжно сохраните доставку с уникальным (app, delivery ID), только после этого подтвердите HTTP 200. Не выполняйте финансовые запросы или медленную обработку до ACK. Настраивайте уведомления об ошибках и расписание собственных read-only сверок в своём приложении. После 84 неудачных попыток возможна пауза доставок всего приложения; после восстановления xRocket повторит сбойные события, созданные за предыдущие 48 часов, поэтому старые события восстанавливайте по REST. Истечение счёта не генерирует webhook. См. [webhook guide](webhooks.md).

Ограничьте объём чтений, уважайте rate limits, обрабатывайте cursor next; незавершённый обход или нарушение бюджета не равно успешному завершению. SDK `iter_pages` и другие cursor helpers не являются снимком БД и не удаляют дубликаты записей. `collect_items` возвращает полученные данные после завершения обхода либо исключение, но при изменении серверных данных это не гарантия глобальной полноты. Для периодических сверок сами определяйте порядок и храните checkpoint/результаты; SDK не запускает polling после перезапуска.

### 5. Выплаты, чеки, вывод и обмен

- Трансфер через xRocket и внешняя блокчейн-выплата — разные действия. Проверяйте доступность валют/сетей, комиссию, допустимые суммы, доступный остаток и разрешения приложения. Наличие сети в каталоге не гарантирует возможность внешнего вывода. [Withdrawal preflight](withdrawals.md) и расчёт комиссии описывают предполагаемые условия, не блокируют курс, комиссию или баланс на сервере.
- По возможности сохраняйте исходные client ID и provider ID. В успешной записи трансфера поле target — внутренний ID xRocket (не исходный Telegram ID); для ошибки массовой выплаты возвращается исходный target. Для каждой массовой выплаты храните собственный ID элемента, не перепутайте ID пакета и ID платежа. `plan_mass_payouts`/асинхронный вариант готовят план, `reconcile_mass_payouts` разбирает факты результата; ни один из этих helpers сам не выполняет трансфер.
- `quote_swap` / `async_quote_swap` описывают оценку обмена, а не состоявшийся обмен. `find_swap_by_client_id` / async вариант ограниченно сверяют список по идентификатору, отсутствие найденной записи в рамках лимита не подтверждает, что обмен не был создан.
- Для реального вызова покажите точные реквизиты, валюту, сеть, сумму и потенциальную комиссию, получите подтверждение в своём приложении. Не повторяйте автоматически неизвестные записи, массовые выплаты после частичного результата или возвраты. Не компенсируйте проблему отправки сообщения новой финансовой операцией.
- Обрабатывайте устаревшие Current cheque endpoints по документации миграции, не путайте их со старым Legacy API. Наблюдайте актуальные возможности сервиса и при изменениях сверяйтесь с официальной спецификацией.

### 6. Проверки перед выпуском

Проведите свои интеграционные тесты на mock-транспорте и контролируемом testnet с собственным приложением. Testnet может отличаться от production по доступности сети, правилам, permissions и выводам. Тесты SDK и происхождение PyPI не обещают идеальную безопасность, отсутствие ошибок или безусловную совместимость всех монет и сетей. Проверьте конфигурацию, реальные ограничения сервиса и ваши собственные бизнес-процессы до включения денежных операций.

## English

### Responsibility boundary

The SDK supplies explicit synchronous and asynchronous REST calls, serialization, validation and diagnostics, decimal calculations, request preparation, webhook signature verification, provider state classification, pagination and evidence checks. It does not own your database, customer balances or orders, grant services, schedule notifications, replay financial operations, compensate failures or move money in the background. API mutations only happen when the application explicitly calls the corresponding method. The integrator owns financial policies, recipient selection, authorization, persistence and restart recovery.

### 1. Configuration and runtime

- Install a published release and pin a tested version for your application. Review updates separately. Current release files on PyPI have provenance, which establishes artifact origin but does not guarantee freedom from defects.
- Separate testnet and production apps/secrets. The client defaults to testnet; select production explicitly with `environment="production"`. Load the Bearer token from protected server-side configuration, never client/browser JS. The SDK does not search for environment files or implicitly fetch credentials: settings are supplied by the caller. Optional `ClientConfig` holds application settings; it is not a secrets service.
- Reuse a long-lived client where practical; configure timeouts, response-size limits and read retry bounds. Close via its context manager or close/aclose when shutting down. Use XRocketPay in synchronous code and AsyncXRocketPay in an async application. Importing the SDK creates no persistent connection or background task.
- Bounded automatic retries apply to reads after certain network/transient errors. The transport does not automatically retry writes. When the server's Retry-After exceeds the permitted wait, handle the error through your application's policy while respecting provider restrictions.
- Enable [diagnostics](logging.md) for the SDK logger only as needed. Protect real keys, headers, callback bodies and payment links. For suspected leaks consult [Security policy](../SECURITY.md).

### 2. Checkout

- Persist a unique stable merchant order ID, agreed gross amount and currency, environment, intended minimum net amount if applicable and agreed terms before the first API call. `make_client_id` and other [identifier helpers](identifiers.md) prepare correlation IDs but do not replace database uniqueness enforcement.
- Use one invoice per order. An official xRocket payment button and blockchain payment address can reference that **same** invoice. `invoice_payment_link` checks the active invoice link; `attach_payment_address` is an explicit write against an existing invoice. Do not create a second invoice solely to offer an alternate payment option.
- Discover networks with `list_currencies(kind="crypto")` or `get_checkout_networks`. Show the API-returned currency, network, address, price, minimum and expiry. The blockchain-address minimum can differ from the invoice minimum.
- For fiat pricing, calculate terms with the [pricing utilities](pricing.md), save the quote before creating the invoice, disclose both gross amount and estimated net receipt. A payer's wallet/network sending fee can be outside Pay API's knowledge. Use Decimal or decimal strings, never float for monetary arithmetic. `prepare_checkout` is pure; it creates no invoice by itself.
- Persist returned `Checkout.to_record()` in your own trusted backend storage for restart recovery. `Checkout.from_record()` validates shape, not record authenticity. Never accept this record from a customer. An expired address is no longer an instruction to transfer funds. Reconcile the original invoice before renewal or replacement.
- For an uncertain create outcome, look up the original client ID; do not change it to try again. Serialize address creation attempts in your application and never blindly recreate an address after an unknown outcome. See [checkout](checkout.md) and [payment addresses](payment_address.md) for helper contracts and raw endpoints.

### 3. Reconciliation and notifications

- Use trusted server-side order identity, amount, currency and environment; never trust a customer-provided record. A screenshot, client redirect, button tap and authenticated webhook alone do not prove full settlement.
- Read the current invoice and the complete payment list. SDK provides `get_invoice_summary` / `async_get_invoice_summary` for observed payment facts (not an order-is-paid predicate), `check_checkout` / `async_check_checkout` for strict fixed-price on-chain checkout, and `check_internal_payment` / `async_check_internal_payment` for an internal balance payment. Choose the appropriate helper and account for its eligibility rules. A result with `verified=True` does not itself fulfill anything.
- Match confirmed gross with the price; verify currency, status and your order binding. Compare net against any explicitly agreed minimum. Do not add distinct currencies or double-count an aggregate payment and its individual transactions.
- `underpayment_message` may format a confirmed shortfall. Do not ask for more money when transactions are in flight, evidence is incomplete, the address is expired or it is uncertain whether that same address accepts an additional payment. Establish the latter with fresh authoritative evidence in your own application. Overpayments require a separate application policy; no automatic refund exists.
- Enforce one durable fulfillment key in your own database separately from webhook delivery deduplication. Never regress stored state on a stale event. Use actual resource status for transfers and swaps; `swap.failed` means manual review, not final failure; a multi-cheque in error can become active again.
- Optional [Telegram formatters](telegram.md) prepare message parameters but do not send. Recipient choice, resend decisions, business notifications and persistence belong to the integrating application.

### 4. Webhooks and downtime recovery

Verify the HMAC over raw body bytes before acting. Each app has a separate webhook secret, not the REST token. Commit each delivery durably under unique (app, delivery ID), then acknowledge HTTP 200. Keep financial requests and slow processing out of the receiving handler. Your application must own alerts and schedule read-only reconciliations. After 84 unsuccessful attempts, delivery for the entire app may pause; on resuming xRocket requeues failed events created within the previous 48 hours. Recover older periods from REST. Expiry itself generates no invoice webhook. See [webhook guide](webhooks.md).

Bound reads, respect rate limits and follow cursor.next; incomplete traversal or a budget exception is not successful exhaustion. SDK `iter_pages` and related cursor helpers do not constitute a database snapshot or deduplicate records. `collect_items` returns the traversed items after completed traversal or raises; mutable server data can still prevent an exhaustive snapshot. The application owns checkpoints, scheduling and durable recovery; the SDK starts no polling after restart.

### 5. Payouts, cheques, withdrawals and swaps

- An in-platform xRocket payout and an external blockchain withdrawal are separate operations. Discover supported currencies/networks, fee estimates, allowed amounts, available balances and app permissions. A catalog entry does not guarantee external withdrawal availability. [Withdrawal preflight](withdrawals.md) and fee calculations estimate terms and do not reserve rates, fees or funds.
- Persist client IDs and returned provider IDs where applicable. A successful payout's target is the resolved xRocket user ID, not the original Telegram ID; a failed mass-payout entry retains the original target. Assign per-entry correlation IDs, never confuse a batch identifier with an individual payment identifier. `plan_mass_payouts` and its async equivalent prepare a plan, `reconcile_mass_payouts` interprets results; these helpers do not perform payouts.
- `quote_swap` / `async_quote_swap` provide an estimate, not completed exchange evidence. `find_swap_by_client_id` / its async counterpart inspect bounded lists. Not finding a record within a limit does not prove a swap was not created.
- Disclose recipient, currency, network, exact amount and estimated fees; obtain confirmation in your own application for live financial actions. Never automatically replay ambiguous writes, whole partially successful batches or refunds. Do not issue a new transaction to compensate for a failed notification.
- Follow the migration guide for deprecated Current cheque endpoints; these are not the old Legacy API. Observe current provider functionality and consult its official specification for changes.

### 6. Pre-release checks

Run your own mock-based integration tests and controlled testnet exercises with your own app. Testnet may differ from production in currencies, networks, permissions, quotas and withdrawal availability. SDK tests and PyPI provenance do not promise perfect security, freedom from defects, or support for every asset/network combination. Verify live provider constraints, application configuration and business workflows before enabling movement of money.

## Example

A local client configuration and a preparation-only checkout. No credentials, payment creation or external request. You must add persistent order handling before making explicit API calls.

Локальные настройки и подготовка checkout без токенов, создания счёта и внешних запросов. До реального вызова приложение должно сохранить собственные данные заказа и авторизовать операцию.

```python
from xrocket_pay import ClientConfig, prepare_checkout

settings = ClientConfig(environment="testnet", timeout=15, max_read_retries=1)
assert "token" not in settings.safe_dict()

terms = prepare_checkout(client_invoice_id="doc-order-1", amount="0.1",
                         asset="USDT", network="TRX", expires_in_ms=600000)
assert terms.invoice_body()["priceCurrency"] == "USDT"
assert terms.public_details()["amount"] == "0.1"
# Next, the application must persist the terms and decide whether to create an invoice.
```

Official API / Официальное API: [REST reference](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api) · [webhook overview](https://docs.xrocket.exchange/api/pay/webhooks) · [delivery](https://docs.xrocket.exchange/api/pay/webhooks/delivery) · [invoice event](https://docs.xrocket.exchange/api/pay/webhooks/invoice) · [payout event](https://docs.xrocket.exchange/api/pay/webhooks/payout) · [swap event](https://docs.xrocket.exchange/api/pay/webhooks/swap).
