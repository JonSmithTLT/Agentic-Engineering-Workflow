"""What survives a head move, and the Lead's disposition of queue entries (M4-D slice D4; M4 report §2.6 and §2.7; the
M4-D plan §2; ADR-0004 amendment).

The first head move under a lease is answered by one automatic rebuild that keeps the lease, its custodian and the
entry's place; a second move, a conflict, changed legality or an inconclusive validation releases the lease to
AWAITING_DISPOSITION, where nothing holds up the entries behind it. The Lead defers, requeues and reorders entries:
scheduling, never eligibility. The oracle (rules 34-39) runs after every step.
"""

from __future__ import annotations

import json
import shlex
from pathlib import Path

import pytest
from aewflow import (
    assign,
    create_planned_ticket,
    implement,
    integrate,
    own_scope,
    prepare_and_validate,
    review,
    sample_project,
    to_commit_ready,
    verify,
)
from conftest import git
from invariants import assert_control_invariants, load_control
from operator_confirms import confirm
from printed_commands import SPAN, fill
from test_integration_stages import checks_mode, contained, custody  # noqa: F401  (fixtures, found by name)
from test_integration_stages import engine as stage_engine
from test_integration_stages import lease as stage_lease
from test_stage_runner import call

from aew.engine import custody_ops as CO
from aew.engine import operator_decisions as OD
from aew.engine import queue_ops as Q
from aew.engine.api import Engine
from aew.engine.store import Transition
from aew.surface import projection, readable
from aew.surface.context import SurfaceContext

CTX = SurfaceContext.outside_session()


def control(p) -> dict:
    return load_control(p.root)


def entry(p, wid):
    q = control(p).get("queue") or {}
    return next(((qid, e) for qid, e in q.get("entries", {}).items() if e["work"] == wid), (None, None))


def run(p, *args, env=None, **kw):
    return p.aew(*p.lead_args(*args), env={**(env or {}), "AEW_LEAD_TOKEN": p.token}, **kw)


def refused(p, *args):
    res = run(p, *args)
    assert res.returncode != 0, res.stdout
    return res.error


def outside_commit(p, name="NOTES.md", text="an unrelated commit\n"):
    """A commit on the authoritative branch that AEW did not make: the head moves."""
    path = p.root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    git("add", name, cwd=p.root)
    git("commit", "-q", "-m", f"outside: {name}", cwd=p.root)
    return git("rev-parse", "HEAD", cwd=p.root)


def _concurrency(p, cap):
    from aew.util import dump_yaml, load_yaml

    gates = p.root / ".aew/policy/gates.yaml"
    gates.write_text(dump_yaml({**load_yaml(gates.read_text(encoding="utf-8")), "mutating_concurrency": cap}),
                     encoding="utf-8", newline="\n")
    p.pin_policy()


def _own_change(i):
    return {f"calc/op{i}.py": f"def op{i}():\n    return {i}\n",
            f"tests/test_op{i}.py": f"from calc.op{i} import op{i}\n\n\ndef test_op{i}():\n    assert op{i}() == {i}\n"}


def tickets(p, tmp_path, n):
    _concurrency(p, n)
    wids = [create_planned_ticket(p, tmp_path, title=f"Add op{i}", scope=own_scope(i)) for i in range(n)]
    for i, wid in enumerate(wids):
        to_commit_ready(p, tmp_path, wid=wid, files=_own_change(i))
    return wids


def validate_and_publish(p, wid):
    p.lead("verify", "ingest", wid, "--evidence", verify(p, wid, scope="integration"))
    out = p.lead("integrate", "publish", wid)
    assert out["state"] == "DONE", out
    return out


@pytest.fixture
def calc(tmp_path):
    return sample_project(tmp_path)


# ------------------------------------------------------------------------------------------ the one automatic rebuild

