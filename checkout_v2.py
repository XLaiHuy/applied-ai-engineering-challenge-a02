"""CLI entrypoint for Part 3 (Checkout v2)."""

from pathlib import Path
import sys

_ROOT = str(Path(__file__).resolve().parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src.pricing_core import process_order_v2, run_cli  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(run_cli(process_order_v2))
