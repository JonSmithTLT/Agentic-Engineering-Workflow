"""The plan assessor's entrypoint (E160 slice 2a; SYS-43): `aew plan assess <W>` dispatches a reviewer invocation at
scope ``plan_assessment`` for a Ticket's or a parent's accepted plan revision, pinned to that revision, with its own
read-only observation and a pack of its own. Only that dispatch may submit a plan assessment, a code reviewer never;
and once an assessment of the revision counts (the first one recorded, ruling 4 as built), no further assessor of that
revision is dispatched. The Lead session's route to the command is its typed tool (slice 2b): here the command runs
with the Lead credential."""

from __future__ import annotations

import json
import shlex
import sys
from pathlib import Path

import printed_commands as P
import pytest
from aewflow import (
    Role,
    complete_investigation,
    create_investigation,
    create_planned_ticket,
    create_unit,
    implement,
    plan_unit,
    sample_project,
)
from conftest import run_aew
from fake_harness import AGENT, HarnessLab
from invariants import assert_control_invariants

from aew.engine import gate_ops
from aew.engine.api import Engine
from aew.errors import ChangedSinceRead, OperatorAuthorizationRequired
from aew.knowledge import evidence as E
from aew.knowledge.manifest import DEFAULT_GATES


def assessment(**overrides):
    base = {"requirement_trace": [{"requirement": "subtract(5, 3) == 2", "status": "covered",
                                   "plan_reference": "step 1"}],
            "premises_challenged": [{"premise": "calc/core.py holds the arithmetic", "source": "plan",
                                     "challenge": "read calc/core.py", "outcome": "holds",
                                     "evidence": ["calc/core.py:1"]}],
            "findings": []}
    base.update(overrides)
    return {"claim": "the plan covers the requirement", "producer": {"model": "scripted-assessor"},
            "assessment": base}


@pytest.fixture
def lab(tmp_path):
    lab = HarnessLab.create(sample_project(tmp_path), tmp_path)
    yield lab
    lab.cleanup()


def follow(p, printed, fenced, *, env=None, stdin=None, **values):
    """Follow the printed command with observed values and its heredoc or supplied stdin, as the Lead would."""
    head, body = P.split(printed, fenced)
    body = stdin if body is None else body
    for name, value in values.items():
        head = head.replace(f"<{name}>", value)
    head, body = P.fill(head), (P.fill(body) if body is not None else None)
    argv = shlex.split(head)
    assert argv[0] == "aew"
    res = run_aew("-C", str(p.root), *argv[1:], input=body,
                  env={**(env or {}), "AEW_LEAD_TOKEN": p.token})
    assert res.returncode == 0, f"{head} failed: {res.stderr or res.stdout}"
    return res.json


def printed(message, word):
    """The one command ``message`` prints whose words include ``word``."""
    [found] = [(c, f) for c, f in P.commands(message) if word in c]
    return found


def assess(p, wid, *args):
    out = p.lead("plan", "assess", wid, *args)
    return Role(p, out["invocation_token"], Path(out["observation"]["path"])), out


def refused(p, *args):
    res = p.aew(*args, env={"AEW_LEAD_TOKEN": p.token})
    assert res.returncode != 0, res.stdout
    return res.error


def test_a_plan_assessor_of_a_ticket_is_pinned_to_its_accepted_revision_and_records_a_bound_assessment(tmp_path):
    p = sample_project(tmp_path)
    wid = create_planned_ticket(p, tmp_path)
    role, out = assess(p, wid)
    assert out["role"] == E.ASSESSOR_ARCHETYPE and out["role_card"] == E.ASSESSOR_CARD
    assert out["scope"] == E.ASSESSMENT_SCOPE and out["dispatch"]["entrypoint"] == "plan.assess"
    plan = p.ok("work", "show", wid)["control"]["plan"]
    assert out["plan_revision"] == E.plan_binding(plan)
    shown = p.ok("invoke", "show", out["invocation"])
    assert shown["dispatch"]["entrypoint"] == "plan.assess" and shown["plan_revision"] == E.plan_binding(plan)
    assert role.ok("whoami")["scope"] == E.ASSESSMENT_SCOPE
    rec = role.submit(E.PLAN_ASSESSMENT, assessment(), "Read the plan against the requirement.\n")
    assert rec["result"] == "pass" and rec["evaluated_snapshot"] == out["evaluated_snapshot"]
    sealed = [r for r in E.scan(p.root / ".aew", wid)[0] if r["id"] == rec["evidence"]][0]
    assert sealed["kind"] == E.PLAN_ASSESSMENT and sealed["plan_revision"] == E.plan_binding(plan)
    assert sealed["producer"]["role_card"]["id"] == E.ASSESSOR_CARD
    assert_control_invariants(p)


