"""Independent corruption tests against tiny temporary source copies."""

import csv
import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/discover_data.py"
SPEC = importlib.util.spec_from_file_location("discover_data", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
discovery = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(discovery)


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.rows = {
            "securities.csv": [
                [
                    "S1",
                    "SYN1",
                    "Synthetic fund",
                    "ETF",
                    "Equity",
                    "USD",
                    "2026-11-19",
                    "SIMULATED",
                    "True",
                ]
            ],
            "security_identifiers.csv": [["S1", "SYNTHETIC", "SYMBOL", "SYN1", "2026-11-19", ""]],
            "daily_prices.csv": [
                ["S1", "2026-11-19", "100", "100", "100", "100", "1000", "USD", "SYNTHETIC"],
                ["S1", "2026-11-20", "100", "100", "100", "100", "1000", "USD", "SYNTHETIC"],
            ],
            "daily_total_returns.csv": [
                ["S1", "2026-11-19", "", "100", "synthetic_total_return_v1"],
                ["S1", "2026-11-20", "0.01", "101", "synthetic_total_return_v1"],
            ],
            "corporate_actions.csv": [["S1", "2026-11-20", "CASH_DISTRIBUTION", "1", "USD", "1"]],
            "fundamentals_monthly.csv": [
                ["S1", "2026-10-31", "0.001", "100000", "Equity", "1.5", "3"]
            ],
            "fund_holdings_sample.csv": [["S1", "2026-10-30", "SYNHOLD1", "1"]],
            "model_portfolios.csv": [["MODEL1", "S1", "1"]],
            "risk_free_daily.csv": [
                ["2026-11-19", "0.02", "SYNTHETIC"],
                ["2026-11-20", "0.02", "SYNTHETIC"],
            ],
        }

    def report(self):
        for name, rows in self.rows.items():
            with (self.root / name).open("w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(discovery.SCHEMAS[name].split())
                writer.writerows(rows)
        return discovery.discover(self.root)

    def codes(self):
        return {finding["code"] for finding in self.report()["findings"]}

    def test_exact_distribution_reconciliation_and_immutable_sources(self):
        report = self.report()
        hashes = {path.name: discovery.digest(path) for path in self.root.iterdir()}
        self.assertEqual(report["error_count"], 0)
        self.assertEqual(report["reconciliation"]["compared_return_observations"], 1)
        self.assertEqual(report["reconciliation"]["maximum_return_absolute_error"], "0")
        self.assertEqual(discovery.discover(self.root), report)
        self.assertEqual(
            {path.name: discovery.digest(path) for path in self.root.iterdir()}, hashes
        )

    def test_duplicate_price_is_rejected(self):
        self.rows["daily_prices.csv"].append(self.rows["daily_prices.csv"][0].copy())
        self.assertIn("duplicate_key", self.codes())

    def test_nonfinite_price_is_rejected(self):
        self.rows["daily_prices.csv"][1][5] = "NaN"
        self.assertIn("nonfinite_or_invalid_number", self.codes())

    def test_negative_price_is_rejected(self):
        self.rows["daily_prices.csv"][1][5] = "-1"
        self.assertIn("invalid_ohlc", self.codes())

    def test_corrupt_distribution_fails_financial_reconciliation(self):
        self.rows["corporate_actions.csv"][0][3] = "2"
        self.assertIn("return_reconciliation", self.codes())

    def test_corrupt_wealth_index_is_rejected(self):
        self.rows["daily_total_returns.csv"][1][3] = "102"
        self.assertIn("index_reconciliation", self.codes())

    def test_missing_return_row_is_rejected(self):
        self.rows["daily_total_returns.csv"].pop()
        self.assertIn("missing_return_observation", self.codes())

    def test_non_initial_blank_return_is_rejected(self):
        self.rows["daily_total_returns.csv"][1][2] = ""
        self.assertIn("unexpected_blank_return", self.codes())

    def test_calendar_gap_is_rejected(self):
        self.rows["daily_prices.csv"].pop()
        # Another security/date must anchor the missing expected date, as real data does.
        self.rows["securities.csv"].append(
            ["S2", "SYN2", "Synthetic 2", "ETF", "Equity", "USD", "2026-11-19", "SIMULATED", "True"]
        )
        self.rows["daily_prices.csv"].append(
            ["S2", "2026-11-20", "100", "100", "100", "100", "1000", "USD", "SYNTHETIC"]
        )
        self.assertIn("calendar_gap_or_nonweekday", self.codes())

    def test_missing_required_field_is_rejected(self):
        self.rows["securities.csv"][0][2] = ""
        self.assertIn("missing_value", self.codes())

    def test_unknown_security_is_rejected(self):
        self.rows["corporate_actions.csv"][0][0] = "UNKNOWN"
        self.assertIn("unknown_security", self.codes())

    def test_unsupported_split_is_rejected(self):
        self.rows["corporate_actions.csv"][0][5] = "2"
        self.assertIn("unsupported_action", self.codes())

    def test_model_weights_require_exact_one(self):
        self.rows["model_portfolios.csv"][0][2] = "0.9999999999"
        self.assertIn("weight_sum", self.codes())

    def test_real_data_provenance_cannot_enter_synthetic_package(self):
        self.rows["securities.csv"][0][8] = "False"
        self.assertIn("not_classified_synthetic", self.codes())

    def test_currency_is_checked(self):
        self.rows["daily_prices.csv"][0][7] = "XYZ"
        self.assertIn("unsupported_currency", self.codes())

    def test_invalid_date_is_reported(self):
        self.rows["fundamentals_monthly.csv"][0][1] = "2026-13-01"
        self.assertIn("invalid_date", self.codes())

    def test_short_csv_row_is_reported_without_crashing(self):
        self.rows["corporate_actions.csv"][0].pop()
        self.assertIn("malformed_row", self.codes())

    def test_extra_csv_field_is_reported_without_crashing(self):
        self.rows["daily_prices.csv"][0].append("unexpected")
        self.assertIn("malformed_row", self.codes())

    def test_empty_required_dataset_is_rejected(self):
        self.rows["model_portfolios.csv"] = []
        self.assertIn("empty_dataset", self.codes())

    def test_rate_fraction_beyond_storage_scale_is_rejected(self):
        self.rows["fundamentals_monthly.csv"][0][2] = "0.123456789012345"
        self.assertIn("unrepresentable_numeric", self.codes())

    def test_money_integer_digits_beyond_storage_precision_are_rejected(self):
        self.rows["fundamentals_monthly.csv"][0][3] = "123456789012345678901"
        self.assertIn("unrepresentable_numeric", self.codes())

    def test_exact_values_with_trailing_zeros_are_accepted(self):
        self.rows["fundamentals_monthly.csv"][0][2] = "0.001000000000000000000000000"
        self.rows["fundamentals_monthly.csv"][0][3] = "100000.0000000000000000000000"
        self.rows["daily_prices.csv"][0][6] = "1000.00000000000000000000000"
        self.assertEqual(self.report()["error_count"], 0)


if __name__ == "__main__":
    unittest.main()
