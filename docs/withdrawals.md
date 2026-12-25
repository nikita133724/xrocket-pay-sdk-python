# Withdrawal preflight / Проверка вывода

Current xRocket Pay exposes a direct application withdrawal to a blockchain address,
not a Telegram payout or a withdrawal-confirmation link. The existing
`create_withdrawal` method is the low-level operation; the optional
`xrocket_pay.withdrawals` helpers prepare and inspect a **read-only estimate**.

Выплата на блокчейн с баланса приложения — не перевод по Telegram ID и не
ссылка для подтверждения вывода пользователем. Модуль проверяет котировку
и формирует тело запроса, но никогда сам не отправляет средства.

## Current API sources / Источники

- [REST overview and environment selection](https://docs.xrocket.exchange/api/pay/reference/pay-rest-api)
- [Available currencies and networks](https://docs.xrocket.exchange/api/pay/reference/http/currencies-controller-get-currencies)
- [Withdrawal quotas](https://docs.xrocket.exchange/api/pay/reference/http/withdrawal-controller-get-withdrawal-fees)
- [Direct withdrawal](https://docs.xrocket.exchange/api/pay/reference/http/withdrawal-controller-create-withdrawal)
- [Withdrawal status lookup](https://docs.xrocket.exchange/api/pay/reference/http/withdrawal-controller-get-withdrawal)
- [Separate human confirmation link](https://docs.xrocket.exchange/api/pay/reference/http/withdrawal-links-controller-create-withdrawal-link)

The helpers call only the documented read endpoints, through the SDK client:
`list_currencies(kind="crypto")`, `get_withdrawal_quotas(network=..., asset=...)`
and `get_balances()`. A network is selected explicitly, checked against the
currency catalogue and passed unchanged. There are no hard-coded withdrawal
fees or supported asset combinations, and no wallet signing, address creation,
network guessing, scheduled withdrawal, or automatic sweep.

## Estimate before confirmation / Сначала котировка

```python
from xrocket_pay.withdrawals import quote_withdrawal, async_quote_withdrawal

# api is your existing XRocketPay instance. Network must be explicit.
quote = quote_withdrawal(
    api,
    "0.01",
    asset="GRAM",
    network="TON",
    minimum_received="0.01",  # Optional independently verified recipient policy.
)
print(quote.amount, quote.fee, quote.fee_asset)
for debit in quote.debits:
    print(debit.asset, debit.required, debit.available, debit.shortfall)
print(quote.ready, quote.issues, quote.quoted_at)

# In an async function, with an existing AsyncXRocketPay instance:
# quote = await async_quote_withdrawal(
#     async_api, "0.01", asset="GRAM", network="TON", minimum_received="0.01"
# )
```

All amounts are `Decimal`. Supply decimal strings, integers or Decimal objects,
never binary floating point numbers. The requested amount is not rounded;
only representational trailing zeros may disappear from the final request. If
the API precision is exceeded, a non-ready quote is returned.

- `minimum` is the minimum reported by the provider for the requested
  asset/network.
- `minimum_received` is an optional **independent** recipient deposit-policy
  minimum. A destination exchange or wallet service may have a different
  minimum or unsupported deposit network. The helper does not discover those
  rules or guarantee net on-chain receipt.
- `fee` and `fee_asset` are the currently quoted withdrawal fee and currency.
- `debits` estimates required funds conservatively: if fees are in the same asset,
  one amount-plus-fee debit; otherwise check the amount and fee balances
  separately. A zero separate fee needs no second balance. This is a preflight
  estimate and not a promise about the provider's final debit calculation.
- `available` is the application's **available** balance, not total balance or
  funds on hold. Missing required balance = unknown, not an assumed zero.
- `quoted_at` is local UTC after the reads, not a simultaneous provider snapshot.
  No balance or fee is reserved or locked by this quote. The API has no
  server-side maximum-fee field on the create operation.

Possible issues: `precision_exceeded`, `api_minimum_not_met`,
`recipient_minimum_not_met`, `balance_unavailable`, `insufficient_balance`.
These make `ready` false and prevent request-body construction.
Unsupported pairs, invalid decimals, duplicated applicable balances and malformed
snapshots raise `WithdrawalPreflightError`. Network and API errors retain their
usual SDK error types. No partial data is silently treated as a successful quote.

Например, при API-минимуме 0.000000001 GRAM, требовании получателя не меньше
0.01 GRAM и комиссии 0.15 GRAM предварительный расчёт для 0.01 GRAM требует
0.16 GRAM свободного баланса. При наличии только 0.05 GRAM запрос не готов:
не хватает 0.11 GRAM. Не нужно округлять вывод, менять адрес или автоматически
выбирать другую сеть.

## Explicit submission boundary / Граница подтверждения

Use testnet for integration testing. In production, the integrating
application must present the exact asset, chain, address, proposed amount, the
currently quoted fee and estimated debits to its authorized operator for
explicit confirmation. Independently validate the recipient's blockchain
address, supported deposit network and any memo/tag requirement. The builder
performs basic address formatting validation only; it is not a chain-specific
validator and does not infer a memo. Do not send funds to addresses that
require a tag unless the provider contract expressly supports it.

Immediately before a separately authorized submission, re-read the quote.
If any amount, destination, chain, fee or balance condition changed, obtain
renewed approval. The provider may still reject or alter fees between quote
and creation, and the quoted requested amount is not proof of what ultimately
arrives in the destination account.

```python
# Pure data construction after approval by your application; no API call here.
body = quote.withdrawal_body(
    address=approved_exact_blockchain_address,
    client_withdrawal_id=persisted_unique_merchant_operation_id,
    confirm=True,
)
# Save merchant ID, immutable request/approval and operation intent durably first.
# Your separate authorized application workflow may then call:
# response = api.create_withdrawal(body)
```

The stable merchant client ID belongs to one intent; persist it before POST.
Do not blindly submit the same intent again, even after a timeout, an HTTP
5xx response or an unknown outcome. Reconcile using
`get_withdrawal(client_withdrawal_id=the_same_id)`. A missing lookup immediately
after uncertainty is **not** proof that a write cannot later appear. Record
the provider `withdrawalId` when available. That ID and your verified webhook
callback payload can be used to correlate updates; don't assume all responses
or webhook events echo `clientWithdrawalId`.

The documented status values `CREATED`, `COMPLETED` and `FAIL` describe the
provider operation; an unknown status or missing status is not success.
A transaction hash alone is not final blockchain confirmation. Validate webhook
signatures and correlate only your own records before updating local accounting.

## Pure calculation and tests / Чистый расчёт и тесты

`calculate_withdrawal_quote` accepts previously fetched currency, quota and
balance responses, without network I/O; `quoted_at` stays None. This is suitable
for offline fixtures and deterministic tests. `WithdrawalQuote` and
`WithdrawalDebit` are immutable dataclasses. Neither the sync/async helpers nor
the body builder submits a withdrawal.

```sh
python -m pytest -q tests/test_withdrawal_preflight.py
```

The tests use only fabricated responses and an HTTP mock transport; no API
credentials, real withdrawals or blockchains are required.
