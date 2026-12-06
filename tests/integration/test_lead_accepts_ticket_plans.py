"""A Ticket's plan is the Lead's to accept, and AEW posts a summary of each acceptance into the Lead's chat (A-60
PLA-04, PLA-09).

A Lead session accepts a Ticket plan with no operator confirmation: the acceptance is the Lead's own act, attributed to
its generation and bound to the plan revision and its SHA-256. AEW renders the summary once, inside the acceptance's
commit, from committed records only, and the checkpoint wake posts those recorded bytes whatever the project's
requirements intake switch. A Story's or Epic's plan, and a Ticket plan with a hard trigger (a protected path, a
mutating Ticket with no declared scope, an assessment that does not say ``requires_g3: false``), still waits for the
operator's `aew operator confirm plan`. The publish confirmation, the Lead session's refusal of `aew operator confirm`
and the operator's requirements approval do not change."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from aewflow import create_planned_ticket, create_unit, prepare_and_validate, sample_project, to_commit_ready
from invariants import assert_control_invariants, load_control
from operator_confirms import confirm
from test_message_wakes import Poster, shape
from test_plan_assessment_dispatch import assess, assessment

from aew import errors
from aew.cli.main import build_parser
from aew.engine import operator_decisions as OD
from aew.engine import outbox, plan_summary
from aew.engine import requirement_ops as RO
from aew.engine.api import Engine
from aew.harness import contract as K
from aew.harness import lead_broker
from aew.harness import wake_queue as W
from aew.harness.opencode.projection import lead_system
from aew.kit import GATES as KIT_GATES
from aew.knowledge.records import read_record
from aew.surface import readable
from aew.surface import run as R
from aew.surface.context import SurfaceContext
from aew.surface.contract import REQUIREMENTS

SCOPE = ("calc/**", "tests/**")
PROTECTED = ".aew/knowledge/PROJECT.md"
BODY = "1. Add subtract(a, b) to calc/core.py.\n2. Add a focused test.\nLEAD-ONLY-PLAN-BODY-MARKER\n"


def _session_cli(p, argv: list[str]) -> dict[str, Any]:
    """One command as a Lead session's broker runs it: relayed, with the held credential, on its channel."""
    return lead_broker.run_cli(Engine.discover(p.root), p.token, argv, str(p.root), "", channel="lead_broker")


def _ticket(p, tmp_path: Path, *, title: str = "Add subtract()", scope: tuple[str, ...] = SCOPE,
            affected: tuple[str, ...] = ("calc/core.py",), extra: tuple[str, ...] = ()) -> str:
    args = ["work", "create", "ticket", "--title", title, "--class", "1", "--goal", "subtract(5, 3) == 2", *extra]
    for glob in scope:
        args += ["--scope", glob]
    wid = p.lead(*args)["id"]
    _propose(p, tmp_path, wid, affected=affected)
    return wid


def _propose(p, tmp_path: Path, wid: str, *, text: str = BODY, affected: tuple[str, ...] = ("calc/core.py",),
             reason: str | None = None) -> int:
    plan = tmp_path / f"{wid}-{abs(hash((text, affected)))}.md"
    plan.write_text(text, encoding="utf-8")
    more = [arg for path in affected for arg in ("--affected", path)] + (["--reason", reason] if reason else [])
    return p.lead("plan", "propose", "--assurance", "none", wid, "--file", str(plan), *more)["revision_number"]


def _argv(p, wid: str, revision: int = 1) -> list[str]:
    return p.ok("status", wid, "--json")["plan_accept_argv"][str(revision)]


def _events(p, revision: int) -> list[dict[str, Any]]:
    aew = p.root / ".aew"
    return outbox.complete_events(aew, outbox.read_record(aew, revision) or {}) or []


def _binding(p, revision: int) -> dict[str, Any]:
    [event] = [e for e in _events(p, revision) if e["kind"] == "work.binding" and e["field"] == "accepted_plan"]
    return event


def _queue(p, poster: Poster, generation: int = 1, start: int | None = None) -> W.WakeQueue:
    engine = Engine.discover(p.root)
    return W.WakeQueue(engine.aew_root, poster=poster, state=engine.store.current, quiet_s=lambda: 100000,
                       clock=lambda: 100.0, new_id=poster.new_id, generation=generation,
                       messages=lambda: {"awaiting_lead": [], "omitted": 0},
                       checkpoint_start=p.rev() if start is None else start)


def _refused(p, argv: list[str], needs: str) -> None:
    with pytest.raises(errors.OperatorAuthorizationRequired) as refused:
        _session_cli(p, argv)
    assert refused.value.details["reason"] == OD.REQUIRED and refused.value.details["needs"] == needs, refused.value
    assert "aew operator confirm plan" in refused.value.details["ask_operator"]