def test_the_first_head_move_rebuilds_once_under_the_same_lease_custodian_and_place(calc, tmp_path):
    wid, _ = to_commit_ready(calc, tmp_path)
    old = prepare_and_validate(calc, wid)
    qid, before = entry(calc, wid)
    lease = control(calc)["queue"]["lease"]
    head = outside_commit(calc)
    res = run(calc, "integrate", "publish", wid)
    assert res.json["ok"] is False and res.json["rebuilt"] is True, res.stdout
    integ = res.json["integration"]
    assert integ["status"] == "prepared" and integ["base"] == head and integ["candidate"] != old["candidate"]
    qid2, after = entry(calc, wid)
    assert qid2 == qid and after["state"] == "LEASED" and after["rebuilds_used"] == 1
    assert (after["seq"], after["commit_ready_seq"]) == (before["seq"], before["commit_ready_seq"])
    assert control(calc)["queue"]["lease"] == lease  # no release, no new custodian
    retired = control(calc)["work"][wid]["integration_history"][-1]
    assert retired["candidate"] == old["candidate"] and "rebuilt once" in retired["retired"]["reason"]
    assert_control_invariants(calc)
    # Ticket work product is reused; integration validation is not: it reruns on the rebuilt candidate.
    assert refused(calc, "integrate", "publish", wid)["code"] == "GATE_UNSATISFIED"
    validate_and_publish(calc, wid)
    assert_control_invariants(calc)


def test_the_rebuild_records_its_own_fresh_decision_and_the_custodian_keeps_the_grants(calc, tmp_path):
    """ADR-0004: the rebuild's fresh integrate.prepare decision is retained, on the attempt and on the rebuilt
    candidate, with its revision and its dependency and policy digests; the custodian's grant decision is unchanged
    (independent review of #77: Dispatch.finalize records only on what a transaction creates, and a rebuild creates
    neither an invocation nor a run)."""
    wid, _ = to_commit_ready(calc, tmp_path)
    prepare_and_validate(calc, wid)
    custodian = control(calc)["queue"]["lease"]["custodian"]
    grant = control(calc)["invocations"][custodian]["dispatch"]
    head = outside_commit(calc)
    assert run(calc, "integrate", "publish", wid).json["rebuilt"] is True
    state = control(calc)  # read back from disk
    assert state["invocations"][custodian]["dispatch"] == grant
    _, after = entry(calc, wid)
    admission = after["attempts"][-1]["rebuild_admission"]
    assert admission == state["work"][wid]["integration"]["admission"]
    assert admission["entrypoint"] == "integrate.prepare" and admission["rebuild"] is True
    assert admission["revision"] > grant["revision"] and admission["decision"] != grant["decision"]
    assert admission["head"] == head and set(admission["dependency_digests"]["policy"]) == {"gates", "guardrails",
                                                                                            "checks"}
    assert_control_invariants(calc)
    validate_and_publish(calc, wid)
    assert_control_invariants(calc)


def test_a_second_head_move_waits_for_the_lead_and_requeue_returns_it_to_its_place(calc, tmp_path):
    wid, _ = to_commit_ready(calc, tmp_path)
    prepare_and_validate(calc, wid)
    outside_commit(calc, "NOTES.md")
    assert run(calc, "integrate", "publish", wid).json["rebuilt"] is True
    _, before = entry(calc, wid)
    custodian = control(calc)["queue"]["lease"]["custodian"]
    head = outside_commit(calc, "MORE.md")
    err = refused(calc, "integrate", "publish", wid)
    assert err["code"] == "STALE_CANDIDATE" and err["details"]["why"] == "head_moved_again"
    assert head[:12] in err["message"] and "outside: MORE.md" in err["message"]
    _, e = entry(calc, wid)
    assert e["state"] == "AWAITING_DISPOSITION" and e["disposition"]["reason"] == "head_moved_again"
    assert control(calc)["queue"]["lease"] is None
    assert control(calc)["invocations"][custodian]["status"] == "completed"
    assert_control_invariants(calc)
    out = calc.lead("integrate", "requeue", wid, "--reason", "the outside commits are done")
    assert out["to"] == "QUEUED" and entry(calc, wid)[1]["seq"] == before["seq"]
    assert entry(calc, wid)[1]["disposition"] is None
    assert_control_invariants(calc)
    prepared = calc.lead("integrate", "prepare", wid)
    assert prepared["queue"]["custodian"] != custodian and entry(calc, wid)[1]["rebuilds_used"] == 0
    validate_and_publish(calc, wid)
    assert_control_invariants(calc)


