"""Reconstruct synthetic debate prefixes and independent evidence labels for retrieval."""

import json
from dataclasses import dataclass, replace

from symposion.agent.actions import StructuredAnswer
from symposion.domain.argument import Argument, ArgumentNode, Inference
from symposion.domain.turn import Turn
from symposion.mas.communication.context import AgentContext
from symposion.mas.communication.messages import DebateMessage
from symposion.mas.deliberation.acts import ActDecision, DialogueAct
from symposion.mas.deliberation.beliefs import Operation, Revision, initialize
from symposion.mas.deliberation.understanding import PeerReading
from symposion.mas.memory.ownership import MemoryAccess
from symposion.mas.runtime import RoundResult, StageResult
from symposion.paths import PACKAGE


PILOT = PACKAGE / "data/debate_memory_pilot.json"
DATASET = "debate_memory_v1"
ACTORS = ("epictetus", "epicurus")
DECISION = ActDecision(DialogueAct.DISTINGUISH, "Compare conditions.", "Clarify scope.")


@dataclass(frozen=True)
class Probe:
    id: str
    category: str
    why: str
    required: tuple[str, ...]
    relevant: tuple[str, ...]
    current: str | None
    access: MemoryAccess
    batches: tuple[RoundResult, ...]
    context: AgentContext
    reading: PeerReading
    revision: Revision
    evidence: dict[str, dict]

    @property
    def history(self):
        i = self.access.agents.index(self.context.agent_id)
        return tuple(Turn(self.context.question, b.results[i].answer) for b in self.batches)


def _revision(before, reading, operation="retain", claim=""):
    belief, = before
    op = Operation(operation)
    if not belief.active:
        if op != Operation.RETAIN:
            raise ValueError("Cannot revise a withdrawn belief")
        op = None
    statement = claim if op and op != Operation.RETAIN else ""
    return Revision(before, belief.id if op else "", op, statement, "Fixed assessment",
                    reading.message_id, reading.focus_ref)


def _turn(ctx, peer, data, agreement, before):
    n, actor = ctx.round_id, ctx.agent_id
    if set(data) - {"claim", "premise", "issue", "reading", "qualification", "operation"}:
        raise ValueError("Unknown fixture turn field")
    # These IDs identify synthetic fixture passages only. No corpus lookup or generation.
    nodes = [ArgumentNode("t1", "thesis", "interpretation", data["claim"]),
             ArgumentNode("p1", "premise", "interpretation", data["premise"], (f"fixture_{n}_{actor}",)),
             ArgumentNode("q1", "question", "interpretation", data["issue"])]
    if agreement is not None:
        nodes.append(ArgumentNode("p2", "premise", "interpretation", agreement))
    endorsed = ("p2",) if agreement is not None else ()
    graph = Argument(nodes, [Inference("i1", ("p1",) + endorsed, "t1", "This supports the claim.")])
    target = ctx.peers[-1] if ctx.peers else None
    reading = revision = decision = None
    if target:
        reading = PeerReading(actor, peer, target.id, "p1", target.argument.thesis.text,
                              data["reading"], data.get("qualification", ""), "")
        revision = _revision(before, reading, data.get("operation", "retain"), graph.thesis.text)
        decision = DECISION
    elif {"operation", "reading", "qualification"} & data.keys():
        raise ValueError("An opening cannot read or revise a peer claim")
    refs = ("p1",) if target else ()
    answer = StructuredAnswer("", "", "", graph.passage_ids, graph, refs, endorsed)
    message = DebateMessage(f"{n}-{actor}", n, actor, (peer,), ctx.stage, graph.render(),
                            target_message_id=target.id if target else None,
                            passage_ids=graph.passage_ids, target_refs=refs, argument=graph,
                            act=decision.act if decision else None, endorsed_refs=endorsed)
    after = revision.apply(before, message) if revision else initialize(message)
    return StageResult(actor, answer, None, {}, reading, decision, revision), message, after


def _prefixes(debate):
    access = MemoryAccess("pilot", debate["id"], ACTORS, "decentralized", 1, ())
    batches, beliefs = (), {}
    for n, row in enumerate(debate["rounds"], 1):
        if set(row) - {*ACTORS, "agreement"} or not set(ACTORS) <= row.keys():
            raise ValueError("Expected two speakers in each fixture round")
        stage = "opening" if n == 1 else "response"
        contexts = tuple(AgentContext(debate["question"], a, n, stage, access.inbox(a)) for a in ACTORS)
        results, messages, after = zip(*(
            _turn(ctx, peer, row[ctx.agent_id], row.get("agreement"), beliefs.get(ctx.agent_id))
            for ctx, peer in zip(contexts, reversed(ACTORS))))
        beliefs = dict(zip(ACTORS, after))
        batches += (RoundResult(contexts, results, messages, beliefs),)
        access = replace(access, next_round=n + 1, completed=access.completed + messages)
        yield access, batches


