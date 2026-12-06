"""The F8 intake record is durable, revision-bound, and derived from the requirement trace."""

from pathlib import Path

import pytest
from aewflow import create_investigation, create_planned_ticket, create_unit, plan_unit, sample_project

from aew.engine.api import Engine
from aew.errors import ChangedSinceRead, GateUnsatisfied, IntegrityError, OperatorAuthorizationRequired
from aew.knowledge.manifest import DEFAULT_GATES
from aew.surface import contract, run
from aew.surface.context import SurfaceContext, switches_for

ITEMS = [
    {"id": "R-1", "text": "Preserve the existing default", "source": "operator's opening request"},
    {"id": "R-2", "text": "Document how to opt in", "source": "operator's opening request"},
]
BRIEF = "Read calc/core.py and the current tests. The default still needs an answer.\n"


def test_unadopted_intake_edit_keeps_the_default_lead_surface(tmp_path):
    project = sample_project(tmp_path)
    gates = project.root / ".aew/policy/gates.yaml"
    original = gates.read_text(encoding="utf-8")
    gates.write_text(original + "\nrequirements_intake: true\n", encoding="utf-8")
    engine = Engine.discover(project.root)
    assert contract.REQUIREMENTS not in switches_for(engine)
    assert project.aew("lead", "tool", "--list").returncode == 0


def test_f8_question_dependency_comes_from_the_trace_after_reopening(tmp_path):
    project = sample_project(tmp_path, gates={**DEFAULT_GATES, "requirements_intake": True})
    objective = create_unit(project, "story", "Add a bounded option", cls=2)
    mislabeled = create_planned_ticket(project, tmp_path, title="Independent: implement the default",
                                      extra=("--parent", objective))
    independent = create_planned_ticket(project, tmp_path, title="Document the flag",
                                         extra=("--parent", objective))
    dependent_read = create_investigation(project, tmp_path, title="Independent: report default", parent=objective)
    reconnaissance = create_investigation(project, tmp_path, parent=objective)
    engine = Engine.discover(project.root)
    switches = switches_for(engine)
    assert contract.REQUIREMENTS in switches

    def resolve(work_id, choice, rationale, intake, **args):
        out = run.run_tool(engine, SurfaceContext.outside_session(switches=switches), "resolve", {
            "subject": f"{work_id}#requirements", "choice": choice, "rationale": rationale, "intake": intake, **args,
        }, token=project.token)
        assert out["ok"], out
        return out["result"]

    draft = resolve(objective, "propose_requirements", BRIEF, {"items": ITEMS})
    digest = draft["digest"]
    for work_id, requirement in ((mislabeled, "R-1"), (independent, "R-2"), (dependent_read, "R-1")):
        plan = engine.requirements_show(work_id)["plan_revision"]
        resolve(work_id, "trace_requirements", "Give the Ticket a coverage trace",
                {"ids": [requirement], "plan_revision": plan}, approval_digest=digest)
    question = resolve(objective, "ask_requirement", "It changes backwards compatibility", {
        "ids": ["R-1"], "question": "Should older projects keep the current default?",
        "recommendation": "Keep it for old projects", "alternatives": ["Change the default for every project"],
    }, approval_digest=digest)

    restarted = Engine.discover(project.root)
    shown = restarted.requirements_show(mislabeled)
    assert shown["brief"] == BRIEF and shown["requirements"] == ITEMS
    assert shown["blocking_questions"] == [question["id"]]
    assert restarted.requirements_show(independent)["blocking_questions"] == []
    refused = project.aew("work", "assign", mislabeled, env={"AEW_LEAD_TOKEN": project.token})
    assert refused.error["details"]["reason_codes"] == ["REQUIREMENT_QUESTION_OPEN"]
    refused = project.aew("work", "dispatch", dependent_read, env={"AEW_LEAD_TOKEN": project.token})
    assert refused.error["details"]["reason_codes"] == ["REQUIREMENT_QUESTION_OPEN"]
    assert project.ok("dispatch", "explain", reconnaissance, "--entrypoint", "work.dispatch")["allowed"]
    assert project.ok("dispatch", "explain", independent, "--entrypoint", "work.assign")["allowed"]
    with pytest.raises(GateUnsatisfied, match="answer questions before changing or removing"):
        restarted.requirements_propose(token=project.token, objective=objective, items=ITEMS[1:], brief=BRIEF)
    with pytest.raises(GateUnsatisfied, match="answer questions before changing or removing"):
        changed = [{**ITEMS[0], "text": "Choose another format"}, ITEMS[1]]
        restarted.requirements_propose(token=project.token, objective=objective, items=changed, brief=BRIEF)
    changed = [ITEMS[0], {**ITEMS[1], "text": "Document how to enable and disable the flag"}]
    next_draft = restarted.requirements_propose(token=project.token, objective=objective, items=changed, brief=BRIEF)
    resumed = next(unit for unit in restarted.resume()["work"] if unit["id"] == objective)["requirements"]
    assert resumed["questions"] == [{"id": question["id"], "baseline": digest, "requirements": ["R-1"],
                                     "answer_decision": None}]
    args = {"objective": objective, "digest": digest, "question_id": question["id"], "answer": "Keep the default"}
    with pytest.raises(OperatorAuthorizationRequired):
        restarted.requirements_answer(**args, authorization=None)
    operator = {"authorized_by": "operator-tty"}
    with pytest.raises(ChangedSinceRead, match="opening digest"):
        restarted.requirements_answer(**(args | {"digest": next_draft["digest"]}), authorization=operator)
    answered = restarted.requirements_answer(**args, authorization=operator)
    resumed = next(unit for unit in restarted.resume()["work"] if unit["id"] == objective)["requirements"]
    assert resumed["questions"][0]["answer_decision"] == answered["decision"]
    assert restarted.requirements_show(mislabeled)["blocking_questions"] == []
    assert project.ok("dispatch", "explain", mislabeled, "--entrypoint", "work.assign")["allowed"]
    assert restarted.requirements_show(objective)["approval"] is None


