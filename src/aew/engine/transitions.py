"""Ticket state machine (WC §8; ADR-0003).

WC §8 gives a *typical* state model plus mandatory transition rules. This table
encodes those rules and fills the unlisted transitions conservatively:

* every regression is Lead-initiated and needs a recorded reason;
* forward progress never skips a required gate (guards are evaluated by the
  engine against current evidence);
* results owned by other roles (review disposition, verification result) are
  applied mechanically by dedicated ingest operations, never chosen freely;
* after VERIFICATION_FAILED only the Lead's classification selects the path;
* an INTERRUPTED Ticket is reconciled only to a phase no later than the one it
  was in, after inspection: success is never inferred.

Each rule names the operation (``via``) allowed to perform it, so a generic
``aew work transition`` cannot impersonate an ingest/assign/integrate step.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple

from aew.errors import IllegalTransition

STATES = (
    "BLOCKED", "READY", "ASSIGNED", "RUNNING", "REVIEW_PENDING", "REVIEW_FAILED", "REVIEW_PASSED",
    "VERIFY_PENDING", "VERIFICATION_FAILED", "VERIFICATION_INCONCLUSIVE", "VERIFIED", "COMMIT_READY", "DONE",
    "INTERRUPTED", "REPLAN_REQUIRED", "ESCALATED", "CANCELLED",
)
TERMINAL = frozenset({"DONE", "CANCELLED"})
# Phase order used to bound reconciliation of INTERRUPTED work.
PHASE_ORDER = {
    "BLOCKED": 0, "READY": 0, "ASSIGNED": 1, "RUNNING": 2, "REVIEW_PENDING": 3, "REVIEW_FAILED": 3,
    "REVIEW_PASSED": 4, "VERIFY_PENDING": 5, "VERIFICATION_FAILED": 5, "VERIFICATION_INCONCLUSIVE": 5,
    "VERIFIED": 6, "COMMIT_READY": 7, "DONE": 8,
}
# The mutating cap (ADR-0003 B6) counts live workspaces directly (workspace.status == active), never
# state names: a replanned Ticket in READY must not hide a workspace that is still live (review M2).

VERIFICATION_CLASSIFICATIONS = {
    "LOCAL_IMPLEMENTATION_DEFECT": "RUNNING",
    "PLAN_OR_DESIGN_DEFECT": "REPLAN_REQUIRED",
    "CONTRACT_VIOLATION": "REPLAN_REQUIRED",
    # "remains blocked/inconclusive until the environment/evidence issue is resolved" (WC §8)
    "ENVIRONMENT_OR_EVIDENCE_BLOCKED": "VERIFICATION_INCONCLUSIVE",
}


@dataclass(frozen=True)
class Rule:
    via: str
    reason_required: bool = False
    guard: str | None = None
    also: tuple[str, ...] = ()  # further operations that may take the same edge (the state change is the same one)


RULES: dict[tuple[str, str], Rule] = {
    # engine-computed dependency/plan readiness
    ("BLOCKED", "READY"): Rule("recompute"),
    ("READY", "BLOCKED"): Rule("recompute"),
    # dispatch
    ("READY", "ASSIGNED"): Rule("assign"),
    ("ASSIGNED", "RUNNING"): Rule("transition", guard="implementer_active"),
    # implementation -> review / verification / commit-ready (phases skipped only when not required)
    ("RUNNING", "REVIEW_PENDING"): Rule("transition", guard="ready_for_review"),
    ("RUNNING", "VERIFY_PENDING"): Rule("transition", guard="ready_for_verification_without_review"),
    ("RUNNING", "COMMIT_READY"): Rule("transition", guard="commit_ready_without_review_or_verification"),
    # review results are applied mechanically from the Reviewer's report
    ("REVIEW_PENDING", "REVIEW_PASSED"): Rule("review.ingest"),
    ("REVIEW_PENDING", "REVIEW_FAILED"): Rule("review.ingest"),
    ("REVIEW_FAILED", "RUNNING"): Rule("transition", guard="findings_recorded"),
    ("REVIEW_PASSED", "VERIFY_PENDING"): Rule("transition", guard="review_current"),
    ("REVIEW_PASSED", "COMMIT_READY"): Rule("transition", guard="commit_ready_without_verification"),
    # verification results are applied mechanically from the Verifier's record
    ("VERIFY_PENDING", "VERIFIED"): Rule("verify.ingest"),
    ("VERIFY_PENDING", "VERIFICATION_FAILED"): Rule("verify.ingest"),
    ("VERIFY_PENDING", "VERIFICATION_INCONCLUSIVE"): Rule("verify.ingest"),
    # only the Lead's classification chooses the path after a failure
    ("VERIFICATION_FAILED", "RUNNING"): Rule("verify.classify"),
    ("VERIFICATION_FAILED", "REPLAN_REQUIRED"): Rule("verify.classify"),
    ("VERIFICATION_FAILED", "VERIFICATION_INCONCLUSIVE"): Rule("verify.classify"),
    ("VERIFICATION_INCONCLUSIVE", "VERIFY_PENDING"): Rule("transition", reason_required=True),
    ("VERIFIED", "COMMIT_READY"): Rule("transition", guard="all_gates_current"),
    # integration (validate, then publish by CAS; D-op-2)
    ("COMMIT_READY", "DONE"): Rule("integrate.publish"),
    # Post-integration validation failed: a verifier's report (verify.ingest) or, in checks mode, the engine's own
    # check evidence (integrate.validate, M4-D5). One edge; neither path manufactures the other's evidence.
    ("COMMIT_READY", "VERIFICATION_FAILED"): Rule("verify.ingest", also=("integrate.validate",)),
    # plan replacement
    ("REPLAN_REQUIRED", "BLOCKED"): Rule("plan.accept"),
    ("REPLAN_REQUIRED", "READY"): Rule("plan.accept"),
}

# Non-mutating (evidence-only) Tickets reach DONE when the Lead accepts their executor's record; they are
# never integrated, and the guard refuses every mutating Ticket (ADR-0008; ADR-0003 amendment).
for _src in ("RUNNING", "REVIEW_PASSED", "VERIFIED"):
    RULES[(_src, "DONE")] = Rule("accept", guard="evidence_only_complete")

# Lead-initiated regressions back to mutation (e.g. evidence went stale, more work needed).
for _src in ("REVIEW_PENDING", "REVIEW_PASSED", "VERIFY_PENDING", "VERIFIED", "VERIFICATION_INCONCLUSIVE",
             "COMMIT_READY"):
    RULES[(_src, "RUNNING")] = Rule("transition", reason_required=True)

# Cross-cutting states (WC §8): any non-terminal state may be cancelled, escalated or sent to replan.
for _src in STATES:
    if _src in TERMINAL:
        continue
    if _src != "CANCELLED":
        RULES.setdefault((_src, "CANCELLED"), Rule("transition", reason_required=True))
    # After VERIFICATION_FAILED the Lead must classify (or cancel); escalation is not a bypass.
    if _src not in {"ESCALATED", "BLOCKED", "READY", "VERIFICATION_FAILED"}:
        RULES.setdefault((_src, "ESCALATED"), Rule("transition", reason_required=True))
    if _src not in {"REPLAN_REQUIRED", "VERIFICATION_FAILED"}:
        RULES.setdefault((_src, "REPLAN_REQUIRED"), Rule("transition", reason_required=True))
    if _src not in {"INTERRUPTED", "BLOCKED", "READY"}:
        RULES.setdefault((_src, "INTERRUPTED"), Rule("interrupt"))

# Return from escalation: `returning_from_escalation` admits it no later than the phase it left, and only as the phase
# it enters is entered (EW-U06.f): through the Lead's direct edge from that phase, rechecked by its guard, or else by
# the gate guards of the Lead's own entries into the phase (`Gates.return_admitted`).
for _dst in ("RUNNING", "REVIEW_PENDING", "VERIFY_PENDING"):
    RULES[("ESCALATED", _dst)] = Rule("transition", reason_required=True, guard="returning_from_escalation")

# INTERRUPTED -> reconcile to the recorded phase or an earlier one, after inspection, rechecking the guard of the Lead's
# direct edge from that phase where it has one (EW-U06.f).
for _dst in ("ASSIGNED", "RUNNING", "REVIEW_PENDING", "REVIEW_PASSED", "VERIFY_PENDING", "VERIFIED", "COMMIT_READY"):
    RULES[("INTERRUPTED", _dst)] = Rule("reconcile", reason_required=True, guard="not_beyond_interrupted_phase")

# The table's order as written above, fixed once it is built. What reads the table in order (the guide's moves, the
# next steps a refusal names, a hub's alternatives) reads it through `edges`, never in the dict's insertion order: a
# key deleted and put back (a test's plant undone) goes to the end, and the order would change for the rest of the
# process (nightly 2026-10-26..28).
_AUTHORED = {edge: i for i, edge in enumerate(RULES)}


def edges() -> list[tuple[tuple[str, str], Rule]]:
    """The table's edges in its written order; an edge it did not have when built comes after them."""
    return sorted(RULES.items(), key=lambda e: _AUTHORED.get(e[0], len(_AUTHORED)))


