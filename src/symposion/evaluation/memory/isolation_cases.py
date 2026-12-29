"""Fixed tool responses and expected visibility for the offline MAS isolation probes."""

from dataclasses import dataclass

ACTORS = ("epictetus", "epicurus")
QUESTION = "Does pain prevent happiness?"


def marker(case, n, actor, field):
    return f"@iso-{case}-{n}-{actor}-{field}@"


def public(case, n, actor):
    fields = {marker(case, n, actor, field) for field in ("claim", "premise", "issue")}
    if n == 1:
        fields.add(marker(case, 1, "both", "agreement"))
    return fields


def visible_records(case, topology, n, actor):
    """Every issue and reading in this fixture explicitly mentions the query term."""
    if topology == "independent":
        return set()
    if topology == "centralized":
        # The speaker knows its own words but cannot see both endorsements.
        return {marker(case, 1, actor, "issue")}
    expected = {marker(case, r, a, "issue") for r in range(1, n) for a in ACTORS}
    expected.add(marker(case, 1, "both", "agreement"))
    if topology == "decentralized":
        expected.add(marker(case, n - 1, actor, "claim"))
        if n == 3:
            expected.update(marker(case, 2, actor, f) for f in ("reading", "revision"))
    return expected


@dataclass(frozen=True)
class Call:
    round_id: int
    actor: str
    tool: str
    arguments: dict
    expected: set[str]
    recalled: set[str] | None = None


def _argument(case, n, actor, citation, direct):
    nodes = [
        dict(id="t1", role="thesis", basis="interpretation",
             text=marker(case, n, actor, "claim"), citations=[]),
        dict(id="p1", role="premise", basis="textual",
             text=marker(case, n, actor, "premise"), citations=[citation]),
        dict(id="q1", role="question", basis="interpretation",
             text="Pain? " + marker(case, n, actor, "issue"), citations=[]),
    ]
    step = dict(premises=["p1"], conclusion="t1", warrant="Evidence supports this claim.")
    if n == 1:
        nodes.append(dict(id="p2", role="premise", basis="interpretation",
                          text="Pain matters. " + marker(case, 1, "both", "agreement"), citations=[]))
        step["premises"].append("p2")
    return dict(argument=dict(nodes=nodes, inferences=[step]),
                target_refs=["p1"] if direct else [], endorsed_refs=["p2"] if n == 1 else [])


def calls(case, topology, keys, *, first=1, rollback=False):
    """Specify the allowed inputs independently of the runtime's delivery and ranking rules."""
    exchange = topology == "decentralized"
    for n in range(first, 4 if exchange else 3):
        # Failed writes and their retries must produce distinguishable content.
        turn = "aborted" if rollback and n == 3 else case
        if n == 2 and topology in ("centralized", "hybrid"):
            yield Call(n, "chair", "assign_challenges", dict(
                epictetus=dict(node="p1", challenge="scope"),
                epicurus=dict(node="p1", challenge="counterexample"),
                reason=marker(case, n, "chair", "reason")),
                public(case, 1, ACTORS[0]) | public(case, 1, ACTORS[1]))

        for actor, peer in zip(ACTORS, reversed(ACTORS)):
            expected = set()
            recalled = set()
            if n > 1:
                expected = public(case, n - 1, actor)
                if topology == "centralized":
                    expected.add(marker(case, 1, peer, "premise"))
                elif topology == "hybrid":
                    expected |= public(case, 1, peer)
                elif exchange:
                    other = public(case, n - 1, peer)
                    reading = marker(turn, n, actor, "reading")
                    reason = marker(turn, n, actor, "revision")
                    goal = marker(turn, n, actor, "goal")
                    yield Call(n, actor, "read_peer", dict(
                        focus_ref="p1", thesis="Pain matters", reason=reading,
                        qualifications="", uncertainty=""), other)
                    yield Call(n, actor, "revise_belief", dict(
                        belief_id=f"1-{actor}/t1", operation="narrow" if n == 2 else "retain",
                        statement=marker(turn, n, actor, "claim") if n == 2 else "", reason=reason),
                        other | {reading, marker(case, n - 1, actor, "claim")})
                    expected |= other | {reading, reason}
                    if n == 2:
                        expected.add(marker(turn, n, actor, "claim"))
                    yield Call(n, actor, "select_act", dict(
                        act="distinguish", reason="Check the conditions.", goal=goal), expected)
                    if n == 3:
                        recalled = {marker(case, 2, actor, "reading"),
                                    marker(case, 1, "both", "agreement"),
                                    *(marker(case, 1, a, "issue") for a in ACTORS)}
                    expected = expected | recalled | {goal}

            yield Call(n, actor, "search", dict(query="pain"), expected, recalled)
            yield Call(n, actor, "read", dict(passage_id=keys[actor]), expected, recalled)
            direct = n > 1 and topology in ("decentralized", "hybrid")
            answer = _argument(turn, n, actor, keys[actor], direct)
            yield Call(n, actor, "answer", answer, expected, recalled)

        if n == 3:
            # Progress receives both staged public arguments before the atomic commit.
            visible = set().union(*(public(case if r < n else turn, r, a)
                                    for r in range(1, n + 1) for a in ACTORS))
            changes = [dict(kind="clarification", ref=f"{n}-{a}/t1", summary="Scope")
                       for a in ACTORS]
            yield Call(n, "orchestrator", "assess_progress", dict(
                relation="agreement", reason="The claims agree.", changes=changes,
                question_refs=[], unresolved_issues=[], question_for_user=""), visible)
