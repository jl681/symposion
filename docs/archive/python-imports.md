# Python imports after 02.9

[Documentation](../README.md) · [Architecture](../architecture/overview.md#repository-map) · [Commands](../guides/cli-reference.md) · [Evaluation](../research/evaluation.md#evaluation-package-guide)

If you run Symposion through the CLI or browser, no migration is required for 02.9.9. Named sessions, transcripts and saved evaluation batches keep their existing formats.

If you wrote Python scripts against the flat packages, update the imports below. This also applies to strings passed to `import_module` and `unittest.mock.patch`. Patch the name where the caller looks it up. For example, the CLI imports `corpus_path` from the runner, so a CLI test patches `symposion.cli.debate.corpus_path`.

All paths in the tables omit the `symposion.` prefix. For example, an earlier `from symposion.mas.messages import DebateMessage` becomes `from symposion.mas.communication.messages import DebateMessage`.

## Speaker and debate

For grouped rows, keep the final module name and insert the package shown on the right.

| Previous import | Current import |
| --- | --- |
| `agent.tool_registry` | [`agent.tools`](../../src/symposion/agent/tools/__init__.py) |
| `agent.dialogue.PASSAGE_ID` | `agent.tools.answer.PASSAGE_ID` |
| `mas.runner.PROFILES`, `mas.runner.QUESTION` | [`mas.config`](../../src/symposion/mas/config.py) |
| `mas.independent`, `mas.decentralized`, `mas.centralized`, `mas.hybrid` | [`mas.topology`](../../src/symposion/mas/topology/) |
| `Participant`, `prepare_agents`, `run_stage`, `StageResult` from the independent schedule | [`mas.runtime`](../../src/symposion/mas/runtime.py). Use `StageResult` for the old `Opening` name. |
| `mas.messages`, `mas.context`, `mas.response` | [`mas.communication`](../../src/symposion/mas/communication/) |
| `mas.understanding`, `mas.acts`, `mas.beliefs`, `mas.termination`, `mas.private_call` | [`mas.deliberation`](../../src/symposion/mas/deliberation/) |
| `mas.ownership`, `mas.belief_versions`, `mas.retrieval`, `mas.ranking`, `mas.context_budget`, `mas.retrieval_trace` | [`mas.memory`](../../src/symposion/mas/memory/) |
| `mas.private_memory`, `mas.shared_memory` | `mas.memory.private`, `mas.memory.shared` |
| `mas.storage`, `mas.checkpoint`, `mas.memory_checkpoint`, `mas.serialization`, `mas.restoration`, `mas.transcript` | [`mas.persistence`](../../src/symposion/mas/persistence/) |

## Evaluation and replay

| Previous import | Current import |
| --- | --- |
| Pilot functions and constants from `evaluation.topology` | [`evaluation.topology.pilot`](../../src/symposion/evaluation/topology/pilot.py) |
| `evaluation.topology_<name>` | `evaluation.topology.<name>` for `ablation`, `budget`, `costs`, `dataset`, `fixed`, `judge`, `quality` and `rubric` |
| `evaluation.debate_memory_<name>` | `evaluation.memory.<name>` for `ablation`, `costs`, `dataset`, `judge`, `retrieval` and `rubric` |
| `evaluation.debate_prefix`, `evaluation.memory_isolation`, `evaluation.isolation_cases` | `evaluation.memory.prefix`, `evaluation.memory.isolation`, `evaluation.memory.isolation_cases` |
| `evaluation.annotate`, `evaluation.dataset` | `evaluation.retrieval.annotate`, `evaluation.retrieval.dataset` |
| `evaluation.evaluator` | [`evaluation.retrieval.bm25`](../../src/symposion/evaluation/retrieval/bm25.py) for `evaluate` and `main`. Use [`cli.evaluate.configure`](../../src/symposion/cli/evaluate.py) to register all evaluation targets. |
| `evaluation.costs`, `evaluation.metrics` | `evaluation.shared.costs`, `evaluation.shared.metrics` |
| `evaluation.reports` | `evaluation.shared.reports` for `usage` and `write_json`. The three conditions live in `evaluation.memory.GROUPS`. |
| `evaluation.topology_fixed._digest` | [`evaluation.shared.digest.json_digest`](../../src/symposion/evaluation/shared/digest.py) for manifests. Judge request fingerprints use `request_digest`. |
| Grading helpers from `evaluation.topology_judge` | `evaluation.shared.judge` for `decode_grade` and `grade`, `evaluation.shared.rubric` for `RUBRIC_VERSION` |
| `evaluation.viewer` | [`cli.ui`](../../src/symposion/cli/ui.py) for `configure` and `main`, [`replay.loader`](../../src/symposion/replay/loader.py) for `BATCHES` and `load_batch` |

## Supported exports

The [speaker API](../../src/symposion/agent/__init__.py) exports `Answer`, `Read`, `Search`, `State` and `run`. [Debate memory](../../src/symposion/mas/memory/__init__.py) exports `ArgumentRef` and `MemoryRecord`. The [mapping-based experiment entry point](../../src/symposion/mas/runner.py) remains `mas.runner.execute_debate`.

Earlier lessons can still use the explicit exports below. They refer to the same classes and functions. Use the defining modules in new code.

| Supported import | Defining module |
| --- | --- |
| `agent.profile` | [`domain.profile`](../../src/symposion/domain/profile.py) |
| `agent.turn` | [`domain.turn`](../../src/symposion/domain/turn.py) |
| `agent.tool_schema` | [`models.tool_schema`](../../src/symposion/models/tool_schema.py) |
| `mas.argument` | [`domain.argument`](../../src/symposion/domain/argument.py) |
