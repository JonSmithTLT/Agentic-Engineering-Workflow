"""A failed integration verification: each route the guide's recovery section prints for it runs, as printed, from the
state the entry names. The custodian routes a failing integration verifier's report to AWAITING_DISPOSITION and the
Ticket stays COMMIT_READY; every command on the entry's line is then run through the real CLI with the Lead's
credential, and each is accepted and moves the Ticket or its queue entry where the line says.
"""

from __future__ import annotations

import shlex

import pytest
from aewflow import sample_project
from invariants import assert_control_invariants
from printed_commands import SPAN, fill
from test_integration_stages import (  # noqa: F401  (`custody` is a fixture, found by name)
    control,
    custody,
    engine,
    entry,
    lease,
    verifier_script,
    verifying,
)
from test_stage_runner import call, intent, launching

from aew.engine import custody_ops as CO
from aew.knowledge.manifest import DEFAULT_GATES
from aew.surface import lead_text

CONFIGURED = {"checks": {"unit": {"configured": True, "command": ["{python}", "-m", "pytest"]}}}
ENTRY = "**A failed integration verification**"


def printed_routes() -> list[str]:
    """The commands the recovery section prints on the failed integration verification's line, in order."""
    recovery = lead_text.document(DEFAULT_GATES, CONFIGURED).sections["recovery"].text()
    [line] = [line for line in recovery.splitlines() if ENTRY in line]
    return [span for span in SPAN.findall(line) if span.startswith("aew ")]


# Where each printed route leaves the Ticket and its queue entry: the requeue puts the entry back in its place, each
# transition moves the Ticket out of COMMIT_READY.
OUTCOMES = {"integrate requeue": ("COMMIT_READY", "QUEUED"), "--to RUNNING": ("RUNNING", None),
            "--to REPLAN_REQUIRED": ("REPLAN_REQUIRED", None), "--to CANCELLED": ("CANCELLED", None)}


def test_the_recovery_entry_prints_each_route_once():
    routes = printed_routes()
    assert [next((k for k in OUTCOMES if k in route), route) for route in routes] == list(OUTCOMES), routes


def _routed_fail(p, tmp_path, monkeypatch, custody):  # noqa: F811
    """Drive ``p``'s Ticket to a failed integration verification: COMMIT_READY, its entry AWAITING_DISPOSITION."""
    lab = launching(p, tmp_path, monkeypatch)
    sync = tmp_path / "sync"
    wid, report = verifying(p, tmp_path)
    lab.script("default", verifier_script(sync, "fail"))
    out = call(p, "ticket_prepare", work_id=wid, verification_evidence=report)
    assert out["ok"], out["stopped"]
    [run] = intent(p, out)["steps"][4]["outputs"]["runs"]
    custodian = lease(p)["custodian"]
    lab.until(lambda: (sync / "ready").exists(), "wait.condition", what="the verifier to report")
    (sync / "release").touch()
    lab.wait(run)
    found, routed = engine(p).custody_step(custodian, custody[custodian])
    assert found == CO.ACTED and routed["routed"]["to"] == "AWAITING_DISPOSITION", routed
    assert control(p)["work"][wid]["state"] == "COMMIT_READY" and entry(p, wid)["state"] == "AWAITING_DISPOSITION"
    return lab, wid


@pytest.mark.parametrize("n", range(len(OUTCOMES)), ids=list(OUTCOMES))
def test_each_printed_route_is_accepted_from_a_failed_integration_verification(tmp_path, monkeypatch, custody,  # noqa: F811
                                                                              n):
    """The entry's ``n``th printed command, whatever it is, runs from the state and lands where its route says."""
    printed = (printed_routes() + [""] * n)[n]
    assert printed, "the entry prints fewer routes than it has"
    p = sample_project(tmp_path)
    lab, wid = _routed_fail(p, tmp_path, monkeypatch, custody)
    try:
        argv = shlex.split(fill(printed.replace("<T>", wid)))
        assert argv[0] == "aew"
        res = p.aew(*argv[1:], env={"AEW_LEAD_TOKEN": p.token})
        assert res.returncode == 0, f"{printed}: {res.stderr or res.stdout}"
        state, queued = next((v for k, v in OUTCOMES.items() if k in printed), (None, None))
        assert engine(p).status(wid)["work_unit"]["state"] == state  # a cancelled unit leaves the active state
        if queued:
            assert entry(p, wid)["state"] == queued
        assert_control_invariants(p)
    finally:
        lab.cleanup()
