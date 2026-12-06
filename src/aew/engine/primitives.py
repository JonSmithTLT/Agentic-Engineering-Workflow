"""Primitive declarations (M4-A; the two-interaction-surfaces direction v0.4 §3-§4).

A ``PrimitiveSpec`` states, for one engine primitive, what kind of operation it is, which judgments and policy it
needs, what it changes and which guard decides its legality. Stage commands (M4-E) expand into primitives and refuse
any that is unclassified or whose judgment input is missing; the integration queue (M4-D) drives the integration
primitives through these declarations. M4-A declares the dispatch entrypoints and the integration primitives; other
primitives are declared as stages come to use them (§12-§13: one primitive at a time).

An undeclared primitive is ``JUDGMENT_BEARING`` (fail closed, §3).
"""

from __future__ import annotations

from typing import NamedTuple

MECHANICAL = "MECHANICAL"  # fully determined by durable state and engine rules
POLICY_RESOLVED = "POLICY_RESOLVED"  # fully determined by recorded policy; a caller override is attributable
JUDGMENT_BEARING = "JUDGMENT_BEARING"  # needs interpretation, preference, consequence acceptance or disposition
OPERATION_CLASSES = (MECHANICAL, POLICY_RESOLVED, JUDGMENT_BEARING)

POLICY = ("gates", "guardrails", "checks", "roles", "execution")


class PrimitiveSpec(NamedTuple):
    primitive_id: str
    operation_class: str
    required_judgments: tuple[str, ...]
    required_policy_inputs: tuple[str, ...]
    required_evidence: tuple[str, ...]
    side_effect_class: str  # what it changes: control_state, credential, workspace, harness_process, authoritative_ref
    idempotency_scope: str  # what makes a repeat a no-op or a refusal: the request id, the run, the candidate
    guard_id: str | None  # the dispatch entrypoint (or, later, the queryable guard) that decides its legality
    declared: bool = True


