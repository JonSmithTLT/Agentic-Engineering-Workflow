"""Work graph, plan, invocation, evidence and integration commands."""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any

from aew import priority_levels as LEVELS
from aew.cli import fields
from aew.cli.commands import (
    _add_json,
    _add_lead,
    _add_prior,
    _approval_terminal,
    _engine,
    _lead_token,
    _read_text_arg,
    add_token,
    operator_attribution,
)
from aew.errors import UsageError
from aew.harness import bridge
from aew.harness.contract import ENDED_WITHOUT_EVIDENCE
from aew.harness.delivery import DEFAULT_WHEN, WHEN_DELIVERY

# The one statement a role with neither a bridge nor a credential reads: its pack says nothing of the credential
# (`aew.knowledge.context`). It never sends a reader to copy one, a model least of all (operator, 2026-10-12).
NO_INVOCATION_AUTHORITY = (
    "invocation credential required: this process is not connected to an AEW harness run and holds no invocation "
    "credential, so it cannot act as an invocation. Do not look for or ask for a credential: stop and report this. To "
    "run this role, the Lead or the operator dispatches it with `--launch`, or starts one already dispatched with `aew "
    "harness launch` (see its `--help`); either connects `aew` for the run. Running a role by hand? See `aew whoami "
    "--help`.")
# Where that last sentence sends someone running a role by hand: how to present the credential, and where it came from.
CREDENTIAL_OPTION_HELP = ("the credential a dispatch without `--launch` wrote to your terminal "
                          "(or env AEW_INVOCATION_TOKEN)")


def _inv_token(args: argparse.Namespace) -> str:
    token = getattr(args, "invocation_token", None) or os.environ.get("AEW_INVOCATION_TOKEN")
    if not token:
        raise UsageError(NO_INVOCATION_AUTHORITY)
    return token


def _as_invocation(args: argparse.Namespace, op: str, bridge_args: dict[str, Any], direct: Any) -> Any:
    """Act as a bounded role: with an explicit credential, or, inside a harness run that supplied none,
    through the run's custody bridge (the supervisor holds the credential; ADR-0009)."""
    explicit = getattr(args, "invocation_token", None) or os.environ.get("AEW_INVOCATION_TOKEN")
    if not explicit and bridge.available():
        return bridge.call(op, bridge_args)
    return direct(_inv_token(args))


def _submit(a: argparse.Namespace) -> Any:
    text = bridge.read_submission(a.file)  # read once: `--file -` is a stream (M3 step 8)
    return _as_invocation(a, "submit", {"kind": a.kind, "text": text},
                          lambda token: _engine(a).submit(invocation_token=token, kind=a.kind, text=text))


def _dispose(a: argparse.Namespace) -> Any:
    """``aew work dispose``: the typed ``resolve`` tool's disposition, through the same runner and result (M4-E E5b;
    typed surface §5: one semantic implementation)."""
    from aew.surface import run
    from aew.surface.context import SurfaceContext
    from aew.surface.errors import AdapterInputError

    arguments = {"subject": a.subject, "choice": a.choice, "rationale": a.rationale,
                 **({"follow_up": a.follow_up} if a.follow_up else {})}
    engine = _engine(a)
    binding = a.approval_digest
    if _approval_terminal(a):
        shown = engine.disposition_approval(a.subject)
        print(f"Dispose of {a.subject}: {shown['subject']}\nShown SHA-256 {shown['digest']}",
              file=sys.stderr, flush=True)
        if binding is None:
            binding = shown["digest"]
    if binding is not None:
        arguments["approval_digest"] = binding
    try:
        return run.run_tool(engine, SurfaceContext.outside_session(), "resolve", arguments, token=_lead_token(a))
    except AdapterInputError as exc:
        err = UsageError(exc.message, **exc.details)
        err.code = exc.code  # the adapter's own code: an input error, never an engine refusal
        raise err from None


def _add_launch(q: argparse.ArgumentParser) -> None:
    q.add_argument("--launch", action="store_true",
                   help="start a harness run for the new invocation (ADR-0009); its credential goes to the run's "
                        "supervisor and is not printed")


def _dispatch(args: argparse.Namespace, op: str, **kwargs: Any) -> Any:
    engine = _engine(args)
    out = getattr(engine, op)(token=_lead_token(args), execution_profile=_execution(args), launch=args.launch, **kwargs)
    return engine.launch_dispatched(out) if args.launch else out


def _add_execution(q: argparse.ArgumentParser) -> None:
    """Lead override of the execution policy for the invocation this dispatch creates (ADR-0010)."""
    g = q.add_argument_group("execution (default: policy/execution.yaml routing)")
    g.add_argument("--profile", help="execution profile to pin (recorded as selected_by: lead)")
    g.add_argument("--model", metavar="PROVIDER/MODEL", help="pin this model instead of a profile")
    g.add_argument("--effort", help="reasoning-effort variant to pin")


def _execution(args: argparse.Namespace) -> dict[str, Any] | None:
    chosen = {k: getattr(args, k, None) for k in ("profile", "model", "effort")}
    return {k: v for k, v in chosen.items() if v is not None} or None


# `aew harness wait`'s exit status when the run it returns ended without its expected output (register U8): distinct
# from every error's (1-10, `aew.errors`), so a script or a Lead's shell sees it without parsing the result, which is
# printed as for any other ending. A timed-out wait, and every other ending, still exit 0.
WAIT_NO_EVIDENCE_EXIT = 20


