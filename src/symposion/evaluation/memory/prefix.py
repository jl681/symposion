"""Freeze one pre-answer state per speaker from a structured decentralized transcript."""

import json
from dataclasses import asdict, dataclass, replace
from itertools import islice

from symposion.agent.philosopher import validate_corpus
from symposion.domain.argument import ARGUMENT_SCHEMA_VERSION
from symposion.domain.turn import Turn
from symposion.knowledge.corpus import Corpus, Passage
from symposion.mas.communication.context import AgentContext
from symposion.mas.communication.messages import DebateMessage
from symposion.mas.config import PROFILES
from symposion.mas.deliberation.acts import ActDecision, DialogueAct
from symposion.mas.deliberation.beliefs import Operation, Revision
from symposion.mas.deliberation.understanding import PeerReading
from symposion.mas.memory.context_budget import AnswerView, ContextBudget, pack_memory
from symposion.mas.memory.ownership import MemoryAccess
from symposion.mas.memory.retrieval import build_scope
from symposion.mas.persistence.serialization import PrivateTurn, decode_revision, loads
from symposion.mas.runner import corpus_path
from symposion.mas.runtime import RoundResult


@dataclass(frozen=True)
class Prefix:
    source: str
    context: AgentContext
    history: tuple[Turn, ...]
    reading: PeerReading
    decision: ActDecision
    revision: Revision | None
    evidence: tuple[Passage, ...]
    budget: ContextBudget
    memory_json: str

    def view(self, group):
        if group == "full":
            return self.context
        if group not in ("window", "recall"):
            raise ValueError("Unknown history policy")
        recall = group == "recall"
        budget = self.budget if recall else ContextBudget(self.budget.window_size)
        view = AnswerView(self.context, budget, self.reading, self.revision,
                          self.memory_json if recall else "")
        return replace(self.context, answer_view=view)


def _prior_turn(row, messages, before):
    # Use the checkpoint validator for transcript publication, focus and belief consistency.
    result = row["result"]
    raw = dict(question=row["question"], result=dict(result, revision=result.get("revision")),
               beliefs_after=row.get("beliefs_after"))
    envelope = dict(version=1, argument_version=ARGUMENT_SCHEMA_VERSION, kind="turn", payload=raw)
    return loads(json.dumps(envelope), PrivateTurn, messages=messages, previous_beliefs=before)


def _decisions(row, ctx, before):
    """The source response, its citations, metrics and post-turn beliefs are deliberately unused."""
    result = row["result"]
    reading = PeerReading(**result["reading"])
    reading.check(ctx.agent_id, ctx.peers[-1])
    act = result["decision"]
    decision = ActDecision(**dict(act, act=DialogueAct(act["act"])))
    if (not all(isinstance(t, str) and t.strip() for t in
                (reading.thesis, reading.reason, decision.reason, decision.goal))
            or not all(isinstance(t, str) for t in (reading.qualifications, reading.uncertainty))):
        raise ValueError("Invalid peer reading or dialogue decision")
    raw = result.get("revision")
    if (raw is None) != (before is None):
        raise ValueError("Missing or unexpected provisional revision")
    revision = decode_revision(raw, reading) if raw is not None else None
    if revision is not None:
        if revision.before != before or json.loads(json.dumps(asdict(revision))) != raw:
            raise ValueError("Provisional revision differs from the committed state or peer focus")
        if decision.act is DialogueAct.REVISE and revision.operation not in (Operation.NARROW, Operation.REPLACE):
            raise ValueError("Dialogue act incompatible with provisional revision")
    return reading, decision, revision


