"""A decision compares the same subject it showed, even at the current revision."""

from __future__ import annotations

from pathlib import Path

import pytest
from aewflow import (
    Role,
    complete_investigation,
    create_investigation,
    create_planned_ticket,
    create_unit,
    dispatch,
    parent_verify,
    plan_unit,
    prepare_and_validate,
    sample_project,
    submit_record,
    to_commit_ready,
    verify,
)
from conftest import git

from aew import operator
from aew.engine.api import Engine
from aew.engine.primitives import CONTROL_OP_SPECS
from aew.engine.store import Transition
from aew.errors import ChangedSinceRead, PermissionDenied
from aew.knowledge.records import read_record
from aew.surface.run import boundary_of
from aew.util import load_yaml, safe_dump_yaml, sha256_bytes

C_OPS = sorted(name for name, specs in CONTROL_OP_SPECS.items()
               if any(spec.revision_class == "C" for spec in specs))
PENDING: set[str] = set()


def change_control(engine, change):
    """Model another committed writer where the regular command would also retire the subject."""
    with engine.store.session() as session:
        change(session.state)
        session.commit(Transition(op="test.subject_changed", actor={"kind": "test"}, summary="change reviewed subject"))


def control_bytes(project):
    return (project.root / ".aew/state/control.yaml").read_bytes()


@pytest.mark.parametrize("op", C_OPS)
def test_an_approval_never_pins_content_the_approver_was_not_shown(project, tmp_path, monkeypatch, op):
    _approval_case(project, tmp_path, monkeypatch, op, changed=True)


@pytest.mark.parametrize("op", [
    "authority.accept", "authority.reject", "manifest.adopt", "plan.accept", "lead.takeover",
    "integrate.breaker_reset", "integrate.publishing", "stage.continue", "work.gate_replace",
])
def test_bound_unchanged_approval_commits(project, tmp_path, monkeypatch, op):
    _approval_case(project, tmp_path, monkeypatch, op, changed=False)


