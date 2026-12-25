# Withdrawal preflight / Проверка вывода

## 1. Назначение / Purpose

**RU.** Прямой вывод с баланса приложения на блокчейн-адрес отличается от
внутренней выплаты xRocket по Telegram ID и от ссылки на подтверждение
вывода пользователем. Низкоуровневый прямой вывод — `create_withdrawal`.
Помощники `xrocket_pay.withdrawals` подготавливают только предварительный
расчёт и тело запроса; не отправляют деньги, не подписывают транзакции,
не создают адреса, не угадывают сети и не запускают автоматический вывод.

**EN.** A direct app-balance withdrawal to a blockchain address is distinct
from an internal Telegram-recipient payout and a user confirmation link.
`create_withdrawal` is the raw withdrawal operation. Optional helpers prepare
a read-only estimate and its request body, without sending funds, signing
transactions, creating addresses, guessing networks, or scheduling withdrawals.

## 2. Предварительный расчёт / Preflight estimate

```python
from xrocket_pay.withdrawals import quote_withdrawal, async_quote_withdrawal

# Existing open client / Открытый клиент выбранного окружения.
def preview(api):
    return quote_withdrawal(api, "0.01", asset="GRAM", network="TON",
                            minimum_received="0.01")

async def async_preview(api):
    return await async_quote_withdrawal(
        api, "0.01", asset="GRAM", network="TON", minimum_received="0.01"
    )

def show_preview(q):
    print(q.amount, q.fee, q.fee_asset)
    for debit in q.debits:
        print(debit.asset, debit.required, debit.available, debit.shortfall)
    print(q.ready, q.issues, q.quoted_at)
```

**RU.** Синхронный и async-помощники используют только чтение:
`list_currencies(kind="crypto")`, `get_withdrawal_quotas(network=..., asset=...)`,
`get_balances()`. Выбранная сеть сверяется с текущим каталогом актива и
передаётся без изменения. Суммы задаются точными десятичными строками, целыми
числами или `Decimal`; float не принимаются. Сумма не округляется и не
обрезается до допустимой точности: применяется минимум между текущей
квотой precision и 9 дробными знаками: схема ответа вывода описывает
усечение после девяти знаков, которое SDK предотвращает. Превышение
делает расчёт неготовым, даже если квота сообщает больше 9. Убираются
только незначащие нули, например 0.010000001000 → 0.010000001.

**EN.** The sync and async helpers use read-only calls:
`list_currencies(kind="crypto")`, `get_withdrawal_quotas(network=..., asset=...)`
and `get_balances()`. An explicitly selected network is checked against the
provider's currency catalogue and passed unchanged. Use decimal strings,
integers or Decimal, not binary floats. The requested amount is not rounded
or truncated. The effective cap is min(quota.precision, 9) fractional
digits: the withdrawal response schema describes truncation after nine
places, which the SDK avoids. Excessive precision yields
a non-ready quote even if the quota advertises more than 9. Only
insignificant trailing zeros may be removed, e.g. 0.010000001000 → 0.010000001.

| Field / Поле | Русский | English |
|---|---|---|
| `amount` | Запрошенная сумма, не обещание итогового пополнения | Proposed API withdrawal amount, not guaranteed final receipt |
| `minimum` | Минимальная сумма по активу и сети из API | Provider minimum for the asset and network |
| `minimum_received` | Необязательный, независимо проверенный минимум получателя. Не подтверждает поддержку приёма средств | Optional independently verified recipient deposit minimum; not a guarantee of deposit support |
| `fee`, `fee_asset` | Текущая комиссия вывода и её валюта по API | Current quoted withdrawal fee and currency |
| `precision` | Эффективная точность — min(precision из квоты, 9) | Effective precision — min(quota precision, 9) |
| `debits` | Предварительная сумма списания: сумма+комиссия в одной валюте или раздельные суммы в двух; при нулевой отдельной комиссии второй баланс не нужен | Conservative debit estimate: amount plus fee in the same asset, or separate balances if fee asset differs; a zero separate fee needs no second balance |
| `available` (в каждой записи / per debit) | Доступный баланс, не общий с удержаниями. Неизвестный баланс равен None, а не 0 | Spendable balance, not total plus held amounts. Missing required balance is None, not zero |
| `quoted_at` | Локальное UTC-время окончания чтения, не атомарный снимок | Local UTC completion of reads, not an atomic server snapshot |

