"""Resolve debate rules independently of command-line, HTTP and SQLite adapters."""

from dataclasses import dataclass

from symposion.domain.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE, MILL_PROFILE
from symposion.mas.deliberation.termination import TerminationPolicy
from symposion.mas.memory.context_budget import (
    MEMORY_OPTIONS, ContextBudget, budget_from_config, memory_options,
)
from symposion.models.client import ENDPOINTS


PROFILES = {p.agent_id: p for p in (EPICTETUS_PROFILE, EPICURUS_PROFILE, MILL_PROFILE)}
QUESTION = "Can a perfectly virtuous person be happy despite lifelong suffering?"
PRIMARY_TOPOLOGY = "decentralized"
CHAIRED_TOPOLOGIES = ("centralized", "hybrid")
TOPOLOGIES = ("independent", PRIMARY_TOPOLOGY, *CHAIRED_TOPOLOGIES)
_PRIMARY_FEATURES = ("structured_arguments", "peer_understanding", "dialogue_acts", "belief_revision")
DEFAULT_AGENTS = ("epictetus", "epicurus")
DEFAULT_PROVIDER = "deepseek"

FLAGS = ("matched_rounds", "dynamic_termination", "belief_revision", "dialogue_acts",
         "peer_understanding", "structured_arguments", "live")
OPTIONS = ("provider", "model", "min_rounds", "max_rounds", *FLAGS, *MEMORY_OPTIONS)
_PROTOCOL_OPTIONS = {"question_addressing", "explicit_targets", "act_responses"}

# Validate each requested capability against its immediate prerequisite.
_PREREQUISITES = (
    ("dynamic_termination", "dialogue_acts"),
    ("belief_revision", "dialogue_acts"),
    ("dialogue_acts", "peer_understanding"),
    ("peer_understanding", "structured_arguments"),
)


def validate_exchange(flags):
    """Also guard direct, low-level calls that bypass the CLI and web adapters."""
    for feature, required in _PREREQUISITES:
        if flags[feature] and not flags[required]:
            raise ValueError(f"--{feature.replace('_', '-')} requires --{required.replace('_', '-')}")
    if flags["matched_rounds"] and (not flags["structured_arguments"] or flags["peer_understanding"]):
        raise ValueError("Matched rounds require fixed structured exchange without peer reading")


