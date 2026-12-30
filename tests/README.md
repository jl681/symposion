# Test guide

Run these commands from the repository root after [installing Symposion](../docs/guides/cli-reference.md#quick-start). The Python tests use local fixtures for model calls. The [HTTP fixture](fixtures/live_api.py) binds a temporary loopback port and creates a separate SQLite database for each test.

| Scope | Command |
| --- | --- |
| All Python tests | `python -m unittest discover -s tests -t .` |
| MAS memory | `python -m unittest discover -s tests/mas/memory -t .` |
| One module | `python -m unittest tests.mas.memory.test_memory_ranking` |
| Web API and event buffer | `python -m unittest discover -s tests/web -t .` |
| Frontend | `node --test frontend/tests/*.test.mjs` |

Use `-t .` with discovery to keep module names rooted at `tests` when selecting a subdirectory. Install the `ui` extra to exercise HTTP and streaming. The [event buffer](web/test_buffer.py) runs with the standard library alone.

## Check an installed wheel

Install the wheel in a fresh environment and activate it. Set `REPO` to the absolute checkout path. From outside the checkout, run the following commands.

```sh
python -I -c 'import symposion; print(symposion.__file__)'
python -I -m unittest discover -s "$REPO/tests" -t "$REPO"
```

The first command should point into the environment's `site-packages`. The tests load their fixtures from the checkout and the bundled passages from the installed package. See [supported imports](../docs/archive/python-imports.md#supported-exports) when updating tests for package moves.

## Where to add a test

- [agent](agent/), [models](models/), [knowledge](knowledge/) and [cli](cli/) cover speaker decisions, provider adapters, corpus operations and command behavior.
- [mas](mas/) covers configuration, arguments, orchestration and runtime events. Its subpackages follow [communication](mas/communication/), [deliberation](mas/deliberation/), [memory](mas/memory/), [persistence](mas/persistence/) and [topology](mas/topology/).
- [evaluation](evaluation/) checks how experiments measure [memory](evaluation/memory/), [retrieval](evaluation/retrieval/) and [topology](evaluation/topology/). [replay](replay/) checks how saved results become offline HTML.
- [web](web/) covers [workspace options and access](web/test_workspace.py), [sessions and streaming](web/test_sessions.py), [Inspector](web/test_inspector.py), [memory](web/test_memory.py), [retrieval traces](web/test_retrieval.py) and [belief history](web/test_beliefs.py).
- [Paths](test_paths.py) and [instrumentation](test_instrumentation.py) follow the corresponding top-level modules.

Use [fixtures](fixtures/) for shared setup and example data. Keep test modules independent so each suite can run on its own. Include `__init__.py` in new test directories for discovery across supported Python versions.
