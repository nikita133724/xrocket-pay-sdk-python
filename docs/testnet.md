# xRocket Pay testnet / Тестовая сеть xRocket Pay

## Installed SDK vs source tools / Установленный SDK и инструменты исходного репозитория

For ordinary integration, install the published package. No test app, test recipient, Telegram bot, shared environment file or test tool is required for normal SDK operation. The default SDK environment is testnet; choosing production is explicit.

Для обычной интеграции установите опубликованный пакет. Тестовое приложение, получатель, Telegram-бот, общий файл окружения и средства тестирования для обычной работы SDK не обязательны. По умолчанию используется testnet; production выбирается явно.

```bash
python -m pip install xrocket-pay-sdk==0.4.2
```

The `tools.testnet_*` commands below are optional developer fixtures in the source repository, not runtime SDK commands or background services. Use the reviewed public tag and development dependencies to run the fixtures. The automatic pytest suite is offline. A separate live testnet tool must be launched explicitly by the maintainer. See [SDK configuration](config.md) for ordinary application-owned secret management.

Команды `tools.testnet_*` ниже — необязательные инструменты разработчика из исходного репозитория, а не команды SDK или фоновые службы. Для стенда используйте проверенный публичный тег и зависимости разработки. Обычный набор pytest работает офлайн; отдельный живой тестнет-инструмент запускается сопровождающим только явно. Для управления секретами обычного приложения смотрите [конфигурацию SDK](config.md).

```bash
git clone --depth 1 --branch v0.4.2 https://github.com/nikita133724/xrocket-pay-sdk-python.git
cd xrocket-pay-sdk-python
python -m pip install .[dev]
python -m pytest -q
```