def test_f8_identical_text_gets_a_new_binding_and_corrupted_bytes_are_refused(tmp_path):
    project = sample_project(tmp_path)
    ticket = create_planned_ticket(project, tmp_path)
    engine = Engine.discover(project.root)
    first = engine.requirements_propose(token=project.token, objective=ticket, items=ITEMS, brief=BRIEF)
    trace = {"token": project.token, "work_id": ticket, "digest": first["digest"], "identifiers": ["R-1"],
             "plan_revision": engine.requirements_show(ticket)["plan_revision"], "reason": "Preserve the default"}
    engine.requirements_trace(**trace)
    second = engine.requirements_propose(token=project.token, objective=ticket, items=ITEMS, brief=BRIEF)
    assert second["digest"] != first["digest"]
    with pytest.raises(ChangedSinceRead, match="current digest"):
        engine.requirements_trace(**trace)
    assert project.ok("dispatch", "explain", ticket, "--entrypoint", "work.assign")["allowed"]
    changed = [{**ITEMS[0], "text": "Change the default"}, ITEMS[1]]
    third = engine.requirements_propose(token=project.token, objective=ticket, items=changed, brief=BRIEF)
    assert project.ok("dispatch", "explain", ticket, "--entrypoint", "work.assign")["reason_codes"] == [
        "REQUIREMENT_TRACE_STALE",
    ]
    path = Path(project.root, ".aew", third["path"])
    path.write_text("[]\n", encoding="utf-8")
    with pytest.raises(IntegrityError, match="no longer matches its digest"):
        engine.requirements_show(ticket)


def test_f8_cannot_attach_a_trace_to_a_replacement_plan(tmp_path):
    project = sample_project(tmp_path)
    ticket = create_planned_ticket(project, tmp_path)
    engine = Engine.discover(project.root)
    draft = engine.requirements_propose(token=project.token, objective=ticket, items=ITEMS, brief=BRIEF)
    stale_plan = engine.requirements_show(ticket)["plan_revision"]
    plan_unit(project, tmp_path, ticket, "Update calc/core.py to explain the flag.", reason="Revised the approach")
    context = SurfaceContext.outside_session(switches=frozenset({contract.REQUIREMENTS}))
    out = run.run_tool(engine, context, "resolve", {
        "subject": f"{ticket}#requirements", "choice": "trace_requirements", "rationale": "Preserve the default",
        "approval_digest": draft["digest"], "intake": {"ids": ["R-1"], "plan_revision": stale_plan},
    }, token=project.token)
    assert not out["ok"] and out["stopped"]["error"]["details"]["reason"] == "plan_revision_changed"
    assert engine.requirements_show(ticket)["trace"] is None


