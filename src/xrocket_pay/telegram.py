"""Telegram payment cards. Pure formatting, no sends / Только оформление, без сети."""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from html import escape
from typing import Literal, NotRequired, TypedDict

from .webhooks import _payment_finality

Language = Literal["ru", "en"]
Environment = Literal["testnet", "production"]
DTO = Mapping[str, object]
_Label = tuple[str, str]

__all__ = [
    "TelegramMessage", "invoice_message", "payment_message", "cheque_message", "personal_cheque_message", "multi_cheque_message",
    "payout_message", "withdrawal_message", "withdrawal_link_message", "swap_message",
]


class _Button(TypedDict):
    text: str
    url: str


class _InlineKeyboard(TypedDict):
    inline_keyboard: list[list[_Button]]


class TelegramMessage(TypedDict):
    """JSON parameters for sendMessage, except chat_id / Параметры без chat_id."""
    text: str
    parse_mode: Literal["HTML"]
    reply_markup: NotRequired[_InlineKeyboard]


def _public_text(value: object, limit: int) -> str:
    """Bound and escape before adding markup / Ограничить и экранировать до разметки."""
    if not isinstance(value, str):
        return ""
    # Collapse newlines and discard formatting controls, including bidi overrides.
    raw = value[:limit + 1]
    raw = " ".join(raw.split())
    raw = "".join(c for c in raw if c == "\u200d" or not unicodedata.category(c).startswith("C"))
    if len(value) > limit:
        raw = raw[:limit - 1].rstrip() + "…"
    return escape(raw, quote=True)


_CODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,23}", re.ASCII)
_MONEY = re.compile(r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?", re.ASCII)


def _amount(value: object, asset: object, language: Language) -> str | None:
    # Amounts on the wire are decimal strings, never floats. No rounding.
    if not isinstance(value, str) or len(value) > 80 or not _MONEY.fullmatch(value):
        return None
    if not isinstance(asset, str) or not _CODE.fullmatch(asset):
        return None
    if "." in value:
        value = value.rstrip("0").rstrip(".")
    return (value.replace(".", ",") if language == "ru" else value) + " " + asset


def _action_link(data: DTO, environment: Environment, *, mini: bool) -> str | None:
    """Validate an API-provided Telegram URL without rewriting it / Без сборки ссылок."""
    bot = "xrocket_testnet_bot" if environment == "testnet" else "xrocket"
    # Exact scheme, authority, bot and one opaque start parameter. Deny usernames,
    # ports, redirects, escapes, fragments, controls, duplicate query keys.
    head = rf"https://t[.]me/(?i:{bot})"
    tail = (r"/[A-Za-z0-9_]{1,64}\?startapp=[A-Za-z0-9_-]{1,512}" if mini
            else r"\?start=[A-Za-z0-9_-]{1,64}")
    url = data.get("telegramMiniAppLink" if mini else "telegramBotLink")
    return url if isinstance(url, str) and len(url) <= 650 and re.fullmatch(head + tail, url, re.ASCII) else None


class _Card:
    def __init__(self, data: DTO, language: Language, environment: Environment, merchant_name: str | None):
        if language not in ("ru", "en") or environment not in ("testnet", "production"):
            raise ValueError("language must be ru/en; environment must be testnet/production")
        self.data = data
        self.language = language
        self.environment = environment
        self.merchant = _public_text(merchant_name, 80)
        self.body: list[str] = []

    def tr(self, label: _Label) -> str:
        return label[0 if self.language == "ru" else 1]

    def money(self, label: _Label, amount_key: str = "amount", asset_key: str = "asset") -> bool:
        amount = _amount(self.data.get(amount_key), self.data.get(asset_key), self.language)
        if amount is not None:
            self.body.append(f"{self.tr(label)}: <b>{amount}</b>")
        return amount is not None

    def render(self, title: _Label, button: _Label | None = None, url: str | None = None) -> TelegramMessage:
        lines = [f"<b>{self.tr(title)}</b>", *self.body]
        if self.merchant:
            lines.append(self.tr(("Приложение", "App")) + ": <code>" + self.merchant + "</code>")
        description = _public_text(self.data.get("description"), 240)
        if description:
            lines.extend(["", self.tr(("Описание", "Description")) + ": <code>" + description + "</code>"])
        if self.environment == "testnet":
            lines.extend(["", self.tr(("🧪 Тестовая сеть · без реальных средств", "🧪 Testnet · no real funds"))])
        message: TelegramMessage = {"text": "\n".join(lines), "parse_mode": "HTML"}
        if button and url:
            message["reply_markup"] = {"inline_keyboard": [[{"text": self.tr(button), "url": url}]]}
        return message


_AMOUNT = ("Сумма", "Amount")
_INVOICE = {
    "active": ("🧾 Счёт к оплате", "🧾 Invoice ready to pay"),
    "paid": ("✅ Счёт оплачен", "✅ Invoice paid"),
    "partially_paid": ("◔ Счёт частично оплачен", "◔ Invoice partially paid"),
    "cancelled": ("🚫 Счёт отменён", "🚫 Invoice cancelled"),
    "expired": ("⏳ Срок счёта истёк", "⏳ Invoice expired"),
}
_PAYOUT = {
    "finished": ("✅ Перевод выполнен", "✅ Transfer completed"),
    "pending": ("⏳ Перевод обрабатывается", "⏳ Transfer processing"),
    "failed": ("❌ Перевод не выполнен", "❌ Transfer failed"),
}
_WITHDRAWAL = {
    "CREATED": ("⏳ Вывод запрошен", "⏳ Withdrawal requested"),
    "COMPLETED": ("✅ Вывод выполнен", "✅ Withdrawal completed"),
    "FAIL": ("❌ Вывод не выполнен", "❌ Withdrawal failed"),
}
_SWAP = {
    "pending": ("⏳ Обмен обрабатывается", "⏳ Swap processing"),
    "completed": ("✅ Обмен завершён", "✅ Swap completed"),
    "cancelled": ("🚫 Обмен отменён", "🚫 Swap cancelled"),
    "failed": ("⚠️ Обмен на ручной проверке", "⚠️ Swap awaiting manual review"),
    "paused": ("⏸ Обмен приостановлен", "⏸ Swap paused"),
}


def _status(data: DTO, key: str = "status") -> str:
    s = data.get(key)
    return s if isinstance(s, str) else ""


def _links(data: DTO) -> DTO:
    links = data.get("links")
    return links if isinstance(links, Mapping) else {}


def invoice_message(data: DTO, *, language: Language = "ru", environment: Environment = "testnet",
                    merchant_name: str | None = None) -> TelegramMessage:
    """Format InvoiceDto, not a payment or webhook envelope / Оформить именно счёт."""
    card = _Card(data, language, environment, merchant_name)
    status = _status(data)
    if data.get("priceAmount") is None:
        has_amount = card.money(("Минимум", "Minimum"), "minPayment", "priceCurrency")
    else:
        has_amount = card.money(_AMOUNT, "priceAmount", "priceCurrency")
    url = _action_link(_links(data), environment, mini=False) if status == "active" and has_amount else None
    return card.render(_INVOICE.get(status, ("ℹ️ Статус счёта неизвестен", "ℹ️ Invoice status unavailable")),
                       ("Оплатить", "Pay invoice"), url)


def payment_message(data: DTO, *, language: Language = "ru", environment: Environment = "testnet",
                    merchant_name: str | None = None) -> TelegramMessage:
    """One payment of an invoice / Фактический платёж, а не цена всего счёта."""
    card = _Card(data, language, environment, merchant_name)
    status = _status(data)
    titles = {
        "pending": ("⏳ Платёж обрабатывается", "⏳ Payment processing"),
        "paid": ("✅ Платёж получен", "✅ Payment received"),
        "expired": ("⏳ Срок платежа истёк", "⏳ Payment expired"),
        "cancelled": ("🚫 Платёж отменён", "🚫 Payment cancelled"),
        "failed": ("❌ Платёж не прошёл", "❌ Payment failed"),
    }
    # Share the verifier's finality rule, preserving explicit null vs absence.
    # Не превращаем неизвестный или незавершённый платёж в квитанцию.
    evidence = {"finalizedAt": data["finalizedAt"]} if "finalizedAt" in data else {}
    terminal = _payment_finality(evidence)
    unknown = ("ℹ️ Статус платежа неизвестен, требуется сверка",
               "ℹ️ Payment status unavailable; reconciliation needed")
    card.money(("Сумма платежа", "Payment amount"), "payAmount", "payCurrency")
    if terminal is True and status != "pending":
        title = titles.get(status, unknown)
        if status == "paid":
            card.money(("Зачислено после комиссии", "Net received"), "receiveAmount", "receiveCurrency")
    elif terminal is False and status == "pending":
        title = titles["pending"]
    else:
        title = unknown
    return card.render(title)


def cheque_message(data: DTO, *, amount: str | None = None, language: Language = "ru",
                   environment: Environment = "testnet",
                   merchant_name: str | None = None) -> TelegramMessage:
    """Format deprecated Current /api/v1/cheques (ChequeResponseDto).

    The response omits the amount. Supply the verified decimal string from your
    own record of this cheque; never infer it. / В ответе суммы нет: можно
    передать проверенную сумму из собственной записи чека.
    """
    card = _Card(data, language, environment, merchant_name)
    known_amount = _amount(amount, data.get("asset"), language)
    if known_amount is None:
        card.body.append(card.tr(("Сумма: не указана", "Amount: unavailable")))
        asset = data.get("asset")
        if isinstance(asset, str) and _CODE.fullmatch(asset):
            card.body.append(card.tr(("Валюта", "Currency")) + f": {asset}")
    else:
        card.body.append(card.tr(("Сумма по вашей записи", "Recorded amount")) + f": <b>{known_amount}</b>")
    state, deleted = _status(data, "state"), data.get("deleted")
    titles = {
        "active": ("🎁 Чек доступен", "🎁 Cheque available"),
        "completed": ("✅ Чек полностью получен", "✅ Cheque fully claimed"),
        "draft": ("📝 Черновик чека", "📝 Cheque draft"),
        "error": ("⏸ Получение чека приостановлено", "⏸ Cheque claims paused"),
    }
    unknown = ("ℹ️ Статус чека неизвестен", "ℹ️ Cheque status unavailable")
    url = None
    if deleted is True and state in ("active", "error"):
        title = ("🚫 Чек отменён", "🚫 Cheque cancelled")
    elif deleted is not False:
        title = unknown
    else:
        title = titles.get(state, unknown)
        if state == "active":
            links = _links(data)
            # Current API fills only telegramMiniAppLink today. If a valid
            # telegramBotLink is returned later, it is accepted when the
            # Mini App field is absent. Never route via webLink or build a URL.
            candidate = links.get("telegramMiniAppLink")
            if candidate is None or candidate == "":
                url = _action_link(links, environment, mini=False)
            else:
                url = _action_link(links, environment, mini=True)
    return card.render(title, ("Получить чек", "Claim cheque"), url)


def _cheque(data: DTO, multi: bool, language: Language, environment: Environment,
            merchant_name: str | None) -> TelegramMessage:
    card = _Card(data, language, environment, merchant_name)
    has_amount = card.money(("Всего", "Total") if multi else _AMOUNT)
    if multi:
        has_amount = card.money(("Каждому", "Per person"), "amountPerUser") and has_amount
        users = data.get("users")
        if type(users) is int and 0 < users <= 1_000_000_000:
            card.body.append(card.tr(("Получателей", "Recipients")) + f": {users}")
    name = ("Мультичек", "Multi-cheque") if multi else ("Личный чек", "Personal cheque")
    state, deleted = _status(data, "state"), data.get("deleted")
    button = ("Получить свою долю", "Claim my share") if multi else ("Получить чек", "Claim cheque")
    url = None
    if deleted is True and (state == "active" or (multi and state == "error")):
        title = ("🚫 " + name[0] + " отменён", "🚫 " + name[1] + " cancelled")
    elif deleted is not False:
        title = ("ℹ️ Статус чека неизвестен", "ℹ️ Cheque status unavailable")
    elif state == "active":
        title = ("🎁 " + name[0] + " доступен", "🎁 " + name[1] + " available")
        if has_amount:
            url = _action_link(_links(data), environment, mini=multi)
    elif state == "completed":
        title = (("✅ Мультичек полностью разобран", "✅ Multi-cheque fully claimed") if multi
                 else ("✅ Личный чек получен", "✅ Personal cheque claimed"))
    elif state == "error" and multi:
        title = ("⏸ Выдача по мультичеку приостановлена", "⏸ Multi-cheque claims paused")
    else:
        title = ("ℹ️ Статус чека неизвестен", "ℹ️ Cheque status unavailable")
    return card.render(title, button, url)


def personal_cheque_message(data: DTO, *, language: Language = "ru", environment: Environment = "testnet",
                            merchant_name: str | None = None) -> TelegramMessage:
    """A claim invitation or receipt / Приглашение получить личный чек или квитанция."""
    return _cheque(data, False, language, environment, merchant_name)


def multi_cheque_message(data: DTO, *, language: Language = "ru", environment: Environment = "testnet",
                         merchant_name: str | None = None) -> TelegramMessage:
    """Total, share per person and original capacity / Сумма, доля и число получателей."""
    return _cheque(data, True, language, environment, merchant_name)


def payout_message(data: DTO, *, language: Language = "ru", environment: Environment = "testnet",
                   merchant_name: str | None = None) -> TelegramMessage:
    """A direct xRocket transfer has no claim link / Перевод не требует получения по кнопке."""
    card = _Card(data, language, environment, merchant_name)
    card.money(_AMOUNT)
    return card.render(_PAYOUT.get(_status(data), ("ℹ️ Статус перевода неизвестен", "ℹ️ Transfer status unavailable")))


def withdrawal_message(data: DTO, *, language: Language = "ru", environment: Environment = "testnet",
                       merchant_name: str | None = None) -> TelegramMessage:
    """Withdrawal status only; never expose addresses / Статус вывода без адресов и хешей."""
    card = _Card(data, language, environment, merchant_name)
    card.money(_AMOUNT)
    network = data.get("network")
    if network in ("TON", "BSC", "ETH", "BTC", "TRX", "SOL", "LTC"):
        card.body.append(card.tr(("Сеть", "Network")) + f": {network}")
    return card.render(_WITHDRAWAL.get(_status(data), ("ℹ️ Статус вывода неизвестен", "ℹ️ Withdrawal status unavailable")))


def withdrawal_link_message(data: DTO, *, language: Language = "ru", environment: Environment = "testnet",
                            merchant_name: str | None = None) -> TelegramMessage:
    """Review link, NOT a withdrawal receipt / Ссылка на подтверждение, не факт вывода."""
    card = _Card(data, language, environment, merchant_name)
    card.body.append(card.tr(("Перед подтверждением проверьте в xRocket сумму, сеть и адрес.",
                              "Check the amount, network and address in xRocket before confirming.")))
    return card.render(("↗️ Подтверждение вывода", "↗️ Review withdrawal"),
                       ("Проверить вывод", "Review withdrawal"), _action_link(data, environment, mini=True))


def swap_message(data: DTO, *, language: Language = "ru", environment: Environment = "testnet",
                 merchant_name: str | None = None) -> TelegramMessage:
    """Render a swap order, not a quote / Оформить заявку на обмен, не котировку."""
    card = _Card(data, language, environment, merchant_name)
    card.money(("Из", "From"), "fromAmount", "fromAsset")
    card.money(("В", "To"), "toAmount", "toAsset")
    return card.render(_SWAP.get(_status(data), ("ℹ️ Статус обмена неизвестен", "ℹ️ Swap status unavailable")))