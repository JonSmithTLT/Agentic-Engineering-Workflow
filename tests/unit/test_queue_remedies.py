"""The routes a waiting integration queue entry's text names, from the facts resolved for it, and the warnings a
dependency on an upstream that cannot clear without the Lead draws: each over hand-built state."""

from __future__ import annotations

from typing import Any

import pytest
from printed_commands import SPAN

from aew.engine import dependencies as D
from aew.engine import queue_ops as Q
from aew.engine import transitions as T

AWAITING = {"work": "T-0001", "state": "AWAITING_DISPOSITION",
            "disposition": {"reason": "verification_not_clean", "detail": {"report": "EV-0009", "result": "fail"}}}


def commands(text: str) -> list[str]:
    return [c for c in SPAN.findall(text) if c.startswith("aew ")]


def test_the_states_that_wait_on_the_lead_are_derived_from_the_table():
    """Every forward edge needs a recorded reason or is a decision operation, or there is none (pinned)."""
    assert D.STALLED_STATES == {"CANCELLED", "ESCALATED", "INTERRUPTED", "REPLAN_REQUIRED", "VERIFICATION_FAILED",
                                "VERIFICATION_INCONCLUSIVE"}
    assert not T.waits_on_lead("DONE") and not T.waits_on_lead("REVIEW_FAILED")


@pytest.mark.parametrize(("ingestible", "moved"), [(True, False), (True, True), (False, False), (False, True)])
def test_a_failed_entrys_text_names_the_ingest_only_while_it_is_taken_and_the_requeue_only_when_inputs_changed(
        ingestible, moved):
    text = Q.disposal("T-0001", "Q-0001", AWAITING,
                      failed={"report": "EV-0009", "ingestible": ingestible, "moved": moved})
    named = commands(text)
    assert ("aew verify ingest T-0001 --evidence EV-0009" in named) == ingestible, text
    requeues = [c for c in named if c.startswith("aew integrate requeue T-0001")]
    assert bool(requeues) == (moved or not ingestible), text
    assert any("--to RUNNING" in c for c in named) and any("--to REPLAN_REQUIRED" in c for c in named)


def test_an_entry_not_routed_on_a_failure_names_its_requeue():
    deferred = {"work": "T-0001", "state": "DEFERRED", "disposition": {"reason": "deferred", "detail": {}}}
    text = Q.disposal("T-0001", "Q-0001", deferred, failed=None)
    assert "aew integrate requeue T-0001 --reason <reason> --prior-value DEFERRED" in commands(text)
    assert not any("verify ingest" in c for c in commands(text))


def ticket(state: str, **more: Any) -> dict[str, Any]:
    return {"kind": "ticket", "state": state, "mutating": True, **more}


def world(upstream: dict[str, dict[str, Any]], entries: dict[str, Any] | None = None) -> dict[str, Any]:
    work = {"T-0100": ticket("BLOCKED", depends_on=[{"id": "UP", "kind": "mutating"}]), **upstream}
    return {"work": work, "queue": {"lease": None, "entries": entries or {}}}


@pytest.mark.parametrize("state", sorted(D.STALLED_STATES))
def test_a_dependency_on_a_ticket_that_waits_on_the_lead_is_warned(state):
    [warning] = D.stalled_upstreams(world({"UP": ticket(state)}), "T-0100")
    assert warning.startswith("T-0100 depends on UP, "), warning


@pytest.mark.parametrize("state", ["READY", "RUNNING", "VERIFY_PENDING", "COMMIT_READY", "DONE"])
def test_a_dependency_on_a_ticket_on_its_own_path_is_not_warned(state):
    entries = {"Q-0001": {"work": "UP", "state": "QUEUED", "seq": 1}} if state == "COMMIT_READY" else None
    assert D.stalled_upstreams(world({"UP": ticket(state)}, entries), "T-0100") == []


@pytest.mark.parametrize("entry", sorted(D.STALLED_ENTRY))
def test_a_dependency_on_a_ticket_whose_entry_waits_for_the_lead_is_warned(entry):
    entries = {"Q-0001": {"work": "UP", "state": entry, "seq": 1}}
    [warning] = D.stalled_upstreams(world({"UP": ticket("COMMIT_READY")}, entries), "T-0100")
    assert f"whose integration queue entry is {entry}" in warning


def test_a_dependency_on_a_parent_reads_its_descendants_and_its_own_cancellation():
    story = {"kind": "story", "state": "READY"}
    stalled = world({"UP": story, "T-0201": ticket("ESCALATED", parent="UP"),
                     "T-0202": ticket("CANCELLED", parent="UP"), "T-0203": ticket("RUNNING", parent="UP")})
    [warning] = D.stalled_upstreams(stalled, "T-0100")
    assert "waits on its descendant T-0201, which is ESCALATED" in warning, warning
    cancelled = world({"UP": {"kind": "story", "state": "CANCELLED"}})
    [warning] = D.stalled_upstreams(cancelled, "T-0100")
    assert "which is CANCELLED" in warning
    assert D.stalled_upstreams(world({"UP": story, "T-0203": ticket("RUNNING", parent="UP")}), "T-0100") == []
