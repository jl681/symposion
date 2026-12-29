"""Shared model-backed topology dispatch for CLI and web sessions."""

from symposion.mas.config import DebateConfig
from symposion.mas.topology.centralized import run_centralized
from symposion.mas.topology.decentralized import run_decentralized
from symposion.mas.topology.hybrid import run_hybrid
from symposion.mas.topology.independent import run_independent, run_self_critique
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
    common = dict(trace=trace, checkpoint=checkpoint, resume=resume, on_event=on_event,
                  context_budget=config.context_budget)
    args = (config.question, participants, client)
    topology = config.topology
    if not config.live and not (resume and checkpoint and checkpoint.debate.status == "completed"):
        raise ValueError("Model generation requires live=True. Archived scripted debates are read-only.")
    if topology == "decentralized":
        return run_decentralized(
            *args, **common,
            structured=config.structured_arguments, matched_rounds=config.matched_rounds,
            peer_understanding=config.peer_understanding, dialogue_acts=config.dialogue_acts,
            belief_revision=config.belief_revision, termination=config.termination)
    if topology == "independent":
        if not config.matched_rounds:
            return run_independent(*args, **common)

        openings, replies = run_self_critique(*args, **common)
        return openings, None, replies

    run = {"centralized": run_centralized, "hybrid": run_hybrid}[topology]
    return run(*args, **common)
