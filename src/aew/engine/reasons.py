"""Durable reason codes for dispatch decisions (M4-A; plan-assurance decisions §3.1, §3.5).

One registry: every code a ``DispatchDecision`` can carry is declared here, with what it means and, where the
designer mapped one, the failure class it is evidence for (`docs/design/failure-class-registry.md`). Refusal codes
stay separate from failure-class names (decisions §3.1). Existing error codes (``CONCURRENCY_LIMIT``,
``DEPENDENCY_UNSATISFIED``, …) are reused as reason codes when a migrated check refuses with them, so a refusal
reads the same whether it came from ``aew dispatch explain`` or from the dispatch itself.
"""

from __future__ import annotations

from typing import NamedTuple


class Reason(NamedTuple):
    summary: str
    failure_class: str | None = None
    blocking: bool = True  # False: an obligation or warning the decision reports without refusing


REASONS: dict[str, Reason] = {
    # Checks that existed before M4, now evaluated inside the predicate (their error codes, unchanged).
    "ILLEGAL_TRANSITION": Reason("the unit's state does not allow this dispatch"),
    "DEPENDENCY_UNSATISFIED": Reason("a dependency is not satisfied in the source the dispatch would use"),
    "CONCURRENCY_LIMIT": Reason("the concurrency cap is reached"),
    "INPUT_STALE": Reason("a consumed record no longer describes the source the dispatch would use"),
    "GATE_UNSATISFIED": Reason("a binding or gate the dispatch needs is not current"),
    "REQUIREMENT_TRACE_STALE": Reason("the Ticket's accepted plan needs a current trace to its objective"),
    "REQUIREMENT_QUESTION_OPEN": Reason("a requirement in the Ticket's trace still has an open operator question"),
    "PLAN_ASSESSMENT_REQUIRED": Reason("the accepted plan needs current independent assessment"),
    "PLAN_ASSESSMENT_UNREADABLE": Reason("plan assessment evidence could not be read reliably"),
    "PLAN_ASSESSMENT_FINDINGS": Reason("material findings on the accepted plan remain open"),
    "PLAN_CLASS_TOO_LOW": Reason("the independently assessed minimum risk class exceeds the current class"),
    "PERMISSION_DENIED": Reason("the dispatch is not permitted for this unit or invocation"),
    "RUN_LIVE": Reason("the invocation's latest run may still be running"),
    # The integration queue (M4-D): scheduling only. None of them grants anything; each only refuses.
    "QUEUE_ORDER": Reason("an earlier integration queue entry can integrate now (FIFO among runnable entries)"),
    "LEASE_HELD": Reason("another queue entry holds the integration lease"),
    "LEASE_NOT_HELD": Reason("the operation runs only under the Ticket's own integration lease"),
    "LEASE_RECONCILE_REQUIRED": Reason("the integration lease lost its custodian and must be reconciled first"),
    "NOT_FOUND": Reason("a unit, card or invocation the dispatch names does not exist"),
    "USAGE": Reason("the dispatch request is malformed"),
    "VALIDATION_FAILED": Reason("a policy or card the dispatch needs is invalid"),
    # Host git safety (M4-B review): AEW's git runs no untrusted configured program; a base that needs one is refused.
    "GIT_DRIVER_UNTRUSTED": Reason(
        "the dispatch base assigns a git filter driver that execution policy does not trust: AEW will not run it on "
        "agent-written files, and without it would read and commit those files differently"),
    # A unit's inherited gate that can never be satisfied on its type (ITEMS 55, designer decision 1's backstop).
    "GATE_UNSATISFIABLE": Reason(
        "an inherited mandatory gate can never be satisfied on this unit: nothing the dispatch produces could complete "
        "it; the ancestor that set it replaces it on the record (`resolve`, choice `replace_gate`) when no unit type "
        "under it can satisfy it, and otherwise changing it is the operator's decision"),
    # Protected conditions (plan assurance v0.4 §10).
    "PROTECTED_CONDITION_OVERLAP": Reason(
        "a protected path lies inside the Ticket's mutation scope: the scope grants a change the policy forbids",
        failure_class="PROTECTED_ACCEPTANCE_OVERLAP"),
    # The launch conflict check (register E151): concurrent workers' files.
    "FILES_CONFLICT": Reason(
        "another live mutating Ticket may change the same files: their declared scopes can meet, it has changed a "
        "path inside this Ticket's scope, a scope is unbounded, or its changed paths cannot be read; the dispatch is "
        "held until that Ticket is integrated or cancelled, either of which releases its workspace"),
    # Hard assurance triggers (v0.4 §22): obligations for Classes 1-4; a triggered Class 0 request fails eligibility.
    "ACCEPTANCE_INPUT_IN_SCOPE": Reason(
        "an acceptance input the Ticket declares lies inside its mutation scope",
        failure_class="PROTECTED_ACCEPTANCE_OVERLAP", blocking=False),
    "INHERITED_ELEVATED_OBLIGATION": Reason(
        "an ancestor imposes a minimum class above 0 or a non-waivable gate", blocking=False),
    # Class 0 eligibility (WC amendment 2026-10-01; v0.4 §22). Each is blocking only when Class 0 is requested.
    "CLASS0_SUBJECT_UNBOUNDED": Reason("Class 0 needs a bounded scope that matches tracked files"),
    "CLASS0_NO_ACCEPTANCE_REFERENCE": Reason("Class 0 needs an explicit objective (--goal) and an acceptance check"),
    "CLASS0_ACCEPTANCE_NOT_DETERMINISTIC": Reason(
        "Class 0 needs every acceptance check to be a configured, deterministic project check"),
    "CLASS0_ASSERTION_MISSING": Reason("Class 0 needs the Lead's recorded semantic assertions"),
    "CLASS0_CONSEQUENTIAL_BOUNDARY": Reason(
        "the scope reaches a path a review trigger marks consequential (security, trust, persistence, compatibility)"),
    "CLASS0_HARD_TRIGGER": Reason("a hard assurance trigger is active, so Class 0 is not eligible"),
    "CLASS0_INHERITED_ELEVATED_OBLIGATION": Reason(
        "an ancestor's non-waivable gate or minimum class makes Class 0 ineligible: choose a stronger class that "
        "satisfies any inherited floor (`aew work reclassify`); the inherited gate stays required"),
    "CLASS0_PLAN_LINT": Reason("Class 0 needs a clean deterministic plan lint"),
    # Deterministic plan lint (v0.4 §18); errors block, warnings are reported.
    "LINT_ACCEPTANCE_CHECK_UNKNOWN": Reason("an acceptance check names no configured project check"),
    "LINT_AFFECTED_PROTECTED": Reason("the plan's affected paths include a protected path",
                                      failure_class="PROTECTED_ACCEPTANCE_OVERLAP"),
    "LINT_AFFECTED_OUTSIDE_SCOPE": Reason("the plan's affected paths fall outside the Ticket's scope", blocking=False),
    "LINT_ACCEPTANCE_INPUT_WRITABLE": Reason("an acceptance input is among the plan's affected paths",
                                             failure_class="ACCEPTANCE_CONDITION_MUTATION", blocking=False),
    "LINT_NO_ACCEPTANCE_MECHANISM": Reason("a mutating Ticket states no goal and no acceptance check",
                                           failure_class="ACCEPTANCE_UNDERSPECIFICATION", blocking=False),
    # A Story's or Epic's decomposition lint: warnings only.
    "LINT_SIBLING_OVERLAP_UNORDERED": Reason(
        "two open sibling Tickets' accepted plans can change a common path and no dependency orders them",
        blocking=False),
    "LINT_SIBLING_OVERLAP_UNKNOWN": Reason(
        "an open sibling Ticket has no accepted plan naming affected paths, so its overlap is unknown", blocking=False),
    "LINT_REQUIREMENT_UNCOVERED": Reason("no Ticket's current trace names an objective's requirement", blocking=False),
    "LINT_CHILD_UNTRACED": Reason("an open Ticket below the parent traces no requirement", blocking=False),
    "LINT_CHILD_TRACE_STALE": Reason("an open Ticket below the parent has a trace that is no longer current",
                                     blocking=False),
}


def require_known(code: str) -> str:
    if code not in REASONS:
        raise ValueError(f"reason code {code} is not in the registry (aew.engine.reasons)")
    return code
