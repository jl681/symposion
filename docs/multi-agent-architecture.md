# Multi-agent architecture

[Documentation](README.md) · [System architecture](architecture.md) · [Single-agent architecture](single-agent-architecture.md)

> Can a perfectly virtuous person be happy despite lifelong suffering?

Epictetus asks whether suffering can take away a person’s capacity to choose. Epicurus asks what happens to pleasure while pain persists. To bring those arguments into contact, Symposion must decide **who sees which claim**, **who chooses the point of disagreement** and **when a response becomes visible**.

This walkthrough follows a recorded two-round **Hybrid** debate. The example is a local run. For a new debate, follow the [model and corpus setup](configuration.md) and select Hybrid in the workspace or [specify it on the CLI](cli-reference.md#debate-options). The terminal defaults to Independent.

## 1. System overview

Start at **User**. The CLI and web app share a debate runner. It selects the topology, loads each participant’s profile and corpus, and creates a private session for each speaker. A **turn** is one speaker’s contribution. A **round** groups the turns that start from the same snapshot of the debate.

![The runtime schedules Epictetus and Epicurus with separate sessions and book collections. In chaired debates it sends both openings to a Chair and receives assignments.](diagrams/multi-agent-overview.svg)

The **orchestration runtime** is Python control logic. It prepares contexts, runs speakers, checks delivery and commits rounds. The **Chair** is a separate model call in centralized and hybrid debates. It selects a claim and a challenge for each respondent. The runtime checks those choices and routes the assignments.

Each philosopher uses the [single-agent execution loop](single-agent-architecture.md#1-from-question-to-answer) with corpus tools. Epictetus searches *The Enchiridion* and Epicurus searches *Principal Doctrines*. They can use the same underlying model. Their instructions, private histories, incoming messages and available passages differ.

## 2. Who sees what?

The **topology** determines which messages reach each speaker and who chooses the focus. Every speaker starts with the same user question and an empty inbox.

| Topology | What reaches a speaker after opening | Who chooses the focus? | Standard ending |
| --- | --- | --- | --- |
| Independent | No peer messages | Each speaker works alone | After opening |
| Decentralized | Earlier messages addressed to that speaker, including the latest peer argument | The responding speaker | Opening, objection, reply |
| Centralized | A Chair assignment with a selected excerpt from the peer’s opening | The Chair | After one response each |
| Hybrid | The complete peer opening and the corresponding Chair assignment | The Chair, with surrounding context available to the respondent | After one response each |

For example, a short excerpt about the limits of pleasure might omit a qualification about chronic illness elsewhere in the opening. Hybrid preserves that qualification for the respondent. It also sends more text to the model. The [topology evaluation](48-topology-evaluation.md) can give each speaker two turns across all four modes, including private self-critique for independent speakers. Equal turn counts still allow different numbers of model calls and tokens.

## 3. One question, two rounds

In the recorded *hybrid-01* trial, the runtime ran Epictetus first. Epicurus still opened without seeing what Epictetus had said. The runtime prepared **both inboxes before either speaker began**.

![Two independent openings commit together. The Chair assigns Epicurus’s p1 to Epictetus and Epictetus’s t1 to Epicurus. The speakers respond from separate inboxes.](diagrams/hybrid-exchange.svg)

**Round 1.** Each speaker published a structured argument. Its nodes identify the thesis, premises, assumptions and questions. Inferences connect supporting nodes to conclusions.

**Between rounds.** The Chair received the original question and both opening graphs. In one model call it selected a peer node and a challenge for each speaker. A node ID is local to one message, so the [runtime](../src/symposion/mas/topology/centralized.py) paired each node with its opening message ID. The following summaries translate the recorded claims into English.

| Respondent | Peer claim selected by the Chair | Assigned challenge |
| --- | --- | --- |
| Epictetus | `1-epicurus / p1` · Pleasure reaches its limit when all pain is removed. | **Assumption** · What unstated assumption does this claim depend on? |
| Epicurus | `1-epictetus / t1` · Happiness can survive suffering if it depends on how one exercises judgment and choice. | **Scope** · Under which conditions does this claim hold or fail? |

**Round 2.** Both responses referenced their assigned IDs. Epictetus then examined whether pain could impair judgment. That tests a condition of his own position and leaves the assumption behind Epicurus’s premise largely unexplored. This is a useful distinction when reading the transcript. A matching reference proves which claim the speaker pointed to. Assessing the quality of the response requires reading the argument.

The run used **23 model calls** across four speaker turns and one Chair decision. The openings took 4 and 7 calls, the Chair took 1, and the responses took 5 and 6. The user received both responses. Hybrid ended there, so the runtime had no further peer inboxes to populate.

## 4. From a message to a model request

Follow the opening `1-epicurus` as it travels to Epictetus.

| Step | What happens |
| --- | --- |
| Publish | One **DebateMessage** names Epicurus as sender and both Epictetus and the Chair as recipients. It carries the argument and passage IDs. Private session history stays with Epicurus. |
| Assign | The runtime checks the Chair’s selected node against the opening and copies its wording into an **AssignmentMessage** addressed to Epictetus. |
| Deliver | The runtime builds the **inbox** from earlier publications addressed to Epictetus and his validated assignment. It orders them by round and message ID. No background queue or speaker-to-speaker API is required. |
| Prepare | **AgentContext** binds the question, recipient, round, stage and inbox. It checks that the assignment refers to the opening Epictetus received. |
| Decide | The model request combines that context with Epictetus’s own history, tool results and available actions. The hybrid request includes the peer graph once, the selected node and the challenge. The Chair’s rationale and the other assignment stay out. |

There are two kinds of reference. **Target references** identify the peer claim under discussion. **Passage citations** identify primary sources the responding speaker read in this turn. Seeing Epicurus’s citation gives Epictetus a way to understand the argument. It cannot satisfy the requirement to read evidence from his own corpus.

## 5. How a speaker can change position

The [decentralized exchange](33-message-protocol.md) supports three optional private decisions before a speaker responds. These steps help a speaker respond to a particular argument when there is no Chair. The hybrid trial above used the Chair path.

1. **Peer understanding.** The speaker restates the latest peer thesis, identifies a supporting claim or inference, and records qualifications and uncertainty.
2. **Belief revision.** When enabled, the speaker compares that reading with its own thesis and assumptions. It may propose retaining, clarifying, narrowing, retracting or replacing a claim.
3. **Dialogue act.** The speaker chooses how to respond, for example by objecting, asking for evidence or conceding a point. Its public response can carry that act. The private reading and proposed revision stay separate.

**When does the debate stop?** With dynamic termination enabled, the [progress check](../src/symposion/mas/deliberation/termination.py) runs after both speakers have responded and before the round commits. By default the evaluator can assess the public arguments in rounds 2–4. Round 5 is a hard stop with no evaluator call. New arguments or uncertainty keep the exchange open within that budget. The runtime can stop on consensus. Stable disagreement, repetition or a shared blocking question require confirmation across assessments.

## 6. What survives a failed round?

Suppose Epictetus completes a response and Epicurus fails. The user may already have seen a completion event for Epictetus. His proposed turn still cannot enter either speaker’s next context. The runtime commits a round only when every speaker succeeds.

![Both speakers propose turns from one snapshot. A failure preserves the previous checkpoint. A successful round saves turns, messages, coordination state and new memories together.](diagrams/round-checkpoint.svg)

A named debate uses **one SQLite transaction per round** in `data/sessions/debates.sqlite3` by default. Each speaker uses an in-memory session. MAS derives records from the round's private decisions and public messages. The chat excerpt extractor and E5 cache belong to [Agent Memory Lab](agent-memory-lab.md).

The [answer context](memory-evolution.md#what-fits-in-the-answer-context) defaults to full history. A speaker can instead receive a window of recent rounds, optionally supplemented by older records with source references. This changes the speaker's answer request only. The runtime retains the complete authorized delivery for routing, publication and recovery.

| Record | What it preserves |
| --- | --- |
| Private turns | Each speaker’s answer and metrics, plus private readings, decisions and belief history when enabled. |
| Routed messages | Publications and assignments with sender, recipients and source references. The Chair plan based on round 1 is saved with round 2. |
| [Derived memories](memory-evolution.md#saving-a-round) | New private readings and belief versions, plus questions and agreements with links to the public evidence. |
| Coordination state | Round and stage, corpus fingerprints, exchange options, and any Chair plan or termination decision needed to restore the run. |

On **resume**, the runtime validates the saved configuration and corpora, rebuilds each private session and reconstructs message visibility. It resumes at the next uncommitted round. An interrupted hybrid response round can repeat the Chair call and both speaker turns, with additional API cost.

The [web workspace](api.md) streams tool and speaker events over Server-Sent Events. After a round commits, it refreshes the saved snapshot for answers, citations and metrics. A JSONL transcript is useful for inspecting a run. Recovery uses the SQLite checkpoint.

[Message routing](43-unified-inbox-routing.md) · [Belief revision](38-belief-revision.md) · [Dynamic termination](39-dynamic-termination.md) · [Hybrid debate](47-hybrid-debate.md) · [Evaluation](evaluation.md)
