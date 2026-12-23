"""Run philosophical debates on a common question."""

import json
import sys
from dataclasses import asdict, replace
from pathlib import Path

from symposion.agent.actions import Answer, Read, Search, StructuredAnswer
from symposion.agent.display import display
from symposion.agent.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE, MILL_PROFILE
from symposion.knowledge.corpus import Corpus
from symposion.mas.argument import (
    ARGUMENT_SCHEMA_VERSION, Argument, ArgumentBasis, ArgumentNode, Inference, NodeRole,
)
from symposion.mas.termination import TerminationPolicy
from symposion.mas.centralized import CHALLENGES, run_centralized
from symposion.mas.hybrid import run_hybrid
from symposion.mas.decentralized import run_decentralized
from symposion.mas.messages import MessageKind, allowed_target_refs
from symposion.mas.independent import run_independent, run_self_critique
from symposion.mas.runtime import Participant
from symposion.models.client import ModelClient, add_model_options
from symposion.paths import PACKAGE, ROOT


PROFILES = {p.agent_id: p for p in (EPICTETUS_PROFILE, EPICURUS_PROFILE, MILL_PROFILE)}
QUESTION = "Can a perfectly virtuous person be happy despite lifelong suffering?"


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
        return StructuredAnswer("", "", "", argument.passage_ids, argument, refs)
    return decide


def two_round_debate(args, participants, client):
    hybrid = args.topology == "hybrid"

    def preview(task):
        return structured_exchange_demo(MessageKind.OPENING if task is None else MessageKind.RESPONSE,
                                        (), focus=task.source_node if hybrid and task else None)

    if args.topology == "independent":
        def private_preview(context):
            kind = MessageKind.OPENING if context.round_id == 1 else MessageKind.RESPONSE
            return structured_exchange_demo(kind, ())

        plan = None
        openings, replies = run_self_critique(
            args.question, participants, client, trace=args.trace,
            script_for=None if args.live else private_preview)
    else:
        run = run_hybrid if hybrid else run_centralized
        openings, plan, replies = run(
            args.question, participants, client, trace=args.trace,
            script_factory=None if args.live else preview)
    rows = []
    for round_id, results in enumerate((openings, replies), 1):
        if round_id == 2 and plan:
            print("Chair |", plan.error or plan.reason)
            for task in plan.assignments:
                print(f"{task.recipient} ← {task.source_message}/{task.source_node} | "
                      f"{CHALLENGES[task.challenge]} {task.excerpt}")
            if args.metrics:
                print(json.dumps(plan.metrics), file=sys.stderr)
            rows.append(dict(stage="assignment", chair=plan.transcript()))
            if hybrid:
                rows[-1]["assignment_ids"] = {m.payload.recipient: m.id for m in plan.messages}
        for result in results:
            stage = result.metrics["stage"]
            print(f"Round {round_id} | {stage} | {result.agent_id}")
            rows.append(dict(stage=stage, id=f"{round_id}-{result.agent_id}",
                             round_id=round_id, result=asdict(result)))
            if hybrid:
                rows[-1]["inbox_ids"] = []
                if round_id == 2:
                    task = next(m for m in plan.messages if result.agent_id in m.recipient_ids)
                    rows[-1]["inbox_ids"] = sorted([task.id, task.payload.source_message])
                    rows[-1]["target_message_id"] = task.payload.source_message
            if args.metrics:
                print(json.dumps(result.metrics), file=sys.stderr)
            if result.error:
                print(result.error, file=sys.stderr)
            else:
                display(result.answer, PROFILES[result.agent_id])
    if args.transcript:
        args.transcript.parent.mkdir(parents=True, exist_ok=True)
        with args.transcript.open("x", encoding="utf-8") as stream:
            for row in rows:
                if args.matched_rounds:
                    row["matched_rounds"] = True
                    if args.topology == "independent":
                        row["inbox_ids"] = []
                row.update(question=args.question, topology=args.topology, live=args.live,
                           provider=args.provider, argument_schema_version=ARGUMENT_SCHEMA_VERSION)
                print(json.dumps(row, ensure_ascii=False), file=stream)
    if not replies or (plan and plan.error) or any(r.error for r in replies):
        raise SystemExit(1)


