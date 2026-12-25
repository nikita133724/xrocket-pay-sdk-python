# Verification / Проверка (2026-12-25)

Scope: **xRocket Pay Current v1.0.0**, not Exchange API, not the retired Legacy transport. Current deprecated cheque methods are included.

- Compared official production/testnet OpenAPI: 42 REST operations, 29 paths, 85 named schemas; matching path and schema objects.
- Every REST method has both sync/async entry points. 84 actual SDK invocations against HTTPX MockTransport test URL, method, query parameters, JSON body, authentication and response shape.
- Offline tests cover bounded response streams, malformed successful replies, exact decimal processing, ambiguous monetary writes, no automatic write retries, partial payout outcomes, webhook signature and timestamp checks, durable deduplication in the isolated receiver, pricing/cache and Telegram formatting.
- SDK 0.2.0 offline suite on CPython 3.11: **576 passed, 407 subtests passed**.
- Separate max-reasoning independent reviews identified edge cases that were fixed and retested.

## Positive live sandbox coverage / Реальный тестнет

Live host: `https://pay.api.testnet.xrocket.exchange` only. No tests against real funds.

- Public and authenticated read-only checks: 28 passes, 22 skipped before fixtures in sync/async.
- Invoice: create/get/list/payment records, generate payment address, cancel; manually paid invoice and received both signed invoice events.
- All three Current cheque families: create/get/list/update/delete; single, multi, and deprecated Current cheque manually redeemed and signed completion events received.
- Payout and one-entry batch payout: actual TESTNET transfer completed, recipient confirmed both; both signed completion events received.
- Swap: public/private discovery, route, quote, create, get/list and confirmed terminal completed status.
- Fixed crypto invoice from live RUB exchange rate: created, retrieved, and cancelled; customer-favorable 0.5% rate adjustment and cache verified.
- Application-specific invoice fee verified from testnet app info and paid invoice receipt; do not assume production fee is the same.
- On-chain invoice payment address for USDT on TRX: generated successfully; invoice remained active with zero payment records. User confirmed external withdrawals are unavailable in their sandbox. Actual on-chain invoice settlement was not verified.
- Withdrawal list and withdrawal quotas succeeded. Direct TRX withdrawal returned HTTP 400, read-only client-ID reconciliation returned HTTP 404. Standalone withdrawal link returned HTTP 400 with `withdrawal_asset_not_allowed`. No second direct withdrawal attempted. Successful on-chain withdrawal was not verified in testnet.

Сеть/актив, для которых тестнет отклоняет операции, нельзя считать проверенными в положительном сценарии. Офлайн-тесты проверки ответа и защиты от дублей не заменяют реальный сетевой перевод. Testnet may differ from production in available assets and operations.

## Additional owner-authorized live production payment / Дополнительная контрольная оплата

On 2026-12-25, the owner explicitly requested a single real GRAM payment in a separate empty production application. The owner personally sent the payment; the SDK only created the invoice/address and queried the results.

- Invoice minimum per the live API: 0.0001 GRAM; the generated TON payment address required at least 0.01 GRAM. These limits can change.
- Real receipt: 0.05 GRAM gross, 0.04925 GRAM net; 0.00075 GRAM fee (1.5%). Application balance matched the net receipt.
- Invoice and payment status `paid`, transaction type `blockchain`, network `TON`, on-chain status `confirmed`. Payer details absent in this receipt; this does not establish blockchain anonymity.
- The owner's sending wallet independently charged 0.15 GRAM for the withdrawal. It is not the receiving application fee.
- A separately authorized production direct withdrawal was attempted after the user funded the application. The initial request was rejected with HTTP 403 `operation_disabled`; the balance remained unchanged and lookup by client ID returned HTTP 404. When the owner enabled the operation, one explicitly authorized attempt with the same client ID was accepted.
- Real direct GRAM/TON withdrawal: available 0.531037414 GRAM, transfer 0.381037414 GRAM, fee 0.15 GRAM. The API state changed from `CREATED` to `COMPLETED`; returned transaction hash present, destination matched, provider balance and holds reached zero. Owner separately confirmed exact receipt on their wallet.
- Production webhook delivery and API-driven production payouts were not exercised. Testnet signed webhook verification remains a separate confirmed result.
- Higher-level fixed checkout, payment verification/underpayment notification and network discovery (36 tests), withdrawal preflight (57 tests), and deterministic merchant identifiers (43 tests) have separate offline tests. Real partial payment, all currency/network pair combinations and their webhooks have not been independently proven.

No credentials, personal identifiers, production address or transaction hash are included in this report.

## SDK 0.3.0 follow-up audit / Повторный аудит

Final CPython 3.11 offline suite: **992 passed, 407 subtests passed**.

Independent GPT-6.2 Astra ultra reviews verified the 42-operation API inventory, SDK developer experience and money/transport/webhook safety. Follow-up reviewers independently examined the changed checkout and transport behavior rather than relying solely on each implementer's tests.

