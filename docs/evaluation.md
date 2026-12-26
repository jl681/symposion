# Evaluation and replay

[Symposion](../README.md) · [Documentation](README.md)

## Topology experiments

Preview the [topology pilot](48-topology-evaluation.md) with
`symposion evaluate topology --repeat 2`. Add `--live --output runs/topology-pilot`
to run 24 debates and record transcripts, completion, repairs and model usage.
Build [offline evaluation samples](49-evaluation-dataset.md) with
`symposion evaluate topology-dataset --run runs/topology-pilot --output runs/topology-dataset`.
Inspect the [grading rubric](50-evaluation-rubric.md) offline with
`symposion evaluate topology-rubric --dataset runs/topology-dataset`.
Preview [blind grading](51-blind-judge.md) with
`symposion evaluate topology-judge --dataset runs/topology-dataset`.
Add `--live --output runs/topology-judge --limit 5` for a paid pilot with
`deepseek-v4-pro`. Add `--resume` and remove the limit to grade the remaining samples.
Compare [paired quality changes](52-quality-improvement.md) offline with
`symposion evaluate topology-quality --dataset runs/topology-dataset --judge runs/topology-judge --run runs/topology-pilot --output runs/topology-quality`.
Audit [debate costs](53-topology-costs.md) offline with
`symposion evaluate topology-costs --run runs/topology-pilot --output runs/topology-costs`.
Add `--dataset runs/topology-dataset --judge runs/topology-judge` to compare costs against
paired quality changes and report judge usage separately.

## Communication and budget controls

Freeze [shared openings and evidence](54-fixed-opening-evidence.md) offline with
`symposion evaluate topology-freeze --run runs/topology-pilot --output runs/topology-fixed`.
Preview with `symposion evaluate topology --fixed-inputs runs/topology-fixed`.
Add `--live --output runs/topology-replay` to generate new assignments and second turns.
Each author can cite only the passages in their own opening. The four deliveries share one opening grade per author and repetition.
Add `--communication-ablation` to that fixed-input command for the
[paired communication experiment](55-communication-ablation.md). It shares one chair
decision per opening pair and compares full peer context with an excerpt, then assigned
with self-selected claims. Use a separate output directory for each experiment.
Compare [equal token budgets](56-equal-budget.md) offline with
`symposion evaluate topology-budget --run runs/topology-ablation-01 --budgets 35000 40000 45000`.
Add `--token-budget 40000` to a new fixed-input communication ablation to stop after
each request that exceeds the allowance. The crossing request still incurs usage.
Run `topology-budget` on that directory without `--budgets` and supply its matching
`--dataset` and `--judge` directories for paired quality.

## Debate replay UI

Run `symposion ui` to generate the local viewer at `runs/symposion.html` from available
pilot, communication ablation and budget runs (the recorded 01 batches). Open the HTML
file in a browser. Select a debate, play its stages or use the arrow keys. The comparison
table links to the first failure or final response. Regenerate after recording new data.

For another completed experiment use `symposion ui --run runs/my-run --output runs/my-run.html`.
Include matching `--dataset` and `--judge` directories to show scores and reasons.
The offline file embeds the selected transcripts and grades. Keep it private.

## Retrieval evaluation

After building the full Mill corpus, run `symposion evaluate retrieval` for
pooled silver-label metrics. Run `symposion annotate` to generate an offline
review page. Open the HTML, review ten candidates per question and export
the TSV. Run `symposion evaluate retrieval --labels human --reviews ~/Downloads/qrels.tsv`
to score fully reviewed questions. See the [evaluation lesson](07-retrieval-evaluation.md).

## Debate memory retrieval

