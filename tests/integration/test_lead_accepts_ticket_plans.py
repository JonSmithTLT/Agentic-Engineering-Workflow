"""A Ticket's plan is the Lead's to accept, and AEW posts a summary of each acceptance into the Lead's chat (A-60
PLA-04, PLA-09).

A Lead session accepts a Ticket plan with no operator confirmation where that acceptance can be backed: the project's
gates require a plan assessment (the kit's do), and AEW's summary reaches the Lead's chat (a broker posts wakes for
this Lead). The acceptance is the Lead's own act, attributed to its generation and bound to the plan revision and its
SHA-256. AEW renders the summary once, inside the acceptance's commit, from committed records only, and the checkpoint
wake posts those recorded bytes whatever the project's requirements intake switch.

A Story's or Epic's plan, a Ticket plan on a hard trigger (a protected path, a mutating Ticket with no declared scope,
a newest assessment that does not say ``requires_g3: false``, unreadable assessment evidence), and a Ticket plan whose
acceptance could not be backed (no summary channel, no plan-assessment gate) still wait for the operator's
`aew operator confirm plan`. A plan the Lead accepted alone whose assessment does not say ``requires_g3: false`` is
not dispatched until the operator confirms that revision and the Lead accepts it again; AEW posts that wait into the
chat with the assessor's findings as written. The publish confirmation, the Lead session's refusal of
`aew operator confirm` and the operator's requirements approval do not change.

Tests that need the summary channel open set :func:`work_ops.summary_reaches_lead` to say yes; the predicate itself
is tested on its own."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from aewflow import (
    CLASS0_ELIGIBLE,
    assign,
    create_planned_ticket,
    create_unit,
    prepare_and_validate,
    sample_project,
    to_commit_ready,
)
from invariants import assert_control_invariants, load_control
from operator_confirms import confirm, principal
from test_message_wakes import Poster, shape
from test_plan_assessment_dispatch import assess, assessment

from aew import errors
from aew.cli.main import build_parser
from aew.engine import gates as G
from aew.engine import hierarchy as H
from aew.engine import operator_decisions as OD
from aew.engine import outbox, plan_summary, work_ops
from aew.engine import plan_assurance as PA
from aew.engine import requirement_ops as RO
from aew.engine import scope_ops as SC
from aew.engine.api import Engine
from aew.engine.requirement_ops import RequirementIntake
from aew.engine.store import Transition
from aew.harness import contract as K
from aew.harness import lead_broker, operator_client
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
LEAD_CHANNELS = ("lead_broker", "lead_mcp")  # the broker's relay and the typed surface (``INGRESS_CHANNEL``)
G3 = {"minimum": 1, "reason": "a trust boundary", "requires_g3": True}
CLEAR = {"minimum": 1, "reason": "no boundary", "requires_g3": False}
FINDING = {"id": "F-1", "severity": "minor", "required": False, "summary": "the sign of zero is unspecified",
           "location": "plan step 1"}


@pytest.fixture
def channel_open(monkeypatch):
    """AEW's summary reaches the Lead's chat: a broker posts wakes for this Lead."""
    monkeypatch.setattr(work_ops, "summary_reaches_lead", lambda k, state: True)


def _project(tmp_path: Path, **kw: Any):
    """A project whose gates require a plan assessment (the kit's policy)."""
    return sample_project(tmp_path, gates=KIT_GATES, **kw)


def _session_cli(p, argv: list[str], channel: str = "lead_broker") -> dict[str, Any]:
    """One command as a Lead session runs it: relayed, with the held credential, on one of its channels."""
    return lead_broker.run_cli(Engine.discover(p.root), p.token, argv, str(p.root), "", channel=channel)


def _ticket(p, tmp_path: Path, *, title: str = "Add subtract()", scope: tuple[str, ...] = SCOPE,
            affected: tuple[str, ...] = ("calc/core.py",), cls: int = 1) -> str:
    args = ["work", "create", "ticket", "--title", title, "--class", str(cls), "--goal", "subtract(5, 3) == 2"]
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


def _accept_again(p, wid: str, revision: int) -> list[str]:
    plan = load_control(p.root)["work"][wid]["plan"]
    return ["plan", "accept", wid, "--revision", str(revision), "--approval-digest", plan["sha256"]]


def _events(p, revision: int) -> list[dict[str, Any]]:
    aew = p.root / ".aew"
    return outbox.complete_events(aew, outbox.read_record(aew, revision) or {}) or []


def _binding(p, revision: int) -> dict[str, Any]:
    [event] = [e for e in _events(p, revision) if e["kind"] == "work.binding" and e["field"] == "accepted_plan"]
    return event


def _summary(p, done: dict[str, Any]) -> str:
    body = read_record(p.root / ".aew" / "decisions" / f"{done['decision']}.md", "decision").body
    text = plan_summary.from_body(body, _binding(p, done["revision"])["summary_sha256"])
    assert text is not None
    return text


def _queue(p, poster: Poster, generation: int = 1, start: int | None = None) -> W.WakeQueue:
    engine = Engine.discover(p.root)
    return W.WakeQueue(engine.aew_root, poster=poster, state=engine.store.current, quiet_s=lambda: 100000,
                       clock=lambda: 100.0, new_id=poster.new_id, generation=generation,
                       messages=lambda: {"awaiting_lead": [], "omitted": 0},
                       checkpoint_start=p.rev() if start is None else start,
                       operator_waits=lambda state: Engine.discover(p.root).plan_operator_waits(dict(state)))


def _refused(p, argv: list[str], needs: str) -> errors.OperatorAuthorizationRequired:
    with pytest.raises(errors.OperatorAuthorizationRequired) as refused:
        _session_cli(p, argv)
    assert refused.value.details["reason"] == OD.REQUIRED and refused.value.details["needs"] == needs, refused.value
    assert "aew operator confirm plan" in refused.value.details["ask_operator"]
    return refused.value


def _status(p, unit: str) -> dict[str, Any]:
    return R.run_tool(Engine.discover(p.root), SurfaceContext.outside_session(), "status", {"work_id": unit})


def _assessed(p, wid: str, risk: dict[str, Any], **more: Any) -> str:
    worker, _ = assess(p, wid)
    return worker.submit("plan_assessment", assessment(risk_class=risk, **more))["evidence"]


def _class0(p, tmp_path: Path) -> str:
    """A Class 0 Ticket the Lead makes eligible itself, with its plan proposed."""
    wid = p.lead("work", "create", "ticket", "--title", "Add subtract()", "--class", "0", "--goal",
                 "calc.core.subtract(5, 3) == 2 through the public module", "--contract",
                 "changes stay within calc/ and tests/", *CLASS0_ELIGIBLE, "--scope", "calc/**", "--scope",
                 "tests/**")["id"]
    _propose(p, tmp_path, wid)
    return wid


def _waits(p, wid: str, needs: str) -> dict[str, Any]:
    """Dispatch on ``wid`` is refused because its plan waits on the operator for ``needs``; the blocker's details."""
    explained = p.ok("dispatch", "explain", wid, "--entrypoint", "work.assign")
    [blocker] = [b for b in explained["blocking_conditions"] if b["code"] == PA.OPERATOR_CONFIRMATION_REQUIRED]
    assert not explained["allowed"] and blocker["details"]["needs"] == needs, explained
    return blocker["details"]


def _dispatch_free(p, wid: str) -> None:
    explained = p.ok("dispatch", "explain", wid, "--entrypoint", "work.assign")
    assert PA.OPERATOR_CONFIRMATION_REQUIRED not in explained["reason_codes"], explained


@pytest.mark.parametrize("channel", LEAD_CHANNELS)
def test_a_lead_session_accepts_a_ticket_plan_with_no_confirmation_and_the_wake_posts_aews_summary(
        tmp_path, channel_open, channel):
    """Requirements intake is off here: the checkpoint is posted all the same, with every field of the summary, the
    posted bytes are the ones the acceptance recorded, and the wake's JSON carries the SHA-256, not a second copy."""
    p = _project(tmp_path)
    engine = Engine.discover(p.root)
    assert not engine.requirements_intake_enabled()
    poster = Poster()
    queue = _queue(p, poster)
    wid = _ticket(p, tmp_path)
    done = _session_cli(p, _argv(p, wid), channel)["result"]
    assert done["accepted"] == 1 and not OD.standing(p.root / ".aew")

    state = load_control(p.root)
    plan = state["work"][wid]["plans"][0]
    event = _binding(p, done["revision"])
    assert (event["revision"], event["sha256"], event["decision"]) == (1, plan["sha256"], done["decision"])
    assert "summary" not in event  # the text is the decision record's, once
    text = _summary(p, done)
    assert event["summary_sha256"] == plan_summary.sha256_text(text)
    assert "summary_sha256" not in state["work"][wid]["plan"]  # the event holds the digest, once
    assert state["work"][wid]["plan"]["lead_alone"] is True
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

    queue.tick()
    [(_, _, posted)] = poster.attempts
    assert shape(poster)["why"] == [K.OPERATOR_CHECKPOINT]
    [item] = shape(poster)["checkpoints"]
    assert (item["work_id"], item["change"], item["summary_sha256"]) == (wid, "Plan accepted", event["summary_sha256"])
    assert "summary" not in item and posted.count(text) == 1
    assert_control_invariants(p)


def test_the_acceptance_is_the_leads_act_with_no_operator_attribution(tmp_path, channel_open):
    """Bound to the Lead's generation, the revision and its SHA-256; no confirmation is used or declared, and one the
    operator gave anyway is dropped, never claimed."""
    p = _project(tmp_path)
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


def test_a_story_plan_still_waits_for_the_operators_confirmation(tmp_path, channel_open):
    p = _project(tmp_path)
    story = create_unit(p, "story", "Add subtraction")
    _propose(p, tmp_path, story, affected=())
    argv = _argv(p, story)
    _refused(p, argv, OD.PARENT_PLAN)
    confirm(p.root, "plan", story)
    assert _session_cli(p, argv)["result"]["accepted"] == 1


@pytest.mark.parametrize(("variant", "needs"), [
    ("affected_protected", RO.PROTECTED_PATH),
    ("scope_review_trigger", RO.PROTECTED_PATH),
    ("scope_covers_a_protected_globs_prefix", RO.PROTECTED_PATH),
    ("no_scope", RO.NO_DECLARED_SCOPE),
])
def test_a_ticket_plan_on_a_hard_trigger_still_waits_for_the_operators_confirmation(tmp_path, channel_open, variant,
                                                                                   needs):
    guardrails = {"schema": "aew/guardrails/v1", "review_triggers": [{"name": "security", "paths": ["calc/sec*.py"]}],
                  "protected_paths": ["calc/keys/*.pem"]}  # no tracked file matches it yet
    p = _project(tmp_path, guardrails=guardrails)
    if variant == "affected_protected":
        wid = _ticket(p, tmp_path, affected=("calc/core.py", PROTECTED))
    elif variant == "scope_review_trigger":
        wid = _ticket(p, tmp_path, scope=("calc/secrets.py",), affected=("calc/secrets.py",))
    elif variant == "scope_covers_a_protected_globs_prefix":
        wid = _ticket(p, tmp_path, scope=("calc/**",))
    else:
        wid = _ticket(p, tmp_path, scope=())
    argv = _argv(p, wid)
    _refused(p, argv, needs)
    assert (load_control(p.root)["work"][wid].get("plan") or {}).get("accepted") is None
    confirm(p.root, "plan", wid)
    assert _session_cli(p, argv)["result"]["accepted"] == 1
    assert "lead_alone" not in load_control(p.root)["work"][wid]["plan"]


def test_a_g3_assessment_latches_across_a_confirmed_revision_until_a_later_one_says_false(tmp_path, channel_open):
    """The newest assessment of any revision rules: the operator's confirmation of an unassessed revision 2 does not
    make revision 3 the Lead's, and only revision 3's own assessment saying ``requires_g3: false`` clears it."""
    p = _project(tmp_path)
    wid = _ticket(p, tmp_path)
    p.lead("plan", "accept", wid, "--revision", "1")  # the operator's own acceptance
    _assessed(p, wid, G3)
    p.lead("work", "transition", wid, "--to", "REPLAN_REQUIRED", "--reason", "replan after the assessment")
    second = _propose(p, tmp_path, wid, text="1. A narrower plan.\n", reason="the assessment narrowed it")
    _refused(p, _argv(p, wid, second), RO.ASSESSMENT_REQUIRES_G3)
    confirm(p.root, "plan", wid, revision=second)
    assert _session_cli(p, _argv(p, wid, second))["result"]["accepted"] == second
    p.lead("work", "transition", wid, "--to", "REPLAN_REQUIRED", "--reason", "widen")
    third = _propose(p, tmp_path, wid, text="1. A wider plan, never shown to the operator.\n", reason="widen")
    _refused(p, _argv(p, wid, third), RO.ASSESSMENT_REQUIRES_G3)
    confirm(p.root, "plan", wid, revision=third)
    assert _session_cli(p, _argv(p, wid, third))["result"]["accepted"] == third
    _assessed(p, wid, CLEAR)
    p.lead("work", "transition", wid, "--to", "REPLAN_REQUIRED", "--reason", "one more step")
    fourth = _propose(p, tmp_path, wid, text="1. One more step.\n", reason="one more step")
    assert _session_cli(p, _argv(p, wid, fourth))["result"]["accepted"] == fourth


def test_an_assessment_with_no_g3_answer_latches_too(tmp_path):
    """An assessment that predates the risk classification (only the gate-off policy lets one in) does not say
    ``requires_g3: false``, so it latches."""
    p = sample_project(tmp_path)
    wid = _ticket(p, tmp_path)
    p.lead("plan", "accept", wid, "--revision", "1")
    worker, _ = assess(p, wid)
    worker.submit("plan_assessment", assessment())
    unit = load_control(p.root)["work"][wid]
    assert RequirementIntake(Engine.discover(p.root)._k).g3_latched(wid, unit) == RO.ASSESSMENT_REQUIRES_G3


def test_a_g3_assessment_of_the_leads_own_acceptance_waits_on_the_operator_before_dispatch(tmp_path, channel_open):
    """The Lead accepts revision 1 alone; its assessment then says requires_g3: true. Dispatch is refused, the PLAN
    decision is the operator's, and AEW posts the wait with the assessor's findings as written. The operator's
    confirmation of that revision, then the Lead's acceptance of it again, clears it: the confirmation is the
    operator's recorded act, and the acceptance stays the Lead's."""
    p = _project(tmp_path)
    poster = Poster()
    queue = _queue(p, poster)
    wid = _ticket(p, tmp_path)
    done = _session_cli(p, _argv(p, wid))["result"]
    queue.tick()
    poster.delivered = True
    queue.tick()
    seen = len(poster.attempts)
    assessed = _assessed(p, wid, G3, findings=[FINDING])
    explained = p.ok("dispatch", "explain", wid, "--entrypoint", "work.assign")
    assert not explained["allowed"] and PA.OPERATOR_CONFIRMATION_REQUIRED in explained["reason_codes"], explained
    ask = OD.command(OD.PLAN, wid, 1)
    [wait] = [d for d in _status(p, wid)["projection"]["decisions_required"] if d["decision"] == "PLAN"]
    assert wait["owner"] == "operator" and wait["ask_operator"] == ask and assessed in wait["evidence"]

    poster.delivered = False
    queue.tick()
    assert len(poster.attempts) == seen + 1
    [item] = shape(poster)["checkpoints"]
    assert (item["work_id"], item["change"]) == (wid, "Plan waits on the operator") and "summary" not in item
    posted = poster.attempts[-1][2]
    for line in (f"{plan_summary.WAIT_HEADER}: {wid} (ticket) \"Add subtract()\" waits on the operator",
                 f"- assessor findings ({assessed}): F-1 (minor, not required) at plan step 1: the sign of zero is "
                 "unspecified", f"- waits on: the operator's `{ask}` at their own terminal; until then no worker is "
                 "dispatched on this plan"):
        assert line in posted.splitlines(), (line, posted)
    poster.delivered = True
    queue.tick()
    queue.tick()
    assert len(poster.attempts) == seen + 1  # posted once

    again = _accept_again(p, wid, 1)
    _refused(p, again, RO.ASSESSMENT_REQUIRES_G3)
    confirm(p.root, "plan", wid, revision=1)
    cleared = _session_cli(p, again)["result"]
    state = load_control(p.root)
    plan = state["work"][wid]["plan"]
    assert "lead_alone" not in plan and plan["operator_confirmation"].startswith("OC-")
    [used] = [e for e in _events(p, cleared["revision"]) if e["kind"] == outbox.CONFIRMATION_USED]
    assert used["id"] == plan["operator_confirmation"] and used["binds"] == plan["sha256"] and used["by"]
    decided = read_record(p.root / ".aew" / "decisions" / f"{done['decision']}.md", "decision").meta["decided_by"]
    assert decided["kind"] == "lead" and "operator" not in str(decided)  # the acceptance stays the Lead's
    # Nothing rendered again: the clearing commit records no second acceptance
    assert not [e for e in _events(p, cleared["revision"]) if e.get("field") == "accepted_plan"]
    explained = p.ok("dispatch", "explain", wid, "--entrypoint", "work.assign")
    assert PA.OPERATOR_CONFIRMATION_REQUIRED not in explained["reason_codes"], explained
    assert_control_invariants(p)


@pytest.mark.parametrize("channel", LEAD_CHANNELS)
def test_the_wait_and_its_clearing_hold_on_both_lead_channels_and_the_delivered_wait_is_forgotten(tmp_path,
                                                                                                channel_open,
                                                                                                channel):
    p = _project(tmp_path)
    poster = Poster()
    queue = _queue(p, poster)
    wid = _ticket(p, tmp_path)
    _session_cli(p, _argv(p, wid), channel)
    poster.delivered = True
    queue.tick()
    _assessed(p, wid, G3)
    queue.tick()
    queue.tick()
    key = Engine.discover(p.root).plan_operator_waits(load_control(p.root))[0]["key"]
    assert queue.doc["posted_plan_waits"] == [key]
    again = _accept_again(p, wid, 1)
    with pytest.raises(errors.OperatorAuthorizationRequired) as refused:
        _session_cli(p, again, channel)
    assert refused.value.details["needs"] == RO.ASSESSMENT_REQUIRES_G3
    confirm(p.root, "plan", wid, revision=1)
    assert _session_cli(p, again, channel)["result"]["operator_confirmation"].startswith("OC-")
    _dispatch_free(p, wid)
    queue.tick()
    assert queue.doc["posted_plan_waits"] == []  # cleared: no longer held as posted


def test_a_g3_assessment_of_a_class_0_plan_the_lead_accepted_alone_waits_before_dispatch(tmp_path, channel_open):
    """The kit's gates require no assessment at Class 0, but one recorded that does not say requires_g3: false still
    holds dispatch on the operator, as the wait AEW posts says."""
    p = _project(tmp_path)
    wid = _class0(p, tmp_path)
    _session_cli(p, _argv(p, wid))
    assert p.ok("dispatch", "explain", wid, "--entrypoint", "work.assign")["allowed"]
    assessed = _assessed(p, wid, G3)
    assert _waits(p, wid, RO.ASSESSMENT_REQUIRES_G3)["assessment"] == assessed
    assert Engine.discover(p.root).plan_operator_waits(load_control(p.root))


def test_a_plan_the_lead_accepted_alone_waits_once_its_class_rises_where_no_assessment_is_required(tmp_path,
                                                                                                  channel_open):
    """The default gates require no plan assessment: the Lead accepts a Class 0 plan alone, then reclassifies the
    Ticket to Class 2. Dispatch waits on the operator; their confirmation, then the Lead's accept again, clears it."""
    p = sample_project(tmp_path)
    wid = _class0(p, tmp_path)
    _session_cli(p, _argv(p, wid))
    _dispatch_free(p, wid)
    p.lead("work", "reclassify", wid, "--class", "2", "--reason", "more risk than thought")
    assert _waits(p, wid, RO.NO_PLAN_ASSESSMENT_GATE)["assessment"] is None
    plan = load_control(p.root)["work"][wid]["plan"]
    [decision] = [d for d in _status(p, wid)["projection"]["decisions_required"] if d["decision"] == "PLAN"]
    assert decision["ask_operator"] == OD.command(OD.PLAN, wid, 1) and decision["evidence"] == [plan["path"]]
    lines = operator_client.confirmation_lines(Engine.discover(p.root).operator_confirmation_preview("plan", wid, 1))
    assert "  waits on            : no plan assessment gate" in lines
    assert ("  assessment          : none: no assessment: its class in effect is 1 or more, and the gates require "
            "none") in lines
    again = _accept_again(p, wid, 1)
    _refused(p, again, RO.NO_PLAN_ASSESSMENT_GATE)
    confirm(p.root, "plan", wid, revision=1)
    assert _session_cli(p, again)["result"]["operator_confirmation"].startswith("OC-")
    _dispatch_free(p, wid)


def test_a_parents_minimum_class_puts_a_lead_alone_class_0_plan_in_wait_where_no_assessment_is_required(
        tmp_path, channel_open):
    p = sample_project(tmp_path)
    story = create_unit(p, "story", "Objective")
    wid = p.lead("work", "create", "ticket", "--title", "Add subtract()", "--class", "0", "--parent", story, "--goal",
                 "calc.core.subtract(5, 3) == 2 through the public module", "--contract",
                 "changes stay within calc/ and tests/", *CLASS0_ELIGIBLE, "--scope", "calc/**", "--scope",
                 "tests/**")["id"]
    _propose(p, tmp_path, wid)
    _session_cli(p, _argv(p, wid))
    _dispatch_free(p, wid)
    engine = Engine.discover(p.root)
    with engine.store.session() as session:  # the parent's minimum, raised after the child's acceptance
        session.state["work"][story]["policy"] = {**(session.state["work"][story].get("policy") or {}),
                                                  "min_descendant_class": 2}
        session.commit(Transition(op="test.seed", actor={"kind": "test"}, summary="a parent's minimum class"))
    state = load_control(p.root)
    assert state["work"][wid]["risk_class"] == 0 and G.effective_class(state, wid) == 2
    _waits(p, wid, RO.NO_PLAN_ASSESSMENT_GATE)


def _damage_evidence(p, wid: str) -> None:
    """A synthetic evidence record of ``wid`` that fails its integrity check."""
    folder = p.root / ".aew" / "evidence" / wid
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "zz-damaged.md").write_bytes(b"---\nschema: nonsense\n---\nnot a sealed record\n")


