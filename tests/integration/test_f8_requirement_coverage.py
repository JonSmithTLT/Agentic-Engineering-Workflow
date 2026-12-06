"""Which Ticket services each requirement is read from the Tickets' own traces, never from their labels."""

from pathlib import Path

from aewflow import (
    Role,
    assign,
    close_parent,
    complete_investigation,
    create_investigation,
    create_planned_ticket,
    create_unit,
    implement,
    integrate,
    plan_unit,
    review,
    sample_project,
)

from aew.engine.api import Engine
from aew.knowledge.manifest import DEFAULT_GATES

ITEMS = [
    {"id": "R-1", "text": "Expose the public subtract operation", "source": "operator's opening request"},
    {"id": "R-2", "text": "Report how calc.core behaves today", "source": "operator's opening request"},
    {"id": "R-3", "text": "Document the new operation", "source": "operator's opening request"},
]
BRIEF = "Read calc/core.py and its tests. Nothing is open.\n"


def intake_project(tmp_path):
    return sample_project(tmp_path, gates={**DEFAULT_GATES, "requirements_intake": True})


def propose(engine, project, objective, items):
    return engine.requirements_propose(token=project.token, objective=objective, items=items, brief=BRIEF)


def trace(engine, project, work_id, digest, identifiers):
    engine.requirements_trace(token=project.token, work_id=work_id, digest=digest, identifiers=identifiers,
                              plan_revision=engine.requirements_show(work_id)["plan_revision"],
                              reason="This Ticket carries these requirements")


def statuses(engine, work_id):
    return {row["id"]: row["status"] for row in engine.requirements_show(work_id)["coverage"]["requirements"]}


def test_f8_a_requirement_is_serviced_only_by_a_current_trace_and_never_by_a_ticket_title(tmp_path):
    project = intake_project(tmp_path)
    objective = create_unit(project, "story", "Add subtraction", cls=2)
    carrier = create_planned_ticket(project, tmp_path, extra=("--parent", objective))
    labelled = create_planned_ticket(project, tmp_path, title="Covers R-2 and R-3", extra=("--parent", objective))
    engine = Engine.discover(project.root)
    draft = propose(engine, project, objective, ITEMS)
    trace(engine, project, carrier, draft["digest"], ["R-1"])

    coverage = engine.requirements_show(labelled)["coverage"]
    assert coverage["baseline"] == draft["digest"] and coverage["version"] == 1
    assert statuses(engine, objective) == {"R-1": "in_progress", "R-2": "unserviced", "R-3": "unserviced"}
    assert coverage["unserviced"] == ["R-2", "R-3"]
    assert coverage["untraced_tickets"] == [labelled] and coverage["stale_tickets"] == []
    assert coverage["requirements"][0]["tickets"] == [
        {"work_id": carrier, "state": "READY", "status": "in_progress"},
    ]

    unrelated = propose(engine, project, objective, [*ITEMS[:2], {**ITEMS[2], "text": "Document subtract()"}])
    assert statuses(engine, objective)["R-1"] == "in_progress"
    assert engine.requirements_show(objective)["coverage"]["baseline"] == unrelated["digest"]

    propose(engine, project, objective, [{**ITEMS[0], "text": "Expose subtract and keep operand order"}, *ITEMS[1:]])
    coverage = engine.requirements_show(objective)["coverage"]
    assert statuses(engine, objective)["R-1"] == "stale"
    assert coverage["stale_tickets"] == [carrier] and coverage["unserviced"] == ["R-1", "R-2", "R-3"]

    project.lead("work", "transition", carrier, "--to", "CANCELLED", "--reason", "Replaced by a narrower Ticket")
    assert project.ok("work", "show", carrier)["control"]["state"] == "CANCELLED"
    coverage = engine.requirements_show(objective)["coverage"]
    assert statuses(engine, objective)["R-1"] == "unserviced"
    assert coverage["requirements"][0]["tickets"] == [] and coverage["stale_tickets"] == []


