"""Decide tool eligibility and batching before any handlers run."""

from symposion.agent.actions import ActionBatch
from symposion.agent.tool_registry import DEFAULT_TOOLS


def available_actions(state, remaining, can_recall, registry=DEFAULT_TOOLS):
    resources = {f"result:{key}" for key in state.tool_results}
    if state.unread_ids:
        resources.add("unread")
    if state.read_ids:
        resources.add("evidence")
    if can_recall and state.recall_intent is None:
        resources.add("memory")
    dialogue_only = False
    if not state.searches and not state.read_ids:
        dialogue_only = bool(state.recall_intent and state.recall_intent.evidence_scope == "dialogue")
        if state.recall_intent is None or dialogue_only:
            resources.add("dialogue")
    return {spec.action for spec in registry
            if spec.requires <= resources
            and (not dialogue_only or "dialogue" in spec.requires)
            and remaining >= (1 if spec.terminal else 1 + spec.reserve(state))}


def compatible(specs):
    """All actions read the same snapshot and must write disjoint state fields."""
    writes = set()
    names = set()
    for spec in specs:
        if (spec.terminal or not spec.read_only or not spec.batch_safe or spec.name in names
                or writes.intersection(spec.writes)):
            return False
        writes.update(spec.writes)
        names.add(spec.name)
    return len(names) >= 2


def plan(decision, registry, state, remaining, allowed):
    batch = isinstance(decision, ActionBatch)
    actions = decision.actions if batch else (decision,)
    specs = [registry.for_action(action) for action in actions]
    if batch and (allowed is None or not compatible(specs)):
        raise ValueError("Incompatible action batch")
    if allowed is not None:
        for spec, action in zip(specs, actions, strict=True):
            if spec.action not in allowed:
                if spec.diagnose_unavailable is not None:
                    spec.diagnose_unavailable(state, action)
                raise ValueError(f"Unavailable action: {spec.action.__name__}")
        if batch and remaining < len(actions) + max(s.reserve(state) for s in specs):
            raise RuntimeError("Insufficient steps for action batch")
    return list(zip(specs, actions, strict=True))