def test_a_rebuild_that_conflicts_waits_for_the_lead_and_is_never_resolved(calc, tmp_path):
    wid, _ = to_commit_ready(calc, tmp_path)
    prepare_and_validate(calc, wid)
    # The Ticket changes this file too.
    head = outside_commit(calc, "calc/core.py", "def add(a, b):\n    return b + a\n")
    err = refused(calc, "integrate", "publish", wid)
    assert err["code"] == "STALE_CANDIDATE" and err["details"]["why"] == "conflict"
    assert all(name in err["message"] for name in (head[:12], "outside: calc/core.py", "paths (1): “calc/core.py”"))
    _, e = entry(calc, wid)
    assert e["state"] == "AWAITING_DISPOSITION" and e["disposition"]["reason"] == "conflict"
    assert control(calc)["work"][wid]["integration"]["status"] == "conflict"
    assert control(calc)["queue"]["lease"] is None
    assert_control_invariants(calc)


def test_a_publish_interrupted_before_its_cas_is_rebuilt_by_reconcile_when_the_head_moved(calc, tmp_path):
    """The head moves between the publishing record and the CAS: nothing was published, so reconcile answers with the
    one automatic rebuild under the still-live lease."""
    wid, _ = to_commit_ready(calc, tmp_path)
    old = prepare_and_validate(calc, wid)
    res = run(calc, "integrate", "publish", wid, env={"AEW_FAULT": "integrate.after_publishing_record"})
    assert res.returncode == 86
    head = outside_commit(calc)
    out = run(calc, "integrate", "reconcile", wid)
    assert out.json["rebuilt"] is True and out.json["integration"]["base"] == head, out.stdout
    assert git("rev-parse", "HEAD", cwd=calc.root) == head  # never published
    assert git("branch", "--contains", old["candidate"], cwd=calc.root) == ""
    assert entry(calc, wid)[1]["rebuilds_used"] == 1
    assert_control_invariants(calc)
    validate_and_publish(calc, wid)
    assert_control_invariants(calc)


# ------------------------------------------------------------------------- inconclusive validation, no head-of-line

def test_an_inconclusive_integration_validation_releases_the_lease_for_the_next_entry(tmp_path):
    p = sample_project(tmp_path)
    first, second = tickets(p, tmp_path, 2)
    p.lead("integrate", "prepare", first)
    p.lead("verify", "ingest", first, "--evidence",
           verify(p, first, scope="integration", goal_result="inconclusive"))
    _, e = entry(p, first)
    assert e["state"] == "AWAITING_DISPOSITION" and e["disposition"]["reason"] == "validation_inconclusive"
    assert control(p)["queue"]["lease"] is None
    assert_control_invariants(p)
    integrate(p, second)  # nothing holds it up
    p.lead("integrate", "requeue", first, "--reason", "rerun the validation")
    integrate(p, first)
    assert_control_invariants(p)


# ---------------------------------------------------------------------------------------- the Lead's queue commands

def test_a_deferred_entry_holds_up_nobody_and_requeue_keeps_its_place(tmp_path):
    p = sample_project(tmp_path)
    first, second = tickets(p, tmp_path, 2)
    _, before = entry(p, first)
    out = p.lead("integrate", "defer", first, "--reason", "waiting for the release branch")
    assert (out["from"], out["to"]) == ("QUEUED", "DEFERRED")
    assert control(p)["work"][first]["state"] == "COMMIT_READY"  # scheduling, never eligibility
    assert_control_invariants(p)
    assert refused(p, "integrate", "prepare", first)["code"] == "ILLEGAL_TRANSITION"  # until requeued
    integrate(p, second)
    p.lead("integrate", "requeue", first, "--reason", "the release branch is cut")
    assert entry(p, first)[1]["seq"] == before["seq"]
    integrate(p, first)
    assert_control_invariants(p)


def test_deferring_a_leased_entry_gives_up_its_lease_and_retires_its_candidate(tmp_path):
    p = sample_project(tmp_path)
    first, second = tickets(p, tmp_path, 2)
    prepared = p.lead("integrate", "prepare", first)
    custodian = prepared["queue"]["custodian"]
    p.lead("integrate", "defer", first, "--reason", "let the next one through")
    state = control(p)
    assert state["queue"]["lease"] is None and state["invocations"][custodian]["status"] == "completed"
    assert state["work"][first]["integration"] is None
    assert "deferred by the Lead" in state["work"][first]["integration_history"][-1]["retired"]["reason"]
    assert_control_invariants(p)
    integrate(p, second)
    p.lead("integrate", "requeue", first, "--reason", "its turn again")
    integrate(p, first)
    assert_control_invariants(p)


