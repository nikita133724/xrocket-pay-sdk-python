# Integrating the SDK with AI coding assistants / Справка для ИИ

This document is a public integration reference, not a credential store, a deployment instruction or a request to execute transactions. The integrating developer decides whether and when to authorize financial writes.

Install the official release of this independent SDK from PyPI: `pip install xrocket-pay-sdk==0.4.0`. For tagged source use the public GitHub release. See [README](../README.md).

## Discover the actual interface / Найти точный метод

Use the installed SDK's own offline reference.

```bash
python -m xrocket_pay --help
xrocket-pay list
xrocket-pay describe create_invoice
xrocket-pay manifest
xrocket-pay helpers
```

The embedded manifest covers the documented **Current Pay API v1.0.0**, not Exchange and not the retired Legacy transport. Its 42 REST operations are implemented in both `XRocketPay` and `AsyncXRocketPay`. For exact currency, network and operation limits use the official provider responses. Public `list_currencies` and `get_rates` need no payment key. Do not assume a capability that official xRocket does not expose.

## Choose a helper / Выбрать нужный помощник

- Create a fixed-price order via `prepare_checkout` then `create_checkout` or the explicit async form; save the merchant order reference and provider invoice ID. A raw `create_invoice` can also return the official Telegram link. Use the same invoice for another payment method, never create a second order just to switch network or UI.
- `check_checkout` and `async_check_checkout` are read-only verification for the blockchain address flow. For balance payments use the separate `check_internal_payment`/async variant. The verifier is not a business entitlement writer.
- A verified, active underpayment may be expressed using `underpayment_message`; check the exact confirmation policy in the checkout guide before inviting another transfer. Pending, expired, unknown or incomplete evidence requires reconciliation, not duplicate payment requests.
- Use `FiatPricer`, `AsyncFiatPricer`, `calculate_fee_quote` or their quote helpers to calculate currency conversion and clearly disclose fees. Money uses decimal strings or Decimal, not Python float.
- Use `plan_mass_payouts` and the separate reconciliation helper for available funds and matching provider results; it never submits a batch.
- Use `quote_swap` for current route/amount/estimate and balances, and bounded client-ID lookup when reconciling; an estimate does not guarantee a later rate.
- Use `get_invoice_summary` for invoice payment facts by currency, not merchant fulfillment.
- Use `quote_withdrawal` / `async_quote_withdrawal` for preflight only. Its result checks provider minimum, precision, fee asset and balance; it never withdraws. Explicit `create_withdrawal` is the documented funds-moving method.
- Use `make_client_id` and the mapping helpers to form stable namespaced operation IDs, then persist them. On an uncertain result, reconcile the original ID before considering any new write.
- Use `iter_pages` / `async_iter_pages` or collection helpers for bounded cursor reads; read failure, an invalid continuation or exhausted limit is not a complete result.
- Use `verify_webhook` (raw HMAC + envelope) or the typed event metadata helper. Verify exact bytes before parsing, persist delivery ID and then reconcile resource state. The SDK does not implement a merchant database.
- Standard logger `xrocket_pay` is opt-in. Prefer structured safe fields and do not enable raw HTTP body or exception dumps in production.

## Boundaries / Границы ответственности

Default to sandbox. Pass production environment only for a separately authorized application. Never embed real tokens, addresses, user IDs, webhook signatures or account data into public examples, prompts or release archives. Do not request keys in chat. Pass the token from the integrating application's protected configuration or environment. The SDK requires no specific Telegram user ID, bot token or environment variable name. See [client configuration](config.md).

In your application, persist orders/operation intent, app/environment, approved amounts, asset/network, immutable merchant ID, provider ID and actual settlement evidence. Reserve fulfillment with a unique database constraint and handle asynchronous or out-of-order events. A fresh process may restore persisted server-side checkout records, but should re-read provider state before granting a service.

Use explicit human/operator authorization for irreversible operations; quote fee and intended amount first. The SDK never starts polling or runs background transfers, and does not automatically retry unsafe writes. A successful response may represent an operation still processing. See [production checklist](production.md).

For real integration claims, consult the [test report](test_report.md). Local mocks and public sandbox traffic do not guarantee every real currency-network combination, and provider permissions can reject a supported operation.