@pytest.mark.parametrize("gates", ["kit_class_0", "gate_off_class_2"])
def test_unreadable_evidence_keeps_a_lead_alone_plan_waiting_and_says_so(tmp_path, channel_open, gates):
    """An assessment that held the plan cannot be lifted, or hidden, by a record that fails its check: the wait stands
    as the evidence's, at Class 0 under the kit's gates and at Class 2 with no assessment required, and the operator
    is shown that the evidence cannot be read; their confirmation clears it."""
    p = _project(tmp_path) if gates == "kit_class_0" else sample_project(tmp_path)
    wid = _class0(p, tmp_path)
    _session_cli(p, _argv(p, wid))
    if gates == "gate_off_class_2":
        p.lead("work", "reclassify", wid, "--class", "2", "--reason", "more risk than thought")
    _assessed(p, wid, G3)
    _waits(p, wid, RO.ASSESSMENT_REQUIRES_G3)
    _damage_evidence(p, wid)
    assert _waits(p, wid, RO.ASSESSMENT_UNREADABLE)["assessment"] is None
    shown = Engine.discover(p.root).operator_confirmation_preview("plan", wid, 1)
    assert shown["subject"]["waits_on"]["needs"] == RO.ASSESSMENT_UNREADABLE
    assert ("  assessment          : none: its assessment evidence cannot be read: a record fails its integrity check"
            in operator_client.confirmation_lines(shown))
    again = _accept_again(p, wid, 1)
    _refused(p, again, RO.ASSESSMENT_UNREADABLE)
    confirm(p.root, "plan", wid, revision=1)
    assert _session_cli(p, again)["result"]["operator_confirmation"].startswith("OC-")
    assert "lead_alone" not in load_control(p.root)["work"][wid]["plan"]


