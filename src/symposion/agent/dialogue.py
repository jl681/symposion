"""Run a philosophical dialogue turn with search, selective reading and citations."""

import json
import re
from dataclasses import asdict
from pathlib import Path

from symposion.agent.actions import (
    Answer, AnswerFromMemory, Read, Search, StructuredAnswer,
)
from symposion.agent.intent import TaskIntent, check_goal
from symposion.agent.policy import ConflictingCalls, InvalidAnswer, parse_action
from symposion.domain.profile import MILL_PROFILE
from symposion.agent.recovery import TurnRecovery, correction_request
from symposion.agent.runtime import run
from symposion.agent.state import State
from symposion.agent.tool_registry import ToolRegistry, tools_for, validate_citations
from symposion.domain.turn import Turn
from symposion.agent.turn_request import (
    DEBATE_INTENT, STEPS, build_request, response_policy, uses_structured_answer,
)
from symposion.knowledge.corpus import Corpus, DATA
from symposion.models.client import ModelClient, add_model_options
from symposion.paths import ROOT

QUESTION = "Can we justify suppressing an opinion because we are sure it is false?"
PASSAGE_ID = re.compile(r"(?<![a-zA-Z0-9_])[a-z][a-z0-9_]*_(?:s|p)\d+(?:_[a-z0-9]+)*(?![a-zA-Z0-9_])")


def demo(state: State):
    """Scripted decisions using actual search results from the bundled corpus."""
    if not state.searches:
        return Search("opinion")
    if not state.observations:
        return Read(state.searches[0].results[0].id)
    if len(state.searches) == 1:
        return Search("infallible")
    if len(state.observations) == 1:
        return Read(state.searches[1].results[0].id)
    return Answer(
        "Who gets to decide whether the opinion is false?",
        "Mill distinguishes the risk of error from the harm of silencing even a false opinion.",
        "Confidence alone cannot justify suppression. The decision makers may be wrong.",
        tuple(sorted(state.read_ids)),
    )


def add_dialogue_options(parser):
    add_model_options(parser)
    parser.add_argument("--directory", type=Path, help="Corpus directory")
    parser.add_argument("--live", action="store_true", help="Use the configured model API")
    parser.add_argument("--trace", action="store_true", help="Show context and tool schemas")


def configure(parser):
    parser.add_argument("question", nargs="?", default=QUESTION)
    add_dialogue_options(parser)


def setup(args):
    parser = args.parser
    try:
        client = ModelClient.configure(args.provider, args.model, live=args.live)
    except ValueError as exc:
        parser.error(str(exc))
    full = ROOT / "data/processed/mill"
    if args.directory is None:
        args.directory = full if args.live and full.is_dir() else DATA
    if not args.live and args.directory != DATA:
        parser.error("The scripted demo requires the bundled samples. Use --live for custom corpora.")
    try:
        return client, Corpus(args.directory)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


def _validate_answer(action, state, *, debate_turn, policy, reading, revision):
    if isinstance(action, StructuredAnswer):
        try:
            action.argument.validate_citations(state.read_ids)
        except ValueError as exc:
            raise InvalidAnswer(str(exc)) from exc
        prose = action.argument.render()
    elif debate_turn:
        validate_citations(state, action.citations)
        prose = " ".join((action.interpretation, action.application, action.clarification))
    else:
        return
    if set(PASSAGE_ID.findall(prose)).difference(action.citations):
        raise InvalidAnswer("Inline passage IDs must also appear in citations")
    if isinstance(action, StructuredAnswer):
        if policy:
            policy.validate(action, reading, revision)
        elif action.target_refs:
            raise InvalidAnswer("An opening cannot target another message")
    elif policy and policy.peers and not action.clarification:
        raise InvalidAnswer("Include a focused question in clarification and explain "
                            "your argument in interpretation, beyond a heading")


def _model_decision(client, request, state, registry, recovery, *, agentic, trace, debate_turn,
                    policy, reading, revision, on_correction):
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
                                 reading=reading, revision=revision)
            return action, request
        except InvalidAnswer as exc:
            if correcting or not agentic:
                raise
            request, registry = correction_request(
                request, exc, state, registry, debate_turn=debate_turn, policy=policy,
                reading=reading, revision=revision, on_correction=on_correction)
            correcting = True
            if trace:
                print(json.dumps(client.prepare(request), ensure_ascii=False, indent=2))
        except ConflictingCalls:
            if correcting or not agentic or not recovery.retry_conflict(request):
                raise


def execute_turn(question, corpus, client, history=(), *, memories=(), trace=False, script=None,
                 agentic=False, recall=None, on_decision=None, on_correction=None,
                 registry=None, profile=MILL_PROFILE, on_rejection=None, task_intent: TaskIntent | None = None,
                 on_goal_check=None, inbox=(), agent_context=None,
                 reading=None, decision=None, revision=None):
    """Rebuild the current request after each action with fixed prior turns."""

    if registry is None:
        registry = tools_for(profile)
    recovery = TurnRecovery(on_rejection)
    policy = response_policy(agent_context, inbox)
    debate_turn = bool(agent_context or inbox) or task_intent == DEBATE_INTENT
    structured = uses_structured_answer(registry)

    def decide(state):
        request = build_request(state, client.model, history, memories=memories,
                                profile=profile, agentic=agentic, can_recall=recall is not None,
                                registry=registry, inbox=inbox, agent_context=agent_context,
                                reading=reading, decision=decision, revision=revision)
        if script is None:
            action, request = _model_decision(
                client, request, state, registry, recovery, agentic=agentic, trace=trace,
                debate_turn=debate_turn, policy=policy, reading=reading, revision=revision,
                on_correction=on_correction)
        else:
            if trace:
                print(json.dumps(client.prepare(request), ensure_ascii=False, indent=2))
            action = script(state)
        names = [t["function"]["name"] for t in request["tools"]]
        if on_decision is not None:
            on_decision(action)
        label = type(action).__name__ if isinstance(action, (Answer, AnswerFromMemory)) else action
        print(f"Step {state.step} {names} -> {label}")
        return action

    fixed_ids = agent_context.fixed_passage_ids if agent_context else ()
    if fixed_ids:
        if not (structured and agentic):
            raise ValueError("Fixed evidence requires a structured agentic turn")
        registry = ToolRegistry([registry.named("answer")])
    final, answer = run(question, decide, corpus, max_steps=1 if fixed_ids else STEPS,
                        fixed_passage_ids=fixed_ids, agentic=agentic, recall=recall,
                        registry=registry, on_rejection=recovery.rejected if agentic and script is None else None,
                        task_intent=task_intent)
    if task_intent is not None and on_goal_check is not None:
        on_goal_check(check_goal(final, answer, has_history=bool(history)))
    return Turn(question, answer)


def main(args):
    if not args.live and args.question != QUESTION:
        args.parser.error("Custom questions require --live")
    client, corpus = setup(args)
    print(f"Live {client.provider}/{client.model} | {args.directory}" if args.live else "Offline scripted demo", args.question, sep=" | ")
    try:
        turn = execute_turn(args.question, corpus, client, trace=args.trace,
                            script=None if args.live else demo)
    except (RuntimeError, ValueError, OSError) as exc:
        args.parser.exit(1, f"Stopped: {exc}\n")
    print(json.dumps(asdict(turn.answer), ensure_ascii=False, indent=2))
