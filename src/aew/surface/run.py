"""The one runner of the typed Lead surface (typed-lead-surface-design-v0.2 §2, §3.3, §3.6; F15.1).

``run_tool`` is the only code that knows what a tool does: one engine call per built tool in F15.1. A transport
validates nothing of its own beyond framing and calls this; the same function serves the MCP server (through the
Lead broker) and ``aew lead tool``.

Every well-formed call returns a ``StageResult``, engine refusals included: the engine's own code and message, the
steps that committed, and a fresh ``ActionProjection``. A call that is not well formed (an unknown, designed or
concealed tool; arguments outside the tool's schema) raises :class:`~aew.surface.validate.AdapterInputError` before
anything runs. A defect that prevents a valid StageResult raises a typed DEFECT. A stage (several primitives over the
StageIntent journal, M4-E E3) runs in :mod:`aew.surface.stage`, which alone retries, and only under R5-1.

The Lead credential is a separate argument, never part of the context, and reaches only the engine call that needs
it. Results are scrubbed of credential-bearing keys and credential strings before they leave.

Inside a Lead session the broker passes two hooks for ``harness_wait`` (F15.1 plan §4.3): ``serial``, the section in
which every engine call runs, and ``cancelled``, why the session's authority has gone (or ``None``). The wait then
observes the runs in single serialized checks and blocks between them on the wake file alone, so a long wait never
holds the broker. Without hooks (an operator's own shell) the engine's own blocking wait is used.
"""

from __future__ import annotations

import contextlib
import copy
import json
import time
from collections.abc import Callable
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Any

from aew import errors
from aew.engine import outbox, stage_intents
from aew.engine.primitives import spec_for
from aew.harness import defects
from aew.harness.contract import redact
from aew.schemas import validate
from aew.surface import SURFACE, contract, stage
from aew.surface.availability import stage_availability
from aew.surface.classify import effective_class
from aew.surface.context import SurfaceContext
from aew.surface.errors import AdapterInputError
from aew.surface.projection import project
from aew.surface.scrubbing import scrub
from aew.surface.stage import STAGES, run_stage
from aew.surface.validate import check_call

DEFAULT_WAIT_S = contract.WAIT_MAX_S
OBSERVE_EVERY_S = 2.0  # a cooperative wait re-checks the runs at least this often, as the engine's own wait does
TICK_S = 0.025

Serial = Callable[[], AbstractContextManager[Any]]
RunCli = Callable[[list[str], str], dict[str, Any]]  # (argv, stdin) -> {"result", "json"}: the broker's run_cli


class Call:
    """One invocation, as a tool's runner sees it."""

    def __init__(self, engine: Any, ctx: SurfaceContext, arguments: dict[str, Any], token: str | None, *,
                 serial: Serial | None = None, cancelled: Callable[[], str | None] | None = None,
                 run_cli: RunCli | None = None, auto_run: dict[str, Any] | None = None,
                 started: float | None = None, told: list[dict[str, Any]] | None = None) -> None:
        self.engine, self.ctx, self.a, self._token = engine, ctx, arguments, token
        # The CLI transport's wait (the broker's): when its client started, and where the wait leaves what it returned
        # for the broker to record after the send, within the shell call's lifetime (lead_wait.receipt_deadline).
        self.started, self.told = started, told
        self.auto_run = auto_run  # the steering loop's attribution of a stage it runs (M4-E E7b), else None
        self.serial: Serial = serial or contextlib.nullcontext
        self.cancelled = cancelled
        self.run_cli = run_cli
        self.steps: list[dict[str, Any]] = []
        self.subject: str | None = None
        self.unsuccessful: dict[str, Any] | None = None  # a command that answered ``ok: false`` (the cli escape)
        # A stage's (aew.surface.stage): its intent and binding once opened, where it stopped, and why a stop it
        # could not record left the intent ACTIVE.
        self.intent: str | None = None
        self.running: str | None = None
        self.committed_unknown = False
        self.binding: dict[str, Any] | None = None
        self.stopped: dict[str, Any] | None = None
        self.left_active: errors.AEWError | None = None

    def token(self) -> str:
        return self._token or ""  # without one the engine refuses the mutation (its own check, its own code)

    def committed(self, primitive: str, out: dict[str, Any], summary: str, refs: list[str]) -> None:
        self.steps.append({"primitive": primitive, "operation_class": spec_for(primitive).operation_class,
                           "revision": out.get("revision"), "summary": summary, "refs": refs})


