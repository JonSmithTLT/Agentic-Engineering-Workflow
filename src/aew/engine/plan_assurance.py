"""E160 admission of work that depends on an independently assessed plan."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from aew.engine import approval, gates, hierarchy, operator_decisions
from aew.engine.dispatch import Blocker, GuardRegistration
from aew.engine.requirement_ops import (
    ASSESSMENT_REQUIRES_G3,
    ASSESSMENT_UNREADABLE,
    NO_PLAN_ASSESSMENT_GATE,
    RequirementIntake,
)
from aew.errors import GateUnsatisfied, NotFound, OperatorAuthorizationRequired, UsageError
from aew.knowledge import evidence

if TYPE_CHECKING:
    from aew.engine.base import Kernel


POLICY_KEY = "require_plan_assessment"
PREPARATORY = frozenset({"investigator", "researcher", "planner"})
# Dispatch waits on the operator: a plan the Lead accepted alone whose assessment does not say requires_g3: false, or
# whose class in effect rose to 1 or more where the gates require no plan assessment (``PlanAssurance.operator_hold``).
OPERATOR_CONFIRMATION_REQUIRED = "PLAN_OPERATOR_CONFIRMATION_REQUIRED"


def waits_for_operator(unit: dict[str, Any], record: dict[str, Any]) -> bool:
    """Whether ``unit``'s accepted plan, which a Lead session accepted alone (``lead_alone``), waits on the operator
    because ``record``, the assessment that counts for it, does not say ``requires_g3: false``. A plan with no such
    mark (the operator's own acceptance, one they confirmed, a parent's, or one accepted before the mark existed)
    never waits here."""
    if (unit.get("plan") or {}).get("lead_alone") is not True:
        return False
    return ((record.get("assessment") or {}).get("risk_class") or {}).get("requires_g3") is not False


class PlanAssurance:
    def __init__(self, kernel: Kernel) -> None:
        self.k = kernel

    def dispatch_guards(self) -> list[GuardRegistration]:
        return [GuardRegistration("plan.assessment", self.dispatch_blockers)]

    def dispatch_blockers(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> list[Blocker]:
        """Check the subject and its ancestors at the point that new execution authority is granted. A plan the Lead
        accepted alone that waits on the operator (:meth:`operator_hold`) is refused whatever the gate policy and the
        class; the assessment the gates require is checked from Class 1."""
        archetype = facts["archetype"]
        if archetype in PREPARATORY or archetype in {"reviewer", "verifier"}:
            return []
        blockers = self.operator_blockers(state, work_id)
        if not self.k.policy("gates").get(POLICY_KEY):
            return blockers
        for subject in [*hierarchy.ancestors(state, work_id), work_id]:
            effective_class = gates.effective_class(state, subject)
            if effective_class == 0:
                continue
            unit = state["work"][subject]
            plan = unit.get("plan")
            if evidence.plan_binding(plan) is None:
                blockers.append(Blocker("PLAN_ASSESSMENT_REQUIRED",
                                        f"{subject} needs an accepted plan before it can be assessed",
                                        {"work_id": subject, "plan_revision": None}))
                continue
            records, problems = evidence.scan(self.k.aew_root, subject)
            if problems:
                blockers.append(Blocker("PLAN_ASSESSMENT_UNREADABLE",
                                        f"{subject}'s plan assessment evidence has integrity problems",
                                        {"work_id": subject, "problems": problems}))
                continue
            record = evidence.counting_assessment(records, plan)
            if record is None:
                command, arguments = evidence.assessor_call(subject, "the accepted plan needs independent assessment")
                blockers.append(Blocker("PLAN_ASSESSMENT_REQUIRED",
                                        f"{subject} needs an independent assessment of its accepted plan; "
                                        f"dispatch it with `{command}` and the arguments in these details",
                                        {"work_id": subject, "plan_revision": evidence.plan_binding(plan),
                                         "arguments": arguments}))
                continue
            if not self._requirements_match(state, subject, record):
                blockers.append(Blocker("PLAN_ASSESSMENT_REQUIRED",
                                        f"{subject}'s requirements have changed since assessment; "
                                        "revise the plan and assess the new revision against the current trace",
                                        {"work_id": subject, "assessment": record["id"],
                                         "plan_revision": record["plan_revision"]}))
                continue
            blockers.extend(self.assessment_blockers(unit, subject, effective_class, record))
        return blockers

    def operator_hold(self, state: dict[str, Any], work_id: str) -> dict[str, Any] | None:
        """Why ``work_id``'s accepted plan, which a Lead session accepted alone, waits on the operator now, or None:
        ``needs`` is ``assessment_unreadable`` (no ``assessment``) while any of its evidence fails its integrity check,
        so no assessment can be read to lift it; ``assessment_requires_g3`` with the ``assessment`` that says so
        (:meth:`operator_wait`); or ``no_plan_assessment_gate`` (no ``assessment``) where its class in effect rose to 1
        or more after the acceptance, by a reclassification or a parent's minimum, and the gates require no
        assessment that could check it."""
        unit = state["work"][work_id]
        if (unit.get("plan") or {}).get("lead_alone") is not True:
            return None
        if evidence.scan(self.k.aew_root, work_id)[1]:
            return {"needs": ASSESSMENT_UNREADABLE, "assessment": None}
        record = self.operator_wait(state, work_id)
        if record is not None:
            return {"needs": ASSESSMENT_REQUIRES_G3, "assessment": record}
        if gates.effective_class(state, work_id) >= 1 and not self.k.policy("gates").get(POLICY_KEY):
            return {"needs": NO_PLAN_ASSESSMENT_GATE, "assessment": None}
        return None

    def operator_blockers(self, state: dict[str, Any], work_id: str) -> list[Blocker]:
        """The refusal of dispatch on a plan that waits on the operator (:meth:`operator_hold`), at any class."""
        hold = self.operator_hold(state, work_id)
        if hold is None:
            return []
        unit = state["work"][work_id]
        revision = int(unit["plan"]["accepted"])
        ask = operator_decisions.command(operator_decisions.PLAN, work_id, revision)
        record = hold["assessment"]
        if record is not None:
            why = "its assessment does not say requires_g3: false"
            details = {"assessment": record["id"], "plan_revision": record["plan_revision"],
                       "requires_g3": ((record["assessment"].get("risk_class") or {}).get("requires_g3"))}
        elif hold["needs"] == ASSESSMENT_UNREADABLE:
            why = "its assessment evidence cannot be read (a record fails its integrity check)"
            details = {"assessment": None, "plan_revision": evidence.plan_binding(unit["plan"])}
        else:
            why = (f"it is Class {gates.effective_class(state, work_id)} in effect now and the gates require no plan "
                   "assessment that could check it")
            details = {"assessment": None, "plan_revision": evidence.plan_binding(unit["plan"])}
        return [Blocker(
            OPERATOR_CONFIRMATION_REQUIRED,
            f"{work_id}'s plan v{revision} was the Lead's own acceptance, and {why}, so it waits for the operator: "
            f"tell the operator it waits for them to run `{ask}` at their own terminal, then accept plan v{revision} "
            "again", {"work_id": work_id, **details, "needs": hold["needs"], "ask_operator": ask})]

    def operator_wait(self, state: dict[str, Any], work_id: str) -> dict[str, Any] | None:
        """The assessment that makes ``work_id``'s accepted plan wait on the operator (:func:`waits_for_operator`), or
        None: none counts for it yet, its evidence cannot be read, or it says ``requires_g3: false``."""
        unit = state["work"][work_id]
        if evidence.plan_binding(unit.get("plan")) is None:
            return None
        records, problems = evidence.scan(self.k.aew_root, work_id)
        record = None if problems else evidence.counting_assessment(records, unit.get("plan"))
        return record if record is not None and waits_for_operator(unit, record) else None

    def operator_waits(self, state: dict[str, Any]) -> list[dict[str, Any]]:
        """Each unfinished Ticket whose plan waits on the operator now (:meth:`operator_wait`), as the checkpoint AEW
        posts for it: AEW's summary (``plan_summary.render_wait``, from the unit and the sealed assessment, so the
        same bytes each time it is read), its SHA-256, and a ``key`` naming the plan revision and the assessment, so
        the wake posts it once."""
        from aew.engine import plan_summary

        found = []
        for work_id, unit in sorted((state.get("work") or {}).items()):
            if (unit.get("plan") or {}).get("lead_alone") is not True or unit.get("state") in hierarchy.TERMINAL:
                continue
            record = self.operator_wait(state, work_id)
            if record is None:
                continue
            revision = int(unit["plan"]["accepted"])
            ask = operator_decisions.command(operator_decisions.PLAN, work_id, revision)
            summary = plan_summary.render_wait(work_id=work_id, unit=unit, assessment=record, ask_operator=ask)
            found.append({"work_id": work_id, "change": "Plan waits on the operator",
                          "next": f"Tell the operator it waits for them to run `{ask}`.",
                          "key": f"{work_id}@{revision}@{record['id']}", "revision": state["revision"],
                          "summary": summary["text"], "summary_sha256": summary["sha256"]})
        return found

    def _requirements_match(self, state: dict[str, Any], work_id: str, record: dict[str, Any]) -> bool:
        intake = RequirementIntake(self.k)
        current = intake.scoped_inputs(state, work_id)
        if current is None and intake.ticket_has_intake(state, work_id):
            return False
        return (current or {}).get("digest") == record.get("assessment_requirements_sha256")

    @staticmethod
    def assessment_blockers(
        unit: dict[str, Any], work_id: str, effective_class: int, record: dict[str, Any],
    ) -> list[Blocker]:
        assessment = record["assessment"]
        details = {"work_id": work_id, "assessment": record["id"], "plan_revision": record["plan_revision"]}
        risk = assessment.get("risk_class")
        if risk is None or "requires_g3" not in risk:
            return [Blocker("PLAN_ASSESSMENT_REQUIRED",
                            f"{work_id}'s assessment predates the independent risk classification; "
                            "propose and assess a new plan revision", details)]
        blockers: list[Blocker] = []
        disposition = unit.get("plan_assessment_disposition") or {}
        if (disposition.get("assessment") != record["id"]
                or disposition.get("assessment_integrity") != record["integrity"]):
            disposition = {}
        minimum_class = disposition.get("risk_class", risk["minimum"])
        if effective_class < minimum_class:
            blockers.append(Blocker("PLAN_CLASS_TOO_LOW", f"{work_id}'s assessment requires Class {minimum_class}",
                                    {**details, "class": effective_class, "minimum_class": minimum_class}))
        dismissed = set(disposition.get("dismissed_findings", []))
        findings = [finding["id"] for finding in assessment["findings"]
                    if finding["required"] and finding["id"] not in dismissed]
        if findings:
            blockers.append(Blocker("PLAN_ASSESSMENT_FINDINGS", f"{work_id}'s plan has open material findings",
                                    {**details, "findings": findings}))
        return blockers

    def approval_subject(self, work_id: str, assessment_id: str) -> dict[str, Any]:
        subject = self._approval_subject(self.k.store.current(), work_id)
        if subject is None or subject["assessment_id"] != assessment_id:
            raise GateUnsatisfied(f"{assessment_id} is not the current assessment of {work_id}")
        return subject

    def _approval_subject(self, state: dict[str, Any], work_id: str) -> dict[str, Any] | None:
        unit = state["work"].get(work_id)
        if unit is None:
            raise NotFound(f"no work unit {work_id}")
        records, problems = evidence.scan(self.k.aew_root, work_id)
        record = evidence.counting_assessment(records, unit.get("plan"))
        if problems or record is None or not self._requirements_match(state, work_id, record):
            return None
        subject = {"assessment_id": record["id"], "assessment_integrity": record["integrity"],
                   "plan_revision": record["plan_revision"], "class": gates.effective_class(state, work_id),
                   "assessment": record["assessment"], "disposition": unit.get("plan_assessment_disposition")}
        return {**subject, "binding": approval.digest(subject)}

    def decide(
        self, *, work_id: str, assessment_id: str, reason: str, authorization: dict[str, str] | None,
        risk_class: int | None = None, dismiss: str | None = None, binding: str | None = None,
    ) -> dict[str, Any]:
        """Record the operator's disposition of a current assessment, without editing the assessor's evidence."""
        if (risk_class is None) == (dismiss is None) or not reason.strip():
            raise UsageError("give a reason and choose either the risk class or one material finding to dismiss")
        if risk_class is not None and (type(risk_class) is not int or not 1 <= risk_class <= 4):
            raise UsageError("the adjudicated class must be between 1 and 4")
        with self.k.operator_txn(authorization, "plan.assessment_decide", reason=reason) as ctx:
            subject = self._approval_subject(ctx.state, work_id)
            current_binding = subject["binding"] if subject and subject["assessment_id"] == assessment_id else None
            approval.compare("plan.assessment_decide", assessment_id, binding, current_binding, work_id=work_id)
            assert subject is not None
            unit = ctx.state["work"][work_id]
            assessment = subject["assessment"]
            risk = assessment.get("risk_class") or {}
            minimum = risk.get("minimum")
            if minimum is None:
                raise GateUnsatisfied(f"{assessment_id} has no independent risk classification")
            current = subject["class"]
            # The G3 endpoint's currently adopted action set carries steering mode only. A local terminal
            # decision must never substitute for a protected class on either side of a dispute.
            if risk.get("requires_g3") is not False or max(current, minimum, risk_class or 0) >= 3:
                raise OperatorAuthorizationRequired("this assessment decision requires a G3 action binding",
                                                    reason="plan_assessment_g3_required")
            if dismiss is not None and not any(f["id"] == dismiss and f["required"]
                                               for f in assessment["findings"]):
                raise NotFound(f"{assessment_id} has no material finding {dismiss}")
            previous = unit.get("plan_assessment_disposition") or {}
            integrity = subject["assessment_integrity"]
            context: dict[str, Any] = {"assessment": assessment_id, "assessment_integrity": integrity}
            if previous.get("assessment") == assessment_id and previous.get("assessment_integrity") == integrity:
                context.update(previous)
            if risk_class is not None:
                context["risk_class"] = risk_class
                choice = f"class {risk_class}"
            else:
                assert dismiss is not None
                dismissed: set[str] = set(context.get("dismissed_findings", []))
                context["dismissed_findings"] = sorted(dismissed | {dismiss})
                choice = f"dismissed {dismiss}"
            decision = self.k.new_decision(
                ctx, "plan_assessment_disposition", f"{work_id} {assessment_id}: {choice}", work_unit=work_id,
                evidence_refs=[f"{assessment_id}@record:{integrity}"], reason=reason,
            )
            context["decision"] = decision
            unit["plan_assessment_disposition"] = context
            ctx.summary = f"{work_id} assessment disposition recorded"
        return {"ok": True, "decision": decision, "revision": ctx.session.committed_revision}
