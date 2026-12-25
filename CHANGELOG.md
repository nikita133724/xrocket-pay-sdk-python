# Changelog

This project tracks the documented xRocket Pay Current API. Version numbers describe the SDK itself, not the provider's API version. The package is independent and under MIT license.

## 0.4.0

- Strengthen response/request correlation for monetary operations and keep testnet/production selection fixed for the lifetime of a client.
- Expand fixed-price checkout with documented optional invoice fields, keeping the quoted amount and order identity immutable.
- Offer read-only swap and payout preflight helpers and invoice payment summaries; execution and merchant accounting remain explicit application responsibilities.
- Clarify documented webhook status finality, including manual-review states. Unknown statuses never imply a successful operation.
- Keep keys, customer data and raw financial payloads out of SDK technical diagnostics.
- Final offline suite passed 1331 tests and 407 subtests.

## 0.3.0

- Add local command-line reference, all 42 API signatures, machine-readable manifest and AI integration reference.
- Improve checkout reconciliation with bounded pagination, internal payment verification and server-side record serialization.
- Support one invoice with a validated official link and a direct payment address.
- Provide immutable client configuration, bounded cursor helpers, opt-in safe technical logging and typed verified webhook metadata.
- Strengthen mass payout response identity checks and reject duplicate JSON keys.
- Offline suite passed 992 tests and 407 subtests. Installed the wheel in a fresh environment and checked CLI.

## 0.2.0

- Add fixed-price checkout with network discovery, exact amount and fee controls, payment verification and underpayment notification.
- Add withdrawal preflight for asset/network minimum, precision, fee and available balance.
- Add deterministic merchant operation identifiers and callback correlation guidance.
- Offline suite passed 576 tests and 407 subtests. Controlled real GRAM/TON receipt and withdrawal were verified.

## 0.1.0

- Independent sync and async HTTPX clients for all 42 documented Current Pay REST operations.
- Decimal monetary values, application fees and pricing cache, signed webhook verification, optional Telegram formatting, testnet fixture tools and typed schemas.
- Offline suite passed 440 tests and 407 subtests. Controlled sandbox operations and signed webhook delivery were verified.