Published release links / Ссылки на опубликованный выпуск:
[PyPI 0.4.2](https://pypi.org/project/xrocket-pay-sdk/0.4.2/),
[GitHub v0.4.2](https://github.com/nikita133724/xrocket-pay-sdk-python/releases/tag/v0.4.2).

## 1. Scope / Область проверки

This is **Current Pay API v1.0.0**, not Exchange and not Legacy.
Это **актуальный Pay API v1.0.0**, не торговый Exchange API и не старый Legacy.

- Production: https://pay.api.xrocket.exchange (never targeted by this testnet harness / данный тестнет-стенд никогда не обращается к production).
- Testnet: https://pay.api.testnet.xrocket.exchange.
- Official schema: https://pay.api.testnet.xrocket.exchange/api/docs-json.
- API reference: https://docs.xrocket.exchange/api/pay/reference/pay-rest-api.

The published schema has 42 REST operations: 24 GET, 1 non-mutating POST estimate,
17 other operations. The read-only harness covers the first 25.
Публичная схема содержит 42 операции: 24 GET, один POST для расчёта котировки
без изменения баланса и 17 остальных операций. Первые 25 покрывает read-only стенд.

The [verification report](test_report.md) separates mock-only tests, isolated live sandbox checks and the separately owner-authorized historical GRAM/TON production check. Testnet tools do not require or spend real money; do not make real transfers to compensate for an unsupported testnet operation.

[Отчёт о проверке](test_report.md) отдельно описывает синтетические тесты, живые проверки изолированного testnet и ранее отдельно согласованную владельцем контрольную операцию GRAM/TON в production. Инструменты testnet не требуют и не расходуют реальные деньги; не заменяйте недоступную тестнет-операцию реальным переводом.

## 2. First setup / Что нужно от владельца

1. Open the official testnet bot, https://t.me/xrocket_testnet_bot.
   Откройте официальный тестовый бот.
2. Create a dedicated Pay application. In its Settings select API Version:
   Current and obtain an API Token. This is the app's Bearer token, **not an
   Exchange token**. Use a new isolated test app, not an already deployed one.
   Создайте отдельное тестовое приложение Pay, выберите Current и выпустите
   его токен. Не используйте приложение действующего бота.
3. Put test-only credentials into a private .env at the project root using tools/testnet.env.example as the template. The root .env.example illustrates general application configuration; the SDK itself never auto-loads it. Use
   owner-only file permissions (for example 0600) and never commit the file,
   post the token in chat, or put it into screenshots/logs.
   Сохраните тестовые данные по шаблону tools/testnet.env.example в локальном .env, не смешивая их с конфигом приложения. Ограничьте права доступа владельцем
   (например 0600), не публикуйте секреты.

Optional settings for repository test fixtures only (values are deliberately empty; never commit a populated file).

Настройки только для отдельных тестовых инструментов из исходников (значения намеренно оставлены пустыми; заполненный файл никогда не коммитьте):

```dotenv
XROCKET_TESTNET_TOKEN=
XROCKET_TESTNET_TELEGRAM_USER_ID=
XROCKET_TESTNET_WEBHOOK_TOKEN=
```

Only the API token is needed for authenticated read-only checks. The user's
own Telegram ID is for separately approved sandbox payment/cheque cases;
the webhook token is optional and distinct from the API token.
Для чтения приватных методов нужен лишь API-токен. Telegram ID владельца
нужен для отдельно согласованных операций тестнета, а Webhook Token для
живой проверки доставки. Эти токены разные.

Do not generate another token for a running app: xRocket allows one active
API token per application, so issuing another revokes the existing one.
Не обновляйте токен действующего приложения: выпуск нового отзывает старый.
The official testnet tokens work only with the testnet API and do not affect
real balances. No mainnet token, Telegram session, bot token, seed phrase or existing wallet
private key is requested. Real funds are unnecessary. If a separate authorized
testnet fixture generates a disposable test-only wallet locally, its key must
remain private and must not be a key from any real wallet.
Не нужны mainnet-токены, Telegram-сессии, токен стороннего бота, seed-фраза
или существующий приватный ключ кошелька. Реальные средства не требуются.
Если отдельно согласованный тестовый инструмент локально создаёт одноразовый
кошелёк только для тестнета, его ключ нельзя публиковать или заменять ключом
реального кошелька.

The application wallet and the user's wallet are distinct accounting scopes:
check the application balance before promising an amount. For manual funding
ask the test owner to credit only sandbox assets in the isolated app. The
official Exchange testnet guide lists a TON test faucet; it does not prove
that a newly opened Pay app is automatically funded.
Сначала проверьте баланс приложения. Если нужно пополнение, владелец
пополняет только тестовыми средствами. Документация тестовой биржи описывает
TON faucet, но не гарантирует, что баланс Pay-приложения уже пополнен.
See / См. https://docs.xrocket.exchange/api/exchange/guides/getting-started/testing

## 3. Run offline first / Сначала локальные тесты

From the project directory with the SDK installed in a Python environment /
Из корня проекта в Python-окружении с установленной библиотекой:

```bash
python -m pytest -q
```

The guard tests use HTTPX MockTransport and synthetic credentials only.
They are offline and never load the actual .env. The default unit suite must
remain offline. The published 0.4.0 source archive passed 1331 tests and 407
subtests; the GitHub CI matrix passed Python 3.11–3.14.
Тесты ограничений используют HTTPX MockTransport и вымышленные значения
токенов. Реальный .env не читается. Обычный прогон тестов не должен обращаться
в сеть. Опубликованный исходный архив 0.4.0 прошёл 1331 тест и 407 подтестов;
матрица GitHub CI прошла на Python 3.11–3.14.

## 4. Explicit read-only smoke tests / Отдельная read-only проверка

These are intentionally **not** part of the automatic default pytest run.
Run these commands explicitly from the project directory after installing
the SDK into the selected Python environment.
Эти проверки **не входят** в обычный запуск pytest. Запускайте явно из корня.

```bash
# Public methods, does not read .env / Публичные методы, без чтения .env
python -m tools.testnet_readonly

# Authenticated read-only methods / Приватные методы только на чтение
python -m tools.testnet_readonly --authenticated

# Optional async check / Асинхронный клиент
python -m tools.testnet_readonly --authenticated --mode async
```

Mode "both" runs the same checks sequentially on sync and async clients.
The harness fixes the official testnet hostname and validates every request
at its transport layer: HTTPS only, no redirect to a new host, public
methods without authorization, explicit allowlist, no modifying methods.
There is no flag for production or financial writes.
Режим both проверяет обе реализации последовательно. Хост жёстко задан,
каждый HTTP-запрос дополнительно проверяется транспортом. На публичных
методах токен не отправляется. Допускаются только нужные GET; единственное
дополнение — явный расчёт котировки, описанный ниже. Флагов для mainnet или
финансовых операций нет.

The authenticated phase reads only known testnet environment names;
values in the process environment take precedence over the same names
in the project's .env. It does not execute the .env file as shell code.
В авторизованном режиме читаются только известные тестовые переменные,
причём значения окружения процесса имеют приоритет перед одноимёнными
значениями в локальном .env. .env не исполняется как shell-скрипт.

Result: PASS means an allowed request returned a response with the expected
basic shape; FAIL means a request failed or the shape did not match; SKIP
means a prerequisite is missing. Exit 0 means no executed checks failed,
1 means at least one check failed, and 2 means invalid config or a missing
token when authentication was requested. SKIP is not a pass. Output shows
only check names and fixed summaries or numeric HTTP status; payloads,
balances, resource IDs, recipients and tokens are never printed.
PASS — ответ базового формата; FAIL — ошибка или неверный формат; SKIP —
не выполнено предварительное условие. Коды выхода: 0 — выполненные проверки
без ошибок, 1 — ошибка проверки, 2 — неверная конфигурация/нет токена при
запросе авторизации. SKIP не считается успешным тестом. Содержимое ответов,
балансы, ID ресурсов, получатели и токены не выводятся.

### Read-only coverage / Методы чтения

| Group / Группа | Checks / Проверки |
|---|---|
| Public / Публичные | health, currencies, rates |
| App / Приложение | app info, balances |
| Invoices / Счета | list; get by known ID; payments by known ID |
| Cheques / Чеки | list, get per group: deprecated, personal, multi |
| Payouts / Выплаты | list, get by known ID |
| Withdrawals / Выводы | list, get by known ID, quota by asset/network |
| Swaps / Обмен | list, get by known ID, assets in/out, route params; optional estimate |

All history lists request at most one result and never display its contents.
Positive single-resource reads only use explicitly supplied fixture IDs; there
is no discovery from another person's data. Supply existing resources of
the isolated test app only, or leave these unset to get SKIP.
Все списки запрашиваются с limit=1, без вывода содержимого. Точечные
проверки используют только заранее известные ID ресурсов собственного
изолированного тестового приложения; ресурсы других пользователей не ищутся.
Если подходящих ID нет, оставьте поля пустыми: эти проверки будут SKIP.

```dotenv
# Optional known server-side IDs / Известные серверные ID тестовых ресурсов
XROCKET_TESTNET_INVOICE_ID=
XROCKET_TESTNET_CHEQUE_ID=
XROCKET_TESTNET_PERSONAL_CHEQUE_ID=
XROCKET_TESTNET_MULTI_CHEQUE_ID=
XROCKET_TESTNET_PAYOUT_ID=
XROCKET_TESTNET_WITHDRAWAL_ID=
XROCKET_TESTNET_SWAP_ID=

# Optional: quota and route checks / Лимиты и параметры обмена
XROCKET_TESTNET_ASSET=
XROCKET_TESTNET_NETWORK=
XROCKET_TESTNET_SWAP_FROM_ASSET=
XROCKET_TESTNET_SWAP_TO_ASSET=
```

The testnet network enum at the checked schema revision is TON, BSC, ETH,
BTC, TRX, SOL, LTC; actual asset/network availability depends on the server
and app. Verify supported currencies and route parameters rather than assuming
every network or asset is enabled.
Поддерживаемые в схеме коды сетей: TON, BSC, ETH, BTC, TRX, SOL, LTC.
Это не означает, что каждая сеть или валюта включена на конкретном тестнете.

### No-mutation quote / Расчёт обмена без списания

The official POST /api/v1/swap/estimate calculates an amount without touching
the balance. It is intentionally opt-in. Specify two supported assets and
exactly one positive decimal string (exact-in or exact-out). The other amount
must be empty. Choose valid amounts based on the route limits.
Официальный POST /api/v1/swap/estimate ничего не списывает. Проверка
включается явно. Укажите два разных актива и одну положительную десятичную
сумму, с учётом допустимых границ маршрута. Вторую сумму оставьте пустой.

```dotenv
XROCKET_TESTNET_SWAP_FROM_ASSET=
XROCKET_TESTNET_SWAP_TO_ASSET=
XROCKET_TESTNET_SWAP_AMOUNT=
XROCKET_TESTNET_SWAP_RECEIVE_AMOUNT=
```

```bash
python -m tools.testnet_readonly --authenticated --quote
```

The real create-swap route is never enabled in this harness.
Реальное создание обмена в этом стенде заблокировано.

## 5. Separate, controlled testnet mutation test matrix / Ручная матрица записей

These are **not executed** by the read-only harness. The table covers the
17 remaining documented REST operations; validate their request/response
contracts in offline tests first, then perform controlled sandbox tests
only after a separate approval of the concrete inputs and total test budget.
Ни одна операция ниже не запускается этим стендом. Сначала офлайн-контракт,
затем отдельное согласование конкретных данных и суммарного тестового бюджета.

Before each action: validate the fixed official testnet origin, verify the
isolated app, recipient and supported asset/network, check current balance
and fees, use a small permitted amount, record a unique stable client
operation ID when supported, and persist the run-owned resource IDs locally.
If a request may already have reached the server, reconcile via its client
ID/resource ID before considering any further action. Never automatically
retry an ambiguous financial request or use a new client ID for it.
Перед действием проверяются адрес testnet, приложение, собственный получатель,
актив, сеть, баланс и комиссия. Вводится минимальная допустимая сумма,
сохраняются уникальный ID операции и ID созданного ресурса. При неизвестном
результате сначала сверить состояние; не повторять автоматически денежный
запрос и не создавать новый client ID.

| # | Operation / Операция | Controlled scenario / Проверка |
|---:|---|---|
| 1 | POST /api/v1/invoices | Create one short-lived test invoice; verify status and link. / Создать один тестовый счёт с коротким сроком действия, проверить статус и ссылку. |
| 2 | DELETE /api/v1/invoice | Cancel only the still-active, unpaid invoice created for this run; read status again. / Отменить только всё ещё активный неоплаченный счёт текущего прогона и повторно прочитать статус. |
| 3 | POST /api/v1/invoices/payments/address | Generate a payment address for a run-owned invoice on a supported testnet network; do not send funds automatically. / Получить адрес счёта текущего прогона в поддерживаемой сети testnet, не отправлять средства автоматически. |
| 4 | POST /api/v1/personal-cheques | Create a cheque addressed only to the owner's testnet Telegram ID. / Создать именной чек только для тестового Telegram ID владельца. |
| 5 | PUT /api/v1/personal-cheques | Change only the run-owned unredeemed cheque description and confirm readback. / Изменить только описание своего неактивированного тестового чека и сверить результат чтением. |
| 6 | DELETE /api/v1/personal-cheques | Cancel the still-unredeemed run-owned cheque; reconcile reserved funds. / Отменить только неактивированный именной чек своего прогона и сверить зарезервированные средства. |
| 7 | POST /api/v1/multi-cheques | Issue a small multi-cheque with minimum supported sample size; keep redemption links private. / Создать малый тестовый мультичек с минимальным поддерживаемым числом получателей; ссылки активации держать в секрете. |
| 8 | PUT /api/v1/multi-cheques | Modify only description of the run-owned active multi-cheque. / Изменить только описание активного мультичека своего прогона. |
| 9 | DELETE /api/v1/multi-cheques | Cancel the run-owned active multi-cheque and reconcile the undistributed reserve. / Отменить активный мультичек своего прогона и сверить нераспределённый резерв. |
| 10 | POST /api/v1/cheques | Deprecated cheque resource: isolated compatibility test; skip if disabled. / Изолированная проверка совместимости устаревающего ресурса; пропустить при отключении. |
| 11 | PUT /api/v1/cheques | Deprecated cheque: update only the run-owned description. / Изменить только описание устаревающего чека текущего прогона. |
| 12 | DELETE /api/v1/cheques | Deprecated cheque: cancel only run-owned unredeemed cheque. / Отменить собственный неактивированный тестовый чек. |
| 13 | POST /api/v1/payouts | Separately approved single payout of simulated funds to owner's testnet ID; verify resulting status. / Отдельно согласованная одиночная выплата условных средств на тестовый ID владельца; сверить фактический статус. |
| 14 | POST /api/v1/mass-payouts | Separately approved minimal batch with bounded amount, own allowlisted test recipient and distinct client IDs; verify per-entry results. / Отдельно согласованный минимальный пакет с ограниченной суммой, своим разрешённым тестовым получателем и различными client ID; сверить каждый результат. |
| 15 | POST /api/v1/withdrawals | Separately approved on-chain simulated withdrawal only to a known user-controlled TESTNET address on the selected network; reconcile fees and status. / Отдельно согласованный вывод условных средств только на собственный контролируемый TESTNET-адрес выбранной сети; сверить комиссию и статус. |
| 16 | POST /api/v1/withdrawal-link | Create a test link after approval; do not automatically open it or confirm withdrawal. / Создать тестовую ссылку после согласования; не открывать и не подтверждать вывод автоматически. |
| 17 | POST /api/v1/swap | Separately approved small sandbox exchange after route and estimate checks; reconcile final status. / Отдельно согласовать малый тестовый обмен после проверки маршрута и котировки; сверить финальный статус. |

Some cases are deliberately two-phase. To test payment/redemption completion,
use fresh fixtures that are not scheduled for cancellation, and have the
owner manually pay/redeem through the official testnet bot. A second
explicitly consenting test recipient may be needed for multi-share tests;
without one, skip the additional redemption rather than searching for users.
The payer and recipient never have to share Telegram session credentials.
Некоторые проверки двухэтапные: для оплаты/получения используйте отдельные
ресурсы, не предназначенные для отмены. Владелец вручную оплачивает счёт
или активирует чек в официальном тестовом боте. Для нескольких получателей
может потребоваться второй согласившийся тестовый пользователь; при его
отсутствии соответствующий сценарий отмечается SKIP, а не «пройден».
Плательщику и получателю не требуется передавать учётные данные Telegram-сессий; чужие аккаунты не используются.

Do not resume an unfinished action merely because a previous run was
interrupted. Reconcile already-created resources and get approval where
required. Cleanup is limited to still-active cancellable records minted
by this run; never delete existing user records. Do not spend or withdraw
real funds to make the test pass. Unsupported assets, operation_disabled,
missing controlled test address, unavailable test funds, or unsupported
testnet methods should be reported as SKIP/blocked with the reason.
Если прогон был прерван, сверить уже созданные ресурсы; не возобновлять
денежные операции автоматически. Удалять/отменять можно только ресурсы
текущего прогона и только если их ещё можно отменить. Реальные средства не
используются. Отключенные функции и недостаточные тестовые данные отмечаются
SKIP/blocked с причиной.

## 6. Webhooks / Вебхуки

Offline tests can verify all seven webhook types (invoice, personal_cheque,
multi_cheque, cheque, payout, withdrawal, swap), duplicate event handling,
unknown types, invalid/missing signatures and altered raw bytes without
a public server.
Офлайн проверяются 7 типов, повторы, неизвестные типы, неверные подписи
и изменение исходного тела запроса. Для этого публичный сервер не нужен.

For a separate real delivery test, use the isolated test app, its **Webhook
Token**, and an owner-approved public HTTPS callback that validates the raw
body signature and persists each delivery ID before returning HTTP 200.
Never point test events at production bot routes, and do not intentionally
trigger repeated delivery failures on a shared app.
Для реальной доставки нужны отдельное тестовое приложение, Webhook Token
и согласованный владельцем HTTPS endpoint. Проверять подпись по исходному
телу, сохранять ID события и только затем возвращать HTTP 200. Не отправлять
тесты на боевые маршруты и не имитировать массовые сбои общей системы.

Per-resource callback overrides can cover cheque, invoice, payout and withdrawal
tests. Swap events use the application's webhook setting. Setting changes
are not performed by the SDK test harness; configure an isolated test app
explicitly and manually. For real payment/redemption tests the user performs
the necessary action; until then the corresponding webhook case is SKIP.
Для чеков, счетов, выплат и выводов можно указать callback на уровне ресурса.
Вебхуки swap направляются на URL приложения. Настройку нужно явно
изменить вручную в изолированном тестовом приложении; SDK-стенд сам её
не меняет. Владелец вручную выполняет действие оплаты/активации чека; до этого
проверка соответствующего события — SKIP, а не успешная.

- https://docs.xrocket.exchange/api/pay/webhooks
- https://docs.xrocket.exchange/api/pay/webhooks/signature
- https://docs.xrocket.exchange/api/pay/webhooks/delivery

## 7. Offline negative-case matrix / Ошибочные сценарии без сети

Use synthetic responses for transport timeouts on reads and writes, 429
with Retry-After, 5xx, invalid JSON, RFC 9457 error and unknown error types,
duplicate IDs, nonterminal status, partial batch results, cancellation
and retries. Do not stress the real service just to test rate limiting.
Check both clients, Decimal string handling, query serialization, cursor
pagination and the redaction of tokens from logs/errors.
Используйте синтетические ответы для таймаутов, 429/Retry-After, 5xx,
неверного JSON, RFC 9457, неизвестных ошибок, повторных ID, промежуточного
статуса, частичного пакета, отмен и повторов. Не создавайте нагрузку на
реальный сервис ради проверки лимитов. Проверьте оба клиента, точные
десятичные суммы, query-параметры, курсорную пагинацию и отсутствие секретов.

See / См. https://docs.xrocket.exchange/api/pay/reference/pay-rest-api#errors .