def test_a_plan_adopted_from_a_planners_proposal_is_assessed_by_a_run_other_than_that_planner(tmp_path):
    p = sample_project(tmp_path)
    planning = create_investigation(p, tmp_path, title="Plan subtraction", card="planner")
    proposal = complete_investigation(p, planning, kind="plan_proposal")
    planner = p.ok("work", "show", planning)["control"]["invocations"][0]
    target = create_unit(p, "ticket", "Add subtract()", cls=1, extra=(
        "--goal", "calc.core.subtract(5, 3) == 2", "--scope", "calc/**", "--scope", "tests/**"))
    revision = p.lead("plan", "adopt", "--assurance", "none", target, "--evidence", proposal, "--from", planning,
                      "--reason", "the planner's proposal")["revision_number"]
    p.lead("plan", "accept", target, "--revision", str(revision))
    engine = Engine(p.root, p.root / ".aew")
    unit = engine._k.store.current()["work"][target]
    assert engine._evidence._accepted_plan_author(unit)["invocation"] == planner  # what the check compares against
    role, out = assess(p, target)
    assert out["invocation"] != planner
    rec = role.submit(E.PLAN_ASSESSMENT, assessment(), "Read the adopted plan against the requirement.\n")
    assert rec["result"] == "pass"
    assert_control_invariants(p)


def test_a_parents_accepted_plan_is_assessed_too(tmp_path):
    p = sample_project(tmp_path)
    story = create_unit(p, "story", "Add subtraction", cls=1)
    plan_unit(p, tmp_path, story, "Split into a Ticket per operation.\n")
    role, out = assess(p, story)
    rec = role.submit(E.PLAN_ASSESSMENT, assessment(findings=[{"id": "A1", "severity": "major",
                                                                "summary": "no Ticket owns the integration proof"}]))
    assert rec["result"] == "fail"  # a major finding is required, and fails the assessment
    assert_control_invariants(p)


def test_dependent_dispatch_requires_current_assessments_of_the_ticket_and_its_parent(tmp_path):
    p = sample_project(tmp_path, gates={**DEFAULT_GATES, "require_plan_assessment": True})
    story = create_unit(p, "story", "Add subtraction", cls=1)
    plan_unit(p, tmp_path, story, "Split into a Ticket per operation.\n")
    ticket = create_planned_ticket(p, tmp_path, extra=("--parent", story))
    revision = p.rev()
    result = refused(p, "work", "assign", ticket)
    assert result["code"] == "DISPATCH_REFUSED"
    assert result["details"]["reason_codes"] == ["PLAN_ASSESSMENT_REQUIRED"]
    assert {item["details"]["work_id"] for item in result["details"]["blocking_conditions"]} == {story, ticket}
    for item in result["details"]["blocking_conditions"]:
        detail = item["details"]
        command, arguments = E.assessor_call(detail["work_id"], "the accepted plan needs independent assessment")
        assert command in item["message"] and arguments == detail["arguments"]
    assert p.rev() == revision

    for work_id in (story, ticket):
        role, _ = assess(p, work_id)
        role.submit(E.PLAN_ASSESSMENT, assessment(
            risk_class={"minimum": 1, "reason": "bounded change", "requires_g3": False},
        ))
    assert p.ok("dispatch", "explain", ticket, "--entrypoint", "work.assign")["allowed"]
    plan_unit(p, tmp_path, ticket, "A revised plan.\n", reason="change the implementation approach")
    result = refused(p, "work", "assign", ticket)
    assert [item["details"]["work_id"] for item in result["details"]["blocking_conditions"]] == [ticket]


def test_independent_class_floor_and_material_findings_block_dispatch(tmp_path):
    p = sample_project(tmp_path, gates={**DEFAULT_GATES, "require_plan_assessment": True})
    ticket = create_planned_ticket(p, tmp_path)
    role, _ = assess(p, ticket)
    record = role.submit(E.PLAN_ASSESSMENT, assessment(
        risk_class={"minimum": 2, "reason": "public interface changes", "requires_g3": False},
        findings=[{"id": "A1", "severity": "major", "summary": "No compatibility check"}],
    ))
    result = refused(p, "work", "assign", ticket)
    assert result["details"]["reason_codes"] == ["PLAN_ASSESSMENT_FINDINGS", "PLAN_CLASS_TOO_LOW"]
    engine = Engine.discover(p.root)
    args = {"work_id": ticket, "assessment_id": record["evidence"], "reason": "the public interface is unchanged"}
    binding = engine.plan_assessment_approval(ticket, record["evidence"])["binding"]
    with pytest.raises(OperatorAuthorizationRequired):
        engine.plan_assessment_decide(**args, risk_class=1, authorization=None)
    operator = {"authorized_by": "operator-tty"}
    engine.plan_assessment_decide(**args, risk_class=1, authorization=operator, binding=binding)
    assert refused(p, "work", "assign", ticket)["details"]["reason_codes"] == ["PLAN_ASSESSMENT_FINDINGS"]
    binding = engine.plan_assessment_approval(ticket, record["evidence"])["binding"]
    engine.plan_assessment_decide(**args, dismiss="A1", authorization=operator, binding=binding)
    assert p.ok("dispatch", "explain", ticket, "--entrypoint", "work.assign")["allowed"]
    plan_unit(p, tmp_path, ticket, "A revised plan.\n", reason="changed approach")
    with pytest.raises(ChangedSinceRead, match="changed since read"):
        engine.plan_assessment_decide(**args, dismiss="A1", authorization=operator, binding=binding)