SPECS: dict[str, PrimitiveSpec] = {s.primitive_id: s for s in (
    # Dispatch: legality is the DispatchDecision of the entrypoint of the same name; the card and execution profile
    # are resolved from policy (a Lead's --card, --profile or --model is an attributable override).
    PrimitiveSpec("work.assign", POLICY_RESOLVED, (), POLICY, (), "control_state+workspace+credential",
                  "active_attempt", "work.assign"),
    PrimitiveSpec("work.dispatch", POLICY_RESOLVED, (), POLICY, (), "control_state+workspace+credential",
                  "active_attempt", "work.dispatch"),
    PrimitiveSpec("work.redispatch", JUDGMENT_BEARING, ("supersession_reason",), POLICY, (),
                  "control_state+workspace+credential", "request_id", "work.redispatch"),
    PrimitiveSpec("invoke.create.mutating", POLICY_RESOLVED, (), POLICY, (), "control_state+credential",
                  "request_id", "invoke.create.mutating"),
    PrimitiveSpec("invoke.create.non_mutating", POLICY_RESOLVED, (), POLICY, (), "control_state+workspace+credential",
                  "request_id", "invoke.create.non_mutating"),
    PrimitiveSpec("invoke.create.parent", POLICY_RESOLVED, (), POLICY, (), "control_state+workspace+credential",
                  "request_id", "invoke.create.parent"),
    # E160 slice 2: a plan assessor of the accepted revision; its card is the built-in assessor's unless one is named.
    PrimitiveSpec("plan.assess", POLICY_RESOLVED, (), POLICY, (), "control_state+workspace+credential",
                  "plan_revision_and_counting_assessment", "plan.assess"),
    PrimitiveSpec("requirements.propose", JUDGMENT_BEARING, ("requirements_intake",), (), (),
                  "control_state", "objective_draft", None),
    PrimitiveSpec("requirements.trace", JUDGMENT_BEARING, ("requirements_intake",), (), (),
                  "control_state", "requirements_digest_and_plan", None),
    PrimitiveSpec("requirements.ask", JUDGMENT_BEARING, ("requirements_intake",), (), (),
                  "control_state", "requirements_digest_and_question_ids", None),
    PrimitiveSpec("harness.launch", MECHANICAL, (), ("execution",), (), "control_state+credential+harness_process",
                  "prior_run", "harness.launch"),
    # Run 1 of a dispatch made with `launch` (M4-E E5a; plan v3 §1, E4, E5, N4): recorded in that dispatch's own commit
    # and covered by its decision (the registered internal entrypoint, `covered_by`), then handed with the dispatch's
    # credential to the run's supervisor. A stage records it as the step after its dispatch, in the same commit
    # (`stage_intents.StepBinding.covers`); the provenance it stamps on the run is unchanged.
    PrimitiveSpec("dispatch.launch", MECHANICAL, (), ("execution",), (), "control_state+credential+harness_process",
                  "dispatch_run", "dispatch.launch"),
    # The Ticket stages' own primitives (M4-E E5a: declared with the first stage that runs them, plan v3 E5). Each
    # guard is the queryable one its execute path requires (E4: `Engine.guard_query`).
    # A unit created from the Lead's proposition: its title, class, scope, criteria and dependencies are the Lead's.
    PrimitiveSpec("work.create", JUDGMENT_BEARING, ("ticket_proposition",), ("gates", "guardrails", "roles"), (),
                  "control_state", "request_id", "work.create"),
    # A plan proposed, never accepted: its body and declared assurance are the Lead's.
    PrimitiveSpec("plan.propose", JUDGMENT_BEARING, ("plan_proposal",), ("gates", "roles"), (), "control_state",
                  "request_id", "plan.propose"),
    # A Lead transition: legal only by the transition table, the state hooks and the rule's named guard, all read from
    # durable state. A cancellation ends the Ticket's attempt: it revokes its invocations' credentials (`credential`);
    # its ended observations' worktrees are removed when they are archived after its commit (`workspace`; the
    # implementer's worktree is kept); and a live run's supervisor ends its harness once the run's credential is revoked
    # (`harness_process`). Each is observed (test_a_cancellations_effects_are_declared; PR #177 review, finding 1).
    PrimitiveSpec("work.transition", MECHANICAL, (), ("gates",), (),
                  "control_state+workspace+credential+harness_process", "from_state", "work.transition"),
    # A mutating Ticket's report, accepted (M4-E E5b: declared with `ticket_request_verification`, plan v3 E5). The
    # acceptance is the Lead's; its legality is the ingest's own guard, `DISPOSITION_REQUIRED` included (§2.4). It
    # completes the reporter's invocation, revoking its credential (`credential`), and a run still live under that
    # credential is ended by its supervisor (`harness_process`); the reporter shares the Ticket's workspace, so no
    # worktree is removed. Each is observed (test_declared_effects_cover_observed_effects).
    PrimitiveSpec("review.ingest", JUDGMENT_BEARING, ("accept_review_evidence",), ("gates", "guardrails", "roles"),
                  ("review",), "control_state+credential+harness_process", "evidence", "review.ingest"),
    # The Ticket-scope acceptance of a verification report (`verify ingest` with the Ticket's scope). Declared in E5b
    # with the same guard rule; `ticket_prepare` (E6a) is the first stage to run it.
    PrimitiveSpec("verify.ingest", JUDGMENT_BEARING, ("accept_verification",), ("gates", "checks", "guardrails"),
                  ("verification",), "control_state+credential+harness_process", "evidence", "verify.ingest"),
    # The Lead's disposition of a finding, claim or anomaly (M4-E E5b; plan v3 §2.4): one transaction bound to the
    # shown subject, through `resolve` or `aew work dispose`. Always a judgment; it never resolves a
    # required finding and never moves a unit.
    PrimitiveSpec("work.dispose", JUDGMENT_BEARING, ("disposition",), ("gates",), (), "control_state",
                  "approval_digest", None),
    # A parent's mandatory gate that can never be satisfied, replaced on the record (ITEMS 55: operator, option (b);
    # designer, addendum 4): through `resolve`'s `replace_gate`, one transaction bound to the shown gate.
    # Its guard is the queryable one: the predicate on the new gate, and the operator's five conditions.
    PrimitiveSpec("work.gate_replace", JUDGMENT_BEARING, ("gate_replacement",), ("gates", "checks", "roles"), (),
                  "control_state", "approval_digest", "work.gate_replace"),
    # One exact test path added to one Ticket's scope, on the record (register E126; the designer's decisions of
    # 2026-11-03, §2): through `resolve`'s `add_scope` or `add_scope_signed`, one transaction bound to the named
    # Ticket and path. Its guard is the queryable one: the Ticket's admission, the path rules, the stops for a
    # sign-off and dispatch's assurance predicates on the widened scope.
    PrimitiveSpec("work.scope_add", JUDGMENT_BEARING, ("scope_correction",), ("gates", "guardrails"), (),
                  "control_state", "exact_path", "work.scope_add"),
    # Integration (ADR-0004), driven by the M4-D queue: prepare's legality, and the lease it grants, is the
    # ``integrate.prepare`` dispatch decision; publish and post-integration verification run under that lease. The
    # grant mints the custodian's custody credential (M4-E E6a: `credential`), whose worker the granting process then
    # starts (an engine process, never a harness).
    PrimitiveSpec("integrate.prepare", MECHANICAL, (), ("gates", "guardrails"), ("current_gates",),
                  "control_state+workspace+credential", "candidate_and_lease", "integrate.prepare"),
    # Checks-mode validation (M4-D5): the mode and the exact check set are resolved from recorded policy, so the
    # command is policy-resolved; its substeps (pin, execute contained, fingerprint, write evidence) are mechanical.
    PrimitiveSpec("integrate.validate", POLICY_RESOLVED, (), ("gates", "checks", "guardrails", "execution"),
                  ("prepared_candidate",), "control_state", "candidate", None),
    # The Lead's acceptance of the integration verifier's report (M4-E E6a: completed with `integration_publish`, the
    # first stage to run it). It completes the verifier's invocation, revoking its credential (`credential`; a run still
    # live under it is ended by its supervisor, `harness_process`), and on a VALIDATED entry it is granted the fresh
    # lease it runs under, minting its custodian's credential. Its guard is its own query (`verify.ingest.integration`).
    PrimitiveSpec("verify.ingest.integration", JUDGMENT_BEARING, ("accept_verification",), ("gates",),
                  ("integration_verification",), "control_state+credential+harness_process", "evidence_and_lease",
                  "verify.ingest.integration"),
    # The publication decision (M4-E E6a: completed with `integration_publish`), whose owner is `aew.owners`'. Its step
    # is the intent commit (`integrate.publishing`, with a VALIDATED entry's fresh lease); the CAS, the sync and DONE
    # follow it as its effect: the authoritative ref, the integration worktree and a removable Ticket workspace
    # (`workspace`), and DONE's revocations (the lease's custody credential, `credential`; a live run's supervisor ends
    # its harness, `harness_process`). A moved head commits the one rebuild instead. Its guard is its own query.
    PrimitiveSpec("integrate.publish", JUDGMENT_BEARING, ("publish_decision",), ("gates",),
                  ("integration_validation",), "authoritative_ref+control_state+workspace+credential+harness_process",
                  "candidate", "integrate.publish"),
    PrimitiveSpec("integrate.reconcile", MECHANICAL, (), (), (), "authoritative_ref+control_state", "candidate", None),
    # The Lead's queue commands (M4-D4): scheduling, never eligibility; each is the Lead's disposition of an entry.
    PrimitiveSpec("integrate.defer", JUDGMENT_BEARING, ("queue_disposition",), (), (), "control_state+workspace",
                  "prior_queue_state", None),
    PrimitiveSpec("integrate.requeue", JUDGMENT_BEARING, ("queue_disposition",), (), (), "control_state",
                  "prior_queue_state", None),
    PrimitiveSpec("integrate.reorder", JUDGMENT_BEARING, ("queue_disposition",), (), (), "control_state",
                  "queue_position", None),
    # The Lead's checkpoint (F15.1: the typed surface's one normal-profile mutation): a handoff note and next action,
    # in one transaction.
    PrimitiveSpec("checkpoint", MECHANICAL, (), (), (), "control_state", "append", None),
    # The Lead's consult (A-58 CL-R03): the Ticket, its plan accepted by AEW and its card's dispatch, in one commit with
    # run 1 when launched; its legality is `work.dispatch`'s guards, decided inside that commit on the unit it creates.
    # The question is the Lead's own judgment, so a consult never runs unconfirmed.
    PrimitiveSpec("consult.start", JUDGMENT_BEARING, ("consult_question",), POLICY, (),
                  "control_state+workspace+credential", "active_attempt", "work.dispatch"),
    # The Lead's read of a consult's answer, which commits: it takes the record in (the executor ends: `credential`,
    # `harness_process`) and completes the consult where its gates allow.
    PrimitiveSpec("consult.show", MECHANICAL, (), ("gates",), (), "control_state+credential+harness_process",
                  "current_attempt_record", None),
    # A Lead report (E157): appended like a checkpoint, guarded only by its session's report limit under the lock.
    PrimitiveSpec("report.write", MECHANICAL, (), (), (), "control_state", "append", None),
    # The Lead's own steering (M4-E E2): a lowering or a request, one transaction; it never raises authority.
    PrimitiveSpec("steering", MECHANICAL, (), ("execution",), (), "control_state", "prior_override_or_append", None),
    # A Lead coordination message (F9-A plan v4 D-17): recorded on its thread under the control lock, committing
    # nothing; the switch it needs is execution policy's `coordination.messaging`. A repeat is recognized by its
    # `idempotency_id` (D-8): recording moves no revision.
    PrimitiveSpec("message.send", MECHANICAL, (), ("execution",), (), "coordination_record", "idempotency_id", None),
    # The current Lead's resolution of an unfinished stage (M4-E E3c; typed surface §3.4 rule 8): continue (rebind it
    # to this generation, then run its remaining steps, each its own primitive) or abandon. Always a Lead judgment.
    PrimitiveSpec("stage.resolve", JUDGMENT_BEARING, ("stage_resolution",), (), (), "control_state",
                  "intent_and_step_cursor", None),
)}