def _harness_wait(a: argparse.Namespace) -> Any:
    """``aew harness wait``: in a Lead session, bounded by the cap on its route (``aew.harness.lead_wait``), and a
    return at the cap counted where this process writes; at the operator's terminal, unset is 600 s."""
    from aew import process_kind
    from aew.harness import lead_wait

    lead_wait.refuse_non_finite(a.timeout)
    if a.relayed_cap is not None or a.lowered_from is not None:  # the broker's own flags, for its relayed child only
        from aew.harness import lead_broker

        relayed_child = (bool(os.environ.get(process_kind.LEAD_CONTAINED_ENV))
                         and not os.environ.get(lead_broker.ENV_ENDPOINT)
                         and process_kind.kind() != process_kind.STORE_WRITER)
        if not relayed_child or a.relayed_cap is None:
            raise UsageError("--cap and --lowered-from are the Lead broker's, for the wait it relays (--cap with "
                             "--lowered-from): wait without them", reason="relayed_option")
    engine = _engine(a)
    if a.relayed_cap is not None:  # its broker decided the cap and gave it the time left: one decision, the broker's
        # Only in its relayed child, which writes nothing: never past the cap it names, nor that past MAX_WAIT_S or
        # past this route's own cap.
        bound, at_cap = lead_wait.parse_cap(a.relayed_cap), True
        route = lead_wait.cap(engine)
        if route is not None and route.seconds < bound.seconds:
            bound = route
        timeout, lowered = min(float(a.timeout or 0.0), bound.seconds), None
    else:
        bound = lead_wait.cap(engine) if lead_wait.in_lead_session() else None
        timeout, lowered = lead_wait.resolve(a.timeout, bound)
        at_cap = bound is not None and timeout >= bound.seconds
    result = engine.harness_wait(a.run if len(a.run) > 1 else a.run[0], timeout=timeout, any_=a.any_, triggers=True,
                                 cap=bound if at_cap else None,
                                 lowered_from=a.lowered_from if a.lowered_from is not None else lowered)
    if at_cap and process_kind.kind() == process_kind.STORE_WRITER:  # a relayed one: its broker counts it
        lead_wait.count(engine.aew_root, result, transport="shell")
    return result


def _wait_exit_status(result: Any) -> int:
    if isinstance(result, dict) and not result.get("timed_out") and result.get("status") == ENDED_WITHOUT_EVIDENCE:
        return WAIT_NO_EVIDENCE_EXIT
    return 0