@pytest.mark.parametrize(("minimum", "requires_g3"), [(3, False), (2, True)])
def test_an_assessment_requiring_g3_cannot_be_decided_by_the_terminal_fallback(tmp_path, minimum, requires_g3):
    p = sample_project(tmp_path, gates={**DEFAULT_GATES, "require_plan_assessment": True})
    ticket = create_planned_ticket(p, tmp_path)
    role, _ = assess(p, ticket)
    record = role.submit(E.PLAN_ASSESSMENT, assessment(
        risk_class={"minimum": minimum, "reason": "a trust boundary changes", "requires_g3": requires_g3},
    ))
    engine = Engine.discover(p.root)
    binding = engine.plan_assessment_approval(ticket, record["evidence"])["binding"]
    with pytest.raises(OperatorAuthorizationRequired, match="requires a G3 action binding"):
        engine.plan_assessment_decide(
            work_id=ticket, assessment_id=record["evidence"], risk_class=1,
            reason="disputed class", authorization={"authorized_by": "operator-tty"}, binding=binding,
        )


def test_class_zero_keeps_its_existing_eligibility_even_with_a_voluntary_assessment(tmp_path):
    p = sample_project(tmp_path, gates={**DEFAULT_GATES, "require_plan_assessment": True})
    ticket = create_planned_ticket(p, tmp_path, cls=0)
    role, _ = assess(p, ticket)
    role.submit(E.PLAN_ASSESSMENT, assessment(
        risk_class={"minimum": 1, "reason": "optional assessor's opinion", "requires_g3": False},
    ))
    assert p.ok("dispatch", "explain", ticket, "--entrypoint", "work.assign")["allowed"]


def test_a_code_reviewer_run_may_never_submit_a_plan_assessment(tmp_path):
    p = sample_project(tmp_path)
    wid = create_planned_ticket(p, tmp_path)
    impl = Role(p, p.lead("work", "assign", wid)["invocation_token"],
                Path(p.ok("work", "show", wid)["control"]["workspace"]["path"]))
    p.lead("work", "transition", wid, "--to", "RUNNING")
    implement(impl)
    p.lead("work", "transition", wid, "--to", "REVIEW_PENDING")
    out = p.lead("invoke", "create", wid, "--card", "code_reviewer")
    reviewer = Role(p, out["invocation_token"], Path(p.ok("work", "show", wid)["control"]["workspace"]["path"]))
    res = reviewer.submit(E.PLAN_ASSESSMENT, assessment(), expect_ok=False)
    assert res.returncode != 0
    assert res.error["code"] == "PERMISSION_DENIED"
    assert res.error["details"]["reason"] == "not_a_plan_assessment_dispatch"
    assert "plan assess command" in res.error["message"]  # what to do instead
    ok = reviewer.submit("review", {"claim": "c", "producer": {"model": "m"},
                                    "review": {"independence": "R1", "disposition": "pass", "findings": [],
                                               "resolved_findings": []}})
    assert ok["result"] == "pass"  # the same reviewer still submits its review


def test_a_plan_assessor_submits_only_its_assessment(tmp_path):
    p = sample_project(tmp_path)
    wid = create_planned_ticket(p, tmp_path)
    role, _ = assess(p, wid)
    res = role.submit("review", {"claim": "c", "producer": {"model": "m"},
                                 "review": {"independence": "R1", "disposition": "pass", "findings": [],
                                            "resolved_findings": []}}, expect_ok=False)
    assert res.returncode != 0 and res.error["code"] == "PERMISSION_DENIED"  # the card narrows it to the assessment


def test_a_second_assessor_of_an_assessed_revision_is_refused_and_a_new_revision_is_assessed_afresh(tmp_path):
    p = sample_project(tmp_path)
    wid = create_planned_ticket(p, tmp_path)
    role, _ = assess(p, wid)
    first = role.submit(E.PLAN_ASSESSMENT, assessment(findings=[{"id": "A1", "severity": "blocker",
                                                                  "summary": "the plan skips the test"}]))["evidence"]
    rev = p.rev()
    error = refused(p, "plan", "assess", wid)
    assert error["code"] == "ILLEGAL_TRANSITION"
    assert error["details"]["reason"] == "plan_revision_assessed" and error["details"]["counting"] == first
    assert error["details"]["result"] == "fail" and "aew plan propose" in error["message"]
    assert p.rev() == rev  # nothing committed
    explained = p.ok("dispatch", "explain", wid, "--entrypoint", "plan.assess")
    assert not explained["allowed"]  # the query equals the execution
    # A later submission by the same assessor is history: the first counts (ruling 4 as built).
    role.submit(E.PLAN_ASSESSMENT, assessment())
    plan = p.ok("work", "show", wid)["control"]["plan"]
    assert E.counting_assessment(E.scan(p.root / ".aew", wid)[0], plan)["id"] == first
    plan_unit(p, tmp_path, wid, "1. Add subtract(a, b).\n2. Add tests/test_subtract.py.\n", reason="a finding")
    again, out = assess(p, wid)
    assert out["plan_revision"]["revision"] == 2


def test_an_assessment_of_a_revision_replaced_after_dispatch_is_refused(tmp_path):
    p = sample_project(tmp_path)
    wid = create_planned_ticket(p, tmp_path)
    role, _ = assess(p, wid)
    plan_unit(p, tmp_path, wid, "A revised plan.\n", reason="revised")
    res = role.submit(E.PLAN_ASSESSMENT, assessment(), expect_ok=False)
    assert res.returncode != 0 and res.error["code"] == "GATE_UNSATISFIED"
    assert res.error["details"]["reason"] == "plan_revision_changed"