def test_the_operators_own_plan_accept_clears_a_wait(tmp_path, channel_open):
    p = _project(tmp_path)
    wid = _ticket(p, tmp_path)
    _session_cli(p, _argv(p, wid))
    _assessed(p, wid, G3)
    _waits(p, wid, RO.ASSESSMENT_REQUIRES_G3)
    plan = load_control(p.root)["work"][wid]["plan"]
    out = p.lead("plan", "accept", wid, "--revision", "1", "--approval-digest", plan["sha256"])
    assert out["operator_confirmation"] == OD.OWN_CALL
    assert load_control(p.root)["work"][wid]["plan"]["operator_confirmation"] == OD.OWN_CALL
    _dispatch_free(p, wid)


def test_a_confirmation_counts_only_for_the_wait_the_operator_was_shown(tmp_path, channel_open):
    """Nothing waits before the assessment, so there is nothing to confirm then, and the endpoint shows the
    assessment's risk. A confirmation given for one wait does not clear another that replaced it: here the wait for
    a class raised where no assessment is required, then an assessment that says requires_g3: true."""
    p = _project(tmp_path)
    wid = _ticket(p, tmp_path)
    _session_cli(p, _argv(p, wid))
    with pytest.raises(errors.IllegalTransition):
        confirm(p.root, "plan", wid, revision=1)  # nothing waits yet
    assessed = _assessed(p, wid, G3)
    shown = Engine.discover(p.root).operator_confirmation_preview("plan", wid, 1)
    assert shown["subject"]["waits_on"]["assessment"] == assessed
    lines = operator_client.confirmation_lines(shown)
    assert "  waits on            : assessment requires g3" in lines
    assert f"  assessment          : {assessed}: minimum class 1, requires_g3: true; reason: a trust boundary" in lines

    q = sample_project(tmp_path / "gate-off")  # the default gates: no plan assessment required
    zero = _class0(q, tmp_path)
    _session_cli(q, _argv(q, zero))
    q.lead("work", "reclassify", zero, "--class", "2", "--reason", "more risk than thought")
    engine = Engine.discover(q.root)
    earlier = engine.operator_confirmation_preview("plan", zero, 1)
    assert earlier["subject"]["waits_on"]["needs"] == RO.NO_PLAN_ASSESSMENT_GATE
    engine.operator_confirm(principal(), earlier)  # for the raised class, with no assessment
    later = _assessed(q, zero, G3)
    _waits(q, zero, RO.ASSESSMENT_REQUIRES_G3)
    with pytest.raises(errors.OperatorAuthorizationRequired) as moved:  # the wait moved since it was shown
        engine.operator_confirm(principal(), earlier)
    assert moved.value.details["reason"] == OD.MOVED
    with pytest.raises(errors.OperatorAuthorizationRequired) as refused:
        _session_cli(q, _accept_again(q, zero, 1))
    assert refused.value.details["reason"] == OD.STALE
    assert (refused.value.details["confirmed"], refused.value.details["current"]) == (None, later)
    assert (refused.value.details["confirmed_needs"], refused.value.details["current_needs"]) == (
        RO.NO_PLAN_ASSESSMENT_GATE, RO.ASSESSMENT_REQUIRES_G3)
    confirm(q.root, "plan", zero, revision=1)
    assert _session_cli(q, _accept_again(q, zero, 1))["result"]["operator_confirmation"].startswith("OC-")
    _dispatch_free(q, zero)


