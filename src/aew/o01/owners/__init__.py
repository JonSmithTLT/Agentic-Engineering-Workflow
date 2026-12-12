"""The owner dispatch table is empty. Its action keys define the served set."""

from typing import Protocol


class OwnerHandler(Protocol):
    """Identify the sole admitting owner for an action."""

    owner: str


DISPATCH: dict[str, OwnerHandler] = {}


def served() -> frozenset[str]:
    """Return the action keys in the dispatch table."""
    return frozenset(DISPATCH)
