"""Exhaustive explicit tests, monotonicity, and 10,000-point Decimal sweep for Checkout v2."""

from __future__ import annotations

from decimal import Decimal, ROUND_FLOOR
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

SUBMISSION_ROOT = Path(__file__).resolve().parents[1]
V2_CLI = SUBMISSION_ROOT / "checkout_v2.py"

if str(SUBMISSION_ROOT) not in sys.path:
    sys.path.insert(0, str(SUBMISSION_ROOT))

from src.pricing_core import process_order_v1, process_order_v2  # noqa: E402


class TestPricingV2DecouplingAndBoundaries(unittest.TestCase):
    """Explicit single-scenario tests for eligible vs subtotal separation."""

    def _assert_v2(
        self,
        subtotal: int,
        shipping: int,
        eligible: int,
        *,
        auto: int,
        ship: int,
        total: int,
        extra: dict[str, object] | None = None,
    ) -> None:
        payload: dict[str, object] = {
            "id": "V2",
            "subtotal": subtotal,
            "shipping": shipping,
            "eligible": eligible,
        }
        if extra:
            payload.update(extra)
        self.assertEqual(
            process_order_v2(payload),
            {
                "id": "V2",
                "automatic_discount": auto,
                "voucher_discount": 0,
                "shipping": ship,
                "total": total,
            },
        )

    def test_all_zeros(self) -> None:
        self._assert_v2(0, 0, 0, auto=0, ship=0, total=0)

    def test_eligible_0_below_freeship(self) -> None:
        self._assert_v2(500_000, 30_000, 0, auto=0, ship=30_000, total=530_000)

    def test_eligible_0_at_freeship_960000(self) -> None:
        self._assert_v2(960_000, 30_000, 0, auto=0, ship=0, total=960_000)

    def test_eligible_439999_with_freeship(self) -> None:
        self._assert_v2(1_000_000, 30_000, 439_999, auto=0, ship=0, total=1_000_000)

    def test_eligible_440000_exact_no_discount_with_freeship(self) -> None:
        self._assert_v2(1_000_000, 30_000, 440_000, auto=0, ship=0, total=1_000_000)

    def test_eligible_440001_triggers_discount_with_freeship(self) -> None:
        self._assert_v2(1_000_000, 30_000, 440_001, auto=44_000, ship=0, total=956_000)

    def test_eligible_440009_floors_correctly(self) -> None:
        self._assert_v2(800_000, 25_000, 440_009, auto=44_000, ship=25_000, total=781_000)

    def test_eligible_440010_floors_to_44001(self) -> None:
        self._assert_v2(800_000, 25_000, 440_010, auto=44_001, ship=25_000, total=780_999)

    def test_eligible_600000_with_freeship(self) -> None:
        self._assert_v2(1_000_000, 30_000, 600_000, auto=60_000, ship=0, total=940_000)

    def test_eligible_749999_under_cap(self) -> None:
        self._assert_v2(1_000_000, 30_000, 749_999, auto=74_999, ship=0, total=925_001)

    def test_eligible_750000_exact_cap(self) -> None:
        self._assert_v2(1_000_000, 30_000, 750_000, auto=75_000, ship=0, total=925_000)

    def test_eligible_900000_capped_at_75000(self) -> None:
        self._assert_v2(1_000_000, 30_000, 900_000, auto=75_000, ship=0, total=925_000)

    def test_subtotal_959999_eligible_750000_still_pays_shipping(self) -> None:
        self._assert_v2(959_999, 30_000, 750_000, auto=75_000, ship=30_000, total=914_999)

    def test_eligible_equals_subtotal_at_440001(self) -> None:
        self._assert_v2(440_001, 20_000, 440_001, auto=44_000, ship=20_000, total=416_001)

    def test_eligible_equals_subtotal_at_750000(self) -> None:
        self._assert_v2(750_000, 20_000, 750_000, auto=75_000, ship=20_000, total=695_000)

    def test_eligible_equals_subtotal_at_960000(self) -> None:
        self._assert_v2(960_000, 20_000, 960_000, auto=75_000, ship=0, total=885_000)

    def test_eligible_equals_subtotal_at_1e9(self) -> None:
        self._assert_v2(1_000_000_000, 50_000, 1_000_000_000, auto=75_000, ship=0, total=999_925_000)

    def test_total_strictly_uses_full_subtotal_not_eligible(self) -> None:
        # subtotal=1_200_000, eligible=500_000 -> total must be 1_200_000 - 50_000 = 1_150_000
        self._assert_v2(1_200_000, 40_000, 500_000, auto=50_000, ship=0, total=1_150_000)