@pytest.mark.parametrize(("risk_class", "floor", "child_scope"), [
    (2, False, None), (2, False, ".aew/policy/gates.yaml"), (2, True, None), (3, False, None),
])
def test_f8_ordinary_terminal_approval_cannot_authorize_a_protected_tier(tmp_path, risk_class, floor, child_scope):
    project = sample_project(tmp_path)
    policy = ("--min-descendant-class", "3", "--rationale", "Potential contract change") if floor else ()
    objective = create_unit(project, "story", "Add a bounded option", cls=risk_class, extra=policy)
    if child_scope:
        create_unit(project, "ticket", "Change policy", parent=objective, extra=("--scope", child_scope))
    engine = Engine.discover(project.root)
    draft = engine.requirements_propose(token=project.token, objective=objective, items=ITEMS, brief=BRIEF)
    args = {"objective": objective, "digest": draft["digest"]}
    with pytest.raises(OperatorAuthorizationRequired):
        engine.requirements_approve(**args, authorization=None)
    operator = {"authorized_by": "operator-tty"}
    if risk_class == 3 or floor or child_scope:
        with pytest.raises(OperatorAuthorizationRequired, match="needs a G3 action binding"):
            engine.requirements_approve(**args, authorization=operator)
        assert engine.requirements_show(objective)["approval"] is None
    else:
        engine.requirements_approve(**args, authorization=operator)
        assert engine.requirements_show(objective)["approval"]["digest"] == draft["digest"]


@pytest.mark.parametrize(("minimum", "requires_g3"), [(3, False), (2, True)])
def test_f8_ordinary_approval_obeys_current_independent_classification(tmp_path, minimum, requires_g3):
    from test_plan_assessment_dispatch import assess, assessment

    project = sample_project(tmp_path)
    objective = create_unit(project, "story", "Add a bounded option", cls=2)
    child = create_planned_ticket(project, tmp_path, extra=("--parent", objective))
    engine = Engine.discover(project.root)
    draft = engine.requirements_propose(token=project.token, objective=objective, items=ITEMS, brief=BRIEF)
    engine.requirements_trace(token=project.token, work_id=child, digest=draft["digest"], identifiers=["R-1"],
                              plan_revision=engine.requirements_show(child)["plan_revision"], reason="Bind the plan")
    worker, _ = assess(project, child)
    worker.submit("plan_assessment", assessment(
        requirement_trace=[{"requirement": "R-1", "status": "covered", "plan_reference": "step 1"}],
        risk_class={"minimum": minimum, "reason": "The plan crosses a trust boundary", "requires_g3": requires_g3},
    ))
    with pytest.raises(OperatorAuthorizationRequired, match="needs a G3 action binding"):
        engine.requirements_approve(objective=objective, digest=draft["digest"],
                                    authorization={"authorized_by": "operator-tty"})
    assert engine.requirements_show(objective)["approval"] is None


def test_f8_ordinary_approval_also_screens_untracked_paths_named_by_the_plan(tmp_path):
    project = sample_project(tmp_path, guardrails={"schema": "aew/guardrails/v1",
        "review_triggers": [{"name": "security", "paths": ["calc/crypto*.py"]}]})
    objective = create_unit(project, "story", "Add a bounded option", cls=2)
    ticket = create_unit(project, "ticket", "Add a new module", parent=objective,
                         extra=("--scope", "calc/**", "--goal", "The module has the expected entry point"))
    plan = tmp_path / "new-module.md"
    plan.write_text("Add the new module and verify its entry point.\n", encoding="utf-8")
    project.lead("plan", "propose", "--assurance", "none", ticket, "--file", str(plan),
                 "--affected", "calc/crypto_new.py")
    project.lead("plan", "accept", ticket, "--revision", "1")
    engine = Engine.discover(project.root)
    draft = engine.requirements_propose(token=project.token, objective=objective, items=ITEMS, brief=BRIEF)
    with pytest.raises(OperatorAuthorizationRequired, match="needs a G3 action binding"):
        engine.requirements_approve(objective=objective, digest=draft["digest"],
                                    authorization={"authorized_by": "operator-tty"})


