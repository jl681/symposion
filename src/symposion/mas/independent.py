"""Collect independent openings without publishing any messages."""

from symposion.mas.runtime import (
    OrchestrationRuntime, Participant, StageResult, prepare_agents, run_stage,
)

# Preserve imports used by earlier lessons and callers.
Opening = StageResult


def run_independent(question, participants, client, *, trace=False, script=None):
    runtime = OrchestrationRuntime(question, participants, client, topology="independent", trace=trace)
    return runtime.run_round("opening", script_for=lambda context: script).results


def run_self_critique(question, participants, client, *, trace=False, script_for=None, controlled=False):
    """Give each independent speaker a second private turn under the same tool budget."""
    runtime = OrchestrationRuntime(question, participants, client, topology="independent",
                                   structured=True, trace=trace)
    first = runtime.run_round("opening", script_for=script_for)
    if not first.complete:
        return first.results, ()
    second = runtime.run_round("self_critique", script_for=script_for, controlled=controlled)
    return first.results, second.results
