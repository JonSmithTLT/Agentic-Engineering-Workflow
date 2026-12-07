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

# Why a Ticket's plan acceptance from a Lead session still needs the operator's confirmation
# (``RequirementIntake.plan_confirmation_trigger``): stable reason codes, which the refusal and tests read.
PROTECTED_PATH = "protected_path"
NO_DECLARED_SCOPE = "no_declared_scope"
ASSESSMENT_REQUIRES_G3 = "assessment_requires_g3"
ASSESSMENT_UNREADABLE = "assessment_unreadable"
# Why a Ticket plan stays the operator's where the Lead's own acceptance could not be backed
# (``WorkCommands.confirmation_needed``).
NO_PLAN_ASSESSMENT_GATE = "no_plan_assessment_gate"
NO_SUMMARY_CHANNEL = "no_summary_channel"


def _prefix_reached(protected: list[str], scope: list[str]) -> bool:
    """Whether a scope pattern covers the literal prefix of a protected glob (its text before the first ``*``, ``?``
    or ``[``): such a scope can create a file the glob protects, though no tracked file matches it yet. A glob that
    starts with a wildcard (``**/*.pem``) has no prefix, so any scope pattern with a wildcard of its own reaches it."""
    for pattern in protected:
        cut = min((i for i, c in enumerate(pattern) if c in "*?["), default=None)
        if cut == 0 and any(c in glob for glob in scope for c in "*?["):
            return True
        if cut and glob_any(pattern[:cut] + "_", scope):
            return True
    return False


class RequirementIntake:
    def __init__(self, kernel: Kernel) -> None:
        self.k = kernel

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
                "approval": intake.get("approval"), "verification": self.verification(state, work_id, unit)}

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
        trace = unit.get("requirement_trace")
        if unit["kind"] != "ticket" or trace is None:
            return None
        objective = self.objective(state, work_id)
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
        scope = self.scoped_inputs(state, work_id)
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
            risk = self._assessment_risk(work_id, state["work"][work_id].get("plan")) or {}
            if risk.get("minimum", 0) >= 3 or risk.get("requires_g3") is True:
                return True
        mutating = [state["work"][work_id] for work_id in active if state["work"][work_id]["mutating"]]
        if not mutating:
            return False
        protected, files = self._protected_paths()
        return any(self._scope_trigger(unit, unit.get("plan"), protected, files) for unit in mutating)

    def plan_confirmation_trigger(self, state: dict[str, Any], work_id: str, plan: dict[str, Any]) -> str | None:
        """Why accepting ``plan`` (a proposed revision of the Ticket ``work_id``: its ``revision``, ``path`` and
        ``sha256``) from a Lead session still needs the operator's confirmation, or None. The screen above, applied to
        this one Ticket and to the plan it would accept, without its class floor:

        - ``assessment_requires_g3`` (:meth:`g3_latched`): the newest assessment that counts for any revision of the
          Ticket does not say ``requires_g3: false``;
        - ``assessment_unreadable``: the Ticket's evidence has integrity problems, so that cannot be read;
        - ``no_declared_scope``: a mutating Ticket that declares no scope;
        - ``protected_path``: a mutating Ticket whose scope, or this plan's affected paths, reach a protected path
          (the guardrails' protected paths and review-trigger paths)."""
        unit = state["work"][work_id]
        latched = self.g3_latched(work_id, unit)
        if latched is not None:
            return latched
        if not unit["mutating"]:
            return None
        protected, files = self._protected_paths()
        proposed = {"accepted": plan["revision"], "path": plan["path"], "sha256": plan["sha256"]}
        return self._scope_trigger(unit, proposed, protected, files, prefixes=True)

    def g3_latched(self, work_id: str, unit: dict[str, Any]) -> str | None:
        """``assessment_requires_g3`` while the newest assessment that counts for a revision of ``unit`` (the highest
        revision that has one, whatever its status now) does not say ``requires_g3: false``: a later revision clears
        it only by its own assessment saying false. ``assessment_unreadable`` when the unit's evidence has integrity
        problems. None otherwise."""
        records, problems = evidence.scan(self.k.aew_root, work_id)
        if problems:
            return ASSESSMENT_UNREADABLE
        newest = None
        for entry in sorted(unit.get("plans") or [], key=lambda p: int(p["revision"])):
            bound = {"accepted": entry["revision"], "path": entry["path"], "sha256": entry["sha256"]}
            newest = evidence.counting_assessment(records, bound) or newest
        if newest is None:
            return None
        risk = newest.get("assessment", {}).get("risk_class") or {}
        return None if risk.get("requires_g3") is False else ASSESSMENT_REQUIRES_G3

    def _assessment_risk(self, work_id: str, plan: dict[str, Any] | None) -> dict[str, Any] | None:
        """The risk classification of the assessment that counts for ``plan`` (``{}`` when it has none), or None when
        no assessment counts for it."""
        if evidence.plan_binding(plan) is None:
            return None
        records, problems = evidence.scan(self.k.aew_root, work_id)
        if problems:
            raise GateUnsatisfied(f"{work_id}'s assessment evidence has integrity problems", problems=problems)
        current = evidence.counting_assessment(records, plan)
        if current is None:
            return None
        return current.get("assessment", {}).get("risk_class") or {}

    def _protected_paths(self) -> tuple[list[str], list[str]]:
        """The protected paths (always protected, the guardrails' own, and every review trigger's), and the files
        tracked at the authoritative commit."""
        policy = self.k.policy("guardrails")
        protected = [*ALWAYS_PROTECTED, *policy.get("protected_paths", []),
                     *(path for trigger in policy.get("review_triggers", []) for path in trigger["paths"])]
        commit = self.k.authoritative_commit()
        files = (git.out("ls-tree", "-r", "--name-only", "-z", commit, cwd=self.k.repo_root).split("\0")
                 if commit else [])
        return protected, files

    def _scope_trigger(self, unit: dict[str, Any], plan: dict[str, Any] | None, protected: list[str],
                       files: list[str], *, prefixes: bool = False) -> str | None:
        """Why a mutating unit's scope, or ``plan``'s affected paths, need the operator: no declared scope, or a
        protected path reached; None when neither. With ``prefixes``, a protected glob no tracked file matches yet is
        reached too when a scope pattern covers its literal prefix (:func:`_prefix_reached`)."""
        text = self.read_pinned(unit["record"], unit["record_sha256"]).decode()
        meta, _ = parse_frontmatter(text, source=unit["record"])
        scope = (effective_meta(meta, unit).get("scope") or {}).get("paths", [])
        affected: list[str] = []
        if plan:
            text = self.read_pinned(plan["path"], plan["sha256"]).decode()
            plan_meta, _ = parse_frontmatter(text, source=plan["path"])
            affected = list(plan_meta.get("affected_paths") or [])
        if not scope:
            return NO_DECLARED_SCOPE
        if (assurance.paths_in(protected, scope, [*files, *scope]) or (prefixes and _prefix_reached(protected, scope))
                or any(glob_any(path, protected) for path in affected)):
            return PROTECTED_PATH
        return None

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
