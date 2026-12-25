"""Opt-in read-only Pay API integration checks / Явный read-only тест Pay API.

No writes, no automatic payments and no logging of request/response data.
Без финансовых операций и без записи содержимого запросов/ответов в журнал.
"""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import re
import shlex
from typing import Any, Mapping

import httpx

TESTNET_HOST = "pay.api.testnet.xrocket.exchange"
TESTNET_ORIGIN = "https://" + TESTNET_HOST
PROJECT_ROOT = Path(__file__).resolve().parents[1]
PREFIX = "XROCKET_TESTNET_"

PUBLIC_PATHS = frozenset({
    "/health", "/api/v1/currencies", "/api/v1/rates",
})
LIST_PATHS = frozenset({
    "/api/v1/invoices", "/api/v1/cheques", "/api/v1/personal-cheques",
    "/api/v1/multi-cheques", "/api/v1/payouts", "/api/v1/withdrawals",
    "/api/v1/swaps", "/api/v1/invoice/payments",
})
FIXTURE_PATHS = {
    "/api/v1/invoice": ("invoice", "invoiceId"),
    "/api/v1/invoice/payments": ("invoice", "invoiceId"),
    "/api/v1/cheque": ("cheque", "chequeId"),
    "/api/v1/personal-cheque": ("personal_cheque", "chequeId"),
    "/api/v1/multi-cheque": ("multi_cheque", "chequeId"),
    "/api/v1/payout": ("payout", "payoutId"),
    "/api/v1/withdrawal": ("withdrawal", "withdrawalId"),
}
PRIVATE_PATHS = LIST_PATHS | frozenset(FIXTURE_PATHS) | frozenset({
    "/api/v1/app-info", "/api/v1/balances", "/api/v1/withdrawal-quotas",
    "/api/v1/swap/assets-in", "/api/v1/swap/assets-out", "/api/v1/swap/params",
})
FIXTURE_NAMES = ("invoice", "cheque", "personal_cheque", "multi_cheque",
                 "payout", "withdrawal", "swap")
ENV_FIELDS = frozenset(
    PREFIX + name for name in (
        "TOKEN", "ASSET", "NETWORK", "SWAP_FROM_ASSET", "SWAP_TO_ASSET",
        "SWAP_AMOUNT", "SWAP_RECEIVE_AMOUNT",
        *(kind.upper() + "_ID" for kind in FIXTURE_NAMES),
    )
)
ID_PATTERN = re.compile(r"[A-Za-z0-9_.:-]{1,100}\Z")
ASSET_PATTERN = re.compile(r"[A-Za-z0-9_.-]{1,32}\Z")
NETWORKS = frozenset({"TON", "BSC", "ETH", "BTC", "TRX", "SOL", "LTC"})


class GuardError(ValueError):
    """Requests blocked locally / Запрос заблокирован локально."""


@dataclass(frozen=True)
class Settings:
    authenticated: bool = False
    token: str | None = field(default=None, repr=False)
    fixtures: Mapping[str, str] = field(default_factory=dict, repr=False)
    asset: str | None = None
    network: str | None = None
    swap_from: str | None = None
    swap_to: str | None = None
    amount: str | None = field(default=None, repr=False)
    receive_amount: str | None = field(default=None, repr=False)
    quote: bool = False

    @property
    def private_enabled(self) -> bool:
        return bool(self.authenticated and self.token)

    def quote_body(self) -> dict[str, str]:
        body = {"fromAsset": self.swap_from or "", "toAsset": self.swap_to or ""}
        if self.amount is not None:
            body["amount"] = self.amount
        elif self.receive_amount is not None:
            body["receiveAmount"] = self.receive_amount
        return body


def _positive_amount(value: str | None) -> str | None:
    if value is None:
        return None
    # Avoid scientific notation, infinities and unbounded numbers / Только десятичная запись.
    if not re.fullmatch(r"[0-9]{1,60}(?:\.[0-9]{1,40})?", value):
        raise ValueError("Invalid testnet quote amount")
    try:
        if not Decimal(value).is_finite() or Decimal(value) <= 0:
            raise ValueError("Invalid testnet quote amount")
    except InvalidOperation:
        raise ValueError("Invalid testnet quote amount") from None
    return value


