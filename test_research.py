import csv
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research_api import ResearchError, collect, plan_calls
from research_economics import cost_inputs, scenarios
from research_reports import write_outputs


class ResearchTest(unittest.TestCase):
    def setUp(self):
        self.catalog = {"endpoints": [{"id": name, "path": "/v1/amazon/" + name, "method": "GET",
                                      "marketplaces": markets, "limit": {"maximum": 20},
                                      "live": {"max_upstream_attempts": 1}}
                                     for name, markets in [("product", ["US", "BR"]), ("price-history", ["US", "BR"]),
                                                           ("rank-history", ["US", "BR"]), ("reverse-asin", ["US"]),
                                                           ("keyword-volume-history", ["US"]), ("search-results", ["US", "BR"])]]}
        self.asins = ["AAAAAAAAAA", "BBBBBBBBBB"]

    def test_plan_bounds_unsupported_market_and_limits(self):
        calls = plan_calls(self.catalog, self.asins, "BR", "a b", 365, "2026-01-01", "2026-02-01", "live")
        self.assertEqual(len(calls), 10)
        self.assertEqual(sum(call.max_attempts for call in calls), 7)
        self.assertEqual([call.endpoint for call in calls if not call.supported],
                         ["reverse-asin", "reverse-asin", "keyword-volume-history"])
        self.assertEqual(calls[0].params["limit"], 1)
        self.assertEqual(calls[1].params["limit"], 20)
        self.assertIn("startDate=2026-01-01", calls[1].source)
        self.assertIn("query=a+b", calls[-1].source)

    def test_stops_on_live_rate_limit_and_preserves_unknown_attempts(self):
        calls = plan_calls(self.catalog, self.asins, "US", None, 10, None, None, "live")
        attempts = []

        def fetch(url, headers):
            attempts.append(url)
            raise ResearchError("HTTP 429", 429)

        rows = collect(calls, "US", "live", {}, fetch)
        self.assertEqual(len(attempts), 1)
        self.assertEqual(rows[0]["status"], "failed")
        self.assertIsNone(rows[0]["upstream_attempts"])
        self.assertTrue(all(row["status"] == "not_attempted" and row["upstream_attempts"] == 0 for row in rows[1:]))

    def test_demo_rejects_live_rows_and_captures_failed_request(self):
        calls = plan_calls(self.catalog, self.asins[:1], "US", None, 10, None, None, "demo", keywords=False)
        data = {"provider": "keepa", "marketplace": "US", "mode": "live", "requestCount": 1, "rows": []}
        report = collect(calls, "US", "demo", {}, lambda url, headers: data)
        self.assertTrue(all(r["status"] == "failed" and not r["rows"] for r in report))

    def test_report_keeps_raw_rows_and_excludes_wrong_asins(self):
        plan = {"started_utc": "2026-11-27T00:00:00+00:00", "mode": "demo", "marketplace": "US",
                "asins": self.asins[:1], "start_date": None, "catalog_revision": "test", "max_attempts": 0}
        calls = plan_calls(self.catalog, self.asins[:1], "US", None, 10, None, None, "demo", keywords=False)
        payload = {"provider": "sample", "marketplace": "US", "mode": "demo", "requestCount": 0,
                   "rows": [{"asin": self.asins[0], "title": "=1+1", "price": 0}, {"asin": self.asins[1], "title": "Wrong"}]}
        rows = collect(calls, "US", "demo", {}, lambda url, headers: payload)
        with TemporaryDirectory() as name:
            out = Path(name)
            self.assertTrue(write_outputs(out, plan, rows, []))
            with (out / "products.csv").open() as f:
                product = list(csv.DictReader(f))
            self.assertEqual(len(product), 1)
            self.assertEqual(product[0]["title"], "'=1+1")
            self.assertEqual(product[0]["price"], "0")
            evidence = json.loads((out / "evidence.json").read_text())
            self.assertEqual(len(evidence["requests"][0]["rows"]), 2)
            self.assertIn("Synthetic demo", (out / "report.md").read_text())

    def test_economics_rounds_break_even_up_and_checks_currency(self):
        raw = json.loads(Path(__file__).with_name("example-costs.json").read_text(), parse_float=Decimal)
        rows = scenarios(cost_inputs(raw, "US"))
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0]["unit_contribution"], Decimal("8.49"))
        self.assertEqual(rows[0]["break_even_price"], Decimal("20.00"))
        self.assertEqual(rows[0]["target_price"], Decimal("26.16"))
        self.assertEqual(rows[-1]["break_even_price"], Decimal("23.53"))
        self.assertFalse(rows[-1]["meets_target"])
        with self.assertRaisesRegex(ValueError, "must use GBP"):
            cost_inputs(raw, "UK")


if __name__ == "__main__":
    unittest.main()
