import unittest
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
from copy import deepcopy
from xrocket_api_watch import snapshot, changes, drift_id, report, matching_issue, notify

def spec():
    return {
        "openapi": "3.0.0", "info": {"version": "1.0.0"},
        "paths": {"/health": {"get": {"description": "Original", "responses": {"200": {"description": "OK"}}}}},
        "components": {"schemas": {"Example": {"type": "object", "required": ["a", "description"],
            "properties": {"a": {"type": "string"}, "description": {"type": "string"}}}}},
    }

class WatchTests(unittest.TestCase):
    def test_pure_doc_changes_and_required_order_ignored(self):
        a = spec()
        b = deepcopy(a)
        b["paths"]["/health"]["get"]["description"] = "Updated description"
        b["components"]["schemas"]["Example"]["required"].reverse()
        self.assertEqual(snapshot(a), snapshot(b))

    def test_method_and_schema_property_changes(self):
        a = spec()
        b = deepcopy(a)
        b["paths"]["/health"]["post"] = {"responses": {"200": {}}}
        b["components"]["schemas"]["Example"]["properties"]["description"]["type"] = "integer"
        delta = changes(snapshot(a), snapshot(b))
        self.assertIn("operation POST /health", delta["added"])
        self.assertIn("component schemas/Example", delta["changed"])
        self.assertIn("property schemas/Example/description", delta["changed"])

    def test_removal_of_response(self):
        a = spec()
        b = deepcopy(a)
        b["paths"]["/health"]["get"]["responses"]["400"] = {}
        self.assertIn("operation GET /health", changes(snapshot(b), snapshot(a))["changed"])

    def test_invalid_fetch_not_considered_drift(self):
        for bad in ({}, {"openapi":"3.0.0","paths":{}}, {"openapi":"3.0.0","paths":{"/health":{}}}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                snapshot(bad)

    def test_fingerprint_changes_with_actual_snapshot(self):
        a = snapshot(spec())
        b = deepcopy(a)
        b["operation GET /health"] = "a" * 64
        self.assertNotEqual(drift_id({"production": a}), drift_id({"production": b}))
        self.assertEqual(drift_id({"production": a}), drift_id({"production": dict(reversed(list(a.items())))}))

    def test_no_drift_no_report(self):
        a = {"production": snapshot(spec()), "testnet": snapshot(spec())}
        self.assertEqual(report(a, a), "")

    def test_untrusted_markup_not_emitted(self):
        a = {"production": {}, "testnet": {}}
        b = {"production": {"@everyone\n```<script>": "a" * 64}, "testnet": {}}
        result = report(a,b)
        self.assertNotIn("@everyone", result)
        self.assertNotIn("<script>", result)
        self.assertIn("production", result)

    def test_exact_issue_match_even_if_closed(self):
        title = "xRocket API drift abc"
        self.assertTrue(matching_issue([{"title":title,"state":"closed","user":{"login":"github-actions[bot]"}}],title))
        self.assertFalse(matching_issue([{"title":title,"user":{"login":"not-the-bot"}}],title))

    def test_notify_creates_only_when_new(self):
        title="xRocket API drift " + "1"*20
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"report.json"
            p.write_text(json.dumps({"title":title,"body":"Details"}))
            with patch("xrocket_api_watch.subprocess.check_output", return_value="[]"), patch("xrocket_api_watch.subprocess.run") as run:
                notify(p)
                run.assert_called_once_with(["gh","issue","create","--title",title,"--body","Details"],check=True)
            with patch("xrocket_api_watch.subprocess.check_output", return_value=json.dumps([{"title":title,"user":{"login":"github-actions[bot]"}}])), patch("xrocket_api_watch.subprocess.run") as run:
                notify(p)
                run.assert_not_called()

if __name__ == "__main__":
    unittest.main()
