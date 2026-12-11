"""Independent black-box, Decimal-oracle, fuzz, and adversarial tests.

This module intentionally avoids reusing pricing_core.calculate_checkout or
clean_orders.reconcile as its oracle. Instead it implements an independent
reference specification directly from DE_BAI.md and executes real subprocess
CLI calls and raw artifact checks.
"""

from __future__ import annotations

import csv
from decimal import Decimal, ROUND_FLOOR
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

SUBMISSION_ROOT = Path(__file__).resolve().parents[1]
ORIG_DIR = SUBMISSION_ROOT.parent / "A02" / "A02"
V1_CLI = SUBMISSION_ROOT / "checkout_v1.py"
V2_CLI = SUBMISSION_ROOT / "checkout_v2.py"
CLEAN_CLI = SUBMISSION_ROOT / "src" / "clean_orders.py"

if str(SUBMISSION_ROOT) not in sys.path:
    sys.path.insert(0, str(SUBMISSION_ROOT))

from src.clean_orders import process_orders  # noqa: E402


# ---------------------------------------------------------------------------
# Independent Reference Oracle (built directly from DE_BAI.md using Decimal)
# ---------------------------------------------------------------------------

def _oracle_strict_int(val: object, lo: int, hi: int) -> bool:
    return type(val) is int and lo <= val <= hi


def oracle_checkout(item: object, *, require_eligible: bool) -> dict[str, object]:
    """Independent reference implementation using Decimal ROUND_FLOOR."""
    if type(item) is not dict:
        return {"id": None, "error": "INVALID_INPUT"}

    raw_id = item.get("id")
    if type(raw_id) is not str or raw_id.strip() == "":
        return {"id": raw_id, "error": "INVALID_INPUT"}

    if "subtotal" not in item or "shipping" not in item:
        return {"id": raw_id, "error": "INVALID_INPUT"}

    subtotal = item["subtotal"]
    shipping = item["shipping"]
    if not _oracle_strict_int(subtotal, 0, 1_000_000_000):
        return {"id": raw_id, "error": "INVALID_INPUT"}
    if not _oracle_strict_int(shipping, 0, 1_000_000_000):
        return {"id": raw_id, "error": "INVALID_INPUT"}

    if require_eligible:
        if "eligible" not in item:
            return {"id": raw_id, "error": "INVALID_INPUT"}
        eligible = item["eligible"]
        if not _oracle_strict_int(eligible, 0, subtotal):
            return {"id": raw_id, "error": "INVALID_INPUT"}
    else:
        eligible = subtotal

    if eligible > 440_000:
        raw_discount = (Decimal(eligible) * Decimal("0.10")).to_integral_value(rounding=ROUND_FLOOR)
        auto_discount = min(int(raw_discount), 75_000)
    else:
        auto_discount = 0

    voucher_discount = 0
    final_shipping = 0 if subtotal >= 960_000 else shipping
    total = subtotal - auto_discount - voucher_discount + final_shipping
    return {
        "id": raw_id,
        "automatic_discount": auto_discount,
        "voucher_discount": voucher_discount,
        "shipping": final_shipping,
        "total": total,
    }


