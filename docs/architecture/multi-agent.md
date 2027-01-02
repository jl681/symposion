# Multi-agent architecture

[Documentation](../README.md) · [Code map](overview.md) · [One speaker](single-agent.md) · [Historical experiments](#historical-experiments)

> Can a perfectly virtuous person be happy despite lifelong suffering?

Epictetus argues that pain can hinder the body while leaving judgment intact. Epicurus distinguishes bodily pain from fear of pain. **Where does that distinction show up in Epictetus's reply?** Follow Epicurus's opening through the next two rounds of a Decentralized debate.

The inference walkthrough uses the recorded `beliefs-02` run, summarized in English. The question examples illustrate the later addressing protocol. The local transcript is optional. [Offline checks](#verify-the-flow) exercise the same boundaries with test responses.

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
| 3 · Response | `1-epicurus`, `2-epicurus` | `1-epictetus`, `2-epictetus` | Each speaker chooses one of the two delivered messages, then one point in it. |

[`AgentContext`](../../src/symposion/mas/communication/context.py) binds the question, speaker, round, stage, inbox and selected message ID. The speaker's [`Session`](../../src/symposion/agent/session.py) supplies its **own** committed turns separately. Feeding the complete diagnostic transcript to both models would expose private decisions and bypass these delivery rules.

### Which message gets a response?

The [selector](../../src/symposion/mas/deliberation/targets.py) runs before peer reading in new debates with dialogue acts. It takes a sole candidate directly. With several candidates, the model sees public summaries, question status and its own public reply history. It chooses one message ID. A second invalid choice after one retry leaves both turns uncommitted.

Suppose Epicurus deferred `1-epictetus/q1` and Epictetus asked a different `q1` in round 2. Epicurus can choose `1-epictetus` in round 3. Peer reading then selects a focus in that opening. If it selects `q1`, the revision, dialogue act, memory query, answer and any correction use **`1-epictetus/q1`**. The response leaves `2-epictetus/q1` unchanged. The inbox stays chronological and Epicurus still compares the opening with his own most recent argument.

The [round checkpoint](../../src/symposion/mas/persistence/checkpoint.py) saves the selected message ID and brief reason in the speaker's private SQLite turn. The public message carries the target ID and the focus selected by peer reading. [Restoration](../../src/symposion/mas/persistence/restoration.py) checks eligibility against the inbox as it stood before the round, then uses the recorded choice without calling the selector. Earlier turns retain their public links without an inferred reason.

In [Agent Inspector](../guides/user-guide.md#agent-inspector), **Responding to** follows the public link. Only private diagnostics can display the saved reason. This reason stays out of future prompts, shared memory, events and JSONL exports.

### Who should answer a question?

In a new structured debate, each [question node](../../src/symposion/domain/argument.py) carries its own `addressed_to`. For example, Epictetus can ask two questions in the same opening.

| Local ID | Question | `addressed_to` |
| --- | --- | --- |
| `q1` | Why must happiness require the absence of pain? | `epicurus` |
| `q2` | Does your example include fear as well as bodily pain? | `user` |

Both questions travel in one message to Epicurus. The message's `recipient_ids` control delivery. An open question uses `all` for all speakers. The CLI and the Discussion and Arguments views show the intended respondent. Only questions for `user` can support a request for user clarification in the progress check.

The existing answer call groups each question with its `addressed_to` inside `questions`. The [response policy](../../src/symposion/mas/communication/response.py) checks the audience against the current pair and the selected act. It cannot verify that the wording matches the chosen respondent.

In round 2, [the runtime](../../src/symposion/mas/communication/messages.py) offers Epicurus the premises, assumptions and inferences in the latest opening, plus `q1` and any open questions. He can see `q2` but cannot select it. [Peer Understanding](../../src/symposion/mas/deliberation/understanding.py) asks the model to prefer a relevant direct question. The model can still select a more important point in the argument.

If Epicurus chooses `q1`, his private reading explains what Epictetus is asking and why it matters. His public response must target `1-epictetus/q1`, even after a retry. This link identifies the focus. It leaves open whether Epicurus answered the question. A question supplies neither an endorsed claim nor textual evidence. Historical questions without an address remain ineligible, and matched comparisons retain their original protocol.

### How can the other speaker respond?

For a question focus, [`select_act`](../../src/symposion/mas/deliberation/acts.py) offers three choices. Consider the example above, where Epictetus asks why happiness must require the absence of pain.

| Public act | What Epicurus should do | New question |
| --- | --- | --- |
| `answer_question` | Answer in the thesis and explain whether the limit of pleasure is also a necessary condition for happiness. | Optional |
| `clarify` | Ask Epictetus whether he means bodily pain or fear of pain. | Required, addressed to `epictetus` |
| `defer` | Explain which premise the available evidence leaves open and what would settle it. | Optional |

The model chooses an act after reading the peer and considering any change to its own position. The runtime then selects the evidence and the answer format. A correction keeps the same message, focus and act.

### Which replies need a new reading?

Consider two responses to the same question. “Do you mean bodily pain or fear of pain?” asks the other speaker to clarify a term. “Epicurus allows pleasure to outweigh pain in a long illness” makes a claim about a text. The [response policy](../../src/symposion/mas/communication/response.py) gives the first speaker a short reply and requires the second to read and cite a passage.

| Move | Available tools for generation | Follow-up |
| --- | --- | --- |
| Opening | Search, read, answer | Ask a focused question |
| `clarify`, `request_evidence` | Answer only | Ask a specific question. Direct a request for support to the selected peer. |
| `defer`, `accept_answer` | Answer only | Optional for deferral. Omit for acceptance. |
| `answer_question`, `agree`, `object`, `distinguish`, `concede`, `revise` | Search, read, answer | Optional |

**A public change of position takes precedence.** If belief revision produced a statement, the speaker must read evidence and include that exact statement in a supported claim, even during clarification. The usual checks on passage IDs still apply.

For a [short reply](../../src/symposion/mas/communication/replies.py), the model restates the peer's point, responds and explains why. The runtime builds a small graph with basis `dialogue`. The premise `p1` reports the peer's point, the thesis `t1` carries the response, and the warrant on `i1` gives the reason. Only `t1` can receive an explicit endorsement through `endorse_response`. The runtime copies the selected focus into `target_refs`, so the next speaker can follow the link back to the original message.

Short clarification and evidence requests carry exactly one question with its text and addressee. A deferral may use `questions: []` or ask one question. An answer acceptance has no question field. A short question always receives ID `q1`.

The short format excludes citations and rejects recognizable passage IDs in prose. Checking whether ordinary language contains an unsupported claim about a text still requires semantic review. Both formats allow one answer correction and use the same round commit, memory and discussion tracking. Existing sessions resume under their saved rules.

In the next round, a speaker can engage a premise or inference even if the peer asked nothing new. [Progress assessment](../../src/symposion/mas/deliberation/termination.py) checks the public arguments independently. Neither an `answer_question` label nor the absence of a follow-up establishes agreement or resolves a question. To stop for `shared_ambiguity`, the evaluator needs user-directed questions from both current speakers and an earlier round about the same issue.

### How does a draft become an argument graph?

For openings and replies that require citations, speakers submit two lists in the same [answer call](../../src/symposion/agent/tools/structured_answer.py). The ordered `draft` contains claims. Each reason lists earlier claim positions **counting from 1** and explains the inference in a warrant. The claim containing that reason is its conclusion. Each entry in `questions` carries its own text, addressee, basis and citations. Adding or removing a question leaves claim positions unchanged.

Consider this illustrative reply by Epictetus in round 2.

| Input | Speaker's contribution | Support or audience | `endorse` | Public ID |
| --- | --- | --- | --- | --- |
| Claim 1 | A bodily obstacle can leave choice intact. | A passage read this turn | — | `p1` |
| Claim 2 | Assume the ability to judge survives the pain. | A provisional assumption | `false` | `a1` |
| Claim 3 | If judgment survives, the sufferer can still exercise choice. | `[1, 2]` distinguish a bodily obstacle from an obstacle to choice. | `true` | `p2` |
| Claim 4 | Pain alone need not rule out happiness. | `[3]` preserves the capacity for virtuous choice, which this account takes to be sufficient. | `false` | `t1` |
| Question 1 | Does happiness require relief from pain? | `epicurus` | — | `q1` |

The [builder](../../src/symposion/agent/tools/argument_draft.py) creates `i1` from `p1 + a1 → p2` and `i2` from `p2 → t1`. Separate reasons for the same conclusion produce separate inferences. Epicurus can address `2-epictetus/p2` next round. The same ID identifies the source of a belief revision if Epictetus placed `$revision` at position 3.

**Who decides what counts as a commitment?** The [answer schema](../../src/symposion/agent/tools/structured_answer.py) offers two claim forms using [`anyOf`](https://api-docs.deepseek.com/guides/tool_calls/). A `textual` report requires a citation and has no `endorse` field. An `interpretation` or `application` requires a boolean decision. The speaker marks `true` only when accepting the entire claim with its conditions. Questions carry no endorsement field. To adopt a source's view, the speaker can state and endorse a separate interpretation.

The [builder](../../src/symposion/agent/tools/argument_draft.py) checks eligibility independently. It tolerates an older explicit `false` on a textual report and rejects a conflicting declaration. It cannot infer a missing decision from a thesis, revision or dialogue act. Here it publishes `endorsed_refs=["p2"]` even though it displays the thesis first. [Shared memory](../../src/symposion/mas/memory/shared.py) records an agreement only when every speaker explicitly endorses the same wording in the same committed round.

The [fixed draft comparison](../research/evaluation.md#first-pass-draft-reliability) also tested a single `stance` field. In this example the four claims could use `textual`, `consider_interpretation`, `endorse_application` and `consider_application`, respectively. The decoder expands each choice into the same basis and explicit decision before building the graph. This format remains confined to the comparison. Regular debates use the two claim forms above.

The runtime rejects self-references, forward references, questions used as evidence and disconnected claims. The [public graph](../../src/symposion/domain/argument.py) keeps its existing format in the inbox, SQLite, transcripts and Inspector. Replay preserves published IDs. A valid link alone cannot establish that the reason supports the conclusion.

### What happens when retrieval stalls?

Suppose a speaker searches for pain, reads passage P1 and repeats the search. The [runtime](../../src/symposion/agent/runtime.py) rejects the duplicate and permits one replan. If the speaker then asks to read P1 again, the two rejected decisions have spent model calls but executed no tools. The speaker still has P1 and the step reserved for an answer.

For a direct debate using argument drafts, a second rejection for `repeated_search` or `repeated_read` can use that step. The runtime requires a nonempty reading from this turn and an available corpus answer. It hides search results, keeps the selected task, peer focus and proposed revision, and offers only `answer`. The earlier shortcut for a repeated read on the first rejection still asks for an immediate answer. A search hit alone, an unknown passage or an invalid query cannot trigger the extra decision.

- **Enough evidence.** Submit a supported draft, explain any gaps and cite only current readings. The usual checks and [one answer correction](#how-does-a-speaker-correct-an-answer) still apply. No further retrieval or conflict retry is available.
- **Insufficient evidence.** In this final request only, the speaker can return empty lists for every answer field. The [decoder](../../src/symposion/agent/recovery.py) records `insufficient_evidence` and ends the attempt without a correction. The failed round publishes no messages or belief updates.

The runtime checks citation eligibility and argument structure. The speaker judges whether the passages support the actual claim. A valid citation alone cannot establish that judgment.

### How does a speaker correct an answer?

Before the retry, the decoder inspects a rejected draft for missing decisions, invalid decision types and conflicting endorsements on reports. When the draft has one thesis and readable support links, it also traces the links back from the thesis and counts disconnected claims. This catches a second fault even if validation stopped at the first bad decision. The [diagnostics](../guides/cli-reference.md#dialogue-reliability) store only counts by category. The original submission is available to its speaker during repair.

Suppose claim 3 in the example lists itself as a premise. The [validator](../../src/symposion/agent/tools/argument_draft.py) identifies position 3. On the **one allowed retry**, the speaker sees the previous submission as untrusted data. The only available tool is `answer`, with one field, `support`. The speaker can reference positions 1 and 2 and must supply a warrant. The runtime keeps the claim's wording, citations, endorsement, other claims and questions.

The [repair tool](../../src/symposion/agent/tools/answer_repair.py) selects a replacement based on what the validator can locate.

| Rejection | What the speaker can replace |
| --- | --- |
| An isolated error in a reason or decision | That claim's `support` or `endorse` |
| Several invalid decisions or duplicate endorsements on a valid claim graph | One `endorsements` object with exactly the flagged claim positions |
| Invalid decisions together with invalid support or a rejected claim graph | The `draft` list, with both problems in the retry instructions. Questions stay fixed. |
| Malformed claim or unsupported citation isolated to one claim | One complete `claim`, including a fresh decision if eligible |
| Invalid question, addressee or required follow-up | The `questions` list under the same audience and count constraints |
| Missing or invalid short reply endorsement | Only `endorse_response` |
| Disconnected reasoning or missing public revision | The `draft` list. The speaker chooses where the revision belongs. |
| Unparseable arguments, conflicting focus or a failure spanning claims and questions | A full answer under the original contract |

For example, if claim 1 incorrectly endorses a textual report and claim 4 lacks a decision, the retry asks for `claim_1` and `claim_4` together. The first must be `false` to withdraw the conflict. The speaker decides the second. Claims 2 and 3 keep their original decisions. A repeated endorsement of the same wording reopens the conflicting decisions so the speaker can choose at most one.

Now suppose claim 2 also has no path to the thesis. No choice of two booleans can connect it. Before offering a flag patch, the [builder](../../src/symposion/agent/tools/argument_draft.py) runs the public graph validator on the claims and inferences alone. If that check fails, the [retry tool](../../src/symposion/agent/tools/answer_repair.py) requests the complete claim list. The same rule applies when a malformed support link fails first and the draft diagnostics identify a missing, mistyped or ineligible decision. The speaker supplies the reasoning and decisions. The runtime creates neither on the speaker's behalf.

The runtime rejects missing or extra keys and never accepts a model-supplied patch path. It merges the replacement into the original submission and runs the complete decoder and validators again. The target, act, proposed revision and readings stay fixed. A second failure ends the attempt, even if the validator found a different problem. Only an accepted answer can proceed to round commit.

### Which graph requirements can a reply omit?

The [paired graph experiment](../research/evaluation.md#relaxed-argument-graph) keeps the message, peer reading, selected focus, dialogue act and proposed revision fixed. It changes what the speaker must submit. The [experimental forms](../../src/symposion/domain/response_graph.py) are confined to the evaluation path. Regular debates and stored transcripts keep the strict graph.

| Example | Relaxed representation | What the runtime still checks |
| --- | --- | --- |
| “Do you mean occasional pain or uninterrupted pain?” | A move `m1` names the peer's point, responds and gives a reason. A follow-up has its own `q1`. No thesis, inference or endorsement is created. | Only clarification, requests for evidence, deferral and acceptance qualify. The act determines the question and addressee requirements. A changed belief still needs a cited argument. |
| “The passage also mentions lameness.” | The speaker may label this background detail as a textual observation `o1`. A peer can question it directly. | It needs an allowed citation and cannot serve as a premise or conclusion. The argument must still have independent evidence and connected support. The runtime never relabels a disconnected premise. |
| “I am leaving this interpretation open.” | An explicit `unknown` or an omitted decision on an interpretation or application is recorded in `unknown_refs`. | Only explicit acceptance can contribute to an agreement. A public revision needs an explicit boolean. Invalid values still fail validation. |

Both forms require one eligible peer focus. The runtime can check that the response points to the selected question. Whether it answers that question depends on what the speaker actually says.

### Can a revision stand outside the graph?

Suppose Epictetus narrows his position to “Pain need not prevent happiness while deliberate choice remains possible.” The private revision decision already contains that sentence and the peer point that prompted it. The [placement experiment](../research/evaluation.md#belief-revision-decoupling) asks who should place the sentence in the answer.

- **Regular debate.** The speaker chooses one interpretation or application claim for the exact statement. The runtime can expand `$revision` there and check that the claim belongs to the cited argument.
- **Evaluation only.** The speaker explains the change in a strict graph using the same readings. The [runner](../../src/symposion/evaluation/dialogue/revisions.py) attaches `public_revision` beside an accepted answer. It copies only the speaker, operation, statement, target message and focus. The private reason and belief ID stay out of this field. A failed answer leaves both fields empty.

The experiment creates no debate turn, belief update or agreement. The runtime checks the statement's origin and citations. Deciding whether the reasoning preserves the condition about deliberate choice still takes a reading of the argument.

### How do I follow one question?

Suppose Epicurus requests clarification, then Epictetus answers the follow-up. Both speakers can use `q1` in their own graphs.

| Question | Public response | Act | Status after round 3 |
| --- | --- | --- | --- |
| `1-epictetus/q1` · Why must happiness require the absence of pain? | `2-epicurus` | `clarify` | `responded` |
| `2-epicurus/q1` · Do you mean bodily pain or fear of pain? | `3-epictetus` | `answer_question` | `answered` |

The final reply addresses the follow-up. The original question still has only a clarification. A `clarify` act targeting a premise would leave the original question without a response.

[`question_threads_for(reader)`](../../src/symposion/mas/runtime.py) and the [saved session API](../guides/api.md) use the same [public messages](../../src/symposion/mas/memory/questions.py). Each thread keeps every visible response whose `target_message_id` and sole `target_refs` entry identify the question. Sessions saved before explicit selection keep the preceding-round rule. A question for `user` stays visible with no peer replies. Unaddressed historical questions stay outside this view.

Links appear when the whole round commits. A private plan or a successful draft in a failed round adds nothing. Resuming rebuilds the links from the published messages without a model call.

[`QuestionThread.status`](../../src/symposion/mas/memory/questions.py) derives the label after filtering by reader and round. Without a visible reply the question is `unanswered`. A visible `answer_question` takes precedence over other replies. A deferral, clarification or reply without a recorded act counts as `responded` in the absence of an explicit answer. The [Shared panel](../guides/user-guide.md#shared-memory) shows the evidence for each label. No label establishes semantic resolution or changes the stopping rule.

### When is a question resolved?

Suppose Epictetus asks whether happiness requires the absence of pain. Epicurus answers by distinguishing severe pain from a tolerable illness. The [discussion state](../../src/symposion/mas/memory/discussion.py) records two independent facts. `status` tracks what the respondent did. `resolution` tracks how the questioner assessed the answer.

| Round | Public evidence | Status | Resolution |
| --- | --- | --- | --- |
| 1 | Epictetus asks `1-epictetus/q1` | Unanswered | Open |
| 2 | Epicurus targets that question with `answer_question` | Answered | Open |
| 3, if accepted | Epictetus explains why the distinction settles his question using `accept_answer` | Answered | Resolved |
| 3, if challenged | Epictetus objects to the inference in that answer using `object` | Answered | Disputed |

Only the original questioner can accept an answer. An objection to that answer revokes its acceptance. An objection to a different answer leaves the accepted one intact. Agreeing with a specific point withdraws the speaker's objection to that point. It leaves the question open unless an acceptance still stands. Clarification questions have their own status and link back to the parent.

The runtime rebuilds this view from the reader's committed publications. It groups active objections by the exact message and argument reference, following linked counter-objections. A group is persistent when active objections span at least two rounds. This rule can miss the same idea rephrased in an unrelated message.

With explicit targets enabled, the existing target selector sees disputed points and question progress. The act selector receives the relevant clarification history or the speaker's original question. When accepting, the speaker also gets the original wording during generation, even if it fell outside the history window. These steps require no extra model call. The [Inspector](../guides/user-guide.md#shared-memory) shows the public evidence. Acceptance records one speaker's judgment. It neither establishes consensus nor triggers termination.

## 3. Follow one inference into a response

In round 1, Epicurus's inference `1-epicurus/i1` tied the answer to the distinction between physical pain and fear. The ID `i1` is local to that argument. In round 2, Epictetus addressed this inference in `2-epictetus`.

| Step | What happened in this turn | What the peer can see after commit |
| --- | --- | --- |
| [Read the peer](../../src/symposion/mas/deliberation/understanding.py) | The model read the only available graph and selected `i1`. It recorded the thesis, reasoning, qualifications and uncertainty privately. | The target message and focus ID. |
| [Reconsider a belief](../../src/symposion/mas/deliberation/beliefs.py) | Epictetus chose `clarify` for his own opening thesis `1-epictetus/t1`. His added qualification acknowledged the reality of suffering. | The revised sentence in the new argument. The revision reason stays private. |
| [Choose a dialogue act](../../src/symposion/mas/deliberation/acts.py) | He chose `clarify` to ask whether suffering includes fear. This decision concerns how to engage the peer. | The act label and the public question. The private goal stays with Epictetus. |
| [Prepare an answer](../../src/symposion/agent/dialogue.py) | He searched his corpus, read `epictetus_epicench_s1` and used it to support his answer. | The argument graph, citations and any explicit endorsements. |

The two uses of `clarify` are independent. In the same round Epicurus **retained** his own thesis and chose **`distinguish`** in public. Both rounds after opening are scheduled as `response`. The model chooses whether to object, agree, ask for evidence or take another permitted action.

In the recorded debate, Epictetus's first answer failed the wording check. The model corrected it using the passages already read. This explains part of the gap between [five actions and nine model calls](overview.md#how-many-model-calls-make-one-turn) for this turn.

For new direct replies, the [runtime](../../src/symposion/agent/tools/structured_answer.py) reuses two decisions on both the first submission and its correction.

- **Peer focus.** After [checking the reading](../../src/symposion/mas/communication/response.py) against the selected message, the runtime fills `target_refs` with `["i1"]`. The speaker no longer has to copy the ID. A conflicting ID fails validation.
- **Public wording.** The speaker chooses where the proposed change belongs in the reasoning. Writing `$revision` as the complete text of one `interpretation` or `application` claim inserts the public sentence there. The exact sentence also works. A missing change, an ambiguous location or a reference in a question, quotation or warrant fails validation. The private reason stays private.

The speaker still supplies the evidence, inferences and explicit endorsements. A peer reference identifies **what the speaker is addressing**. A citation identifies **what the speaker read in their own corpus this turn**. Neither check establishes that the response interpreted the argument fairly.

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
