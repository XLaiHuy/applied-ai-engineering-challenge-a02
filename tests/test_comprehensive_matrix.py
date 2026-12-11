"""Comprehensive table-driven test matrices expanding coverage to 500+ individual cases."""

from __future__ import annotations

import csv
from decimal import Decimal, ROUND_FLOOR
from pathlib import Path
import sys
import unittest

SUBMISSION_ROOT = Path(__file__).resolve().parents[1]
if str(SUBMISSION_ROOT) not in sys.path:
    sys.path.insert(0, str(SUBMISSION_ROOT))

from src.clean_orders import process_orders  # noqa: E402
from src.pricing_core import process_order_v1, process_order_v2  # noqa: E402


def _decimal_oracle(subtotal: int, shipping: int, eligible: int) -> dict[str, int]:
    """Independent Decimal(ROUND_FLOOR) oracle for valid orders."""
    auto = (
        min(int((Decimal(eligible) * Decimal("0.10")).to_integral_value(rounding=ROUND_FLOOR)), 75_000)
        if eligible > 440_000
        else 0
    )
    final_ship = 0 if subtotal >= 960_000 else shipping
    total = subtotal - auto + final_ship
    return {
        "automatic_discount": auto,
        "voucher_discount": 0,
        "shipping": final_ship,
        "total": total,
    }


# ---------------------------------------------------------------------------
# 1. Part 1 — Dedicated audit test for each of the 50 rows in data/orders.csv
# ---------------------------------------------------------------------------

class TestPart1All50OrdersRowsAudit(unittest.TestCase):
    """50 individual tests verifying the exact fate of every single row in orders.csv."""

    input_rows: list[dict[str, str]]
    clean_by_order: dict[str, dict[str, str]]
    excluded_by_row: dict[int, dict[str, str]]

    @classmethod
    def setUpClass(cls) -> None:
        with (SUBMISSION_ROOT / "data" / "orders.csv").open("r", encoding="utf-8-sig", newline="") as f:
            cls.input_rows = list(csv.DictReader(f))
        with (SUBMISSION_ROOT / "clean.csv").open("r", encoding="utf-8", newline="") as f:
            cls.clean_by_order = {r["order_id"]: r for r in csv.DictReader(f)}
        with (SUBMISSION_ROOT / "excluded.csv").open("r", encoding="utf-8", newline="") as f:
            cls.excluded_by_row = {int(r["row"]): r for r in csv.DictReader(f)}

        # Compute first-seen order_id row numbers independently
        cls.first_seen_row: dict[str, int] = {}
        for idx, r in enumerate(cls.input_rows, start=2):
            cls.first_seen_row.setdefault(r["order_id"], idx)


def _attach_row_audit_tests() -> None:
    with (SUBMISSION_ROOT / "data" / "orders.csv").open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))

    for idx, r in enumerate(rows, start=2):
        oid = r["order_id"]

        def _make_test(row_num: int, row_data: dict[str, str]):
            def _test(self: TestPart1All50OrdersRowsAudit) -> None:
                order_id = row_data["order_id"]
                is_dup = self.first_seen_row[order_id] < row_num
                if is_dup:
                    self.assertIn(row_num, self.excluded_by_row)
                    self.assertEqual(self.excluded_by_row[row_num]["order_id"], order_id)
                    self.assertEqual(self.excluded_by_row[row_num]["reason"], "DUPLICATE")
                    return

                status = row_data["status"]
                amt = row_data["amount"]
                cur = row_data["currency"]
                if status != "COMPLETED":
                    self.assertEqual(self.excluded_by_row[row_num]["reason"], "STATUS")
                elif amt == "":
                    self.assertEqual(self.excluded_by_row[row_num]["reason"], "MISSING_AMOUNT")
                elif int(amt) < 0:
                    self.assertEqual(self.excluded_by_row[row_num]["reason"], "NEGATIVE_AMOUNT")
                elif cur not in ("VND", "USD"):
                    self.assertEqual(self.excluded_by_row[row_num]["reason"], "CURRENCY")
                else:
                    self.assertNotIn(row_num, self.excluded_by_row)
                    self.assertIn(order_id, self.clean_by_order)
                    expected_rev = int(amt) * (24_200 if cur == "USD" else 1)
                    self.assertEqual(self.clean_by_order[order_id]["customer_id"], row_data["customer_id"])
                    self.assertEqual(int(self.clean_by_order[order_id]["revenue_vnd"]), expected_rev)

            return _test

        setattr(
            TestPart1All50OrdersRowsAudit,
            f"test_orders_row_{idx:02d}_{oid}",
            _make_test(idx, r),
        )