Runner = Callable[[Call], Any]


def _status(c: Call) -> Any:
    c.subject = c.a.get("work_id")
    return c.engine.status(c.a.get("work_id"))


def _resume(c: Call) -> Any:
    report = c.engine.resume(session=c.ctx.lead_session)
    # Unfinished stages, each with whether a continue would pass its rechecks now (M4-E E3c; §3.4 rule 8).
    return {**report, "stage_intents": stage.unfinished(c.engine)}


def _work_show(c: Call) -> Any:
    if c.a.get("explain"):
        return _explain(c)
    c.subject = c.a["work_id"]
    return c.engine.work_show(c.a["work_id"])


def _explain(c: Call) -> Any:
    c.subject = c.a.get("work_id")
    if "stage" in c.a:  # the stage's guards per step (M4-E E4): its arguments were checked by the adapter
        arguments = {**(c.a.get("arguments") or {})}
        if c.subject:
            arguments.setdefault("work_id", c.subject)
        c.subject = arguments.get("work_id")
        return {"ok": True, **stage_availability(c.engine, c.a["stage"], arguments)}
    return c.engine.dispatch_explain(c.a.get("work_id") or "", entrypoint=c.a.get("entrypoint"),
                                     role=c.a.get("role"), card=c.a.get("card"),
                                     scope=c.a.get("scope") or "ticket", invocation=c.a.get("invocation"))


def _harness_status(c: Call) -> Any:
    return c.engine.harness_status(c.a.get("invocation"))


def _harness_wait(c: Call) -> Any:
    """Outside a Lead session, the engine's own blocking wait for the time asked (``DEFAULT_WAIT_S`` unset). In one,
    the broker's cooperative wait, bounded by the cap on its route (``aew.harness.lead_wait``): unset or longer is the
    cap, decided once here, and a return at it is counted. The MCP transport, whose call timeout the Lead's projection
    sets, keeps its own bound where no wake posts.

    The CLI transport (``c.started`` set) is carried by a shell call: like a relayed wait it is given only the time
    left of the cap since its client started (``lead_wait.remaining``), and the engine records nothing on return:
    what it returned goes to ``c.told``, which the broker records after the send, while that call can still have it."""
    from aew.harness import lead_wait

    runs = list(c.a["runs"])
    target: str | list[str] = runs[0] if len(runs) == 1 else runs
    asked = c.a.get("timeout_s")
    timeout = float(asked or DEFAULT_WAIT_S)
    if c.cancelled is None:  # no broker to keep free: the engine's own blocking wait
        return c.engine.harness_wait(target, timeout=timeout, any_=len(runs) > 1, triggers=True, lead=True)
    bound = lead_wait.cap(c.engine, shell=c.ctx.ingress != "mcp")
    capped: dict[str, Any] = {}
    if bound is not None and c.started is not None:  # the CLI transport: the time left of its shell call's cap
        left = lead_wait.remaining(bound, c.started)
        if not asked or timeout >= left:
            lowered = float(asked) if asked and timeout > bound.seconds else None
            timeout, capped = left, {"cap": bound, "lowered_from": lowered}
    elif bound is not None and (not asked or timeout >= bound.seconds):
        lowered = float(asked) if asked and timeout > bound.seconds else None
        timeout, capped = bound.seconds, {"cap": bound, "lowered_from": lowered}
    deadline = time.monotonic() + timeout
    wake_root = Path(c.engine.aew_root)
    while True:
        with c.serial():  # one two-lane check (a timeout of 0 checks exactly once)
            why = c.cancelled()
            if why:
                raise errors.StaleAuthority(f"this Lead session no longer holds Lead authority: {why}")
            out = c.engine.harness_wait(target, timeout=0, any_=len(runs) > 1, triggers=True, lead=True, **capped,
                                        record_return=c.told is None,
                                        **({"message_after": {}} if contract.MESSAGING in c.ctx.switches else {}))
        if not out.get("timed_out") or time.monotonic() >= deadline:
            if c.told is not None:
                c.told.append(out)
            if capped and out.get("timed_out"):
                session = (c.ctx.lead_session or {}).get("session_id")
                lead_wait.count(Path(c.engine.aew_root), out, transport=c.ctx.ingress, session=session,
                                generation=c.ctx.generation)
            return out
        mark, since = outbox.wake_mark(wake_root), time.monotonic()  # block on the wake file alone: no engine state
        while time.monotonic() < min(deadline, since + OBSERVE_EVERY_S):
            time.sleep(TICK_S)
            if outbox.wake_mark(wake_root) != mark:
                break