def direct_lead_edge(origin: str | None, to: str) -> Rule | None:
    """The Lead's own edge from ``origin`` to ``to`` (a ``transition`` rule), if the table has one: what a unit that
    left ``origin`` through a hub (ESCALATED, INTERRUPTED) must meet to enter ``to`` from it."""
    rule = RULES.get((origin, to)) if origin else None
    return rule if rule is not None and rule.via == "transition" else None


def lead_entry_guards(to: str, besides: str | None = None) -> list[str]:
    """The guards of the Lead's own edges into ``to``, each once, in table order; ``besides`` leaves out the edge from
    that state (a hub's own return into ``to``)."""
    return list(dict.fromkeys(r.guard for (src, dst), r in edges()
                              if dst == to and src != besides and r.via == "transition" and r.guard))


# The Lead command behind each operation, for refusals that say what applies instead (M3 audit X1).
_COMMANDS = {  # each a complete command once its placeholders are filled (ITEMS 56)
    "transition": "aew work transition {w} --to {to} --prior-value {frm}",
    "assign": "aew work assign {w} --launch",
    "review.ingest": "aew review ingest {w} --evidence <id>",
    "verify.ingest": "aew verify ingest {w} --evidence <id>",
    "verify.classify": "aew verify classify {w} --as <CLASS> --reason <reason> --approval-digest <shown digest>",
    "plan.accept": "aew plan accept {w} --revision <n> --approval-digest <shown digest>",
    "integrate.publish": "aew integrate publish {w} --candidate <shown candidate commit>",
    "accept": "aew work accept {w} --approval-digest <shown digest>",
    # Not a transition's own operation, but printed as one in the engine's next steps (E140's O-CMD flip): each is read
    # through `operation_command`, so a hint never restates it.
    "evidence.ingest": "aew evidence ingest {w} --evidence <id>",
    "integrate.validate": "aew integrate validate {w}",
    "integrate.requeue": "aew integrate requeue {w} --reason <reason> --prior-value <current queue state>",
    "work.redispatch": "aew work redispatch {w} --reason <reason> --launch",
}
_NOTES = {"accept": " (non-mutating Tickets)"}
# The dispatch of a fresh invocation for a role, launched: the Lead's guide and the engine's hints both name it, and
# both read it here (#547 review M1: a hint that dropped `--launch` made an invocation with no run).
_DISPATCH = "aew invoke create {w} {who} --launch"