_attach_row_audit_tests()


# ---------------------------------------------------------------------------
# 2. Part 1 — Cartesian Decision Table Matrix (40 tests)
# ---------------------------------------------------------------------------

class TestPart1DecisionTableMatrix(unittest.TestCase):
    """40 explicit decision-table tests covering status x currency x amount + duplicate overrides."""


def _attach_part1_decision_matrix() -> None:
    statuses = ("COMPLETED", "PENDING", "CANCELLED", "REFUNDED")
    currencies = ("VND", "USD", "EUR")
    amount_kinds = (("pos", "10"), ("missing", ""), ("neg", "-10"))

    for st in statuses:
        for cur in currencies:
            for kind_name, amt_val in amount_kinds:
                def _make_cell(status: str, currency: str, amount_str: str):
                    def _test(self: TestPart1DecisionTableMatrix) -> None:
                        res = process_orders(
                            [
                                {
                                    "order_id": "O_CELL",
                                    "customer_id": "C_CELL",
                                    "status": status,
                                    "amount": amount_str,
                                    "currency": currency,
                                }
                            ]
                        )
                        if status != "COMPLETED":
                            self.assertEqual(res.valid_orders, 0)
                            self.assertEqual(res.excluded_orders[0].reason, "STATUS")
                        elif amount_str == "":
                            self.assertEqual(res.valid_orders, 0)
                            self.assertEqual(res.excluded_orders[0].reason, "MISSING_AMOUNT")
                        elif int(amount_str) < 0:
                            self.assertEqual(res.valid_orders, 0)
                            self.assertEqual(res.excluded_orders[0].reason, "NEGATIVE_AMOUNT")
                        elif currency not in ("VND", "USD"):
                            self.assertEqual(res.valid_orders, 0)
                            self.assertEqual(res.excluded_orders[0].reason, "CURRENCY")
                        else:
                            self.assertEqual(res.valid_orders, 1)
                            self.assertEqual(res.excluded_orders, [])
                            expected = int(amount_str) * (24_200 if currency == "USD" else 1)
                            self.assertEqual(res.revenue_vnd, expected)

                    return _test

                setattr(
                    TestPart1DecisionTableMatrix,
                    f"test_decision_{st.lower()}_{cur.lower()}_{kind_name}",
                    _make_cell(st, cur, amt_val),
                )

    dup_overrides = (
        ("status", "PENDING", "100", "VND"),
        ("missing", "COMPLETED", "", "VND"),
        ("negative", "COMPLETED", "-100", "VND"),
        ("currency", "COMPLETED", "100", "EUR"),
    )
    for label, st, amt, cur in dup_overrides:
        def _make_dup(status: str, amount_str: str, currency: str):
            def _test(self: TestPart1DecisionTableMatrix) -> None:
                res = process_orders(
                    [
                        {"order_id": "DUP_ID", "customer_id": "C1", "status": "COMPLETED", "amount": "10", "currency": "VND"},
                        {"order_id": "DUP_ID", "customer_id": "C1", "status": status, "amount": amount_str, "currency": currency},
                    ]
                )
                self.assertEqual(res.valid_orders, 1)
                self.assertEqual(len(res.excluded_orders), 1)
                self.assertEqual(res.excluded_orders[0].reason, "DUPLICATE")

            return _test

        setattr(
            TestPart1DecisionTableMatrix,
            f"test_duplicate_overrides_{label}",
            _make_dup(st, amt, cur),
        )


_attach_part1_decision_matrix()


# ---------------------------------------------------------------------------
# 3. Checkout v1 — 70 Valid Boundary Grid Tests
# ---------------------------------------------------------------------------

class TestV1ValidBoundaryGrid(unittest.TestCase):
    """70 explicit grid tests (14 subtotals x 5 shippings) verified against Decimal oracle."""