- Bounded cursor traversal for all eight documented cursor list methods and complete payment evidence collection. Fail closed on cycles, malformed pages and exhausted limits.
- On the previously paid testnet fixed USDT invoice, a real read-only request with limit=1 returned one payment and a continuation cursor; the next page was empty and terminal. The revised helper accepted the documented optional total and confirmed the existing 0.1 USDT gross / 0.0985 USDT net internal payment. No new payment was made.
- Added separate read-only internal balance verification, durable-record serialization, same-invoice address attachment and validated official invoice links. Added safe partial payment notifications; provider's production partial/multi-payment behavior remains not fully proven.
- Tightened batch payout response correlation, duplicate client/server IDs and duplicate-key JSON rejection. Errors remain ambiguous rather than prompting writes to repeat. Provider-resolved xRocket user IDs are not mistaken for Telegram IDs.
- Added opt-in technical diagnostics without query, bodies, credentials or personal data; added webhook metadata helper (seven documented families, unknown events safe) and duplicate-header coverage. Existing raw HMAC verifier remains compatible.
- Added offline CLI help, all operation descriptions, deterministic machine-readable manifest, AI reference and independent developer-managed config. The test-specific environment keys are separate from the core package; no particular recipient/bot is required by the SDK.
- Installed the built 0.3.0 wheel in a fresh CPython 3.11.17 venv (offline cached dependencies), ran CLI help, validated the local manifest (42 endpoints, 63 helper descriptors), checked all public exports and `py.typed`; confirmed no original test-recipient environment variable in the installed core. Source and wheel archives passed the secret/private-path checker. Package installation smoke tests and offline tests are separate from real financial validation. No new production payment, withdrawal or webhook infrastructure was created in this audit.

## SDK 0.4.0 pre-publication audit / Проверка перед публикацией

Final CPython 3.11 offline suite: **1331 passed, 407 subtests passed**. Independent review identified and corrected request/response mismatches, status interpretation and mutable environment before release. All 42 Current Pay operations remain covered; additional helpers use only documented provider data and do not implement merchant business state.

- The client environment is fixed at construction, preventing an accidental environment label/host mismatch.
- Single payout, withdrawal and swap receipt checks now compare critical fields and exact monetary amounts with the request; malformed successful responses remain ambiguous and cannot trigger automatic retries. Official withdrawal confirmation links are validated.
- Deprecated cheque routes expose safe filtered deprecation diagnostics, without changing financial response types.
- Checkout supports documented optional invoice fields (description, callback, URL, customer, custom data and platformId), validates them before submission and does not expose customer metadata in checkout public details.
- Verified webhook event metadata distinguishes documented terminal, transitional, manual-review and unknown states. In particular swap.failed is not final. This does not trigger fulfillment or money movement.
- Added read-only current API summaries and preflight for open/fixed invoice payments, mass payouts and swaps, with mock-only tests. A swap estimate is not a guaranteed rate; payout fee fields are not invented.
- Real GRAM/TON payment and withdrawal in earlier controlled tests are still the only mainnet financial scenarios verified. No new financial operation was run during this release's tests.

## Post-publication verification / Проверка опубликованной версии

The v0.4.0 tagged repository and PyPI distribution were published on 2026-12-25. [GitHub release](https://github.com/nikita133724/xrocket-pay-sdk-python/releases/tag/v0.4.0), [PyPI release](https://pypi.org/project/xrocket-pay-sdk/0.4.0/).

- GitHub CI matrix passed for Python 3.11, 3.12, 3.13 and 3.14: [workflow result](https://github.com/nikita133724/xrocket-pay-sdk-python/actions/runs/51801036726). PyPI Trusted Publishing passed its separate build, test, archive check and Twine check: [workflow result](https://github.com/nikita133724/xrocket-pay-sdk-python/actions/runs/51801339671).
- Installed from the public GitHub tag in a fresh Python environment and from PyPI using `pip install --no-cache-dir --index-url https://pypi.org/simple xrocket-pay-sdk==0.4.0`. Verified package version, CLI, all 42 operations and 78 helper descriptors; dependencies passed `pip check`.
- Downloaded both published PyPI artifacts, verified their indexed SHA256 digests and compared all 89 reviewed source files exactly against the tagged repository. The wheel's SDK files exactly matched the reviewed source. The secret/private-path checker and exact pre-publication private-marker scan passed.
- Ran all tests again against the extracted PyPI source archive: **1331 passed, 407 subtests passed**. A public installed-package smoke test returned healthy testnet status, nine crypto currencies and two requested public rate records. No authenticated write.
- Runtime dependencies resolved in the clean Python 3.11 environment were checked with **pip-audit 2.10.1** on 2026-12-25: no known vulnerabilities reported. This does not guarantee future resolved dependency versions have no advisories.
- Installed SDK code scanned by **Bandit 1.9.4**: 5,150 lines, no scanner errors, zero high or medium findings, four low findings. Manual review: B311 is non-cryptographic retry jitter; the three B110 findings intentionally protect financial result handling against failures in optional logging/deprecation diagnostics. No unresolved warning in these four paths. Static scanning and test coverage are not a guarantee of absolute security.
- Private vulnerability reporting is enabled on the public repository. Report suspected security problems privately using [the security advisory form](https://github.com/nikita133724/xrocket-pay-sdk-python/security/advisories/new), not a public issue or shared credentials.

The audit is evidence for version 0.4.0 and the stated test conditions only. It is not a certification of all applications built on the SDK or of future xRocket provider behavior.

Official references: https://docs.xrocket.exchange/api/pay/reference/pay-rest-api ; https://pay.api.testnet.xrocket.exchange/api/docs-json ; https://docs.xrocket.exchange/api/pay/webhooks