def _run_cli_stdin(script: Path, raw_text: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script)],
        input=raw_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def _run_cli_file(script: Path, file_path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script), str(file_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


# ---------------------------------------------------------------------------
# Part 1 — Independent Black-Box Audit & Hostile CSV Tests
# ---------------------------------------------------------------------------

class TestPart1IndependentBlackBoxAudit(unittest.TestCase):
    """Independent verification of clean.csv, excluded.csv, summary.json & edge cases."""

    def test_submission_artifacts_match_independent_parse_of_original_orders_csv(self) -> None:
        orig_orders = ORIG_DIR / "orders.csv"
        with orig_orders.open("r", encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))

        self.assertEqual(len(rows), 50)

        seen: set[str] = set()
        expected_clean: list[dict[str, str]] = []
        expected_excluded: list[dict[str, str]] = []
        expected_by_cust: dict[str, int] = {}
        raw_sum = 0

        for line_no, r in enumerate(rows, start=2):
            oid = r["order_id"].strip()
            cid = r["customer_id"].strip()
            st = r["status"].strip()
            amt_s = r["amount"].strip()
            cur = r["currency"].strip()
            if amt_s != "":
                raw_sum += int(amt_s)

            if oid in seen:
                expected_excluded.append({"row": str(line_no), "order_id": oid, "reason": "DUPLICATE"})
                continue
            seen.add(oid)

            if st != "COMPLETED":
                expected_excluded.append({"row": str(line_no), "order_id": oid, "reason": "STATUS"})
                continue
            if amt_s == "":
                expected_excluded.append({"row": str(line_no), "order_id": oid, "reason": "MISSING_AMOUNT"})
                continue

            amt = int(amt_s)
            if amt < 0:
                expected_excluded.append({"row": str(line_no), "order_id": oid, "reason": "NEGATIVE_AMOUNT"})
                continue
            if cur not in ("VND", "USD"):
                expected_excluded.append({"row": str(line_no), "order_id": oid, "reason": "CURRENCY"})
                continue

            rev = amt * (24200 if cur == "USD" else 1)
            expected_clean.append({"order_id": oid, "customer_id": cid, "revenue_vnd": str(rev)})
            expected_by_cust[cid] = expected_by_cust.get(cid, 0) + rev

        self.assertEqual(raw_sum, 22_150_144)

        # Read actual generated files in submission/
        clean_raw = (SUBMISSION_ROOT / "clean.csv").read_text(encoding="utf-8")
        excluded_raw = (SUBMISSION_ROOT / "excluded.csv").read_text(encoding="utf-8")
        summary = json.loads((SUBMISSION_ROOT / "summary.json").read_text(encoding="utf-8"))

        self.assertNotIn("\r", clean_raw)
        self.assertNotIn("\r", excluded_raw)
        self.assertNotIn("\n\n", clean_raw.strip())
        self.assertNotIn("\n\n", excluded_raw.strip())

        with (SUBMISSION_ROOT / "clean.csv").open("r", encoding="utf-8", newline="") as f:
            actual_clean_reader = csv.DictReader(f)
            self.assertEqual(actual_clean_reader.fieldnames, ["order_id", "customer_id", "revenue_vnd"])
            actual_clean = list(actual_clean_reader)

        with (SUBMISSION_ROOT / "excluded.csv").open("r", encoding="utf-8", newline="") as f:
            actual_excl_reader = csv.DictReader(f)
            self.assertEqual(actual_excl_reader.fieldnames, ["row", "order_id", "reason"])
            actual_excluded = list(actual_excl_reader)

        self.assertEqual(actual_clean, expected_clean)
        self.assertEqual(actual_excluded, expected_excluded)
        self.assertEqual(
            summary,
            {
                "valid_orders": 20,
                "revenue_vnd": 9_672_400,
                "revenue_by_customer": dict(sorted(expected_by_cust.items())),
            },
        )

    def test_all_ten_pairwise_exclusion_priority_combinations(self) -> None:
        # Priority order: DUPLICATE > STATUS > MISSING_AMOUNT > NEGATIVE_AMOUNT > CURRENCY
        # Build one base duplicate seed first so DUPLICATE can be combined with any other fault.
        rows = [
            {"order_id": "SEED", "customer_id": "C0", "status": "COMPLETED", "amount": "10", "currency": "VND"},
            # 1. DUPLICATE + STATUS
            {"order_id": "SEED", "customer_id": "C1", "status": "PENDING", "amount": "10", "currency": "VND"},
            # 2. DUPLICATE + MISSING_AMOUNT
            {"order_id": "SEED", "customer_id": "C1", "status": "COMPLETED", "amount": "", "currency": "VND"},
            # 3. DUPLICATE + NEGATIVE_AMOUNT
            {"order_id": "SEED", "customer_id": "C1", "status": "COMPLETED", "amount": "-5", "currency": "VND"},
            # 4. DUPLICATE + CURRENCY
            {"order_id": "SEED", "customer_id": "C1", "status": "COMPLETED", "amount": "10", "currency": "EUR"},
            # 5. STATUS + MISSING_AMOUNT
            {"order_id": "P5", "customer_id": "C1", "status": "REFUNDED", "amount": "", "currency": "VND"},
            # 6. STATUS + NEGATIVE_AMOUNT
            {"order_id": "P6", "customer_id": "C1", "status": "CANCELLED", "amount": "-100", "currency": "VND"},
            # 7. STATUS + CURRENCY
            {"order_id": "P7", "customer_id": "C1", "status": "PENDING", "amount": "100", "currency": "JPY"},
            # 8. MISSING_AMOUNT + NEGATIVE_AMOUNT (mutually exclusive textually; covered via empty vs negative)
            # 9. MISSING_AMOUNT + CURRENCY
            {"order_id": "P9", "customer_id": "C1", "status": "COMPLETED", "amount": "", "currency": "JPY"},
            # 10. NEGATIVE_AMOUNT + CURRENCY
            {"order_id": "P10", "customer_id": "C1", "status": "COMPLETED", "amount": "-1", "currency": "JPY"},
        ]
        res = process_orders(rows)
        reasons_by_row = {item.row: item.reason for item in res.excluded_orders}
        self.assertEqual(
            reasons_by_row,
            {
                3: "DUPLICATE",
                4: "DUPLICATE",
                5: "DUPLICATE",
                6: "DUPLICATE",
                7: "STATUS",
                8: "STATUS",
                9: "STATUS",
                10: "MISSING_AMOUNT",
                11: "NEGATIVE_AMOUNT",
            },
        )

    def test_hostile_csv_cases_empty_all_excluded_zero_only_customer_whitespace_and_dup_after_status(self) -> None:
        # 1. Empty CSV (header only)
        empty_res = process_orders([])
        self.assertEqual(empty_res.valid_orders, 0)
        self.assertEqual(empty_res.revenue_vnd, 0)
        self.assertEqual(empty_res.revenue_by_customer, {})
        self.assertEqual(empty_res.excluded_orders, [])

        # 2. All excluded
        all_bad = process_orders(
            [{"order_id": "X1", "customer_id": "C1", "status": "PENDING", "amount": "100", "currency": "VND"}]
        )
        self.assertEqual(all_bad.valid_orders, 0)
        self.assertEqual(all_bad.revenue_by_customer, {})
        self.assertEqual(len(all_bad.excluded_orders), 1)

        # 3. Customer whose ONLY valid order is 0 VND + whitespace cells + duplicate after STATUS + triple dup
        mixed = process_orders(
            [
                {"order_id": " Z1 ", "customer_id": " C_ZERO ", "status": " COMPLETED ", "amount": " 0 ", "currency": " VND "},
                {"order_id": "Z1", "customer_id": "C_ZERO", "status": "COMPLETED", "amount": "0", "currency": "VND"},
                {"order_id": "Z1", "customer_id": "C_ZERO", "status": "COMPLETED", "amount": "0", "currency": "VND"},
                # First row fails STATUS; second row has COMPLETED -> 1st=STATUS, 2nd=DUPLICATE
                {"order_id": "D_FAIL_FIRST", "customer_id": "C_DUP", "status": "PENDING", "amount": "500", "currency": "VND"},
                {"order_id": "D_FAIL_FIRST", "customer_id": "C_DUP", "status": "COMPLETED", "amount": "500", "currency": "VND"},
            ]
        )
        self.assertEqual(mixed.valid_orders, 1)
        self.assertEqual(mixed.revenue_vnd, 0)
        self.assertEqual(mixed.revenue_by_customer, {"C_ZERO": 0})
        self.assertEqual(
            [(e.row, e.order_id, e.reason) for e in mixed.excluded_orders],
            [
                (3, "Z1", "DUPLICATE"),
                (4, "Z1", "DUPLICATE"),
                (5, "D_FAIL_FIRST", "STATUS"),
                (6, "D_FAIL_FIRST", "DUPLICATE"),
            ],
        )

    def test_clean_orders_cli_stress_5000_rows_with_verify(self) -> None:
        rng = random.Random(42)
        statuses = ["COMPLETED", "COMPLETED", "PENDING", "CANCELLED", "REFUNDED"]
        currencies = ["VND", "VND", "USD", "EUR"]

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            csv_path = tmp_path / "stress_orders.csv"
            out_dir = tmp_path / "out"
            with csv_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(["order_id", "customer_id", "status", "amount", "currency"])
                for i in range(5000):
                    oid = f"O{rng.randint(1, 3500):04d}"
                    cid = f"C{rng.randint(1, 20):02d}"
                    st = rng.choice(statuses)
                    cur = rng.choice(currencies)
                    r = rng.random()
                    if r < 0.05:
                        amt = ""
                    elif r < 0.10:
                        amt = str(-rng.randint(1, 500))
                    elif cur == "USD":
                        amt = str(rng.randint(0, 100))
                    else:
                        amt = str(rng.randint(0, 500_000))
                    writer.writerow([oid, cid, st, amt, cur])

            proc = subprocess.run(
                [sys.executable, str(CLEAN_CLI), "--input", str(csv_path), "--output-dir", str(out_dir), "--verify"],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertIn("Reconciliation PASS", proc.stdout)


# ---------------------------------------------------------------------------
# Part 2 & 3 — Anti-Traps, Decimal Oracle, Hostile Inputs & Subprocess CLI
# ---------------------------------------------------------------------------

class TestCheckoutAntiTrapsAndDecimalOracle(unittest.TestCase):
    """Adversarial traps, exhaustive interval Decimal check, and CLI error tests."""

    def test_anti_starter_py_traps(self) -> None:
        # 1. subtotal=400_000, shipping=600_000 => subtotal+shipping=1_000_000,
        #    MUST NOT trigger discount (subtotal<=440k) or free shipping (subtotal<960k)
        # 2. subtotal=960_000, shipping=50_000 => after discount=885_000 (<960k),
        #    MUST STILL get free shipping because free shipping uses subtotal BEFORE discount
        # 3. subtotal=959_999, shipping=1_000_000_000 => output total > 10^9 must succeed
        payload = [
            {"id": "TRAP_SUM_OVER_960K", "subtotal": 400_000, "shipping": 600_000},
            {"id": "TRAP_AFTER_DISC_UNDER_960K", "subtotal": 960_000, "shipping": 50_000},
            {"id": "TRAP_TOTAL_EXCEEDS_1E9", "subtotal": 959_999, "shipping": 1_000_000_000},
        ]
        res = _run_cli_stdin(V1_CLI, json.dumps(payload))
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        actual = json.loads(res.stdout)
        self.assertEqual(
            actual,
            [
                {"id": "TRAP_SUM_OVER_960K", "automatic_discount": 0, "voucher_discount": 0, "shipping": 600_000, "total": 1_000_000},
                {"id": "TRAP_AFTER_DISC_UNDER_960K", "automatic_discount": 75_000, "voucher_discount": 0, "shipping": 0, "total": 885_000},
                {"id": "TRAP_TOTAL_EXCEEDS_1E9", "automatic_discount": 75_000, "voucher_discount": 0, "shipping": 30_000 if False else 1_000_000_000, "total": 1_000_884_999},
            ],
        )

    def test_exhaustive_decimal_oracle_around_every_threshold(self) -> None:
        # Exhaustively test every single integer around all 3 threshold windows:
        # 440,000..440,050 | 749,950..750,050 | 959,950..960,050
        values = (
            list(range(440_000, 440_051))
            + list(range(749_950, 750_051))
            + list(range(959_950, 960_051))
        )
        v1_batch = [{"id": f"V1_{v}", "subtotal": v, "shipping": 25_000} for v in values]
        v1_proc = _run_cli_stdin(V1_CLI, json.dumps(v1_batch))
        self.assertEqual(v1_proc.returncode, 0, msg=v1_proc.stderr)
        v1_actual = json.loads(v1_proc.stdout)
        v1_expected = [oracle_checkout(item, require_eligible=False) for item in v1_batch]
        self.assertEqual(v1_actual, v1_expected)

        # In v2, decouple subtotal from eligible across the same windows
        v2_batch = [
            {
                "id": f"V2_{v}",
                "subtotal": 960_000 if idx % 2 == 0 else max(v, 959_999),
                "shipping": 25_000,
                "eligible": v,
            }
            for idx, v in enumerate(values)
        ]
        v2_proc = _run_cli_stdin(V2_CLI, json.dumps(v2_batch))
        self.assertEqual(v2_proc.returncode, 0, msg=v2_proc.stderr)
        v2_actual = json.loads(v2_proc.stdout)
        v2_expected = [oracle_checkout(item, require_eligible=True) for item in v2_batch]
        self.assertEqual(v2_actual, v2_expected)

    def test_poisoned_extra_keys_ignored_by_both_v1_and_v2(self) -> None:
        poison_v1 = [
            {
                "id": "POISON_1",
                "subtotal": 500_000,
                "shipping": 20_000,
                "error": "FAKE_ERR",
                "automatic_discount": 999_999,
                "voucher_discount": 888_888,
                "total": 1,
                "eligible": 0,
            }
        ]
        out1 = json.loads(_run_cli_stdin(V1_CLI, json.dumps(poison_v1)).stdout)
        self.assertEqual(
            out1,
            [{"id": "POISON_1", "automatic_discount": 50_000, "voucher_discount": 0, "shipping": 20_000, "total": 470_000}],
        )

        poison_v2 = [
            {
                "id": "POISON_2",
                "subtotal": 1_000_000,
                "shipping": 20_000,
                "eligible": 500_000,
                "error": "FAKE_ERR",
                "automatic_discount": 0,
                "voucher_discount": 999_999,
                "total": 1,
            }
        ]
        out2 = json.loads(_run_cli_stdin(V2_CLI, json.dumps(poison_v2)).stdout)
        self.assertEqual(
            out2,
            [{"id": "POISON_2", "automatic_discount": 50_000, "voucher_discount": 0, "shipping": 0, "total": 950_000}],
        )

    def test_hostile_raw_json_numeric_and_type_attacks(self) -> None:
        # Send raw JSON text directly (includes NaN, Infinity, 1e5, -0.0, huge ints, bools, etc.)
        raw_v1 = """[
          {"id": "SCI_1E5", "subtotal": 1e5, "shipping": 30000},
          {"id": "SCI_1E9", "subtotal": 1e9, "shipping": 30000},
          {"id": "NEG_ZERO_FLOAT", "subtotal": -0.0, "shipping": 30000},
          {"id": "NAN_SUB", "subtotal": NaN, "shipping": 30000},
          {"id": "INF_SUB", "subtotal": Infinity, "shipping": 30000},
          {"id": "NINF_SHIP", "subtotal": 500000, "shipping": -Infinity},
          {"id": "BOOL_T", "subtotal": true, "shipping": 30000},
          {"id": "BOOL_F", "subtotal": 500000, "shipping": false},
          {"id": "HUGE_INT", "subtotal": 1000000000000000000000000000000, "shipping": 0},
          {"id": "NEG_1", "subtotal": -1, "shipping": 0},
          {"id": "OVER_1", "subtotal": 1000000001, "shipping": 0},
          {"id": "VALID_AFTER_ATTACKS", "subtotal": 600000, "shipping": 10000}
        ]"""
        proc = _run_cli_stdin(V1_CLI, raw_v1)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(len(out), 12)
        for item in out[:-1]:
            self.assertEqual(set(item.keys()), {"id", "error"})
            self.assertEqual(item["error"], "INVALID_INPUT")
        self.assertEqual(
            out[-1],
            {"id": "VALID_AFTER_ATTACKS", "automatic_discount": 60_000, "voucher_discount": 0, "shipping": 10_000, "total": 550_000},
        )

    def test_v2_hostile_eligible_and_boundary_max(self) -> None:
        payload = [
            {"id": "ZERO_ELIG_OVER", "subtotal": 0, "shipping": 30_000, "eligible": 1},
            {"id": "BAD_SUB_WITH_ELIG", "subtotal": "bad", "shipping": 30_000, "eligible": 0},
            {"id": "MAX_BOTH", "subtotal": 1_000_000_000, "shipping": 0, "eligible": 1_000_000_000},
        ]
        proc = _run_cli_stdin(V2_CLI, json.dumps(payload))
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertEqual(
            json.loads(proc.stdout),
            [
                {"id": "ZERO_ELIG_OVER", "error": "INVALID_INPUT"},
                {"id": "BAD_SUB_WITH_ELIG", "error": "INVALID_INPUT"},
                {"id": "MAX_BOTH", "automatic_discount": 75_000, "voucher_discount": 0, "shipping": 0, "total": 999_925_000},
            ],
        )

    def test_utf8_bom_and_unicode_vietnamese_ids_file_and_stdin(self) -> None:
        payload = [
            {"id": "ĐƠN-01-Việt-Nam", "subtotal": 500_000, "shipping": 30_000, "eligible": 500_000},
            {"id": "ĐƠN-02-🛒", "subtotal": 1_000_000, "shipping": 30_000, "eligible": 440_000},
        ]
        bom_json = "\ufeff" + json.dumps(payload, ensure_ascii=False)

        with tempfile.TemporaryDirectory() as tmp:
            fpath = Path(tmp) / "bom_unicode.json"
            fpath.write_text(bom_json, encoding="utf-8")

            for script in (V1_CLI, V2_CLI):
                res_file = _run_cli_file(script, fpath)
                res_stdin = _run_cli_stdin(script, bom_json)
                self.assertEqual(res_file.returncode, 0, msg=res_file.stderr)
                self.assertEqual(res_stdin.returncode, 0, msg=res_stdin.stderr)
                self.assertEqual(json.loads(res_file.stdout), json.loads(res_stdin.stdout))
                parsed = json.loads(res_file.stdout)
                self.assertEqual([r["id"] for r in parsed], ["ĐƠN-01-Việt-Nam", "ĐƠN-02-🛒"])

    def test_top_level_cli_failure_modes_both_versions(self) -> None:
        bad_inputs = ["", "   ", "[{\"id\":", "{}", "123", "null", '"hello"']
        for script in (V1_CLI, V2_CLI):
            for bad in bad_inputs:
                with self.subTest(script=script.name, bad=bad):
                    proc = _run_cli_stdin(script, bad)
                    self.assertEqual(proc.returncode, 1)
                    self.assertTrue(proc.stderr.strip() != "")

            missing = _run_cli_file(script, SUBMISSION_ROOT / "does_not_exist_999.json")
            self.assertEqual(missing.returncode, 1)
            self.assertTrue(missing.stderr.strip() != "")

            extra_args = subprocess.run(
                [sys.executable, str(script), "a.json", "b.json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(extra_args.returncode, 1)
            self.assertIn("Usage", extra_args.stderr)


# ---------------------------------------------------------------------------
# Part 2 & 3 — Randomized Fuzzing, Differential Equivalence & Stress Batch
# ---------------------------------------------------------------------------

class TestRandomizedFuzzAndDifferentialCLI(unittest.TestCase):
    """500-order seeded fuzzing, v1/v2 differential equivalence, and 2000-order stress."""

    def _random_value(self, rng: random.Random, allow_valid_int: bool = True) -> object:
        choice = rng.random()
        if allow_valid_int and choice < 0.70:
            # Bias heavily toward boundary neighborhoods and full range
            bucket = rng.choice(["zero", "near_440k", "near_750k", "near_960k", "max", "uniform"])
            if bucket == "zero":
                return 0
            if bucket == "near_440k":
                return rng.randint(439_995, 440_015)
            if bucket == "near_750k":
                return rng.randint(749_995, 750_015)
            if bucket == "near_960k":
                return rng.randint(959_995, 960_005)
            if bucket == "max":
                return 1_000_000_000
            return rng.randint(0, 1_000_000_000)
        return rng.choice([True, False, 0.0, 500000.5, "500000", None, -1, 1_000_000_001, [1], {"a": 1}])

    def test_fuzz_500_mixed_orders_v1_and_v2_against_decimal_oracle(self) -> None:
        rng = random.Random(20261210)
        v1_batch: list[object] = []
        v2_batch: list[object] = []

        for i in range(500):
            r = rng.random()
            if r < 0.05:
                v1_batch.append(rng.choice([None, 123, "bad", []]))
                v2_batch.append(rng.choice([None, 123, "bad", []]))
                continue

            item_id: object = f"FUZZ_{i}" if rng.random() > 0.05 else rng.choice(["", "  ", 999, None, True])
            sub = self._random_value(rng)
            ship = self._random_value(rng)

            row_v1: dict[str, object] = {"id": item_id, "subtotal": sub, "shipping": ship}
            if rng.random() < 0.10:
                row_v1.pop(rng.choice(["subtotal", "shipping", "id"]), None)
            if rng.random() < 0.25:
                row_v1["extra"] = "ignored"
            v1_batch.append(row_v1)

            if type(sub) is int and 0 <= sub <= 1_000_000_000 and rng.random() < 0.70:
                elig: object = rng.choice([0, sub, rng.randint(0, sub)])
            else:
                elig = self._random_value(rng)
            row_v2: dict[str, object] = {"id": item_id, "subtotal": sub, "shipping": ship, "eligible": elig}
            if rng.random() < 0.10:
                row_v2.pop(rng.choice(["subtotal", "shipping", "eligible", "id"]), None)
            v2_batch.append(row_v2)

        with tempfile.TemporaryDirectory() as tmp:
            f1 = Path(tmp) / "fuzz_v1.json"
            f2 = Path(tmp) / "fuzz_v2.json"
            f1.write_text(json.dumps(v1_batch), encoding="utf-8")
            f2.write_text(json.dumps(v2_batch), encoding="utf-8")

            p1 = _run_cli_file(V1_CLI, f1)
            p2 = _run_cli_file(V2_CLI, f2)
            self.assertEqual(p1.returncode, 0, msg=p1.stderr)
            self.assertEqual(p2.returncode, 0, msg=p2.stderr)

            actual_v1 = json.loads(p1.stdout)
            actual_v2 = json.loads(p2.stdout)

        expected_v1 = [oracle_checkout(item, require_eligible=False) for item in v1_batch]
        expected_v2 = [oracle_checkout(item, require_eligible=True) for item in v2_batch]
        self.assertEqual(actual_v1, expected_v1)
        self.assertEqual(actual_v2, expected_v2)

        # Check mathematical invariants on every single output row
        for res in actual_v1 + actual_v2:
            if "error" in res:
                self.assertEqual(set(res.keys()), {"id", "error"})
                self.assertEqual(res["error"], "INVALID_INPUT")
            else:
                self.assertEqual(
                    set(res.keys()),
                    {"id", "automatic_discount", "voucher_discount", "shipping", "total"},
                )
                self.assertEqual(res["voucher_discount"], 0)
                self.assertTrue(0 <= res["automatic_discount"] <= 75_000)
                self.assertGreaterEqual(res["total"], 0)

    def test_differential_equivalence_500_random_orders_v1_vs_v2_cli_stdout(self) -> None:
        rng = random.Random(99999)
        v1_items = []
        v2_items = []
        for i in range(500):
            sub = rng.choice([0, 1, 440_000, 440_001, 750_000, 959_999, 960_000, 1_000_000_000, rng.randint(0, 2_000_000)])
            ship = rng.choice([0, 30_000, 1_000_000_000, rng.randint(0, 100_000)])
            v1_items.append({"id": f"DIFF_{i}", "subtotal": sub, "shipping": ship})
            v2_items.append({"id": f"DIFF_{i}", "subtotal": sub, "shipping": ship, "eligible": sub})

        out_v1 = _run_cli_stdin(V1_CLI, json.dumps(v1_items))
        out_v2 = _run_cli_stdin(V2_CLI, json.dumps(v2_items))
        self.assertEqual(out_v1.returncode, 0, msg=out_v1.stderr)
        self.assertEqual(out_v2.returncode, 0, msg=out_v2.stderr)
        self.assertEqual(out_v1.stdout, out_v2.stdout)

    def test_stress_2000_orders_stdin_no_deadlock(self) -> None:
        batch = [
            {
                "id": f"STRESS_{i}",
                "subtotal": (i * 1009) % 1_500_000,
                "shipping": 30_000,
                "eligible": ((i * 701) % 1_500_000) % max(1, ((i * 1009) % 1_500_000)),
            }
            for i in range(2000)
        ]
        proc = _run_cli_stdin(V2_CLI, json.dumps(batch))
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        parsed = json.loads(proc.stdout)
        self.assertEqual(len(parsed), 2000)
        self.assertEqual(parsed[0]["id"], "STRESS_0")
        self.assertEqual(parsed[-1]["id"], "STRESS_1999")


if __name__ == "__main__":
    unittest.main()
