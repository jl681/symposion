# Evaluation and replay

[Symposion](../../README.md) · [Documentation](../README.md)

Use this guide for commands, inputs and saved reports. For the research behind a run, follow the [experimental design](experiment-design.md#research-questions), [scoring procedure](evaluation-methodology.md#topology-pilot), [paired results](quality-and-cost.md#quality-improvement) and [controlled comparisons](controlled-experiments.md#fixed-openings-and-evidence).

## Evaluation package guide

Python scripts can import the pilot from `symposion.evaluation.topology.pilot` and the BM25 scorer from `symposion.evaluation.retrieval.bm25`. See the [import migration table](../archive/python-imports.md#evaluation-and-replay) for earlier experiment and replay modules.

Use `symposion evaluate --help` to list the targets in the [command registry](../../src/symposion/cli/evaluate.py). Each target runs offline by default. Check the target's `--help` for `--live`, which enables potentially billable model calls. Dialogue comparisons can reuse archived inputs while still charging for new answers.

| Experiment | Package | Targets after `symposion evaluate` |
| --- | --- | --- |
| Compare communication patterns | [topology](../../src/symposion/evaluation/topology/) | [`topology`](#topology-experiments), [`topology-freeze`](controlled-experiments.md#fixed-openings-and-evidence), [`topology-dataset`](evaluation-methodology.md#dataset-builder) |
| Grade responses and compare costs | [topology](../../src/symposion/evaluation/topology/) | [`topology-rubric`](evaluation-methodology.md#evaluation-rubric), [`topology-judge`](evaluation-methodology.md#blind-judge), [`topology-quality`](quality-and-cost.md#quality-improvement), [`topology-costs`](quality-and-cost.md#cost-analysis), [`topology-budget`](controlled-experiments.md#equal-token-budget) |
| Check access and retrieval | [memory](../../src/symposion/evaluation/memory/) | [`memory-isolation`](../guides/cli-reference.md#memory-isolation-evaluation), [`debate-memory-retrieval`](#debate-memory-retrieval) |
| Compare answers from the same debate prefix | [memory](../../src/symposion/evaluation/memory/) | [`debate-memory-ablation`](#fixed-debate-prefix-and-memory-ablation), [`debate-memory-judge`](#memory-aware-blind-judge), [`debate-memory-costs`](#debate-memory-cost-and-effectiveness) |
| Score BM25 against passage labels | [retrieval](../../src/symposion/evaluation/retrieval/) | [`retrieval`](#retrieval-evaluation) |
| Replay stopping decisions | [termination.py](../../src/symposion/evaluation/termination.py) | [`termination`](../multi-agent/deliberation.md#dynamic-termination) |
| Test which message a speaker chooses | [target_selection.py](../../src/symposion/evaluation/target_selection.py) | [`target-selection`](#message-selection-pilot) |
| Prepare public histories and matched debate conditions | [dialogue](../../src/symposion/evaluation/dialogue/) | [`dialogue-dataset`](#dialogue-regression-dataset) |
| Audit questions, reviews, repeated links and usage | [metrics.py](../../src/symposion/evaluation/dialogue/metrics.py) | [`dialogue-metrics`](#deterministic-dialogue-metrics) |

Both blind evaluations use the [shared rubric](../../src/symposion/evaluation/shared/rubric.py) for score and evidence validation and the [shared judge](../../src/symposion/evaluation/shared/judge.py) to grade one sample and verify saved attempts. Each experiment defines its own evidence, required dimensions and retry policy. For example, the [topology rubric](../../src/symposion/evaluation/topology/rubric.py) scores a missing follow-up as zero. The [memory rubric](../../src/symposion/evaluation/memory/rubric.py) records belief revision as inapplicable when the speaker had no selected commitment.

Two [fingerprints](../../src/symposion/evaluation/shared/digest.py) protect different parts of a saved run. The manifest digest sorts JSON keys so reordering a mapping preserves its identity. The judge digest preserves the order of requests and payload fields to match the original provider inputs. Reusing the same saved grades requires the same prepared requests.

## Dialogue regression dataset

The [offline builder](../guides/cli-reference.md#dialogue-regression-dataset) separates three questions about an exchange. Can a speaker handle a particular conversational move? Can it return to the right topic? Does this improve an entire debate?

| Set | Unit | What is available |
| --- | --- | --- |
| S01–S08 | One speaker's next decision | Eight [synthetic histories](../../src/symposion/evaluation/dialogue/scenarios.py) covering a direct question, ambiguity, an unsupported inference, an older unanswered question, a repeated question, a sufficient answer, a partial answer and a reopened dispute. |
| C01–C12 | One target selection in two presentation orders | Four [histories](../../src/symposion/evaluation/dialogue/controls.py) per difficult probe from the [selection pilot](#message-selection-pilot). Each gets chronological and reversed candidate order, keeping the inbox fixed. |
| D01–D03 | One pair of openings shared across three policies | The [original debate topics](../../src/symposion/data/topology_pilot.json) cover suffering, protecting a friend and social approval. Each topic has two pending opening pairs. The manifest schedules 18 debates. No openings have been generated by this command. |

**Replay.** Verify the manifest and both ordered tables with `load_dataset`. Pass one public row to `access_from_input` to reconstruct the reader's inbox. Keep the manifest and references outside model requests. Join results by `id`. Always interpret a reference as the pair `(message_id, ref_id)` since many messages contain a `q1`. The fixtures contain public arguments with bundled excerpts or short dialogue reasons. They do not reconstruct private readings, belief revisions or model decisions.

**Interpretation.** The fixed scenarios provide preferred focuses, acts and a semantic criterion. A different response may be defensible. S06 and S07 both carry an explicit answer link, but only S06 answers the whole question. S08 challenges a previously accepted answer. These examples distinguish an answer link from sufficiency and resolution.

**Target controls.** Compare `pilot` with `unanswered` within T04, T05 or T08. The pilot preserves the original selector input and supplies concrete premises for later peer reading. The alternate history redirects the reader's earlier move to an inference. This changes the reply link and act that produce the public status, so the comparison measures prior handling of the question. Separately, `earlier` and `recent` swap two peer responses with the same act and target. Both questions stay unanswered. Compare recency within that pair only. Score target selection at message level. The local question identifies the controlled thread, leaving the later speaker free to address its reasoning.

**Planned end-to-end comparison.** For each opening pair, A takes the latest eligible message and uses cited replies, B selects the message and uses cited replies, and C selects the message and uses act-aware replies. The six blocks cover all six policy orders. Keep the same public discussion state available in all arms. A must select the latest eligible message within the current protocol, since disabling explicit targets would also remove discussion context. Only these scheduled debates use the three-round limit. The isolated histories may extend further to exercise a review or a reopened dispute.

## Deterministic dialogue metrics

The [offline audit](../guides/cli-reference.md#dialogue-metrics) uses the runtime's [public discussion state](../../src/symposion/mas/memory/discussion.py). It counts explicit links. A relevant but unlinked answer receives no credit, and a linked answer can still be inadequate. The later blind judge will assess the substance.

| Measure | Counting rule |
| --- | --- |
| Response and answer rates | The denominator is the number of peer-directed or `all` questions with a later committed round. Each question counts once. Any linked response counts for coverage. Only `answer_question` counts as an answer. |
| Audience | Report direct, `all`, user and legacy unaddressed questions separately. The last observed round has no later opportunity. User and unaddressed questions never enter the peer rates. A zero denominator yields `null`. |
| Review, acceptance and resolution | Count questions with an explicit answer and a subsequent committed turn for the asker. A linked acceptance, objection or agreement counts as a review. An acceptance counts once per question even if later disputed. Resolution uses the final thread state. |
| Repetition | Compare question text after case folding and whitespace normalization for the same sender and addressee. A repeated link targets the same message and local reference from the same speaker again. For example, deferring and later answering can repeat a link while making progress. |
| Disagreements and replies | Count current objection groups and groups spanning multiple rounds, with their public IDs. Break down replies by published act and actual evidence mode. |

**Pilot histories.** Each prefix is measured once, before the pending next decision. The eight fixed histories and twelve target controls are summarized separately. The same opening can occur in several histories. These descriptive counts check the fixtures and metric implementation. No selector trials, generations or grades are inferred. Execution is `null`.

**Recorded exchanges.** The [transcript audit](../../src/symposion/evaluation/dialogue/transcript.py) validates the two speakers, delivery, references and round boundaries. Only complete committed rounds contribute questions and replies. Costs include both speakers' attempts in a failed final round, or the recorded attempt in a truncated last pair. Inspect failures and uncommitted attempts alongside coverage to see missing opportunities.

The speaker meter already includes selection, reading, revision and act decisions. Only the separate progress meter is added to total usage. Decision retries count calls beyond the first for each recorded decision stage. Answer corrections and rejected decisions are separate counters. Action counts reflect executed handlers, including terminal answers. Turn durations sum speaker time in milliseconds, excluding progress checks. Unknown token and legacy correction or rejection counts remain `null`. The report omits private readings, reasoning and raw errors.

## Message selection pilot

Does a speaker return to an older argument when the debate question calls for it? The [eight probes](../../src/symposion/data/target_selection_pilot.json) use four synthetic two-round histories. Each history has two questions labelled `q1` in different peer messages. One probe emphasizes the opening and one emphasizes the later message. For example, the freedom pair asks about resisting a jailer (T04) or dependence on public approval (T03). Labels express a preferred topical match. A different choice can still be defensible.

The [evaluation](../guides/cli-reference.md#target-selection-evaluation) freezes each inbox before round 3. It checks that shuffling deliveries leaves eligibility unchanged. It then runs the [selector](../../src/symposion/mas/deliberation/targets.py) with the candidates and tool options in both chronological and reversed order, alternating which runs first. The model receives no reference labels. The report omits the private reason. No peer reading, answer generation or judge follows.

### DeepSeek Flash pilot on 2026-12-30

| Policy | Earlier target | Previous-round target | Total matches | Selection calls | Input + output tokens |
| --- | --- | --- | --- | --- | --- |
| Always previous round | 0/4 | 4/4 | 4/8 | 0 | 0 |
| Chronological (runtime default) | 2/4 | 4/4 | 6/8 | 8 | 6,849 + 642 |
| Reversed presentation | 1/4 | 4/4 | 5/8 | 8 | 6,841 + 640 |

Both orders agreed on 7 of 8 probes and matched the reference in both orders on 5. T04 (prisoner) and T05 (rescuing a friend) selected the later message twice. T08 (luxury after hunger is satisfied) matched only in chronological order. All 16 choices were eligible and required no correction. The default order added about 936 tokens and 873 ms per choice in this run. A sole candidate still costs zero selection calls.

The two presentations reuse the same eight probes. One sample per presentation cannot separate order effects from model variation. These results measure message choice only. They leave open whether a speaker addresses the right argument or improves the debate.

## Topology experiments

The pilot compares [four schedules](../README.md#historical-topology-experiments) over two matched rounds. Even the Decentralized condition skips private peer reading, belief revision and dialogue act selection. Its results measure that controlled exchange. The [default debate](../architecture/multi-agent.md) uses all three decisions and a third round.

Preview the [topology pilot](evaluation-methodology.md#topology-pilot) with
`symposion evaluate topology --repeat 2`. The preview needs no corpus or API key.
For a new batch, [import the two corpora](../multi-agent/agent-profile.md#philosopher-corpora),
[configure a model](../guides/configuration.md) and add `--live --output runs/topology-pilot`
to run 24 debates and record transcripts, completion, repairs and model usage.
Build [offline evaluation samples](evaluation-methodology.md#dataset-builder) with
`symposion evaluate topology-dataset --run runs/topology-pilot --output runs/topology-dataset`.
Inspect the [grading rubric](evaluation-methodology.md#evaluation-rubric) offline with
`symposion evaluate topology-rubric --dataset runs/topology-dataset`.
Preview [blind grading](evaluation-methodology.md#blind-judge) with
`symposion evaluate topology-judge --dataset runs/topology-dataset`.
Add `--live --output runs/topology-judge --limit 5` for a paid pilot with
`deepseek-v4-pro`. Add `--resume` and remove the limit to grade the remaining samples.
Compare [paired quality changes](quality-and-cost.md#quality-improvement) offline with
`symposion evaluate topology-quality --dataset runs/topology-dataset --judge runs/topology-judge --run runs/topology-pilot --output runs/topology-quality`.
Audit [debate costs](quality-and-cost.md#cost-analysis) offline with
`symposion evaluate topology-costs --run runs/topology-pilot --output runs/topology-costs`.
Add `--dataset runs/topology-dataset --judge runs/topology-judge` to compare costs against
paired quality changes and report judge usage separately.

### Recorded batches and new runs

The numbered lessons report local pilots. Git excludes `runs/`, so a fresh checkout has no transcripts or scores. When following those examples, substitute the directories you actually produced. Keep each run, dataset and judge output together.

| Input | Recorded baseline in lessons 48–54 | Example above |
| --- | --- | --- |
| `--run` | `runs/topology-01` | `runs/topology-pilot` |
| `--dataset` | `runs/topology-dataset-02` | `runs/topology-dataset` |
| `--judge` | `runs/topology-judge-02` | `runs/topology-judge` |

Use a new output directory for each batch. For interrupted live runs, `--resume` keeps recorded debates including failures. For live grading, it skips valid grades and retries failed or pending samples.

## Communication and budget controls

Freeze [shared openings and evidence](controlled-experiments.md#fixed-openings-and-evidence) offline with
`symposion evaluate topology-freeze --run runs/topology-pilot --output runs/topology-fixed`.
Preview with `symposion evaluate topology --fixed-inputs runs/topology-fixed`.
Add `--live --output runs/topology-replay` to generate new assignments and second turns.
Each author can cite only the passages in their own opening. The four deliveries share one opening grade per author and repetition.
Add `--communication-ablation` to that fixed-input command for the
[paired communication experiment](controlled-experiments.md#communication-ablation). It shares one chair
decision per opening pair and compares full peer context with an excerpt, then assigned
with self-selected claims. For the example below, save this batch in `runs/topology-ablation-01`.
Compare [equal token budgets](controlled-experiments.md#equal-token-budget) offline with
`symposion evaluate topology-budget --run runs/topology-ablation-01 --budgets 35000 40000 45000`.
Add `--token-budget 40000` to a new fixed-input communication ablation to stop after
each request that exceeds the allowance. The crossing request still incurs usage.
Run `topology-budget` on that directory without `--budgets` and supply its matching
`--dataset` and `--judge` directories for paired quality.

## Debate replay UI

Run `symposion ui` to export `runs/symposion.html`. The [loader](../../src/symposion/replay/loader.py)
checks the budget, communication ablation and baseline runs in that order. It skips
runs without a summary and includes scores when both the matching dataset manifest
and judge results are present.

To export a single completed run without scores, use
`symposion ui --run runs/my-run --output runs/my-run.html`. Supply both
`--dataset` and `--judge` to include saved scores and reasons for that run.
The loader uses the existing [cost](../../src/symposion/evaluation/topology/costs.py)
and [quality](../../src/symposion/evaluation/topology/quality.py) checks. Reused
openings and Chair assignments retain their source metrics separately from new usage.

Open the HTML file in a browser. Select a debate, play its stages or use the arrow
keys. The comparison table links to the first failure or final response. Exporting
and viewing the file make no model calls. Keep it private because it embeds the
selected transcripts and any grades. Regenerate it after recording new data.

## Retrieval evaluation

After building the full Mill corpus, run `symposion evaluate retrieval` for
pooled silver-label metrics. Run `symposion annotate` to generate an offline
review page. Open the HTML, review ten candidates per question and export
the TSV. Run `symposion evaluate retrieval --labels human --reviews ~/Downloads/qrels.tsv`
to score fully reviewed questions. See the [evaluation lesson](../single-agent/knowledge-retrieval.md#retrieval-evaluation).

## Debate memory retrieval

Run [`symposion evaluate debate-memory-retrieval`](../guides/cli-reference.md#debate-memory-retrieval-evaluation) to see where a speaker loses earlier evidence. The [pilot](../../src/symposion/data/debate_memory_pilot.json) contains 16 probes across four synthetic English and Chinese decentralized debates. Each probe fixes the completed rounds, next speaker, peer focus, expected current belief and a rationale for its evidence labels. These are constructed examples with illustrative claims and passage IDs. The labels have no independent review.

The [dataset loader](../../src/symposion/evaluation/memory/dataset.py) derives expected sources from the publications and private readings before running extraction. A local `q1` must match its message. An agreement needs both endorsements. A private interpretation must keep its reader, the original speaker and any qualification. Another speaker's readings and beliefs are forbidden. A withdrawn claim can remain in history with an inactive flag.

The [evaluator](../../src/symposion/evaluation/memory/retrieval.py) replays extraction and access checks, then measures two points in the same turn.

| Stage | What counts |
| --- | --- |
| `ranked` | The first K selected history records after excluding sources already in the recent window. A reading's source round determines eligibility, even when the speaker recorded it later. |
| `packed` | Whole, correctly attributed records in the serialized request's `debate_memory` array. A long record can be skipped in favor of a lower-ranked one. The character budget includes attribution and JSON separators. |

Both stages give equal credit to `required` and supplementary `relevant` records. Other history receives zero credit. Precision divides hits by K, including unused slots. Recall divides hits by all labeled records outside the window, even if extraction missed one. MRR averages the reciprocal rank of the first hit, with zero for a miss. Each probe has equal weight. `required_complete` counts probes that recovered every required item outside the window. Current beliefs are checked separately against `belief_revision.before` and do not earn retrieval credit.

Probes with no relevant evidence (`no_hit`) or all relevant sources in view (`recent_only`) have separate counts of probes returning any history. They do not enter the ranking averages. When the window covers the whole pilot, the averages are null. Keep the same window when comparing ranking methods.

Use `per_probe.jsonl` to follow a missing ID through `extraction`, `visibility`, `selection`, `cutoff`, `budget` or `packing`. The first three identify absence from the extracted records, authorized view or selected candidates. The last three identify a rank below K, a size limit or a discrepancy between the expected and actual request. A successful backfill removes that item from final misses. `budget_dropped` and `backfilled` include irrelevant records too.

### Pilot results

With one recent round and K = 3, 13 probes needed older evidence. Two had no relevant records and one needed only recent history. All 16 belief checks passed, with zero forbidden records or attribution errors.

| Stage | Precision@3 | Recall@3 | MRR@3 | All required |
| --- | ---: | ---: | ---: | ---: |
| Ranked, either budget | 48.7% | 79.5% | 84.6% | 11/13 |
| Packed, 2,048 characters | 48.7% | 79.5% | 84.6% | 11/13 |
| Packed, 400 characters | 35.9% | 62.8% | 92.3% | 9/13 |

D09 missed the link between hiding misconduct and concealing wrongdoing before ranking. D10 recalled the price of betrayal for a question about an antique's price. This was the sole false recall across the two no-hit probes. D13 ranked a long library catalogue ahead of the relevant surveillance question. The smaller budget skipped that distractor and moved the question to first place, while losing five relevant records across the pilot. A better first hit can coexist with lower coverage. The [fixed-prefix comparison](#fixed-debate-prefix-and-memory-ablation) measures effects on actual answers separately.

## Fixed debate prefix and memory ablation

The [ablation command](../guides/cli-reference.md#debate-memory-ablation) changes the history available when **one speaker writes one answer**. This isolates the effect of answer context. Earlier decisions can already encode information from prior rounds, so the experiment does not measure the effect of removing memory from an entire debate.

The [prefix loader](../../src/symposion/evaluation/memory/prefix.py) validates all prior publications against their private turns, reconstructs the speaker's inbox, and replays committed memory updates. For the selected round it takes only pre-answer inputs, including the peer reading, dialogue act and optional provisional revision. The replay ignores both original answers for that round, their citations, outcomes and later turns. A failed source response remains eligible if its private decisions are complete.

The manifest records how evidence was fixed before generation. Historical runs use `previous-speaker-citations-v1` and take passages from the speaker's preceding contribution. With [act-aware responses](../architecture/multi-agent.md#which-replies-need-a-new-reading), `act-or-last-cited-turn-v2` gives short replies no passages. For a substantive answer or public revision it looks back to the most recent contribution **by the same speaker** with citations. This keeps evidence identical across memory conditions even when the preceding turn only asked a question.

| Condition | Prior speaker turns and peer publications | Additional memory |
| --- | --- | --- |
| `full` | All completed rounds | None |
| `window` | Most recent W rounds | None |
| `recall` | Same W rounds | Authorized older records selected and packed under the fixed budget |

The [runner](../../src/symposion/evaluation/memory/ablation.py) compares the prepared provider requests. It checks the speaker, target, focus, private decisions, observations, permitted citations, tool schema and generation settings. History notices and guidance for recalled records follow the production prompt. Each condition can call only `answer`, with the normal validation and correction rules. The order rotates across speakers and repetitions. No result feeds another condition or changes the source debate.

`manifest.json` contains the frozen blocks, three request fingerprints per block and generation order. Match results by block and iteration. Preserve each missing answer as a failure for the completion and usage reports. Separate blocks in which recall injected nothing. In the round 2 control with W = 1, all three requests were identical for every speaker.

### Round 3 pilot

The two local transcripts `beliefs-02` and `acts-01` cover one question about lifelong pain and happiness. Each contributed two speakers. Only the first used belief revision. With W = 1, K = 3 and 2,048 characters, all four recall requests received three records (961–1,154 characters). The following DeepSeek Flash totals include corrections and the failed trial.

| Condition | Valid answers | Corrections | Calls | Input tokens | Output tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full | 3/4 | 2 | 6 | 34,741 | 5,210 |
| Window | 4/4 | 3 | 7 | 29,031 | 6,693 |
| Recall | 4/4 | 0 | 4 | 18,930 | 4,172 |

P01 full (Epictetus in `beliefs-02`) failed the exact revision statement check after one correction. Three blocks have all three valid answers. Every valid answer cited only frozen evidence and addressed the selected reference. These checks establish structural validity. The next step tests what the answers actually say.

## Memory-aware blind judge

The [judge command](../guides/cli-reference.md#debate-memory-judge) asks whether each candidate answers the peer while respecting the debate so far. Each request contains **one answer**. All variants of a speaker turn share the same reference, even when the generator saw only a window. This gives the judge a consistent way to detect an omitted condition or an obsolete position. A score cannot establish which input caused the response.

The [projection](../../src/symposion/evaluation/memory/rubric.py) checks the speaker's previous turns, addressed inbox, selected target, commitment sources, revision and frozen passages. It reconstructs a small record using public argument graphs and task constraints. `own1` and `peer1` name the two sides of round 1. The judge knows the philosophers' identities for attribution. It cannot see the strategy, filenames, other candidates, source-round outcome, private reasoning or usage. The model could still infer context differences from the candidate's wording.

Each dimension has specific anchors for 0, 1 and 2. The judge supplies a short reason and evidence for every applicable score. The runtime checks references against the exact graph and permitted group. It assigns N/A locally for groundedness on short replies, for belief revision when no revision decision exists and for memory relevance when no history predates the window. N/A and failed attempts never contribute zeros to a quality mean.

| Dimension | What a 2 requires | Evidence alongside the current response |
| --- | --- | --- |
| Continuity | Preserve material qualifications or justify a change | Previous claim by this speaker |
| Attribution | Represent the peer's reasoning and its scope faithfully | Selected peer node or inference |
| Engagement | Carry out the dialogue act and explain its consequences | Same peer target |
| Groundedness | Support textual claims and mark interpretive limits | A passage cited in the candidate |
| Belief revision | Justify and apply the chosen operation, including retention | Selected prior commitment |
| Memory relevance | Use older context precisely or leave irrelevant material aside | A statement or inference older than the recent window |

The [runner](../../src/symposion/evaluation/memory/judge.py) verifies the manifest, schedule and saved trials before any requests. The private `index.json` maps each trial to a fingerprint and opaque sample ID, or null for a failed generation. `config.json` binds the model, sample mapping and prepared requests. `results.json` records attempts and judge usage, including failures. `summary.json` reports coverage, applicable counts and means. For paired analysis, join on sample ID and then use the original block and iteration. Check that all conditions have accepted grades for the dimension being compared.

### Round 3 judge pilot

DeepSeek V4 Pro assessed all 11 eligible Flash answers. The first format put valid references from both groups in a single list. Four grades passed immediately and three passed after one correction. Seven initial rejections involved `memory_relevance`. Four samples still failed after correction, three on older evidence and one on continuity. Together the 18 calls used 108,835 input and 10,029 output tokens. Rejected grades record a validation error, so the exact rejected IDs cannot be reconstructed.

The four missing grades are all three P03 conditions and P04 full. Only P02 has a complete set of first-format grades. The updated format separates `current` and `source` into two fields with independent allowed IDs. Offline comparison verified identical candidate inputs, anchors and allowed evidence across both formats for all 11 samples. Even with full coverage, this is a single-question pilot with a generator and judge from the same model family. Reference checks alone cannot verify the judge's interpretation.

One additional request per rejected sample recovered P04 full. All three P03 answers again failed the `memory_relevance` evidence check. Each request offered 18 older references and at least seven current references. The logs identify the failed check but omit the rejected values. The four calls added 25,282 tokens. The combined ledger contains seven original grades, one paired-format grade and three exhausted samples.

## Debate memory cost and effectiveness

The [offline command](../guides/cli-reference.md#debate-memory-costs) compares the cost of writing one response with the quality of that response. The original debate, retrieval, peer reading, dialogue act and revision decisions are outside the measured time and usage. The [analyzer](../../src/symposion/evaluation/memory/costs.py) verifies the frozen schedule, trial fingerprints and optional blind index, reconstructs the judge requests and validates all saved attempts. It joins by block and repetition even when the execution order rotates.

**Coverage first.** The pilot had one question, two transcripts and four speaker turns. All four recall requests included older records. Eleven of twelve generations succeeded. Eight of those eleven have valid grades. Only P02 and P04 support all three comparisons. P01 supports Recall versus Window only. P03 contributes generation costs and no scores. The three missing grades cluster on one speaker turn, which can bias the comparison.

| Condition | Answers | Graded | Calls | Tokens | Tokens per successful answer | Mean input per call | Mean turn time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Full | 3/4 | 2 | 6 | 39,951 | 13,317 | 5,790 | 5.97 s |
| Window | 4/4 | 3 | 7 | 35,724 | 8,931 | 4,147 | 7.22 s |
| Recall | 4/4 | 3 | 4 | 23,102 | 5,775.5 | 4,733 | 4.53 s |

**Cost.** Divide all generation tokens by valid answers, including the 13,801 tokens spent on P01 full in the numerator. Each answer meter already includes corrections. Recall used 35.3% fewer total tokens than Window despite 14.1% more input per call. Window required three corrections and Recall required none. On P04, the only turn where both answered in one call, Recall used 776 more tokens and took 0.46 seconds longer. The pilot cannot establish that recall reliably prevents retries.

**Paired scores.** Each row below uses only turns graded on both sides. Deltas are left minus right. A positive score delta favors the left condition. Negative token deltas indicate savings. Scores use the rubric's 0–2 scale. The last column covers only turns with an applicable revision.

| Comparison | Pairs | Mean token delta | Continuity | Attribution | Engagement | Groundedness | Memory relevance | Belief revision |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Recall vs Window | 3 | −2,780 | 0 | 0 | 0 | −0.67 | −0.33 | 0 (2 pairs) |
| Recall vs Full | 2 | −4,131 | 0 | 0 | +0.50 | −0.50 | −0.50 | 0 (1 pair) |
| Window vs Full | 2 | −2,156 | 0 | 0 | +0.50 | +0.50 | 0 | 0 (1 pair) |

Recall gained one attribution point over Window on P02 and lost one on P04. The entire drop in groundedness and memory relevance also came from P04. Its Recall answer cited Epicurus §8 for a claim about Epictetus in `p5`. The judge also described `a1` and `a2` as unsourced, although both nodes cite §8 and explicitly qualify their interpretation. A valid passage ID alone cannot establish support. Keep the recorded grade and review this distinction before treating the difference as reliable. Both comparisons with Full mix judge formats on P04. The evidence is insufficient to change the full-history default.

**Judge cost.** The 17 Flash calls used 98,777 tokens. The combined Pro ledger used 144,146 tokens over 22 attempts, including 90,552 on rejected attempts. The four recovery calls are already included. Rejected and recovery subtotals overlap. Prices are optional because the two models can have different rates.

**Reading the report.** `generation` and `groups` cover all scheduled trials. `comparisons` covers turns where recall injected records. `controls` holds empty recalls separately. Each comparison reports all attempts, successful single-call pairs, graded pairs and fully graded triplets. Dimension counts exclude N/A on either side. Missing usage makes the corresponding total unknown, with a separate subtotal for records that reported both input and output. The [tests](../../tests/evaluation/memory/test_debate_memory_costs.py) cover missing data, repetitions, partial grades and price calculations.

## Single-agent experiments

[Agent Memory Lab](../archive/agent-memory-lab.md#command-and-source-map) runs the five chat experiments with
`agent-memory-lab evaluate`. Its subcommands are `extraction`, `memory-retrieval`,
`memory-answers`, `routing` and `costs`. Use the Symposion commands above to
evaluate debate memory, topologies and corpus retrieval.
