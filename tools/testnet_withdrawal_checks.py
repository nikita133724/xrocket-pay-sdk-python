"""One-shot xRocket TESTNET TRX withdrawal fixtures / Одноразовые проверки вывода в тестнете.

No RPC, no signing, no user wallet keys, no Telegram sends. Optional TronPy is
used only to create our own new recipient offline. The key stays in the ignored
runtime tree (0700/0600), never in the journal, SDK, distribution or stdout.

Run only as the owner of the testnet app, from the project directory:
  python -m tools.testnet_withdrawal_checks --confirm-testnet --submit --accept-quoted-fees --show-link
  python -m tools.testnet_withdrawal_checks --confirm-testnet --reconcile --show-link
  python -m tools.testnet_withdrawal_checks --confirm-testnet --link-only-after-rejected --accept-quoted-fees --show-link
Use the last command only after a confirmed rejection of the first direct POST;
its fresh typed 404 check does not revoke or retry a prior submission.

A withdrawal link is a human approval request, NOT a completed payment. Check
the destination and fee in the test wallet before confirming. Neither POST has
a max-fee field: the cap protects the last quoted total, not a future network
fee. Перепроверяйте комиссию перед подтверждением в @xrocket_testnet_bot.
Never remove/rename the run directory to retry an ambiguous operation.
"""
from __future__ import annotations

import argparse
from decimal import Decimal
import json
import os
from pathlib import Path
import re
import stat
from typing import Any, Callable
from uuid import uuid4

import httpx
from xrocket_pay import XRocketPay
from xrocket_pay.errors import APIError, XRocketError

from .testnet_readonly import load_settings

ROOT = Path(__file__).resolve().parents[1]
AREA = ROOT / "runtime" / "withdrawal-testnet-v1"
HOST = "pay.api.testnet.xrocket.exchange"
P = "/api/v1/"
AMOUNT = Decimal("0.01")
CAP = Decimal("12")
ADDR = re.compile(r"T[1-9A-HJ-NP-Za-km-z]{33}\Z", re.ASCII)
CID = re.compile(r"sdk-wd-[a-f0-9]{32}\Z", re.ASCII)
# Service identifiers are printed; allow only canonical, bounded numeric/UUID IDs.
RID = re.compile(r"(?:[0-9]{1,32}|[0-9A-Fa-f]{8}-(?:[0-9A-Fa-f]{4}-){3}[0-9A-Fa-f]{12})\Z", re.ASCII)
MONEY = re.compile(r"[0-9]{1,24}(?:\.[0-9]{1,18})?\Z", re.ASCII)
HEXKEY = re.compile(r"[a-f0-9]{64}\Z", re.ASCII)
TG = re.compile(
    r"https://t\.me/(?i:xrocket_testnet_bot)(?:(?:\?start=[A-Za-z0-9_-]{1,64})|"
    r"(?:(?:/[A-Za-z][A-Za-z0-9_]{0,63})?\?startapp=[A-Za-z0-9_-]{1,512}))\Z", re.ASCII)
PROBLEM_TYPE = re.compile(r"/api/problems/[a-z][a-z0-9_]{0,80}\Z", re.ASCII)
NOT_FOUND = "/api/problems/app_withdrawal_not_found"
LINK_FEE_CEILING = Decimal("6.98")
UNSUPPORTED = {
    "/api/problems/network_is_suspended", "/api/problems/withdrawal_is_disabled",
    "/api/problems/operation_disabled", "/api/problems/amount_less_than_minimum",
    "/api/problems/insufficient_funds", "/api/problems/network_unavailable",
    "/api/problems/withdrawal_asset_not_allowed",
}
WALLET = Callable[[], tuple[str, str]]


class Halt(RuntimeError):
    """Fixed, safe operator-facing messages / Безопасные сообщения без секретов."""


def dec(value: Any) -> Decimal:
    if type(value) is not str or not MONEY.fullmatch(value):
        raise Halt("SKIP invalid decimal in testnet quote, balance, or receipt")
    return Decimal(value)


