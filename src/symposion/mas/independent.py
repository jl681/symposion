"""Collect independent openings without publishing any messages."""

from symposion.mas.runtime import (
    OrchestrationRuntime, Participant, StageResult, prepare_agents, run_stage,
)

# Preserve imports used by earlier lessons and callers.
Opening = StageResult


def run_independent(question, participants, client, *, trace=False, script=None,
                    checkpoint=None, resume=False, on_event=None, context_budget=None):
    runtime = OrchestrationRuntime(question, participants, client, topology="independent",
                                   trace=trace, checkpoint=checkpoint, resume=resume, on_event=on_event,
                                   context_budget=context_budget)
    if runtime.restored:
        if not runtime.finished or len(runtime.restored) != 1:
            raise ValueError("Expected a completed independent opening")
        return runtime.restored[0].results
    return runtime.run_round("opening", script_for=lambda context: script, final=True).results


def run_self_critique(question, participants, client, *, trace=False, script_for=None, controlled=False,
                      checkpoint=None, resume=False, on_event=None, context_budget=None):
    """Give each independent speaker a second private turn under the same tool budget."""
    runtime = OrchestrationRuntime(question, participants, client, topology="independent",
                                   structured=True, trace=trace, context_budget=context_budget,
                                   checkpoint=checkpoint, resume=resume, on_event=on_event)
    if runtime.finished:
        if len(runtime.restored) != 2:
            raise ValueError("Expected two independent rounds")
        return runtime.restored[0].results, runtime.restored[1].results
    first = runtime.restored[0] if runtime.restored else runtime.run_round("opening", script_for=script_for)
    if not first.complete:
        return first.results, ()
    second = runtime.run_round("self_critique", script_for=script_for, controlled=controlled, final=True)
    return first.results, second.results
