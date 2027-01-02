"""Replay private proposals against the committed state of each matched debate."""

from dataclasses import asdict
from itertools import groupby

from symposion.domain.argument import Argument
from symposion.mas.communication.messages import DebateMessage
from symposion.mas.deliberation.beliefs import initialize
from symposion.mas.persistence.serialization import decode_revision

from ..shared.digest import json_digest
from .reading_rubric import resolve_reading


def opening_message(row, peer):
    actor = row["speaker"]
    opening, = [m for m in row["history"] if m["sender_id"] == actor and m["round_id"] == 1]
    if opening["id"] != f"1-{actor}":
        raise ValueError("Wrong speaker opening")
    graph = Argument.from_dict(opening["argument"])
    return DebateMessage(opening["id"], 1, actor, (peer,), "opening", graph.render(),
                         argument=graph, passage_ids=graph.passage_ids, endorsed_refs=opening["endorsed_refs"])


def _answer(row, reading):
    answer = row["answer"]
    graph = Argument.from_dict(answer["argument"])
    actor, n = row["speaker"], row["round_id"]
    return DebateMessage(f"{n}-{actor}", n, actor, (reading.sender_id,), "response", graph.render(),
                         target_message_id=reading.message_id, target_refs=answer["target_refs"],
                         argument=graph, passage_ids=answer["citations"], endorsed_refs=answer["endorsed_refs"],
                         act=row["decision"]["act"])


def _check_turn(row, peer, prior):
    before = [asdict(b) for b in prior]
    if json_digest(row["beliefs_before"]) != json_digest(before):
        raise ValueError("Stale or foreign belief snapshot")
    committed = row["committed"]
    failed = row["failure_stage"] is not None
    expected = "failed" if failed else "committed" if committed else "withheld"
    if (row["status"] != expected or (row["answer"] is None) != failed
            or committed is not (row["beliefs_after"] is not None)):
        raise ValueError("Inconsistent answer or belief commit status")
    available = row["revision"] is not None
    if row["stages"].get("belief_revision", {}).get("valid", False) is not available:
        raise ValueError("Revision does not match stage availability")
    if not available:
        if not failed or row["decision"] is not None or row["failure_stage"] == "answer":
            raise ValueError("Missing belief decision")
        return None, None, None, None
    reading, graph, _ = resolve_reading(row)
    payload = dict(row["revision"], before=before)
    proposal = decode_revision(payload, reading)
    if (reading.sender_id != peer or "before" in row["revision"]
            or json_digest(asdict(proposal)) != json_digest(payload)):
        raise ValueError("Proposal differs from recorded speaker or peer focus")
    if failed:
        return proposal, graph, None, None
    answer = _answer(row, reading)
    candidate = proposal.apply(prior, answer)
    if committed and json_digest([asdict(b) for b in candidate]) != json_digest(row["beliefs_after"]):
        raise ValueError("Committed beliefs differ from the proposed update")
    return proposal, graph, answer, candidate if committed else None


def replay(rows):
    """Check both speakers before advancing. Never apply a withheld draft to the next round."""
    def key(row):
        return row["trial_id"], row["round_id"]

    previous = {}
    for (trial, n), batch in groupby(sorted(rows, key=key), key=key):
        pair = list(batch)
        if (len(pair) != 2 or pair[0]["speaker"] == pair[1]["speaker"]
                or pair[0]["question"] != pair[1]["question"] or n < 2):
            raise ValueError("Expected two distinct speakers in the same response round")
        complete = all(row["failure_stage"] is None for row in pair)
        if any(row["committed"] is not complete for row in pair):
            raise ValueError("Partial or unexpected round commit")
        updates = {}
        for row, other in zip(pair, reversed(pair)):
            actor, peer = row["speaker"], other["speaker"]
            prior = initialize(opening_message(row, peer)) if n == 2 else previous.get((trial, n - 1, actor))
            if prior is None:
                raise ValueError("Missing earlier committed belief state")
            proposal, graph, answer, after = _check_turn(row, peer, prior)
            if complete:
                updates[trial, n, actor] = after
            yield row, proposal, graph, answer
        previous.update(updates)
