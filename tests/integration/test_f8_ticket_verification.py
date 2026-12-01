"""A scoped requirement survives verification only with evidence of its current version."""

from pathlib import Path

import pytest
from aewflow import Role, assign, create_planned_ticket, implement, prepare_and_validate, review, sample_project

from aew.engine.api import Engine
from aew.knowledge.manifest import DEFAULT_GATES


def open_verifier(project, ticket):
    implement(assign(project, ticket))
    project.lead("work", "transition", ticket, "--to", "REVIEW_PENDING")
    project.lead("review", "ingest", ticket, "--evidence", review(project, ticket))
    project.lead("work", "transition", ticket, "--to", "VERIFY_PENDING")
    opened = project.lead("invoke", "create", ticket, "--role", "verifier")
    workspace = project.ok("work", "show", ticket)["control"]["workspace"]["path"]
    return opened["invocation"], Role(project, opened["invocation_token"], Path(workspace))


def report_for(verifier):
    unit, contract = verifier.check("unit")["evidence"], verifier.check("guardrails")["evidence"]
    return {"claim": "Verify the arithmetic change", "producer": {"model": "scripted-verifier"},
            "verification": {"claims": [
                {"type": "goal_backwards", "claim": "The public module's new function passes its tests",
                 "result": "pass", "checks": [unit]},
                {"type": "contract", "claim": "The change stays within the declared scope",
                 "result": "pass", "checks": [contract]},
            ]}}


def test_f8_ticket_verification_counts_only_accepted_current_requirement_claims(tmp_path):
    project = sample_project(tmp_path, gates={**DEFAULT_GATES, "requirements_intake": True})
    ticket = create_planned_ticket(project, tmp_path)
    engine = Engine.discover(project.root)
    behavior = {"id": "R-1", "text": "Expose the requested public subtract operation", "source": "Opening request"}
    docs = {"id": "R-2", "text": "Document arithmetic in a separate Ticket", "source": "Opening request"}
    environment = {"AEW_LEAD_TOKEN": project.token}

    def revise(required, unrelated):
        pointer = engine.requirements_propose(token=project.token, objective=ticket, items=[required, unrelated],
                                              brief="This Ticket implements the arithmetic operation.")
        engine.requirements_trace(token=project.token, work_id=ticket, digest=pointer["digest"], identifiers=["R-1"],
                                  plan_revision=engine.requirements_show(ticket)["plan_revision"], reason="Bind proof")

    revise(behavior, docs)
    invocation, verifier = open_verifier(project, ticket)
    shown = engine.context_show(invocation, "Ticket requirements")
    assert behavior["text"] in shown and "R-1" in shown and "R-2" not in shown
    meta = report_for(verifier)
    goal = meta["verification"]["claims"][0]

    denied = verifier.submit("verification", meta, expect_ok=False)
    assert denied.error["details"]["reason"] == "verification_requirements_incomplete"
    goal["requirements"] = ["R-2"]
    denied = verifier.submit("verification", meta, expect_ok=False)
    assert denied.error["details"]["reason"] == "verification_requirements_incomplete"
    goal["requirements"] = ["R-1"]
    report = verifier.submit("verification", meta)
    assert engine.requirements_show(ticket)["verification"]["accepted_claims"] == {"R-1": []}
    changed = {**behavior, "text": "Require the public subtraction path to preserve operand order"}
    revise(changed, docs)
    denied = verifier.submit("verification", meta, expect_ok=False)
    assert denied.error["details"]["reason"] == "verification_requirements_changed"
    denied = project.aew("verify", "ingest", ticket, "--evidence", report["evidence"], env=environment)
    assert "requirements" in denied.error["details"]

    revise(behavior, {**docs, "text": "Document the new arithmetic option separately"})
    project.lead("verify", "ingest", ticket, "--evidence", report["evidence"])
    claims = engine.requirements_show(ticket)["verification"]["accepted_claims"]
    assert claims == {"R-1": [{"evidence": report["evidence"], "result": "pass", "checks": goal["checks"],
                                "snapshot": report["evaluated_snapshot"]["relevant_inputs_fingerprint"]}]}
    project.lead("work", "transition", ticket, "--to", "COMMIT_READY")
    candidate = prepare_and_validate(project, ticket)

    revise(changed, docs)
    assert engine.requirements_show(ticket)["verification"]["accepted_claims"] == {"R-1": []}
    denied = project.aew("integrate", "publish", ticket, "--candidate", candidate["candidate"], env=environment)
    assert "verification_goal_backwards" in denied.error["details"]["unmet"]


@pytest.mark.parametrize("before_publish", [False, True], ids=["before-submit-and-ingest", "before-publish"])
def test_opening_intake_invalidates_earlier_unscoped_verification(tmp_path, before_publish):
    gate = "verification_goal_backwards"
    policy = {**DEFAULT_GATES, "requirements_intake": True, "waivable_gates": [gate]}
    project = sample_project(tmp_path, gates=policy)
    ticket = create_planned_ticket(project, tmp_path)
    engine = Engine.discover(project.root)
    invocation, verifier = open_verifier(project, ticket)
    meta = report_for(verifier)
    report = verifier.submit("verification", meta)
    if before_publish:
        project.lead("verify", "ingest", ticket, "--evidence", report["evidence"])
        project.lead("gate", "waive", ticket, "--gate", gate, "--reason", "This earlier request used a legacy waiver")
        project.lead("work", "transition", ticket, "--to", "COMMIT_READY")
        candidate = prepare_and_validate(project, ticket)

    engine.requirements_propose(token=project.token, objective=ticket, brief="Prove the operation's compatibility.",
                               items=[{"id": "R-1", "text": "Preserve compatibility", "source": "Operator request"}])
    environment = {"AEW_LEAD_TOKEN": project.token}
    view = project.ok("gate", "show", ticket)
    assert gate in view["obligations"]["non_waivable"]
    refused = project.aew("gate", "waive", ticket, "--gate", gate, "--reason", "Ordinary gate waiver",
                          "--approval-digest", view["gate_approval_digests"][gate], env=environment)
    assert "needs scoped requirement verification" in refused.error["message"]
    if before_publish:
        denied = project.aew("integrate", "publish", ticket, "--candidate", candidate["candidate"], env=environment)
        assert gate in denied.error["details"]["unmet"]
        return

    denied = verifier.submit("verification", meta, expect_ok=False)
    assert denied.error["details"]["reason"] == "verification_requirements_changed"
    denied = project.aew("verify", "ingest", ticket, "--evidence", report["evidence"], env=environment)
    assert "requirements" in denied.error["details"]
    project.lead("invoke", "cancel", invocation, "--reason", "The intake was opened")
    decision = engine.dispatch_explain(ticket, entrypoint="invoke.create.mutating", role="verifier")
    blocked, = decision["blocking_conditions"]
    assert not decision["allowed"] and blocked["details"]["reason"] == "requirement_trace_stale"