def dispatch_command(work_id: str, role: str | None = None, *, card: str | None = None) -> str:
    """The command that dispatches and launches a fresh invocation for ``work_id``: of ``role`` (which may be the
    alternatives a reader picks from, ``reviewer|verifier``), or of the named ``card`` (#547 quick check n2: a re-verify
    with a card, printed without `--launch`, made an invocation with no run)."""
    if bool(role) == bool(card):  # an empty name is no name (#555 review n1): never `--card None`
        raise ValueError("a dispatch names one role or one card")
    return _DISPATCH.format(w=work_id, who=f"--role {role}" if role else f"--card {card}")


def operation_command(via: str, work_id: str, evidence: str = "<id>", *, flags: str = "") -> str:
    """``via``'s command for ``work_id``, with the report named where there is one and any optional ``flags``."""
    text = _COMMANDS[via].format(w=work_id).replace("<id>", evidence)
    return f"{text} {flags}" if flags else text


# The typed stage a Lead calls to take an edge, for the engine's own words to a Lead (E130): a refusal's next steps, and
# its hints. The engine never imports the surface, so this mirrors the catalog (`aew.surface.contract`) as that catalog
# mirrors the primitives, and a test holds it exactly equal, both ways, to what the stages' first steps say
# (tests/unit/test_lead_text.py). An edge a stage only passes through is not here: no stage starts from that state. A
# stage's later starts are here (E133). Read it through :func:`stage_for`, which names a stage only where it is a whole
# step for the Ticket at hand.
STAGE_AT = {
    ("READY", "ASSIGNED"): "ticket_start",
    ("RUNNING", "REVIEW_PENDING"): "ticket_request_review",
    ("REVIEW_PENDING", "REVIEW_PASSED"): "ticket_request_verification",
    ("REVIEW_PENDING", "REVIEW_FAILED"): "ticket_request_verification",
    ("REVIEW_PASSED", "VERIFY_PENDING"): "ticket_request_verification",
    ("REVIEW_PASSED", "COMMIT_READY"): "ticket_prepare",
    ("VERIFY_PENDING", "VERIFIED"): "ticket_prepare",
    ("VERIFY_PENDING", "VERIFICATION_FAILED"): "ticket_prepare",
    ("VERIFY_PENDING", "VERIFICATION_INCONCLUSIVE"): "ticket_prepare",
    ("VERIFIED", "COMMIT_READY"): "ticket_prepare",
    ("COMMIT_READY", "DONE"): "integration_publish",
    ("COMMIT_READY", "VERIFICATION_FAILED"): "integration_publish",
}
_EXCEPTIONAL = frozenset({"BLOCKED", "CANCELLED", "ESCALATED", "INTERRUPTED", "REPLAN_REQUIRED"})


