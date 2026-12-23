# Symposion

A multi-agent system for philosophical dialogue and intellectual exploration.

The CLI runs Mill with BM25 retrieval and checked passage IDs.
The [agent API](docs/30-agent-profile.md) binds a profile to a corpus and a private
in-memory session. Epictetus and Epicurus have [offline excerpts](docs/31-philosopher-corpora.md).
Run `symposion import-classics --download` to build separate 20-section corpora.
Run `symposion debate --metrics` for a scripted retrieval preview. After import,
use `symposion debate --live --metrics "Can virtue alone secure happiness?"`
for [independent openings](docs/32-independent-openings.md) with the configured model.
For a two-author [exchange](docs/33-message-protocol.md), run
`symposion debate --topology decentralized --live --metrics --transcript runs/exchange.jsonl`.
Add `--structured-arguments` for the typed [argument graph protocol](docs/34-structured-arguments.md).
Add `--peer-understanding` with structured arguments for a [private reading](docs/36-peer-understanding.md) before each objection and reply.
Add `--dialogue-acts` to that configuration to [choose how to respond](docs/37-dialogue-act-selection.md) after reading the peer.
Add `--belief-revision` with dialogue acts to [track private commitments](docs/38-belief-revision.md) across completed rounds.
Add `--dynamic-termination --min-rounds 2 --max-rounds 5` with dialogue acts for [progress checks and bounded rounds](docs/39-dynamic-termination.md). The opening counts as round one.
Run `symposion debate --topology centralized --metrics` for a [two-round chair-led debate](docs/40-centralized-debate.md). The chair selects one peer claim and challenge per speaker.
Run `symposion debate --topology hybrid --metrics` to combine full peer openings with chair assignments.
Add `--matched-rounds` to any topology for [two structured turns per speaker](docs/47-hybrid-debate.md), including private self-critique in independent mode.
Omit `--live` for a scripted preview. Use a new transcript path for each run.

Preview the [topology pilot](docs/48-topology-evaluation.md) with
`symposion evaluate topology --repeat 2`. Add `--live --output runs/topology-pilot`
to run 24 debates and record transcripts, completion, repairs and model usage.
Build [offline evaluation samples](docs/49-evaluation-dataset.md) with
`symposion evaluate topology-dataset --run runs/topology-pilot --output runs/topology-dataset`.
Inspect the [grading rubric](docs/50-evaluation-rubric.md) offline with
`symposion evaluate topology-rubric --dataset runs/topology-dataset`.
Preview [blind grading](docs/51-blind-judge.md) with
`symposion evaluate topology-judge --dataset runs/topology-dataset`.
Add `--live --output runs/topology-judge --limit 5` for a paid pilot with
`deepseek-v4-pro`. Add `--resume` and remove the limit to grade the remaining samples.
Compare [paired quality changes](docs/52-quality-improvement.md) offline with
`symposion evaluate topology-quality --dataset runs/topology-dataset --judge runs/topology-judge --run runs/topology-pilot --output runs/topology-quality`.
Audit [debate costs](docs/53-topology-costs.md) offline with
`symposion evaluate topology-costs --run runs/topology-pilot --output runs/topology-costs`.
Add `--dataset runs/topology-dataset --judge runs/topology-judge` to compare costs against
paired quality changes and report judge usage separately.

Freeze [shared openings and evidence](docs/54-fixed-opening-evidence.md) offline with
`symposion evaluate topology-freeze --run runs/topology-pilot --output runs/topology-fixed`.
Preview with `symposion evaluate topology --fixed-inputs runs/topology-fixed`.
Add `--live --output runs/topology-replay` to generate new assignments and second turns.
Each author can cite only the passages in their own opening. The four deliveries share one opening grade per author and repetition.
Add `--communication-ablation` to that fixed-input command for the
[paired communication experiment](docs/55-communication-ablation.md). It shares one chair
decision per opening pair and compares full peer context with an excerpt, then assigned
with self-selected claims. Use a separate output directory for each experiment.
Compare [equal token budgets](docs/56-equal-budget.md) offline with
`symposion evaluate topology-budget --run runs/topology-ablation-01 --budgets 35000 40000 45000`.
Add `--token-budget 40000` to a new fixed-input communication ablation to stop after
each request that exceeds the allowance. The crossing request still incurs usage.
Run `topology-budget` on that directory without `--budgets` and supply its matching
`--dataset` and `--judge` directories for paired quality.

[中文学习笔记](docs/README.md) · [Single-agent review](docs/29-single-agent-review.md) · [MAS experiment design](docs/mas-experiment.md) · [Deferred work](TODO.md)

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

