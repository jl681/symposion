"""Serve the local debate API and live event streams."""

from pathlib import Path

from symposion.paths import ROOT


def configure(parser):
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--session-db", type=Path, default=ROOT / "data/sessions/debates.sqlite3")
    parser.add_argument("--allow-diagnostics", action="store_true",
                        help="Permit explicit requests for private speaker diagnostics")
    parser.add_argument("--allow-live", action="store_true", help="Allow explicitly requested paid model runs")


def main(args):
    try:
        import uvicorn
        from symposion.web.api import create_app
    except ImportError as exc:
        args.parser.error(f"Install the UI dependencies with uv pip install -e '.[ui]' ({exc})")
    if not 1 <= args.port <= 65535:
        args.parser.error("Expected a port between 1 and 65535")
    uvicorn.run(create_app(args.session_db, allow_live=args.allow_live,
                            allow_diagnostics=args.allow_diagnostics),
                host="127.0.0.1", port=args.port, proxy_headers=False)
