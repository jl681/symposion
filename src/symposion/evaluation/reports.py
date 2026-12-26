"""Shared summaries and JSON writes for evaluation runs."""

import json

GROUPS = ("full", "window", "recall")


def usage(metrics):
    def total(key):
        values = [m[key] for m in metrics]
        return None if None in values else sum(values)

    return dict(llm_calls=total("llm_calls"), request_errors=total("request_errors"),
                input_tokens=total("input_tokens"), output_tokens=total("output_tokens"),
                llm_ms=round(total("llm_ms"), 2))


def summarize(rows):
    scores = {}
    for group in GROUPS:
        subset = [r for r in rows if r["group"] == group]
        grades = [r["grade"] for r in subset if "grade" in r]
        passed = sum(g["passed"] for g in grades)
        scores[group] = dict(total=len(subset), answered=sum("answer" in r for r in subset),
                             agent_errors=sum("agent_error" in r for r in subset),
                             citation_errors=sum(r.get("failure") == "citation" for r in subset),
                             judge_errors=sum("judge_error" in r for r in subset),
                             graded=len(grades), passed=passed,
                             pass_rate_graded=passed / len(grades) if grades else None)
    return scores


def write_json(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)