@dataclass(frozen=True, kw_only=True)
class DebateConfig:
    """Effective settings for one debate. Transport, credentials and paths stay outside."""

    question: str
    agents: tuple[str, ...]
    topology: str
    provider: str
    model: str | None
    live: bool
    matched_rounds: bool
    structured_arguments: bool
    peer_understanding: bool
    dialogue_acts: bool
    belief_revision: bool
    termination: TerminationPolicy | None
    context_budget: ContextBudget | None
    question_addressing: bool = False
    explicit_targets: bool = False
    act_responses: bool = False

    def __post_init__(self):
        if any(type(value) is not bool for value in self.flags().values()):
            raise ValueError("Expected boolean debate flags")
        if self.termination is not None and not isinstance(self.termination, TerminationPolicy):
            raise ValueError("Expected a termination policy")
        if self.context_budget is not None and not isinstance(self.context_budget, ContextBudget):
            raise ValueError("Expected a context budget")
        if self.topology not in TOPOLOGIES:
            raise ValueError("Unknown debate topology")
        if not isinstance(self.question, str) or not self.question.strip():
            raise ValueError("Expected a nonempty question")
        if not isinstance(self.agents, tuple) or not all(isinstance(key, str) for key in self.agents):
            raise ValueError("Expected a tuple of agent IDs")
        if len(self.agents) < 2 or len(set(self.agents)) != len(self.agents):
            raise ValueError("Expected at least two distinct agents")
        if any(key not in PROFILES for key in self.agents):
            raise ValueError("Unknown debate agent")
        if len(self.agents) != 2 and (self.topology != "independent" or self.matched_rounds):
            raise ValueError("Exchange and matched rounds require two speakers")
        if not isinstance(self.provider, str) or self.provider not in ENDPOINTS:
            raise ValueError("Unknown provider")
        if self.model is not None and not isinstance(self.model, str):
            raise ValueError("Invalid model")
        validate_exchange(self.flags())
        if self.peer_understanding and self.topology != PRIMARY_TOPOLOGY:
            raise ValueError("Peer reading requires decentralized exchange")
        if self.opening_only and self.structured_arguments:
            raise ValueError("--structured-arguments requires exchange or --matched-rounds")
        if self.topology in CHAIRED_TOPOLOGIES and not self.structured_arguments:
            raise ValueError("The chair requires structured arguments")
        if type(self.question_addressing) is not bool:
            raise ValueError("Expected a boolean question addressing flag")
        if self.question_addressing and (
                self.topology != PRIMARY_TOPOLOGY or not self.structured_arguments or self.matched_rounds):
            raise ValueError("Question addressing requires a direct structured debate")
        if type(self.explicit_targets) is not bool or (self.explicit_targets and not self.dialogue_acts):
            raise ValueError("Explicit targets require dialogue acts")
        if type(self.act_responses) is not bool or (
                self.act_responses and not (self.explicit_targets and self.question_addressing)):
            raise ValueError("Act-aware responses require explicit targets and addressed questions")

    @property
    def opening_only(self) -> bool:
        return self.topology == "independent" and not self.matched_rounds

    @classmethod
    def for_launch(cls, question, agents, options):
        """Start a Decentralized debate with the same defaults across public entry points."""
        selected = dict(options)
        if _PROTOCOL_OPTIONS.intersection(selected):
            raise ValueError("Unknown debate options")
        if selected.get("matched_rounds"):
            if selected.get("structured_arguments") is False:
                raise ValueError("--matched-rounds requires --structured-arguments")
        else:
            # An explicit opt-out also disables defaults that depend on that step.
            for feature in _PRIMARY_FEATURES:
                if not selected.setdefault(feature, True):
                    break
            selected["question_addressing"] = selected["structured_arguments"]
            selected["explicit_targets"] = selected.get("dialogue_acts", False)
            selected["act_responses"] = selected["explicit_targets"]
        return cls.resolve(question, agents, PRIMARY_TOPOLOGY, selected)

    @classmethod
    def resolve(cls, question, agents, topology, options):
        """Validate effective settings for the runtime, historical sessions and experiments."""
        if set(options).difference(OPTIONS, _PROTOCOL_OPTIONS):
            raise ValueError("Unknown debate options")
        flags = {key: options.get(key, False) for key in FLAGS}
        if any(type(value) is not bool for value in flags.values()):
            raise ValueError("Expected boolean debate flags")
        if flags["matched_rounds"] or topology in CHAIRED_TOPOLOGIES:
            flags["structured_arguments"] = True
        limits = {k: options[k] for k in ("min_rounds", "max_rounds") if options.get(k) is not None}
        dynamic = flags.pop("dynamic_termination")
        if limits and not dynamic:
            raise ValueError("Round limits require --dynamic-termination")
        return cls(question=question, agents=tuple(agents), topology=topology,
                   provider=options.get("provider", DEFAULT_PROVIDER), model=options.get("model"),
                   termination=TerminationPolicy(**limits) if dynamic else None,
                   context_budget=budget_from_config(options),
                   question_addressing=options.get("question_addressing", False),
                   explicit_targets=options.get("explicit_targets", False),
                   act_responses=options.get("act_responses", False), **flags)

    def flags(self) -> dict:
        return dict(live=self.live, matched_rounds=self.matched_rounds,
                    structured_arguments=self.structured_arguments, peer_understanding=self.peer_understanding,
                    dialogue_acts=self.dialogue_acts, belief_revision=self.belief_revision,
                    dynamic_termination=self.termination is not None)

    def options(self, model: str) -> dict:
        """Keep the original flat session schema and pin the resolved model and limits."""
        data = dict(provider=self.provider, model=model, **self.flags(),
                    min_rounds=self.termination.min_rounds if self.termination else None,
                    max_rounds=self.termination.max_rounds if self.termination else None,
                    **memory_options(self.context_budget))
        # Pin protocol changes for resume, without exposing launch switches.
        if self.question_addressing:
            data["question_addressing"] = True
        if self.explicit_targets:
            data["explicit_targets"] = True
        if self.act_responses:
            data["act_responses"] = True
        return data

    @classmethod
    def from_saved(cls, debate):
        """Validate persisted inputs without silently enabling missing debate capabilities."""
        data = debate.config
        keys = set(data) - _PROTOCOL_OPTIONS
        if keys == set(OPTIONS).difference(MEMORY_OPTIONS):
            data = dict(data, **memory_options(None))
            keys.update(MEMORY_OPTIONS)
        if keys != set(OPTIONS) or not isinstance(data["model"], str):
            raise ValueError("Missing or invalid saved debate configuration")
        if data["live"] and not data["model"].strip():
            raise ValueError("Missing model in saved live debate")
        if data["matched_rounds"] and not data["structured_arguments"]:
            raise ValueError("Missing structured arguments in saved matched debate")
        agents = tuple(p.profile.agent_id for p in debate.participants)
        config = cls.resolve(debate.question, agents, debate.topology, data)
        if any(data[k] != v for k, v in memory_options(config.context_budget).items()):
            raise ValueError("Missing effective memory limits in saved configuration")
        return config