def _approval_case(project, tmp_path, monkeypatch, op, *, changed):
    if op in PENDING:
        pytest.fail(f"{op}: approval race case pending")
    if op.startswith("requirements."):
        _requirements_approval_case(tmp_path, op)
        return

    if op in {"input.acknowledge", "integrate.publishing", "verify.classify", "work.accept", "work.close",
              "work.gate_replace"}:
        project = sample_project(tmp_path / "workflow")
    engine = Engine.discover(project.root)
    manifest = engine.aew_root / "project.yaml"
    if op == "manifest.adopt":
        manifest.write_bytes(manifest.read_bytes() + b"\n# reviewed\n")
        binding = engine.manifest_approval()
        if changed:
            manifest.write_bytes(manifest.read_bytes() + b"# changed after review\n")
        args = {"reason": "reviewed settings"}
    elif op in {"authority.accept", "authority.reject"}:
        candidate = next(c for c in engine.authority_list()["candidates"] if c["path"] == "README.md")
        binding = engine.authority_candidate(candidate["id"])["digest"]
        path = project.root / candidate["path"]
        if changed:
            path.write_bytes(path.read_bytes() + b"\nchanged after review\n")
        args = {"candidate_id": candidate["id"], "decided_by": "operator"}
        if op == "authority.accept":
            args["klass"] = "orientation"
    elif op == "plan.accept":
        wid = create_unit(project, "story", "Review a plan")
        args = {"work_id": wid, "revision": 1}
        proposal = engine.plan_propose(token=project.token, work_id=wid,
                                       body="The plan shown.", no_assurance=True)
        entry = engine.status(wid)["work_unit"]["plans"][0]
        binding = entry["sha256"]
        path = engine.aew_root / proposal["path"]
        if changed:
            path.write_bytes(path.read_bytes() + b"\nchanged after review\n")
    elif op == "plan.assessment_decide":
        from test_plan_assessment_dispatch import assess, assessment

        project = sample_project(tmp_path / "assessment")
        engine = Engine.discover(project.root)
        wid = create_planned_ticket(project, tmp_path)
        role, _ = assess(project, wid)
        record = role.submit("plan_assessment", assessment(
            risk_class={"minimum": 2, "reason": "potential compatibility change", "requires_g3": False},
        ))
        assessment_id = record["evidence"]
        shown = engine.plan_assessment_approval(wid, assessment_id)
        args = {"work_id": wid, "assessment_id": assessment_id, "risk_class": 1,
                "reason": "the public interface is unchanged", "authorization": {"authorized_by": "operator-tty"}}
        project.lead("work", "reclassify", wid, "--class", "2", "--reason", "Review whether compatibility changes")
        before = (project.rev(), control_bytes(project))
        with pytest.raises(ChangedSinceRead) as missing:
            engine.plan_assessment_decide(**args)
        assert missing.value.details["reason"] == "missing_binding"
        with pytest.raises(ChangedSinceRead) as stale:
            engine.plan_assessment_decide(**args, binding=shown["binding"])
        assert stale.value.details["reason"] == "changed_since_read"
        assert (project.rev(), control_bytes(project)) == before
        updated = engine.plan_assessment_approval(wid, assessment_id)
        plan_unit(project, tmp_path, wid, "Use another approach.\n", reason="New project evidence")
        before = (project.rev(), control_bytes(project))
        with pytest.raises(ChangedSinceRead, match="changed since read"):
            engine.plan_assessment_decide(**args, binding=updated["binding"])
        assert (project.rev(), control_bytes(project)) == before
        return
    elif op in {"work.cancel", "work.close"}:
        wid = create_unit(project, "story", "Parent whose children change", cls=0)
        plan_unit(project, tmp_path, wid)
        if op == "work.cancel":
            create_unit(project, "ticket", "First child", cls=0, parent=wid)
            binding = engine.status(wid)["approval_subjects"][op]["digest"]
            create_unit(project, "ticket", "Child added after review", cls=0, parent=wid)
        else:
            complete_investigation(project, create_investigation(project, tmp_path, cls=0, parent=wid))
            binding = engine.gate_show(wid)["closeout_approval_digest"]
            child = create_investigation(project, tmp_path, cls=0, parent=wid, title="Child added after review")
            complete_investigation(project, child)
        args = {"work_id": wid, "reason": "Parent decision"}
    elif op == "lead.resume":
        from aew.harness import procs, seat

        engine.lead_release(token=project.token)
        old = engine.lead_acquire(kind=seat.VACANT_START)
        generation = old["generation"]
        seat.write_leftovers(engine.aew_root, generation, None)
        monkeypatch.setattr(procs, "same_process", lambda *_: False)
        monkeypatch.setattr("aew.switch_offer.may_ask", lambda: True)
        after_writer = []

        def replace_shown_holder(prompt):
            assert f"generation     : {generation} -> {generation + 1}" in prompt
            engine.lead_release(token=old["token"])
            engine.lead_acquire(kind=seat.VACANT_START)
            after_writer.append((project.rev(), control_bytes(project)))
            return {"authorized_by": "operator-tty"}

        monkeypatch.setattr(operator, "authorize", replace_shown_holder)
        with pytest.raises(PermissionDenied) as failure:
            engine.lead_resume()
        assert failure.value.details["reason"] == "seat_resume_changed"
        assert "the recorded holder changed" in str(failure.value)
        assert engine.lead_show()["generation"] == generation + 1
        assert [(project.rev(), control_bytes(project))] == after_writer
        return
    elif op == "lead.takeover":
        before_rev = project.rev()
        after_writer = []

        def change_generation(_prompt):
            change_control(engine, lambda state: state["lead"].update(generation=state["lead"]["generation"] + 1))
            after_writer.append(control_bytes(project))
            return {"authorized_by": "operator-tty"}

        if not changed:
            monkeypatch.setattr(operator, "authorize", lambda _: {"authorized_by": "operator-tty"})
            assert engine.lead_takeover(reason="Replace the holder shown")["ok"]
            assert project.rev() == before_rev + 1
            return
        monkeypatch.setattr(operator, "authorize", change_generation)
        with pytest.raises(ChangedSinceRead) as failure:
            engine.lead_takeover(reason="Replace the holder shown")
        assert failure.value.details["op"] == op
        assert int(failure.value.details["current"]) == int(failure.value.details["expected"]) + 1
        assert project.rev() == before_rev + 1 and control_bytes(project) == after_writer[0]
        return
    elif op == "integrate.breaker_reset":
        binding = engine.integrate_breaker_status()["approval_digest"]
        from aew.engine.queue_ops import empty

        failure = {"at": "2026-01-01T00:00:00Z", "code": "FAILED", "run": "V-0001", "work": "T-0001"}
        if changed:
            change_control(engine, lambda state: state.setdefault("queue", empty()).update(
                validation_breaker={"failures": [failure], "open": None}))
        args = {"reason": "resume validation"}
    elif op == "integrate.publishing":
        wid, _ = to_commit_ready(project, tmp_path)
        prepare_and_validate(project, wid)
        binding = engine.status(wid)["approval_subjects"][op]["digest"]
        if changed:
            git("commit", "--allow-empty", "-m", "new authoritative revision", cwd=project.root)
            rebuilt = engine.integrate_publish(token=project.token, work_id=wid, candidate=binding)
            assert rebuilt["rebuilt"]
            project.lead("verify", "ingest", wid, "--evidence", verify(project, wid, scope="integration"))
            assert engine.status(wid)["approval_subjects"][op]["digest"] != binding
        args = {"work_id": wid, "candidate": binding}
    elif op == "plan.reconfirm":
        parent = create_unit(project, "story", "Parent", cls=0)
        plan_unit(project, tmp_path, parent)
        wid = create_unit(project, "ticket", "Child", parent=parent, cls=0)
        plan_unit(project, tmp_path, wid)
        plan_unit(project, tmp_path, parent, "Second plan", reason="Changed parent plan")
        binding = engine.status(wid)["approval_subjects"][op]["digest"]
        plan_unit(project, tmp_path, parent, "Third plan", reason="Changed again")
        args = {"work_id": wid, "reason": "reconfirm under reviewed ancestors"}
    elif op == "stage.continue":
        digest = "0" * 64
        plan = [{"primitive": "checkpoint"}] * 2
        intent = engine.stage_open(token=project.token, tool="probe",
                                   contract_digest=digest, arguments={}, judgment_inputs=[], base_class="MECHANICAL",
                                   effective_class="MECHANICAL", plan=plan, subject=None, ingress="test")["intent"]
        binding = engine.stage_recheck(intent, contract_digest=digest, plan=plan)["approval"]["digest"]
        from aew.engine.stage_intents import step

        if changed:
            with step(intent, 1, final=False):
                engine.checkpoint(token=project.token, note="completed another step")
        args = {"intent": intent, "contract_digest": digest, "plan": plan, "rationale": "continue reviewed steps"}
    elif op == "verify.classify":
        wid = create_unit(project, "story", "Parent", cls=1)
        plan_unit(project, tmp_path, wid)
        complete_investigation(project, create_investigation(project, tmp_path, parent=wid))
        ev = parent_verify(project, wid, result="fail")
        project.lead("verify", "ingest", wid, "--evidence", ev)
        binding = engine.status(wid)["approval_subjects"][op]["digest"]
        change_control(engine, lambda state: next(r for r in state["work"][wid]["evidence"]
                                                   if r["id"] == ev).update(sha256="f" * 64))
        args = {"work_id": wid, "classification": "ENVIRONMENT_OR_EVIDENCE_BLOCKED", "reason": "reviewed failure"}
    elif op == "work.accept":
        wid = create_investigation(project, tmp_path, cls=0)
        worker, _ = dispatch(project, wid)
        ev = submit_record(worker, "discovery_record")["evidence"]
        project.lead("evidence", "ingest", wid, "--evidence", ev)
        binding = engine.status(wid)["approval_subjects"][op]["digest"]
        new_attempt = engine.work_redispatch(token=project.token, work_id=wid,
                                             reason="recheck the findings")
        worker = Role(project, new_attempt["invocation_token"], Path(new_attempt["observation"]["path"]))
        revised = submit_record(worker, "discovery_record")["evidence"]
        project.lead("evidence", "ingest", wid, "--evidence", revised)
        args = {"work_id": wid}
    elif op == "work.dispose":
        from test_stages_request import seed_anomaly

        anomaly = seed_anomaly(project, None)
        binding = engine.disposition_approval(anomaly)["digest"]
        change_control(engine, lambda state: state["anomalies"][anomaly].update(detail="new circumstances"))
        args = {"subject": anomaly, "choice": "not_applicable", "rationale": "reviewed anomaly"}
    elif op == "work.gate_replace":
        from test_unsatisfiable_gate import PROSE, seed

        wid = create_unit(project, "story", "Parent", cls=1)
        seed(project, wid, [PROSE])
        item = next(item for item in engine.gate_items(wid) if item["gate"] == PROSE)
        replacement = "check:unit"
        binding = item["approval_subjects"][replacement]["digest"]
        if changed:
            create_unit(project, "ticket", "New affected child", cls=1, parent=wid)
        args = {"subject": item["id"], "replacement": replacement, "rationale": "same standard"}
    elif op == "input.acknowledge":
        source = create_investigation(project, tmp_path, cls=0)
        evidence_id = complete_investigation(project, source)
        wid = create_investigation(project, tmp_path, cls=0, title="Consumer",
                                   extra=("--depends-on", f"{source}:evidence"))
        [shown] = engine.input_status(engine.store.current(), wid)
        binding = shown["approval_digest"]
        git("commit", "--allow-empty", "-m", "new authoritative revision", cwd=project.root)
        args = {"work_id": wid, "source": source, "evidence_id": evidence_id, "reason": "reviewed input"}
    elif op == "waive":
        path = engine.aew_root / "policy/gates.yaml"
        policy = load_yaml(path.read_text(encoding="utf-8"))
        gate = "review_r1"
        policy["waivable_gates"] = [gate]
        path.write_text(safe_dump_yaml(policy), encoding="utf-8", newline="\n")
        project.adopt_policy()
        wid = create_unit(project, "story", "Parent with a gate", cls=1)
        binding = engine.gate_show(wid)["gate_approval_digests"][gate]
        git("commit", "--allow-empty", "-m", "new authoritative revision", cwd=project.root)
        args = {"work_id": wid, "gate": gate, "reason": "reviewed gate"}
    else:
        pytest.fail(f"{op}: add an approval race case")

    before = control_bytes(project)
    manifest_before = manifest.read_bytes()
    decisions = sorted((engine.aew_root / "decisions").glob("*.md"))
    rev = project.rev()
    methods = {"input.acknowledge": "work_acknowledge_input", "integrate.publishing": "integrate_publish"}
    method = methods.get(op, op.replace(".", "_"))
    operator_ops = {"authority.accept", "authority.reject", "manifest.adopt", "integrate.breaker_reset"}
    if op in operator_ops:
        args["authorization"] = {"authorized_by": "operator-tty"}
    binding_key = "candidate" if op == "integrate.publishing" else "binding"
    with pytest.raises(ChangedSinceRead) as missing:
        getattr(engine, method)(token=project.token, **{k: v for k, v in args.items() if k != binding_key})
    assert missing.value.details["op"] == op and missing.value.details["reason"] == "missing_binding"
    assert project.rev() == rev and control_bytes(project) == before
    if op != "integrate.publishing":
        args["binding"] = binding
    if not changed:
        result = getattr(engine, method)(token=project.token, **args)
        assert result.get("ok", result.get("status") == "ACTIVE"), result
        assert project.rev() > rev
        return
    with pytest.raises(ChangedSinceRead) as failure:
        getattr(engine, method)(token=project.token, **args)
    assert boundary_of(failure.value) == "refused"
    assert failure.value.details["op"] == op
    assert failure.value.details["reason"] == (
        "candidate_mismatch" if op == "integrate.publishing" else "changed_since_read")
    assert failure.value.details["expected"] != failure.value.details["current"]
    assert project.rev() == rev and control_bytes(project) == before
    assert manifest.read_bytes() == manifest_before
    assert sorted((engine.aew_root / "decisions").glob("*.md")) == decisions


