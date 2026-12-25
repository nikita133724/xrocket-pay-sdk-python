# Payment address / Адрес оплаты

An xRocket invoice can be paid by a blockchain transfer rather than an internal balance payment when that asset and network are supported. Адрес привязан к счёту; не используйте его как постоянный кошелёк клиента.

## Existing invoice / Существующий счёт

```python
import os
from xrocket_pay import XRocketPay

with XRocketPay(os.environ["XROCKET_TESTNET_TOKEN"], environment="testnet") as pay:
    # First inspect the supported currencies and networks from the API.
    # Сначала проверьте валюты и сети через API.
    currencies = pay.list_currencies()
    invoice_id = "YOUR_EXISTING_INVOICE_ID"
    invoice = pay.get_invoice(invoice_id=invoice_id)
    # Example for an existing USDT invoice supporting TRON (TRC-20).
    # TRX is the API network code, not the invoice currency.
    address_info = pay.create_invoice_payment_address(
        {"payNetwork": "TRX"}, invoice_id=invoice_id
    )
    print(address_info["payCurrency"], address_info["payNetwork"])
    print(address_info["address"], address_info["expiresAt"])
    print(address_info.get("minAmount"))
```

The identical async method is available on `AsyncXRocketPay` using `await`. The invoice currency is established when the invoice is created. For a fixed 0.1 USDT order, use `priceAmount="0.1"`, `priceCurrency="USDT"`, and a stable unique merchant-provided `clientInvoiceId` when creating the invoice. Do not retry address creation blindly if the outcome is uncertain.

## Application use / Применение

- Offer a wallet-payment option alongside the xRocket invoice link (e.g. users who prefer their own wallet). Show amount, returned asset/network/address and expiry.
- Reconcile with invoice payment records and authenticated invoice webhooks before granting anything. Never treat a displayed address or transaction screenshot as proof of payment.
- Use only the exact network and currency returned by xRocket. Network availability can change; avoid guessing it from the currency name. Never request production funds for a testnet invoice.
- In our sandbox, address generation succeeded for USDT on TRX, but external withdrawal was unavailable. Internal testnet invoice settlement was verified separately. A separately authorized production GRAM/TON invoice then received a real on-chain payment; the payment record, confirmed blockchain transaction, fee and net balance matched. The payment address minimum returned by xRocket was 0.01 GRAM, higher than the invoice minimum of 0.0001 GRAM. Always use live returned limits.

Official API: https://docs.xrocket.exchange/api/pay/reference/pay-rest-api