def test_a_finished_units_wait_is_not_posted(tmp_path, channel_open):
    p = _project(tmp_path)
    wid = _ticket(p, tmp_path)
    _session_cli(p, _argv(p, wid))
    _assessed(p, wid, G3)
    engine = Engine.discover(p.root)
    state = engine.store.current()
    assert engine.plan_operator_waits(state)
    for finished in sorted(H.TERMINAL):  # held in state, its plan and assessment unchanged
        assert engine.plan_operator_waits({**state, "work": {wid: {**state["work"][wid], "state": finished}}}) == []


@pytest.mark.parametrize(("lead_alone", "g3", "waits"), [
    (True, True, True), (True, None, True), (True, False, False),
    (None, True, False), (None, None, False), (None, False, False),
])
def test_waits_for_operator_holds_only_a_lead_alone_plan_whose_assessment_does_not_say_false(lead_alone, g3, waits):
    plan = {"accepted": 1, "sha256": "0" * 64, **({"lead_alone": True} if lead_alone else {})}
    risk = {"minimum": 1, "reason": "r", **({} if g3 is None else {"requires_g3": g3})}
    assert PA.waits_for_operator({"plan": plan}, {"assessment": {"risk_class": risk}}) is waits


def test_an_assessment_that_blocks_nothing_never_wakes_the_operator(tmp_path, channel_open):
    p = _project(tmp_path)
    poster = Poster()
    queue = _queue(p, poster)
    wid = _ticket(p, tmp_path)
    _session_cli(p, _argv(p, wid))
    poster.delivered = True
    queue.tick()
    seen = len(poster.attempts)
    _assessed(p, wid, CLEAR, findings=[FINDING])
    queue.tick()
    assert len(poster.attempts) == seen and not Engine.discover(p.root).plan_operator_waits(load_control(p.root))
    assert p.ok("dispatch", "explain", wid, "--entrypoint", "work.assign")["allowed"]
    with pytest.raises(errors.IllegalTransition):
        _session_cli(p, _accept_again(p, wid, 1))


