"""F8's durable intake record. Planning and dispatch consume the same requirement IDs."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from aew.engine import gates, hierarchy
from aew.engine.dispatch import Blocker, GuardRegistration
from aew.errors import (
    GateUnsatisfied,
    IllegalTransition,
    IntegrityError,
    NotFound,
    OperatorAuthorizationRequired,
    ValidationFailed,
)
from aew.knowledge import evidence, requirements
from aew.util import sha256_bytes, sha256_text

if TYPE_CHECKING:
    from aew.engine.base import Kernel


class RequirementIntake:
    def __init__(self, kernel: Kernel) -> None:
        self.k = kernel

    @staticmethod
    def objective(state: dict[str, Any], work_id: str) -> str:
        if work_id not in state["work"]:
            raise NotFound(f"no work unit {work_id}")
        parents = hierarchy.ancestors(state, work_id)
        return parents[-1] if parents else work_id

    def dispatch_guards(self) -> list[GuardRegistration]:
        return [GuardRegistration("requirements.questions", self.dispatch_blockers)]

    def dispatch_blockers(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> list[Blocker]:
        """Hold only dependent execution under an objective with an intake record."""
        if facts["archetype"] in {"investigator", "researcher", "planner", "reviewer", "verifier"}:
            return []
        objective = self.objective(state, work_id)
        intake = state["work"][objective].get("requirements_intake")
        if intake is None:
            return []
        trace = state["work"][work_id].get("requirement_trace")
        draft = intake["draft"]
        if trace is None or not self.current_trace(state["work"][work_id], objective, trace, draft):
            return [Blocker("REQUIREMENT_TRACE_STALE", f"{work_id} needs a current trace to {objective}'s requirements",
                            {"work_id": work_id, "objective": objective, "baseline": draft["digest"]})]
        questions = requirements.open_questions(trace["requirements"], intake.get("questions") or [])
        return [Blocker("REQUIREMENT_QUESTION_OPEN", f"{work_id} depends on {objective} {question['id']}",
                        {"work_id": work_id, "objective": objective, "question": question["id"],
                         "requirements": sorted(set(trace["requirements"]) & set(question["requirements"]))})
                for question in questions]

    def read(self, work_id: str) -> dict[str, Any]:
        state = self.k.store.current()
        objective = self.objective(state, work_id)
        intake = state["work"][objective].get("requirements_intake") or {}
        pointer = intake.get("draft")
        trace = state["work"][work_id].get("requirement_trace")
        questions = intake.get("questions") or []
        blockers = []
        if trace and pointer and self.current_trace(state["work"][work_id], objective, trace, pointer):
            blockers = [record["id"] for record in requirements.open_questions(trace["requirements"], questions)]
        return {"work_id": work_id, "objective": objective, "draft": pointer,
                "requirements": self.items(pointer) if pointer else [],
                "brief": self.read_pinned(pointer["brief"], pointer["brief_sha256"]).decode() if pointer else None,
                "questions": questions, "trace": trace, "blocking_questions": blockers,
                "approval": intake.get("approval")}

    def current_trace(
        self, unit: dict[str, Any], objective: str, trace: dict[str, Any], draft: dict[str, Any],
    ) -> bool:
        if trace["objective"] != objective or trace["plan_revision"] != evidence.plan_binding(unit.get("plan")):
            return False
        return trace["item_digests"] == requirements.item_digests(trace["requirements"], self.items(draft))

    def items(self, pointer: dict[str, Any]) -> list[dict[str, str]]:
        raw = self.read_pinned(pointer["path"], pointer["digest"])
        return json.loads(raw)["requirements"]

    def read_pinned(self, relative: str, digest: str) -> bytes:
        try:
            raw = (self.k.aew_root / relative).read_bytes()
        except OSError as exc:
            raise IntegrityError("the requirements record cannot be read", path=relative) from exc
        if sha256_bytes(raw) != digest:
            raise IntegrityError("the requirements record no longer matches its digest", path=relative)
        return raw

    def propose(
        self, *, token: str, objective: str, items: Sequence[dict[str, str]], brief: str,
    ) -> dict[str, Any]:
        if not brief.strip():
            raise ValidationFailed("include a brief with the investigation, assumptions, and remaining questions")
        with self.k.lead_txn(token, "requirements.propose") as ctx:
            if self.objective(ctx.state, objective) != objective:
                raise IllegalTransition("propose a requirements baseline on the root objective")
            unit = ctx.state["work"][objective]
            if unit["state"] in hierarchy.TERMINAL:
                raise IllegalTransition(f"{objective} is {unit['state']}")
            intake = unit.setdefault("requirements_intake", {})
            previous = intake.get("draft") or {}
            open_ids = {identifier for question in intake.get("questions", []) if question["answer"] is None
                        for identifier in question["requirements"]}
            removed = open_ids - {item["id"] for item in items}
            if removed:
                raise GateUnsatisfied("answer questions before removing their requirements",
                                      requirements=sorted(removed))
            version = previous.get("version", 0) + 1
            body, digest = requirements.baseline(objective, version, items)
            base_path = f"work/{objective}/requirements-v{version}"
            pointer = {"version": version, "digest": digest, "path": f"{base_path}.json",
                       "brief": f"{base_path}.md", "brief_sha256": sha256_text(brief),
                       "class": gates.effective_class(ctx.state, objective)}
            ctx.session.write(pointer["path"], body)
            ctx.session.write(pointer["brief"], brief)
            ctx.refs.extend([pointer["path"], pointer["brief"]])
            intake["draft"] = pointer
            ctx.summary = f"{objective} requirements v{version} proposed"
        return {**pointer, "objective": objective, "revision": ctx.session.committed_revision}

    def trace(self, *, token: str, work_id: str, digest: str, identifiers: Sequence[str]) -> dict[str, Any]:
        with self.k.lead_txn(token, "requirements.trace") as ctx:
            objective = self.objective(ctx.state, work_id)
            unit = ctx.state["work"][work_id]
            if unit["kind"] != "ticket" or unit["state"] in hierarchy.TERMINAL:
                raise IllegalTransition("a trace belongs to an active Ticket")
            pointer = self._draft(ctx.state, objective, digest)
            plan = evidence.plan_binding(unit.get("plan"))
            if plan is None:
                raise GateUnsatisfied("accept the Ticket plan before binding its requirements trace")
            items = self.items(pointer)
            linked = requirements.trace_ids(identifiers, items)
            trace = {"objective": objective, "baseline": digest, "requirements": linked, "plan_revision": plan,
                     "item_digests": requirements.item_digests(linked, items)}
            unit["requirement_trace"] = trace
            ctx.summary = f"{work_id} traced to requirements v{pointer['version']}"
        return {**trace, "revision": ctx.session.committed_revision}

    def ask(
        self, *, token: str, objective: str, digest: str, identifiers: Sequence[str], question: str,
        recommendation: str, alternatives: Sequence[str], reason: str,
    ) -> dict[str, Any]:
        if not question.strip() or not recommendation.strip() or not reason.strip() or not alternatives or not all(
            alternative.strip() for alternative in alternatives
        ):
            raise ValidationFailed("include the question, why it matters, a recommendation, and alternatives")
        with self.k.lead_txn(token, "requirements.ask", reason=reason) as ctx:
            pointer = self._draft(ctx.state, objective, digest)
            intake = ctx.state["work"][objective]["requirements_intake"]
            questions = intake.setdefault("questions", [])
            linked = requirements.trace_ids(identifiers, self.items(pointer))
            for record in questions:
                if record["answer"] is None and set(record["requirements"]) == set(linked):
                    raise GateUnsatisfied("there is already an open question for these requirements",
                                          question=record["id"])
            record = {"id": f"Q-{len(questions) + 1}", "requirements": linked, "question": question,
                      "recommendation": recommendation, "alternatives": list(alternatives), "reason": reason,
                      "answer": None}
            questions.append(record)
            ctx.summary = f"{objective} {record['id']} asks about {', '.join(linked)}"
        return {**record, "objective": objective, "revision": ctx.session.committed_revision}

    def answer(
        self, *, objective: str, digest: str, question_id: str, answer: str, authorization: dict[str, str] | None,
    ) -> dict[str, Any]:
        if not answer.strip():
            raise ValidationFailed("the answer must not be empty")
        with self.k.operator_txn(authorization, "requirements.answer") as ctx:
            self._draft(ctx.state, objective, digest)
            intake = ctx.state["work"][objective]["requirements_intake"]
            record = next((item for item in intake.get("questions", []) if item["id"] == question_id), None)
            if record is None:
                raise NotFound(f"{objective} has no question {question_id}")
            if record["answer"] is not None:
                raise IllegalTransition(f"{objective} {question_id} was already answered")
            decision = self.k.new_decision(
                ctx, "requirements_answer", f"{objective} {question_id} answered", work_unit=objective,
                evidence_refs=[f"{objective}/{question_id}@record:{digest}"], body=answer,
            )
            record["answer"] = {"text": answer, "decision": decision, "baseline": digest}
            ctx.summary = f"{objective} {question_id} answered"
        return {"decision": decision, "objective": objective, "question": question_id,
                "revision": ctx.session.committed_revision}

    def approve(
        self, *, objective: str, digest: str, authorization: dict[str, str] | None,
    ) -> dict[str, Any]:
        with self.k.operator_txn(authorization, "requirements.approve") as ctx:
            pointer = self._draft(ctx.state, objective, digest)
            effective = gates.effective_class(ctx.state, objective)
            if effective >= 3:
                raise OperatorAuthorizationRequired("this requirements approval needs a G3 action binding",
                                                    reason="requirements_g3_required")
            if effective != 2 or pointer["class"] != effective:
                raise GateUnsatisfied("record requirements at the current Class 2 tier before approving")
            self.items(pointer)  # verify the bytes the operator is authorizing
            intake = ctx.state["work"][objective]["requirements_intake"]
            if (intake.get("approval") or {}).get("digest") == digest:
                raise IllegalTransition(f"{objective}'s current requirements are already approved")
            decision = self.k.new_decision(
                ctx, "requirements_approval", f"{objective} requirements v{pointer['version']} approved",
                work_unit=objective, evidence_refs=[f"{pointer['path']}@{digest}"],
            )
            intake["approval"] = {"digest": digest, "version": pointer["version"], "class": effective,
                                  "decision": decision, "channel": "operator-tty"}
            ctx.summary = f"{objective} requirements approval recorded"
        return {"decision": decision, "objective": objective, "digest": digest,
                "revision": ctx.session.committed_revision}

    @staticmethod
    def _draft(state: dict[str, Any], objective: str, digest: str) -> dict[str, Any]:
        unit = state["work"].get(objective)
        if unit is None:
            raise NotFound(f"no work unit {objective}")
        pointer = (unit.get("requirements_intake") or {}).get("draft")
        if pointer is None or pointer["digest"] != digest:
            raise GateUnsatisfied(f"{objective} has no current requirements baseline matching that digest",
                                  reason="requirements_revision_changed")
        return pointer
