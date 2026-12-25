# Telegram cards / Карточки Telegram

[Русский](#русский) · [English](#english) · [Examples / Примеры](#examples)

## Русский

Модуль `xrocket_pay.telegram` преобразует DTO xRocket в параметры Telegram Bot API `sendMessage`. Это необязательный форматтер, без HTTP-запросов, отправки в Telegram или операций с деньгами. Он не создаёт Telegram Payments invoice, кнопку `pay: true` или сообщение Bot API в отдельном формате `rich_message`: результат — обычный Telegram HTML-текст и при необходимости inline URL-кнопка. Вы сами выбираете чат, токен, транспорт и момент уведомления.

Все форматтеры принимают DTO ответа (а не тело запроса). Язык по умолчанию русский (`language="en"` — английский). По умолчанию карточка помечена «Тестовая сеть»; для real API явно задайте `environment="production"` и передавайте данные своего производственного приложения. Эта настройка не переключает окружение REST-клиента. `merchant_name` — необязательное отображаемое название. Модуль не требует библиотеки Telegram и не хранит данные.

Список функций, ожидаемых полей и кнопок находится в [общей таблице](#formatters--форматтеры). Статус чека зависит от `state` и `deleted`: чек с `deleted=true` не предлагает получение. Отмена подтверждается сочетанием active + deleted=true (также error + deleted=true у мультичека и устаревшего чека). Противоречивое completed + deleted=true, неизвестное состояние или некорректный флаг дают нейтральное сообщение о неизвестном статусе. Для отдельного платежа `payment_message` требует валидный `finalizedAt` с часовым поясом, чтобы показать финальный известный статус и, при paid, зачисленную сумму. Pending с явным null показывает обработку. Отсутствующий/некорректный timestamp и противоречивые состояния требуют сверки; квитанция и net не показываются. Устаревший Current cheque не является Legacy API: ответ не содержит сумму, поэтому передавайте `amount=` только из собственной проверенной записи либо оставьте сумму неизвестной. Для мультичека исходные сумма и число получателей не означают остаток доступных активаций. При `swap.failed` карточка показывает ожидание ручной проверки, а не окончательную неудачу: позже возможны completed/cancelled. У мультичека и устаревшего чека `error` означает паузу выдачи; они могут вернуться в active.

### Интеграция и собственные шаблоны

- Вызывайте форматтер на проверенном DTO из REST или нужном вложенном объекте подписанного webhook, проверив тип, ID и актуальное состояние: `event["data"]["invoice"]` либо `event["data"]["payment"]`, для swap — `event["data"]["swap"]`, для чеков, трансфера и вывода — `event["data"]`.
- Возвращаемый словарь имеет `text`, `parse_mode="HTML"` и опциональный `reply_markup`. Передайте его собственному Bot API-клиенту с выбранным и проверенным получателем. Не подключайте к SDK отдельного бота, если он не нужен вашему приложению.
- Для редактирования старого сообщения без кнопки задайте явную пустую клавиатуру `{"inline_keyboard": []}`, иначе старая кнопка может сохраниться. Используйте `payment_message` для отдельного платежа; `minPayment` у открытого счёта — только минимум, не факт оплаты.
- Настраивайте собственный текст и клавиатуру либо используйте DTO напрямую. При изменении HTML экранируйте данные. Не генерируйте сами ссылки на оплату/получение и не восстанавливайте кнопку, которую форматтер убрал.
- Полностью поддерживайте свою политику уведомлений и дедупликацию. Два webhook одного счёта могут иметь разные delivery ID; не отправляйте две квитанции за одну оплату. Сверяйте подписанные события с актуальной записью REST и своим заказом, не заменяйте последнее подтверждённое состояние запоздалым событием. Отсутствие ответа при отправке Telegram не означает, что сообщение не получено; не запускайте повторно платёж для компенсации ошибки уведомления.

### Защита данных

Кнопка содержит только ссылку из официального DTO. Форматтер проверяет HTTPS, домен t.me, ожидаемого xRocket-бота (отдельно testnet/production) и допустимый Telegram start/startapp token. Он не переходит по URL и не вычисляет его из ID. Проверка формы ссылки не подтверждает право пользователя на её получение. Реальные ссылки оплаты и получения чеков могут быть чувствительными; отправляйте только нужному клиенту, не публикуйте в логах или документации. Сохраните авторизацию и получателя на стороне приложения.

Описание и явно заданное имя приложения экранируются, управляющие символы фильтруются, длина ограничена. Форматтер не копирует отдельные поля плательщика, Telegram ID/username, адрес кошелька, txHash, callback, произвольные ID или подписи. Но строку описания задаёт разработчик: не помещайте туда персональные данные, токены и ссылки. Также защищайте журналы собственного HTTP-клиента Telegram, URL запроса которого содержит токен бота. См. [logging](logging.md).

Только провайдер и доверенное состояние вашего заказа подтверждают финансовый результат; карточка лишь отображает переданный ей статус.

## English

The optional `xrocket_pay.telegram` module converts xRocket DTOs to parameters for Telegram Bot API `sendMessage`. It performs no HTTP requests, Telegram sends or payment operations. The result is ordinary Telegram HTML text and, where appropriate, an inline URL button, not a Telegram Payments invoice, a `pay: true` button or the separate Bot API `rich_message` format. Your application selects the chat, bot credentials, transport and notification timing.

All formatters take response DTOs, not create request bodies. The default language is Russian; set `language="en"` for English. Cards are labeled testnet by default. For production explicitly select `environment="production"` and pass a result from your own production app. The formatter setting never changes the REST client's environment. `merchant_name` is an optional presentation label. The module requires no Telegram framework and stores no application data.

The shared [function table](#formatters--форматтеры) lists expected fields and buttons. Cheque display depends on `state` and `deleted`; deleted cheques have no claim action. Cancellation is shown for active + deleted=true (also error + deleted=true for multi-cheques and deprecated cheques). Contradictory completed + deleted=true, unknown states or malformed flags render an unknown status. `payment_message` requires a valid timezone-aware `finalizedAt` before displaying a known terminal status and, when paid, the net receipt. Pending with explicit null renders processing. Missing/malformed timestamps and contradictory status evidence require reconciliation; no received-payment or net receipt claim is displayed. The deprecated Current cheque resource is not the Legacy API: its response omits the amount. Supply `amount=` from your own verified record or leave it unavailable. A multi-cheque's original amount and number of recipients are not its remaining allocations. Swap `failed` displays manual review rather than terminal failure; completed/cancelled may follow. Multi-cheque and deprecated cheque `error` describes paused claims that may resume.

### Integration and custom templates

- Format the authenticated REST DTO, or the correct inner object of a verified event after checking its type, ID and current state: `event["data"]["invoice"]` or `event["data"]["payment"]`, `event["data"]["swap"]` for swaps, and `event["data"]` for cheques, payouts and withdrawals.
- The dictionary contains `text`, `parse_mode="HTML"` and optional `reply_markup`. Your own Bot API client can add the selected and verified recipient. There is no need to run an additional bot specifically for the SDK.
- If editing an older message whose action button is no longer applicable, specify an empty keyboard `{"inline_keyboard": []}` explicitly. Use `payment_message` for an individual payment: an open-amount invoice's `minPayment` is a minimum, not the amount actually received.
- Customize text and keyboard, or render your own messages directly from DTOs. Escape any added HTML data. Never invent links or re-enable actions the formatter suppressed.
- Implement your own notification policy and durable deduplication. Two events for a single invoice settlement may have different delivery IDs; do not send two receipts for one payment. Reconcile against current REST evidence and your saved order, and avoid replacing newer state with stale events. A Telegram request timeout does not prove a message was not delivered; never repeat a payment to compensate for a notification failure.

### Data protection

Buttons contain only links from the official response field. The formatter validates HTTPS, t.me, the expected xRocket bot for the selected environment, and the form of its Telegram start/startapp token. It neither follows the link nor derives one from an identifier. Link format checks do not establish ownership. Treat live invoice and cheque redemption links as sensitive. Choose the recipient in your own authenticated application and keep links out of logs, public groups and documentation.

Descriptions and explicit merchant names are escaped, control characters are filtered, and lengths are bounded. The formatter does not copy distinct payer fields, Telegram IDs/usernames, destination addresses, transaction hashes, callback data, arbitrary client IDs or signatures. The application still controls descriptions and names; do not place secrets, personal data or live links in them. Configure your own Telegram HTTP client's logging separately: its Bot API request URL contains the bot token. See [logging](logging.md).

The card only represents the status of the supplied DTO. Provider evidence and your verified order binding establish the actual financial outcome.

## Formatters / Форматтеры

| Function / Функция | DTO and notable fields / Поля ответа | Inline action / Кнопка |
|---|---|---|
| `invoice_message` | `InvoiceDto`: priceAmount or minPayment, priceCurrency, status | active + amount + official bot link / Оплатить |
| `payment_message` | One `InvoicePaymentDto`: payAmount, payCurrency, status, finalizedAt; net receiveAmount and receiveCurrency only for finalized paid | None / Нет |
| `cheque_message` | Deprecated Current `ChequeResponseDto`: asset, state, deleted, optional caller amount | active, not deleted + official Mini App link (or explicit valid bot link when Mini App field is absent) |
| `personal_cheque_message` | `PersonalChequeResponseDto`: amount, asset, state, deleted | active, not deleted + valid amount and bot link / Получить чек |
| `multi_cheque_message` | `MultiChequeResponseDto`: amount, amountPerUser, asset, users, state, deleted | active, not deleted + amounts and Mini App link / Получить долю |
| `payout_message` | `AppPayoutResponseDto`: amount, asset, status | None; transfer requires no claim / Нет |
| `withdrawal_message` | `WithdrawalResponseDto`: amount, asset, network, status | None / Нет |
| `withdrawal_link_message` | Response of create_withdrawal_link, top-level telegramMiniAppLink | Review in xRocket; not proof of withdrawal / Проверить вывод |
| `swap_message` | `SwapResponseDto`: fromAmount, fromAsset, toAmount, toAsset, status; not a quote | None / Нет |

## Examples

The following examples use synthetic DTOs, perform no requests and contain no working payment or claim links. In your application, obtain these fields from the authenticated API; never fabricate the link.

Следующие примеры используют условные данные и не отправляют запросы. Подставляйте DTO вашего приложения из API; не создавайте ссылки самостоятельно.

```python
from xrocket_pay.telegram import invoice_message, payment_message, swap_message

# Synthetic invoice: shows the amount and testnet label, no real payment link.
invoice = {"priceAmount": "0.1", "priceCurrency": "USDT", "status": "active"}
card = invoice_message(invoice, language="ru", environment="testnet",
                       merchant_name="Demo")
assert "0,1 USDT" in card["text"]
assert card["parse_mode"] == "HTML"
assert "reply_markup" not in card  # No provider link supplied.

receipt = payment_message({
    "status": "paid", "finalizedAt": "2026-01-01T10:00:00Z",
    "payAmount": "0.1", "payCurrency": "USDT",
    "receiveAmount": "0.097", "receiveCurrency": "USDT"
}, language="en")
assert "Net received" in receipt["text"]
assert "reply_markup" not in receipt

review = swap_message({"status": "failed", "fromAmount": "1", "fromAsset": "USDT",
                       "toAmount": "0.5", "toAsset": "GRAM"}, language="en")
assert "manual review" in review["text"]
```

If your authenticated active invoice includes a valid provider link, the same formatter returns an inline payment URL. These parameters may be inspected or customized locally before your own authorized send. Если API вернул подходящую ссылку, форматтер добавит кнопку; управление отправкой остаётся в приложении.

```python
from xrocket_pay.telegram import invoice_message

def message_parameters(invoice, chat_id):
    """Prepare a payload for an already selected recipient; does not send."""
    card = invoice_message(invoice, language="en", environment="testnet")
    # Keep any validated action URL; replace only the developer-defined text.
    card["text"] = "<b>Your invoice</b>\nCheck the details in xRocket."
    return {"chat_id": chat_id, **card}

# To replace an existing message, the application may use the same text and:
def keyboard_for_edit(card):
    return card.get("reply_markup", {"inline_keyboard": []})
```

## Official references / Первоисточники

[Telegram sendMessage](https://core.telegram.org/bots/api#sendmessage) · [Formatting options](https://core.telegram.org/bots/api#formatting-options) · [Inline buttons](https://core.telegram.org/bots/api#inlinekeyboardbutton) · [Invoice events](https://docs.xrocket.exchange/api/pay/webhooks/invoice) · [Current cheque events](https://docs.xrocket.exchange/api/pay/webhooks/cheque) · [Multi-cheque events](https://docs.xrocket.exchange/api/pay/webhooks/multi-cheque) · [Swap events](https://docs.xrocket.exchange/api/pay/webhooks/swap) · [Migration and cheque links](https://docs.xrocket.exchange/api/pay/migration-cheques).