def configure(parser):
    add_model_options(parser)
    parser.add_argument("question", nargs="?", default=QUESTION)
    parser.add_argument("--agents", nargs="+", choices=PROFILES, default=["epictetus", "epicurus"])
    parser.add_argument("--topology", choices=["independent", "decentralized", "centralized", "hybrid"], default="independent")
    parser.add_argument("--matched-rounds", action="store_true",
                        help="Use two structured turns per speaker, with private self-critique for independent")
    parser.add_argument("--dynamic-termination", action="store_true",
                        help="Assess progress after completed dialogue rounds")
    parser.add_argument("--min-rounds", type=int, help="First eligible round including opening (default 2)")
    parser.add_argument("--max-rounds", type=int, help="Hard limit including opening (default 5)")
    parser.add_argument("--belief-revision", action="store_true",
                        help="Track private debate commitments before selecting dialogue acts")
    parser.add_argument("--dialogue-acts", action="store_true",
                        help="Select a dialogue act after each private peer reading")
    parser.add_argument("--peer-understanding", action="store_true",
                        help="Read one peer argument privately before each structured response")
    parser.add_argument("--structured-arguments", action="store_true",
                        help="Use typed argument graphs instead of flat message text in decentralized exchange")
    parser.add_argument("--transcript", type=Path, help="Save a new debate JSONL transcript")
    parser.add_argument("--directory", type=Path, help="Corpus root with one directory per agent ID")
    parser.add_argument("--metrics", action="store_true", help="Write per-agent metrics to stderr")
    parser.add_argument("--trace", action="store_true", help="Show model requests and tool schemas")
    parser.add_argument("--live", action="store_true", help="Generate openings using the model API")


