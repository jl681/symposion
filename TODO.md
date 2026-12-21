# Deferred work

## 01.3.6 · Human review of retrieval evaluation

Deferred by the user. This does not block Phase 01.4.

- [ ] Review the 10 Mill pilot questions (100 query–passage pairs), starting with Q08 and Q10. Run `symposion annotate` and export the ratings to `qrels.tsv`.
- [ ] Run `symposion evaluate retrieval --labels human --reviews ~/Downloads/qrels.tsv` and compare human and silver results on the same fully reviewed questions.

See the [evaluation guide](docs/07-retrieval-evaluation.md) for grading criteria.

## Separate teaching examples from the agent package

- [ ] Move the scripted agent, LLM policy, retrieval and multi-turn examples into `examples/`. Remove the dependency of `agent/policy.py` on the hardcoded fixtures in `agent/demo.py`. Update CLI entry points, tests and lesson links, and verify that the examples and live commands still work.
