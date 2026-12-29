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


def write_json(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)