## Runtime events

Run a three-round scripted debate offline. The example writes one JSON event
per line to stdout and sends console traces to stderr.

```bash
PYTHONPATH=src python3 examples/runtime_events.py
```

Pass `on_event=callback` to any topology runner to receive a frozen
[RuntimeEvent](src/symposion/mas/events.py). Use `event.to_dict()` for JSON.
The callback runs synchronously. Keep it short and enqueue work for slow
consumers. A callback exception detaches that observer for the rest of the run.

- Version 1 uses `(run_id, sequence)` for ordering within an execution. Sequence
  starts at 1. Resume keeps `debate_id`, starts a new run and reports the last
  committed round in `debate.resumed`. It does not publish old messages again.
- Tool events describe executed handlers. Rejected decisions and answer retries
  have separate events. Agent completion is provisional until `round.committed`.
  A failed round emits no publications or belief changes.
- `message.published` carries routing references only. Its round is the commit
  round, including for chair assignments based on earlier openings. Independent
  contributions have no recipients and produce no publication events.
- Treat this as session-local telemetry. It excludes prompts, tool arguments,
  message bodies, private reasoning and exception text. Check access before
  exposing metadata or resolving references. Recover committed state from the
  checkpoint if events are missed. The observer has no durable delivery guarantee.

## Browser workspace

From a source checkout with Node.js and npm, build the React workspace before
starting the local API. The build includes the fonts and illustrations.

```bash
uv pip install -e '.[ui]'
npm --prefix frontend ci
npm --prefix frontend run build
symposion serve
```

