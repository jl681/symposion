"""Versioned, metadata-only events for one local debate execution."""

import logging
from collections.abc import Callable
from dataclasses import asdict, dataclass
from time import monotonic
from typing import Literal
from uuid import uuid4

from symposion.mas.deliberation.beliefs import Operation


EventName = Literal[
    "debate.started", "debate.resumed", "debate.completed", "debate.failed",
    "round.started", "round.committed", "round.failed",
    "agent.started", "agent.completed", "agent.failed",
    "tool.started", "tool.completed", "tool.failed", "decision.rejected", "answer.retry",
    "peer_reading.completed", "dialogue_act.selected", "belief.revised",
    "chair.started", "chair.completed", "chair.failed", "message.published",
    "assessment.started", "assessment.completed", "assessment.failed",
]


@dataclass(frozen=True)
class RuntimeEvent:
    """Sequence and elapsed time restart with each run, including resume."""

    debate_id: str
    run_id: str
    topology: str
    sequence: int
    elapsed_ms: float
    event: EventName
    round_id: int | None = None
    stage: str | None = None
    agent_id: str | None = None
    tool: str | None = None
    step: int | None = None
    message_id: str | None = None
    recipient_ids: tuple[str, ...] = ()
    target_message_id: str | None = None
    code: str | None = None
    llm_calls: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    schema_version: int = 1
    reason: str | None = None

    def to_dict(self):
        return {k: v for k, v in asdict(self).items() if v is not None and v != ()}


EventSink = Callable[[RuntimeEvent], None]


class RuntimeEvents:
    """One synchronous observer. A broken consumer must never abort a commit."""

    def __init__(self, debate_id, topology, sink: EventSink | None):
        self.debate_id = debate_id
        self.topology = topology
        self.run_id = uuid4().hex
        self.sink = sink
        self.sequence = 0
        self.start = monotonic()
        self.round_id = None

    def emit(self, name: EventName, **fields):
        if self.sink is None:
            return
        self.sequence += 1
        event = RuntimeEvent(self.debate_id, self.run_id, self.topology, self.sequence,
                             round((monotonic() - self.start) * 1000, 3), name,
                             round_id=self.round_id, **fields)
        try:
            self.sink(event)
        except Exception:
            self.sink = None
            logging.getLogger(__name__).warning("Detached failed debate event observer")

    def finish(self, success, code=None):
        self.emit("debate.completed" if success else "debate.failed", code=code)

    def committed(self, batch, assignments, final):
        """Expose references only. Content access belongs to the session reader."""
        if self.sink is None:
            return
        self.emit("round.committed", stage=batch.contexts[0].stage)
        for message in (*assignments, *batch.messages):
            if message is not None:
                target = (message.payload.source_message if message.sender_id == "chair"
                          else message.target_message_id)
                self.emit("message.published", stage=message.kind.value,
                          agent_id=message.sender_id, message_id=message.id,
                          recipient_ids=message.recipient_ids, target_message_id=target)
        for result in batch.results:
            revision = result.revision
            if (batch.beliefs_after is not None and revision and revision.operation
                    and revision.operation != Operation.RETAIN):
                self.emit("belief.revised", agent_id=result.agent_id)
        if final:
            self.finish(True, batch.termination.stop_reason if batch.termination else None)