def fee_for(q: Any, b: Any, *, reserved: Decimal, remaining_actions: int) -> Decimal:
    """Check ASSET=NETWORK=TRX fresh quote, gross amount and quoted fee headroom."""
    if not isinstance(q, dict) or q.get("withdrawFeeAsset") != "TRX":
        raise Halt("SKIP missing TRX fee quote for the requested TRX network")
    precision = q.get("precision")
    if type(precision) is not int or not 2 <= precision <= 18:
        raise Halt("SKIP unsupported testnet withdrawal precision")
    minimum, fee = dec(q.get("withdrawMinSize")), dec(q.get("withdrawFee"))
    if minimum <= 0 or minimum > AMOUNT:
        raise Halt("SKIP minimum exceeds safe test amount or is invalid")
    if remaining_actions not in (1, 2) or not Decimal(0) <= reserved <= CAP:
        raise Halt("SKIP invalid budget")
    gross = remaining_actions * (fee + AMOUNT)
    if reserved + gross > CAP:
        raise Halt("SKIP current quoted fees and amounts exceed 12 test TRX")
    rows = b.get("balances") if isinstance(b, dict) else None
    own = [r for r in rows if isinstance(r, dict) and r.get("asset") == "TRX"] if isinstance(rows, list) else []
    if len(own) != 1 or dec(own[0].get("available")) < gross:
        raise Halt("SKIP unavailable or insufficient spendable test TRX")
    return fee


def safe_link(data: Any) -> str | None:
    """Only Telegram's exact testnet bot; never follow a URL / Ссылки не открываем."""
    if isinstance(data, dict):
        for name in ("telegramBotLink", "telegramMiniAppLink"):
            v = data.get(name)
            if type(v) is str and len(v) <= 650 and TG.fullmatch(v):
                return v
    return None


def make_wallet() -> tuple[str, str]:
    """Generate an independent lab key offline / Не читаем ключи пользователя."""
    try:
        from tronpy.keys import PrivateKey
    except ImportError:
        raise Halt("SKIP optional lab dependency tronpy==0.8.0 is not installed") from None
    key = PrivateKey.random()
    return key.public_key.to_base58check_address(), key.hex()


def private_dir(path: Path, *, parent: bool = False) -> None:
    # Private run directory itself is 0700; containing runtime/ may be 0755.
    try:
        st = path.lstat()
        mode = stat.S_IMODE(st.st_mode)
        if (path.is_symlink() or path.absolute() != path.resolve(strict=True)
                or not stat.S_ISDIR(st.st_mode) or st.st_uid != os.geteuid()
                or (bool(mode & 0o022) if parent else mode != 0o700)):
            raise Halt("STOP unsafe local runtime directory")
    except OSError:
        raise Halt("STOP unavailable local runtime directory") from None


def sync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def create_record(path: Path, obj: Any) -> None:
    """O_EXCL+0600, fsync both file and directory before proceeding."""
    private_dir(path.parent)
    data = (json.dumps(obj, ensure_ascii=True, separators=(",", ":"), allow_nan=False) + "\n").encode()
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        os.fchmod(stream.fileno(), 0o600)
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    sync_dir(path.parent)


def read_record(path: Path) -> Any:
    private_dir(path.parent)
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            st = os.fstat(stream.fileno())
            if (not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != os.geteuid()
                    or stat.S_IMODE(st.st_mode) != 0o600 or st.st_size > 4096):
                raise Halt("STOP insecure or oversized local fixture record")
            raw = stream.read(4097)
            if len(raw) > 4096:
                raise Halt("STOP oversized local fixture record")
        return json.loads(raw)
    except (OSError, ValueError, UnicodeError):
        raise Halt("STOP missing or invalid local fixture record") from None


def read_link(area: Path) -> str | None:
    if not os.path.lexists(area / "confirmation-link.private"):
        return None
    v = safe_link({"telegramBotLink": read_record(area / "confirmation-link.private")})
    if not v:
        raise Halt("UNVERIFIED stored link; do not open")
    return v