def _cli(c: Call) -> Any:
    """The recovery escape: one `aew` command through the broker's own ``run_cli``, with every refusal it has. What
    it changed is the command's own answer; its revision is reported when the command states one.

    A command that answers ``ok: false`` (the direct CLI exits nonzero for it) did not do what was asked, though it
    may have committed something on the way (``integrate publish`` after the head moved commits one rebuild and asks
    for revalidation): its step stays recorded and the call stops there, never reported as a success (PR #93
    review)."""
    if c.run_cli is None:
        raise errors.UsageError("the cli escape needs the Lead broker or an operator's own credential")
    argv = list(c.a["argv"])
    reply = c.run_cli(argv, c.a.get("stdin") or "")
    output = reply.get("result")
    revision = output.get("revision") if isinstance(output, dict) else None
    words = next((argv[:i] for i, a in enumerate(argv) if a.startswith("-")), argv)[:3]  # the command, not values
    c.steps.append({"primitive": "aew " + " ".join(words),
                    "operation_class": spec_for("cli").operation_class,
                    "revision": revision if isinstance(revision, int) else None,
                    "summary": "a primitive command (recovery)", "refs": []})
    if isinstance(output, dict) and output.get("ok") is False:
        problems = output.get("problems")
        message = output.get("next") or ("; ".join(map(str, problems)) if isinstance(problems, list) else "")
        c.unsuccessful = {"code": "NOT_COMPLETED", "message": str(message or "the command answered ok: false"),
                          "details": {}}
    return {"argv": argv, "output": output}


def _checkpoint(c: Call) -> Any:
    out = c.engine.checkpoint(token=c.token(), note=c.a.get("note") or "",
                              next_action=c.a.get("next"))
    c.committed("checkpoint", out, f"checkpoint {out.get('checkpoint')}", [str(out.get("checkpoint"))])
    return out


def _report_write(c: Call) -> Any:
    out = c.engine.report_write(token=c.token(), title=c.a["title"], body=c.a["body"],
                                session_id=(c.ctx.lead_session or {}).get("session_id"))
    c.committed("report.write", out, f"{out['label']} {out['id']}", [out["id"]])
    return {**out, "next_action": out["show"]}


def _consult(c: Call) -> Any:
    """The Lead's consult (A-58 CL-R03): one commit creates it, accepts the plan AEW writes and dispatches the card
    with run 1, then the run's supervisor takes the credential, as every typed dispatch's does. Its step is recorded
    before the launch, so a launch that fails after the commit still reports what committed."""
    out = c.engine.consult_start(token=c.token(), card=c.a["card"], question=c.a["question"],
                                 paths=c.a.get("paths"), profile=c.a.get("profile"), launch=True)
    c.subject = out["work_id"]
    c.committed("consult.start", out, f"consult {out['work_id']} started: {out['invocation']} ({out['role_card']})",
                [out["work_id"], out["invocation"]])
    return c.engine.launch_dispatched(out)


def _consult_show(c: Call) -> Any:
    """A consult's answer, framed as data; a step only when the read committed (an ingest, a completion)."""
    c.subject = c.a["work_id"]
    out = c.engine.consult_show(token=c.token(), work_id=c.a["work_id"])
    if out.get("steps"):
        c.committed("consult.show", out, f"consult {out['work_id']}: " + " and ".join(out["steps"]),
                    [out["work_id"]])
    return out


