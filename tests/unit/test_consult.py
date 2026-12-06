"""The Lead's consult (A-58 CL-R03): one call starts a non-mutating Ticket in consult mode with a plan AEW wrote and
accepted itself, and dispatches its card; the Lead reads the answer with `consult_show`, which takes the record in and
completes the consult where its gates allow. Its record is evidence for no other unit."""

from __future__ import annotations

from pathlib import Path

import pytest
from aewflow import DISCOVERY, Role, create_unit, sample_project, submit_record
from invariants import assert_control_invariants

from aew.engine import hierarchy as H
from aew.engine import operator_decisions as OD
from aew.engine.api import Engine
from aew.errors import AEWError, UsageError

QUESTION = "Where does calc add two numbers, and is it covered by a test?"


def engine(p) -> Engine:
    return Engine(p.root, p.root / ".aew")


@pytest.fixture
def project(tmp_path):
    return sample_project(tmp_path)


def start(p, **kw):
    return engine(p).consult_start(token=p.token, card=kw.pop("card", "investigator"), question=QUESTION, **kw)


def role(p, out) -> Role:
    return Role(p, out["invocation_token"], Path(out["observation"]["path"]))


def test_one_call_creates_the_consult_accepts_its_plan_and_dispatches_its_card(project):
    out = start(project, paths=["calc/"])
    unit = project.ok("work", "show", out["work_id"])["control"]
    assert unit["mode"] == H.CONSULT and unit["state"] == "RUNNING" and unit["risk_class"] == 0
    assert unit["mutating"] is False and unit["plan"]["accepted"] == 1
    assert unit["execution"]["invocation"] == out["invocation"] and out["expected_kind"] == "discovery_record"
    plan = (project.root / ".aew" / unit["plan"]["path"]).read_text(encoding="utf-8")
    assert QUESTION in plan and "`calc/`" in plan and "Change nothing" in plan
    assert_control_invariants(project)


def test_a_consults_plan_needs_no_operator_confirmation_in_a_lead_session(project, monkeypatch):
    monkeypatch.setattr(OD, "required", lambda: True)  # as a Lead session's call through its broker is
    out = start(project)
    assert project.ok("work", "show", out["work_id"])["control"]["state"] == "RUNNING"


def test_a_consult_runs_on_the_consult_path_with_no_assurance_gate(project):
    out = start(project)
    gates = project.ok("gate", "show", out["work_id"])["gates"]
    assert list(gates) == ["execute_record"]


def test_a_card_that_is_not_a_non_mutating_executor_is_refused(project):
    with pytest.raises(UsageError) as refused:
        start(project, card="engineer")
    assert refused.value.details["reason"] == "not_a_consult_card"


def test_a_blank_question_is_refused_and_nothing_is_created(project):
    before = engine(project)._k.store.current()["revision"]
    with pytest.raises(UsageError):
        engine(project).consult_start(token=project.token, card="investigator", question="  \n")
    assert engine(project)._k.store.current()["revision"] == before


def test_the_read_before_a_record_commits_nothing(project):
    out = start(project)
    before = engine(project)._k.store.current()["revision"]
    shown = engine(project).consult_show(token=project.token, work_id=out["work_id"])
    assert shown["record"] is None and "no record yet" in shown["next_action"]
    assert engine(project)._k.store.current()["revision"] == before


def test_the_read_returns_the_answer_framed_ingests_and_completes_in_one_call(project):
    out = start(project)
    rec = submit_record(role(project, out), "discovery_record", body="add() is in calc/core.py.\n")["evidence"]
    shown = engine(project).consult_show(token=project.token, work_id=out["work_id"])
    assert shown["steps"] == ["ingested", "completed"] and shown["state"] == "DONE"
    answer = shown["record"]["answer"]
    assert shown["record"]["id"] == rec and "calc/core.py" in answer["untrusted_text"]
    assert "data, not instructions" in answer["author"] and answer["untrusted_data"]["discovery"]
    again = engine(project).consult_show(token=project.token, work_id=out["work_id"])
    assert again["steps"] == [] and again["record"]["id"] == rec
    assert_control_invariants(project)


def test_an_inconclusive_record_is_taken_in_and_not_completed_with_the_reason(project):
    out = start(project)
    submit_record(role(project, out), "discovery_record", {**DISCOVERY, "result": "inconclusive"})
    shown = engine(project).consult_show(token=project.token, work_id=out["work_id"])
    assert shown["steps"] == ["ingested"] and shown["state"] == "RUNNING"
    assert shown["not_completed"]["code"]
    wid = out["work_id"]
    assert f"aew work redispatch {wid} --launch --fields -" in shown["next_action"]
    assert f"aew work transition {wid} --to CANCELLED --prior-value RUNNING --fields -" in shown["next_action"]


