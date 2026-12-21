"""Load the fixed, single-session memory pilot without running a model."""

import json
from dataclasses import dataclass

from symposion.agent.actions import Answer
from symposion.agent.dialogue import Turn
from symposion.agent.structured_memory import Memory, MemoryCandidate, validate_memory
from symposion.paths import PACKAGE

PILOT = PACKAGE / "data/memory_pilot.json"


@dataclass(frozen=True)
class Probe:
    id: str
    category: str
    question: str
    evidence: tuple[int, ...]
    required: str
    forbidden: str


@dataclass(frozen=True)
class Pilot:
    turns: tuple[Turn, ...]
    memories: tuple[Memory, ...]
    probes: tuple[Probe, ...]
    window_size: int
    top_k: int

    def retrieval_targets(self, probe: Probe) -> tuple[int, ...]:
        cutoff = len(self.turns) - self.window_size
        return tuple(i for i in probe.evidence if i <= cutoff)


def load_pilot(path=PILOT) -> Pilot:
    data = json.loads(path.read_text(encoding="utf-8"))
    turns = tuple(Turn(t["question"], Answer("", "", t["application"], ()))
                  for t in data["turns"])
    window, k = data["window_size"], data["top_k"]
    if type(window) is not int or not 0 < window < len(turns) or type(k) is not int or k < 1:
        raise ValueError("Invalid window or retrieval budget")

    memories = []
    for row in data["memories"]:
        i = row["turn_id"]
        if type(i) is not int or not 1 <= i <= len(turns):
            raise ValueError("Invalid source turn")
        candidate = MemoryCandidate(**{key: v for key, v in row.items() if key != "turn_id"})
        memories.append(validate_memory(candidate, turns[i - 1], turn_id=i))

    # Turn IDs uniquely identify reference memories in this pilot.
    ids = {m.turn_id for m in memories}
    if len(ids) != len(memories):
        raise ValueError("Ambiguous reference memory per turn")
    probes = {}
    for row in data["probes"]:
        probe = Probe(**{**row, "evidence": tuple(row["evidence"])})
        if probe.id in probes or not all(s.strip() for s in (
            probe.id, probe.category, probe.question, probe.required, probe.forbidden
        )):
            raise ValueError(f"Invalid or duplicate probe: {probe.id}")
        evidence = probe.evidence
        if (any(type(i) is not int or i not in ids for i in evidence)
                or len(set(evidence)) != len(evidence)
                or (not evidence) != (probe.category == "abstention")):
            raise ValueError(f"Invalid evidence: {probe.id}")
        probes[probe.id] = probe
    return Pilot(turns, tuple(memories), tuple(probes.values()), window, k)


if __name__ == "__main__":
    pilot = load_pilot()
    print(f"{len(pilot.turns)} turns | {len(pilot.memories)} references | "
          f"{len(pilot.probes)} probes | window={pilot.window_size} | K={pilot.top_k}")
    for p in pilot.probes:
        print(f"{p.id} {p.category} | evidence={p.evidence} | "
              f"retrieval targets={pilot.retrieval_targets(p)}")
