"""``SurfaceContext``: who is calling the typed surface, and through what (F15.1 plan §3.0).

Context, never authority: the engine still validates the actual credential on every mutation. It holds no secret and
is safe to log; the Lead credential travels separately, only to the runner's mutating step and the recovery escape.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

NORMAL = "normal"  # the normal Lead surface: what a model is offered by default
RECOVERY = "recovery"  # adds the generic `cli` escape (recovery, debug, conformance)
PROFILES = (NORMAL, RECOVERY)

INGRESSES = ("mcp", "cli", "direct")


@dataclass(frozen=True)
class SurfaceContext:
    lead_session: dict[str, Any] | None  # the Lead broker's whoami view ({holds, generation, session_label}), or None
    generation: int | None  # the Lead generation the caller acts for; None when it acts for none in particular
    profile: str = NORMAL  # presentation and callability only: never legality, never auto_runnable
    ingress: str = "direct"
    switches: frozenset[str] = frozenset()  # presentation snapshot; not engine authorization

    def __post_init__(self) -> None:
        if self.profile not in PROFILES:
            raise ValueError(f"unknown surface profile {self.profile!r}")
        if self.ingress not in INGRESSES:
            raise ValueError(f"unknown ingress {self.ingress!r}")

    @classmethod
    def for_session(cls, whoami: dict[str, Any], *, profile: str, ingress: str) -> SurfaceContext:
        """Inside a Lead session: the broker's view of the authority it holds."""
        session = {"holds": True, "generation": whoami["generation"], "session_label": whoami.get("session_label")}
        return cls(lead_session=session, generation=whoami["generation"], profile=profile, ingress=ingress)

    @classmethod
    def outside_session(cls, *, profile: str = NORMAL, ingress: str = "cli",
                        switches: frozenset[str] = frozenset()) -> SurfaceContext:
        """An operator's own shell (ADR-0005): no broker; the credential, if any, is checked by the engine."""
        return cls(lead_session=None, generation=None, profile=profile, ingress=ingress, switches=switches)


def switches_for(engine: Any) -> frozenset[str]:
    """Read the adopted policy through its engine owner, never the presentation environment."""
    from aew.surface.contract import MESSAGING, REQUIREMENTS

    enabled = getattr(engine, "messaging_enabled", None)
    switches = _maps_switches(engine)
    if enabled is not None and enabled():
        switches.add(MESSAGING)
    intake_enabled = getattr(engine, "requirements_intake_enabled", None)
    if intake_enabled is not None and intake_enabled():
        switches.add(REQUIREMENTS)
    return frozenset(switches)


def _maps_switches(engine: Any) -> set[str]:
    """Map options read from the adopted execution policy for this Lead session."""
    from aew.policy import execution as X
    from aew.surface.contract import MAP_PYTHON_AST, MAP_SYMBOLS, MAPS

    read = getattr(engine, "execution_policy", None)
    if read is None:
        return set()
    try:
        policy, _ = read()
    except Exception:  # noqa: BLE001 - an unreadable policy offers no map reads, as an absent key reads
        return set()
    profile = X.symbol_profile(policy)
    if profile == X.MAPS_SYMBOLS_PYTHON:
        return {MAPS, MAP_SYMBOLS, MAP_PYTHON_AST}
    if profile == X.MAPS_SYMBOLS_CTAGS:
        return {MAPS, MAP_SYMBOLS}
    return {MAPS} if X.maps_reads(policy) == X.MAPS_READS_STRUCTURAL else set()
