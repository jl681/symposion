"""Test resources stay in the checkout even when Symposion runs from a wheel."""

from pathlib import Path

CHECKOUT = Path(__file__).resolve().parent.parent
