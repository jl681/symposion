# How memory evolved in Symposion

[Documentation](../README.md) · [Single-agent architecture](single-agent.md) · [Multi-agent architecture](multi-agent.md)

> A user once opposed every restriction on speech. Later they made an exception for direct incitement to violence. What should an agent say if asked for their **original** view, their **current** view, or **how it changed**?

All three questions use the same history. Each needs a different selection of evidence. A debate adds a fourth question. If one speaker describes another speaker’s view, **whose position should change in memory?**

**Where to run these examples.** The chat studies below follow the original Phase 01 experiments, now in [Agent Memory Lab](../archive/agent-memory-lab.md). Symposion keeps the in-process [history window](../single-agent/conversation.md#history-window). For the current MAS implementation, start at [Remembering a debate](#remembering-a-debate).

| Review path | Questions to revisit |
| --- | --- |
| [Writing a memory](#writing-a-memory) | [1. Why these fields?](#1-why-does-a-philosophy-agent-need-these-fields) · [Why use an LLM?](#why-use-an-llm-for-extraction-what-if-we-skip-it) · [2. What does Python enforce?](#2-what-does-python-enforce) |
| [Reading a memory](#reading-a-memory) | [3. What gets embedded?](#3-do-embeddings-depend-on-structured-memory) · [4. How does intent affect retrieval?](#4-how-does-an-intent-become-a-search) · [5. Who decides to recall?](#5-is-recall-the-same-as-intent-routing) |
| [Testing the design](#testing-the-design) | What did the pilot establish about recall, cost and the value of extraction? |
| [Remembering a debate](#remembering-a-debate) | [6. Why structure the exchange?](#6-can-structure-make-agents-engage) · [7. Why separate belief from state?](#7-why-separate-belief-from-state) · [8. What does ownership add?](#8-how-does-ownership-differ-from-belief) |
| [Saving a round](#saving-a-round) | Why can a chat survive a failed extraction while a debate must discard an incomplete round? |
| [Retrieving debate memories](#retrieving-debate-memories) | How does a speaker's focus guide retrieval? [Which memories get selected?](#which-memories-get-selected) |

## Writing a memory

### From one request to a persistent conversation

| Problem | Design change | What remained difficult |
| --- | --- | --- |
| A follow-up like “How does my view compare with Mill’s?” has no referent in an isolated request. | [01.4.1 · Session and Turn](../single-agent/conversation.md#multi-turn-conversation) keep completed question–answer pairs. Each turn starts with fresh execution state and a fresh action budget. | Sending every turn repeatedly increases input cost as the conversation grows. |
| Every tool decision resends the history, including unrelated exchanges. | [01.4.2 · Sliding window](../single-agent/conversation.md#history-window) selects the last N complete turns once at the beginning of a turn. Full history remains available as a baseline. | An early definition can disappear from the model’s view while still being present in history. |
| Restarting the process loses an in-memory session. | [01.4.3 · SQLite persistence](../archive/agent-memory-lab.md#session-persistence) originally used `data/sessions/chat.sqlite3`. New named chats in the lab use `data/sessions/agent-memory-lab.sqlite3`. Reopening one restores its turns and lets the session choose a window again. | Restoring the transcript gives us the words. We still need to decide which words express the user’s position. |

**History** records completed turns. **State** tracks the active turn, including searches, reads and the current step. **Context** is what the model receives on one call. It also includes instructions and available tools. Changing the window alters visibility without deleting history.

### 1. Why does a philosophy agent need these fields?

Consider three statements from the [memory pilot](../archive/agent-memory-lab.md#memory-benchmark), translated here.

| Turn | The user said | What a future answer must preserve |
| --- | --- | --- |
| T3 | “Suppose I supported a ban on anonymous publication. What would follow?” | The speaker is exploring a hypothesis. |
| T4 | “My friend advocates allocating votes by income.” | The user is reporting someone else’s position. |
| T5 | “I lean toward thinking pleasures are comparable, but I haven’t made up my mind.” | The user is tentative. |

The same person spoke all three sentences. Treating each sentence as an endorsed user preference would create three false commitments. The [structured memory schema](../archive/agent-memory-lab.md#structured-memory) preserves distinctions that future questions need.

| Fields | Decision they support |
| --- | --- |
| `turn_id`, `source_field`, `quote` | Locate the exact words, identify who spoke them and reconstruct their order. |
| `subject` | Distinguish the person speaking from the person whose view is described. In T4 these are the user and their friend. |
| `kind` | Look for a definition, claim, argument, objection or open question. |
| `commitment` | Distinguish endorsement, tentative support, a hypothetical, a report and uncertainty. |

The general lesson is to design the fields around decisions that could go wrong. A travel assistant might need to distinguish a destination someone mentioned from a trip they actually booked. Symposion needs to distinguish considering a claim from endorsing it.

### Why use an LLM for extraction? What if we skip it?

Consider a single message containing two positions.

> My friend would ban anonymous publication. I disagree, although I would make an exception for direct threats.

A keyword rule can find “ban.” The harder task is to preserve who supports the ban, where the disagreement starts and which condition limits it. A model can propose several excerpts from one turn, each with its own labels. For a greeting it can propose none.

| Strategy | When interpretation happens | Cost or risk |
| --- | --- | --- |
| Retrieve raw turns | At answer time, after retrieving relevant text | No extraction call. The answering model can work with a subset of the archive, but it may interpret the same sentences differently each time. |
| Apply fixed rules | When the turn is saved | Cheap and predictable for explicit fields. Negation, quotation and changes of speaker make free text harder to classify. |
| Generate labels alongside the answer | While composing the reply | Saves a call but couples answer generation and memory formatting. A change to either task can affect the other. |
| Extract with an LLM | Once per completed turn when structured memory is enabled | Reusable labels and shorter excerpts are possible. A missed qualifier or incorrect label can affect many later answers. |

Agent Memory Lab keeps the original turn and runs [extraction](../archive/agent-memory-lab.md#extraction) separately. This costs an extra model call and adds latency, but the answer survives an extraction failure. A new extractor can revisit the original evidence. The extractor sees one turn, so an isolated “I take that back” gives it too little information to identify an earlier claim safely.

In the lab, switching extraction off still saves the complete turn in a named session. Recall can find previously saved excerpts. It cannot search a new raw turn once it leaves the window unless an excerpt was saved. Raw-turn retrieval is an alternative design to test.

### 2. What does Python enforce?

The LLM proposes candidates. The runtime decides whether they can be stored.

| Check | Enforced behavior |
| --- | --- |
| [Response format](../archive/agent-memory-lab.md#extraction) | Require one complete `record_memories` call containing a list. Each entry must have exactly the five candidate fields, all strings. An empty list is valid. Malformed structure rejects the batch. |
| [Provenance](../archive/agent-memory-lab.md#structured-memory) | The application supplies a positive turn ID. Each quote must be a nonempty, continuous, verbatim substring of `question`, `interpretation`, `application` or `clarification`, as declared. |
| [Labels](../archive/agent-memory-lab.md#structured-memory) | Check the profile’s subjects and the allowed kinds and commitments. A user position must come from the question. An open question cannot establish endorsement. |
| [Lab session](../archive/agent-memory-lab.md#memory-persistence) | Skip individual candidates that fail validation and deduplicate accepted ones. For an agentic conversation-only answer, extract only from the user’s new text so the assistant’s recap cannot become fresh evidence. |
| [Storage](../archive/agent-memory-lab.md#session-persistence) | Save the completed turn first. Link excerpts to it and prevent identical records within that turn. Keep the same words across different turns so timing remains available. |

**Where validation stops.** “I support the ban” is a verbatim substring of “Suppose I support the ban.” A substring check can pass even when the excerpt drops the condition. Preserving the condition is an instruction to the model, and its success needs a semantic test.

## Reading a memory

### 3. Do embeddings depend on structured memory?

In the lab’s semantic retrieval experiment, yes. E5 encodes the excerpt’s **quote**. It could also encode raw turns in a different design. Here the three tables in the named chat database serve different purposes.

| Table | Written when | What can be recovered from it? |
| --- | --- | --- |
| `turns` | A turn succeeds | The full exchange, including context omitted by an excerpt. |
| `memories` | Candidates pass validation | The quoted text, attribution, commitment and link to the turn. |
| `memory_embeddings` | Recall needs a quote vector that is missing or stale | A reusable numerical representation for comparison. The quote remains the source for rebuilding it. |

![A completed turn is saved first. A later request filters older excerpts, uses cached or newly computed E5 vectors, and returns selected quotes to the model.](../diagrams/memory-lifecycle.svg)

The [cache](../archive/agent-memory-lab.md#semantic-retrieval) checks the memory ID, encoder version and quote hash. A new encoder can rebuild the vectors without reinterpreting the conversation. The query is encoded afresh. Caching saves encoding work, while ranking still compares the query with every eligible vector.

### 4. How does an intent become a search?

The user asks how their position on speech changed. In T1 they opposed all restrictions. In T8 they made an exception for direct incitement. T9 concerns education and is the only turn in the recent window.

1. **Express the request.** When the model selects `RecallMemory`, it can supply a `query` about restrictions on speech, `subject=user`, `temporal_intent=evolution` and `evidence_scope=dialogue`. It can leave `kind` unrestricted and `required_term` empty.
2. **Filter first.** The runtime selects older excerpts from this session and applies subject, kind and literal-term constraints. An empty set skips E5. Although the records carry `commitment`, the current tool has no direct commitment filter.
3. **Compare text.** E5 encodes the original question plus a distinct query rewrite if provided. Cosine similarity ranks the eligible quotes. The structured parameters control the search separately from the encoded text.
4. **Select by time.** After deduplication, evolution keeps the strongest match and seeks related evidence from other turns, then orders the selection chronologically. Earliest and latest reorder only the first `max(2, K)` semantic matches, so a revision outside that shortlist can still be lost.
5. **Inject evidence.** The next request receives attributed quotes and their turn IDs. The model can compare T1 with T8. Retrieving both still leaves the model responsible for identifying which one is current.

This [retrieval policy](../archive/agent-memory-lab.md#retrieval-intent) addresses a failure observed in chat. A request for the user’s first and current views on government intervention returned two excerpts from the same turn, one about the user and one about Mill. Both were on topic. Neither supplied the missing earlier view.

### 5. Is recall the same as intent routing?

**Recall is one choice within routing.** The task determines what evidence is needed. The history window determines how much of it is already present.

| User request | Evidence needed | Possible action |
| --- | --- | --- |
| “What did I just say about education?” | T9 is visible. | Answer from recent history. |
| “How has my view on speech changed?” | Older user statements from distinct turns. | Recall, then answer from conversation. |
| “Why does Mill defend free discussion?” | Primary sources. | Search the corpus with BM25, read passages and cite them. |
| “Compare my current position with Mill’s.” | A user statement and primary sources. | Combine recall with search and read. |

Early recall fetched excerpts before the model made its first decision. [Agentic routing](../archive/agent-memory-lab.md#agentic-routing) lets the model choose whether to recall once during a turn. The tool arguments specify how. The lab’s agentic chat can make both choices in one model response. The [TaskIntent schema](../single-agent/tool-execution.md#task-intent) also allows explicit goals and evidence checks without requiring a separate classifier.

The distinction matters when there are no hits. In chat, a question about the user’s inheritance-tax proposal led to searches of Mill’s books. Those books could never establish what the user had said. A dialogue-only recall before any corpus search now limits the next action to a conversation answer, even with zero hits. A wrong initial route can still bypass that protection.

## Testing the design

The pilot used one synthetic nine-turn conversation. Check each stage independently before attributing a bad answer to memory.

| Stage | Recorded result | What it tells us |
| --- | --- | --- |
| [Write](../archive/agent-memory-lab.md#extraction-evaluation) | All 9 reference quotes matched. 8 of 9 matched all labels. | T3 was labeled `open_question` instead of the reference `claim`. Both preserved `hypothetical`. The sentence really does ask a question about a hypothetical claim. |
| [Retrieve](../archive/agent-memory-lab.md#retrieval-evaluation) | Recall@2 was 100% and Precision@2 was 56.25% on eight scored probes. | Seven probes needed one excerpt and one needed two. Only 9 of 16 slots could earn credit. **56.25% was the ceiling** at fixed K. The wrong kind label did not change the quote vectors. |
| [Abstain](../archive/agent-memory-lab.md#memory-benchmark) | For the separate inheritance-tax control, two unrelated quotes scored 0.875 and 0.851. | Even high similarity can leave a question without evidence. A system should be able to return less than K or acknowledge uncertainty. |
| [Use](../archive/agent-memory-lab.md#answer-evaluation) | In the memory-only test, the judge passed full history on 10/10 questions, a one-turn window on 3/10 and the window plus recall on 9/10. | Older excerpts helped on this sample. The sole recall failure, M08, warrants review because the judge rejected the assistant identifier even though the answer quoted the definition. |
| [Cost](../archive/agent-memory-lab.md#memory-costs) | Answer generation used 4,950 input tokens with full history and 2,617 with recall, about 47% fewer. | This comparison excludes extraction, retrieval and judging. In the tool-enabled run, 21 of 30 attempts failed during execution, making the successful subset misleading. |

**Would raw-turn retrieval work just as well?** All nine reference quotes occupied their entire source field. This pilot gives little evidence about selecting one important clause from a long exchange. The [open comparison](../archive/agent-memory-lab.md#lessons-and-open-work) is to retrieve raw turns, extracted quotes alone, and the same quotes with metadata. Keep the questions, recent window and answering model fixed. Include long turns with mixed speakers, negation and explicit revisions. Measure attribution errors and end-to-end cost alongside answer quality.

## Remembering a debate

### From private sessions to controlled exchange

If Epicurus can see Epictetus’s opening while drafting his own, the order of execution can influence the result. If neither ever receives a message, the speakers cannot engage. The solution was to separate **private history**, **published messages** and **the current inbox**.

| Change | Problem it addressed |
| --- | --- |
| [02.1 · Isolated sessions](../multi-agent/agent-profile.md#independent-openings) | Each speaker needs its own history and books. Reversing the roster and inspecting actual requests tests whether an earlier speaker’s information leaked. |
| [02.2 · Addressed messages](../multi-agent/communication.md#message-protocol) | A speaker can publish an argument without exposing private readings or tool state. The runtime prepares every inbox from the same round boundary before executing any speaker. |
| [02.4 · Unified context](../multi-agent/communication.md#agent-context) | A Chair assignment might obscure the user’s original question. AgentContext keeps the question, recipient, stage and visible messages distinct. |
| [02.5 · Hybrid delivery](../multi-agent/topologies.md#hybrid-debate) | A selected excerpt can lose a qualification. Hybrid delivers the full peer opening and a matching Chair assignment. Centralized delivery supplies only the assignment and excerpt. |

An inbox is a view computed for one recipient. Receiving a message makes it available to the model. The message stays in the runtime’s publication history. It does not automatically become a personal belief or a searchable long-term excerpt.

### 6. Can structure make agents engage?

An early debate labeled the second round “objection,” yet speakers often repeated their openings. A [structured argument](../multi-agent/argumentation.md#structured-arguments) gives each premise and inference an address. Combining the message ID and local node ID identifies what a response targets.

Suppose Epicurus says that pleasure can exceed pain during a chronic illness. Epictetus might read this as a claim that pain rules out happiness. Keeping three records separate makes that misreading detectable.

| Record | Whose information is it? | What can be checked? |
| --- | --- | --- |
| Observation | Epicurus’s published words | What did the original message actually say? |
| Interpretation | Epictetus’s private [PeerReading](../multi-agent/deliberation.md#peer-understanding) | Did his restatement preserve the condition about chronic illness? |
| Belief | Epictetus’s own commitment | Does he still hold that happiness depends on judgment and choice? |

This distinction also applies to a witness statement, an investigator’s interpretation and the investigator’s working hypothesis. The philosophy-specific choice is to make the speakers address premises, assumptions and inferences.

The runtime can require a valid target. In *hybrid-01*, Epictetus targeted Epicurus’s `p1` as assigned, yet largely examined his own assumption about pain and judgment. **Reference validity and substantive engagement need separate checks.**

### 7. Why separate belief from state?

A belief is a kind of state. Symposion’s [State](../../src/symposion/agent/state.py) has a narrower job. Keeping every field across turns would also carry over spent steps and passages read in a previous turn. Clearing every field would erase the speaker’s position.

| Concept | What persists? | When does it change? |
| --- | --- | --- |
| Profile | Role, identity and corpus constraints | When defining the participant |
| Execution state | Current question, steps, searches and observations | During one turn, reset for the next |
| Private history | A sequence of completed contributions | On successful round commit |
| Belief state | Active claims and their sources for this speaker in this debate | On an accepted revision and successful round commit |

In *acts-01*, all four responses chose the [dialogue act](../multi-agent/deliberation.md#dialogue-acts) `distinguish`. That describes how a speaker replied. It leaves open whether the speaker changed position. In *beliefs-02*, Epicurus used `distinguish` while retaining his claims.

With [belief revision](../multi-agent/deliberation.md#belief-revision) enabled in decentralized debate, the opening’s interpretive or applied thesis and assumptions initialize the speaker’s beliefs. After a peer reading, the speaker can propose retaining, clarifying, narrowing, retracting or replacing a claim. A change must match the prior state and triggering peer reference and appear in the speaker’s public argument. A failed round leaves the prior belief in force.

For example, changing “Virtue always suffices” to “Virtue suffices while judgment remains possible” narrows the claim. If the opening already included that condition, explaining it more clearly may simply clarify the claim. The previous wording matters. Both changes concern this debate’s interpretation. The speaker’s profile stays fixed.

### 8. How does ownership differ from belief?

**Belief describes a commitment. Ownership determines who controls a record and who may access it.** The same access rules also cover records that express no commitment.

| Record | Author | Subject | Owner and visibility |
| --- | --- | --- | --- |
| Epictetus’s current thesis | Epictetus | Epictetus | Private to Epictetus |
| Epictetus’s reading of Epicurus | Epictetus | Epicurus | Private to Epictetus, even though the source was public to its recipients |
| A user’s own position | User | User | User-owned, with explicit reader grants |
| A shared issue or agreement | Runtime | The public dispute | Debate-owned, subject to source visibility |

The [ownership policy](../../src/symposion/mas/memory/ownership.py) checks identities and source access. For an agreement it requires sources from every speaker. The [memory record](../../src/symposion/mas/memory/records.py) also checks what each speaker endorsed.

### How do we trace a memory back to a claim?

Suppose both openings contain a premise called `p1`. In round 2, Epictetus interprets Epicurus's premise. The [memory schema](../../src/symposion/mas/memory/records.py) keeps two facts separate.

| Question | Evidence |
| --- | --- |
| Who wrote the interpretation and when? | `Ownership` identifies Epictetus as the private author and owner, Epicurus as the subject and round 2 as the record round. |
| Who made the original claim and when? | `ArgumentRef("1-epicurus", "p1")` points to the premise in Epicurus's round 1 opening. The committed message supplies the speaker and publication round. |

The writer must have received the opening before forming the reading. Epicurus can see his own opening but cannot read Epictetus's private interpretation. To judge whether Epictetus understood the premise correctly, compare his reading with the linked premise and its qualifications.

### Why does extraction need no extra model call in a debate?

In Agent Memory Lab the extractor interprets free-form dialogue. In a structured debate, earlier steps have already produced typed records. The [private memory extractor](../../src/symposion/mas/memory/private.py) uses those records when the corresponding features are enabled.

| Input | What the speaker keeps | What the extractor checks |
| --- | --- | --- |
| Active `Belief` | The current claim and its original or revised source | The speaker published that exact claim in the referenced node. Retention preserves its source round. Withdrawal removes it from the active view. |
| `PeerReading` | The reader's account of the peer's thesis, reasoning, qualifications and uncertainty | The reader received the source and responded to the same focus. Each reading belongs to the reader, even if the speaker later changes position. |

Suppose Epictetus accepts one premise from Epicurus and retains his own thesis. His private memories now include the earlier thesis and his new reading of Epicurus. The word “agree” in a response gives the extractor no authority to add a new commitment. With peer understanding alone, the extractor produces readings only.

### How can I tell which version of a belief is current?

Use the opening claim's ID to follow one commitment. For example, `1-epictetus/t1` stays the same even if Epictetus publishes a revision under a different node ID. Each [belief version](../../src/symposion/mas/memory/belief_versions.py) has a distinct memory ID such as `belief/1-epictetus/t1/v2`.

Consider this illustrative exchange with belief revision enabled.

| Round | Decision | New version | Current position after commit |
| --- | --- | --- | --- |
| 1 | Opening | v1 | Virtue always suffices for happiness. |
| 2 | `retain` | None | Virtue always suffices for happiness. |
| 3 | `narrow` | v2, following v1 | Virtue suffices while judgment remains possible. |
| 4 | `retract` | v3, following v2 | No active commitment for this ID. |

To investigate the change in round 3, follow three links from v2.

| Link | Example | What it tells you |
| --- | --- | --- |
| `previous_id` | `belief/1-epictetus/t1/v1` | Which wording changed. The retained position in round 2 needed no new version. |
| `trigger` | `2-epicurus / i1` | Which peer inference Epictetus considered. The link alone cannot establish that it persuaded him. |
| `refs` | `3-epictetus / t1` | Where Epictetus published the new wording. The private revision reason stays with the owner. |

The [runtime](../../src/symposion/mas/runtime.py) exposes two views. `private_memories_for("epictetus")` returns the latest active commitments and accumulated readings. `belief_history_for("epictetus", "1-epictetus/t1")` returns all three versions. In v3, `text` holds the public withdrawal and `belief.claim` keeps the previous wording with `active=False`. Earlier snapshots describe their own point in time.

The inspector's decision timeline can still show `retain`. The version history records only openings and changes. A `clarify`, `narrow` or `replace` adds one version to the selected belief. Other beliefs keep their existing versions.

### When does a shared issue become an agreement?

The [shared memory extractor](../../src/symposion/mas/memory/shared.py) keeps two independent records. Each published question becomes an **issue** with its own message and node ID. An **agreement** requires every speaker to explicitly endorse the same claim in the same committed round. A question can remain open alongside a point of agreement.

Suppose Epictetus and Epicurus both ask whether virtue suffices for happiness. Their answers differ, but each accepts one narrower claim.

| Published message | Local node listed in `endorsed_refs` | Claim |
| --- | --- | --- |
| `2-epictetus` | `p2` | Bodily pain can coexist with clear judgment. |
| `2-epicurus` | `a1` | Bodily pain can coexist with clear judgment. |

The runtime records that sentence with both references. If Epicurus adds “when the pain is mild,” the wording differs and the runtime records no agreement on that point. Matching is exact after the graph normalizes whitespace. This conservative rule misses paraphrases and cannot detect a speaker marking a claim by mistake.

Each speaker supplies `endorsed_refs` in the existing structured answer. It selects the speaker's own non-textual claims. `target_refs` identifies the peer's argument under discussion. An `agree` act, a private reading or a termination assessment alone gives no proof of endorsement. Missing markers in older checkpoints count as an empty list.

A questioner can [accept an answer](multi-agent.md#when-is-a-question-resolved) while disagreeing with its conclusion. For example, Epictetus may now understand why Epicurus treats pain as a condition of happiness and still reject that criterion. The runtime derives this resolution from public messages visible to the reader. It preserves the original issue and creates no agreement from acceptance alone.

`shared_memories_for("epictetus", round_id=2)` returns records whose sources Epictetus could see. Without a round filter it returns visible history. A past agreement describes only that round. In a centralized opening, only the Chair and runtime can see both publications, so neither speaker can read the combined agreement. Independent runs publish no messages.

## Saving a round

**Why do chat and debate use different commit boundaries?** In the lab, a valid chat answer remains useful if optional extraction fails. In debate, saving just one side of a failed round would give that speaker knowledge the other lacks on retry.

![Both proposed turns start from one committed snapshot. If either fails, the runtime discards the proposals. A complete saved round commits all records together.](../diagrams/round-checkpoint.svg)

Named debates use `data/sessions/debates.sqlite3`. The [round checkpoint](../../src/symposion/mas/persistence/checkpoint.py) saves private turns, routed messages, coordination state and new memories in one transaction. Only a successful commit makes the round visible. A speaker completion event can precede a failed write, so retrying that round may repeat model calls.

**What gets written?** Suppose Epictetus narrows a claim while Epicurus retains his own. Both read a peer argument and publish a question. Without a unanimous endorsement, the round adds five rows to [`debate_memories`](../../src/symposion/mas/persistence/memory_checkpoint.py). Two private readings and one new belief version belong to their respective speakers. Two issues belong to the debate. The old versions remain intact. A failure on the fifth insert rolls back all five rows along with the round's turns and messages.

**How does resume check the records?** [Resume](../../src/symposion/mas/persistence/restoration.py) reconstructs memories from validated turns and publications without calling a model. For rounds marked with coordination version 3, it compares all stored fields with that reconstruction, including ownership, source references and version links. Missing, extra or changed rows stop restoration before any agent receives its history. Versions 1 and 2 predate memory writes. Their records remain available in memory without modifying the saved rounds.

## Retrieving debate memories

In [round 3 of the direct exchange](multi-agent.md#5-what-enters-the-next-answer), Epictetus focuses on `2-epicurus/i1`. The [runtime](../../src/symposion/mas/runtime.py) uses that inference's premises, warrant and conclusion to form the query. A focus on a premise or assumption supplies its published text. Without a reading, the query uses the latest peer thesis or the body of a plain message. Openings and independent self-critique use only the debate question and stage.

The [retrieval scope](../../src/symposion/mas/memory/retrieval.py) includes only the speaker's active belief versions, committed private readings and shared records with visible sources. A new reading can guide the query before it becomes a committed memory. A failed round leaves the previous scope intact.

**Historical access check.** Suppose both speakers publish one question each and endorse the same claim. The Chair asks Epictetus to find a counterexample to premise `p1` in `1-epicurus`. Two [experimental schedules](../README.md#historical-topology-experiments) give him the same assignment but different access to its source.

| Delivery to Epictetus | Shared records eligible for retrieval |
| --- | --- |
| Centralized · Chair assignment only | His own question. The selected excerpt gives him no access to the rest of Epicurus's opening. |
| Hybrid · Chair assignment and peer opening | Both questions and the agreement. He can inspect every source of the agreement. |

### Which memories get selected?

The [selector](../../src/symposion/mas/memory/ranking.py) returns two groups. **Active beliefs** are the speaker's current committed positions. They remain available even if the query finds no history. **History** contains up to three private readings, public questions or agreements by default. The caller can change this limit with `top_k`.

| Priority | Match | What qualifies |
| --- | --- | --- |
| 1 | Focus | A source reference matches both the message ID and its local node or inference ID. |
| 2 | Message | A source is the target message and the record shares terms with the focus or debate question. |
| 3 | Topic | The record shares terms with the focus or question elsewhere in the authorized history. |

Within each group, more distinct terms shared with the focus come first. Additional terms from the debate question break ties, followed by the newer **publication round** and then the memory ID. Repeated wording from the same speakers in the same record kind takes one slot. The selected record retains its full qualifications, uncertainty and source references. If nothing qualifies, history is empty.

**Example from the offline replay of `beliefs-02`.** In round 3, Epictetus focused on `2-epicurus / i1`. The question from that message ranked first. His earlier interpretation of `1-epicurus / i1` ranked second on topical overlap. It was written in round 2 and describes a round 1 claim. The repeated local ID `i1` earned no extra priority. His two active beliefs were kept separately.

The baseline compares English words and adjacent pairs of Chinese characters. It ignores common filler words, local IDs and reading field labels. A shared term can be incidental, longer readings can match more terms, and paraphrases may share none. The [tests](../../tests/mas/memory/test_memory_ranking.py) verify selection behavior. The [retrieval pilot](../research/evaluation.md#debate-memory-retrieval) measures selection and packing separately.

### What fits in the answer context?

The [selected message](multi-agent.md#which-message-gets-a-response) always appears once in the answer inbox. In round 4 with a one-round window, choosing the opening keeps the peer graphs from rounds 1 and 3 and the speaker's own round 3 turn. Round 2 stays outside the window. Recall skips questions already present in the selected graph and can still add a private reading of that graph. Only the optional memory array counts toward the character limit.

In round 3 of `beliefs-02`, a one-round window keeps Epictetus's round 2 answer and the complete round 2 message from Epicurus. The highest-ranked question is already in that message. Epictetus's private reading of the round 1 opening can still help, even though he wrote it in round 2. The [budget](../../src/symposion/mas/memory/context_budget.py) uses the original publication round to make this distinction.

| Setting | Effect on the speaker's answer request |
| --- | --- |
| `window_size` | Keep at least one complete previous round when available. The stored turns and delivered Inbox stay intact. |
| `max_memory_chars` | Cap the serialized `debate_memory` array, including attribution, escaping and separators. The [CLI](../guides/cli-reference.md#debate-memory) requires a positive budget for recall. Use `--memory window` for a window alone. The rest of the request, including instructions and corpus observations, has no token cap from this setting. |
| `top_k` | Include up to this many historical records that fit. Skip oversized entries whole so a condition or uncertainty cannot be cut off. Older active beliefs have first use of the character budget and take no history slots. A current revision already includes them. |

[OrchestrationRuntime.answer_context](../../src/symposion/mas/runtime.py) checks the full delivery before preparing a private view for one speaker. The [answer request](../../src/symposion/mas/communication/response.py) keeps the current focus, Chair assignment, dialogue decision and revision. Each recalled entry names its source speakers, messages, rounds and local references. A private reading also names its reader. Only this turn's corpus observations can supply citations. Search, read and correction reuse the same selection.

The [runtime](../../src/symposion/mas/runtime.py) prepares that view once per speaker, after any private reading, revision and dialogue act. Only the answer sees the projected history. The Chair and progress evaluator continue to use their original public inputs. The [three modes](../guides/cli-reference.md#debate-memory) share the same publication and checkpoint rules. Full history remains the default.

Named sessions save the effective limits. On resume the runtime reconstructs the records from committed rounds and selects again for the next turn. A completed session replays its saved results. [Request tests](../../tests/mas/memory/test_debate_context.py) compare interrupted and continuous runs with fixed model responses. In the [fixed-prefix pilot](../research/evaluation.md#debate-memory-cost-and-effectiveness), recall added input per call relative to a window but needed fewer corrections. Only two speaker turns had grades for all three conditions. Keep retry costs and evidence quality visible when choosing a memory policy.

## Review checklist

- Can I recover the exact words, their speaker and the person being discussed?
- Would retrieving the raw turn answer this question just as well? What evidence justifies paying for extraction?
- If the agent appears to forget, did the information fail to reach storage, retrieval, context or the final answer?
- If a speaker changed its wording, which claim changed, which condition changed and what triggered the revision?
- If I stop halfway through a round, what can each participant see after resume?