def spec_for(primitive_id: str) -> PrimitiveSpec:
    """The declaration of a primitive, or the fail-closed default for one nobody declared."""
    return SPECS.get(primitive_id) or PrimitiveSpec(primitive_id, JUDGMENT_BEARING, ("undeclared",), (), (),
                                                    "unknown", "unknown", None, declared=False)


# The owner of each primitive's judgment is `aew.owners` (register E335), outside the engine so that the Lead's MCP
# transport can word text from it.


# The Lead transactions a primitive commits under, where they are not just its own id: the three creations share
# `invoke.create`, and steering is a lowering or a request. The stage journal refuses a step whose commit is not one of
# its planned primitive's (M4-E E3).
COMMIT_OPS: dict[str, frozenset[str]] = {
    "invoke.create.mutating": frozenset({"invoke.create"}),
    "invoke.create.non_mutating": frozenset({"invoke.create"}),
    "invoke.create.parent": frozenset({"invoke.create"}),
    "steering": frozenset({"steering.lower", "steering.request"}),
    "stage.resolve": frozenset({"stage.continue", "stage.abandon"}),
    # M4-E E6a: a publish's step is its intent commit; what follows it is its effect, committed unarmed (the finish,
    # or `integrate reconcile` after a crash). The integration-scoped ingest enters its transaction as itself.
    "integrate.publish": frozenset({"integrate.publishing"}),
}
# The ops a step's commit records instead of its primitive's completion: its disposition (M4-E E6a; plan v3 §2.3 and
# the E4b disposition rule). The journal records it on the step, and the stage stops there unless it planned for it.
DISPOSITION_OPS: dict[str, frozenset[str]] = {
    "integrate.publish": frozenset({"integrate.superseded", "integrate.stale", "integrate.rebuild"}),
}
# Declared primitives that cannot run as one stage step, each with the reason: a step is one primitive in one Lead
# transaction whose op says which primitive committed (#140 re-reviews). They are refused at a stage's opening, never
# left to fail at their first commit. E6a stages a publish as its intent commit (`COMMIT_OPS`) and the integration
# ingest under its own transaction op; validation is the custodian's, never a stage step (plan v3 §2.3).
NOT_STEPS: dict[str, str] = {
    "integrate.validate": "it commits twice (integrate.validate, then integrate.validated), and it is the lease's "
                          "custodian's, never the Lead's stage step (plan v3 §2.3)",
    "integrate.reconcile": "it can finish a publication, committing under integrate.publish",
    # F9-A plan v4 D-17 (v1 review F6): `message_send` has no stage planner and is never journaled.
    "message.send": "it commits nothing (a coordination message is recorded on its thread, not in a transition)",
    "stage.resolve": "it resolves another stage's journal; a stage never runs inside one",
    "work.dispose": "a disposition is one judgment in one transaction, made through `resolve`: never a stage step",
    "work.gate_replace": "a replacement is one judgment in one transaction, made through `resolve`: never a stage step",
    "work.scope_add": "a scope add is one judgment in one transaction, made through `resolve`: never a stage step",
}
# Primitives that share their commit op with another: the dispatch decision the commit recorded (its entrypoint)
# says which one committed (#140 re-review: the three creations are chosen by the unit's kind, not by the caller).
BY_DECISION = frozenset({"invoke.create.mutating", "invoke.create.non_mutating", "invoke.create.parent"})


