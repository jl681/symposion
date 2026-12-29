"""Render a self-contained replay from prepared batches."""

import json
from importlib.resources import files


def render_html(batches: list[dict]) -> str:
    template = files(__package__).joinpath("viewer.html").read_text(encoding="utf-8")
    # Transcript text must never close the inline script element.
    data = json.dumps(batches, ensure_ascii=False).replace("<", r"\u003c")
    return template.replace("/*DATA*/", data)
