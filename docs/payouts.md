# Mass payout planning and reconciliation / Планирование массовых выплат

Current Pay's mass-payout request takes **one top-level asset** and from one
to 500 entries. A request to different currencies requires separate plans and
separate explicit decisions; the helper will never split a batch into
financial requests. Each configured recipient is a positive decimal
Telegram user ID string. The helper supplies `targetType="telegram_user_id"`.
Use a unique, stable merchant ID per **intended payout**, including across
separate batches and ordinary payouts.

В текущем API один актив на массовый запрос и 1–500 записей. Для разных
валют разработчик сам составляет отдельные планы, отправляет их только
после явного решения. На этапе создания указывается именно Telegram ID.
Каждому отдельному намерению выплатить деньги нужен свой устойчивый
`clientPayoutId`. Не используйте новый ID для повторной попытки.

## Read-only plan / План без перевода

```python
from decimal import Decimal
from xrocket_pay.payouts import PayoutEntry, plan_mass_payouts, reconcile_mass_payouts

# IDs are illustrative; in an app use real, durably persisted merchant IDs.
rows = [
    PayoutEntry(target="12345678", amount="0.10", client_payout_id="reward-fixture-1"),
    PayoutEntry(target="87654321", amount="0.20", client_payout_id="reward-fixture-2"),
]
plan = plan_mass_payouts(client, asset="USDT", payouts=rows)
assert plan.total == Decimal("0.30")
print(plan.available, plan.balance_sufficient, plan.fee_estimate)
```

`plan_mass_payouts` makes only the authenticated balance GET.
`async_plan_mass_payouts` performs the same one awaited read.
`calculate_mass_payout_plan(asset=..., payouts=..., balances=...)` uses an
already supplied snapshot without any I/O. Invalid entries are rejected
before any read. The planner uses documented **available** balances;
total balance and amounts on hold are not spendable. Missing asset balance is
unknown, not zero; an insufficient or unknown snapshot prevents preparing a
confirmed body.

The aggregate amount is calculated using bounded exact decimal arithmetic
without modifying individual amounts or depending on the application's
decimal precision. Accept fixed-point decimal strings or Decimal, not binary
floats. The helper uses conservative syntax and size limits (including the
portable client ID format in [identifiers.md](identifiers.md)); unusual
documented inputs, optional callback metadata, and other raw request options
remain available directly through the SDK.

**Fee uncertainty.** The current payout DTO does not provide a payout fee
quote. The app invoice-receipt percentage is not a payout quote. Therefore
`plan.fee_estimate` is None (unknown), not zero. Balance sufficiency means the
available snapshot covers the nominal sum only. It guarantees neither
server permission, recipient eligibility, asset precision, fees, later
availability nor successful payment. `quoted_at` is the local UTC read
completion time; a supplied snapshot has no inferred timestamp.

В плане `fee_estimate=None` означает неизвестную комиссию, а не бесплатный
перевод. Процент комиссии за приём оплаты не переносится на выплаты.
Суммы не округляются, баланс проверяется по `available`, остаток не
резервируется. Это лишь предварительная проверка, не подтверждение
платёжеспособности или успешной отправки. Поля планов и результатов
не раскрывают в repr() получателей, идентификаторы или описание, но явный
доступ и обычная сериализация сохраняют эти данные: не выводите их в
небезопасные логи.

## Explicit submission / Явная отправка

After the authorized operator has reviewed the exact recipients, amounts,
asset and fee uncertainty, the application may construct a fresh request with
`plan.payout_body(confirm=True)`. The helper returns a dictionary; it does
not call the API. Save the original intended payouts, merchant IDs, app and
environment durably first. Use the existing raw `client.create_mass_payouts(body)`
only as an explicit action. Do not retry a batch on a transport error.

Перед явной отправкой покажите оператору адресатов, сумму каждой выплаты,
валюту и неизвестность комиссии. Подтверждение в helper только разрешает
сформировать тело запроса, а не вызывает API. Сохраните параметры намерений
до вызова, обеспечьте уникальность ID в БД и окончательное подтверждение.
Обход SDK не управляет транзакциями вашей базы.

## Reconciliation / Сверка

```python
# response is the authenticated, recorded result of the explicit write.
result = reconcile_mass_payouts(plan, response)
for outcome in result.outcomes:
    # Persist per-entry state; keep private identifiers out of general logs.
    print(outcome.status)
if result.requires_reconciliation:
    # Read the original operation by each retained clientPayoutId.
    # No automatic resubmission or new client ID.
    pass
```

The parser first checks the same response contract as the transport.
It matches entries by merchant ID and preserves input order in the result.
Successful records contain an internal xRocket user ID, which is not the
original Telegram ID; do not compare these different identifiers. Rejected
records carry the submitted recipient. The SDK checks the amount and asset
where those fields are returned and does not infer a merchant identity from
order or equal amounts. Missing IDs or undocumented status values require
manual reconciliation; a contradictory batch yields manual outcomes rather
than treating its records as successful. The original response remains in
the application's control.

Normalized statuses: `finished`, `pending`, `failed` (known provider
statuses), `rejected` (entry rejected in this request), `manual` (identity,
status or response not established). Rejection of this attempt does not
prove that an earlier attempt never settled. Even `finished` is a statement
about observed authenticated provider data, not a local accounting commit.
Always preserve provider payout ID and compare the retained original
operation using `client.get_payout(client_payout_id=...)` or its async
equivalent after uncertain results. Never auto-resubmit a whole or partial
batch, issue a new client ID, or rely on a response parsed from an unverified
source. Application owners must maintain durable, idempotent accounting.

Сверка возвращает записи по исходному порядку, но сопоставляет только по
clientPayoutId, а не по позиции и сумме. В успешной записи target — внутренний
ID xRocket, а не Telegram. Ошибка этой попытки не доказывает отсутствия
перевода по предыдущей. При неизвестном статусе или отсутствующем ID,
ненадёжных или противоречивых данных нужна ручная сверка по сохранённому
идентификатору через get_payout. Даже при частичном результате помощник не
повторяет финансовые операции. Персистентные состояния и повторная сверка
после рестарта лежат на приложении.

Official references: [mass payout endpoint](https://docs.xrocket.exchange/api/pay/reference/http/mass-payouts-controller-create-mass-payouts),
[payout event and identity fields](https://docs.xrocket.exchange/api/pay/webhooks/payout),
[bundled schema](../src/xrocket_pay/endpoint_manifest.json).
