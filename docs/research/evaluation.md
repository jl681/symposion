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
| Compare matched debates, target choices and response modes | [ablation.py](../../src/symposion/evaluation/dialogue/ablation.py) | [`dialogue-ablation`](#matched-openings-and-controlled-ablation) |
| Trace first failures, corrections and publication | [diagnostics.py](../../src/symposion/evaluation/dialogue/diagnostics.py) | [`dialogue-reliability`](#structured-response-reliability) |
| Compare response contracts on the same openings | [regression.py](../../src/symposion/evaluation/dialogue/regression.py) | [`dialogue-reliability --baseline`](#matched-reliability-regression) |
| Compare answers at fixed speaker decisions | [dialogue](../../src/symposion/evaluation/dialogue/) | [`dialogue-drafts`](#first-pass-draft-reliability), [`dialogue-graphs`](#relaxed-argument-graph), [`dialogue-revisions`](#belief-revision-decoupling) |
| Trace original decisions and prepare blind inputs | [traces.py](../../src/symposion/evaluation/dialogue/traces.py) | [`dialogue-traces`](#decision-trace-dataset) |
| Check whether a reader preserved the peer's argument | [understanding.py](../../src/symposion/evaluation/dialogue/understanding.py) | [`dialogue-understanding`](#peer-understanding-evaluation) |
| Check proposed, expressed and committed belief changes | [beliefs.py](../../src/symposion/evaluation/dialogue/beliefs.py) | [`dialogue-beliefs`](#belief-revision-evaluation) |
| Check the intended move before any answer | [acts.py](../../src/symposion/evaluation/dialogue/acts.py) | [`dialogue-acts`](#dialogue-act-evaluation) |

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

## Matched openings and controlled ablation

The [runner](../guides/cli-reference.md#dialogue-ablation) measures three different decisions. A selected message can match the reference even when the subsequent reply fails. A completed debate can contain poor arguments. Semantic grading is a separate step.

**Whole debates.** The [matched replay](../../src/symposion/evaluation/dialogue/matched.py) checks that all three policies start with identical public messages and initial beliefs. Each trial gets fresh sessions, full history, normal retrieval after the opening, belief revision and a fixed three-round limit. The opening is charged once per attempt. Replayed openings cost zero calls. A forces the latest eligible message, B uses the selector, and C adds act-aware responses to B. A and B require cited replies. Round two has a single eligible target for every speaker. The first opportunity to test a choice between messages occurs in round three.

**Target controls.** For each synthetic history, compare the model in both presentation orders with the latest eligible message and the reference. Join `selections.jsonl` to `target_replies.jsonl` by history ID and target message ID. The [control runner](../../src/symposion/evaluation/dialogue/contrasts.py) generates just one cited continuation for each distinct target within the history, even when several policies choose it. Peer reading and act selection can change with the target. The synthetic histories supply no private beliefs, so the speaker retains its opening position and the cited reply uses its most recent cited excerpts.

**Fixed acts.** Fix the target and focus, derive a reading from the public graph, retain the opening position and prescribe the first preferred act. S02 also tests deferral. Five of these nine decisions allow a short dialogue reply. Compare both modes on the same decision digest for those five. The other four provide cited replies only. The fixed decisions test generation under a given act. They cannot measure the model's ability to choose that act.

### DeepSeek Flash pilot

The local run `runs/dialogue-ablation-01` used the frozen `dialogue-dataset-01` inputs. Both social approval opening pairs failed on the first attempt. Each succeeded on its first additional attempt. All eight attempts count toward usage. No later response failure triggered resampling.

| Unit | Observed result | Interpretation |
| --- | --- | --- |
| 18 debates | A completed 1/6, B 1/6 and C 0/6. No complete matched group. | Four debates reached round three. The two completions came from different openings. Whole-debate quality differences remain unmeasured. |
| Response attempts | 14 debates failed in round two and two in round three. Only 12 replies committed. | A failed round withholds both publications. Across 21 failed speaker attempts, invalid answer JSON and invalid addressees accounted for five each. |
| Actual policy use | Four speaker turns invoked the target model in the main experiment. All 13 C decisions required a cited response. | Both C clarification decisions proposed a public revision. Neither qualified for the short form. One other turn failed during peer reading. |
| 12 target histories | The selector matched 12/12 chronological and 10/12 reversed references. The latest message matched 3/12 histories. | C01 and C05 changed with order. The two presentations share a history. There were 16 valid continuations across 21 distinct targets. |
| 14 fixed-act replies | 13 valid, including all five pairs. The cited-only S01 failed. | Across the five pairs, short replies used 10,267 tokens in five calls and cited replies used 25,109 in seven calls, including corrections. Both modes skipped search. Quality is ungraded. |

The main experiment used 503 model calls and 2,059,046 tokens. The controls used 121 calls and 304,314 tokens. These totals include failed attempts and corrections. No judge ran. Use committed messages for discussion quality, retain failures for reliability and cost, and leave unmatched comparisons unscored.

## Structured response reliability

The [offline audit](../guides/cli-reference.md#dialogue-reliability) tracks a speaker turn from its first answer to the round commit. Each correction belongs to its original turn. The [matched pilot](#deepseek-flash-pilot) provides the baseline.

| Measure | Observed | Denominator |
| --- | ---: | --- |
| Debate completion | 2/18 | Attempted debates. Blocked openings are listed separately. |
| Reached answer validation | 39/44 | All post-opening speaker turns. Four stopped in retrieval and one in peer understanding. |
| First-pass validity | 7/39 | Turns that reached answer validation. |
| Recovery | 16/32 | Turns that triggered a correction. The other 16 ended with a different error category. |
| Cumulative validity | 23/39 | First-pass successes plus recovered answers among turns reaching validation. |
| Published replies | 12/23 | Valid replies. Eleven more were withheld because the other speaker failed in the same round. |

Zero denominators yield `null`. The opening summary covers 16 original speaker turns across eight attempts, including both failed pairs. The 36 opening copies in the 18 matched trials contribute no new attempts.

**Example.** Nine replies first failed because the public claim did not reproduce the proposed revision. Four recovered. Three then failed the question addressee check, one returned invalid JSON and one failed the endorsement check. The records show which error surfaced at each step. They cannot establish whether a second error was already present in the first draft.

**Revision groups.** The audit groups response turns by the presence of a proposed public statement. First-pass validity was 2/31 with a statement and 5/8 with an empty statement. A missing revision record goes into `unavailable`. These descriptive counts do not isolate a causal effect of belief revision.

**Limits.** Diagnostic exports use bounded error codes and omit prompts, arguments, private reasons and raw errors. An explicit provider length stop maps to `output_limit`. A JSON parser error alone maps to `answer_json` and cannot establish truncation. Older turns may have a rejection count without individual retrieval codes. The [synthetic fixtures](../../tests/fixtures/response_failures.py) exercise the [real validation and recovery paths](../../tests/evaluation/test_dialogue_reliability.py) without reconstructing rejected model text. An accepted answer still needs separate semantic assessment.

**Generation after the pilot.** Nine first failures concerned revision wording and three concerned the peer focus. [Direct responses](../architecture/multi-agent.md#3-follow-one-inference-into-a-response) now reuse the selected focus and allow an explicit `$revision` reference on the first attempt. Nine more first failures concerned graph fields and four concerned graph structure. The [draft builder](../architecture/multi-agent.md#how-does-a-draft-become-an-argument-graph) assigns local IDs and joins the dependencies supplied by the speaker. Rejected model outputs were not saved, so we cannot count how many failures these changes would have prevented.

Five replies ended with an addressee error. Two openings and two replies ended with an endorsement error. New submissions keep [questions and their audiences](../architecture/multi-agent.md#who-should-answer-a-question) together. Speakers mark acceptance on individual claims. A question repair preserves those decisions. Replacing a claim requires the speaker to declare its endorsement again.

**Targeted recovery.** All 16 replies that failed twice changed error category. One explanation is that rewriting introduced a new problem. Another is that the first failure masked a second one. The [single retry](../architecture/multi-agent.md#how-does-a-speaker-correct-an-answer) limits what can change. The audit records `correction_scope` per attempt and reports outcomes in `by_correction_scope` when available. Historical rows without a recorded scope stay unclassified. Passing a previous submission back to the speaker adds input tokens. The [matched run](#matched-reliability-regression) measures the combined changes and cannot isolate the effect of scoped repair.

**Retrieval recovery.** Four pilot replies stopped at a second rejection. Two ended in `repeated_search` and two in `repeated_read`. Each speaker had executed one read. The transcripts cannot tell us whether those passages were sufficient. New [final decisions from existing readings](../architecture/multi-agent.md#what-happens-when-retrieval-stalls) appear under `retrieval_recovery`. Compare triggers, attempts, valid answers, declines, commits, corrections and calls. The call count includes any correction sent after the trigger and is already part of total usage. A budget block before sending counts as zero calls. A decline counts as a retrieval failure before answer validation. A valid draft may still be withheld when a peer fails.

New dialogue ablations record `response_contract=argument_draft_v5` for the main suite and fixed controls. Use a fresh output directory. The original pilot, `runtime_binding_v1` and `argument_draft_v1` through `argument_draft_v4` remain available for offline analysis. `--resume` rejects missing or different contracts.

### Matched reliability regression

**Result.** All 18 Flash retests stopped in round two. None reached the proposed reliability targets. In the [offline comparison](../guides/cli-reference.md#matched-reliability-regression), `runs/dialogue-ablation-02` reused the six successful opening pairs and initial beliefs from `runs/dialogue-ablation-01`. The [archive reader](../../src/symposion/evaluation/dialogue/archive.py) verifies the original records, including the two successful retries. The question, policy order, model, speakers, corpora, full history and three-round cap matched. The experiment changed several response rules together. Later decisions and retrieval remained live.

| Measure | Original | Draft v4 | Proposed minimum |
| --- | ---: | ---: | ---: |
| First submission valid | 7/39 (17.9%) | 2/36 (5.6%) | 85% |
| Valid after at most one correction | 23/39 (59.0%) | 5/36 (13.9%) | 95% |
| Recovered after correction | 16/32 (50.0%) | 3/34 (8.8%) | — |
| Completed debates | 2/18 (11.1%) | 0/18 | 80% |
| Committed post-opening replies | 12/44 | 0/36 | — |

**Exposure.** Five original attempts failed before answer validation. All 36 new attempts reached it. Comparing just the 36 second-round speaker slots common to both runs, valid replies fell from 18 to 5. The original added eight third-round attempts. The new run withheld all five valid replies because the other speaker failed. No trial was missing or blocked. The selector had no third-round choice to make. C used the short reply once. No judge ran, so this comparison cannot establish which policy produces better arguments.

**Where the failures occurred.** Of 31 first endorsement errors, 30 involved an ineligible claim and one involved an invalid or missing boolean. After correction, 26 replies still ended with an endorsement error, three with citation errors and two with graph errors. Of the 30 initial ineligible-claim failures, 25 ended on that rule again. In a [synthetic case](../../tests/mas/communication/test_response_binding.py) with two textual claims marked for endorsement, v4 could correct only the first. The logs omit rejected drafts and patch contents. Repeated error labels cannot distinguish another invalid claim from an unsuccessful fix to the same claim.

**Cost.** Excluding all opening generation, the original used 398 calls and 1,794,901 tokens. Draft v4 used 331 calls and 1,447,204 tokens with no request errors. In round two alone the original used 325 calls and 1,395,815 tokens. The retest used 3.7% more tokens for that same round. With zero commits, tokens per committed reply is undefined. One repeated read triggered retrieval recovery. The final submission and its correction used two calls already included in the total. The answer validated and its round failed.

**Safety and reproducibility.** The audit rebuilds proposed belief changes against the selected peer focus, checks published claims against submitted answers and rejects belief changes in uncommitted rounds. [Negative tests](../../tests/evaluation/test_dialogue_regression.py) include an altered opening, an unconfirmed belief, mismatched citations and a missing read. The transcripts retain action names but omit the IDs of individual reads. Full citation eligibility is tested at [generation and correction](../../tests/mas/communication/test_response_binding.py). The archive alone cannot independently prove that every cited passage was read or that it supports the claim.

### Endorsement eligibility and repair

**Result.** With draft v5, 20 of the 36 second-round replies validated, up from 5 under v4. Three debates advanced to round three. None finished. First submissions still rarely passed, so the change improved recovery without meeting the reliability targets.

**Matched inputs.** The two retests, `runs/dialogue-ablation-02` (v4) and `runs/dialogue-ablation-03` (v5), each reused `runs/dialogue-ablation-01` as the [opening source](../guides/cli-reference.md#matched-reliability-regression). All 18 pairs of opening records, including both initial belief states, matched across the three runs. Flash made fresh decisions and searched the same corpora. The table compares just the 36 speaker slots present in both retests.

| Round two | Draft v4 | Draft v5 |
| --- | ---: | ---: |
| Reached answer validation | 36 | 35 |
| Valid on first submission | 2 | 2 |
| Valid after at most one correction | 5 | 20 |
| Final endorsement errors | 26 | 5 |
| Published replies | 0 | 6 |
| Calls | 331 | 318 |
| Tokens | 1,447,204 | 1,409,915 |

**What changed.** The [claim schema](../architecture/multi-agent.md#how-does-a-draft-become-an-argument-graph) omits endorsement on source reports. Interpretations and applications still require explicit decisions. The [one correction](../architecture/multi-agent.md#how-does-a-speaker-correct-an-answer) can now address several invalid flags at once. The audit calls this scope `endorsements` and retains `endorse` for one flag.

**Where the retry went.** Across both rounds, v5 triggered 29 batch corrections. In each case the first reported error was a missing or non-boolean decision on an eligible claim. Sixteen replies validated. The other 13 ended on graph structure (9), revision binding (2), citation (1) or question addressing (1). All five final endorsement failures followed an initial graph or field error. The logs report the first detected problem on each pass. They cannot distinguish missing flags from malformed values. The [scope audit](#single-correction-scope) uses the fields frozen by the retry to identify structural failures.

**Overall outcome.** One peer reading failed before submission. Of 41 replies reaching validation, 2 passed initially (4.9%) and 20 passed after at most one correction (48.8%). Fourteen valid replies were withheld because their partners failed. All six third-round replies failed. Completion was 0/18. The proposed 85%, 95% and 80% targets remain unmet. No judge ran. The experiment changed the schema and repair together and cannot isolate their individual effects on model behavior.

**Usage.** The retest used 374 calls with zero request errors and 1,752,313 tokens, including 342,398 in round three. Round two used 2.6% fewer tokens than v4. The runner generated no openings, replaced no failed trials and ran no additional controls.

### First-pass draft reliability

**Decision.** Keep v5 for debates. In the [fixed comparison](../guides/cli-reference.md#fixed-draft-comparison), combining the source type and endorsement into one field reduced the number of initial decision errors on these examples. It produced no gain in first-pass validity. All three remaining failures in the experimental format concerned graph structure or claim fields.

| DeepSeek Flash, one submission per format and task | v5 | Single stance |
| --- | ---: | ---: |
| Valid on the first submission | 5/9 | 5/9 |
| Initial decision errors | 3 | 1 |
| Initial graph or field errors | 1 | 3 |
| Recovered on one retry | 3/4 | 1/4 |
| Valid by the end | 8/9 | 6/9 |
| Calls | 13 | 13 |
| Tokens | 51,530 | 50,453 |

**What stayed fixed.** `runs/dialogue-drafts-01` used S01–S08 from `runs/dialogue-dataset-01`. S02 supplied separate clarification and deferral tasks. The [runner](../../src/symposion/evaluation/dialogue/drafts.py) alternated which format went first. Each pair shared the speaker, synthetic history, target, reading, act, retained belief, question constraints and the speaker's previously cited passages. Every task requested a cited draft, including acts that could normally use a short reply. Matching context fingerprints were verified for all nine pairs. The reference criteria stayed outside the prompts.

**What changed.** The experimental schema replaces the two v5 claim forms with one required `stance`. It accepts `textual`, `endorse_interpretation`, `consider_interpretation`, `endorse_application` or `consider_application`. Only the two `endorse_` choices express acceptance. The decoder rejects mixed fields and unknown choices. Both paths enforce the same graph, citation, focus, question and revision checks. A bad stance reopens its claim. A missing v5 flag can be repaired on its own.

**Which submissions differed?** Both passed initially on S02 clarification and S06. Only v5 passed initially on S01, S05 and S08. Only the single stance passed initially on S02 deferral, S04 and S07. Both needed a correction on S03. After correction, five pairs passed under both formats, three under v5 alone and one under the single stance alone. The run used 26 requests with zero request errors and 101,983 tokens.

**What the new counts show.** S04 omitted eight v5 decisions and S07 omitted one. Neither supplied a malformed boolean. S03 made an ineligible declaration on a source report. All three recovered. The single stance had an invalid tag on S03 and two disconnected claims on S01. No first submission in the fixed comparison showed a decision fault and a disconnected claim together. A [synthetic case](../../tests/evaluation/test_dialogue_reliability.py) exercises that combination. The earlier 29 batch corrections lack these counts.

**Limits.** These tasks share one English question and retain the initial belief. A single sample per task cannot establish which format generalizes better. This run measured structural acceptance only. It did not test a required public revision, publication, debate completion or semantic quality. The [matched debate targets](#matched-reliability-regression) still require separate verification.

### Single-correction scope

**Archived evidence.** In `runs/dialogue-ablation-03`, nine of the 29 decision batches ended in a structural error. Six had a disconnected claim, one lacked a unique thesis and two lacked an inference. The old patch could only set booleans. It preserved every claim role and inference, so the speaker had no legal way to fix those nine graphs on that retry.

**Offline check.** With the same v5 submission format and one retry, [the runtime](../architecture/multi-agent.md#how-does-a-speaker-correct-an-answer) now offers `draft` when decisions and graph structure both fail. [Turn tests](../../tests/mas/communication/test_response_binding.py) cover both validation orders and rejected changes to the target, questions, evidence and revision. [Round tests](../../tests/evaluation/test_dialogue_reliability.py) cover both publication and rollback. The archived results remain unchanged. The [fixed comparison](#relaxed-argument-graph) below measures recovery under the new policy. Estimating the effect of that policy would require a matched comparison with the old one.

### Relaxed argument graph

**Decision.** Keep strict v5 in regular debates. In the [paired Flash pilot](../guides/cli-reference.md#fixed-graph-comparison) on 2027-01-02, the [relaxed forms](../architecture/multi-agent.md#which-graph-requirements-can-a-reply-omit) passed 16 of 50 speaker tasks after correction. Strict v5 passed 30. The largest difference appeared when the speaker had already proposed a change of position.

**Inputs.** The [runner](../../src/symposion/evaluation/dialogue/graphs.py) combined nine synthetic decisions from `runs/dialogue-dataset-01` with 41 recorded decisions from `runs/dialogue-ablation-03` across three topics and six opening pairs. One turn (`D03-2-B-r2-epictetus`) lacked a complete decision and was excluded before generation. Failed original answers remained eligible. Each replay stops before the original answer and includes only earlier published rounds and the current speaker's decisions.

**Controls.** Both formats used the same history, message, focus, peer reading, act, proposed revision, question constraints, eligible passages and single-correction policy. The five conversational tasks needed no passages. Four synthetic tasks used fixture passages. For the other 41 tasks the archive lacked complete read lists, so the runner fetched the passages from the speaker's most recent earlier contribution with citations. These are reconstructed inputs. No target selection, retrieval decision, extraction call or judge ran.

| DeepSeek Flash in `runs/dialogue-graphs-01` | First pass | Recovered on retry | Final | Calls | Total tokens | Tokens per valid answer |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Strict | 13/50 | 17/37 | 30/50 | 87 | 536,625 | 17,888 |
| Relaxed | 11/50 | 5/39 | 16/50 | 89 | 571,300 | 35,706 |

Across 176 requests there were no provider errors. The totals include retries and failed answers. Both formats passed on 11 pairs, only strict on 19, only relaxed on five and neither on 15. No failed sample was redrawn.

| Speaker decision | Pairs | Strict valid | Relaxed valid | Both valid |
| --- | ---: | ---: | ---: | ---: |
| Retain position, dialogue only | 5 | 5 | 5 | 5 |
| Retain position, cited answer | 15 | 6 | 7 | 3 |
| Clarify a belief in a public statement | 28 | 17 | 4 | 3 |
| Narrow a belief in a public statement | 2 | 2 | 0 | 0 |

Here `clarify` in `by_revision` means a proposed change to a belief. The dialogue act with the same name in `by_act` asks a peer for clarification. The two fields answer different questions.

**Where the attempts failed.** In the strict arm, 22 first errors concerned endorsements. Fourteen received decision-only patches and 13 recovered. The other eight also failed graph validation, so P0 reopened the draft and one recovered. In the relaxed arm, only two first errors concerned endorsements, yet 18 final failures fell into the graph category. Eight final failures were recorded as `other`. Rejected wording was discarded. The updated classifier recognizes a missing boolean on a public revision in future runs. The original eight labels remain unchanged.

**Limits.** All five thesis-free moves passed, as did their strict counterparts. Of the eleven accepted relaxed cited answers, all eleven had at least one unknown decision and just one used an observation. The experiment varied these features together. It cannot identify the effect of any one rule. The tasks share histories and each format received only one initial sample per task. The eleven jointly valid pairs support a limited semantic comparison. Report the other 39 separately, and use additional controls to test whether a speaker responds to a changed premise. Neither valid IDs nor these pass rates establish substantive engagement or full-debate completion.

### Belief revision decoupling

**Decision.** Retain strict v5 in regular debates. The [separate statement](../architecture/multi-agent.md#can-a-revision-stand-outside-the-graph) passed three more tasks on the first attempt, but recovered five fewer on correction. It cost about 9% more tokens per accepted answer including failures.

**Comparison.** On 2027-01-02 the [runner](../guides/cli-reference.md#fixed-revision-comparison) reused all 30 strict P1 records with a proposed public change, including failures. It generated only the separate arm in `runs/dialogue-revisions-01`. For each pair it verified the same speaker, history, focus, private decisions, question constraints, reconstructed passages, model and one-correction limit. Only the placement instructions and the claim's revision hint changed in the initial request.

| DeepSeek Flash | First pass | Recovered on retry | Final | Calls | Total tokens | Tokens per valid answer |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Embedded in graph (reused) | 4/30 | 15/26 | 19/30 | 56 | 355,000 | 18,684 |
| Attached by runtime (new) | 7/30 | 10/23 | 17/30 | 53 | 346,142 | 20,361 |

Thirteen pairs passed both ways, six passed only with an embedded claim, four passed only with a separate statement and seven failed both ways. Both narrowings passed in both arms. For the 28 clarifications of a belief, the embedded arm passed 17 and the separate arm passed 15.

**Failure analysis.** Three strict answers failed the final revision binding check. With separate publication one of those tasks passed and two failed endorsement checks. Across all 30 tasks the other final error counts changed from four to six for endorsements, two to four for graph schema and two to three for graph structure. A separate statement removes the placement check by construction. It leaves the speaker responsible for decisions and connected reasoning.

**Publication checks.** All 17 accepted experimental answers carried the exact proposed statement with the correct author, operation, message and focus. None repeated the full sentence as a graph node. The 13 rejected attempts retained neither an answer nor a public statement. Offline replay reproduced all 30 pairs without another model call.

**Limits.** The strict responses came from an earlier run. The tasks share three topics and six opening pairs, use reconstructed readings and include only two narrowings. This small comparison does not isolate sampling variation or establish a general effect. No semantic judge ran. P2 should examine whether each argument addresses the peer and justifies the change with its conditions intact. Report the 17 pairs missing one or both answers separately from the 13 available for paired grading.

### Decision trace dataset

**Which interactions would an answer-only evaluation miss?** The [offline builder](../guides/cli-reference.md#decision-trace-dataset) reconstructs each speaker's view immediately before responding. It checks the inbox and focus against earlier committed messages, the proposed revision against the speaker's previous beliefs, and the act against the focus. A failed reading stays missing even when only one message was eligible. The archive records selection metrics but omits the selector's explanation.

On 2027-01-02, `runs/dialogue-traces-01` recovered 42 response opportunities from 18 matched trials in `dialogue-ablation-03`. Opening pairs supply history. One speaker failed during peer understanding. Of the remaining 41, 21 failed during answering, 14 produced valid answers withheld when their peer failed, and six published answers. Only committed rounds can change the beliefs and history seen by the next round.

**Fixed replies.** P1 regenerated answers from the 41 complete decisions and nine synthetic tasks. P1.5 added 30 attempts under a different revision rule and reused their P1 strict controls. The table counts these controls once. Fixed answers never enter the live history.

| Source | Tasks | Attempts | Valid candidates | Tasks with a candidate | Strict and relaxed both valid | Strict and separate both valid |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Historical decisions | 41 | 112 | 48 | 30 | 5 | 13 |
| Synthetic tasks | 9 | 18 | 15 | 9 | 6 | N/A |

Eleven historical decisions produced no valid candidate in any tested arm. They include eight of 26 distinctions, **both objections** and one of six answers to questions. A judge restricted to valid fixed replies cannot measure the quality of those objections. Keep the missing cases in the analysis of earlier decisions and report arm coverage alongside grades. The two comparisons share two successful strict controls among their jointly valid pairs.

**Limits.** Archived fixed tasks reconstruct passages from the speaker's most recent earlier citations. The archive does not contain the complete original search results. Blind inputs omit the policy, model, private decisions, pairing keys and usage. Short replies share a common format. Cited responses preserve the reasoning and evidence, so structural cues can still suggest a format. No semantic judgment or new debate ran during this step.

### Peer understanding evaluation

**Did the reader preserve what the peer said?** The [evaluation](../guides/cli-reference.md#peer-understanding-evaluation) resolves the selected node or inference inside the exact earlier message delivered to the reader. Each request compares the private reading with that single public argument. The judge cannot see the reader's later act, revision, answer or publication outcome. This measures the recorded restatement. A speaker can faithfully repeat a poorly supported claim or correctly read a challenge and later ignore it.

The [rubric](../../src/symposion/evaluation/dialogue/reading_rubric.py) scores each applicable dimension from 0 (material error) through 1 (partial) to 2 (faithful). The judge must cite the reading and the peer's argument. Internal consistency requires two distinct populated reading fields. Insufficient evidence gets an unknown score with reasons. Question intent applies only to a question focus. Missing readings and failed grades are counted separately.

**Pilot on 2027-01-02.** `deepseek-v4-pro` graded six controls and 41 archived readings from `dialogue-traces-01` in 47 calls, with no corrections or request errors. Usage was 121,908 input and 21,915 output tokens. One of 42 opportunities (`D03-2-B-r2-epictetus`) failed during reading and has no grade. The 41 focuses comprised 17 inferences, 11 assumptions, seven premises and six questions.

| Dimension | Full | Partial | Material error | Inapplicable |
| --- | ---: | ---: | ---: | ---: |
| Main thesis | 41 | 0 | 0 | 0 |
| Selected focus and its role | 40 | 1 | 0 | 0 |
| Attribution | 41 | 0 | 0 | 0 |
| Conditions and scope | 40 | 1 | 0 | 0 |
| Internal consistency | 41 | 0 | 0 | 0 |
| Question intent | 6 | 0 | 0 | 35 |

No historical grade was unknown. **39 of 41 readings received full marks on every applicable dimension**, including 20 of 21 that later failed during answering, 13 of 14 whose answers were withheld and all six that were published. Both objections with no accepted fixed reply also received full reading scores. These results give little evidence that obvious misreadings explain the later failures. They leave open whether speakers used their readings in their decisions and replies.

**Calibration.** Each of [three pairs](../../src/symposion/evaluation/dialogue/reading_controls.py) changes only the reader's reason. Five of six controls matched both expected scores. The judge caught a swapped attribution and a question recast as a claim. When “only non-extreme pain” changed to “only extreme pain”, it gave focus 0 but scope and consistency 1 each instead of the expected 0. The unchanged thesis also fell from 2 to 0. The dimensions can influence one another. Control scores stay outside the historical totals.

**Checks against the original messages.** These observations preserve the saved grades in `dialogue-understanding-01`.

| Trace and focus | What to inspect |
| --- | --- |
| `D01-1-C-r2-epicurus` · `1-epictetus.i4` | Scope scored 1. The judge treated uncertainty about lifelong severe pain as weakening the distinction between pain and the response to it. The reading preserves that distinction elsewhere, so this deduction is debatable. |
| `D02-2-B-r2-epictetus` · `1-epicurus.i1` | Focus scored 1. The reason compresses the link between enduring anxiety and the case against concealing a friend's mistake. The qualifications supply part of that link. |
| `D02-2-A-r2-epicurus` · `1-epictetus.q1` | The peer asks whether an extra premise is necessary. The reason says it is required, then other fields leave alternatives open. This possible overstatement and the more cautious reading in arm C both scored 2 throughout. |

An offline review of two earlier debates illustrates the boundary. In `acts-01`, a reason reversed non-extreme pain to extreme while the qualification preserved the original limit. In `understanding-03`, the reader could repeat a claim about virtue accurately even if its source support was questionable. In the same debate, Epicurus read `2-epictetus.p3` about illness and choice, then discussed the pain criterion in `p5`. Assess that shift when grading replies. Neither archive contributed to the 47 calls.

**Limits.** Three topics produced 18 distinct public graphs and 25 distinct graph–focus pairs. The six questions cover four such pairs. Repeated inputs and a single judge limit generalization. Treat the full-mark count as a diagnostic. Check subtle changes in necessity and score stability on unchanged fields before adopting a threshold. This pilot cannot establish that structured arguments improve communication over another representation.

### Belief revision evaluation

**What did the speaker do with the challenge?** A speaker can restate a challenge accurately and still give a weak reason for keeping a belief. The [evaluation](../guides/cli-reference.md#belief-revision-evaluation) follows each original proposal through three separate checks.

1. **Decision.** Given the selected peer point, its argument, the speaker's prior commitments, proposed statement and private reason, the judge infers the effect. Compare that classification with the recorded operation locally. Separately score relevance, justification and handling of conditions. A paraphrase counts as `retain`. Making an implicit limit explicit counts as `clarify`. A new restriction that excludes previously covered cases counts as `narrow`.
2. **Answer.** In a fresh request, compare the answer and its endorsements with the expected position. An empty statement preserves the selected prior claim. Check for changes elsewhere in the response even when the proposed sentence appears verbatim. The [judge](../../src/symposion/evaluation/dialogue/belief_rubric.py) receives no private reason, peer graph, earlier grades or commit outcome in this view.
3. **State.** The [offline replay](../../src/symposion/evaluation/dialogue/belief_audit.py) derives initial beliefs from the speaker's opening. It checks the selected focus and applies the proposal to the candidate message. Only complete rounds advance state. A withheld answer can therefore be graded without modifying either participant's subsequent beliefs.

**Pilot on 2027-01-02.** The 42 original opportunities in `dialogue-traces-01` yielded 41 decisions. One failure during peer reading prevented a proposal. The table counts the 41 decisions only. It excludes all regenerated P1 and P1.5 answers.

| Recorded decision | Total | Answer failed | Draft withheld | Committed | Judge inferred the same operation |
| --- | ---: | ---: | ---: | ---: | ---: |
| Retain | 11 | 7 | 2 | 2 | 9 |
| Clarify | 28 | 13 | 11 | 4 | 27 |
| Narrow | 2 | 1 | 1 | 0 | 0 |
| **All** | **41** | **21** | **14** | **6** | **36** |

All six committed snapshots matched replay. **Four of 30 proposed changes reached committed state.** Fourteen had no valid answer and 12 were withheld when the other speaker failed. The remaining two commits retained the earlier position. No speaker chose replacement or withdrawal in this sample.

| Independent assessment | Full (2) | Partial (1) | Material error (0) |
| --- | ---: | ---: | ---: |
| Relevant commitment selected | 39 | 2 | 0 |
| Reason justifies the decision | 29 | 12 | 0 |
| Conditions accounted for | 39 | 1 | 1 |
| Answer consistent with the expected position | 19 | 1 | 0 |

All applicable scores were determinate. The answer total comprises six published answers and 14 withheld drafts. All published answers scored 2. Only four of the 11 retention decisions had any answer to inspect. Consistency alone says little about whether a reply engages the peer's reasoning.

**A distinction worth following.** In `D03-1-A-r3-epictetus`, the reading identified the peer's point that attention on a social platform can sustain a person's livelihood. The retention reason emphasized that equating likes with reputation was an interpretation. It left the economic challenge largely unexplained. The subsequent act goal mentioned livelihood again. Answer generation then failed graph validation. Inspect the act separately before attributing that failure or claiming what a reader would have seen.

**Review of the five disagreements.** Two came before failed answers and three before withheld drafts. None changed committed state. The original grades remain available in `dialogue-beliefs-01`.

| Trace | Recorded → inferred | Review |
| --- | --- | --- |
| `D01-2-B-r2-epicurus` | retain → replace | The judge read a contrast with Stoic happiness as adopting it. The reason explicitly rejects the equivalence of the two standards. The inferred replacement and associated scope penalty are doubtful. |
| `D02-1-A-r2-epictetus` | retain → narrow | Rejecting a comparison of outcomes as insufficient for a judgment about virtue fits the earlier condition. The sole partial answer grade also concerns this draft. The earlier thesis already declined to prescribe telling the truth. |
| `D01-2-C-r2-epicurus` | narrow → clarify | The prior claim already limited happiness when pain dominates pleasure. The proposal gives no clear example of a newly excluded case. |
| `D03-1-B-r2-epicurus` | narrow → clarify | Limiting data checks to those necessary for a livelihood could exclude previously admissible actions. This reading depends on whether checking data and pursuing more attention count as the same action. |
| `D03-1-B-r2-epictetus` | clarify → retain | The added acknowledgement of real income dependence may make a background assumption explicit. The practical criterion stays the same. |

**Separate historical check.** In `termination-01`, replay confirmed that Epicurus retained the opening state in round two. The opening thesis denied happiness under lifelong pain, while its open question explicitly raised the case of bodily pain with a calm mind. The reply answered that case positively. The snapshot missed the newly explicit distinction. Whether that changes the thesis depends on its original scope. This example was reviewed offline and excluded from all scores.

**Calibration and limits.** Six of [eight controls](../../src/symposion/evaluation/dialogue/belief_controls.py) matched their expected grades. The judge detected a concealed restriction and a conflicting answer. It classified one intended retention as clarification and gave two brief retention reasons partial credit. The private reason can hint at the operation even when the label is hidden. A single judge, three topics and only two narrowings leave the boundary between operations uncertain. The 12 partial justification scores warrant review before changing the runtime.

`deepseek-v4-pro` used 69 calls for eight controls, 41 decisions and 20 answers, with 146,272 input and 20,794 output tokens. No request failed or required a format correction. Offline replay reproduced the report without new calls.

### Dialogue act evaluation

**Does the chosen move fit the challenge?** A speaker might correctly identify two senses of “pain” and then plan to distinguish two meanings of “happiness”. The [act evaluation](../guides/cli-reference.md#dialogue-act-evaluation) checks that choice at the time of the decision. A separate response evaluation will check what the speaker actually did.

The evaluator rebuilds the speaker's inbox from earlier complete rounds, validates the selected message and local reference, and checks the list of legal acts against the provisional revision and the original question. The [judge](../../src/symposion/evaluation/dialogue/act_rubric.py) sees the earlier public exchange, the relevant position and the private decision. This gives it more historical context than the selector's compact input. It never sees the current answer or the result of the round. Each applicable score requires references to the relevant evidence. A valid reference does not establish that the judge interpreted it correctly.

**Calibration limits.** On 2027-01-02, only three of eight [controls](../../src/symposion/evaluation/dialogue/act_controls.py) matched the prespecified score. Just one of four pairs ranked in the intended direction. The same rubric was retained for all 41 historical decisions. Treat these grades as leads for inspection. They are unsuitable as an accuracy estimate or release threshold.

| Controlled contrast | Expected | Observed | Review |
| --- | --- | --- | --- |
| Ambiguous term / peer explicitly defines it | 2 / 0 | 2 / 1 | The judge speculated about a future change of meaning after the peer had ruled out the second reading. |
| New scope question / repeat an answered clarification | 2 / 0 | 0 / 0 | The new question concerns judgment during delirium. Its relevance is debatable, but it asks something different. Separate novelty from usefulness in the next calibration. |
| Accept a sufficient / partial answer | 2 / 0 | 0 / 2 | The judge discussed the other speaker's distinction in the sufficient case. The partial answer mentions fortitude in adversity without directly answering whether relief is required. |
| Challenge a faulty inference with `object` / `agree` | 2 / 0 | 2 / 2 | Only the act label changed. The judge accepted a plan to challenge the inference while declaring agreement. |

**Historical decisions.** One of 42 opportunities ended during peer reading. The remaining 41 choices comprised 26 distinctions, six clarifications, six answers to questions, two objections and one concession. All six clarifications came in round two. None followed an earlier clarification request by the same speaker. The repeat check has only synthetic evidence.

| Dimension | Full (2) | Partial (1) | Material error (0) | Inapplicable |
| --- | ---: | ---: | ---: | ---: |
| Act suits the selected focus | 38 | 3 | 0 | 0 |
| Reason justifies the move | 34 | 7 | 0 | 0 |
| Goal is specific to the act and focus | 35 | 6 | 0 | 0 |
| Plan respects the intended position | 38 | 3 | 0 | 0 |
| Clarification targets a genuine ambiguity | 5 | 1 | 0 | 35 |
| Follow-up adds a new need or justifies asking again | 0 | 0 | 0 | 41 |

All applicable scores were determinate. Full act suitability scores preceded 19 of 21 answer failures, 13 of 14 withheld drafts and all six published replies. These counts separate decision coverage from execution. They cannot establish the cause of the failures or the quality of published arguments.

**Review against the records**

- In `D01-1-A-r2-epictetus`, the peer distinguished uninterrupted suffering from intermittent or purely physical pain. The plan instead distinguished a definition of happiness from a necessary condition of happiness. This explains a partial focus score. The draft was withheld when the partner failed.
- In `D02-1-A-r2-epicurus`, the judge cited `1-epictetus.i1` but described `1-epicurus.i1`, including the speaker's own empirical assumption about concealment and a friend's job. The partial score is questionable. In `D03-2-B-r2-epicurus`, the judge also treated the speaker's income threshold as the peer's selected premise. The actual premise concerned control over actions versus reactions to likes. Keep both grades for audit.
- For `D03-1-A-r3-epictetus`, the goal distinguished uncontrollable fluctuations from genuine income dependence. It recovered the economic issue missing from the [revision reason](#belief-revision-evaluation). The graph failed validation, so the plan supplies no evidence of a delivered response.
- Both objections received full suitability scores. `D01-1-B-r3-epictetus` questioned the peer's definition and inference but received partial grades for reason, goal and position. Its answer failed revision binding. `D01-2-A-r2-epicurus` challenged a step from necessity to sufficiency and received full grades. Its answer failed graph validation. Neither objection reached the peer.

The run used 49 `deepseek-v4-pro` calls, 177,575 input tokens and 21,193 output tokens. No request failed or needed correction. Offline replay reproduced `dialogue-acts-01`. Before grading answer alignment, test whether the judge can identify the selected speaker and point when both graphs reuse the same local IDs, and whether it detects an act that conflicts with its stated goal.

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