def test_f8_a_done_ticket_delivers_and_an_integrated_ticket_with_accepted_passing_claims_verifies(tmp_path):
    project = intake_project(tmp_path)
    objective = create_unit(project, "story", "Add subtraction", cls=2)
    report = create_investigation(project, tmp_path, title="Report calc.core", parent=objective)
    change = create_planned_ticket(project, tmp_path, extra=("--parent", objective))
    engine = Engine.discover(project.root)
    draft = propose(engine, project, objective, ITEMS)
    trace(engine, project, report, draft["digest"], ["R-2"])
    trace(engine, project, change, draft["digest"], ["R-1", "R-3"])

    complete_investigation(project, report)
    assert project.ok("work", "show", report)["control"]["state"] == "DONE"
    assert statuses(engine, objective) == {"R-1": "in_progress", "R-2": "delivered", "R-3": "in_progress"}

    implement(assign(project, change))
    project.lead("work", "transition", change, "--to", "REVIEW_PENDING")
    project.lead("review", "ingest", change, "--evidence", review(project, change))
    project.lead("work", "transition", change, "--to", "VERIFY_PENDING")
    opened = project.lead("invoke", "create", change, "--role", "verifier")
    verifier = Role(project, opened["invocation_token"],
                    Path(project.ok("work", "show", change)["control"]["workspace"]["path"]))
    unit, contract = verifier.check("unit")["evidence"], verifier.check("guardrails")["evidence"]
    verified = verifier.submit("verification", {
        "claim": "Verify the subtraction change", "producer": {"model": "scripted-verifier"},
        "verification": {"claims": [
            {"type": "goal_backwards", "claim": "subtract is public and tested", "result": "pass",
             "checks": [unit], "requirements": ["R-1"]},
            {"type": "goal_backwards", "claim": "The operation is documented", "result": "pass",
             "checks": [unit], "requirements": ["R-3"]},
            {"type": "contract", "claim": "The change stays within its scope", "result": "pass", "checks": [contract]},
        ]}})
    project.lead("verify", "ingest", change, "--evidence", verified["evidence"])
    assert statuses(engine, objective)["R-1"] == "in_progress", "a passing claim on an open Ticket is not delivery"

    project.lead("work", "transition", change, "--to", "COMMIT_READY")
    integrate(project, change)
    assert statuses(engine, objective) == {"R-1": "verified", "R-2": "delivered", "R-3": "verified"}
    assert engine.requirements_show(objective)["coverage"]["unserviced"] == []


def test_f8_without_an_intake_record_there_is_no_coverage(tmp_path):
    project = intake_project(tmp_path)
    ticket = create_planned_ticket(project, tmp_path)
    shown = Engine.discover(project.root).requirements_show(ticket)
    assert shown["draft"] is None and shown["coverage"] is None


def test_f8_changing_one_traced_requirement_makes_the_whole_trace_stale_for_that_ticket(tmp_path):
    project = intake_project(tmp_path)
    objective = create_unit(project, "story", "Add subtraction", cls=2)
    carrier = create_planned_ticket(project, tmp_path, extra=("--parent", objective))
    engine = Engine.discover(project.root)
    draft = propose(engine, project, objective, ITEMS)
    trace(engine, project, carrier, draft["digest"], ["R-1", "R-3"])
    propose(engine, project, objective, [*ITEMS[:2], {**ITEMS[2], "text": "Document subtract() with examples"}])
    assert statuses(engine, objective) == {"R-1": "stale", "R-2": "unserviced", "R-3": "stale"}


def test_f8_coverage_reads_tickets_below_an_archived_story_of_an_epic(tmp_path):
    project = intake_project(tmp_path)
    epic = create_unit(project, "epic", "Arithmetic", cls=2)
    story = create_unit(project, "story", "Report the module", cls=2, parent=epic)
    plan_unit(project, tmp_path, story)
    report = create_investigation(project, tmp_path, title="Report calc.core", parent=story, cls=2)
    engine = Engine.discover(project.root)
    draft = propose(engine, project, epic, ITEMS)
    trace(engine, project, report, draft["digest"], ["R-2"])
    complete_investigation(project, report)
    close_parent(project, story)
    assert story not in engine._k.store.current()["work"]
    coverage = engine.requirements_show(epic)["coverage"]
    assert statuses(engine, epic) == {"R-1": "unserviced", "R-2": "delivered", "R-3": "unserviced"}
    assert coverage["requirements"][1]["tickets"] == [{"work_id": report, "state": "DONE", "status": "delivered"}]