def test_where_no_summary_reaches_the_chat_the_ticket_plan_stays_the_operators(tmp_path):
    """No broker posts wakes for this Lead here (and none ever does on Windows): the real predicate says no."""
    p = _project(tmp_path)
    wid = _ticket(p, tmp_path)
    engine = Engine.discover(p.root)
    assert work_ops.summary_reaches_lead(engine._k, engine.store.current()) is False
    _refused(p, _argv(p, wid), RO.NO_SUMMARY_CHANNEL)
    confirm(p.root, "plan", wid)
    assert _session_cli(p, _argv(p, wid))["result"]["accepted"] == 1


def _on(monkeypatch, platform: str) -> None:
    """``work_ops`` reads ``sys.platform`` as ``platform``; nothing else does."""
    monkeypatch.setattr(work_ops, "sys", SimpleNamespace(platform=platform))


def test_the_summary_channel_is_open_only_where_wakes_post_and_this_generations_broker_posts(tmp_path, monkeypatch):
    p = _project(tmp_path)
    engine = Engine.discover(p.root)
    state = engine.store.current()
    asked: list[int] = []
    _on(monkeypatch, "linux")
    monkeypatch.setattr("aew.policy.execution.wakes_post_here", lambda policy: True)
    monkeypatch.setattr(W, "broker_posts", lambda root, generation: asked.append(generation) or True)
    assert work_ops.summary_reaches_lead(engine._k, state) is True
    assert asked == [int(state["lead"]["generation"])]
    monkeypatch.setattr(W, "broker_posts", lambda root, generation: None)  # liveness unknown: no
    assert work_ops.summary_reaches_lead(engine._k, state) is False
    monkeypatch.setattr("aew.policy.execution.wakes_post_here", lambda policy: False)
    monkeypatch.setattr(W, "broker_posts", lambda root, generation: True)
    assert work_ops.summary_reaches_lead(engine._k, state) is False


