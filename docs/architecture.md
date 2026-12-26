# Architecture

[Symposion](../README.md) · [Documentation](README.md)

The browser subscribes to [runtime events](api.md) and reads saved rounds through FastAPI. The orchestrator routes messages between speakers according to the selected topology. Each speaker runs its own retrieval loop against its own corpus. SQLite checkpoints preserve completed rounds for replay and recovery.

Start with [single-agent chat](single-agent-architecture.md) to see how one speaker uses books and conversation history. The [multi-agent architecture](multi-agent-architecture.md) follows two speakers through a debate, from the first question to a saved round.

[Memory design and evolution](memory-evolution.md) · [Execution walkthrough](46-debate-execution-walkthrough.md) · [Experiment design](mas-experiment.md)

## Repository map

| Location | Responsibility |
| --- | --- |
| `src/symposion/agent/{runtime,state,actions}.py` | State, actions and the execution loop |
| `src/symposion/agent/policy.py`, `src/symposion/models/client.py` | Response parsing and provider adapters |
| `src/symposion/agent/tool_registry.py`, `src/symposion/agent/execution.py` | [Tool registration, availability and batch rules](26-tool-registry.md) |
| `src/symposion/agent/dialogue.py` | Turn execution, model decisions and answer validation |
| `src/symposion/agent/turn_request.py` | Step-specific messages, evidence and tool schemas |
| `src/symposion/agent/recovery.py` | Retrieval feedback, conflicting calls and answer correction requests |
| `src/symposion/agent/session.py` | Coordinates history, recall and writes for one conversation |
| `src/symposion/domain/` | Shared profiles, answers, completed turns and argument graphs |
| `src/symposion/memory/{history,extraction,structured}.py` | History windows, candidate extraction and source validation |
| `src/symposion/memory/{intent,retrieval}.py` | Recall constraints and semantic ranking |
| `src/symposion/memory/{storage,embedding_cache}.py` | SQLite chat sessions, validated excerpts and cached vectors |
| `src/symposion/knowledge/corpus.py`, `src/symposion/knowledge/retrieval.py` | Corpus access and BM25 ranking |
| `src/symposion/knowledge/ingestion.py`, `src/symposion/knowledge/import_mill.py` | Full books and the chapter-only teaching exercise |
| `data/` | [Corpus inputs, fixtures and rebuild instructions](../data/README.md) |
| `frontend/src/` | React workspace, event stream and inspectors |
| `src/symposion/web/` | FastAPI, session snapshots and event delivery |
| `src/symposion/mas/` | Debate orchestration, speaker execution and checkpoints |
| `tests/` | Offline unittest suite |
| `docs/` | Lessons and experiment design |