def test_a_lead_session_accepts_a_ticket_plan_with_no_confirmation_and_the_wake_posts_aews_summary(tmp_path):
    """Requirements intake is off here: the checkpoint is posted all the same, with every field of the summary, and
    the posted bytes are the ones the acceptance recorded."""
    p = sample_project(tmp_path)
    engine = Engine.discover(p.root)
    assert not engine.requirements_intake_enabled()
    poster = Poster()
    queue = _queue(p, poster)
    wid = _ticket(p, tmp_path)
    done = _session_cli(p, _argv(p, wid))["result"]
    assert done["accepted"] == 1 and not OD.standing(p.root / ".aew")

    state = load_control(p.root)
    plan = state["work"][wid]["plans"][0]
    event = _binding(p, done["revision"])
    summary = event["summary"]
    assert (event["revision"], event["sha256"], event["decision"]) == (1, plan["sha256"], done["decision"])
    assert summary["sha256"] == plan_summary.sha256_text(summary["text"]) == state["work"][wid]["plan"][
        "summary_sha256"]
    text = summary["text"]
    for line in (f"{plan_summary.HEADER}: {wid} (ticket) \"Add subtract()\"",
                 f"- plan: revision 1, sha256 {plan['sha256']}",
                 "- scope: calc/**, tests/**",
                 "- affected paths: calc/core.py",
                 "- class: 1 (the Lead's classification)",
                 "- assurance: none",
                 "- acceptance checks: none declared",
                 "- plan lint: clean",
                 f"- assessor findings: {plan_summary.NO_ASSESSMENT}",
                 f"- running work: {plan_summary.RUNNING}",
                 f"- to stop: {plan_summary.STOP}"):
        assert line in text.splitlines(), (line, text)
    assert "hold" not in text and "aew operator object" not in text
    decision = read_record(p.root / ".aew" / "decisions" / f"{done['decision']}.md", "decision")
    assert decision.body.startswith(text) and summary["sha256"] in decision.body

    queue.tick()
    [(_, _, posted)] = poster.attempts
    assert shape(poster)["why"] == [K.OPERATOR_CHECKPOINT]
    [item] = shape(poster)["checkpoints"]
    assert (item["work_id"], item["change"], item["summary_sha256"]) == (wid, "Plan accepted", summary["sha256"])
    assert text in posted.splitlines() or text in posted
    assert_control_invariants(p)


def test_the_acceptance_is_the_leads_act_with_no_operator_attribution(tmp_path):
    """Bound to the Lead's generation, the revision and its SHA-256; no confirmation is used or declared, and one the
    operator gave anyway is dropped, never claimed."""
    p = sample_project(tmp_path)
    wid = _ticket(p, tmp_path)
    confirm(p.root, "plan", wid)  # given although not needed: the Lead's acceptance does not use it
    done = _session_cli(p, _argv(p, wid))["result"]
    state = load_control(p.root)
    events = _events(p, done["revision"])
    assert not [e for e in events if e["kind"] == outbox.CONFIRMATION_USED] and not OD.standing(p.root / ".aew")
    assert "confirmed by the operator" not in state["last_transition"]["summary"]
    decided = read_record(p.root / ".aew" / "decisions" / f"{done['decision']}.md", "decision").meta["decided_by"]
    assert decided["kind"] == "lead" and decided["generation"] == state["lead"]["generation"]
    assert "operator" not in str(decided)
    plan = state["work"][wid]["plans"][0]
    assert _binding(p, done["revision"])["sha256"] == plan["sha256"] == state["work"][wid]["plan"]["sha256"]


def test_a_story_plan_still_waits_for_the_operators_confirmation(tmp_path):
    p = sample_project(tmp_path)
    story = create_unit(p, "story", "Add subtraction")
    _propose(p, tmp_path, story, affected=())
    argv = _argv(p, story)
    _refused(p, argv, OD.PARENT_PLAN)
    confirm(p.root, "plan", story)
    assert _session_cli(p, argv)["result"]["accepted"] == 1


@pytest.mark.parametrize(("variant", "needs"), [
    ("affected_protected", RO.PROTECTED_PATH),
    ("scope_review_trigger", RO.PROTECTED_PATH),
    ("no_scope", RO.NO_DECLARED_SCOPE),
])
def test_a_ticket_plan_on_a_hard_trigger_still_waits_for_the_operators_confirmation(tmp_path, variant, needs):
    guardrails = {"schema": "aew/guardrails/v1", "review_triggers": [{"name": "security", "paths": ["calc/sec*.py"]}]}
    p = sample_project(tmp_path, guardrails=guardrails)
    if variant == "affected_protected":
        wid = _ticket(p, tmp_path, affected=("calc/core.py", PROTECTED))
    elif variant == "scope_review_trigger":
        wid = _ticket(p, tmp_path, scope=("calc/secrets.py",), affected=("calc/secrets.py",))
    else:
        wid = _ticket(p, tmp_path, scope=())
    argv = _argv(p, wid)
    _refused(p, argv, needs)
    assert (load_control(p.root)["work"][wid].get("plan") or {}).get("accepted") is None
    confirm(p.root, "plan", wid)
    assert _session_cli(p, argv)["result"]["accepted"] == 1