class TestPricingV2InvalidEligibleAndInputs(unittest.TestCase):
    """Explicit individual negative tests for Checkout v2."""

    def _assert_err(self, item: object, expected_id: object) -> None:
        out = process_order_v2(item)
        self.assertEqual(out, {"id": expected_id, "error": "INVALID_INPUT"})
        self.assertEqual(set(out.keys()), {"id", "error"})

    def test_missing_eligible_rejected(self) -> None:
        self._assert_err({"id": "V2_E1", "subtotal": 500_000, "shipping": 30_000}, "V2_E1")

    def test_eligible_negative_one_rejected(self) -> None:
        self._assert_err({"id": "V2_E2", "subtotal": 500_000, "shipping": 30_000, "eligible": -1}, "V2_E2")

    def test_eligible_greater_than_subtotal_rejected(self) -> None:
        self._assert_err({"id": "V2_E3", "subtotal": 500_000, "shipping": 30_000, "eligible": 500_001}, "V2_E3")

    def test_eligible_1_when_subtotal_0_rejected(self) -> None:
        self._assert_err({"id": "V2_E4", "subtotal": 0, "shipping": 30_000, "eligible": 1}, "V2_E4")

    def test_eligible_bool_true_rejected(self) -> None:
        self._assert_err({"id": "V2_E5", "subtotal": 500_000, "shipping": 30_000, "eligible": True}, "V2_E5")

    def test_eligible_bool_false_rejected(self) -> None:
        self._assert_err({"id": "V2_E6", "subtotal": 500_000, "shipping": 30_000, "eligible": False}, "V2_E6")

    def test_eligible_float_zero_rejected(self) -> None:
        self._assert_err({"id": "V2_E7", "subtotal": 500_000, "shipping": 30_000, "eligible": 0.0}, "V2_E7")

    def test_eligible_float_whole_rejected(self) -> None:
        self._assert_err({"id": "V2_E8", "subtotal": 500_000, "shipping": 30_000, "eligible": 450000.0}, "V2_E8")

    def test_eligible_float_fraction_rejected(self) -> None:
        self._assert_err({"id": "V2_E9", "subtotal": 500_000, "shipping": 30_000, "eligible": 450000.5}, "V2_E9")

    def test_eligible_string_rejected(self) -> None:
        self._assert_err({"id": "V2_E10", "subtotal": 500_000, "shipping": 30_000, "eligible": "450000"}, "V2_E10")

    def test_eligible_none_rejected(self) -> None:
        self._assert_err({"id": "V2_E11", "subtotal": 500_000, "shipping": 30_000, "eligible": None}, "V2_E11")

    def test_eligible_list_and_dict_rejected(self) -> None:
        self._assert_err({"id": "V2_E12", "subtotal": 500_000, "shipping": 30_000, "eligible": [0]}, "V2_E12")
        self._assert_err({"id": "V2_E13", "subtotal": 500_000, "shipping": 30_000, "eligible": {"v": 0}}, "V2_E13")

    def test_eligible_above_1e9_rejected(self) -> None:
        self._assert_err(
            {"id": "V2_E14", "subtotal": 1_000_000_000, "shipping": 0, "eligible": 1_000_000_001},
            "V2_E14",
        )

    def test_invalid_subtotal_with_valid_eligible_no_typeerror(self) -> None:
        for bad_sub in ("500000", -1, None, True, 500000.0, 1_000_000_001):
            self._assert_err({"id": "V2_E15", "subtotal": bad_sub, "shipping": 30_000, "eligible": 0}, "V2_E15")

    def test_invalid_shipping_with_valid_eligible_rejected(self) -> None:
        for bad_ship in ("30000", -1, None, False, 30000.0, 1_000_000_001):
            self._assert_err({"id": "V2_E16", "subtotal": 500_000, "shipping": bad_ship, "eligible": 450_000}, "V2_E16")

    def test_extra_fields_ignored_in_v2(self) -> None:
        out = process_order_v2(
            {
                "id": "V2_EXT",
                "subtotal": 1_000_000,
                "shipping": 30_000,
                "eligible": 500_000,
                "voucher": "VIP",
                "discount_override": 999_999,
            }
        )
        self.assertEqual(
            out,
            {"id": "V2_EXT", "automatic_discount": 50_000, "voucher_discount": 0, "shipping": 0, "total": 950_000},
        )


