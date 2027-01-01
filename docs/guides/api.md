# Runtime events and local API

[Symposion](../../README.md) · [Documentation](../README.md)

Use a Python callback inside a runner or subscribe to [server-sent events](#sse-client-contract) from another process.

## Runtime events

The [runtime event tests](../../tests/mas/test_runtime_events.py) check ordering and
visibility for all four topologies without sending provider requests.

Pass `on_event=callback` to any topology runner to receive a frozen
[RuntimeEvent](../../src/symposion/mas/events.py). Use `event.to_dict()` for JSON.
The callback runs synchronously. Keep it short and enqueue work for slow
consumers. A callback exception detaches that observer for the rest of the run.

- Version 1 uses `(run_id, sequence)` for ordering within an execution. Sequence
  starts at 1. Resume keeps `debate_id`, starts a new run and reports the last
  committed round in `debate.resumed`. It does not publish old messages again.
- Tool events describe executed handlers. Rejected decisions and answer retries
  have separate events. Agent completion is provisional until `round.committed`.
  An `agent.failed` event can include a public `reason` for the terminal failure.
  After a correction, this describes the final attempt. Known validation rules
  include their diagnostic, while other exceptions report their category.
  The workspace timeline and terminal display the same reason.
  A failed round emits no publications or belief changes.
- `message.published` carries routing references only. Its round is the commit
  round, including for chair assignments based on earlier openings. Independent
  contributions have no recipients and produce no publication events.
- Treat this as session-local telemetry. It excludes prompts, tool arguments,
  message bodies, private reasoning and exception text. Check access before
  exposing metadata or resolving references. Recover committed state from the
  checkpoint if events are missed. The observer has no durable delivery guarantee.

## Local debate API and live streaming

Install the optional dependencies and start a single loopback server. Use `symposion serve` for read-only review. To run the example below, [configure a model and import the corpora](configuration.md) first.

```bash
python -m pip install -e '.[ui]'
symposion serve --allow-live --port 8000
```

Open [API docs](http://127.0.0.1:8000/docs) or start a **billable model run** in
another terminal. Use a new name for each run.

```bash
base=http://127.0.0.1:8000
events=$(curl -fsS "$base/api/debates" -H 'Content-Type: application/json' \
  -d '{"name":"pain-01","live":true}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["events_url"])')
curl -N "$base$events"
curl -fsS "$base${events%/events}" | python3 -m json.tool
```

The server shares the CLI's local SQLite catalog. Use `--session-db PATH` for
a separate workspace. The API is for one trusted local user. There is no login.
Keep it on loopback without a public proxy. All callers have the server's local
identity. Browser requests must be same-origin. The server does not accept
client-selected user IDs, corpus paths, credentials or database paths.

| Method and path | Behavior |
| --- | --- |
| `GET /api/workspace` | Read speakers, providers, question, permissions and launch defaults. `defaults.topology` describes the fixed Decentralized schedule. |
| `GET /api/debates` | List sessions. `active` indicates a worker on this server. A stored `running` session with no worker may have been interrupted. |
| `POST /api/debates` | Include `"live":true` to create a named session and start execution. HTTP 202 includes `debate_id` and `events_url`. |
| `GET /api/debates/{id}` | Read a committed snapshot with speaker answers, routing information and per-round metrics. Private readings, revisions and prompts are excluded. |
| `GET /api/debates/{id}/rounds/{round}/agents/{agent}` | Read committed tool names and verified cited passages. |
| `GET /api/debates/{id}/rounds/{round}/agents/{agent}/shared-memory` | Read agreements and questions visible to the specified reader through a committed round. No diagnostics flag required. |
| `GET /api/debates/{id}/rounds/{round}/agents/{agent}/questions` | Follow explicitly addressed questions and their public responses visible to this reader through the selected round. No diagnostics flag required. |
| `POST /api/debates/{id}/rounds/{round}/agents/{agent}/diagnostics` | Requires `--allow-diagnostics` and JSON `{"confirm":true}` for this contribution. |
| `POST /api/debates/{id}/rounds/{round}/agents/{agent}/beliefs` | Requires `--allow-diagnostics` and a separate `{"confirm":true}` to return that speaker's committed history through this round. |
| `POST /api/debates/{id}/rounds/{round}/agents/{agent}/memory` | Requires `--allow-diagnostics` and a separate `{"confirm":true}` for one speaker's active beliefs and peer readings through a committed round. |
| `POST /api/debates/{id}/rounds/{round}/agents/{agent}/retrieval-trace` | Requires `--allow-diagnostics` and a separate `{"confirm":true}` for the optional memory prepared for one committed answer. |
| `GET /api/debates/{id}/events` | Subscribe to JSON messages over SSE. Disconnecting does not cancel the worker. |
| `POST /api/debates/{id}/resume` | Send `{"live":true}` for an interrupted model run. Active, completed and archived scripted sessions return 409. |

Create a debate with `{"name":"happiness","live":true}` after enabling live
requests on the server. All new debates use Decentralized exchange. The default
is three rounds with structured arguments, private peer reading, dialogue acts
and belief revision. Setting one of those features to
`false` also turns off dependent defaults. For example, `"belief_revision":false`
keeps peer reading and dialogue acts. Contradictory requests fail validation.
`matched_rounds` uses the two-round comparison without private decisions.

New sessions with dialogue acts automatically use [act-aware replies](../architecture/multi-agent.md#which-replies-need-a-new-reading).
For a short reply, every argument node has `basis: "dialogue"`, the answer's
`citations` and the message's `passage_ids` are empty, and the inspector returns
an empty `passages` list. The message still has one target reference. The
saved protocol flag `act_responses` is internal. Clients supply no extra setting.

The creation endpoint rejects a `topology` field, including `"decentralized"`,
with HTTP 422 before starting a session. Remove it from older clients. Session
responses still describe the actual schedule, including earlier Independent,
Centralized and Hybrid runs. Resume checks the [saved configuration](../architecture/overview.md#how-debate-settings-reach-the-runner)
and rejects inconsistent settings with HTTP 409.

On creation, `memory` accepts `full` (default), `window` or `recall`. Both windowed
modes accept `window_size` (default 1). Only `recall` accepts `memory_top_k`
(default 3) and `max_memory_chars` (default 2048). All three limits are positive
integers. Resume reuses the saved [memory settings](cli-reference.md#debate-memory)
and rejects overrides. Creation, resume, list and detail responses expose only
the configured `memory` mode for this feature. Sessions predating the setting
report `full`. An unrecognized stored mode displays as null. Limits and recalled
records stay out of the public responses and event stream.

The [shared view](user-guide.md#shared-memory) accepts a participant ID or
`chair` in Centralized and Hybrid sessions. It returns `reader_id`,
`through_round` and `records`. Each record includes `kind` (`issue` or
`agreement`), `round_id`, `text` and `sources` with `message_id` and `ref_id`.
Each published question keeps its own record. Every agreement links all
endorsing speakers. The reader must have access to every source.

The server reconstructs shared evidence from committed publications in a
single read transaction, checks the stored projection where available and
excludes private turns. Unknown readers, debates and uncommitted rounds
return 404. Inconsistent evidence returns 409. Valid sessions without
visible shared records return an empty list in `records`.

The [question view](../architecture/multi-agent.md#how-do-i-follow-one-question)
returns `reader_id`, `through_round`, `questions` and `disagreements`. Each question includes
`ref` (`message_id`, `ref_id`), `sender_id`, `round_id`, `addressed_to`, `text`,
`status` and `responses`. Each response identifies its `message_id`, `sender_id`,
`round_id` and public `act` (null when dialogue acts were disabled).
Both publications must be visible to the reader. The server derives `status`
from this response list. An empty list yields `unanswered`. Any
`answer_question` yields `answered`. All other nonempty lists yield
`responded`, including a reply with a null act. This field measures explicit
response coverage only. Historical questions without an address still appear
in shared memory and are omitted from `/questions`.

Each question also carries [discussion evidence](../architecture/multi-agent.md#when-is-a-question-resolved).

- `resolution` is `open`, `disputed` or `resolved`. Only the original questioner can accept an explicit answer.
- `clarifies` contains the parent question's `message_id` and `ref_id` or is null.
- `reviews` lists the questioner's reactions in round order. Each entry contains the review's `message_id`, `round_id`, the targeted `answer_id`, its local `focus_ref` and the `act` (`accept_answer`, `object` or `agree`).

Each entry in `disagreements` groups active objections under a `focus`
(`message_id`, `ref_id`) and lists their `objection_ids`. The boolean
`persistent` marks groups with objections in at least two distinct rounds.
These groups can also concern claims outside question threads.

Unknown readers, sessions and uncommitted rounds return 404. Invalid
publication links return 409.

The [Agent Inspector](user-guide.md#agent-inspector) follows the public
`target_message_id` and `target_refs` in the session detail response.
Only the confirmed `/diagnostics` request can return `target_selection`
with `target_message_id` and `reason` for the requested speaker and round.
The field is absent for openings and older turns that saved no choice.
The server checks the original inbox, peer reading and publication together.
Conflicting records return 409 without the reason. The reasons for peer
reading, dialogue acts and belief changes remain excluded.

The [private view](user-guide.md#private-memory) reads a single SQLite
snapshot. Its response contains `owner_id`, `through_round` and `records`.
Each record identifies its `kind`, `subject_id`, save round (`round_id`) and
public focus (`source_message`, `source_ref`). A `belief` includes `role` and
`claim`. A `peer_reading` includes `thesis`, `qualifications` and `uncertainty`.
Reasons, raw memory text and retrieval decisions stay private. Earlier checkpoint
formats reconstruct records from saved turns without writing to the database.

The endpoint returns an empty list of records for a valid contribution with
no active beliefs or readings. Disabled access or refused confirmation returns
403. Unknown sessions, speakers and uncommitted rounds return 404. A mismatch
between stored memory and the selected speaker's committed history returns 409.

The [evolution view](user-guide.md#memory-evolution) uses `/beliefs`. The
response is an ordered list of opening commitments and explicit decisions
through the selected round. Each row contains a stable opening `id`, `role`,
`round_id`, `operation`, one-based `version`, `claim`, `active`, `source_message`
and `source_ref`. Subsequent decisions include `previous`, `trigger_message`
and `trigger_ref`. A `retain` reuses the current version and source. A `retract`
keeps the former claim inactive and adds the public `withdrawal` text. Other
changes publish the revised claim. Private reasons are excluded.

The server verifies the same committed prefix as the private view before
returning any entries. Access and error codes follow that endpoint. A session
without belief tracking returns 404. Tracking with no eligible claims returns
an empty list.

The [retrieval trace](user-guide.md#retrieval-trace) returns `agent_id`,
`round_id` and `status`. A turn with no stored trace returns `missing` with
no inferred candidates. A `recorded` trace includes `scripted`, `recall_ran`,
the effective memory settings, `memory_chars` and `candidates`. Older
records may identify a scripted session that packed memory locally.

Each candidate has a `kind`, `recorded_round`, display `text`, public `sources`,
`outcome` and `chars`. Ranked history also has a one-based `rank`, `match`
(`focus`, `message` or `topic`), `focus_overlap` and `question_overlap`.
Outcomes are `included`, `revision`, `window`, `no_match`, `duplicate`, `top_k`
or `budget`. Only included items and items that exceeded the remaining
budget have a nonzero character cost. Only included items contribute to
`memory_chars`. Peer readings expose just the thesis in this view.

The trace is saved with the private turn. The server checks the recorded
IDs against the speaker's visible records through the **previous** round
and the totals against the saved budget and turn metrics. It never re-ranks
history. Access and error codes follow the private memory endpoint.

Generation requires both `--allow-live` on the server and the JSON boolean
`"live": true` on each launch or resume request. A missing, false or non-boolean
value returns 422. A server without permission rejects valid launch requests
with 403. Resume may repeat an incomplete round and
incur new charges. Run only one writer per debate across the CLI and server.

### SSE client contract

Use `EventSource.onmessage` and parse `event.data` as JSON. Refresh the snapshot
on `round.committed`. Close the client on `debate.completed`, `debate.failed` or
`stream.failed`. Reconnecting with `Last-Event-ID: <run_id>:<sequence>` returns
only later events. The last terminal cursor returns HTTP 204. Idle connections
receive heartbeat comments every 15 seconds.

A single process retains the latest 512 events for up to 32 sessions and runs
up to four debates at a time. On `stream.reset`, refresh the SQLite snapshot.
For `expired_cursor` with `active: true`, keep listening from the new cursor.
Otherwise close the stream and open a fresh subscription if the snapshot shows
an active worker. Restarting the server clears telemetry. Use the resume endpoint
only when the debate itself needs to continue.