class Guard(httpx.BaseTransport):
    """Single-use transport capabilities / Транспорт пропускает только точные действия."""

    def __init__(self, inner: httpx.BaseTransport, *, recovery: bool = False):
        self.inner = inner
        self.recovery = recovery
        self.not_found_seen = False
        self.address: str | None = None
        self.cid: str | None = None
        self.next: str | None = None
        self.used: set[str] = set()

    def bind(self, addr: str, cid: str) -> None:
        if (self.address is not None or not isinstance(addr, str) or not ADDR.fullmatch(addr)
                or not isinstance(cid, str) or not CID.fullmatch(cid)):
            raise Halt("STOP invalid or second fixture binding")
        self.address, self.cid = addr, cid

    def permit(self, which: str) -> None:
        if (which not in ("direct", "link") or not self.cid or which in self.used
                or self.next is not None or (which == "direct" and self.recovery)
                or (which == "link" and not ("direct" in self.used or self.recovery and self.not_found_seen))):
            raise Halt("STOP missing or spent one-shot operation")
        self.next = which

    def body(self, kind: str) -> dict[str, str]:
        if not self.cid or not self.address or kind not in ("direct", "link"):
            raise Halt("STOP unbound operation")
        data = {"asset": "TRX", "network": "TRX", "address": self.address, "amount": str(AMOUNT)}
        if kind == "direct":
            data["clientWithdrawalId"] = self.cid
        return data

    def handle_request(self, req: httpx.Request) -> httpx.Response:
        url = req.url
        if (url.scheme != "https" or url.host != HOST or url.port not in (None, 443) or
                url.username or url.password or url.fragment or req.headers.get("host") not in (HOST, HOST + ":443")
                or not req.headers.get("authorization", "").startswith("Bearer ")
                or "proxy-authorization" in req.headers or "cookie" in req.headers):
            raise Halt("STOP unsafe network origin or headers")
        path = url.path
        if url.raw_path.split(b"?", 1)[0] != path.encode("ascii", "ignore"):
            raise Halt("STOP noncanonical path")
        pairs = url.params.multi_items()
        q = dict(pairs)
        if len(pairs) != len(q):
            raise Halt("STOP duplicate query")
        if req.method == "GET" and not req.content:
            own_lookup = path == P + "withdrawal" and self.cid and q == {"clientWithdrawalId": self.cid}
            if ((path == P + "balances" and not q) or
                    (path == P + "withdrawal-quotas" and q == {"network": "TRX", "asset": "TRX"}) or own_lookup):
                response = self.inner.handle_request(req)
                if self.recovery and own_lookup:
                    self.not_found_seen = response.status_code == 404
                return response
        paths = {"direct": P + "withdrawals", "link": P + "withdrawal-link"}
        kind = self.next
        if req.method == "POST" and not q and kind in paths and path == paths[kind]:
            raw = req.content
            if len(raw) <= 512 and raw.lstrip().startswith(b"{") and req.headers.get("content-type", "").split(";", 1)[0] == "application/json":
                try:
                    kv = json.loads(raw, object_pairs_hook=list)
                    body = dict(kv) if isinstance(kv, list) else {}
                    canonical = isinstance(kv, list) and len(kv) == len(body)
                except (ValueError, TypeError, UnicodeError):
                    body, canonical = {}, False
                if canonical and body == self.body(kind):
                    self.next = None
                    self.used.add(kind)  # Consume *before* dispatch / До сетевого вызова.
                    return self.inner.handle_request(req)
        raise Halt("STOP request outside testnet fixture scope")

    def close(self) -> None:
        self.inner.close()


def problem_type(exc: BaseException) -> str | None:
    value = getattr(exc, "type", None)
    if type(value) is str and PROBLEM_TYPE.fullmatch(value):
        return value
    return None


def diagnostic(exc: BaseException) -> str:
    """Only bounded official-looking RFC9457 type and actual HTTP status."""
    status = getattr(exc, "status_code", None)
    kind = problem_type(exc)
    return (f" (HTTP {status}" + (f", type={kind}" if kind else "") + ")") if type(status) is int and 100 <= status <= 599 else ""


def quote(api: XRocketPay, reserved: Decimal, remaining: int) -> Decimal:
    try:
        data = api.get_withdrawal_quotas(network="TRX", asset="TRX")
        balances = api.get_balances()
    except XRocketError as exc:
        raise Halt("SKIP testnet read-only preflight failed" + diagnostic(exc)) from None
    return fee_for(data, balances, reserved=reserved, remaining_actions=remaining)