def _requirements_approval_case(tmp_path, op):
    project = sample_project(tmp_path / "requirements")
    ticket = create_planned_ticket(project, tmp_path, cls=2)
    engine = Engine.discover(project.root)
    items = [{"id": "R-1", "text": "Keep the public result", "source": "Operator request"}]
    args = {"token": project.token, "objective": ticket, "items": items, "brief": "Describe the public result"}
    old = engine.requirements_propose(**args)["digest"]
    question = {"token": project.token, "objective": ticket, "identifiers": ["R-1"],
                "question": "Keep the current result for existing users?", "recommendation": "Keep it",
                "alternatives": ["Change it"], "reason": "Changes external behavior"}
    current = engine.requirements_propose(**args)["digest"]
    operator = {"authorized_by": "operator-tty"}
    if op == "requirements.answer":
        opened = engine.requirements_ask(**question, digest=current)
        supplied = {"objective": ticket, "question_id": opened["id"], "answer": "Keep it", "authorization": operator}
    elif op == "requirements.approve":
        supplied = {"objective": ticket, "authorization": operator}
    elif op == "requirements.ask":
        supplied = question
    else:
        supplied = {"token": project.token, "work_id": ticket, "identifiers": ["R-1"],
                    "plan_revision": engine.requirements_show(ticket)["plan_revision"], "reason": "Trace the result"}
    before = (project.rev(), control_bytes(project))
    action = getattr(engine, op.replace(".", "_"))
    with pytest.raises(ChangedSinceRead) as missing:
        action(**supplied, digest=None)
    assert missing.value.details["op"] == op and missing.value.details["reason"] == "missing_binding"
    with pytest.raises(ChangedSinceRead) as stale:
        action(**supplied, digest=old)
    assert stale.value.details["op"] == op and stale.value.details["reason"] == "changed_since_read"
    assert (project.rev(), control_bytes(project)) == before


