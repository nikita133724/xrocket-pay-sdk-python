# Production integration checklist / Интеграция для production

This SDK covers the documented **Current Pay API v1.0.0**. It does not operate a merchant's business ledger or automatically transfer funds. Все изменения денежных состояний выполняются явными вызовами приложения, не в фоновых помощниках.

## Responsibility boundary / Граница ответственности

The SDK owns HTTP serialization, response validation, documented provider status interpretation, decimal calculation, explicit request preparation, signature verification, pagination and safe diagnostics. It does not own customer profiles, order storage, account balances maintained by your business, scheduling, recovery across restarts, user messaging, automatic fulfillment/refunds or money movement policy. SDK helpers return facts and checked input data; they never grant service, allocate a customer balance, make financial decisions or choose a recipient for you. The integrating application decides what to do with every event and persists its own state.

SDK отвечает за протокол xRocket, данные, проверки и подготовку вызовов. Приложение разработчика отвечает за своих клиентов, уведомления, учёт, базу, восстановление после рестарта и все действия с деньгами. Даже подтверждённая операция провайдера не заменяет сверку с вашим заказом.

## 1. Checkout / Оплата услуги

- Persist one order ID with its currency, agreed fixed gross amount, intended net amount if applicable, and environment before calling the API. Use the same unique `clientInvoiceId` for retries/reconciliation of that intended order.
- Offer an official xRocket payment button or a blockchain address for that **same** invoice. Discover allowed assets/networks via `list_currencies(kind="crypto")`; never assume a network based on the asset name. For direct blockchain payment, show the API-returned asset/network/address, exact amount and actual expiry. Network address minimum is not always the invoice minimum.
- Quote the fiat conversion before invoice creation, save the quoted rate and amount. Fee compensation is an explicit business choice; describe both what the customer pays and what the merchant expects to receive. Wallet/network sending fees are separate and may be unknown to this API.
- An expired address is no longer an instruction to send. A replacement address or new invoice needs explicit order logic and reconciliation of the preceding intent; SDK must not silently create another order.
- For an uncertain create outcome, retrieve by the original client ID before deciding on next action. Do not retry by changing the ID.

## 2. Reconciliation and user notifications / Сверка и уведомления

- Persist the invoice ID returned by xRocket. A screenshot, client redirect or button click is not proof of settlement.
- Treat a verified webhook as a notification to read the current authenticated invoice and payment records. It can arrive out of order or more than once. Follow cursor pagination; an incomplete page is not proof of the total.
- For fixed-price orders, compare **gross** confirmed amount with agreed price and verify the receipt currency, status and order ID. Compare **net** merchant amount with the separately agreed net amount only if a fee-inclusive price was explicitly quoted.
- When the official evidence shows a confirmed underpayment, display the amount received and the exact outstanding amount. Do not request another transfer while a transaction is in flight, the record set is incomplete, the address has expired or it is unclear whether an additional transfer can be associated with the existing invoice. Contact support or use explicit merchant reconciliation in these cases.
- If an amount exceeds the agreed total, retain evidence and require the merchant's separate overpayment/refund policy. No automated refund or second grant is implied.
- Persist an application-specific “fulfilled” marker in the same database transaction as the service entitlement, using a unique order/invoice key. This is the merchant's responsibility, independent of webhook delivery deduplication.
- For a payout, cheque, swap or withdrawal, preserve the original client ID or returned resource ID and reconcile the corresponding get/list endpoint after a network failure. A successful response may represent an operation still in progress. Never interpret a pending or unknown status as success or failure.

## 3. Webhooks and downtime / Доставка событий

- Verify HMAC signature over raw bytes and timestamp before accepting the event. Use a distinct webhook token, app-specific delivery IDs and persistent event storage. Keep secrets server-side, outside source archives. See `xrocket_pay.webhooks` and the isolated example receiver.
- Respond successfully only after persisting verified delivery metadata or enqueueing durable work. Keep fulfillment idempotent even if the same invoice appears under distinct event IDs. Do not log full financial records or authorization headers.
- xRocket may disable delivery for the entire application after repeated failed deliveries. On re-enabling delivery, only events created within the previous 48 hours are re-delivered; reconcile older outstanding resources explicitly. Set an application-side alert for prolonged delivery failures and see the [official delivery policy](https://docs.xrocket.exchange/api/pay/webhooks/delivery).
- If a webhook is delayed or no longer available, periodically reconcile outstanding operations using documented read-only endpoints. Use bounded concurrency, respect retry-after, cursor pagination and terminal statuses. No continuous high-frequency polling or automatic writes are provided by the SDK.
- Handle unknown event kinds/statuses permissively in storage but conservatively in financial decisions. Record safe context for investigation without exposing secrets.

## 4. Transfers, withdrawals and balances / Переводы и вывод

- Payouts to xRocket recipients and external blockchain withdrawal are separate operations. Discover eligible networks and quotes dynamically, including amount bounds, requested decimal precision, fee asset and available balances. Validate recipient/address and recipient-specific minimum externally. An advertised currency/network does not guarantee withdrawal permission.
- Display exact amount, network, recipient, fees and estimated total debit for explicit confirmation. Use stable client IDs. The quote is not a guaranteed fee cap: revalidate before sending and compare the actual response.
- Do not automatically replay state-changing requests, resend a batch after partial results, refund or sweep funds on network errors. Reconcile ambiguous results first. User-provided amounts are never silently rounded upward or truncated.
- Use `Decimal` or decimal strings; no binary floating-point monetary arithmetic.

## 5. Runtime and release hygiene / Эксплуатация

- Keep the production application configuration distinct from any testnet environment. Never include secret env files (`.env2`, `.env.production`, etc.) or runtime logs in source releases.
- Reuse one long-lived client, configure connection/read timeouts, shut down cleanly, and use the async client for async servers. No permanent background network connections are established on import.
- Test each documented operation with mocks and run controlled testnet integration. A successful mock is not proof of provider availability, and testnet behavior need not match production. A single real controlled payment is evidence of that scenario only, not a guarantee of every asset/network combination.
- The API evolves: inspect the official schema and update the package when new operations become available. Verify application permissions before enabling financial functions.

Official documentation: https://docs.xrocket.exchange/api/pay/reference/pay-rest-api ; https://docs.xrocket.exchange/api/pay/webhooks/invoice ; https://docs.xrocket.exchange/api/pay/webhooks/signature
