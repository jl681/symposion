# Architecture

[Symposion](../README.md) · [Documentation](README.md) · [CLI reference](cli-reference.md)

Symposion runs a debate in **rounds**. Each speaker prepares a **turn** from the same round boundary. The speaker's own session supplies conversation history, the topology controls peer messages, and the speaker's books supply citations. The orchestrator publishes the round only after all contributions pass validation.

[One speaker](single-agent-architecture.md) · [Two speakers and a Chair](multi-agent-architecture.md) · [Execution walkthrough](46-debate-execution-walkthrough.md) · [Experiment design](mas-experiment.md)

## Repository map

Follow a question from the top row. All Python package paths below are under [src/symposion/](../src/symposion/).

| Step | Entry points | Responsibility |
| --- | --- | --- |
| Start a debate | [CLI](../src/symposion/cli.py) → [debate command](../src/symposion/mas/debate.py) or [React workspace](../frontend/src/) → [FastAPI](../src/symposion/web/api.py) → [web sessions](../src/symposion/web/sessions.py) | Both call [execute_debate](../src/symposion/mas/runner.py). The browser follows [runtime events](api.md). |
| Prepare a round | [OrchestrationRuntime](../src/symposion/mas/runtime.py), [messages](../src/symposion/mas/messages.py), [AgentContext](../src/symposion/mas/context.py) | Route published messages and any Chair assignments to each eligible recipient before speakers run. |
| Prepare one turn | [PhilosopherAgent](../src/symposion/agent/philosopher.py), [Session](../src/symposion/agent/session.py), [history](../src/symposion/agent/history.py) | Bind the speaker's profile and corpus. Select a snapshot of its completed turns. |
| Request a decision | [dialogue](../src/symposion/agent/dialogue.py), [request builder](../src/symposion/agent/turn_request.py), [provider](../src/symposion/models/client.py), [policy](../src/symposion/agent/policy.py) | Present the visible evidence and legal tools. Decode the proposed action. |
| Execute actions | [runtime](../src/symposion/agent/runtime.py), [registry](../src/symposion/agent/tool_registry.py), [execution rules](../src/symposion/agent/execution.py), [recovery](../src/symposion/agent/recovery.py) | Check prerequisites, update [turn state](../src/symposion/agent/state.py) and validate citations. |
| Find a passage | [Corpus](../src/symposion/knowledge/corpus.py), [BM25](../src/symposion/knowledge/retrieval.py), [data and import guide](../data/README.md) | Rank each author's JSONL passages and read a discovered passage by ID. |
| Commit the round | [Domain records](../src/symposion/domain/), [checkpoint](../src/symposion/mas/checkpoint.py), [store](../src/symposion/mas/storage.py), [restoration](../src/symposion/mas/restoration.py) | Accept turns and publish messages together. Named debates save the round in SQLite and can resume from the last commit. |
| Measure outcomes | [Evaluation](../src/symposion/evaluation/), [tests](../tests/), [examples](../examples/) | Compare [topologies, evidence, memory and cost](evaluation.md) and replay fixed scenarios. |

## Where memory enters the loop

**Write after a successful round.** MAS derives [private readings and beliefs](../src/symposion/mas/private_memory.py) and [shared issues and agreements](../src/symposion/mas/shared_memory.py) from decisions and publications. The [memory checkpoint](../src/symposion/mas/memory_checkpoint.py) joins these records to the round transaction. A failed speaker or checkpoint leaves both private histories at the last successful round.

**Read before the next answer.** Full authorized history is the default. In [recall mode](cli-reference.md#debate-memory), MAS checks [ownership](../src/symposion/mas/ownership.py) and [scope](../src/symposion/mas/retrieval.py), [ranks](../src/symposion/mas/ranking.py) older records and [packs](../src/symposion/mas/context_budget.py) the speaker's view. The view travels through AgentContext into the [answer request](../src/symposion/mas/response.py). A memory can explain why a peer changed position. A citation still requires primary text.

**Outside a debate.** [Mill chat](cli-reference.md#multi-turn-chat) uses the same turn loop and keeps history in process. [Agent Memory Lab](agent-memory-lab.md) owns the separate named chat, extraction and embedding experiments. See [how memory evolved](memory-evolution.md) for the design trade-offs.