def _steering(c: Call) -> Any:
    """The Lead's own steering (M4-E E2; A1 §1.2): lower its mode, or record a raise request. A request grants
    nothing; only the operator raises, at the operator endpoint. The tool offers no confirmation request (register
    E183): ``contract.STEERING_ARGUMENTS`` holds its actions, and a call is checked against them before it runs."""
    if c.a["action"] == "lower":
        out = c.engine.steering_lower(token=c.token(), mode=c.a["mode"],
                                      rationale=c.a.get("rationale") or "", prior_value=c.a.get("prior_value"))
        c.committed("steering", out, f"steering mode lowered to {out.get('mode')}", [str(out.get("record"))])
        return out
    out = c.engine.steering_request(token=c.token(), kind="raise",
                                    rationale=c.a["rationale"], mode=c.a.get("mode"))
    c.committed("steering", out, f"steering request {out.get('request')} recorded (grants nothing)",
                [str(out.get("request"))])
    return out


def _message_send(c: Call) -> Any:
    out = c.engine.message_record_lead(
        token=c.token(), to=c.a["to"], body=c.a["body"], kind=c.a.get("kind"),
        in_reply_to=c.a.get("in_reply_to"), refs=c.a.get("refs"), idempotency_id=c.a.get("idempotency_id"),
        when=c.a.get("when", "next-step"),
        channel=("lead_mcp" if c.ctx.ingress == "mcp" else "lead_broker" if c.ctx.lead_session is not None else "cli"))
    next_step = {"no_live_run": "This message can be carried when the invocation is next launched.",
                 "unsupported": "This adapter cannot deliver live. Relaunch to carry the message.",
                 "held": "The worker remains held. The message can arrive when the worker is resumed.",
                 "live_pending": "The supervisor will offer this message at a worker step boundary.",
                 "turn_end_pending": "The worker receives this at turn end and must submit again after receiving it."}
    return out | {"next": next_step[out["delivery"]]}


def _map(c: Call) -> Any:
    """A read of the codebase map (register F15.8, PR A2): the bridge row the read names, answered by
    ``aew.maps.query`` at the context ``aew map search`` reads at (``service.read_context``), by the tool's own route.
    A read writes no map state, so it never refreshes or selects a map."""
    from aew.maps import query, service

    row = contract.MAP_PREFIX + c.a["read"]
    ctx = service.read_context(c.engine, work=c.a.get("work_id"), recipient=query.TOOL_RECIPIENT,
                               arguments=query.NAMES, symbols=contract.map_symbol_profile(c.ctx.switches))
    return query.serve(ctx, row, {name: c.a.get(name, "") for name in contract.MAP_ALL_OPERATIONS[row]})


RUNNERS: dict[str, Runner] = {
    "status": _status, "resume": _resume, "work_show": _work_show,
    "harness_status": _harness_status, "harness_wait": _harness_wait, "checkpoint": _checkpoint,
    "report_write": _report_write, "steering": _steering, "resolve": stage.resolve_stage, "cli": _cli,
    "message_send": _message_send, "map": _map, "consult": _consult, "consult_show": _consult_show,
}


def boundary_of(exc: errors.AEWError) -> str:
    """Where an engine refusal stops a call (design §3.3's vocabulary)."""
    if isinstance(exc, errors.StaleRevision):
        return "stale_revision"
    if isinstance(exc, errors.StalePolicy):
        return "stale_policy"
    if isinstance(exc, errors.StaleAuthority):
        return "stale_authority"
    if isinstance(exc, errors.PermissionDenied):
        return "permission"
    if isinstance(exc, errors.NotFound):
        return "not_found"
    if isinstance(exc, errors.HarnessLaunchFailed):
        return "launch_failed"
    if isinstance(exc, errors.IllegalTransition | errors.UsageError | errors.ValidationFailed):
        return "refused"
    return "error"


def _error(exc: errors.AEWError) -> dict[str, Any]:
    return {"code": exc.code, "message": redact(exc.message), "details": scrub(dict(exc.details))}