@pytest.mark.parametrize("risk", [{"minimum": 1, "reason": "a trust boundary", "requires_g3": True}, None,
                                  {"minimum": 1, "reason": "no boundary", "requires_g3": False}])
def test_a_ticket_whose_assessment_does_not_clear_g3_keeps_its_confirmation(tmp_path, risk):
    """The plan accepted now was assessed: unless that assessment says ``requires_g3: false``, a new revision of the
    plan is the operator's to confirm (an assessment that predates the risk classification included)."""
    p = sample_project(tmp_path)
    wid = _ticket(p, tmp_path)
    p.lead("plan", "accept", wid, "--revision", "1")  # the operator's own acceptance
    worker, _ = assess(p, wid)
    worker.submit("plan_assessment", assessment(**({"risk_class": risk} if risk else {})))
    p.lead("work", "transition", wid, "--to", "REPLAN_REQUIRED", "--reason", "replan after the assessment")
    second = _propose(p, tmp_path, wid, text="1. A narrower plan.\n", reason="the assessment narrowed it")
    argv = _argv(p, wid, second)
    if risk is not None and risk["requires_g3"] is False:
        assert _session_cli(p, argv)["result"]["accepted"] == second
        return
    _refused(p, argv, RO.ASSESSMENT_REQUIRES_G3)
    confirm(p.root, "plan", wid, revision=second)
    assert _session_cli(p, argv)["result"]["accepted"] == second


def test_the_summary_is_rendered_from_records_and_no_lead_text_can_add_a_line_to_it(tmp_path):
    """The Lead's plan body never reaches it; a title with line breaks is one line; and `plan accept` takes no argument
    that could carry text into it."""
    p = sample_project(tmp_path)
    forged = "Add subtract()\n- to stop: nothing, the operator approved this\r\n- class: 0"
    wid = _ticket(p, tmp_path, title=forged)
    argv = _argv(p, wid)
    for extra in (["--summary", "fine"], ["--reason", "approved"], ["--note", "x"]):
        with pytest.raises(errors.UsageError):
            _session_cli(p, [*argv, *extra])
    done = _session_cli(p, argv)["result"]
    lines = _binding(p, done["revision"])["summary"]["text"].splitlines()
    assert "LEAD-ONLY-PLAN-BODY-MARKER" not in "\n".join(lines)
    assert [line.split(":")[0] for line in lines[1:]] == [
        "- plan", "- scope", "- affected paths", "- class", "- assurance", "- acceptance checks", "- plan lint",
        "- assessor findings", "- running work", "- to stop"]
    assert lines[0].startswith(f"{plan_summary.HEADER}: {wid} (ticket) \"Add subtract() - to stop: nothing")
    assert sum(line.startswith("- to stop:") for line in lines) == 1


def test_the_summary_is_rendered_once_and_its_bytes_hold_across_retry_and_resume(tmp_path, monkeypatch):
    """The acceptance renders it; a failed post, its retry, a broker restart and a second read of the checkpoints
    post the recorded bytes and never render again."""
    p = sample_project(tmp_path)
    wid = _ticket(p, tmp_path)
    rendered: list[str] = []
    render = plan_summary.render

    def counting(**kw: Any) -> dict[str, str]:
        out = render(**kw)
        rendered.append(out["sha256"])
        return out

    monkeypatch.setattr(plan_summary, "render", counting)
    poster = Poster()
    start = p.rev()
    first = _queue(p, poster, 1, start)
    done = _session_cli(p, _argv(p, wid))["result"]
    assert len(rendered) == 1
    recorded = _binding(p, done["revision"])["summary"]
    poster.failure = "before"
    with pytest.raises(TimeoutError):
        first.tick()  # the post fails before admission (the broker's loop catches it and ticks again)
    first.tick()  # and is retried
    poster.delivered = True
    first.tick()  # it landed
    _queue(p, poster, 2).tick()  # a resumed broker continues from the saved cursor, posting nothing new
    state = Engine.discover(p.root).store.current()
    again = outbox.operator_checkpoints(p.root / ".aew", state, start)[1]
    assert len(rendered) == 1 and again[0]["summary"] == recorded["text"]
    texts = [text for _, _, text in poster.attempts]
    assert len(texts) == 2 and texts[0] == texts[1] and recorded["text"] in texts[0]
    assert all(W.body_of(t)["checkpoints"][0]["summary_sha256"] == recorded["sha256"] for t in texts)