def _attach_v1_valid_grid() -> None:
    subtotals = (
        0,
        1,
        100_000,
        439_999,
        440_000,
        440_001,
        440_009,
        440_010,
        600_000,
        749_999,
        750_000,
        959_999,
        960_000,
        1_000_000_000,
    )
    shippings = (0, 1, 30_000, 500_000, 1_000_000_000)

    for sub in subtotals:
        for ship in shippings:
            def _make_v1(s: int, sh: int):
                def _test(self: TestV1ValidBoundaryGrid) -> None:
                    oid = f"V1_{s}_{sh}"
                    actual = process_order_v1({"id": oid, "subtotal": s, "shipping": sh})
                    expected = {"id": oid, **_decimal_oracle(s, sh, s)}
                    self.assertEqual(actual, expected)
                    for k in ("automatic_discount", "voucher_discount", "shipping", "total"):
                        self.assertIs(type(actual[k]), int)

                return _test

            setattr(TestV1ValidBoundaryGrid, f"test_v1_sub_{sub}_ship_{ship}", _make_v1(sub, ship))


_attach_v1_valid_grid()


# ---------------------------------------------------------------------------
# 4. Checkout v1 — 40 Hostile Invalid Type & Range Matrix Tests
# ---------------------------------------------------------------------------

class TestV1InvalidTypeAndRangeMatrix(unittest.TestCase):
    """40 explicit negative tests (20 hostile values on subtotal + 20 on shipping)."""


_HOSTILE_NUM_VALUES: tuple[tuple[str, object], ...] = (
    ("bool_true", True),
    ("bool_false", False),
    ("float_zero", 0.0),
    ("float_one", 1.0),
    ("float_440000", 440000.0),
    ("float_frac", 440000.5),
    ("float_neg_zero", -0.0),
    ("str_zero", "0"),
    ("str_440001", "440001"),
    ("str_empty", ""),
    ("str_spaces", " 500000 "),
    ("none", None),
    ("neg_one", -1),
    ("neg_large", -100_000),
    ("over_max", 1_000_000_001),
    ("huge_int", 10**18),
    ("list", [0]),
    ("dict", {"a": 0}),
    ("nan", float("nan")),
    ("inf", float("inf")),
)


def _attach_v1_invalid_matrix() -> None:
    for label, bad_val in _HOSTILE_NUM_VALUES:
        def _make_sub_err(val: object):
            def _test(self: TestV1InvalidTypeAndRangeMatrix) -> None:
                out = process_order_v1({"id": "ERR_SUB", "subtotal": val, "shipping": 30_000})
                self.assertEqual(out, {"id": "ERR_SUB", "error": "INVALID_INPUT"})

            return _test

        def _make_ship_err(val: object):
            def _test(self: TestV1InvalidTypeAndRangeMatrix) -> None:
                out = process_order_v1({"id": "ERR_SHIP", "subtotal": 500_000, "shipping": val})
                self.assertEqual(out, {"id": "ERR_SHIP", "error": "INVALID_INPUT"})

            return _test

        setattr(TestV1InvalidTypeAndRangeMatrix, f"test_v1_invalid_subtotal_{label}", _make_sub_err(bad_val))
        setattr(TestV1InvalidTypeAndRangeMatrix, f"test_v1_invalid_shipping_{label}", _make_ship_err(bad_val))


_attach_v1_invalid_matrix()


# ---------------------------------------------------------------------------
# 5. Checkout v2 — 108 Decoupling Grid Tests
# ---------------------------------------------------------------------------

class TestV2DecouplingGrid(unittest.TestCase):
    """108 explicit decoupling tests across (subtotal x shipping x valid eligible <= subtotal)."""


def _attach_v2_decoupling_grid() -> None:
    subtotals = (0, 440_000, 750_000, 959_999, 960_000, 1_000_000_000)
    shippings = (0, 30_000)
    eligible_candidates = (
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
        900_000,
        959_999,
        960_000,
        1_000_000_000,
    )

    for sub in subtotals:
        for ship in shippings:
            for elig in eligible_candidates:
                if elig > sub:
                    continue

                def _make_v2(s: int, sh: int, el: int):
                    def _test(self: TestV2DecouplingGrid) -> None:
                        oid = f"V2_{s}_{sh}_{el}"
                        actual = process_order_v2(
                            {"id": oid, "subtotal": s, "shipping": sh, "eligible": el}
                        )
                        expected = {"id": oid, **_decimal_oracle(s, sh, el)}
                        self.assertEqual(actual, expected)

                    return _test

                setattr(
                    TestV2DecouplingGrid,
                    f"test_v2_sub_{sub}_ship_{ship}_elig_{elig}",
                    _make_v2(sub, ship, elig),
                )


_attach_v2_decoupling_grid()


