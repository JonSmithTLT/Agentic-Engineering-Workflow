"""A failed integration verification: each route the guide's recovery section prints for it runs, as printed, from the
state the entry names. The custodian routes a failing integration verifier's report to AWAITING_DISPOSITION and the
Ticket stays COMMIT_READY; every command on the entry's line is then run through the real CLI with the Lead's
credential, and each is accepted and moves the Ticket or its queue entry where the line says. The requeue is the line's
route for a lost run, and for a failed one only once the authoritative branch has moved: it is refused before that.

The failing report is ingested there with no lease (ADR-0004, amendment 2026-12-06), and the verdict lands on the
Ticket; only that report, only a ``fail``, and only on the snapshot it evaluated. A requeue onto the same inputs is
refused, whether the entry still awaits the Lead or was deferred first, and its refusal's routes run.
"""

from __future__ import annotations

import shlex
import subprocess
from pathlib import Path
from typing import Any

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
from aew.engine import queue_ops as Q
from aew.engine.coordination_ops import Coordination
from aew.engine.evidence_ops import EvidenceCommands
from aew.engine.store import Transition
from aew.errors import PendingLeadMessage
from aew.knowledge.manifest import DEFAULT_GATES
from aew.surface import lead_text, projection
from aew.surface.context import SurfaceContext

CONFIGURED = {"checks": {"unit": {"configured": True, "command": ["{python}", "-m", "pytest"]}}}
ENTRY = "**A failed integration verification**"


def printed_routes() -> list[str]:
    """The commands the recovery section prints on the failed integration verification's line, in order."""
    recovery = lead_text.document(DEFAULT_GATES, CONFIGURED).sections["recovery"].text()
    [line] = [line for line in recovery.splitlines() if ENTRY in line]
    return [span for span in SPAN.findall(line) if span.startswith("aew ")]


# Where each printed route leaves the Ticket and its queue entry: the ingest lands the failed verdict on the Ticket,
# the requeue (once the head has moved) puts the entry back in its place, each transition moves the Ticket out of
# COMMIT_READY.
OUTCOMES = {"verify ingest": ("VERIFICATION_FAILED", None), "integrate requeue": ("COMMIT_READY", "QUEUED"),
            "--to RUNNING": ("RUNNING", None), "--to REPLAN_REQUIRED": ("REPLAN_REQUIRED", None),
            "--to CANCELLED": ("CANCELLED", None)}
CTX = SurfaceContext.outside_session()


def lead(p, *argv: str) -> subprocess.CompletedProcess:
    return p.aew(*argv, env={"AEW_LEAD_TOKEN": p.token})


