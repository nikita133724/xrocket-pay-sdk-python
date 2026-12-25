# Payment cards for Telegram / Карточки платежей в Telegram

`xrocket_pay.telegram` formats an xRocket DTO into JSON for Telegram Bot API `sendMessage`. It performs **no transfers, network requests or sends**. The caller chooses the chat and supplies the Telegram token, if it wishes to send. No Telegram framework is required. This is Telegram HTML text with an inline URL button, **not** a Telegram Payments invoice, a `pay: true` button, or Bot API's separate `rich_message` format.

Модуль возвращает готовое сообщение обычного бота: заголовок, сумму, статус и, **только когда есть действие**, одну кнопку. Язык по умолчанию русский (`language="en"` переключает на английский). По умолчанию карточка помечена «Тестовая сеть»; для основного бота **явно** передайте `environment="production"` и ответ производственного API. Настройка форматтера не меняет сеть вашего SDK-клиента. Подключать отдельного бота к SDK необязательно.

## What to render / Что передавать

| Function | Actual DTO, not request parameters / Что передавать | Inline action / Кнопка |
|---|---|---|
| `invoice_message` | `InvoiceDto`: `priceAmount` or `minPayment`, `priceCurrency`, `status` | Only `active` → `links.telegramBotLink`; «Оплатить» |
| `payment_message` | One `InvoicePaymentDto`: `payAmount`, `payCurrency`, `status`; net `receiveAmount` / `receiveCurrency` only displayed when paid | None: actual single payment, not a request |
| `cheque_message` | Deprecated **Current** `/api/v1/cheques`, `ChequeResponseDto`: `asset`, `state`, `deleted`. Amount omitted by API; optional `amount=` from verified local record | Active, not deleted → `links.telegramMiniAppLink` (future safe explicit bot link if Mini App field is absent); «Получить чек» |
| `personal_cheque_message` | `PersonalChequeResponseDto`: `amount`, `asset`, `state`, `deleted` | Active, not deleted → `links.telegramBotLink`; «Получить чек» |
| `multi_cheque_message` | `MultiChequeResponseDto`: `amount` (original total), `amountPerUser`, `users` (original capacity), `state`, `deleted` | Active, not deleted → `links.telegramMiniAppLink`; «Получить свою долю» |
| `payout_message` | `AppPayoutResponseDto`: `amount`, `asset`, `status` | None: a direct transfer has nothing for the recipient to claim |
| `withdrawal_message` | `WithdrawalResponseDto`: `amount`, `asset`, `network`, `status` | None: status only |
| `withdrawal_link_message` | Response of `create_withdrawal_link`; `telegramMiniAppLink` is at the **top level** | «Проверить вывод» opens xRocket for the user's confirmation. Not evidence of funds moving |
| `swap_message` | Executed/submitted order `SwapResponseDto`: `fromAmount`, `fromAsset`, `toAmount`, `toAsset`, `status` | None; do not pass an estimate as a completed order |

A swap with status `failed` displays manual review, not final failure.
Only the documented `completed` and `cancelled` statuses close its provider
lifecycle. A multi-cheque in `error` is paused and may become active again;
it does not mean all recipients have been paid. These are display labels,
not automatic notifications or order actions.
При `failed` обмен ожидает ручной проверки, при `error` мультичек
приостановлен. Форматтер сам ничего не отправляет и не закрывает.

The deprecated Current cheque resource is not the Legacy API. Its response does not return the amount, so `cheque_message` displays the currency and an unavailable amount unless you pass the cheque's known original amount as an exact decimal string. Never supply an amount guessed from the link, its ID, or unrelated balance changes. Multi-cheque quantities belong only in `multi_cheque_message`.

## Example / Пример

In your existing async bot, keep the same HTTP client for sends. The example fetches an **existing** invoice; it never creates another on retry.

```python
import httpx
from xrocket_pay import AsyncXRocketPay
from xrocket_pay.telegram import invoice_message

async def show_invoice(pay: AsyncXRocketPay, tg: httpx.AsyncClient, *,
                       token: str, owner_chat_id: int, invoice_id: str) -> None:
    invoice = await pay.get_invoice(invoice_id=invoice_id)
    card = invoice_message(invoice, language="ru", environment="testnet",
                           merchant_name="Книжная полка")
    response = await tg.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={"chat_id": owner_chat_id, **card},
        follow_redirects=False, timeout=10,
    )
    if response.status_code != 200 or not response.json().get("ok"):
        # Don't log response.url or the action link / Не пишите URL с токеном в лог.
        raise RuntimeError(f"Telegram did not confirm delivery (HTTP {response.status_code})")
```

