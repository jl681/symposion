"""Select a stable snapshot of completed turns for one agent run."""

from collections.abc import Sequence

from symposion.agent.dialogue import Turn


def select_history(turns: Sequence[Turn], window_size: int | None = None) -> tuple[Turn, ...]:
    """Keep all turns by default, or the last K complete question-answer pairs."""
    if window_size is None:
        return tuple(turns)
    if window_size < 1:
        raise ValueError("Window size must be positive")
    return tuple(turns[-window_size:])