def test_reorder_moves_an_entry_ahead_with_fresh_positions(tmp_path):
    p = sample_project(tmp_path)
    a, b, c = tickets(p, tmp_path, 3)
    out = p.lead("integrate", "reorder", c, "--first", "--reason", "it unblocks the others")
    assert out["order"] == [c, a, b]
    seqs = [entry(p, w)[1]["seq"] for w in (c, a, b)]
    assert seqs == sorted(seqs) and len(set(seqs)) == 3
    assert_control_invariants(p)
    assert refused(p, "integrate", "prepare", a)["code"] == "QUEUE_ORDER"
    integrate(p, c)
    p.lead("integrate", "reorder", b, "--before", a, "--reason", "smaller change first")
    assert refused(p, "integrate", "prepare", a)["code"] == "QUEUE_ORDER"
    integrate(p, b)
    integrate(p, a)
    assert_control_invariants(p)


def test_queue_commands_refuse_what_they_cannot_do(calc, tmp_path):
    wid, _ = to_commit_ready(calc, tmp_path)
    assert refused(calc, "integrate", "requeue", wid, "--reason", "x")["code"] == "ILLEGAL_TRANSITION"  # QUEUED
    calc.lead("integrate", "defer", wid, "--reason", "later")
    assert refused(calc, "integrate", "defer", wid, "--reason", "again")["code"] == "ILLEGAL_TRANSITION"
    assert refused(calc, "integrate", "reorder", wid, "--before", wid, "--reason", "x")["code"] == "ILLEGAL_TRANSITION"
    other = create_planned_ticket(calc, tmp_path, title="Not committed yet")
    assert refused(calc, "integrate", "defer", other, "--reason", "x")["code"] == "ILLEGAL_TRANSITION"
    assert calc.aew("integrate", "defer", wid,
                    env={"AEW_LEAD_TOKEN": calc.token}).returncode != 0  # --reason is required
    assert_control_invariants(calc)


# ------------------------------------------------------------------------------------------- the order under a publish
# confirmation, and what the lease refusals and the queue's hints name (ADR-0004, amendment 2026-12-06)


def hints(p) -> list[str]:
    """The engine's next actions for the project: each Ticket's hint, prefixed with its id."""
    return [str(x) for x in Engine.discover(p.root).status(usage=False, relay=False)["next_actions"]]


def prepare_here(p, wid):
    """`aew integrate prepare`, in this process, so the custody credential its grant mints reaches ``custody``."""
    return stage_engine(p).integrate_prepare(token=p.token, work_id=wid)


def _validated_and_behind(p, tmp_path, custody):  # noqa: F811
    """Checks mode: the first Ticket's candidate validated by its custodian, its entry VALIDATED with no lease; the
    second Ticket COMMIT_READY behind it."""
    checks_mode(p)
    first, second = tickets(p, tmp_path, 2)
    prepare_here(p, first)
    custodian = stage_lease(p)["custodian"]
    found, result = stage_engine(p).custody_step(custodian, custody[custodian])
    assert found == CO.ACTED and result["result"] == "pass", result
    assert entry(p, first)[1]["state"] == "VALIDATED" and stage_lease(p) is None
    return first, second


def _prepare_offer(p, wid):
    """The second Ticket's `ticket_prepare` as the projection offers it, read now: no cache is cleared."""
    found = projection.project(Engine.discover(p.root), CTX, wid)
    [action] = [a for a in found["actions"] if a["action"] == "ticket_prepare"]
    return action, found


