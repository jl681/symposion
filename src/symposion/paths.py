"""Locate bundled resources and the local workspace root."""

from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
DATA = PACKAGE / "data" / "mill"


def _find_root(package):
    """Return the checkout containing package, or the current directory if installed."""
    package = Path(package).resolve()
    for candidate in package.parents:
        if not (candidate / "pyproject.toml").is_file():
            continue
        layouts = (candidate / "src" / package.name, candidate / package.name)
        if package in (path.resolve() for path in layouts):
            return candidate
    return Path.cwd()


ROOT = _find_root(PACKAGE)