@pytest.mark.parametrize("action", ["accept", "reject"])
def test_directory_authority_records_the_candidate_digest(project, action):
    engine = Engine.discover(project.root)
    candidate = next(c for c in engine.authority_list()["candidates"] if c["path"] == "docs/adr/")
    subject = engine.authority_candidate(candidate["id"])
    path = project.root / candidate["path"] / "changed.md"
    path.write_bytes(b"changed directory contents\n")
    assert engine.authority_candidate(candidate["id"]) == subject
    args = {"klass": "decisions"} if action == "accept" else {}
    out = project.as_operator(f"authority_{action}", candidate_id=candidate["id"], decided_by="operator",
                              binding=subject["digest"], **args)
    record = (engine.aew_root / "decisions" / f"{out['decision']}.md").read_text(encoding="utf-8")
    assert f"{candidate['path']}@record:{subject['digest']}" in record


def test_file_authority_subject_uses_exact_bytes(project):
    engine = Engine.discover(project.root)
    candidate = next(c for c in engine.authority_list()["candidates"] if c["path"] == "README.md")
    subject = engine.authority_candidate(candidate["id"])
    assert subject["digest"] == sha256_bytes((project.root / candidate["path"]).read_bytes())


@pytest.mark.parametrize("action", ["accept", "reject"])
def test_authority_prompts_for_the_operator_and_binds_the_directory_record(project, monkeypatch, action):
    from aew.cli.main import main

    engine = Engine.discover(project.root)
    candidate = next(c for c in engine.authority_list()["candidates"] if c["path"] == "docs/adr/")
    subject = engine.authority_candidate(candidate["id"])
    prompts = []

    def authorize(text, **_):
        prompts.append("\n".join(text))
        return {"authorized_by": "operator-tty"}

    # The operator's own decision at their terminal, with no Lead credential (register E331), in-process.
    monkeypatch.setattr(operator, "has_terminal", lambda: True)
    monkeypatch.setattr(operator, "confirm", authorize)
    args = ["-C", str(project.root), "authority", action, candidate["id"], ]
    if action == "accept":
        args += ["--class", "decisions"]
    assert main(args) == 0
    assert len(prompts) == 1
    assert subject["path"] in prompts[0] and "directory" in prompts[0] and subject["digest"] in prompts[0]


