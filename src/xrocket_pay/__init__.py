"""Independent clients for xRocket Pay Current API / Клиенты актуального Pay API."""
import logging as _logging

from ._api import SyncEndpoints, AsyncEndpoints
from ._transport import SyncTransport, AsyncTransport
from .errors import XRocketError, APIError, AuthenticationError, ProtocolError, TransportError


# Define the public classes before importing helpers so their runtime annotations
# can refer to these exact classes without a circular import or a pickle path change.
class XRocketPay(SyncEndpoints, SyncTransport):
    """Synchronous Pay client; defaults to testnet / Синхронный клиент."""


class AsyncXRocketPay(AsyncEndpoints, AsyncTransport):
    """Asynchronous Pay client; defaults to testnet / Асинхронный клиент."""


from .webhooks import (WebhookVerificationError, verify_webhook, webhook_delivery_id,
                       VerifiedWebhookEvent, verify_webhook_event, WebhookState, WebhookStatus)
from .pricing import (AsyncFiatPricer, FiatPricer, FiatQuote, RateUnavailable, calculate_fiat_quote,
                      FeeQuote, FeeMode, FeeUnavailable, calculate_fee_quote)

from .checkout import (
    CheckoutTerms, Checkout, InvoiceCreated, CheckoutError, CheckoutVerification,
    CheckoutNetworkUnavailable, prepare_checkout, create_checkout, async_create_checkout,
    verify_checkout_payment, check_checkout, async_check_checkout,
    get_checkout_networks, async_get_checkout_networks, underpayment_message,
    verify_internal_payment, check_internal_payment, async_check_internal_payment,
)
from .withdrawals import (
    WithdrawalDebit, WithdrawalIssue, WithdrawalPreflightError, WithdrawalQuote,
    calculate_withdrawal_quote, quote_withdrawal, async_quote_withdrawal,
)
from .identifiers import (
    OperationKind, make_client_id, validate_client_id, client_id_field,
    client_id_payload, client_id_lookup,
)

from .pagination import (
    CursorEndpoint, PAGINATED_ENDPOINTS, CursorPage, PaginationError,
    PaginationLimitError, iter_pages, async_iter_pages, collect_items, async_collect_items,
)

from .invoice_options import attach_payment_address, async_attach_payment_address, invoice_payment_link

from .config import ClientConfig

from .payouts import (
    PayoutEntry, MassPayoutPlan, MassPayoutResult, PayoutOutcome, PayoutPlanningError,
    calculate_mass_payout_plan, plan_mass_payouts, async_plan_mass_payouts, reconcile_mass_payouts,
)
from .swaps import (
    SwapMode, SwapIssue, SwapStatus, SwapPreflightError, SwapQuote, calculate_swap_quote,
    quote_swap, async_quote_swap, SwapObservation, SwapLookup,
    find_swap_by_client_id, async_find_swap_by_client_id,
)
from .invoice_summary import (
    InvoicePaymentSummary, summarize_invoice_payments, get_invoice_summary, async_get_invoice_summary,
)

_logging.getLogger(__name__).addHandler(_logging.NullHandler())

__version__ = "0.4.1"
__all__ = [
    "XRocketPay", "AsyncXRocketPay", "XRocketError", "APIError",
    "AuthenticationError", "ProtocolError", "TransportError",
    "WebhookVerificationError", "verify_webhook", "webhook_delivery_id",
    "FiatPricer", "AsyncFiatPricer", "FiatQuote", "RateUnavailable",
    "calculate_fiat_quote", "FeeQuote", "FeeMode", "FeeUnavailable", "calculate_fee_quote", "__version__",
    "CheckoutTerms", "Checkout", "InvoiceCreated", "CheckoutError", "CheckoutVerification",
    "CheckoutNetworkUnavailable", "prepare_checkout", "create_checkout", "async_create_checkout",
    "verify_checkout_payment", "check_checkout", "async_check_checkout", "get_checkout_networks",
    "async_get_checkout_networks", "underpayment_message",
    "verify_internal_payment", "check_internal_payment", "async_check_internal_payment",
    "WithdrawalDebit", "WithdrawalIssue", "WithdrawalPreflightError", "WithdrawalQuote",
    "calculate_withdrawal_quote", "quote_withdrawal", "async_quote_withdrawal",
    "OperationKind", "make_client_id", "validate_client_id", "client_id_field",
    "client_id_payload", "client_id_lookup",
    "VerifiedWebhookEvent", "verify_webhook_event",
    "CursorEndpoint", "PAGINATED_ENDPOINTS", "CursorPage", "PaginationError",
    "PaginationLimitError", "iter_pages", "async_iter_pages", "collect_items", "async_collect_items",
    "attach_payment_address", "async_attach_payment_address", "invoice_payment_link",
    "ClientConfig",
    "WebhookState", "WebhookStatus",
    "PayoutEntry", "MassPayoutPlan", "MassPayoutResult", "PayoutOutcome", "PayoutPlanningError",
    "calculate_mass_payout_plan", "plan_mass_payouts", "async_plan_mass_payouts", "reconcile_mass_payouts",
    "SwapMode", "SwapIssue", "SwapStatus", "SwapPreflightError", "SwapQuote", "calculate_swap_quote",
    "quote_swap", "async_quote_swap", "SwapObservation", "SwapLookup",
    "find_swap_by_client_id", "async_find_swap_by_client_id",
    "InvoicePaymentSummary", "summarize_invoice_payments", "get_invoice_summary", "async_get_invoice_summary",
]