def test_a_validated_entry_keeps_its_place_only_while_a_publish_confirmation_binds_its_candidate(
        tmp_path, contained, custody):  # noqa: F811
    p = sample_project(tmp_path)
    first, second = _validated_and_behind(p, tmp_path, custody)
    projection.clear_cache()
    action, _ = _prepare_offer(p, second)
    assert action["availability"] == "AVAILABLE", "no confirmation: a VALIDATED entry holds up nobody"
    confirm(p.root, "publish", first)
    # Read from the operator-local store at each ask: no commit and no cache clear stands between the two reads.
    action, found = _prepare_offer(p, second)
    assert action["availability"] == "BLOCKED" and "QUEUE_ORDER" in action["reason_codes"], action
    [blocker] = [b for b in found["blockers"] if b["code"] == "QUEUE_ORDER"]
    assert blocker["details"]["reason"] == "publish_confirmed" and blocker["details"]["ahead"] == first
    assert "prepare it first" not in blocker["message"]
    error = refused(p, "integrate", "prepare", second)
    assert error["code"] == "QUEUE_ORDER" and error["details"]["ahead"] == first, error
    # The second Ticket's hint is the refusal's own text, never the prepare it refuses.
    [hint] = [h for h in hints(p) if second in h and "integration queue" in h]
    assert error["message"] in hint and f"aew integrate prepare {second}" not in hint, hint
    # A stale confirmation (bound to another candidate) holds nothing.
    path = p.root / ".aew" / OD.REL
    held = json.loads(path.read_text(encoding="utf-8"))
    held["standing"][f"publish:{first}"]["binds"] = "0" * 40
    path.write_bytes(json.dumps(held).encode())
    action, _ = _prepare_offer(p, second)
    assert action["availability"] == "AVAILABLE", action
    assert_control_invariants(p)


@pytest.mark.parametrize("unpublishable", ["gates", "worktree"])
def test_a_confirmed_validated_entry_that_could_not_be_leased_afresh_holds_up_nobody(
        tmp_path, contained, custody, unpublishable):  # noqa: F811
    """The hold stands only while one call would publish the earlier entry: its regrant's own decision, the Ticket's
    gates and its candidate's worktree both. With either gone, the confirmation still binding, the later Ticket is
    prepared."""
    p = sample_project(tmp_path)
    first, second = _validated_and_behind(p, tmp_path, custody)
    confirm(p.root, "publish", first)
    if unpublishable == "gates":  # the gated snapshot no longer matches the workspace's
        e = stage_engine(p)
        with e.store.session() as s:
            s.state["work"][first]["commit_ready_snapshot"]["relevant_inputs_fingerprint"] = "drifted"
            s.commit(Transition(op="test.seed", actor={"kind": "test"}, summary="drift the gated snapshot"))
    else:  # the kept candidate's worktree is gone
        workspace = Path(load_control(p.root)["work"][first]["integration"]["workspace"])
        workspace.rename(workspace.with_name(workspace.name + "-moved"))
    projection.clear_cache()
    action, _ = _prepare_offer(p, second)
    assert action["availability"] == "AVAILABLE", action
    assert p.lead("integrate", "prepare", second)["ok"]


@pytest.mark.parametrize("route", ["publish", "defer", "requeue"])
def test_each_route_the_queue_order_refusal_names_runs_and_unblocks(tmp_path, contained, custody, route):  # noqa: F811
    p = sample_project(tmp_path)
    first, second = _validated_and_behind(p, tmp_path, custody)
    confirm(p.root, "publish", first)
    error = refused(p, "integrate", "prepare", second)
    commands = {c.split()[2]: c for c in SPAN.findall(error["message"]) if c.startswith("aew integrate ")}
    assert set(commands) == {"publish", "defer", "requeue"}, error["message"]
    res = run(p, *shlex.split(fill(commands[route]))[1:])
    assert res.returncode == 0, res.stdout + res.stderr
    if route == "requeue":  # the first entry is QUEUED again and runnable: it is prepared first, as FIFO says
        assert refused(p, "integrate", "prepare", second)["code"] == "QUEUE_ORDER"
        prepare_here(p, first)
        assert run(p, "integrate", "defer", first, "--reason", "set aside", "--prior-value", "LEASED").returncode == 0
    out = p.lead("integrate", "prepare", second)
    assert out["ok"], out
    assert_control_invariants(p)


def test_the_lease_held_text_is_true_for_a_prepared_holder_and_its_routes_run(tmp_path, contained, custody):  # noqa: F811
    """A prepared holder waits for its validation: the refusal and the queued Ticket's hint say so, name the read that
    shows the step, and once that validation is routed the waiting Ticket's prepare is taken."""
    p = sample_project(tmp_path)
    checks_mode(p)
    first, second = tickets(p, tmp_path, 2)
    prepare_here(p, first)
    error = refused(p, "integrate", "prepare", second)
    assert error["code"] == "LEASE_HELD" and "awaits its validation after integration" in error["message"], error
    assert "publishes, or leaves COMMIT_READY, first" not in error["message"]
    hint = Q.lease_wait(load_control(p.root), first)
    assert hint in error["message"]
    assert any(hint in h for h in hints(p)), "the hint says the same"
    [read] = [c for c in SPAN.findall(hint) if c.startswith("aew status")]
    assert run(p, *shlex.split(read)[1:]).returncode == 0
    custodian = stage_lease(p)["custodian"]
    assert stage_engine(p).custody_step(custodian, custody[custodian])[0] == CO.ACTED
    assert p.lead("integrate", "prepare", second)["ok"]


