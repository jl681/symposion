"""Build a public argument from an ordered, ID-free speaker submission."""

from collections import Counter
from dataclasses import replace

from symposion.domain.argument import Argument, ArgumentBasis, ArgumentNode, NodeRole
from symposion.domain.response_graph import CitedResponse

from .registry import InvalidAnswer


_PREFIX = {
    NodeRole.PREMISE: "p", NodeRole.ASSUMPTION: "a", NodeRole.THESIS: "t", NodeRole.OBSERVATION: "o",
}
_CLAIM_FIELDS = {"role", "basis", "text", "citations"}
_QUESTION_FIELDS = {"basis", "text", "citations", "addressed_to"}

# The fixed-case experiment changes only the input representation.
STANCES = {
    "textual": ("textual", None),
    "endorse_interpretation": ("interpretation", True),
    "consider_interpretation": ("interpretation", False),
    "endorse_application": ("application", True),
    "consider_application": ("application", False),
}
DRAFT_ISSUES = frozenset({
    "missing_decision", "invalid_decision_type", "ineligible_decision",
    "missing_stance", "invalid_stance", "mixed_fields", "disconnected",
})


class InvalidGraph(InvalidAnswer):
    """A graph construction failure eligible for correction."""

    def __init__(self, message, *, positions=(), **kwargs):
        super().__init__(f"Invalid structured argument: {message}", **kwargs)
        self.positions = positions
        self.draft_issues = {}
        self.claim_graph_error = None


def _stance_issue(item):
    if "basis" in item or "endorse" in item:
        return "mixed_fields"
    if "stance" not in item:
        return "missing_stance"
    if not isinstance(item["stance"], str) or item["stance"] not in STANCES:
        return "invalid_stance"
    return None


def _expand_claim(item, position):
    if not isinstance(item, dict) or _stance_issue(item):
        raise InvalidGraph("Expected one valid stance without basis or endorse", repair="claim", position=position)
    fields = item.copy()
    basis, decision = STANCES[fields.pop("stance")]
    fields["basis"] = basis
    if decision is not None:
        fields["endorse"] = decision
    return fields


def _premises(values, ids):
    # Positions start at one. In particular, True must never select the first claim.
    if not isinstance(values, list) or any(type(n) is not int or not 1 <= n <= len(ids) for n in values):
        raise ValueError("Draft premises must refer to earlier positions")
    if not values or len(set(values)) != len(values):
        raise ValueError("Draft support requires distinct nonempty premises")
    return [ids[n - 1] for n in values]


def _questions(questions):
    if not isinstance(questions, list):
        raise ValueError("Expected a list of draft questions")
    for number, item in enumerate(questions, 1):
        if not isinstance(item, dict):
            raise ValueError("Invalid draft question fields")
        if "addressed_to" not in item:
            raise ValueError("Each question requires addressed_to")
        if "endorse" in item:
            raise ValueError("Questions cannot be endorsed")
        if set(item) != _QUESTION_FIELDS:
            raise ValueError("Invalid draft question fields")
        yield ArgumentNode.from_submission(dict(item, id=f"q{number}", role="question"))


def _claim(item, counts, position, *, relaxed):
    if not isinstance(item, dict):
        raise InvalidGraph("Invalid draft node fields", repair="claim", position=position)
    if "addressed_to" in item:
        raise InvalidGraph("Only a question can have an addressee", repair="claim", position=position)
    if item.keys() - {"endorse", "support"} != _CLAIM_FIELDS:
        raise InvalidGraph("Invalid draft node fields", repair="claim", position=position)
    try:
        role = NodeRole(item["role"])
    except ValueError as exc:
        raise InvalidGraph("Invalid node role or basis", repair="claim", position=position) from exc
    if role is NodeRole.QUESTION:
        raise InvalidGraph("Put questions in the separate questions list", repair="claim", position=position)
    if role is NodeRole.MOVE or (role is NodeRole.OBSERVATION and not relaxed):
        raise InvalidGraph("Invalid node role or basis", repair="claim", position=position)
    if role is NodeRole.OBSERVATION and (item["basis"] != "textual" or item.get("support") != []):
        raise InvalidGraph("An observation is a cited report with empty support", repair="claim", position=position)
    counts[role] += 1
    key = f"{_PREFIX[role]}{counts[role]}"
    try:
        return ArgumentNode(key, role, item["basis"], item["text"], item["citations"])
    except ValueError as exc:
        raise InvalidGraph(str(exc), repair="claim", position=position) from exc


