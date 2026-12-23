"""Stream a scripted debate as JSON Lines on stdout. CLI traces go to stderr."""

import json
import sys
from contextlib import redirect_stdout

from symposion.domain.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE
from symposion.knowledge.corpus import Corpus
from symposion.mas.debate import QUESTION, structured_exchange_demo
from symposion.mas.decentralized import run_decentralized
from symposion.mas.runtime import Participant
from symposion.models.client import ModelClient
from symposion.paths import PACKAGE


def main():
    output = sys.stdout
    participants = [Participant(p, Corpus(PACKAGE / "data" / p.agent_id))
                    for p in (EPICTETUS_PROFILE, EPICURUS_PROFILE)]

    def observe(event):
        print(json.dumps(event.to_dict()), file=output, flush=True)

    with redirect_stdout(sys.stderr):
        run_decentralized(QUESTION, participants, ModelClient("offline", "scripted", ""),
                          structured=True, peer_understanding=True, dialogue_acts=True,
                          belief_revision=True, script_factory=structured_exchange_demo,
                          on_event=observe)


if __name__ == "__main__":
    main()