def main(args):
    if args.matched_rounds:
        if len(args.agents) != 2 or args.peer_understanding or args.dynamic_termination:
            args.parser.error("--matched-rounds requires two speakers and fixed stages without peer reading")
        args.structured_arguments = True
    termination = None
    if args.dynamic_termination:
        if not args.dialogue_acts:
            args.parser.error("--dynamic-termination requires --dialogue-acts")
        limits = {k: getattr(args, k) for k in ("min_rounds", "max_rounds") if getattr(args, k) is not None}
        try:
            termination = TerminationPolicy(**limits)
        except ValueError as exc:
            args.parser.error(str(exc))
    elif args.min_rounds is not None or args.max_rounds is not None:
        args.parser.error("Round limits require --dynamic-termination")
    if args.belief_revision and not args.dialogue_acts:
        args.parser.error("--belief-revision requires --dialogue-acts")
    if args.dialogue_acts and not args.peer_understanding:
        args.parser.error("--dialogue-acts requires --peer-understanding")
    if args.peer_understanding and not args.structured_arguments:
        args.parser.error("--peer-understanding requires --structured-arguments")
    if args.topology in ("centralized", "hybrid") and args.peer_understanding:
        args.parser.error("Peer reading and dialogue acts require decentralized exchange")
    if args.transcript and args.topology == "independent" and not args.matched_rounds:
        args.parser.error("--transcript requires exchange or --matched-rounds")
    if args.structured_arguments and args.topology == "independent" and not args.matched_rounds:
        args.parser.error("--structured-arguments requires exchange or --matched-rounds")
    if args.transcript and args.transcript.exists():
        args.parser.error("Transcript already exists. Choose a new path.")
    if not args.live and args.question != QUESTION:
        args.parser.error("Custom questions require --live. The offline preview searches for 'pain'.")
    if not args.live and "mill" in args.agents:
        args.parser.error("The offline preview supports Epictetus and Epicurus only.")
    mode = "Live" if args.live else "Scripted retrieval preview (no model calls)"
    print(f"{mode} | {args.topology} | {args.question}")
    try:
        participants = []
        for key in args.agents:
            root = args.directory or PACKAGE / "data"
            if args.live and args.directory is None:
                root = ROOT / "data/processed"
                if key != "mill":
                    root = root / "classics"
            path = root / key
            print(f"{key} | {path}")
            if not path.is_dir():
                command = "ingest" if key == "mill" else "import-classics"
                raise ValueError(f"Missing corpus: {path}. Run symposion {command} --download "
                                 "or specify --directory.")
            participants.append(Participant(PROFILES[key], Corpus(path)))
        client = ModelClient.configure(args.provider, args.model, live=args.live)
        if args.topology in ("centralized", "hybrid") or (args.matched_rounds and args.topology == "independent"):
            two_round_debate(args, participants, client)
            return
        if args.topology == "decentralized":
            script_factory = None
            if not args.live:
                script_factory = (structured_exchange_demo if args.structured_arguments
                                  else exchange_demo)
            events = run_decentralized(args.question, participants, client, trace=args.trace,
                                       script_factory=script_factory,
                                       structured=args.structured_arguments, matched_rounds=args.matched_rounds,
                                       peer_understanding=args.peer_understanding,
                                       dialogue_acts=args.dialogue_acts,
                                       belief_revision=args.belief_revision, termination=termination)
            results = [event.result for event in events]
            if args.transcript:
                args.transcript.parent.mkdir(parents=True, exist_ok=True)
                with args.transcript.open("x", encoding="utf-8") as stream:
                    for event in events:
                        row = dict(question=args.question, topology=args.topology,
                                   protocol="structured" if args.structured_arguments else "text",
                                   argument_schema_version=(
                                       ARGUMENT_SCHEMA_VERSION if args.structured_arguments else None),
                                   live=args.live, provider=args.provider, **asdict(event))
                        if args.matched_rounds:
                            row.update(matched_rounds=True, stage=event.result.metrics["stage"],
                                       id=f"{event.round_id}-{event.result.agent_id}")
                        if termination:
                            row["termination_policy"] = asdict(termination)
                        if event.termination is None:
                            row.pop("termination")
                        if args.belief_revision:
                            row["belief_revision"] = True
                        else:
                            row.pop("beliefs_after")
                            row["result"].pop("revision")
                        if args.dialogue_acts:
                            row["dialogue_acts"] = True
                        else:
                            row["result"].pop("decision")
                            if row["message"]:
                                row["message"].pop("act")
                        if args.peer_understanding:
                            row["peer_understanding"] = True
                        else:
                            row["result"].pop("reading")
                        print(json.dumps(row, ensure_ascii=False), file=stream)
        else:
            results = run_independent(args.question, participants, client, trace=args.trace,
                                      script=None if args.live else demo)
    except (ValueError, OSError) as exc:
        args.parser.error(str(exc))

    for index, result in enumerate(results):
        if args.topology == "decentralized":
            event = events[index]
            print(f"Round {event.round_id} | {result.metrics['stage']} | {result.agent_id}")
            if result.reading:
                print("Private reading |", json.dumps(asdict(result.reading), ensure_ascii=False))
            if result.revision:
                revision = result.revision
                status = "committed" if event.beliefs_after is not None else "uncommitted"
                op = revision.operation.value if revision.operation else "skip"
                print(f"Private revision | {status} | {revision.belief_id} {op} | {revision.reason}")
            if result.decision:
                print("Dialogue act |", json.dumps(asdict(result.decision), ensure_ascii=False))
            if event.message:
                target = event.message.target_message_id or "-"
                if event.message.target_refs:
                    target += f" refs={','.join(event.message.target_refs)}"
                print(f"Message {event.message.id} | target {target}")
        if args.metrics:
            print(json.dumps(result.metrics), file=sys.stderr)
        if result.error:
            print(f"{result.agent_id} failed: {result.error}", file=sys.stderr)
        else:
            display(result.answer, PROFILES[result.agent_id])
        if termination and event.termination:
            check = event.termination
            if args.metrics and check.metrics:
                print(json.dumps(check.metrics), file=sys.stderr)
            if check.error:
                print(f"Progress check failed, continuing: {check.error}", file=sys.stderr)
            if check.assessment:
                print(f"Progress | {check.assessment.status} | {check.assessment.reason}")
                for change in check.assessment.changes:
                    print(f"Change | {change.ref} | {change.kind} | {change.summary}")
            if check.policy_reason:
                print("Continuing |", check.policy_reason)
            if check.stop_reason:
                print(f"Debate stopped | {check.stop_reason} | Round {event.round_id}")
                if check.question_for_user:
                    print("Question for user |", check.question_for_user)
    if any(r.error for r in results):
        raise SystemExit(1)