def _source(message, ref):
    return dict(message_id=message.id, ref_id=ref, speaker=message.sender_id, round_id=message.round_id)


def _evidence(access, batches):
    """Fix identities and attribution from publications before invoking the extractor."""
    messages = {m.id: m for m in access.completed}
    records = {}
    for batch in batches:
        for message, result in zip(batch.messages, batch.results):
            question, = message.argument.questions
            records[f"issue/{message.id}/q1"] = dict(
                kind="issue", sources=[_source(message, "q1")], text=question.text,
                recorded_round=message.round_id)
            if reading := result.reading:
                text = f"Thesis: {reading.thesis}\nReason: {reading.reason}"
                if reading.qualifications:
                    text += f"\nQualifications: {reading.qualifications}"
                records[f"peer_reading/{message.id}"] = dict(
                    kind="peer_reading", reader=message.sender_id, text=text,
                    sources=[_source(messages[reading.message_id], reading.focus_ref)],
                    recorded_round=message.round_id)
        first = batch.messages[0]
        if first.endorsed_refs:
            records[f"agreement/{first.id}/p2"] = dict(
                kind="agreement", sources=[_source(m, "p2") for m in batch.messages],
                text=first.argument.nodes[-1].text, recorded_round=first.round_id)
    return records


def _probe(row, question, prefixes):
    fields = {"id", "category", "why", "after", "speaker", "current", "required", "relevant"}
    if row.keys() - {"focus"} != fields:
        raise ValueError("Invalid retrieval probe fields")
    after, actor = row["after"], row["speaker"]
    if (type(after) is not int or not 2 <= after <= len(prefixes) or actor not in ACTORS
            or not all(isinstance(row[k], str) and row[k].strip() for k in ("id", "category", "why"))):
        raise ValueError("Invalid retrieval probe")
    access, batches = prefixes[after - 1]
    ctx = AgentContext(question, actor, after + 1, "response", access.inbox(actor))
    target = ctx.peers[-1]
    reading = PeerReading(actor, target.sender_id, target.id, row.get("focus", "p1"),
                          target.argument.thesis.text, "Examine the selected focus.", "", "")
    reading.check(actor, target)
    before = batches[-1].beliefs_after[actor]
    current = row["current"]
    if current is not None and (type(current) is not int or not 1 <= current <= after):
        raise ValueError("Invalid current belief round")
    current = f"{current}-{actor}/t1" if current else None
    belief, = before
    if current != (f"{belief.source_message}/{belief.source_ref}" if belief.active else None):
        raise ValueError(f"Current belief label disagrees with prefix for {row['id']}")
    evidence = _evidence(access, batches)
    if not all(isinstance(row[k], list) for k in ("required", "relevant")):
        raise ValueError("Expected lists of evidence IDs")
    labels = row["required"] + row["relevant"]
    if (any(not isinstance(k, str) or k not in evidence or evidence[k].get("reader", actor) != actor
            for k in labels) or len(set(labels)) != len(labels)):
        raise ValueError(f"Unknown, forbidden or duplicate evidence for {row['id']}")
    return Probe(row["id"], row["category"], row["why"], tuple(row["required"]), tuple(row["relevant"]),
                 current, access, batches, ctx, reading, _revision(before, reading), evidence)


def load_pilot(path=PILOT):
    data = json.loads(path.read_text(encoding="utf-8"))
    if data["dataset"] != DATASET or not data["debates"]:
        raise ValueError("Expected the debate_memory_v1 pilot")
    debates, probes = set(), {}
    for debate in data["debates"]:
        if debate["id"] in debates or not debate["probes"]:
            raise ValueError("Duplicate or empty fixture debate")
        debates.add(debate["id"])
        prefixes = list(_prefixes(debate))
        for row in debate["probes"]:
            probe = _probe(row, debate["question"], prefixes)
            if probe.id in probes:
                raise ValueError("Duplicate retrieval probe")
            probes[probe.id] = probe
    return tuple(probes.values())
