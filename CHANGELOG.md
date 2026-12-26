# Changelog / История изменений

This project tracks the documented xRocket Pay Current API. Version numbers describe the SDK itself, not the provider's API version. The package is independent and under MIT license.

Проект ориентирован на документированный xRocket Pay Current API. Номера версий относятся к SDK, а не к версии API поставщика. Пакет независимый, распространяется по лицензии MIT.

## 0.4.2 — 2026-12-26

[PyPI](https://pypi.org/project/xrocket-pay-sdk/0.4.2/) · [GitHub](https://github.com/nikita133724/xrocket-pay-sdk-python/releases/tag/v0.4.2)

```bash
python -m pip install xrocket-pay-sdk==0.4.2
```

**English**

- Normalize overflow from excessively large numeric timeouts and pricing-cache TTLs into validation errors in both clients.
- Strengthen finite Decimal exponent validation and type narrowing across monetary helpers.
- Improve typing and validation in checkout restoration, pagination, invoice summaries, payouts, withdrawals and diagnostic errors.
- Add regression cases for extreme timeout and TTL values. Offline verification: 1708 tests and 409 subtests passed. The 42 REST operations and explicit financial-write retry policy remain unchanged.

**Русский**

- Слишком большие числовые тайм-ауты и сроки жизни кэша теперь приводят к обычным ошибкам валидации в обоих клиентах.
- Усилена проверка показателя степени Decimal и уточнены типы денежных помощников.
- Улучшены типизация и проверки восстановления checkout, пагинации, сводок счетов, выплат, выводов и диагностических ошибок.
- Добавлены регрессионные проверки предельных тайм-аутов и TTL. Офлайн: 1708 тестов и 409 подтестов пройдены. Все 42 REST-операции и политика явных денежных запросов без автоматического повтора сохранены.

## 0.4.1 — 2026-12-25

Published on [PyPI](https://pypi.org/project/xrocket-pay-sdk/0.4.1/) and [GitHub](https://github.com/nikita133724/xrocket-pay-sdk-python/releases/tag/v0.4.1).

Опубликовано в [PyPI](https://pypi.org/project/xrocket-pay-sdk/0.4.1/) и на [GitHub](https://github.com/nikita133724/xrocket-pay-sdk-python/releases/tag/v0.4.1).

```bash
python -m pip install xrocket-pay-sdk==0.4.1
```

**English**

- Accept both documented payout recipient namespaces in verified responses, while requiring Telegram user IDs for new payouts. Strengthen correlation of amounts, currencies, identifiers and response status for financial operations.
- Improve checkout and invoice evidence validation, including bounded evidence, optional fields, expiry and transaction hashes.
- Improve pagination bounds, withdrawal precision, payout reconciliation, optional filters and runtime request/response validation.
- Clarify verified webhook and Telegram notification semantics; optional operation descriptions are passed to xRocket without assuming the provider will display them to recipients.
- Add configurable per-operation HTTP timeouts, for both clients, without changing retry policy. Restore runtime introspection of public type hints.
- Keep payment writes explicit and never automatically replay an ambiguous financial operation. Merchant persistence, fulfillment and authorization remain the integrating application's responsibility.
- Final offline suite passed 1703 tests and 407 subtests. GitHub CI passed Python 3.11–3.14; fresh PyPI installation and identical release archives were verified. See [the verification report](docs/test_report.md).

**Русский**

- Поддержаны обе документированные формы идентификатора получателя в подтверждённых ответах о выплатах; новые выплаты принимают Telegram user ID. Усилена сверка сумм, валют, идентификаторов и статусов денежных операций.
- Улучшены проверка checkout и доказательств платежа, обработка необязательных полей, сроков действия, хешей транзакций и ограничений объёма.
- Улучшены границы пагинации, точность выводов, сверка выплат, необязательные фильтры и валидация запросов/ответов.
- Уточнена семантика подтверждённых вебхуков и Telegram-уведомлений; описание операции передаётся xRocket, но его отображение зависит от провайдера.
- Добавлены настраиваемые HTTP-тайм-ауты отдельных методов для обоих клиентов без смены политики повторов. Восстановлена интроспекция публичных аннотаций типов.
- Денежные запросы остаются явными: неоднозначный результат не приводит к автоматическому повтору. Хранение данных продавца, выдача услуг и авторизация остаются ответственностью интегрирующего приложения.
- Финальная офлайн-проверка: 1703 теста и 407 подтестов пройдены. GitHub CI прошёл на Python 3.11–3.14; подтверждены чистая установка из PyPI и идентичность архивов релиза. См. [отчёт о проверках](docs/test_report.md).

## 0.4.0 — 2026-12-25

Published on [PyPI](https://pypi.org/project/xrocket-pay-sdk/0.4.0/) and [GitHub](https://github.com/nikita133724/xrocket-pay-sdk-python/releases/tag/v0.4.0).

Опубликовано в [PyPI](https://pypi.org/project/xrocket-pay-sdk/0.4.0/) и на [GitHub](https://github.com/nikita133724/xrocket-pay-sdk-python/releases/tag/v0.4.0).

```bash
python -m pip install xrocket-pay-sdk==0.4.0
```

**English**

- Strengthen response/request correlation for monetary operations and keep testnet/production selection fixed for the lifetime of a client.
- Validate withdrawal confirmation links. Add filtered deprecation and sunset diagnostics for deprecated cheque endpoints.
- Expand fixed-price checkout with documented optional invoice fields, keeping the quoted amount and order identity immutable.
- Offer read-only swap and payout preflight helpers and invoice payment summaries; execution and merchant accounting remain explicit application responsibilities.
- Clarify documented webhook status finality, including manual-review states. Unknown statuses never imply a successful operation.
- Keep keys, customer data and raw financial payloads out of SDK technical diagnostics.
- Final offline suite passed 1331 tests and 407 subtests. The published PyPI source archive passed the same suite, and GitHub CI passed Python 3.11–3.14.
- Verified fresh installation from both PyPI and the GitHub tag, CLI, package metadata and dependencies. See [the verification report](docs/test_report.md) for precise coverage and the limitations of dependency/static security checks.

**Русский**

- Усилено сопоставление ответа с исходным запросом денежных операций. Выбранное testnet/production остаётся неизменным на протяжении всей жизни клиента.
- Проверяются ссылки подтверждения вывода. Добавлена отфильтрованная диагностика deprecation и sunset для устаревающих методов чеков.
- Фиксированный checkout расширен документированными необязательными полями счёта; согласованная сумма и идентификатор заказа остаются неизменными.
- Добавлены предварительные проверки обменов и выплат только на чтение и сводки платежей по счетам. Выполнение денежных операций и учёт продавца остаются явной ответственностью приложения.
- Уточнена финальность документированных статусов вебхуков, включая состояния, требующие ручной проверки. Неизвестный статус не означает успешную операцию.
- Техническая диагностика SDK не включает ключи, данные клиентов и необработанные финансовые ответы.
- Финальная офлайн-проверка: 1331 тест и 407 подтестов пройдены. Опубликованный исходный архив PyPI прошёл тот же набор, GitHub CI — Python 3.11–3.14.
- Проверены чистая установка из PyPI и тега GitHub, CLI, метаданные пакета и зависимости. Точный объём проверок и ограничения аудита зависимостей/статического анализа описаны в [отчёте](docs/test_report.md).

## 0.3.0

Internal development milestone; not published on PyPI or as a GitHub Release.

Внутренняя версия разработки; не публиковалась на PyPI и в GitHub Releases.

**English**

- Add local command-line reference, all 42 API signatures, machine-readable manifest and AI integration reference.
- Improve checkout reconciliation with bounded pagination, internal payment verification and server-side record serialization.
- Support one invoice with a validated official link and a direct payment address.
- Provide immutable client configuration, bounded cursor helpers, opt-in safe technical logging and typed verified webhook metadata.
- Strengthen mass payout response identity checks and reject duplicate JSON keys.
- Offline suite passed 992 tests and 407 subtests. Installed the wheel in a fresh environment and checked CLI.

**Русский**

- Добавлены локальный справочник командной строки, сигнатуры всех 42 API-операций, машиночитаемый манифест и руководство для интеграции с ИИ.
- Улучшена сверка checkout: ограниченная пагинация, проверка оплаты из внутреннего баланса и серверная сериализация записи.
- Один счёт может иметь проверенную официальную ссылку и прямой адрес оплаты.
- Добавлены неизменяемая конфигурация клиента, ограниченные курсорные помощники, безопасное добровольное техническое логирование и типизированные метаданные проверенных вебхуков.
- Усилена проверка идентификаторов ответов массовых выплат и отклонение повторных JSON-ключей.
- Офлайн пройдены 992 теста и 407 подтестов. Wheel установлен в чистое окружение, CLI проверен.

## 0.2.0

Internal development milestone; not published on PyPI or as a GitHub Release.

Внутренняя версия разработки; не публиковалась на PyPI и в GitHub Releases.

**English**

- Add fixed-price checkout with network discovery, exact amount and fee controls, payment verification and underpayment notification.
- Add withdrawal preflight for asset/network minimum, precision, fee and available balance.
- Add deterministic merchant operation identifiers and callback correlation guidance.
- Offline suite passed 576 tests and 407 subtests. Controlled real GRAM/TON receipt and withdrawal were verified.

**Русский**

- Добавлен фиксированный checkout с определением доступных сетей, точной суммой и контролем комиссии, проверкой оплаты и уведомлением о недоплате.
- Добавлена предварительная проверка вывода: минимальная сумма актива/сети, точность, комиссия и доступный баланс.
- Добавлены детерминированные идентификаторы операций продавца и руководство по сопоставлению callback.
- Офлайн пройдены 576 тестов и 407 подтестов. Отдельно проверены согласованные контрольные реальные зачисление и вывод GRAM/TON.

## 0.1.0

Internal development milestone; not published on PyPI or as a GitHub Release.

Внутренняя версия разработки; не публиковалась на PyPI и в GitHub Releases.

**English**

- Independent sync and async HTTPX clients for all 42 documented Current Pay REST operations.
- Decimal monetary values, application fees and pricing cache, signed webhook verification, optional Telegram formatting, testnet fixture tools and typed schemas.
- Offline suite passed 440 tests and 407 subtests. Controlled sandbox operations and signed webhook delivery were verified.

**Русский**

- Независимые синхронные и асинхронные HTTPX-клиенты для всех 42 документированных REST-операций Current Pay.
- Денежные значения Decimal, комиссии приложения, кэширование курсов, проверка подписанных вебхуков, необязательное оформление сообщений Telegram, инструменты testnet-стенда и типизированные схемы.
- Офлайн пройдены 440 тестов и 407 подтестов. Проверены контролируемые тестнет-операции и доставка подписанных вебхуков.
