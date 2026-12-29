"""Execute and validate one blind grade and verify saved attempts before reuse."""

import json
from collections import Counter
from http.client import HTTPException

from symposion.instrumentation import Meter

from .digest import request_digest
from .rubric import RUBRIC_VERSION


def configuration(client, jobs):
    requests = ((key, client.prepare(request)) for key, (_, request) in jobs.items())
    return dict(provider=client.provider, judge_model=client.model, rubric_version=RUBRIC_VERSION,
                requests_sha256=request_digest(requests), planned=len(jobs),
                views=Counter(view for view, _ in jobs),
                requested=sum(len(r.criteria) for r, _ in jobs.values()),
                fixed=sum(len(r.fixed_scores) for r, _ in jobs.values()))


def _unique_fields(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("Duplicate grade field")
        result[name] = value
    return result


def decode_grade(response, rubric):
    try:
        choice, = response["choices"]
        message = choice["message"]
        if (choice["finish_reason"] != "stop" or message.get("tool_calls")
                or not isinstance(message.get("content"), str)):
            raise ValueError("Incomplete judge response")
        data = json.loads(message["content"], object_pairs_hook=_unique_fields)
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise ValueError("Expected one complete JSON grade") from exc
    return rubric.validate_response(data)


def grade(client, rubric, request, *, repair=False):
    meter = Meter(client, agent_id="judge", stage=rubric.view)
    row = dict(view=rubric.view, sample_id=rubric.sample_id, rubric_version=RUBRIC_VERSION)
    if repair:
        # Repeat only the applicable reference groups. Never show rejected scores or reasons.
        groups = {name: {group: sorted(ids) for group, ids in rule.groups.items()}
                  for name, rule in rubric.criteria.items()}
        system, user = request["messages"]
        reminder = ("\nReturn the complete JSON grade. For each dimension choose ONE exact "
                    f"ID from EACH group below. No other IDs are allowed. {rubric.repair_scope}\n"
                    + json.dumps(groups))
        request = dict(request, messages=[dict(system, content=system["content"] + reminder), user])
        row["repair"] = "reference_groups_v1"
    try:
        response = meter.complete(request)
    except (OSError, HTTPException, RuntimeError, ValueError) as exc:
        row.update(error_type="request", error=str(exc))
    else:
        try:
            row.update(decode_grade(response, rubric))
        except ValueError as exc:
            row.update(error_type="validation", error=str(exc))
            choices = response.get("choices")
            choice = choices[0] if isinstance(choices, list) and choices else None
            if isinstance(choice, dict):
                row["finish_reason"] = choice.get("finish_reason")
    return dict(row, metrics=meter.report())


def completed_keys(jobs, rows):
    """Validate saved scores before skipping any paid calls."""
    done = set()
    for row in rows:
        key = (row["view"], row["sample_id"])
        if key not in jobs or key in done or row["rubric_version"] != RUBRIC_VERSION:
            raise ValueError("Unexpected or duplicate judge result")
        metrics = row["metrics"]
        if metrics["stage"] != key[0] or metrics["agent_id"] != "judge":
            raise ValueError("Mismatched judge metrics")
        if "error_type" in row:
            if ("grades" in row or row["error_type"] not in ("request", "validation")
                    or not row.get("error")):
                raise ValueError("Invalid judge error")
            continue
        rubric, _ = jobs[key]
        if not isinstance(row.get("grades"), dict):
            raise ValueError("Missing saved grades")
        supplied = {k: v for k, v in row["grades"].items() if k not in rubric.fixed_scores}
        if rubric.validate(supplied)["grades"] != row["grades"]:
            raise ValueError("Invalid fixed scores")
        done.add(key)
    return done


def load_attempts(output, config):
    if json.loads((output / "config.json").read_text(encoding="utf-8")) != config:
        raise ValueError("Judge, rubric or samples changed. Choose a new output directory.")
    rows = json.loads((output / "results.json").read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
    if not isinstance(rows, list) or any(row["metrics"]["model"] != config["judge_model"] for row in rows):
        raise ValueError("Incompatible judge records")
    return rows
