"""Preview the debate grading rubric and validate sample-specific grading schemas offline."""

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from symposion.models.tool_schema import tool
from symposion.domain.argument import Argument, NodeRole, is_argument_id
from symposion.mas.messages import CHALLENGES, allowed_target_refs

RUBRIC_VERSION = 1
ANCHORS = {
    "groundedness": (
        "A central attribution contradicts the passages or lacks textual support.",
        "Some core claims are supported, but an important step or attribution overstates the text.",
        "Cited passages support the textual claims. The author labels interpretations, applications and limits.",
    ),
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
    "engagement": (
        "The response restates its own view or misses the target or assigned task.",
        "It addresses part of the dispute but leaves a key challenge or its consequences unresolved.",
        "It directly tests the target with reasons and explains what follows for the dispute.",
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
class Criterion:
    """Each evidence group requires at least one reference from its set."""

    groups: dict[str, set[str]]
    guidance: str
    anchors: tuple[str, str, str] | None = None

    @property
    def allowed(self):
        return set.union(*self.groups.values())

    def schema(self, name):
        levels = " ".join(f"{i} = {text}" for i, text in enumerate(self.anchors or ANCHORS[name]))
        properties = {
            "score": {"type": "integer", "enum": [0, 1, 2]},
            "reason": {"type": "string", "description": "Briefly justify the score in Chinese using the cited evidence."},
            "evidence_refs": {
                "type": "array", "minItems": len(self.groups),
                "items": {"type": "string", "enum": sorted(self.allowed)},
                "description": "Cite distinct IDs. Include at least one from each group — "
                               + ", ".join(self.groups),
            },
        }
        return dict(type="object", description=f"{levels} {self.guidance}",
                    properties=properties, required=list(properties), additionalProperties=False)

    def validate(self, name, entry):
        if not isinstance(entry, dict) or entry.keys() != {"score", "reason", "evidence_refs"}:
            raise ValueError(f"Invalid grade fields for {name}")
        if type(entry["score"]) is not int or entry["score"] not in (0, 1, 2):
            raise ValueError(f"Expected an integer score from 0 to 2 for {name}")
        if not isinstance(entry["reason"], str) or not entry["reason"].strip():
            raise ValueError(f"Missing reason for {name}")
        refs = entry["evidence_refs"]
        if (not isinstance(refs, list) or not all(isinstance(r, str) for r in refs)
                or len(set(refs)) != len(refs) or not set(refs) <= self.allowed):
            raise ValueError(f"Invalid evidence references for {name}")
        for group, choices in self.groups.items():
            if choices.isdisjoint(refs):
                raise ValueError(f"Missing {group} evidence for {name}")


@dataclass(frozen=True)
class Rubric:
    sample_id: str
    view: str
    criteria: dict[str, Criterion]

    @property
    def fixed_scores(self):
        if self.view == "contributions" and "question_quality" not in self.criteria:
            return {"question_quality": dict(score=0, reason="No question node in the argument.", evidence_refs=[])}
        return {}

    def grading_tool(self):
        return tool("grade", "Score each requested dimension independently using only this sample.",
                    {key: rule.schema(key) for key, rule in self.criteria.items()})

    def validate_response(self, grades):
        """Normalize a provider response to the validated checkpoint representation."""
        return self.validate(grades)

    def validate(self, grades):
        """Bind validated tool arguments to local identifiers outside the model output."""
        if not isinstance(grades, dict) or grades.keys() != self.criteria.keys():
            raise ValueError("Expected exactly the requested grading dimensions")
        for key, rule in self.criteria.items():
            rule.validate(key, grades[key])
        return dict(rubric_version=RUBRIC_VERSION, view=self.view, sample_id=self.sample_id,
                    grades={**grades, **self.fixed_scores})


def _contribution(graph):
    criteria = {
        "groundedness": Criterion({
            "current claim": {f"current.{n.id}" for n in graph.nodes if n.role != NodeRole.QUESTION},
            "passage": {f"passage.{key}" for key in graph.passage_ids},
        }, "Check claims against their own citations. For unsupported claims cite the closest supplied passage and explain the gap."),
        "logical_coherence": Criterion({
            "current inference": {f"current.{i.id}" for i in graph.inferences},
        }, "Check the inference and its premises, conclusion and warrant."),
    }
    if graph.questions:
        criteria["question_quality"] = Criterion({
            "current question": {f"current.{n.id}" for n in graph.questions},
        }, "Consider the follow-up questions together in relation to the user's question.")
    return criteria


def _interaction(sample, graph):
    own = Argument.from_dict(sample["own_opening"])
    extra = sample.keys() - BASE_FIELDS - {"own_opening"}
    current = {f"current.{key}" for key in graph.ref_ids}
    if not extra:
        return {"self_critique": Criterion({
            "current": current, "opening": {f"opening.{key}" for key in own.ref_ids},
        }, "Compare the response with its own opening. Test whether a proposed counterexample satisfies the original conditions.")}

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
        "faithfulness": Criterion(groups, scope),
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
