"""Assemble the built-in tools in their execution order."""

from symposion.agent.actions import Answer, StructuredAnswer

from .answer import ANSWER, validate_citations
from .read import READ
from .registry import InvalidAnswer, InvalidRetrieval, ToolContext, ToolRegistry, ToolSpec
from .search import SEARCH
from .structured_answer import STRUCTURED_ANSWER, InvalidGraph, single_step_answer

__all__ = [
    "ANSWER", "DEFAULT_TOOLS", "READ", "SEARCH", "STRUCTURED_ANSWER",
    "InvalidAnswer", "InvalidGraph", "InvalidRetrieval",
    "ToolContext", "ToolRegistry", "ToolSpec",
    "single_step_answer", "tools_for", "uses_structured_answer", "validate_citations",
]

DEFAULT_TOOLS = ToolRegistry([SEARCH, READ, ANSWER])


def tools_for(profile, registry=DEFAULT_TOOLS, *, structured=False):
    """Give each speaker its own registry and the requested answer format."""
    return ToolRegistry(STRUCTURED_ANSWER if structured and spec.action is Answer else spec
                        for spec in registry)


def uses_structured_answer(registry):
    spec = registry.named("answer")
    return spec is not None and spec.action is StructuredAnswer
