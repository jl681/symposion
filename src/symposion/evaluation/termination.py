"""Replay progress checks on committed public rounds of a structured debate."""

import json
import sys
from contextlib import nullcontext
from dataclasses import asdict
from itertools import groupby
from pathlib import Path

from symposion.mas.communication.messages import DebateMessage, build_inbox
from symposion.mas.deliberation.termination import RoundDecision, TerminationPolicy, _parse
from symposion.models.client import ModelClient, add_model_options


def configure(parser):
    add_model_options(parser)
    parser.add_argument("--replay", type=Path, required=True)
    parser.add_argument("--live", action="store_true", help="Request fresh progress assessments")
    parser.add_argument("--output", type=Path, help="Write a new JSONL report")
    parser.set_defaults(handler=main, parser=parser)


def load_rounds(path):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows:
        raise ValueError("Empty transcript")
    question = rows[0]["question"]
    explicit_targets = rows[0].get("explicit_targets", False)
    if type(explicit_targets) is not bool or any(
            row.get("explicit_targets", False) is not explicit_targets for row in rows):
        raise ValueError("Inconsistent target selection protocol")
    act_responses = rows[0].get("act_responses", False)
    if (type(act_responses) is not bool or (act_responses and not explicit_targets)
            or any(row.get("act_responses", False) is not act_responses for row in rows)):
        raise ValueError("Inconsistent response evidence policy")
    policy = TerminationPolicy(**rows[0].get("termination_policy", {}))
    rounds = []
    roster = None
    messages = []
    for n, group in groupby(rows, key=lambda row: row["round_id"]):
        batch = list(group)
        if n != len(rounds) + 1 or any(row["question"] != question for row in batch):
            raise ValueError("Expected consecutive rounds for a single question")
        if len(batch) > 2:
            raise ValueError(f"Too many contributions in round {n}")
        recorded = batch[-1].get("termination") or {}
        if (len(batch) < 2 or recorded.get("stop_reason") == "agent_failure"
                or any(row["result"]["error"] or not row["message"]
                       or (row.get("belief_revision") and row.get("beliefs_after") is None)
                       for row in batch)):
            print(f"Skipping uncommitted round {n} and any later rows", file=sys.stderr)
            break
        pair = [DebateMessage(**row["message"]) for row in batch]
        authors = {m.sender_id for m in pair}
        if roster is None:
            roster = authors
        if len(authors) != 2 or authors != roster:
            raise ValueError("Expected the same two authors in every round")
        for m in pair:
            if (m.round_id != n or not m.argument or set(m.recipient_ids) != authors - {m.sender_id}
                    or (n == 1) != (m.kind == "opening")):
                raise ValueError(f"Invalid structured message {m.id}")
            if m.argument.dialogue_only and not act_responses:
                raise ValueError("Unexpected dialogue reply under the recorded response evidence policy")
        messages.extend(pair)
        for author in authors:
            build_inbox(author, messages, round_id=n + 1, explicit_targets=explicit_targets)
        rounds.append((tuple(messages), recorded))
    if not rounds:
        raise ValueError("No complete rounds to replay")
    return question, policy, rounds


def replay(question, policy, rounds, client=None):
    previous = None
    for messages, recorded in rounds:
        n = messages[-1].round_id
        if client is not None or n < policy.min_rounds or n >= policy.max_rounds:
            decision = policy.check(client, question, messages, previous)
        else:
            data = recorded.get("assessment")
            calls = tuple(recorded.get("rejected_calls", ()))
            if (data is None and len(calls) == 1 and calls[0].get("name") == "assess_progress"
                    and recorded.get("rejected_finish_reason") in ("stop", "tool_calls")):
                data = calls[0].get("arguments")
            try:
                if data is None:
                    raise ValueError(recorded.get("error") or "No recorded assessment. Use --live.")
                if isinstance(data, str):
                    data = json.loads(data)
                decision = policy.decide(messages, previous, _parse(data, messages, recorded=True))
            except ValueError as exc:
                decision = RoundDecision(None, error=str(exc), rejected_calls=calls,
                                         rejected_finish_reason=recorded.get("rejected_finish_reason"))
        yield dict(round_id=n, mode="live" if client else "recorded",
                   original_stop=recorded.get("stop_reason"), original_error=recorded.get("error"),
                   termination=asdict(decision))
        if decision.stop_reason:
            break
        previous = decision.assessment


def main(args):
    try:
        question, policy, rounds = load_rounds(args.replay)
        client = ModelClient.configure(args.provider, args.model) if args.live else None
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
        with (args.output.open("x", encoding="utf-8") if args.output else nullcontext()) as stream:
            for row in replay(question, policy, rounds, client):
                line = json.dumps(row, ensure_ascii=False)
                print(line)
                if stream:
                    print(line, file=stream, flush=True)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        args.parser.error(str(exc))
