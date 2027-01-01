# Architecture

[Symposion](../../README.md) · [Documentation](../README.md) · [CLI reference](../guides/cli-reference.md)

Start with the [three-round Decentralized walkthrough](multi-agent.md) to follow one question from Epictetus and Epicurus's openings to their final responses. Use this page to find the code behind each step.

**Python controls who can read which messages and when a round takes effect.** The model chooses a peer claim, considers a change to its own position and decides how to respond. Both speakers use the [same turn loop](single-agent.md), each with a private session and separate books.

## Repository map

Follow a question from the top row. All Python package paths below are under [src/symposion/](../../src/symposion/).

| Step | Entry points | Responsibility |
| --- | --- | --- |
| Start a debate | [CLI](../../src/symposion/cli/__init__.py) → [debate command](../../src/symposion/cli/debate.py) or [React form](../../frontend/src/debate/LaunchDialog.tsx) → [FastAPI](../../src/symposion/web/api.py) → [web sessions](../../src/symposion/web/sessions.py) | Both resolve a [DebateConfig](../../src/symposion/mas/config.py) and call [run_configured](../../src/symposion/mas/runner.py). The browser follows [runtime events](../guides/api.md). |
| Bind the speakers | [Participant and prepare_agents](../../src/symposion/mas/runtime.py), [PhilosopherAgent](../../src/symposion/agent/philosopher.py) | Check authorship and create one in-memory session and tool registry per speaker. |
| Prepare a round | [run_decentralized](../../src/symposion/mas/topology/decentralized.py), [OrchestrationRuntime.run_round](../../src/symposion/mas/runtime.py), [MemoryAccess](../../src/symposion/mas/memory/ownership.py), [AgentContext](../../src/symposion/mas/communication/context.py) | Build both inboxes from the same committed messages before running either speaker. Both inboxes start empty. |
| Respond to a peer | [select_target](../../src/symposion/mas/deliberation/targets.py) → [read_peer](../../src/symposion/mas/deliberation/understanding.py) → [propose_revision](../../src/symposion/mas/deliberation/beliefs.py) → [select_act](../../src/symposion/mas/deliberation/acts.py) | Skip these steps on opening. Choose one eligible message, select one focus in its graph, assess one active commitment if available and choose a dialogue act. |
| Prepare one answer | [AnswerView](../../src/symposion/mas/memory/context_budget.py), [Session.prepare_turn](../../src/symposion/agent/session.py), [history](../../src/symposion/agent/history.py) | Apply an optional window or recall policy to the answer. Keep the original delivery for validation and commit. |
| Request a decision | [dialogue](../../src/symposion/agent/dialogue.py), [request builder](../../src/symposion/agent/turn_request.py), [provider](../../src/symposion/models/client.py), [policy](../../src/symposion/agent/policy.py) | Present the visible evidence and legal tools. Decode the proposed action. |
| Execute actions | [runtime](../../src/symposion/agent/runtime.py), [speaker tools](#speaker-tools), [execution rules](../../src/symposion/agent/execution.py), [recovery](../../src/symposion/agent/recovery.py) | Check prerequisites, update [turn state](../../src/symposion/agent/state.py) and validate citations. |
| Find a passage | [Corpus](../../src/symposion/knowledge/corpus.py), [BM25](../../src/symposion/knowledge/retrieval.py), [data and import guide](../../data/README.md) | Rank each author's JSONL passages and read a discovered passage by ID. |
| Validate the response | [DebateResponse.validate](../../src/symposion/mas/communication/response.py), [DebateMessage](../../src/symposion/mas/communication/messages.py) | Check the selected focus and any revised wording. Project the public argument and act from the private result. |
| Commit the round | [OrchestrationRuntime._commit_round](../../src/symposion/mas/runtime.py), [checkpoint](../../src/symposion/mas/persistence/checkpoint.py), [store](../../src/symposion/mas/persistence/storage.py) | Apply both turns and their [memory updates](#where-memory-enters-the-loop) together. Publish after the checkpoint succeeds for a saved debate. |
| Inspect or resume | [Live workspace](#live-workspace-and-offline-replay), [restoration](../../src/symposion/mas/persistence/restoration.py) | Browse committed answers or rebuild the sessions and resume at the first unfinished round. |

### How many model calls make one turn?

In the [recorded round 2 response](multi-agent.md#3-follow-one-inference-into-a-response), Epictetus executed **five actions** and made **nine model calls**.

| Calls | What happened |
| --- | --- |
| 3 | Read the peer, reconsider the opening thesis and select a dialogue act. |
| 5 | Choose `search → read → search → search → answer`. Python executes search and read locally. |
| 1 | Correct an answer that omitted the exact revised sentence from an eligible claim. The corrected answer used the same observations. |

The [six-action budget](../../src/symposion/agent/turn_request.py) counts executed actions. Private decisions and correction requests can add calls without advancing the action counter. The [speaker meter](../../src/symposion/mas/runtime.py) already includes the private calls. Adding the nested meters again would double count them.

### Where the data lives

| Location | Contents | When to use it |
| --- | --- | --- |
| [`src/symposion/data/`](../../src/symposion/data/) | Bundled passages, source catalog and pilot datasets | Search a sample, run offline checks or inspect an evaluation fixture. |
| `data/raw/` and `data/processed/` | Local originals and per-author JSONL corpora with manifests | [Import books](../../data/README.md) for live debates. Retain the processed editions used by saved sessions. |
| `data/sessions/debates.sqlite3` | Default store for named CLI debates and the workspace, including private records | [Resume an interrupted debate](../guides/cli-reference.md#named-debate-sessions) or inspect a committed round. |
| `runs/` | Locally generated transcripts, experiment directories, grades and reports | [Compare or replay experiments](../research/evaluation.md#recorded-batches-and-new-runs). A JSONL export alone cannot resume a debate. |

[`paths.py`](../../src/symposion/paths.py) locates the package data separately from the working directory. For editable installs the workspace root is the checkout. For wheel installs it is the current directory. Standalone Mill chat keeps its history in process. [Agent Memory Lab](../archive/agent-memory-lab.md) manages its own chat database and examples.

## Command adapters

The [CLI](../../src/symposion/cli/__init__.py) loads the selected command when
parsing its arguments. [Evaluation targets](../../src/symposion/cli/evaluate.py)
follow the same rule. [Chat](../../src/symposion/cli/chat.py) and
[one-turn questions](../../src/symposion/cli/run.py) use the speaker runtime.
[Debate sessions](../../src/symposion/cli/debate_sessions.py) distinguish a new
run or paid continuation from a completed replay. The model makes every new
speaker decision. Search, corpus import and recorded evaluations remain
available without generating answers.

## Live workspace and offline replay

For `symposion serve`, [main.tsx](../../frontend/src/main.tsx) mounts the React
[workspace](../../frontend/src/app/App.tsx). Selecting a session changes the debate
ID. [useDebate](../../frontend/src/debate/useDebate.ts) closes the previous event
stream, loads the new snapshot and refreshes it when a round commits.

| Area | Responsibility |
| --- | --- |
| [app](../../frontend/src/app/) | Manage the library, selected session, layout and navigation between views. |
| [debate](../../frontend/src/debate/) | Launch or resume a debate, follow server-sent events and display activity and committed turns. |
| [inspector](../../frontend/src/inspector/) | Switch between the session overview, a speaker's turn and memory details. |
| [memory](../../frontend/src/memory/) | Inspect shared and private records, retrieval decisions and belief changes. |
| [arguments](../../frontend/src/arguments/) | Connect claims, inferences and cross-speaker references to their sources. |
| [topology](../../frontend/src/topology/) | Show participants and message routes for the selected round. |
| [metrics](../../frontend/src/metrics/) | Present token usage, call counts and the execution timeline. |
| [shared](../../frontend/src/shared/) | Share API requests, data types, labels, portraits and passage views across features. |

For `symposion ui`, the [export command](../../src/symposion/cli/ui.py) loads
[recorded experiments](../../src/symposion/replay/loader.py) and writes a
[self-contained HTML page](../../src/symposion/replay/renderer.py). The export
works without the workspace build, a running API server or a model key.

## Speaker tools

Start with [tools_for](../../src/symposion/agent/tools/__init__.py). It builds a registry for each speaker in the order `search`, `read`, `answer`. Each [ToolSpec](../../src/symposion/agent/tools/registry.py) builds its schema from the current turn and declares the prerequisites, validation and handler for that action.

| Tool | Input | Effect |
| --- | --- | --- |
| [search](../../src/symposion/agent/tools/search.py) | Fresh English keywords | Add ranked candidates to `searches`. |
| [read](../../src/symposion/agent/tools/read.py) | A discovered, unread ID | Add the full passage to `observations`. Its ID can now support a citation. |
| [answer](../../src/symposion/agent/tools/answer.py) | Prose and distinct citations | Check that each citation refers to a passage read this turn. The single-passage policy uses one `citation`. |
| [answer in structured mode](../../src/symposion/agent/tools/structured_answer.py) | Argument graph, target references and endorsements | Replace the prose format under the same tool name. A graph repair can narrow the request to one inference. |
| [answer for a short reply](../../src/symposion/mas/communication/replies.py) | Peer point, response, reason, endorsement and any addressed question | Expose only `answer` for [conversational moves](multi-agent.md#which-replies-need-a-new-reading). The runtime binds the selected focus and constructs the graph. |

In a debate, suppose the model asks to search for another keyword and read passage P in the same decision. The [execution rules](../../src/symposion/agent/execution.py) check the budget and overlapping writes. The [runtime](../../src/symposion/agent/runtime.py) validates both actions against the initial state. If P was already a candidate, both can run in registry order. If P would first appear in this search, neither runs. [Recovery](../../src/symposion/agent/recovery.py) prepares feedback for the next decision.

Import `ToolSpec`, `ToolRegistry` and `DEFAULT_TOOLS` from [`symposion.agent.tools`](../../src/symposion/agent/tools/__init__.py). See [adding a tool](../single-agent/tool-execution.md#tool-registry) and [updating older imports](../archive/python-imports.md#speaker-and-debate).

## MAS package guide

Start at [run_configured](../../src/symposion/mas/runner.py). A default debate goes straight to [run_decentralized](../../src/symposion/mas/topology/decentralized.py). Follow [OrchestrationRuntime.run_round](../../src/symposion/mas/runtime.py) to see how a round is prepared, validated and published.

| Question | Package | Where to look |
| --- | --- | --- |
| Who speaks next and who receives the result? | [topology](../../src/symposion/mas/topology/) | [Direct peer exchange](../../src/symposion/mas/topology/decentralized.py) sends each opening and response to the other speaker. [Control schedules](../../src/symposion/mas/topology/experiments.py) vary peer visibility and Chair involvement. |
| What can a speaker see and send? | [communication](../../src/symposion/mas/communication/) | Message types, inbox construction, the speaker's context and response validation. |
| How does a speaker respond to a peer? | [deliberation](../../src/symposion/mas/deliberation/) | Peer reading, dialogue acts and proposed belief revisions. The progress evaluator also lives here. |
| What survives into the next round? | [memory](../../src/symposion/mas/memory/) | Private and shared records, ownership, belief versions, retrieval, ranking and the context budget. |
| What survives a restart? | [persistence](../../src/symposion/mas/persistence/) | Serialization, atomic round checkpoints, SQLite storage, restoration and transcript export. |

For example, [beliefs.py](../../src/symposion/mas/deliberation/beliefs.py) proposes a change to a speaker's position. [belief_versions.py](../../src/symposion/mas/memory/belief_versions.py) derives the next version. For a named debate, [checkpoint.py](../../src/symposion/mas/persistence/checkpoint.py) saves it with the round before publication.

Import schedules from `symposion.mas.topology` and shared execution types such as `Participant` from `symposion.mas.runtime`. The [memory package](../../src/symposion/mas/memory/__init__.py) still exports `ArgumentRef` and `MemoryRecord`. See the [migration table](../archive/python-imports.md) for retired paths and the [import tests](../../tests/mas/test_mas_packages.py) for supported exports.

## How debate settings reach the runner

[DebateConfig.for_launch](../../src/symposion/mas/config.py) fixes new CLI and API debates to Decentralized exchange. The browser reads the defaults from `GET /api/workspace`. Both speakers publish structured openings. By default, each of the two response rounds uses private peer reading, belief revision and dialogue act selection. Full history is the default. Recall and dynamic termination are optional.

The CLI and API resolve speaker order, [capabilities](../guides/cli-reference.md#debate-options), termination policy and memory budget before creating a session. Credentials, filesystem paths and permission to start a live run stay with the adapters. With dialogue acts enabled the stages are `opening → response → response`. Turning off act selection changes the last two stages to fixed `objection` and `reply`.

Named sessions save the resolved model and limits. [`DebateConfig.from_saved`](../../src/symposion/mas/config.py) reads the original schedule and flags without inferring missing peer capabilities. Earlier sessions may omit memory fields (full history) or leave dynamic limits unset (rounds 2–5).

## Where memory enters the loop

**Write during round commit.** MAS derives [private readings and beliefs](../../src/symposion/mas/memory/private.py) and [shared issues and agreements](../../src/symposion/mas/memory/shared.py) from decisions and publications. The [memory checkpoint](../../src/symposion/mas/persistence/memory_checkpoint.py) joins these records to the round transaction. A failed speaker or checkpoint leaves each private history at the last successful round.

**Read before the next answer.** Full authorized history is the default. In [recall mode](../guides/cli-reference.md#debate-memory), MAS checks [ownership](../../src/symposion/mas/memory/ownership.py) and [scope](../../src/symposion/mas/memory/retrieval.py), [ranks](../../src/symposion/mas/memory/ranking.py) older records and [packs](../../src/symposion/mas/memory/context_budget.py) the speaker's view. The view travels through AgentContext into the [answer request](../../src/symposion/mas/communication/response.py). A memory can explain why a peer changed position. A citation still requires primary text.

**Outside a debate.** [Mill chat](../guides/cli-reference.md#multi-turn-chat) uses the same turn loop and keeps history in process. [Agent Memory Lab](../archive/agent-memory-lab.md) owns the separate named chat, extraction and embedding experiments. See [how memory evolved](memory.md) for the design trade-offs.

## Historical schedules and comparisons

The [experiment entry point](../../src/symposion/mas/runner.py) validates an explicit mapping with `DebateConfig.resolve` without adding launch defaults. The [topology pilot](../../src/symposion/evaluation/topology/pilot.py) uses all four schedules with two matched rounds and no private decision sequence. Its rotation order stays fixed for reproducibility. [Scoring](../../src/symposion/evaluation/shared/) and [offline replay](../research/evaluation.md#debate-replay-ui) run separately from a live debate.

[run_control](../../src/symposion/mas/topology/experiments.py) dispatches Independent, Centralized and Hybrid for evaluations and historical sessions. [ChairResult](../../src/symposion/mas/communication/messages.py) keeps recorded assignments readable without importing the Chair's execution code. Earlier chaired sessions always used structured arguments even if they saved the flag as disabled.

[Independent openings](../multi-agent/agent-profile.md#independent-openings) · [Centralized walkthrough](../multi-agent/debate-walkthrough.md) · [Hybrid example](../multi-agent/topologies.md#recorded-example-from-hybrid-01) · [Experimental results](../research/evaluation.md#topology-experiments)
