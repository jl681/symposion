"""Collect independent openings without publishing any messages."""

from symposion.mas.runtime import OrchestrationRuntime


def run_independent(question, participants, client, *, trace=False,
                    checkpoint=None, resume=False, on_event=None, context_budget=None):
    runtime = OrchestrationRuntime(question, participants, client, topology="independent",
                                   trace=trace, checkpoint=checkpoint, resume=resume, on_event=on_event,
                                   context_budget=context_budget)
    if runtime.restored:
        if not runtime.finished or len(runtime.restored) != 1:
            raise ValueError("Expected a completed independent opening")
        return runtime.restored[0].results
    return runtime.run_round("opening", final=True).results


def run_self_critique(question, participants, client, *, trace=False, controlled=False,
                      checkpoint=None, resume=False, on_event=None, context_budget=None):
    """Give each independent speaker a second private turn under the same tool budget."""
    runtime = OrchestrationRuntime(question, participants, client, topology="independent",
                                   structured=True, trace=trace, context_budget=context_budget,
                                   checkpoint=checkpoint, resume=resume, on_event=on_event)
    if runtime.finished:
        if len(runtime.restored) != 2:
            raise ValueError("Expected two independent rounds")
        return runtime.restored[0].results, runtime.restored[1].results
    first = runtime.restored[0] if runtime.restored else runtime.run_round("opening")
    if not first.complete:
        return first.results, ()
    second = runtime.run_round("self_critique", controlled=controlled, final=True)
    return first.results, second.results
