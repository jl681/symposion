"""Freeze one pre-answer state per speaker from a structured decentralized transcript."""

import json
from dataclasses import asdict, dataclass, replace
from itertools import islice

from symposion.agent.philosopher import validate_corpus
from symposion.domain.argument import ARGUMENT_SCHEMA_VERSION, AddressedQuestion
from symposion.domain.turn import Turn
from symposion.knowledge.corpus import Corpus, Passage
from symposion.mas.communication.context import AgentContext
from symposion.mas.communication.messages import DebateMessage
from symposion.mas.config import PROFILES
from symposion.mas.deliberation.acts import ActDecision, DialogueAct, dialogue_only, validate_dialogue_act
from symposion.mas.deliberation.beliefs import Revision
from symposion.mas.deliberation.understanding import PeerReading
from symposion.mas.memory.context_budget import AnswerView, ContextBudget, pack_memory
from symposion.mas.memory.discussion import discussion_state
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
    # Own turns store the focus ID only. Keep the prior public links for validation.
    own_targets: tuple[str, ...] = ()

    def snapshot(self):
        data = asdict(self)
        for flag in ("relaxed_graph", "separate_revision", "act_responses"):
            if not data["context"][flag]:
                del data["context"][flag]
        if self.context.accepted_question is None:
            del data["context"]["accepted_question"]
        if self.context.target_message_id is None:
            # Keep frozen legacy inputs and their manifest hashes stable.
            del data["context"]["target_message_id"]
            del data["own_targets"]
            if self.context.question_peer_id is None:
                del data["context"]["question_peer_id"]
        return data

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


def _context(access, actor, question, row):
    n = access.next_round
    target = None
    if access.explicit_targets and n > 1:
        # A held-out publication may be absent or contain a failed answer.
        reading = row["result"].get("reading")
        if not isinstance(reading, dict) or not reading.get("message_id"):
            raise ValueError("Missing selected peer target in the frozen prefix")
        target = reading["message_id"]
    return AgentContext(question, actor, n, "opening" if n == 1 else "response",
                        access.inbox(actor), target_message_id=target)


def _decisions(row, ctx, before):
    """The source response, its citations, metrics and post-turn beliefs are deliberately unused."""
    result = row["result"]
    reading = PeerReading(**result["reading"])
    reading.check(ctx.agent_id, ctx.target)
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
    if revision is not None and (revision.before != before or json.loads(json.dumps(asdict(revision))) != raw):
        raise ValueError("Provisional revision differs from the committed state or peer focus")
    validate_dialogue_act(decision.act, ctx.target.argument, reading.focus_ref, revision=revision,
                          can_accept=ctx.target.act == DialogueAct.ANSWER_QUESTION)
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
    explicit = first.get("explicit_targets", False)
    act_responses = first.get("act_responses", False)
    if type(act_responses) is not bool or (act_responses and not explicit):
        raise ValueError("Invalid response evidence policy")
    access = MemoryAccess("replay", path.name, agents, "decentralized", 1, (), explicit_targets=explicit)
    corpora, histories, beliefs = {}, {a: [] for a in agents}, {}
    for actor in agents:
        root = directory / actor if directory else corpus_path(actor, first["live"])
        corpora[actor] = Corpus(root)
        validate_corpus(PROFILES[actor], corpora[actor])
    private = shared = ()
    for n in range(1, round_id + 1):
        pair = rows[2 * n - 2:2 * n]
        stage = "opening" if n == 1 else "response"
        contexts = tuple(_context(access, actor, question, row) for actor, row in zip(agents, pair))
        for row, ctx in zip(pair, contexts):
            if (type(row["round_id"]) is not int or row["round_id"] != n
                    or row["question"] != question or row["topology"] != "decentralized"
                    or row["live"] is not first["live"] or row["provider"] != first["provider"]
                    or row["protocol"] != "structured" or row["argument_schema_version"] != ARGUMENT_SCHEMA_VERSION
                    or row.get("dialogue_acts") is not True or row.get("peer_understanding") is not True
                    or row.get("belief_revision", False) is not revision_enabled
                    or row.get("explicit_targets", False) is not explicit
                    or row.get("act_responses", False) is not act_responses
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
                    or (n > 1 and message.target_message_id != ctx.target.id)):
                raise ValueError("Invalid publication or peer target in committed prefix")
            turn = _prior_turn(row, access.completed, beliefs.get(actor))
            if message.argument.dialogue_only != (act_responses and dialogue_only(message.act, turn.result.revision)):
                raise ValueError("Unexpected dialogue reply in committed prefix")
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

    # Transcripts do not store the session's protocol flag. Only committed questions
    # can establish it, never the answer this experiment is about to regenerate.
    addressed = any(isinstance(q, AddressedQuestion)
                    for message in access.completed for q in message.argument.questions)
    cases = []
    for row, ctx in zip(pair, contexts):
        actor = ctx.agent_id
        if addressed or act_responses:
            ctx = replace(ctx, question_peer_id=ctx.target.sender_id, act_responses=act_responses)
        reading, decision, revision = _decisions(row, ctx, beliefs.get(actor))
        if decision.act == DialogueAct.ACCEPT_ANSWER:
            original = discussion_state(access, actor).original_question(ctx.target, actor)
            if original is None:
                raise ValueError("Missing original question for answer acceptance")
            ctx = replace(ctx, accepted_question=original.text)
        scope = build_scope(access, ctx, private, shared, reading=reading)
        memory = pack_memory(scope, budget, revision)
        history = tuple(histories[actor])
        ids = () if ctx.response_policy().dialogue_only(decision, revision) else next(
            t.answer.citations for t in reversed(history) if t.answer.citations)
        evidence = tuple(corpora[actor].read(key) for key in ids)
        own_targets = tuple(m.target_message_id for m in access.completed
                            if explicit and m.sender_id == actor and m.round_id > 1)
        cases.append(Prefix(path.name, replace(ctx, fixed_passage_ids=ids), history,
                            reading, decision, revision, evidence, budget, memory, own_targets))
    return cases
