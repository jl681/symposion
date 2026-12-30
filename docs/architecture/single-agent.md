# Single-agent architecture

[Documentation](../README.md) · [System architecture](overview.md) · [Multi-agent architecture](multi-agent.md)

> Can we justify suppressing an opinion because we are sure it is false?
> What if it really is false?

After [model setup](../guides/configuration.md), run `symposion chat --live --window-size 1 --trace` and ask the two questions above. This sends billable requests. The second question needs the first turn to explain “it.” The agent must still read its evidence again to cite Mill. For a repeatable offline check, follow the [two-turn test](#3-one-follow-up-turn).

[Decision exercises](../single-agent/agent-loop.md#exercises) · [Retrieval exercises](../single-agent/knowledge-retrieval.md#exercises) · [Session exercise](../single-agent/conversation.md#exercises)

## 1. From question to answer

Start at **User question**. Follow the loop until **Answer** passes validation. The model selects actions from the tools available at each step.

```mermaid
flowchart TD
    Q[User question] --> S[Session selects completed turns]
    S --> T[Start a turn with fresh state]
    T --> D[Build context and select an action]
    D -->|Search| B[BM25 ranks passages]
    D -->|Read| R[Look up a discovered ID]
    B -->|Candidates| D
    R -->|Full text| D
    D -->|Answer| V{Valid citations?}
    V -->|Yes| H[Append the completed turn]
    V -->|No| F[Keep history unchanged]
    H --> A[Show reply and sources]
    classDef start fill:#163c62,color:#fff,stroke:#163c62
    classDef history fill:#e3edf8,color:#11385a,stroke:#336794
    classDef corpus fill:#dcf2ec,color:#124b45,stroke:#267669
    class Q start
    class S,H history
    class B,R corpus
```

The [session](../../src/symposion/agent/session.py) keeps completed turns in memory. Each turn has its own [state](../../src/symposion/agent/state.py) and six-action budget. Each decision uses a fresh [request](../../src/symposion/agent/turn_request.py) with the same selected history, updated observations and available tools. A failed turn adds nothing to history.

## 2. Knowledge corpus

| Stage | What happens | Limit |
| --- | --- | --- |
| [Import](../single-agent/knowledge-retrieval.md#ingestion) | Split Mill's chapters into paragraphs, splitting long paragraphs further. Write one JSONL file per book with stable passage IDs, text and source metadata. | Paragraph numbers depend on the edition and splitting rules. |
| [Load](../../src/symposion/knowledge/corpus.py) | Map IDs to passages. Count terms per passage, document frequencies and average length in memory. | Each `Corpus` rebuilds its index. [Mill chat](../../src/symposion/cli/run.py) uses the imported corpus when available and falls back to three bundled passages. |
| [Search](../../src/symposion/agent/tools/search.py) | [BM25](../single-agent/bm25.md) ranks English keywords and returns up to five candidate IDs, snippets and scores by default. | Paraphrases with no matching terms can be missed. A snippet alone gives no citation rights. |
| [Read](../../src/symposion/agent/tools/read.py) | Open a discovered ID and add the full passage to this turn's observations. | Access checks cannot establish whether the passage supports the interpretation. |

## 3. One follow-up turn

The [two-turn test](../../tests/agent/test_chat.py) uses the bundled corpus and fixed model responses. Run it from the repository root after [installation](../guides/cli-reference.md#quick-start).

```sh
python -m unittest -v tests.agent.test_chat.ChatTests.test_history_visible_but_tools_and_budget_reset
```

The first answer cites paragraph 2 of chapter II of *On Liberty*. As the second turn starts, the first question and answer are visible, but the list of passages read in this turn is empty. The test inspects the three requests for the follow-up.

| Step in the trace | Result |
| --- | --- |
| 1 · Search for `opinion` | Paragraphs 2 and 3 become candidates. |
| 2 · Read `mill_on_liberty_ch2_p3` | Only paragraph 3 becomes eligible for citation. |
| 3 · Answer | The runtime checks the citation and the session appends the follow-up. |

In [live chat](../guides/cli-reference.md#multi-turn-chat), the model chooses its own actions and passages. `/history` shows every completed turn. A [window](../single-agent/conversation.md#history-window) limits what the next request includes. Older turns stay in the process until `/reset` or exit. The six-turn exercise in lesson 09 shows when an earlier turn leaves the window.

## 4. What changes in a debate?

A standalone chat accepts its own completed turn immediately. In a [debate](multi-agent.md#6-what-survives-a-failed-round), each [philosopher](../../src/symposion/agent/philosopher.py) uses an agentic session with [bounded recovery](../single-agent/tool-execution.md#action-recovery) and prepares a candidate turn. MAS adds the authorized inbox and optional debate memory to the answer context, then commits the participants together. Named debates can resume from SQLite.

For the earlier R07 experiment combining Mill's corpus with a user's older statements, see the [Phase 01 review](../archive/agent-memory-lab.md#r07-walkthrough). Named chat sessions and E5 recall now run in [Agent Memory Lab](../archive/agent-memory-lab.md).