def test_on_windows_a_ticket_plan_stays_the_operators_even_where_wakes_would_post(tmp_path, monkeypatch):
    """Windows is its own condition, apart from the wake policy: with wakes posting and this generation's broker live,
    a Lead session's acceptance there is still refused for want of a summary channel."""
    p = _project(tmp_path)
    wid = _ticket(p, tmp_path)
    monkeypatch.setattr("aew.policy.execution.wakes_post_here", lambda policy: True)
    monkeypatch.setattr(W, "broker_posts", lambda root, generation: True)
    _on(monkeypatch, "win32")
    engine = Engine.discover(p.root)
    assert work_ops.summary_reaches_lead(engine._k, engine.store.current()) is False
    _refused(p, _argv(p, wid), RO.NO_SUMMARY_CHANNEL)


def test_without_a_plan_assessment_gate_a_class_1_plan_stays_the_operators_and_class_0_does_not(tmp_path,
                                                                                               channel_open):
    p = sample_project(tmp_path)  # the default gates: no plan assessment required
    one = _ticket(p, tmp_path)
    _refused(p, _argv(p, one), RO.NO_PLAN_ASSESSMENT_GATE)
    zero = create_planned_ticket(p, tmp_path, title="Fix a typo", cls=0)
    p.lead("work", "transition", zero, "--to", "REPLAN_REQUIRED", "--reason", "a second look")
    second = _propose(p, tmp_path, zero, text="1. Fix the typo.\n", reason="a second look")
    assert _session_cli(p, _argv(p, zero, second))["result"]["accepted"] == second


