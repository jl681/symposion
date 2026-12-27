# Workspace guide

[Symposion](../README.md) · [Documentation](README.md)

[Install and start the workspace](../README.md#quick-start) · [Topology](#interactive-topology) · [Inspector](#agent-inspector) · [Memory](#memory-inspector) · [Arguments](#argument-graph-and-belief-evolution) · [Metrics](#metrics-and-execution-timeline)

## Browser workspace

From a source checkout with Node.js and npm, build the React workspace before
starting the local API. The build includes the fonts and illustrations.

```bash
uv pip install -e '.[ui]'
npm --prefix frontend ci
npm --prefix frontend run build
symposion serve
```

Open [the workspace](http://127.0.0.1:8000/). Search saved sessions by name
or question, expand structured arguments, and jump from a citation to a round.
The inspector shows the configured topology and a round index. On narrow screens,
open either panel from the toolbar. Examples stay separate from saved sessions.

1. Choose **New debate** in the library. Give it a unique name, choose two
   speakers, a topology and a [memory mode](#memory-configuration), then select
   **Start debate**. **Scripted preview** uses a fixed question and scripted
   answers without provider calls.
2. Expand **Recent activity** to see up to 50 recent events for the current
   run. Answers appear after a full round commits. Switching sessions or
   closing the page leaves the worker running. Reopen a session from the
   library or bookmark its URL. Refresh to discover sessions created elsewhere.
3. For a **Paused** session, use **Resume** to retry from the last committed
   round. An unfinished round runs again. Check that no separate CLI or
   server is still working on the same session before resuming.

For custom questions, [configure credentials and import the corpora](configuration.md) and
start the server with `symposion serve --allow-live`. Choose **Live model**,
review the provider and model, and confirm paid usage. A live resume uses
the saved configuration and requires fresh confirmation.

For development, keep the API on port 8000 and run
`npm --prefix frontend run dev` in another terminal. Vite proxies API requests and SSE.
Without a built workspace the server still provides the API and its docs.
The separate `symposion ui` command continues to serve offline evaluation replay.

### Memory configuration

In **New debate**, choose which earlier contributions speakers receive when
writing their answers. The complete debate stays available for replay.

| Memory | Answer context | Settings |
| --- | --- | --- |
| **Full history** (default) | All previous turns by the speaker and messages delivered to them | None |
| **Window** | Only the most recent rounds of that history | **Recent rounds** defaults to 1 |
| **Recall** | The same window plus relevant older records the speaker can access | **Recent rounds** defaults to 1, **History items** to 3, **Character limit** to 2,048 |

Try **Scripted preview → Decentralized → Recall** with the defaults. In round 3,
round 2 stays in the window and round 1 becomes eligible for retrieval. A
two-round Hybrid debate has no older round to retrieve. **History items** limits
ranked history. The character limit covers the complete serialized memory
section, including eligible active beliefs. [Selection and packing](memory-evolution.md#what-fits-in-the-answer-context)
can return no records.

Check **Inspector → Overview → Session details** for the saved mode. Resume
keeps the original mode and limits. Create a new debate to change them.
The label identifies the policy only. Scripted answers are fixed, so use the
[paired evaluation](evaluation.md#debate-memory-cost-and-effectiveness) to study response quality and costs.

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
`symposion serve --allow-diagnostics`. Create a **Decentralized** session
with **Belief revision** enabled. In **Arguments**, choose **Reveal private
history** for one speaker through the selected round. The timeline groups
explicit decisions by opening commitment. Follow **Source** to its supporting
claim or **Trigger** to the peer argument. A withdrawal keeps the former claim
inactive. Scripted runs retain their opening beliefs. Untracked sessions have
no timeline. Changing speaker or round closes the history.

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
round. Examples have no execution history. Live tool states come from the
recent event buffer. After commit, the panel reads the saved tool sequence
and resolves cited passages against the checkpoint's corpus fingerprint.
If the corpus is missing or has changed, citation IDs remain available.
The checkpoint does not retain search terms, hit lists or every read ID.

Private diagnostics are off by default. On a trusted local machine, start
`symposion serve --allow-diagnostics` and choose **Reveal private diagnostics**
for a committed contribution. The flag is independent of `--allow-live`.
It permits any caller with access to that local server to explicitly request
the saved peer interpretation, dialogue act and revision fields for that
owner's sessions. Switching speakers or rounds hides the previous selection.
No model call is needed. The API excludes prompts and raw private envelopes.

### Memory Inspector

On a trusted local machine, run `symposion serve --allow-diagnostics`.
For a free demo, create a scripted **Decentralized** debate with **Belief
revision** enabled. Any [memory mode](#memory-configuration) works.

1. In the saved session, open **Inspector → Memory**. Choose **Epictetus**
   and round 3, then **Reveal private memory**.
2. **Active beliefs** shows the latest active version of each commitment.
   Retaining a belief leaves its original save round unchanged. **Source**
   opens the speaker's public claim in **Arguments**.
3. **Peer readings** shows how Epictetus interpreted Epicurus. In the scripted
   example, the reading saved in round 3 links to **Focus · Epicurus · R2 · p1**.
   Follow it to compare the interpretation with the peer's public premise.
4. Switch back to round 1 and reveal again. Only the opening belief is present.
   Switching owners, rounds or sessions, leaving the Memory tab or closing the
   Inspector hides previously revealed records. **Follow latest** uses the
   latest committed round and requires fresh confirmation when it advances.

The snapshot shows what the speaker had saved by the end of that round.
An answer may have used only a subset of earlier memories. See
[Belief evolution](#argument-graph-and-belief-evolution) for withdrawn
claims and individual revision decisions. Examples in the library have no
saved private turns.
