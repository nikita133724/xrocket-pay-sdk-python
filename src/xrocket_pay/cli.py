"""Offline SDK reference / Локальная справка SDK.

This CLI describes Python methods; it never invokes a Pay API method.
Команды только показывают справку и ничего не отправляют в API.
"""
from __future__ import annotations

import argparse
from collections.abc import Sequence
from importlib.resources import files
import inspect
import json
import re
from typing import Any

import xrocket_pay as sdk
from . import telegram


_MANIFEST_FORMAT_VERSION = 1
# Both shipped clients default to testnet; tested against their signatures.
# Начальная среда SDK безопасно задана, конфигурация пользователя не нужна.
_DEFAULT_ENVIRONMENT = "testnet"
_FUNCTION_ADDRESS = re.compile(r"(<function [^<>\n]+) at 0x[0-9a-fA-F]+>")


# Category names describe the routes in the shipped manifest.
# Группы соответствуют путям в поставляемом манифесте.
_CATEGORIES = {
    "public": "Health, currencies, exchange rates / Публичные методы",
    "app": "Application and balances / Приложение и балансы",
    "invoices": "Invoices and payment records / Счета и платежи",
    "cheques": "Personal, multi, deprecated Current cheques / Чеки",
    "payouts": "Payouts and mass payouts / Трансферы",
    "withdrawals": "Withdrawals, quotas, links / Выводы",
    "swaps": "Exchange between assets / Обмен монет",
    "other": "Other documented endpoints / Другие методы",
}

_ROUTE_GROUPS = {
    "health": "public", "currencies": "public", "rates": "public",
    "app-info": "app", "balances": "app",
    "invoice": "invoices", "invoices": "invoices",
    "cheque": "cheques", "cheques": "cheques",
    "personal-cheque": "cheques", "personal-cheques": "cheques",
    "multi-cheque": "cheques", "multi-cheques": "cheques",
    "payout": "payouts", "payouts": "payouts", "mass-payouts": "payouts",
    "withdrawal": "withdrawals", "withdrawals": "withdrawals",
    "withdrawal-quotas": "withdrawals", "withdrawal-link": "withdrawals",
    "swap": "swaps", "swaps": "swaps",
}


def _manifest() -> dict[str, Any]:
    # Works from an installed wheel; no cwd dependency or network access.
    # Читаем ресурс установленного пакета, а не файл в рабочем каталоге.
    return json.loads(files("xrocket_pay").joinpath("endpoint_manifest.json").read_text(
        encoding="utf-8"
    ))


def _category(op: dict[str, Any]) -> str:
    route = op["path"].removeprefix("/api/v1/").lstrip("/").split("/", 1)[0]
    return _ROUTE_GROUPS.get(route, "other")


def _authorization(op: dict[str, Any]) -> str:
    return "Bearer token required" if op["auth"] else "public (no token)"


def _deprecated(op: dict[str, Any]) -> str:
    return " | DEPRECATED (Current)" if op["deprecated"] else ""


def _print_endpoints(manifest: dict[str, Any], category: str | None) -> None:
    operations = manifest["operations"]
    print(f'{manifest["api"]} v{manifest["version"]} — {len(operations)} REST operations')
    for group, description in _CATEGORIES.items():
        rows = [op for op in operations if _category(op) == group]
        if rows and (category is None or group == category):
            print(f"\n{group}: {description}")
            for op in rows:
                print(f'  {op["name"]:<31} {op["method"]:<6} {op["path"]}'
                      f' | {_authorization(op)}{_deprecated(op)}')
    print("\nDescribe a method: xrocket-pay describe METHOD")
    print("Other SDK helpers: xrocket-pay helpers")
    print("JSON reference: xrocket-pay manifest")


