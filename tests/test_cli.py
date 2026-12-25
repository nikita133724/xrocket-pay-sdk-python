"""Offline reference CLI tests / Тесты локальной справки."""
from __future__ import annotations

import inspect
import json
from importlib.resources import files
from pathlib import Path
import subprocess
import sys

import pytest

import xrocket_pay
from xrocket_pay import AsyncXRocketPay, XRocketPay


def _ops():
    return json.loads(files("xrocket_pay").joinpath("endpoint_manifest.json").read_text(
        encoding="utf-8"
    ))["operations"]


def test_module_help_outside_project(tmp_path):
    # The source-tree path also works after a wheel is installed.
    # Проверяем запуск модуля вне рабочего каталога репозитория.
    result = subprocess.run(
        [sys.executable, "-B", "-m", "xrocket_pay", "--help"],
        cwd=tmp_path,
        env={
            "PYTHONPATH": str(Path(xrocket_pay.__file__).resolve().parent.parent),
            "PYTHONUTF8": "1",
        },
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert all(word in result.stdout for word in ("list", "describe", "helpers", "manifest", "--version"))


def test_no_arguments_print_help(capsys):
    from xrocket_pay.cli import main

    assert main([]) == 0
    assert "list" in capsys.readouterr().out


def test_list_covers_all_endpoints(capsys):
    from xrocket_pay.cli import main

    assert main(["list"]) == 0
    out = capsys.readouterr().out
    for op in _ops():
        assert any(line.strip().startswith(op["name"] + " ") and op["method"] in line
                   and op["path"] in line for line in out.splitlines()), op["name"]


@pytest.mark.parametrize("op", _ops(), ids=lambda op: op["name"])
def test_describe_actual_method_contract(op, capsys):
    from xrocket_pay.cli import main

    name = op["name"]
    assert main(["describe", name]) == 0
    out = capsys.readouterr().out
    assert f'{op["method"]} {op["path"]}' in out
    assert f"XRocketPay.{name}{inspect.signature(getattr(XRocketPay, name))}" in out
    assert f"AsyncXRocketPay.{name}{inspect.signature(getattr(AsyncXRocketPay, name))}" in out
    assert ("Bearer token required" if op["auth"] else "no token") in out
    assert ("DEPRECATED" in out) == op["deprecated"]
    for field in op["query"] + op["pathParams"]:
        assert field["wire"] in out


def test_category_filter_and_helpers(capsys):
    from xrocket_pay.cli import main

    assert main(["list", "--category", "invoices"]) == 0
    out = capsys.readouterr().out
    assert "get_invoice " in out
    assert "create_payout " not in out
    assert main(["helpers"]) == 0
    out = capsys.readouterr().out
    for name in ("verify_webhook", "quote_withdrawal", "prepare_checkout",
                 "make_client_id", "invoice_message", "FiatPricer"):
        assert name in out
    assert main(["describe", "invoice_message"]) == 0
    out = capsys.readouterr().out
    assert "xrocket_pay.telegram.invoice_message(" in out


@pytest.mark.parametrize("argv", [
    ["describe"], ["describe", "missing_method"], ["describe", "__init__"],
    ["create_payout"], ["list", "--category", "imaginary"],
    ["list", "--token", "placeholder"], ["describe", "__dict__", "--json"],
    ["manifest", "--token", "placeholder"],
])
def test_bad_arguments_are_cli_errors(argv, capsys):
    from xrocket_pay.cli import main

    with pytest.raises(SystemExit) as exc:
        main(argv)
    assert exc.value.code == 2
    assert "error:" in capsys.readouterr().err


def test_version_and_reference_never_construct_a_client(monkeypatch, capsys):
    import httpx

    from xrocket_pay.cli import main

    def unexpected(*args, **kwargs):
        pytest.fail("Reference CLI must never create a transport/client")

    for cls in (XRocketPay, AsyncXRocketPay, httpx.Client, httpx.AsyncClient):
        monkeypatch.setattr(cls, "__init__", unexpected)
    monkeypatch.setenv("XROCKET_TESTNET_TOKEN", "synthetic-token-must-not-leak")
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert xrocket_pay.__version__ in capsys.readouterr().out
    for argv in (["list"], ["describe", "create_invoice"], ["helpers"],
                 ["describe", "FiatPricer"], ["manifest"], ["describe", "create_invoice", "--json"],
                 ["describe", "Checkout.from_record", "--json"]):
        assert main(argv) == 0
    assert "synthetic-token-must-not-leak" not in capsys.readouterr().out

def test_manifest_contains_complete_embedded_contract_and_installed_signatures(capsys):
    from xrocket_pay.cli import main

    embedded = json.loads(files("xrocket_pay").joinpath("endpoint_manifest.json").read_text(
        encoding="utf-8"
    ))
    assert main(["manifest"]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    out = captured.out
    doc = json.loads(out)
    assert len(out.splitlines()) == 1
    assert doc["manifest_format_version"] == 1
    assert doc["sdk_version"] == xrocket_pay.__version__
    assert doc["default_environment"] == inspect.signature(XRocketPay).parameters["environment"].default
    assert doc["default_environment"] == inspect.signature(AsyncXRocketPay).parameters["environment"].default
    assert doc["offline_reference"] is True
    assert len(doc["operations"]) == doc["method_count"] == 42
    for key in embedded:
        if key != "operations":
            assert doc[key] == embedded[key]
    for expected, actual in zip(embedded["operations"], doc["operations"], strict=True):
        assert {k: actual[k] for k in expected} == expected
        assert actual["kind"] == "endpoint"
        assert actual["category"]
        for mode, cls in (("sync", XRocketPay), ("async", AsyncXRocketPay)):
            exported = getattr(cls, actual["name"])
            ref = actual["python"][mode]
            assert ref == {
                "qualified_name": f"xrocket_pay.{cls.__name__}.{actual['name']}",
                "signature": str(inspect.signature(exported)),
                "async": mode == "async",
            }


@pytest.mark.parametrize("op", _ops(), ids=lambda op: op["name"])
def test_endpoint_json_description_matches_full_manifest(op, capsys):
    from xrocket_pay.cli import main

    assert main(["manifest"]) == 0
    full = json.loads(capsys.readouterr().out)
    expected = next(row for row in full["operations"] if row["name"] == op["name"])
    assert main(["describe", op["name"], "--json"]) == 0
    one = json.loads(capsys.readouterr().out)
    assert {k: one[k] for k in expected} == expected
    assert one["manifest_format_version"] == full["manifest_format_version"]
    assert one["sdk_version"] == full["sdk_version"]
    assert one["offline_reference"] is True


def test_manifest_helpers_and_describe_json_are_safe_and_consistent(capsys, monkeypatch):
    from xrocket_pay.cli import main

    def unexpected(*args, **kwargs):
        pytest.fail("Reference should not inspect raw source or call SDK helpers")
    monkeypatch.setattr(inspect, "getsource", unexpected)
    monkeypatch.setattr(xrocket_pay, "verify_webhook", unexpected)
    assert main(["manifest"]) == 0
    full = json.loads(capsys.readouterr().out)
    helpers = {row["name"]: row for row in full["helpers"]}
    assert len(helpers) == len(full["helpers"])
    assert all(row["kind"] == "helper" and row["summary"] for row in helpers.values())
    assert all(not name.startswith("_") for name in helpers)
    for name in ("FiatPricer.quote_with_fee", "Checkout.to_record", "Checkout.from_record",
                 "prepare_checkout", "verify_internal_payment", "async_check_internal_payment",
                 "iter_pages", "invoice_message"):
        assert name in helpers
        assert main(["describe", name, "--json"]) == 0
        row = json.loads(capsys.readouterr().out)
        assert {k: row[k] for k in helpers[name]} == helpers[name]
    assert helpers["async_check_internal_payment"]["async"] is True


def test_manifest_cross_process_deterministic_ascii_and_no_environment_token(tmp_path):
    env = {
        "PYTHONPATH": str(Path(xrocket_pay.__file__).resolve().parent.parent),
        "PYTHONUTF8": "1",
        "XROCKET_TOKEN": "synthetic-token-never-output",
    }
    def get():
        completed = subprocess.run(
            [sys.executable, "-B", "-m", "xrocket_pay", "manifest"], cwd=tmp_path,
            env=env, capture_output=True, timeout=15,
        )
        assert completed.returncode == 0, completed.stderr
        assert not completed.stderr
        return completed.stdout

    first, second = get(), get()
    assert first == second
    assert first.isascii() and b"synthetic-token-never-output" not in first
    assert b" at 0x" not in first
    assert json.loads(first)["sdk_version"] == xrocket_pay.__version__
