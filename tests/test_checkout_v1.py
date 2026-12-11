"""Automated tests for Part 2 (Checkout v1)."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import unittest

SUBMISSION_ROOT = Path(__file__).resolve().parents[1]
if str(SUBMISSION_ROOT) not in sys.path:
    sys.path.insert(0, str(SUBMISSION_ROOT))

from src.pricing_core import process_batch, process_order_v1  # noqa: E402


class TestCheckoutV1Rules(unittest.TestCase):
    """Rule, boundary, and validation tests for v1."""

    def test_sample_v1_json(self) -> None:
        sample_path = SUBMISSION_ROOT / "data" / "sample_v1.json"
        rows = json.loads(sample_path.read_text(encoding="utf-8"))
        self.assertEqual(
            process_batch(rows, process_order_v1),
            [
                {"id": "S1", "automatic_discount": 0, "voucher_discount": 0, "shipping": 30000, "total": 30000},
                {"id": "S2", "automatic_discount": 0, "voucher_discount": 0, "shipping": 30000, "total": 30001},
                {"id": "S3", "automatic_discount": 0, "voucher_discount": 0, "shipping": 30000, "total": 469999},
            ],
        )

    def test_boundary_values_and_floor_rounding(self) -> None:
        cases = [
            # (subtotal, shipping, expected_discount, expected_shipping, expected_total)
            (0, 0, 0, 0, 0),
            (440_000, 30_000, 0, 30_000, 470_000),
            (440_001, 30_000, 44_000, 30_000, 426_001),
            (440_009, 30_000, 44_000, 30_000, 426_009),
            (440_010, 30_000, 44_001, 30_000, 426_009),
            (749_999, 30_000, 74_999, 30_000, 705_000),
            (750_000, 30_000, 75_000, 30_000, 705_000),
            (750_009, 30_000, 75_000, 30_000, 705_009),
            (750_010, 30_000, 75_000, 30_000, 705_010),
            (959_999, 30_000, 75_000, 30_000, 914_999),
            (960_000, 30_000, 75_000, 0, 885_000),
            (960_000, 1_000_000_000, 75_000, 0, 885_000),
            (1_000_000_000, 1_000_000_000, 75_000, 0, 999_925_000),
        ]
        for idx, (subtotal, shipping, exp_disc, exp_ship, exp_total) in enumerate(cases):
            with self.subTest(subtotal=subtotal, shipping=shipping):
                res = process_order_v1({"id": f"B_{idx}", "subtotal": subtotal, "shipping": shipping})
                self.assertEqual(
                    res,
                    {
                        "id": f"B_{idx}",
                        "automatic_discount": exp_disc,
                        "voucher_discount": 0,
                        "shipping": exp_ship,
                        "total": exp_total,
                    },
                )

    def test_extra_fields_ignored(self) -> None:
        res = process_order_v1(
            {
                "id": "EXTRA_1",
                "subtotal": 500_000,
                "shipping": 25_000,
                "voucher": "SALE50",
                "eligible": 100,
                "note": "ignored",
            }
        )
        self.assertEqual(
            res,
            {
                "id": "EXTRA_1",
                "automatic_discount": 50_000,
                "voucher_discount": 0,
                "shipping": 25_000,
                "total": 475_000,
            },
        )

    def test_invalid_types_and_ranges(self) -> None:
        bad_values = [
            True,
            False,
            0.0,
            100.0,
            440000.5,
            "500000",
            None,
            -1,
            1_000_000_001,
            [100],
            {"v": 100},
        ]
        for bad in bad_values:
            with self.subTest(field="subtotal", bad=bad):
                out = process_order_v1({"id": "BAD_SUB", "subtotal": bad, "shipping": 30_000})
                self.assertEqual(out, {"id": "BAD_SUB", "error": "INVALID_INPUT"})
                self.assertEqual(set(out.keys()), {"id", "error"})

            with self.subTest(field="shipping", bad=bad):
                out = process_order_v1({"id": "BAD_SHIP", "subtotal": 500_000, "shipping": bad})
                self.assertEqual(out, {"id": "BAD_SHIP", "error": "INVALID_INPUT"})
                self.assertEqual(set(out.keys()), {"id", "error"})

    def test_missing_fields_and_malformed_items(self) -> None:
        malformed = [
            ({"id": "MISS_SUB", "shipping": 30_000}, {"id": "MISS_SUB", "error": "INVALID_INPUT"}),
            ({"id": "MISS_SHIP", "subtotal": 30_000}, {"id": "MISS_SHIP", "error": "INVALID_INPUT"}),
            ({"subtotal": 30_000, "shipping": 10_000}, {"id": None, "error": "INVALID_INPUT"}),
            ({"id": "", "subtotal": 30_000, "shipping": 10_000}, {"id": "", "error": "INVALID_INPUT"}),
            ({"id": "   ", "subtotal": 30_000, "shipping": 10_000}, {"id": "   ", "error": "INVALID_INPUT"}),
            ({"id": 123, "subtotal": 30_000, "shipping": 10_000}, {"id": 123, "error": "INVALID_INPUT"}),
            ({"id": True, "subtotal": 30_000, "shipping": 10_000}, {"id": True, "error": "INVALID_INPUT"}),
            (None, {"id": None, "error": "INVALID_INPUT"}),
            (123, {"id": None, "error": "INVALID_INPUT"}),
            ([], {"id": None, "error": "INVALID_INPUT"}),
        ]
        for item, expected in malformed:
            with self.subTest(item=item):
                self.assertEqual(process_order_v1(item), expected)

    def test_mixed_batch_does_not_abort(self) -> None:
        batch = [
            {"id": "OK_1", "subtotal": 500_000, "shipping": 20_000},
            {"id": "BAD_1", "subtotal": True, "shipping": 20_000},
            None,
            {"id": "OK_2", "subtotal": 960_000, "shipping": 50_000},
        ]
        self.assertEqual(
            process_batch(batch, process_order_v1),
            [
                {"id": "OK_1", "automatic_discount": 50_000, "voucher_discount": 0, "shipping": 20_000, "total": 470_000},
                {"id": "BAD_1", "error": "INVALID_INPUT"},
                {"id": None, "error": "INVALID_INPUT"},
                {"id": "OK_2", "automatic_discount": 75_000, "voucher_discount": 0, "shipping": 0, "total": 885_000},
            ],
        )


class TestCheckoutV1CLI(unittest.TestCase):
    """End-to-end CLI tests for checkout_v1.py via file arg and stdin."""

    def test_cli_file_stdin_and_cross_directory(self) -> None:
        script = SUBMISSION_ROOT / "checkout_v1.py"
        sample = SUBMISSION_ROOT / "data" / "sample_v1.json"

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

    def test_cli_empty_array_and_invalid_top_level_json(self) -> None:
        script = SUBMISSION_ROOT / "checkout_v1.py"

        res_empty = subprocess.run(
            [sys.executable, str(script)],
            input="[]",
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertEqual(json.loads(res_empty.stdout), [])

        res_not_array = subprocess.run(
            [sys.executable, str(script)],
            input='{"id": "A", "subtotal": 0, "shipping": 0}',
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(res_not_array.returncode, 1)
        self.assertIn("array", res_not_array.stderr.lower())


if __name__ == "__main__":
    unittest.main()