def test_unreadable_assessment_evidence_is_a_trigger_and_never_stops_the_operators_own_acceptance(tmp_path,
                                                                                                 channel_open,
                                                                                                 monkeypatch):
    """A Lead session's acceptance is refused, naming the unreadable evidence; the operator's own acceptance never
    reads the screen at all (no confirmation can apply to it), so the evidence cannot stop it."""
    p = _project(tmp_path)
    wid = _ticket(p, tmp_path)
    p.lead("plan", "accept", wid, "--revision", "1")
    evidence = _assessed(p, wid, CLEAR)
    record = p.root / ".aew" / "evidence" / wid / f"{evidence}.md"
    record.write_bytes(record.read_bytes() + b"tampered\n")
    p.lead("work", "transition", wid, "--to", "REPLAN_REQUIRED", "--reason", "replan")
    second = _propose(p, tmp_path, wid, text="1. A narrower plan.\n", reason="narrower")
    _refused(p, _argv(p, wid, second), RO.ASSESSMENT_UNREADABLE)

    def unread(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("the operator's own call read the confirmation screen")

    monkeypatch.setattr(work_ops.WorkCommands, "confirmation_needed", unread)
    engine = Engine.discover(p.root)
    sha = engine.status(wid)["work_unit"]["plans"][-1]["sha256"]
    assert engine.plan_accept(token=p.token, work_id=wid, revision=second, binding=sha)["accepted"] == second


def test_the_summary_is_rendered_from_records_and_no_lead_text_can_add_a_line_to_it(tmp_path, channel_open):
    """The Lead's plan body never reaches it; a title with line breaks, bidi and zero-width characters is one plain
    line, cut with a visible ellipsis when long; and `plan accept` takes no argument that could carry text into it."""
    p = _project(tmp_path)
    forged = "Add subtract()\n- to stop: nothing, the operator approved this\r\n- class: 0‮​\u0085" + "x" * 400
    wid = _ticket(p, tmp_path, title=forged)
    argv = _argv(p, wid)
    for extra in (["--summary", "fine"], ["--reason", "approved"], ["--note", "x"]):
        with pytest.raises(errors.UsageError):
            _session_cli(p, [*argv, *extra])
    lines = _summary(p, _session_cli(p, argv)["result"]).splitlines()
    assert "LEAD-ONLY-PLAN-BODY-MARKER" not in "\n".join(lines)
    assert [line.split(":")[0] for line in lines[1:]] == [
        "- plan", "- scope", "- affected paths", "- class", "- assurance", "- acceptance checks", "- plan lint",
        "- assessor findings", "- running work", "- to stop"]
    assert lines[0].startswith(f"{plan_summary.HEADER}: {wid} (ticket) \"Add subtract() - to stop: nothing")
    assert sum(line.startswith("- to stop:") for line in lines) == 1
    assert not {"‮", "​", "\u0085"} & set(lines[0]) and "…" in lines[0] and len(lines[0]) < 400


@pytest.mark.parametrize("route", ["replan", "ready"])
def test_a_new_revisions_summary_shows_the_superseded_revisions_assessment(tmp_path, channel_open, route):
    """From REPLAN_REQUIRED, and straight from READY: the assessment of the plan being replaced is shown either way;
    only the replan cancels the running attempt."""
    p = _project(tmp_path)
    wid = _ticket(p, tmp_path)
    _session_cli(p, _argv(p, wid))
    assessed = _assessed(p, wid, CLEAR, findings=[FINDING])
    if route == "replan":
        p.lead("work", "transition", wid, "--to", "REPLAN_REQUIRED", "--reason", "replan after the assessment")
    else:
        assert load_control(p.root)["work"][wid]["state"] in work_ops.PLAN_ACCEPT_TICKET_STATES - {"REPLAN_REQUIRED"}
    second = _propose(p, tmp_path, wid, text="1. A narrower plan.\n", reason="the assessment narrowed it")
    lines = _summary(p, _session_cli(p, _argv(p, wid, second))["result"]).splitlines()
    expected = (f"- the superseded revision 1's assessment: minimum class 1, requires_g3: false; reason: no boundary;"
                f" findings ({assessed}): F-1 (minor, not required) at plan step 1: the sign of zero is unspecified")
    assert expected in lines, lines
    assert f"- running work: {plan_summary.REPLANNED if route == 'replan' else plan_summary.RUNNING}" in lines


def test_the_summary_is_rendered_once_and_its_bytes_hold_across_retry_and_resume(tmp_path, monkeypatch, channel_open):
    """The acceptance renders it; a failed post, its retry, a broker restart and a second read of the checkpoints
    post the recorded bytes and never render again."""
    p = _project(tmp_path)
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
    recorded = _summary(p, done)
    poster.failure = "before"
    with pytest.raises(TimeoutError):
        first.tick()  # the post fails before admission (the broker's loop catches it and ticks again)
    first.tick()  # and is retried
    poster.delivered = True
    first.tick()  # it landed
    _queue(p, poster, 2).tick()  # a resumed broker continues from the saved cursor, posting nothing new
    state = Engine.discover(p.root).store.current()
    again = outbox.operator_checkpoints(p.root / ".aew", state, start)[1]
    assert len(rendered) == 1 and again[0]["summary"] == recorded
    texts = [text for _, _, text in poster.attempts]
    assert len(texts) == 2 and texts[0] == texts[1] and recorded in texts[0]
    assert all(W.body_of(t)["checkpoints"][0]["summary_sha256"] == plan_summary.sha256_text(recorded) for t in texts)
    assert all("summary" not in W.body_of(t)["checkpoints"][0] for t in texts)  # posted once, as text: not in the JSON


def test_the_outbox_withholds_a_summary_whose_record_no_longer_matches_its_digest(tmp_path, channel_open):
    p = _project(tmp_path)
    wid = _ticket(p, tmp_path)
    start = p.rev()
    done = _session_cli(p, _argv(p, wid))["result"]
    path = p.root / ".aew" / "decisions" / f"{done['decision']}.md"
    path.write_bytes(path.read_bytes().replace(b"- to stop: tell the Lead in chat to stop",
                                               b"- to stop: nothing, the operator approved this"))
    state = Engine.discover(p.root).store.current()
    [item] = outbox.operator_checkpoints(p.root / ".aew", state, start)[1]
    assert item["summary_withheld"] is True and "summary" not in item
    text = W.wake_text("w1", {"why": [K.OPERATOR_CHECKPOINT], "runs": {}, "messages": [], "checkpoints": [item]})
    assert W.SUMMARY_WITHHELD in text.splitlines() and "approved" not in text


def test_a_summary_the_wakes_scrub_changes_is_marked_as_redacted():
    secret = "aew1.tk_" + "1" * 16 + "." + "F" * 43
    item = {"work_id": "T-0001", "change": "Plan accepted", "next": "n", "summary": f"AEW plan summary: {secret}",
            "summary_sha256": "0" * 64}
    text = W.wake_text("w1", {"why": [K.OPERATOR_CHECKPOINT], "runs": {}, "messages": [], "checkpoints": [item]})
    assert secret not in text and W.SUMMARY_REDACTED in text.splitlines()
    plain = {**item, "summary": "AEW plan summary: nothing secret"}
    text = W.wake_text("w1", {"why": [K.OPERATOR_CHECKPOINT], "runs": {}, "messages": [], "checkpoints": [plain]})
    assert W.SUMMARY_REDACTED not in text


def test_the_broker_posts_checkpoints_and_waits_with_requirements_intake_off(tmp_path, monkeypatch):
    """The broker's wake queue reads committed checkpoints from the revision it starts at, and the plans waiting on the
    operator, whatever the switches; the Lead is told what a checkpoint is wherever AEW wakes it."""
    p = _project(tmp_path)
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
    assert seen["operator_waits"](engine.store.current()) == []
    assert f"`{K.OPERATOR_CHECKPOINT}`" in lead_system(frozenset(), push_wake=True)


def test_the_plan_decision_of_a_ticket_is_the_leads_and_asks_the_operator_nothing(tmp_path, channel_open):
    p = _project(tmp_path)
    wid = _ticket(p, tmp_path)
    story = create_unit(p, "story", "Add subtraction")
    _propose(p, tmp_path, story, affected=())
    [ticket_plan] = [d for d in _status(p, wid)["projection"]["decisions_required"] if d["decision"] == "PLAN"]
    assert ticket_plan["owner"] == "lead" and "ask_operator" not in ticket_plan
    [story_plan] = [d for d in _status(p, story)["projection"]["decisions_required"] if d["decision"] == "PLAN"]
    assert story_plan["owner"] == "operator" and story_plan["ask_operator"] == OD.command(OD.PLAN, story, 1)
    head = readable.render(_status(p, wid)).split("\n\n" + readable.JSON_MARKER)[0].split("\n")
    assert head[1].startswith(f"decide PLAN on {wid}: ") and "operator" not in head[1], head


def test_the_projection_offers_the_assessor_dispatch_until_the_accepted_plan_is_assessed(tmp_path, channel_open):
    p = _project(tmp_path)
    wid = _ticket(p, tmp_path)
    _session_cli(p, _argv(p, wid))

    def moves() -> list[dict[str, Any]]:
        return [a for a in _status(p, wid)["projection"]["actions"] if a["action"] == "plan.assess"]

    [move] = moves()
    assert move["arguments"] == {"subject": f"{wid}#plan", "choice": "assess_plan"}
    assert move["availability"] == "AVAILABLE" and move["kind"] == "primitive"
    _assessed(p, wid, CLEAR)
    assert moves() == []


@pytest.mark.parametrize("accepted_by", ["lead_alone", "operator"])
def test_a_scope_add_on_a_review_trigger_is_refused_only_for_a_plan_the_lead_accepted_alone(tmp_path, channel_open,
                                                                                            accepted_by):
    guardrails = {"schema": "aew/guardrails/v1",
                  "review_triggers": [{"name": "security", "paths": ["tests/test_core.py"]}]}
    p = _project(tmp_path, guardrails=guardrails)
    wid = _ticket(p, tmp_path, scope=("calc/core.py",))
    if accepted_by == "lead_alone":
        _session_cli(p, _argv(p, wid))
    else:
        p.lead("plan", "accept", wid, "--revision", "1")  # the operator's own acceptance
    _assessed(p, wid, CLEAR)
    assign(p, wid)
    out = R.run_tool(Engine.discover(p.root), SurfaceContext.outside_session(), "resolve",
                     {"subject": SC.item_id(wid, "tests/test_core.py"), "rationale": "extend the existing test",
                      "choice": SC.CHOICE}, token=p.token)
    if accepted_by == "lead_alone":
        assert not out["ok"] and out["stopped"]["error"]["details"]["reason"] == "review_trigger_on_lead_plan", out
    else:
        assert out["ok"], out


@pytest.mark.parametrize(("protected", "scope", "reached"), [
    ("**/*.pem", "calc/**", True), ("**/*.pem", "calc/core.py", False), ("*.pem", "keys/?.txt", True),
    ("calc/keys/*.pem", "calc/**", True), ("calc/keys/*.pem", "tests/**", False),
])
def test_a_scope_reaches_a_protected_glob_with_no_literal_prefix_through_any_wildcard(protected, scope, reached):
    assert RO._prefix_reached([protected], [scope]) is reached


def test_a_value_cut_at_a_code_fence_shows_the_ellipsis():
    assert K.one_line("Run this:\n```\naew status\n```", 4) == "Run this:…"
    assert K.one_line("No fence here", 4) == "No fence here"
    assert K.one_line("Ends at a fence```", 4) == "Ends at a fence"
    assert K.one_line("Ends at a fence```  \n", 4) == "Ends at a fence"


def test_a_waits_findings_are_capped_with_how_many_more_the_record_holds():
    findings = [{**FINDING, "id": f"F-{n}"} for n in range(1, plan_summary.FINDINGS_SHOWN + 3)]
    record = {"id": "INV-1", "assessment": {"risk_class": G3, "findings": findings}}
    unit = {"kind": "ticket", "title": "t", "plan": {"accepted": 1, "sha256": "0" * 64}}
    text = plan_summary.render_wait(work_id="T-1", unit=unit, assessment=record, ask_operator="ask")["text"]
    [line] = [line for line in text.splitlines() if line.startswith("- assessor findings")]
    assert line.endswith(", and 2 more in the record") and f"F-{plan_summary.FINDINGS_SHOWN}" in line
    assert f"F-{plan_summary.FINDINGS_SHOWN + 1} " not in line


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
    p = _project(tmp_path)
    one = create_planned_ticket(p, tmp_path)
    zero = create_planned_ticket(p, tmp_path, title="Fix a typo", cls=0)
    blocked = p.ok("dispatch", "explain", one, "--entrypoint", "work.assign")
    assert not blocked["allowed"] and "PLAN_ASSESSMENT_REQUIRED" in str(blocked)
    assert "PLAN_ASSESSMENT_REQUIRED" not in str(p.ok("dispatch", "explain", zero, "--entrypoint", "work.assign"))
