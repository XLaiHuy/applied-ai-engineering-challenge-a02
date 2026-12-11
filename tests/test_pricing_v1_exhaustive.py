"""Exhaustive explicit boundary, rule-invariant, and type-matrix tests for Checkout v1."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SUBMISSION_ROOT = Path(__file__).resolve().parents[1]
V1_CLI = SUBMISSION_ROOT / "checkout_v1.py"

if str(SUBMISSION_ROOT) not in sys.path:
    sys.path.insert(0, str(SUBMISSION_ROOT))

from src.pricing_core import process_batch, process_order_v1  # noqa: E402


class TestPricingV1Boundaries(unittest.TestCase):
    """Explicit boundary tests for Checkout v1 rules."""

    def _assert_v1(
        self,
        subtotal: int,
        shipping: int,
        *,
        auto: int,
        ship: int,
        total: int,
        extra: dict[str, object] | None = None,
    ) -> None:
        payload: dict[str, object] = {"id": "T", "subtotal": subtotal, "shipping": shipping}
        if extra:
            payload.update(extra)
        self.assertEqual(
            process_order_v1(payload),
            {
                "id": "T",
                "automatic_discount": auto,
                "voucher_discount": 0,
                "shipping": ship,
                "total": total,
            },
        )

    def test_subtotal_0_shipping_0(self) -> None:
        self._assert_v1(0, 0, auto=0, ship=0, total=0)

    def test_subtotal_0_shipping_30000(self) -> None:
        self._assert_v1(0, 30_000, auto=0, ship=30_000, total=30_000)

    def test_subtotal_1(self) -> None:
        self._assert_v1(1, 30_000, auto=0, ship=30_000, total=30_001)

    def test_subtotal_439999(self) -> None:
        self._assert_v1(439_999, 30_000, auto=0, ship=30_000, total=469_999)

    def test_subtotal_440000_exact_no_discount(self) -> None:
        self._assert_v1(440_000, 30_000, auto=0, ship=30_000, total=470_000)

    def test_subtotal_440001_triggers_floor_44000(self) -> None:
        self._assert_v1(440_001, 30_000, auto=44_000, ship=30_000, total=426_001)

    def test_subtotal_440009_floors_to_44000(self) -> None:
        self._assert_v1(440_009, 30_000, auto=44_000, ship=30_000, total=426_009)

    def test_subtotal_440010_floors_to_44001(self) -> None:
        self._assert_v1(440_010, 30_000, auto=44_001, ship=30_000, total=426_009)

    def test_subtotal_500000(self) -> None:
        self._assert_v1(500_000, 25_000, auto=50_000, ship=25_000, total=475_000)

    def test_subtotal_749990_under_cap(self) -> None:
        self._assert_v1(749_990, 30_000, auto=74_999, ship=30_000, total=704_991)

    def test_subtotal_749999_under_cap(self) -> None:
        self._assert_v1(749_999, 30_000, auto=74_999, ship=30_000, total=705_000)

    def test_subtotal_750000_hits_exact_cap_75000(self) -> None:
        self._assert_v1(750_000, 30_000, auto=75_000, ship=30_000, total=705_000)

    def test_subtotal_750001_capped_at_75000(self) -> None:
        self._assert_v1(750_001, 30_000, auto=75_000, ship=30_000, total=705_001)

    def test_subtotal_750010_capped_at_75000(self) -> None:
        self._assert_v1(750_010, 30_000, auto=75_000, ship=30_000, total=705_010)

    def test_subtotal_959999_pays_shipping(self) -> None:
        self._assert_v1(959_999, 30_000, auto=75_000, ship=30_000, total=914_999)

    def test_subtotal_960000_exact_free_shipping(self) -> None:
        self._assert_v1(960_000, 30_000, auto=75_000, ship=0, total=885_000)

    def test_subtotal_960001_free_shipping(self) -> None:
        self._assert_v1(960_001, 45_000, auto=75_000, ship=0, total=885_001)

    def test_subtotal_max_1e9(self) -> None:
        self._assert_v1(1_000_000_000, 50_000, auto=75_000, ship=0, total=999_925_000)

    def test_shipping_0_below_freeship(self) -> None:
        self._assert_v1(600_000, 0, auto=60_000, ship=0, total=540_000)

    def test_shipping_max_1e9_below_freeship_total_exceeds_1e9(self) -> None:
        self._assert_v1(959_999, 1_000_000_000, auto=75_000, ship=1_000_000_000, total=1_000_884_999)

    def test_shipping_max_1e9_waived_at_freeship(self) -> None:
        self._assert_v1(960_000, 1_000_000_000, auto=75_000, ship=0, total=885_000)

    def test_discount_never_applies_to_shipping(self) -> None:
        self._assert_v1(440_000, 500_000, auto=0, ship=500_000, total=940_000)

    def test_free_shipping_ignores_shipping_fee_in_sum(self) -> None:
        self._assert_v1(400_000, 600_000, auto=0, ship=600_000, total=1_000_000)

    def test_voucher_fields_ignored_and_voucher_discount_zero(self) -> None:
        self._assert_v1(
            500_000,
            30_000,
            auto=50_000,
            ship=30_000,
            total=480_000,
            extra={"voucher": "MEGA99", "voucher_code": "100OFF"},
        )


class TestPricingV1InvalidInputs(unittest.TestCase):
    """Explicit individual negative tests for every invalid type, range, and shape."""

    def _assert_err(self, item: object, expected_id: object) -> None:
        out = process_order_v1(item)
        self.assertEqual(out, {"id": expected_id, "error": "INVALID_INPUT"})
        self.assertEqual(set(out.keys()), {"id", "error"})

    def test_subtotal_bool_true_rejected(self) -> None:
        self._assert_err({"id": "E1", "subtotal": True, "shipping": 0}, "E1")

    def test_subtotal_bool_false_rejected(self) -> None:
        self._assert_err({"id": "E2", "subtotal": False, "shipping": 0}, "E2")

    def test_shipping_bool_true_rejected(self) -> None:
        self._assert_err({"id": "E3", "subtotal": 500_000, "shipping": True}, "E3")

    def test_shipping_bool_false_rejected(self) -> None:
        self._assert_err({"id": "E4", "subtotal": 500_000, "shipping": False}, "E4")

    def test_subtotal_float_whole_rejected(self) -> None:
        self._assert_err({"id": "E5", "subtotal": 500000.0, "shipping": 0}, "E5")

    def test_subtotal_float_fraction_rejected(self) -> None:
        self._assert_err({"id": "E6", "subtotal": 500000.5, "shipping": 0}, "E6")

    def test_shipping_float_zero_rejected(self) -> None:
        self._assert_err({"id": "E7", "subtotal": 500_000, "shipping": 0.0}, "E7")

    def test_subtotal_string_rejected(self) -> None:
        self._assert_err({"id": "E8", "subtotal": "500000", "shipping": 0}, "E8")

    def test_shipping_string_rejected(self) -> None:
        self._assert_err({"id": "E9", "subtotal": 500_000, "shipping": "30000"}, "E9")

    def test_subtotal_none_rejected(self) -> None:
        self._assert_err({"id": "E10", "subtotal": None, "shipping": 0}, "E10")

    def test_shipping_none_rejected(self) -> None:
        self._assert_err({"id": "E11", "subtotal": 500_000, "shipping": None}, "E11")

    def test_subtotal_negative_one_rejected(self) -> None:
        self._assert_err({"id": "E12", "subtotal": -1, "shipping": 0}, "E12")

    def test_shipping_negative_one_rejected(self) -> None:
        self._assert_err({"id": "E13", "subtotal": 500_000, "shipping": -1}, "E13")

    def test_subtotal_above_1e9_rejected(self) -> None:
        self._assert_err({"id": "E14", "subtotal": 1_000_000_001, "shipping": 0}, "E14")

    def test_shipping_above_1e9_rejected(self) -> None:
        self._assert_err({"id": "E15", "subtotal": 500_000, "shipping": 1_000_000_001}, "E15")

    def test_subtotal_list_and_dict_rejected(self) -> None:
        self._assert_err({"id": "E16", "subtotal": [500_000], "shipping": 0}, "E16")
        self._assert_err({"id": "E17", "subtotal": {"v": 500_000}, "shipping": 0}, "E17")

    def test_shipping_list_and_dict_rejected(self) -> None:
        self._assert_err({"id": "E18", "subtotal": 500_000, "shipping": [0]}, "E18")
        self._assert_err({"id": "E19", "subtotal": 500_000, "shipping": {"v": 0}}, "E19")

    def test_missing_subtotal_rejected(self) -> None:
        self._assert_err({"id": "E20", "shipping": 30_000}, "E20")

    def test_missing_shipping_rejected(self) -> None:
        self._assert_err({"id": "E21", "subtotal": 500_000}, "E21")

    def test_missing_id_rejected(self) -> None:
        self._assert_err({"subtotal": 500_000, "shipping": 30_000}, None)

    def test_empty_and_whitespace_id_rejected(self) -> None:
        self._assert_err({"id": "", "subtotal": 500_000, "shipping": 30_000}, "")
        self._assert_err({"id": " \t\n ", "subtotal": 500_000, "shipping": 30_000}, " \t\n ")

    def test_non_string_id_rejected(self) -> None:
        self._assert_err({"id": 100, "subtotal": 500_000, "shipping": 30_000}, 100)
        self._assert_err({"id": False, "subtotal": 500_000, "shipping": 30_000}, False)

    def test_non_dict_elements_rejected(self) -> None:
        for bad in (None, 123, "O1", [], True):
            self._assert_err(bad, None)


class TestPricingV1SchemaAndBatch(unittest.TestCase):
    """Schema invariants and CLI batch resilience tests for v1."""

    def test_valid_output_has_exact_five_keys_and_strict_int_values(self) -> None:
        out = process_order_v1({"id": "S", "subtotal": 600_000, "shipping": 20_000})
        self.assertEqual(
            set(out.keys()),
            {"id", "automatic_discount", "voucher_discount", "shipping", "total"},
        )
        for key in ("automatic_discount", "voucher_discount", "shipping", "total"):
            self.assertIs(type(out[key]), int)

    def test_error_output_has_only_id_and_error_keys(self) -> None:
        out = process_order_v1({"id": "BAD", "subtotal": "x", "shipping": 0})
        self.assertEqual(set(out.keys()), {"id", "error"})

    def test_all_invalid_batch_returns_all_errors_in_order(self) -> None:
        batch = [
            {"id": "A", "subtotal": -1, "shipping": 0},
            {"id": "B", "subtotal": True, "shipping": 0},
            {"id": "C", "subtotal": 0, "shipping": "0"},
        ]
        self.assertEqual(
            process_batch(batch, process_order_v1),
            [
                {"id": "A", "error": "INVALID_INPUT"},
                {"id": "B", "error": "INVALID_INPUT"},
                {"id": "C", "error": "INVALID_INPUT"},
            ],
        )

    def test_single_invalid_in_middle_preserves_neighbors_via_cli_file_and_stdin(self) -> None:
        batch = [
            {"id": "FIRST", "subtotal": 450_000, "shipping": 20_000},
            {"id": "MID_ERR", "subtotal": 450_000, "shipping": None},
            {"id": "LAST", "subtotal": 960_000, "shipping": 20_000},
        ]
        expected = [
            {"id": "FIRST", "automatic_discount": 45_000, "voucher_discount": 0, "shipping": 20_000, "total": 425_000},
            {"id": "MID_ERR", "error": "INVALID_INPUT"},
            {"id": "LAST", "automatic_discount": 75_000, "voucher_discount": 0, "shipping": 0, "total": 885_000},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            fpath = Path(tmp) / "batch.json"
            fpath.write_text(json.dumps(batch), encoding="utf-8")
            p_file = subprocess.run(
                [sys.executable, str(V1_CLI), str(fpath)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=True,
            )
        p_stdin = subprocess.run(
            [sys.executable, str(V1_CLI)],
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