def register(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser("work", help="Epic/Story/Ticket records and Lead transitions")
    wsub = p.add_subparsers(dest="work_cmd", required=True)

    q = wsub.add_parser("create", help="create a Ticket, Story or Epic (Lead)")
    q.add_argument("kind", choices=["ticket", "story", "epic"])
    q.add_argument("--title", required=True)
    q.add_argument("--class", dest="risk_class", type=int, required=True, choices=range(0, 5))
    q.add_argument("--parent", metavar="WORK-ID")
    q.add_argument("--depends-on", action="append", default=[], metavar="WORK-ID[:mutating|evidence]")
    q.add_argument("--non-mutating", action="store_true", help="Ticket changes no source (evidence only)")
    q.add_argument("--review-ref", metavar="REF",
                   help="with --non-mutating: the deliverable is a review of this local branch, tag or remote-tracking "
                        "ref (its full name is recorded now; its commit is pinned at each dispatch; AEW fetches "
                        "nothing)")
    q.add_argument("--scope", action="append", default=[], metavar="GLOB",
                   help="an allowed change path glob, no wider than the change needs: Tickets run at once only "
                        "when their scopes cannot name the same file; repeat --scope for each "
                        "(e.g. --scope 'src/calc/**' --scope 'tests/test_calc.py')")
    q.add_argument("--goal", action="append", default=[], help="goal-backwards acceptance criterion")
    q.add_argument("--contract", action="append", default=[], help="contract/conformance criterion")
    q.add_argument("--mandatory-gate", action="append", default=[],
                   help="Story/Epic: non-waivable gate for descendants")
    q.add_argument("--min-descendant-class", type=int, choices=range(0, 5))
    q.add_argument("--rationale")
    q.add_argument("--external-ref", action="append", default=[])
    q.add_argument("--body-file", action=fields.FileInput, help="Markdown objective/body (file or - for stdin)")
    q.add_argument("--card", help="role card that executes this Ticket (recorded in its role plan)")
    q.add_argument("--acceptance-check", action="append", default=[], metavar="CHECK",
                   help="a project check (policy/checks.yaml, or guardrails) that decides this Ticket's acceptance; "
                        "repeat for each")
    q.add_argument("--acceptance-input", action="append", default=[], metavar="GLOB",
                   help="a path the acceptance checks read (fixture, expected output, data); repeat for each")
    q.add_argument("--class0-assert", action="append", default=[], dest="class0_assert",
                   choices=["transformation_clear", "inputs_complete", "no_consequential_boundary"],
                   help="Class 0 only: a semantic assertion the engine cannot check (all three are needed for Class 0 "
                        "eligibility)")
    q.add_argument("--priority", choices=LEVELS.LEVELS,
                   help="Ticket only: its place in the steering loop's order, set at creation only (here or "
                        f"`ticket_draft`; default {LEVELS.DEFAULT}); a "
                        f"{' or '.join(lv for lv in LEVELS.LEVELS if lv != LEVELS.DEFAULT)} one needs "
                        "--priority-reason")
    q.add_argument("--priority-reason", help="why this priority: `status` shows it beside the level")
    _add_lead(q)
    q.set_defaults(handler=lambda a: _engine(a).work_create(
        token=_lead_token(a), kind=a.kind, title=a.title, risk_class=a.risk_class,
        mutating=not a.non_mutating, parent=a.parent, depends_on=a.depends_on, scope_paths=a.scope,
        goal_backwards=a.goal, contract=a.contract, mandatory_gates=a.mandatory_gate,
        min_descendant_class=a.min_descendant_class, rationale=a.rationale, external_refs=a.external_ref,
        body=_read_text_arg(a.body_file), card=a.card, acceptance_checks=a.acceptance_check,
        acceptance_inputs=a.acceptance_input, class0_assertions=a.class0_assert,
        priority=a.priority, priority_reason=a.priority_reason, review_ref=a.review_ref))

    q = wsub.add_parser("show")
    q.add_argument("work_id")
    q.set_defaults(handler=lambda a: _engine(a).work_show(a.work_id))

    q = wsub.add_parser("list")
    q.add_argument("--state")
    q.set_defaults(handler=lambda a: _engine(a).work_list(state_filter=a.state))

    q = wsub.add_parser("ready", help="Tickets ready for assignment")
    q.set_defaults(handler=lambda a: _engine(a).work_list(state_filter="READY"))

    q = wsub.add_parser("assign", help="READY -> ASSIGNED: workspace + implementer invocation (Lead)")
    q.add_argument("work_id")
    _add_execution(q)
    _add_launch(q)
    _add_lead(q)
    q.set_defaults(handler=lambda a: _dispatch(a, "work_assign", work_id=a.work_id))

    q = wsub.add_parser("roles", help="show a Ticket's stored and effective role plan")
    q.add_argument("work_id")
    q.set_defaults(handler=lambda a: _engine(a).work_roles(a.work_id))

    q = wsub.add_parser("staff", help="select role cards for a Ticket's execute/review/verify slots (Lead)")
    q.add_argument("work_id")
    q.add_argument("--execute", action="append", default=[], metavar="CARD")
    q.add_argument("--review", action="append", default=[], metavar="CARD")
    q.add_argument("--verify", action="append", default=[], metavar="CARD")
    q.add_argument("--forbid", action="append", default=[], metavar="CARD")
    q.add_argument("--remove", action="append", default=[], metavar="SLOT=CARD")
    q.add_argument("--by", choices=["lead", "operator"], default="lead",
                   help="who made the selection; operator: the operator confirms it at their own terminal "
                        "(a code typed back), and a Lead session is refused it")
    q.add_argument("--pin", action="store_true", help="pin the selection (Lead may replace only with --reason)")
    q.add_argument("--reason")
    _add_prior(q, "stored role-plan digest")
    q.set_defaults(handler=lambda a: _bound_prior(a, "work_staff",
        work_id=a.work_id, execute=a.execute, review=a.review,
        verify=a.verify, forbid=a.forbid, remove=a.remove, selected_by=a.by, pin=a.pin, reason=a.reason,
        authorization=operator_attribution(a.by, f"RECORD as YOUR selection: {_staffing(a)}")))

    q = wsub.add_parser("transition", help="Lead transition (guards and reasons enforced)")
    q.add_argument("work_id")
    q.add_argument("--to", required=True)
    q.add_argument("--reason")
    _add_prior(q, "from-state")
    q.set_defaults(handler=lambda a: _bound_prior(a, "work_transition",
        work_id=a.work_id, to=a.to, reason=a.reason))

    # ---- M2: non-mutating Tickets (ADR-0008) and the Story/Epic lifecycle (ADR-0007)
    q = wsub.add_parser("dispatch", help="READY -> ASSIGNED for a non-mutating Ticket: executor + observation (Lead)")
    q.add_argument("work_id")
    q.add_argument("--card", help="investigator/researcher/planner card (default: the staffed or default card)")
    _add_execution(q)
    _add_launch(q)
    _add_lead(q)
    q.set_defaults(handler=lambda a: _dispatch(a, "work_dispatch", work_id=a.work_id, card=a.card))
    q = wsub.add_parser("redispatch", help="supersede a non-mutating Ticket's attempt and start the next (Lead)")
    q.add_argument("work_id")
    q.add_argument("--reason", required=True)
    q.add_argument("--card")
    _add_execution(q)
    _add_launch(q)
    _add_lead(q)
    q.set_defaults(handler=lambda a: _dispatch(a, "work_redispatch", work_id=a.work_id, reason=a.reason,
                                               card=a.card))
    q = wsub.add_parser("accept", help="accept a non-mutating Ticket's record: -> DONE (Lead)")
    q.add_argument("work_id")
    q.add_argument("--reason")
    _add_approval(q)
    q.set_defaults(handler=lambda a: _approved(a, "work.accept", "work_accept",
                                               reason=a.reason))
    q = wsub.add_parser("close", help="close a Story/Epic after its children and its own gates (Lead)")
    q.add_argument("work_id")
    q.add_argument("--reason")
    _add_approval(q)
    q.set_defaults(handler=lambda a: _approved(a, "work.close", "work_close",
                                               reason=a.reason))
    q = wsub.add_parser("cancel", help="cancel a Story/Epic and its open descendants (Lead)")
    q.add_argument("work_id")
    q.add_argument("--reason", required=True)
    _add_approval(q)
    q.set_defaults(handler=lambda a: _approved(a, "work.cancel", "work_cancel",
                                               reason=a.reason))
    q = wsub.add_parser("move", help="move a unit under another parent (or none); recorded decision (Lead)")
    q.add_argument("work_id")
    q.add_argument("--parent", required=True, metavar="WORK-ID", help="new parent id, or `none`")
    q.add_argument("--reason", required=True)
    _add_prior(q, "parent ID or none")
    q.set_defaults(handler=lambda a: _bound_prior(a, "work_move",
        work_id=a.work_id,
        parent=None if a.parent.lower() == "none" else a.parent, reason=a.reason))
    q = wsub.add_parser("promote", help="promote a Ticket to a Story (or to an Epic), preserving identity (Lead)")
    q.add_argument("work_id")
    q.add_argument("--to", required=True, choices=["story", "epic"])
    q.add_argument("--title", required=True)
    q.add_argument("--reason", required=True)
    q.add_argument("--class", dest="risk_class", type=int, choices=range(0, 5))
    _add_prior(q, "kind:parent (for example ticket:S-0001 or ticket:none)")
    q.set_defaults(handler=_promote)
    q = wsub.add_parser("reclassify", help="raise a unit's risk class; recorded decision (Lead)")
    q.add_argument("work_id")
    q.add_argument("--class", dest="risk_class", type=int, required=True, choices=range(0, 5))
    q.add_argument("--reason", required=True)
    _add_lead(q)
    q.set_defaults(handler=lambda a: _engine(a).work_reclassify(
        token=_lead_token(a), work_id=a.work_id, risk_class=a.risk_class, reason=a.reason))
    q = wsub.add_parser("depend", help="add/remove dependency edges; recorded decision (Lead)")
    q.add_argument("work_id")
    q.add_argument("--add", action="append", default=[], metavar="WORK-ID[:mutating|evidence]")
    q.add_argument("--remove", action="append", default=[], metavar="WORK-ID")
    q.add_argument("--reason", required=True)
    _add_lead(q)
    q.set_defaults(handler=lambda a: _engine(a).work_depend(
        token=_lead_token(a), work_id=a.work_id, add=a.add, remove=a.remove,
        reason=a.reason))
    q = wsub.add_parser("acknowledge-input", help="accept a stale source-bound input for the current commit (Lead)")
    q.add_argument("work_id")
    q.add_argument("--input", dest="evidence", required=True, help="the consumed record's evidence id")
    q.add_argument("--from", dest="source", required=True, metavar="WORK-ID", help="the Ticket that produced it")
    q.add_argument("--reason", required=True, help="what was rechecked against the current source")
    _add_approval(q)
    q.set_defaults(handler=lambda a: _approved(a, "input.acknowledge", "work_acknowledge_input",
                                               evidence_id=a.evidence, source=a.source, reason=a.reason))
    q = wsub.add_parser("tree", help="the Epic -> Story -> Ticket tree with derived parent state")
    q.add_argument("work_id", nargs="?")
    q.set_defaults(handler=lambda a: _engine(a).work_tree(a.work_id))

    q = wsub.add_parser("reconcile", help="reconcile an INTERRUPTED Ticket after inspection (Lead)")
    q.add_argument("work_id")
    q.add_argument("--to", required=True)
    q.add_argument("--reason", required=True)
    _add_lead(q)
    q.set_defaults(handler=lambda a: _engine(a).work_reconcile(
        token=_lead_token(a), work_id=a.work_id, to=a.to, reason=a.reason))

    q = wsub.add_parser("dispose", help="dispose of a finding or claim policy marks requires_disposition, or of an "
                                        "anomaly (Lead; the typed `resolve` tool's CLI form)")
    q.add_argument("subject",
                   help="a finding <evidence>#<finding>, a claim <evidence>#claim-<n>, or an anomaly ANM-<n>")
    q.add_argument("--choice", required=True, choices=["accept_risk", "follow_up", "not_applicable"])
    q.add_argument("--follow-up", dest="follow_up", metavar="WORK-ID",
                   help="with --choice follow_up: the Ticket that follows it up")
    q.add_argument("--rationale", required=True, help="why (recorded with the disposition)")
    _add_approval(q)
    q.set_defaults(handler=_dispose)

    p = sub.add_parser("dispatch", help="the dispatch predicate (M4-A): what a dispatch would be decided now")
    dsub = p.add_subparsers(dest="dispatch_cmd", required=True)
    q = dsub.add_parser("explain", help="the DispatchDecision a dispatch of this unit would get now (read-only)")
    q.add_argument("work_id", nargs="?")
    q.add_argument("--entrypoint", help="a dispatch entrypoint (default: the unit's next dispatch)")
    q.add_argument("--role", choices=["implementer", "reviewer", "verifier"])
    q.add_argument("--card")
    q.add_argument("--scope", choices=["ticket", "integration"], default="ticket")
    q.add_argument("--invocation", help="explain a harness launch of this invocation instead")
    _add_json(q)
    q.set_defaults(handler=lambda a: _engine(a).dispatch_explain(
        a.work_id, entrypoint=a.entrypoint, role=a.role, card=a.card, scope=a.scope, invocation=a.invocation))

    p = sub.add_parser("role", help="role archetypes and the role-card catalog (deck)")
    rsub = p.add_subparsers(dest="role_cmd", required=True)
    q = rsub.add_parser("list", help="built-in and project role cards")
    q.set_defaults(handler=lambda a: _engine(a).role_list())
    q = rsub.add_parser("show")
    q.add_argument("card")
    q.set_defaults(handler=lambda a: _engine(a).role_show(a.card))
    q = rsub.add_parser("validate", help="validate the project catalog, or one card file")
    q.add_argument("--file")
    q.set_defaults(handler=lambda a: _engine(a).role_validate(a.file))

    def _add_assurance(q: argparse.ArgumentParser) -> None:
        g = q.add_argument_group(
            "assurance (required: the declared review and verification become required gates when the plan is "
            "accepted)")
        g.add_argument("--review", action="append", default=[], metavar="CARD",
                       help="a reviewer card the plan requires (repeatable; `default` = the default reviewer)")
        g.add_argument("--verify", action="append", default=[], metavar="CARD",
                       help="a verifier card the plan requires (repeatable; `default` = the default verifier)")
        g.add_argument("--assurance", choices=["none"],
                       help="`none`: the plan requires no review or verification beyond the unit's policy path")

    def _assurance(a: argparse.Namespace) -> dict[str, Any]:
        return {"review": a.review, "verify": a.verify, "no_assurance": a.assurance == "none"}

    p = sub.add_parser("plan", help="plan revisions (immutable once accepted)")
    psub = p.add_subparsers(dest="plan_cmd", required=True)
    q = psub.add_parser("propose")
    q.add_argument("work_id")
    q.add_argument("--file", required=True, action=fields.FileInput, help="plan body (Markdown; file or - for stdin)")
    q.add_argument("--reason")
    q.add_argument("--affected", action="append", default=[], metavar="PATH")
    _add_assurance(q)
    _add_lead(q)
    q.set_defaults(handler=lambda a: _engine(a).plan_propose(
        token=_lead_token(a), work_id=a.work_id, body=_read_text_arg(a.file),
        reason=a.reason, affected_paths=a.affected, **_assurance(a)))
    q = psub.add_parser("lint", help="deterministic plan lint of a Ticket's accepted (or named) plan, or of a Story's "
                                     "or Epic's decomposition (read-only)")
    q.add_argument("work_id")
    q.add_argument("--revision", type=int)
    _add_json(q)
    q.set_defaults(handler=lambda a: _engine(a).plan_lint(a.work_id, revision=a.revision))
    q = psub.add_parser("accept")
    q.add_argument("work_id")
    q.add_argument("--revision", type=int, required=True)
    _add_approval(q)
    q.set_defaults(handler=_plan_accept)
    q = psub.add_parser("adopt", help="propose a plan revision from an accepted Planner plan_proposal (Lead)")
    q.add_argument("work_id", help="the unit whose plan it becomes")
    q.add_argument("--evidence", required=True)
    q.add_argument("--from", dest="source", required=True, metavar="WORK-ID",
                   help="the DONE planning Ticket that produced it")
    q.add_argument("--reason")
    _add_assurance(q)
    _add_lead(q)
    q.set_defaults(handler=lambda a: _engine(a).plan_adopt(
        token=_lead_token(a), work_id=a.work_id, evidence_id=a.evidence,
        source=a.source, reason=a.reason, **_assurance(a)))
    q = psub.add_parser("assess", help="dispatch an independent assessor of a unit's accepted plan revision (Lead; "
                                      "once a revision's assessment counts, it is not assessed again)")
    q.add_argument("work_id", help="the Ticket, Story or Epic whose accepted plan is assessed")
    q.add_argument("--card", help="an assessor card (default: plan_assessor)")
    _add_execution(q)
    _add_launch(q)
    _add_lead(q)
    q.set_defaults(handler=lambda a: _dispatch(a, "plan_assess", work_id=a.work_id, card=a.card))
    q = psub.add_parser("decide-assessment", help="settle a class dispute or dismiss a material finding (operator)")
    q.add_argument("work_id")
    q.add_argument("assessment")
    q.add_argument("--reason", required=True)
    choice = q.add_mutually_exclusive_group(required=True)
    choice.add_argument("--class", dest="risk_class", type=int, choices=range(1, 5))
    choice.add_argument("--dismiss", metavar="FINDING")
    q.set_defaults(handler=_decide_assessment)
    q = psub.add_parser("reconfirm", help="rebind an accepted plan after an ancestor's plan changed (Lead)")
    q.add_argument("work_id")
    q.add_argument("--reason", required=True)
    _add_approval(q)
    q.set_defaults(handler=lambda a: _approved(a, "plan.reconfirm", "plan_reconfirm",
                                               reason=a.reason))

    _register_later_steps(sub)
    _register_requirement_decisions(sub)


def _register_requirement_decisions(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser("requirements", help="review and decide the objective's recorded requirements")
    rsub = p.add_subparsers(dest="requirements_cmd", required=True)
    q = rsub.add_parser("show", help="show requirements, questions, and the Ticket's trace")
    q.add_argument("work_id")
    _add_json(q)
    q.set_defaults(handler=lambda a: _engine(a).requirements_show(a.work_id))
    q = rsub.add_parser("approve", help="approve this exact Class 2 requirements digest (operator)")
    q.add_argument("objective")
    q.add_argument("digest")
    _add_json(q)
    q.set_defaults(handler=_requirements_approve)
    q = rsub.add_parser("answer", help="answer a recorded requirements question (operator)")
    q.add_argument("objective")
    q.add_argument("digest")
    q.add_argument("question")
    q.add_argument("--answer-file", required=True, action=fields.FileInput)
    _add_json(q)
    q.set_defaults(handler=_requirements_answer)


def _requirements_approve(a: argparse.Namespace) -> Any:
    engine = _engine(a)
    current = engine.requirements_show(a.objective)
    draft = current["draft"]
    if draft is None or draft["digest"] != a.digest:
        raise UsageError(f"{a.objective} has no current requirements baseline with that digest")
    text = "\n".join(f"{item['id']} {item['text']}" for item in current["requirements"])
    authorization = operator_attribution("operator", f"Approve {a.objective} requirements {a.digest}\n{text}")
    return engine.requirements_approve(objective=a.objective, digest=a.digest, authorization=authorization)


def _requirements_answer(a: argparse.Namespace) -> Any:
    answer = _read_text_arg(a.answer_file)
    authorization = operator_attribution("operator", f"Answer {a.objective} {a.question} for {a.digest}\n{answer}")
    return _engine(a).requirements_answer(objective=a.objective, digest=a.digest, question_id=a.question,
                                          answer=answer, authorization=authorization)


def _register_later_steps(sub: argparse._SubParsersAction) -> Any:
    p = sub.add_parser("invoke", help="bounded role invocations (Lead dispatches; roles never self-assign)")
    isub = p.add_subparsers(dest="invoke_cmd", required=True)
    q = isub.add_parser("create", help="dispatch a role card (explicit, from the role plan, or the default)")
    q.add_argument("work_id")
    q.add_argument("--card", help="role card id (see `aew role list`)")
    q.add_argument("--role", choices=["implementer", "reviewer", "verifier"],
                   help="archetype; picks its default card when --card is omitted")
    q.add_argument("--scope", choices=["ticket", "integration"], default="ticket")
    _add_execution(q)
    _add_launch(q)
    _add_lead(q)
    q.set_defaults(handler=lambda a: _dispatch(a, "invoke_create", work_id=a.work_id, role=a.role, card=a.card,
                                               scope=a.scope))
    q = isub.add_parser("cancel")
    q.add_argument("invocation")
    q.add_argument("--reason", required=True)
    _add_lead(q)
    q.set_defaults(handler=lambda a: _engine(a).invoke_cancel(
        token=_lead_token(a), invocation=a.invocation, reason=a.reason))
    q = isub.add_parser("show")
    q.add_argument("invocation")
    q.set_defaults(handler=lambda a: _engine(a).invoke_show(a.invocation))

    p = sub.add_parser("context", help="bounded context packs / launch contracts")
    xsub = p.add_subparsers(dest="context_cmd", required=True)
    q = xsub.add_parser("pack", help="(re)generate an invocation's pack from durable state")
    q.add_argument("invocation")
    q.set_defaults(handler=lambda a: _engine(a).context_pack(a.invocation))
    q = xsub.add_parser("show", help="print an invocation's pack; in a run, only the run's own")
    q.add_argument("invocation")
    q.add_argument("--section", help="print only the sections whose `##` heading starts with this text")
    q.set_defaults(handler=lambda a: _engine(a).context_show(a.invocation, section=a.section))

    p = sub.add_parser("check", help="run a project-defined check as a bounded role")
    csub = p.add_subparsers(dest="check_cmd", required=True)
    q = csub.add_parser("run")
    q.add_argument("check_id", help="a check from policy/checks.yaml, or the built-in `guardrails`")
    q.add_argument("--invocation-token", help=CREDENTIAL_OPTION_HELP)
    q.set_defaults(handler=lambda a: _as_invocation(
        a, "check.run", {"check_id": a.check_id},
        lambda token: _engine(a).check_run(invocation_token=token, check_id=a.check_id)))

    q = sub.add_parser("submit", help="submit role evidence (implementation report, review, verification)")
    q.add_argument("--kind", required=True, choices=["implementation_report", "review", "verification",
                                                     "discovery_record", "research_record", "plan_proposal",
                                                     "plan_assessment", "ref_review"])
    q.add_argument("--file", required=True, help="Markdown with YAML frontmatter (file or - for stdin)")
    q.add_argument("--invocation-token", help=CREDENTIAL_OPTION_HELP)
    q.set_defaults(handler=_submit)

    q = sub.add_parser("whoami", help="the invocation this credential or harness run acts as (bounded role)")
    q.add_argument("--invocation-token", help=CREDENTIAL_OPTION_HELP)
    q.set_defaults(handler=lambda a: _as_invocation(
        a, "whoami", {}, lambda token: _engine(a).invocation_whoami(invocation_token=token)))

    p = sub.add_parser("harness", help="harness runs of invocations (ADR-0009)")
    hsub = p.add_subparsers(dest="harness_cmd", required=True)
    q = hsub.add_parser("launch", help="start a harness run for an active invocation; rotates its credential (Lead)")
    q.add_argument("invocation")
    q.add_argument("--replace", action="store_true",
                   help="relaunch even if the latest run may still be running (it loses its authority now)")
    _add_prior(q, "run ID or none")
    q.set_defaults(handler=lambda a: _bound_prior(a, "harness_launch",
        invocation=a.invocation, replace=a.replace))
    q = hsub.add_parser("status", help="runs, their local status and whether they still hold authority")
    q.add_argument("invocation", nargs="?")
    q.set_defaults(handler=lambda a: _engine(a).harness_status(a.invocation))
    q = hsub.add_parser("wait", help="wait until a run stops running or needs the Lead (a test that broke, a file "
                                     "outside its scope, a worker that stopped: `why` says which); with --any, until "
                                     "the first of several does",
                        epilog=f"Exit status: {WAIT_NO_EVIDENCE_EXIT} when the run it returns ended without its "
                               "expected output (status ended_without_evidence; the result then starts with a "
                               "headline); otherwise 0, also when the wait timed out (see timed_out). The result is "
                               "printed either way.")
    q.add_argument("run", nargs="+")
    q.add_argument("--any", dest="any_", action="store_true",
                   help="wait on several runs and return the first to end, with its next action; a run whose "
                        "invocation is no longer active counts as ended, though its record may still say running")
    from aew.harness.lead_wait import OPERATOR_WAIT_S
    from aew.harness.wait_binding import MAX_WAIT_S
    from aew.policy.execution import wake_route_wait_s

    q.add_argument("--timeout", type=float, default=None,
                   help=f"seconds; in a Lead session, unset or longer is the cap (lead.wake_route_wait_s, default "
                        f"{wake_route_wait_s(None)}, where wakes post, else {MAX_WAIT_S}); at the operator's own "
                        f"terminal, unset is {OPERATOR_WAIT_S:.0f}")
    # Set by the Lead broker on the wait it relays: the cap it decided (ROUTE:SECONDS), whose remainder --timeout is,
    # and the time asked for when it lowered it. Never offered, and refused on a relayed request (not relayed options).
    q.add_argument("--cap", dest="relayed_cap", default=None, help=argparse.SUPPRESS)
    q.add_argument("--lowered-from", dest="lowered_from", type=float, default=None, help=argparse.SUPPRESS)
    # The same wait as the Lead's typed tool (#358 review, finding 5): the contained Lead's shell relays this command.
    q.set_defaults(handler=_harness_wait, exit_status=_wait_exit_status)
    q = hsub.add_parser("stop", help="stop a run's harness; the invocation is unchanged (Lead)")
    q.add_argument("run")
    q.add_argument("--reason", required=True)
    add_token(q)
    q.set_defaults(handler=lambda a: _engine(a).harness_stop(token=_lead_token(a), run=a.run, reason=a.reason))
    # The timings and their help (F9-A plan v4 amendment 2 §1.4, §4; register E55). The text is static: it reads the
    # same whether messaging is on or off, so it is what M4-H's frozen treatment shows.
    q = hsub.add_parser(
        "send", help="deliver a message to a running agent: `next-step` (default) at its next step boundary, without "
                     "interrupting it; `turn-end` after its current turn (Lead)",
        description="Deliver a message to a running agent: `next-step` (default) at its next step boundary, without "
                    "interrupting it; `turn-end` after its current turn. `turn-end` is unavailable unless the project "
                    "has enabled coordination messaging, because it needs the F9 message store; while messaging is "
                    "off it is refused. Order: `next-step` messages arrive in the order they were sent, and so do "
                    "`turn-end` messages, one at each end of the agent's turn; a `next-step` message sent after a "
                    "`turn-end` one arrives first. A message is up to 1 MiB (4,000 characters when coordination "
                    "messaging is on). With messaging on, every send is recorded as a coordination message, and still "
                    "wakes a held session. A message of either timing recorded before submission must be accounted "
                    "for in a final report. A message recorded after submission leaves that report final and may "
                    "produce a Lead advisory.")
    q.add_argument("run")
    src = q.add_mutually_exclusive_group(required=True)
    src.add_argument("--text")
    src.add_argument("--file", action=fields.FileInput, help="message file, or - for stdin")
    q.add_argument("--when", choices=list(WHEN_DELIVERY), default=DEFAULT_WHEN,
                   help="when the agent receives it: next-step (the default) or turn-end")
    q.add_argument("--idempotency-id", help="a stable retry identity when coordination messaging is on")
    add_token(q)
    q.set_defaults(handler=lambda a: _engine(a).harness_send(
        token=_lead_token(a), run=a.run, text=a.text if a.text is not None else _read_text_arg(a.file), when=a.when,
        idempotency_id=a.idempotency_id))
    q = hsub.add_parser("interrupt", help="stop a run's current turn, keeping its session (Lead)")
    q.add_argument("run")
    add_token(q)
    q.set_defaults(handler=lambda a: _engine(a).harness_interrupt(token=_lead_token(a), run=a.run))
    q = hsub.add_parser("config", help="print the exact projection a harness receives (read-only)")
    q.add_argument("harness", help="a registered harness adapter, for example opencode")
    q.add_argument("invocation", nargs="?")
    q.add_argument("--lead", action="store_true", help="the Lead's TUI projection (`aew opencode`)")
    q.set_defaults(handler=lambda a: _engine(a).harness_config(a.harness, invocation=a.invocation, lead=a.lead))

    q = sub.add_parser("gate", help="gate evaluation against the current evaluated snapshot")
    gsub = q.add_subparsers(dest="gate_cmd", required=True)
    r = gsub.add_parser("show")
    r.add_argument("work_id")
    r.set_defaults(handler=lambda a: _engine(a).gate_show(a.work_id))
    r = gsub.add_parser("waive", help="policy-bounded waiver (Lead; decision recorded)")
    r.add_argument("work_id")
    r.add_argument("--gate")
    r.add_argument("--finding")
    r.add_argument("--reason", required=True)
    _add_approval(r)
    r.set_defaults(handler=lambda a: _approved(a, "waive", "waive",
                                               reason=a.reason, gate=a.gate, finding=a.finding))

    p = sub.add_parser("evidence", help="Lead: ingest a non-mutating Ticket's execute record")
    esub = p.add_subparsers(dest="evidence_cmd", required=True)
    q = esub.add_parser("ingest")
    q.add_argument("work_id")
    q.add_argument("--evidence", required=True)
    _add_lead(q)
    q.set_defaults(handler=lambda a: _engine(a).evidence_ingest(
        token=_lead_token(a), work_id=a.work_id, evidence_id=a.evidence))

    p = sub.add_parser("review", help="Lead: ingest a review report")
    rsub = p.add_subparsers(dest="review_cmd", required=True)
    q = rsub.add_parser("ingest")
    q.add_argument("work_id")
    q.add_argument("--evidence", required=True)
    _add_lead(q)
    q.set_defaults(handler=lambda a: _engine(a).review_ingest(
        token=_lead_token(a), work_id=a.work_id, evidence_id=a.evidence))

    p = sub.add_parser("verify", help="Lead: ingest verification; classify failures")
    vsub = p.add_subparsers(dest="verify_cmd", required=True)
    q = vsub.add_parser("ingest")
    q.add_argument("work_id")
    q.add_argument("--evidence", required=True)
    _add_lead(q)
    q.set_defaults(handler=lambda a: _engine(a).verify_ingest(
        token=_lead_token(a), work_id=a.work_id, evidence_id=a.evidence))
    q = vsub.add_parser("classify", help="Lead-owned verification-failure classification (WC §8)")
    q.add_argument("work_id")
    q.add_argument("--as", dest="classification", required=True,
                   choices=["LOCAL_IMPLEMENTATION_DEFECT", "PLAN_OR_DESIGN_DEFECT", "CONTRACT_VIOLATION",
                            "ENVIRONMENT_OR_EVIDENCE_BLOCKED"])
    q.add_argument("--reason", required=True)
    _add_approval(q)
    q.set_defaults(handler=lambda a: _approved(a, "verify.classify", "verify_classify",
                                               classification=a.classification, reason=a.reason))

    _register_integration(sub)


def _staffing(a: argparse.Namespace) -> str:
    """What `work staff` will record, for the operator's confirmation prompt."""
    parts = [f"{slot}={card}" for slot in ("execute", "review", "verify", "forbid") for card in getattr(a, slot)]
    parts += [f"remove {spec}" for spec in a.remove]
    return f"{a.work_id} " + (", ".join(parts) or "(no change)") + (" (pinned)" if a.pin else "")


def _decide_assessment(a: argparse.Namespace) -> Any:
    from aew import operator
    from aew.errors import PermissionDenied
    from aew.harness.event_spool import clean

    engine = _engine(a)
    shown = engine.plan_assessment_approval(a.work_id, a.assessment)
    risk = shown["assessment"].get("risk_class") or {}
    finding = clean(next((f["summary"] for f in shown["assessment"]["findings"] if f["id"] == a.dismiss), None))
    choice = f"class {a.risk_class}" if a.risk_class is not None else f"dismiss finding {a.dismiss}: {finding}"
    reply = operator.answer(f"Assessment {a.assessment} on {a.work_id} plan v{shown['plan_revision']['revision']}\n"
                            f"Current Class {shown['class']}, assessor minimum {risk.get('minimum')}\n"
                            f"{choice}\nApproval digest {shown['binding']}",
                            purpose="record the disposition of this exact assessment")
    if reply.authorization is None:
        raise PermissionDenied("the operator declined the disposition")
    return engine.plan_assessment_decide(work_id=a.work_id, assessment_id=a.assessment, reason=a.reason,
                                         authorization=reply.authorization, risk_class=a.risk_class,
                                         dismiss=a.dismiss, binding=shown["binding"])


def _add_approval(parser: argparse.ArgumentParser) -> None:
    _add_lead(parser)
    parser.add_argument("--approval-digest", help="the digest shown in the last result")


def _approved(a: argparse.Namespace, op: str, method: str, **kwargs: Any) -> Any:
    engine = _engine(a)
    token = _lead_token(a)
    binding = a.approval_digest
    if _approval_terminal(a) and (op != "waive" or (a.gate and not a.finding)):
        shown = engine.approval_subject(a.work_id, op, gate=getattr(a, "gate", None),
                                        evidence=getattr(a, "evidence", None), source=getattr(a, "source", None))
        if shown:
            if binding is None:
                binding = shown["digest"]
            print(f"{op} {a.work_id}: {shown['subject']}\nShown SHA-256 {shown['digest']}",
                  file=sys.stderr, flush=True)
    return getattr(engine, method)(token=token, work_id=a.work_id,
                                   binding=binding, **kwargs)


def _promote(a: argparse.Namespace) -> Any:
    engine = _engine(a)
    token = _lead_token(a)
    prior = a.prior_value
    if prior is None and _approval_terminal(a):
        prior = engine.prior_value("work_promote", a.work_id)
    return engine.work_promote(token=token, work_id=a.work_id, to=a.to,
                               title=a.title, reason=a.reason, risk_class=a.risk_class, prior_value=prior)


def _bound_prior(a: argparse.Namespace, method: str, **kwargs: Any) -> Any:
    engine = _engine(a)
    token = _lead_token(a)
    prior = a.prior_value
    if prior is None and _approval_terminal(a):
        prior = engine.prior_value(method, kwargs.get("work_id") or kwargs["invocation"])
    return getattr(engine, method)(token=token, prior_value=prior, **kwargs)


def _plan_accept(a: argparse.Namespace) -> Any:
    engine = _engine(a)
    token = _lead_token(a)
    unit = engine.status(a.work_id)["work_unit"]
    shown = next((plan for plan in unit.get("plans", []) if plan["revision"] == a.revision), None)
    binding = a.approval_digest
    if shown and _approval_terminal(a):
        if binding is None:
            binding = shown["sha256"]
        print(f"Accept plan {shown['path']} (SHA-256 {shown['sha256']})", file=sys.stderr, flush=True)
    return engine.plan_accept(token=token, work_id=a.work_id, revision=a.revision,
                              binding=binding)


def _breaker_reset(a: argparse.Namespace) -> Any:
    from aew import operator

    # The operator's own decision, typed back at the controlling terminal: never available to an agent shell.
    engine = _engine(a)
    token = _lead_token(a)
    shown = engine.integrate_breaker_status()
    binding = shown["approval_digest"]
    failures = "\n".join(f"  {row['run']} on {row['work']}: {row['code']} ({row['at']})" for row in shown["failures"])
    authorization = operator.authorize("RESET the validation circuit breaker: automatic infrastructure retries of "
                                       f"post-integration validation resume ({a.reason})\n"
                                       f"Failures (SHA-256 {binding}):\n{failures or '  none'}")
    return engine.integrate_breaker_reset(token=token, reason=a.reason,
                                          authorization=authorization, binding=binding)


def _custody(a: argparse.Namespace) -> Any:
    from aew.engine import custody_ops

    custody_ops.refuse_lead_session()  # S3: keyed on the environment; the real guard is custody_txn's admission
    credential = custody_ops.read_credential(sys.stdin)  # read, and the pipe closed, before anything else starts (V2)
    return _engine(a).custody_run(a.custodian, credential)


def _publish(a: argparse.Namespace) -> Any:
    engine = _engine(a)
    token = _lead_token(a)
    candidate = a.candidate
    if _approval_terminal(a):
        shown = (engine.status(a.work_id)["work_unit"].get("integration") or {}).get("candidate")
        if shown is not None:
            print(f"Publish {a.work_id}: candidate {shown}", file=sys.stderr, flush=True)
            if candidate is None:
                candidate = shown
    return engine.integrate_publish(token=token, work_id=a.work_id, candidate=candidate)


def _register_integration(sub: argparse._SubParsersAction) -> Any:
    p = sub.add_parser("integrate", help="Lead-controlled integration: validate, then publish by ref CAS")
    isub = p.add_subparsers(dest="integrate_cmd", required=True)
    for name, method, text in (
        ("prepare", "integrate_prepare", "commit the gated workspace and build the integration candidate"),
        ("reconcile", "integrate_reconcile", "finish an interrupted publish after inspecting git"),
    ):
        q = isub.add_parser(name, help=text)
        q.add_argument("work_id")
        _add_lead(q)
        q.set_defaults(handler=lambda a, m=method: getattr(_engine(a), m)(
            token=_lead_token(a), work_id=a.work_id))
    q = isub.add_parser("publish", help="CAS-publish a validated candidate onto the authoritative branch")
    q.add_argument("work_id")
    q.add_argument("--candidate", help="bind the candidate commit shown in the last result")
    _add_lead(q)
    q.set_defaults(handler=_publish)
    # Checks-mode post-integration validation (M4-D5): deterministic, contained, under the entry's lease.
    q = isub.add_parser("validate", help="validate the candidate with the policy's post-integration checks (checks "
                                         "mode): no model, contained, under the lease")
    q.add_argument("work_id")
    q.add_argument("--wait", action="store_true", help="wait for a run already validating this candidate, up to its "
                                                       "deadline, instead of refusing")
    q.add_argument("--diagnostic", action="store_true",
                   help="run the checks for information only (also where the policy allows weaker runs): advisory "
                        "results, labelled with the containment they had, never evidence, never a state change")
    _add_lead(q)
    q.set_defaults(handler=lambda a: _engine(a).integrate_validate(
        token=_lead_token(a), work_id=a.work_id, wait=a.wait, diagnostic=a.diagnostic))
    # The integration custodian's own process (M4-E E6a; plan v3 §2.3): started by the engine right after a lease grant,
    # with its custody credential on stdin. It takes no Lead credential (never relayed: the Lead bridge runs only
    # Lead-authenticated commands) and refuses to run where a Lead session's environment is present (S3).
    q = isub.add_parser("custody", help="the integration custodian's custody worker: started by the engine when it "
                                        "grants a lease, never a Lead's command")
    q.add_argument("custodian", help="the integration-attempt invocation (IA-n)")
    q.set_defaults(handler=_custody)
    q = isub.add_parser("breaker", help="the validation infrastructure circuit breaker")
    bsub = q.add_subparsers(dest="breaker_cmd", required=True)
    b = bsub.add_parser("status", help="whether automatic infrastructure retries are stopped, and why")
    b.set_defaults(handler=lambda a: _engine(a).integrate_breaker_status())
    b = bsub.add_parser("reset", help="re-enable automatic infrastructure retries (operator-confirmed at the terminal)")
    b.add_argument("--reason", required=True)
    _add_lead(b)
    b.set_defaults(handler=_breaker_reset)
    # The Lead's queue commands (M4-D4): scheduling only, never eligibility.
    for name, method, text in (
        ("defer", "integrate_defer", "set a queue entry aside (gives up its lease if it holds one)"),
        ("requeue", "integrate_requeue", "return a DEFERRED or AWAITING_DISPOSITION entry to the queue in its place"),
    ):
        q = isub.add_parser(name, help=text)
        q.add_argument("work_id")
        q.add_argument("--reason", required=True)
        _add_prior(q, "queue-entry state")
        q.set_defaults(handler=lambda a, m=method: _bound_prior(a, m, work_id=a.work_id, reason=a.reason))
    q = isub.add_parser("reorder", help="move a queue entry ahead of another, or to the front")
    q.add_argument("work_id")
    where = q.add_mutually_exclusive_group(required=True)
    where.add_argument("--before", metavar="WORK_ID", help="the Ticket whose entry it goes ahead of")
    where.add_argument("--first", action="store_true", help="to the front of the queue")
    q.add_argument("--reason", required=True)
    _add_lead(q)
    q.set_defaults(handler=lambda a: _engine(a).integrate_reorder(
        token=_lead_token(a), work_id=a.work_id, before=None if a.first else a.before,
        reason=a.reason))
