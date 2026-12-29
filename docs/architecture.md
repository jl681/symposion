# Architecture

[Symposion](../README.md) · [Documentation](README.md) · [CLI reference](cli-reference.md)

Symposion runs a debate in **rounds**. Each speaker prepares a **turn** from the same round boundary. The speaker's own session supplies conversation history, the topology controls peer messages, and the speaker's books supply citations. The orchestrator publishes the round only after all contributions pass validation.

[One speaker](single-agent-architecture.md) · [Two speakers and a Chair](multi-agent-architecture.md) · [Execution walkthrough](46-debate-execution-walkthrough.md) · [Experiment design](mas-experiment.md)

## Repository map

Follow a question from the top row. All Python package paths below are under [src/symposion/](../src/symposion/).

| Step | Entry points | Responsibility |
| --- | --- | --- |
| Start a debate | [CLI](../src/symposion/cli/__init__.py) → [debate command](../src/symposion/cli/debate.py) or [React form](../frontend/src/debate/LaunchDialog.tsx) → [FastAPI](../src/symposion/web/api.py) → [web sessions](../src/symposion/web/sessions.py) | Both resolve a [DebateConfig](../src/symposion/mas/config.py) and call [run_configured](../src/symposion/mas/runner.py). The browser follows [runtime events](api.md). |
| Prepare a round | [OrchestrationRuntime](../src/symposion/mas/runtime.py), [messages](../src/symposion/mas/communication/messages.py), [AgentContext](../src/symposion/mas/communication/context.py) | Route published messages and any Chair assignments to each eligible recipient before speakers run. |
| Prepare one turn | [PhilosopherAgent](../src/symposion/agent/philosopher.py), [Session](../src/symposion/agent/session.py), [history](../src/symposion/agent/history.py) | Bind the speaker's profile and corpus. Select a snapshot of its completed turns. |
| Request a decision | [dialogue](../src/symposion/agent/dialogue.py), [request builder](../src/symposion/agent/turn_request.py), [provider](../src/symposion/models/client.py), [policy](../src/symposion/agent/policy.py) | Present the visible evidence and legal tools. Decode the proposed action. |
| Execute actions | [runtime](../src/symposion/agent/runtime.py), [speaker tools](#speaker-tools), [execution rules](../src/symposion/agent/execution.py), [recovery](../src/symposion/agent/recovery.py) | Check prerequisites, update [turn state](../src/symposion/agent/state.py) and validate citations. |
| Find a passage | [Corpus](../src/symposion/knowledge/corpus.py), [BM25](../src/symposion/knowledge/retrieval.py), [data and import guide](../data/README.md) | Rank each author's JSONL passages and read a discovered passage by ID. |
| Commit the round | [Turn and argument records](../src/symposion/domain/), [checkpoint](../src/symposion/mas/persistence/checkpoint.py), [store](../src/symposion/mas/persistence/storage.py), [restoration](../src/symposion/mas/persistence/restoration.py) | Accept turns and publish messages together. Named debates save the round in SQLite and can resume from the last commit. |
| Measure outcomes | [Experiment packages](evaluation.md#evaluation-package-guide), [shared scoring](../src/symposion/evaluation/shared/), [test guide](../tests/README.md) | Compare [topologies, evidence, memory and cost](evaluation.md) and replay fixed scenarios. |
| Inspect a debate | [Live workspace](#live-workspace-and-offline-replay) or [offline replay](evaluation.md#debate-replay-ui) | Follow a saved session or compare recorded topology experiments. |

### Where the data lives

| Location | Contents | When to use it |
| --- | --- | --- |
| [`src/symposion/data/`](../src/symposion/data/) | Bundled passages, source catalog and pilot datasets | Search a sample, run offline checks or inspect an evaluation fixture. |
| `data/raw/` and `data/processed/` | Local originals and per-author JSONL corpora with manifests | [Import books](../data/README.md) for live debates. Retain the processed editions used by saved sessions. |
| `data/sessions/debates.sqlite3` | Default store for named CLI debates and the workspace, including private records | [Resume an interrupted debate](cli-reference.md#named-debate-sessions) or inspect a committed round. |
| `runs/` | Locally generated transcripts, experiment directories, grades and reports | [Compare or replay experiments](evaluation.md#recorded-batches-and-new-runs). A JSONL export alone cannot resume a debate. |

[`paths.py`](../src/symposion/paths.py) locates the package data separately from the working directory. For editable installs the workspace root is the checkout. For wheel installs it is the current directory. Standalone Mill chat keeps its history in process. [Agent Memory Lab](agent-memory-lab.md) manages its own chat database and examples.

## Command adapters

The [CLI](../src/symposion/cli/__init__.py) loads the selected command when
parsing its arguments. [Evaluation targets](../src/symposion/cli/evaluate.py)
follow the same rule. [Chat](../src/symposion/cli/chat.py) and
[one-turn questions](../src/symposion/cli/run.py) use the speaker runtime.
[Debate sessions](../src/symposion/cli/debate_sessions.py) distinguish a new
run or paid continuation from a completed replay. The model makes every new
speaker decision. Search, corpus import and recorded evaluations remain
available without generating answers.

## Live workspace and offline replay

For `symposion serve`, [main.tsx](../frontend/src/main.tsx) mounts the React
[workspace](../frontend/src/app/App.tsx). Selecting a session changes the debate
ID. [useDebate](../frontend/src/debate/useDebate.ts) closes the previous event
stream, loads the new snapshot and refreshes it when a round commits.

| Area | Responsibility |
| --- | --- |
| [app](../frontend/src/app/) | Manage the library, selected session, layout and navigation between views. |
| [debate](../frontend/src/debate/) | Launch or resume a debate, follow server-sent events and display activity and committed turns. |
| [inspector](../frontend/src/inspector/) | Switch between the session overview, a speaker's turn and memory details. |
| [memory](../frontend/src/memory/) | Inspect shared and private records, retrieval decisions and belief changes. |
| [arguments](../frontend/src/arguments/) | Connect claims, inferences and cross-speaker references to their sources. |
| [topology](../frontend/src/topology/) | Show participants and message routes for the selected round. |
| [metrics](../frontend/src/metrics/) | Present token usage, call counts and the execution timeline. |
| [shared](../frontend/src/shared/) | Share API requests, data types, labels, portraits and passage views across features. |

For `symposion ui`, the [export command](../src/symposion/cli/ui.py) loads
[recorded experiments](../src/symposion/replay/loader.py) and writes a
[self-contained HTML page](../src/symposion/replay/renderer.py). The export
works without the workspace build, a running API server or a model key.

## Speaker tools

Start with [tools_for](../src/symposion/agent/tools/__init__.py). It builds a registry for each speaker in the order `search`, `read`, `answer`. Each [ToolSpec](../src/symposion/agent/tools/registry.py) builds its schema from the current turn and declares the prerequisites, validation and handler for that action.

| Tool | Input | Effect |
| --- | --- | --- |
| [search](../src/symposion/agent/tools/search.py) | Fresh English keywords | Add ranked candidates to `searches`. |
| [read](../src/symposion/agent/tools/read.py) | A discovered, unread ID | Add the full passage to `observations`. Its ID can now support a citation. |
| [answer](../src/symposion/agent/tools/answer.py) | Prose and distinct citations | Check that each citation refers to a passage read this turn. The single-passage policy uses one `citation`. |
| [answer in structured mode](../src/symposion/agent/tools/structured_answer.py) | Argument graph, target references and endorsements | Replace the prose format under the same tool name. A graph repair can narrow the request to one inference. |

In a debate, suppose the model asks to search for another keyword and read passage P in the same decision. The [execution rules](../src/symposion/agent/execution.py) check the budget and overlapping writes. The [runtime](../src/symposion/agent/runtime.py) validates both actions against the initial state. If P was already a candidate, both can run in registry order. If P would first appear in this search, neither runs. [Recovery](../src/symposion/agent/recovery.py) prepares feedback for the next decision.

Import `ToolSpec`, `ToolRegistry` and `DEFAULT_TOOLS` from [`symposion.agent.tools`](../src/symposion/agent/tools/__init__.py). See [adding a tool](26-tool-registry.md) and [updating older imports](python-imports.md#speaker-and-debate).

## MAS package guide

Start at [runner.py](../src/symposion/mas/runner.py) to see which topology runs. Follow [OrchestrationRuntime.run_round](../src/symposion/mas/runtime.py) to see how a round is prepared, validated and published. Configuration, dispatch, the shared runtime and event reporting stay at the package root.

| Question | Package | Where to look |
| --- | --- | --- |
| Who speaks next and who receives the result? | [topology](../src/symposion/mas/topology/) | Independent, decentralized, centralized and hybrid schedules. Hybrid reuses the chaired round with direct peer delivery. |
| What can a speaker see and send? | [communication](../src/symposion/mas/communication/) | Message types, inbox construction, the speaker's context and response validation. |
| How does a speaker respond to a peer? | [deliberation](../src/symposion/mas/deliberation/) | Peer reading, dialogue acts and proposed belief revisions. The progress evaluator also lives here. |
| What survives into the next round? | [memory](../src/symposion/mas/memory/) | Private and shared records, ownership, belief versions, retrieval, ranking and the context budget. |
| What survives a restart? | [persistence](../src/symposion/mas/persistence/) | Serialization, atomic round checkpoints, SQLite storage, restoration and transcript export. |

For example, [beliefs.py](../src/symposion/mas/deliberation/beliefs.py) proposes a change to a speaker's position. [belief_versions.py](../src/symposion/mas/memory/belief_versions.py) derives the next version. For a named debate, [checkpoint.py](../src/symposion/mas/persistence/checkpoint.py) saves it with the round before publication.

Import schedules from `symposion.mas.topology` and shared execution types such as `Participant` from `symposion.mas.runtime`. The [memory package](../src/symposion/mas/memory/__init__.py) still exports `ArgumentRef` and `MemoryRecord`. See the [migration table](python-imports.md) for retired paths and the [import tests](../tests/mas/test_mas_packages.py) for supported exports.

## How debate settings reach the runner

The CLI starts with independent openings and requires explicit peer-reading prerequisites. The web form defaults to Hybrid. In a new Decentralized debate, selecting belief revision in the form enables dialogue acts, peer understanding and structured arguments. The [equivalent CLI request](cli-reference.md#debate-options) names all four flags.

Both paths resolve the same speaker order, capabilities, termination policy and memory budget before creating a session. The [experiment entry point](../src/symposion/mas/runner.py) accepts a mapping and uses the same resolver. Credentials, filesystem paths and permission to start a live run stay with the adapters.

Named sessions save the resolved model and limits. Resume validates the stored settings without inferring missing peer capabilities. Earlier sessions may omit the memory fields (full history), leave dynamic limits unset (rounds 2–5) or record a disabled structured flag for a chair-led debate (the chair always used structured arguments).

## Where memory enters the loop

**Write during round commit.** MAS derives [private readings and beliefs](../src/symposion/mas/memory/private.py) and [shared issues and agreements](../src/symposion/mas/memory/shared.py) from decisions and publications. The [memory checkpoint](../src/symposion/mas/persistence/memory_checkpoint.py) joins these records to the round transaction. A failed speaker or checkpoint leaves each private history at the last successful round.

**Read before the next answer.** Full authorized history is the default. In [recall mode](cli-reference.md#debate-memory), MAS checks [ownership](../src/symposion/mas/memory/ownership.py) and [scope](../src/symposion/mas/memory/retrieval.py), [ranks](../src/symposion/mas/memory/ranking.py) older records and [packs](../src/symposion/mas/memory/context_budget.py) the speaker's view. The view travels through AgentContext into the [answer request](../src/symposion/mas/communication/response.py). A memory can explain why a peer changed position. A citation still requires primary text.

**Outside a debate.** [Mill chat](cli-reference.md#multi-turn-chat) uses the same turn loop and keeps history in process. [Agent Memory Lab](agent-memory-lab.md) owns the separate named chat, extraction and embedding experiments. See [how memory evolved](memory-evolution.md) for the design trade-offs.
