"""Contract checks use synthetic data only / Только синтетические данные."""
from __future__ import annotations

import asyncio
import inspect
import json
import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from xrocket_pay._api import AsyncEndpoints, SyncEndpoints

# Independently pinned request expectations / Зафиксированные ожидания запросов.
CASES = json.loads(r'''[
  {
    "name": "health",
    "method": "GET",
    "path": "/health",
    "auth": false,
    "args": [],
    "kwargs": {},
    "params": null,
    "body": null
  },
  {
    "name": "get_app_info",
    "method": "GET",
    "path": "/api/v1/app-info",
    "auth": true,
    "args": [],
    "kwargs": {},
    "params": null,
    "body": null
  },
  {
    "name": "get_balances",
    "method": "GET",
    "path": "/api/v1/balances",
    "auth": true,
    "args": [],
    "kwargs": {},
    "params": null,
    "body": null
  },
  {
    "name": "create_invoice",
    "method": "POST",
    "path": "/api/v1/invoices",
    "auth": true,
    "args": [
      {
        "priceCurrency": "USD",
        "priceAmount": "1.25",
        "clientInvoiceId": "sdk-invoice"
      }
    ],
    "kwargs": {},
    "params": null,
    "body": {
      "priceCurrency": "USD",
      "priceAmount": "1.25",
      "clientInvoiceId": "sdk-invoice"
    }
  },
  {
    "name": "list_invoices",
    "method": "GET",
    "path": "/api/v1/invoices",
    "auth": true,
    "args": [],
    "kwargs": {
      "asset": "USDT",
      "fiat": "USD",
      "ids": [
        "asset1",
        "asset2"
      ],
      "status": "active",
      "cursor": "opaque-cursor",
      "limit": 20
    },
    "params": {
      "asset": "USDT",
      "fiat": "USD",
      "ids": [
        "asset1",
        "asset2"
      ],
      "status": "active",
      "cursor": "opaque-cursor",
      "limit": 20
    },
    "body": null
  },
  {
    "name": "get_invoice",
    "method": "GET",
    "path": "/api/v1/invoice",
    "auth": true,
    "args": [],
    "kwargs": {
      "invoice_id": "sdk-invoiceId",
      "client_invoice_id": "sdk-clientInvoiceId"
    },
    "params": {
      "invoiceId": "sdk-invoiceId",
      "clientInvoiceId": "sdk-clientInvoiceId"
    },
    "body": null
  },
  {
    "name": "delete_invoice",
    "method": "DELETE",
    "path": "/api/v1/invoice",
    "auth": true,
    "args": [],
    "kwargs": {
      "invoice_id": "sdk-invoiceId",
      "client_invoice_id": "sdk-clientInvoiceId"
    },
    "params": {
      "invoiceId": "sdk-invoiceId",
      "clientInvoiceId": "sdk-clientInvoiceId"
    },
    "body": null
  },
  {
    "name": "list_invoice_payments",
    "method": "GET",
    "path": "/api/v1/invoice/payments",
    "auth": true,
    "args": [],
    "kwargs": {
      "invoice_id": "sdk-invoiceId",
      "client_invoice_id": "sdk-clientInvoiceId",
      "cursor": "opaque-cursor",
      "limit": 20
    },
    "params": {
      "invoiceId": "sdk-invoiceId",
      "clientInvoiceId": "sdk-clientInvoiceId",
      "cursor": "opaque-cursor",
      "limit": 20
    },
    "body": null
  },
  {
    "name": "create_cheque",
    "method": "POST",
    "path": "/api/v1/cheques",
    "auth": true,
    "args": [
      {
        "asset": "USDT",
        "amount": "1.0",
        "clientChequeId": "sdk-cheque"
      }
    ],
    "kwargs": {},
    "params": null,
    "body": {
      "asset": "USDT",
      "amount": "1.0",
      "clientChequeId": "sdk-cheque"
    }
  },
  {
    "name": "list_cheques",
    "method": "GET",
    "path": "/api/v1/cheques",
    "auth": true,
    "args": [],
    "kwargs": {
      "from_date": "2026-01-01T00:00:00Z",
      "to_date": "2026-01-01T00:00:00Z",
      "target_type": "user_id",
      "target": "123",
      "state": "active",
      "cursor": "opaque-cursor",
      "limit": 20
    },
    "params": {
      "fromDate": "2026-01-01T00:00:00Z",
      "toDate": "2026-01-01T00:00:00Z",
      "targetType": "user_id",
      "target": "123",
      "state": "active",
      "cursor": "opaque-cursor",
      "limit": 20
    },
    "body": null
  },
  {
    "name": "update_cheque",
    "method": "PUT",
    "path": "/api/v1/cheques",
    "auth": true,
    "args": [
      {
        "description": "updated"
      }
    ],
    "kwargs": {
      "cheque_id": "sdk-chequeId",
      "client_cheque_id": "sdk-clientChequeId"
    },
    "params": {
      "chequeId": "sdk-chequeId",
      "clientChequeId": "sdk-clientChequeId"
    },
    "body": {
      "description": "updated"
    }
  },
  {
    "name": "delete_cheque",
    "method": "DELETE",
    "path": "/api/v1/cheques",
    "auth": true,
    "args": [],
    "kwargs": {
      "cheque_id": "sdk-chequeId",
      "client_cheque_id": "sdk-clientChequeId"
    },
    "params": {
      "chequeId": "sdk-chequeId",
      "clientChequeId": "sdk-clientChequeId"
    },
    "body": null
  },
  {
    "name": "get_cheque",
    "method": "GET",
    "path": "/api/v1/cheque",
    "auth": true,
    "args": [],
    "kwargs": {
      "cheque_id": "sdk-chequeId",
      "client_cheque_id": "sdk-clientChequeId"
    },
    "params": {
      "chequeId": "sdk-chequeId",
      "clientChequeId": "sdk-clientChequeId"
    },
    "body": null
  },
  {
    "name": "create_personal_cheque",
    "method": "POST",
    "path": "/api/v1/personal-cheques",
    "auth": true,
    "args": [
      {
        "asset": "USDT",
        "amount": "0.5",
        "targetType": "telegram_user_id",
        "target": "123",
        "clientChequeId": "sdk-personal"
      }
    ],
    "kwargs": {},
    "params": null,
    "body": {
      "asset": "USDT",
      "amount": "0.5",
      "targetType": "telegram_user_id",
      "target": "123",
      "clientChequeId": "sdk-personal"
    }
  },
  {
    "name": "list_personal_cheques",
    "method": "GET",
    "path": "/api/v1/personal-cheques",
    "auth": true,
    "args": [],
    "kwargs": {
      "from_date": "2026-01-01T00:00:00Z",
      "to_date": "2026-01-01T00:00:00Z",
      "target_type": "telegram_user_id",
      "target": "123",
      "state": "active",
      "cursor": "opaque-cursor",
      "limit": 20
    },
    "params": {
      "fromDate": "2026-01-01T00:00:00Z",
      "toDate": "2026-01-01T00:00:00Z",
      "targetType": "telegram_user_id",
      "target": "123",
      "state": "active",
      "cursor": "opaque-cursor",
      "limit": 20
    },
    "body": null
  },
  {
    "name": "update_personal_cheque",
    "method": "PUT",
    "path": "/api/v1/personal-cheques",
    "auth": true,
    "args": [
      {
        "description": "updated"
      }
    ],
    "kwargs": {
      "cheque_id": "sdk-chequeId",
      "client_cheque_id": "sdk-clientChequeId"
    },
    "params": {
      "chequeId": "sdk-chequeId",
      "clientChequeId": "sdk-clientChequeId"
    },
    "body": {
      "description": "updated"
    }
  },
  {
    "name": "delete_personal_cheque",
    "method": "DELETE",
    "path": "/api/v1/personal-cheques",
    "auth": true,
    "args": [],
    "kwargs": {
      "cheque_id": "sdk-chequeId",
      "client_cheque_id": "sdk-clientChequeId"
    },
    "params": {
      "chequeId": "sdk-chequeId",
      "clientChequeId": "sdk-clientChequeId"
    },
    "body": null
  },
  {
    "name": "get_personal_cheque",
    "method": "GET",
    "path": "/api/v1/personal-cheque",
    "auth": true,
    "args": [],
    "kwargs": {
      "cheque_id": "sdk-chequeId",
      "client_cheque_id": "sdk-clientChequeId"
    },
    "params": {
      "chequeId": "sdk-chequeId",
      "clientChequeId": "sdk-clientChequeId"
    },
    "body": null
  },
  {
    "name": "create_multi_cheque",
    "method": "POST",
    "path": "/api/v1/multi-cheques",
    "auth": true,
    "args": [
      {
        "asset": "USDT",
        "amountPerUser": "0.5",
        "users": 2,
        "clientChequeId": "sdk-multi"
      }
    ],
    "kwargs": {},
    "params": null,
    "body": {
      "asset": "USDT",
      "amountPerUser": "0.5",
      "users": 2,
      "clientChequeId": "sdk-multi"
    }
  },
  {
    "name": "list_multi_cheques",
    "method": "GET",
    "path": "/api/v1/multi-cheques",
    "auth": true,
    "args": [],
    "kwargs": {
      "from_date": "2026-01-01T00:00:00Z",
      "to_date": "2026-01-01T00:00:00Z",
      "state": "active",
      "cursor": "opaque-cursor",
      "limit": 20
    },
    "params": {
      "fromDate": "2026-01-01T00:00:00Z",
      "toDate": "2026-01-01T00:00:00Z",
      "state": "active",
      "cursor": "opaque-cursor",
      "limit": 20
    },
    "body": null
  },
  {
    "name": "update_multi_cheque",
    "method": "PUT",
    "path": "/api/v1/multi-cheques",
    "auth": true,
    "args": [
      {
        "description": "updated"
      }
    ],
    "kwargs": {
      "cheque_id": "sdk-chequeId",
      "client_cheque_id": "sdk-clientChequeId"
    },
    "params": {
      "chequeId": "sdk-chequeId",
      "clientChequeId": "sdk-clientChequeId"
    },
    "body": {
      "description": "updated"
    }
  },
  {
    "name": "delete_multi_cheque",
    "method": "DELETE",
    "path": "/api/v1/multi-cheques",
    "auth": true,
    "args": [],
    "kwargs": {
      "cheque_id": "sdk-chequeId",
      "client_cheque_id": "sdk-clientChequeId"
    },
    "params": {
      "chequeId": "sdk-chequeId",
      "clientChequeId": "sdk-clientChequeId"
    },
    "body": null
  },
  {
    "name": "get_multi_cheque",
    "method": "GET",
    "path": "/api/v1/multi-cheque",
    "auth": true,
    "args": [],
    "kwargs": {
      "cheque_id": "sdk-chequeId",
      "client_cheque_id": "sdk-clientChequeId"
    },
    "params": {
      "chequeId": "sdk-chequeId",
      "clientChequeId": "sdk-clientChequeId"
    },
    "body": null
  },
  {
    "name": "create_payout",
    "method": "POST",
    "path": "/api/v1/payouts",
    "auth": true,
    "args": [
      {
        "asset": "USDT",
        "amount": "0.1",
        "target": "123",
        "targetType": "telegram_user_id",
        "clientPayoutId": "sdk-payout"
      }
    ],
    "kwargs": {},
    "params": null,
    "body": {
      "asset": "USDT",
      "amount": "0.1",
      "target": "123",
      "targetType": "telegram_user_id",
      "clientPayoutId": "sdk-payout"
    }
  },
  {
    "name": "list_payouts",
    "method": "GET",
    "path": "/api/v1/payouts",
    "auth": true,
    "args": [],
    "kwargs": {
      "from_date": "2026-01-01T00:00:00Z",
      "to_date": "2026-01-01T00:00:00Z",
      "cursor": "opaque-cursor",
      "limit": 20
    },
    "params": {
      "fromDate": "2026-01-01T00:00:00Z",
      "toDate": "2026-01-01T00:00:00Z",
      "cursor": "opaque-cursor",
      "limit": 20
    },
    "body": null
  },
  {
    "name": "get_payout",
    "method": "GET",
    "path": "/api/v1/payout",
    "auth": true,
    "args": [],
    "kwargs": {
      "payout_id": "sdk-payoutId",
      "client_payout_id": "sdk-clientPayoutId"
    },
    "params": {
      "payoutId": "sdk-payoutId",
      "clientPayoutId": "sdk-clientPayoutId"
    },
    "body": null
  },
  {
    "name": "create_withdrawal",
    "method": "POST",
    "path": "/api/v1/withdrawals",
    "auth": true,
    "args": [
      {
        "clientWithdrawalId": "sdk-withdrawal",
        "network": "TON",
        "address": "fake-test-address",
        "asset": "USDT",
        "amount": "0.1"
      }
    ],
    "kwargs": {},
    "params": null,
    "body": {
      "clientWithdrawalId": "sdk-withdrawal",
      "network": "TON",
      "address": "fake-test-address",
      "asset": "USDT",
      "amount": "0.1"
    }
  },
  {
    "name": "list_withdrawals",
    "method": "GET",
    "path": "/api/v1/withdrawals",
    "auth": true,
    "args": [],
    "kwargs": {
      "from_date": "2026-01-01T00:00:00Z",
      "to_date": "2026-01-01T00:00:00Z",
      "status": "CREATED",
      "cursor": "opaque-cursor",
      "limit": 20
    },
    "params": {
      "fromDate": "2026-01-01T00:00:00Z",
      "toDate": "2026-01-01T00:00:00Z",
      "status": "CREATED",
      "cursor": "opaque-cursor",
      "limit": 20
    },
    "body": null
  },
  {
    "name": "get_withdrawal",
    "method": "GET",
    "path": "/api/v1/withdrawal",
    "auth": true,
    "args": [],
    "kwargs": {
      "withdrawal_id": "sdk-withdrawalId",
      "client_withdrawal_id": "sdk-clientWithdrawalId"
    },
    "params": {
      "withdrawalId": "sdk-withdrawalId",
      "clientWithdrawalId": "sdk-clientWithdrawalId"
    },
    "body": null
  },
  {
    "name": "get_withdrawal_quotas",
    "method": "GET",
    "path": "/api/v1/withdrawal-quotas",
    "auth": true,
    "args": [],
    "kwargs": {
      "network": "TON",
      "asset": "USDT"
    },
    "params": {
      "network": "TON",
      "asset": "USDT"
    },
    "body": null
  },
  {
    "name": "create_withdrawal_link",
    "method": "POST",
    "path": "/api/v1/withdrawal-link",
    "auth": true,
    "args": [
      {
        "network": "TON",
        "address": "fake-test-address",
        "asset": "USDT",
        "amount": "0.1"
      }
    ],
    "kwargs": {},
    "params": null,
    "body": {
      "network": "TON",
      "address": "fake-test-address",
      "asset": "USDT",
      "amount": "0.1"
    }
  },
  {
    "name": "create_mass_payouts",
    "method": "POST",
    "path": "/api/v1/mass-payouts",
    "auth": true,
    "args": [
      {
        "asset": "USDT",
        "payouts": [
          {
            "amount": "0.1",
            "target": "123",
            "targetType": "telegram_user_id",
            "clientPayoutId": "sdk-mass-1"
          }
        ]
      }
    ],
    "kwargs": {},
    "params": null,
    "body": {
      "asset": "USDT",
      "payouts": [
        {
          "amount": "0.1",
          "target": "123",
          "targetType": "telegram_user_id",
          "clientPayoutId": "sdk-mass-1"
        }
      ]
    }
  },
  {
    "name": "list_currencies",
    "method": "GET",
    "path": "/api/v1/currencies",
    "auth": false,
    "args": [],
    "kwargs": {
      "kind": "crypto"
    },
    "params": {
      "kind": "crypto"
    },
    "body": null
  },
  {
    "name": "get_rates",
    "method": "GET",
    "path": "/api/v1/rates",
    "auth": false,
    "args": [],
    "kwargs": {
      "base": "USD",
      "assets": [
        "asset1",
        "asset2"
      ]
    },
    "params": {
      "base": "USD",
      "assets": [
        "asset1",
        "asset2"
      ]
    },
    "body": null
  },
  {
    "name": "create_invoice_payment_address",
    "method": "POST",
    "path": "/api/v1/invoices/payments/address",
    "auth": true,
    "args": [
      {
        "payNetwork": "TON"
      }
    ],
    "kwargs": {
      "invoice_id": "sdk-invoiceId",
      "client_invoice_id": "sdk-clientInvoiceId"
    },
    "params": {
      "invoiceId": "sdk-invoiceId",
      "clientInvoiceId": "sdk-clientInvoiceId"
    },
    "body": {
      "payNetwork": "TON"
    }
  },
  {
    "name": "create_swap",
    "method": "POST",
    "path": "/api/v1/swap",
    "auth": true,
    "args": [
      {
        "fromAsset": "USDT",
        "toAsset": "GRAM",
        "amount": "1",
        "clientOrderId": "sdk-swap"
      }
    ],
    "kwargs": {},
    "params": null,
    "body": {
      "fromAsset": "USDT",
      "toAsset": "GRAM",
      "amount": "1",
      "clientOrderId": "sdk-swap"
    }
  },
  {
    "name": "estimate_swap",
    "method": "POST",
    "path": "/api/v1/swap/estimate",
    "auth": true,
    "args": [
      {
        "fromAsset": "USDT",
        "toAsset": "GRAM",
        "receiveAmount": "1"
      }
    ],
    "kwargs": {},
    "params": null,
    "body": {
      "fromAsset": "USDT",
      "toAsset": "GRAM",
      "receiveAmount": "1"
    }
  },
  {
    "name": "list_swaps",
    "method": "GET",
    "path": "/api/v1/swaps",
    "auth": true,
    "args": [],
    "kwargs": {
      "cursor": "opaque-cursor",
      "limit": 20
    },
    "params": {
      "cursor": "opaque-cursor",
      "limit": 20
    },
    "body": null
  },
  {
    "name": "get_swap_assets_in",
    "method": "GET",
    "path": "/api/v1/swap/assets-in",
    "auth": true,
    "args": [],
    "kwargs": {
      "asset_out": "GRAM"
    },
    "params": {
      "assetOut": "GRAM"
    },
    "body": null
  },
  {
    "name": "get_swap_assets_out",
    "method": "GET",
    "path": "/api/v1/swap/assets-out",
    "auth": true,
    "args": [],
    "kwargs": {
      "asset_in": "USDT"
    },
    "params": {
      "assetIn": "USDT"
    },
    "body": null
  },
  {
    "name": "get_swap_params",
    "method": "GET",
    "path": "/api/v1/swap/params",
    "auth": true,
    "args": [],
    "kwargs": {
      "asset_in": "USDT",
      "asset_out": "GRAM"
    },
    "params": {
      "assetIn": "USDT",
      "assetOut": "GRAM"
    },
    "body": null
  },
  {
    "name": "get_swap",
    "method": "GET",
    "path": "/api/v1/swap/sdk-test-id",
    "auth": true,
    "args": [
      "sdk-test-id"
    ],
    "kwargs": {},
    "params": null,
    "body": null
  }
]''')
RESPONSE = {"opaque_future_field": ["preserved"]}