def test_nothing_is_assessed_without_an_accepted_plan_and_a_code_reviewer_card_never_assesses(tmp_path):
    p = sample_project(tmp_path)
    wid = create_unit(p, "ticket", "Unplanned", extra=("--goal", "g", "--scope", "calc/**"))
    error = refused(p, "plan", "assess", wid)
    assert error["code"] == "ILLEGAL_TRANSITION" and error["details"]["reason"] == "no_accepted_plan"
    planned = create_planned_ticket(p, tmp_path)
    error = refused(p, "plan", "assess", planned, "--card", "code_reviewer")
    assert error["code"] == "USAGE" and error["details"]["reason"] == "card_not_an_assessor"


def test_the_assessors_pack_holds_the_plan_and_the_request_and_no_planner_reasoning(tmp_path):
    p = sample_project(tmp_path)
    story = create_unit(p, "story", "Arithmetic", cls=1, extra=("--goal", "every operation is tested"))
    plan_unit(p, tmp_path, story, "One Ticket per operation.\n")
    wid = create_planned_ticket(p, tmp_path, extra=("--parent", story))
    _, out = assess(p, story)
    pack = run_aew("-C", str(p.root), "context", "show", out["invocation"]).stdout
    assert "## Accepted plan" in pack and "One Ticket per operation." in pack
    assert "## Assessment scope" in pack and f"aew submit --kind {E.PLAN_ASSESSMENT}" in pack
    assert "## Open review findings" not in pack and "## Change under review" not in pack
    assert "## Consumed inputs" not in pack
    _, ticket = assess(p, wid)
    pack = run_aew("-C", str(p.root), "context", "show", ticket["invocation"]).stdout
    assert "## The request as recorded" in pack and "Story " + story in pack
    assert "every operation is tested" in pack


def test_a_ticket_with_no_plan_is_assessed_by_following_the_refusals_steps(tmp_path):
    """#581 review, F4: `no_accepted_plan` names the steps for a unit with no proposal, and following them works."""
    p = sample_project(tmp_path)
    wid = create_unit(p, "ticket", "Unplanned", extra=("--goal", "g", "--scope", "calc/**"))
    error = refused(p, "plan", "assess", wid)
    plan = tmp_path / "plan.md"
    plan.write_text("1. Change calc/core.py.\n", encoding="utf-8")
    # as_posix: the reader's shell line is split as a POSIX shell splits it, where a backslash is an escape
    proposed = follow(p, *printed(error["message"], "plan propose"), file=plan.as_posix())
    shown = Engine.discover(p.root).status(wid)["work_unit"]["plans"][-1]
    follow(p, *printed(error["message"], "plan accept"), n=str(proposed["revision_number"]),
           **{"shown digest": shown["sha256"]})
    assert assess(p, wid)[1]["plan_revision"]["revision"] == proposed["revision_number"]


def test_after_an_assessors_run_the_printed_step_ends_it_and_the_assessment_still_counts(lab, tmp_path):
    """#581 review, F2: nothing ingests a plan assessment. The finished run's next action says it is recorded and
    counts, and prints the step that ends the invocation; following it retires the observation and the credential."""
    p = lab.project
    wid = create_planned_ticket(p, tmp_path)
    lab.script("default", [{"do": "submit", "kind": E.PLAN_ASSESSMENT, "meta": assessment()}])
    out = lab.lead("plan", "assess", wid, "--launch")
    assert lab.wait(out["launch"]["run"])["status"] == "ended_with_evidence"
    [entry] = [r for r in lab.ok("resume", "--json")["harness_runs"] if r["invocation"] == out["invocation"]]
    action = entry["action"]
    assert "is the assessment that counts" in action and "ingest" not in action.replace("nothing ingests it", "")
    follow(p, *printed(action, "invoke cancel"), env=lab.env)
    inv = p.ok("invoke", "show", out["invocation"])
    assert inv["status"] != "active" and inv["observation"]["status"] != "active"
    assert not any(r["invocation"] == out["invocation"] for r in lab.ok("resume", "--json").get("harness_runs", []))
    plan = p.ok("work", "show", wid)["control"]["plan"]
    assert E.counting_assessment(E.scan(p.root / ".aew", wid)[0], plan)["producer"]["invocation"] == out["invocation"]
    assert_control_invariants(p)


def in_lead_session(lab, tmp_path, name, steps):
    """Run ``steps`` as a Lead session's model would, through its own shell (`aew lead session`), and return the
    transcript: what each command answered."""
    script, transcript = tmp_path / f"{name}.json", tmp_path / f"{name}.jsonl"
    script.write_text(json.dumps(steps), encoding="utf-8")
    res = run_aew("-C", str(lab.root), "lead", "session", "--", sys.executable, str(AGENT), "--script", str(script),
                  "--transcript", str(transcript), env={**lab.env, "AEW_LEAD_TOKEN": lab.project.token}, timeout=600)
    assert res.returncode == 0, res.stderr
    return [json.loads(line) for line in transcript.read_text(encoding="utf-8").splitlines()]


def typed_step(p, command, arguments):
    """A Lead session's model running a printed typed call, ``arguments`` on stdin with its last result's revision."""
    head, _ = P.split(command, False)
    return {"do": "aew", "args": shlex.split(head)[1:], "stdin": json.dumps(arguments)}


def answered(entry):
    return json.loads(entry["result"]["stdout"])


