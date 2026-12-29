"""Control schedules shared by explicit debate sessions and matched evaluations."""

from symposion.mas.config import CHAIRED_TOPOLOGIES


def run_control(question, participants, client, *, topology, matched_rounds,
                controlled=False, shared_plan=None, **runtime):
    """Return opening results alone or (openings, optional Chair plan, replies)."""
    if topology == "independent":
        from .independent import run_independent, run_self_critique

        if not matched_rounds:
            return run_independent(question, participants, client, **runtime)
        openings, replies = run_self_critique(question, participants, client,
                                              controlled=controlled, **runtime)
        return openings, None, replies

    if topology in CHAIRED_TOPOLOGIES:
        from .centralized import run_chaired

        return run_chaired(question, participants, client, topology=topology,
                           shared_plan=shared_plan, **runtime)

    raise ValueError(f"Unknown control topology: {topology}")
