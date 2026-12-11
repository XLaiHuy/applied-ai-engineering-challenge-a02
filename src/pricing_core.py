"""Shared checkout pricing engine and JSON CLI runner for v1 (Part 2) and v2 (Part 3)."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any, Callable

MIN_AMOUNT = 0
MAX_AMOUNT = 1_000_000_000
AUTO_DISCOUNT_THRESHOLD = 440_000  # Strictly greater than 440,000
AUTO_DISCOUNT_DIVISOR = 10  # 10% rounded down via integer floor division
AUTO_DISCOUNT_CAP = 75_000
FREE_SHIPPING_THRESHOLD = 960_000  # Greater than or equal to 960,000 (on full subtotal)
VOUCHER_DISCOUNT = 0
ERROR_INVALID_INPUT = "INVALID_INPUT"


def is_strict_int(value: Any) -> bool:
    """Return True only for pure int (rejects bool, float, str, None, containers)."""
    return isinstance(value, int) and not isinstance(value, bool)


def is_valid_amount(
    value: Any,
    min_val: int = MIN_AMOUNT,
    max_val: int = MAX_AMOUNT,
) -> bool:
    """Validate that value is a pure integer within [min_val, max_val]."""
    return is_strict_int(value) and min_val <= value <= max_val


def error_result(order_id: Any) -> dict[str, Any]:
    """Build standard error payload preserving id."""
    return {"id": order_id, "error": ERROR_INVALID_INPUT}


def extract_valid_id(item: Any) -> tuple[bool, Any]:
    """Validate item structure and non-empty string id; return (is_valid, raw_id)."""
    if not isinstance(item, dict):
        return False, None
    raw_id = item.get("id")
    if not isinstance(raw_id, str) or raw_id.strip() == "":
        return False, raw_id
    return True, raw_id


def calculate_checkout(
    *,
    order_id: str,
    subtotal: int,
    shipping: int,
    eligible: int,
) -> dict[str, Any]:
    """Compute checkout totals using eligible for discount and full subtotal for free shipping."""
    automatic_discount = (
        min(eligible // AUTO_DISCOUNT_DIVISOR, AUTO_DISCOUNT_CAP)
        if eligible > AUTO_DISCOUNT_THRESHOLD
        else 0
    )
    voucher_discount = VOUCHER_DISCOUNT
    final_shipping = 0 if subtotal >= FREE_SHIPPING_THRESHOLD else shipping
    total = subtotal - automatic_discount - voucher_discount + final_shipping
    return {
        "id": order_id,
        "automatic_discount": automatic_discount,
        "voucher_discount": voucher_discount,
        "shipping": final_shipping,
        "total": total,
    }


def process_order_v1(item: Any) -> dict[str, Any]:
    """Validate and calculate a single v1 order (discount basis = full subtotal)."""
    id_ok, raw_id = extract_valid_id(item)
    if not id_ok:
        return error_result(raw_id)

    if "subtotal" not in item or "shipping" not in item:
        return error_result(raw_id)

    subtotal = item["subtotal"]
    shipping = item["shipping"]
    if not is_valid_amount(subtotal) or not is_valid_amount(shipping):
        return error_result(raw_id)

    return calculate_checkout(
        order_id=raw_id,
        subtotal=subtotal,
        shipping=shipping,
        eligible=subtotal,
    )


def process_order_v2(item: Any) -> dict[str, Any]:
    """Validate and calculate a single v2 order (discount basis = eligible in [0, subtotal])."""
    id_ok, raw_id = extract_valid_id(item)
    if not id_ok:
        return error_result(raw_id)

    if "subtotal" not in item or "shipping" not in item or "eligible" not in item:
        return error_result(raw_id)

    subtotal = item["subtotal"]
    shipping = item["shipping"]
    eligible = item["eligible"]

    # Validate subtotal & shipping before comparing eligible <= subtotal
    if not is_valid_amount(subtotal) or not is_valid_amount(shipping):
        return error_result(raw_id)

    if not is_valid_amount(eligible, MIN_AMOUNT, subtotal):
        return error_result(raw_id)

    return calculate_checkout(
        order_id=raw_id,
        subtotal=subtotal,
        shipping=shipping,
        eligible=eligible,
    )


def process_batch(
    items: list[Any],
    processor: Callable[[Any], dict[str, Any]],
) -> list[dict[str, Any]]:
    """Process every item in a JSON array independently without failing the batch."""
    return [processor(item) for item in items]


def load_json_array(source_path: str | None) -> list[Any]:
    """Load a JSON array from file path or stdin (UTF-8 with optional BOM)."""
    if source_path is not None:
        raw_text = Path(source_path).read_text(encoding="utf-8-sig")
    else:
        raw_text = sys.stdin.read().lstrip("\ufeff")

    data = json.loads(raw_text)
    if not isinstance(data, list):
        raise ValueError("Input JSON must be an array.")
    return data


def _configure_utf8_streams() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")


def run_cli(
    processor: Callable[[Any], dict[str, Any]],
    argv: list[str] | None = None,
) -> int:
    """Execute JSON batch CLI reading from argv[0] file or stdin."""
    _configure_utf8_streams()
    args = sys.argv[1:] if argv is None else argv
    if len(args) > 1:
        print("Usage: python <script>.py [input.json]", file=sys.stderr)
        return 1

    source_path = args[0] if len(args) == 1 else None
    try:
        items = load_json_array(source_path)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"Error reading input JSON: {exc}", file=sys.stderr)
        return 1

    results = process_batch(items, processor)
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0
