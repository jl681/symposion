"""Select a stable snapshot of completed turns for one agent run."""

from collections.abc import Sequence

from symposion.domain.turn import Turn


def select_history(turns: Sequence[Turn], window_size: int | None = None, *,
                   trace=False) -> tuple[Turn, ...]:
    """Keep all turns by default, or the last K complete question-answer pairs."""
    if window_size is not None and window_size < 1:
        raise ValueError("Window size must be positive")
    history = tuple(turns if window_size is None else turns[-window_size:])
    if trace:
        total = len(turns)
        omitted = total - len(history)
        selected = f"{omitted + 1}-{total}" if history else "none"
        strategy = "full" if window_size is None else f"window({window_size})"
        print(f"Memory: {strategy} | completed: {total} | selected: {selected} | omitted: {omitted}")
    return history