For example, the normal mobile layout for a test invoice looks like this:

> **🧾 Счёт к оплате**  
> Сумма: **0,1 USDT**  
> Приложение: `Книжная полка`  
>  
> 🧪 Тестовая сеть · без реальных средств  
> **[Оплатить]**

После подтверждения API карточка показывает «✅ Счёт оплачен» **без кнопки оплаты**. Если вместо второго сообщения вы редактируете первое через `editMessageText`, явно передайте пустую клавиатуру `{"inline_keyboard": []}`, когда в новой карточке нет `reply_markup`, чтобы старая кнопка точно исчезла. У открытого счёта `minPayment` — это минимум, а не фактическая оплата: для квитанции возьмите `data.payment` из подтверждённого события.

## Custom messages / Свои шаблоны

All formatters are optional. The SDK's payment operations return normal DTOs without sending or formatting anything. You can keep your own existing messages and keyboard layout, or start with a card and replace its text while keeping the validated action URL only in the inline button:

```python
card = invoice_message(invoice, language="en", environment="testnet")
card["text"] = "<b>Your invoice</b>\nCheck the details in xRocket."
# Keep the existing inline keyboard, or remove it if no action is appropriate.
# Do not invent a URL or re-enable a button that the formatter omitted.
```

Русский или английский шаблон можно дополнять, использовать собственные стили текста и клавиатуру. Если меняете HTML, самостоятельно экранируйте данные; если меняете кнопки, не пересылайте ссылки на оплату неизвестным получателям и не возвращайте кнопку оплаты/получения на уже завершённой операции. Дополнительные поля Bot API передаются на стороне приложения. Встраивать SDK-форматтер в каждый вызов не нужно.

## Trust boundaries / Границы доверия

- Pass the DTO returned by the authenticated SDK, or the right inner object from a **verified** webhook. Example: `event["data"]["invoice"]` for `invoice_status_changed`, `event["data"]["payment"]` for `payment_status_changed`, `event["data"]` for cheques/payouts/withdrawals, `event["data"]["swap"]` for a swap. Verify the event type and identity before selecting the recipient. Choose **one** receipt notification for an invoice/payment pair if both events arrive. De-duplicate deliveries and do not infer payment success from a button tap. For an edit, ignore stale events; check current API state before replacing a newer receipt.
- Критичные операции выполняет xRocket, а не кнопка. При неизвестном статусе карточка не притворяется квитанцией. Удалённый чек даже со `state: active` не предлагает получение. У мультичека не выдаём исходное число участников за число оставшихся мест. Для истечения счёта xRocket не присылает отдельный webhook: при повторном показе берите свежий статус.
- URLs come **only** from the operation's official DTO field. The formatter only accepts an HTTPS deep link on `t.me` for `@xrocket_testnet_bot` (test) or `@xRocket` (production), with a single Telegram start/startapp token of the expected form. It discards unrelated, cross-environment and malformed links. It never follows redirects, guesses redemption tokens or constructs links from an ID. A hostname check does not verify who created an invoice or is entitled to redeem it. Treat live cheque links as sensitive; never publish them in docs, logs, public groups or unverified DMs.
- Описание и явно переданное название экранируются, управляющие символы фильтруются, длина ограничена. В карточку не попадают email, Telegram ID/username, адрес кошелька, txHash, callback, произвольные клиентские ID или токен бота. Не помещайте секреты и личные данные в публичное описание или название приложения; выбирайте адресата на своей стороне.
- A delivery timeout is ambiguous. A second send may notify twice; never trigger a new financial operation or automatic re-payment to compensate for a Telegram failure.

Sources: [Telegram sendMessage](https://core.telegram.org/bots/api#sendmessage), [Telegram formatting options](https://core.telegram.org/bots/api#formatting-options), [URL buttons](https://core.telegram.org/bots/api#inlinekeyboardbutton), [xRocket invoice events](https://docs.xrocket.exchange/api/pay/webhooks/invoice), [Current cheque event](https://docs.xrocket.exchange/api/pay/webhooks/cheque), [cheque links and state semantics](https://docs.xrocket.exchange/api/pay/migration-cheques), [withdrawal links](https://docs.xrocket.exchange/api/pay/reference/http/withdrawal-links-controller-create-withdrawal-link).