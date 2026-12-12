"""The bound on every wait the Lead makes, and on its shell-carried reads that record a receipt (A-58 CL-04.c, as the
designer tightened it to every route).

A Lead's call that outlives its harness's foreground call is lost to it: the call ends with nothing, while the wait
or read goes on and records what it would have told the Lead (a run's end, a trigger, a message). So:

- **The cap** (:func:`cap`). Where wakes post (``harness_ops`` ``_wake_posting``, the one owner), a wait returns
  within ``lead.wake_route_wait_s`` and tells the Lead to end its turn; elsewhere, a shell-carried wait returns within
  ``wait_binding.MAX_WAIT_S`` and tells it to wait again. A bare ``aew lead session`` posts nothing: it is no-wake.
- **The requested time** (:func:`resolve`). Unset, it is the cap inside a Lead session (:func:`in_lead_session`) and
  ``OPERATOR_WAIT_S`` at the operator's own terminal; above the cap, inside a Lead session, it is lowered to the cap
  and the result says so; nan and inf are refused everywhere.
- **The wall-time bound** (:func:`remaining`, :func:`receipt_deadline`). A relayed wait, and the typed tool's wait
  over its CLI transport, is given only the time left of the cap since its client started; a relayed read that is no
  wait, until its receipt's deadline. The broker records no deferred receipt for a send later than the client's start
  plus the foreground call's lifetime, less a grace. A client that misstates its start can only lose its own
  receipt or gain one more wake.
- **The count** (:func:`count`). Every wait that returns at its cap is one line of the Lead's local telemetry.
"""

from __future__ import annotations

import math
import os
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aew import errors
from aew.harness import wait_binding

OPERATOR_WAIT_S = 600.0  # an unset --timeout at the operator's own terminal, as before the cap
WAKE, NO_WAKE = "wake", "no_wake"  # a route, as a capped result and its count line name it


@dataclass(frozen=True)
class Cap:
    """The bound on a Lead's wait on this route: ``seconds``, and whether wakes post here (``wake``), which decides the
    step a wait that reached it returns."""
    seconds: float
    wake: bool

    @property
    def route(self) -> str:
        return WAKE if self.wake else NO_WAKE

    def spelled(self) -> str:
        """``ROUTE:SECONDS``, as a broker hands a relayed wait the cap it decided (:func:`parse_cap`)."""
        return f"{self.route}:{self.seconds!r}"


def parse_cap(text: str) -> Cap:
    """The cap a broker handed a relayed wait (:meth:`Cap.spelled`). Refuses anything else, and any cap longer than
    the shell wait's maximum. The flag is one a Lead's own shell can type: its relayed child also cuts it to its
    route's own cap (:func:`cap`), so it can only shorten a wait."""
    route, _, seconds = text.partition(":")
    try:
        value = float(seconds)
    except ValueError:
        value = math.nan
    if route not in (WAKE, NO_WAKE) or not math.isfinite(value) or not 0 <= value <= wait_binding.MAX_WAIT_S:
        raise errors.UsageError(f"not a relayed cap: {text!r}", reason="wait_timeout")
    return Cap(value, route == WAKE)


def in_lead_session(env: Mapping[str, str] | None = None) -> bool:
    """Whether this process runs for a Lead session: its broker's coordinates (``AEW_LEAD_BROKER``) or the contained
    Lead's marker (``AEW_LEAD_CONTAINED``), which contained and uncontained ``aew opencode`` sessions and ``aew lead
    session`` set, and a relayed read's process carries."""
    from aew import process_kind
    from aew.harness import lead_broker

    env = os.environ if env is None else env
    return bool(env.get(lead_broker.ENV_ENDPOINT) or env.get(process_kind.LEAD_CONTAINED_ENV))


def cap(engine: Any, *, shell: bool = True) -> Cap | None:
    """The cap on this project's route now. ``shell``: the wait is carried by a shell call (a relayed or direct ``aew
    harness wait``, the typed tool's CLI transport). A typed call whose harness bounds it by a timeout AEW sets (the
    Lead's MCP server, ``timeout.execution``) passes False: where no wake posts it keeps its own bound (None)."""
    from aew.policy import execution as X

    if engine.wakes_reach_lead():
        try:
            seconds = X.wake_route_wait_s(engine.execution_policy()[0])
        except errors.AEWError:
            seconds = X.wake_route_wait_s(None)
        return Cap(float(seconds), True)
    return Cap(float(wait_binding.MAX_WAIT_S), False) if shell else None


def refuse_non_finite(requested: float | None, *, command: str = "harness wait") -> None:
    if requested is not None and not math.isfinite(requested):
        raise errors.UsageError(f"{command} refuses --timeout {requested}: pass a finite number of seconds",
                                command=command, reason="wait_timeout")


def resolve(requested: float | None, bound: Cap | None) -> tuple[float, float | None]:
    """The time a wait runs, and the time asked for when it was lowered (else None). ``bound``: the cap inside a Lead
    session, None at the operator's terminal. A non-finite request is refused (:func:`refuse_non_finite`)."""
    refuse_non_finite(requested)
    if bound is None:
        return (OPERATOR_WAIT_S if requested is None else float(requested)), None
    if requested is None:
        return bound.seconds, None
    if requested > bound.seconds:
        return bound.seconds, float(requested)
    return float(requested), None


def started_at(claimed: Any, received: float) -> float:
    """A relayed read's client start, as the broker uses it: what the client claimed, never later than when the broker
    received it (a start in the future would extend the receipt's deadline), and the receipt time if it claimed none."""
    if isinstance(claimed, (int, float)) and not isinstance(claimed, bool) and math.isfinite(claimed):
        return min(float(claimed), received)
    return received


def remaining(bound: Cap, started: float, now: float | None = None) -> float:
    """The time a relayed wait's process may still wait: the cap, less what has passed since its client started."""
    now = time.time() if now is None else now
    return max(0.0, bound.seconds - max(0.0, now - started))


def receipt_deadline(started: float) -> float:
    """The latest wall-clock time a relayed read's deferred receipt may be recorded: the client's start plus the
    foreground call's lifetime, less a grace. A send after it may have reached a call that already ended."""
    return started + wait_binding.FOREGROUND_CALL_S - wait_binding.CALL_GRACE_S


def capped_result(result: dict[str, Any], bound: Cap, lowered_from: float | None) -> dict[str, Any]:
    """``result`` with its cap stated: always the cap's route and seconds, and the time asked for when it was
    lowered."""
    stated: dict[str, Any] = {"seconds": bound.seconds, "route": bound.route}
    if lowered_from is not None:
        stated["lowered_from"] = lowered_from
    return {**result, "cap": stated}


def count(aew_root: Path, result: Mapping[str, Any], *, transport: str, session: str | None = None,
          generation: int | None = None) -> None:
    """One telemetry line for a wait that returned at its cap (``timed_out`` with a ``cap``); anything else counts
    nothing. Never raises."""
    from aew.harness import tool_calls

    stated = result.get("cap")
    if result.get("timed_out") is not True or not isinstance(stated, Mapping):
        return
    tool_calls.wait_capped(aew_root, session=session, generation=generation, route=str(stated.get("route")),
                           transport=transport, seconds=stated.get("seconds"))
