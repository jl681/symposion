# Workspace guide

[Symposion](../../README.md) · [Documentation](../README.md)

[Install and start the workspace](../../README.md#quick-start) · [Topology](#interactive-topology) · [Inspector](#agent-inspector) · [Memory](#memory-inspector) · [Arguments](#argument-graph-and-belief-evolution) · [Metrics](#metrics-and-execution-timeline)

## Browser workspace

From the repository root with the [virtual environment and Node.js](../../README.md#quick-start)
ready, build the React workspace before starting the local API. The build includes
the fonts and illustrations.

```bash
python -m pip install -e '.[ui]'
npm --prefix frontend ci
npm --prefix frontend run build
symposion serve
```

Open [the workspace](http://127.0.0.1:8000/). Search saved sessions by name
or question, expand structured arguments, and jump from a citation to a round.
The inspector shows the configured topology and a round index. On narrow screens,
open either panel from the toolbar. The library starts empty on a new installation.

[Configure credentials and import the corpora](configuration.md) and restart
with `symposion serve --allow-live` to generate answers. Without this flag,
you can inspect saved sessions. Older scripted sessions remain read-only.

1. Choose **New debate**, enter a question and check the two speakers. By default,
   Epictetus and Epicurus open independently and respond directly to each other
   twice. This **Decentralized** exchange takes three rounds.
2. Optionally open **Debate settings** to change the provider, model, belief revision,
   dynamic termination or [memory](#memory-configuration). The defaults include
   belief revision and full history. Leave **Session name** blank to use a short
   version of the question. The workspace adds a number if that name is already
   in the library. A name you enter yourself must be unique.
3. Check the provider and model, confirm paid usage and choose **Start debate**.
   Changing the provider or model clears the confirmation. Each response after
   the opening includes separate calls for peer reading and dialogue act selection,
   plus belief revision when enabled. Choosing between multiple peer messages
   adds one call per speaker, starting in round 3, with at most one retry.
4. Expand **Recent activity** to see up to 50 recent events for the current
   run. Answers appear after a full round commits. Switching sessions or
   closing the page leaves the worker running. Reopen a session from the
   library or bookmark its URL. Refresh to discover sessions created elsewhere.
5. For a **Paused** session, use **Resume** to retry from the last committed
   round. An unfinished round runs again. Check that no separate CLI or
   server is still working on the same session before resuming.

Resume uses the saved model and requires fresh confirmation of paid usage.

For development, keep the API on port 8000 and run
`npm --prefix frontend run dev` in another terminal. Vite proxies API requests and SSE.
Without a built workspace the server still provides the API and its docs.
For a saved topology experiment, [`symposion ui`](../research/evaluation.md#debate-replay-ui)
exports a standalone HTML file. It reads experiment directories under `runs/`
or an explicit `--run` path. The workspace above reads the session database.

### Memory configuration

In **New debate → Debate settings → Memory**, choose which earlier contributions speakers receive when
writing their answers. The complete debate stays available for replay.

| Memory | Answer context | Settings |
| --- | --- | --- |
| **Full history** (default) | All previous turns by the speaker and messages delivered to them | None |
| **Window** | Recent rounds plus the selected peer message if it falls outside the window | **Recent rounds** defaults to 1 |
| **Recall** | The same window plus relevant older records the speaker can access | **Recent rounds** defaults to 1, **History items** to 3, **Character limit** to 2,048 |

Try **Memory → Recall** with the defaults. In round 3,
round 2 stays in the window and round 1 becomes eligible for retrieval.
If a speaker chooses to answer the opening, its full argument stays visible even
when the character limit leaves no room for extra records.
**History items** limits ranked history. The character limit covers the complete serialized memory
section, including eligible active beliefs. [Selection and packing](../architecture/memory.md#what-fits-in-the-answer-context)
can return no records.

Check **Inspector → Overview → Session details** for the saved mode. Resume
keeps the original mode and limits. Create a new debate to change them.
The label identifies the policy only. Use the
[paired evaluation](../research/evaluation.md#debate-memory-cost-and-effectiveness) to study response quality and costs.

### Metrics and execution timeline

Open **Metrics** in a saved debate. **Committed usage** sums LLM calls, LLM time and token counts across saved rounds, including rounds from before a resume. Speaker totals already include peer reading, dialogue act selection and belief revision. Chair and progress assessment meters count separately. Uncommitted attempts can consume tokens, so these totals cannot be used for billing. A dash indicates missing data.

**Execution timeline** shows up to 512 buffered events from the latest run. Recent activity shows the latest 50. Sort events or filter for retries, rejected decisions and failures. Times start at zero on resume. Durations appear when both endpoints are available. Spans can overlap or nest. Restarting the server clears the event buffer.

**Round breakdown** compares speaker turn time with coordination LLM time. Expand a row for cache counts, request errors and available recovery counters. Select a round to return to its discussion.

### Argument graph and belief evolution

Open **Arguments** when a session has committed structured answers. Select
a speaker and round. Each row groups the premises supporting one inference
and its conclusion. Select a claim for its text, basis and verified citations,
or select an inference for its warrant. A repeated ID within the same argument
denotes the same node. Questions appear separately. Follow a peer target or
chair focus to the original message and node. The graph represents the
speaker's reasoning and does not evaluate its soundness.

For a private timeline, start a trusted local server with
`symposion serve --allow-diagnostics`. Open a saved **Decentralized** session
with **Belief revision** enabled. In **Arguments**, choose **Reveal private
history** for one speaker through the selected round. This opens the same
[version history](#memory-evolution) available in the Memory Inspector.
Each view requires its own confirmation.

Run `node --test frontend/tests/*.test.mjs` on Node 24 to test graph links
and message routing.

### Interactive topology

In **Inspector → Overview**, follow the latest committed round or select
a specific round. Select a portrait to filter incoming and outgoing routes.
Select an arrow or the corresponding keyboard-accessible row to inspect the
message ID, thesis or assignment excerpt. Follow the source link to the
original contribution. The active speaker indicator tracks live work only
while following the latest round. Arrows represent committed recipients,
so an interrupted round cannot add speculative routes.

The inspector shows the session's saved routes. Older debates can also show
Independent, Centralized or Hybrid delivery.

| Topology | Opening routes | Later routes |
| --- | --- | --- |
| Independent | None | None |
| Decentralized | Speaker to peer | Speaker to peer |
| Centralized | Speaker to chair | Chair to speaker |
| Hybrid | Speaker to chair and peer | Chair to speaker |

A hybrid opening with two speakers gives two messages and four deliveries.
Chair assignments appear when the response round commits, even if their IDs
refer to the opening. The map shows routing, not proof of how a reader used
a message.

### Agent Inspector

In a saved session, choose **Inspector → Agent** to follow a speaker in the
latest round. Select **Inspect** on a contribution to pin its speaker and
round. Live tool states come from the
recent event buffer. After commit, the panel reads the saved tool sequence
and resolves cited passages against the checkpoint's corpus fingerprint.
If the corpus is missing or has changed, citation IDs remain available.
The checkpoint does not retain search terms, hit lists or every read ID.

For a clarification, request for support, deferral or acceptance, you may see
only **Answer** under **Executed tools**. The speaker used the exchange itself.
Choose **Peer point** in the discussion to see how they understood the other
speaker. The [evidence rules](../architecture/multi-agent.md#which-replies-need-a-new-reading)
still require a fresh reading for a change of position. Private decisions and
an occasional correction can add model calls even when you see just one tool.

For a structured reply, **Responding to** shows the original speaker, round,
local ID and an excerpt. Select it to open that question, claim or inference
in **Arguments**. For example, a round 3 reply can take you to round 1's
`q1` even when the same speaker also asked a `q1` in round 2.

Private diagnostics are off by default. On a trusted local machine, start
`symposion serve --allow-diagnostics` and choose **Reveal private diagnostics**
for a committed contribution. The flag is independent of `--allow-live`.
It permits any caller with access to that local server to explicitly request
the saved target selection, peer interpretation, dialogue act and revision
fields for that owner's sessions. **Target selection** explains why the
speaker chose the message. “Only eligible peer message.” means the runtime
made the choice without a model call. Openings and older turns without a
recorded choice omit this section. Switching speakers or rounds hides it.
No model call is needed. The API excludes prompts and raw private envelopes.

### Memory Inspector

#### Shared memory

Run `symposion serve` and open **Inspector → Memory → Shared** in a saved
session. Select a reader under **Visible to** and a committed round. The
list includes visible records through that round. This view needs no private
diagnostics or model calls.

Select the sources of an agreement to compare the public claims in
**Arguments**. A debate can finish with no agreement.

- **Agreements** require [explicit endorsement of identical wording](../architecture/memory.md#when-does-a-shared-issue-become-an-agreement)
  from every speaker in one round. The record applies to that round alone.
- **Questions** shows who asked each question, who it was for and any
  visible responses. Select the author's link to open the question in
  **Arguments**. Select a response to open that speaker's argument.

The status applies to the selected reader through the selected round.
Switch to an earlier round to see the question before a response arrived.

| Status | What the reader can see |
| --- | --- |
| Unanswered | No visible reply explicitly targets this question. |
| Responded | A speaker asked for clarification, deferred or replied with dialogue acts disabled. |
| Answered | At least one speaker explicitly offered an answer. The issue can still be disputed. |

In **Inspector → Memory → Shared**, follow the second label on an answered
question. **Open** means the questioner has yet to accept an answer and
has no outstanding objection to one. **Disputed** means the questioner
challenged an answer and no acceptance stands. **Resolved** means the
questioner explicitly accepted at least one answer. Select the review
below the answer to see why. Select **Clarifies** to return to a parent
question. Answering a follow-up leaves the parent's status unchanged.

**Open objections** links a challenged point to the arguments against it.
**Challenged across rounds** marks linked objections still active in at
least two rounds. The [discussion state](../architecture/multi-agent.md#when-is-a-question-resolved)
can change again when a speaker challenges a previously accepted answer.

Two speakers can ask the same question and receive different replies.
Each addressed question has its own entry, including questions for you.
Older questions without an addressee remain grouped by round and wording
with a link to each origin and no status.

In saved **Centralized** debates, a speaker can inspect only
their own opening, while the Chair can inspect both. **Hybrid** sends the
openings to both speakers and the Chair. Assignments add no shared claims.
**Independent** has no shared publications. Visibility alone does not tell
you which records went into a model request.

#### Private memory

On a trusted local machine, run `symposion serve --allow-diagnostics`.
Open a saved **Decentralized** debate with **Belief
revision** enabled. Any [memory mode](#memory-configuration) works.

1. In the saved session, open **Inspector → Memory → Private**. Choose **Epictetus**
   and round 3, then **Reveal private memory**.
2. **Active beliefs** shows the latest active version of each commitment.
   Retaining a belief leaves its original save round unchanged. **Source**
   opens the speaker's public claim in **Arguments**.
3. **Peer readings** shows how Epictetus interpreted Epicurus. Use the focus link
   to compare the interpretation with the original claim.
4. Switch back to round 1 and reveal again. Only the opening belief is present.
   Switching owners, rounds or sessions, leaving the Private view or closing the
   Inspector hides previously revealed records. **Follow latest** uses the
   latest committed round and requires fresh confirmation when it advances.

The snapshot shows what the speaker had saved by the end of that round.
An answer may have used only a subset of earlier memories. See
[Memory evolution](#memory-evolution) for withdrawn
claims and individual revision decisions.

#### Retrieval trace

**Private** shows what the speaker had saved after the round. **Retrieval**
shows the optional memory prepared before that answer. On a trusted local machine,
run `symposion serve --allow-diagnostics`. Open a saved **Decentralized**
debate with **Belief revision** and **Recall** enabled.

1. Go to **Inspector → Memory → Retrieval**, choose **Epictetus** and
   round 3, then **Reveal retrieval trace**. Switch speakers or rounds to
   inspect another answer with a fresh confirmation.
2. With a one-round window, round 2 stays visible. Check **Excluded** for
   matches already visible or over budget. Open a source to see its argument.
3. Check which earlier records fit. The character count covers the serialized
   records including attribution. A belief carried by a revision takes no
   extra space here.
4. Select round 2. All earlier history still fits, so recall did not run.

Ranks apply to matching history after deduplication, before window and budget
checks. Active beliefs have priority and consume no history slots.
**Full history** and **Window** skip the extra retrieval step.

In live sessions, injection means the record entered the answer context.
The trace cannot establish whether it influenced the reply. Older turns
without a saved trace show an unknown selection, including after resume.

#### Memory evolution

To follow a single commitment across rounds, open **Inspector → Memory →
Evolution**. Use a trusted local server with `symposion serve --allow-diagnostics`
and a saved **Decentralized** debate with **Belief revision** enabled.

1. Select **Epictetus** and round 3, then **Reveal memory evolution**.
   Expand a thesis or assumption. Its heading shows the status and version
   at the end of the selected round.
2. **Source** opens the public claim that established this version.
   **Trigger** opens the peer contribution that prompted a revision decision.
   A decision to retain the claim keeps the same version.
3. Select round 2 and reveal again. Only the first two decisions appear.
   Switching speakers, sessions or rounds hides the previous history.
   **Follow latest** advances only on commit, including after resume.

| Decision | Effect on the timeline |
| --- | --- |
| Opening | Start a separate history at v1 for each tracked thesis or assumption. |
| Retained | Keep the version and its source. Record the new peer trigger. |
| Clarified, narrowed or replaced | Advance one version and show the revised wording with its own source. |
| Withdrawn | Advance one version and show the withdrawal. The earlier wording stays in the timeline and leaves [active beliefs](#private-memory). |

Only explicit decisions appear. A round that addresses another claim leaves
no entry for this one. The trigger identifies the peer argument considered
by the speaker. The timeline omits private reasons. See the
[worked example](../architecture/memory.md#how-can-i-tell-which-version-of-a-belief-is-current) for a change followed by withdrawal.
