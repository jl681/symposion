"""Two rounds with direct peer openings and a chair-selected focus."""

from symposion.mas.topology.centralized import run_chaired


def run_hybrid(question, participants, client, *, trace=False,
               checkpoint=None, resume=False, on_event=None, context_budget=None):
    return run_chaired(question, participants, client, topology="hybrid",
                       trace=trace,
                       checkpoint=checkpoint, resume=resume, on_event=on_event, context_budget=context_budget)