def test_missing_directory_can_be_rejected_but_cannot_be_accepted(project):
    from aew.errors import IllegalTransition

    engine = Engine.discover(project.root)
    candidate = next(c for c in engine.authority_list()["candidates"] if c["path"] == "docs/adr/")
    subject = engine.authority_candidate(candidate["id"])
    path = project.root / candidate["path"]
    path.rename(path.with_name("adr-moved"))
    args = {"candidate_id": candidate["id"], "decided_by": "operator", "binding": subject["digest"]}
    rev = project.rev()
    with pytest.raises(IllegalTransition, match="docs/adr/ is no longer a directory"):
        project.as_operator("authority_accept", klass="decisions", **args)
    assert project.rev() == rev
    assert project.as_operator("authority_reject", **args)["ok"]


def test_manifest_adoption_distinguishes_missing_from_empty_policy(project):
    engine = Engine.discover(project.root)
    rel = engine.manifest["policy"]["execution"]
    path = engine.aew_root / rel
    path.unlink()
    binding = engine.manifest_approval()
    assert binding[rel] is None
    path.write_bytes(b"")
    rev = project.rev()
    with pytest.raises(ChangedSinceRead) as refused:
        project.as_operator("manifest_adopt", reason="reviewed removal", binding=binding)
    assert refused.value.details["subject"] == rel
    assert refused.value.details["current"] == sha256_bytes(b"")
    assert project.rev() == rev


