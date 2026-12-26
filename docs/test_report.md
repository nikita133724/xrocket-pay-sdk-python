# Verification report / Отчёт о проверке (2026-12-25)

## Patch 0.4.2 / Исправления 0.4.2 (2026-12-26)

- The local offline suite passed **1708 tests and 409 subtests**. New regression cases cover oversized timeout and cache TTL values in sync and async code; the monetary operations remain explicit. / Локальный офлайн-прогон: **1708 тестов и 409 подтестов**. Новые проверки охватывают чрезмерные тайм-ауты и TTL кэша в sync/async; денежные операции остаются явными.
- No live financial operations were performed for this release. Historical checks below apply only to their specified versions. / Новых живых денежных операций при выпуске не проводилось. Исторические результаты ниже относятся только к указанным версиям.

## Patch 0.4.1 / Исправления 0.4.1

- Twenty independent review assignments covered public API contracts, error handling, retries, financial identity, checkout, pagination, webhooks, developer experience, and documentation. Confirmed issues were fixed; the complete offline regression passed **1703 tests and 407 subtests**. / Двадцать независимых проверок охватили контракты API, ошибки, повторы, сверку денежных операций, checkout, пагинацию, вебхуки, удобство разработчика и документацию. Подтверждённые дефекты исправлены; полный офлайн-прогон: **1703 тестов и 407 подтестов**.
- A controlled testnet single payout and a one-entry mass payout both returned finished with the resolved internal user identifier; the single payout also produced a verified signed webhook. / Контрольная одиночная и пакетная выплата одному получателю на тестнете завершились с внутренним ID получателя; также получен и проверен подписанный вебхук одиночной выплаты.
- A fresh testnet invoice was paid and a personal cheque completed; the provider's API returned exact sender descriptions for the payout, invoice and cheque. The recipient confirmed invoice and cheque descriptions appeared in xRocket. No new real-money operations were performed during this patch audit. / Новый тестовый счёт оплачен, персональный чек получен; API подтвердил точные описания выплаты, счёта и чека. Получатель подтвердил отображение описаний счёта и чека в xRocket. Новые операции с реальными средствами при аудите патча не выполнялись.
- The publication workflow builds verified distributions once and uses the same artifacts for PyPI and GitHub Releases. Publication and cross-version CI are independently verified outside this source report. / Workflow публикации собирает проверенные дистрибутивы один раз и использует одинаковые артефакты на PyPI и GitHub Releases. Публикация и CI на разных версиях Python проверяются отдельно от отчёта в исходниках.

The remaining report documents historical 0.4.0 checks, not new claims for the patch. / Остальная часть отчёта описывает исторические проверки 0.4.0, а не новые результаты патча.

## Scope / Область

**SDK 0.4.0** implements the documented **xRocket Pay Current v1.0.0**, including the Current API's deprecated cheque methods, not the separate Exchange API or the retired Legacy transport.

**SDK 0.4.0** реализует документированный **xRocket Pay Current v1.0.0**, включая устаревающие методы чеков самого Current API. Торговый Exchange API и старый транспорт Legacy в область проверки не входят.

- The official production and testnet OpenAPI revisions were compared: 42 REST operations, 29 paths and 85 named schemas; the path and schema objects matched. / Проверены официальные версии OpenAPI production и testnet: 42 REST-операции, 29 путей и 85 именованных схем; объекты путей и схем совпали.
- All 42 REST operations have synchronous and asynchronous entry points. 84 SDK invocations against HTTPX MockTransport test URL, method, query parameters, JSON body, authentication and response shape. / Все 42 REST-операции имеют синхронные и асинхронные методы. 84 вызова SDK через HTTPX MockTransport проверяют URL, метод, параметры запроса, JSON-тело, аутентификацию и форму ответа.
- The offline suite covers bounded response streams, malformed successful replies, exact decimal processing, ambiguous monetary writes, no automatic write retries, partial payout outcomes, webhook signature/timestamp checks, durable deduplication in the isolated receiver, pricing/cache and Telegram formatting. / Офлайн-тесты покрывают ограничения размера потоковых ответов, некорректные успешные ответы, точные десятичные вычисления, неоднозначный исход денежных записей, отсутствие автоматических повторов записей, частичные результаты пакетов выплат, проверку подписи и времени вебхука, устойчивую дедупликацию изолированного приёмника, расчёт цен/кэширование и оформление Telegram-сообщений.
- Independent reviewers at maximum reasoning effort identified edge cases, which were fixed and retested. / Независимые проверки на максимальном уровне рассуждения выявили пограничные случаи; их исправили и повторно протестировали.