def _describe_endpoint(op: dict[str, Any]) -> None:
    name = op["name"]
    print(f'{op["method"]} {op["path"]}')
    print(f"Category: {_category(op)}")
    print(f"Authorization: {_authorization(op)}")
    if op["deprecated"]:
        print("DEPRECATED in Current Pay API; use the supported cheque family where applicable.")
    # Only names from the shipped manifest reach getattr. No instance is created,
    # and evaluating annotations is deliberately unnecessary.
    for title, client in (("Sync", sdk.XRocketPay), ("Async", sdk.AsyncXRocketPay)):
        method = getattr(client, name)
        prefix = "async " if inspect.iscoroutinefunction(method) else ""
        print(f"{title}: {prefix}{client.__name__}.{name}{inspect.signature(method)}")
    if op["body"]:
        print(f'Request body: xrocket_pay.types.{op["body"]}')
    for label, fields in (("Query parameters", op["query"]), ("Path parameters", op["pathParams"])):
        if fields:
            print(label + ":")
            for field in fields:
                required = "required" if field["required"] else "optional"
                print(f'  {field["python"]} -> {field["wire"]} ({required})')
            if label == "Query parameters" and any(
                field["python"].startswith("client_") and field["python"].endswith("_id")
                for field in fields
            ):
                print("  Supply at least one applicable resource identifier (server or client ID).")
    # Documented rates authentication is already corrected in the SDK manifest.
    # Знак Bearer берём из проверенного манифеста, в том числе для публичных rates.
    if name == "get_rates":
        print("The official rates endpoint does not require authentication.")
    print("Reference: https://docs.xrocket.exchange/api/pay/reference/pay-rest-api")
    print("Local documentation only; no request was sent.")


def _helpers() -> dict[str, tuple[str, Any]]:
    """Collect descriptive references to exported helpers / Только публичные помощники."""
    result: dict[str, tuple[str, Any]] = {}
    for module in (sdk, telegram):
        for name in module.__all__:
            obj = getattr(module, name)
            if inspect.isfunction(obj) or (
                inspect.isclass(obj) and name in ("FiatPricer", "AsyncFiatPricer", "ClientConfig")
            ):
                result[name] = (f"{module.__name__}.{name}", obj)
    # Include the documented public methods of the pricers, not private internals.
    for name in ("FiatPricer", "AsyncFiatPricer"):
        qualified, cls = result[name]
        for method_name in ("quote", "quote_with_fee", "get_fee_percent", "refresh"):
            result[f"{name}.{method_name}"] = (
                f"{qualified}.{method_name}", getattr(cls, method_name)
            )
    # Documented methods of the exported inert data objects. Never enumerate
    # arbitrary methods, import user modules, or evaluate annotations.
    # Только известные методы публичных объектов данных.
    for cls, names in (
        (sdk.Checkout, ("to_record", "from_record", "public_details")),
        (sdk.ClientConfig, ("from_mapping", "safe_dict", "create_sync", "create_async")),
        (sdk.CheckoutTerms, ("invoice_body", "public_details")),
        (sdk.MassPayoutPlan, ("payout_body",)),
        (sdk.SwapQuote, ("swap_body",)),
        (sdk.WithdrawalQuote, ("withdrawal_body",)),
        (sdk.FiatQuote, ("invoice_body",)),
        (sdk.FeeQuote, ("invoice_body",)),
    ):
        for method_name in names:
            result[f"{cls.__name__}.{method_name}"] = (
                f"{sdk.__name__}.{cls.__name__}.{method_name}", getattr(cls, method_name)
            )
    return result


def _summary(obj: Any) -> str:
    doc = inspect.getdoc(obj)
    return doc.splitlines()[0] if doc else "See SDK documentation / См. документацию SDK."


def _print_helpers() -> None:
    print("SDK helpers / Помощники SDK (reference only)")
    for name, (_, obj) in sorted(_helpers().items()):
        print(f"  {name:<35} {_summary(obj)}")
    print("\nDescribe a helper: xrocket-pay describe NAME")


def _describe_helper(helper: tuple[str, Any]) -> None:
    qualified, obj = helper
    prefix = "async " if inspect.iscoroutinefunction(obj) else ""
    print(f"{prefix}{qualified}{inspect.signature(obj)}")
    print(inspect.getdoc(obj) or _summary(obj))
    print("This command describes the helper; it does not call it.")


def _stable_signature(obj: Any) -> str:
    """Inspect installed call signatures without evaluating annotations.

    Remove nondeterministic function memory addresses in default representations;
    callable defaults are descriptive, not executable expressions.
    """
    return _FUNCTION_ADDRESS.sub(r"\1>", str(inspect.signature(obj, eval_str=False)))