def receipt(data: Any, address: str) -> dict[str, Any]:
    """Match the exact resource before reporting a status / Сверяем источник и сумму."""
    if not isinstance(data, dict):
        raise Halt("UNKNOWN withdrawal response; only reconcile, never resend")
    rid = data.get("withdrawalId")
    if (type(rid) is not str or not RID.fullmatch(rid) or data.get("asset") != "TRX"
            or data.get("network") != "TRX" or data.get("address") != address):
        raise Halt("UNKNOWN returned withdrawal identity or destination; never resend")
    try:
        amount = dec(data.get("amount"))
    except Halt:
        raise Halt("UNKNOWN returned withdrawal amount; never resend") from None
    if amount != AMOUNT:
        raise Halt("UNKNOWN returned withdrawal amount; never resend")
    status = data.get("status")
    if status not in ("CREATED", "COMPLETED", "FAIL"):
        status = "NOT_CONFIRMED"
    return {"withdrawal_id": rid, "direct_status": status,
            "tx_hash_reported": isinstance(data.get("txHash"), str) and bool(data["txHash"]),
            "chain_confirmed": False}


def failure(which: str, exc: XRocketError) -> Halt:
    status = getattr(exc, "status_code", None)
    if isinstance(exc, APIError) and not exc.ambiguous and type(status) is int:
        if status in (400, 403, 404, 422) and problem_type(exc) in UNSUPPORTED:
            return Halt(f"SKIP {which}: testnet operation unavailable{diagnostic(exc)}; no retry")
        return Halt(f"REJECTED {which}:{diagnostic(exc)}; no retry")
    return Halt(f"UNKNOWN {which} outcome{diagnostic(exc)}; never resend")


def own_intent(area: Path) -> tuple[str, str]:
    m = read_record(area / "direct-intent.json")
    if (not isinstance(m, dict) or m.get("environment") != "testnet" or m.get("asset") != "TRX"
            or m.get("network") != "TRX" or m.get("amount") != str(AMOUNT)
            or not isinstance(m.get("address"), str) or not ADDR.fullmatch(m["address"])
            or not isinstance(m.get("client_id"), str) or not CID.fullmatch(m["client_id"])):
        raise Halt("STOP unrecognized local fixture identity")
    return m["address"], m["client_id"]


def get_owned(api: XRocketPay, addr: str, cid: str, prior: str | None = None) -> dict[str, Any]:
    # The unfiltered withdrawal list has no ID selector. Fetch only our own client ID.
    try:
        response = api.get_withdrawal(client_withdrawal_id=cid)
    except XRocketError as exc:
        raise Halt("UNKNOWN withdrawal; read-only reconciliation unavailable" +
                   diagnostic(exc) + "; never resend") from None
    report = receipt(response, addr)
    if prior and report["withdrawal_id"] != prior:
        raise Halt("UNKNOWN changed withdrawal ID; never resend")
    return report


def create_link(api: XRocketPay, area: Path, guard: Guard, addr: str, reserved: Decimal,
                result: dict[str, Any]) -> dict[str, Any]:
    """One new link intent, quoted fee, exact amount and recipient, never redeem here."""
    link_fee = quote(api, reserved, 1)
    ceiling = CAP - reserved - AMOUNT
    if guard.recovery:
        ceiling = min(ceiling, LINK_FEE_CEILING)
    if link_fee > ceiling:
        raise Halt("SKIP testnet link fee quote exceeds remaining cap")
    if guard.recovery and os.path.lexists(area / "direct-receipt.json"):
        raise Halt("STOP direct receipt appeared; no recovery link")
    try:
        create_record(area / "link-intent.json",
                      {"environment":"testnet", "asset":"TRX", "network":"TRX", "address":addr,
                       "amount":str(AMOUNT), "quoted_fee_trx":str(link_fee), "fee_ceiling_trx":str(ceiling)})
    except FileExistsError:
        raise Halt("STOP link already journaled; never recreate a link") from None
    guard.permit("link")
    try:
        links = api.create_withdrawal_link(guard.body("link"))
    except XRocketError as exc:
        raise failure("withdrawal link", exc) from None
    link = safe_link(links)
    if not link:
        raise Halt("UNVERIFIED withdrawal link: no exact official testnet Telegram URL; never open or resend")
    create_record(area / "confirmation-link.private", link)
    result.update(link_status="AWAITING_HUMAN", link_fee_quoted_trx=str(link_fee),
                  link_fee_ceiling_trx=str(ceiling))
    return result


