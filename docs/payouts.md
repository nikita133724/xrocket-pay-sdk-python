# Mass payout planning and reconciliation / Планирование массовых выплат

## 1. Назначение / Purpose

**RU.** Current Pay принимает один актив верхнего уровня на пакет из
1–500 записей. По разным валютам составляйте отдельные планы и принимайте
отдельные решения; помощник сам не разбивает пакет на денежные запросы.
Получатель в запросе — положительный десятичный Telegram ID строкой,
`targetType="telegram_user_id"`. У каждой отдельной выплаты нужен свой
устойчивый `clientPayoutId`, уникальный также среди отдельных выплат и
других пакетов приложения. Повторять операцию с новым ID нельзя.

**EN.** Current Pay accepts one top-level asset per batch of 1–500 entries.
For multiple currencies, prepare separate plans and make separate explicit
decisions; the helper will never split a batch into financial requests.
Each request recipient is a positive decimal Telegram user ID string,
`targetType="telegram_user_id"`. Assign each intended payout a stable
`clientPayoutId`, unique across both mass and single payouts in the app.
Do not replace an operation ID just to retry.

## 2. Предварительный план / Read-only plan

```python
from decimal import Decimal
from xrocket_pay.payouts import (
    PayoutEntry, calculate_mass_payout_plan,
    plan_mass_payouts, async_plan_mass_payouts,
)

# Synthetic records and balance / Условные записи и остаток.
rows = [
    PayoutEntry(target="12345678", amount="0.10", client_payout_id="reward-fixture-1"),
    PayoutEntry(target="87654321", amount="0.20", client_payout_id="reward-fixture-2"),
]
fixture_plan = calculate_mass_payout_plan(
    asset="USDT", payouts=rows,
    balances={"balances": [{"asset": "USDT", "available": "1.00"}]},
)
assert fixture_plan.total == Decimal("0.30")
assert fixture_plan.available == Decimal("1.00")
assert fixture_plan.balance_sufficient
assert fixture_plan.fee_estimate is None

# Real app: provide a list of your durably stored payout intents.
# Приложение передаёт собственный список сохранённых намерений.
def preview(client, payouts):
    return plan_mass_payouts(client, asset="USDT", payouts=payouts)

async def async_preview(client, payouts):
    return await async_plan_mass_payouts(client, asset="USDT", payouts=payouts)
```

**RU.** `plan_mass_payouts` делает только авторизованный GET баланса,
`async_plan_mass_payouts` — такой же async-запрос.
`calculate_mass_payout_plan(asset=..., payouts=..., balances=...)` работает с
готовым снимком без I/O. Неверные записи отклоняются до чтения.
Используется именно `available`, а не общий баланс с удержаниями.
Неизвестный баланс равен None, а не нулю; при его отсутствии или
недостатке нельзя подготовить подтверждённое тело запроса.
Используйте Decimal или строки фиксированной десятичной записи, не float.
Итоговая сумма вычисляется точно без округления отдельных выплат и не
зависит от внешней точности Decimal. Можно указать необязательное
`description`. В helper консервативные границы длины и формат ID из
[identifiers.md](identifiers.md). Иные допустимые поля сырого API
(например callback) остаются доступны через обычные SDK-методы.

**EN.** `plan_mass_payouts` performs only the authenticated balance GET;
`async_plan_mass_payouts` does the same awaited read.
`calculate_mass_payout_plan(asset=..., payouts=..., balances=...)`
validates a supplied snapshot without I/O. Invalid entries are rejected
before any read. The check uses `available`, not total balance plus holds.
A missing asset balance is None, not zero; an insufficient or unknown
balance prevents creating a confirmed request body.
Use Decimal or fixed-point decimal strings, never floats. The total is
computed exactly without rounding individual entries or depending on the
app's Decimal precision. Optional `description` is supported. The helper uses
conservative input limits and the portable [ID profile](identifiers.md);
other valid raw API options such as callback metadata remain available
through ordinary SDK methods.