The tiers below are distinct: offline synthetic tests, isolated live testnet tests using simulated funds, and a separately authorized historical production GRAM/TON check. No new real financial operation was made for the 0.4.0 release audit. None of these tiers proves correctness or availability of every possible production integration.

Ниже разделены три вида проверок: синтетические офлайн-тесты, изолированные живые тесты testnet с условными средствами и отдельно согласованная историческая проверка GRAM/TON в production. При аудите выпуска 0.4.0 новых реальных денежных операций не проводили. Ни одна из этих категорий не доказывает правильность и доступность всех возможных боевых интеграций.

## Published 0.4.0 verification / Проверка опубликованной версии 0.4.0

Published on 2026-12-25 / Опубликовано 25.12.2026:

- [GitHub release and tag / Релиз и тег GitHub](https://github.com/nikita133724/xrocket-pay-sdk-python/releases/tag/v0.4.0)
- [PyPI distribution / Пакет PyPI](https://pypi.org/project/xrocket-pay-sdk/0.4.0/)

| Verification / Проверка | Result / Результат |
|---|---|
| Final pre-publication CPython 3.11 offline suite / Финальная офлайн-проверка CPython 3.11 перед публикацией | **1331 tests + 407 subtests passed / 1331 тест + 407 подтестов пройдены** |
| Extracted published PyPI source archive / Извлечённый опубликованный исходный архив PyPI | **1331 tests + 407 subtests passed / 1331 тест + 407 подтестов пройдены** |
| [GitHub CI matrix / Матрица GitHub CI](https://github.com/nikita133724/xrocket-pay-sdk-python/actions/runs/51801036726) | Python 3.11, 3.12, 3.13, 3.14 passed / все пройдены |
| [Trusted Publishing workflow / Публикация через Trusted Publisher](https://github.com/nikita133724/xrocket-pay-sdk-python/actions/runs/51801339671) | Build, tests, archive and Twine checks passed / сборка, тесты, архивы и Twine пройдены |
| Package installation / Установка пакета | GitHub tag and fresh PyPI install / тег GitHub и чистая установка из PyPI; `pip check` passed / пройдена |
| Installed API and CLI / Установленные API и CLI | 42 REST operations, 78 helper descriptors / 42 REST-операции, 78 описаний вспомогательных функций |
| Published artifacts / Опубликованные артефакты | Indexed SHA-256 digests verified; 89 reviewed source files matched the tag exactly / проверены SHA-256 из индекса; все 89 проверенных исходных файлов точно совпали с тегом |
| Dependency audit / Аудит зависимостей | pip-audit 2.10.1: no known vulnerabilities reported / известных уязвимостей не обнаружено |
| Static scan / Статический анализ | Bandit 1.9.4: 5,150 lines, 0 HIGH, 0 MEDIUM, 4 LOW manually reviewed / 5150 строк, 0 HIGH, 0 MEDIUM, 4 LOW проверены вручную |

A fresh installation was verified from the published PyPI distribution rather than from local files:

Чистая установка была проверена непосредственно из опубликованного пакета PyPI, а не из локальных файлов:

```bash
python -m pip install --no-cache-dir --index-url https://pypi.org/simple xrocket-pay-sdk==0.4.0
python -m pip check
python -m xrocket_pay --help
```

The wheel's SDK files exactly matched the reviewed source. The secret/private-path checker and exact pre-publication private-marker scan passed. A public installed-package smoke test returned healthy testnet status, nine crypto currencies and two requested public rate records. It did not perform an authenticated write.

Файлы SDK в wheel точно совпали с проверенными исходниками. Проверка секретов и приватных путей, а также точная проверка приватных маркеров перед публикацией прошли. Публичный smoke-тест установленного пакета подтвердил работоспособность testnet, получил девять криптовалют и две запрошенные публичные записи курса. Авторизованных записей он не выполнял.

The dependency scan used the resolved runtime versions in the clean Python 3.11 environment on 2026-12-25. pip-audit 2.10.1 reported no known vulnerabilities for those versions at that time. Future versions and advisories can change.

Аудит зависимостей выполнен 25.12.2026 на фактически разрешённых runtime-версиях в чистом окружении Python 3.11. pip-audit 2.10.1 на тот момент не сообщил об известных уязвимостях этих версий. Сами версии и базы сведений об уязвимостях могут измениться.

Bandit 1.9.4 scanned the installed SDK code without scanner errors. The four LOW findings were reviewed manually: B311 is non-cryptographic retry jitter; the three B110 findings intentionally protect financial result handling against failures in optional logging/deprecation diagnostics. No unresolved warning in these four paths. Static scanning and test coverage are not a guarantee of absolute security.

Bandit 1.9.4 проверил установленный код SDK без ошибок самого сканера. Четыре замечания LOW разобраны вручную: B311 относится к некриптографическому случайному разбросу задержки повторной попытки; три B110 относятся к намеренной защите результата финансовой операции от ошибок необязательного логирования и диагностики устаревания. В этих четырёх случаях нерешённых предупреждений не осталось. Статический анализ и покрытие тестами не гарантируют абсолютную безопасность.

Private vulnerability reporting is enabled on the public repository. Report suspected security problems privately using [the security advisory form](https://github.com/nikita133724/xrocket-pay-sdk-python/security/advisories/new); do not disclose secrets or account data in a public issue.

В публичном репозитории включено приватное сообщение об уязвимостях. О возможных проблемах безопасности сообщайте конфиденциально через [форму Security Advisory](https://github.com/nikita133724/xrocket-pay-sdk-python/security/advisories/new), не публикуя секреты или данные аккаунтов в открытом issue.

## 0.4.0 pre-publication changes and tests / Изменения и проверки перед публикацией 0.4.0

Final CPython 3.11 offline suite: **1331 tests and 407 subtests passed**. Independent review identified and corrected request/response mismatches, status interpretation and mutable environment. Coverage of the 42 Current Pay REST operations remains intact. Helpers use documented provider data and leave merchant business state to the integrating application.

Финальная офлайн-проверка CPython 3.11: **1331 тест и 407 подтестов пройдены**. Независимая проверка выявила и устранила несоответствие запроса и ответа, трактовку статусов и возможность изменять метку окружения клиента. Покрытие 42 REST-операций Current Pay сохранено. Вспомогательные функции работают с документированными данными поставщика, а бизнес-состояние продавца остаётся ответственностью интегрирующего приложения.

- The client environment is fixed at construction, preventing an accidental environment label/host mismatch. / Окружение клиента фиксируется при создании, чтобы метка testnet/production случайно не расходилась с фактическим хостом.
- Single payout, withdrawal and swap receipt checks compare critical fields and exact monetary amounts with the request. Malformed successful responses remain ambiguous and cannot trigger automatic retries. Official withdrawal confirmation links are validated. / Ответы одиночных выплат, выводов и обменов сверяются с критическими полями и точными суммами исходного запроса. Некорректный успешный ответ означает неоднозначный исход, а не автоматический повтор. Проверяются официальные ссылки подтверждения вывода.
- Deprecated cheque routes expose safe filtered deprecation diagnostics without changing financial response types. / Устаревающие методы чеков передают безопасно отфильтрованную диагностику устаревания без изменения типов финансовых ответов.
- Checkout supports documented optional invoice fields (description, callback, URL, customer, custom data and platformId), validates them before submission and does not expose customer metadata in checkout public details. / Checkout поддерживает документированные необязательные поля счёта (description, callback, URL, customer, custom data и platformId), проверяет их до отправки и не раскрывает данные клиента в публичных сведениях checkout.
- Verified webhook event metadata distinguishes documented terminal, transitional, manual-review and unknown states. In particular `swap.failed` is not final. This does not trigger fulfillment or money movement. / Метаданные проверенного вебхука различают документированные финальные, промежуточные, требующие ручной проверки и неизвестные состояния. В частности `swap.failed` не является финальным. Классификация сама не запускает выдачу услуги и движение средств.
- Added read-only current API summaries and preflight for open/fixed invoice payments, mass payouts and swaps, with mock-only tests. A swap estimate is not a guaranteed rate; payout fee fields are not invented. / Добавлены сводки текущего API и предварительные проверки для платежей по счетам с открытой/фиксированной суммой, массовых выплат и обменов; соответствующие тесты выполняются на моках. Предварительный расчёт обмена не фиксирует курс; несуществующие поля комиссии выплаты не выдумываются.
- Real GRAM/TON payment and withdrawal in earlier controlled tests remain the only mainnet financial scenarios verified. No new financial operation was run during this release's tests. / Реальные оплата и вывод GRAM/TON из ранее согласованных контрольных проверок остаются единственными проверенными денежными сценариями mainnet. В ходе тестов этого выпуска новых реальных операций не было.

## Earlier offline and follow-up audits / Предыдущие офлайн-проверки

### SDK 0.3.0

Final CPython 3.11 offline suite: **992 passed, 407 subtests passed**. Independent GPT-6.2 Astra ultra reviews verified the 42-operation API inventory, SDK developer experience and the safety of money, transport and webhooks. Follow-up reviewers independently examined the changed checkout and transport behavior rather than relying solely on each implementer's tests.

Финальная офлайн-проверка CPython 3.11: **992 теста и 407 подтестов пройдены**. Независимые проверки GPT-6.2 Astra на максимальном рассуждении охватывали перечень 42 API-операций, удобство SDK для разработчиков, денежные операции, транспорт и вебхуки. Проверяющие отдельно изучали изменённое поведение checkout и транспорта, а не полагались только на тесты авторов изменений.

- Bounded cursor traversal for all eight documented cursor list methods and complete payment evidence collection. Fail closed on cycles, malformed pages and exhausted limits. / Ограниченный обход курсоров для всех восьми документированных списков и сбор полных доказательств платежа; циклы, некорректные страницы и исчерпание лимитов не принимаются за успешный результат.
- On a previously paid testnet fixed USDT invoice, a real read-only request with limit=1 returned one payment and a continuation cursor; the next page was empty and terminal. The revised helper accepted the documented optional total and confirmed an existing 0.1 USDT gross / 0.0985 USDT net internal payment. No new payment was made. / Для ранее оплаченного фиксированного тестового счёта в USDT реальный запрос только на чтение с limit=1 вернул одну оплату и курсор продолжения; следующая страница была пустой и последней. Обновлённый помощник учёл документированное необязательное total и подтвердил существующий внутренний платёж 0,1 USDT до комиссии / 0,0985 USDT после комиссии. Нового платежа не было.
- Added distinct read-only internal balance verification, durable-record serialization, same-invoice address attachment and validated official invoice links. Added safe partial payment notifications; provider's production partial/multi-payment behavior remains not fully proven. / Добавлены отдельная проверка оплаты из внутреннего баланса только на чтение, сериализация устойчивой записи, привязка адреса к тому же счёту и проверка официальных ссылок. Добавлены безопасные уведомления о недоплате; частичные и множественные платежи поставщика в production полностью не подтверждены.
- Tightened batch payout response correlation, duplicate client/server IDs and duplicate-key JSON rejection. Errors remain ambiguous rather than prompting writes to repeat. Provider-resolved xRocket user IDs are not mistaken for Telegram IDs. / Усилено сопоставление результатов массовых выплат, блокирование повторных клиентских/серверных ID и отклонение повторяющихся JSON-ключей. Неоднозначные ошибки не вызывают повтор записи. Внутренние ID пользователей xRocket не путаются с Telegram ID.
- Added opt-in technical diagnostics without query, bodies, credentials or personal data; added webhook metadata helper (seven documented families, unknown events safe) and duplicate-header coverage. Existing raw HMAC verifier remains compatible. / Добавлены включаемые по желанию технические логи без параметров запроса, тел, секретов и личных данных; помощник метаданных вебхуков для семи типов с безопасной обработкой неизвестных событий и проверкой повторных заголовков. Старый проверяющий HMAC по исходному телу сохраняет совместимость.
- Added offline CLI help, all operation descriptions, deterministic machine-readable manifest, AI reference and independent developer-managed config. The test-specific environment keys are separate from the core package; no particular recipient/bot is required by the SDK. / Добавлены офлайн-справочник CLI, описания всех операций, детерминированный машиночитаемый манифест, справочник для ИИ и конфигурация под управлением разработчика. Тестовые переменные окружения отделены от ядра; SDK не зависит от конкретного получателя или бота.
- Installed the built 0.3.0 wheel in a fresh CPython 3.11.17 venv (offline cached dependencies), ran CLI help, validated the local manifest (42 endpoints, 63 helper descriptors), tested all public exports and `py.typed`. No original test-recipient environment variable was present in the installed core. Source and wheel archives passed the secret/private-path checker. Package smoke tests and offline tests are separate from real financial validation. No new production payment, withdrawal or webhook infrastructure was created in that audit. / Собранный wheel 0.3.0 установлен в чистое окружение CPython 3.11.17 (офлайн, из кэша зависимостей). Проверены CLI, локальный манифест (42 эндпоинта, 63 описания вспомогательных функций), все публичные экспорты и `py.typed`. Исходной тестовой переменной получателя в установленном ядре не обнаружено. Исходный архив и wheel прошли проверку секретов и приватных путей. Smoke-тесты пакета и офлайн-тесты не равнозначны проверке реальных денежных операций. В ходе аудита новых боевых платежей, выводов и инфраструктуры вебхуков не создавалось.

### SDK 0.2.0

Offline suite on CPython 3.11: **576 passed, 407 subtests passed**. Higher-level fixed checkout, payment verification/underpayment notification and network discovery (36 tests), withdrawal preflight (57 tests), and deterministic merchant identifiers (43 tests) had separate offline coverage. Earlier owner-authorized live GRAM/TON results are listed separately below.

Офлайн-проверка CPython 3.11: **576 тестов и 407 подтестов пройдены**. Высокоуровневый фиксированный checkout, проверка платежа/уведомление о недоплате и определение доступных сетей (36 тестов), предварительный расчёт вывода (57 тестов) и детерминированные идентификаторы операций продавца (43 теста) отдельно покрыты офлайн-тестами. Ранее согласованные владельцем живые результаты GRAM/TON перечислены отдельно ниже.

## Positive live sandbox coverage / Реальный тестнет

Live sandbox host: `https://pay.api.testnet.xrocket.exchange` only. Sandbox checks used simulated funds, not real balances.

Хост живого стенда: только `https://pay.api.testnet.xrocket.exchange`. В тестнете использовались условные средства, а не реальные балансы.

- Public and authenticated read-only checks: 28 passes, 22 skipped before fixtures in sync/async. / Публичное и авторизованное чтение: 28 проверок прошли, 22 пропущены до подготовки ресурсов в sync/async.
- Invoice: create/get/list/payment records, generate payment address, cancel; manually paid invoice and received both signed invoice events. / Счёт: создание, чтение, список, записи платежей, получение адреса, отмена; ручная оплата и получение обоих подписанных событий счёта.
- All three Current cheque families: create/get/list/update/delete; single, multi, and deprecated Current cheque manually redeemed and signed completion events received. / Все три типа чеков Current: создание, чтение, списки, обновление, отмена; именной, мультичек и устаревающий чек Current вручную активированы, получены подписанные события завершения.
- Payout and one-entry batch payout: actual TESTNET transfer completed, recipient confirmed both; both signed completion events received. / Одиночная выплата и пакет из одной выплаты: реальные в рамках TESTNET условные переводы завершились, получатель подтвердил оба; получены оба подписанных события завершения.
- Swap: public/private discovery, route, quote, create, get/list and confirmed terminal completed status. / Обмен: публичное и приватное определение активов, маршрут, котировка, создание, чтение/список и подтверждённый финальный статус completed.
- Fixed crypto invoice from live RUB exchange rate: created, retrieved, and cancelled; customer-favorable 0.5% rate adjustment and cache verified. / Счёт с фиксированной суммой в криптовалюте по живому курсу RUB: создан, прочитан и отменён; проверены корректировка курса на 0,5% в пользу клиента и кэширование.
- Application-specific invoice fee verified from testnet app info and paid invoice receipt; production fee need not be the same. / Комиссия конкретного приложения проверена по testnet app info и квитанции оплаченного счёта; размер production-комиссии может отличаться.
- On-chain invoice payment address for USDT on TRX: generated successfully; invoice remained active with zero payment records. User confirmed external withdrawals were unavailable in that sandbox. Actual on-chain invoice settlement was not verified there. / Успешно получен блокчейн-адрес USDT в сети TRX; счёт остался active, записи платежей отсутствовали. Владелец подтвердил, что внешние выводы в этом тестовом окружении недоступны. Фактическое блокчейн-зачисление в тестнете не проверено.
- Withdrawal list and withdrawal quotas succeeded. Direct TRX withdrawal returned HTTP 400, read-only client-ID reconciliation returned HTTP 404. Standalone withdrawal link returned HTTP 400 with `withdrawal_asset_not_allowed`. No second direct withdrawal attempted. Successful on-chain withdrawal was not verified in testnet. / Список выводов и квоты получены. Прямой вывод TRX вернул HTTP 400, сверка по client ID только на чтение — HTTP 404. Отдельная ссылка вывода вернула HTTP 400 с `withdrawal_asset_not_allowed`. Второй прямой вывод не выполняли. Успешный блокчейн-вывод в тестнете не подтверждён.

An asset/network pair rejected by testnet is not a successful live test. Offline response and duplicate-handling tests cannot replace an actual on-chain transfer. Testnet and production availability can differ; SKIP means missing prerequisites or blocked operation, not success.

Отвергнутая тестнетом пара актива и сети не считается успешно проверенной вживую. Офлайн-тесты ответа и обработки дублей не заменяют реальный блокчейн-перевод. Доступность операций testnet и production может различаться; SKIP означает отсутствие предпосылки или блокировку операции, а не успех.

## Separate earlier owner-authorized production GRAM/TON tests / Отдельные ранее согласованные владельцем проверки GRAM/TON в production

On 2026-12-25 the owner explicitly requested a single real GRAM payment in a separate empty production application. The owner personally sent the payment; the SDK only created the invoice/address and queried the results. A separately authorized direct withdrawal was also checked after the owner funded the application. This is a historical control test, not part of the automatic suite and not a requirement for using the library.

25.12.2026 владелец явно согласовал одну реальную оплату GRAM в отдельном пустом приложении production. Владелец лично отправил средства; SDK только создал счёт/адрес и сверил результаты. После пополнения приложения владельцем отдельно проверен согласованный прямой вывод. Это историческая контрольная проверка, не часть автоматического прогона и не условие использования SDK.

- Invoice minimum per the live API: 0.0001 GRAM; the generated TON payment address required at least 0.01 GRAM. These limits can change. / Минимум счёта по живому API: 0,0001 GRAM; созданный адрес оплаты в сети TON требовал минимум 0,01 GRAM. Лимиты могут меняться.
- Real receipt: 0.05 GRAM gross, 0.04925 GRAM net; 0.00075 GRAM fee (1.5%). Application balance matched the net receipt. / Реальное зачисление: 0,05 GRAM до комиссии, 0,04925 GRAM после; комиссия 0,00075 GRAM (1,5%). Баланс приложения совпал с чистым зачислением.
- Invoice/payment status `paid`, transaction type `blockchain`, network `TON`, on-chain status `confirmed`. Payer details absent in this receipt; this does not establish blockchain anonymity. / Статусы счёта и платежа `paid`, тип транзакции `blockchain`, сеть `TON`, блокчейн-статус `confirmed`. В этой квитанции данные плательщика отсутствовали; это не доказывает анонимность блокчейна.
- The owner's sending wallet independently charged 0.15 GRAM for the withdrawal. It is not the receiving application fee. / Кошелёк отправителя отдельно удержал 0,15 GRAM за вывод. Это не комиссия получающего приложения.
- Initial authorized direct withdrawal request was rejected with HTTP 403 `operation_disabled`; the balance remained unchanged and lookup by client ID returned HTTP 404. When the owner enabled the operation, one explicitly authorized attempt with the same client ID was accepted. / Первоначальный согласованный запрос прямого вывода получил HTTP 403 `operation_disabled`; баланс не изменился, поиск по client ID вернул HTTP 404. После включения операции владельцем один явно согласованный запрос с тем же client ID был принят.
- Real GRAM/TON withdrawal: available 0.531037414 GRAM, transfer 0.381037414 GRAM, fee 0.15 GRAM. The API state changed from `CREATED` to `COMPLETED`; returned transaction hash present, destination matched, provider balance and holds reached zero. Owner separately confirmed exact receipt on their wallet. / Реальный вывод GRAM/TON: доступно 0,531037414 GRAM, выведено 0,381037414 GRAM, комиссия 0,15 GRAM. Статус API изменился с `CREATED` до `COMPLETED`; хеш присутствовал в ответе, получатель совпал, баланс и удержания стали равны нулю. Владелец отдельно подтвердил точное поступление в кошелёк.
- Production webhook delivery and API-driven production payouts were not exercised. Testnet signed webhook verification is a separate confirmed result. / Доставку боевых вебхуков и выплаты через API в production не проверяли. Подтверждённая проверка подписанных testnet-вебхуков — отдельный результат.
- Production partial payments, all currency/network pair combinations and their webhooks have not been independently proven. / Частичные оплаты production, все пары валют/сетей и соответствующие вебхуки независимо не подтверждены.

No credentials, personal identifiers, real production addresses or transaction hashes are included in this report. Historical test amounts are anonymized observations, not current prices, commissions or instructions to transfer money.

В этом отчёте нет учётных данных, личных идентификаторов, реальных адресов production или хешей транзакций. Приведённые суммы исторических проверок обезличены, не являются актуальными тарифами, курсами или указанием переводить средства.

## Limitations and references / Ограничения и источники

This audit is evidence for version 0.4.0 and the stated test conditions only. It is not certification of every application built on the SDK or of future provider behavior.

Аудит подтверждает результаты версии 0.4.0 только в указанных условиях. Он не является сертификацией всех приложений на SDK и не гарантирует дальнейшее поведение API поставщика.

Official references / Официальные источники:

- https://docs.xrocket.exchange/api/pay/reference/pay-rest-api
- https://pay.api.testnet.xrocket.exchange/api/docs-json
- https://docs.xrocket.exchange/api/pay/webhooks