class TestPricingV2PropertiesAndLargeSweep(unittest.TestCase):
    """Monotonicity invariants, 10,000-point Decimal oracle sweep, and CLI batch."""

    def test_v2_discount_monotonically_non_decreasing_and_total_non_increasing_in_eligible(self) -> None:
        prev_disc = -1
        prev_total = 10**12
        for eligible in range(0, 1_000_001, 500):
            out = process_order_v2(
                {"id": f"M_{eligible}", "subtotal": 1_000_000, "shipping": 30_000, "eligible": eligible}
            )
            self.assertGreaterEqual(out["automatic_discount"], prev_disc)
            self.assertLessEqual(out["total"], prev_total)
            prev_disc = out["automatic_discount"]
            prev_total = out["total"]

    def test_v2_10000_points_decimal_oracle_sweep(self) -> None:
        rng = random.Random(2026)
        for i in range(10_000):
            subtotal = rng.choice(
                [0, 440_000, 440_001, 750_000, 959_999, 960_000, 1_000_000_000, rng.randint(0, 1_000_000_000)]
            )
            shipping = rng.choice([0, 30_000, 1_000_000_000, rng.randint(0, 1_000_000_000)])
            eligible = rng.choice([0, subtotal, rng.randint(0, subtotal)])

            actual = process_order_v2(
                {"id": f"SW_{i}", "subtotal": subtotal, "shipping": shipping, "eligible": eligible}
            )
            expected_auto = (
                min(int((Decimal(eligible) * Decimal("0.10")).to_integral_value(rounding=ROUND_FLOOR)), 75_000)
                if eligible > 440_000
                else 0
            )
            expected_ship = 0 if subtotal >= 960_000 else shipping
            expected_total = subtotal - expected_auto + expected_ship
            self.assertEqual(
                actual,
                {
                    "id": f"SW_{i}",
                    "automatic_discount": expected_auto,
                    "voucher_discount": 0,
                    "shipping": expected_ship,
                    "total": expected_total,
                },
            )

    def test_v2_invalid_subtotal_and_shipping_match_v1_error_output(self) -> None:
        bad_vals = [True, False, 0.0, 100.5, "100", None, -1, 1_000_000_001, []]
        for val in bad_vals:
            v1_sub = process_order_v1({"id": "CMP", "subtotal": val, "shipping": 30_000})
            v2_sub = process_order_v2({"id": "CMP", "subtotal": val, "shipping": 30_000, "eligible": 0})
            self.assertEqual(v1_sub, v2_sub)

            v1_ship = process_order_v1({"id": "CMP2", "subtotal": 500_000, "shipping": val})
            v2_ship = process_order_v2({"id": "CMP2", "subtotal": 500_000, "shipping": val, "eligible": 500_000})
            self.assertEqual(v1_ship, v2_ship)

    def test_v2_cli_mixed_valid_and_invalid_batch_via_file_and_stdin(self) -> None:
        batch = [
            {"id": "OK_A", "subtotal": 1_000_000, "shipping": 30_000, "eligible": 440_000},
            {"id": "ERR_A", "subtotal": 500_000, "shipping": 30_000, "eligible": 500_001},
            {"id": "OK_B", "subtotal": 959_999, "shipping": 30_000, "eligible": 750_000},
        ]
        expected = [
            {"id": "OK_A", "automatic_discount": 0, "voucher_discount": 0, "shipping": 0, "total": 1_000_000},
            {"id": "ERR_A", "error": "INVALID_INPUT"},
            {"id": "OK_B", "automatic_discount": 75_000, "voucher_discount": 0, "shipping": 30_000, "total": 914_999},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            fpath = Path(tmp) / "v2_batch.json"
            fpath.write_text(json.dumps(batch), encoding="utf-8")
            p_file = subprocess.run(
                [sys.executable, str(V2_CLI), str(fpath)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=True,
            )
        p_stdin = subprocess.run(
            [sys.executable, str(V2_CLI)],
            input=json.dumps(batch),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertEqual(json.loads(p_file.stdout), expected)
        self.assertEqual(json.loads(p_stdin.stdout), expected)


if __name__ == "__main__":
    unittest.main()