def create_link_after_rejection(api: XRocketPay, area: Path, guard: Guard) -> dict[str, Any]:
    """Explicit operator asserts the old POST was rejected; require fresh documented 404.

    No replay, no new wallet, no direct ledger mutation. Keep the prior quoted gross
    reserved for safety: absence on a GET is not proof of no future settlement.
    """
    addr, cid = own_intent(area)
    if any(os.path.lexists(area / f) for f in (
            "direct-receipt.json", "link-intent.json", "confirmation-link.private")):
        raise Halt("STOP already acknowledged direct or already attempted link; no recovery POST")
    # File ownership and mode only; there is never a reason to reopen the disposable key.
    key = area / "testnet-tron.key"
    try:
        st = key.lstat()
        if (not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid()
                or stat.S_IMODE(st.st_mode) != 0o600 or st.st_nlink != 1):
            raise Halt("STOP missing protected sandbox wallet record")
    except OSError:
        raise Halt("STOP missing protected sandbox wallet record") from None
    intent = read_record(area / "direct-intent.json")
    reserved = max(dec(intent.get("quoted_fee_trx")) + AMOUNT, CAP - LINK_FEE_CEILING - AMOUNT)
    guard.bind(addr, cid)
    try:
        api.get_withdrawal(client_withdrawal_id=cid)
    except APIError as exc:
        # Only the named application's own withdrawal lookup and documented missing-object error.
        if exc.status_code != 404 or exc.ambiguous or problem_type(exc) != NOT_FOUND:
            raise Halt("STOP absence of prior direct withdrawal not confirmed" + diagnostic(exc)) from None
    except XRocketError as exc:
        raise Halt("STOP absence of prior direct withdrawal not confirmed" + diagnostic(exc)) from None
    else:
        raise Halt("STOP direct withdrawal exists; no recovery link")
    report = {"recipient": addr, "amount_trx": str(AMOUNT),
              "direct_status": "NOT_FOUND_AFTER_REJECTION", "direct_lookup_http": 404,
              "direct_lookup_type": NOT_FOUND, "chain_confirmed": False}
    return create_link(api, area, guard, addr, reserved, report)


