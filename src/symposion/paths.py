"""Separate installed resources from the local workspace."""

from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE.parents[1] if PACKAGE.parent.name == "src" else Path.cwd()
DATA = PACKAGE / "data" / "mill"
