"""A scoped requirement survives verification only with evidence of its current version."""

from pathlib import Path

from aewflow import Role, assign, create_planned_ticket, implement, review, sample_project

from aew.engine import gates
from aew.engine.api import Engine
from aew.knowledge.manifest import DEFAULT_GATES


def test_f8_ticket_verification_counts_only_accepted_current_requirement_claims(tmp_path):
    project = sample_project(tmp_path, gates={**DEFAULT_GATES, "requirements_intake": True})
    ticket = create_planned_ticket(project, tmp_path)
    engine = Engine.discover(project.root)
    behavior = {"id": "R-1", "text": "Expose the requested public subtract operation", "source": "Opening request"}
    docs = {"id": "R-2", "text": "Document arithmetic in a separate Ticket", "source": "Opening request"}

    def revise(required, unrelated):
        pointer = engine.requirements_propose(token=project.token, objective=ticket, items=[required, unrelated],
                                              brief="This Ticket implements the arithmetic operation.")
        engine.requirements_trace(token=project.token, work_id=ticket, digest=pointer["digest"], identifiers=["R-1"],
                                  plan_revision=engine.requirements_show(ticket)["plan_revision"], reason="Bind proof")

    revise(behavior, docs)
    implement(assign(project, ticket))
    project.lead("work", "transition", ticket, "--to", "REVIEW_PENDING")
    project.lead("review", "ingest", ticket, "--evidence", review(project, ticket))
    project.lead("work", "transition", ticket, "--to", "VERIFY_PENDING")
    opened = project.lead("invoke", "create", ticket, "--role", "verifier")
    shown = engine.context_show(opened["invocation"], "Ticket requirements")
    assert behavior["text"] in shown and "R-1" in shown and "R-2" not in shown
    workspace = project.ok("work", "show", ticket)["control"]["workspace"]["path"]
    verifier = Role(project, opened["invocation_token"], Path(workspace))
    unit, contract = verifier.check("unit")["evidence"], verifier.check("guardrails")["evidence"]
    goal = {"type": "goal_backwards", "claim": "The public module's new function passes its tests", "result": "pass",
            "checks": [unit]}
    constraints = {"type": "contract", "claim": "The change stays within the declared scope", "result": "pass",
                   "checks": [contract]}
    meta = {"claim": "Verify the arithmetic change", "producer": {"model": "scripted-verifier"},
            "verification": {"claims": [goal, constraints]}}

    denied = verifier.submit("verification", meta, expect_ok=False)
    assert denied.error["details"]["reason"] == "verification_requirements_incomplete"
    goal["requirements"] = ["R-2"]
    denied = verifier.submit("verification", meta, expect_ok=False)
    assert denied.error["details"]["reason"] == "verification_requirements_incomplete"
    goal["requirements"] = ["R-1"]
    report = verifier.submit("verification", meta)
    assert engine.requirements_show(ticket)["verification"]["claims"] == {"R-1": []}
    changed = {**behavior, "text": "Require the public subtraction path to preserve operand order"}
    revise(changed, docs)
    denied = verifier.submit("verification", meta, expect_ok=False)
    assert denied.error["details"]["reason"] == "verification_requirements_changed"
    denied = project.aew("verify", "ingest", ticket, "--evidence", report["evidence"],
                         env={"AEW_LEAD_TOKEN": project.token})
    assert "requirements" in denied.error["details"]

    revise(behavior, {**docs, "text": "Document the new arithmetic option separately"})
    project.lead("verify", "ingest", ticket, "--evidence", report["evidence"])
    claims = engine.requirements_show(ticket)["verification"]["claims"]
    assert claims == {"R-1": [{"evidence": report["evidence"], "result": "pass", "checks": [unit],
                                "snapshot": report["evaluated_snapshot"]["relevant_inputs_fingerprint"]}]}
    gate = "verification_goal_backwards"
    assert engine.evidence_gate_context(engine.store.current(), ticket)["gates"][gate]["status"] == gates.CURRENT

    revise(changed, docs)
    assert engine.requirements_show(ticket)["verification"]["claims"] == {"R-1": []}
    assert engine.evidence_gate_context(engine.store.current(), ticket)["gates"][gate]["status"] != gates.CURRENT
    denied = project.aew("work", "transition", ticket, "--to", "COMMIT_READY", env={"AEW_LEAD_TOKEN": project.token})
    assert denied.returncode != 0
