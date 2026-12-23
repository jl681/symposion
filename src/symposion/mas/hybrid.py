"""Two rounds with direct peer openings and a chair-selected focus."""

from symposion.mas.centralized import run_chaired


def run_hybrid(question, participants, client, *, trace=False, script_factory=None,
               checkpoint=None, resume=False, on_event=None):
    return run_chaired(question, participants, client, topology="hybrid",
                       trace=trace, script_factory=script_factory,
                       checkpoint=checkpoint, resume=resume, on_event=on_event)
