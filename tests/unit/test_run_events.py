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

    monkeypatch.setattr(registry, "builtin_adapters", lambda: [("a", A), ("b", B)])
    with pytest.raises(ValueError, match="shared"):
        RE.builtin_map()


@pytest.mark.parametrize("logged", [True, False])
def test_a_conflicting_event_map_is_raised_by_the_delivery_check_never_read_as_an_absent_log(
        tmp_path, monkeypatch, logged):
    from types import SimpleNamespace

    from aew.engine import coordination_ops
    from aew.harness import runlog

    def conflict():
        raise ValueError("harness adapters map event 'shared' differently")

    if logged:  # a readable log, and none at all: each reaches the read the error was once swallowed in
        log = runlog.run_dir(tmp_path, "r1") / "events.jsonl"
        log.parent.mkdir(parents=True)
        log.write_text('{"event": "harness.step.ended", "at": "2100-01-01T00:00:00Z"}\n')
    monkeypatch.setattr(coordination_ops.run_events, "builtin_map", conflict)
    ops = coordination_ops.Coordination.__new__(coordination_ops.Coordination)
    ops.k = SimpleNamespace(aew_root=tmp_path)
    with pytest.raises(ValueError, match="shared"):
        ops._completed_message_step({"via": "post", "run": "r1", "transport_ref": "x", "at": "2026"}, {"r1"}, {})
