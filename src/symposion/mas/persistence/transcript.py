"""Serialize debate results for the interactive CLI and topology experiments."""

from dataclasses import asdict

from symposion.domain.argument import ARGUMENT_SCHEMA_VERSION


def matched_stages(rows, topology, agents):
    """An opening or chair failure blocks the entire second round."""
    expected = [("opening", agent) for agent in agents]
    n = len(agents)
    if len(rows) < n or any(row["result"]["error"] for row in rows[:n]):
        return expected
    if topology in ("centralized", "hybrid"):
        expected.append(("assignment", "chair"))
        if len(rows) <= n or rows[n]["chair"]["error"]:
            return expected
    stage = {"independent": "self_critique", "decentralized": "objection"}.get(topology, "response")
    return expected + [(stage, agent) for agent in agents]


def two_round_rows(openings, plan, replies, *, question, topology, provider, live, matched_rounds):
    common = dict(question=question, topology=topology, provider=provider, live=live,
                  argument_schema_version=ARGUMENT_SCHEMA_VERSION)
    if matched_rounds:
        common["matched_rounds"] = True
    rows = []
    for round_id, results in enumerate((openings, replies), 1):
        if round_id == 2 and plan:
            row = dict(common, stage="assignment", chair=plan.transcript())
            if topology == "hybrid":
                row["assignment_ids"] = {m.payload.recipient: m.id for m in plan.messages}
            rows.append(row)
        for result in results:
            row = dict(common, stage=result.metrics["stage"], id=f"{round_id}-{result.agent_id}",
                       round_id=round_id, result=asdict(result))
            if topology == "hybrid" or (matched_rounds and topology == "independent"):
                row["inbox_ids"] = []
            if topology == "hybrid" and round_id == 2:
                task = next(m for m in plan.messages if result.agent_id in m.recipient_ids)
                row["inbox_ids"] = sorted([task.id, task.payload.source_message])
                row["target_message_id"] = task.payload.source_message
            rows.append(row)
    return rows


def exchange_row(event, *, question, provider, live, structured, matched_rounds,
                 termination=None, belief_revision=False, dialogue_acts=False, peer_understanding=False,
                 explicit_targets=False, act_responses=False):
    row = dict(question=question, topology="decentralized", protocol="structured" if structured else "text",
               argument_schema_version=ARGUMENT_SCHEMA_VERSION if structured else None,
               live=live, provider=provider, **asdict(event))
    if matched_rounds:
        row.update(matched_rounds=True, stage=event.result.metrics["stage"],
                   id=f"{event.round_id}-{event.result.agent_id}")
    if termination:
        row["termination_policy"] = asdict(termination)
    if explicit_targets:
        row["explicit_targets"] = True
    if act_responses:
        row["act_responses"] = True
    if event.termination is None:
        row.pop("termination")
    if belief_revision:
        row["belief_revision"] = True
    else:
        row.pop("beliefs_after")
        row["result"].pop("revision")
    if dialogue_acts:
        row["dialogue_acts"] = True
    else:
        row["result"].pop("decision")
        if row["message"]:
            row["message"].pop("act")
    if peer_understanding:
        row["peer_understanding"] = True
    else:
        row["result"].pop("reading")
    return row