def freeze(path, round_id, budget, directory=None):
    """Read only through the two decision rows for the requested round."""
    if round_id < 2:
        raise ValueError("Choose a response round (2 or later)")
    with path.open(encoding="utf-8") as stream:
        rows = [json.loads(line) for line in islice((s for s in stream if s.strip()), 2 * round_id)]
    if len(rows) != 2 * round_id:
        raise ValueError(f"Expected two speakers through round {round_id} in {path.name}")
    first = rows[0]
    question = first["question"]
    agents = tuple(row["result"]["agent_id"] for row in rows[:2])
    revision_enabled = first.get("belief_revision", False)
    if type(revision_enabled) is not bool or type(first["live"]) is not bool:
        raise ValueError("Expected boolean transcript settings")
    if len(set(agents)) != 2 or not set(agents) <= PROFILES.keys():
        raise ValueError("Expected two distinct known speakers")
    access = MemoryAccess("replay", path.name, agents, "decentralized", 1, ())
    corpora, histories, beliefs = {}, {a: [] for a in agents}, {}
    for actor in agents:
        root = directory / actor if directory else corpus_path(actor, first["live"])
        corpora[actor] = Corpus(root)
        validate_corpus(PROFILES[actor], corpora[actor])
    private = shared = ()
    for n in range(1, round_id + 1):
        pair = rows[2 * n - 2:2 * n]
        stage = "opening" if n == 1 else "response"
        contexts = tuple(AgentContext(question, a, n, stage, access.inbox(a)) for a in agents)
        for row, ctx in zip(pair, contexts):
            if (type(row["round_id"]) is not int or row["round_id"] != n
                    or row["question"] != question or row["topology"] != "decentralized"
                    or row["live"] is not first["live"] or row["provider"] != first["provider"]
                    or row["protocol"] != "structured" or row["argument_schema_version"] != ARGUMENT_SCHEMA_VERSION
                    or row.get("dialogue_acts") is not True or row.get("peer_understanding") is not True
                    or row.get("belief_revision", False) is not revision_enabled
                    or row["result"]["agent_id"] != ctx.agent_id
                    or row["inbox_ids"] != [m.id for m in ctx.inbox]):
                raise ValueError(f"Inconsistent prefix, decisions or inbox in {path.name} round {n}")
        if n == round_id:
            break
        if any((row.get("termination") or {}).get("stop_reason") for row in pair):
            raise ValueError("Cannot replay after termination")
        if any(row["result"]["error"] is not None or not row["result"]["answer"]
               or not row["message"] for row in pair):
            raise ValueError("A prior round did not commit")
        messages = tuple(DebateMessage(**row["message"]) for row in pair)
        access = replace(access, next_round=n + 1, completed=access.completed + messages)
        results = []
        for row, ctx, message in zip(pair, contexts, messages):
            actor = ctx.agent_id
            if (message.id != f"{n}-{actor}" or message.round_id != n or message.sender_id != actor
                    or message.kind.value != stage or not message.argument
                    or set(message.recipient_ids) != set(agents) - {actor}
                    or (n > 1 and message.target_message_id != ctx.peers[-1].id)):
                raise ValueError("Invalid publication or peer target in committed prefix")
            turn = _prior_turn(row, access.completed, beliefs.get(actor))
            if (turn.beliefs_after is not None) != revision_enabled:
                raise ValueError("Inconsistent belief revision settings")
            for key in turn.turn.answer.citations:
                corpora[actor].read(key)
            histories[actor].append(turn.turn)
            results.append(turn.result)
            if revision_enabled:
                beliefs[actor] = turn.beliefs_after
        batch = RoundResult(contexts, tuple(results), messages, beliefs.copy() if revision_enabled else None)
        updates, common = batch.memory_updates(access, private)
        private += updates
        shared += common

    cases = []
    for row, ctx in zip(pair, contexts):
        actor = ctx.agent_id
        reading, decision, revision = _decisions(row, ctx, beliefs.get(actor))
        scope = build_scope(access, ctx, private, shared, reading=reading)
        memory = pack_memory(scope, budget, revision)
        history = tuple(histories[actor])
        ids = history[-1].answer.citations
        evidence = tuple(corpora[actor].read(key) for key in ids)
        cases.append(Prefix(path.name, replace(ctx, fixed_passage_ids=ids), history,
                            reading, decision, revision, evidence, budget, memory))
    return cases