**RU.** `ready` означает только успешную локальную проверку. При
`precision_exceeded`, `api_minimum_not_met`, `recipient_minimum_not_met`,
`balance_unavailable`, `insufficient_balance` он равен False, и формирование
тела запроса недоступно. Неподдерживаемая пара, испорченные суммы, дубликаты
важных балансов и некорректные данные вызывают `WithdrawalPreflightError`;
HTTP/API ошибки передаются приложению. Снимок не резервирует баланс/комиссию
и не устанавливает максимальную комиссию у сервера (в DTO создания такого
поля нет). У кошелька/биржи могут быть свои требования к сумме, сети и memo.

**EN.** `ready` is only a local snapshot check. Any issue
(`precision_exceeded`, `api_minimum_not_met`, `recipient_minimum_not_met`,
`balance_unavailable`, `insufficient_balance`) makes it false and disables the
body builder. Unsupported pairs, invalid decimals, relevant balance
duplicates and malformed data raise `WithdrawalPreflightError`; ordinary
HTTP/API errors propagate. The estimate does not reserve balance or fix a
fee, and the create DTO has no documented server-side maximum-fee field.
A recipient wallet or exchange may independently require minimum amounts,
particular deposit networks or memo/tag.

### Offline calculation / Чистый расчёт без сети

```python
from decimal import Decimal
from xrocket_pay.withdrawals import calculate_withdrawal_quote

# All monetary values below are illustrative, not live quotas.
# Все значения ниже условные, не актуальные лимиты.
q = calculate_withdrawal_quote(
    "0.01", asset="GRAM", network="TON", minimum_received="0.01",
    currencies=[{"code": "GRAM", "kind": "crypto", "networks": [{"code": "TON"}]}],
    quotas={"withdrawMinSize": "0.000000001", "withdrawFee": "0.15",
            "withdrawFeeAsset": "GRAM", "precision": 9},
    balances={"balances": [{"asset": "GRAM", "available": "0.05"}]},
)
assert not q.ready
assert q.debits[0].required == Decimal("0.16")
assert q.debits[0].shortfall == Decimal("0.11")
assert q.quoted_at is None
```

**RU.** Например, при заданных в фикстуре 0.01 GRAM запрашиваемой суммы,
0.15 GRAM комиссии и 0.05 GRAM доступного остатка не хватает 0.11 GRAM.
Решать это незаметным изменением суммы, сети или адресата нельзя.
`WithdrawalQuote` и `WithdrawalDebit` — неизменяемые объекты; чистая
`calculate_withdrawal_quote` не читает API. Для реальных значений используйте
свежий предварительный расчёт.

**EN.** In this synthetic snapshot a 0.01 GRAM withdrawal plus a 0.15 GRAM fee
requires 0.16 GRAM, leaving a 0.11 GRAM shortfall with 0.05 GRAM available.
Never resolve this by silently changing the amount, network or destination.
`WithdrawalQuote` and `WithdrawalDebit` are immutable data objects; pure
`calculate_withdrawal_quote` does no I/O. Refresh to obtain actual values.

## 3. Явное подтверждение и сверка / Explicit confirmation and reconciliation

**RU.** Для интеграции сначала используйте testnet. На production покажите
уполномоченному оператору точный адрес, актив, сеть, сумму, текущую расчётную
комиссию и необходимые списания, получите явное подтверждение.
Проверьте адрес средствами выбранного блокчейна, сеть приёма и memo/tag;
helper выполняет только базовую проверку формата и не выводит memo.
Не отправляйте на адрес, требующий tag, если API не поддерживает его.
Перечитайте расчёт непосредственно перед отдельно подтверждаемым вызовом.
При изменении параметров или доступного остатка требуется новое согласование.
Сервер может отклонить операцию или применить другую комиссию; оценка не
гарантирует зачисление.