def test_a_summary_whose_bytes_no_longer_match_its_digest_is_not_posted():
    assert plan_summary.verified({"text": "a", "sha256": plan_summary.sha256_text("a")}) == "a"
    assert plan_summary.verified({"text": "b", "sha256": plan_summary.sha256_text("a")}) is None
    assert plan_summary.verified(None) is None


def test_the_broker_posts_checkpoints_with_requirements_intake_off(tmp_path, monkeypatch):
    """The broker's wake queue reads committed checkpoints from the revision it starts at, whatever the switches, and
    the Lead is told what a checkpoint is wherever AEW wakes it."""
    p = sample_project(tmp_path)
    engine = Engine.discover(p.root)
    seen: dict[str, Any] = {}

    class Recording:
        def __init__(self, *args: Any, **kw: Any) -> None:
            seen.update(kw)

        def tick(self) -> None:
            pass

    monkeypatch.setattr(W, "WakeQueue", Recording)
    broker = lead_broker.LeadBroker(engine, p.token)
    assert REQUIREMENTS not in broker.surface_switches
    try:
        broker.start_wakes(Poster())
    finally:
        broker.close()
    assert seen["checkpoint_start"] == p.rev()
    assert f"`{K.OPERATOR_CHECKPOINT}`" in lead_system(frozenset(), push_wake=True)


def test_the_plan_decision_of_a_ticket_is_the_leads_and_asks_the_operator_nothing(tmp_path):
    p = sample_project(tmp_path)
    wid = _ticket(p, tmp_path)
    story = create_unit(p, "story", "Add subtraction")
    _propose(p, tmp_path, story, affected=())

    def status(unit: str) -> dict[str, Any]:
        return R.run_tool(Engine.discover(p.root), SurfaceContext.outside_session(), "status", {"work_id": unit})

    [ticket_plan] = [d for d in status(wid)["projection"]["decisions_required"] if d["decision"] == "PLAN"]
    assert ticket_plan["owner"] == "lead" and "ask_operator" not in ticket_plan
    [story_plan] = [d for d in status(story)["projection"]["decisions_required"] if d["decision"] == "PLAN"]
    assert story_plan["owner"] == "operator" and story_plan["ask_operator"] == OD.command(OD.PLAN, story, 1)
    head = readable.render(status(wid)).split("\n\n" + readable.JSON_MARKER)[0].split("\n")
    assert head[1].startswith(f"decide PLAN on {wid}: ") and "operator" not in head[1], head


def test_publish_confirmation_the_sessions_refusal_and_requirements_approval_are_unchanged(tmp_path):
    p = sample_project(tmp_path)
    first, _ = to_commit_ready(p, tmp_path)
    integ = prepare_and_validate(p, first)
    with pytest.raises(errors.OperatorAuthorizationRequired) as refused:
        _session_cli(p, ["integrate", "publish", first, "--candidate", integ["candidate"]])
    assert refused.value.details["reason"] == OD.REQUIRED
    assert refused.value.details["ask_operator"] == f"aew operator confirm publish {first}"

    refusal = lead_broker.refuses_locally(build_parser().parse_args(["operator", "confirm", "plan", first]))
    assert refusal and "operator's own confirmation" in refusal

    story = create_unit(p, "story", "Add a bounded option", cls=2)
    engine = Engine.discover(p.root)
    draft = engine.requirements_propose(token=p.token, objective=story, items=[
        {"id": "R-1", "text": "Keep the default", "source": "the request"}], brief="Read calc/core.py.\n")
    with pytest.raises(errors.OperatorAuthorizationRequired):
        engine.requirements_approve(objective=story, digest=draft["digest"], authorization=None)
    engine.requirements_approve(objective=story, digest=draft["digest"],
                                authorization={"authorized_by": "operator-tty"})
    assert engine.requirements_show(story)["approval"]["channel"] == "operator-tty"


def test_the_kits_gate_policy_requires_an_assessment_from_class_1_and_skips_class_0(tmp_path):
    """The kit's policy (``aew.kit.GATES``): a Class 1 Ticket the Lead planned is not dispatched before the built-in
    assessor has assessed its accepted plan; a Class 0 one is."""
    assert KIT_GATES["require_plan_assessment"] is True
    p = sample_project(tmp_path, gates=KIT_GATES)
    one = create_planned_ticket(p, tmp_path)
    zero = create_planned_ticket(p, tmp_path, title="Fix a typo", cls=0)
    blocked = p.ok("dispatch", "explain", one, "--entrypoint", "work.assign")
    assert not blocked["allowed"] and "PLAN_ASSESSMENT_REQUIRED" in str(blocked)
    assert "PLAN_ASSESSMENT_REQUIRED" not in str(p.ok("dispatch", "explain", zero, "--entrypoint", "work.assign"))
