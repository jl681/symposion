"""Bound the speaker's optional debate memory independently of current evidence."""

import json
from dataclasses import dataclass, field

from symposion.mas.communication.context import AgentContext
from symposion.mas.deliberation.beliefs import Revision
from symposion.mas.deliberation.understanding import PeerReading
from symposion.mas.memory.ownership import RecordKind
from symposion.mas.memory.ranking import RankedMemory, select_memories
from symposion.mas.memory.retrieval import RetrievalScope
from symposion.mas.memory.retrieval_trace import PackingDecision


MEMORY_OPTIONS = ("memory", "window_size", "max_memory_chars", "memory_top_k")


@dataclass(frozen=True)
class ContextBudget:
    """Keep complete preceding rounds. Zero memory characters means window only."""

    window_size: int
    max_memory_chars: int = 0
    top_k: int = 3

    def __post_init__(self):
        for name in ("window_size", "top_k"):
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        if type(self.max_memory_chars) is not int or self.max_memory_chars < 0:
            raise ValueError("max_memory_chars must be a nonnegative integer")

    def needs_recall(self, round_id: int) -> bool:
        return self.max_memory_chars > 0 and round_id - self.window_size > 1


def budget_from_config(config: dict) -> ContextBudget | None:
    """Resolve CLI and web options. Sessions predating these options use full history."""
    mode = config.get("memory", "full")
    if mode not in ("full", "window", "recall"):
        raise ValueError("Expected --memory full, window or recall")
    window = config.get("window_size")
    chars = config.get("max_memory_chars")
    limit = config.get("memory_top_k")
    if mode != "recall" and (chars is not None or limit is not None):
        raise ValueError("--max-memory-chars and --memory-top-k require --memory recall")
    if mode == "full":
        if window is not None:
            raise ValueError("--window-size requires --memory window or recall")
        return None
    size = 1 if window is None else window
    if mode == "window":
        return ContextBudget(size)
    if chars is not None and (type(chars) is not int or chars < 1):
        raise ValueError("--max-memory-chars must be positive for recall")
    return ContextBudget(size, 2048 if chars is None else chars, 3 if limit is None else limit)


def memory_options(budget: ContextBudget | None) -> dict:
    """Save effective limits so a future change of defaults cannot change a resumed run."""
    recall = budget is not None and budget.max_memory_chars > 0
    return dict(memory="recall" if recall else "window" if budget else "full",
                window_size=budget.window_size if budget else None,
                max_memory_chars=budget.max_memory_chars if recall else None,
                memory_top_k=budget.top_k if recall else None)


@dataclass(frozen=True)
class AnswerView:
    """A request-only projection. Freeze the measured JSON across steps and retries."""

    original: AgentContext = field(repr=False)
    budget: ContextBudget
    reading: PeerReading | None = field(repr=False)
    revision: Revision | None = field(repr=False)
    memory_json: str = field(repr=False)

    @property
    def window_size(self) -> int:
        return self.budget.window_size


def _history_item(hit: RankedMemory) -> dict:
    record = hit.record
    refs = {ref.message_id: ref.ref_id for ref in record.refs}
    item = dict(kind=record.ownership.kind.value, text=record.text,
                recorded_round=record.ownership.round_id,
                sources=[dict(speaker=s.sender_id, round_id=s.round_id,
                              message_id=s.message_id, ref_id=refs[s.message_id])
                         for s in hit.sources])
    if record.ownership.kind is RecordKind.PEER_READING:
        item["reader"] = record.ownership.author_id
    return item


def pack_memory(scope: RetrievalScope, budget: ContextBudget, revision: Revision | None, *,
                decisions: list[PackingDecision] | None = None) -> str:
    """Count the serialized array, including attribution, escaping and separators."""
    if not budget.needs_recall(scope.round_id):
        return ""
    first_visible = scope.round_id - budget.window_size
    selection = select_memories(scope, top_k=None)
    remaining = budget.max_memory_chars
    entries = []

    def consider(key, item=None, *, skip=None, **ranking):
        nonlocal remaining
        cost = 0
        outcome = skip
        if outcome is None:
            encoded = json.dumps(item, ensure_ascii=False)
            # Charge the first item for the brackets and each later item for ", ".
            cost = len(encoded) + 2
            outcome = "budget"
            if cost <= remaining:
                entries.append(encoded)
                remaining -= cost
                outcome = "included"
        if decisions is not None:
            decisions.append(PackingDecision(key, outcome, cost, **ranking))
        return outcome == "included"

    # The existing revision payload includes the pre-decision state and the change.
    for version in selection.active_beliefs:
        if revision is not None:
            consider(version.memory_id, skip="revision")
        elif version.ownership.round_id >= first_visible:
            consider(version.memory_id, skip="window")
        else:
            ref, = version.refs
            source = dict(speaker=scope.agent_id, round_id=version.ownership.round_id,
                          message_id=ref.message_id, ref_id=ref.ref_id)
            consider(version.memory_id, dict(kind="belief", role=version.belief.role.value,
                                             text=version.text, sources=[source]))

    accepted = 0
    for rank, hit in enumerate(selection.history, 1):
        # A reading written last round may describe a much older publication.
        skip = None
        if hit.source_round >= first_visible:
            skip = "window"
        elif (hit.record.ownership.kind is RecordKind.ISSUE
              and (hit.record.refs[0].message_id == scope.query.message_id
                   or hit.record.refs[0] == scope.query.accepted_question)):
            # The pinned graph already contains this question verbatim.
            skip = "duplicate"
        elif accepted == budget.top_k:
            skip = "top_k"
        if consider(hit.record.memory_id, None if skip else _history_item(hit), skip=skip,
                    rank=rank, match=hit.match.name.lower(), focus_overlap=hit.focus_overlap,
                    question_overlap=hit.question_overlap):
            accepted += 1
            if accepted == budget.top_k and decisions is None:
                break
    if decisions is not None:
        decisions.extend(PackingDecision(key, "duplicate") for key in selection.duplicates)
        decisions.extend(PackingDecision(key, "no_match") for key in selection.unmatched)
    return "[" + ", ".join(entries) + "]" if entries else ""
