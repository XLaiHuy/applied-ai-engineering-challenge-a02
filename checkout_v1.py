"""CLI entrypoint for Part 2 (Checkout v1)."""

from pathlib import Path
import sys

_ROOT = str(Path(__file__).resolve().parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from src.pricing_core import process_order_v1, run_cli  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(run_cli(process_order_v1))
