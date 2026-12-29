# Single-agent exercises

[Symposion](../README.md) · [Documentation](README.md)

Start with the [CLI setup](cli-reference.md#quick-start). For a focused offline check, run `python -m unittest tests.test_chat tests.test_agent_profiles`.

## Lesson 1 · Single-agent execution

Run `symposion demo` with Python 3.10+.
The offline policy handles one fixed question. It demonstrates control flow
without a model or API key. Follow `run` from an empty state through a
`Read` action to an observation and then an `Answer`. Try setting
`max_steps=1` to see why a successful read does not guarantee completion.

The [Mill excerpt](https://www.gutenberg.org/files/11224/11224-h/11224-h.htm)
is primary text. The interpretation and application are scripted examples.
The runtime verifies citation access only.

## Lesson 1.2 · Model-driven decisions

Run `symposion policy --preview` offline. For a live run,
use `symposion policy "Your question"` after configuration.
Up to three requests send the question and retrieved context to the selected provider
and may incur charges. See the [lesson](02-llm-policy.md).

## Lessons 1.3.1–2 · Standalone retrieval

Search three bundled Mill passages with `symposion search "opinion"`.
Read a full passage with `symposion read mill_on_liberty_ch2_p3`.
The [lesson](03-knowledge-retrieval.md) covers scoring and optional
Chapter II imports. The earlier demos keep their original fixture.

## Lesson 1.3.3 · Agentic retrieval

Run `symposion run --trace` for scripted decisions with real
local BM25 results. Use `--live` with the model settings above for up to
six billable provider calls including the question, queries and passages.
See the [walkthrough](04-agentic-retrieval.md).

## Lesson 1.3.4 · Corpus ingestion

Run `symposion ingest --download` to fetch missing Mill texts and build a
new corpus, or omit the flag to use local UTF-8 files in `data/raw/mill`.
Search with `symposion search --directory data/processed/mill "opinion"`.
Use `--directory data/processed/mill` with the live agent to select this corpus.
See [source formats and validation](05-ingestion.md).

## Lessons 1.4.1–2 · Session history

Run `symposion chat --window-size 1 --trace` and compare the two first-step requests.
The follow-up includes the last answer but starts with no passages read.
Try the [six-turn window exercise](09-memory.md) to see earlier turns drop out of the request.
For saved chat history, extraction and E5, continue in [Agent Memory Lab](agent-memory-lab.md).
