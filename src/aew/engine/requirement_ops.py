"""F8's durable intake record. Planning and dispatch consume the same requirement IDs."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from aew.engine import approval, assurance, gates, hierarchy
from aew.engine.dispatch import Blocker, GuardRegistration
from aew.engine.scope_ops import effective_meta
from aew.errors import (
    AEWError,
    GateUnsatisfied,
    IllegalTransition,
    IntegrityError,
    NotFound,
    OperatorAuthorizationRequired,
    ValidationFailed,
)
from aew.knowledge import evidence, requirements
from aew.policy.guardrails import ALWAYS_PROTECTED
from aew.util import glob_any, load_yaml, parse_frontmatter, sha256_bytes, sha256_text
from aew.workspace import git

if TYPE_CHECKING:
    from aew.engine.base import Kernel
    from aew.engine.ports import ArchivePort


class RequirementIntake:
    def __init__(self, kernel: Kernel, *, archive: ArchivePort | None = None) -> None:
        self.k = kernel
        self.archive = archive  # the finished Tickets' records, which only ``coverage`` reads

    def offered(self) -> bool:
        """The staged surface is only offered from an adopted gate policy that can still be read."""
        try:
            raw, pin = self.k.policy_bytes_with_pin("gates")
            if pin is None:
                return False
            policy = load_yaml(raw.decode("utf-8"), source="adopted gate policy")
        except (AEWError, OSError, UnicodeError):
            return False
        return isinstance(policy, dict) and policy.get("requirements_intake") is True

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
        archetype = facts["archetype"]
        if archetype in {"reviewer", "verifier"}:
            return []
        objective = self.objective(state, work_id)
        intake = state["work"][objective].get("requirements_intake")
        if intake is None:
            return []
        trace = state["work"][work_id].get("requirement_trace")
        if trace is None and archetype in {"investigator", "researcher", "planner"}:
            return []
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
        unit = state["work"][work_id]
        intake = state["work"][objective].get("requirements_intake") or {}
        pointer = intake.get("draft")
        trace = unit.get("requirement_trace")
        questions = intake.get("questions") or []
        blockers = []
        if trace and pointer and self.current_trace(unit, objective, trace, pointer):
            blockers = [record["id"] for record in requirements.open_questions(trace["requirements"], questions)]
        return {"work_id": work_id, "objective": objective, "draft": pointer,
                "plan_revision": evidence.plan_binding(unit.get("plan")),
                "requirements": self.items(pointer) if pointer else [],
                "brief": self.read_pinned(pointer["brief"], pointer["brief_sha256"]).decode() if pointer else None,
                "questions": questions, "trace": trace, "blocking_questions": blockers,
                "approval": intake.get("approval"), "verification": self.verification(state, work_id, unit),
                "coverage": self.coverage(state, objective) if pointer else None}

    def coverage(self, state: dict[str, Any], objective: str) -> dict[str, Any]:
        """Which Ticket services each current requirement, read from the Tickets' own traces.

        A Ticket services the requirements its trace names only while that trace is current (the test dispatch uses),
        and never once CANCELLED. Per requirement, the strongest servicing Ticket gives its status: ``verified`` (a
        DONE Ticket with an accepted passing verification claim for it), ``delivered`` (a DONE Ticket without one),
        ``in_progress`` (an open Ticket), ``stale`` (only traces that are no longer current name it) or
        ``unserviced``; ``unserviced`` lists the last two, since neither is serviced. Currency is the whole trace's,
        so changing one requirement's text leaves every requirement on that Ticket's trace ``stale`` there; a finished
        Ticket cannot be traced again, so a new Ticket carries them back. The Lead's own labels and titles play no
        part. Reading this changes no gate or dispatch.
        """
        if self.archive is None:
            raise TypeError("coverage reads finished Tickets, so RequirementIntake needs the archive")
        draft = state["work"][objective]["requirements_intake"]["draft"]
        items = self.items(draft)
        rows: dict[str, list[dict[str, Any]]] = {item["id"]: [] for item in items}
        untraced: list[str] = []
        stale: list[str] = []
        hot = [objective, *hierarchy.descendants(state, objective)]
        units = [(work_id, state["work"][work_id]) for work_id in hot]
        parents = list(hot)
        while parents:
            for work_id, unit in self.archive.archived_children(state, parents.pop()):
                units.append((work_id, unit))
                if unit["kind"] != "ticket":
                    parents.append(work_id)
        for work_id, unit in sorted(units, key=lambda pair: pair[0]):
            if unit["kind"] != "ticket" or unit["state"] == "CANCELLED":
                continue
            trace = unit.get("requirement_trace")
            if trace is None:
                if unit["state"] not in hierarchy.TERMINAL:
                    untraced.append(work_id)
                continue
            current = self.current_trace(unit, objective, trace, draft)
            if not current and unit["state"] not in hierarchy.TERMINAL:
                stale.append(work_id)
            passing: dict[str, list[dict[str, Any]]] = {}
            if current and unit["state"] == "DONE":
                proof = self._verification(work_id, unit, self._scope(state, objective, unit))
                if proof is not None:
                    passing = {identifier: [claim for claim in claims if claim["result"] == "pass"]
                               for identifier, claims in proof["accepted_claims"].items()}
            for identifier in trace["requirements"]:
                if identifier not in rows:
                    continue
                status = ("stale" if not current else "in_progress" if unit["state"] != "DONE"
                          else "verified" if passing.get(identifier) else "delivered")
                rows[identifier].append({"work_id": work_id, "state": unit["state"], "status": status})
        order = ("verified", "delivered", "in_progress", "stale")
        requirements_out = []
        for item in items:
            tickets = rows[item["id"]]
            found = {ticket["status"] for ticket in tickets}
            status = next((name for name in order if name in found), "unserviced")
            requirements_out.append({"id": item["id"], "status": status, "tickets": tickets})
        return {"baseline": draft["digest"], "version": draft["version"], "requirements": requirements_out,
                "unserviced": [row["id"] for row in requirements_out if row["status"] in {"stale", "unserviced"}],
                "untraced_tickets": untraced, "stale_tickets": stale}

    def decomposition_findings(self, state: dict[str, Any], parent: str) -> list[dict[str, Any]]:
        """Plan-lint warnings for a parent from its objective's coverage: requirements no Ticket services (on the
        objective only), and open Tickets below ``parent`` with no trace or a stale one. Empty without an intake."""
        objective = self.objective(state, parent)
        if (state["work"][objective].get("requirements_intake") or {}).get("draft") is None:
            return []
        coverage = self.coverage(state, objective)
        below = set(hierarchy.descendants(state, parent))
        out: list[dict[str, Any]] = []
        if parent == objective:
            missing = [row["id"] for row in coverage["requirements"] if row["status"] == "unserviced"]
            if missing:
                out.append({"code": "LINT_REQUIREMENT_UNCOVERED", "severity": "warning",
                            "message": f"no Ticket's trace names {missing}", "requirements": missing})
        untraced = [work_id for work_id in coverage["untraced_tickets"] if work_id in below]
        if untraced:
            out.append({"code": "LINT_CHILD_UNTRACED", "severity": "warning",
                        "message": f"open Ticket(s) {untraced} trace no requirement", "work_ids": untraced})
        stale = [work_id for work_id in coverage["stale_tickets"] if work_id in below]
        if stale:
            out.append({"code": "LINT_CHILD_TRACE_STALE", "severity": "warning",
                        "message": f"open Ticket(s) {stale} have a trace that is no longer current",
                        "work_ids": stale})
        return out

    def current_trace(
        self, unit: dict[str, Any], objective: str, trace: dict[str, Any], draft: dict[str, Any],
    ) -> bool:
        if trace["objective"] != objective or trace["plan_revision"] != evidence.plan_binding(unit.get("plan")):
            return False
        return trace["item_digests"] == requirements.item_digests(trace["requirements"], self.items(draft))

    def items(self, pointer: dict[str, Any]) -> list[dict[str, str]]:
        raw = self.read_pinned(pointer["path"], pointer["digest"])
        return json.loads(raw)["requirements"]

    def ticket_has_intake(self, state: dict[str, Any], work_id: str) -> bool:
        if state["work"][work_id]["kind"] != "ticket":
            return False
        objective = self.objective(state, work_id)
        return state["work"][objective].get("requirements_intake") is not None

    def scoped_inputs(self, state: dict[str, Any], work_id: str) -> dict[str, Any] | None:
        """Only this Ticket's current inputs. A parent never acquires its child traces here."""
        unit = state["work"][work_id]
        if unit["kind"] != "ticket" or unit.get("requirement_trace") is None:
            return None
        return self._scope(state, self.objective(state, work_id), unit)

    def _scope(self, state: dict[str, Any], objective: str, unit: dict[str, Any]) -> dict[str, Any] | None:
        trace = unit["requirement_trace"]
        intake = state["work"][objective].get("requirements_intake") or {}
        draft = intake.get("draft")
        if draft is None or not self.current_trace(unit, objective, trace, draft):
            return None
        ids = set(trace["requirements"])
        available = self.items(draft)
        items = sorted((item for item in available if item["id"] in ids), key=lambda item: item["id"])
        questions = []
        for question in intake.get("questions", []):
            linked = sorted(ids.intersection(question["requirements"]))
            if not linked:
                continue
            matches = (question["baseline"] == draft["digest"] or
                       question.get("item_digests") == requirements.item_digests(question["requirements"], available))
            questions.append({"id": question["id"], "requirements": linked, "question": question["question"],
                              "answer": question["answer"], "basis": "current" if matches else "historical"})
        scope = {"objective": objective, "requirements": items, "questions": questions}
        return {**scope, "digest": approval.digest(scope)}

    def verifier_inputs(self, state: dict[str, Any], work_id: str) -> dict[str, Any]:
        scope = self.scoped_inputs(state, work_id)
        if scope is None:
            raise GateUnsatisfied(f"{work_id} needs a current requirements trace before verification",
                                  reason="requirement_trace_stale", work_id=work_id)
        unresolved = [question["id"] for question in scope["questions"] if question["answer"] is None]
        if unresolved:
            raise GateUnsatisfied(f"{work_id}'s verification depends on open requirements questions",
                                  reason="requirement_question_open", work_id=work_id, questions=unresolved)
        return scope

    def verification(self, state: dict[str, Any], work_id: str, unit: dict[str, Any]) -> dict[str, Any] | None:
        return self._verification(work_id, unit, self.scoped_inputs(state, work_id))

    def _verification(
        self, work_id: str, unit: dict[str, Any], scope: dict[str, Any] | None,
    ) -> dict[str, Any] | None:
        if scope is None or not unit["mutating"]:
            return None
        rows: dict[str, list[dict[str, Any]]] = {item["id"]: [] for item in scope["requirements"]}
        refs = {ref["id"]: ref["sha256"] for ref in unit.get("evidence", []) if ref["kind"] == "verification"}
        records, problems = evidence.scan(self.k.aew_root, work_id) if refs else ([], [])
        plan = evidence.plan_binding(unit.get("plan"))
        for record in records:
            if (refs.get(record["id"]) != record["_sha256"] or record.get("plan_revision") != plan
                    or record.get("verification_requirements_sha256") != scope["digest"]):
                continue
            for claim in record["verification"]["claims"]:
                for identifier in claim.get("requirements", []):
                    rows[identifier].append({"evidence": record["id"], "result": claim["result"],
                                             "snapshot": record["evaluated_snapshot"]["relevant_inputs_fingerprint"],
                                             "checks": claim.get("checks", [])})
        return {"digest": scope["digest"], "accepted_claims": rows, "integrity_problems": problems}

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
            version = previous.get("version", 0) + 1
            body, digest = requirements.baseline(objective, version, items)
            open_ids = {identifier for question in intake.get("questions", []) if question["answer"] is None
                        for identifier in question["requirements"]}
            unbound = [question for question in intake.get("questions", []) if "item_digests" not in question
                       and question["baseline"] == previous["digest"]]
            previous_items = self.items(previous) if open_ids or unbound else []
            if open_ids:
                before = requirements.item_digests(sorted(open_ids), previous_items)
                after = requirements.item_digests(sorted(open_ids), items)
                if before != after:
                    raise GateUnsatisfied("answer questions before changing or removing their requirements",
                                          requirements=sorted(identifier for identifier in open_ids
                                                              if before.get(identifier) != after.get(identifier)))
            for question in unbound:
                question["item_digests"] = requirements.item_digests(question["requirements"], previous_items)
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

    def trace(
        self, *, token: str, work_id: str, digest: str | None, identifiers: Sequence[str],
        plan_revision: dict[str, Any], reason: str,
    ) -> dict[str, Any]:
        with self.k.lead_txn(token, "requirements.trace", reason=reason) as ctx:
            objective = self.objective(ctx.state, work_id)
            unit = ctx.state["work"][work_id]
            if unit["kind"] != "ticket" or unit["state"] in hierarchy.TERMINAL:
                raise IllegalTransition("a trace belongs to an active Ticket")
            pointer = self._draft(ctx.state, objective, digest, "requirements.trace")
            plan = evidence.plan_binding(unit.get("plan"))
            if plan is None:
                raise GateUnsatisfied("accept the Ticket plan before binding its requirements trace")
            if plan != plan_revision:
                raise GateUnsatisfied("the Ticket's accepted plan changed before the trace was recorded",
                                      reason="plan_revision_changed", plan_revision=plan)
            items = self.items(pointer)
            linked = requirements.trace_ids(identifiers, items)
            trace = {"objective": objective, "baseline": pointer["digest"], "requirements": linked,
                     "plan_revision": plan, "item_digests": requirements.item_digests(linked, items)}
            unit["requirement_trace"] = trace
            ctx.summary = f"{work_id} traced to requirements v{pointer['version']}"
        return {**trace, "revision": ctx.session.committed_revision}

    def ask(
        self, *, token: str, objective: str, digest: str | None, identifiers: Sequence[str], question: str,
        recommendation: str, alternatives: Sequence[str], reason: str,
    ) -> dict[str, Any]:
        if not question.strip() or not recommendation.strip() or not reason.strip() or not alternatives or not all(
            alternative.strip() for alternative in alternatives
        ):
            raise ValidationFailed("include the question, why it matters, a recommendation, and alternatives")
        with self.k.lead_txn(token, "requirements.ask", reason=reason) as ctx:
            pointer = self._draft(ctx.state, objective, digest, "requirements.ask")
            intake = ctx.state["work"][objective]["requirements_intake"]
            questions = intake.setdefault("questions", [])
            available = self.items(pointer)
            linked = requirements.trace_ids(identifiers, available)
            for record in questions:
                if record["answer"] is None and set(record["requirements"]) == set(linked):
                    raise GateUnsatisfied("there is already an open question for these requirements",
                                          question=record["id"])
            record = {"id": f"Q-{len(questions) + 1}", "baseline": pointer["digest"],
                      "requirements": linked, "item_digests": requirements.item_digests(linked, available),
                      "question": question,
                      "recommendation": recommendation, "alternatives": list(alternatives), "reason": reason,
                      "answer": None}
            questions.append(record)
            ctx.summary = f"{objective} {record['id']} asks about {', '.join(linked)}"
        return {**record, "objective": objective, "revision": ctx.session.committed_revision}

    def answer(
        self, *, objective: str, digest: str | None, question_id: str, answer: str,
        authorization: dict[str, str] | None,
    ) -> dict[str, Any]:
        if not answer.strip():
            raise ValidationFailed("the answer must not be empty")
        with self.k.operator_txn(authorization, "requirements.answer") as ctx:
            unit = ctx.state["work"].get(objective) or {}
            intake = unit.get("requirements_intake") or {}
            record = next((item for item in intake.get("questions", []) if item["id"] == question_id), None)
            if record is None:
                raise NotFound(f"{objective} has no question {question_id}")
            if record["answer"] is not None:
                raise IllegalTransition(f"{objective} {question_id} was already answered")
            approval.compare("requirements.answer", f"{objective}/{question_id}", digest, record["baseline"],
                             next_step="Read the question and pass its opening digest.")
            self.items(intake["draft"])
            decision = self.k.new_decision(
                ctx, "requirements_answer", f"{objective} {question_id} answered", work_unit=objective,
                evidence_refs=[f"{objective}/{question_id}@record:{record['baseline']}"], body=answer,
            )
            record["answer"] = {"text": answer, "decision": decision, "baseline": record["baseline"]}
            ctx.summary = f"{objective} {question_id} answered"
        return {"decision": decision, "objective": objective, "question": question_id,
                "revision": ctx.session.committed_revision}

    def approve(
        self, *, objective: str, digest: str | None, authorization: dict[str, str] | None,
    ) -> dict[str, Any]:
        with self.k.operator_txn(authorization, "requirements.approve") as ctx:
            pointer = self._draft(ctx.state, objective, digest, "requirements.approve")
            effective = gates.effective_class(ctx.state, objective)
            if effective >= 3:
                raise OperatorAuthorizationRequired("this requirements approval needs a G3 action binding",
                                                    reason="requirements_g3_required")
            if effective != 2 or pointer["class"] != effective:
                raise GateUnsatisfied("record requirements at the current Class 2 tier before approving")
            self.items(pointer)  # verify the bytes the operator is authorizing
            intake = ctx.state["work"][objective]["requirements_intake"]
            if self._needs_protected_approval(ctx.state, objective):
                raise OperatorAuthorizationRequired("this requirements approval needs a G3 action binding",
                                                    reason="requirements_g3_required")
            unanswered = [question["id"] for question in intake.get("questions", []) if question["answer"] is None]
            if unanswered:
                raise GateUnsatisfied("answer the open requirements questions before approving", questions=unanswered)
            if (intake.get("approval") or {}).get("digest") == pointer["digest"]:
                raise IllegalTransition(f"{objective}'s current requirements are already approved")
            decision = self.k.new_decision(
                ctx, "requirements_approval", f"{objective} requirements v{pointer['version']} approved",
                work_unit=objective, evidence_refs=[f"{pointer['path']}@{pointer['digest']}"],
            )
            intake["approval"] = {"digest": pointer["digest"], "version": pointer["version"], "class": effective,
                                  "decision": decision, "channel": "operator-tty"}
            ctx.summary = f"{objective} requirements approval recorded"
        return {"decision": decision, "objective": objective, "digest": pointer["digest"],
                "revision": ctx.session.committed_revision}

    def _needs_protected_approval(self, state: dict[str, Any], objective: str) -> bool:
        """Screen the scopes, class floors and current independent assessments before recording a receipt."""
        active = [work_id for work_id in [objective, *hierarchy.descendants(state, objective)]
                  if state["work"][work_id]["state"] not in hierarchy.TERMINAL]
        if any(gates.effective_class(state, work_id) >= 3 or
               ((state["work"][work_id].get("policy") or {}).get("min_descendant_class") or 0) >= 3
               for work_id in active):
            return True
        for work_id in active:
            plan = state["work"][work_id].get("plan")
            if evidence.plan_binding(plan) is None:
                continue
            records, problems = evidence.scan(self.k.aew_root, work_id)
            if problems:
                raise GateUnsatisfied(f"{work_id}'s assessment evidence has integrity problems", problems=problems)
            current = evidence.counting_assessment(records, plan)
            risk = (current or {}).get("assessment", {}).get("risk_class") or {}
            if risk.get("minimum", 0) >= 3 or risk.get("requires_g3") is True:
                return True
        mutating = [state["work"][work_id] for work_id in active if state["work"][work_id]["mutating"]]
        if not mutating:
            return False
        policy = self.k.policy("guardrails")
        protected = [*ALWAYS_PROTECTED, *policy.get("protected_paths", []),
                     *(path for trigger in policy.get("review_triggers", []) for path in trigger["paths"])]
        commit = self.k.authoritative_commit()
        files = (git.out("ls-tree", "-r", "--name-only", "-z", commit, cwd=self.k.repo_root).split("\0")
                 if commit else [])
        for unit in mutating:
            text = self.read_pinned(unit["record"], unit["record_sha256"]).decode()
            meta, _ = parse_frontmatter(text, source=unit["record"])
            scope = (effective_meta(meta, unit).get("scope") or {}).get("paths", [])
            plan = unit.get("plan")
            affected: list[str] = []
            if plan:
                text = self.read_pinned(plan["path"], plan["sha256"]).decode()
                plan_meta, _ = parse_frontmatter(text, source=plan["path"])
                affected = list(plan_meta.get("affected_paths") or [])
            if (not scope or assurance.paths_in(protected, scope, [*files, *scope])
                    or any(glob_any(path, protected) for path in affected)):
                return True
        return False

    @staticmethod
    def _draft(state: dict[str, Any], objective: str, digest: str | None, op: str) -> dict[str, Any]:
        unit = state["work"].get(objective)
        if unit is None:
            raise NotFound(f"no work unit {objective}")
        pointer = (unit.get("requirements_intake") or {}).get("draft")
        approval.compare(op, objective, digest, pointer["digest"] if pointer else None,
                         next_step=f"Read `aew requirements show {objective}` and use the current digest.")
        assert pointer is not None
        return pointer
