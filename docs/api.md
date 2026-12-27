# Runtime events and local API

[Symposion](../README.md) · [Documentation](README.md)

Use a Python callback inside a runner or subscribe to [server-sent events](#sse-client-contract) from another process.

## Runtime events

Run a three-round scripted debate offline. The example writes one JSON event
per line to stdout and sends console traces to stderr.

```bash
PYTHONPATH=src python3 examples/runtime_events.py
```

Pass `on_event=callback` to any topology runner to receive a frozen
[RuntimeEvent](../src/symposion/mas/events.py). Use `event.to_dict()` for JSON.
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

Install the optional dependencies and start a single loopback server.

```bash
uv pip install -e '.[ui]'
symposion serve --port 8000
```

Open [API docs](http://127.0.0.1:8000/docs) or run this offline example in
another terminal. Use a new name for each run.

```bash
base=http://127.0.0.1:8000
events=$(curl -fsS "$base/api/debates" -H 'Content-Type: application/json' \
  -d '{"name":"pain-demo-01","topology":"hybrid"}' \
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
| `GET /api/workspace` | Read available speakers, providers, scripted question and server permissions. |
| `GET /api/debates` | List sessions. `active` indicates a worker on this server. A stored `running` session with no worker may have been interrupted. |
| `POST /api/debates` | Create a named session and start execution. HTTP 202 includes `debate_id` and `events_url`. |
| `GET /api/debates/{id}` | Read a committed snapshot with speaker answers, routing information and per-round metrics. Private readings, revisions and prompts are excluded. |
| `GET /api/debates/{id}/rounds/{round}/agents/{agent}` | Read committed tool names and verified cited passages. |
| `POST /api/debates/{id}/rounds/{round}/agents/{agent}/diagnostics` | Requires `--allow-diagnostics` and JSON `{"confirm":true}` for this contribution. |
| `POST /api/debates/{id}/rounds/{round}/agents/{agent}/beliefs` | Requires `--allow-diagnostics` and a separate `{"confirm":true}` to return that speaker's committed history through this round. |
| `POST /api/debates/{id}/rounds/{round}/agents/{agent}/memory` | Requires `--allow-diagnostics` and a separate `{"confirm":true}` for one speaker's active beliefs and peer readings through a committed round. |
| `GET /api/debates/{id}/events` | Subscribe to JSON messages over SSE. Disconnecting does not cancel the worker. |
| `POST /api/debates/{id}/resume` | Send `{}` for an interrupted scripted session. Active or completed runs return 409. |

On creation, `memory` accepts `full` (default), `window` or `recall`. Both windowed
modes accept `window_size` (default 1). Only `recall` accepts `memory_top_k`
(default 3) and `max_memory_chars` (default 2048). All three limits are positive
integers. Resume reuses the saved [memory settings](cli-reference.md#debate-memory)
and rejects overrides. Creation, resume, list and detail responses expose only
the configured `memory` mode for this feature. Sessions predating the setting
report `full`. An unrecognized stored mode displays as null. Limits and recalled
records stay out of the public responses and event stream.

The [Memory Inspector](user-guide.md#memory-inspector) reads a single SQLite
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

Offline runs use the built-in question and excerpts. To enable paid requests,
start with `symposion serve --allow-live` and explicitly send `"live": true` on
creation or resume. Configure credentials and import the corpora as for the CLI.
Custom questions require live mode. Resume may repeat an incomplete round and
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
