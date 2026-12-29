# Deferred work

## 02.6.5 · Architecture Cleanup

P0, 02.7 MAS Memory and 02.UI.1–9 are implemented. The [memory pilot](docs/evaluation.md#debate-memory-cost-and-effectiveness) has two fully graded speaker turns for one question. Keep the full-history default. See [plan](plan.md) for scope and checks.

- [x] **P0 · 02.6.5.1** Extracted [shared fixtures](tests/fixtures/) and split topology and structured exchange tests. All 313 tests passed.
- [x] **P0 · 02.6.5.2** Shared the argument graph through domain and moved debate response rules to MAS. Verified single-agent import isolation and legacy inbox correction.
- [x] **P0 · 02.6.5.3** Separated request building and recovery from turn execution. Verified offline request parity and retry limits.
- [x] **P0 · 02.6.5.4** Verified [synchronous round commits](docs/45-shared-orchestration-runtime.md) and rollback for private histories and message delivery.
- [x] **P0 · 02.6.5.5** Moved reusable capabilities into [memory](src/symposion/memory/). Verified legacy imports, SQLite session loading and cached vector reuse.
- [ ] **P1 · 02.6.5.6** Split tool implementations by capability.
- [ ] **P1 · 02.6.5.7** Group evaluation modules and consolidate experiment contracts.
- [ ] **P1 · 02.6.5.8** Separate CLI adapters and demos. See [teaching examples](#separate-teaching-examples-from-the-agent-package).
- [ ] **P1 · 02.6.5.9** Isolate the replay UI and test offline export.
- [ ] **P2 · 02.6.5.10** Refresh the repository map and documentation index.

- [ ] **Test resource cleanup** Verify explicit cleanup of the simulated HTTP 400 response in the memory answer tests. The offline suite reported a ResourceWarning.

## Phase 01 closeout and MAS handoff

[Single-agent review](docs/29-single-agent-review.md) closes Phase 01 with the Mill prototype. The items below do not block the first multi-agent experiment.

- [x] **02.1.1 · Agent abstraction and profile**. Bind identity, corpus and private session to the shared runtime. Verify with offline fixtures. See [lesson](docs/30-agent-profile.md).
- [x] **02.1.2 · Philosopher corpora**. Bundle [short excerpts and an importer](docs/31-philosopher-corpora.md) with stable IDs, edition, translator and source references.
- [x] **02.1.2 · Live import verification**. Verified both source checksums, all 40 generated passages against the cached texts, author isolation and the contents of Epictetus §10 and Epicurus §4.
- [x] **02.1.3 · Independent execution**. Collect [independent openings](docs/32-independent-openings.md) with separate sessions, corpus tools, errors and per-agent metrics. Verified scripted retrieval on both expanded corpora and simulated model calls.
- [x] **02.1.3 · Live pilot**. Reviewed the user-provided DeepSeek run, citations and per-agent costs. See [pilot notes](docs/32-independent-openings.md).
- [ ] **Opening quality**. Evaluate query reformulation for Epictetus §10 and Epicurus §5, check unsupported inferences and track whether openings ask a focused question.
- [x] **02.1.4 · Isolation verification**. Checked both roster orders with captured mock requests and reviewed live citation logs.
- [x] **02.2 · Message protocol**. Verified two-author inboxes, round boundaries, failure handling and JSONL replay offline.
- [x] **02.2 · Live baseline review**. All six messages completed in the user-provided debate-04 run. Both objections largely repeated opening positions.
- [ ] **02.3 · Dialogue quality**. Compare autonomous dialogue acts with the fixed baseline using identical openings. Check peer interpretation, targeted responses, justified revisions and the final user question. See [plan](plan.md).
- [x] **02.3.1 · Structured argument offline implementation**. Added typed argument graph, deterministic rendering, structured protocol mode, node/inference target validation and transcript versions. Verified structural invariants, correction paths, private request boundaries and JSONL replay offline. See [lesson](docs/34-structured-arguments.md).
- [ ] **02.3.1 · Structured argument fidelity**. The graph is implemented offline; check separately whether nodes faithfully capture each contribution, whether roles and warrants are sound, and whether per-node citations support their claims. Structural validity is not semantic validation; human review is optional.
- [ ] **02.3.1 · Downstream use of structured arguments**. The graph and `target_refs` validation are implemented offline; check whether peers and later revisions actually target node or inference IDs correctly and whether structured output changes behavior relative to flat text; otherwise treat the representation as decorative.
- [x] **02.3.1 · Validation and instrumentation**. Reject question-only evidence and invalid target roles, omit redundant inbox text and track first-pass validity and correction outcomes. Verified offline.
- [x] **02.3.1 · Live trial and schema cost**. Reviewed structured-01 against debate-04. Five of six answers passed initially, one recovered. See [plan](plan.md) for usage and limitations.
- [x] **02.3.2 · Private reading protocol**. Verified isolation, focus alignment, metering and paired input construction offline.
- [x] **02.3.1 · Inference IDs**. Allocate new inference IDs at runtime and preserve published IDs on replay. Verified offline.
- [x] **02.3.1 · Single-step graph repair**. Keep one correction and validate derived edges, citations and focus offline.
- [x] **02.3.2 · Live pilot**. Reviewed understanding-03. Six contributions completed, four readings matched target IDs, one graph repair succeeded.
- [ ] **02.3.2 / 02.6.2 · Semantic checks**. Separate source support (2-epicurus/p2 vs §5), faithful restatement and response alignment (3-epicurus focuses on p3 but discusses p5). Compare matched openings with the same focus budget.
- [x] **02.3.2 · Reading recovery**. Diagnose finish reason and tool count, retry invalid readings once and test the failure boundary offline.
- [ ] **02.3.2 · Attribution and scope**. Recheck the live read_peer failure and replay the opening behind 2-epicurus/a1. Check speaker attribution, retained qualifications and response sensitivity to a changed premise.
- [x] **02.3.3 · Dialogue act selection**. Tested independent choices, private decision boundaries, retry limits, accounting and replay offline.
- [x] **02.3.3 · Live pilot**. Reviewed acts-01, including decisions, target alignment, follow-up questions and cost.
- [x] **02.3.4 · Private belief revision**. Offline tests cover five operations, public statement checks, retries, round commits and isolation.
- [x] **02.3.4.6 · Live pilot**. Reviewed beliefs-02. All six snapshots committed after one repair each. Verified four state transitions and peer targets.
- [x] **02.3.5.1 · Repeated clarification**. Detect unresolved user assumptions without suppressing new arguments on a repeated question.
- [x] **02.3.5.6.1 · First live run**. Confirmed fallback and atomic failure in termination-01.
- [x] **02.3.5.6.2 · Evaluator replay**. Capture rejected status and references, then replay committed rounds independently.
- [ ] **02.6.2 · Retrieval and revision audit**. Inspect repeated search exhaustion in 3-epicurus and compare 2-epicurus retain with its new conditional answer.
- [x] **02.3.5.6.6 · Live comparison**. Reviewed replays 01–04. Neither version stopped.
- [x] **02.3.5.6.7 · Reference constraints and uncertainty**. Verified dynamic enums and separate continuation reasons offline.
- [ ] **02.6.2 / 02.6.3 · Deferred termination evaluation**. Replay the same cases after enum constraints. Measure semantic stops, false stops, missed stops, invalid references, uncertainty and cost under matched budgets.
- [x] **02.4.3 · Chair pilot**. Reviewed centralized-01 and verified both excerpts against opening nodes.
- [x] **02.4.4.1 · Unified message protocol**. Verified shared headers, assignment boundaries and legacy records offline. See [lesson](docs/42-unified-message-protocol.md).
- [x] **02.4.4.2 · Unified inbox and routing**. Verified topology boundaries, source checks, atomic delivery and legacy replay offline. See [lesson](docs/43-unified-inbox-routing.md).
- [x] **02.4.4.3 · Agent context**. Verified recipient and round checks, chair assignment repair, peer targets and original question retention offline. See [lesson](docs/44-agent-context.md).
- [x] **02.4.4.4 · Shared orchestration runtime**. Verified preflight, partial results, publication boundaries and scripted topology runs offline. See [lesson](docs/45-shared-orchestration-runtime.md).
- [x] **02.5.1 · Hybrid routing** — Verified peer graph delivery, chair focus, excerpt deduplication and isolation offline.
- [x] **02.5.2 · Matched rounds** — Verified two structured turns per speaker and private self-critique in [all four modes](docs/47-hybrid-debate.md).
- [x] **02.5 · Hybrid live pilot** — Reviewed hybrid-01. Both assigned references matched. All four arguments completed after two repairs.
- [x] **02.6.2.1 · Evaluation dataset** — Verified 76 contributions, 34 interaction pairs and 96 scheduled turns. See [dataset contract](docs/49-evaluation-dataset.md).
- [x] **02.6.2.2 · Rubric v1** — Checked sample-specific grading schemas offline against 76 contributions and 34 interactions. See [scoring rules](docs/50-evaluation-rubric.md).
- [x] **02.6.2.3 · Blind grading** — Verified 110 unique grades with DeepSeek Pro using the rubric JSON schema. Retained six invalid attempts separately. See [blind grading](docs/51-blind-judge.md).
- [x] **02.6.2.4 · Quality improvement** — Verified 34 paired changes and three complete blocks against the pilot and judge records. See [analysis](docs/52-quality-improvement.md).
- [ ] **02.6.2.5 · Optional human calibration** — Sample across scores and tasks. Check whether high scores survive independent review. Audit current.a2 vs peer.a2 in 12627907ad66b0d560c4db3a and speaker attribution in 12984d3b4b3486344af19111. Regrade the T02 Hybrid interaction ff551491674967d12578813f with current.a1 and peer.a1 explicitly separated.
- [x] **02.6.2.3 · Hybrid response quality** — Reviewed both hybrid-01 targets against the responses and cited passages. Documented target drift and the missing §3 support separately from the live pilot.
- [x] **02.6.1 · Topology pilot runner** — Compare matched rounds with per-stage failures and resumable transcripts. See [lesson](docs/48-topology-evaluation.md).
- [x] **02.6.3.1 · Cost analysis** — Reconciled stage usage, failures, matched quality and separate judge costs across 24 debates. See [cost analysis](docs/53-topology-costs.md).
- [x] **02.6.3.2 · Fixed opening and evidence** — Froze six pairs, audited six opening failures and checked all 24 deliveries offline with simulated completions. See [fixed inputs](docs/54-fixed-opening-evidence.md).
- [x] **02.6.3.3 · Communication ablation** — Ran 24 trials with six shared chair decisions. Compared visibility and target selection separately and checked T02. See [results](docs/55-communication-ablation.md).
- [x] **02.6.3.4 · Equal budgets** — Replayed 24 debates at three limits and ran 24 fresh trials at 40,000 tokens. Verified 80 blind grades and 22 eligible responses. See [results](docs/56-equal-budget.md).
- [x] **02.6.3.4 · Per-call usage** — Verified the 74 requests, full shared chair charges, blocked requests, repairs, unknown usage and budget stops.
- [ ] **02.6.3 · Speaker order and budget sensitivity** — Counterbalance speaker order on identical tasks. Eleven of twelve overruns affected the second speaker. Check whether 45,000 tokens improves matched coverage in a fresh run.
- [ ] **02.6.3 · Opening retrieval** — Audit T02 query coverage. Record search queries and hit IDs for diagnostics, then test vocabulary variants or fixed passage sets. Track opening failures separately from exchange failures.
- [x] **02.6.1 · Live pilot** — Verified 24 recorded trials, including 16 completed debates and three fully matched blocks. See [results](docs/48-topology-evaluation.md).
- [x] **02.6.2.4 · Self-critique references** — T01-2-independent and T02-2-independent failed after repair with nonempty target_refs. Verified the empty-array constraint on initial and repair schemas offline.
- [x] **02.6.2.4 · Question nodes** — Reviewed 16 question-edge repairs and distinguished a missing question from a low-scoring one in T03.
- [x] **02.6.3 · Structural follow-up** — Rechecked 48 responses. No reported self-critique reference or question-edge violations. Two initial question-count errors and 19 graph errors required repair.
- [ ] **02.6.3 · Repair diagnostics** — Distinguish zero from multiple questions on both attempts. Audit disconnected nodes and invalid conclusion IDs. T03-2 Centralized failed on the question count after a graph repair.
- [ ] **02.6.2 · Challenge validity**. Check whether counterexamples satisfy the target assumptions and contradict the conclusion. Compare 2-epicurus/t1 with p3 in centralized-01.
- [ ] **02.6.2 · Progress evaluator**. Measure invalid references and uncertain classifications across repeated paired trials.
- [ ] **02.3.5.6 · Live verification**. Replay termination-01 and beliefs-02 with schema v2. Check shared ambiguity, classification and an actual semantic stop.
- [x] **02.3.5.6.4 · Live replay**. Reviewed both reports and costs.
- [x] **02.3.5.6.5 · Assessment consistency**. Verified typed changes and derived progress status offline.
- [ ] **02.3.5 · Additional budgets**. Track token and elapsed time limits across speakers and evaluator calls.
- [ ] **02.6.2 · Repair dependence and drift**. Compare first-pass validity with recovery across topics. Check whether 3-epictetus/a1 adds a claim about choice under the clarify label and whether 3-epicurus preserves the conditions for tranquility.
- [ ] **02.6.2 · Revision semantics**. Check attribution of opening assumptions and dependent claims after withdrawal. Contrast paraphrase, explicit qualifications and genuinely narrower scope.
- [ ] **02.6.2 · Act selection and repair**. Vary topics and focus IDs, check reading polarity across fields, goal execution and preserved qualifications after repair. Compare explicit question targets with implicit replies.
- [ ] **01.4.5.3.2–3 · Explicit routing and task constraints**. Revisit with the centralized coordinator. Keep the existing optional TaskIntent schema. Compare task-level evidence requirements with step-level tool choices and define how to report missing evidence.
- [ ] **01.4.5.4 · Routing ablation**. Compare implicit and explicit routing on identical histories, models, tools and budgets. Count classification calls, tokens and latency. Score route selection separately from execution and final answer quality.
- [ ] **01.4.5.5 · Active clarification**. Design when to ask for clarification and how to resume the original goal after a reply. Test ambiguous and already clear questions.

## Live debate workspace

- [x] **02.UI · Live Debate Workspace** — Inspect live debates and saved rounds alongside offline evaluation replay.
  - [x] **02.UI.1 · Runtime Event Protocol** — [Observe](examples/runtime_events.py) all four topologies with versioned metadata. Publish routing references after commit and omit private content.
  - [x] **02.UI.2 · FastAPI & Live Event Streaming** — [Serve](docs/api.md#local-debate-api-and-live-streaming) local sessions, committed snapshots and resumable SSE. Verify concurrent readers and owner isolation.
  - [x] **02.UI.3 · Frontend Foundation & Layout** — [Browse](docs/user-guide.md#browser-workspace) saved sessions, inspect committed arguments and sources, and navigate rounds on desktop and mobile.
  - [x] **02.UI.4 · Live Debate & Session Management** — [Launch, watch and resume](docs/user-guide.md#browser-workspace) sessions with explicit live consent and committed round snapshots.
  - [x] **02.UI.5 · Agent Inspector** — [Inspect](docs/user-guide.md#agent-inspector) live tools, committed actions and verified citations by speaker and round. Gate private diagnostics separately.
  - [x] **02.UI.6 · Interactive Topology Visualization** — [Explore](docs/user-guide.md#interactive-topology) committed deliveries by round and participant. Trace chair assignments and peer responses back to their sources.
  - [x] **02.UI.7 · Argument Graph & Belief Evolution** — [Trace](docs/user-guide.md#argument-graph-and-belief-evolution) structured claims, warrants and citations. Reveal private commitments through a selected round with separate consent.
  - [x] **02.UI.8 · Metrics & Execution Timeline** — Compare [committed usage](docs/user-guide.md#metrics-and-execution-timeline) across rounds and inspect timing, retries and failures in the latest run.
  - [x] **02.UI.9 · Memory Visualization** — Make memory behavior visible in the existing workspace.
    - [x] **02.UI.9.1 · Memory Configuration** — [Select answer history](docs/user-guide.md#memory-configuration) on creation, show round eligibility and inspect the saved mode. Resume preserves the original settings.
    - [x] **02.UI.9.2 · Memory Inspector** — [Inspect](docs/user-guide.md#memory-inspector) a speaker's active beliefs and peer readings through a committed round. Confirm private access separately and trace sources to public arguments.
    - [x] **02.UI.9.3 · Shared Memory** — [Trace](docs/user-guide.md#shared-memory) visible agreements and published questions to each public source by reader and round.
    - [x] **02.UI.9.4 · Retrieval Trace** — [Inspect](docs/user-guide.md#retrieval-trace) one speaker's recorded ranking, exclusions, budget and injected records. Distinguish scripted previews, skipped retrieval and missing traces.
    - [x] **02.UI.9.5 · Memory Evolution** — [Trace](docs/user-guide.md#memory-evolution) versions, retention, withdrawals and peer triggers through a selected round, including resumed debates.

## 02.7 · MAS Memory

Fresh runs stay isolated by default. Explicit resume restores committed state. See [plan](plan.md).

- [x] **02.7.1 · Ownership and access** — Define authorship, visibility, writers and retention for private history, peer interpretations, beliefs, shared agreements, unresolved issues and user views.
- [x] **02.7.2 · SQLite persistence and resume** — Scope private turns, memories and vector caches by user, debate and agent. Commit private turns and public round state in one transaction. Restore only committed rounds and matching private histories on explicit resume.
  - [x] **02.7.2.1** SQLite schema and [debate catalog](src/symposion/mas/storage.py).
  - [x] **02.7.2.2** Serialize and validate [debate state](src/symposion/mas/serialization.py).
  - [x] **02.7.2.3** Commit [atomic round checkpoints](src/symposion/mas/checkpoint.py) across all four topologies.
  - [x] **02.7.2.4** Restore [runtime state](src/symposion/mas/restoration.py) from committed rounds with explicit resume.
  - [x] **02.7.2.5** Integrate CLI resume and restart tests.
- [x] **02.7.3 · Extraction and updates** — Preserve speaker, source message and round. Track attribution, endorsement, revision and withdrawal. Exclude private judgments and incomplete rounds from shared conclusions.
  - [x] **02.7.3.1 · Memory Schema & Provenance** — [Memory records](src/symposion/mas/memory.py) reuse Ownership and resolve each argument reference within its authorized source message. [Tests](tests/test_debate_memory.py) cover attribution, round boundaries and visibility.
  - [x] **02.7.3.2 · Private Memory Extraction** — [Extract](src/symposion/mas/private_memory.py) active beliefs and private readings without extra model calls. [Tests](tests/test_private_memory.py) cover provenance, attribution, withdrawal and isolation. Resume rebuilds the view from committed turns.
  - [x] **02.7.3.3 · Memory Versioning & Updates** — [Version](src/symposion/mas/belief_versions.py) each commitment under its original belief ID. Link changes to the previous version and peer focus. [Tests](tests/test_belief_versions.py) cover retention, withdrawal, isolation, failed commits and resume.
  - [x] **02.7.3.4 · Shared Memory & Agreement Validation** — [Derive](src/symposion/mas/shared_memory.py) issues from published questions and agreements from unanimous, exact endorsements in one round. [Tests](tests/test_shared_memory.py) cover access, partial rounds, legacy checkpoints and resume.
  - [x] **02.7.3.5 · Transactional Memory Integration** — [Store](src/symposion/mas/memory_checkpoint.py) new records in the round transaction. [Tests](tests/test_memory_checkpoint.py) cover atomic rollback, validated replay and legacy rounds.
- [x] **02.7.4 · Retrieval and context** — Apply identity and topology visibility rules before ranking. Include authorized memories reconstructed from legacy rounds. Inject only authorized memories into AgentContext and check Inbox boundaries.
  - [x] **02.7.4.1 · Retrieval Scope & Query** — Limit candidates to the speaker's committed view and form the query from visible material.
  - [x] **02.7.4.2 · Memory Selection & Ranking** — [Select](src/symposion/mas/ranking.py) attributed history separately from active beliefs. Use source links, topical overlap and publication rounds. Return no history when evidence is weak.
  - [x] **02.7.4.3 · Context Budget & Injection** — [Limit the speaker's request](src/symposion/mas/context_budget.py) to recent rounds plus complete, attributed memories on demand. [Request tests](tests/test_context_budget.py) cover attribution, budget limits, corrections and evidence boundaries.
  - [x] **02.7.4.4 · Runtime Integration & Regression Tests** — [Run the three modes](docs/cli-reference.md#debate-memory) through the shared CLI and API runner. [Tests](tests/test_debate_context.py) check actual requests, correction, progress assessment and restart parity for four topologies.
- [x] **02.7.5 · Memory Isolation & Evaluation** — Verify access first, then evaluate retrieval, continuity and cost.
  - [x] **02.7.5.1 · Memory Isolation Evaluation** — [Check isolation offline](docs/cli-reference.md#memory-isolation-evaluation) across users, debates, agents, topologies, committed rounds and restarts. [Fault injection tests](tests/test_memory_isolation.py) verify detection of leaks and missing controls.
  - [x] **02.7.5.2 · Retrieval Dataset & Evaluation** — [Measure retrieval and packing](docs/evaluation.md#debate-memory-retrieval) on 16 synthetic probes. Trace misses by stage and check current beliefs, authorization, attribution and no-hit controls.
  - [x] **02.7.5.3 · Fixed Debate Prefix & Ablation** — [Compare three answer contexts](docs/evaluation.md#fixed-debate-prefix-and-memory-ablation) on four frozen speaker turns. Recorded 11 valid answers in 12 trials and verified that resume skips all recorded trials.
  - [x] **02.7.5.4 · Memory-aware Blind Judge** — [Grade each answer](docs/evaluation.md#memory-aware-blind-judge) against the same authorized history. The first pilot graded 7 of 11 candidates. Separate current and source references in new requests and retain all attempts.
  - [x] **02.7.5.5 · Cost & Effectiveness Analysis** — [Analyze saved runs offline](docs/cli-reference.md#debate-memory-costs). Pair grades with token usage and latency, count corrections and failures, and report judge attempts separately.


### Deferred · MAS memory evaluation follow-ups

- [x] Verify the [paired evidence format](docs/cli-reference.md#debate-memory-judge) on the four rejected 02.7.5.4 samples. P04 full passed. P03 still failed on memory relevance across all three conditions. The original seven grades remain intact.
- [ ] Add offline fixtures for missing, malformed and out-of-scope current and older references in 02.7.5.4. Record a diagnostic code for the failed slot without storing rejected completions or accepting invalid evidence. Keep the P03 results unchanged.
- [ ] Replicate 02.7.5.5 across more questions and repetitions with one judge format. Meter initial and correction requests separately. Inspect P04's distinction between labeling an interpretation and supporting it with a passage. Keep historical grades and missing pairs visible.

- [ ] Investigate the P01 full correction failure in 02.7.5.3. Use an offline fixture to check copying the exact provisional statement into an eligible node and expansion of `$revision`. Keep the original failure in the evaluation denominator.

- [ ] Replace the conditional E5 reranking experiment with a comparison of authorized lexical and semantic candidates. D09 had no lexical candidate to rerank. Check ambiguous overlap (D10) and long distractors (D13, D15) alongside paraphrase recall. Add independently reviewed, held-out cases before drawing broader conclusions. Preserve the offline baseline for 02.7.5.3.

### Deferred · Single Agent Memory Ownership

- [ ] Extend ownership to named chat sessions. Isolate users and agent profiles sharing a session name, including excerpts and cached vectors. Define migration for legacy SQLite sessions and verify chat, resume, reset and memory evaluation compatibility.

## 01.3.6 · Human review of retrieval evaluation

Optional human review. This does not block Phase 02.

- [ ] Review the 10 Mill pilot questions (100 query–passage pairs), starting with Q08 and Q10. Run `symposion annotate` and export the ratings to `qrels.tsv`.
- [ ] Run `symposion evaluate retrieval --labels human --reviews ~/Downloads/qrels.tsv` and compare human and silver results on the same fully reviewed questions.

See the [evaluation guide](docs/07-retrieval-evaluation.md) for grading criteria.

## Separate teaching examples from the agent package

- [ ] Move the scripted agent, LLM policy, retrieval and multi-turn examples into `examples/`. Remove the dependency of `agent/policy.py` on the hardcoded fixtures in `agent/demo.py`. Update CLI entry points, tests and lesson links, and verify that the examples and live commands still work.

## 01.4.3–4 · Independent study of agent memory

- [ ] Revisit how [persistent dialogue history](docs/10-persistence.md) can support [structured philosophical memory](docs/11-structured-memory.md).
  - What does the single SQLite `turns` table preserve, and what should be derived from it?
  - How should the memory schema represent source, speaker, viewpoint, endorsement and later revisions?
  - How should the extraction policy decide what to keep, skip or validate? Compare those decisions with what to retrieve for a specific question.

## 01.4.4.5 · Semantic accuracy of structured memories

- [ ] Revisit cases where [validate_memory](src/symposion/memory/structured.py) accepts a verbatim excerpt that misrepresents the speaker's stance. For example, extracting “freedom means no interference” from “I do not believe freedom means no interference” can incorrectly label the claim as endorsed.
  - Test negation, hypotheticals and reported speech against the full source turn. Track false endorsements separately from structural validation errors.

## 01.4.4.4–5 · Memory ranking and context selection

The [cosine baseline](src/symposion/memory/retrieval.py) returns up to K results without a relevance cutoff. Agentic recall also supports explicit subject, kind, literal-term and temporal constraints. These heuristics do not establish relevance or resolve conflicting commitments.

- [ ] Reduce unrelated recent context in answers. R05 sometimes mentions education even when the inheritance-tax recall is empty. Check relevance separately from recall hits.
- [ ] Suppress unnecessary recall. In the [E5 pilot](docs/18-memory-retrieval-evaluation.md), M09 had no evidence about inheritance tax, yet T4 and T6 scored 0.87525 and 0.85138. M10 was answerable from the recent window alone, yet T2 and T1 scored 0.85014 and 0.83519. Compare a calibrated relevance cutoff with skipping retrieval when recent history suffices. Check that M09 elicits uncertainty and M10 uses T9. Track missed evidence on M01–M08.
- [ ] Compare E5 alone with BM25 and hybrid retrieval. Test normalized weighted scores against reciprocal rank fusion (RRF).
- [ ] Evaluate the [structured recall](docs/22-structured-retrieval-intent.md) subject and kind filters with live queries. Investigate commitment-aware ranking. Check that reported or hypothetical views do not displace the user's own position.
- [ ] Account for revisions when ranking current views. On M02, the superseded T1 position (0.91677) outranked the current T8 position (0.90299). Top-1 missed the update. Test whether intent-aware ranking puts T8 first for M02 while retaining both T1 and T8 for M03, which asks how the view changed. Verify the final answers separately.
- [ ] Add one signal at a time on the same queries. Track Precision@K, Recall@K, irrelevant context tokens and missed evidence before choosing a default.

See [Memory Retrieval](docs/memory-retrieval.md) for ranking methods and experiments.

## Investigate PyTorch import crashes in Codex on macOS

Deferred. Use mock encoders for automated tests. Avoid retrying real PyTorch or E5 imports in Codex while they trigger repeated macOS crash dialogs.

On 2026-12-21, Codex-launched Python 3.14.3 (ARM64, macOS 27.2.1) aborted during native library initialization. The crash report at 16:14:42 +0800 shows SIGABRT and lists libtorch_cpu.dylib. Even a standalone `import torch` failed in Codex with `bad err=11 in Xbyak::Error` and exit code 134. E5 retrieval succeeded in the user's terminal. The cause remains unknown.

- [ ] Compare interpreter paths, architecture and installed torch, sentence-transformers and transformers versions in both environments using `sys.executable` and `importlib.metadata` without importing the packages.
- [ ] Review existing Python reports in `~/Library/Logs/DiagnosticReports` alongside stderr. Check for sandbox denials at the same time and search PyTorch issues for the exact error on macOS ARM64.
- [ ] If reproduction is necessary, coordinate a single controlled comparison with the user using the same interpreter and dependencies. Capture stderr and exit status. If only Codex fails, investigate runtime restrictions. If both fail, test one dependency change at a time in a separate virtual environment.
- [ ] Document the confirmed trigger and verify the workaround with a minimal import followed by one E5 query in the affected environment. Preserve the working terminal setup.

## Dialogue tool reliability during memory evaluation

- [ ] Investigate the 21 execution failures in the first 30-case dialogue run (16 invalid repeat reads, 2 repeated searches, 3 exhausted budgets). Check the legacy evaluation path separately from agentic recovery. Investigate exhausted budgets while preserving citation validation. Compare completion rates separately from memory-only grades.

## Memory ablations and grading reliability

- [ ] Repeat the comparison on longer, independently reviewed dialogues. Hold retrieved quotes fixed and remove commitment, turn IDs or all metadata one at a time. Compare raw-turn retrieval separately.
- [ ] Audit speaker attribution and rubric coverage in Judge decisions, including M06 in dialogue and M04 and M08 in memory-only. Check whether the agent uses retrieved user positions in M07 before tuning the prompt.

## Routing evaluation follow-up

- [x] Compared [bounded action recovery](docs/27-action-recovery.md) on R06 and R07 with V2. Completion rose from 3/6 to 6/6. Both repeated reads in R06 recovered. Calls increased from 26 to 32, including two replans. R07 did not need recovery.
- [ ] Score current-view retrieval separately for top-1 rank, coverage within K and correct use in the answer. R07 trial 1 retrieved [1, 8] and correctly identified T8 as current despite failing the top-1 check.

- [ ] Compare repeated live [routing trials](docs/23-routing-evaluation.md) before and after changing routing policy. Inspect R05 answers for unrelated recent history even when the route passes.
- [ ] Compare [answer correction](docs/24-answer-validation.md) against the live R06 baseline (1/3 completed). Track recovery and extra calls.
- [ ] Recheck R07 and R05 live after [mixed retrieval handling](docs/25-hybrid-retrieval.md). Compare raw scope, executed path and citation quality.
- [ ] Evaluate task-level evidence routing separately from retrieval arguments. Separate routing decisions from output failures in evaluation metrics.
