"""Part 1: Order data cleaning, summary generation, and independent reconciliation."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sys
from typing import Any, Iterable

USD_TO_VND = 24_200
SUPPORTED_CURRENCIES: dict[str, int] = {"VND": 1, "USD": USD_TO_VND}
VALID_STATUS = "COMPLETED"
VALID_EXCLUSION_REASONS: tuple[str, ...] = (
    "DUPLICATE",
    "STATUS",
    "MISSING_AMOUNT",
    "NEGATIVE_AMOUNT",
    "CURRENCY",
)
INT_PATTERN = re.compile(r"^[+-]?\d+$")


@dataclass(frozen=True)
class CleanOrder:
    """Normalized valid order record."""

    order_id: str
    customer_id: str
    revenue_vnd: int


@dataclass(frozen=True)
class ExcludedOrder:
    """Excluded CSV record with 1-based line number (header is row 1)."""

    row: int
    order_id: str
    reason: str


@dataclass(frozen=True)
class CleanResult:
    """Complete Part 1 processing output."""

    clean_orders: list[CleanOrder]
    excluded_orders: list[ExcludedOrder]
    valid_orders: int
    revenue_vnd: int
    revenue_by_customer: dict[str, int]
    total_input_rows: int


def _clean_cell(row: dict[str, str], key: str) -> str:
    value = row.get(key)
    return value.strip() if value is not None else ""


def process_orders(rows: Iterable[dict[str, str]]) -> CleanResult:
    """Clean and aggregate orders in CSV row order with strict exclusion priority."""
    seen_order_ids: set[str] = set()
    clean_orders: list[CleanOrder] = []
    excluded_orders: list[ExcludedOrder] = []
    revenue_by_customer: dict[str, int] = defaultdict(int)
    total_input_rows = 0

    for row_num, row in enumerate(rows, start=2):
        total_input_rows += 1
        order_id = _clean_cell(row, "order_id")
        customer_id = _clean_cell(row, "customer_id")
        status = _clean_cell(row, "status")
        amount_str = _clean_cell(row, "amount")
        currency = _clean_cell(row, "currency")

        # Priority 1: Duplicate order_id (keep first occurrence only)
        if order_id in seen_order_ids:
            excluded_orders.append(ExcludedOrder(row=row_num, order_id=order_id, reason="DUPLICATE"))
            continue
        seen_order_ids.add(order_id)

        # Priority 2: Order status must be COMPLETED
        if status != VALID_STATUS:
            excluded_orders.append(ExcludedOrder(row=row_num, order_id=order_id, reason="STATUS"))
            continue

        # Priority 3: Missing amount must not be imputed
        if amount_str == "":
            excluded_orders.append(
                ExcludedOrder(row=row_num, order_id=order_id, reason="MISSING_AMOUNT")
            )
            continue

        if not INT_PATTERN.fullmatch(amount_str):
            raise ValueError(
                f"Row {row_num} ({order_id}): invalid non-integer amount {amount_str!r}"
            )

        amount = int(amount_str)

        # Priority 4: Negative amount (0 is valid and retained)
        if amount < 0:
            excluded_orders.append(
                ExcludedOrder(row=row_num, order_id=order_id, reason="NEGATIVE_AMOUNT")
            )
            continue

        # Priority 5: Supported currencies only (VND, USD)
        if currency not in SUPPORTED_CURRENCIES:
            excluded_orders.append(ExcludedOrder(row=row_num, order_id=order_id, reason="CURRENCY"))
            continue

        revenue_vnd = amount * SUPPORTED_CURRENCIES[currency]
        clean_orders.append(
            CleanOrder(order_id=order_id, customer_id=customer_id, revenue_vnd=revenue_vnd)
        )
        revenue_by_customer[customer_id] += revenue_vnd

    sorted_by_customer = dict(sorted(revenue_by_customer.items()))
    total_revenue_vnd = sum(sorted_by_customer.values())
    return CleanResult(
        clean_orders=clean_orders,
        excluded_orders=excluded_orders,
        valid_orders=len(clean_orders),
        revenue_vnd=total_revenue_vnd,
        revenue_by_customer=sorted_by_customer,
        total_input_rows=total_input_rows,
    )


def write_outputs(result: CleanResult, output_dir: Path) -> None:
    """Write clean.csv, excluded.csv, and summary.json into output_dir."""
    output_dir.mkdir(parents=True, exist_ok=True)

    clean_path = output_dir / "clean.csv"
    with clean_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["order_id", "customer_id", "revenue_vnd"])
        for order in result.clean_orders:
            writer.writerow([order.order_id, order.customer_id, order.revenue_vnd])

    excluded_path = output_dir / "excluded.csv"
    with excluded_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["row", "order_id", "reason"])
        for item in result.excluded_orders:
            writer.writerow([item.row, item.order_id, item.reason])

    summary_path = output_dir / "summary.json"
    summary_payload = {
        "valid_orders": result.valid_orders,
        "revenue_vnd": result.revenue_vnd,
        "revenue_by_customer": result.revenue_by_customer,
    }
    summary_path.write_text(
        json.dumps(summary_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def reconcile(input_csv: Path, output_dir: Path) -> dict[str, Any]:
    """Independently cross-check generated outputs against raw input CSV."""
    with input_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        input_rows = list(csv.DictReader(handle))

    clean_path = output_dir / "clean.csv"
    excluded_path = output_dir / "excluded.csv"
    summary_path = output_dir / "summary.json"

    with clean_path.open("r", encoding="utf-8", newline="") as handle:
        clean_rows = list(csv.DictReader(handle))

    with excluded_path.open("r", encoding="utf-8", newline="") as handle:
        excluded_rows = list(csv.DictReader(handle))

    summary = json.loads(summary_path.read_text(encoding="utf-8"))

    total_input_rows = len(input_rows)
    assert len(clean_rows) + len(excluded_rows) == total_input_rows, (
        f"Row conservation failed: {len(clean_rows)} + {len(excluded_rows)} != {total_input_rows}"
    )
    assert len(clean_rows) == summary["valid_orders"], (
        f"valid_orders mismatch: {len(clean_rows)} != {summary['valid_orders']}"
    )

    clean_order_ids = [row["order_id"] for row in clean_rows]
    assert len(clean_order_ids) == len(set(clean_order_ids)), "Duplicate order_id found in clean.csv"

    excluded_row_nums = [int(row["row"]) for row in excluded_rows]
    assert len(excluded_row_nums) == len(set(excluded_row_nums)), "Duplicate row number in excluded.csv"
    assert all(2 <= r <= total_input_rows + 1 for r in excluded_row_nums), "Out-of-range row number"

    excluded_by_reason = Counter(row["reason"] for row in excluded_rows)
    assert set(excluded_by_reason.keys()).issubset(set(VALID_EXCLUSION_REASONS)), (
        f"Unexpected exclusion reasons: {set(excluded_by_reason.keys())}"
    )

    clean_customer_totals: dict[str, int] = defaultdict(int)
    clean_revenue_vnd = 0
    for row in clean_rows:
        rev = int(row["revenue_vnd"])
        clean_revenue_vnd += rev
        clean_customer_totals[row["customer_id"]] += rev

    assert clean_revenue_vnd == summary["revenue_vnd"], (
        f"Revenue mismatch: clean.csv={clean_revenue_vnd} != summary={summary['revenue_vnd']}"
    )
    assert dict(sorted(clean_customer_totals.items())) == summary["revenue_by_customer"], (
        "Customer revenue breakdown mismatch between clean.csv and summary.json"
    )
    assert sum(summary["revenue_by_customer"].values()) == summary["revenue_vnd"], (
        "Sum of revenue_by_customer does not equal revenue_vnd"
    )

    # Reconstruct raw sum (like report.txt) and reconcile exact delta to clean revenue
    raw_sum = 0
    excluded_raw_sum = 0
    excluded_raw_by_reason: dict[str, int] = defaultdict(int)
    excluded_reason_by_row = {int(row["row"]): row["reason"] for row in excluded_rows}
    fx_delta = 0

    for row_num, row in enumerate(input_rows, start=2):
        amt_str = _clean_cell(row, "amount")
        raw_amt = int(amt_str) if amt_str != "" else 0
        raw_sum += raw_amt

        if row_num in excluded_reason_by_row:
            reason = excluded_reason_by_row[row_num]
            excluded_raw_sum += raw_amt
            excluded_raw_by_reason[reason] += raw_amt
        else:
            currency = _clean_cell(row, "currency")
            rate = SUPPORTED_CURRENCIES[currency]
            fx_delta += raw_amt * (rate - 1)

    assert raw_sum - excluded_raw_sum + fx_delta == clean_revenue_vnd, (
        f"Arithmetic bridge failed: {raw_sum} - {excluded_raw_sum} + {fx_delta} != {clean_revenue_vnd}"
    )

    by_customer = summary["revenue_by_customer"]
    top_customer = max(by_customer, key=by_customer.get) if by_customer else None
    top_customer_revenue_vnd = by_customer[top_customer] if top_customer is not None else 0

    return {
        "total_input_rows": total_input_rows,
        "valid_orders": len(clean_rows),
        "excluded_orders": len(excluded_rows),
        "clean_revenue_vnd": clean_revenue_vnd,
        "raw_sum": raw_sum,
        "excluded_raw_sum": excluded_raw_sum,
        "excluded_by_reason": dict(excluded_by_reason),
        "excluded_raw_by_reason": dict(excluded_raw_by_reason),
        "fx_delta": fx_delta,
        "top_customer": top_customer,
        "top_customer_revenue_vnd": top_customer_revenue_vnd,
    }


def _configure_utf8_stdout() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_stdout()
    submission_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description="Clean orders.csv and generate Part 1 outputs.")
    parser.add_argument(
        "--input",
        type=Path,
        default=submission_root / "data" / "orders.csv",
        help="Path to input orders.csv",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=submission_root,
        help="Directory for clean.csv, excluded.csv, summary.json",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Run independent reconciliation after generating outputs",
    )
    args = parser.parse_args(argv)

    with args.input.open("r", encoding="utf-8-sig", newline="") as handle:
        result = process_orders(csv.DictReader(handle))

    write_outputs(result, args.output_dir)

    if args.verify:
        report = reconcile(args.input, args.output_dir)
        print("Reconciliation PASS:")
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"Generated outputs in {args.output_dir}: "
            f"{result.valid_orders} valid, {len(result.excluded_orders)} excluded, "
            f"revenue_vnd={result.revenue_vnd}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