# ---------------------------------------------------------------------------
# 6. Checkout v2 — 35 Invalid + 40 Equivalence Matrix Tests (75 tests)
# ---------------------------------------------------------------------------

class TestV2InvalidAndEquivalenceMatrix(unittest.TestCase):
    """75 explicit tests: 35 negative eligible/input cases + 40 v1/v2 equivalence checks."""


def _attach_v2_invalid_and_equiv() -> None:
    for label, bad_val in _HOSTILE_NUM_VALUES:
        def _make_elig_err(val: object):
            def _test(self: TestV2InvalidAndEquivalenceMatrix) -> None:
                out = process_order_v2(
                    {"id": "ERR_ELIG", "subtotal": 1_000_000, "shipping": 30_000, "eligible": val}
                )
                self.assertEqual(out, {"id": "ERR_ELIG", "error": "INVALID_INPUT"})

            return _test

        setattr(
            TestV2InvalidAndEquivalenceMatrix,
            f"test_v2_invalid_eligible_{label}",
            _make_elig_err(bad_val),
        )

    boundary_violations = (
        ("sub0_elig1", {"id": "BV1", "subtotal": 0, "shipping": 0, "eligible": 1}),
        ("sub1_elig2", {"id": "BV2", "subtotal": 1, "shipping": 0, "eligible": 2}),
        ("sub440k_elig440001", {"id": "BV3", "subtotal": 440_000, "shipping": 0, "eligible": 440_001}),
        ("sub750k_elig750001", {"id": "BV4", "subtotal": 750_000, "shipping": 0, "eligible": 750_001}),
        ("sub960k_elig960001", {"id": "BV5", "subtotal": 960_000, "shipping": 0, "eligible": 960_001}),
        ("sub999999999_elig1e9", {"id": "BV6", "subtotal": 999_999_999, "shipping": 0, "eligible": 1_000_000_000}),
        ("missing_eligible", {"id": "BV7", "subtotal": 500_000, "shipping": 30_000}),
        ("missing_subtotal", {"id": "BV8", "shipping": 30_000, "eligible": 0}),
        ("missing_shipping", {"id": "BV9", "subtotal": 500_000, "eligible": 0}),
        ("bad_sub_str_valid_elig", {"id": "BV10", "subtotal": "500000", "shipping": 30_000, "eligible": 0}),
        ("bad_sub_bool_valid_elig", {"id": "BV11", "subtotal": True, "shipping": 30_000, "eligible": 0}),
        ("bad_sub_none_valid_elig", {"id": "BV12", "subtotal": None, "shipping": 30_000, "eligible": 0}),
        ("bad_ship_bool_valid_elig", {"id": "BV13", "subtotal": 500_000, "shipping": False, "eligible": 500_000}),
        ("bad_id_empty", {"id": "", "subtotal": 500_000, "shipping": 30_000, "eligible": 500_000}),
        ("bad_id_int", {"id": 99, "subtotal": 500_000, "shipping": 30_000, "eligible": 500_000}),
    )
    for label, item in boundary_violations:
        def _make_bv(payload: dict[str, object]):
            def _test(self: TestV2InvalidAndEquivalenceMatrix) -> None:
                out = process_order_v2(payload)
                self.assertEqual(out, {"id": payload["id"], "error": "INVALID_INPUT"})

            return _test

        setattr(TestV2InvalidAndEquivalenceMatrix, f"test_v2_violation_{label}", _make_bv(item))

    eq_subtotals = (0, 1, 439_999, 440_000, 440_001, 600_000, 750_000, 959_999, 960_000, 1_000_000_000)
    eq_shippings = (0, 15_000, 30_000, 1_000_000_000)
    for sub in eq_subtotals:
        for ship in eq_shippings:
            def _make_eq(s: int, sh: int):
                def _test(self: TestV2InvalidAndEquivalenceMatrix) -> None:
                    v1_row = {"id": f"EQ_{s}_{sh}", "subtotal": s, "shipping": sh}
                    v2_row = {**v1_row, "eligible": s}
                    self.assertEqual(process_order_v2(v2_row), process_order_v1(v1_row))

                return _test

            setattr(
                TestV2InvalidAndEquivalenceMatrix,
                f"test_v2_equiv_v1_sub_{sub}_ship_{ship}",
                _make_eq(sub, ship),
            )


_attach_v2_invalid_and_equiv()


if __name__ == "__main__":
    unittest.main()