def _endorsements(draft, nodes, *, relaxed):
    """Collect every bad decision before spending the speaker's one correction."""
    endorsed = []
    unknown = []
    errors = {}
    for position, (item, node) in enumerate(zip(draft, nodes, strict=True), 1):
        if node.basis is ArgumentBasis.TEXTUAL:
            # A legacy explicit false is harmless. Never coerce a conflicting declaration.
            if item.get("endorse", False) is not False:
                errors[position] = "Endorse only non-textual claim nodes in this answer"
        elif relaxed and item.get("endorse", "unknown") == "unknown":
            unknown.append(node.id)
        elif type(item.get("endorse")) is not bool:
            errors[position] = "Expected a boolean endorse decision on each interpretation or application"
        elif item["endorse"]:
            endorsed.append((position, node))

    counts = Counter(node.text for _, node in endorsed)
    for position, node in endorsed:
        if counts[node.text] > 1:
            errors[position] = "Endorse each claim only once"
    if errors:
        positions = tuple(sorted(errors))
        first = positions[0]
        if len(positions) == 1:
            raise InvalidGraph(errors[first], repair="endorse", position=first)
        raise InvalidGraph(errors[first], repair="endorsements", positions=positions)
    return [node.id for _, node in endorsed], tuple(unknown)


def _support(values, ids, key):
    if not isinstance(values, list):
        raise ValueError("Invalid draft support fields")
    for reason in values:
        if not isinstance(reason, dict) or set(reason) != {"premises", "warrant"}:
            raise ValueError("Invalid draft support fields")
        premises = _premises(reason["premises"], ids)
        if not isinstance(reason["warrant"], str) or not reason["warrant"].strip():
            raise ValueError("Expected nonempty warrant")
        yield dict(premises=premises, conclusion=key, warrant=reason["warrant"])


def _disconnected(draft, *, relaxed):
    """Count unreachable claims only when the backward references are well formed."""
    theses = [i for i, item in enumerate(draft) if item.get("role") == "thesis"]
    if len(theses) != 1:
        return 0
    # In draft order every edge points backwards, so one reverse pass suffices.
    connected = set(theses)
    for i in reversed(range(len(draft))):
        try:
            for step in _support(draft[i].get("support"), range(i), i):
                if i in connected:
                    connected.update(step["premises"])
        except ValueError:
            return 0
    return sum(i not in connected and not (relaxed and item.get("role") == "observation")
               for i, item in enumerate(draft))


def draft_issues(draft, *, tagged, relaxed=False):
    """Inspect independent faults before repair. Only fixed labels and counts leave the decoder."""
    issues = Counter()
    if not isinstance(draft, list):
        return {}
    for item in draft:
        if not isinstance(item, dict):
            continue
        if tagged:
            issue = _stance_issue(item)
            if issue:
                issues[issue] += 1
        elif item.get("basis") in ("interpretation", "application"):
            if relaxed and item.get("endorse", "unknown") == "unknown":
                continue
            if "endorse" not in item:
                issues["missing_decision"] += 1
            elif type(item["endorse"]) is not bool:
                issues["invalid_decision_type"] += 1
        elif item.get("basis") == "textual" and item.get("endorse", False) is not False:
            issues["ineligible_decision"] += 1
    if all(isinstance(item, dict) for item in draft):
        count = _disconnected(draft, relaxed=relaxed)
        if count:
            issues["disconnected"] = count
    return dict(issues)


def build_argument(draft, questions, *, tagged=False, relaxed=False):
    """Number claims in draft order. Questions never occupy a support position."""
    if not isinstance(draft, list):
        raise ValueError("Expected a list of draft nodes")
    if tagged:
        if relaxed:
            raise ValueError("Choose only one experimental draft format")
        draft = [_expand_claim(item, i) for i, item in enumerate(draft, 1)]
    graph = CitedResponse if relaxed else Argument
    counts = Counter()
    nodes, ids, steps = [], [], []
    for position, item in enumerate(draft, 1):
        node = _claim(item, counts, position, relaxed=relaxed)
        try:
            steps.extend(_support(item.get("support"), ids, node.id))
        except ValueError as exc:
            raise InvalidGraph(str(exc), repair="support", position=position) from exc
        ids.append(node.id)
        nodes.append(node)

    try:
        endorsed, unknown = _endorsements(draft, nodes, relaxed=relaxed)
    except InvalidGraph as error:
        # A flag-only patch freezes the entire claim graph. Check it independently
        # while preserving the first rejection for the reliability audit.
        try:
            graph.from_submission(dict(nodes=nodes, inferences=steps))
        except ValueError as graph_error:
            error.claim_graph_error = str(graph_error)
        raise
    # Render the thesis first after resolving the speaker's draft positions.
    nodes.sort(key=lambda node: node.role is not NodeRole.THESIS)
    try:
        nodes.extend(_questions(questions))
    except ValueError as exc:
        raise InvalidGraph(str(exc), repair="questions") from exc
    argument = graph.from_submission(dict(nodes=nodes, inferences=steps))
    if unknown:
        argument = replace(argument, unknown_refs=unknown)
    return argument, argument.validate_endorsements(endorsed)