def advance_head(p) -> None:
    """A new commit on the authoritative branch: what a failed candidate was built on has changed."""
    (p.root / "notes").mkdir(exist_ok=True)
    (p.root / "notes" / "moved.txt").write_text("moved\n", encoding="utf-8", newline="\n")
    subprocess.run(["git", "add", "notes/moved.txt"], cwd=p.root, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-q", "-m", "move the head"], cwd=p.root, check=True, capture_output=True)


def routed(p, wid: str) -> str:
    """The report id the custodian recorded when it routed the entry."""
    return entry(p, wid)["disposition"]["detail"]["report"]


def _hints(p) -> list[str]:
    """The engine's next actions for the project, as `aew status` lists them."""
    return [str(x) for x in engine(p).status(usage=False, relay=False)["next_actions"]]


def seed(p, change: Any) -> None:
    """One plain commit of ``change`` to control state, for a state no command makes."""
    e = engine(p)
    with e.store.session() as s:
        change(s.state)
        s.commit(Transition(op="test.seed", actor={"kind": "test"}, summary="seeded"))


def test_the_recovery_entry_prints_each_route_once():
    routes = printed_routes()
    assert [next((k for k in OUTCOMES if k in route), route) for route in routes] == list(OUTCOMES), routes


def _routed_fail(p, tmp_path, monkeypatch, custody, *, result="fail", during=None):  # noqa: F811
    """Drive ``p``'s Ticket to a failed integration verification: COMMIT_READY, its entry AWAITING_DISPOSITION (or,
    for a ``pass``, VALIDATED). ``during(wid)`` runs while the verifier is still running, under the lease."""
    lab = launching(p, tmp_path, monkeypatch)
    sync = tmp_path / "sync"
    wid, report = verifying(p, tmp_path)
    lab.script("default", verifier_script(sync, result))
    out = call(p, "ticket_prepare", work_id=wid, verification_evidence=report)
    assert out["ok"], out["stopped"]
    [run] = intent(p, out)["steps"][4]["outputs"]["runs"]
    custodian = lease(p)["custodian"]
    lab.until(lambda: (sync / "ready").exists(), "wait.condition", what="the verifier to report")
    if during is not None:
        during(wid)
    (sync / "release").touch()
    lab.wait(run)
    found, routed = engine(p).custody_step(custodian, custody[custodian])
    to = "AWAITING_DISPOSITION" if result == "fail" else "VALIDATED"
    assert found == CO.ACTED and routed["routed"]["to"] == to, routed
    assert control(p)["work"][wid]["state"] == "COMMIT_READY" and entry(p, wid)["state"] == to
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
        argv = shlex.split(fill(printed.replace("<T>", wid).replace("<id>", routed(p, wid))))
        assert argv[0] == "aew"
        if "integrate requeue" in printed:  # a failed one is refused onto the same inputs, then taken once they move
            refused = p.aew(*argv[1:], env={"AEW_LEAD_TOKEN": p.token})
            assert refused.returncode != 0 and "requeue_unchanged_inputs" in refused.stdout + refused.stderr, refused
            advance_head(p)
        res = p.aew(*argv[1:], env={"AEW_LEAD_TOKEN": p.token})
        assert res.returncode == 0, f"{printed}: {res.stderr or res.stdout}"
        state, queued = next((v for k, v in OUTCOMES.items() if k in printed), (None, None))
        assert engine(p).status(wid)["work_unit"]["state"] == state  # a cancelled unit leaves the active state
        if queued:
            assert entry(p, wid)["state"] == queued
        assert_control_invariants(p)
    finally:
        lab.cleanup()


# ----------------------------------------------------------------------------------------- the ingest without a lease


def test_the_failing_report_is_projected_and_ingested_without_a_lease_and_the_verdict_lands_on_the_ticket(
        tmp_path, monkeypatch, custody):  # noqa: F811
    p = sample_project(tmp_path)
    waits: list[str] = []

    def while_verifying(wid: str) -> None:  # the lease-held text names the verifier that is running now
        state = control(p)
        [verifier] = [i for i, inv in state["invocations"].items()
                      if inv.get("custodian") == lease(p)["custodian"] and inv.get("status") == "active"]
        waits.append(verifier)
        waits.append(Q.lease_wait(state, wid))

    lab, wid = _routed_fail(p, tmp_path, monkeypatch, custody, during=while_verifying)
    try:
        verifier, wait = waits
        assert f"its integration verifier {verifier} is validating" in wait, wait
        assert lease(p) is None
        report = routed(p, wid)
        projection.clear_cache()
        found = projection.project(engine(p), CTX, wid)
        assert [d["decision"] for d in found["decisions_required"]] == ["ACCEPT_VERIFICATION"], found
        [decision] = found["decisions_required"]
        assert decision["evidence"] == [report] and decision["availability"] == "AVAILABLE", decision
        assert decision["cli_fallback"] == ["verify", "ingest", wid, "--evidence", report]
        assert "PUBLISH" not in [d["decision"] for d in found["decisions_required"]], "nothing publishes from here"
        res = lead(p, *decision["cli_fallback"])
        assert res.returncode == 0, res.stderr or res.stdout
        unit = control(p)["work"][wid]
        assert unit["state"] == "VERIFICATION_FAILED" and unit["last_verification"]["evidence"] == report
        assert not any(e["work"] == wid for e in control(p)["queue"]["entries"].values()), "the entry is retired"
        assert_control_invariants(p)
    finally:
        lab.cleanup()


def test_only_a_fail_is_ingested_without_a_lease():
    """Read from the sealed report: a pass, or any result but ``fail``, under the recorded id still needs the lease."""
    entry_ = {"work": "T-0001", "state": "AWAITING_DISPOSITION", "disposition": {
        "reason": "verification_not_clean", "detail": {"report": "EV-0009", "result": "fail"}}}
    state = {"queue": {"lease": None, "entries": {"Q-0001": entry_}}}
    ingests = EvidenceCommands._failed_at_disposition
    assert ingests(state, "T-0001", {"id": "EV-0009", "result": "fail"})
    for result in ("pass", "inconclusive", "error"):
        assert not ingests(state, "T-0001", {"id": "EV-0009", "result": result}), result
    assert not ingests(state, "T-0001", {"id": "EV-0010", "result": "fail"}), "only the recorded report"
    for other in ("QUEUED", "VALIDATED", "DEFERRED"):  # a DEFERRED entry reads the route it carries (below)
        assert not ingests({"queue": {"lease": None, "entries": {"Q-0001": {**entry_, "state": other}}}},
                           "T-0001", {"id": "EV-0009", "result": "fail"}), other
    deferred = {"work": "T-0001", "state": "DEFERRED", "disposition": {
        "reason": "deferred", "detail": {"routed": entry_["disposition"]}}}
    assert ingests({"queue": {"lease": None, "entries": {"Q-0001": deferred}}}, "T-0001",
                   {"id": "EV-0009", "result": "fail"}), "the deferral carries the route"
    lost = {**entry_, "disposition": {"reason": "verification_not_clean",
                                      "detail": {"report": None, "result": None, "why": CO.RUN_LOST}}}
    assert Q.routed_report(lost) is None, "a lost run records no report: nothing to ingest, and requeue stays open"


def test_a_passing_report_is_never_ingested_without_a_lease(tmp_path, monkeypatch, custody):  # noqa: F811
    """A clean report, even one recorded on an entry that awaits the Lead as a failure, still needs the lease: only
    the sealed report's own ``fail`` is ingested without one."""
    p = sample_project(tmp_path)
    lab, wid = _routed_fail(p, tmp_path, monkeypatch, custody, result="pass")
    try:
        report = entry(p, wid)["validated"]["report"]

        def recorded_as_failed(st: dict[str, Any]) -> None:
            e = next(e for e in st["queue"]["entries"].values() if e["work"] == wid)
            e["state"] = "AWAITING_DISPOSITION"
            e["disposition"] = {"reason": "verification_not_clean", "at": "2026-12-06T00:00:00Z",
                                "detail": {"report": report, "result": "fail"}}

        seed(p, recorded_as_failed)
        res = lead(p, "verify", "ingest", wid, "--evidence", report)
        assert res.returncode != 0 and "LEASE_NOT_HELD" in res.stdout + res.stderr, res
        assert control(p)["work"][wid]["state"] == "COMMIT_READY"
    finally:
        lab.cleanup()


def test_an_entry_routed_with_no_recorded_result_is_read_from_its_sealed_report(tmp_path, monkeypatch, custody):  # noqa: F811
    """An entry routed before the route recorded the result: whether it failed is read from the sealed report, so its
    hint and its requeue refusal name the ingest, the projection offers it, and it runs."""
    p = sample_project(tmp_path)
    lab, wid = _routed_fail(p, tmp_path, monkeypatch, custody)
    try:
        report = routed(p, wid)
        seed(p, lambda st: next(e for e in st["queue"]["entries"].values() if e["work"] == wid)[
            "disposition"]["detail"].pop("result"))
        ingest = f"aew verify ingest {wid} --evidence {report}"
        assert any(ingest in h for h in _hints(p)), _hints(p)
        res = lead(p, "integrate", "requeue", wid, "--reason", "r", "--prior-value", "AWAITING_DISPOSITION")
        assert res.returncode != 0 and "requeue_unchanged_inputs" in res.stdout + res.stderr, res
        assert ingest in res.stdout + res.stderr
        projection.clear_cache()
        found = projection.project(engine(p), CTX, wid)
        [decision] = found["decisions_required"]
        assert decision["cli_fallback"] == shlex.split(ingest)[1:] and decision["availability"] == "AVAILABLE"
        assert lead(p, *decision["cli_fallback"]).returncode == 0
        assert control(p)["work"][wid]["state"] == "VERIFICATION_FAILED"
    finally:
        lab.cleanup()


def test_a_failed_entry_deferred_is_still_ingested_and_the_projection_offers_it(tmp_path, monkeypatch, custody):  # noqa: F811
    """The defer the projection offers a failed entry leaves an exit: the deferral carries the route, and its failing
    report is offered and ingested with no lease."""
    p = sample_project(tmp_path)
    lab, wid = _routed_fail(p, tmp_path, monkeypatch, custody)
    try:
        report = routed(p, wid)
        projection.clear_cache()
        argv = projection.project(engine(p), CTX, wid)["cli_fallback"]["integrate.defer"]
        assert lead(p, *[a if a != "<reason>" else "later" for a in argv]).returncode == 0
        assert entry(p, wid)["state"] == "DEFERRED"
        projection.clear_cache()
        found = projection.project(engine(p), CTX, wid)
        [decision] = found["decisions_required"]
        assert decision["evidence"] == [report] and decision["availability"] == "AVAILABLE", decision
        assert lead(p, *decision["cli_fallback"]).returncode == 0
        assert control(p)["work"][wid]["state"] == "VERIFICATION_FAILED"
    finally:
        lab.cleanup()


def test_a_report_the_route_did_not_record_is_refused_without_a_lease(tmp_path, monkeypatch, custody):  # noqa: F811
    p = sample_project(tmp_path)
    lab, wid = _routed_fail(p, tmp_path, monkeypatch, custody)
    try:
        report = routed(p, wid)
        seed(p, lambda st: next(e for e in st["queue"]["entries"].values() if e["work"] == wid)[
            "disposition"]["detail"].update(report="EV-9999"))
        res = lead(p, "verify", "ingest", wid, "--evidence", report)
        assert res.returncode != 0 and "LEASE_NOT_HELD" in res.stdout + res.stderr, res
        assert control(p)["work"][wid]["state"] == "COMMIT_READY"
    finally:
        lab.cleanup()


def test_a_failing_report_on_a_snapshot_that_moved_is_refused(tmp_path, monkeypatch, custody):  # noqa: F811
    p = sample_project(tmp_path)
    lab, wid = _routed_fail(p, tmp_path, monkeypatch, custody)
    try:
        report = routed(p, wid)
        workspace = Path(control(p)["work"][wid]["integration"]["workspace"])
        calc = sorted(workspace.glob("calc/*.py"))[0]
        calc.write_text(calc.read_text(encoding="utf-8") + "# changed\n", encoding="utf-8", newline="\n")
        res = lead(p, "verify", "ingest", wid, "--evidence", report)
        assert res.returncode != 0 and "stale" in res.stdout + res.stderr, res
        assert control(p)["work"][wid]["state"] == "COMMIT_READY"
        # The candidate changed: the ingest refuses the report, so nothing names that ingest, and the requeue
        # (a changed input) is offered and taken, which rebuilds and revalidates.
        projection.clear_cache()
        found = projection.project(engine(p), CTX, wid)
        assert not found["decisions_required"], found["decisions_required"]
        [hint] = [h for h in _hints(p) if "its ingest is refused" in h]
        assert "verify ingest" not in hint and "stale" in hint, hint
        [requeue] = [c for c in SPAN.findall(hint) if c.startswith("aew integrate requeue")]
        assert found["cli_fallback"]["integrate.requeue"][:3] == ["integrate", "requeue", wid]
        ran = lead(p, *shlex.split(fill(requeue))[1:])
        assert ran.returncode == 0, ran.stderr or ran.stdout
        assert entry(p, wid)["state"] == "QUEUED"
    finally:
        lab.cleanup()


def test_a_failing_report_its_ingest_refuses_for_a_pending_lead_message_is_requeued(tmp_path, monkeypatch,
                                                                                     custody):  # noqa: F811
    """Whether a routed failing report is ingested is the ingest's own guard's answer, all of it: a report submitted
    while a Lead message it never accounted for was pending is refused by that guard (PENDING_LEAD_MESSAGE), so the
    projection never offers its ingest, the queue text never names it, and the requeue is offered and taken."""
    p = sample_project(tmp_path)
    lab, wid = _routed_fail(p, tmp_path, monkeypatch, custody)
    try:
        report = routed(p, wid)
        real = Coordination.report_finality

        def pending(self, state, ev):  # the finality read of a report submitted with a Lead message pending
            if ev["id"] != report:
                return real(self, state, ev)
            return PendingLeadMessage(f"{PendingLeadMessage.definition}\nHave the verifier submit again.",
                                      invocation=ev["producer"]["invocation"], report=report, messages=[],
                                      next="Have the verifier submit again"), []

        monkeypatch.setattr(Coordination, "report_finality", pending)
        failed = engine(p).routed_failure(wid)
        assert failed is not None and not failed["ingestible"], failed
        assert failed["refused"] == PendingLeadMessage.definition.splitlines()[0].rstrip("."), failed
        projection.clear_cache()
        found = projection.project(engine(p), CTX, wid)
        assert not found["decisions_required"], found["decisions_required"]
        assert found["cli_fallback"]["integrate.requeue"][:3] == ["integrate", "requeue", wid]
        [hint] = [h for h in _hints(p) if "its ingest is refused" in h]
        assert "verify ingest" not in hint and "aew integrate requeue" in hint, hint
        engine(p).integrate_requeue(token=p.token, work_id=wid, reason="the report missed a Lead message",
                                    prior_value="AWAITING_DISPOSITION")
        assert entry(p, wid)["state"] == "QUEUED"
        assert_control_invariants(p)
    finally:
        lab.cleanup()


@pytest.mark.parametrize("deferred", [False, True], ids=["awaiting", "deferred first"])
def test_a_failed_entry_is_never_requeued_onto_the_same_inputs_and_the_refusal_routes_run(
        tmp_path, monkeypatch, custody, deferred):  # noqa: F811
    p = sample_project(tmp_path)
    lab, wid = _routed_fail(p, tmp_path, monkeypatch, custody)
    try:
        report = routed(p, wid)
        state = "AWAITING_DISPOSITION"
        if deferred:
            assert lead(p, "integrate", "defer", wid, "--reason", "later", "--prior-value", state).returncode == 0
            state = "DEFERRED"
        res = lead(p, "integrate", "requeue", wid, "--reason", "try again", "--prior-value", state)
        out = res.stdout + res.stderr
        assert res.returncode != 0 and "requeue_unchanged_inputs" in out, res
        assert entry(p, wid)["state"] == state
        # The refusal names the ingest, in either state, and never the requeue it refused; the ingest runs from here.
        commands = [c for c in SPAN.findall(out) if c.startswith("aew ")]
        assert not any("integrate requeue" in c for c in commands), out
        [ingest] = [c for c in commands if c.startswith("aew verify ingest")]
        assert ingest == f"aew verify ingest {wid} --evidence {report}"
        ran = lead(p, *shlex.split(ingest)[1:])
        assert ran.returncode == 0, ran.stderr or ran.stdout
        assert control(p)["work"][wid]["state"] == "VERIFICATION_FAILED"
    finally:
        lab.cleanup()


@pytest.mark.parametrize("deferred", [False, True], ids=["awaiting", "deferred first"])
def test_a_failed_entry_is_requeued_once_the_head_has_moved(tmp_path, monkeypatch, custody, deferred):  # noqa: F811
    """The projection offers the requeue only when its own check would take it, read now: not on the inputs the
    failed candidate was built from, and as soon as the authoritative head moves."""
    p = sample_project(tmp_path)
    lab, wid = _routed_fail(p, tmp_path, monkeypatch, custody)

    def offered() -> dict[str, Any]:
        projection.clear_cache()
        return projection.project(engine(p), CTX, wid).get("cli_fallback", {})

    try:
        state = "AWAITING_DISPOSITION"
        said = Q.disposal(wid, *Q.entry_of(control(p), wid), failed=engine(p).routed_failure(wid))
        assert any(said in h for h in _hints(p)), "the hint is the same text"
        if deferred:
            assert lead(p, "integrate", "defer", wid, "--reason", "later", "--prior-value", state).returncode == 0
            state = "DEFERRED"
        assert "integrate.requeue" not in offered(), "a requeue it would refuse is never offered"
        advance_head(p)
        assert offered()["integrate.requeue"][:3] == ["integrate", "requeue", wid]
        assert any(f"may also be requeued (`aew integrate requeue {wid}" in h for h in _hints(p)), _hints(p)
        res = lead(p, "integrate", "requeue", wid, "--reason", "main moved", "--prior-value", state)
        assert res.returncode == 0, res.stderr or res.stdout
        assert entry(p, wid)["state"] == "QUEUED"
    finally:
        lab.cleanup()


def test_the_lease_not_held_remedy_of_a_failed_entry_names_its_ingest_which_runs(tmp_path, monkeypatch, custody):  # noqa: F811
    """Publishing a failed entry needs a lease: the refusal names the route its state takes, never a prepare."""
    p = sample_project(tmp_path)
    lab, wid = _routed_fail(p, tmp_path, monkeypatch, custody)
    try:
        candidate = control(p)["work"][wid]["integration"]["candidate"]
        res = lead(p, "integrate", "publish", wid, "--candidate", candidate)
        out = res.stdout + res.stderr
        assert res.returncode != 0 and "LEASE_NOT_HELD" in out, res
        assert "aew integrate prepare" not in out, out
        [ingest] = [c for c in SPAN.findall(out) if c.startswith("aew verify ingest")]
        assert lead(p, *shlex.split(ingest)[1:]).returncode == 0
        assert control(p)["work"][wid]["state"] == "VERIFICATION_FAILED"
    finally:
        lab.cleanup()
