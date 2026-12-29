# Single-agent exercises

[Symposion](../README.md) · [Documentation](README.md)

Start with the [CLI setup](cli-reference.md#quick-start). For a focused offline check, run `python -m unittest tests.agent.test_chat tests.agent.test_agent_profiles`.

## Lesson 1 · Single-agent execution

Follow the [runtime](../src/symposion/agent/runtime.py) from a question
through a read action to an observation and an answer. The
[runtime tests](../tests/agent/test_agent.py) cover missing evidence, unread
citations and step limits without sending requests.

## Lesson 1.2 · Model-driven decisions

[Configure a provider](configuration.md) before using `--live`. Each of the
following model commands sends data to that provider and can incur charges.
Run `symposion policy --live "Is a promise binding if it causes harm?"`
to interpret one [Mill excerpt](https://www.gutenberg.org/files/11224/11224-h/11224-h.htm).
The [policy](02-llm-policy.md) exposes the answer tool after a read.

## Lessons 1.3.1–2 · Standalone retrieval

Search three bundled Mill passages with `symposion search "opinion"`.
Read a full passage with `symposion read mill_on_liberty_ch2_p3`.
The [lesson](03-knowledge-retrieval.md) covers scoring and optional
Chapter II imports.

## Lesson 1.3.3 · Agentic retrieval

Run `symposion run --live --trace`. The model chooses a query, inspects
local BM25 results and reads passages before answering. The trace includes
the question and evidence. Keep it private.
See the [walkthrough](04-agentic-retrieval.md).

## Lesson 1.3.4 · Corpus ingestion

Run `symposion ingest --download` to fetch missing Mill texts and build a
new corpus, or omit the flag to use local UTF-8 files in `data/raw/mill`.
Search with `symposion search --directory data/processed/mill "opinion"`.
Use `--directory data/processed/mill` with the live agent to select this corpus.
See [source formats and validation](05-ingestion.md).

## Lessons 1.4.1–2 · Session history

Run `symposion chat --live --window-size 1 --trace`. Ask two related questions and compare the first request of each turn.
The follow-up includes the last answer but starts with no passages read.
Try the [six-turn window exercise](09-memory.md) to see earlier turns drop out of the request.
For saved chat history, extraction and E5, continue in [Agent Memory Lab](agent-memory-lab.md).