def perform(token: str, area: Path, *, reconcile: bool = False, link_only_after_rejected: bool = False,
            inner: httpx.BaseTransport | None = None, wallet: WALLET = make_wallet) -> dict[str, Any]:
    # Normal operator entry point is main (dual consent flags). No environment or credentials at import.
    if reconcile and link_only_after_rejected:
        raise Halt("STOP choose exactly one fixture operation")
    private_dir(area.parent, parent=True)
    if not (reconcile or link_only_after_rejected) and os.path.lexists(area):
        raise Halt("STOP fixture directory already exists; use --reconcile (no writes)")
    guard = Guard(inner if inner is not None else httpx.HTTPTransport(retries=0, trust_env=False),
                  recovery=link_only_after_rejected)
    with XRocketPay(token, environment="testnet", max_read_retries=0, timeout=15, transport=guard) as api:
        if link_only_after_rejected:
            return create_link_after_rejection(api, area, guard)
        if reconcile:
            addr, cid = own_intent(area)  # Only public manifest, never the existing wallet key.
            guard.bind(addr, cid)
            previous = None
            if os.path.lexists(area / "direct-receipt.json"):
                saved = read_record(area / "direct-receipt.json")
                if not isinstance(saved, dict) or not isinstance(saved.get("withdrawal_id"), str):
                    raise Halt("STOP malformed local receipt")
                previous = saved["withdrawal_id"]
            result = get_owned(api, addr, cid, previous)
            result.update(recipient=addr, amount_trx=str(AMOUNT))
            if os.path.lexists(area / "link-intent.json"):
                intent = read_record(area / "link-intent.json")
                if (not isinstance(intent, dict) or intent.get("address") != addr
                        or intent.get("amount") != str(AMOUNT) or
                        not Decimal(0) <= dec(intent.get("fee_ceiling_trx")) <= CAP):
                    raise Halt("STOP invalid link manifest")
                result["link_fee_ceiling_trx"] = intent["fee_ceiling_trx"]
                result["link_status"] = "AWAITING_HUMAN_OR_ALREADY_USED" if read_link(area) else "UNKNOWN"
            return result
        fee = quote(api, Decimal(0), 2)
        addr, key = wallet()  # No HTTP client or RPC is constructed by TronPy.
        if (not isinstance(key, str) or not HEXKEY.fullmatch(key) or not isinstance(addr, str)
                or not ADDR.fullmatch(addr)):
            raise Halt("STOP invalid local disposable wallet")
        cid = "sdk-wd-" + uuid4().hex
        guard.bind(addr, cid)
        try:
            area.mkdir(mode=0o700, exist_ok=False)  # Atomic single lifetime run, even across competing processes.
        except FileExistsError:
            raise Halt("STOP concurrent or previous run; use --reconcile") from None
        sync_dir(area.parent)
        create_record(area / "testnet-tron.key", key)  # Separate protected record, never in the public report.
        del key
        create_record(area / "direct-intent.json",
                      {"environment":"testnet", "asset":"TRX", "network":"TRX", "address":addr,
                       "client_id":cid, "amount":str(AMOUNT), "quoted_fee_trx":str(fee)})
        guard.permit("direct")
        try:
            data = api.create_withdrawal(guard.body("direct"))
        except XRocketError as exc:
            raise failure("direct withdrawal", exc) from None
        ack = receipt(data, addr)
        create_record(area / "direct-receipt.json", ack)
        result = get_owned(api, addr, cid, ack["withdrawal_id"])
        result.update(recipient=addr, amount_trx=str(AMOUNT), direct_fee_quoted_trx=str(fee))
        if result["direct_status"] == "FAIL" or ack["direct_status"] == "FAIL":
            raise Halt("FAIL direct withdrawal according to the testnet API; link not created; no retry")
        return create_link(api, area, guard, addr, fee + AMOUNT, result)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="One-shot TRX testnet only; never opens or confirms a link.")
    p.add_argument("--confirm-testnet", action="store_true")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--submit", action="store_true")
    mode.add_argument("--reconcile", action="store_true")
    mode.add_argument("--link-only-after-rejected", action="store_true",
                      help="After confirmed prior direct refusal, fresh typed GET 404; never repeat direct.")
    p.add_argument("--accept-quoted-fees", action="store_true", help="No server-side max fee field.")
    p.add_argument("--show-link", action="store_true", help="Private terminal only; no external send.")
    args = p.parse_args(argv)
    write = args.submit or args.link_only_after_rejected
    if not args.confirm_testnet or not (write or args.reconcile) or (write and not args.accept_quoted_fees):
        print("SKIP: specify --confirm-testnet and --reconcile, or an explicit write mode --accept-quoted-fees.")
        return 2
    try:
        token = load_settings(authenticated=True, quote=False).token
        if not token:
            raise Halt("SKIP no explicitly configured XROCKET_TESTNET_TOKEN")
        r = perform(token, AREA, reconcile=args.reconcile, link_only_after_rejected=args.link_only_after_rejected)
        print(json.dumps(r, ensure_ascii=True, sort_keys=True))
        print("API status only; no independent blockchain confirmation. Direct and link are different fixtures.")
        if r.get("link_fee_ceiling_trx"):
            print(f"Human step: verify recipient, 0.01 test TRX, and fee <= {r['link_fee_ceiling_trx']} test TRX.")
        if args.show_link and (u := read_link(AREA)):
            print("PRIVATE TESTNET WITHDRAWAL CONFIRMATION LINK " + u)
        return 0
    except Halt as e:
        print(str(e))
    except (OSError, ValueError, XRocketError, ImportError) as e:
        print("STOP local or SDK error (" + type(e).__name__ + "); never repeat a submitted operation.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