class SyncRecorder(SyncEndpoints):
    def __init__(self):
        self.calls = []

    def _request(self, method, path, *, params=None, json=None, auth=True):
        self.calls.append((method, path, params, json, auth))
        return RESPONSE


class AsyncRecorder(AsyncEndpoints):
    def __init__(self):
        self.calls = []

    async def _request(self, method, path, *, params=None, json=None, auth=True):
        self.calls.append((method, path, params, json, auth))
        return RESPONSE


class EndpointContractTests(unittest.TestCase):
    def test_exact_42_operations_and_signatures(self):
        names = {case["name"] for case in CASES}
        self.assertEqual(len(names), 42)
        self.assertEqual(len({(x["method"], x["path"]) for x in CASES}), 42)
        for cls in (SyncEndpoints, AsyncEndpoints):
            public = {key for key, value in vars(cls).items()
                      if not key.startswith("_") and callable(value)}
            self.assertEqual(public, names)
        for case in CASES:
            name = case["name"]
            self.assertEqual(inspect.signature(getattr(SyncEndpoints, name)),
                             inspect.signature(getattr(AsyncEndpoints, name)))
            self.assertFalse(inspect.iscoroutinefunction(getattr(SyncEndpoints, name)))
            self.assertTrue(inspect.iscoroutinefunction(getattr(AsyncEndpoints, name)))

    def test_sync_and_async_all_methods_preserve_contract(self):
        for case in CASES:
            with self.subTest(case=case["name"]):
                expected = (case["method"], case["path"],
                            case["params"], case["body"], case["auth"])
                sync = SyncRecorder()
                result = getattr(sync, case["name"])(*case["args"], **case["kwargs"])
                self.assertIs(result, RESPONSE)
                self.assertEqual(sync.calls, [expected])
                async_client = AsyncRecorder()
                result = asyncio.run(getattr(async_client, case["name"])(
                    *case["args"], **case["kwargs"]))
                self.assertIs(result, RESPONSE)
                self.assertEqual(async_client.calls, [expected])

    def test_manifest_matches_pinned_operations(self):
        manifest_path = (Path(__file__).resolve().parents[1]
                         / "src" / "xrocket_pay" / "endpoint_manifest.json")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["version"], "1.0.0")
        self.assertEqual(manifest["method_count"], 42)
        self.assertEqual(manifest["path_count"], 29)
        expected = {(x["name"], x["method"],
                     x["path"].replace("sdk-test-id", "{id}"),
                     x["auth"]) for x in CASES}
        actual = {(x["name"], x["method"], x["path"], x["auth"])
                  for x in manifest["operations"]}
        self.assertEqual(expected, actual)

    def test_public_type_references_resolve(self):
        from typing import get_type_hints, is_typeddict
        from xrocket_pay import types
        schemas = [klass for klass in vars(types).values() if is_typeddict(klass)]
        self.assertEqual(len(schemas), 86)  # OpenAPI 85 + tolerant health response
        for schema in schemas:
            with self.subTest(schema=schema.__name__):
                self.assertIsInstance(get_type_hints(schema, include_extras=True), dict)
        for case in CASES:
            for cls in (SyncEndpoints, AsyncEndpoints):
                with self.subTest(name=case["name"], cls=cls.__name__):
                    self.assertIn("return", get_type_hints(getattr(cls, case["name"])))

    def test_omitted_query_options_not_serialized(self):
        c = SyncRecorder()
        c.list_invoices(cursor="abc")
        self.assertEqual(c.calls[0][2], {"cursor": "abc"})
        c.get_rates()
        self.assertIn(c.calls[1][2], (None, {}))
        self.assertFalse(c.calls[1][4])

    def test_identifier_required_for_resource_lookup(self):
        c = SyncRecorder()
        for name in ("get_invoice", "delete_invoice", "list_invoice_payments",
                     "get_cheque", "delete_cheque", "get_personal_cheque",
                     "delete_personal_cheque", "get_multi_cheque",
                     "delete_multi_cheque", "get_payout", "get_withdrawal"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                getattr(c, name)()
        self.assertEqual(c.calls, [])
        c.get_invoice(client_invoice_id="client-1")
        self.assertEqual(c.calls[0][2], {"clientInvoiceId": "client-1"})

    def test_decimal_body_preserves_precision_without_mutation(self):
        c = SyncRecorder()
        body = {"asset": "USDT", "amount": Decimal("0.100000000000000001"),
                "target": "123", "targetType": "telegram_user_id"}
        c.create_payout(body)
        self.assertEqual(c.calls[0][3]["amount"], "0.100000000000000001")
        self.assertIsInstance(body["amount"], Decimal)
        with self.assertRaises((ValueError, TypeError)):
            c.create_payout({**body, "amount": Decimal("NaN")})
        with self.assertRaises((ValueError, TypeError)):
            c.create_payout({**body, "amount": 0.1})
        self.assertEqual(len(c.calls), 1)

    def test_arbitrary_callback_payload_is_not_monetary_validation(self):
        c = SyncRecorder()
        arbitrary = {"amount": 1.5, "receiveAmount": True}
        body = {"priceCurrency": "USD", "priceAmount": Decimal("1.2"),
                "data": arbitrary, "callback": {"payload": arbitrary}}
        c.create_invoice(body)
        self.assertEqual(c.calls[0][3]["data"], arbitrary)
        self.assertEqual(c.calls[0][3]["callback"]["payload"], arbitrary)
        self.assertEqual(c.calls[0][3]["priceAmount"], "1.2")

    def test_swap_amount_exclusive(self):
        c = SyncRecorder()
        body = {"fromAsset": "USDT", "toAsset": "GRAM", "clientOrderId": "test"}
        for update in ({}, {"amount": "1", "receiveAmount": "2"}):
            with self.assertRaises(ValueError):
                c.create_swap({**body, **update})
        self.assertEqual(c.calls, [])

    def test_exact_monetary_input_and_bounded_fixed_point_format(self):
        c = SyncRecorder()
        body = {"asset": "USDT", "target": "123", "targetType": "telegram_user_id"}
        # Large exponent inputs are deliberately modest in the RED test so the
        # regression demonstrates the problem without allocating huge buffers.
        for value in (1, 0, False, 0.1, Decimal("1e100000"),
                      Decimal("0e-100000"), Decimal("-1e8191"),
                      Decimal("1e-8191")):
            with self.subTest(value=repr(value)), self.assertRaises((ValueError, TypeError)):
                c.create_payout({**body, "amount": value})
        self.assertEqual(c.calls, [])
        for value, expected in ((Decimal("0e100000"), "0"),
                                (Decimal("-0e100000"), "-0"),
                                (Decimal("1e8191"), "1" + "0" * 8191),
                                (Decimal("1e-8190"), "0." + "0" * 8189 + "1"),
                                ("1.200", "1.200")):
            with self.subTest(value=repr(value)):
                c.create_payout({**body, "amount": value})
                self.assertEqual(c.calls[-1][3]["amount"], expected)
        with self.assertRaises((ValueError, TypeError)):
            c.create_mass_payouts({"asset": "USDT", "payouts": [
                {"amount": 1, "target": "123", "targetType": "telegram_user_id"}
            ]})
        with self.assertRaises(ValueError):
            c.create_invoice({"priceCurrency": "USD", "priceAmount": "1",
                              "data": {"number": Decimal("1e100000")}})

    def test_strict_decimal_notation_sync_and_async(self):
        bad = ("", "NaN", "nan", "Inf", "Infinity", "not a number", " 1", "1 ",
               "\t1", "1e2", "1E-2", "+1", "-0.1", "1_000", "1,23", "１.２",
               "1.2.3", Decimal("-0.001"))
        valid = ("0", "0.00", "00001.2300", "1.000000000000000001",
                 Decimal("1.234567890123456789"), Decimal("0"), "-0.000")
        body = {"asset": "USDT", "target": "123", "targetType": "telegram_user_id"}
        c = SyncRecorder()
        for value in bad:
            with self.subTest(value=repr(value)), self.assertRaises((ValueError, TypeError)):
                c.create_payout({**body, "amount": value})
        self.assertEqual(len(c.calls), 0)
        for value in valid:
            c.create_payout({**body, "amount": value})
            expected = format(value, "f") if isinstance(value, Decimal) else value
            self.assertEqual(c.calls[-1][3]["amount"], expected)

        async def run():
            c = AsyncRecorder()
            for value in bad:
                with self.subTest(value=repr(value)), self.assertRaises((ValueError, TypeError)):
                    await c.create_payout({**body, "amount": value})
            self.assertEqual(len(c.calls), 0)
            for value in valid:
                await c.create_payout({**body, "amount": value})
                expected = format(value, "f") if isinstance(value, Decimal) else value
                self.assertEqual(c.calls[-1][3]["amount"], expected)
            with self.assertRaises(ValueError):
                await c.create_mass_payouts({"asset": "USDT", "payouts": [
                    {"amount": "NaN", "target": "123", "targetType": "telegram_user_id"}
                ]})
        asyncio.run(run())

    def test_cyclic_metadata_rejected_but_shared_metadata_allowed(self):
        cycle = {"arbitrary": 1.5}
        cycle["cycle"] = cycle
        c = SyncRecorder()
        with self.assertRaisesRegex(ValueError, "cyclic"):
            c.create_invoice({"priceCurrency": "USD", "priceAmount": "1", "data": cycle})
        cycle_list = []
        cycle_list.append(cycle_list)
        with self.assertRaisesRegex(ValueError, "cyclic"):
            c.create_invoice({"priceCurrency": "USD", "priceAmount": "1", "data": {"items": cycle_list}})
        self.assertEqual(c.calls, [])
        shared = {"amount": "NaN", "float_number": 1.5, "decimal_number": Decimal("-0.12")}
        c.create_invoice({"priceCurrency": "USD", "priceAmount": "1", "data": {"left": shared, "right": shared}})
        expected = {"amount": "NaN", "float_number": 1.5, "decimal_number": "-0.12"}
        self.assertEqual(c.calls[-1][3]["data"], {"left": expected, "right": expected})

        async def run():
            c = AsyncRecorder()
            with self.assertRaisesRegex(ValueError, "cyclic"):
                await c.create_invoice({"priceCurrency": "USD", "priceAmount": "1", "data": cycle})
            self.assertEqual(c.calls, [])
        asyncio.run(run())

    def test_invoice_transaction_finalized_at_nullable(self):
        from typing import get_type_hints
        from xrocket_pay.types import InvoicePaymentDto, InvoiceInternalTransactionDto, InvoiceBlockchainTransactionDto
        for schema in (InvoicePaymentDto, InvoiceInternalTransactionDto, InvoiceBlockchainTransactionDto):
            with self.subTest(schema=schema.__name__):
                self.assertEqual(get_type_hints(schema)["finalizedAt"], str | None)
                self.assertNotIn("finalizedAt", schema.__required_keys__)

    def test_invoice_fixed_open_and_currency_constraints_sync_async(self):
        base = {"priceCurrency": "USDT"}
        bad = ({}, {"priceAmount": "1", "minPayment": "0.5"},
               {"priceAmount": "1", "payCurrencies": []},
               {"priceAmount": "1", "payCurrencies": ["BTC"]},
               {"priceAmount": "1", "payCurrencies": ["USDT", "BTC"]},
               {"priceAmount": "1", "payCurrencies": "USDT"},
               {"priceAmount": "1", "numPayments": 0},
               {"priceAmount": "1", "numPayments": 1_000_001},
               {"priceAmount": "1", "numPayments": True},
               {"priceAmount": "1", "numPayments": 1.5})
        valid = (
            {**base, "priceAmount": "1", "numPayments": 1},
            {**base, "minPayment": "0.5", "numPayments": 1_000_000},
            {**base, "priceAmount": "1", "payCurrencies": ["USDT"]},
            {"priceCurrency": "RUB", "payoutCurrency": "USDT", "priceAmount": "100"},
            {"priceCurrency": "rub", "payoutCurrency": "USDT",
             "minPayment": "100", "payCurrencies": ["RUB"]},
        )
        c = SyncRecorder()
        for fields in bad:
            with self.subTest(fields=fields), self.assertRaises((ValueError, TypeError)):
                c.create_invoice({**base, **fields})
        self.assertEqual(len(c.calls), 0)
        for payload in valid:
            c.create_invoice(payload)
            self.assertEqual(c.calls[-1][3], payload)

        async def run():
            c = AsyncRecorder()
            for fields in bad:
                with self.subTest(fields=fields), self.assertRaises((ValueError, TypeError)):
                    await c.create_invoice({**base, **fields})
            self.assertEqual(len(c.calls), 0)
            for payload in valid:
                await c.create_invoice(payload)
                self.assertEqual(c.calls[-1][3], payload)
        asyncio.run(run())

    def test_no_path_traversal(self):
        c = SyncRecorder()
        for value in ("", ".", "..", "x/y", "x\\y", "x%2Fy", "x?y", "x#y",
                      "a b", "проба", "https://example.invalid"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "resource identifier"):
                c.get_swap(value)
        self.assertEqual(c.calls, [])

    def test_integrated_swap_path_sync_and_async(self):
        import httpx
        from xrocket_pay import XRocketPay, AsyncXRocketPay

        calls = []
        def handler(request):
            calls.append(request)
            return httpx.Response(200, json={"id": request.url.path.rsplit("/", 1)[-1]})

        # Every request uses an in-memory MockTransport; no actual API access.
        valid_ids = ("123456789", "123e4567-e89b-12d3-a456-426614174000")
        invalid_ids = ("a/b", "a%2fb", "..", "a?b", "a#b", "a\\b")
        with XRocketPay("synthetic-token", transport=httpx.MockTransport(handler)) as client:
            for item in valid_ids:
                self.assertEqual(client.get_swap(item), {"id": item})
            for item in invalid_ids:
                with self.assertRaisesRegex(ValueError, "resource identifier"):
                    client.get_swap(item)

        async def run():
            async with AsyncXRocketPay("synthetic-token",
                                       transport=httpx.MockTransport(handler)) as client:
                for item in valid_ids:
                    self.assertEqual(await client.get_swap(item), {"id": item})
                for item in invalid_ids:
                    with self.assertRaisesRegex(ValueError, "resource identifier"):
                        await client.get_swap(item)

        asyncio.run(run())
        self.assertEqual([r.url.path for r in calls],
                         [f"/api/v1/swap/{x}" for x in valid_ids] * 2)


if __name__ == "__main__":
    unittest.main()
