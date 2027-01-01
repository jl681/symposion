"""Run a direct peer debate or delegate an explicit control to the experiment schedules."""

from symposion.mas.config import PRIMARY_TOPOLOGY, DebateConfig
from symposion.paths import PACKAGE, ROOT


def corpus_path(key, live):
    if not live:
        return PACKAGE / "data" / key
    root = ROOT / "data/processed"
    return root / key if key == "mill" else root / "classics" / key


def execute_debate(question, participants, client, topology, config, *, checkpoint=None,
                   resume=False, trace=False, on_event=None):
    """Keep the mapping-based API for experiments that supply their own model and roster."""
    participants = tuple(participants)
    agents = tuple(p.profile.agent_id for p in participants)
    settings = DebateConfig.resolve(question, agents, topology, config)
    return run_configured(settings, participants, client, checkpoint=checkpoint,
                          resume=resume, trace=trace, on_event=on_event)


def run_configured(config: DebateConfig, participants, client, *, checkpoint=None,
                   resume=False, trace=False, on_event=None):
    """Dispatch the same validated settings for CLI, web, resume and experiments."""
    participants = tuple(participants)
    if tuple(p.profile.agent_id for p in participants) != config.agents:
        raise ValueError("Participants differ from debate configuration")
    if not config.live and not (resume and checkpoint and checkpoint.debate.status == "completed"):
        raise ValueError("Model generation requires live=True. Archived scripted debates are read-only.")

    common = dict(trace=trace, checkpoint=checkpoint, resume=resume, on_event=on_event,
                  context_budget=config.context_budget)
    if config.topology == PRIMARY_TOPOLOGY:
        from symposion.mas.topology.decentralized import run_decentralized

        return run_decentralized(
            config.question, participants, client,
            structured=config.structured_arguments, matched_rounds=config.matched_rounds,
            question_addressing=config.question_addressing, explicit_targets=config.explicit_targets,
            act_responses=config.act_responses,
            peer_understanding=config.peer_understanding, dialogue_acts=config.dialogue_acts,
            belief_revision=config.belief_revision, termination=config.termination, **common)

    from symposion.mas.topology.experiments import run_control

    return run_control(config.question, participants, client, topology=config.topology,
                       matched_rounds=config.matched_rounds, **common)