**EN.** Test on testnet first. In production, present the exact destination,
asset, network, requested amount, estimated fee and debits to an authorized
operator for explicit approval. Independently validate the address for the
chain, the recipient's deposit network and any memo/tag requirement. The
builder checks basic address formatting only and does not infer a memo.
Do not use a destination requiring a tag unless the API expressly supports
one. Re-read the estimates immediately before separately authorized
submission. If parameters or balance conditions have changed, obtain renewed
approval. The processor may reject the operation or change its fee; the
estimate cannot guarantee the final deposit.

```python
def build_approved_withdrawal(quote, approved_address, stored_client_id):
    # Call only after app-level confirmation; builds data, not a transfer.
    # Только после подтверждения; формирует данные, но не вывод.
    return quote.withdrawal_body(address=approved_address,
                                 client_withdrawal_id=stored_client_id,
                                 confirm=True)
```

**RU.** Сохраните неизменяемое намерение вывода, параметры, согласие,
уникальный `clientWithdrawalId`, приложение и окружение в собственной БД.
Только отдельный авторизованный сценарий вызывает `api.create_withdrawal(body)`
или async-эквивалент. При тайм-ауте, 5xx или неизвестном результате
не повторяйте вывод вслепую: сначала `get_withdrawal(client_withdrawal_id=...)`.
Отсутствие результата сразу после сбоя не доказывает, что операция не
появится позже. Сохраняйте ответный `withdrawalId`; он и проверенный callback
payload помогают сопоставить webhook. Не все ответы и webhook содержат
clientWithdrawalId. Известные статусы `CREATED`, `COMPLETED`, `FAIL`;
отсутствующий или неизвестный статус — не успех. Хеш транзакции отдельно
не доказывает финальность блокчейна. Проверяйте подписи webhook, сверяйте
только свои операции и идемпотентно учитывайте их в БД. SDK не хранит реестр
и не повторяет денежные операции автоматически.

**EN.** Durably store each immutable withdrawal intent, parameters,
approval, unique client withdrawal ID, app and environment. Only a separate
authorized workflow may explicitly call `api.create_withdrawal(body)` or its
async equivalent. On timeout, 5xx or unknown outcome, reconcile via
`get_withdrawal(client_withdrawal_id=...)`; do not blindly repeat the
withdrawal. A missing lookup immediately after uncertainty does not prove
that a write cannot later appear. Store the returned `withdrawalId`, which
can correlate verified webhooks together with callback payload; not every
response/event echoes clientWithdrawalId. Known statuses are `CREATED`,
`COMPLETED`, `FAIL`; missing or unknown status is not success. A transaction
hash alone is not final blockchain confirmation. Verify webhook signatures,
correlate your own operations and update accounting idempotently. The SDK
does not persist your ledger or automatically retry financial writes.

## 4. Tests / Тесты

```sh
python -m pytest -q tests/test_withdrawal_preflight.py
```

Tests use synthetic fixtures and HTTPX MockTransport only; no real user
wallet, token, or blockchain is needed. / Тесты используют условные данные
и HTTPX MockTransport; реальный кошелёк, токен или блокчейн не нужны.

**Sources / Источники:** [Current REST methods](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api),
[withdrawal response precision](https://docs.xrocket.exchange/api/pay/reference/http/withdrawal-controller-get-withdrawal),
[withdrawal events](https://docs.xrocket.exchange/api/pay/webhooks/withdrawal),
[separate user-confirmation link](https://docs.xrocket.exchange/api/pay/reference/http/withdrawal-links-controller-create-withdrawal-link),
[bundled endpoint manifest](../src/xrocket_pay/endpoint_manifest.json).
