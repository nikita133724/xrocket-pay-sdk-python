"""Two payment options for one existing invoice / Два способа оплаты одного счёта.

Address creation is one explicit write, never a new invoice or an automatic
retry. Telegram link formatting is local; it does not open or send the link.
"""
from __future__ import annotations

import asyncio
from collections.abc import Mapping
from typing import TYPE_CHECKING

from .checkout import (
    Checkout, CheckoutTerms, _Clock, _ValidationFailure, _checked_terms, _error,
    _identifier, _timestamp, _utc, _validated_address, _validated_invoice,
    async_get_checkout_networks, get_checkout_networks,
)
from .telegram import Environment, _action_link, _links
from .types import InvoiceCreatePaymentAddressRequestDto

if TYPE_CHECKING:
    from . import AsyncXRocketPay, XRocketPay

__all__ = ["attach_payment_address", "async_attach_payment_address", "invoice_payment_link"]


def invoice_payment_link(invoice: Mapping[str, object], *, environment: Environment = "testnet",
                         now: _Clock = _utc) -> str | None:
    """Return a validated official Telegram invoice link / Безопасная ссылка оплаты.

    Pass an authenticated create_invoice/get_invoice response from your own app,
    matched to your saved order. The opaque link itself cannot prove ownership.
    Передавайте ответ своего приложения, а не произвольные данные клиента сайта.
    """
    if environment not in ("testnet", "production"):
        raise ValueError("environment must be testnet or production")
    if not isinstance(invoice, Mapping) or invoice.get("status") != "active":
        return None
    expires = invoice.get("expiresAt")
    if expires is not None:
        try:
            if _timestamp(expires) <= now():
                return None
        except (ValueError, TypeError, OverflowError):
            return None
    # Current API publishes telegramBotLink. Never fabricate a link from an ID,
    # use unpopulated webLink/mini app fields, or infer the app from an opaque slug.
    return _action_link(_links(invoice), environment, mini=False)


def attach_payment_address(client: XRocketPay, terms: CheckoutTerms, invoice_id: str, *,
                           now: _Clock = _utc) -> Checkout:
    """Attach an address to a previously created fixed invoice / Один существующий счёт.

    Persist the existing order and invoice ID, serialize address-creation
    requests in your application, and retain the returned Checkout.
    Never repeat an uncertain address creation without explicit reconciliation.
    """
    _checked_terms(terms)
    invoice_id = _identifier(invoice_id, "invoice id")
    stage = "network_validate"
    try:
        if terms.network not in get_checkout_networks(client, asset=terms.asset):
            raise _ValidationFailure("network_not_advertised_for_asset")
        # After the catalog read, fetch the existing invoice just before the POST.
        # Проверяем состояние перед единственной явной записью.
        stage = "invoice_lookup"
        row = client.get_invoice(invoice_id=invoice_id)
        stage = "invoice_validate"
        expiry = _validated_invoice(terms, invoice_id, row, now())
        if expiry <= now():
            raise _ValidationFailure("invoice_expired")
        stage = "address_create"
        request: InvoiceCreatePaymentAddressRequestDto = {"payNetwork": terms.network}
        address = client.create_invoice_payment_address(request, invoice_id=invoice_id)
        stage = "address_validate"
        return _validated_address(terms, invoice_id, client.environment, expiry, address, now())
    except Exception as exc:
        # An invoice lookup/validation is read-only. A malformed address response
        # follows a write that may already have taken effect.
        error = _error(terms, stage, invoice_id, exc, unknown=stage == "address_validate")
    # Raising outside the caught exception avoids retaining its API body/context.
    raise error from None


async def async_attach_payment_address(client: AsyncXRocketPay, terms: CheckoutTerms,
                                       invoice_id: str, *, now: _Clock = _utc) -> Checkout:
    """Async equivalent / Асинхронно получить адрес существующего счёта."""
    _checked_terms(terms)
    invoice_id = _identifier(invoice_id, "invoice id")
    stage = "network_validate"
    try:
        if terms.network not in await async_get_checkout_networks(client, asset=terms.asset):
            raise _ValidationFailure("network_not_advertised_for_asset")
        stage = "invoice_lookup"
        row = await client.get_invoice(invoice_id=invoice_id)
        stage = "invoice_validate"
        expiry = _validated_invoice(terms, invoice_id, row, now())
        if expiry <= now():
            raise _ValidationFailure("invoice_expired")
        stage = "address_create"
        request: InvoiceCreatePaymentAddressRequestDto = {"payNetwork": terms.network}
        address = await client.create_invoice_payment_address(request, invoice_id=invoice_id)
        stage = "address_validate"
        return _validated_address(terms, invoice_id, client.environment, expiry, address, now())
    except asyncio.CancelledError as exc:
        # Cancellation is not proof that the POST did not take effect.
        exc.add_note(f"checkout cancelled at {stage}; order={terms.client_invoice_id}, "
                     f"invoice={invoice_id}; reconcile")
        raise
    except Exception as exc:
        error = _error(terms, stage, invoice_id, exc, unknown=stage == "address_validate")
    # Raising outside the caught exception avoids retaining its API body/context.
    raise error from None