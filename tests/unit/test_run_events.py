"""Neutral run events: an adapter's own step and delivery events read as the harness-neutral ones."""

from __future__ import annotations

import pytest

from aew.harness import registry
from aew.harness import run_events as RE

MAP = {
    "x.step.started": (RE.STEP_STARTED, {"messageID": RE.STEP}),
    "x.inbox.delivered": (RE.INPUT_DELIVERED, {"inboxID": RE.REF}),
}


def test_a_mapped_event_is_renamed_with_its_fields():
    rows = [{"event": "x.step.started", "messageID": "m1", "ts": 1}]
    assert RE.neutral(rows, MAP) == [{"event": RE.STEP_STARTED, RE.STEP: "m1", "ts": 1}]


def test_neutral_and_unmapped_rows_pass_through_unchanged():
    rows = [{"event": RE.STEP_ENDED, RE.STEP: "m2"}, {"event": "x.other", "messageID": "m3"}, {"no": "event"}]
    assert RE.neutral(rows, MAP) == rows


def test_neutral_never_mutates_the_rows_it_reads():
    row = {"event": "x.inbox.delivered", "inboxID": "i1"}
    RE.neutral([row], MAP)
    assert row == {"event": "x.inbox.delivered", "inboxID": "i1"}


def test_every_builtin_map_targets_only_neutral_names():
    for event, (name, _fields) in RE.builtin_map().items():
        assert name in RE.NAMES, event


def test_two_adapters_mapping_one_event_differently_are_refused(monkeypatch):
    class A:
        NEUTRAL_EVENTS = {"shared": (RE.STEP_STARTED, {})}

    class B:
        NEUTRAL_EVENTS = {"shared": (RE.STEP_ENDED, {})}

    adapters = {"a": A, "b": B}
    monkeypatch.setattr(registry, "BUILTIN", dict.fromkeys(adapters, "unused"))
    monkeypatch.setattr(registry, "load", adapters.__getitem__)
    with pytest.raises(ValueError, match="shared"):
        RE.builtin_map()


def test_a_conflicting_event_map_is_raised_by_the_delivery_check_never_read_as_an_absent_log(monkeypatch):
    from aew.engine import coordination_ops

    def conflict():
        raise ValueError("harness adapters map event 'shared' differently")

    monkeypatch.setattr(coordination_ops.run_events, "builtin_map", conflict)
    ops = coordination_ops.Coordination.__new__(coordination_ops.Coordination)
    with pytest.raises(ValueError, match="shared"):
        ops._completed_message_step({"via": "post", "run": "r1", "transport_ref": "x", "at": "2026"}, {"r1"}, {})
