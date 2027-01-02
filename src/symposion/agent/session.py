"""Keep one speaker's completed turns and select a window for each request."""

import json
import sys
from dataclasses import asdict, dataclass, field
from time import monotonic

from symposion.agent.dialogue import execute_turn
from symposion.agent.history import select_history
from symposion.agent.intent import TaskIntent
from symposion.agent.tools import ToolRegistry, tools_for
from symposion.domain.profile import AgentProfile, MILL_PROFILE
from symposion.domain.turn import Answer, Turn
from symposion.instrumentation import Meter


@dataclass
class Session:
    turns: list[Turn] = field(default_factory=list)
    window_size: int | None = None
    agentic: bool = False
    registry: ToolRegistry | None = field(default=None, repr=False)
    profile: AgentProfile = MILL_PROFILE

    def __post_init__(self):
        if self.registry is None:
            self.registry = tools_for(self.profile)

    def reset(self):
        self.turns.clear()

    def ask(self, question, corpus, client, *, trace=False, metrics=False,
            task_intent: TaskIntent | None = None, inbox=(), agent_context=None,
            on_correction=None, reading=None, decision=None, revision=None):
        options = dict(trace=trace, task_intent=task_intent, inbox=inbox,
                       agent_context=agent_context, decision=decision, revision=revision,
                       reading=reading, on_correction=on_correction)
        if not metrics:
            turn = self.prepare_turn(question, corpus, client, **options)
            return self.commit_turn(turn)
        answer = Meter(client, agent_id=self.profile.agent_id, stage="answer")
        start = monotonic()
        rejected = []
        goal = {} if task_intent is None else {"task_intent": asdict(task_intent)}

        def report_goal(check):
            goal["goal_check"] = asdict(check)

        try:
            turn = self.prepare_turn(question, corpus, answer,
                                     on_rejection=lambda event: rejected.append(event["code"]),
                                     on_goal_check=report_goal, **options)
            return self.commit_turn(turn)
        finally:
            print(json.dumps(dict(turn_ms=round((monotonic() - start) * 1000, 2),
                                  answer=answer.report(), rejected_actions=rejected, **goal)),
                  file=sys.stderr)

    def prepare_turn(self, question, corpus, client, *, trace=False,
                     on_rejection=None, task_intent=None, on_goal_check=None, inbox=(), agent_context=None,
                     on_correction=None, correction_metrics=None, reading=None, decision=None, revision=None) -> Turn:
        """Generate a candidate from committed history without mutating the session."""
        if agent_context is not None:
            agent_context.check(question, self.profile.agent_id)
            if inbox:
                raise ValueError("Supply the inbox through AgentContext only")
        if task_intent is not None and not self.agentic:
            raise ValueError("Task intent requires an agentic session")
        window_size = self.window_size
        if agent_context is not None:
            window_size = agent_context.history_window(window_size)
        history = select_history(self.turns, window_size, trace=trace)
        return execute_turn(
            question, corpus, client, history, profile=self.profile, agentic=self.agentic,
            registry=self.registry, on_rejection=on_rejection, task_intent=task_intent,
            on_goal_check=on_goal_check, inbox=inbox, agent_context=agent_context,
            decision=decision, revision=revision, reading=reading, on_correction=on_correction,
            correction_metrics=correction_metrics, trace=trace)

    def commit_turn(self, turn: Turn) -> Answer:
        """Append the accepted turn to this speaker's in-memory history only."""
        self.turns.append(turn)
        return turn.answer
