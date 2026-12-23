# CLI reference

[Symposion](../README.md) · [Documentation](README.md)

Run commands from the repository root. See [model configuration](configuration.md) before enabling paid requests.

## Quick start

Use Python 3.10+ from the repository root. The offline demo and tests use
only the standard library and three bundled passages.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python -m unittest -v
symposion run
```

Alternatively, install with `uv pip install -e .`. Run `symposion --help`
or `python -m symposion --help` to list commands. Editable installs resolve
the local .env and working data relative to the checkout. Wheel installs
use the current directory for those files.

## Debate options

The CLI runs Mill with BM25 retrieval and checked passage IDs.
The [agent API](30-agent-profile.md) binds a profile to a corpus and a private
in-memory session. Epictetus and Epicurus have [offline excerpts](31-philosopher-corpora.md).

Run `symposion import-classics --download` to build separate 20-section corpora.

Run `symposion debate --metrics` for a scripted retrieval preview. After import,
use `symposion debate --live --metrics "Can virtue alone secure happiness?"`
for [independent openings](32-independent-openings.md) with the configured model.
For a two-author [exchange](33-message-protocol.md), run
`symposion debate --topology decentralized --live --metrics --transcript runs/exchange.jsonl`.

Add `--structured-arguments` for the typed [argument graph protocol](34-structured-arguments.md).

Add `--peer-understanding` with structured arguments for a [private reading](36-peer-understanding.md) before each objection and reply.

Add `--dialogue-acts` to that configuration to [choose how to respond](37-dialogue-act-selection.md) after reading the peer.

Add `--belief-revision` with dialogue acts to [track private commitments](38-belief-revision.md) across completed rounds.

Add `--dynamic-termination --min-rounds 2 --max-rounds 5` with dialogue acts for [progress checks and bounded rounds](39-dynamic-termination.md). The opening counts as round one.

Run `symposion debate --topology centralized --metrics` for a [two-round chair-led debate](40-centralized-debate.md). The chair selects one peer claim and challenge per speaker.

Run `symposion debate --topology hybrid --metrics` to combine full peer openings with chair assignments.

Add `--matched-rounds` to any topology for [two structured turns per speaker](47-hybrid-debate.md), including private self-critique in independent mode.
Omit `--live` for a scripted preview. Use a new transcript path for each run.

## Named debate sessions

Run a scripted discussion, list local sessions and replay the saved result in a new process.

```bash
symposion debate --session pain-demo --topology hybrid
symposion debate --list-sessions
symposion debate --resume pain-demo --transcript runs/pain-replay.jsonl
```

Use a fresh name for each new discussion. The default local database is
`data/sessions/debates.sqlite3`. Pass `--session-db PATH` to select another file
on each command. The database includes plaintext private histories, public messages,
model settings and corpus paths. Runs without a session stay in memory.

For a live debate, add `--live` when creating it and when continuing an interrupted
run, for example `symposion debate --resume pain-live --live`. Resume restores
the question, participants, corpus locations, topology and model options. Keep the
same corpus files available. The first incomplete round runs again and can incur
new API charges. A completed session replays without model calls or credentials.
Metrics and transcript output include the restored rounds. Choose a new transcript
path for every export.

## Multi-turn chat

Run `symposion chat --trace` for an offline two-turn replay or
`symposion chat --live` for interactive dialogue after configuring a model.
Use `/history`, `/reset` and `/exit`. By default each live turn sends all previous
turns to the provider on up to six calls and requires fresh evidence.
Use `symposion chat --live --memory window --window-size 3 --trace` to send only
the last three completed turns (window default 5). `/history` retains all turns
until reset or the end of an unnamed session. Trace prints request contents and any reported token usage.
See [context selection](09-memory.md).

By default [chat](08-multi-turn.md) is in memory only. Run
`symposion chat --live --session freedom` again to resume a named conversation.
Named sessions store plaintext questions and answers in `data/sessions/chat.sqlite3`.
Use `/reset` and confirm with `yes` to clear the current named conversation.
The session name alone selects the history, even if you change providers or corpora.
See [persistent memory](10-persistence.md).

Add `--structured-memory` to live chat for one extra model call per completed
turn. Use `/memory` to inspect validated excerpts. Named sessions save them in
the same plaintext database and `/reset` clears both turns and excerpts.
Older turns are not backfilled. Recall is opt-in. With the semantic dependencies installed, run
`symposion chat --live --session freedom --memory window --window-size 3 --recall 2`
to send up to two older excerpts alongside the last three turns on each model
step. Named sessions cache embeddings in SQLite. Add `--structured-memory` to
also extract new memories. See [context injection](15-context-injection.md).
See [memory persistence](13-memory-persistence.md).

Try [semantic memory retrieval](14-semantic-retrieval.md) separately with
`.venv/bin/python examples/retrieve_memory.py` after installing the optional
dependencies with `.venv/bin/python -m pip install -e '.[semantic]'`.
The first run downloads multilingual-e5-small. Embedding inference runs locally.

## On-demand conversation tools

Use `symposion chat --live --agentic` to let the model choose between answering
from dialogue and researching Mill. Add `--memory window --window-size 1 --recall 2`
to offer one optional search of older structured memories per turn. Without
`--agentic`, recall remains automatic. See [routing and tool selection](21-agentic-routing.md).

## Runtime metrics

Use `symposion chat --live --metrics` for per-turn model usage on stderr.
Run `symposion evaluate costs runs/memory-only` or
`symposion evaluate costs runs/memory-answers` to analyze saved cases offline.
See [measurement scope and optional rates](20-cost-analysis.md).

See [evaluation commands](evaluation.md) for quality and cost comparisons.
