# Multi-agent architecture

[Documentation](../README.md) · [Code map](overview.md) · [One speaker](single-agent.md) · [Historical experiments](#historical-experiments)

> Can a perfectly virtuous person be happy despite lifelong suffering?

Epictetus argues that pain can hinder the body while leaving judgment intact. Epicurus distinguishes bodily pain from fear of pain. **Where does that distinction show up in Epictetus's reply?** Follow Epicurus's opening through the next two rounds of a Decentralized debate.

The message IDs, actions and interpretations below come from the recorded `beliefs-02` run, summarized in English. The storage and recall examples explain how the current runtime handles those decisions. The local transcript is optional. [Offline checks](#verify-the-flow) exercise the same boundaries with test responses.

## 1. From question to debate

New debates use **Decentralized** exchange. Each philosopher chooses which part of the other argument to address. Python schedules the turns, controls delivery and decides when a round can become visible.

```mermaid
flowchart TD
    Q["1. Ask a question in the workspace or CLI"] --> C["2. Resolve settings and load both speakers"]
    C --> R["3. Build both inboxes from committed messages"]
    R --> A["Epictetus · private session<br/>The Enchiridion"]
    R --> B["Epicurus · private session<br/>Principal Doctrines"]
    A -->|Proposed turn| V{"4. Both turns valid?"}
    B -->|Proposed turn| V
    V -->|Yes| K["5. Commit the round together"]
    V -->|No| F["Keep the last committed state"]
    K -->|Another round| R
    K -->|Finished| D["Review arguments and sources"]
    classDef entry fill:#163c62,color:#fff,stroke:#163c62
    classDef runtime fill:#e3edf8,color:#11385a,stroke:#336794
    classDef stoic fill:#dcf2ec,color:#124b45,stroke:#267669
    classDef garden fill:#f9e7d8,color:#743b19,stroke:#b56334
    classDef failure fill:#fbe6e4,color:#792e26,stroke:#ab5246
    class Q,D entry
    class C,R,V,K runtime
    class A stoic
    class B garden
    class F failure
```

1. **Launch.** [Start debate](../../frontend/src/debate/LaunchDialog.tsx) sends a question and settings to [FastAPI](../../src/symposion/web/api.py). The [web worker](../../src/symposion/web/sessions.py) and [CLI](../../src/symposion/cli/debate.py) share [`DebateConfig.for_launch`](../../src/symposion/mas/config.py) and [`run_configured`](../../src/symposion/mas/runner.py).
2. **Prepare the speakers.** Each [`PhilosopherAgent`](../../src/symposion/agent/philosopher.py) has a profile, a private in-memory session and its own [corpus](../multi-agent/agent-profile.md#philosopher-corpora). They can use the same model. Each corpus loads JSONL passages by ID and builds a BM25 index in memory.
3. **Run three rounds by default.** The [schedule](../../src/symposion/mas/topology/decentralized.py) calls [`OrchestrationRuntime.run_round`](../../src/symposion/mas/runtime.py) once per round. One **turn** is one speaker's contribution and can take several model calls. One **round** groups both turns from the same starting snapshot.

## 2. Who sees what?

The runtime builds both [inboxes](../../src/symposion/mas/communication/messages.py) **before either speaker begins**. It filters committed messages by round and recipient. The speakers then run in order. Even when Epictetus finishes first, Epicurus cannot see that answer until the next round.

| Round | Epictetus's incoming messages | Epicurus's incoming messages | What each speaker does |
| --- | --- | --- | --- |
| 1 · Opening | Empty | Empty | Answer the original question using their own texts. |
| 2 · Response | `1-epicurus` | `1-epictetus` | Select one point in the other opening. |
| 3 · Response | `1-epicurus`, **`2-epicurus`** | `1-epictetus`, **`2-epictetus`** | Address the latest peer response in bold. |

[`AgentContext`](../../src/symposion/mas/communication/context.py) binds the question, speaker, round, stage and inbox. The speaker's [`Session`](../../src/symposion/agent/session.py) supplies its **own** committed turns separately. Feeding the complete diagnostic transcript to both models would expose private decisions and bypass these delivery rules.

## 3. Follow one inference into a response

In round 1, Epicurus's inference `1-epicurus/i1` tied the answer to the distinction between physical pain and fear. The ID `i1` is local to that argument. In round 2, Epictetus addressed this inference in `2-epictetus`.

| Step | What happened in this turn | What the peer can see after commit |
| --- | --- | --- |
| [Read the peer](../../src/symposion/mas/deliberation/understanding.py) | The model read the latest graph and selected `i1`. It recorded the thesis, reasoning, qualifications and uncertainty privately. | The target message and focus ID. |
| [Reconsider a belief](../../src/symposion/mas/deliberation/beliefs.py) | Epictetus chose `clarify` for his own opening thesis `1-epictetus/t1`. His added qualification acknowledged the reality of suffering. | The revised sentence in the new argument. The revision reason stays private. |
| [Choose a dialogue act](../../src/symposion/mas/deliberation/acts.py) | He chose `clarify` to ask whether suffering includes fear. This decision concerns how to engage the peer. | The act label and the public question. The private goal stays with Epictetus. |
| [Prepare an answer](../../src/symposion/agent/dialogue.py) | He searched his corpus, read `epictetus_epicench_s1` and used it to support his answer. | The argument graph, citations and any explicit endorsements. |

The two uses of `clarify` are independent. In the same round Epicurus **retained** his own thesis and chose **`distinguish`** in public. Both rounds after opening are scheduled as `response`. The model chooses whether to object, agree, ask for evidence or take another permitted action.

[Validation](../../src/symposion/mas/communication/response.py) requires `target_refs` to contain exactly the selected premise, assumption or inference ID. A changed belief must appear verbatim in a public claim marked `interpretation` or `application`. A question alone cannot carry that change. A peer reference identifies **what the speaker is answering**. A citation identifies **what the speaker read in their own corpus this turn**. Neither check establishes that the response interpreted the argument fairly.

Epictetus's first answer failed the wording check. The model corrected it using the passages already read. This explains part of the gap between [five actions and nine model calls](overview.md#how-many-model-calls-make-one-turn) for this turn.

## 4. What the round leaves behind

After both turns succeed, the runtime derives memory from the decisions and public messages. This step makes no extra extraction call. For the round above, the current rules produce these links.

| Record | Example | Visibility |
| --- | --- | --- |
| [Public message](../../src/symposion/mas/communication/messages.py) | `2-epictetus` targets `1-epicurus/i1`. | Delivered to Epicurus for round 3. |
| [Peer reading](../../src/symposion/mas/memory/private.py) | `peer_reading/2-epictetus` records how Epictetus understood the round 1 inference. | Private to Epictetus, even though Epicurus wrote the original. |
| [Belief version](../../src/symposion/mas/memory/belief_versions.py) | `belief/1-epictetus/t1/v2` links to v1, the trigger `1-epicurus/i1` and the new wording in `2-epictetus/t1`. | Private to Epictetus. The wording is public. Retaining a claim creates no new version. |
| [Shared issue](../../src/symposion/mas/memory/shared.py) | `issue/2-epictetus/q1` links to the question of whether pain includes fear. | Visible to speakers who can read the source. |

Opening beliefs come from the speaker's non-textual thesis and assumptions. A shared **agreement** requires both speakers to explicitly endorse identical wording in the same round. A dialogue act such as `agree` alone cannot establish one.

## 5. What enters the next answer?

In round 3 Epictetus chose **`2-epicurus/i1`**. Its local ID matches the opening inference, but its message and reasoning have changed. [Memory settings](../guides/user-guide.md#memory-configuration) affect the answer request after the private decisions. The complete delivery and current target stay intact.

| Answer mode | What Epictetus receives in round 3 |
| --- | --- |
| **Full history** · default | His own first two turns and both earlier peer messages. No separate `debate_memory` block. |
| **Window** · one round | His round 2 turn and `2-epicurus`. |
| **Recall** · one round | The same window plus his reading of `1-epicurus/i1` and both opening questions. |

The Recall row comes from an [offline reconstruction](../../src/symposion/evaluation/memory/prefix.py) with three history slots and a 2,048-character budget. Why include a reading written in round 2 when that round is already in the window? Its **source** is the opening inference from round 1. The window contains Epictetus's public response but omits his private interpretation of that earlier argument.

[Recall](memory.md#what-fits-in-the-answer-context) checks access, ranks references and word overlap, then fits complete records into a character budget. The current revision already supplies the speaker's beliefs, so the answer avoids duplicate copies. BM25 searches books. Debate recall uses neither an embedding model nor a speaker tool call.

The default schedule ends after round 3. With [dynamic termination](../multi-agent/deliberation.md#dynamic-termination) enabled, a separate model can assess the public arguments after both answers and before commit. With the default bounds it can assess rounds 2–4. Python enforces the stopping rules and ends at round 5 at the latest.

## 6. What survives a failed round?

Suppose Epictetus finishes round 2 and Epicurus fails. The workspace may have received `agent.completed` for Epictetus. His proposed answer, new reading and belief change cannot enter round 3. **Round 1 remains the last committed state.**

![Both speakers work from the same committed snapshot. A failed proposal preserves it. A complete round saves both turns, messages, memories and coordination state together.](../diagrams/round-checkpoint.svg)

- **Save.** Browser sessions and [named CLI debates](../guides/cli-reference.md#named-debate-sessions) use `data/sessions/debates.sqlite3` by default. [`RoundCheckpoint.commit`](../../src/symposion/mas/persistence/checkpoint.py) writes the round, both private turns, routed messages, new memories and completion status in one transaction. A failed write rolls back the staged session appends. An unnamed CLI run keeps state in process.
- **Publish.** After success, the [event stream](../guides/api.md) announces `round.committed`. The [workspace](../../frontend/src/debate/useDebate.ts) fetches the saved answers. An exported JSONL transcript can contain private decisions and failed attempts. Recovery uses SQLite.
- **Resume.** [Restoration](../../src/symposion/mas/persistence/restoration.py) checks the saved settings, corpus fingerprints and committed records, reconstructs each speaker's state and resumes at round 2 in this example. Both speakers run again. Earlier API charges still apply. A completed session can be replayed without generating new answers.

## Verify the flow

In a saved debate, open **Arguments** in round 2 and follow a response's focus back to the opening. Compare the selected inference with the answer and its own citations. The [Memory Inspector](../guides/user-guide.md#memory-inspector) shows shared questions. Private readings and versions require local diagnostics and explicit confirmation.

From the repository root, run these checks with the project environment active. They use local responses and temporary databases, with no model credentials or recorded runs required.

```sh
python -m unittest \
  tests.mas.test_debate_config.DebateConfigTests.test_primary_launch_runs_the_full_decision_sequence_and_commits_memory \
  tests.mas.test_orchestration_runtime.OrchestrationTests.test_first_success_stays_pending_while_second_speaker_runs \
  tests.mas.persistence.test_round_checkpoint.CheckpointTests.test_restart_at_third_round_restores_full_exchange
```

The tests check the three stages and private records, same-round isolation and recovery after an interrupted third round. The isolation test deliberately fails the second opening with `OSError` to verify that the first stays private. Expect the suite to finish with `OK`. The fixtures use predetermined responses. Live generations can differ.

## Historical experiments

[Independent openings](../multi-agent/agent-profile.md#independent-openings), the [Centralized walkthrough](../multi-agent/debate-walkthrough.md) and the [Hybrid case study](../multi-agent/topologies.md#recorded-example-from-hybrid-01) explain the controls used in [topology evaluation](../research/evaluation.md#topology-experiments). Existing sessions keep their original schedules. New debates use direct exchange.
