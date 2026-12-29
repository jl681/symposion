# Single-agent architecture

[Documentation](README.md) · [System architecture](architecture.md) · [Multi-agent architecture](multi-agent-architecture.md)

> Can we justify suppressing an opinion because we are sure it is false?
> What if it really is false?

Run `symposion chat --window-size 1 --trace`. The scripted demo uses two fixed questions and real local retrieval. The second question needs the first turn to explain “it.” The agent must still read its evidence again to cite Mill.

## 1. From question to answer

Start at **User question**. Follow the loop until **Answer** passes validation. The offline script supplies the decisions that a model makes in live mode.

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

The [session](../src/symposion/agent/session.py) keeps completed turns in memory. Each turn has its own [state](../src/symposion/agent/state.py) and six-action budget. Each decision uses a fresh [request](../src/symposion/agent/turn_request.py) with the same selected history, updated observations and available tools. A failed turn adds nothing to history.

## 2. Knowledge corpus

| Stage | What happens | Limit |
| --- | --- | --- |
| [Import](05-ingestion.md) | Split Mill's chapters into paragraphs, splitting long paragraphs further. Write one JSONL file per book with stable passage IDs, text and source metadata. | Paragraph numbers depend on the edition and splitting rules. |
| [Load](../src/symposion/knowledge/corpus.py) | Map IDs to passages. Count terms per passage, document frequencies and average length in memory. | Rebuilt at startup. The scripted chat uses three bundled passages. |
| [Search](BM25.md) | BM25 ranks English keywords and returns up to five candidate IDs, snippets and scores by default. | Paraphrases with no matching terms can be missed. A snippet alone gives no citation rights. |
| [Read](../src/symposion/agent/tool_registry.py) | Open a discovered ID and add the full passage to this turn's observations. | Access checks cannot establish whether the passage supports the interpretation. |

## 3. One follow-up turn

The [first answer](08-multi-turn.md) cites paragraphs 2 and 3 of chapter II of *On Liberty*. As the second turn starts, the first question and answer are visible, but the list of passages read in this turn is empty.

| Step in the trace | Result |
| --- | --- |
| 1 · Search for `opinion` | Paragraphs 2 and 3 become candidates. |
| 2 · Read `mill_on_liberty_ch2_p2` | Only paragraph 2 becomes eligible for citation. |
| 3 · Answer | The runtime checks the citation and the session appends the follow-up. |

In [live chat](cli-reference.md#multi-turn-chat), `/history` shows every completed turn. A [window](09-memory.md) limits what the next request includes. Older turns stay in the process until `/reset` or exit. The two-turn demo cannot show a window dropping a turn. The six-turn exercise in lesson 09 can.

## 4. What changes in a debate?

A standalone chat accepts its own completed turn immediately. In a [debate](multi-agent-architecture.md#6-what-survives-a-failed-round), each speaker prepares a candidate turn. MAS adds the authorized inbox and optional debate memory to the answer context, then commits both speakers together. Named debates can resume from SQLite.

For the earlier R07 experiment combining Mill's corpus with a user's older statements, see the [Phase 01 review](29-single-agent-review.md). Named chat sessions and E5 recall now run in [Agent Memory Lab](agent-memory-lab.md).