def commit_ops(primitive_id: str) -> frozenset[str]:
    return COMMIT_OPS.get(primitive_id, frozenset({primitive_id}))


# Primitives whose commit is another step's: a launch is run 1 of the dispatch planned just before it, committed by
# that dispatch's transaction and admitted by its decision (M4-E E5a; plan v3 §1). The stage journal records it in the
# dispatch's commit, as the next step (`stage_intents.StepBinding.covers`), and it never runs as a step of its own.
COVERED_BY_PREVIOUS: dict[str, frozenset[str]] = {
    "dispatch.launch": frozenset({"work.assign", "work.dispatch", "consult.start", "invoke.create.mutating",
                                  "invoke.create.non_mutating", "invoke.create.parent"}),
}


CLASS_RANK = {MECHANICAL: 0, POLICY_RESOLVED: 1, JUDGMENT_BEARING: 2}


class ControlOpSpec(NamedTuple):
    revision_class: str
    binding_or_guard: str
    request_id: bool = False
    variant: str | None = None


# Transaction entries use a different namespace from stage primitives. A tuple
# allows an entry to declare distinct rules for explicitly named variants.
CONTROL_OP_SPECS: dict[str, tuple[ControlOpSpec, ...]] = {
    "authority.accept": (ControlOpSpec("C", "candidate file SHA"),),
    "authority.reject": (ControlOpSpec("C", "candidate file SHA"),),
    "checkpoint": (ControlOpSpec("A", "Lead's own checkpoint"),),
    "consult.start": (ControlOpSpec("A", "consult admission and in-lock dispatch decision"),),
    "consult.show": (ControlOpSpec("A", "the consult's current attempt and record integrity"),),
    "report.write": (ControlOpSpec("A", "Lead's session report limit"),),
    "evidence.ingest": (ControlOpSpec("A", "current running attempt and evidence integrity"),),
    "harness.launch": (ControlOpSpec("B", "current run id", request_id=True),),
    "history.audit": (ControlOpSpec("A", "audited root still current"),),
    "history.load": (ControlOpSpec("A", "duplicate ref guard"),),
    "input.acknowledge": (ControlOpSpec("C", "authoritative commit and evidence SHA"),),
    "integrate.breaker_reset": (ControlOpSpec("C", "breaker failure list"),),
    "integrate.defer": (ControlOpSpec("B", "queue entry state"),),
    "integrate.prepare": (ControlOpSpec("A", "candidate admission and lease guards"),),
    "integrate.publish": (ControlOpSpec("A", "candidate binding and ref CAS"),),
    "integrate.publishing": (ControlOpSpec("C", "candidate commit SHA"),),
    "integrate.reconcile": (ControlOpSpec("A", "publishing lease, candidate binding and ref CAS"),),
    "integrate.reorder": (ControlOpSpec("A", "queue scheduling guards"),),
    "integrate.requeue": (ControlOpSpec("B", "queue entry state"),),
    "integrate.validate": (ControlOpSpec("A", "candidate pins and run admission"),),
    "integrate.validated": (ControlOpSpec("A", "candidate pins and current validation run"),),
    "integrate.validation_abandoned": (ControlOpSpec("A", "current validation run"),),
    "integrate.validation_released": (ControlOpSpec("A", "current validation run and lease"),),
    "integrate.validation_unavailable": (ControlOpSpec("A", "current validation run"),),
    "invoke.cancel": (ControlOpSpec("A", "named active invocation"),),
    "invoke.create": (ControlOpSpec("A", "dispatch and active slot guards", request_id=True),),
    "lead.acquire": (ControlOpSpec("A", "vacant Lead seat"),),
    "lead.handoff.accept": (ControlOpSpec("A", "current handoff offer token"),),
    "lead.handoff.cancel": (ControlOpSpec("A", "pending handoff state"),),
    "lead.handoff.offer": (ControlOpSpec("A", "single pending handoff"),),
    "lead.release": (ControlOpSpec("A", "active Lead seat with no active invocation"),),
    "lead.resume": (ControlOpSpec("C", "Lead generation, recorded holder, leftovers and invocations shown"),),
    "lead.takeover": (ControlOpSpec("C", "Lead generation shown"),),
    "manifest.adopt": (ControlOpSpec("C", "SHAs of files shown"),),
    "message.record_lead": (ControlOpSpec("A", "existing sender and thread idempotency id"),),
    "migrate": (ControlOpSpec("A", "source schema and live-run guards"),),
    "migrate.closure": (ControlOpSpec("A", "legacy closure pins recomputed under lock"),),
    "plan.accept": (ControlOpSpec("C", "proposed plan SHA"),),
    "requirements.propose": (ControlOpSpec("A", "current root objective and draft revision"),),
    "requirements.trace": (ControlOpSpec("C", "current root requirements digest and accepted Ticket plan"),),
    "requirements.ask": (ControlOpSpec("C", "current root requirements digest and affected requirement IDs"),),
    "requirements.answer": (ControlOpSpec("C", "current requirements digest and open question ID"),),
    "requirements.approve": (ControlOpSpec("C", "current requirements digest and class"),),
    "plan.assessment_decide": (ControlOpSpec("C", "current assessment and operator disposition"),),
    "plan.adopt": (ControlOpSpec("A", "named accepted evidence and its pinned SHA"),),
    "plan.assess": (ControlOpSpec("A", "dispatch decision and the revision's counting assessment"),),
    "plan.propose": (ControlOpSpec("A", "append a plan revision", request_id=True),),
    "plan.reconfirm": (ControlOpSpec("C", "ancestor plan snapshot"),),
    "review.ingest": (ControlOpSpec("A", "named evidence and its current input bindings"),),
    "stage.abandon": (ControlOpSpec("A", "named intent and its committed steps"),),
    "stage.close": (ControlOpSpec("A", "intent owner and state"),),
    "stage.continue": (ControlOpSpec("C", "intent contract, plan and subject state digest"),),
    "stage.open": (ControlOpSpec("A", "one unfinished intent per unit"),),
    "stage.stop": (ControlOpSpec("A", "intent owner and state"),),
    "steering.lower": (ControlOpSpec("B", "prior override record"),),
    "steering.request": (ControlOpSpec("A", "append a request without granting an override"),),
    "verify.classify": (ControlOpSpec("C", "failure evidence awaiting classification"),),
    "verify.ingest": (ControlOpSpec("A", "named evidence and its current input bindings"),),
    "verify.ingest.integration": (ControlOpSpec("A", "named evidence and its candidate and lease bindings"),),
    "waive": (ControlOpSpec("C", "gate context", variant="gate"),
              ControlOpSpec("A", "immutable finding id and unresolved status", variant="finding")),
    "work.accept": (ControlOpSpec("C", "accepted execution record id"),),
    "work.assign": (ControlOpSpec("A", "dispatch admission and active attempt guards"),),
    "work.cancel": (ControlOpSpec("C", "cancellation cascade"),),
    "work.close": (ControlOpSpec("C", "children digest"),),
    "work.create": (ControlOpSpec("A", "new unit admission", request_id=True),),
    "work.depend": (ControlOpSpec("A", "edge delta and cycle guard"),),
    "work.dispatch": (ControlOpSpec("A", "in-lock dispatch decision"),),
    "work.dispose": (ControlOpSpec("C", "anomaly subject record digest"),),
    "work.gate_replace": (ControlOpSpec("C", "gate context and replacement definition"),),
    "work.scope_add": (ControlOpSpec("A", "append an immutable scope correction under the path rules"),),
    "work.move": (ControlOpSpec("B", "current parent"),),
    "work.promote": (ControlOpSpec("B", "current kind and parent", request_id=True),),
    "work.reclassify": (ControlOpSpec("A", "raise-only risk class"),),
    "work.reconcile": (ControlOpSpec("A", "interrupted work and transition guards"),),
    "work.redispatch": (ControlOpSpec("A", "superseded attempt and dispatch guards", request_id=True),),
    "work.staff": (ControlOpSpec("B", "role plan digest"),),
    "work.transition": (ControlOpSpec("B", "from-state seen"),),
}