def run_tool(engine: Any, ctx: SurfaceContext, name: Any, arguments: Any, *, token: str | None = None,
             serial: Serial | None = None, cancelled: Callable[[], str | None] | None = None,
             run_cli: RunCli | None = None, auto_run: dict[str, Any] | None = None,
             started: float | None = None, told: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Run one typed tool call and return its ``StageResult`` (or raise ``AdapterInputError`` before anything runs).

    ``serial`` and ``cancelled`` are the broker's hooks for a cooperative wait (module docstring); ``started`` and
    ``told`` its CLI transport's (:func:`_harness_wait`); ``run_cli`` runs the recovery escape's command with the
    broker's refusals. ``auto_run`` is the steering loop's attribution of the
    stage it runs (M4-E E7b): recorded on the intent, it changes nothing about the call."""
    op = "lead.tool"
    try:
        t = check_call(name, arguments, ctx.profile, ctx.switches)
        op = t.name
        return _run_tool(engine, ctx, t, arguments, token=token, serial=serial, cancelled=cancelled, run_cli=run_cli,
                         auto_run=auto_run, started=started, told=told)
    except (AdapterInputError, errors.Defect):
        raise
    except Exception as exc:
        raise defects.report(getattr(engine, "aew_root", None), exc, op=op, at=op, ingress=ctx.ingress,
                             committed=None, stage_intent=None, next_action=_RETRY_DEFECT) from exc


_RETRY_DEFECT = "Call it again. If it fails the same way, give the operator defect {defect}."


def _run_tool(engine: Any, ctx: SurfaceContext, t: contract.Tool, arguments: Any, *, token: str | None,
              serial: Serial | None, cancelled: Callable[[], str | None] | None,
              run_cli: RunCli | None, auto_run: dict[str, Any] | None = None, started: float | None = None,
              told: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    call = Call(engine, ctx, copy.deepcopy(arguments), token, serial=serial, cancelled=cancelled, run_cli=run_cli,
                auto_run=auto_run, started=started, told=told)
    try:
        # A query's runner and projection share gate contexts. Waits and stages observe changing state.
        with engine.gate_memo() if t.kind == contract.QUERY else contextlib.nullcontext():
            return _result(call, t)
    except AdapterInputError:
        raise
    except Exception as exc:
        raise _report_defect(call, t, exc, _RETRY_DEFECT) from exc


def _report_defect(call: Call, t: contract.Tool, exc: Exception, next_action: str) -> errors.Defect:
    return defects.report(
        getattr(call.engine, "aew_root", None), exc, op=t.name, at=call.running or t.name, ingress=call.ctx.ingress,
        committed=None if call.committed_unknown else len(call.steps), stage_intent=call.intent,
        next_action=next_action,
    )


def _runner_defect(call: Call, t: contract.Tool, exc: Exception) -> tuple[dict[str, Any], dict[str, Any]]:
    payload: dict[str, Any] = {}
    if call.intent:
        try:
            payload = stage._payload(call, call.intent, [])
        except Exception:  # the journal may be unreadable; the count is unknown
            call.committed_unknown = True
    if call.committed_unknown or payload.get("status") == stage_intents.ACTIVE:
        next_action = "Call `resume` to see what committed and the unfinished stage, then `resolve`."
    elif t.mutates:
        next_action = "Read `status` before retrying with current operation inputs. See completed_steps for commits."
    else:
        next_action = _RETRY_DEFECT
    defect = _report_defect(call, t, exc, next_action)
    payload["next_action"] = next_action.replace("{defect}", str(defect.details["defect"]))
    if "left_active" in payload:
        payload["left_active"] = {"code": defect.code, "message": defect.message}
    return payload, {"at": defect.details["at"], "boundary": "error", "error": _error(defect)}


def _result(call: Call, t: contract.Tool) -> dict[str, Any]:
    engine, ctx = call.engine, call.ctx
    payload: Any = None
    stopped: dict[str, Any] | None = None
    with call.serial():
        stale = _stale(engine, ctx)
    if stale is not None:
        # Nothing runs: the engine would refuse a mutation, and a read must not be presented as the lost Lead's view.
        stopped = {"at": t.name, "boundary": boundary_of(stale), "error": _error(stale)}
    else:
        try:
            payload = (run_stage(call, t, stage.plan_for(engine, t.name, call.a)) if t.name in STAGES
                       else RUNNERS[t.name](call))
        except errors.AEWError as refusal:
            at = call.steps[-1]["primitive"] if call.steps else t.name
            stopped = {"at": at, "boundary": boundary_of(refusal), "error": _error(refusal)}
        except AdapterInputError:
            raise
        except Exception as exc:
            payload, stopped = _runner_defect(call, t, exc)
        if stopped is None and call.stopped is not None:
            stopped = call.stopped
        if stopped is None and call.unsuccessful is not None:
            stopped = {"at": call.steps[-1]["primitive"], "boundary": "refused", "error": call.unsuccessful}
    with call.serial():
        projection = _projection(engine, ctx, call.subject if stopped is None else None)
    payload = _compact(t.name, payload, projection)
    payload, projection = _message_budget(payload, projection)
    # The whole result is scrubbed, not only the payload: the projection's hints and the engine's messages carry
    # authored text too (PR #88 review).
    result = scrub({
        "ok": stopped is None, "surface": SURFACE, "tool": t.name, "base_operation_class": t.base_class,
        "effective_operation_class": effective_class(t, call.a), "revision": projection["revision"],
        "generation": projection["generation"], "stage_intent_id": call.intent,
        "policy_binding": _binding(call.binding),
        "completed_steps": call.steps, "stopped": stopped,
        "result": payload if isinstance(payload, dict) else None, "projection": projection,
    })
    validate("surface", result, source=f"the {t.name} result")
    return result


# The project reports a typed `status` and `resume` return, without what the Lead reads elsewhere or cannot act on
# (E367; the audit of 2026-11-25, R1 to R3 and R5: `status` was 7,231 B a call against the shell's 3,520 B, and every
# result stays in the context until compaction). Each part kept whole is one the Lead acts on; the shell command named
# in ``FULL`` gives the whole report, as the operator reads it.
FULL = {"status": "`aew status --json`", "resume": "`aew resume --json`"}
# The parts cut to what the Lead acts on: the usage report's one line, and the history audit's breaches.
USAGE_KEPT, AUDIT_KEPT = ("line",), ("over_policy", "over_policy_detail")
# A card keeps its id, archetype and `use_when`, the Lead's staffing guidance. Only the cards the guide's staffing
# section names with their `use_when` (``guide.staffed_cards``) leave it out, since that section says it (#599, m1).
CARD_KEPT, STAFFED_KEPT = ("id", "extends", "use_when"), ("id", "extends")


def _compact(name: str, payload: Any, projection: dict[str, Any]) -> Any:
    """``payload`` as a typed ``name`` returns it: a project ``status`` or ``resume`` without its next actions where
    they are the projection's hints (byte for byte, as they are for the project: ``projection._guidance``), with the
    usage line, the history audit's breaches, the count of what stands between the project and Run (each problem's fix
    is for the operator's terminal) and each role card without its display name (and without the `use_when` the guide's
    staffing section gives); and where the whole report is. Any other result, and a unit's status, is unchanged."""
    if name not in FULL or not isinstance(payload, dict) or "project" not in payload:
        return payload
    out = dict(payload)
    if name == "resume" and "reports" in projection:
        out.pop("reports", None)  # the projection already carries the recent titles
    if "next_actions" in out and out["next_actions"] == projection.get("hints"):
        del out["next_actions"]
        if isinstance(out.get("order"), list):  # a resume's list of its parts names only the parts it holds (m2)
            out["order"] = [part for part in out["order"] if part != "next_actions"]
    if isinstance(out.get("usage"), dict):
        out["usage"] = {k: out["usage"][k] for k in USAGE_KEPT if k in out["usage"]}
    if isinstance(out.get("history_audit"), dict):
        out["history_audit"] = {k: out["history_audit"][k] for k in AUDIT_KEPT if k in out["history_audit"]}
    steering = out.get("steering")
    if isinstance(steering, dict) and isinstance(steering.get("run_problems"), list):
        out["steering"] = {**steering, "run_problems": len(steering["run_problems"])}
    if isinstance(out.get("role_catalog"), list):
        from aew.engine.guide import staffed_cards

        staffed = staffed_cards()
        out["role_catalog"] = [
            {k: card[k] for k in (STAFFED_KEPT if card.get("id") in staffed else CARD_KEPT) if k in card}
            if isinstance(card, dict) else card for card in out["role_catalog"]]
    out["full"] = FULL[name]
    return out