@pytest.mark.parametrize("route", ["publish", "defer"])
def test_the_lease_held_text_is_true_for_a_validated_holder_and_its_routes_run(tmp_path, route):
    """A holder whose candidate validated under the lease publishes next, or is deferred: the refusal and the queued
    Ticket's hint name both, and each command named frees the lease for the waiting Ticket."""
    p = sample_project(tmp_path)
    first, second = tickets(p, tmp_path, 2)
    prepare_and_validate(p, first)
    error = refused(p, "integrate", "prepare", second)
    assert error["code"] == "LEASE_HELD" and "publishes next" in error["message"], error
    hint = Q.lease_wait(load_control(p.root), first)
    assert hint in error["message"]
    assert any(hint in h for h in hints(p))
    commands = {c.split()[2]: c for c in SPAN.findall(hint) if c.startswith("aew integrate ")}
    assert set(commands) == {"publish", "defer"}, hint
    if route == "publish":  # publication is the operator's: their standing confirmation is what the command needs
        confirm(p.root, "publish", first)
    res = run(p, *shlex.split(fill(commands[route]))[1:])
    assert res.returncode == 0, res.stdout + res.stderr
    assert p.lead("integrate", "prepare", second)["ok"]


@pytest.mark.parametrize("state", ["AWAITING_DISPOSITION", "DEFERRED"])
def test_the_queue_hint_and_the_order_refusal_of_a_waiting_entry_name_routes_that_run(tmp_path, state):
    """An entry that waits for the Lead (an inconclusive validation, or deferred): the Ticket's hint and its prepare's
    refusal are the same text, which never names a prepare, and its requeue runs."""
    p = sample_project(tmp_path)
    [wid] = tickets(p, tmp_path, 1)
    if state == "DEFERRED":
        run(p, "integrate", "defer", wid, "--reason", "later", "--prior-value", "QUEUED")
    else:  # an inconclusive validation waits for the Lead (not a failed one: that one is ingested, never requeued)
        p.lead("integrate", "prepare", wid)
        p.lead("verify", "ingest", wid, "--evidence", verify(p, wid, scope="integration", goal_result="inconclusive"))
    qid, e = entry(p, wid)
    text = Q.disposal(wid, qid, e, failed=None)  # neither was routed on a failed integration verification
    assert "aew integrate prepare" not in text
    assert any(text in h for h in hints(p)), "the hint is the same text"
    error = refused(p, "integrate", "prepare", wid)
    assert text in error["message"], error
    [requeue] = [c for c in SPAN.findall(text) if "integrate requeue" in c]
    assert run(p, *shlex.split(fill(requeue))[1:]).returncode == 0
    assert entry(p, wid)[1]["state"] == "QUEUED"


# ------------------------------------------------------------------------------------------ a dependency on an upstream
# that cannot unblock it: named in the blocker, warned at draft and at plan accept, never refused


def _dependent(p, tmp_path, upstream):
    """A Ticket drafted on ``upstream``, its plan proposed and accepted: each command's result."""
    created = p.lead("work", "create", "ticket", "--title", "Use op0", "--class", "1", "--goal", "op0 is used",
                     "--contract", "changes stay within calc/", "--scope", "calc/core.py", "--depends-on", upstream)
    wid = created["id"]
    plan = tmp_path / f"{wid}-plan.md"
    plan.write_text("1. Use op0 in calc/core.py.\n", encoding="utf-8")
    p.lead("plan", "propose", "--assurance", "none", wid, "--file", str(plan), "--affected", "calc/core.py")
    accepted = p.lead("plan", "accept", wid, "--revision", "1")
    return wid, created, accepted