def load_settings(*, authenticated: bool, quote: bool,
                  environ: Mapping[str, str] | None = None,
                  env_path: Path | None = None) -> Settings:
    """Read only explicitly named variables when explicitly invoked / Без чтения при импорте."""
    if not authenticated:
        if quote:
            raise ValueError("Quote checks require --authenticated")
        # Public checks must never read any secret, even if a .env exists.
        return Settings()
    if environ is None:
        environ = os.environ
    path = env_path if env_path is not None else PROJECT_ROOT / ".env"
    values: dict[str, str] = {}
    if path.is_symlink():
        raise ValueError("Refusing a symbolic-link testnet environment file")
    if path.is_file():
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError):
            raise ValueError("Cannot read testnet environment file") from None
        for line in lines:
            match = re.match(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", line)
            if not match or match[1] not in ENV_FIELDS:
                continue
            try:
                fields = shlex.split(match[2], comments=True, posix=True)
                if len(fields) > 1:
                    raise ValueError
            except ValueError:
                raise ValueError("Invalid testnet environment value") from None
            values[match[1]] = fields[0] if fields else ""
    # Process environment takes precedence; no sourcing shell code or variable expansion.
    for name in ENV_FIELDS:
        if name in environ:
            values[name] = environ[name]
    def get(name: str) -> str | None:
        return values.get(PREFIX + name, "").strip() or None
    fixtures = {kind: ident for kind in FIXTURE_NAMES
                if (ident := get(kind.upper() + "_ID")) is not None}
    if any(not ID_PATTERN.fullmatch(v) or v in {".", ".."} for v in fixtures.values()):
        raise ValueError("Invalid testnet fixture identifier")
    asset, network = get("ASSET"), get("NETWORK")
    swap_from, swap_to = get("SWAP_FROM_ASSET"), get("SWAP_TO_ASSET")
    if any(v is not None and not ASSET_PATTERN.fullmatch(v)
           for v in (asset, swap_from, swap_to)):
        raise ValueError("Invalid testnet asset code")
    if network is not None and network not in NETWORKS:
        raise ValueError("Invalid testnet network code")
    amount, receive_amount = get("SWAP_AMOUNT"), get("SWAP_RECEIVE_AMOUNT")
    if quote:
        amount = _positive_amount(amount)
        receive_amount = _positive_amount(receive_amount)
        if not swap_from or not swap_to or swap_from == swap_to:
            raise ValueError("Provide two distinct testnet swap assets")
        if (amount is None) == (receive_amount is None):
            raise ValueError("Provide exactly one testnet quote amount")
    else:
        amount = receive_amount = None
    return Settings(authenticated=True, token=get("TOKEN"), fixtures=fixtures,
                    asset=asset, network=network, swap_from=swap_from, swap_to=swap_to,
                    quote=quote, amount=amount, receive_amount=receive_amount)


def guard_request(request: httpx.Request, settings: Settings) -> None:
    """Fail closed at the transport, not just at the CLI / Проверяем каждый HTTP-запрос."""
    url = request.url
    if (url.scheme != "https" or url.host != TESTNET_HOST or
            url.port not in (None, 443) or url.username or url.password or url.fragment):
        raise GuardError("Only official HTTPS testnet origin is allowed")
    path = url.path
    raw_path = url.raw_path.split(b"?", 1)[0]
    if raw_path != path.encode("ascii", "ignore"):
        raise GuardError("Encoded or noncanonical paths are not allowed")
    method = request.method.upper()
    if method == "GET" and path in PUBLIC_PATHS:
        if "Authorization" in request.headers or "Rocket-Pay-Key" in request.headers:
            raise GuardError("Public testnet checks must not send credentials")
        return
    if not settings.private_enabled:
        raise GuardError("Private testnet checks require explicit credentials")
    if method == "GET" and path in PRIVATE_PATHS:
        if path in LIST_PATHS and url.params.get_list("limit") != ["1"]:
            raise GuardError("Read-only list checks require limit=1")
        if path in FIXTURE_PATHS:
            fixture, field_name = FIXTURE_PATHS[path]
            expected = settings.fixtures.get(fixture)
            if not expected or url.params.get_list(field_name) != [expected]:
                raise GuardError("Read-only lookup requires an explicit matching fixture")
        return
    if method == "GET" and path == "/api/v1/swap/" + settings.fixtures.get("swap", ""):
        expected = settings.fixtures.get("swap")
        if expected and ID_PATTERN.fullmatch(expected) and expected not in {".", ".."}:
            return
    if method == "POST" and path == "/api/v1/swap/estimate" and settings.quote:
        # This specific endpoint is a quote calculation, not a financial operation.
        try:
            body = json.loads(request.content)
        except (ValueError, TypeError, httpx.RequestNotRead):
            raise GuardError("Invalid testnet quote body") from None
        if body != settings.quote_body():
            raise GuardError("Quote body differs from approved read-only inputs")
        return
    raise GuardError("Request is outside the read-only testnet allowlist")


class GuardTransport(httpx.BaseTransport):
    def __init__(self, inner: httpx.BaseTransport, settings: Settings):
        self._inner = inner
        self._settings = settings

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        guard_request(request, self._settings)
        return self._inner.handle_request(request)

    def close(self) -> None:
        self._inner.close()


class AsyncGuardTransport(httpx.AsyncBaseTransport):
    def __init__(self, inner: httpx.AsyncBaseTransport, settings: Settings):
        self._inner = inner
        self._settings = settings

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        guard_request(request, self._settings)
        return await self._inner.handle_async_request(request)

    async def aclose(self) -> None:
        await self._inner.aclose()


@dataclass
class Check:
    name: str
    kwargs: dict[str, Any] = field(default_factory=dict, repr=False)
    args: tuple[Any, ...] = field(default_factory=tuple, repr=False)
    required_keys: tuple[str, ...] = ()
    array: bool = False
    item_keys: tuple[str, ...] = ()
    skip_reason: str | None = None


def build_checks(settings: Settings) -> list[Check]:
    """Build 24 GET checks and one optional no-mutation quote / 25 проверок."""
    private_skip = None if settings.private_enabled else "authentication not enabled or token absent"
    checks: list[Check] = []
    def add(name: str, *, private: bool = False, kwargs: dict[str, Any] | None = None,
            args: tuple[Any, ...] = (), keys: tuple[str, ...] = (), array: bool = False,
            item_keys: tuple[str, ...] = (), skip: str | None = None) -> None:
        checks.append(Check(name, kwargs or {}, args, keys, array, item_keys,
                            (private_skip if private else None) or skip))
    def listing(name: str) -> None:
        add(name, private=True, kwargs={"limit": 1}, keys=("items", "pagination"))
    def lookup(name: str, fixture: str, parameter: str, keys: tuple[str, ...],
               *, extra: dict[str, Any] | None = None) -> None:
        ident = settings.fixtures.get(fixture)
        add(name, private=True, kwargs={parameter: ident, **(extra or {})}, keys=keys,
            skip=None if ident else "fixture ID not supplied")
    add("health", keys=("status",))
    add("list_currencies", array=True, item_keys=("code", "title", "kind", "networks"))
    add("get_rates", array=True, item_keys=("currency", "rate"))
    add("get_app_info", private=True, keys=("id", "name", "feePercents"))
    add("get_balances", private=True, keys=("balances",))

    listing("list_invoices")
    lookup("get_invoice", "invoice", "invoice_id", ("id", "priceCurrency", "status"))
    lookup("list_invoice_payments", "invoice", "invoice_id",
           ("items", "pagination"), extra={"limit": 1})
    listing("list_cheques")
    lookup("get_cheque", "cheque", "cheque_id", ("chequeId", "asset", "links", "deleted"))
    listing("list_personal_cheques")
    lookup("get_personal_cheque", "personal_cheque", "cheque_id",
           ("chequeId", "asset", "amount", "state"))
    listing("list_multi_cheques")
    lookup("get_multi_cheque", "multi_cheque", "cheque_id",
           ("chequeId", "asset", "amount", "users", "state"))
    listing("list_payouts")
    lookup("get_payout", "payout", "payout_id", ("payoutId", "asset", "amount", "status"))
    listing("list_withdrawals")
    lookup("get_withdrawal", "withdrawal", "withdrawal_id", ("withdrawalId", "asset", "network"))
    add("get_withdrawal_quotas", private=True,
        kwargs={"network": settings.network, "asset": settings.asset},
        keys=("withdrawMinSize", "withdrawFee", "withdrawFeeAsset", "precision"),
        skip=None if settings.network and settings.asset else "asset/network not supplied")

    listing("list_swaps")
    swap_id = settings.fixtures.get("swap")
    add("get_swap", private=True, args=(swap_id,), keys=("id", "status", "fromAsset", "toAsset"),
        skip=None if swap_id else "fixture ID not supplied")
    add("get_swap_assets_in", private=True, keys=("items",))
    add("get_swap_assets_out", private=True, keys=("items",))
    add("get_swap_params", private=True,
        kwargs={"asset_in": settings.swap_from, "asset_out": settings.swap_to},
        keys=("assetIn", "assetOut", "params"),
        skip=None if settings.swap_from and settings.swap_to else "swap pair not supplied")
    add("estimate_swap", private=True, args=(settings.quote_body(),),
        keys=("fromAsset", "toAsset", "fromAmount", "toAmount", "rate"),
        skip=None if settings.quote else "quote simulation not explicitly enabled")
    return checks


def _valid_shape(check: Check, result: Any) -> bool:
    if check.array:
        return isinstance(result, list) and all(
            isinstance(item, Mapping) and all(key in item for key in check.item_keys)
            for item in result
        )
    if not isinstance(result, Mapping) or not all(k in result for k in check.required_keys):
        return False
    if check.name == "health":
        return result.get("status") == "ok"
    for list_key in ("items", "balances"):
        if list_key in check.required_keys and not isinstance(result.get(list_key), list):
            return False
    if "pagination" in check.required_keys and not isinstance(result.get("pagination"), Mapping):
        return False
    return True


def _report_error(exc: Exception) -> str:
    # Never stringify exceptions or payloads; a numeric status is sufficient.
    status = getattr(exc, "status_code", None)
    if type(status) is int and 100 <= status <= 599:
        return f"HTTP {status}"
    if isinstance(exc, GuardError):
        return "request blocked by local guard"
    return "request failed"


def _finish_check(check: Check, result: Any) -> str:
    if _valid_shape(check, result):
        print(f"PASS {check.name}")
        return "PASS"
    print(f"FAIL {check.name} (unexpected response shape)")
    return "FAIL"


def run_checks(client: Any, checks: list[Check]) -> Counter[str]:
    counts: Counter[str] = Counter()
    for entry in checks:
        if entry.skip_reason:
            print(f"SKIP {entry.name} ({entry.skip_reason})")
            counts["SKIP"] += 1
            continue
        try:
            result = getattr(client, entry.name)(*entry.args, **entry.kwargs)
            counts[_finish_check(entry, result)] += 1
        except Exception as exc:
            print(f"FAIL {entry.name} ({_report_error(exc)})")
            counts["FAIL"] += 1
    return counts


async def run_checks_async(client: Any, checks: list[Check]) -> Counter[str]:
    counts: Counter[str] = Counter()
    # Sequential on purpose: a smoke check should not stress the rate limiter.
    for entry in checks:
        if entry.skip_reason:
            print(f"SKIP {entry.name} ({entry.skip_reason})")
            counts["SKIP"] += 1
            continue
        try:
            result = await getattr(client, entry.name)(*entry.args, **entry.kwargs)
            counts[_finish_check(entry, result)] += 1
        except Exception as exc:
            print(f"FAIL {entry.name} ({_report_error(exc)})")
            counts["FAIL"] += 1
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="xRocket Pay testnet-only, read-only smoke tests")
    parser.add_argument("--authenticated", action="store_true", help="explicitly enable private read-only checks")
    parser.add_argument("--quote", action="store_true", help="opt in to non-mutating swap estimate")
    parser.add_argument("--mode", choices=("sync", "async", "both"), default="sync")
    options = parser.parse_args(argv)
    try:
        settings = load_settings(authenticated=options.authenticated, quote=options.quote)
    except ValueError as exc:
        # Only local fixed messages from load_settings; never include invalid values.
        print(f"CONFIG ERROR: {exc}")
        return 2
    checks = build_checks(settings)
    totals: Counter[str] = Counter()
    # Lazy import: guard tests remain independent of SDK installation and .env.
    try:
        from xrocket_pay import XRocketPay, AsyncXRocketPay
        if options.mode in ("sync", "both"):
            print("SYNC testnet read-only")
            with XRocketPay(settings.token, environment="testnet", timeout=15,
                           max_read_retries=0,
                           transport=GuardTransport(httpx.HTTPTransport(trust_env=False), settings)) as client:
                totals.update(run_checks(client, checks))
        if options.mode in ("async", "both"):
            async def async_main() -> Counter[str]:
                print("ASYNC testnet read-only")
                async with AsyncXRocketPay(settings.token, environment="testnet", timeout=15,
                                         max_read_retries=0,
                                         transport=AsyncGuardTransport(httpx.AsyncHTTPTransport(trust_env=False),
                                                                       settings)) as client:
                    return await run_checks_async(client, checks)
            totals.update(asyncio.run(async_main()))
    except Exception as exc:
        print(f"FAIL harness ({_report_error(exc)})")
        totals["FAIL"] += 1
    print(f"TOTAL PASS={totals['PASS']} FAIL={totals['FAIL']} SKIP={totals['SKIP']}")
    if totals["FAIL"]:
        return 1
    if options.authenticated and not settings.private_enabled:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
