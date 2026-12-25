"""Typed Pay API v1 payloads / Типизированные структуры Pay API v1.

Names match the public OpenAPI JSON; fields keep their wire spelling and
are intentionally not used to discard unknown response properties.
Названия полей совпадают с API; неизвестные поля ответа сохраняются.
"""

from decimal import Decimal
from typing import Any, Literal, Mapping, Required, TypedDict, Union

Money = str | Decimal
"""Exact monetary input / Точный денежный ввод, без float."""


class HealthResponse(TypedDict, total=False):
    """Health metadata may be omitted / Дополнительные поля могут отсутствовать."""
    status: Required[str]
    info: list[Mapping[str, Any]]
    error: list[Mapping[str, Any]]
    details: list[Mapping[str, Any]]


class AppResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    id: Required[str]
    name: Required[str]
    feePercents: Required[int | float]


class AppBalanceResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    asset: Required[str]
    balance: Required[str]
    available: Required[str]
    holds: Required[str]


class AppBalancesResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    balances: Required[list["AppBalanceResponseDto"]]


class InvoiceWebhookDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    id: Required[str]
    timestamp: Required[str]
    type: Required[str]
    data: Required[Union["InvoiceStatusChangedWebhookDataDto", "PaymentStatusChangedWebhookDataDto"]]


class InvoiceCallbackDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    callbackUrl: str
    payload: Mapping[str, Any]


class InvoiceUrlDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    successUrl: str
    cancelUrl: str


class InvoiceCustomerDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    id: str
    email: str
    telegramId: str
    telegramUsername: str


class InvoiceLinkDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    telegramBotLink: Required[str]
    telegramMiniAppLink: str
    webLink: str


class InvoiceDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    id: Required[str]
    priceAmount: str
    minPayment: str
    priceCurrency: Required[str]
    payCurrencies: list[str]
    clientInvoiceId: str
    description: str
    expiresIn: int
    createdAt: Required[str]
    expiresAt: str | None
    status: Required[Literal["active", "paid", "partially_paid", "expired", "cancelled"]]
    callback: "InvoiceCallbackDto"
    url: "InvoiceUrlDto"
    customer: "InvoiceCustomerDto"
    links: Required["InvoiceLinkDto"]


class InvoiceStatusChangedWebhookDataDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    event: Required[Literal["invoice_status_changed"]]
    invoice: Required["InvoiceDto"]


class InvoicePaymentDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    id: str
    status: Required[Literal["pending", "paid", "expired", "failed", "cancelled"]]
    finalizedAt: str | None
    payAmount: Required[str]
    payCurrency: Required[str]
    receiveAmount: Required[str]
    receiveCurrency: Required[str]
    transactions: Required[list[Union["InvoiceBlockchainTransactionDto", "InvoiceInternalTransactionDto"]]]


class PaymentStatusChangedWebhookDataDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    event: Required[Literal["payment_status_changed"]]
    invoice: Required["InvoiceDto"]
    payment: Required["InvoicePaymentDto"]


class InvoicePaymentPayerDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    email: str
    telegramId: str
    telegramUsername: str


class InvoiceInternalTransactionDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    id: Required[str]
    status: Required[Literal["pending", "confirming", "confirmed", "failed"]]
    payAmount: str | None
    payCurrency: str | None
    receiveAmount: str | None
    receiveCurrency: str | None
    comment: str
    payer: "InvoicePaymentPayerDto"
    createdAt: Required[str]
    finalizedAt: str | None
    type: Required[Literal["internal"]]


class InvoicePaymentTransactionBlockchainDetailsDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    network: Required[str]
    txHash: Required[str]
    amount: Required[str]
    currency: Required[str]
    status: Required[Literal["pending", "confirming", "confirmed", "failed"]]


class InvoiceBlockchainTransactionDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    id: Required[str]
    status: Required[Literal["pending", "confirming", "confirmed", "failed"]]
    payAmount: str | None
    payCurrency: str | None
    receiveAmount: str | None
    receiveCurrency: str | None
    comment: str
    payer: "InvoicePaymentPayerDto"
    createdAt: Required[str]
    finalizedAt: str | None
    type: Required[Literal["blockchain"]]
    tx: "InvoicePaymentTransactionBlockchainDetailsDto"


class AmountInvalidExceptionDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    min: Required[str]
    max: Required[str]


class InvoiceCallbackRequestDto(TypedDict, total=False):
    """API request schema / Схема запроса API."""
    callbackUrl: str
    payload: Mapping[str, Any]


class InvoiceUrlRequestDto(TypedDict, total=False):
    """API request schema / Схема запроса API."""
    successUrl: str
    cancelUrl: str