def _message_budget(payload: Any, projection: dict[str, Any]) -> tuple[Any, dict[str, Any]]:
    """Quote selected framed bodies once in projection.coordination; payload/wait fields contain ID references.
    Requested payload takes priority. Both the existing identity cap and a wire-byte budget apply before receipts;
    no cached object is mutated. Long-body omissions are recoverable just like count-cap omissions."""
    view = projection.get("coordination")
    if not isinstance(view, dict):
        return payload, projection
    payload_view = payload.get("coordination") if isinstance(payload, dict) else None
    requested = payload_view.get("awaiting_lead", []) if isinstance(payload_view, dict) else []
    selected: dict[str, Any] = {}
    size = 0
    for message in [*requested, *view["awaiting_lead"]]:
        if message["id"] in selected:
            continue
        cost = len(json.dumps(message, ensure_ascii=True, separators=(",", ":")).encode())
        if len(selected) >= contract.MESSAGE_BODY_CAP or size + cost > contract.MESSAGE_BODY_BYTES:
            break
        selected[message["id"]] = message
        size += cost
    projection = {**projection, "coordination": {**view, "awaiting_lead": list(selected.values()),
        "omitted": max(0, len(view["awaiting_lead"]) + view["omitted"] - len(selected))}}
    if (isinstance(payload_view, dict) and isinstance(payload, dict)
            and isinstance(payload_view.get("awaiting_lead"), list)):
        refs = [{"id": m["id"]} for m in requested if m["id"] in selected]
        payload = {**payload, "coordination": {**payload_view, "awaiting_lead": refs,
                    "omitted": payload_view["omitted"] + len(requested) - len(refs)}}
        if "messages" in payload:
            payload["messages"] = refs
    return payload, projection