@pytest.fixture
def lead_lab(tmp_path):
    lab = HarnessLab.create(sample_project(tmp_path), tmp_path, lead_session=True)
    yield lab
    lab.cleanup()


def test_an_assessor_of_a_replaced_revision_is_dispatched_again_from_a_lead_session_as_the_refusal_says(
        lead_lab, tmp_path):
    """#586 review, m1: `plan_revision_changed` names the Lead's typed dispatch and its arguments, which a Lead
    session runs as printed; the new assessor assesses the revision now accepted."""
    lab, p = lead_lab, lead_lab.project
    wid = create_planned_ticket(p, tmp_path)
    role, _ = assess(p, wid)
    plan_unit(p, tmp_path, wid, "A revised plan.\n", reason="revised")
    res = role.submit(E.PLAN_ASSESSMENT, assessment(), expect_ok=False)
    error = res.error
    assert error["details"]["reason"] == "plan_revision_changed"
    lab.script("default", [{"do": "submit", "kind": E.PLAN_ASSESSMENT, "meta": assessment()}])
    command, _ = printed(error["message"], "lead tool")
    [entry] = in_lead_session(lab, tmp_path, "again", [typed_step(p, command, error["details"]["arguments"])])
    out = answered(entry)
    assert out["ok"], out["stopped"]
    assert out["result"]["plan_revision"]["revision"] == 2
    assert lab.wait(out["result"]["launch"]["run"])["status"] == "ended_with_evidence"


def test_an_assessor_whose_pack_drifted_is_dispatched_again_from_a_lead_session_by_its_commands(lead_lab, tmp_path):
    """#586 review, m1: the commands that re-dispatch an assessor, followed as printed from a Lead session: the
    cancellation through its shell, then the typed dispatch with the entry's arguments."""
    lab, p = lead_lab, lead_lab.project
    wid = create_planned_ticket(p, tmp_path)
    _, out = assess(p, wid)
    current = Engine.discover(p.root)._k.store.current()  # the state the commands are printed from
    entry = gate_ops.redispatch_entry(current, out["invocation"], current["invocations"][out["invocation"]],
                                      "its pack drifted")
    cancel, dispatch = entry["commands"]
    assert "operator" not in entry  # the built-in card: the typed route dispatches it
    head, _ = P.split(cancel, False)
    args = shlex.split(head.replace("<revision from aew status>", str(p.rev())))[1:]
    [cancelled] = in_lead_session(lab, tmp_path, "cancel", [
        {"do": "aew", "args": args, "stdin": "".join(f"{k}: {v}\n" for k, v in entry["fields"].items())}])
    assert cancelled["result"]["exit"] == 0, cancelled
    assert p.ok("invoke", "show", out["invocation"])["status"] == "cancelled"
    lab.script("default", [{"do": "submit", "kind": E.PLAN_ASSESSMENT, "meta": assessment()}])
    [again] = in_lead_session(lab, tmp_path, "dispatch", [typed_step(p, dispatch, entry["arguments"])])
    result = answered(again)["result"]
    assert result["role_card"] == E.ASSESSOR_CARD and result["scope"] == E.ASSESSMENT_SCOPE
    assert lab.wait(result["launch"]["run"])["status"] == "ended_with_evidence"
    assert_control_invariants(p)


def test_an_assessor_of_another_card_is_dispatched_again_by_the_operator(lab, tmp_path):
    """#586 review, m1: the typed route takes no card, so the entry says the operator runs the `--card` form, and that
    form runs as printed at the operator's own terminal."""
    from aew import roles

    p = lab.project
    wid = create_planned_ticket(p, tmp_path)
    built_in = (Path(roles.__file__).parent / "cards" / f"{E.ASSESSOR_CARD}.yaml").read_text(encoding="utf-8")
    catalog = p.root / ".aew" / "roles"
    catalog.mkdir(parents=True, exist_ok=True)
    (catalog / "custom_assessor.yaml").write_text(
        built_in.replace(f"role: {E.ASSESSOR_CARD}", "role: custom_assessor"), encoding="utf-8")
    _, out = assess(p, wid, "--card", "custom_assessor")
    current = Engine.discover(p.root)._k.store.current()
    entry = gate_ops.redispatch_entry(current, out["invocation"], current["invocations"][out["invocation"]], "drift")
    [operator_form] = P.commands(entry["operator"])
    p.lead("invoke", "cancel", out["invocation"], "--reason", "drift")
    lab.script("default", [{"do": "submit", "kind": E.PLAN_ASSESSMENT, "meta": assessment()}])
    again = follow(p, *operator_form, env=lab.env)
    assert again["role_card"] == "custom_assessor"
    assert lab.wait(again["launch"]["run"])["status"] == "ended_with_evidence"


def test_a_code_reviewer_is_offered_no_plan_assessment_and_an_assessor_only_its_assessment(tmp_path):
    """#581 review, F1: what a run is offered (its bridge operations and expected kinds) is what it may submit."""
    p = sample_project(tmp_path)
    wid = create_planned_ticket(p, tmp_path)
    role, _ = assess(p, wid)
    me = role.ok("whoami")
    assert f"submit.{E.PLAN_ASSESSMENT}" in me["operations"] and "submit.review" not in me["operations"]
    assert me["expected_kinds"] == [E.PLAN_ASSESSMENT]
    other = create_planned_ticket(p, tmp_path, title="Other")
    impl = Role(p, p.lead("work", "assign", other)["invocation_token"],
                Path(p.ok("work", "show", other)["control"]["workspace"]["path"]))
    p.lead("work", "transition", other, "--to", "RUNNING")
    implement(impl)
    p.lead("work", "transition", other, "--to", "REVIEW_PENDING")
    out = p.lead("invoke", "create", other, "--card", "code_reviewer")
    reviewer = Role(p, out["invocation_token"], Path(p.ok("work", "show", other)["control"]["workspace"]["path"]))
    me = reviewer.ok("whoami")
    assert "submit.review" in me["operations"] and f"submit.{E.PLAN_ASSESSMENT}" not in me["operations"]
    assert me["expected_kinds"] == ["review"]