@pytest.mark.parametrize("stalled", ["DEFERRED", "VERIFICATION_FAILED"])
def test_a_dependency_on_an_upstream_that_cannot_unblock_is_warned_at_draft_and_accept(tmp_path, stalled):
    p = sample_project(tmp_path)
    [up] = tickets(p, tmp_path, 1) if stalled == "DEFERRED" else [None]
    if stalled == "DEFERRED":
        run(p, "integrate", "defer", up, "--reason", "later", "--prior-value", "QUEUED")
        words = "whose integration queue entry is DEFERRED"
    else:
        up, _ = to_verified_failed(p, tmp_path)
        words = "whose verification failed"
    wid, created, accepted = _dependent(p, tmp_path, up)
    assert created["ok"] and accepted["ok"], "a warning, never a refusal"
    assert any(words in w and up in w for w in created.get("warnings", [])), created
    assert any(words in w and up in w for w in accepted.get("warnings", [])), accepted
    blocked_by = control(p)["work"][wid]["blocked_by"]
    reason = "not_integrated (DEFERRED)" if stalled == "DEFERRED" else "not_done (VERIFICATION_FAILED)"
    assert blocked_by == [{"kind": "dependency", "id": up, "reason": reason}], blocked_by


def test_the_draft_stage_shows_the_warning_of_a_dependency_that_cannot_unblock(tmp_path):
    """`ticket_draft` carries its creation's warnings in its result, and the readable text shows each one."""
    p = sample_project(tmp_path)
    [up] = tickets(p, tmp_path, 1)
    run(p, "integrate", "defer", up, "--reason", "later", "--prior-value", "QUEUED")
    out = call(p, "ticket_draft", title="Use op0", risk_class=1, scope=["calc/core.py"],
               goal=["op0 is used"], depends_on=[up])
    assert out["ok"], out
    text = readable.render(out)
    assert any(line.startswith("warning:") and up in line and "DEFERRED" in line for line in text.splitlines()), text


def test_a_dependents_blocker_follows_its_upstreams_entry_through_a_requeue(tmp_path):
    p = sample_project(tmp_path)
    [up] = tickets(p, tmp_path, 1)
    run(p, "integrate", "defer", up, "--reason", "later", "--prior-value", "QUEUED")
    wid, _, _ = _dependent(p, tmp_path, up)
    assert control(p)["work"][wid]["blocked_by"][0]["reason"] == "not_integrated (DEFERRED)"
    assert run(p, "integrate", "requeue", up, "--reason", "back", "--prior-value", "DEFERRED").returncode == 0
    assert control(p)["work"][wid]["blocked_by"][0]["reason"] == "not_integrated (QUEUED)"
    assert_control_invariants(p)


def test_a_dependency_on_a_cancelled_upstream_is_warned(tmp_path):
    p = sample_project(tmp_path)
    up = create_planned_ticket(p, tmp_path, title="Dropped", scope=own_scope(0))
    assert run(p, "work", "transition", up, "--to", "CANCELLED", "--reason", "dropped").returncode == 0
    wid, created, accepted = _dependent(p, tmp_path, up)
    assert created["ok"] and accepted["ok"], "a warning, never a refusal"
    for result in (created, accepted):
        assert any(f"depends on {up}, which is CANCELLED" in w for w in result.get("warnings", [])), result


def test_a_dependency_on_an_upstream_that_can_still_unblock_is_not_warned(tmp_path):
    p = sample_project(tmp_path)
    [up] = tickets(p, tmp_path, 1)
    wid, created, accepted = _dependent(p, tmp_path, up)
    assert "warnings" not in created and "warnings" not in accepted, (created, accepted)
    assert control(p)["work"][wid]["blocked_by"] == [{"kind": "dependency", "id": up,
                                                      "reason": "not_integrated (QUEUED)"}]


def to_verified_failed(p, tmp_path):
    wid = create_planned_ticket(p, tmp_path, title="Add op0", scope=own_scope(0))
    impl = assign(p, wid)
    implement(impl, _own_change(0))
    p.lead("work", "transition", wid, "--to", "REVIEW_PENDING")
    p.lead("review", "ingest", wid, "--evidence", review(p, wid))
    p.lead("work", "transition", wid, "--to", "VERIFY_PENDING")
    p.lead("verify", "ingest", wid, "--evidence", verify(p, wid, goal_result="fail"))
    assert control(p)["work"][wid]["state"] == "VERIFICATION_FAILED"
    return wid, impl
