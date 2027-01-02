# Deferred work

## 02.11 · Dialogue & Interaction Refinement

Follow the [plan](plan.md#0211--dialogue--interaction-refinement) and [decision record](plan.md#2026-12-30--0211-dialogue-and-interaction-refinement). Track explicit replies before adding more speakers.

- [x] **02.11.1 · Question & Response Tracking**
  - [x] **02.11.1.1 · Question Representation** — [Verified offline](plan.md#2026-12-30--021111-question-representation) per-question addresses, delivery, user clarification, display, repair and recovery. Historical questions remain unlabelled.
  - [x] **02.11.1.2 · Question-aware Peer Understanding** — [Verified offline](plan.md#2026-12-30--021112-question-aware-peer-understanding) eligible question selection, response correction, private memory, resume and evaluation replay.
  - [x] **02.11.1.3 · Question-aware Dialogue Act** — [Verified offline](plan.md#2026-12-30--021113-question-aware-dialogue-act) direct answers, clarification addressed to the questioner, deferral, corrections and progress checks without follow-ups.
  - [x] **02.11.1.4 · Question Response Tracking** — [Verified offline](plan.md#2026-12-30--021114-question-response-tracking) reader-specific links, multiple replies, follow-ups, rollback and reconstruction from committed publications.
  - [x] **02.11.1.5 · Question State & Validation** — [Verified offline](plan.md#2026-12-30--021115-question-state-and-validation) per-reader and per-round status, source links, distinct same-wording questions, rollback, recovery and historical replay.
- [x] **02.11.2 · Explicit Target Selection** — Choose a delivered message by ID and evaluate relevance separately from eligibility.
  - [x] **02.11.2.1 · Target Representation & Eligibility** — [Verified offline](plan.md#2026-12-30--021121-target-representation-and-eligibility) delivered candidates, reader-specific question status, explicit ID resolution, rollback and restart.
  - [x] **02.11.2.2 · LLM-based Target Selection** — [Verified offline](plan.md#2026-12-30--021122-llm-based-target-selection) candidate selection, private reasons, zero-call shortcuts, one correction, separate usage and the handoff to Peer Understanding.
  - [x] **02.11.2.3 · Target-aware Runtime & Memory** — [Verified offline](plan.md#2026-12-30--021123-target-aware-runtime--memory) one target across private decisions, windowed recall, answer retries, public links, saved debates and frozen evaluation requests.
  - [x] **02.11.2.4 · Persistence & Inspector** — [Verified offline](plan.md#2026-12-30--021124-persistence--inspector) private choices, call-free resume, legacy links, rejection of mismatched targets and Inspector navigation with restricted reasons.
  - [x] **02.11.2.5 · Validation & Regression** — [Verified](plan.md#2026-12-30--021125-validation--regression) rollback, resume, repeated local IDs, historical fingerprints and [16 live choices](docs/research/evaluation.md#message-selection-pilot). Normal order matched 6/8 versus 4/8 for previous-round routing.
- [x] **02.11.3 · Discussion State** — [Verified offline](plan.md#2026-12-30--02113-discussion-state) using a three-round exchange with one accepted and one challenged answer.
  - [x] **02.11.3.1 · Public discussion state** — Separate response coverage, clarification, resolution and repeated challenges.
  - [x] **02.11.3.2 · Answer acceptance** — Require the original questioner's [explicit acceptance](docs/architecture/multi-agent.md#when-is-a-question-resolved) and retain evidence for later objections.
  - [x] **02.11.3.3 · Inspection & regression** — Check reader-specific evidence, rollback, resume, replay and source navigation.
- [x] **02.11.4 · Act-aware Response Generation** — [Verified offline](plan.md#2026-12-30--02114-act-aware-response-generation) with short and cited replies in the same round.
  - [x] **02.11.4.1 · Evidence policy** — Keep corpus checks for substantive claims and changed beliefs.
  - [x] **02.11.4.2 · Response generation** — Generate short conversational replies with an explicit reason and a fixed peer reference.
  - [x] **02.11.4.3 · Replay & validation** — Verify mixed rounds, corrections, replay and evidence boundaries.
- [ ] **02.11.5 · Dialogue Quality Regression** — Measure response and answer rates, repeated questions, relevance and token cost on matched openings.
  - [x] **02.11.5.1 · Evaluation Dataset & Scenario Builder** — [Verified offline](plan.md#2027-01-01--02115-dialogue-quality-regression) with eight fixed scenarios and twelve T04/T05/T08 histories. The [builder](docs/guides/cli-reference.md#dialogue-regression-dataset) separates visible inputs from references and schedules six opening pairs.
  - [x] **02.11.5.2 · Deterministic Dialogue Metrics** — [Verified offline](plan.md#2027-01-01--021152-deterministic-dialogue-metrics) on 20 prefixes and saved exchanges. The [audit](docs/guides/cli-reference.md#dialogue-metrics) separates response and review opportunities, repeated links and wording, committed dialogue and attempted usage.
  - [x] **02.11.5.3 · Matched Opening & Controlled Ablation** — [Ran the Flash pilot](docs/research/evaluation.md#deepseek-flash-pilot) with six matched openings, 18 trials, 24 choices, 21 distinct continuations and 14 fixed-act replies. Two debates completed. No A/B/C group completed. All five short versus cited pairs succeeded.
    - [x] Retained both failed opening attempts. Each succeeded on its first retry. No failed reply was resampled.
  - [ ] **02.11.5.3A · Structured Response Reliability** — [Moved ahead of blind grading](plan.md#2027-01-01--021153a-structured-response-reliability) after the 18-trial pilot. Keep the original run intact.
    - [x] **02.11.5.3A.1 · Failure Diagnostics & Regression Fixtures** — [Verified offline](docs/research/evaluation.md#structured-response-reliability) with 44 responses, 16 original opening turns and [synthetic regression cases](tests/evaluation/test_dialogue_reliability.py). The [audit](docs/guides/cli-reference.md#dialogue-reliability) separates first failures, recovery and publication.
    - [x] **02.11.5.3A.2 · Runtime-owned Field Binding** — [Verified offline](plan.md#2027-01-01--021153a2-runtime-owned-field-binding) on first submissions, corrections and SQLite resume. The runtime links the selected peer focus and expands an explicit public revision in one speaker-chosen claim.
    - [x] **02.11.5.3A.3 · Argument Draft & Builder** — [Verified offline](plan.md#2027-01-01--021153a3-argument-draft-and-builder) that ordered drafts preserve joint and independent reasoning, intermediate claims, peer references and belief sources on correction and resume.
    - [x] **02.11.5.3A.4 · Question & Endorsement Schema** — [Verified offline](plan.md#2027-01-01--021153a4-question-and-endorsement-schema) that only questions carry audiences and only explicit acceptance of eligible claims produces endorsement links. Matching wording alone creates no agreement.
    - [x] **02.11.5.3A.5 · Targeted Recovery** — [Verified offline](plan.md#2027-01-01--021153a5-targeted-recovery) that one scoped correction preserves other fields, rechecks the whole answer and records the scope and outcome. Ambiguous failures can use the same retry for a complete submission.
    - [x] **02.11.5.3A.6 · Retrieval Recovery** — [Verified offline](plan.md#2027-01-01--021153a6-retrieval-recovery) that a second rejection for repeated retrieval can lead to one final decision from current readings. A decline withholds the round. Diagnostics count calls, corrections and commits separately.
    - [x] **02.11.5.3A.7 · Reliability Regression** — [Ran all 18 Flash retests](docs/research/evaluation.md#matched-reliability-regression) with the original openings. All stopped in round two. Two of 36 replies passed on first submission and three more passed after correction. None were published.
    - [x] **02.11.5.3A.8 · Endorsement Eligibility & Repair** — [Implemented and retested](docs/research/evaluation.md#endorsement-eligibility-and-repair). Batch correction recovered 16 of 29 replies. Three of 18 debates reached round three and none completed.
    - [x] **02.11.5.3A.9 · First-pass Draft Reliability** — [Compared 18 Flash submissions](docs/research/evaluation.md#first-pass-draft-reliability). Separate missing decisions, invalid types and disconnected claims before correction. Initial validity tied at 5/9. Retain v5 after 8/9 final passes against 6/9 with a single stance.
    - [ ] **02.11.5.3A.10 · Representative Draft Controls** — Defer the [compact worked example](plan.md#2027-01-02--021153a9-first-pass-draft-reliability). The repair experiment moves to P0. Reuse the three topics, longer histories and retained and revised beliefs in P1–P2.
    - [x] **02.11.5.3A.11 · P0 · Single-correction scope** — [Verified offline](plan.md#2027-01-02--021153a11-single-correction-scope) within the existing one-retry limit.
      - [x] Reproduce the decision-only failure. Reopen the draft for graph errors paired with invalid endorsements. Retain single-field and batch repairs when sufficient.
      - [x] Check merged citations, revision, target and questions before publication. Verify successful recovery, failed-round rollback, recorded scope and historical replay.
    - [x] **02.11.5.3A.12 · P1 · Relaxed Argument Graph** — [Ran 50 paired Flash tasks](docs/research/evaluation.md#relaxed-argument-graph). Retain strict v5 for debates after 30/50 final passes versus 16/50 with the experimental forms.
      - [x] Test addressable observations, thesis-free moves and unknown decisions. Preserve peer focus, citation, public revision and explicit agreement checks.
      - [x] Freeze decisions, evidence and the one-retry policy in [dialogue-graphs](docs/guides/cli-reference.md#fixed-graph-comparison). Report nine synthetic and 41 reconstructed tasks, recovery, failures and usage. Verify all 100 saved attempts offline.
    - [x] **02.11.5.3A.12A · P1.5 · Belief Revision Decoupling Experiment** — [Compared revision placement](plan.md#2027-01-02--021153a12a-belief-revision-decoupling-experiment). Keep strict v5 in regular debates.
      - [x] Reuse all 30 strict changes, including failed replies. Verify identical decisions, evidence, targets and repair limits in [dialogue-revisions](docs/guides/cli-reference.md#fixed-revision-comparison).
      - [x] Attach only the public statement and provenance to valid experimental answers. Keep private reasons, belief commits and shared agreements outside the publication step.
      - [x] [Report reliability and usage](docs/research/evaluation.md#belief-revision-decoupling). Verify 19 embedded and 17 separate passes, 53 new calls and zero calls on complete replay.
    - [ ] **02.11.5.3A.13 · P2 · Semantic Response Evaluation** — Use 02.11.5.4 to assess actual engagement, correct attribution and conditions. Include valid target IDs with irrelevant replies and paired cases changing one premise.
      - [ ] Check whether the P1.5 argument supports the published change and preserves its conditions on 13 jointly valid pairs. Report six embedded-only, four separate-only and seven double failures separately.
      - [ ] Separate the 11 jointly valid P1 pairs from 19 strict-only, five relaxed-only and 15 double failures. Report missing coverage, cost and structural failures separately from semantic scores. Keep the eight unclassified relaxed failures in the record.
    - [ ] **02.11.5.3A.14 · P3 · Independent Extraction** — Optional only if the earlier comparisons warrant it. Test an extractor on the same material and audit unsupported assumptions, missed claims, false commitments and additional calls before adoption.
  - [ ] **02.11.5.4 · Dialogue Quality Rubric & Blind Judge** — Score relevance, attribution, act fulfillment and progress on public evidence. Check addressees, genuine ambiguity, deferral reasons, unnecessary follow-ups, hidden textual claims, justified acceptance and whether linked objections address the same issue.
  - [ ] **02.11.5.5 · Quality, Cost & Regression Analysis** — Report paired differences, useful clarifications, novelty, repeated questions, missing grades, calls and tokens per effective response. Separate system effects from individual controls.
    - [ ] Report exposure to multiple targets and actual short replies. Leave unmatched debate differences undefined. Separate failed speakers from unpublished successful replies.

The [proposed expansion](plan.md#proposed-expansion-after-0211) covers 02.12 guest registration, 02.13 topics and participants, 02.14 group communication, 02.15 turn-taking and 02.16 autonomous termination. Social memory, synthesis, user participation and broader evaluation remain candidates.

## 02.10 · Architecture Consolidation

Follow [one primary debate path](plan.md#0210--architecture-consolidation). Keep earlier experiments reproducible while new features target direct peer exchange.

- [x] **02.10.1 · Primary Debate Architecture** — [Verified](plan.md#2026-12-29--02101-primary-debate-architecture) one default across the CLI, API and workspace. Three Decentralized rounds use structured arguments, peer reading, belief revision, dialogue acts and full history. Recall and dynamic termination remain optional.
- [x] **02.10.2 · Experimental Topology Isolation** — [Separated control dispatch](src/symposion/mas/topology/experiments.py) and saved Chair data from primary execution. [Verified](plan.md#2026-12-29--02102-experimental-topology-isolation) imports, session recovery, evaluation and replay compatibility.
- [x] **02.10.3 · CLI & Configuration Simplification** — New CLI, API and browser debates use Decentralized exclusively. [Verified](plan.md#2026-12-29--02103-cli-and-configuration-simplification) old sessions, form submissions and matched evaluations.
- [x] **02.10.4 · UI Simplification** — Start with the question and speakers. The [workspace](docs/guides/user-guide.md#browser-workspace) suggests a name and groups optional settings. [Verified](plan.md#2026-12-29--02104-ui-simplification) paid confirmation, mobile layout and saved Hybrid resume.
- [x] **02.10.5 · Architecture Documentation** — [Follow one three-round exchange](docs/architecture/multi-agent.md) from launch through private decisions, public messages, memory and recovery. [Verified](plan.md#2026-12-29--02105-architecture-documentation) the example and separated [historical experiments](docs/README.md#historical-topology-experiments).

## 02.9 · MAS Architecture Refactoring

All nine steps are complete. See the [acceptance checks](plan.md#029--mas-architecture-refactoring) and [Python import migration table](docs/archive/python-imports.md).

- [x] **P0 · 02.9.1 · Unified Debate Configuration** — [Verified](plan.md#2026-12-29--0291-unified-debate-configuration) equivalent settings across CLI and web, invalid combinations, legacy recovery and completed replay.
- [x] **P1 · 02.9.2 · MAS Package Organization** — [Five packages](docs/architecture/overview.md#mas-package-guide) now separate topology, communication, deliberation, memory and persistence. [Verified](plan.md#2026-12-29--0292-mas-package-organization) round commits, visibility, resume, replay and imports.
- [x] **P1 · 02.9.3 · Evaluation** (02.6.5.7) — [Grouped experiments](docs/research/evaluation.md#evaluation-package-guide) by domain and shared grading, fingerprints and metrics. [Verified](plan.md#2026-12-29--0293-evaluation) saved reports, judge recovery and offline replay.
- [x] **P1 · 02.9.4 · Tools** (02.6.5.6) — [Grouped speaker tools](docs/architecture/overview.md#speaker-tools) by capability. [Verified](plan.md#2026-12-29--0294-tools) schemas, batch order, retry limits, resume and replay.
- [x] **P1 · 02.9.5 · CLI and demo removal** (02.6.5.8) — [Separated command adapters](docs/architecture/overview.md#command-adapters), removed scripted generation and [verified](plan.md#2026-12-29--0295-cli-and-demo-removal) model consent, installed commands, archived sessions and offline evaluations.
- [x] **P2 · 02.9.6 · Frontend and replay** (02.6.5.9) — [Grouped workspace features](docs/architecture/overview.md#live-workspace-and-offline-replay) and [verified](plan.md#2026-12-29--0296-frontend-and-replay) session selection, event streaming and offline HTML export.
- [x] **P2 · 02.9.7 · Tests** — [Grouped suites by subsystem](tests/README.md), split the [web tests](tests/web/) and [verified](plan.md#2026-12-29--0297-tests) all 419 existing cases.
- [x] **P2 · 02.9.8 · Documentation** (02.6.5.10) — Separate [current guides](docs/README.md#current-system) from historical lessons and update the [repository map](docs/architecture/overview.md#repository-map). [Verified](plan.md#2026-12-29--0298-documentation) links, examples, resume and replay.
- [x] **P2 · 02.9.9 · Compatibility** — Retired 51 temporary modules after checking consumers and [replacement imports](docs/archive/python-imports.md). [Verified](plan.md#2026-12-29--0299-compatibility) shared exports, CLI help, offline results and cross-build replay and resume for all four topologies.

## 02.8 · Single Agent Memory Migration

The [02.8 migration](plan.md#2026-12-29--028-single-agent-memory-migration) is complete. See [where to run the experiments](docs/archive/agent-memory-lab.md) for commands, lesson numbers and database boundaries. Existing chat and debate databases stay in place.

- [x] **02.8.1 · Baseline tag** — Verified the annotated local tag `pre-single-agent-memory-split` at `91e8ff1`, including both memory implementations and pilot datasets.
- [x] **02.8.2 · Standalone project** — [Verified](plan.md#2026-12-29--0282-standalone-project) the local sibling `agent-memory-lab` from source and as an installed wheel. All 165 offline tests passed in both modes. Run `PYTHONPATH=src python3 -m agent_memory_lab memory-demo` from that checkout to replay M03.
- [x] **02.8.3 · Agent runtime** — [Verified](plan.md#2026-12-29--0283-agent-runtime) independent speaker history, corpus tools and round commits without chat memory. All 36 scripted debate requests matched the tag.
- [x] **02.8.4 · CLI and dependency cleanup** — [Verified](plan.md#2026-12-29--0284-cli-and-dependency-cleanup) the standalone wheel, all command registrations and debate recall with resume. Use `symposion chat --window-size K` for recent turns and `agent-memory-lab chat` for named sessions and semantic recall.
- [x] **02.8.5 · Regression checks** — [Verified](plan.md#2026-12-29--0285-regression-checks) 13 scripted configurations and 17 cross-version continuations, isolation, retrieval, rollback, belief versions and the four Inspector views. [Session tests](tests/cli/test_debate_sessions.py) now compare uninterrupted and resumed recall under two budgets.
- [x] **02.8.6 · Documentation and handoff** — [Verified](plan.md#2026-12-29--0286-documentation-and-handoff) the [repository map](docs/architecture/overview.md#repository-map), [CLI](docs/guides/cli-reference.md#choose-a-command), [lessons](docs/README.md) and offline examples. The lab tracks the open chat experiments.

## 02.6.5 · Architecture Cleanup

P0, 02.7 MAS Memory and 02.UI.1–9 are implemented. The [memory pilot](docs/research/evaluation.md#debate-memory-cost-and-effectiveness) has two fully graded speaker turns for one question. Keep the full-history default. See [plan](plan.md) for scope and checks.

- [x] **P0 · 02.6.5.1** Extracted [shared fixtures](tests/fixtures/) and split topology and structured exchange tests. All 313 tests passed.
- [x] **P0 · 02.6.5.2** Shared the argument graph through domain and moved debate response rules to MAS. Verified single-agent import isolation and legacy inbox correction.
- [x] **P0 · 02.6.5.3** Separated request building and recovery from turn execution. Verified offline request parity and retry limits.
- [x] **P0 · 02.6.5.4** Verified [synchronous round commits](docs/multi-agent/communication.md#round-execution) and rollback for private histories and message delivery.
- [x] **P0 · 02.6.5.5** Grouped the original chat memory modules and verified legacy imports, SQLite sessions and vector caching before [02.8 moved them to the lab](docs/archive/agent-memory-lab.md#command-and-source-map).

The [02.9 checklist](#029--mas-architecture-refactoring) records completion of 02.6.5.6–10.

## Phase 01 closeout and MAS handoff

[Single-agent review](docs/archive/agent-memory-lab.md#r07-walkthrough) closes Phase 01 with the Mill prototype. The items below do not block the first multi-agent experiment.

- [x] **02.1.1 · Agent abstraction and profile**. Bind identity, corpus and private session to the shared runtime. Verify with offline fixtures. See [lesson](docs/multi-agent/agent-profile.md#agent-profiles).
- [x] **02.1.2 · Philosopher corpora**. Bundle [short excerpts and an importer](docs/multi-agent/agent-profile.md#philosopher-corpora) with stable IDs, edition, translator and source references.
- [x] **02.1.2 · Live import verification**. Verified both source checksums, all 40 generated passages against the cached texts, author isolation and the contents of Epictetus §10 and Epicurus §4.
- [x] **02.1.3 · Independent execution**. Collect [independent openings](docs/multi-agent/agent-profile.md#independent-openings) with separate sessions, corpus tools, errors and per-agent metrics. Verified scripted retrieval on both expanded corpora and simulated model calls.
- [x] **02.1.3 · Live pilot**. Reviewed the user-provided DeepSeek run, citations and per-agent costs. See [pilot notes](docs/multi-agent/agent-profile.md#independent-openings).
- [ ] **Opening quality**. Evaluate query reformulation for Epictetus §10 and Epicurus §5, check unsupported inferences and track whether openings ask a focused question.
- [x] **02.1.4 · Isolation verification**. Checked both roster orders with captured mock requests and reviewed live citation logs.
- [x] **02.2 · Message protocol**. Verified two-author inboxes, round boundaries, failure handling and JSONL replay offline.
- [x] **02.2 · Live baseline review**. All six messages completed in the user-provided debate-04 run. Both objections largely repeated opening positions.
- [ ] **02.3 · Dialogue quality**. Compare autonomous dialogue acts with the fixed baseline using identical openings. Check peer interpretation, targeted responses, justified revisions and the final user question. See [plan](plan.md).
- [x] **02.3.1 · Structured argument offline implementation**. Added typed argument graph, deterministic rendering, structured protocol mode, node/inference target validation and transcript versions. Verified structural invariants, correction paths, private request boundaries and JSONL replay offline. See [lesson](docs/multi-agent/argumentation.md#structured-arguments).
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
- [x] **02.4.4.1 · Unified message protocol**. Verified shared headers, assignment boundaries and legacy records offline. See [lesson](docs/multi-agent/communication.md#message-envelope).
- [x] **02.4.4.2 · Unified inbox and routing**. Verified topology boundaries, source checks, atomic delivery and legacy replay offline. See [lesson](docs/multi-agent/communication.md#inbox-routing).
- [x] **02.4.4.3 · Agent context**. Verified recipient and round checks, chair assignment repair, peer targets and original question retention offline. See [lesson](docs/multi-agent/communication.md#agent-context).
- [x] **02.4.4.4 · Shared orchestration runtime**. Verified preflight, partial results, publication boundaries and scripted topology runs offline. See [lesson](docs/multi-agent/communication.md#round-execution).
- [x] **02.5.1 · Hybrid routing** — Verified peer graph delivery, chair focus, excerpt deduplication and isolation offline.
- [x] **02.5.2 · Matched rounds** — Verified two structured turns per speaker and private self-critique in [all four modes](docs/multi-agent/topologies.md#hybrid-debate).
- [x] **02.5 · Hybrid live pilot** — Reviewed hybrid-01. Both assigned references matched. All four arguments completed after two repairs.
- [x] **02.6.2.1 · Evaluation dataset** — Verified 76 contributions, 34 interaction pairs and 96 scheduled turns. See [dataset contract](docs/research/evaluation-methodology.md#dataset-builder).
- [x] **02.6.2.2 · Rubric v1** — Checked sample-specific grading schemas offline against 76 contributions and 34 interactions. See [scoring rules](docs/research/evaluation-methodology.md#evaluation-rubric).
- [x] **02.6.2.3 · Blind grading** — Verified 110 unique grades with DeepSeek Pro using the rubric JSON schema. Retained six invalid attempts separately. See [blind grading](docs/research/evaluation-methodology.md#blind-judge).
- [x] **02.6.2.4 · Quality improvement** — Verified 34 paired changes and three complete blocks against the pilot and judge records. See [analysis](docs/research/quality-and-cost.md#quality-improvement).
- [ ] **02.6.2.5 · Optional human calibration** — Sample across scores and tasks. Check whether high scores survive independent review. Audit current.a2 vs peer.a2 in 12627907ad66b0d560c4db3a and speaker attribution in 12984d3b4b3486344af19111. Regrade the T02 Hybrid interaction ff551491674967d12578813f with current.a1 and peer.a1 explicitly separated.
- [x] **02.6.2.3 · Hybrid response quality** — Reviewed both hybrid-01 targets against the responses and cited passages. Documented target drift and the missing §3 support separately from the live pilot.
- [x] **02.6.1 · Topology pilot runner** — Compare matched rounds with per-stage failures and resumable transcripts. See [lesson](docs/research/evaluation-methodology.md#topology-pilot).
- [x] **02.6.3.1 · Cost analysis** — Reconciled stage usage, failures, matched quality and separate judge costs across 24 debates. See [cost analysis](docs/research/quality-and-cost.md#cost-analysis).
- [x] **02.6.3.2 · Fixed opening and evidence** — Froze six pairs, audited six opening failures and checked all 24 deliveries offline with simulated completions. See [fixed inputs](docs/research/controlled-experiments.md#fixed-openings-and-evidence).
- [x] **02.6.3.3 · Communication ablation** — Ran 24 trials with six shared chair decisions. Compared visibility and target selection separately and checked T02. See [results](docs/research/controlled-experiments.md#communication-ablation).
- [x] **02.6.3.4 · Equal budgets** — Replayed 24 debates at three limits and ran 24 fresh trials at 40,000 tokens. Verified 80 blind grades and 22 eligible responses. See [results](docs/research/controlled-experiments.md#equal-token-budget).
- [x] **02.6.3.4 · Per-call usage** — Verified the 74 requests, full shared chair charges, blocked requests, repairs, unknown usage and budget stops.
- [ ] **02.6.3 · Speaker order and budget sensitivity** — Counterbalance speaker order on identical tasks. Eleven of twelve overruns affected the second speaker. Check whether 45,000 tokens improves matched coverage in a fresh run.
- [ ] **02.6.3 · Opening retrieval** — Audit T02 query coverage. Record search queries and hit IDs for diagnostics, then test vocabulary variants or fixed passage sets. Track opening failures separately from exchange failures.
- [x] **02.6.1 · Live pilot** — Verified 24 recorded trials, including 16 completed debates and three fully matched blocks. See [results](docs/research/evaluation-methodology.md#topology-pilot).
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
  - [x] **02.UI.1 · Runtime Event Protocol** — [Observe](docs/guides/api.md#runtime-events) all four topologies with versioned metadata. Publish routing references after commit and omit private content.
  - [x] **02.UI.2 · FastAPI & Live Event Streaming** — [Serve](docs/guides/api.md#local-debate-api-and-live-streaming) local sessions, committed snapshots and resumable SSE. Verify concurrent readers and owner isolation.
  - [x] **02.UI.3 · Frontend Foundation & Layout** — [Browse](docs/guides/user-guide.md#browser-workspace) saved sessions, inspect committed arguments and sources, and navigate rounds on desktop and mobile.
  - [x] **02.UI.4 · Live Debate & Session Management** — [Launch, watch and resume](docs/guides/user-guide.md#browser-workspace) sessions with explicit live consent and committed round snapshots.
  - [x] **02.UI.5 · Agent Inspector** — [Inspect](docs/guides/user-guide.md#agent-inspector) live tools, committed actions and verified citations by speaker and round. Gate private diagnostics separately.
  - [x] **02.UI.6 · Interactive Topology Visualization** — [Explore](docs/guides/user-guide.md#interactive-topology) committed deliveries by round and participant. Trace chair assignments and peer responses back to their sources.
  - [x] **02.UI.7 · Argument Graph & Belief Evolution** — [Trace](docs/guides/user-guide.md#argument-graph-and-belief-evolution) structured claims, warrants and citations. Reveal private commitments through a selected round with separate consent.
  - [x] **02.UI.8 · Metrics & Execution Timeline** — Compare [committed usage](docs/guides/user-guide.md#metrics-and-execution-timeline) across rounds and inspect timing, retries and failures in the latest run.
  - [x] **02.UI.9 · Memory Visualization** — Make memory behavior visible in the existing workspace.
    - [x] **02.UI.9.1 · Memory Configuration** — [Select answer history](docs/guides/user-guide.md#memory-configuration) on creation, show round eligibility and inspect the saved mode. Resume preserves the original settings.
    - [x] **02.UI.9.2 · Memory Inspector** — [Inspect](docs/guides/user-guide.md#memory-inspector) a speaker's active beliefs and peer readings through a committed round. Confirm private access separately and trace sources to public arguments.
    - [x] **02.UI.9.3 · Shared Memory** — [Trace](docs/guides/user-guide.md#shared-memory) visible agreements and published questions to each public source by reader and round.
    - [x] **02.UI.9.4 · Retrieval Trace** — [Inspect](docs/guides/user-guide.md#retrieval-trace) one speaker's recorded ranking, exclusions, budget and injected records. Distinguish scripted previews, skipped retrieval and missing traces.
    - [x] **02.UI.9.5 · Memory Evolution** — [Trace](docs/guides/user-guide.md#memory-evolution) versions, retention, withdrawals and peer triggers through a selected round, including resumed debates.

## 02.7 · MAS Memory

Fresh runs stay isolated by default. Explicit resume restores committed state. See [plan](plan.md).

- [x] **02.7.1 · Ownership and access** — Define authorship, visibility, writers and retention for private history, peer interpretations, beliefs, shared agreements, unresolved issues and user views.
- [x] **02.7.2 · SQLite persistence and resume** — Scope private turns, memories and vector caches by user, debate and agent. Commit private turns and public round state in one transaction. Restore only committed rounds and matching private histories on explicit resume.
  - [x] **02.7.2.1** SQLite schema and [debate catalog](src/symposion/mas/persistence/storage.py).
  - [x] **02.7.2.2** Serialize and validate [debate state](src/symposion/mas/persistence/serialization.py).
  - [x] **02.7.2.3** Commit [atomic round checkpoints](src/symposion/mas/persistence/checkpoint.py) across all four topologies.
  - [x] **02.7.2.4** Restore [runtime state](src/symposion/mas/persistence/restoration.py) from committed rounds with explicit resume.
  - [x] **02.7.2.5** Integrate CLI resume and restart tests.
- [x] **02.7.3 · Extraction and updates** — Preserve speaker, source message and round. Track attribution, endorsement, revision and withdrawal. Exclude private judgments and incomplete rounds from shared conclusions.
  - [x] **02.7.3.1 · Memory Schema & Provenance** — [Memory records](src/symposion/mas/memory/records.py) reuse Ownership and resolve each argument reference within its authorized source message. [Tests](tests/mas/memory/test_debate_memory.py) cover attribution, round boundaries and visibility.
  - [x] **02.7.3.2 · Private Memory Extraction** — [Extract](src/symposion/mas/memory/private.py) active beliefs and private readings without extra model calls. [Tests](tests/mas/memory/test_private_memory.py) cover provenance, attribution, withdrawal and isolation. Resume rebuilds the view from committed turns.
  - [x] **02.7.3.3 · Memory Versioning & Updates** — [Version](src/symposion/mas/memory/belief_versions.py) each commitment under its original belief ID. Link changes to the previous version and peer focus. [Tests](tests/mas/memory/test_belief_versions.py) cover retention, withdrawal, isolation, failed commits and resume.
  - [x] **02.7.3.4 · Shared Memory & Agreement Validation** — [Derive](src/symposion/mas/memory/shared.py) issues from published questions and agreements from unanimous, exact endorsements in one round. [Tests](tests/mas/memory/test_shared_memory.py) cover access, partial rounds, legacy checkpoints and resume.
  - [x] **02.7.3.5 · Transactional Memory Integration** — [Store](src/symposion/mas/persistence/memory_checkpoint.py) new records in the round transaction. [Tests](tests/mas/persistence/test_memory_checkpoint.py) cover atomic rollback, validated replay and legacy rounds.
- [x] **02.7.4 · Retrieval and context** — Apply identity and topology visibility rules before ranking. Include authorized memories reconstructed from legacy rounds. Inject only authorized memories into AgentContext and check Inbox boundaries.
  - [x] **02.7.4.1 · Retrieval Scope & Query** — Limit candidates to the speaker's committed view and form the query from visible material.
  - [x] **02.7.4.2 · Memory Selection & Ranking** — [Select](src/symposion/mas/memory/ranking.py) attributed history separately from active beliefs. Use source links, topical overlap and publication rounds. Return no history when evidence is weak.
  - [x] **02.7.4.3 · Context Budget & Injection** — [Limit the speaker's request](src/symposion/mas/memory/context_budget.py) to recent rounds plus complete, attributed memories on demand. [Request tests](tests/mas/memory/test_context_budget.py) cover attribution, budget limits, corrections and evidence boundaries.
  - [x] **02.7.4.4 · Runtime Integration & Regression Tests** — [Run the three modes](docs/guides/cli-reference.md#debate-memory) through the shared CLI and API runner. [Tests](tests/mas/memory/test_debate_context.py) check actual requests, correction, progress assessment and restart parity for four topologies.
- [x] **02.7.5 · Memory Isolation & Evaluation** — Verify access first, then evaluate retrieval, continuity and cost.
  - [x] **02.7.5.1 · Memory Isolation Evaluation** — [Check isolation offline](docs/guides/cli-reference.md#memory-isolation-evaluation) across users, debates, agents, topologies, committed rounds and restarts. [Fault injection tests](tests/evaluation/memory/test_memory_isolation.py) verify detection of leaks and missing controls.
  - [x] **02.7.5.2 · Retrieval Dataset & Evaluation** — [Measure retrieval and packing](docs/research/evaluation.md#debate-memory-retrieval) on 16 synthetic probes. Trace misses by stage and check current beliefs, authorization, attribution and no-hit controls.
  - [x] **02.7.5.3 · Fixed Debate Prefix & Ablation** — [Compare three answer contexts](docs/research/evaluation.md#fixed-debate-prefix-and-memory-ablation) on four frozen speaker turns. Recorded 11 valid answers in 12 trials and verified that resume skips all recorded trials.
  - [x] **02.7.5.4 · Memory-aware Blind Judge** — [Grade each answer](docs/research/evaluation.md#memory-aware-blind-judge) against the same authorized history. The first pilot graded 7 of 11 candidates. Separate current and source references in new requests and retain all attempts.
  - [x] **02.7.5.5 · Cost & Effectiveness Analysis** — [Analyze saved runs offline](docs/guides/cli-reference.md#debate-memory-costs). Pair grades with token usage and latency, count corrections and failures, and report judge attempts separately.

### Deferred · Context Budget Manager

- [ ] **Context Budget Manager** — [02.7.4.3](src/symposion/mas/memory/context_budget.py) limits recent rounds and optional memory characters. Full history and the public [progress assessment](src/symposion/mas/deliberation/termination.py) can still exceed a model's context window.
  - [ ] Budget every model request by provider and model, including tools, evidence, corrections and an output reserve. Keep the selected target and required evidence intact.
  - [ ] Trim optional history within the reader's permissions. Report what was omitted and fail clearly if required input alone exceeds the limit. Evaluate automatic windowing and recall separately from the existing fixed modes.
  - [ ] Test long debates, oversized arguments and progress checks at the token boundary. Preserve reproducible memory comparisons and resume behavior.

### Deferred · MAS memory evaluation follow-ups

- [x] Verify the [paired evidence format](docs/guides/cli-reference.md#debate-memory-judge) on the four rejected 02.7.5.4 samples. P04 full passed. P03 still failed on memory relevance across all three conditions. The original seven grades remain intact.
- [ ] Add offline fixtures for missing, malformed and out-of-scope current and older references in 02.7.5.4. Record a diagnostic code for the failed slot without storing rejected completions or accepting invalid evidence. Keep the P03 results unchanged.
- [ ] Replicate 02.7.5.5 across more questions and repetitions with one judge format. Meter initial and correction requests separately. Inspect P04's distinction between labeling an interpretation and supporting it with a passage. Keep historical grades and missing pairs visible.

- [ ] Investigate the P01 full correction failure in 02.7.5.3. Use an offline fixture to check copying the exact provisional statement into an eligible node and expansion of `$revision`. Keep the original failure in the evaluation denominator.

- [ ] Replace the conditional E5 reranking experiment with a comparison of authorized lexical and semantic candidates. D09 had no lexical candidate to rerank. Check ambiguous overlap (D10) and long distractors (D13, D15) alongside paraphrase recall. Add independently reviewed, held-out cases before drawing broader conclusions. Preserve the offline baseline for 02.7.5.3.

### Deferred · Single Agent Memory Ownership

The [lab backlog](docs/archive/agent-memory-lab.md#lessons-and-open-work) owns the open proposal to isolate named chats, excerpts and vectors by user and profile. Existing SQLite chats have no automatic migration. MAS access checks remain in Symposion.

## 01.3.6 · Human review of retrieval evaluation

Optional human review. This does not block Phase 02.

- [ ] Review the 10 Mill pilot questions (100 query–passage pairs), starting with Q08 and Q10. Run `symposion annotate` and export the ratings to `qrels.tsv`.
- [ ] Run `symposion evaluate retrieval --labels human --reviews ~/Downloads/qrels.tsv` and compare human and silver results on the same fully reviewed questions.

See the [evaluation guide](docs/single-agent/knowledge-retrieval.md#retrieval-evaluation) for grading criteria.

## Separate teaching examples from the agent package

- [x] Superseded by [02.9.5](plan.md#2026-12-29--0295-cli-and-demo-removal). Model-backed exercises remain available with explicit consent. Offline checks use tests, saved transcripts and evaluation commands. Historical scripted debates can be inspected without new model calls.

## Phase 01 chat experiments transferred to Agent Memory Lab

The [lesson map](docs/archive/agent-memory-lab.md#lessons-and-open-work) points to the separate checkout. Track these unresolved questions in `agent-memory-lab/TODO.md`.

| Original work | Lab backlog section |
| --- | --- |
| 01.4.3–4 · Persistence, extraction and ownership | Named session ownership · Conversation history and structured memory |
| 01.4.4.4–5 · Attribution, revision, relevance and hybrid ranking | Semantic accuracy of structured memories · Memory ranking and context selection |
| 01.4.4.5 · Raw-turn comparisons, ablations and judge reliability | Memory ablations and grading reliability |
| 01.4.5 · R05–R07 routing and correction trials | Routing and local setup · Reproduction notes from the 02.8.6 handoff |
| HTTP 400 test cleanup and macOS PyTorch import crash | Reproduction notes from the 02.8.6 handoff. Keep routine checks on fixture vectors. |

## Shared tool reliability

- [x] [02.11.5.3A.6](plan.md#2027-01-01--021153a6-retrieval-recovery) exercised repeated reads, repeated searches, citation checks and exhausted budgets in [the shared runtime](docs/single-agent/tool-execution.md#action-recovery) with scripted model calls.
- [x] Measured retrieval recovery in [02.11.5.3A.7](docs/research/evaluation.md#matched-reliability-regression). One repeated read triggered two calls including correction. The reply validated but its round failed. The lab owns the original 30-case dialogue benchmark and its 21 failures.
- [x] Compared [bounded recovery](docs/single-agent/tool-execution.md#action-recovery) on R06 and R07 with V2. Completion rose from 3/6 to 6/6. Both repeated reads in R06 recovered. Calls increased from 26 to 32, including two replans. R07 did not need recovery.