def resolve_assess(p, env, subject, rationale="the plan rests on code I have not read"):
    """The Lead's typed route (E160 slice 2b): `resolve`, choice `assess_plan`, through `aew lead tool`."""
    arguments = {"subject": subject, "choice": "assess_plan", "rationale": rationale}
    return run_aew("-C", str(p.root), "lead", "tool", "resolve", "--arguments", "-", input=json.dumps(arguments),
                   env={**env, "AEW_LEAD_TOKEN": p.token})


def test_the_leads_typed_route_dispatches_and_launches_an_assessor_of_the_accepted_plan(lab, tmp_path):
    """`resolve` with `assess_plan` on `<W>#plan` dispatches through the `plan.assess` entrypoint with the typed
    channel's provenance and launches the run in the same commit; the run's supervisor holds the credential, so the
    result carries none. The same refusals hold: a second assessor of a revision that is assessed is refused."""
    p = lab.project
    wid = create_planned_ticket(p, tmp_path)
    gate_file = p.root / ".aew/policy/gates.yaml"
    with gate_file.open("a", encoding="utf-8") as stream:
        stream.write("require_plan_assessment: true\n")
    p.adopt_policy()
    refusal = p.ok("dispatch", "explain", wid, "--entrypoint", "work.assign")
    [blocker] = refusal["blocking_conditions"]
    assert blocker["code"] == "PLAN_ASSESSMENT_REQUIRED"
    arguments = blocker["details"]["arguments"]
    lab.script("default", [{"do": "submit", "kind": E.PLAN_ASSESSMENT, "meta": assessment(
        risk_class={"minimum": 1, "reason": "bounded code change", "requires_g3": False},
    )}])
    res = run_aew("-C", str(p.root), "lead", "tool", "resolve", "--arguments", "-", input=json.dumps(arguments),
                  env={**lab.env, "AEW_LEAD_TOKEN": p.token})
    assert res.returncode == 0, res.stderr or res.stdout
    out = res.json
    assert out["ok"] and [s["primitive"] for s in out["completed_steps"]] == ["plan.assess"]
    assert "aew1." not in res.stdout  # no credential reaches the Lead
    inv = p.ok("work", "show", wid)["control"]["invocations"][-1]
    shown = p.ok("invoke", "show", inv)
    assert shown["scope"] == E.ASSESSMENT_SCOPE and shown["dispatch"]["entrypoint"] == "plan.assess"
    run = shown["runs"][-1]["run"]
    assert shown["runs"][-1]["dispatch"]["covered_by"] == "plan.assess"
    assert lab.wait(run)["status"] == "ended_with_evidence"
    # The call's rationale is the dispatch's recorded reason (#586 review, m3).
    [entry] = [t for t in Engine.discover(p.root).history_log(since=0)["transitions"] if t["op"] == "plan.assess"]
    assert entry["reason"] == arguments["rationale"]
    again = resolve_assess(p, lab.env, f"{wid}{E.PLAN_ITEM}")
    assert again.returncode != 0 and again.json["stopped"]["error"]["details"]["reason"] == "plan_revision_assessed"
    assert_control_invariants(p)


def test_the_typed_route_takes_only_a_plan_subject(tmp_path):
    p = sample_project(tmp_path)
    wid = create_planned_ticket(p, tmp_path)
    rev = p.rev()
    for subject in (wid, f"{wid}#plan:1", "#plan"):
        res = resolve_assess(p, {}, subject)
        assert res.returncode != 0 and res.json["stopped"]["error"]["details"]["reason"] == "plan_subject", subject
    assert p.rev() == rev


