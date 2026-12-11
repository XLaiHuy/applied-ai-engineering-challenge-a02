"""Automated tests for Part 1 (orders cleaning, exclusion priorities, and reconciliation)."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest

SUBMISSION_ROOT = Path(__file__).resolve().parents[1]
if str(SUBMISSION_ROOT) not in sys.path:
    sys.path.insert(0, str(SUBMISSION_ROOT))

from src.clean_orders import (  # noqa: E402
    CleanOrder,
    ExcludedOrder,
    process_orders,
    reconcile,
    write_outputs,
)


class TestCleanOrdersUnit(unittest.TestCase):
    """Unit tests covering exclusion priority rules and edge cases."""

    def test_exclusion_priority_on_multi_error_rows(self) -> None:
        rows = [
            # Row 2: valid baseline
            {"order_id": "O1", "customer_id": "C1", "status": "COMPLETED", "amount": "1000", "currency": "VND"},
            # Row 3: duplicate + bad status + missing amount + unsupported currency -> DUPLICATE wins
            {"order_id": "O1", "customer_id": "C1", "status": "PENDING", "amount": "", "currency": "EUR"},
            # Row 4: bad status + negative amount + unsupported currency -> STATUS wins
            {"order_id": "O2", "customer_id": "C2", "status": "CANCELLED", "amount": "-50", "currency": "EUR"},
            # Row 5: missing amount + unsupported currency -> MISSING_AMOUNT wins
            {"order_id": "O3", "customer_id": "C2", "status": "COMPLETED", "amount": "", "currency": "EUR"},
            # Row 6: negative amount + unsupported currency -> NEGATIVE_AMOUNT wins
            {"order_id": "O4", "customer_id": "C2", "status": "COMPLETED", "amount": "-1", "currency": "EUR"},
            # Row 7: unsupported currency only -> CURRENCY wins
            {"order_id": "O5", "customer_id": "C2", "status": "COMPLETED", "amount": "500", "currency": "EUR"},
        ]
        result = process_orders(rows)
        self.assertEqual(result.valid_orders, 1)
        self.assertEqual(result.revenue_vnd, 1000)
        self.assertEqual(result.revenue_by_customer, {"C1": 1000})  # C2 omitted (no valid orders)
        self.assertEqual(
            result.excluded_orders,
            [
                ExcludedOrder(row=3, order_id="O1", reason="DUPLICATE"),
                ExcludedOrder(row=4, order_id="O2", reason="STATUS"),
                ExcludedOrder(row=5, order_id="O3", reason="MISSING_AMOUNT"),
                ExcludedOrder(row=6, order_id="O4", reason="NEGATIVE_AMOUNT"),
                ExcludedOrder(row=7, order_id="O5", reason="CURRENCY"),
            ],
        )

    def test_zero_amount_kept_and_duplicates_of_invalid_or_zero_marked_duplicate(self) -> None:
        rows = [
            {"order_id": "O_ZERO", "customer_id": "C1", "status": "COMPLETED", "amount": "0", "currency": "VND"},
            {"order_id": "O_MISS", "customer_id": "C2", "status": "COMPLETED", "amount": "", "currency": "VND"},
            {"order_id": "O_ZERO", "customer_id": "C1", "status": "COMPLETED", "amount": "0", "currency": "VND"},
            {"order_id": "O_MISS", "customer_id": "C2", "status": "COMPLETED", "amount": "", "currency": "VND"},
        ]
        result = process_orders(rows)
        self.assertEqual(result.clean_orders, [CleanOrder(order_id="O_ZERO", customer_id="C1", revenue_vnd=0)])
        self.assertEqual(result.valid_orders, 1)
        self.assertEqual(result.revenue_vnd, 0)
        self.assertEqual(result.revenue_by_customer, {"C1": 0})
        self.assertEqual(
            result.excluded_orders,
            [
                ExcludedOrder(row=3, order_id="O_MISS", reason="MISSING_AMOUNT"),
                ExcludedOrder(row=4, order_id="O_ZERO", reason="DUPLICATE"),
                ExcludedOrder(row=5, order_id="O_MISS", reason="DUPLICATE"),
            ],
        )

    def test_usd_conversion_and_non_integer_amount_rejected(self) -> None:
        rows = [
            {"order_id": "O_USD", "customer_id": "C9", "status": "COMPLETED", "amount": "22", "currency": "USD"},
        ]
        result = process_orders(rows)
        self.assertEqual(result.revenue_vnd, 532_400)

        bad_rows = [
            {"order_id": "O_BAD", "customer_id": "C9", "status": "COMPLETED", "amount": "12.5", "currency": "VND"},
        ]
        with self.assertRaises(ValueError):
            process_orders(bad_rows)


class TestCleanOrdersRealDataset(unittest.TestCase):
    """End-to-end verification on the assignment dataset orders.csv."""

    def test_real_orders_csv_outputs_and_reconciliation(self) -> None:
        input_csv = SUBMISSION_ROOT / "data" / "orders.csv"
        with input_csv.open("r", encoding="utf-8-sig", newline="") as handle:
            result = process_orders(csv.DictReader(handle))

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            write_outputs(result, out_dir)
            report = reconcile(input_csv, out_dir)

            self.assertEqual(report["total_input_rows"], 50)
            self.assertEqual(report["valid_orders"], 20)
            self.assertEqual(report["excluded_orders"], 30)
            self.assertEqual(report["clean_revenue_vnd"], 9_672_400)
            self.assertEqual(report["raw_sum"], 22_150_144)
            self.assertEqual(report["top_customer"], "C07")
            self.assertEqual(report["top_customer_revenue_vnd"], 2_002_400)
            self.assertEqual(
                report["excluded_by_reason"],
                {
                    "STATUS": 22,
                    "DUPLICATE": 5,
                    "MISSING_AMOUNT": 1,
                    "NEGATIVE_AMOUNT": 1,
                    "CURRENCY": 1,
                },
            )

            summary = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(
                summary["revenue_by_customer"],
                {
                    "C01": 1_210_000,
                    "C02": 1_860_000,
                    "C03": 1_870_000,
                    "C04": 1_130_000,
                    "C05": 540_000,
                    "C06": 1_060_000,
                    "C07": 2_002_400,
                },
            )

            excluded_by_row = {
                int(item.row): (item.order_id, item.reason) for item in result.excluded_orders
            }
            self.assertEqual(excluded_by_row[21], ("O012", "MISSING_AMOUNT"))
            self.assertEqual(excluded_by_row[26], ("O006", "DUPLICATE"))
            self.assertEqual(excluded_by_row[28], ("O018", "NEGATIVE_AMOUNT"))
            self.assertEqual(excluded_by_row[38], ("O012", "DUPLICATE"))
            self.assertEqual(excluded_by_row[41], ("O030", "DUPLICATE"))
            self.assertEqual(excluded_by_row[48], ("O024", "CURRENCY"))

            clean_by_id = {item.order_id: item for item in result.clean_orders}
            self.assertEqual(clean_by_id["O030"].revenue_vnd, 0)
            self.assertEqual(clean_by_id["O006"].revenue_vnd, 532_400)


if __name__ == "__main__":
    unittest.main()
