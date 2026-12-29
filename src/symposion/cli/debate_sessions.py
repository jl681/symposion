"""Named local debate sessions for the debate command."""

from pathlib import Path

from symposion.mas.config import OPTIONS, DebateConfig
from symposion.mas.persistence.checkpoint import RoundCheckpoint
from symposion.mas.persistence.storage import DebateStore, StoredParticipant
from symposion.paths import ROOT


def configure_sessions(parser):
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--session", metavar="NAME", help="Create a new persistent debate")
    group.add_argument("--resume", metavar="NAME", help="Continue or replay a saved debate")
    group.add_argument("--list-sessions", action="store_true", help="List saved local debates")
    parser.add_argument("--session-db", type=Path, help="Override the local debate SQLite path")
    # Distinguish omitted defaults from explicit overrides when resuming.
    parser.set_defaults(provider=None)


def open_sessions(args):
    if args.session is None and args.resume is None and not args.list_sessions:
        if args.session_db is not None:
            raise ValueError("--session-db requires --session, --resume or --list-sessions")
        return None
    path = args.session_db or ROOT / "data/sessions/debates.sqlite3"
    if args.transcript and args.transcript.resolve() == path.resolve():
        raise ValueError("Use separate database and transcript paths")
    if args.list_sessions:
        if any(getattr(args, key) is not None and getattr(args, key) is not False
               for key in (*OPTIONS, "agents", "question", "topology",
                           "directory", "transcript", "trace", "metrics")):
            raise ValueError("--list-sessions only accepts --session-db")
        if not path.exists():
            print("No saved debates.")
            return None
    if args.resume is not None and not path.exists():
        raise ValueError("Unknown debate for this user")
    store = DebateStore(path, "local")
    if args.list_sessions:
        names = store.list_debates()
        if not names:
            print("No saved debates.")
        for name in names:
            debate = store.load(name)
            print(f"{name} | {debate.status} | {debate.topology} | {debate.question}")
    return store


def restore_options(args, checkpoint) -> DebateConfig:
    debate = checkpoint.debate
    config = DebateConfig.from_saved(debate)
    if not config.live and debate.status != "completed":
        raise ValueError("Archived scripted sessions are read-only")
    if config.live and not args.live and debate.status != "completed":
        raise ValueError("Continuing this live session requires --live")
    saved = dict(config.options(config.model), agents=list(config.agents),
                 question=config.question, topology=config.topology)
    for key, value in saved.items():
        supplied = getattr(args, key)
        if supplied is not None and supplied is not False and supplied != value:
            raise ValueError(f"Saved session conflicts with {key.replace('_', '-')}")
    print(f"Session {debate.name!r} | {debate.status} | {checkpoint.store.path}")
    return config


def create_checkpoint(name, store, participants, config: DebateConfig, client):
    roster = tuple(StoredParticipant(p.profile, str(p.corpus.directory)) for p in participants)
    store.create(name, config.question, config.topology, roster, config=config.options(client.model))
    print(f"Session {name!r} | {store.path}")
    return RoundCheckpoint(store, name)
