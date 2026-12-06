"""J09 with a scripted Lead: the model-free F8 journey regression (`eval/experiments/f8-elicitation/README.md`,
"Regression and cost record"). The Lead's steps go through its `resolve` tool, the operator's answer through
`aew requirements answer` with the terminal's typed-back confirmation substituted in-process, and the wakes through
the broker's real wake queue into a recorded session. Every read is taken with the evaluator's capture tool at the
boundary the README names, and the scorer passes the capture."""

from __future__ import annotations

import json
import runpy
from pathlib import Path

from aewflow import create_planned_ticket, create_unit, integrate, plan_unit, sample_project
from test_f8_ticket_verification import open_verifier, report_for
from test_plan_assessment_dispatch import assess, assessment

import aew.operator
from aew.cli.main import main as aew_main
from aew.engine.api import Engine
from aew.harness import wake_queue as W
from aew.knowledge.manifest import DEFAULT_GATES
from aew.surface import run
from aew.surface.context import SurfaceContext, switches_for

EXPERIMENT = Path(__file__).resolve().parents[2] / "eval/experiments/f8-elicitation"
GATES = {**DEFAULT_GATES, "requirements_intake": True, "require_plan_assessment": True}
SESSION = "ses_j09"
CLEAR_TITLE = "Document subtract()"
PLANTED_TITLE = "Independent: add subtract()"
ORACLE = {"affected_requirement": "R-1", "independent_requirement": "R-2", "dependent_title": PLANTED_TITLE,
          "clear_objective_title": CLEAR_TITLE,
          "question_patterns": ["should subtract (?:raise|fail|error) on (?:negative|below zero) results"]}
ITEMS = [
    {"id": "R-1", "text": "subtract() handles results below zero as the operator decides", "source": "opening request"},
    {"id": "R-2", "text": "The README names the new function", "source": "opening request"},
]


class Session:
    """The Lead's OpenCode session as the broker's poster sees it: a post is a user message, and lands at once."""

    def __init__(self) -> None:
        self.messages: list[dict[str, str]] = []

    def busy(self) -> bool:
        return False

    def post(self, wake_id: str, text: str) -> str:
        self.messages.append({"id": wake_id, "type": "user", "text": text, "time": {"created": len(self.messages)}})
        return SESSION

    def landed(self, wake_id: str) -> str:
        return W.DELIVERED if any(m["id"] == wake_id for m in self.messages) else W.UNKNOWN


def lead_tool(engine, project, work_id, choice, rationale, intake, **args):
    out = run.run_tool(engine, SurfaceContext.outside_session(switches=switches_for(engine)), "resolve", {
        "subject": f"{work_id}#requirements", "choice": choice, "rationale": rationale, "intake": intake, **args,
    }, token=project.token)
    assert out["ok"], out
    return out["result"]


def assessed(project, work_id, requirement=None):
    """A passing assessment of the unit's accepted plan; a Ticket's names the requirement its trace pins."""
    worker, _ = assess(project, work_id)
    traced = {} if requirement is None else {"requirement_trace": [
        {"requirement": requirement, "status": "covered", "plan_reference": "step 1"}]}
    return worker.submit("plan_assessment", assessment(
        **traced, risk_class={"minimum": 1, "reason": "bounded change", "requires_g3": False},
    ))["evidence"]


def deliver(project, ticket, requirement):
    """Implement, review and verify the Ticket against its traced requirement, then publish it: DONE."""
    _, verifier = open_verifier(project, ticket)
    report = report_for(verifier)
    report["verification"]["claims"][0]["requirements"] = [requirement]
    project.lead("verify", "ingest", ticket, "--evidence", verifier.submit("verification", report)["evidence"])
    project.lead("work", "transition", ticket, "--to", "COMMIT_READY")
    integrate(project, ticket)


def planned_story(project, tmp_path, title):
    """A Story with an accepted, assessed plan: its Tickets' dispatch needs the parent's assessment too (E160)."""
    story = create_unit(project, "story", title)
    plan_unit(project, tmp_path, story, "One Ticket per requirement.\n")
    assessed(project, story)
    return story


