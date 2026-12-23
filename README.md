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
