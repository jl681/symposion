"""Persist historical debate settings without exposing a launch option for them."""

from contextlib import redirect_stdout
from io import StringIO

from symposion.knowledge.corpus import Corpus
from symposion.mas.config import DEFAULT_AGENTS, PROFILES, QUESTION, DebateConfig
from symposion.mas.persistence.checkpoint import RoundCheckpoint
from symposion.mas.persistence.storage import StoredParticipant
from symposion.mas.runner import run_configured
from symposion.mas.runtime import Participant
from symposion.paths import PACKAGE
from tests.fixtures.model import local_model


def seed_debate(store, name, topology, *, stop_after=None, **options):
    """Create a local session, optionally stopping after a committed round (zero for a fresh roster)."""
    agents = options.pop("agents", DEFAULT_AGENTS)
    options.setdefault("live", True)
    config = DebateConfig.resolve(QUESTION, agents, topology, options)
    client = local_model()
    roster = tuple(Participant(PROFILES[key], Corpus(PACKAGE / "data" / key)) for key in agents)
    participants = tuple(StoredParticipant(p.profile, str(p.corpus.directory)) for p in roster)
    saved = store.create(name, QUESTION, topology, participants, config=config.options(client.model))
    if stop_after == 0:
        return saved

    class Paused(Exception):
        pass

    class Checkpoint(RoundCheckpoint):
        def commit(self, batch, *args, **kwargs):
            super().commit(batch, *args, **kwargs)
            if batch.contexts[0].round_id == stop_after:
                raise Paused

    try:
        with redirect_stdout(StringIO()):
            run_configured(config, roster, client, checkpoint=Checkpoint(store, name))
    except Paused:
        return store.load(name)
    result = store.load(name)
    if stop_after is not None or result.status != "completed":
        raise AssertionError(f"Failed to seed {name} with stop_after={stop_after}")
    return result
