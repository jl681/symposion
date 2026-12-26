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

### Debate memory

The [speaker's answer context](memory-evolution.md#what-fits-in-the-answer-context) can use three modes.

| Option | What the speaker receives |
| --- | --- |
| `--memory full` (default) | All prior turns and delivered peer messages allowed by the topology. |
| `--memory window` | The most recent `--window-size N` rounds of each, default 1. |
| `--memory recall` | The same window plus authorized older records. Defaults are 1 round, `--memory-top-k 3` historical records and `--max-memory-chars 2048` serialized characters. |

Try the three-round preview without a provider account.

```bash
symposion debate --topology decentralized --structured-arguments \
  --peer-understanding --dialogue-acts --belief-revision \
  --memory recall --window-size 1 --memory-top-k 3 --max-memory-chars 2048 --metrics
```

Read `context.memory_chars` in the window and recall metrics. The example first has older material in round 3. A value of zero means the request contains no extra memory array. The character limit covers that array, including sources. Active beliefs use the same character budget and do not consume history slots. All limits must be positive. Plain exchanges produce no structured records to recall. One- and two-round debates already fit in the smallest window.

Use `--trace` locally to inspect the request. It can contain private interpretations and provisional revisions. Keep trace output private.

### Memory isolation evaluation

Run `symposion evaluate memory-isolation` offline. Add `--output runs/memory-isolation-01` with a new directory to save `summary.json` and `per_check.jsonl`. The evaluator uses bundled passages, fixed model responses and a temporary SQLite database. It sends no provider requests and leaves existing sessions untouched.

The [fixtures](../src/symposion/evaluation/isolation_cases.py) mark public claims, questions, endorsements, private readings, revision reasons and dialogue goals. The [evaluator](../src/symposion/evaluation/memory_isolation.py) checks requests at the model boundary, published messages, runtime events and the public session snapshot including metrics. It also replays committed prefixes through candidate filtering and ranking with extra records from a different user, debate or round.

| Scenario | Expected visibility |
| --- | --- |
| Independent | Each speaker sees only its own opening during self-critique. |
| Centralized | The Chair sees both openings. Each speaker gets one peer excerpt. Neither speaker can retrieve the joint agreement without seeing both endorsements. |
| Hybrid | Both speakers receive the peer graph and their assigned focus. The Chair's rationale stays private. |
| Decentralized | With a one-round window and four recall slots, round 3 includes the speaker's own older reading, two public questions and one joint agreement. The progress assessor receives public arguments only. |
| Rollback and resume | A failed round 3 write publishes nothing. After a second user reuses the session name and the first user starts a fresh debate, reopening the original resumes from round 2. |

Exit status 1 means a check failed. Inspect `failures` for the phase, round, actor and surface. `unauthorized_hits` and `missing_controls` count distinct unexpected and missing markers per check. The same marker can appear in several checks. A false `valid` indicates a failed structural check such as an unexpected commit. Reports omit marker text and prompts. These checks detect exact marker exposure in the fixtures. Live paraphrases and answer quality require separate evaluation.

### Debate memory retrieval evaluation

Run the [offline retrieval pilot](evaluation.md#debate-memory-retrieval) to compare ranked history with the evidence in the speaker's first answer request. The single-agent command `evaluate memory-retrieval` uses a separate chat dataset.

```sh
symposion evaluate debate-memory-retrieval --output runs/debate-memory-retrieval-01
symposion evaluate debate-memory-retrieval --max-memory-chars 400 --output runs/debate-memory-retrieval-400
symposion evaluate debate-memory-retrieval --probes D09 D10 D13 --top-k 1
```

The defaults are `--window-size 1 --top-k 3 --max-memory-chars 2048`. Each limit must be positive. Omit `--probes` to run all 16 cases. The command prints a summary and optionally writes `summary.json` and `per_probe.jsonl` to a new directory. It uses no model, embedding service, private session or downloaded corpus.

Exit status 1 flags an integrity failure such as an unauthorized record, an obsolete belief presented as current, a mismatched source or unexpected packing. Inspect the affected probe's `errors`. Ordinary retrieval misses and irrelevant hits are quality measurements and still exit successfully.

### Debate memory ablation

Use [fixed debate prefixes](evaluation.md#fixed-debate-prefix-and-memory-ablation) to compare three versions of the same response. The offline preview checks every request before generation. To try this from a clean checkout, first create a scripted transcript with the bundled corpora.

```sh
symposion debate --agents epictetus epicurus --topology decentralized \
  --structured-arguments --peer-understanding --dialogue-acts --belief-revision \
  --transcript runs/prefix-demo.jsonl
symposion evaluate debate-memory-ablation --transcript runs/prefix-demo.jsonl --round 3
```

For a live experiment, supply local structured decentralized transcripts with peer readings and dialogue acts. Belief revision is optional. This example uses the two transcripts from the pilot. Substitute your own paths as needed.

```sh
symposion evaluate debate-memory-ablation \
  --transcript runs/beliefs-02.jsonl runs/acts-01.jsonl --round 3 \
  --provider deepseek --model deepseek-flash --output runs/debate-memory-ablation-02
```

The command prints a free preview. With `--output`, it also freezes a new private directory. Add `--live --resume` to the same command to pay for generation from that preview or continue missing trials. Use `--live` alone with a new directory to freeze and generate in one run. Each source schedules two speakers × three conditions × `--repeat` (default 1). Corrections can add requests. The default window, history slots and recall limit are `--window-size 1 --top-k 3 --max-memory-chars 2048`. Use `--directory` to override the parent folder of the speaker corpora.

Keep the directory private. The manifest includes speaker histories, private readings, decisions, revisions and evidence. Live requests send the selected speaker's view to the configured provider. Each completed trial gets a file, including failures. Resume checks the original inputs, settings, request fingerprints and saved files before sending anything. Exit status 1 reports failed trials even on resume. Check `summary.json` for filenames. The runner preserves failures to avoid selecting only successful answers.

### Debate memory judge

Preview the [memory-aware rubric](evaluation.md#memory-aware-blind-judge) against a finished ablation. Every scheduled trial needs a saved result. Failed generations count toward coverage and receive no score.

```sh
symposion evaluate debate-memory-judge --run runs/debate-memory-ablation-01
```

For a paid run, use a new output directory. Start with one sample if you want to inspect the grades.

```sh
symposion evaluate debate-memory-judge --run runs/debate-memory-ablation-01 \
  --provider deepseek --judge-model deepseek-v4-pro --live --limit 1 \
  --output runs/debate-memory-grades
```

Remove `--limit 1` and add `--resume` to finish. A preview with `--output` also supports `--live --resume`. Each sample gets one request and at most one automatic correction after invalid output. A request error stops the run after checkpointing. Resume skips accepted and exhausted grades. Exit status 1 on a live run indicates exhausted grades. The summary separates generation failures, judge failures and pending samples.

Live grading sends the question, speaker identities, earlier public arguments available to that speaker, selected target, dialogue act, applicable commitments and proposed revision, frozen primary texts and one candidate. The judge receives no condition label, private reading, decision rationale, retrieval selection or metrics. Keep the local sample mapping and results private.

For the original list-format pilot only, `--recover-from runs/debate-memory-judge-01` previews a separate run using paired evidence fields. Supply the same ablation and judge settings. Adding `--live --output NEW_DIRECTORY` authorizes **one additional request per exhausted sample**. Keep `--recover-from` when resuming that directory. Its results carry all earlier attempts forward, so count only the combined directory when totaling costs.

### Debate memory costs

Run the [cost and effectiveness analysis](evaluation.md#debate-memory-cost-and-effectiveness) offline. No API key, source transcript or new generation is needed.

```sh
symposion evaluate debate-memory-costs \
  --run runs/debate-memory-ablation-01 \
  --judge runs/debate-memory-grades \
  --output runs/debate-memory-costs
```

- Supply one completed ablation. Omit `--judge` for generation costs alone. A partial judge directory retains pending samples. For recovery, point to the combined directory only.
- Without `--output`, stdout contains the complete summary. With it, choose a new directory. The command prints a preview and writes `summary.json` and `pairs.jsonl`. Each line groups the three conditions for one block and iteration. It includes usage, status, grade format and scores. It omits prompts, answers and private reasoning.
- Optional `--rates HIT MISS OUTPUT` and `--judge-rates HIT MISS OUTPUT` specify separate prices per million cache-hit input, cache-miss input and output tokens. Use one currency. Costs stay null when prices or the cache split are unavailable.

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
the question, participants, corpus locations, topology, model options and memory
limits. Sessions created before debate memory modes use full history. Changing
the saved mode or limits requires a new session. Keep the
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