class Fit(NamedTuple):
    """What a Ticket's class asks of the stages now (E130; #331 review F1). A stage is a whole step only for a mutating
    Ticket whose class requires the runs its launch serves, and whose report can end the phase: a stage named anywhere
    else commits its first steps and then moves the Ticket where it never needed to go. The gates compute it
    (``Gates.stage_fit``); there is none for a non-mutating Ticket, a parent, or a Ticket whose gates cannot be read."""

    review: bool  # its class requires a review, so `ticket_request_review` has a reviewer to launch
    verification: bool  # it requires a Ticket verification, so `ticket_request_verification` has a verifier to launch
    last_review: bool  # at most one required review is still unmet: a report can end REVIEW_PENDING
    last_verification: bool  # at most one Ticket verifier is still to report: a report can end VERIFY_PENDING


# Which of a Fit's facts each stage needs, beyond the state it starts from.
_NEEDS = {"ticket_request_review": ("review",), "ticket_request_verification": ("verification", "last_review"),
          "ticket_prepare": ("last_verification",)}


def needs_gates(stage: str) -> bool:
    """Whether naming ``stage`` depends on the Ticket's gates, beyond its being a mutating Ticket."""
    return bool(_NEEDS.get(stage))


def stage_for(frm: str, dst: str, fit: Fit | None) -> str | None:
    """The stage that takes ``frm -> dst`` as a whole step for the Ticket ``fit`` describes, or None: with no fit, no
    stage is named (the command alone is never wrong)."""
    stage = STAGE_AT.get((frm, dst))
    if stage is None or fit is None or not all(getattr(fit, need) for need in _NEEDS.get(stage, ())):
        return None
    # `ticket_prepare` from REVIEW_PASSED skips the verification phase: only for a class that requires none.
    return None if (frm, dst) == ("REVIEW_PASSED", "COMMIT_READY") and fit.verification else stage


