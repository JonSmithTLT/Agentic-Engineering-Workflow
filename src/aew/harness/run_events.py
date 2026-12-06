"""Harness-neutral step and delivery events in a run's event log (``events.jsonl``).

Generic readers (the engine's message delivery check) read three facts from a run's log, whatever its harness:

- :data:`STEP_STARTED` and :data:`STEP_ENDED`: a model step began or completed, carrying its id as ``step``;
- :data:`INPUT_DELIVERED`: an input the adapter posted reached the session, carrying the adapter's reference for the
  post as ``ref``.

An adapter either logs these names itself, or declares how its own logged events map onto them
(``HarnessAdapter.NEUTRAL_EVENTS``): an event name to its neutral name and the fields renamed on the way. A reader
passes every row through :func:`neutral`, so a run logged before an adapter declared its map reads the same. Only the
built-in adapters' maps are read (:func:`builtin_map`): an adapter added through ``AEW_HARNESS_ADAPTERS`` logs the
neutral names itself.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

STEP_STARTED = "harness.step.started"
STEP_ENDED = "harness.step.ended"
INPUT_DELIVERED = "harness.input.delivered"
NAMES = (STEP_STARTED, STEP_ENDED, INPUT_DELIVERED)
STEP, REF = "step", "ref"

# An adapter's own event name -> (its neutral name, {its field: the neutral field}).
EventMap = Mapping[str, tuple[str, Mapping[str, str]]]


def builtin_map() -> dict[str, tuple[str, Mapping[str, str]]]:
    """Every built-in adapter's declared map, merged. Each adapter's event names carry its own prefix, so the maps
    never collide; a collision is refused rather than resolved by order."""
    from aew.harness import registry

    merged: dict[str, tuple[str, Mapping[str, str]]] = {}
    for name in sorted(registry.BUILTIN):
        for event, target in registry.load(name).NEUTRAL_EVENTS.items():
            if event in merged and merged[event] != target:
                raise ValueError(f"harness adapters map event {event!r} differently")
            merged[event] = target
    return merged


def neutral(rows: Iterable[Mapping[str, Any]], maps: EventMap) -> list[dict[str, Any]]:
    """``rows`` with every mapped event renamed to its neutral name and its fields renamed with it; rows already in
    the neutral vocabulary, and every other row, pass through unchanged."""
    out: list[dict[str, Any]] = []
    for row in rows:
        target = maps.get(str(row.get("event")))
        if target is None:
            out.append(dict(row))
            continue
        name, fields = target
        out.append({**{fields.get(k, k): v for k, v in row.items()}, "event": name})
    return out
