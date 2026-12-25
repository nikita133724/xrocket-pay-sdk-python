"""Controlled sandbox fixture checks. Explicit use only; no mainnet support.

Контролируемые проверки тестнета. Только явный ручной запуск:
python -m tools.testnet_fixture_checks --confirm-testnet
Add --funds-tests only for own-recipient simulated payouts and a bounded swap.
Добавьте --funds-tests только для тестовых выплат себе и небольшого обмена.
--human-links leaves two additional sandbox fixtures for manual user action.
The runner never opens payment/redemption links or withdraws on chain.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import re
import shlex
import stat
from typing import Any
from urllib.parse import urlsplit, parse_qs
from uuid import uuid4

import httpx

from xrocket_pay import XRocketPay, APIError

ROOT = Path(__file__).resolve().parents[1]
HOST = "pay.api.testnet.xrocket.exchange"
CAPS = {"USDT": Decimal("2"), "TRX": Decimal("10")}
SMALL = {"USDT": Decimal("0.1"), "TRX": Decimal("1")}
FID = re.compile(r"sdk-test-[0-9a-f]{32}\Z")
RID = re.compile(r"[A-Za-z0-9_.~-]{1,100}\Z")
USER_ID = re.compile(r"[1-9][0-9]{0,19}\Z")
NETWORKS = frozenset({"TON", "BSC", "ETH", "BTC", "TRX", "SOL", "LTC"})
PUBLIC = frozenset({"/api/v1/currencies"})
BASE_READ = frozenset({"/api/v1/app-info", "/api/v1/balances",
                       "/api/v1/swap/assets-in", "/api/v1/swap/assets-out"})
LIST_GROUPS = {"/api/v1/" + plural: group for plural, group in (
    ("invoices", "invoice"), ("cheques", "cheque"), ("personal-cheques", "personal_cheque"),
    ("multi-cheques", "multi_cheque"), ("payouts", "payout"), ("swaps", "swap"),
)}
GET_GROUPS = {"/api/v1/" + singular: (group, query) for singular, group, query in (
    ("invoice", "invoice", "invoiceId"), ("invoice/payments", "invoice", "invoiceId"),
    ("cheque", "cheque", "chequeId"), ("personal-cheque", "personal_cheque", "chequeId"),
    ("multi-cheque", "multi_cheque", "chequeId"), ("payout", "payout", "payoutId"),
)}
CREATE_GROUPS = {
    "/api/v1/invoices": ("invoice", "clientInvoiceId"),
    "/api/v1/cheques": ("cheque", "clientChequeId"),
    "/api/v1/personal-cheques": ("personal_cheque", "clientChequeId"),
    "/api/v1/multi-cheques": ("multi_cheque", "clientChequeId"),
    "/api/v1/payouts": ("payout", "clientPayoutId"),
    "/api/v1/swap": ("swap", "clientOrderId"),
}
MUTABLE = {
    "/api/v1/invoice": ("invoice", "invoiceId"),
    "/api/v1/cheques": ("cheque", "chequeId"),
    "/api/v1/personal-cheques": ("personal_cheque", "chequeId"),
    "/api/v1/multi-cheques": ("multi_cheque", "chequeId"),
}
SAFE_STATES = frozenset({
    "planned", "accepted", "rejected", "ambiguous", "active", "completed",
    "cancelled", "paid", "partially_paid", "expired", "finished", "pending",
    "failed", "paused", "draft", "error", "deleted", "blocked", "manual",
})


class FixtureBlocked(ValueError):
    """Safety precondition failed / Ограничение безопасности."""


class AmbiguousWrite(RuntimeError):
    """No further mutation until reconciliation / Остановиться и сверить."""


class CheckFailure(RuntimeError):
    """Verified endpoint failure / Проверка завершилась ошибкой."""


class Rejected(CheckFailure):
    def __init__(self, status: int, skip: bool = False):
        self.status = status
        self.skip = skip
        super().__init__("testnet request rejected")


def fixture_id() -> str:
    return "sdk-test-" + uuid4().hex


def money(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        amount = value
    elif isinstance(value, str) and re.fullmatch(r"[0-9]{1,40}(?:\.[0-9]{1,30})?", value):
        try:
            amount = Decimal(value)
        except InvalidOperation:
            raise FixtureBlocked("invalid decimal amount") from None
    else:
        raise FixtureBlocked("invalid decimal amount")
    if not amount.is_finite() or amount < 0:
        raise FixtureBlocked("invalid decimal amount")
    return amount


class Budget:
    """Conservative aggregate caps; cancelled reservations are not credited back."""
    def __init__(self):
        self._used = {asset: Decimal(0) for asset in CAPS}

    def remaining(self, asset: str) -> Decimal:
        if asset not in CAPS:
            raise FixtureBlocked("unsupported test asset")
        return CAPS[asset] - self._used[asset]

    def reserve(self, asset: str, amount: Decimal) -> None:
        amount = money(amount)
        if amount <= 0 or amount > self.remaining(asset):
            raise FixtureBlocked("per-run sandbox budget exceeded")
        self._used[asset] += amount
        # The budget covers gross reservations/amounts, not net after cancellation.
        # Отмены не увеличивают остаток бюджета.


@dataclass(frozen=True)
class FixtureSettings:
    token: str = field(repr=False)
    recipient: str = field(repr=False)
    funds_tests: bool = False
    human_links: bool = False


@dataclass(frozen=True)
class Operation:
    name: str
    method: str
    path: str
    query: dict[str, Any] = field(default_factory=dict, repr=False)
    body: dict[str, Any] | None = field(default=None, repr=False)
    client_id: str | None = None

    @property
    def write(self) -> bool:
        return self.method != "GET" and self.path != "/api/v1/swap/estimate"


def _keys(body: dict, required: set[str], optional: set[str] = frozenset()) -> None:
    if not required <= set(body) or not set(body) <= required | optional:
        raise FixtureBlocked("unexpected test fixture payload")


def _callback(body: dict, fid: str) -> None:
    if body.get("callback") != {"payload": {"fixture_id": fid}}:
        raise FixtureBlocked("callback must be local app-level fixture marker only")


class FixtureGuard:
    """One exact request per permit, fixed host, owned resource IDs and budget."""
    def __init__(self, recipient: str, token: str, budget: Budget, *, funds_tests: bool):
        if not USER_ID.fullmatch(recipient) or not token:
            raise FixtureBlocked("invalid isolated testnet credentials")
        self._recipient = recipient
        self._token = token
        self.budget = budget
        self.funds_tests = funds_tests
        self._known: dict[tuple[str, str], str] = {}
        self._created_client_ids: set[str] = set()
        self._pending: Operation | None = None
        self._used = False

    def register(self, group: str, resource_id: str, client_id: str) -> None:
        if not RID.fullmatch(resource_id) or resource_id in (".", "..") or not FID.fullmatch(client_id):
            raise AmbiguousWrite("invalid owned fixture ID")
        key = (group, resource_id)
        if key in self._known or client_id not in self._created_client_ids:
            raise AmbiguousWrite("fixture ownership not confirmed")
        self._known[key] = client_id

    def _own(self, group: str, ident: str | None, client_id: str | None = None) -> None:
        if not isinstance(ident, str) or (group, ident) not in self._known:
            raise FixtureBlocked("only run-owned fixture lookups are allowed")
        if client_id is not None and self._known[group, ident] != client_id:
            raise FixtureBlocked("fixture ID does not match this run")

    def _new_id(self, fid: str | None) -> str:
        if not isinstance(fid, str) or not FID.fullmatch(fid) or fid in self._created_client_ids:
            raise FixtureBlocked("fresh sandbox client identifier required")
        return fid

    def _recipient_check(self, body: dict) -> None:
        if body.get("targetType") != "telegram_user_id" or body.get("target") != self._recipient:
            raise FixtureBlocked("only explicitly configured own test recipient")

    def _validate_read(self, op: Operation) -> None:
        p, q = op.path, op.query
        if p in PUBLIC or p in BASE_READ:
            if not q:
                return
        if p in LIST_GROUPS and q == {"limit": 1}:
            return
        if p in GET_GROUPS:
            group, param = GET_GROUPS[p]
            expected = {param, "limit"} if p.endswith("/payments") else {param}
            if set(q) == expected and (not p.endswith("/payments") or q["limit"] == 1):
                self._own(group, q.get(param))
                return
        if p == "/api/v1/swap/params" and set(q) == {"assetIn", "assetOut"}:
            if {q["assetIn"], q["assetOut"]} == set(CAPS):
                return
        if p.startswith("/api/v1/swap/") and not q:
            self._own("swap", p.rsplit("/", 1)[-1])
            return
        raise FixtureBlocked("read operation outside fixture allowlist")

    def _validate(self, op: Operation) -> None:
        p, q, b = op.path, op.query, op.body
        if op.method == "GET" and b is None:
            self._validate_read(op)
            return
        if op.method == "POST" and p == "/api/v1/swap/estimate" and not q and isinstance(b, dict):
            _keys(b, {"fromAsset", "toAsset", "amount"})
            if {b["fromAsset"], b["toAsset"]} != set(CAPS) or money(b["amount"]) <= 0:
                raise FixtureBlocked("invalid own sandbox quote")
            if money(b["amount"]) > self.budget.remaining(b["fromAsset"]):
                raise FixtureBlocked("quote exceeds sandbox budget")
            return
        if op.method in ("PUT", "DELETE") and p in MUTABLE:
            group, param = MUTABLE[p]
            if set(q) != {param} or not op.client_id:
                raise FixtureBlocked("explicit run-owned fixture is required")
            self._own(group, q[param], op.client_id)
            if op.method == "DELETE" and b is None:
                return
            if (op.method == "PUT" and group != "invoice" and isinstance(b, dict) and
                    b == {"description": "SDK test updated"}):
                return
        if op.method == "POST" and p == "/api/v1/invoices/payments/address" and isinstance(b, dict):
            if set(q) == {"invoiceId"} and set(b) == {"payNetwork"} and b["payNetwork"] in NETWORKS:
                self._own("invoice", q["invoiceId"], op.client_id)
                return
        if op.method != "POST" or q or not isinstance(b, dict):
            raise FixtureBlocked("mutation outside testnet allowlist")

        # No direct withdrawal and no withdrawal-link creation, regardless of CLI.
        # Вывод на блокчейн и ссылки вывода намеренно не входят в разрешённый набор.
        if p in ("/api/v1/payouts", "/api/v1/mass-payouts", "/api/v1/swap") and not self.funds_tests:
            raise FixtureBlocked("funds tests not explicitly enabled")
        if p == "/api/v1/mass-payouts":
            fid = self._new_id(op.client_id)
            _keys(b, {"asset", "payouts"})
            if not isinstance(b["payouts"], list) or len(b["payouts"]) != 1:
                raise FixtureBlocked("only single-entry sandbox batch")
            entry = b["payouts"][0]
            _keys(entry, {"clientPayoutId", "targetType", "target", "amount", "callback"})
            if entry["clientPayoutId"] != fid:
                raise FixtureBlocked("invalid client payout identifier")
            self._recipient_check(entry)
            _callback(entry, fid)
            self.budget.reserve(b["asset"], money(entry["amount"]))
            self._created_client_ids.add(fid)
            return
        if p not in CREATE_GROUPS:
            raise FixtureBlocked("mutation outside testnet allowlist")
        group, id_field = CREATE_GROUPS[p]
        fid = self._new_id(op.client_id)
        if b.get(id_field) != fid:
            raise FixtureBlocked("client identifier mismatch")
        if group == "invoice":
            _keys(b, {"clientInvoiceId", "priceAmount", "priceCurrency", "payoutCurrency",
                      "payCurrencies", "expiresIn", "callback"}, {"description"})
            asset = b["priceCurrency"]
            if b["payoutCurrency"] != asset or b["payCurrencies"] != [asset]:
                raise FixtureBlocked("only same-asset sandbox invoice")
            if type(b["expiresIn"]) is not int or not 1 <= b["expiresIn"] <= 1_800_000:
                raise FixtureBlocked("invalid test invoice lifetime")
            amount = money(b["priceAmount"])
        elif group == "multi_cheque":
            _keys(b, {"clientChequeId", "asset", "amountPerUser", "users", "callback"}, {"description"})
            if type(b["users"]) is not int or b["users"] != 1:
                raise FixtureBlocked("only one sandbox share")
            asset, amount = b["asset"], money(b["amountPerUser"])
        elif group in ("personal_cheque", "cheque", "payout"):
            _keys(b, {id_field, "asset", "amount", "targetType", "target", "callback"}, {"description"})
            self._recipient_check(b)
            asset, amount = b["asset"], money(b["amount"])
        elif group == "swap":
            _keys(b, {"clientOrderId", "fromAsset", "toAsset", "amount"})
            if {b["fromAsset"], b["toAsset"]} != set(CAPS):
                raise FixtureBlocked("only configured test assets")
            asset, amount = b["fromAsset"], money(b["amount"])
        else:
            raise FixtureBlocked("unknown test fixture group")
        if group != "swap":
            _callback(b, fid)
        self.budget.reserve(asset, amount)
        self._created_client_ids.add(fid)

    @contextmanager
    def arm(self, op: Operation):
        if self._pending is not None:
            raise FixtureBlocked("overlapping fixture requests forbidden")
        self._validate(op)
        self._pending, self._used = op, False
        try:
            yield
        finally:
            self._pending, self._used = None, False

    def check(self, req: httpx.Request) -> None:
        op = self._pending
        url = req.url
        if (op is None or self._used or url.scheme != "https" or url.host != HOST or
                url.port not in (None, 443) or url.username or url.password or url.fragment or
                url.raw_path.split(b"?", 1)[0] != url.path.encode("ascii", "ignore")):
            raise FixtureBlocked("request refused before network")
        actual_query = sorted(url.params.multi_items())
        expected_query = sorted((k, str(v)) for k, v in op.query.items())
        if req.method != op.method or url.path != op.path or actual_query != expected_query:
            raise FixtureBlocked("request differs from approved fixture operation")
        try:
            body = json.loads(req.content) if req.content else None
        except (ValueError, httpx.RequestNotRead):
            raise FixtureBlocked("invalid fixture request body") from None
        if body != op.body:
            raise FixtureBlocked("request body differs from approved fixture")
        auth = req.headers.get("Authorization")
        if op.path in PUBLIC:
            if auth is not None:
                raise FixtureBlocked("public API must not receive token")
        elif auth != "Bearer " + self._token:
            raise FixtureBlocked("unexpected testnet authorization")
        self._used = True  # A retry cannot consume a second permit.


class FixtureTransport(httpx.BaseTransport):
    def __init__(self, inner: httpx.BaseTransport, guard: FixtureGuard):
        self._inner = inner
        self._guard = guard

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self._guard.check(request)
        return self._inner.handle_request(request)

    def close(self) -> None:
        self._inner.close()


class Manifest:
    """Private, append-only fsynced journal; stores IDs/statuses only, never raw payloads."""
    def __init__(self, directory: Path):
        directory.mkdir(mode=0o700, exist_ok=True)
        s = directory.lstat()
        if not stat.S_ISDIR(s.st_mode) or s.st_mode & 0o077 or s.st_uid != os.getuid():
            raise FixtureBlocked("runtime directory must be private and owner-controlled")
        self.path = directory / (fixture_id() + ".jsonl")
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        self._file = os.fdopen(fd, "w", encoding="utf-8")

    def record(self, operation: str, client_id: str | None, resource_id: str | None, status: str):
        if not re.fullmatch(r"[a-z_]{1,64}", operation) or status not in SAFE_STATES:
            raise FixtureBlocked("invalid manifest record")
        if client_id is not None and not FID.fullmatch(client_id):
            raise FixtureBlocked("invalid manifest client ID")
        if resource_id is not None and not RID.fullmatch(resource_id):
            raise FixtureBlocked("invalid manifest resource ID")
        self._file.write(json.dumps({"operation": operation, "client_id": client_id,
                                     "resource_id": resource_id, "status": status}) + "\n")
        self._file.flush()
        os.fsync(self._file.fileno())

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self._file.close()


class Runner:
    def __init__(self, client: Any, guard: FixtureGuard, manifest: Manifest, settings: FixtureSettings):
        self.client, self.guard, self.manifest, self.settings = client, guard, manifest, settings
        self.failures = 0

    def call(self, op: Operation, *args, **kwargs):
        with self.guard.arm(op):
            if op.write:
                resource_id = op.query.get("invoiceId") or op.query.get("chequeId")
                self.manifest.record(op.name, op.client_id, resource_id, "planned")
            try:
                result = getattr(self.client, op.name)(*args, **kwargs)
            except APIError as exc:
                if op.write:
                    duplicate = exc.type in {
                        "/api/problems/client_id_already_taken",
                        "/api/problems/payout_client_id_duplicate",
                        "/api/problems/client_swap_id_duplicate",
                        "/api/problems/withdrawal_duplicate",
                    }
                    ambiguous = exc.ambiguous or exc.status_code == 409 or duplicate
                    self.manifest.record(op.name, op.client_id, resource_id,
                                         "ambiguous" if ambiguous else "rejected")
                    if ambiguous:
                        raise AmbiguousWrite("mutation result uncertain") from None
                if not op.write and exc.status_code == 404:
                    raise Rejected(404, skip=True) from None
                skip = exc.status_code in (400, 403, 404) and (
                    exc.kind in ("client_data_validation", "validation", "forbidden", "not_found"))
                raise Rejected(exc.status_code, skip=skip) from None
            except Exception:
                if op.write:
                    self.manifest.record(op.name, op.client_id, resource_id, "ambiguous")
                    raise AmbiguousWrite("mutation result uncertain") from None
                raise CheckFailure("testnet read failed") from None
            if op.write:
                self.manifest.record(op.name, op.client_id, resource_id, "accepted")
            return result

    def read(self, name, path, *, query=None, args=(), kwargs=None):
        return self.call(Operation(name, "GET", path, query or {}), *args, **(kwargs or {}))

    def post(self, name, path, body, fid, *, query=None, kwargs=None):
        return self.call(Operation(name, "POST", path, query or {}, body, fid),
                         body, **(kwargs or {}))

    def own(self, group: str, item: Any, fid: str, id_field: str, client_field: str, operation: str) -> str:
        # A successful HTTP status alone is not proof of a known fixture.
        try:
            ident = item[id_field]
            if not isinstance(ident, str) or not RID.fullmatch(ident):
                raise ValueError
            if client_field in item and item[client_field] != fid:
                raise ValueError
            self.guard.register(group, ident, fid)
        except (KeyError, TypeError, ValueError, FixtureBlocked, AmbiguousWrite):
            self.manifest.record(operation, fid, None, "ambiguous")
            raise AmbiguousWrite("response did not identify this fixture") from None
        state = item.get("status", item.get("state", "accepted"))
        state = state if isinstance(state, str) and state in SAFE_STATES else "accepted"
        self.manifest.record(operation, fid, ident, state)
        return ident

    def listing(self, plural: str, path: str):
        data = self.read("list_" + plural, path, query={"limit": 1}, kwargs={"limit": 1})
        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            raise CheckFailure("unexpected list response")

    def get_owned(self, name, path, field, kw, ident):
        data = self.read(name, path, query={field: ident}, kwargs={kw: ident})
        if not isinstance(data, dict) or data.get(field if field != "invoiceId" else "id") != ident:
            raise CheckFailure("fixture lookup mismatch")
        return data

    def cleanup(self, group, fid, ident, get_path, mutate_path, field, kw):
        try:
            current = self.get_owned("get_" + group, get_path, field, kw, ident)
        except Rejected as exc:
            if exc.status == 404:
                return  # Do not destroy something unknown.
            raise
        active = current.get("status", current.get("state")) == "active"
        if not active or current.get("deleted") is True:
            print("SKIP " + group + " cleanup (not confirmed active)")
            return
        op = Operation("delete_" + group, "DELETE", mutate_path, {field: ident}, client_id=fid)
        self.call(op, **{kw: ident})
        try:
            after = self.get_owned("get_" + group, get_path, field, kw, ident)
        except Rejected as exc:
            if exc.status == 404:
                self.manifest.record(op.name, fid, ident, "deleted")
                return
            raise
        if after.get("deleted") is True or after.get("status") == "cancelled":
            self.manifest.record(op.name, fid, ident, "cancelled")
        else:
            raise CheckFailure("fixture cancellation not yet confirmed")

    def group(self, label, action):
        try:
            action()
            print("PASS " + label)
        except AmbiguousWrite:
            print("FAIL " + label + " (ambiguous; stop all mutations)")
            raise
        except FixtureBlocked:
            print("SKIP " + label + " (sandbox preconditions/budget)")
        except Rejected as exc:
            print(("SKIP " if exc.skip else "FAIL ") + label + f" (HTTP {exc.status})")
            if not exc.skip:
                self.failures += 1
        except CheckFailure:
            print("FAIL " + label + " (testnet response or readback mismatch)")
            self.failures += 1

    def _link(self, item: Any) -> bool:
        # Exact official testnet bot/app URLs only, as returned by the API.
        # Никаких переходов, догадок о URL или перенаправлений.
        links = item.get("links") if isinstance(item, dict) else None
        if not isinstance(links, dict):
            return False
        for key, pattern, kind in (
            ("telegramBotLink", r"https://t\.me/xrocket_testnet_bot\?start=[A-Za-z0-9_-]{1,150}", "BOT"),
            ("telegramMiniAppLink", r"https://t\.me/xrocket_testnet_bot/[A-Za-z][A-Za-z0-9_]{2,29}\?startapp=[A-Za-z0-9_-]{1,150}", "MINI APP"),
        ):
            link = links.get(key)
            if isinstance(link, str) and re.fullmatch(pattern, link):
                print("PRIVATE TESTNET FIXTURE LINK " + link + " (" + kind + ")")
                return True
            if isinstance(link, str):
                # Do not echo arbitrary paths, queries, credentials or opaque tokens.
                try:
                    parsed = urlsplit(link)
                    if parsed.netloc == "t.me" and re.fullmatch(
                            r"/(?:x[Rr]ocket|xrocket_testnet_bot)(?:/[A-Za-z][A-Za-z0-9_]{2,29})?", parsed.path):
                        print("SKIP unsupported link shape: t.me" + parsed.path)
                except ValueError:
                    pass
        return False

    def invoice(self, asset, amount, network=None, *, human=False):
        fid = fixture_id()
        body = {"clientInvoiceId": fid, "priceCurrency": asset,
                "payoutCurrency": asset, "payCurrencies": [asset], "priceAmount": str(amount),
                "expiresIn": 1_800_000, "description": "SDK test fixture",
                "callback": {"payload": {"fixture_id": fid}}}
        item = self.post("create_invoice", "/api/v1/invoices", body, fid)
        ident = self.own("invoice", item, fid, "id", "clientInvoiceId", "create_invoice")
        cleanup = True
        try:
            got = self.get_owned("get_invoice", "/api/v1/invoice", "invoiceId", "invoice_id", ident)
            if got.get("priceCurrency") != asset:
                raise CheckFailure("test invoice asset mismatch")
            self.listing("invoices", "/api/v1/invoices")
            payments = self.read("list_invoice_payments", "/api/v1/invoice/payments",
                query={"invoiceId": ident, "limit": 1}, kwargs={"invoice_id": ident, "limit": 1})
            if not isinstance(payments, dict) or not isinstance(payments.get("items"), list):
                raise CheckFailure("invalid invoice payments response")
            if human:
                if self._link(item):
                    cleanup = False
                    self.manifest.record("create_invoice", fid, ident, "manual")
                else:
                    print("SKIP human invoice (official testnet link not returned)")
            elif network:
                try:
                    address = self.post("create_invoice_payment_address", "/api/v1/invoices/payments/address",
                        {"payNetwork": network}, fid, query={"invoiceId": ident}, kwargs={"invoice_id": ident})
                    if not isinstance(address, dict) or not address.get("address"):
                        raise CheckFailure("invalid payment address response")
                    print("PASS invoice_payment_address (not funded)")
                except Rejected as exc:
                    if exc.skip:
                        print("SKIP invoice_payment_address (testnet network unavailable)")
                    else:
                        raise
            else:
                print("SKIP invoice_payment_address (no supported testnet network)")
        except AmbiguousWrite:
            cleanup = False
            raise
        finally:
            if cleanup:
                self.cleanup("invoice", fid, ident, "/api/v1/invoice", "/api/v1/invoice",
                             "invoiceId", "invoice_id")

    def cheque(self, group, asset, amount, *, human=False):
        entry = {
            "cheque": ("cheques", "cheque"), "personal_cheque": ("personal-cheques", "personal-cheque"),
            "multi_cheque": ("multi-cheques", "multi-cheque")
        }[group]
        plural_path, singular_path = ("/api/v1/" + n for n in entry)
        plural = group + "s"
        fid = fixture_id()
        body = {"clientChequeId": fid, "asset": asset, "description": "SDK test fixture",
                "callback": {"payload": {"fixture_id": fid}}}
        if group == "multi_cheque":
            body.update(amountPerUser=str(amount), users=1)
        else:
            body.update(amount=str(amount), targetType="telegram_user_id", target=self.settings.recipient)
        item = self.post("create_" + group, plural_path, body, fid)
        ident = self.own(group, item, fid, "chequeId", "clientChequeId", "create_" + group)
        cleanup = True
        try:
            got = self.get_owned("get_" + group, singular_path, "chequeId", "cheque_id", ident)
            if got.get("asset") != asset:
                raise CheckFailure("cheque asset mismatch")
            self.listing(plural, plural_path)
            if human:
                if self._link(item):
                    cleanup = False
                    self.manifest.record("create_" + group, fid, ident, "manual")
                else:
                    print("SKIP human cheque (official testnet link not returned)")
            else:
                if got.get("state") != "active" or got.get("deleted"):
                    raise CheckFailure("cheque is not active")
                update = {"description": "SDK test updated"}
                self.call(Operation("update_" + group, "PUT", plural_path,
                                    {"chequeId": ident}, update, fid), update, cheque_id=ident)
                updated = self.get_owned("get_" + group, singular_path, "chequeId", "cheque_id", ident)
                if updated.get("description") != update["description"]:
                    raise CheckFailure("cheque update not confirmed")
        except AmbiguousWrite:
            cleanup = False
            raise
        finally:
            if cleanup:
                self.cleanup(group, fid, ident, singular_path, plural_path, "chequeId", "cheque_id")

    def payout(self, asset, amount, *, batch=False):
        fid = fixture_id()
        entry = {"clientPayoutId": fid, "targetType": "telegram_user_id",
                 "target": self.settings.recipient, "amount": str(amount),
                 "callback": {"payload": {"fixture_id": fid}}}
        operation = "create_mass_payouts" if batch else "create_payout"
        if batch:
            result = self.post(operation, "/api/v1/mass-payouts", {"asset": asset, "payouts": [entry]}, fid)
            if not isinstance(result, dict) or not isinstance(result.get("successPayouts"), list):
                self.manifest.record(operation, fid, None, "ambiguous")
                raise AmbiguousWrite("unexpected batch result")
            if result["successPayouts"] == [] and isinstance(result.get("errorPayouts"), list) and len(result["errorPayouts"]) == 1:
                self.manifest.record(operation, fid, None, "rejected")
                raise CheckFailure("sandbox batch entry rejected")
            if len(result["successPayouts"]) != 1 or result.get("errorPayouts") != []:
                self.manifest.record(operation, fid, None, "ambiguous")
                raise AmbiguousWrite("unexpected single-entry batch results")
            item = result["successPayouts"][0]
        else:
            item = self.post(operation, "/api/v1/payouts", {"asset": asset, **entry}, fid)
        ident = self.own("payout", item, fid, "payoutId", "clientPayoutId", operation)
        result = self.get_owned("get_payout", "/api/v1/payout", "payoutId", "payout_id", ident)
        if result.get("status") == "pending":
            print("SKIP payout settlement (pending; reconcile separately)")
        elif result.get("status") != "finished":
            raise CheckFailure("sandbox payout not finished")
        self.listing("payouts", "/api/v1/payouts")

    def swap(self, balance):
        available_in = self.read("get_swap_assets_in", "/api/v1/swap/assets-in")
        available_out = self.read("get_swap_assets_out", "/api/v1/swap/assets-out")
        def codes(data):
            if not isinstance(data, dict) or not isinstance(data.get("items"), list):
                raise CheckFailure("invalid swap assets response")
            return {i.get("code") for i in data["items"] if isinstance(i, dict)}
        assets_in, assets_out = codes(available_in), codes(available_out)
        pair = None
        for a, b in (("TRX", "USDT"), ("USDT", "TRX")):
            if a not in assets_in or b not in assets_out or balance.get(a, 0) <= 0:
                continue
            q = {"assetIn": a, "assetOut": b}
            try:
                route = self.read("get_swap_params", "/api/v1/swap/params", query=q,
                                  kwargs={"asset_in": a, "asset_out": b})
            except Rejected as exc:
                if exc.skip:
                    continue
                raise
            if not isinstance(route, dict) or not isinstance(route.get("params"), dict):
                raise CheckFailure("invalid swap route")
            low = money(route["params"].get("minAmount"))
            high = money(route["params"].get("maxAmount"))
            amount = max(low, SMALL[a])
            if amount <= min(high, self.guard.budget.remaining(a), balance[a]):
                pair = (a, b)
                break
        if pair is None:
            raise FixtureBlocked("no testnet swap pair within configured cap")
        a, b = pair
        quote_body = {"fromAsset": a, "toAsset": b, "amount": format(amount, "f")}
        quote = self.call(Operation("estimate_swap", "POST", "/api/v1/swap/estimate",
                                    body=quote_body), quote_body)
        if not isinstance(quote, dict) or quote.get("fromAsset") != a or quote.get("toAsset") != b:
            raise CheckFailure("unexpected sandbox quote")
        fid = fixture_id()
        item = self.post("create_swap", "/api/v1/swap", {**quote_body, "clientOrderId": fid}, fid)
        ident = self.own("swap", item, fid, "id", "clientOrderId", "create_swap")
        got = self.read("get_swap", "/api/v1/swap/" + ident, args=(ident,))
        if not isinstance(got, dict) or got.get("id") != ident:
            raise CheckFailure("swap lookup mismatch")
        if got.get("status") in ("pending", "failed", "paused"):
            print("SKIP swap settlement (nonterminal; reconcile separately)")
        elif got.get("status") != "completed":
            raise CheckFailure("swap did not complete")
        self.listing("swaps", "/api/v1/swaps")


def run_fixture_checks(client, guard: FixtureGuard, manifest: Manifest, settings: FixtureSettings) -> int:
    runner = Runner(client, guard, manifest, settings)
    try:
        # Account/asset discovery is read-only and no personal data is printed.
        app = runner.read("get_app_info", "/api/v1/app-info")
        balances = runner.read("get_balances", "/api/v1/balances")
        currencies = runner.read("list_currencies", "/api/v1/currencies")
        if not isinstance(app, dict) or not app.get("id") or not isinstance(balances, dict) or not isinstance(currencies, list):
            raise CheckFailure("sandbox preflight failed")
        balance = {obj["asset"]: money(obj["available"]) for obj in balances.get("balances", [])
                   if isinstance(obj, dict) and obj.get("asset") in CAPS}
        supported = {obj["code"]: obj for obj in currencies if isinstance(obj, dict)
                     and obj.get("code") in CAPS and obj.get("kind") == "crypto"}
        # Every action uses the small documented-asset test amount (not a claimed API minimum).
        # If the server requires more, do not escalate amount; report SKIP/FAIL.
        def choose():
            for asset in ("USDT", "TRX"):
                if asset in supported and min(balance.get(asset, Decimal(0)),
                    guard.budget.remaining(asset)) >= SMALL[asset]:
                    return asset, SMALL[asset]
            raise FixtureBlocked("no funded supported sandbox asset in budget")
        def invoice(*, human=False):
            asset, amount = choose()
            networks = {x.get("code") for x in supported[asset].get("networks", []) if isinstance(x, dict)}
            # Generate only a server-owned invoice payment address, never send a withdrawal.
            # Prefer TRX when advertised, otherwise omit chain-specific operation.
            network = "TRX" if "TRX" in networks else None
            runner.invoice(asset, amount, network, human=human)
        def cheque(kind, *, human=False):
            runner.cheque(kind, *choose(), human=human)
        runner.group("invoice create/get/list/payments/delete", invoice)
        for group in ("personal_cheque", "multi_cheque", "cheque"):
            runner.group(group + " create/get/list/update/delete", lambda g=group: cheque(g))
        if settings.funds_tests:
            runner.group("single payout to own testnet recipient", lambda: runner.payout(*choose()))
            runner.group("single-entry mass payout to own testnet recipient",
                         lambda: runner.payout(*choose(), batch=True))
            runner.group("swap route/estimate/create/get/list", lambda: runner.swap(balance))
        else:
            print("SKIP payouts and swap creation (requires --funds-tests)")
        if settings.human_links:
            runner.group("human invoice fixture", lambda: invoice(human=True))
            runner.group("human personal cheque fixture", lambda: cheque("personal_cheque", human=True))
        else:
            print("SKIP human payment and redemption (requires --human-links)")
        print("SKIP withdrawal link (no separately verified own testnet address)")
        print("SKIP direct withdrawal (not enabled in this runner)")
        return 1 if runner.failures else 0
    except AmbiguousWrite:
        print("STOP: sandbox mutation outcome unknown; manual reconciliation required; no retries.")
        return 1
    except Exception:
        print("FAIL sandbox preflight or guard; no further actions")
        return 1


def load_live_settings(funds_tests: bool, human_links: bool) -> FixtureSettings:
    """Explicit run only. Does not read webhook or other tokens."""
    names = ("XROCKET_TESTNET_TOKEN", "XROCKET_TESTNET_TELEGRAM_USER_ID")
    values = {}
    path = ROOT / ".env"
    if path.is_symlink():
        raise FixtureBlocked("symbolic .env rejected")
    if path.is_file():
        try:
            for line in path.read_text(encoding="utf-8").splitlines():
                m = re.match(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", line)
                if not m or m[1] not in names:
                    continue
                tokens = shlex.split(m[2], comments=True, posix=True)
                if len(tokens) > 1:
                    raise ValueError
                values[m[1]] = tokens[0] if tokens else ""
        except (OSError, ValueError):
            raise FixtureBlocked("cannot parse sandbox .env") from None
    for name in names:
        if name in os.environ:
            values[name] = os.environ[name]
    token, recipient = (values.get(name, "").strip() for name in names)
    if not token or not USER_ID.fullmatch(recipient):
        raise FixtureBlocked("testnet token and own recipient are required")
    return FixtureSettings(token, recipient, funds_tests, human_links)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Controlled xRocket Pay TESTNET fixture runner")
    parser.add_argument("--confirm-testnet", action="store_true", help="explicitly authorize only simulated test fixtures")
    parser.add_argument("--funds-tests", action="store_true", help="include bounded own-recipient payouts and testnet swap")
    parser.add_argument("--human-links", action="store_true", help="create extra fixtures for manual testnet payment/redemption")
    options = parser.parse_args(argv)
    if not options.confirm_testnet:
        print("SKIP: pass --confirm-testnet to authorize controlled testnet fixture run")
        return 2
    try:
        settings = load_live_settings(options.funds_tests, options.human_links)
        guard = FixtureGuard(settings.recipient, settings.token, Budget(), funds_tests=settings.funds_tests)
        with Manifest(ROOT / ".xrocket-testnet-runs") as manifest:
            transport = FixtureTransport(httpx.HTTPTransport(trust_env=False), guard)
            with XRocketPay(settings.token, environment="testnet", timeout=15,
                            max_read_retries=0, transport=transport) as client:
                return run_fixture_checks(client, guard, manifest, settings)
    except Exception:
        print("FAIL: fixture runner could not initialize safely")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
