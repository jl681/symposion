"""Grading schema and evidence checks shared by the blind evaluations."""

import json
from dataclasses import dataclass

from symposion.models.tool_schema import tool

RUBRIC_VERSION = 1
COMMON_ANCHORS = {
    "groundedness": (
        "A central attribution contradicts the passages or lacks textual support.",
        "Some core claims are supported, but an important step or attribution overstates the text.",
        "Cited passages support the textual claims. The author labels interpretations, applications and limits.",
    ),
    "engagement": (
        "The response restates its own view or misses the target or assigned task.",
        "It addresses part of the dispute but leaves a key challenge or its consequences unresolved.",
        "It directly tests the target with reasons and explains what follows for the dispute.",
    ),
}


@dataclass(frozen=True)
class Criterion:
    """Each evidence group requires at least one reference from its set."""

    groups: dict[str, set[str]]
    guidance: str
    anchors: tuple[str, str, str] | None = None
    allow_unknown: bool = False

    @property
    def allowed(self):
        return set.union(*self.groups.values())

    def score_schema(self, name):
        levels = " ".join(f"{i} = {text}" for i, text in enumerate(self.anchors or COMMON_ANCHORS[name]))
        scores = {"type": "integer", "enum": [0, 1, 2]}
        if self.allow_unknown:
            scores = {"type": ["integer", "null"], "enum": [0, 1, 2, None]}
        return levels, scores

    def schema(self, name):
        levels, scores = self.score_schema(name)
        properties = {
            "score": scores,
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

    def valid_score(self, score):
        if score is None:
            return self.allow_unknown
        return type(score) is int and score in (0, 1, 2)

    def validate(self, name, entry):
        if not isinstance(entry, dict) or entry.keys() != {"score", "reason", "evidence_refs"}:
            raise ValueError(f"Invalid grade fields for {name}")
        if not self.valid_score(entry["score"]):
            raise ValueError(f"Invalid score for {name}")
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

    repair_scope = "Respect the listed targets even when other nodes are visible."

    @property
    def fixed_scores(self):
        """Scores supplied by the experiment without asking the judge."""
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


class EvidenceRubric(Rubric):
    """Request one typed evidence slot per group and validate the same order on replay."""

    system: str

    def request(self, data):
        return dict(messages=[dict(role="system", content=self.instructions()),
                              dict(role="user", content=json.dumps(data, ensure_ascii=False))],
                    response_format={"type": "json_object"})

    def instructions(self):
        schema = self.grading_tool()["function"]["parameters"]
        for name, rule in self.criteria.items():
            slots = {key: dict(type="string", enum=sorted(ids)) for key, ids in rule.groups.items()}
            schema["properties"][name]["properties"]["evidence_refs"] = dict(
                type="object", properties=slots, required=list(slots), additionalProperties=False)
        return self.system + "\nJSON schema\n" + json.dumps(schema, ensure_ascii=False)

    def validate_response(self, grades):
        """Convert named slots into the ordered evidence lists used by saved judge records."""
        if not isinstance(grades, dict) or grades.keys() != self.criteria.keys():
            raise ValueError("Expected the requested grading dimensions")
        normalized = {}
        for name, rule in self.criteria.items():
            entry = grades[name]
            refs = entry.get("evidence_refs") if isinstance(entry, dict) else None
            if not isinstance(refs, dict) or refs.keys() != rule.groups.keys():
                raise ValueError(f"Expected named evidence for {name}")
            normalized[name] = dict(entry, evidence_refs=[refs[k] for k in rule.groups])
        return self.validate(normalized)

    def validate(self, grades):
        result = super().validate(grades)
        for name, rule in self.criteria.items():
            refs = grades[name]["evidence_refs"]
            if len(refs) != len(rule.groups) or any(ref not in group for ref, group in zip(refs, rule.groups.values())):
                raise ValueError(f"Wrong evidence slots for {name}")
        return result
