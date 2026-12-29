"""Shared scripted and live topology dispatch for CLI and web sessions."""

from dataclasses import replace

from symposion.agent.actions import Answer, Read, Search, StructuredAnswer
from symposion.domain.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE, MILL_PROFILE
from symposion.domain.argument import (
    Argument, ArgumentBasis, ArgumentNode, Inference, NodeRole,
)
from symposion.mas.centralized import run_centralized
from symposion.mas.context_budget import budget_from_config
from symposion.mas.hybrid import run_hybrid
from symposion.mas.decentralized import run_decentralized
from symposion.mas.messages import MessageKind, allowed_target_refs
from symposion.mas.independent import run_independent, run_self_critique
from symposion.mas.termination import TerminationPolicy
from symposion.paths import PACKAGE, ROOT


PROFILES = {p.agent_id: p for p in (EPICTETUS_PROFILE, EPICURUS_PROFILE, MILL_PROFILE)}
QUESTION = "Can a perfectly virtuous person be happy despite lifelong suffering?"


def corpus_path(key, live):
    if not live:
        return PACKAGE / "data" / key
    root = ROOT / "data/processed"
    return root / key if key == "mill" else root / "classics" / key


def demo(state):
    """Exercise real retrieval without simulating a model's philosophical judgment."""
    if not state.searches:
        return Search("pain")
    if not state.observations:
        hits = state.searches[0].results
        if not hits:
            raise ValueError("The scripted demo requires a passage matching 'pain'")
        return Read(hits[0].id)
    passage = state.observations[0]
    return Answer("", f"Scripted retrieval preview: {passage.text}", "", (passage.passage_id,))


def exchange_demo(kind, inbox):
    def decide(state):
        action = demo(state)
        if not isinstance(action, Answer) or kind == MessageKind.OPENING:
            return action
        target = inbox[-1]
        if kind == MessageKind.OBJECTION:
            text = f"Scripted objection to {target.id}: Does the cited passage cover lifelong pain?"
        else:
            text = f"Scripted reply to {target.id}: I limit my claim to the situation in the passage."
        return replace(action, interpretation=text, application=state.observations[0].text)
    return decide


def structured_exchange_demo(kind, inbox, *, focus=None):
    def decide(state):
        action = demo(state)
        if not isinstance(action, Answer):
            return action
        passage = state.observations[0]
        key = passage.passage_id
        target = inbox[-1] if inbox else None
        if target is not None:
            eligible = allowed_target_refs(target.argument)
            ref = "p1" if "p1" in eligible else min(eligible)
            refs = (ref,)
        else:
            refs = ()
        if focus:
            refs = (focus,)
        if kind is MessageKind.OPENING:
            thesis = f"Scripted thesis grounded in {key}."
        elif kind is MessageKind.RESPONSE:
            thesis = "Scripted clarification: the scope of pain needs to be specified."
        elif kind is MessageKind.OBJECTION:
            thesis = f"Scripted objection to {target.id}: the cited passage does not cover lifelong pain."
        else:
            thesis = f"Scripted reply to {target.id}: I limit the claim to the situation in the passage."
        argument = Argument(
            nodes=(
                ArgumentNode("t1", NodeRole.THESIS, ArgumentBasis.INTERPRETATION, thesis),
                ArgumentNode("p1", NodeRole.PREMISE, ArgumentBasis.TEXTUAL,
                             f"Passage {key} says: {passage.text}", (key,)),
                ArgumentNode("q1", NodeRole.QUESTION, ArgumentBasis.INTERPRETATION,
                             "Does pain mean continuous pain?" if kind is MessageKind.RESPONSE
                             else "Which part of the argument should the next turn address?"),
            ),
            inferences=(
                Inference("i1", ("p1",), "t1",
                          "The cited passage provides the stated textual support."),
            ),
        )
        # Both scripted speakers endorse the clarification in their first direct response.
        # Repeating the same wording in a later round carries no fresh endorsement.
        endorse = kind is MessageKind.RESPONSE and target is not None and target.round_id == 1
        return StructuredAnswer("", "", "", argument.passage_ids, argument, refs,
                                endorsed_refs=("t1",) if endorse else ())
    return decide


def execute_debate(question, participants, client, topology, config, *, checkpoint=None,
                   resume=False, trace=False, on_event=None):
    """Use the same options as a named debate. Return the selected runner's result."""
    common = dict(trace=trace, checkpoint=checkpoint, resume=resume, on_event=on_event,
                  context_budget=budget_from_config(config))
    args = (question, participants, client)
    live = config["live"]
    if topology == "decentralized":
        preview = structured_exchange_demo if config["structured_arguments"] else exchange_demo
        limits = {k: config[k] for k in ("min_rounds", "max_rounds") if config[k] is not None}
        return run_decentralized(
            *args, **common, script_factory=None if live else preview,
            structured=config["structured_arguments"], matched_rounds=config["matched_rounds"],
            peer_understanding=config["peer_understanding"], dialogue_acts=config["dialogue_acts"],
            belief_revision=config["belief_revision"],
            termination=TerminationPolicy(**limits) if config["dynamic_termination"] else None)
    if topology == "independent":
        if not config["matched_rounds"]:
            return run_independent(*args, **common, script=None if live else demo)

        def private_preview(context):
            kind = MessageKind.OPENING if context.round_id == 1 else MessageKind.RESPONSE
            return structured_exchange_demo(kind, ())

        openings, replies = run_self_critique(
            *args, **common, script_for=None if live else private_preview)
        return openings, None, replies

    def preview_task(task):
        kind = MessageKind.OPENING if task is None else MessageKind.RESPONSE
        focus = task.source_node if topology == "hybrid" and task else None
        return structured_exchange_demo(kind, (), focus=focus)

    run = {"centralized": run_centralized, "hybrid": run_hybrid}[topology]
    return run(*args, **common, script_factory=None if live else preview_task)
