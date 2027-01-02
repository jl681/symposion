"""Typed argument graphs shared by agents, messages and transcripts.

The validator checks representation invariants only. It cannot judge whether
a node faithfully captures a passage or whether a warrant is philosophically
sound.
"""

import re
from dataclasses import dataclass
from enum import Enum

from symposion.domain.profile import is_agent_identifier

ARGUMENT_SCHEMA_VERSION = 1
LOCAL_ID = re.compile(r"^[a-z][0-9]+$")
PASSAGE_ID = re.compile(r"(?<![a-zA-Z0-9_])[a-z][a-z0-9_]*_(?:s|p)\d+(?:_[a-z0-9]+)*(?![a-zA-Z0-9_])")
NODE_FIELDS = ("id", "role", "basis", "text", "citations")
INFERENCE_FIELDS = ("id", "premises", "conclusion", "warrant")


class NodeRole(str, Enum):
    THESIS = "thesis"
    PREMISE = "premise"
    ASSUMPTION = "assumption"
    QUESTION = "question"
    OBSERVATION = "observation"
    MOVE = "move"


# Published v1 arguments keep their original vocabulary.
ARGUMENT_ROLES = (NodeRole.THESIS, NodeRole.PREMISE, NodeRole.ASSUMPTION, NodeRole.QUESTION)


class ArgumentBasis(str, Enum):
    TEXTUAL = "textual"
    INTERPRETATION = "interpretation"
    APPLICATION = "application"
    DIALOGUE = "dialogue"


def is_argument_id(value):
    """Local IDs avoid the passage-ID namespace (which contains underscores)."""
    return isinstance(value, str) and LOCAL_ID.fullmatch(value) is not None


def _text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Expected nonempty {field}")
    return " ".join(value.split())


def _argument_ids(values, field, *, nonempty=False):
    if not isinstance(values, (tuple, list)):
        raise ValueError(f"Expected a list for {field}")
    if any(not is_argument_id(value) for value in values):
        raise ValueError(f"Invalid argument ID in {field}")
    values = tuple(values)
    if len(set(values)) != len(values):
        raise ValueError(f"Duplicate IDs in {field}")
    if nonempty and not values:
        raise ValueError(f"Expected at least one {field}")
    return values


def _citations(values):
    if not isinstance(values, (tuple, list)):
        raise ValueError("Expected a list for citations")
    if any(not isinstance(value, str) or not value.strip() for value in values):
        raise ValueError("Invalid citation")
    values = tuple(value.strip() for value in values)
    if len(set(values)) != len(values):
        raise ValueError("Duplicate citations")
    return values


@dataclass(frozen=True)
class ArgumentNode:
    id: str
    role: NodeRole | str
    basis: ArgumentBasis | str
    text: str
    citations: tuple[str, ...] = ()

    def __post_init__(self):
        if not is_argument_id(self.id):
            raise ValueError("Node ID must be a lowercase letter followed by digits")
        try:
            role = NodeRole(self.role)
            basis = ArgumentBasis(self.basis)
        except ValueError as exc:
            raise ValueError("Invalid node role or basis") from exc
        text = _text(self.text, "node text")
        citations = _citations(self.citations)
        if basis is ArgumentBasis.TEXTUAL and not citations:
            raise ValueError("Textual nodes require at least one citation")
        object.__setattr__(self, "role", role)
        object.__setattr__(self, "basis", basis)
        object.__setattr__(self, "text", text)
        object.__setattr__(self, "citations", citations)

    @classmethod
    def from_dict(cls, data):
        if isinstance(data, cls):
            return data
        if isinstance(data, dict) and set(data) == {*NODE_FIELDS, "addressed_to"}:
            return AddressedQuestion(**data)
        if not isinstance(data, dict) or set(data) != set(NODE_FIELDS):
            raise ValueError("Invalid argument node fields")
        return cls(**data)

    @classmethod
    def from_submission(cls, data):
        # Strict tool schemas require every key. Never persist the placeholder on claims.
        if isinstance(data, dict) and data.get("addressed_to") == "" and data.get("role") != "question":
            data = {k: v for k, v in data.items() if k != "addressed_to"}
        return cls.from_dict(data)


@dataclass(frozen=True, kw_only=True)
class AddressedQuestion(ArgumentNode):
    """Only addressed questions extend the serialized node shape."""

    addressed_to: str

    def __post_init__(self):
        super().__post_init__()
        if self.role is not NodeRole.QUESTION:
            raise ValueError("Only a question can have an addressee")
        if not is_agent_identifier(self.addressed_to):
            raise ValueError("Expected a question addressee in addressed_to")


