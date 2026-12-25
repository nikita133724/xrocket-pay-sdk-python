# SDK architecture / Архитектура SDK

## English

The library implements the documented xRocket Pay Current REST operations, not the legacy transport or the separate Exchange API. It supports Python 3.11+ and uses HTTPX as its only direct runtime dependency. Both clients expose the same documented methods; all optional helpers operate on explicitly supplied client instances.

| Layer | Responsibility |
|---|---|
| `xrocket_pay._api`, `types.py`, `endpoint_manifest.json` | 42 named endpoint methods, correct wire names, typed request/response shapes, and local API reference. |
| `_transport.py`, `errors.py`, `config.py` | HTTPS, explicit testnet/production, bearer authentication for private operations, exact Decimal strings, timeouts, safe read retries, bounded response parsing and errors. |
| `pricing.py`, `checkout.py`, `invoice_options.py`, `invoice_summary.py` | Explicit price/fee calculation, one fixed invoice or direct address, read-only payment evidence, open/multi-payment summary. |
| `withdrawals.py`, `payouts.py`, `swaps.py` | Preflight, documented limits, exact amounts, available balance and result correlation. A quote never moves money. |
| `identifiers.py`, `pagination.py` | Stable merchant IDs and bounded cursor traversal without hidden network loops. |
| `webhooks.py`, `telegram.py` | Signature verification and provider event classification; optional message formatting, without automatic delivery. |
| `cli.py`, `llms.txt` | Offline CLI help and machine-readable reference for developers and AI tools. |

A merchant owns its order database, token storage, user notifications, reconciliation decisions, retries after process restarts and business fulfillment. A successful HTTP response may describe a still-processing financial operation. Always compare against the original persisted operation and confirm terminal provider state before acting.

The test suite uses synthetic data and mocked HTTP; optional testnet tools are separate from the installed package and must not run against production. The public release contains no real credentials or runtime financial records. See [production guide](production.md), [test report](test_report.md), [release guide](release.md) and [security policy](../SECURITY.md).

## Русский

Библиотека реализует документированные операции REST xRocket Pay Current, а не Legacy и не отдельную биржу Exchange. Требуется Python 3.11+; единственная прямая зависимость — HTTPX. У синхронного и асинхронного клиентов одинаковые методы, а дополнительные помощники используют явно переданный клиент.

| Слой | За что отвечает |
|---|---|
| `xrocket_pay._api`, `types.py`, `endpoint_manifest.json` | 42 именованных метода API, точные имена параметров, типы запросов и ответов, локальная справка. |
| `_transport.py`, `errors.py`, `config.py` | HTTPS, явное окружение, Bearer для приватных методов, точные суммы Decimal, таймауты, ограниченные повторы чтения, проверка ответов и ошибок. |
| `pricing.py`, `checkout.py`, `invoice_options.py`, `invoice_summary.py` | Явный расчёт цены и комиссии, один фиксированный счёт или адрес, проверка платежей чтением, сводка открытых и многоразовых счетов. |
| `withdrawals.py`, `payouts.py`, `swaps.py` | Предварительная проверка, ограничения API, точные суммы, доступный баланс и сверка результатов. Котировка ничего не списывает. |
| `identifiers.py`, `pagination.py` | Стабильные идентификаторы операций и ограниченная пагинация без скрытого опроса. |
| `webhooks.py`, `telegram.py` | Проверка подписи, классификация событий и опциональное оформление сообщений, без автоматической отправки. |
| `cli.py`, `llms.txt` | Локальная справка CLI и машиночитаемая документация для разработчиков и ИИ. |

Разработчик хранит свою базу заказов и секреты, отправляет уведомления, решает, когда сверять операции и как восстанавливаться после перезапуска, и управляет выдачей услуги. Успешный HTTP-ответ может означать только принятие финансового запроса. Перед изменением бизнес-состояния сверяйте исходную сохранённую операцию и её окончательный статус в API.

Тесты используют синтетические данные и mock HTTP; опциональные тестнет-инструменты отделены от устанавливаемого пакета и не предназначены для запуска на production. В публичном релизе нет рабочих ключей и реальных финансовых записей. См. [интеграция в production](production.md), [отчёт о проверках](test_report.md), [руководство по выпуску](release.md), [политика безопасности](../SECURITY.md).