def _python_call(qualified: str, obj: Any) -> dict[str, Any]:
    return {
        "qualified_name": qualified,
        "signature": _stable_signature(obj),
        "async": inspect.iscoroutinefunction(obj),
    }


def _endpoint_reference(op: dict[str, Any]) -> dict[str, Any]:
    # Preserve the packaged contract verbatim, then add installed-Python data.
    # Сохраняем все поля манифеста без пересказа, добавляем сигнатуры SDK.
    name = op["name"]
    return {
        **op,
        "kind": "endpoint",
        "category": _category(op),
        "python": {
            "sync": _python_call(f"{sdk.__name__}.XRocketPay.{name}", getattr(sdk.XRocketPay, name)),
            "async": _python_call(f"{sdk.__name__}.AsyncXRocketPay.{name}", getattr(sdk.AsyncXRocketPay, name)),
        },
    }


def _helper_reference(name: str, helper: tuple[str, Any]) -> dict[str, Any]:
    qualified, obj = helper
    return {
        "name": name,
        "kind": "helper",
        **_python_call(qualified, obj),
        "summary": _summary(obj),
    }


def _reference_metadata() -> dict[str, Any]:
    return {
        "manifest_format_version": _MANIFEST_FORMAT_VERSION,
        "sdk_version": sdk.__version__,
        "default_environment": _DEFAULT_ENVIRONMENT,
        "offline_reference": True,
    }


def _manifest_reference(manifest: dict[str, Any]) -> dict[str, Any]:
    return {
        **manifest,
        **_reference_metadata(),
        "operations": [_endpoint_reference(op) for op in manifest["operations"]],
        "helpers": [_helper_reference(name, helper) for name, helper in sorted(_helpers().items())],
    }


def _print_json(value: dict[str, Any]) -> None:
    # Compact ASCII JSON works through narrow terminals and standard pipelines.
    # JSON-экранирование меняет только представление, значения сохраняются.
    print(json.dumps(value, ensure_ascii=True, separators=(",", ":"), allow_nan=False))


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for python -m and the installed console command / Точка входа."""
    parser = argparse.ArgumentParser(
        prog="xrocket-pay",
        description="Offline SDK reference / Локальная справка xRocket Pay SDK (no API calls).",
        epilog=("Endpoint categories / Категории: " + ", ".join(_CATEGORIES)
                + ". No token or network access is needed."),
    )
    parser.add_argument("--version", action="version", version=f"xrocket-pay {sdk.__version__}")
    commands = parser.add_subparsers(dest="command")
    list_parser = commands.add_parser("list", help="List REST operations / Методы REST")
    list_parser.add_argument("--category", choices=tuple(_CATEGORIES),
                             help="Filter one endpoint category / Фильтр категории")
    describe = commands.add_parser("describe", help="Show Python signatures and API details / Справка")
    describe.add_argument("name", metavar="METHOD_OR_HELPER", help="Exact name / Точное имя")
    describe.add_argument("--json", action="store_true", help="Emit machine-readable JSON / Формат JSON")
    commands.add_parser("helpers", help="List SDK helper functions / Помощники SDK")
    commands.add_parser("manifest", help="Emit complete machine-readable SDK reference / Справка JSON")
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
    elif args.command == "helpers":
        _print_helpers()
    else:
        try:
            manifest = _manifest()
        except (OSError, ValueError):
            parser.exit(1, "Local endpoint manifest could not be read; reinstall the SDK.\n")
        if args.command == "list":
            _print_endpoints(manifest, args.category)
        elif args.command == "manifest":
            _print_json(_manifest_reference(manifest))
        else:
            endpoints = {op["name"]: op for op in manifest["operations"]}
            if args.name in endpoints:
                if args.json:
                    _print_json({**_reference_metadata(), **_endpoint_reference(endpoints[args.name])})
                else:
                    _describe_endpoint(endpoints[args.name])
            elif args.name in (helpers := _helpers()):
                if args.json:
                    _print_json({**_reference_metadata(), **_helper_reference(args.name, helpers[args.name])})
                else:
                    _describe_helper(helpers[args.name])
            else:
                parser.error("Unknown method or helper; use 'list' or 'helpers' for exact names.")
    return 0
