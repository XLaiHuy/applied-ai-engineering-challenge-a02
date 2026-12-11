"""Automated tests for Part 3 (Checkout v2 with eligible amount and v1 equivalence)."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import unittest

SUBMISSION_ROOT = Path(__file__).resolve().parents[1]
if str(SUBMISSION_ROOT) not in sys.path:
    sys.path.insert(0, str(SUBMISSION_ROOT))

from src.pricing_core import process_batch, process_order_v1, process_order_v2  # noqa: E402


class TestCheckoutV2Rules(unittest.TestCase):
    """Rule, decoupling, validation, and non-regression tests for v2."""

    def test_sample_v2_json(self) -> None:
        sample_path = SUBMISSION_ROOT / "data" / "sample_v2.json"
        rows = json.loads(sample_path.read_text(encoding="utf-8"))
        self.assertEqual(
            process_batch(rows, process_order_v2),
            [
                {"id": "S1", "automatic_discount": 0, "voucher_discount": 0, "shipping": 30000, "total": 30000},
                {"id": "S2", "automatic_discount": 0, "voucher_discount": 0, "shipping": 30000, "total": 30001},
                {"id": "S3", "automatic_discount": 0, "voucher_discount": 0, "shipping": 30000, "total": 469999},
            ],
        )

    def test_eligible_decoupled_from_subtotal_for_shipping_and_total(self) -> None:
        cases = [
            # (subtotal, shipping, eligible, exp_disc, exp_ship, exp_total)
            (0, 0, 0, 0, 0, 0),
            (1_000_000, 30_000, 0, 0, 0, 1_000_000),
            (1_000_000, 30_000, 440_000, 0, 0, 1_000_000),
            (1_000_000, 30_000, 440_001, 44_000, 0, 956_000),
            (1_000_000, 30_000, 600_000, 60_000, 0, 940_000),
            (1_000_000, 30_000, 750_000, 75_000, 0, 925_000),
            (1_000_000, 30_000, 900_000, 75_000, 0, 925_000),
            (959_999, 30_000, 750_000, 75_000, 30_000, 914_999),
            (600_000, 35_000, 440_000, 0, 35_000, 635_000),
            (600_000, 35_000, 500_000, 50_000, 35_000, 585_000),
        ]
        for idx, (subtotal, shipping, eligible, exp_disc, exp_ship, exp_total) in enumerate(cases):
            with self.subTest(subtotal=subtotal, eligible=eligible):
                out = process_order_v2(
                    {
                        "id": f"DEC_{idx}",
                        "subtotal": subtotal,
                        "shipping": shipping,
                        "eligible": eligible,
                        "extra": "ignored",
                    }
                )
                self.assertEqual(
                    out,
                    {
                        "id": f"DEC_{idx}",
                        "automatic_discount": exp_disc,
                        "voucher_discount": 0,
                        "shipping": exp_ship,
                        "total": exp_total,
                    },
                )

    def test_eligible_validation(self) -> None:
        invalid_eligible_cases = [
            {"id": "MISS_ELIG", "subtotal": 500_000, "shipping": 30_000},
            {"id": "NEG_ELIG", "subtotal": 500_000, "shipping": 30_000, "eligible": -1},
            {"id": "OVER_SUB", "subtotal": 500_000, "shipping": 30_000, "eligible": 500_001},
            {"id": "BOOL_T", "subtotal": 500_000, "shipping": 30_000, "eligible": True},
            {"id": "BOOL_F", "subtotal": 500_000, "shipping": 30_000, "eligible": False},
            {"id": "FLOAT_0", "subtotal": 500_000, "shipping": 30_000, "eligible": 0.0},
            {"id": "FLOAT_1", "subtotal": 500_000, "shipping": 30_000, "eligible": 450000.0},
            {"id": "STR_ELIG", "subtotal": 500_000, "shipping": 30_000, "eligible": "450000"},
            {"id": "NULL_ELIG", "subtotal": 500_000, "shipping": 30_000, "eligible": None},
            # Invalid subtotal with valid-looking eligible must not crash with TypeError
            {"id": "BAD_SUB_STR", "subtotal": "500000", "shipping": 30_000, "eligible": 100},
            {"id": "BAD_SUB_NEG", "subtotal": -10, "shipping": 30_000, "eligible": 0},
        ]
        for item in invalid_eligible_cases:
            with self.subTest(id=item["id"]):
                out = process_order_v2(item)
                self.assertEqual(out, {"id": item["id"], "error": "INVALID_INPUT"})

    def test_non_regression_equivalence_when_eligible_equals_subtotal(self) -> None:
        """Verify v2 matches v1 identically whenever eligible == subtotal."""
        subtotals = [
            0,
            1,
            439_999,
            440_000,
            440_001,
            440_009,
            440_010,
            600_000,
            749_999,
            750_000,
            750_010,
            959_999,
            960_000,
            1_500_000,
            1_000_000_000,
        ]
        shippings = [0, 15_000, 30_000, 1_000_000_000]

        for subtotal in subtotals:
            for shipping in shippings:
                v1_in = {"id": f"EQ_{subtotal}_{shipping}", "subtotal": subtotal, "shipping": shipping}
                v2_in = {**v1_in, "eligible": subtotal}
                with self.subTest(subtotal=subtotal, shipping=shipping):
                    self.assertEqual(process_order_v2(v2_in), process_order_v1(v1_in))


class TestCheckoutV2CLI(unittest.TestCase):
    """End-to-end CLI tests for checkout_v2.py via file arg and stdin."""

    def test_cli_file_stdin_and_cross_directory(self) -> None:
        script = SUBMISSION_ROOT / "checkout_v2.py"
        sample = SUBMISSION_ROOT / "data" / "sample_v2.json"

        res_file = subprocess.run(
            [sys.executable, str(script), str(sample)],
            cwd=str(SUBMISSION_ROOT.parent),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        res_stdin = subprocess.run(
            [sys.executable, str(script)],
            input=sample.read_text(encoding="utf-8"),
            cwd=str(SUBMISSION_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertEqual(json.loads(res_file.stdout), json.loads(res_stdin.stdout))
        self.assertEqual(len(json.loads(res_file.stdout)), 3)


if __name__ == "__main__":
    unittest.main()