def record_message_result(engine: Any, result: dict[str, Any], token: str | None) -> None:
    """Explicit typed ingress consumption, not an automatic steering-loop or bare engine read side effect.
    The successfully returned StageResult is the receipt boundary, not proof of model understanding. Verify full
    carried bodies before invoking the established durable writer; no failed result consumes its projection."""
    if not token or result.get("ok") is not True:
        return
    from aew.surface import readable

    if len(readable.render(result).encode()) > readable.cut_bytes():
        return  # the model's tool-output cut may remove the JSON line: never claim its bodies were carried
    if not any(isinstance(result.get(key), dict) and result[key].get("coordination", {}).get("awaiting_lead")
               for key in ("result", "projection")):
        return
    ids = engine.message_result_ids(result)
    if ids:
        engine.message_mark_shown(token=token, messages=ids)


def _binding(binding: dict[str, Any] | None) -> dict[str, Any] | None:
    """The digests a stage's intent bound (A3), as the result states them: bare hex."""
    if binding is None:
        return None
    return {k: (binding[k].removeprefix("sha256:") if isinstance(binding[k], str) else binding[k])
            for k in ("legality_digest", "operational_digest", "authorization_digest")}


def _stale(engine: Any, ctx: SurfaceContext) -> errors.AEWError | None:
    """Why the caller no longer acts for the current Lead, or ``None``: its session reports lost authority, or it
    acts for a generation that is no longer current."""
    session = ctx.lead_session
    if session is not None and not session.get("holds"):
        return errors.StaleAuthority("this Lead session no longer holds Lead authority: "
                                     f"{session.get('detail') or 'the seat moved on'}")
    current = int((engine.store.current().get("lead") or {}).get("generation") or 0)
    if ctx.generation is not None and ctx.generation != current:
        return errors.StaleAuthority(
            f"this surface acts for Lead generation {ctx.generation}, but the current generation is {current}",
            generation=ctx.generation, current=current)
    return None


def _projection(engine: Any, ctx: SurfaceContext, subject: str | None) -> dict[str, Any]:
    """The projection for the call's subject, or for the project when the subject cannot be projected (a refused
    call naming a unit that does not exist)."""
    if subject:
        try:
            return project(engine, ctx, subject)
        except errors.NotFound:
            pass
    return project(engine, ctx, None)