def test_f8_question_answer_releases_only_the_question_blocker(tmp_path):
    from test_plan_assessment_dispatch import assess, assessment

    project = sample_project(tmp_path, gates={**DEFAULT_GATES, "require_plan_assessment": True})
    ticket = create_planned_ticket(project, tmp_path)
    engine = Engine.discover(project.root)
    draft = engine.requirements_propose(token=project.token, objective=ticket, items=ITEMS, brief=BRIEF)
    digest = draft["digest"]
    assert not engine.dispatch_explain(ticket, entrypoint="plan.assess")["allowed"]
    engine.requirements_trace(token=project.token, work_id=ticket, digest=digest, identifiers=["R-1"],
                              plan_revision=engine.requirements_show(ticket)["plan_revision"], reason="Bind the plan")
    question = engine.requirements_ask(token=project.token, objective=ticket, digest=digest, identifiers=["R-1"],
                                       question="Keep the current default?", recommendation="Keep it",
                                       alternatives=["Change it"], reason="Affects compatibility")
    assert engine.dispatch_explain(ticket, entrypoint="work.assign")["reason_codes"] == ["REQUIREMENT_QUESTION_OPEN"]
    assert not engine.dispatch_explain(ticket, entrypoint="plan.assess")["allowed"]
    engine.requirements_answer(objective=ticket, digest=digest, question_id=question["id"], answer="Keep it",
                               authorization={"authorized_by": "operator-tty"})
    assert engine.dispatch_explain(ticket, entrypoint="work.assign")["reason_codes"] == ["PLAN_ASSESSMENT_REQUIRED"]
    worker, out = assess(project, ticket)
    pack = engine.context_show(out["invocation"], "Ticket requirements")
    assert all(text in pack for text in ("R-1", ITEMS[0]["text"], ITEMS[0]["source"], "Keep it"))
    assert "R-2" not in pack and ITEMS[1]["text"] not in pack
    worker.submit("plan_assessment", assessment(
        requirement_trace=[{"requirement": "R-1", "status": "covered", "plan_reference": "step 1"}],
        risk_class={"minimum": 1, "reason": "bounded change", "requires_g3": False},
    ))
    assert engine.dispatch_explain(ticket, entrypoint="work.assign")["allowed"]


def test_f8_assessment_requirements_stay_current_only_for_unchanged_traced_items(tmp_path):
    from test_plan_assessment_dispatch import assess, assessment

    project = sample_project(tmp_path, gates={**DEFAULT_GATES, "require_plan_assessment": True})
    ticket = create_planned_ticket(project, tmp_path)
    engine = Engine.discover(project.root)

    def revise(items):
        draft = engine.requirements_propose(token=project.token, objective=ticket, items=items, brief=BRIEF)
        engine.requirements_trace(token=project.token, work_id=ticket, digest=draft["digest"], identifiers=["R-1"],
                                  plan_revision=engine.requirements_show(ticket)["plan_revision"], reason="Bind plan")

    result = assessment(requirement_trace=[{"requirement": "R-1", "status": "covered", "plan_reference": "step 1"}],
                        risk_class={"minimum": 1, "reason": "bounded change", "requires_g3": False})
    untraced, _ = assess(project, ticket)
    engine.requirements_propose(token=project.token, objective=ticket, items=ITEMS, brief=BRIEF)
    refusal = untraced.submit("plan_assessment", assessment(), expect_ok=False)
    assert refusal.error["details"]["reason"] == "assessment_requirements_changed"
    revise(ITEMS)
    digest = engine.requirements_show(ticket)["draft"]["digest"]
    question = engine.requirements_ask(token=project.token, objective=ticket, digest=digest, identifiers=["R-1"],
                                       question="Preserve the older default?", recommendation="Keep it",
                                       alternatives=["Use the new default"], reason="Affects compatibility")
    engine.requirements_answer(objective=ticket, digest=digest, question_id=question["id"],
                               answer="Keep the original default", authorization={"authorized_by": "operator-tty"})
    original, original_run = assess(project, ticket)
    related = {**ITEMS[0], "text": "Preserve default for earlier releases"}
    revise([related, ITEMS[1]])
    old_pack = engine.context_show(original_run["invocation"], "Ticket requirements")
    assert ITEMS[0]["text"] in old_pack and related["text"] not in old_pack
    assert '"basis": "current"' in old_pack
    refusal = original.submit("plan_assessment", result, expect_ok=False)
    assert refusal.error["details"]["reason"] == "assessment_requirements_changed"

    current, out = assess(project, ticket)
    current_pack = engine.context_show(out["invocation"], "Ticket requirements")
    assert all(text in current_pack for text in (related["text"], '"basis": "historical"', "Keep the original default"))
    refusal = current.submit("plan_assessment", assessment(), expect_ok=False)
    assert refusal.error["details"]["reason"] == "assessment_requirements_incomplete"
    current.submit("plan_assessment", result)
    revise([related, {**ITEMS[1], "text": "Document how to disable it"}])
    assert engine.dispatch_explain(ticket, entrypoint="work.assign")["allowed"]

    revise(ITEMS)
    assert engine.dispatch_explain(ticket, entrypoint="work.assign")["reason_codes"] == ["PLAN_ASSESSMENT_REQUIRED"]
    assert not engine.dispatch_explain(ticket, entrypoint="plan.assess")["allowed"]
    plan_unit(project, tmp_path, ticket, "Implement and verify the current requirement.\n", reason="Changed input")
    revise(ITEMS)
    replacement, _ = assess(project, ticket)
    replacement.submit("plan_assessment", result)
    assert engine.dispatch_explain(ticket, entrypoint="work.assign")["allowed"]