Run [`symposion evaluate debate-memory-retrieval`](cli-reference.md#debate-memory-retrieval-evaluation) to see where a speaker loses earlier evidence. The [pilot](../src/symposion/data/debate_memory_pilot.json) contains 16 probes across four synthetic English and Chinese decentralized debates. Each probe fixes the completed rounds, next speaker, peer focus, expected current belief and a rationale for its evidence labels. These are constructed examples with illustrative claims and passage IDs. The labels have no independent review.

The [dataset loader](../src/symposion/evaluation/debate_memory_dataset.py) derives expected sources from the publications and private readings before running extraction. A local `q1` must match its message. An agreement needs both endorsements. A private interpretation must keep its reader, the original speaker and any qualification. Another speaker's readings and beliefs are forbidden. A withdrawn claim can remain in history with an inactive flag.

The [evaluator](../src/symposion/evaluation/debate_memory_retrieval.py) replays extraction and access checks, then measures two points in the same turn.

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

The [ablation command](cli-reference.md#debate-memory-ablation) changes the history available when **one speaker writes one answer**. This isolates the effect of answer context. Earlier decisions can already encode information from prior rounds, so the experiment does not measure the effect of removing memory from an entire debate.

The [prefix loader](../src/symposion/evaluation/debate_prefix.py) validates all prior publications against their private turns, reconstructs the speaker's inbox, and replays committed memory updates. For the selected round it takes only pre-answer inputs, including the peer reading, dialogue act and optional provisional revision. The speaker receives the passages cited in their previous contribution. This rule fixes evidence before seeing the original answer. The replay ignores both original answers for that round, their citations, outcomes and later turns. A failed source response remains eligible if its private decisions are complete.

| Condition | Prior speaker turns and peer publications | Additional memory |
| --- | --- | --- |
| `full` | All completed rounds | None |
| `window` | Most recent W rounds | None |
| `recall` | Same W rounds | Authorized older records selected and packed under the fixed budget |

The [runner](../src/symposion/evaluation/debate_memory_ablation.py) compares the prepared provider requests. It checks the speaker, target, focus, private decisions, observations, permitted citations, tool schema and generation settings. History notices and guidance for recalled records follow the production prompt. Each condition can call only `answer`, with the normal validation and correction rules. The order rotates across speakers and repetitions. No result feeds another condition or changes the source debate.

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

The [judge command](cli-reference.md#debate-memory-judge) asks whether each candidate answers the peer while respecting the debate so far. Each request contains **one answer**. All variants of a speaker turn share the same reference, even when the generator saw only a window. This gives the judge a consistent way to detect an omitted condition or an obsolete position. A score cannot establish which input caused the response.

The [projection](../src/symposion/evaluation/debate_memory_rubric.py) checks the speaker's previous turns, addressed inbox, selected target, commitment sources, revision and frozen passages. It reconstructs a small record using public argument graphs and task constraints. `own1` and `peer1` name the two sides of round 1. The judge knows the philosophers' identities for attribution. It cannot see the strategy, filenames, other candidates, source-round outcome, private reasoning or usage. The model could still infer context differences from the candidate's wording.

Each dimension has specific anchors for 0, 1 and 2. The judge supplies a short reason and evidence for every applicable score. The runtime checks references against the exact graph and permitted group. It assigns N/A locally when no revision decision exists or no history predates the window. N/A and failed attempts never contribute zeros to a quality mean.

| Dimension | What a 2 requires | Evidence alongside the current response |
| --- | --- | --- |
| Continuity | Preserve material qualifications or justify a change | Previous claim by this speaker |
| Attribution | Represent the peer's reasoning and its scope faithfully | Selected peer node or inference |
| Engagement | Carry out the dialogue act and explain its consequences | Same peer target |
| Groundedness | Support textual claims and mark interpretive limits | A passage cited in the candidate |
| Belief revision | Justify and apply the chosen operation, including retention | Selected prior commitment |
| Memory relevance | Use older context precisely or leave irrelevant material aside | A statement or inference older than the recent window |

The [runner](../src/symposion/evaluation/debate_memory_judge.py) verifies the manifest, schedule and saved trials before any requests. The private `index.json` maps each trial to a fingerprint and opaque sample ID, or null for a failed generation. `config.json` binds the model, sample mapping and prepared requests. `results.json` records attempts and judge usage, including failures. `summary.json` reports coverage, applicable counts and means. For paired analysis, join on sample ID and then use the original block and iteration. Check that all conditions have accepted grades for the dimension being compared.

### Round 3 judge pilot

DeepSeek V4 Pro assessed all 11 eligible Flash answers. The first format put valid references from both groups in a single list. Four grades passed immediately and three passed after one correction. Seven initial rejections involved `memory_relevance`. Four samples still failed after correction, three on older evidence and one on continuity. Together the 18 calls used 108,835 input and 10,029 output tokens. Rejected grades record a validation error, so the exact rejected IDs cannot be reconstructed.

The four missing grades are all three P03 conditions and P04 full. Only P02 has a complete set of first-format grades. The updated format separates `current` and `source` into two fields with independent allowed IDs. Offline comparison verified identical candidate inputs, anchors and allowed evidence across both formats for all 11 samples. Even with full coverage, this is a single-question pilot with a generator and judge from the same model family. Reference checks alone cannot verify the judge's interpretation.

One additional request per rejected sample recovered P04 full. All three P03 answers again failed the `memory_relevance` evidence check. Each request offered 18 older references and at least seven current references. The logs identify the failed check but omit the rejected values. The four calls added 25,282 tokens. The combined ledger contains seven original grades, one paired-format grade and three exhausted samples.

## Debate memory cost and effectiveness

The [offline command](cli-reference.md#debate-memory-costs) compares the cost of writing one response with the quality of that response. The original debate, retrieval, peer reading, dialogue act and revision decisions are outside the measured time and usage. The [analyzer](../src/symposion/evaluation/debate_memory_costs.py) verifies the frozen schedule, trial fingerprints and optional blind index, reconstructs the judge requests and validates all saved attempts. It joins by block and repetition even when the execution order rotates.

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

**Reading the report.** `generation` and `groups` cover all scheduled trials. `comparisons` covers turns where recall injected records. `controls` holds empty recalls separately. Each comparison reports all attempts, successful single-call pairs, graded pairs and fully graded triplets. Dimension counts exclude N/A on either side. Missing usage makes the corresponding total unknown, with a separate subtotal for records that reported both input and output. The [tests](../tests/test_debate_memory_costs.py) cover missing data, repetitions, partial grades and price calculations.

## Memory answer evaluation

After the [memory retrieval pilot](18-memory-retrieval-evaluation.md), preview
the frozen comparison with `symposion evaluate memory-answers`. Use `--live`
to generate answers and optionally `--judge-model MODEL` to grade them.
See the [experiment and checkpoint guide](19-memory-answers.md).

## Routing

Preview the fixed routing cases with `symposion evaluate routing`. Add
`--live --repeat 3 --output runs/routing-baseline` to evaluate the agent against
the pilot history. See [routing metrics and limitations](23-routing-evaluation.md).