def lint(project, work_id):
    out = project.ok("plan", "lint", work_id, "--json")
    assert out["errors"] == []
    return {finding["code"]: finding for finding in out["warnings"]}


def test_f8_a_parent_lint_warns_of_uncovered_requirements_and_untraced_or_stale_children_and_blocks_nothing(tmp_path):
    project = intake_project(tmp_path)
    objective = create_unit(project, "story", "Add subtraction", cls=2)
    carrier = create_planned_ticket(project, tmp_path, extra=("--parent", objective))
    untraced = create_planned_ticket(project, tmp_path, title="Covers R-2", extra=("--parent", objective,
                                                                                 "--depends-on", carrier))
    engine = Engine.discover(project.root)
    draft = propose(engine, project, objective, ITEMS)
    trace(engine, project, carrier, draft["digest"], ["R-1"])

    found = lint(project, objective)
    assert set(found) == {"LINT_REQUIREMENT_UNCOVERED", "LINT_CHILD_UNTRACED"}
    assert found["LINT_REQUIREMENT_UNCOVERED"]["requirements"] == ["R-2", "R-3"]
    assert found["LINT_CHILD_UNTRACED"]["work_ids"] == [untraced]
    assert project.ok("dispatch", "explain", carrier, "--entrypoint", "work.assign")["allowed"]

    propose(engine, project, objective, [{**ITEMS[0], "text": "Expose subtract and keep operand order"}, *ITEMS[1:]])
    found = lint(project, objective)
    assert found["LINT_CHILD_TRACE_STALE"]["work_ids"] == [carrier]
    assert found["LINT_REQUIREMENT_UNCOVERED"]["requirements"] == ["R-2", "R-3"], "stale is reported per Ticket"


def test_a_parent_lint_warns_of_overlapping_siblings_only_when_no_dependency_orders_them(tmp_path):
    project = sample_project(tmp_path)
    story = create_unit(project, "story", "Arithmetic")
    first = create_planned_ticket(project, tmp_path, extra=("--parent", story))
    after = create_planned_ticket(project, tmp_path, title="Use subtract", extra=("--parent", story,
                                                                                  "--depends-on", first))
    parallel = create_planned_ticket(project, tmp_path, title="Also edit core", extra=("--parent", story))
    elsewhere = create_planned_ticket(project, tmp_path, title="Tests only", scope=("tests/**",),
                                      extra=("--parent", story))

    found = project.ok("plan", "lint", story, "--json")
    assert found["errors"] == [] and not found["clean"]
    pairs = [finding["work_ids"] for finding in found["warnings"]]
    assert all(finding["code"] == "LINT_SIBLING_OVERLAP_UNORDERED" for finding in found["warnings"])
    assert pairs == [[first, parallel], [after, parallel]]
    assert elsewhere not in {work_id for pair in pairs for work_id in pair}
    assert found["warnings"][0]["paths"] == ["calc/core.py"]

    refused = project.aew("plan", "lint", story, "--revision", "1")
    assert refused.error["code"] == "USAGE"
    assert project.ok("plan", "lint", first, "--json")["clean"]


def test_a_parent_lint_counts_an_edge_to_a_story_as_waiting_on_everything_below_it(tmp_path):
    project = sample_project(tmp_path)
    epic = create_unit(project, "epic", "Arithmetic")
    plan_unit(project, tmp_path, epic)
    first = create_planned_ticket(project, tmp_path, extra=("--parent", epic))
    stage = create_unit(project, "story", "A later stage", parent=epic)
    plan_unit(project, tmp_path, stage)
    create_planned_ticket(project, tmp_path, title="Stage work", scope=("tests/**",),
                          extra=("--parent", stage, "--depends-on", first))
    last = create_planned_ticket(project, tmp_path, title="After the stage", extra=("--parent", epic,
                                                                                    "--depends-on", stage))
    loose = create_planned_ticket(project, tmp_path, title="Unordered", extra=("--parent", epic))
    pairs = [finding["work_ids"] for finding in project.ok("plan", "lint", epic, "--json")["warnings"]]
    assert pairs == [[first, loose], [last, loose]]
