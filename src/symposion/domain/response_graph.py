"""Experimental response forms for paired evaluation, outside the v1 transcript format."""

from dataclasses import dataclass

from .argument import (
    PASSAGE_ID, AddressedQuestion, Argument, ArgumentBasis, ArgumentNode, NodeRole, _argument_ids, _text,
)


@dataclass(frozen=True)
class CitedResponse(Argument):
    """Keep explicitly marked context outside the connected, cited argument."""

    unknown_refs: tuple[str, ...] = ()

    def __post_init__(self):
        nodes = tuple(ArgumentNode.from_dict(n) for n in self.nodes)
        observations = [n for n in nodes if n.role is NodeRole.OBSERVATION]
        if any(n.basis is not ArgumentBasis.TEXTUAL for n in observations):
            raise ValueError("An observation requires a cited textual report")
        # The core must stand on its own. Observation IDs cannot be premises or conclusions.
        core = Argument(tuple(n for n in nodes if n.role is not NodeRole.OBSERVATION), self.inferences)
        ids = {n.id for n in observations}
        if core.dialogue_only or len(ids) != len(observations) or ids.intersection(core.ref_ids):
            raise ValueError("Expected a cited response with distinct local IDs")
        unknown = _argument_ids(self.unknown_refs, "unknown_refs")
        eligible = {n.id for n in core.nodes if n.role is not NodeRole.QUESTION
                    and n.basis is not ArgumentBasis.TEXTUAL}
        if not set(unknown) <= eligible:
            raise ValueError("Invalid unknown endorsement references")
        object.__setattr__(self, "nodes", nodes)
        object.__setattr__(self, "inferences", core.inferences)
        object.__setattr__(self, "unknown_refs", unknown)

    def validate_endorsements(self, refs):
        refs = super().validate_endorsements(refs)
        if set(refs).intersection(self.unknown_refs):
            raise ValueError("An unknown decision cannot establish endorsement")
        return refs


@dataclass(frozen=True)
class DialogueMove(Argument):
    """One speaker action, its peer attribution and reason, with no assertion of a thesis."""

    point: str
    reason: str

    def __post_init__(self):
        nodes = tuple(self.nodes)
        if (self.inferences or len(nodes) not in (1, 2)
                or not isinstance(nodes[0], ArgumentNode) or nodes[0].role is not NodeRole.MOVE
                or nodes[0].id != "m1"
                or len(nodes) == 2 and (not isinstance(nodes[1], AddressedQuestion) or nodes[1].id != "q1")
                or any(n.basis is not ArgumentBasis.DIALOGUE or n.citations for n in nodes)):
            raise ValueError("Expected one dialogue move with an optional addressed question")
        object.__setattr__(self, "nodes", nodes)
        object.__setattr__(self, "inferences", ())
        object.__setattr__(self, "point", _text(self.point, "peer point"))
        object.__setattr__(self, "reason", _text(self.reason, "reason"))
        if PASSAGE_ID.search(self.render()):
            raise ValueError("Expected a short dialogue reply without passage references")

    def render(self):
        return f"Peer point: {self.point}\n{super().render()}\nReason: {self.reason}"