def command(frm: str, dst: str, work_id: str = "<T>") -> str | None:
    """The Lead command that takes ``frm -> dst``, complete: with ``--reason`` where the edge requires one (#331 review
    F8: a regression printed without it is refused)."""
    rule = RULES.get((frm, dst))
    if rule is None or rule.via not in _COMMANDS:
        return None
    text = _COMMANDS[rule.via].format(w=work_id, to=dst, frm=frm)
    if rule.reason_required and "--reason" not in text:
        text += " --reason <reason>"
    return text


def next_steps(frm: str, work_id: str = "<T>", fit: Fit | None = None) -> str:
    """The forward moves from ``frm``, each as the stage that takes it where one is a whole step for the Ticket ``fit``
    describes, and the command that makes it (cancelling, escalating, replanning and interrupting are left out: they
    are decisions, not the next step)."""
    steps = []
    for dst, via in allowed_from(frm).items():
        if dst in _EXCEPTIONAL or via not in _COMMANDS:
            continue
        stage = stage_for(frm, dst, fit)
        steps.append(f"{dst} by {f'`{stage}`, or ' if stage else ''}`{command(frm, dst, work_id)}`"
                     f"{_NOTES.get(via, '')}")
    return f"From {frm}: " + "; ".join(steps) + "." if steps else ""


# The operations that take an edge only on the Lead's decision: a failure's classification, a new plan's acceptance, and
# the reconciliation of an interrupted Ticket after inspection.
_DECIDED = frozenset({"verify.classify", "plan.accept", "reconcile"})


def waits_on_lead(frm: str) -> bool:
    """Whether a Ticket in ``frm`` moves on toward DONE only by the Lead's decision: every forward edge the table has
    from it (cancelling, escalating, replanning and interrupting left out, as in :func:`next_steps`) needs a recorded
    reason or is a decision operation. A state other than DONE with no forward edge (CANCELLED) never gets there."""
    if frm == "DONE":
        return False
    forward = [rule for (src, dst), rule in edges() if src == frm and dst not in _EXCEPTIONAL]
    return all(rule.reason_required or rule.via in _DECIDED for rule in forward)


def lead_moves(frm: str) -> list[str]:
    """Where the Lead's own `aew work transition` takes a Ticket on from ``frm``, for a state no stage starts from
    (register E233): the table's forward ``transition`` edges, in its written order, and none from a state a stage
    takes on (``STAGE_AT``), where the stage is the move. Cancelling, escalating, replanning and interrupting are left
    out, as in :func:`next_steps`. The engine's hints name these moves and the projection offers them, both from
    here; :func:`command` gives each one's command."""
    if any(src == frm for src, _dst in STAGE_AT):
        return []
    return [dst for dst, via in allowed_from(frm).items() if via == "transition" and dst not in _EXCEPTIONAL]


def check(frm: str, to: str, via: str, fit: Fit | None = None) -> Rule:
    rule = RULES.get((frm, to))
    if rule is None or (rule.via != via and via not in rule.also):
        allowed = sorted(dst for (src, dst), r in RULES.items() if src == frm and via in (r.via, *r.also))
        raise IllegalTransition(
            f"{frm} -> {to} is not permitted via {via}. {next_steps(frm, fit=fit)}".rstrip(),
            from_state=frm, to_state=to, via=via, allowed_via_this_operation=allowed,
            required_operation=rule.via if rule else None,
        )
    return rule


def allowed_from(frm: str) -> dict[str, str]:
    return {dst: r.via for (src, dst), r in edges() if src == frm}
