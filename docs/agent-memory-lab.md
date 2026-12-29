# Where to run the memory experiments

[Documentation](README.md) · [Architecture](architecture.md) · [CLI reference](cli-reference.md)

Use **Symposion** to follow a debate or inspect one speaker's turn. Use **Agent Memory Lab** to study how a chat remembers a user's changing views. The projects run independently.

| I want to… | Project and entry point | What persists |
| --- | --- | --- |
| Follow a Mill question through search, reading and citation | Symposion · [`symposion chat --trace`](single-agent-architecture.md) | Completed turns until reset or exit. `--window-size K` limits the history sent on each request. |
| Inspect what a speaker could see or resume a debate | Symposion · [`symposion debate`](cli-reference.md#named-debate-sessions) or the [workspace](user-guide.md#memory-inspector) | Named debates commit whole rounds to `data/sessions/debates.sqlite3` by default. |
| Reopen a Mill conversation, extract quotes or search older statements | Agent Memory Lab · `agent-memory-lab chat` | New named chats use the lab's own `data/sessions/agent-memory-lab.sqlite3`. |

## Try both offline

From an [installed Symposion checkout](cli-reference.md#quick-start), run the two-turn chat and a three-round debate. In the chat, the follow-up repeats a read to earn its citation. In the debate, look for `context.memory_chars` in round 3, when the opening falls outside the one-round window.

```sh
symposion chat --window-size 1 --trace
symposion debate --topology decentralized --structured-arguments \
  --peer-understanding --dialogue-acts --belief-revision \
  --memory recall --window-size 1 --metrics
```

**Agent Memory Lab is a separate checkout.** In the original workspace it sits beside Symposion. If you have only Symposion, the lab commands require that second project. From the Symposion root with both checkouts present, use Python 3.10+ and the lab's source directly.

```sh
cd ../agent-memory-lab
PYTHONPATH=src python3 -m agent_memory_lab memory-demo
PYTHONPATH=src python3 -m agent_memory_lab evaluate memory-retrieval --check-only
PYTHONPATH=src python3 -m agent_memory_lab evaluate routing --probes R05 R07
```

In the demo, nine turns survive a temporary database restart. M03 finds the original statement in T1 and the revision in T8. A second lookup reuses five cached vectors. The demo uses word counts and scripted responses. The other commands validate the dataset and preview routes. None require model weights, credentials or a real chat database.

## Command and source map

For the installed lab CLI, follow `README.md` in **agent-memory-lab** in its own virtual environment. Its `docs/migration.md` records the extraction boundary.

| Earlier Symposion feature | Current location |
| --- | --- |
| Named chat, `/memory`, `--structured-memory`, `--agentic`, `--recall K` | `agent-memory-lab chat` with the original chat flags. The optional `.[semantic]` extra belongs to the lab. |
| Extraction, E5 ranking, answer quality, routes and chat costs | `agent-memory-lab evaluate` followed by `extraction`, `memory-retrieval`, `memory-answers`, `routing` or `costs`. |
| `symposion.memory`, encoder, chat fixtures | Lab paths under `src/agent_memory_lab/` include `memory/`, `models/embeddings.py`, `data/memory_pilot.json` and `data/routing_pilot.json`. |
| Mill corpus ranking | [`symposion evaluate retrieval`](07-retrieval-evaluation.md) measures BM25 passage retrieval. |
| Debate isolation, selection, ablation, grading and cost | [`symposion evaluate`](cli-reference.md#memory-isolation-evaluation) retains `memory-isolation`, `debate-memory-retrieval`, `debate-memory-ablation`, `debate-memory-judge` and `debate-memory-costs`. |

Debate `--session`, `--resume` and [`--memory` modes](cli-reference.md#debate-memory) still belong to Symposion. Recall selects authorized records using source references and lexical overlap within a character budget. It requires no E5 installation.

## Lessons and open work

Open `docs/README.md` in **agent-memory-lab** for the runnable Phase 01 lessons. The filenames and numbering match the [historical notes](README.md#phase-01-memory-lab). Open experiments belong in the lab's `TODO.md`.

| Study | Lessons in the lab | Follow-up |
| --- | --- | --- |
| 01.4.3–4 · Write and retrieve | 10–15 and `memory-retrieval.md` | Named-session ownership, legacy data migration, extraction failures, attribution and ranking stale or unrelated claims |
| 01.4.4.5 · Evaluate | 16–20 | Compare raw turns with excerpts, vary metadata and audit grading reliability |
| 01.4.5 · Decide when to recall | 21–28 | Test scope, ranking and actual evidence use separately on R05 and R07. Investigate the optional encoder's macOS crash in isolation. |
| 01.6 · Review | 29 and `single-agent-architecture.md` | Revisit the R07 comparison and the original pilot results |

Symposion retains [turns and windows](09-memory.md), [tool execution](26-tool-registry.md), [recovery](27-action-recovery.md), [task goals](28-task-intent.md) and the [MAS evaluation backlog](../TODO.md#deferred--mas-memory-evaluation-follow-ups).

## Existing data and historical source

Leave any earlier `data/sessions/chat.sqlite3` in place. Neither current CLI automatically imports it. A matching session name in the lab starts a separate history. No conversations, credentials, downloaded books, model weights or past runs were transferred. Configure live providers separately. Live generation, extraction and judging can incur fees.

The local annotated tag `pre-single-agent-memory-split` captures the original source, lessons and synthetic pilots at `91e8ff1`. It excludes local databases. From a Symposion checkout containing the tag, inspect the old implementation without switching branches.

```sh
git show pre-single-agent-memory-split:src/symposion/memory/storage.py
```
