"""Deep explicit unit, mutation/tamper-detection, and CLI tests for Part 1."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SUBMISSION_ROOT = Path(__file__).resolve().parents[1]
CLEAN_CLI = SUBMISSION_ROOT / "src" / "clean_orders.py"

if str(SUBMISSION_ROOT) not in sys.path:
    sys.path.insert(0, str(SUBMISSION_ROOT))

from src.clean_orders import CleanOrder, ExcludedOrder, process_orders, reconcile, write_outputs  # noqa: E402


def _row(
    oid: str = "O1",
    cid: str = "C1",
    status: str = "COMPLETED",
    amount: str = "100000",
    currency: str = "VND",
) -> dict[str, str]:
    return {
        "order_id": oid,
        "customer_id": cid,
        "status": status,
        "amount": amount,
        "currency": currency,
    }


class TestPart1DeepRules(unittest.TestCase):
    """Explicit single-scenario tests for Part 1 cleaning and aggregation."""

    def test_single_valid_vnd_order(self) -> None:
        res = process_orders([_row(oid="O1", cid="C1", amount="250000", currency="VND")])
        self.assertEqual(res.clean_orders, [CleanOrder("O1", "C1", 250_000)])
        self.assertEqual(res.valid_orders, 1)
        self.assertEqual(res.revenue_vnd, 250_000)

    def test_single_valid_usd_order_rate_24200(self) -> None:
        res = process_orders([_row(oid="O2", cid="C2", amount="10", currency="USD")])
        self.assertEqual(res.clean_orders, [CleanOrder("O2", "C2", 242_000)])
        self.assertEqual(res.revenue_vnd, 242_000)

    def test_zero_vnd_order_retained(self) -> None:
        res = process_orders([_row(oid="O3", cid="C3", amount="0", currency="VND")])
        self.assertEqual(res.valid_orders, 1)
        self.assertEqual(res.revenue_vnd, 0)
        self.assertEqual(res.revenue_by_customer, {"C3": 0})

    def test_zero_usd_order_retained(self) -> None:
        res = process_orders([_row(oid="O4", cid="C4", amount="0", currency="USD")])
        self.assertEqual(res.valid_orders, 1)
        self.assertEqual(res.revenue_vnd, 0)
        self.assertEqual(res.revenue_by_customer, {"C4": 0})

    def test_large_usd_order_exact_integer(self) -> None:
        res = process_orders([_row(oid="O5", cid="C5", amount="100000", currency="USD")])
        self.assertEqual(res.revenue_vnd, 2_420_000_000)

    def test_plus_sign_amount_accepted(self) -> None:
        res = process_orders([_row(oid="O6", cid="C6", amount="+500", currency="VND")])
        self.assertEqual(res.revenue_vnd, 500)

    def test_leading_zeros_amount_accepted(self) -> None:
        res = process_orders([_row(oid="O7", cid="C7", amount="000450", currency="VND")])
        self.assertEqual(res.revenue_vnd, 450)

    def test_status_pending_excluded(self) -> None:
        res = process_orders([_row(status="PENDING")])
        self.assertEqual(res.excluded_orders, [ExcludedOrder(2, "O1", "STATUS")])

    def test_status_cancelled_excluded(self) -> None:
        res = process_orders([_row(status="CANCELLED")])
        self.assertEqual(res.excluded_orders, [ExcludedOrder(2, "O1", "STATUS")])

    def test_status_refunded_excluded(self) -> None:
        res = process_orders([_row(status="REFUNDED")])
        self.assertEqual(res.excluded_orders, [ExcludedOrder(2, "O1", "STATUS")])

    def test_status_lowercase_completed_excluded(self) -> None:
        res = process_orders([_row(status="completed")])
        self.assertEqual(res.excluded_orders, [ExcludedOrder(2, "O1", "STATUS")])

    def test_status_empty_excluded(self) -> None:
        res = process_orders([_row(status="")])
        self.assertEqual(res.excluded_orders, [ExcludedOrder(2, "O1", "STATUS")])

    def test_missing_amount_empty_excluded(self) -> None:
        res = process_orders([_row(amount="")])
        self.assertEqual(res.excluded_orders, [ExcludedOrder(2, "O1", "MISSING_AMOUNT")])

    def test_missing_amount_whitespace_only_excluded(self) -> None:
        res = process_orders([_row(amount="   \t  ")])
        self.assertEqual(res.excluded_orders, [ExcludedOrder(2, "O1", "MISSING_AMOUNT")])

    def test_negative_minus_one_excluded(self) -> None:
        res = process_orders([_row(amount="-1")])
        self.assertEqual(res.excluded_orders, [ExcludedOrder(2, "O1", "NEGATIVE_AMOUNT")])

    def test_negative_large_amount_excluded(self) -> None:
        res = process_orders([_row(amount="-999999999")])
        self.assertEqual(res.excluded_orders, [ExcludedOrder(2, "O1", "NEGATIVE_AMOUNT")])

    def test_negative_usd_excluded_as_negative_amount(self) -> None:
        res = process_orders([_row(amount="-5", currency="USD")])
        self.assertEqual(res.excluded_orders, [ExcludedOrder(2, "O1", "NEGATIVE_AMOUNT")])

    def test_negative_eur_priority_negative_over_currency(self) -> None:
        res = process_orders([_row(amount="-5", currency="EUR")])
        self.assertEqual(res.excluded_orders, [ExcludedOrder(2, "O1", "NEGATIVE_AMOUNT")])

    def test_currency_eur_excluded(self) -> None:
        res = process_orders([_row(amount="200", currency="EUR")])
        self.assertEqual(res.excluded_orders, [ExcludedOrder(2, "O1", "CURRENCY")])

    def test_currency_jpy_gbp_empty_and_lowercase_excluded(self) -> None:
        rows = [
            _row(oid="O1", currency="JPY"),
            _row(oid="O2", currency="GBP"),
            _row(oid="O3", currency=""),
            _row(oid="O4", currency="vnd"),
        ]
        res = process_orders(rows)
        self.assertEqual(res.valid_orders, 0)
        self.assertEqual([(e.row, e.reason) for e in res.excluded_orders], [(2, "CURRENCY"), (3, "CURRENCY"), (4, "CURRENCY"), (5, "CURRENCY")])

    def test_non_integer_decimal_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            process_orders([_row(amount="100.50")])

    def test_non_integer_alpha_and_comma_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            process_orders([_row(amount="1,000")])
        with self.assertRaises(ValueError):
            process_orders([_row(amount="abc")])

    def test_duplicate_keeps_first_row_and_records_exact_line_numbers(self) -> None:
        rows = [
            _row(oid="O_A", cid="C1", amount="100"),
            _row(oid="O_B", cid="C2", amount="200"),
            _row(oid="O_A", cid="C1", amount="100"),
            _row(oid="O_A", cid="C1", amount="999"),
        ]
        res = process_orders(rows)
        self.assertEqual(res.valid_orders, 2)
        self.assertEqual(res.revenue_vnd, 300)
        self.assertEqual(
            res.excluded_orders,
            [ExcludedOrder(4, "O_A", "DUPLICATE"), ExcludedOrder(5, "O_A", "DUPLICATE")],
        )

    def test_customer_aggregation_sorted_and_excludes_invalid_only_customers(self) -> None:
        rows = [
            _row(oid="O1", cid="C09", amount="300"),
            _row(oid="O2", cid="C01", status="PENDING", amount="500"),
            _row(oid="O3", cid="C02", amount="400"),
            _row(oid="O4", cid="C09", amount="1", currency="USD"),
        ]
        res = process_orders(rows)
        self.assertEqual(list(res.revenue_by_customer.keys()), ["C02", "C09"])
        self.assertEqual(res.revenue_by_customer, {"C02": 400, "C09": 24_500})

    def test_customer_mixed_valid_and_invalid_only_counts_valid(self) -> None:
        rows = [
            _row(oid="O1", cid="C07", amount="1000"),
            _row(oid="O2", cid="C07", status="REFUNDED", amount="9999"),
            _row(oid="O3", cid="C07", amount="-50"),
        ]
        res = process_orders(rows)
        self.assertEqual(res.revenue_by_customer, {"C07": 1000})


class TestPart1ReconcileTamperDetection(unittest.TestCase):
    """Mutation tests proving reconcile() catches silent output corruption."""

    def _setup_sample(self, tmp_dir: Path) -> tuple[Path, Path]:
        inp = tmp_dir / "orders.csv"
        out = tmp_dir / "out"
        with inp.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(["order_id", "customer_id", "status", "amount", "currency"])
            writer.writerow(["O1", "C1", "COMPLETED", "1000", "VND"])
            writer.writerow(["O2", "C2", "PENDING", "500", "VND"])
            writer.writerow(["O3", "C1", "COMPLETED", "2", "USD"])
        with inp.open("r", encoding="utf-8", newline="") as handle:
            res = process_orders(csv.DictReader(handle))
        write_outputs(res, out)
        return inp, out

    def test_reconcile_fails_when_clean_csv_revenue_tampered(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            inp, out = self._setup_sample(Path(tmp))
            clean_path = out / "clean.csv"
            clean_path.write_text(
                clean_path.read_text(encoding="utf-8").replace("1000", "1001"),
                encoding="utf-8",
            )
            with self.assertRaises(AssertionError):
                reconcile(inp, out)

    def test_reconcile_fails_when_excluded_csv_row_dropped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            inp, out = self._setup_sample(Path(tmp))
            excl_path = out / "excluded.csv"
            excl_path.write_text("row,order_id,reason\n", encoding="utf-8")
            with self.assertRaises(AssertionError):
                reconcile(inp, out)

    def test_reconcile_fails_when_summary_json_tampered(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            inp, out = self._setup_sample(Path(tmp))
            sum_path = out / "summary.json"
            data = json.loads(sum_path.read_text(encoding="utf-8"))
            data["revenue_vnd"] += 1
            sum_path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(AssertionError):
                reconcile(inp, out)

    def test_clean_orders_cli_custom_output_dir_without_verify(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "custom_out"
            proc = subprocess.run(
                [
                    sys.executable,
                    str(CLEAN_CLI),
                    "--input",
                    str(SUBMISSION_ROOT / "data" / "orders.csv"),
                    "--output-dir",
                    str(out_dir),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertIn("20 valid, 30 excluded, revenue_vnd=9672400", proc.stdout)
            self.assertTrue((out_dir / "clean.csv").exists())
            self.assertTrue((out_dir / "excluded.csv").exists())
            self.assertTrue((out_dir / "summary.json").exists())


if __name__ == "__main__":
    unittest.main()