@dataclass(frozen=True)
class Inference:
    id: str
    premises: tuple[str, ...]
    conclusion: str
    warrant: str

    def __post_init__(self):
        if not is_argument_id(self.id):
            raise ValueError("Inference ID must be a lowercase letter followed by digits")
        premises = _argument_ids(self.premises, "premises", nonempty=True)
        if not is_argument_id(self.conclusion):
            raise ValueError("Invalid conclusion ID")
        if self.conclusion in premises:
            raise ValueError("An inference cannot conclude a premise it uses")
        object.__setattr__(self, "premises", premises)
        object.__setattr__(self, "conclusion", self.conclusion)
        object.__setattr__(self, "warrant", _text(self.warrant, "warrant"))

    @classmethod
    def from_dict(cls, data):
        if isinstance(data, cls):
            return data
        if not isinstance(data, dict) or set(data) != set(INFERENCE_FIELDS):
            raise ValueError("Invalid inference fields")
        return cls(**data)


def _has_cycle(graph):
    visiting, visited = set(), set()

    def visit(node):
        if node in visiting:
            return True
        if node in visited:
            return False
        visiting.add(node)
        if any(visit(next_node) for next_node in graph[node]):
            return True
        visiting.remove(node)
        visited.add(node)
        return False

    return any(visit(node) for node in graph)


def _reaches(graph, start, goal):
    stack, seen = [start], set()
    while stack:
        node = stack.pop()
        if node == goal:
            return True
        if node in seen:
            continue
        seen.add(node)
        stack.extend(graph[node])
    return False


