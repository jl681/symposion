"""Named local debate sessions for the debate command."""

from pathlib import Path

from symposion.mas.checkpoint import RoundCheckpoint
from symposion.mas.context_budget import MEMORY_OPTIONS, budget_from_config, memory_options
from symposion.mas.storage import DebateStore, StoredParticipant
from symposion.models.client import ENDPOINTS
from symposion.paths import ROOT


FLAGS = ("matched_rounds", "dynamic_termination", "belief_revision", "dialogue_acts",
         "peer_understanding", "structured_arguments", "live")
OPTIONS = ("provider", "model", "min_rounds", "max_rounds", *FLAGS, *MEMORY_OPTIONS)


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


def validate_config(config):
    if set(config) == set(OPTIONS).difference(MEMORY_OPTIONS):
        config = dict(config, **memory_options(None))
    if (set(config) != set(OPTIONS) or any(type(config[k]) is not bool for k in FLAGS)
            or not isinstance(config["provider"], str) or config["provider"] not in ENDPOINTS
            or not isinstance(config["model"], str)
            or any(config[k] is not None and type(config[k]) is not int
                   for k in ("min_rounds", "max_rounds"))):
        raise ValueError("Missing or invalid saved CLI configuration")
    if any(config[k] != v for k, v in memory_options(budget_from_config(config)).items()):
        raise ValueError("Missing effective memory limits in saved configuration")
    return config


def restore_options(args, checkpoint, profiles):
    debate = checkpoint.debate
    config = validate_config(debate.config)
    if config["live"] and not args.live and debate.status != "completed":
        raise ValueError("Continuing this live session requires --live")
    agents = [p.profile.agent_id for p in debate.participants]
    if any(key not in profiles for key in agents):
        raise ValueError("Unknown saved agent")
    saved = dict(config, agents=agents, question=debate.question, topology=debate.topology)
    for key, value in saved.items():
        supplied = getattr(args, key)
        if supplied is not None and supplied is not False and supplied != value:
            raise ValueError(f"Saved session conflicts with {key.replace('_', '-')}")
        setattr(args, key, value)
    print(f"Session {debate.name!r} | {debate.status} | {checkpoint.store.path}")


def create_checkpoint(args, store, participants, client):
    config = {key: getattr(args, key) for key in OPTIONS}
    config["model"] = client.model
    roster = tuple(StoredParticipant(p.profile, str(p.corpus.directory)) for p in participants)
    store.create(args.session, args.question, args.topology, roster, config=config)
    print(f"Session {args.session!r} | {store.path}")
    return RoundCheckpoint(store, args.session)