Open [the workspace](http://127.0.0.1:8000/). Search saved sessions by name
or question, expand structured arguments, and jump from a citation to a round.
The inspector shows the configured topology and a round index. On narrow screens,
open either panel from the toolbar. Examples stay separate from saved sessions.

1. Choose **New debate** in the library. Give it a unique name, choose two
   speakers and a topology, then select **Start debate**. **Scripted preview**
   saves a session using a fixed question and excerpts without provider calls.
2. Expand **Recent activity** to see up to 50 recent events for the current
   run. Answers appear after a full round commits. Switching sessions or
   closing the page leaves the worker running. Reopen a session from the
   library or bookmark its URL. Refresh to discover sessions created elsewhere.
3. For a **Paused** session, use **Resume** to retry from the last committed
   round. An unfinished round runs again. Check that no separate CLI or
   server is still working on the same session before resuming.

For custom questions, configure credentials and corpora as for the CLI and
start the server with `symposion serve --allow-live`. Choose **Live model**,
review the provider and model, and confirm paid usage. A live resume uses
the saved configuration and requires fresh confirmation.

For development, keep the API on port 8000 and run
`npm --prefix frontend run dev` in another terminal. Vite proxies API requests and SSE.
Without a built workspace the server still provides the API and its docs.
The separate `symposion ui` command continues to serve offline evaluation replay.

### Metrics and execution timeline

Open **Metrics** in a saved debate. **Committed usage** sums LLM calls, LLM time and token counts across saved rounds, including rounds from before a resume. Speaker totals already include peer reading, dialogue act selection and belief revision. Chair and progress assessment meters count separately. Uncommitted attempts can consume tokens, so these totals cannot be used for billing. A dash indicates missing data.

**Execution timeline** shows up to 512 buffered events from the latest run. Recent activity shows the latest 50. Sort events or filter for retries, rejected decisions and failures. Times start at zero on resume. Durations appear when both endpoints are available. Spans can overlap or nest. Restarting the server clears the event buffer.

**Round breakdown** compares speaker turn time with coordination LLM time. Expand a row for cache counts, request errors and available recovery counters. Select a round to return to its discussion.

### Argument graph and belief evolution

Open **Arguments** when a session has committed structured answers. Select
a speaker and round. Each row groups the premises supporting one inference
and its conclusion. Select a claim for its text, basis and verified citations,
or select an inference for its warrant. A repeated ID within the same argument
denotes the same node. Questions appear separately. Follow a peer target or
chair focus to the original message and node. The graph represents the
speaker's reasoning and does not evaluate its soundness.

For a private timeline, start a trusted local server with
`symposion serve --allow-diagnostics`. Create a **Decentralized** session
with **Belief revision** enabled. In **Arguments**, choose **Reveal private
history** for one speaker through the selected round. The timeline groups
explicit decisions by opening commitment. Follow **Source** to its supporting
claim or **Trigger** to the peer argument. A withdrawal keeps the former claim
inactive. Scripted runs retain their opening beliefs. Untracked sessions have
no timeline. Changing speaker or round closes the history.

Run `node --test frontend/tests/*.test.mjs` on Node 24 to test graph links
and message routing.

### Interactive topology

In **Inspector → Overview**, follow the latest committed round or select
a specific round. Select a portrait to filter incoming and outgoing routes.
Select an arrow or the corresponding keyboard-accessible row to inspect the
message ID, thesis or assignment excerpt. Follow the source link to the
original contribution. The active speaker indicator tracks live work only
while following the latest round. Arrows represent committed recipients,
so an interrupted round cannot add speculative routes.

| Topology | Opening routes | Later routes |
| --- | --- | --- |
| Independent | None | None |
| Decentralized | Speaker to peer | Speaker to peer |
| Centralized | Speaker to chair | Chair to speaker |
| Hybrid | Speaker to chair and peer | Chair to speaker |

A hybrid opening with two speakers gives two messages and four deliveries.
Chair assignments appear when the response round commits, even if their IDs
refer to the opening. The map shows routing, not proof of how a reader used
a message.

### Agent Inspector

In a saved session, choose **Inspector → Agent** to follow a speaker in the
latest round. Select **Inspect** on a contribution to pin its speaker and
round. Examples have no execution history. Live tool states come from the
recent event buffer. After commit, the panel reads the saved tool sequence
and resolves cited passages against the checkpoint's corpus fingerprint.
If the corpus is missing or has changed, citation IDs remain available.
The checkpoint does not retain search terms, hit lists or every read ID.

Private diagnostics are off by default. On a trusted local machine, start
`symposion serve --allow-diagnostics` and choose **Reveal private diagnostics**
for a committed contribution. The flag is independent of `--allow-live`.
It permits any caller with access to that local server to explicitly request
the saved peer interpretation, dialogue act and revision fields for that
owner's sessions. Switching speakers or rounds hides the previous selection.
No model call is needed. The API excludes prompts and raw private envelopes.

## Local debate API and live streaming

Install the optional dependencies and start a single loopback server.

```bash
uv pip install -e '.[ui]'
symposion serve --port 8000
```

Open [API docs](http://127.0.0.1:8000/docs) or run this offline example in
another terminal. Use a new name for each run.

```bash
base=http://127.0.0.1:8000
events=$(curl -fsS "$base/api/debates" -H 'Content-Type: application/json' \
  -d '{"name":"pain-demo-01","topology":"hybrid"}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["events_url"])')
curl -N "$base$events"
curl -fsS "$base${events%/events}" | python3 -m json.tool
```

The server shares the CLI's local SQLite catalog. Use `--session-db PATH` for
a separate workspace. The API is for one trusted local user. There is no login.
Keep it on loopback without a public proxy. All callers have the server's local
identity. Browser requests must be same-origin. The server does not accept
client-selected user IDs, corpus paths, credentials or database paths.

| Method and path | Behavior |
| --- | --- |
| `GET /api/workspace` | Read available speakers, providers, scripted question and server permissions. |
| `GET /api/debates` | List sessions. `active` indicates a worker on this server. A stored `running` session with no worker may have been interrupted. |
| `POST /api/debates` | Create a named session and start execution. HTTP 202 includes `debate_id` and `events_url`. |
| `GET /api/debates/{id}` | Read a committed snapshot with speaker answers, routing information and per-round metrics. Private readings, revisions and prompts are excluded. |
| `GET /api/debates/{id}/rounds/{round}/agents/{agent}` | Read committed tool names and verified cited passages. |
| `POST /api/debates/{id}/rounds/{round}/agents/{agent}/diagnostics` | Requires `--allow-diagnostics` and JSON `{"confirm":true}` for this contribution. |
| `POST /api/debates/{id}/rounds/{round}/agents/{agent}/beliefs` | Requires `--allow-diagnostics` and a separate `{"confirm":true}` to return that speaker's committed history through this round. |
| `GET /api/debates/{id}/events` | Subscribe to JSON messages over SSE. Disconnecting does not cancel the worker. |
| `POST /api/debates/{id}/resume` | Send `{}` for an interrupted scripted session. Active or completed runs return 409. |

Offline runs use the built-in question and excerpts. To enable paid requests,
start with `symposion serve --allow-live` and explicitly send `"live": true` on
creation or resume. Configure credentials and import the corpora as for the CLI.
Custom questions require live mode. Resume may repeat an incomplete round and
incur new charges. Run only one writer per debate across the CLI and server.

### SSE client contract

Use `EventSource.onmessage` and parse `event.data` as JSON. Refresh the snapshot
on `round.committed`. Close the client on `debate.completed`, `debate.failed` or
`stream.failed`. Reconnecting with `Last-Event-ID: <run_id>:<sequence>` returns
only later events. The last terminal cursor returns HTTP 204. Idle connections
receive heartbeat comments every 15 seconds.

A single process retains the latest 512 events for up to 32 sessions and runs
up to four debates at a time. On `stream.reset`, refresh the SQLite snapshot.
For `expired_cursor` with `active: true`, keep listening from the new cursor.
Otherwise close the stream and open a fresh subscription if the snapshot shows
an active worker. Restarting the server clears telemetry. Use the resume endpoint
only when the debate itself needs to continue.

## Debate replay UI

Run `symposion ui` to generate [the local viewer](runs/symposion.html) from available
pilot, communication ablation and budget runs (the recorded 01 batches). Open the HTML
file in a browser. Select a debate, play its stages or use the arrow keys. The comparison
table links to the first failure or final response. Regenerate after recording new data.

For another completed experiment use `symposion ui --run runs/my-run --output runs/my-run.html`.
Include matching `--dataset` and `--judge` directories to show scores and reasons.
The offline file embeds the selected transcripts and grades. Keep it private.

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

## Multi-turn chat

Run `symposion chat --trace` for an offline two-turn replay or
`symposion chat --live` for interactive dialogue after configuring a model.
Use `/history`, `/reset` and `/exit`. By default each live turn sends all previous
turns to the provider on up to six calls and requires fresh evidence.
Use `symposion chat --live --memory window --window-size 3 --trace` to send only
the last three completed turns (window default 5). `/history` retains all turns
until reset or the end of an unnamed session. Trace prints request contents and any reported token usage.
See [context selection](docs/09-memory.md).

By default [chat](docs/08-multi-turn.md) is in memory only. Run
`symposion chat --live --session freedom` again to resume a named conversation.
Named sessions store plaintext questions and answers in `data/sessions/chat.sqlite3`.
Use `/reset` and confirm with `yes` to clear the current named conversation.
The session name alone selects the history, even if you change providers or corpora.
See [persistent memory](docs/10-persistence.md).

Add `--structured-memory` to live chat for one extra model call per completed
turn. Use `/memory` to inspect validated excerpts. Named sessions save them in
the same plaintext database and `/reset` clears both turns and excerpts.
Older turns are not backfilled. Recall is opt-in. With the semantic dependencies installed, run
`symposion chat --live --session freedom --memory window --window-size 3 --recall 2`
to send up to two older excerpts alongside the last three turns on each model
step. Named sessions cache embeddings in SQLite. Add `--structured-memory` to
also extract new memories. See [context injection](docs/15-context-injection.md).
See [memory persistence](docs/13-memory-persistence.md).

Try [semantic memory retrieval](docs/14-semantic-retrieval.md) separately with
`.venv/bin/python examples/retrieve_memory.py` after installing the optional
dependencies with `.venv/bin/python -m pip install -e '.[semantic]'`.
The first run downloads multilingual-e5-small. Embedding inference runs locally.

## Repository map

| Location | Responsibility |
| --- | --- |
| `src/symposion/agent/{runtime,state,actions}.py` | State, actions and the execution loop |
| `src/symposion/agent/policy.py`, `src/symposion/models/client.py` | Response parsing and provider adapters |
| `src/symposion/agent/tool_registry.py`, `src/symposion/agent/execution.py` | [Tool registration, availability and batch rules](docs/26-tool-registry.md) |
| `src/symposion/agent/dialogue.py` | Turn execution, model decisions and answer validation |
| `src/symposion/agent/turn_request.py` | Step-specific messages, evidence and tool schemas |
| `src/symposion/agent/recovery.py` | Retrieval feedback, conflicting calls and answer correction requests |
| `src/symposion/agent/session.py` | Coordinates history, recall and writes for one conversation |
| `src/symposion/domain/` | Shared profiles, answers, completed turns and argument graphs |
| `src/symposion/memory/{history,extraction,structured}.py` | History windows, candidate extraction and source validation |
| `src/symposion/memory/{intent,retrieval}.py` | Recall constraints and semantic ranking |
| `src/symposion/memory/{storage,embedding_cache}.py` | SQLite chat sessions, validated excerpts and cached vectors |
| `src/symposion/knowledge/corpus.py`, `src/symposion/knowledge/retrieval.py` | Corpus access and BM25 ranking |
| `src/symposion/knowledge/ingestion.py`, `src/symposion/knowledge/import_mill.py` | Full books and the chapter-only teaching exercise |
| `data/` | [Corpus inputs, fixtures and rebuild instructions](data/README.md) |
| `tests/` | Offline unittest suite |
| `docs/` | Lessons and experiment design |

## Model configuration

Set DEEPSEEK_API_KEY in the project .env (copy .env.example if missing).
The shell's DeepSeek key is ignored. Default: deepseek-flash.
Use `--model deepseek-v4-pro` for Pro or `--provider openai` for OpenAI
with shell variables OPENAI_API_KEY and OPENAI_MODEL.

For [MiniMax China](https://platform.minimax.cn/docs/api-reference/text-openai-api),
set `MINIMAX_API_KEY` in the project `.env`. The default is `MiniMax-M4`.
Override it with `MINIMAX_MODEL` in the same file or use `--model` for one run.
The adapter prompts for one function call and validates the response locally.

```sh
symposion policy --provider minimax --preview
symposion run --provider minimax --live
```

Live retrieval prefers data/processed/mill when present.
See [model configuration](docs/06-model-adapter.md).

## Lesson 1 · Single-agent execution

Run `symposion demo` and `python3 -m unittest -v` with Python 3.10+.
The offline policy handles one fixed question. It demonstrates control flow
without a model or API key. Follow `run` from an empty state through a
`Read` action to an observation and then an `Answer`. Try setting
`max_steps=1` to see why a successful read does not guarantee completion.

The [Mill excerpt](https://www.gutenberg.org/files/11224/11224-h/11224-h.htm)
is primary text. The interpretation and application are scripted examples.
The runtime verifies citation access only. Future experiments below are planned.

## Lesson 1.2 · Model-driven decisions

Run `symposion policy --preview` offline. For a live run,
use `symposion policy "Your question"` after configuration.
Up to three requests send the question and retrieved context to the selected provider
and may incur charges. See the [lesson](docs/02-llm-policy.md).

## Lessons 1.3.1–2 · Standalone retrieval

Search three bundled Mill passages with `symposion search "opinion"`.
Read a full passage with `symposion read mill_on_liberty_ch2_p3`.
The [lesson](docs/03-knowledge-retrieval.md) covers scoring and optional
Chapter II imports. The earlier demos keep their original fixture.

## Lesson 1.3.3 · Agentic retrieval

Run `symposion run --trace` for scripted decisions with real
local BM25 results. Use `--live` with the model settings above for up to
six billable provider calls including the question, queries and passages.
See the [walkthrough](docs/04-agentic-retrieval.md).

## Lesson 1.3.4 · Corpus ingestion

Run `symposion ingest --download` to fetch missing Mill texts and build a
new corpus, or omit the flag to use local UTF-8 files in `data/raw/mill`.
Search with `symposion search --directory data/processed/mill "opinion"`.
Use `--directory data/processed/mill` with the live agent to select this corpus.
See [source formats and validation](docs/05-ingestion.md).

## Retrieval evaluation

After building the full Mill corpus, run `symposion evaluate retrieval` for
pooled silver-label metrics. Run `symposion annotate` to generate an offline
review page. Open the HTML, review ten candidates per question and export
the TSV. Run `symposion evaluate retrieval --labels human --reviews ~/Downloads/qrels.tsv`
to score fully reviewed questions. See the [evaluation lesson](docs/07-retrieval-evaluation.md).

## Memory answer evaluation

After the [memory retrieval pilot](docs/18-memory-retrieval-evaluation.md), preview
the frozen comparison with `symposion evaluate memory-answers`. Use `--live`
to generate answers and optionally `--judge-model MODEL` to grade them.
See the [experiment and checkpoint guide](docs/19-memory-answers.md).

## Runtime metrics

Use `symposion chat --live --metrics` for per-turn model usage on stderr.
Run `symposion evaluate costs runs/memory-only` or
`symposion evaluate costs runs/memory-answers` to analyze saved cases offline.
See [measurement scope and optional rates](docs/20-cost-analysis.md).

## On-demand conversation tools

Use `symposion chat --live --agentic` to let the model choose between answering
from dialogue and researching Mill. Add `--memory window --window-size 1 --recall 2`
to offer one optional search of older structured memories per turn. Without
`--agentic`, recall remains automatic. See [routing and tool selection](docs/21-agentic-routing.md).

Preview the fixed routing cases with `symposion evaluate routing`. Add
`--live --repeat 3 --output runs/routing-baseline` to evaluate the agent against
the pilot history. See [routing metrics and limitations](docs/23-routing-evaluation.md).