**RU.** В одиночной и массовой выплате `description` — необязательное
описание от отправителя. В [официальной OpenAPI-схеме](https://pay.api.xrocket.exchange/api/docs-json)
нет отдельного поля для текста или отключения Telegram-уведомления
получателя. Отображение описания в уведомлении xRocket не гарантируется
документацией. `callback` предназначен для webhook приложения, а не для
сообщений получателю. Собственное уведомление вашего бота оформляйте отдельно
после подтверждённого завершения выплаты, с необходимым согласием получателя
и идемпотентной обработкой события.

**EN.** For both single and mass payouts, optional `description` is
sender-supplied payout metadata. The
[official OpenAPI schema](https://pay.api.xrocket.exchange/api/docs-json)
does not expose a separate recipient Telegram message or notification toggle,
and does not guarantee that the description appears in xRocket's notification.
The `callback` field controls the application's webhook, not recipient
messages. Format your own bot notification separately after verified settlement,
with appropriate recipient consent and idempotent event handling.

**RU.** `MassPayoutPlan` содержит записи, актив, `total`, `available`,
`balance_sufficient`, `quoted_at` и `fee_estimate=None`. None —
неизвестная комиссия, не обещание бесплатного перевода. DTO выплат не
предоставляет расчёт комиссии; процент приёма платежей сюда не переносится.
Достаточный баланс покрывает только номинальную сумму: он не гарантирует
разрешения операции, допустимости получателя, точности актива, отсутствия
комиссии, доступности средств позже или успешной выплаты. `quoted_at` —
локальное UTC-время окончания чтения; у чистого расчёта оно None.

**EN.** `MassPayoutPlan` exposes entries, asset, `total`, `available`,
`balance_sufficient`, `quoted_at` and `fee_estimate=None`. None means an
unknown payout fee, never zero. The payout DTO does not quote payout fees;
the app's invoice-receipt percentage is not a payout quote. Covering the
nominal amount guarantees neither provider permission, recipient eligibility,
asset precision, fees, later availability nor successful payment.
`quoted_at` is local UTC read completion; it is None for pure calculations.

## 3. Явная отправка / Explicit submission

```python
def build_approved_payout_body(plan):
    # Authorized app-level review must have occurred.
    # Оператор уже проверил и подтвердил условия в приложении.
    return plan.payout_body(confirm=True)
```

**RU.** Оператор должен подтвердить точные адресаты, суммы, актив и неизвестную
комиссию. Сохраните бизнес-намерения, параметры, уникальные ID, окружение
и приложение в своей БД до отправки. `payout_body(confirm=True)` только
формирует новый словарь, не вызывает API. При неготовом балансе или
неподтверждённом запросе будет `PayoutPlanningError`.
Только отдельный авторизованный сценарий вызывает
`client.create_mass_payouts(body)` либо async-эквивалент. При сетевой ошибке
никогда не повторяйте весь пакет вслепую.

**EN.** The authorized operator must review exact recipients, amounts,
asset and fee uncertainty. Durably record the intended payouts, immutable
parameters, unique IDs, environment and app before submission.
`payout_body(confirm=True)` builds a new dictionary only; it performs no
request. An unavailable/insufficient balance or absent confirmation raises
`PayoutPlanningError`. Only a separate authorized workflow calls raw
`client.create_mass_payouts(body)` or its async equivalent. Never blindly
resubmit a batch after a transport failure.

## 4. Сверка / Reconciliation

```python
from xrocket_pay.payouts import reconcile_mass_payouts

# A test response only / Только условный ответ.
fixture_response = {
    "successPayouts": [
        {"payoutId": "fixture-payout-1", "clientPayoutId": "reward-fixture-1",
         "target": "41", "targetType": "user_id", "asset": "USDT",
         "amount": "0.10", "status": "finished"},
    ],
    "errorPayouts": [
        {"clientPayoutId": "reward-fixture-2", "target": "87654321",
         "targetType": "telegram_user_id", "amount": "0.20",
         "reason": {"type": "/api/problems/fixture", "title": "Fixture",
                    "status": 400, "detail": "Fixture", "instance": "fixture",
                    "kind": "validation"}},
    ],
}
result = reconcile_mass_payouts(fixture_plan, fixture_response)
assert [o.status for o in result.outcomes] == ["finished", "rejected"]
assert result.requires_reconciliation
assert not result.all_finished
```

**RU.** Чистая `reconcile_mass_payouts` сначала проверяет контракт ответа:
суммы, активы, количество записей и тип получателя. Сопоставление делается
только по clientPayoutId, результат возвращается в исходном порядке.
Успешная запись может содержать исходный Telegram ID (`targetType="telegram_user_id"`),
который должен точно совпасть с запросом, либо непрозрачный внутренний ID xRocket
(`targetType="user_id"`); отклонённые записи содержат исходный Telegram ID.
Значения provider_target и provider_target_type в успешном результате сохраняют
тип полученного ID. Username не используется для сопоставления.
Нельзя сопоставлять записи по позиции или одинаковой сумме. При отсутствующем
ID, неизвестном статусе или несовпадающем явно переданном описании нужна
ручная сверка. Противоречивый пакет целиком даёт состояние manual, а не
подтверждение платежей. Приложение хранит оригинальный авторизованный ответ.

**EN.** Pure `reconcile_mass_payouts` first validates the shared response
contract: amounts, assets, multiplicity and target kind. It correlates only
by explicit client ID; returned outcomes are ordered like the original plan.
Success may echo the submitted Telegram ID
(`targetType="telegram_user_id"`), which must match exactly, or return an
opaque resolved xRocket ID (`targetType="user_id"`). Rejected rows echo
the submitted Telegram recipient. Successful outcomes retain
provider_target and provider_target_type so applications do not equate the
two namespaces. A username is never used for correlation. The parser never guesses
an identity from order or equal amounts. Missing IDs, unknown statuses or
a conflicting echoed description require manual reconciliation. An
inconsistent batch yields manual outcomes throughout rather than confirmation.
Keep the original authenticated response under the app's control.

| Status / Статус | Русский | English |
|---|---|---|
| `finished` | Наблюдается завершённая выплата по данным поставщика | Provider reports completed payout |
| `pending` | Операция ещё не подтверждена как завершённая | Not yet observed as completed |
| `failed` | Поставщик вернул соответствующий статус | Provider reported failed status |
| `rejected` | Запись отклонена в данном запросе | Entry rejected in this request |
| `manual` | ID, статус или ответ нельзя достоверно сопоставить | Identity, status or response could not be established |

**RU.** `all_finished` относится только к наблюдаемым данным ответа;
`requires_reconciliation` истинно, если хотя бы одна запись не finished.
Отклонение этой попытки не доказывает, что предыдущая не была выполнена.
Сохраняйте ответный `payout_id` и проверяйте существующий исходный ID через
`client.get_payout(client_payout_id=...)`. При неизвестном результате
запрещено автоматически отправлять весь пакет или часть повторно, выдавать
новые ID либо доверять неподтверждённому ответу. Идемпотентный учёт, уникальность
ID и дальнейшая сверка после рестартов — ответственность приложения.

**EN.** `all_finished` describes observed response states;
`requires_reconciliation` is true if any entry is not finished. A rejection
of this attempt does not exclude settlement during an earlier attempt.
Retain the provider `payout_id` and reconcile the original client ID through
`client.get_payout(client_payout_id=...)` or its async counterpart. Never
auto-resubmit a whole or partial batch, generate fresh IDs to retry, or rely
on an unverified response. Durable, idempotent accounting, ID uniqueness and
recovery after application restarts remain the app's responsibility.

**RU / EN diagnostics.** `repr()` plan/entry/outcome values do not expose
recipient, identifiers, per-entry descriptions or raw provider details.
Direct access and serialization retain private data, so keep them away from
unsafe logs. / Представления repr() не раскрывают адресатов, идентификаторы,
описания и исходные детали поставщика. Явный доступ и сериализация их
сохраняют; не логируйте эти поля в небезопасных журналах.

**Sources / Источники:** [mass payout endpoint](https://docs.xrocket.exchange/api/pay/reference/http/mass-payouts-controller-create-mass-payouts),
[payout event and identity fields](https://docs.xrocket.exchange/api/pay/webhooks/payout),
[bundled schema](../src/xrocket_pay/endpoint_manifest.json).
