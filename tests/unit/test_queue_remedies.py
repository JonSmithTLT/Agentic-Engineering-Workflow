"""The routes a waiting integration queue entry's text names, from the facts resolved for it, and the warnings a
dependency on an upstream that cannot clear without the Lead draws: each over hand-built state."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from invariants import queue_violations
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
    refused = None if ingestible else "a Lead message the report did not account for is pending"
    text = Q.disposal("T-0001", "Q-0001", AWAITING,
                      failed={"report": "EV-0009", "ingestible": ingestible, "refused": refused, "moved": moved})
    named = commands(text)
    assert ingestible or f"its ingest is refused ({refused})" in text, "the cause stated is the ingest's own refusal"
    assert "changed" not in text, text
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


def blocked_on(reason: str) -> dict[str, Any]:
    return ticket("BLOCKED", depends_on=[{"id": "UP", "kind": "mutating"}],
                  blocked_by=[{"kind": "dependency", "id": "UP", "reason": reason}])


def control(work: dict[str, Any], entries: dict[str, Any]) -> dict[str, Any]:
    return {"schema": "aew/control/v2", "work": work, "invocations": {}, "counters": {"queue_entry": len(entries)},
            "queue": {"next_seq": len(entries) + 1, "lease": None, "entries": entries}}


@pytest.mark.parametrize(("up", "entry", "reason"), [
    ("COMMIT_READY", "LEASED", "not_integrated (LEASED)"),
    ("COMMIT_READY", None, "not_integrated"),
    ("INTERRUPTED", None, "not_done (INTERRUPTED)"),
    ("DONE", None, "not_integrated (QUEUED)"),  # left to the dependency check of the commit that published it
])
def test_a_refreshed_blocker_names_where_its_upstream_stands_now(up, entry, reason):
    entries = {"Q-0001": {"work": "UP", "state": entry, "seq": 1}} if entry else {}
    state = control({"T-0100": blocked_on("not_integrated (QUEUED)"), "UP": ticket(up)}, entries)
    D.refresh_queue_reasons(state, "UP")
    assert state["work"]["T-0100"]["blocked_by"][0]["reason"] == reason


@pytest.mark.parametrize("leg", ["enqueued", "retired by an interrupt"])
def test_the_queue_sync_refreshes_the_blockers_of_each_ticket_it_enqueues_or_retires(leg):
    """The finalizer every transaction runs enqueues a Ticket that became COMMIT_READY, and retires the entry of one
    that left it (a takeover interrupting the run its phase waited on): either way the dependent's blocker follows,
    in the same commit."""
    if leg == "enqueued":
        state = control({"T-0100": blocked_on("not_integrated"), "UP": ticket("COMMIT_READY")}, {})
        want = "not_integrated (QUEUED)"
    else:
        entries = {"Q-0001": {"work": "UP", "state": "QUEUED", "seq": 1, "attempts": []}}
        state = control({"T-0100": blocked_on("not_integrated (QUEUED)"), "UP": ticket("INTERRUPTED")}, entries)
        want = "not_done (INTERRUPTED)"
    Q.Queue(None, invocations=None).sync(state)  # type: ignore[arg-type]  (no lease: neither port is read)
    assert state["work"]["T-0100"]["blocked_by"][0]["reason"] == want
    assert not [v for v in queue_violations(Path("."), state) if "blocker" in v]


def test_the_invariant_flags_a_bare_blocker_whose_upstream_has_a_live_entry():
    entries = {"Q-0001": {"work": "UP", "state": "QUEUED", "seq": 1, "attempts": [], "rebuilds_used": 0,
                          "commit_ready_seq": 0, "disposition": None}}
    state = control({"T-0100": blocked_on("not_integrated"), "UP": ticket("COMMIT_READY")}, entries)
    assert [v for v in queue_violations(Path("."), state) if "blocker" in v] == [
        "T-0100's blocker says UP is not integrated with no entry, but its entry is QUEUED"]