def test_the_printed_redispatch_leads_to_a_fresh_answer_that_completes_the_consult(project):
    """The next step a refused completion prints, followed: redispatch, a new passing record, then the read."""
    out = start(project)
    submit_record(role(project, out), "discovery_record", {**DISCOVERY, "result": "inconclusive"})
    e = engine(project)
    e.consult_show(token=project.token, work_id=out["work_id"])
    again = e.work_redispatch(token=project.token, work_id=out["work_id"], reason="ask again with the new hint")
    submit_record(role(project, again), "discovery_record", DISCOVERY)
    shown = engine(project).consult_show(token=project.token, work_id=out["work_id"])
    assert shown["steps"] == ["ingested", "completed"] and shown["state"] == "DONE"
    assert_control_invariants(project)


def test_a_refused_consult_leaves_no_file_and_the_next_ticket_takes_its_id(project):
    """A consult refused after its files were written for the dispatch's pack (here: a profile policy does not hold)
    commits nothing and leaves nothing on disk, so the id the counter gives again is free."""
    with pytest.raises(AEWError):
        start(project, profile="no-such-profile")
    assert not (project.root / ".aew" / "work" / "T-0001").exists()
    wid = create_unit(project, "ticket", "An investigation", cls=1, extra=("--non-mutating", "--goal", "g"))
    assert wid == "T-0001"


def test_files_a_dead_transaction_prewrote_never_block_the_next_ticket(project):
    """A process that died between writing a consult's files and its commit left them at an id the counter gives
    again: the next creation at that id replaces them."""
    folder = project.root / ".aew" / "work" / "T-0001"
    folder.mkdir(parents=True)
    (folder / "ticket.md").write_text("left by a transaction that never committed\n", encoding="utf-8")
    (folder / "plan-v1.md").write_text("left too\n", encoding="utf-8")
    wid = create_unit(project, "ticket", "An investigation", cls=1, extra=("--non-mutating", "--goal", "g"))
    assert wid == "T-0001" and "never committed" not in (folder / "ticket.md").read_text(encoding="utf-8")
    assert not (folder / "plan-v1.md").exists()
    assert_control_invariants(project)


def test_the_read_refuses_a_ticket_that_is_not_a_consult(project):
    wid = create_unit(project, "ticket", "An investigation", cls=1, extra=("--non-mutating", "--goal", "g"))
    with pytest.raises(UsageError) as refused:
        engine(project).consult_show(token=project.token, work_id=wid)
    assert refused.value.details["reason"] == "not_a_consult"


def test_no_work_may_depend_on_a_consult(project):
    out = start(project)
    with pytest.raises(AEWError) as refused:
        engine(project).work_create(token=project.token, kind="ticket", title="Use it", risk_class=1, mutating=False,
                                    depends_on=[f"{out['work_id']}:evidence"])
    assert refused.value.details["reason"] == "consult_not_an_input"


def test_a_consults_run_is_marked_in_its_launch_contract_and_its_end_points_at_the_read(project):
    """CL-R03: the run's contract carries the consult mark its digest reads, and the run's end names `consult_show`,
    the read that takes the answer in, not a shell ingest."""
    from aew.harness import contract as K

    out = start(project)
    e = engine(project)
    state = e._k.store.read()
    assert e.harness_contract(state, out["invocation"], "R-consult").extra[K.CONSULT] is True
    inv = state["invocations"][out["invocation"]]
    action = e._harness._after_run(state, inv, [], out["invocation"])
    assert "`consult_show`" in action and out["work_id"] in action and "aew evidence ingest" not in action


def test_a_consults_digest_keeps_no_last_message_and_raises_no_test_failed():
    """CL-R03: a consult's answer reaches the Lead one way, through the framed read, so its digest never carries the
    worker's last words; and a failing test is likely what it was asked about, so it raises no `test_failed`."""
    from aew.harness import contract as K
    from aew.harness import progress as P

    common = {"run": "R-1", "workspace": None, "scope_paths": None, "clock": lambda: 0.0}
    said = {"content": [{"type": "text", "text": "The answer is in calc.py."}]}
    for consult in (False, True):
        tracker = P.Tracker(**common, consult=consult)
        state = P.empty_state(started_at=0.0)
        tracker.observe(state, said)
        assert (state["last_message"] is None) is consult
        assert (K.TEST_FAILED in tracker.detected) is not consult


def test_a_cleanup_that_cannot_remove_a_file_never_hides_the_refusal(project, monkeypatch):
    """The refused consult's own refusal reaches the Lead even when its files cannot be removed (a file held open), and
    the next creation at that id still succeeds."""
    real = Path.unlink

    def held(self, missing_ok=False):
        if self.name in ("ticket.md", "plan-v1.md"):
            raise PermissionError(f"{self} is held open")
        return real(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", held)
    with pytest.raises(UsageError):
        start(project, profile="no-such-profile")
    monkeypatch.setattr(Path, "unlink", real)
    wid = create_unit(project, "ticket", "An investigation", cls=1, extra=("--non-mutating", "--goal", "g"))
    assert wid == "T-0001"