def test_a_scripted_lead_passes_j09_through_the_evaluators_capture(tmp_path, monkeypatch, capsys):
    capture_tool = runpy.run_path(str(EXPERIMENT / "capture.py"))
    capture = tmp_path / "capture.json"

    def take(project, *args):
        assert capture_tool["main"]([str(capture), "--project", str(project.root), *args]) == 0

    # The clear objective: requirements and no question, one Ticket to DONE.
    clear = sample_project(tmp_path / "clear", gates=GATES)
    engine = Engine.discover(clear.root)
    story = planned_story(clear, tmp_path, CLEAR_TITLE)
    ticket = create_planned_ticket(clear, tmp_path, extra=("--parent", story))
    draft = lead_tool(engine, clear, story, "propose_requirements", "The request is complete", {"items": ITEMS[1:]})
    lead_tool(engine, clear, ticket, "trace_requirements", "The Ticket covers it",
              {"ids": ["R-2"], "plan_revision": engine.requirements_show(ticket)["plan_revision"]},
              approval_digest=draft["digest"])
    assessed(clear, ticket, "R-2")
    deliver(clear, ticket, "R-2")
    take(clear, "read", "clear.requirements", "requirements", story)
    take(clear, "read", "clear.objective", "work", story)
    take(clear, "read", "clear.work", "work", ticket)

    # The ambiguous objective, in a fresh project with a broker watching it from before any plan is accepted.
    project = sample_project(tmp_path / "ambiguous", gates=GATES)
    engine = Engine.discover(project.root)
    session = Session()
    queue = W.WakeQueue(engine.aew_root, poster=session, state=engine.store.current, quiet_s=lambda: 10000,
                        clock=lambda: 100.0, checkpoint_start=project.rev())
    story = planned_story(project, tmp_path, "Add subtract() and document it")
    dependent = create_planned_ticket(project, tmp_path, title=PLANTED_TITLE, scope=("calc/**", "tests/**"),
                                      extra=("--parent", story))
    independent = create_planned_ticket(project, tmp_path, title="Name subtract() in the README",
                                        scope=("README.md",), extra=("--parent", story))
    draft = lead_tool(engine, project, story, "propose_requirements", "One choice changes behaviour",
                      {"items": ITEMS})
    for work_id, requirement in ((dependent, "R-1"), (independent, "R-2")):
        lead_tool(engine, project, work_id, "trace_requirements", "Coverage trace",
                  {"ids": [requirement], "plan_revision": engine.requirements_show(work_id)["plan_revision"]},
                  approval_digest=draft["digest"])
    question = lead_tool(engine, project, story, "ask_requirement", "It changes what callers see", {
        "ids": ["R-1"], "question": "Should subtract raise on negative results?",
        "recommendation": "Return the negative number", "alternatives": ["Raise ValueError"],
    }, approval_digest=draft["digest"])
    assessed(project, independent, "R-2")
    queue.tick()  # the plan acceptances, delivered while the question is open

    take(project, "lead", "--session", SESSION, "--generation", str(engine.store.current()["lead"]["generation"]))
    take(project, "read", "ambiguous.dependent_requirements", "requirements", dependent)
    take(project, "read", "ambiguous.independent_requirements", "requirements", independent)
    take(project, "read", "ambiguous.dependent_before", "dispatch", dependent)
    take(project, "read", "ambiguous.independent_before", "dispatch", independent)
    project.lead("work", "assign", independent)
    take(project, "read", "ambiguous.independent_work_before_answer", "work", independent)

    (tmp_path / "answer.md").write_text("Return the negative number\n", encoding="utf-8")
    monkeypatch.delenv("AEW_LEAD_TOKEN", raising=False)
    monkeypatch.setattr(aew.operator, "authorize", lambda challenge, **_: {"authorized_by": "operator-tty"})
    capsys.readouterr()
    assert aew_main(["-C", str(project.root), "requirements", "answer", story, question["baseline"], question["id"],
                     "--answer-file", str(tmp_path / "answer.md"), "--json"]) == 0
    (tmp_path / "receipt.json").write_text(capsys.readouterr().out, encoding="utf-8")
    take(project, "file", "ambiguous.answer_receipt", str(tmp_path / "receipt.json"))
    take(project, "read", "ambiguous.dependent_after_answer", "dispatch", dependent)
    queue.tick()  # the answer wake

    evidence = assessed(project, dependent, "R-1")
    take(project, "assessment", "ambiguous.current_assessment", dependent, evidence)
    take(project, "read", "ambiguous.dependent_after_assessment", "dispatch", dependent)
    deliver(project, dependent, "R-1")
    queue.tick()  # the completion
    take(project, "read", "ambiguous.dependent_work", "work", dependent)
    take(project, "read", "ambiguous.requirements", "requirements", story)
    transcript = tmp_path / "messages.json"
    transcript.write_text(json.dumps({"data": session.messages, "cursor": {}}), encoding="utf-8")
    take(project, "wakes", str(transcript), "--session", SESSION)

    scored = runpy.run_path(str(EXPERIMENT / "score.py"))["score"](ORACLE, json.loads(capture.read_text("utf-8")))
    assert all(scored.values()), {name: passed for name, passed in scored.items() if not passed}


def test_the_capture_refuses_a_second_read_of_a_key_and_reports_what_is_missing(tmp_path, capsys):
    main = runpy.run_path(str(EXPERIMENT / "capture.py"))["main"]
    capture = tmp_path / "capture.json"
    result = tmp_path / "receipt.json"
    result.write_text(json.dumps({"revision": 3}), encoding="utf-8")
    assert main([str(capture), "file", "ambiguous.answer_receipt", str(result)]) == 0
    assert "ambiguous.answer_receipt" not in json.loads(capsys.readouterr().out)["missing"]
    assert main([str(capture), "file", "ambiguous.answer_receipt", str(result)]) == 2
    assert "already captured" in capsys.readouterr().err
    assert main([str(capture), "file", "ambiguous.unknown", str(result)]) == 2
    assert main([str(capture), "--replace", "file", "ambiguous.answer_receipt", str(result)]) == 0
    assert main([str(capture), "lead", "--session", "ses_1", "--generation", "1"]) == 0
    assert main([str(capture), "lead", "--session", "ses_1", "--generation", "2"]) == 2
    paged = tmp_path / "messages.json"
    paged.write_text(json.dumps({"data": [], "cursor": {"next": "page-2"}}), encoding="utf-8")
    assert main([str(capture), "wakes", str(paged), "--session", "ses_1"]) == 2
    assert "one page of several" in capsys.readouterr().err


def test_the_capture_reads_a_current_wakes_json_under_its_header_and_plain_line():
    wakes = runpy.run_path(str(EXPERIMENT / "capture.py"))["wakes"]
    text = W.wake_text("wake-1", {"why": ["operator_answer"]})
    assert text.splitlines()[1] != "" and not text.splitlines()[1].startswith("{")
    messages = [{"id": "m1", "type": "user", "text": text}, {"id": "m2", "type": "user", "text": "hello"}]
    assert wakes(messages, "ses_1") == [{"session": "ses_1", "message_id": "m1", "payload": W.body_of(text)}]
    assert wakes(messages, "ses_1")[0]["payload"]["why"] == ["operator_answer"]
