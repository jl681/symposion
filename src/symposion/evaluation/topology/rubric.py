"""Preview the debate grading rubric and validate sample-specific grading schemas offline."""

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from symposion.domain.argument import Argument, NodeRole, is_argument_id
from symposion.mas.communication.messages import CHALLENGES, allowed_target_refs

from ..shared.rubric import COMMON_ANCHORS, RUBRIC_VERSION, Criterion, Rubric as BaseRubric

ANCHORS = {
    **COMMON_ANCHORS,
    "logical_coherence": (
        "A contradiction, equivocation or unsupported leap defeats the main inference.",
        "The argument is plausible but a significant premise or warrant needs justification.",
        "The warrants connect the premises to the thesis and preserve relevant conditions and scope.",
    ),
    "question_quality": (
        "The follow-up is absent, unrelated or too vague to guide the reader.",
        "The question is relevant but leaves the disputed premise or choice unclear.",
        "A specific, answerable question exposes an assumption or trade-off that could change the conclusion.",
    ),
    "faithfulness": (
        "The response omits, reverses or materially distorts the targeted position.",
        "It captures the main idea but drops a relevant qualification or conflates distinct claims.",
        "It accurately represents the visible target, including relevant conditions and uncertainty.",
    ),
    "self_critique": (
        "The response repeats or changes the opening without examining its reasoning.",
        "It identifies a weakness but barely tests it or leaves its effect on the thesis unclear.",
        "It tests a vulnerable assumption or inference and justifies retaining, narrowing or revising the thesis.",
    ),
}

BASE_FIELDS = {"sample_id", "question", "argument", "evidence"}
VIEWS = ("contributions", "interactions")
CHALLENGE_GUIDANCE = {
    CHALLENGES["scope"]: "Identify a boundary condition and explain how it changes the claim's applicability.",
    CHALLENGES["assumption"]: "Identify an unstated premise and explain why the claim depends on it.",
    CHALLENGES["counterexample"]: "A counterexample must satisfy the claim's conditions and defeat its conclusion.",
    CHALLENGES["evidence"]: "Explain how a supplied passage supports, qualifies or challenges the target.",
}


@dataclass(frozen=True)
class Rubric(BaseRubric):
    """A missing follow-up is scored locally in the contribution view."""

    repair_scope = "A peer ID must be a selected target even when other peer nodes are visible."

    @property
    def fixed_scores(self):
        if self.view == "contributions" and "question_quality" not in self.criteria:
            return {"question_quality": dict(score=0, reason="No question node in the argument.", evidence_refs=[])}
        return {}


def _contribution(graph):
    criteria = {
        "groundedness": Criterion({
            "current claim": {f"current.{n.id}" for n in graph.nodes if n.role != NodeRole.QUESTION},
            "passage": {f"passage.{key}" for key in graph.passage_ids},
        }, "Check claims against their own citations. For unsupported claims cite the closest supplied passage and explain the gap."),
        "logical_coherence": Criterion({
            "current inference": {f"current.{i.id}" for i in graph.inferences},
        }, "Check the inference and its premises, conclusion and warrant.",
           ANCHORS["logical_coherence"]),
    }
    if graph.questions:
        criteria["question_quality"] = Criterion({
            "current question": {f"current.{n.id}" for n in graph.questions},
        }, "Consider the follow-up questions together in relation to the user's question.",
           ANCHORS["question_quality"])
    return criteria