class InvoiceCustomerRequestDto(TypedDict, total=False):
    """API request schema / Схема запроса API."""
    id: str
    email: str
    telegramId: str
    telegramUsername: str


class InvoiceCreateRequestDto(TypedDict, total=False):
    """Fixed or open invoice / Инвойс с фиксированной или открытой суммой.

    Supply priceAmount or minPayment, exactly one. Optional payCurrencies
    must match the priceCurrency code; numPayments is an integer 1..1000000.
    payoutCurrency may differ from priceCurrency; API verifies compatibility.
    Укажите только priceAmount либо minPayment. Необязательный payCurrencies
    содержит один код priceCurrency, numPayments — от 1 до 1000000.
    Валюта выплаты может отличаться; допустимость определяет API.
    """
    priceAmount: Money
    minPayment: Money
    numPayments: int
    priceCurrency: Required[str]
    payoutCurrency: str
    payCurrencies: list[str]
    clientInvoiceId: str
    description: str
    expiresIn: int
    callback: "InvoiceCallbackRequestDto"
    url: "InvoiceUrlRequestDto"
    customer: "InvoiceCustomerRequestDto"
    data: Mapping[str, Any]
    platformId: str


class CursorPaginationResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    total: Required[int]
    next: Required[str | None]


class InvoiceListResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    items: Required[list["InvoiceDto"]]
    pagination: Required["CursorPaginationResponseDto"]


class InvoicePaymentListPaginationDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    next: Required[str | None]


class InvoicePaymentListResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    items: Required[list["InvoicePaymentDto"]]
    pagination: Required["InvoicePaymentListPaginationDto"]


class ChequeLinkResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    telegramBotLink: str
    telegramMiniAppLink: str
    webLink: str


class ChequeCallbackResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    callbackUrl: str
    payload: Mapping[str, Any]


class ChequeUrlResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    successUrl: str
    cancelUrl: str


class ChequeResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    chequeId: Required[str]
    clientChequeId: str
    asset: Required[str]
    description: str
    targetType: Literal["user_id", "telegram_user_id", "telegram_username"]
    target: str
    links: Required["ChequeLinkResponseDto"]
    state: Literal["active", "completed", "draft", "error"]
    deleted: Required[bool]
    callback: "ChequeCallbackResponseDto"
    url: "ChequeUrlResponseDto"


class ChequeWebhookDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    id: Required[str]
    timestamp: Required[str]
    type: Required[str]
    data: Required["ChequeResponseDto"]


class ChequeCallbackRequestDto(TypedDict, total=False):
    """API request schema / Схема запроса API."""
    callbackUrl: str
    payload: Mapping[str, Any]


class ChequeUrlRequestDto(TypedDict, total=False):
    """API request schema / Схема запроса API."""
    successUrl: str
    cancelUrl: str


class ChequeCreateRequestDto(TypedDict, total=False):
    """API request schema / Схема запроса API."""
    clientChequeId: str
    asset: Required[str]
    amount: Required[Money]
    password: str
    description: str
    callback: "ChequeCallbackRequestDto"
    url: "ChequeUrlRequestDto"
    targetType: Literal["user_id", "telegram_user_id", "telegram_username"]
    target: str


class ChequeListResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    items: Required[list["ChequeResponseDto"]]
    pagination: Required["CursorPaginationResponseDto"]


class ChequeUpdateRequestDto(TypedDict, total=False):
    """API request schema / Схема запроса API."""
    description: Union[str, None]


class PersonalChequeLinkResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    telegramBotLink: str


class PersonalChequeResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    chequeId: Required[str]
    clientChequeId: str
    asset: Required[str]
    amount: Required[str]
    description: str
    targetType: Literal["telegram_user_id"]
    target: str
    links: Required["PersonalChequeLinkResponseDto"]
    state: Required[Literal["active", "completed"]]
    deleted: Required[bool]
    callback: "ChequeCallbackResponseDto"


class PersonalChequeWebhookDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    id: Required[str]
    timestamp: Required[str]
    type: Required[str]
    data: Required["PersonalChequeResponseDto"]


class ClientDataProblemValidationDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    errors: Required[Mapping[str, Any]]


class PersonalChequeCreateRequestDto(TypedDict, total=False):
    """API request schema / Схема запроса API."""
    clientChequeId: str
    asset: Required[str]
    amount: Required[Money]
    description: str
    callback: "ChequeCallbackRequestDto"
    targetType: Required[Literal["telegram_user_id"]]
    target: Required[str]


class PersonalChequeListResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    items: Required[list["PersonalChequeResponseDto"]]
    pagination: Required["CursorPaginationResponseDto"]


class MultiChequeLinkResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    telegramMiniAppLink: Required[str]


class MultiChequeResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    chequeId: Required[str]
    clientChequeId: str
    asset: Required[str]
    amount: Required[str]
    amountPerUser: Required[str]
    users: Required[int]
    description: str
    links: Required["MultiChequeLinkResponseDto"]
    state: Required[Literal["active", "completed", "error"]]
    deleted: Required[bool]
    callback: "ChequeCallbackResponseDto"


class MultiChequeWebhookDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    id: Required[str]
    timestamp: Required[str]
    type: Required[str]
    data: Required["MultiChequeResponseDto"]


class MultiChequeCallbackRequestDto(TypedDict, total=False):
    """API request schema / Схема запроса API."""
    callbackUrl: str
    payload: Mapping[str, Any]


class MultiChequeCreateRequestDto(TypedDict, total=False):
    """API request schema / Схема запроса API."""
    clientChequeId: str
    asset: Required[str]
    amountPerUser: Required[Money]
    users: Required[int]
    password: str
    description: str
    callback: "MultiChequeCallbackRequestDto"


class MultiChequeListResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    items: Required[list["MultiChequeResponseDto"]]
    pagination: Required["CursorPaginationResponseDto"]


class MultiChequeUpdateRequestDto(TypedDict, total=False):
    """API request schema / Схема запроса API."""
    description: Union[str, None]


class PayoutCallbackDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    callbackUrl: str
    payload: Mapping[str, Any]


class AppPayoutResponseDto(TypedDict, total=False):
    """Fresh payouts resolve an internal user_id or retain telegram_user_id.

    Historical/testnet reads may also carry telegram_username. It is not a
    valid target type for creating a new payout.
    """
    payoutId: Required[str]
    clientPayoutId: str
    target: Required[str]
    targetType: Required[Literal["user_id", "telegram_user_id", "telegram_username"]]
    asset: Required[str]
    amount: Required[str]
    description: str
    status: Required[Literal["finished", "pending", "failed"]]
    callback: "PayoutCallbackDto"


class PayoutWebhookDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    id: Required[str]
    timestamp: Required[str]
    type: Required[str]
    data: Required["AppPayoutResponseDto"]


class PayoutCallbackRequestDto(TypedDict, total=False):
    """API request schema / Схема запроса API."""
    callbackUrl: str
    payload: Mapping[str, Any]


class AppPayoutCreateRequestDto(TypedDict, total=False):
    """API request schema / Схема запроса API."""
    clientPayoutId: str
    target: Required[str]
    targetType: Required[Literal["telegram_user_id"]]
    asset: Required[str]
    amount: Required[Money]
    description: str
    callback: "PayoutCallbackRequestDto"


class AppPayoutListResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    items: Required[list["AppPayoutResponseDto"]]
    pagination: Required["CursorPaginationResponseDto"]


class WithdrawalCallbackDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    callbackUrl: str
    payload: Mapping[str, Any]


class WithdrawalResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    withdrawalId: Required[str]
    network: Required[Literal["TON", "BSC", "ETH", "BTC", "TRX", "SOL", "LTC"]]
    address: Required[str]
    asset: Required[str]
    amount: Required[str]
    status: Literal["CREATED", "COMPLETED", "FAIL"]
    comment: str
    txHash: str
    txLink: str
    callback: "WithdrawalCallbackDto"


class WithdrawalWebhookDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    id: Required[str]
    timestamp: Required[str]
    type: Required[str]
    data: Required["WithdrawalResponseDto"]


class WithdrawalCallbackRequestDto(TypedDict, total=False):
    """API request schema / Схема запроса API."""
    callbackUrl: str
    payload: Mapping[str, Any]


class WithdrawalCreateRequestDto(TypedDict, total=False):
    """API request schema / Схема запроса API."""
    clientWithdrawalId: Required[str]
    network: Required[Literal["TON", "BSC", "ETH", "BTC", "TRX", "SOL", "LTC"]]
    address: Required[str]
    asset: Required[str]
    amount: Required[Money]
    comment: str
    callback: "WithdrawalCallbackRequestDto"


class WithdrawalListResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    items: Required[list["WithdrawalResponseDto"]]
    pagination: Required["CursorPaginationResponseDto"]


class WithdrawalQuotasResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    withdrawMinSize: Required[str]
    withdrawFee: Required[str]
    withdrawFeeAsset: Required[str]
    precision: Required[int]


class WithdrawalWebhookResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    data: Required["WithdrawalResponseDto"]
    timestamp: Required[str]


class WithdrawalLinkRequestDto(TypedDict, total=False):
    """API request schema / Схема запроса API."""
    network: Required[Literal["TON", "BSC", "ETH", "BTC", "TRX", "SOL", "LTC"]]
    address: Required[str]
    asset: Required[str]
    amount: Required[Money]
    comment: str
    platform: str


class WithdrawalLinkResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    telegramBotLink: str
    telegramMiniAppLink: str
    webLink: str


class MassPayoutsPayoutRequestDto(TypedDict, total=False):
    """API request schema / Схема запроса API."""
    target: Required[str]
    targetType: Required[Literal["telegram_user_id"]]
    amount: Required[Money]
    clientPayoutId: str
    description: str
    callback: "PayoutCallbackRequestDto"


class MassPayoutsCreateRequestDto(TypedDict, total=False):
    """API request schema / Схема запроса API."""
    asset: Required[str]
    payouts: Required[list["MassPayoutsPayoutRequestDto"]]


class MassPayoutsReasonResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    type: Required[str]
    title: Required[str]
    status: Required[int | float]
    detail: Required[str]
    instance: Required[str]
    kind: Required[Literal["client_data_validation", "validation", "authentication", "authorization", "unauthorized", "forbidden", "not_found", "conflict", "rate_limit", "internal"]]


class MassPayoutsErrorResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    target: Required[str]
    targetType: Required[Literal["user_id", "telegram_user_id", "telegram_username"]]
    amount: Required[str]
    clientPayoutId: str
    description: str
    reason: Required["MassPayoutsReasonResponseDto"]


class MassPayoutsCreateResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    successPayouts: Required[list["AppPayoutResponseDto"]]
    errorPayouts: Required[list["MassPayoutsErrorResponseDto"]]


class CurrencyNetworkResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    code: Required[Literal["TON", "BSC", "ETH", "BTC", "TRX", "SOL", "LTC"]]


class CurrencyResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    code: Required[str]
    title: Required[str]
    kind: Required[Literal["crypto", "fiat"]]
    networks: Required[list["CurrencyNetworkResponseDto"]]


class RateResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    currency: Required[str]
    rate: Required[str]


class InvoiceCreatePaymentAddressRequestDto(TypedDict, total=False):
    """API request schema / Схема запроса API."""
    payNetwork: Required[Literal["TON", "BSC", "ETH", "BTC", "TRX", "SOL", "LTC"]]


class InvoicePaymentAddressResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    address: Required[str]
    payCurrency: Required[str]
    payNetwork: Required[str]
    expiresAt: Required[str]
    minAmount: str


class SwapResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    id: Required[str]
    status: Required[Literal["pending", "completed", "cancelled", "failed", "paused"]]
    fromAsset: Required[str]
    toAsset: Required[str]
    fromAmount: Required[str]
    toAmount: Required[str]
    rate: Required[str]
    clientOrderId: Required[str]


class SwapStatusChangedWebhookDataDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    event: Required[Literal["swap_status_changed"]]
    swap: Required["SwapResponseDto"]


class SwapWebhookDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    id: Required[str]
    timestamp: Required[str]
    type: Required[str]
    data: Required["SwapStatusChangedWebhookDataDto"]


class SwapCreateRequestDto(TypedDict, total=False):
    """API request schema / Схема запроса API."""
    fromAsset: Required[str]
    toAsset: Required[str]
    amount: Money
    receiveAmount: Money
    clientOrderId: Required[str]


class SwapEstimateRequestDto(TypedDict, total=False):
    """API request schema / Схема запроса API."""
    fromAsset: Required[str]
    toAsset: Required[str]
    amount: Money
    receiveAmount: Money


class SwapEstimateResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    fromAsset: Required[str]
    toAsset: Required[str]
    fromAmount: Required[str]
    toAmount: Required[str]
    rate: Required[str]


class SwapListResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    items: Required[list["SwapResponseDto"]]
    pagination: Required["CursorPaginationResponseDto"]


class SwapAssetResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    code: Required[str]


class SwapAssetsListResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    items: Required[list["SwapAssetResponseDto"]]


class SwapRouteParamsResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    minAmount: Required[str]
    maxAmount: Required[str]


class SwapRouteResponseDto(TypedDict, total=False):
    """API response schema / Схема ответа API."""
    assetIn: Required["SwapAssetResponseDto"]
    assetOut: Required["SwapAssetResponseDto"]
    params: Required["SwapRouteParamsResponseDto"]