@pytest.mark.parametrize("replacement", ["missing", "directory"])
def test_reject_of_a_candidate_whose_file_is_gone(project, monkeypatch, capsys, replacement):
    from aew.cli.main import main
    from aew.engine.approval import digest

    engine = Engine.discover(project.root)
    candidate = next(c for c in engine.authority_list()["candidates"] if c["path"] == "README.md")
    path = project.root / candidate["path"]
    path.unlink()
    if replacement == "directory":
        path.mkdir()
    prompts = []

    def confirm(text, **_):
        prompts.append("\n".join(text))
        return {"authorized_by": "operator-tty"}

    # The operator's own decision at their terminal, with no Lead credential (register E331), in-process.
    monkeypatch.setattr(operator, "has_terminal", lambda: True)
    monkeypatch.setattr(operator, "confirm", confirm)
    argv = ["-C", str(project.root), "authority", "reject", candidate["id"], ]
    assert main(argv) == 0
    import json

    out = json.loads(capsys.readouterr().out)
    stored = read_record(engine.aew_root / "decisions" / f"{out['decision']}.md", "decision").meta
    expected = digest(candidate)
    assert len(prompts) == 1 and "file, missing" in prompts[0] and expected in prompts[0]
    assert stored["evidence_refs"] == [f"README.md@record:{expected}"]
    assert stored["decided_by"]["kind"] == "operator"
    assert stored["decided_by"]["authorized_by"] == "operator-tty"
    assert any(c["id"] == candidate["id"] and c["status"] == "rejected"
               for c in engine.authority_list()["candidates"])


@pytest.mark.parametrize("facade", [True, False])
def test_authority_accept_requires_an_explicit_decider(project, facade):
    engine = Engine.discover(project.root)
    candidate = engine.authority_list()["candidates"][0]
    target = engine if facade else engine._project
    with pytest.raises(TypeError, match="decided_by"):
        target.authority_accept(token=project.token, candidate_id=candidate["id"],
                                klass="orientation")