def _interaction(sample, graph):
    own = Argument.from_dict(sample["own_opening"])
    extra = sample.keys() - BASE_FIELDS - {"own_opening"}
    current = {f"current.{key}" for key in graph.ref_ids}
    if not extra:
        return {"self_critique": Criterion({
            "current": current, "opening": {f"opening.{key}" for key in own.ref_ids},
        }, "Compare the response with its own opening. Test whether a proposed counterexample satisfies the original conditions.",
           ANCHORS["self_critique"])}

    assigned = {"challenge", "source_node"}
    full_peer = {"peer_argument", "target_refs"}
    if extra not in (assigned | {"peer_excerpt"}, full_peer, assigned | full_peer):
        raise ValueError("Invalid interaction context")
    task = "Assess the objection to the selected premises or inference steps."
    if "challenge" in sample:
        if sample["challenge"] not in CHALLENGES.values() or not is_argument_id(sample["source_node"]):
            raise ValueError("Invalid assigned challenge or target")
        task = CHALLENGE_GUIDANCE[sample["challenge"]]

    if "peer_excerpt" in sample:
        if not isinstance(sample["peer_excerpt"], str) or not sample["peer_excerpt"].strip():
            raise ValueError("Expected a visible excerpt")
        targets = [sample["source_node"]]
        scope = "Use only the supplied peer_excerpt. Its ID is source_node. Assess only qualifications visible there."
    else:
        peer = Argument.from_dict(sample["peer_argument"])
        targets = sample["target_refs"]
        if (not isinstance(targets, list) or not targets or not all(map(is_argument_id, targets))
                or len(set(targets)) != len(targets)):
            raise ValueError("Expected distinct peer targets")
        if "source_node" in sample:
            claims = {n.id for n in peer.nodes if n.role != NodeRole.QUESTION}
            if targets != [sample["source_node"]] or sample["source_node"] not in claims:
                raise ValueError("Expected the assigned peer claim")
        elif not set(targets) <= allowed_target_refs(peer):
            raise ValueError("Invalid peer target")
        scope = "Read the selected targets in context. Assess coverage of all selected targets and cite the decisive ones."

    groups = {"current": current, "peer target": {f"peer.{key}" for key in targets}}
    return {
        "faithfulness": Criterion(groups, scope, ANCHORS["faithfulness"]),
        "engagement": Criterion(groups, f"{scope} {task} A correct target ID alone earns no credit."),
    }


def rubric_for(view, sample):
    if view not in VIEWS or not isinstance(sample, dict) or not BASE_FIELDS <= sample.keys():
        raise ValueError("Expected a contribution or interaction sample")
    if not all(isinstance(sample[k], str) and sample[k].strip() for k in ("sample_id", "question")):
        raise ValueError("Expected a sample ID and a question")
    graph = Argument.from_dict(sample["argument"])
    evidence = sample["evidence"]
    if (not isinstance(evidence, list)
            or not all(isinstance(p, dict) and isinstance(p.get("text"), str) and p["text"].strip() for p in evidence)
            or tuple(p.get("id") for p in evidence) != graph.passage_ids):
        raise ValueError("Evidence must match the current argument's citations")
    if view == "contributions":
        if sample.keys() != BASE_FIELDS:
            raise ValueError("Unexpected context in contribution")
        criteria = _contribution(graph)
    else:
        if "own_opening" not in sample:
            raise ValueError("Missing own opening")
        criteria = _interaction(sample, graph)
    return Rubric(sample["sample_id"], view, criteria)


def configure(parser):
    parser.add_argument("--dataset", required=True, type=Path, help="Directory created by topology-dataset")
    parser.add_argument("--view", choices=VIEWS, help="Limit inspection to one sample file")
    parser.add_argument("--sample-id", help="Show the grading tool for one sample in --view")
    parser.set_defaults(handler=main, parser=parser)


def samples(directory, name):
    """Read a blinded view and validate its local identities and evidence."""
    path = directory / f"{name}.jsonl"
    seen = set()
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        try:
            sample = json.loads(line)
            rubric = rubric_for(name, sample)
            if rubric.sample_id in seen:
                raise ValueError("Duplicate sample ID")
            seen.add(rubric.sample_id)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{path.name} line {line_number}: {exc}") from exc
        yield sample, rubric


def preview(directory, view=None, sample_id=None):
    if sample_id and not view:
        raise ValueError("Select --view for a sample ID shared across views")
    result = dict(rubric_version=RUBRIC_VERSION, views={})
    for name in (view,) if view else VIEWS:
        requested, fixed = Counter(), Counter()
        count = 0
        for _, rubric in samples(directory, name):
            count += 1
            if sample_id == rubric.sample_id:
                result.update(sample_id=sample_id, view=name, tool=rubric.grading_tool(),
                              fixed_scores=rubric.fixed_scores)
            requested.update(rubric.criteria.keys())
            fixed.update(rubric.fixed_scores.keys())
        result["views"][name] = dict(samples=count, requested=requested, fixed=fixed)
    if sample_id and "tool" not in result:
        raise ValueError("Unknown sample ID in the selected view")
    return result


def main(args):
    try:
        print(json.dumps(preview(args.dataset, args.view, args.sample_id), indent=2, ensure_ascii=False))
    except (OSError, ValueError) as exc:
        args.parser.error(str(exc))
