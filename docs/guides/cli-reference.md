# CLI reference

[Symposion](../../README.md) · [Documentation](../README.md)

Run commands from the repository root. See [model configuration](configuration.md) before enabling paid requests.

## Quick start

Use Python 3.10+ from the repository root. Search and session listing work
without credentials. Generating answers with `policy`, `run`, `chat` or `debate`
requires `--live` and can incur provider charges. Install the [UI extra](../../README.md#quick-start) for the web
workspace and its API tests.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
symposion search opinion
symposion debate --list-sessions
```

Alternatively, install with `uv pip install -e .`. Run `symposion --help`
or `python -m symposion --help` to list commands. Editable installs resolve
the local .env and working data relative to the checkout. Wheel installs
use the current directory for those files.

## Choose a command

| Goal | Commands under `symposion` |
| --- | --- |
| Follow a debate or open the browser workspace | [`debate`](#debate-options), [`serve`](user-guide.md#browser-workspace) |
| Study one speaker | [`policy`](../single-agent/agent-loop.md#exercises), [`run`](../single-agent/knowledge-retrieval.md#exercises), [`chat`](#multi-turn-chat) |
| Prepare and inspect primary texts | [`ingest`](../single-agent/knowledge-retrieval.md#ingestion), [`import-chapter`, `search`, `read`](../single-agent/knowledge-retrieval.md#corpus-and-search), [`import-classics`](../multi-agent/agent-profile.md#philosopher-corpora) |
| Review retrieval labels or measure results | [`annotate`](../single-agent/knowledge-retrieval.md#retrieval-evaluation), [`evaluate` and its targets](../research/evaluation.md#evaluation-package-guide), [`ui` for offline replay](../research/evaluation.md#debate-replay-ui) |

The [Agent Memory Lab guide](../archive/agent-memory-lab.md#command-and-source-map) maps the old named chat options and five single-agent evaluations to the separate project.

## Debate options

New CLI and browser debates always use **Decentralized** exchange. After
[importing the books and configuring the provider](configuration.md#live-debates),
start with a question.

```bash
symposion debate --live "Can virtue alone secure happiness?"
```

Epictetus and Epicurus open with separate structured arguments. In each of
the next two rounds, both speakers privately read the other's argument,
consider a belief revision and choose how to respond. These steps use
additional model calls. Each [speaker](../multi-agent/agent-profile.md#agent-profiles) must cite
passages read from that author's corpus during the current turn.

| Task | Option |
| --- | --- |
| Pick two distinct speakers from `epictetus`, `epicurus` and `mill` | `--agents epictetus mill` |
| Choose a provider and model | `--provider deepseek --model deepseek-flash` |
| Save progress in SQLite | `--session NAME` |
| Limit earlier context | [`--memory window` or `--memory recall`](#debate-memory) |
| Check progress and stop dynamically | [`--dynamic-termination --min-rounds 2 --max-rounds 5`](../multi-agent/deliberation.md#dynamic-termination) |
| Show usage and export the debate to a fresh path | `--metrics --transcript runs/exchange.jsonl` |

The opening counts as round one. The transcript and terminal can include
private decisions. See [corpus directory layout](../../data/README.md#select-a-corpus)
for custom imports.

### Decentralized exchange

New debates with dialogue acts let each speaker [choose a message](../architecture/multi-agent.md#which-message-gets-a-response) before reading it. With multiple candidates this costs one additional model call and at most one retry. The speaker total already includes `target_selection.llm_calls`. Sessions saved without `explicit_targets` keep the preceding-round rule.

The **Advanced** group in `symposion debate --help` lets you isolate individual
steps. Each switch below also turns off later steps that depend on it.

| Option | Effect |
| --- | --- |
| `--no-belief-revision` | Skip [private commitment updates](../multi-agent/deliberation.md#belief-revision). Keep peer reading and dialogue acts. |
| `--no-dialogue-acts` | Skip message selection, [act selection](../multi-agent/deliberation.md#dialogue-acts) and belief revision. Use fixed objections and replies. |
| `--no-peer-understanding` | Skip [private readings](../multi-agent/deliberation.md#peer-understanding) and the decisions that depend on them. Keep structured arguments. |
| `--no-structured-arguments` | Exchange text instead of [argument graphs](../multi-agent/argumentation.md#structured-arguments). |
| `--matched-rounds` | Use two structured rounds without private deliberation for a fixed comparison. |

Dynamic termination requires dialogue acts. Conflicting settings are rejected
before generation.

### Dialogue regression dataset

Preview the [dialogue pilot](../research/evaluation.md#dialogue-regression-dataset) with `symposion evaluate dialogue-dataset`. To save the same inputs, supply a new directory.

```bash
symposion evaluate dialogue-dataset --output runs/dialogue-dataset-01
```

The command needs no credentials. It writes `manifest.json` with the pending experiment schedule and digests, `inputs.jsonl` with 20 synthetic public histories, and `references.jsonl` with the corresponding evaluation criteria. It does not generate openings, run debates or grade responses.

### Dialogue metrics

Audit the saved pilot histories or a single structured, decentralized debate with dialogue acts. Choose one source. Both commands run offline.

```bash
symposion evaluate dialogue-metrics --dataset runs/dialogue-dataset-01 \
  --output runs/dialogue-metrics-01
symposion evaluate dialogue-metrics --transcript runs/resumed-01.jsonl \
  --output runs/dialogue-metrics-resumed-01
```

Use your own transcript path for the second command. Omit `--output` to print only the summary. A new directory receives `summary.json` and `per_history.jsonl` with message-local links and recorded attempt counts. See [metric definitions](../research/evaluation.md#deterministic-dialogue-metrics) for denominators, missing values and failed rounds.

### Dialogue ablation

Preview the [matched debate and control schedule](../research/evaluation.md#matched-openings-and-controlled-ablation) offline. This reads the frozen pilot and checks the fixed decisions without configuring a model.

```bash
symposion evaluate dialogue-ablation --dataset runs/dialogue-dataset-01
```

The following command **incurs DeepSeek Flash charges**. It requires the processed Epictetus and Epicurus corpora and a configured API key. It sends the topic, speaker context, visible exchanges and relevant excerpts to the provider. The local records can contain private readings and belief revisions. It performs no grading.

```bash
symposion evaluate dialogue-ablation --dataset runs/dialogue-dataset-01 \
  --suite all --output runs/dialogue-ablation-draft-v4-01 --live
```

- Use `--suite debates` for six opening pairs and up to 18 three-round debates. A failed opening blocks its three trials. By default each opening pair gets one attempt. `--opening-retries 1` or `2` allows that many additional whole-pair attempts per failed slot, including any already saved. The first complete pair wins.
- Use `--suite controls` for 24 target choices, at most 30 distinct continuations and 14 fixed-act replies. Each continuation includes peer reading and act selection. Validation retries can add calls in either suite.
- Use `--workers 1` through `6` to run independent blocks concurrently. Each block keeps its scheduled policy order.
- Use a new output directory. To continue the same experiment, add `--resume` to the live command. The runner checks the manifest and recorded results. Only the current [answer and recovery contract](../architecture/multi-agent.md#how-does-a-speaker-correct-an-answer), `argument_draft_v5`, can resume generation. Older runs still support offline audits. The runner reuses saved failures as well as successes. An interruption before saving a unit can require repeating its calls. Run `--suite all` on resume for a combined summary.

Read `summary.json` for the requested suite, including failed trials and usage. A successful command can contain failed debates. `openings.jsonl` records every opening attempt. `per_trial.jsonl` links each trial to its opening and the corresponding `transcripts/<id>.jsonl` when attempted. The control tables are `selections.jsonl`, `target_replies.jsonl` and `act_replies.jsonl`. Keep `manifest.json` and `records/` together for resume.

### Dialogue reliability

Audit a saved matched run or a single structured decentralized debate with dialogue acts. Both commands run offline without credentials or local corpora.

```bash
symposion evaluate dialogue-reliability --run runs/dialogue-ablation-01 \
  --output runs/dialogue-reliability-01
symposion evaluate dialogue-reliability \
  --transcript runs/dialogue-ablation-01/transcripts/D01-1-C.jsonl
```

`--run` reads the manifest and checks the opening and debate records in `records/`. Keep the original failed openings and all retries. Each original opening attempt counts once. The audit skips replayed openings and excludes the independent target and act controls. `--transcript` audits only the supplied JSONL. Use a new output directory or omit `--output` to print the summary alone.

Start with `responses` in `summary.json`. Compare `first_errors` with `final_errors` and follow `transitions` to see what happened after correction. A null final error on a transition means the answer recovered. Locate individual turns in `per_attempt.jsonl` by trial, round and speaker. A row with no final error and `committed=false` identifies a valid answer withheld from the public exchange. See [denominators and pilot results](../research/evaluation.md#structured-response-reliability).

For recent runs, use `by_correction_scope` to compare recovery counts by replacement field. A scope of `full` means the speaker had to submit the whole answer again. A null `correction_scope` means no correction occurred or the original run did not record its scope.

For `dialogue-ablation`, `dialogue-drafts`, `dialogue-graphs` and `dialogue-revisions`, the manifest records `repair_policy=joint_draft_v1`. A first error of `endorsement` with scope `draft` means the claim graph also failed a check. The speaker can repair both in one submission while questions remain fixed. An isolated decision error still uses `endorse` or `endorsements`. Earlier runs remain readable for offline comparisons. Use a fresh output directory when the repair policy changes. Resuming requires an identical manifest.

When present, `draft_issues` describes faults observed together in a rejected first draft. `affected_drafts` counts submissions per category and `affected_claims` counts the individual claims. `decision_and_disconnected` counts submissions with both kinds of fault. An absent field in older recordings gives no information about simultaneous errors.

When a speaker runs out of retrieval retries and can finish from current readings, `per_attempt.jsonl` records the trigger in `retrieval_recovery` and the calls sent after it in `retrieval_recovery_calls`. In `summary.json`, compare `retrieval_recovery.valid` with `committed` and `declined`. Its `llm_calls` includes any answer correction and overlaps total usage. An explicit decline has final error `insufficient_evidence`.

### Matched reliability regression

Compare two saved experiments **offline**. The second run must have used the first run as its opening source. Omit `--output` if the audit directory already exists.

```bash
symposion evaluate dialogue-reliability \
  --run runs/dialogue-ablation-02 --baseline runs/dialogue-ablation-01 \
  --output runs/dialogue-reliability-02
```

Read `regression.targets`, `paired_debates` and `shared_response_slots` in `summary.json`. Each side reports post-opening usage, including failed responses. Compare `by_round` when the runs reached different rounds. The export adds `per_trial.jsonl` with paired statuses and usage. A missing candidate trial stays visible and makes the target checks inconclusive. A failed opening blocks all three policies. See the [Flash results](../research/evaluation.md#matched-reliability-regression).

For the [v5 retest](../research/evaluation.md#endorsement-eligibility-and-repair), use `--run runs/dialogue-ablation-03` with the same `--baseline runs/dialogue-ablation-01`. Compare `regression.candidate.by_round` across the two audits. The `responses.by_correction_scope` section separates a single `endorse` decision from a batch of `endorsements`. Recovery requires the whole reply to pass validation. Publication additionally requires a successful round.

To prepare another run, preview the original opening pairs without making model requests.

```bash
symposion evaluate dialogue-ablation --dataset runs/dialogue-dataset-01 \
  --suite debates --reuse-openings runs/dialogue-ablation-01
```

Adding `--live --output runs/dialogue-ablation-04` **incurs model charges** for up to 18 debates, each with up to four new response turns. Use a fresh directory for each experiment. The runner verifies the original records and checks the model, profiles and corpus fingerprints before generation. It reuses the first successful pair in each slot, including any successful retry. It skips blocked slots, disallows opening retries and excludes the separate controls and judge. To resume, keep the same opening source and arguments and add `--resume`. Saved failures count as completed attempts.

### Fixed draft comparison

Preview the [first-pass comparison](../research/evaluation.md#first-pass-draft-reliability) offline.

```bash
symposion evaluate dialogue-drafts --dataset runs/dialogue-dataset-01
```

Adding `--live --output runs/dialogue-drafts-01` **incurs model charges**. The runner sends 18 fixed speaker tasks to the dataset's generation model. Each task allows one retry, including a retry for conflicting calls. The hard ceiling is 36 requests. No opening, retrieval decision, debate or grading request runs.

Use a new directory. To continue an interrupted run, add `--resume` with the same arguments. The runner reuses each saved record, including failures. See `summary.json` for paired first-pass and final results. In `per_attempt.jsonl`, compare rows sharing a `pair` and `context_digest`. The files retain outcomes, bounded diagnostics and usage only. Keep the manifest and records together.

### Fixed graph comparison

Preview the [strict and relaxed forms](../architecture/multi-agent.md#which-graph-requirements-can-a-reply-omit) offline. Omit `--run` to use only the nine synthetic pairs. Including a complete matched run adds its speaker decisions and requires the corresponding local corpora.

```bash
symposion evaluate dialogue-graphs \
  --dataset runs/dialogue-dataset-01 \
  --run runs/dialogue-ablation-03
```

With `--output`, the preview writes `preview.json` to a new directory. Check the number of pairs, skipped turns, evidence sources and call ceiling before generation. The [50-pair pilot](../research/evaluation.md#relaxed-argument-graph) used the latest earlier citations by that speaker to reconstruct evidence. A missing pre-answer decision excludes the turn from both formats.

Adding `--live --output runs/dialogue-graphs-new` **incurs model charges**. The dataset's model receives the visible debate prefix, the speaker's own private decisions and eligible passages. Each pair allows two initial generations and up to one retry for each. Use `--workers` for 1–8 concurrent tasks. To resume an interrupted live run, add `--resume` with the same inputs and live output directory. A matching manifest reuses every saved record, including failures.

Keep the manifest and records together. Each row in `per_attempt.jsonl` includes a context fingerprint, diagnostics, usage and the normalized public answer if valid. The runner omits rejected text and private deliberations. In `summary.json`, compare paired first-pass and final outcomes, recovery and token use by act, revision, evidence and source. No answer is published to a debate or graded.

### Fixed revision comparison

Preview the [revision experiment](../research/evaluation.md#belief-revision-decoupling) offline. Supply the same dataset, debate archive and local corpora used to build the graph comparison. The baseline directory must contain its manifest and the strict records for every proposed change, including failed answers.

```bash
symposion evaluate dialogue-revisions \
  --dataset runs/dialogue-dataset-01 \
  --run runs/dialogue-ablation-03 \
  --baseline runs/dialogue-graphs-01
```

The preview verifies the requests and reports the eligible pairs, historical results and maximum new calls. Adding `--output` saves `preview.json` in a new directory.

Adding `--live --output runs/dialogue-revisions-new` **incurs model charges** only for answers with a separate statement. The baseline model receives the visible history, speaker's own decisions and reconstructed passages. Each task allows one answer and at most one correction. Use `--workers` for 1–8 concurrent tasks. Add `--resume` with the same inputs and live directory to reuse saved successes and failures. The runner verifies all saved statements before requesting any missing answers. A complete run needs no provider on resume.

Compare each pair in `per_attempt.jsonl`. A valid experimental answer has a [separate public statement](../architecture/multi-agent.md#can-a-revision-stand-outside-the-graph). In `summary.json`, `new_usage` covers the entire experimental arm across resumes and excludes historical controls. No judge runs and no debate state changes.

### Decision trace dataset

Use `symposion evaluate dialogue-traces --run runs/dialogue-ablation-03` to check the original speaker decisions offline. Include the frozen dataset and graph run to link fixed replies. Add the revision run to reuse the same strict controls in both comparisons.

```bash
symposion evaluate dialogue-traces \
  --run runs/dialogue-ablation-03 \
  --dataset runs/dialogue-dataset-01 \
  --graphs runs/dialogue-graphs-01 \
  --revisions runs/dialogue-revisions-01 \
  --output runs/dialogue-traces-new
```

The command checks the recorded trials, rebuilds fixed requests with the original local corpora and verifies the saved answers. It makes no model requests. Omit `--output` for a summary only. Export requires a new directory. Keep the source manifests and records intact.

| File | How to use it |
| --- | --- |
| `manifest.json` | Check source fingerprints, coverage, failed stages and table digests. |
| `private/traces.jsonl` | Inspect one original decision at a time. Each row includes the speaker's visible prefix, prior beliefs, available decisions, original answer and commit outcome. |
| `private/attempts.jsonl` | Join fixed attempts by `pair`, which equals the original trace ID for historical tasks. Synthetic tasks have no original trace. A failed attempt has a null `sample_id`. |
| `blind.jsonl` | Use only this file for later public grading. Its `id` matches the private `sample_id`. It contains the public exchange, target, act, available passages, response and any public change of position. |

The [coverage analysis](../research/evaluation.md#decision-trace-dataset) distinguishes a reply accepted by validation from a message actually delivered to a peer. No semantic grades are assigned here.

### Peer understanding evaluation

Use `dialogue-understanding` to check how a speaker restated a selected peer argument. Start with a [decision trace dataset](#decision-trace-dataset). This preview verifies the traces and counts the pending samples and maximum new calls offline.

```bash
symposion evaluate dialogue-understanding --traces runs/dialogue-traces-01
```

**Paid grading.** The first command below grades six synthetic controls in a new directory. Inspect `calibration.cases` before continuing. The second command sends the remaining readings to the same judge. Each request contains the debate question, speaker identities, one public argument, its act when available, the selected focus and the reader's **private restatement**. Later decisions, replies, experiment labels and control expectations stay local.

```bash
symposion evaluate dialogue-understanding --traces runs/dialogue-traces-01 \
  --provider deepseek --judge-model deepseek-v4-pro \
  --output runs/dialogue-understanding-new --live --limit 6

symposion evaluate dialogue-understanding --traces runs/dialogue-traces-01 \
  --provider deepseek --judge-model deepseek-v4-pro \
  --output runs/dialogue-understanding-new --live --resume
```

Use `--resume` **without** `--live` to verify saved grades and recompute the report offline. Resume checks the dataset, index, judge and request fingerprints. `--limit` counts pending samples. Each malformed grade permits one correction. A request error stops the run after the current batch and leaves that sample failed. Resume skips completed and exhausted samples. `--workers` accepts 1–8 concurrent requests and defaults to 1.

Keep the output directory private. `config.json` records the run settings and fingerprints. Join a trace in `index.json` to the attempts in `results.json` by `sample_id` to see the evidence behind each grade. A missing reading has no sample ID. `summary.json` includes results by focus, coverage by later outcome, calibration and judge usage. `full_marks` counts historical readings with a 2 on every applicable dimension. Any unknown grade excludes that reading from the count. See the [pilot and its limits](../research/evaluation.md#peer-understanding-evaluation).

### Belief revision evaluation

Use `dialogue-beliefs` to replay state updates and assess the original speaker's decision and answer separately. The [fixed revision comparison](#fixed-revision-comparison) tests where regenerated answers express a change. Those regenerated answers never enter this evaluation.

```bash
symposion evaluate dialogue-beliefs --traces runs/dialogue-traces-01
```

The offline preview verifies both speakers' prior beliefs, selected triggers, recorded answers and round commits. It also reports the maximum new calls. Add `--output` with a new directory to freeze the schedule. Use `--resume` on an existing directory with the same model and inputs. Without `--live`, resume verifies the saved attempts and recomputes the summary locally.

**Paid grading.** These commands grade the eight controls first, then all pending decisions and available answers. Inspect the control results before continuing. Each malformed grade allows one correction. `--limit` counts pending samples, including controls. `--workers` defaults to one and allows up to eight concurrent requests.

```bash
symposion evaluate dialogue-beliefs --traces runs/dialogue-traces-01 \
  --provider deepseek --judge-model deepseek-v4-pro \
  --output runs/dialogue-beliefs-new --live --limit 8

symposion evaluate dialogue-beliefs --traces runs/dialogue-traces-01 \
  --provider deepseek --judge-model deepseek-v4-pro \
  --output runs/dialogue-beliefs-new --live --resume
```

Keep this directory private. Both views send the question, the speaker's active commitments, the selected claim and the proposed wording. The decision view adds the selected peer argument, focus and **private revision reason**. The answer view adds only the speaker's answer graph and endorsements, including **withheld drafts**. The declared operation, other decisions and publication status stay local.

Use `index.json` → `traces` to join each original trace's `decision_id` and `answer_id` to `sample_id` in `results.json`. A missing view has a null ID. `prior.b1` refers to the first active entry in `beliefs_before`, in snapshot order. The full `summary.json` groups results by declared operation and later outcome. `config.json` binds the requests, input data and judge for replay. See [the results and review notes](../research/evaluation.md#belief-revision-evaluation).

### Dialogue act evaluation

Use `dialogue-acts` to ask whether the planned move makes sense at the selected point. It includes decisions that preceded a failed answer or a withheld draft. The [results and calibration notes](../research/evaluation.md#dialogue-act-evaluation) explain why a high grade alone cannot demonstrate successful communication.

```bash
symposion evaluate dialogue-acts --traces runs/dialogue-traces-01
```

The offline preview reconstructs both inboxes from earlier committed publications, verifies the focus and allowed acts, and counts pending samples. Missing decisions stay in the coverage report. Add `--output` with a new directory to save the schedule. Use `--resume` without `--live` to verify an existing run and recompute the summary without model calls.

**Paid grading.** The first command grades eight controls. Inspect them before using the second command to grade the remaining choices. Each malformed grade allows one format correction. A valid score that differs from expectations stays in the report.

```bash
symposion evaluate dialogue-acts --traces runs/dialogue-traces-01 \
  --provider deepseek --judge-model deepseek-v4-pro \
  --output runs/dialogue-acts-new --live --limit 8

symposion evaluate dialogue-acts --traces runs/dialogue-traces-01 \
  --provider deepseek --judge-model deepseek-v4-pro \
  --output runs/dialogue-acts-new --live --resume
```

Keep this directory private. The judge receives the topic, speaker, earlier visible arguments, selected point, eligible acts, applicable question context, selected prior commitment and provisional change, and the **private act, reason and goal**. The peer reading, revision reason, current answer, later discussion, experimental arm and outcome stay local.

Join the trace key in `index.json` to `results.json` using `sample_id`. A missing act has a null ID. Public evidence such as `2-epicurus.p4` identifies both a message and a local reference. `summary.json` includes separate `by_act` and `by_outcome` breakdowns. A null score with evidence means unknown. A null score with no evidence means the dimension does not apply.

### Target selection evaluation

Run `symposion evaluate target-selection` to preview the [paired message selection pilot](../research/evaluation.md#message-selection-pilot) offline. Add `--output` with a new directory to save `summary.json` and `per_trial.jsonl`. The preview scores the previous-round rule and lists the planned choices. It makes no model requests.

The following command runs **16 potentially billable choices** with at most one correction per choice. It uses bundled synthetic histories and runs only the selector. No local debate or private memory is sent.

```bash
symposion evaluate target-selection --live --provider deepseek --model deepseek-flash \
  --output runs/target-selection-live
```

Compare `previous_round` with `selection.by_order.chronological` for the normal routing order. `selection.usage` covers both orders, including corrections. Failures count as misses and cause exit status 1. A valid selection that differs from the reference counts as a miss without causing a command error.

### Comparing topologies

The old `--topology` option has been removed. For the former plain
Decentralized run use `--no-structured-arguments`. Existing sessions keep
their original schedule on resume. The [topology evaluation](../research/evaluation.md)
still compares all four schedules. Preview the matched trials without making
model calls with `symposion evaluate topology --probes T01`.

### Debate memory

The [speaker's answer context](../architecture/memory.md#what-fits-in-the-answer-context) can use three modes.

| Option | What the speaker receives |
| --- | --- |
| `--memory full` (default) | All prior turns and delivered peer messages allowed by the topology. |
| `--memory window` | The most recent `--window-size N` rounds of each, default 1, plus the selected peer message if older. |
| `--memory recall` | The same window plus authorized older records. Defaults are 1 round, `--memory-top-k 3` historical records and `--max-memory-chars 2048` serialized characters. |

This three-round exchange sends model requests for both speakers.

```bash
symposion debate --live --memory recall --window-size 1 \
  --memory-top-k 3 --max-memory-chars 2048 --metrics
```

Read `context.memory_chars` in the window and recall metrics. The example first has older material in round 3. A value of zero means the request contains no extra memory array. The character limit covers that array, including sources. Active beliefs use the same character budget and do not consume history slots. All limits must be positive. Plain exchanges produce no structured records to recall. One- and two-round debates already fit in the smallest window.

Use `--trace` locally to inspect the request. It can contain private interpretations and provisional revisions. Keep trace output private.

### Memory isolation evaluation

Run `symposion evaluate memory-isolation` offline. Add `--output runs/memory-isolation-01` with a new directory to save `summary.json` and `per_check.jsonl`. The evaluator uses bundled passages, fixed model responses and a temporary SQLite database. It sends no provider requests and leaves existing sessions untouched.

The [fixtures](../../src/symposion/evaluation/memory/isolation_cases.py) mark public claims, questions, endorsements, private readings, revision reasons and dialogue goals. The [evaluator](../../src/symposion/evaluation/memory/isolation.py) checks requests at the model boundary, published messages, runtime events and the public session snapshot including metrics. It also replays committed prefixes through candidate filtering and ranking with extra records from a different user, debate or round.

| Scenario | Expected visibility |
| --- | --- |
| Independent | Each speaker sees only its own opening during self-critique. |
| Centralized | The Chair sees both openings. Each speaker gets one peer excerpt. Neither speaker can retrieve the joint agreement without seeing both endorsements. |
| Hybrid | Both speakers receive the peer graph and their assigned focus. The Chair's rationale stays private. |
| Decentralized | With a one-round window and four recall slots, round 3 includes the speaker's own older reading, two public questions and one joint agreement. The progress assessor receives public arguments only. |
| Rollback and resume | A failed round 3 write publishes nothing. After a second user reuses the session name and the first user starts a fresh debate, reopening the original resumes from round 2. |

Exit status 1 means a check failed. Inspect `failures` for the phase, round, actor and surface. `unauthorized_hits` and `missing_controls` count distinct unexpected and missing markers per check. The same marker can appear in several checks. A false `valid` indicates a failed structural check such as an unexpected commit. Reports omit marker text and prompts. These checks detect exact marker exposure in the fixtures. Live paraphrases and answer quality require separate evaluation.

### Debate memory retrieval evaluation

Run the [offline retrieval pilot](../research/evaluation.md#debate-memory-retrieval) to compare ranked history with the evidence in the speaker's first answer request. For the separate Mill chat dataset, use [`agent-memory-lab evaluate memory-retrieval`](../archive/agent-memory-lab.md#try-both-offline).

```sh
symposion evaluate debate-memory-retrieval --output runs/debate-memory-retrieval-01
symposion evaluate debate-memory-retrieval --max-memory-chars 400 --output runs/debate-memory-retrieval-400
symposion evaluate debate-memory-retrieval --probes D09 D10 D13 --top-k 1
```

The defaults are `--window-size 1 --top-k 3 --max-memory-chars 2048`. Each limit must be positive. Omit `--probes` to run all 16 cases. The command prints a summary and optionally writes `summary.json` and `per_probe.jsonl` to a new directory. It uses no model, embedding service, private session or downloaded corpus.

Exit status 1 flags an integrity failure such as an unauthorized record, an obsolete belief presented as current, a mismatched source or unexpected packing. Inspect the affected probe's `errors`. Ordinary retrieval misses and irrelevant hits are quality measurements and still exit successfully.

### Debate memory ablation

Use [fixed debate prefixes](../research/evaluation.md#fixed-debate-prefix-and-memory-ablation) to compare three versions of the same response. The offline preview checks every request before generation. Use a saved transcript and its matching corpora.

For a live experiment, supply local structured decentralized transcripts with peer readings and dialogue acts. Belief revision is optional. This example uses the two transcripts from the pilot. Substitute your own paths as needed.

```sh
symposion evaluate debate-memory-ablation \
  --transcript runs/beliefs-02.jsonl runs/acts-01.jsonl --round 3 \
  --provider deepseek --model deepseek-flash --output runs/debate-memory-ablation-02
```

The command prints a free preview. With `--output`, it also freezes a new private directory. Add `--live --resume` to the same command to pay for generation from that preview or continue missing trials. Use `--live` alone with a new directory to freeze and generate in one run. Each source schedules two speakers × three conditions × `--repeat` (default 1). Corrections can add requests. The default window, history slots and recall limit are `--window-size 1 --top-k 3 --max-memory-chars 2048`. Use `--directory` to override the parent folder of the speaker corpora.

Keep the directory private. The manifest includes speaker histories, private readings, decisions, revisions and evidence. Live requests send the selected speaker's view to the configured provider. Each completed trial gets a file, including failures. Resume checks the original inputs, settings, request fingerprints and saved files before sending anything. Exit status 1 reports failed trials even on resume. Check `summary.json` for filenames. The runner preserves failures to avoid selecting only successful answers.

### Debate memory judge

Preview the [memory-aware rubric](../research/evaluation.md#memory-aware-blind-judge) against a finished ablation. Every scheduled trial needs a saved result. Failed generations count toward coverage and receive no score.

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

Run the [cost and effectiveness analysis](../research/evaluation.md#debate-memory-cost-and-effectiveness) offline. No API key, source transcript or new generation is needed.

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

Only the first command generates a debate. After it completes, the third command exports its transcript. Listing sessions and replaying a completed one require no API key. Archived scripted sessions are read-only.

```bash
symposion debate --live --session pain-live
symposion debate --list-sessions
symposion debate --resume pain-live --transcript runs/pain-replay.jsonl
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
path for every export. To compare an experiment directory with scores, use
[`symposion ui`](../research/evaluation.md#debate-replay-ui). A session name, a JSONL
transcript and a topology experiment directory are different inputs.

## Multi-turn chat

For an interactive
conversation about Mill, configure a model and run the following command.

```sh
symposion chat --live --window-size 3 --metrics
```

Each turn retrieves fresh corpus evidence. By default each request includes all
completed turns. With `--window-size 3`, only the last three are sent. Use
`/history` to inspect all completed turns, `/reset` to clear them and `/exit`
to quit. Chat history lasts for the current process.

Named chat sessions, structured extraction, semantic recall and conversation
routing moved to [`agent-memory-lab chat`](../archive/agent-memory-lab.md). Existing
`data/sessions/chat.sqlite3` files stay in place. [Debate memory](#debate-memory)
and [debate sessions](#named-debate-sessions) remain available through `symposion debate`.

## Runtime metrics

Use `symposion chat --live --metrics` for per-turn model usage on stderr.
See [evaluation commands](../research/evaluation.md) for debate quality and cost comparisons.