def test_a_lead_session_assesses_a_plan_through_resolve_and_never_through_its_shell(tmp_path):
    """E160 slice 2b, in a real Lead session: the typed `resolve` call over the `aew-lead` MCP transport dispatches the
    assessor with the session's channel, while the same command relayed from the session's shell is refused (TYPED_ONLY)
    and changes nothing."""
    lab = HarnessLab.create(sample_project(tmp_path), tmp_path, lead_session=True)
    try:
        p = lab.project
        wid = create_planned_ticket(p, tmp_path)
        lab.script("default", [{"do": "submit", "kind": E.PLAN_ASSESSMENT, "meta": assessment()}])
        probe = Path(__file__).resolve().parents[1] / "helpers" / "mcp_probe_agent.py"
        script, transcript = tmp_path / "mcp.json", tmp_path / "mcp.jsonl"
        script.write_text(json.dumps([
            {"rpc": "initialize", "params": {"protocolVersion": "2025-06-18"}}, {"notify": "notifications/initialized"},
            {"call": "status", "arguments": {}},
            {"call": "resolve", "arguments": {"subject": f"{wid}{E.PLAN_ITEM}",
                                              "choice": "assess_plan", "rationale": "the plan rests on unread code"}},
        ]), encoding="utf-8")
        res = run_aew("-C", str(p.root), "lead", "session", "--", sys.executable, str(probe), "--script", str(script),
                      "--transcript", str(transcript), env={**lab.env, "AEW_LEAD_TOKEN": p.token}, timeout=600)
        assert res.returncode == 0, res.stderr
        steps = [json.loads(line) for line in transcript.read_text(encoding="utf-8").splitlines()]
        result = steps[3]["reply"]["result"]["structuredContent"]
        assert result["ok"], result["stopped"]
        inv = p.ok("invoke", "show", result["result"]["invocation"])
        assert inv["dispatch"]["entrypoint"] == "plan.assess" and inv["dispatch"]["channel"] == "lead_mcp"
        assert lab.wait(inv["runs"][-1]["run"])["status"] == "ended_with_evidence"
        rev = p.rev()
        shell = tmp_path / "shell.json"
        shell.write_text(json.dumps([{"do": "lead", "args": ["plan", "assess", wid, "--launch"]}]), encoding="utf-8")
        res = run_aew("-C", str(p.root), "lead", "session", "--", sys.executable, str(AGENT), "--script", str(shell),
                      "--transcript", str(tmp_path / "shell.jsonl"), env={**lab.env, "AEW_LEAD_TOKEN": p.token},
                      timeout=600)
        relayed = json.loads((tmp_path / "shell.jsonl").read_text(encoding="utf-8").splitlines()[-1])
        assert "use its typed route" in json.dumps(relayed), relayed
        assert p.rev() == rev
        assert_control_invariants(p)
    finally:
        lab.cleanup()


def test_a_launch_that_fails_after_the_dispatch_still_reports_the_committed_step(lab, tmp_path, monkeypatch):
    """#586 review, m2: the dispatch commits, then the launch fails; the result names the committed step, so a Lead
    that trusts `completed_steps` does not call again for a second assessor."""
    from aew import errors
    from aew.surface import run
    from aew.surface.context import SurfaceContext

    p = lab.project  # its execution policy pins a harness, so the dispatch commits its run
    for name, value in lab.env.items():  # in this process, as the CLI would run: the lab's harness adapter
        monkeypatch.setenv(name, value)
    wid = create_planned_ticket(p, tmp_path)
    engine = Engine.discover(p.root)

    def fails(out):
        raise errors.HarnessLaunchFailed("the run's supervisor did not take custody", run="R-INV-0001-1",
                                         committed=True)

    monkeypatch.setattr(engine, "launch_dispatched", fails)
    rev = p.rev()
    out = run.run_tool(engine, SurfaceContext.outside_session(), "resolve",
                       {"subject": f"{wid}{E.PLAN_ITEM}", "choice": "assess_plan",
                        "rationale": "r"}, token=p.token)
    assert [s["primitive"] for s in out["completed_steps"]] == ["plan.assess"], out["stopped"]
    assert out["completed_steps"][0]["revision"] == rev + 1 == p.rev()
    assert out["stopped"]["boundary"] == "launch_failed"
    assert out["stopped"]["error"]["code"] == "HARNESS_LAUNCH_FAILED"


def custom_assessor_card(p):
    """A project card of the assessor archetype other than the built-in one (the typed route cannot dispatch it)."""
    from aew import roles

    built_in = (Path(roles.__file__).parent / "cards" / f"{E.ASSESSOR_CARD}.yaml").read_text(encoding="utf-8")
    catalog = p.root / ".aew" / "roles"
    catalog.mkdir(parents=True, exist_ok=True)
    (catalog / "custom_assessor.yaml").write_text(
        built_in.replace(f"role: {E.ASSESSOR_CARD}", "role: custom_assessor"), encoding="utf-8")
    return "custom_assessor"


def follow_the_assessors_entry(lab, tmp_path, entry, card):
    """#586 quick check, M-a: the stale-invocation entry a correction recorded for an active plan assessor, followed
    to its outcome: the cancellation from a Lead session's shell, then the built-in card's typed dispatch from the
    session, or another card's `--card` form at the operator's own terminal."""
    p = lab.project
    cancel = entry["commands"][0]
    head, _ = P.split(cancel, False)
    args = shlex.split(head.replace("<revision from aew status>", str(p.rev())))[1:]
    [cancelled] = in_lead_session(lab, tmp_path, f"cancel-{card}", [
        {"do": "aew", "args": args, "stdin": "".join(f"{k}: {json.dumps(v)}\n" for k, v in entry["fields"].items())}])
    assert cancelled["result"]["exit"] == 0, cancelled
    assert p.ok("invoke", "show", entry["invocation"])["status"] == "cancelled"
    lab.script("default", [{"do": "submit", "kind": E.PLAN_ASSESSMENT, "meta": assessment()}])
    if card == E.ASSESSOR_CARD:
        assert "operator" not in entry
        [again] = in_lead_session(lab, tmp_path, f"dispatch-{card}", [typed_step(p, entry["commands"][1],
                                                                                 entry["arguments"])])
        result = answered(again)["result"]
    else:
        [operator_form] = P.commands(entry["operator"])
        result = follow(p, *operator_form, env=lab.env)
    assert result["role_card"] == card and result["scope"] == E.ASSESSMENT_SCOPE
    assert lab.wait(result["launch"]["run"])["status"] == "ended_with_evidence"