@dataclass(frozen=True)
class Argument:
    nodes: tuple[ArgumentNode, ...]
    inferences: tuple[Inference, ...]

    def __post_init__(self):
        if not isinstance(self.nodes, (tuple, list)) or not isinstance(self.inferences, (tuple, list)):
            raise ValueError("Expected argument nodes and inferences as lists")
        nodes = tuple(ArgumentNode.from_dict(node) for node in self.nodes)
        inferences = tuple(Inference.from_dict(inference) for inference in self.inferences)
        object.__setattr__(self, "nodes", nodes)
        object.__setattr__(self, "inferences", inferences)
        if not nodes:
            raise ValueError("Argument requires at least one node")
        if any(n.role not in ARGUMENT_ROLES for n in nodes):
            raise ValueError("Invalid node role for a strict argument")
        if not inferences:
            raise ValueError("Argument requires at least one inference")
        ids = [node.id for node in nodes] + [inference.id for inference in inferences]
        if len(set(ids)) != len(ids):
            raise ValueError("Argument IDs must be unique")
        by_id = {node.id: node for node in nodes}
        theses = [node for node in nodes if node.role is NodeRole.THESIS]
        if len(theses) != 1:
            raise ValueError("Argument requires exactly one thesis")
        thesis = theses[0]
        graph = {node.id: set() for node in nodes}
        supports_thesis = False
        for inference in inferences:
            for premise in inference.premises:
                if premise not in by_id:
                    raise ValueError(f"Unknown premise ID: {premise}")
                if by_id[premise].role is NodeRole.QUESTION:
                    raise ValueError("Questions cannot be used as inference premises")
                if premise == thesis.id:
                    raise ValueError("The thesis cannot be used as a premise")
                graph[premise].add(inference.conclusion)
            if inference.conclusion not in by_id:
                raise ValueError(f"Unknown conclusion ID: {inference.conclusion}")
            if by_id[inference.conclusion].role is NodeRole.QUESTION:
                raise ValueError("An inference cannot conclude a question")
            if inference.conclusion == thesis.id:
                supports_thesis = True
        if not supports_thesis:
            raise ValueError("The thesis must be the conclusion of an inference")
        if _has_cycle(graph):
            raise ValueError("Argument inferences must not form a cycle")
        for node in nodes:
            if node.role is NodeRole.QUESTION:
                continue
            if not _reaches(graph, node.id, thesis.id):
                raise ValueError(f"Node {node.id} does not support the thesis")
        if any(n.basis is ArgumentBasis.DIALOGUE for n in nodes):
            # A short exchange has a single public reason and no primary-source claims.
            shape = [(n.id, n.role) for n in nodes]
            if (shape[:2] != [("t1", NodeRole.THESIS), ("p1", NodeRole.PREMISE)]
                    or shape[2:] not in ([], [("q1", NodeRole.QUESTION)])
                    or any(n.basis is not ArgumentBasis.DIALOGUE or n.citations for n in nodes)
                    or any(not isinstance(q, AddressedQuestion) for q in self.questions)
                    or len(inferences) != 1 or inferences[0].id != "i1"
                    or PASSAGE_ID.search(self.render())):
                raise ValueError("Expected a short dialogue reply without passage references")
        elif not any(node.citations for node in nodes if node.role is not NodeRole.QUESTION):
            raise ValueError("Argument requires at least one citation on a non-question node")

    @classmethod
    def from_dict(cls, data):
        if isinstance(data, cls):
            return data
        if not isinstance(data, dict) or set(data) != {"nodes", "inferences"}:
            raise ValueError("Expected argument with nodes and inferences")
        if not isinstance(data["nodes"], (tuple, list)) or not isinstance(data["inferences"], (tuple, list)):
            raise ValueError("Argument nodes and inferences must be lists")
        return cls(
            tuple(ArgumentNode.from_dict(node) for node in data["nodes"]),
            tuple(Inference.from_dict(inference) for inference in data["inferences"]),
        )

    @classmethod
    def from_submission(cls, data):
        """Assign IDs only to new inference steps. Replay preserves published IDs."""
        if not isinstance(data, dict) or set(data) != {"nodes", "inferences"}:
            raise ValueError("Expected argument with nodes and inferences")
        if not isinstance(data["nodes"], list) or not isinstance(data["inferences"], list):
            raise ValueError("Argument nodes and inferences must be lists")
        nodes = tuple(ArgumentNode.from_submission(node) for node in data["nodes"])
        if any(n.basis is ArgumentBasis.DIALOGUE for n in nodes):
            raise ValueError("Corpus answers cannot submit dialogue nodes")
        occupied = {node.id for node in nodes}
        if len(occupied) != len(nodes):
            raise ValueError("Node IDs must be unique; use a new ID for each intermediate claim")
        steps = []
        index = 1
        for step in data["inferences"]:
            if not isinstance(step, dict):
                raise ValueError("Expected an inference object")
            while f"i{index}" in occupied:
                index += 1
            # Old tool calls may supply an ID. No local edge references it.
            steps.append(Inference.from_dict(dict(step, id=f"i{index}")))
            index += 1
        return cls(nodes, tuple(steps))

    @property
    def dialogue_only(self):
        return self.nodes[0].basis is ArgumentBasis.DIALOGUE

    @property
    def thesis(self):
        return next((node for node in self.nodes if node.role is NodeRole.THESIS), None)

    @property
    def main_point(self):
        """Use the public move itself when a conversational reply has no thesis."""
        return self.thesis or self.nodes[0]

    @property
    def questions(self):
        return tuple(node for node in self.nodes if node.role is NodeRole.QUESTION)

    def is_question(self, ref: str) -> bool:
        return any(q.id == ref for q in self.questions)

    def validate_endorsements(self, refs) -> tuple[str, ...]:
        """An author can endorse only distinct claims in their own graph."""
        refs = _argument_ids(refs, "endorsed_refs")
        if self.dialogue_only and any(ref != "t1" for ref in refs):
            raise ValueError("A dialogue reply can endorse only its own response")
        claims = {n.id: n.text for n in self.nodes
                  if n.role is not NodeRole.QUESTION and n.basis is not ArgumentBasis.TEXTUAL}
        if any(ref not in claims for ref in refs):
            raise ValueError("Endorse only non-textual claim nodes in this answer")
        if len({claims[ref] for ref in refs}) != len(refs):
            raise ValueError("Endorse each claim only once")
        return refs

    @property
    def ref_ids(self):
        return frozenset(node.id for node in self.nodes) | frozenset(
            inference.id for inference in self.inferences)

    @property
    def passage_ids(self):
        seen = []
        for node in self.nodes:
            for citation in node.citations:
                if citation not in seen:
                    seen.append(citation)
        return tuple(seen)

    def validate_citations(self, read_ids):
        allowed = set(read_ids)
        for node in self.nodes:
            for citation in node.citations:
                if citation not in allowed:
                    raise ValueError(f"Unread citation: {citation}")

    def render(self):
        """Return the single public text representation of this graph."""
        lines = []
        for node in self.nodes:
            cites = f" [{', '.join(node.citations)}]" if node.citations else ""
            audience = f" → {node.addressed_to}" if isinstance(node, AddressedQuestion) else ""
            lines.append(
                f"[{node.id}] {node.role.value}/{node.basis.value}{audience}{cites}: {node.text}")
        for inference in self.inferences:
            premises = ", ".join(f"[{premise}]" for premise in inference.premises)
            lines.append(
                f"[{inference.id}] inference {premises} -> [{inference.conclusion}]: "
                f"{inference.warrant}")
        return "\n".join(lines)
