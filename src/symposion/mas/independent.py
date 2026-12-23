"""Collect independent openings without publishing any messages."""

from symposion.mas.runtime import (
    OrchestrationRuntime, Participant, StageResult, prepare_agents, run_stage,
)

# Preserve imports used by earlier lessons and callers.
Opening = StageResult


def run_independent(question, participants, client, *, trace=False, script=None):
    runtime = OrchestrationRuntime(question, participants, client, topology="independent", trace=trace)
    return runtime.run_round("opening", script_for=lambda context: script).results