@pytest.mark.parametrize("custom", [False, True], ids=["built-in card", "custom card"])
def test_a_scope_add_with_an_active_plan_assessor_is_recorded_and_its_entry_is_followed(lead_lab, tmp_path, custom):
    """#586 quick check, M-a: a real `resolve` `add_scope` while the Ticket's plan assessor is active is recorded (the
    correction's schema takes the assessor's entry), and the entry it names re-dispatches the assessor."""
    import yaml
    from aewflow import assign

    from aew.engine import scope_ops as SC
    from aew.surface import run
    from aew.surface.context import SurfaceContext

    lab, p = lead_lab, lead_lab.project
    wid = create_planned_ticket(p, tmp_path, scope=("calc/core.py",))
    card = custom_assessor_card(p) if custom else E.ASSESSOR_CARD
    _, out = assess(p, wid, *(("--card", card) if custom else ()))
    assign(p, wid)
    arguments = {"subject": SC.item_id(wid, "tests/test_core.py"), "choice": SC.CHOICE,
                 "rationale": "the change to core needs its existing test extended"}
    added = run.run_tool(Engine.discover(p.root), SurfaceContext.outside_session(), "resolve", arguments,
                         token=p.token)
    assert added["ok"], added["stopped"]
    unit = Engine.discover(p.root)._k.store.current()["work"][wid]
    doc = yaml.safe_load((p.root / ".aew" / unit[SC.UNIT_KEY][-1]["record"]).read_text(encoding="utf-8"))
    [entry] = [s for s in doc["stale_invocations"] if s["invocation"] == out["invocation"]]
    assert entry["arguments"]["subject"] == f"{wid}{E.PLAN_ITEM}" and ("operator" in entry) == custom
    follow_the_assessors_entry(lab, tmp_path, entry, card)
    assert_control_invariants(p)


@pytest.mark.parametrize("custom", [False, True], ids=["built-in card", "custom card"])
def test_a_gate_replacement_with_an_active_plan_assessor_is_recorded_and_its_entry_is_followed(lead_lab, tmp_path,
                                                                                               custom):
    """#586 quick check, M-a: a real `resolve` `replace_gate` on a Story whose child's plan assessor is active is
    recorded, and the entry it names re-dispatches the assessor."""
    import yaml

    from aew.engine.store import Transition
    from aew.surface import run
    from aew.surface.context import SurfaceContext

    lab, p = lead_lab, lead_lab.project
    story = create_unit(p, "story", "Objective")
    child = create_planned_ticket(p, tmp_path, extra=("--parent", story))
    card = custom_assessor_card(p) if custom else E.ASSESSOR_CARD
    _, out = assess(p, child, *(("--card", card) if custom else ()))
    prose = "the targeted tests pass and the module stays under 300 lines"
    engine = Engine.discover(p.root)
    with engine.store.session() as s:  # a parent written before ITEMS 55 holds a gate no unit type can satisfy
        s.state["work"][story]["policy"] = {"mandatory_gates": [prose], "min_descendant_class": None,
                                            "rationale": None}
        s.commit(Transition(op="test.seed", actor={"kind": "test"}, summary="a parent written before ITEMS 55"))
    subject = gate_ops.item_id(story, prose)
    shown = next(item for item in engine.gate_items(story) if item["id"] == subject)
    arguments = {"subject": subject, "choice": "replace_gate", "replacement": "check:unit",
                 "approval_digest": shown["approval_subjects"]["check:unit"]["digest"],
                 "rationale": "the targeted check is that standard"}
    replaced = run.run_tool(Engine.discover(p.root), SurfaceContext.outside_session(), "resolve", arguments,
                            token=p.token)
    assert replaced["ok"], replaced["stopped"]
    [entry] = [s for s in replaced["result"]["stale_invocations"] if s["invocation"] == out["invocation"]]
    pointer = Engine.discover(p.root)._k.store.current()["work"][story]["policy"]["corrections"][-1]
    record = yaml.safe_load((p.root / ".aew" / pointer["path"]).read_text(encoding="utf-8"))
    assert entry in record["stale_invocations"] and ("operator" in entry) == custom
    follow_the_assessors_entry(lab, tmp_path, entry, card)


def test_an_assessor_that_follows_its_pack_submits_an_assessment_that_is_recorded(tmp_path):
    """Register E366: the report format an assessor's pack prints, filled in as its placeholders ask and nothing
    added, is a plan assessment the engine records; and the pack asks for nothing its scope refuses."""
    import re

    import yaml

    p = sample_project(tmp_path)
    wid = create_planned_ticket(p, tmp_path)
    role, out = assess(p, wid)
    pack = run_aew("-C", str(p.root), "context", "show", out["invocation"]).stdout
    assert "resolved_findings" not in pack and "re-review" not in pack and "diff" not in pack.lower().split(
        "## accepted plan")[0]
    fence = re.search(r"^```markdown\n---\n(.*?)\n---\n", pack, re.S | re.M)
    filled = re.sub(r"<[^>\n]+>", "as found in the plan and the source", fence.group(1))
    rec = role.submit(E.PLAN_ASSESSMENT, yaml.safe_load(filled), "Followed the pack.\n")
    assert rec["result"] == "pass"
