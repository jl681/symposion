"""Run a philosophical dialogue turn with search, selective reading and citations."""

import json

from symposion.agent.actions import (
    ActionBatch, Answer, StructuredAnswer,
)
from symposion.agent.intent import TaskIntent, check_goal
from symposion.agent.policy import ConflictingCalls, parse_action
from symposion.domain.profile import MILL_PROFILE
from symposion.agent.recovery import TurnRecovery, correction_request
from symposion.agent.runtime import run
from symposion.agent.tools import InvalidAnswer, ToolRegistry, tools_for, uses_structured_answer
from symposion.agent.tools.answer import validate_debate_answer
from symposion.agent.tools.structured_answer import validate_structured_answer
from symposion.domain.turn import Turn
from symposion.agent.turn_request import (
    DEBATE_INTENT, DIALOGUE_INTENT, STEPS, build_request, response_policy, response_tools,
)


def _validate_answer(action, state, *, debate_turn, policy, reading, revision, decision):
    if isinstance(action, StructuredAnswer):
        validate_structured_answer(state, action)
        if policy:
            policy.validate(action, reading, revision, decision=decision)
        elif action.target_refs:
            raise InvalidAnswer("An opening cannot target another message")
    elif debate_turn:
        validate_debate_answer(state, action)
        if policy and policy.peers and not action.clarification:
            raise InvalidAnswer("Include a focused question in clarification and explain "
                                "your argument in interpretation, beyond a heading")


def _model_decision(client, request, state, registry, recovery, *, agentic, trace, debate_turn,
                    policy, reading, revision, decision, on_correction):
    answer_only = recovery.apply_rejection(request, state, debate_turn)
    correcting = False
    if trace:
        print(json.dumps(client.prepare(request), ensure_ascii=False, indent=2))
    while True:
        response = client.complete(request)
        if trace and response.get("usage"):
            print("Token usage:", json.dumps(response["usage"]))
        try:
            action = parse_action(response, retrieval=True, trace=trace, agentic=agentic, registry=registry)
            if (correcting or answer_only) and not isinstance(action, Answer):
                raise InvalidAnswer("Expected only answer during correction")
            if isinstance(action, Answer):
                _validate_answer(action, state, debate_turn=debate_turn, policy=policy,
                                 reading=reading, revision=revision, decision=decision)
            return action, request
        except InvalidAnswer as exc:
            if correcting or not agentic:
                raise
            request, registry = correction_request(
                request, exc, state, registry, debate_turn=debate_turn, policy=policy,
                reading=reading, revision=revision, decision=decision, on_correction=on_correction)
            correcting = True
            if trace:
                print(json.dumps(client.prepare(request), ensure_ascii=False, indent=2))
        except ConflictingCalls:
            if correcting or not agentic or not recovery.retry_conflict(request):
                raise


def execute_turn(question, corpus, client, history=(), *, trace=False,
                 agentic=False, on_decision=None, on_correction=None,
                 registry=None, profile=MILL_PROFILE, on_rejection=None, task_intent: TaskIntent | None = None,
                 on_goal_check=None, inbox=(), agent_context=None,
                 reading=None, decision=None, revision=None):
    """Rebuild the current request after each action with fixed prior turns."""

    if registry is None:
        registry = tools_for(profile)
    recovery = TurnRecovery(on_rejection)
    policy = response_policy(agent_context, inbox)
    registry, compact = response_tools(registry, policy, reading, decision, revision)
    if compact:
        if not agentic or agent_context.fixed_passage_ids:
            raise ValueError("Dialogue replies use only the selected exchange")
        task_intent = DIALOGUE_INTENT
    debate_turn = bool(agent_context or inbox) or task_intent == DEBATE_INTENT
    structured = uses_structured_answer(registry)

    def decide(state):
        request = build_request(state, client.model, history,
                                profile=profile, agentic=agentic,
                                registry=registry, inbox=inbox, agent_context=agent_context,
                                reading=reading, decision=decision, revision=revision)
        action, request = _model_decision(
            client, request, state, registry, recovery, agentic=agentic, trace=trace,
            debate_turn=debate_turn, policy=policy, reading=reading, revision=revision, decision=decision,
            on_correction=on_correction)
        names = [t["function"]["name"] for t in request["tools"]]
        if on_decision is not None:
            on_decision(action)
        terminal = not isinstance(action, ActionBatch) and registry.for_action(action).terminal
        label = type(action).__name__ if terminal else action
        print(f"Step {state.step} {names} -> {label}")
        return action

    fixed_ids = agent_context.fixed_passage_ids if agent_context else ()
    if fixed_ids:
        if not (structured and agentic):
            raise ValueError("Fixed evidence requires a structured agentic turn")
        registry = ToolRegistry([registry.named("answer")])
    final, answer = run(question, decide, corpus, max_steps=1 if fixed_ids or compact else STEPS,
                        fixed_passage_ids=fixed_ids, agentic=agentic,
                        registry=registry, on_rejection=recovery.rejected if agentic else None,
                        task_intent=task_intent)
    if task_intent is not None and on_goal_check is not None:
        on_goal_check(check_goal(final, answer, has_history=bool(history)))
    return Turn(question, answer)
