"""Rank synthetic Chinese memories or read one existing SQLite session."""

import argparse
import sqlite3
from contextlib import ExitStack, closing

from symposion.agent.actions import Answer
from symposion.agent.chat import SESSION_DB
from symposion.agent.dialogue import Turn
from symposion.agent.embedding_cache import CachedEncoder
from symposion.agent.semantic_retrieval import retrieve_memories
from symposion.agent.storage import SessionStore, read_memories
from symposion.agent.structured_memory import Commitment, Memory, MemoryKind
from symposion.models.embeddings import MultilingualE5
from symposion.paths import ROOT

DEMO_DB = ROOT / "runs/retrieval-demo.sqlite3"


def sample():
    quotes = [
        "我认为人生的最终目标是获得幸福和快乐。",
        "每个人都有权自己决定怎样生活，政府不该随意干涉。",
        "我觉得财富应该在社会成员之间公平分配。",
        "道德行为的价值取决于行动者的动机。",
    ]
    return [Memory(i, MemoryKind.CLAIM, quote, "user", Commitment.ENDORSED, "question")
            for i, quote in enumerate(quotes, 1)]


def prepare_demo():
    """Keep synthetic turns separate from the user's conversation database."""
    store = SessionStore(DEMO_DB, "demo")
    turns = store.load()
    for memory in sample():
        if memory.turn_id > len(turns):
            store.append(Turn(memory.quote, Answer("Example?", "Example", "Example", ("demo",))))
        store.save_memories(memory.turn_id, [memory])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", nargs="?", default="我对个人自由和国家权力的边界有什么看法？")
    parser.add_argument("--encoder", choices=["e5"], default="e5")
    parser.add_argument("--session", help="Read previously extracted memories")
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--cache", action="store_true", help="Save and reuse memory vectors in SQLite")
    args = parser.parse_args()
    if args.session is not None and not args.session.strip():
        parser.error("Session name cannot be blank")
    name = args.session.strip() if args.session else "demo"
    path = SESSION_DB if args.session else DEMO_DB
    try:
        with ExitStack() as stack:
            if args.session is None and not args.cache:
                memories = sample()
            else:
                if args.session is None:
                    prepare_demo()
                elif not path.is_file():
                    parser.error(f"No chat database at {path}. Run symposion chat --live "
                                 f"--session {name!r} --structured-memory and complete a turn, "
                                 "or omit --session to use sample memories.")
                mode = "rw" if args.cache else "ro"
                db = stack.enter_context(closing(sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True)))
                memories = read_memories(db, name)
            if not memories:
                print(f"No structured memories in {name!r}. Complete a turn with "
                      f"symposion chat --live --session {name!r} --structured-memory")
                return
            encode = MultilingualE5()
            if args.cache:
                encode = CachedEncoder(db, name, encode.cache_key, encode)
                memories = encode.memories
            hits = retrieve_memories(args.question, memories, encode, top_k=args.top_k)
            if args.cache:
                print(f"Cache hits: {encode.hits} | New vectors: {len(memories) - encode.hits}")
    except (ValueError, RuntimeError, OSError, sqlite3.Error) as exc:
        parser.error(str(exc))
    print(f"{args.encoder} | {len(memories)} memories | {args.question}")
    for hit in hits:
        m = hit.memory
        print(f"{hit.score:.4f} | Turn ID {m.turn_id} | {m.subject}/{m.commitment.value} | {m.quote}")


if __name__ == "__main__":
    main()
