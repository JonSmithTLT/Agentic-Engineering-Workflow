"""Non-mutating (evidence-only) Tickets: dispatch, attempts, observation workspaces, records, acceptance.

ADR-0008. The executor of a non-mutating Ticket is an investigator, researcher or planner card; its
authority comes from that archetype, never from the Ticket's label. It observes the authoritative
source through its **own** detached observation worktree (never a mutation workspace, never shared),
writes exactly one record kind (pinned at dispatch as ``expected_kind``) and never integrates anything.

Attempts are explicit (operator review 2026-09-27): each attempt owns one execute invocation, its
credential and its observation. ``work redispatch`` supersedes the attempt atomically — invocation
superseded, credential revoked, observation retired — and nothing produced by an earlier attempt can be
ingested or satisfy a gate of the current one.

Whether a consumed record is still acceptable *input* is checked at every executor dispatch, separately
from dependency satisfaction: a STALE/UNKNOWN source-bound input blocks dispatch unless it is refreshed or
acknowledged by the Lead for the current authoritative commit (``freshness``).
"""

from __future__ import annotations

from contextlib import nullcontext
from pathlib import Path
from typing import TYPE_CHECKING, Any

from aew import roles
from aew.engine import approval, transitions
from aew.engine import freshness as F
from aew.engine import gates as G
from aew.engine import hierarchy as H
from aew.engine import ref_review as R
from aew.engine.base import TxnContext
from aew.engine.dependencies import dependency_blockers, effective_edge_set
from aew.engine.dispatch import GuardRegistration as DispatchGuard
from aew.engine.dispatch import blocker_from, checked
from aew.engine.request_ids import ControlRequest
from aew.engine.requirement_ops import RequirementIntake
from aew.engine.seams import (
    GATE,
    GATE_CONTEXT,
    INGEST,
    INGEST_QUERY,
    INVOKE,
    NON_MUTATING,
    SOURCE,
    GuardRegistration,
    KindRegistration,
)
from aew.errors import (
    AEWError,
    ConcurrencyLimit,
    DependencyUnsatisfied,
    GateUnsatisfied,
    IllegalTransition,
    InputStale,
    NotFound,
    ObservationMutated,
    PermissionDenied,
    UsageError,
    ValidationFailed,
)
from aew.harness.contract import fields_command
from aew.knowledge import evidence as E
from aew.knowledge.records import format_id
from aew.maps import slices
from aew.snapshot.fingerprint import changed_paths
from aew.util import parse_frontmatter, render_frontmatter, sha256_text, utc_now
from aew.workspace import git, worktrees

if TYPE_CHECKING:
    from aew.engine.base import Kernel
    from aew.engine.ports import (
        ArchivePort,
        ContextPacksPort,
        DispatchPort,
        GatesPort,
        InputsPort,
        InvocationsPort,
        RolesPort,
        WorkCommandsPort,
        WorkUnitsPort,
    )

EXECUTE_STATES = frozenset({"ASSIGNED", "RUNNING"})
NO_GUARDRAILS = {"violations": [], "triggered_gates": [], "changed_paths": []}


def is_nm_ticket(unit: dict[str, Any]) -> bool:
    return unit["kind"] == "ticket" and not unit.get("mutating")


class Inputs:
    """Consumed non-mutating records: which inputs a unit consumes and whether each still allows a dispatch
    (ADR-0008)."""

    def __init__(self, k: Kernel) -> None:
        self.k = k

    def same_source(self, observed: str | None, current: str | None) -> bool:
        """The engineering source at two commits is identical (AEW's own files excluded)."""
        if not observed or not current:
            return False
        if observed == current:
            return True
        return git.ok("diff", "--quiet", observed, current, "--", ".", F.AEW_EXCLUDE, cwd=self.k.repo_root)

    def find_unit_evidence(self, work_id: str, evidence_id: str) -> dict[str, Any]:
        records, problems = E.scan(self.k.aew_root, work_id)
        if problems:
            raise GateUnsatisfied("evidence integrity problems", problems=problems)
        for ev in records:
            if ev["id"] == evidence_id:
                return ev
        raise NotFound(f"no evidence {evidence_id} for {work_id}")

    def consumed_inputs(self, state: dict[str, Any], work_id: str) -> list[dict[str, Any]]:
        """Accepted non-mutating records this unit consumes through its (own or inherited) dependency edges.

        Records flow only through an edge to a non-mutating Ticket. An edge to a Story or Epic is an
        acceptance dependency: it is satisfied by the parent's closeout, which already judged its children's
        records against the parent snapshot, so those Story-internal inputs are not consumed again downstream.
        """
        out: list[dict[str, Any]] = []
        seen: set[str] = set()
        for edge in H.effective_edges(state, work_id):
            u = H.upstream(state, edge["id"])  # an archived upstream keeps its accepted record in archived_refs (R4)
            rec = ((u or {}).get("execution") or {}).get("record")
            if u and is_nm_ticket(u) and not H.is_consult(u) and u["state"] == "DONE" and rec and rec["id"] not in seen:
                seen.add(rec["id"])
                out.append({"id": rec["id"], "sha256": rec["sha256"], "kind": rec["kind"], "from": edge["id"],
                            "declared_on": edge.get("inherited_from") or work_id})
        return out

    def acknowledged(self, unit: dict[str, Any], evidence_id: str, sha: str, commit: str) -> dict[str, Any] | None:
        return next((a for a in unit.get("input_acknowledgements", [])
                     if a["evidence"] == evidence_id and a["sha256"] == sha and a["commit"] == commit), None)

    def dispatch_inputs(self, state: dict[str, Any], work_id: str, commit: str | None) -> list[dict[str, Any]]:
        """Pin every consumed input for an executor dispatch; refuse STALE/UNKNOWN source-bound ones (INPUT_STALE).

        Dependency satisfaction (BLOCKED/READY) is not enough: a consumed investigation or plan proposal
        must still describe the source the new executor will work from, or the Lead must acknowledge it for
        exactly this authoritative commit (``aew work acknowledge-input``).
        """
        unit = state["work"][work_id]
        pinned, stale = [], []
        for inp in self.consumed_inputs(state, work_id):
            ev = self.find_unit_evidence(inp["from"], inp["id"])
            if ev["_sha256"] != inp["sha256"]:
                raise GateUnsatisfied(f"input {inp['id']} changed after it was accepted", input=inp)
            fresh = F.record_freshness(self.k.repo_root, ev, commit)
            ack = self.acknowledged(unit, inp["id"], inp["sha256"], commit or "")
            entry = {**inp, "freshness": fresh["status"], "basis": fresh.get("basis"),
                     "acknowledgement": (ack or {}).get("decision")}
            if F.is_acceptable_input(fresh) or ack:
                pinned.append(entry)
            else:
                detail = {k: fresh[k] for k in ("changed_paths", "detail", "observed_commit") if k in fresh}
                stale.append({**entry, **detail})
        if stale:
            raise InputStale(
                f"{work_id} consumes {len(stale)} source-bound record(s) that no longer match the authoritative source "
                "they would be used against; refresh them (a new CURRENT record) or acknowledge them for this commit "
                f"with `aew work acknowledge-input {work_id} --input <E> --from <T> --reason <reason>`",
                inputs=stale, authoritative_commit=commit)
        return pinned

    def dispatch_commit(self, unit: dict[str, Any]) -> str | None:
        """The commit an executor dispatched now would work from: a live mutation workspace's base, else A."""
        ws = unit.get("workspace") or {}
        if unit.get("mutating") and ws.get("status") == "active":
            return ws.get("base_commit")
        return self.k.authoritative_commit()

    def input_status(self, state: dict[str, Any], work_id: str) -> list[dict[str, Any]]:
        """Non-raising view of ``dispatch_inputs`` (resume, status): would each input allow a dispatch now?"""
        unit = state["work"][work_id]
        inputs = self.consumed_inputs(state, work_id)
        if not inputs:  # most units: no git subprocess for a commit nothing would be compared with (M3 step 7)
            return []
        head = self.k.authoritative_commit()
        commit = self.dispatch_commit(unit)
        out = []
        for inp in inputs:
            try:
                ev = self.find_unit_evidence(inp["from"], inp["id"])
            except (GateUnsatisfied, NotFound) as exc:
                out.append({**inp, "freshness": "UNKNOWN", "detail": exc.message, "blocks_dispatch": True})
                continue
            fresh = F.record_freshness(self.k.repo_root, ev, commit)
            ack = self.acknowledged(unit, inp["id"], inp["sha256"], commit or "")
            shown = approval.input_subject(inp["id"], ev["_sha256"], head)
            digest = shown["digest"]
            argv = approval.command("input.acknowledge", work_id, digest,
                                    "--input", inp["id"], "--from", inp["from"], "--reason", "<reason>")
            out.append({**inp, "acknowledgement_subject": shown["subject"], "approval_digest": digest,
                        "acknowledgement_argv": argv,
                        "freshness": fresh["status"], "basis": fresh.get("basis"),
                        "acknowledgement": (ack or {}).get("decision"),
                        "blocks_dispatch": ev["_sha256"] != inp["sha256"]
                        or not (F.is_acceptable_input(fresh) or ack)})
        return out


class NonMutating:
    """Non-mutating (evidence-only) Tickets: attempts, observations, records, gates and acceptance."""

    def __init__(self, k: Kernel, *, units: WorkUnitsPort, roles: RolesPort, invocations: InvocationsPort,
                 inputs: InputsPort, packs: ContextPacksPort, gates: GatesPort, work: WorkCommandsPort,
                 archive: ArchivePort, dispatch: DispatchPort) -> None:
        self.k = k
        self.dispatch = dispatch
        self.units = units
        self.roles = roles
        self.invocations = invocations
        self.inputs = inputs
        self.packs = packs
        self.gates = gates
        self.work = work
        self.archive = archive

    _MUTATING_INSTEAD = {
        "`aew work dispatch`": "start a mutating Ticket with `aew work assign {w} --launch`",
        "`aew work redispatch`": "a mutating Ticket gets a new implementer with "
                                 f"`{transitions.dispatch_command('{w}', 'implementer')}`",
        "`aew evidence ingest`": "a mutating Ticket's implementation report is accepted by its transition, "
                                 "`aew work transition {w} --to REVIEW_PENDING --prior-value <current state>` (or "
                                 "VERIFY_PENDING or COMMIT_READY, "
                                 "as its gates allow); reviews and verifications use `aew review ingest` and "
                                 "`aew verify ingest`",
    }

    def _require_nm_ticket(self, unit: dict[str, Any], work_id: str, what: str) -> None:
        if not is_nm_ticket(unit):
            mutating = unit["kind"] == "ticket"
            instead = self._MUTATING_INSTEAD.get(what) if mutating else None
            raise IllegalTransition(f"{what} applies to non-mutating (evidence-only) Tickets; {work_id} is "
                                    + ("a mutating Ticket" if mutating else f"a {unit['kind']}")
                                    + (f": {instead.format(w=work_id)}" if instead else ""))

    def _referenced_paths(self, state: dict[str, Any]) -> set[str]:
        paths = {u["workspace"]["path"] for u in state["work"].values()
                 if (u.get("workspace") or {}).get("status") == "active"}
        paths |= {(u.get("integration") or {}).get("workspace") for u in state["work"].values()} - {None}
        paths |= {inv["observation"]["path"] for inv in state["invocations"].values()
                  if (inv.get("observation") or {}).get("status") == "active"}
        return paths

    def prune_observations(self, state: dict[str, Any] | None = None) -> list[str]:
        """Remove observation worktrees whose invocation has ended (best effort; outside any transaction)."""
        state = state or self.k.store.current()
        removed = []
        for inv in state["invocations"].values():
            obs = inv.get("observation") or {}
            if obs and (inv["status"] != "active" or obs.get("status") != "active") and Path(obs["path"]).exists():
                worktrees.remove(self.k.repo_root, obs["path"])
                removed.append(obs["path"])
        for obs in state.get("retired_observations", []):  # of archived invocations: retried until gone
            if Path(obs["path"]).exists():
                try:
                    worktrees.remove(self.k.repo_root, obs["path"])
                    removed.append(obs["path"])
                except (AEWError, OSError):
                    pass  # still listed, and reported by status, until a later attempt succeeds
        return removed

    def dispatch_observer(self, ctx: TxnContext, work_id: str, *, card: Any, scope: str, commit: str,
                          attempt: int | None = None, subject: dict[str, Any] | None = None,
                          inputs: list[dict[str, Any]] | None = None,
                          children_digest: str | None = None,
                          assessment_inputs: dict[str, Any] | None = None,
                          env: dict[str, str] | None = None) -> tuple[str, str, dict[str, Any]]:
        """A read-only invocation with its own detached observation worktree at ``commit``; ``env``: the git environment
        its checkout runs in (a ref review's reads objects only and downloads no LFS content:
        ``ref_review.CHECKOUT_ENV``, register E168)."""
        state = ctx.state
        inv_id = format_id("INV", state["counters"].get("invocation", 0) + 1)
        self.prune_observations(state)
        ws = worktrees.allocate_detached(
            repo_root=self.k.repo_root, aew_root=self.k.aew_root, workspaces_root=self.k.workspaces_root(),
            work_id=work_id, name=f"obs/{inv_id}", workspace_id=f"obs-{inv_id}", commit=commit,
            referenced_paths=self._referenced_paths(state), env=env)
        state["work"][work_id].setdefault("invocations", [])  # parents gain an invocation list on first dispatch
        try:
            snap = self.invocations.snapshot_of(ws["path"], ws["workspace_id"])
            snapshot = dict(snap)
            if children_digest is not None:
                snapshot["relevant_inputs_fingerprint"] = (f"{snap['relevant_inputs_fingerprint']}"
                                                           f"+children:{children_digest}")
            got, token = self.invocations.new_invocation(ctx, card.archetype, work_id, scope=scope,
                                                         workspace=ws["path"],
                                              workspace_id=ws["workspace_id"], snapshot=snapshot, card=card)
            assert got == inv_id, (got, inv_id)
            inv = state["invocations"][inv_id]
            inv.update(observation={"id": ws["workspace_id"], "path": ws["path"], "commit": commit,
                                    "fingerprint": snap["relevant_inputs_fingerprint"], "status": "active",
                                    "allocated_at": utc_now()},
                       attempt=attempt, subject=subject, inputs=list(inputs or []))
            if assessment_inputs is not None:
                inv["assessment_requirements"] = assessment_inputs
            self.packs.build_pack(ctx, inv_id)
        except BaseException:
            worktrees.remove(self.k.repo_root, ws["path"])
            raise
        return inv_id, token, snapshot

    def require_observation_intact(self, inv_id: str, inv: dict[str, Any]) -> None:
        """A read-only invocation's observation still holds exactly its dispatch snapshot (ADR-0008).

        Checked when a record or report is submitted, and again when the Lead ingests it (M2 review major 2): a
        change made after submission is the same read-only authority violation, and it must not be lost when
        ingestion retires the observation. A report whose invocation ended before ingest can no longer be
        checked (its observation is retired), so it is not accepted either (fail closed).
        """
        obs = inv.get("observation") or {}
        if inv.get("status") != "active" or obs.get("status") != "active":
            raise GateUnsatisfied(f"{inv_id} ended ({inv.get('status')}) before its report was ingested: its read-only "
                                  "observation can no longer be checked, so the report stays history; dispatch a new "
                                  "invocation", invocation=inv_id, observation=obs.get("status"))
        path = Path(obs["path"])
        if not path.exists():
            raise ObservationMutated(f"{inv_id}'s read-only observation workspace is missing", changed=[],
                                     observation=obs["path"], invocation=inv_id)
        if self.invocations.snapshot_of(path, obs["id"])["relevant_inputs_fingerprint"] != obs["fingerprint"]:
            raise ObservationMutated(
                f"{inv_id} changed its read-only observation workspace; a non-mutating invocation may not mutate "
                "source (the Lead redispatches the attempt, or dispatches another reviewer or verifier)",
                changed=changed_paths(path, obs["commit"], **self.k.check_cache_inputs()), invocation=inv_id)

    def work_acknowledge_input(self, *, token: str, work_id: str, evidence_id: str,
                               source: str, reason: str, binding: str | None = None) -> dict[str, Any]:
        if not (reason and reason.strip()):
            raise UsageError("acknowledging a stale input needs a reason (what was rechecked)")
        with self.k.lead_txn(token, "input.acknowledge", reason=reason) as ctx:
            state = ctx.state
            unit = self.units.unit(state, work_id)
            if unit["state"] in H.TERMINAL:
                raise IllegalTransition(f"{work_id} is {unit['state']}")
            src = self.units.view(state, source)  # the source is usually finished, so archived (R7)
            rec = (src.get("execution") or {}).get("record") or {}
            if not (is_nm_ticket(src) and src["state"] == "DONE" and rec.get("id") == evidence_id):
                raise UsageError(f"{evidence_id} is not the accepted record of a DONE non-mutating Ticket {source}")
            commit = self.k.authoritative_commit()
            ev = self.inputs.find_unit_evidence(source, evidence_id)
            approval.compare("input.acknowledge", evidence_id, binding,
                             approval.input_subject(evidence_id, ev["_sha256"], commit)["digest"], work_id=work_id)
            fresh = F.record_freshness(self.k.repo_root, ev, commit)
            decision = self.k.new_decision(
                ctx, "input_acknowledgement",
                f"{work_id}: input {evidence_id} ({fresh['status']}) acknowledged for commit {(commit or '')[:12]}",
                work_unit=work_id, reason=reason,
                evidence_refs=[f"{ev['_path']}@record:{binding}" if binding else ev["_path"]],
                body=f"Freshness at acknowledgement: {fresh}\n")
            unit.setdefault("input_acknowledgements", []).append(
                {"evidence": evidence_id, "sha256": ev["_sha256"], "from": source, "commit": commit,
                 "freshness": fresh["status"], "decision": decision, "at": utc_now()})
            ctx.summary = f"{work_id}: input {evidence_id} acknowledged ({decision})"
        return {"ok": True, "work_id": work_id, "decision": decision, "commit": commit, "freshness": fresh,
                "revision": ctx.session.committed_revision}

    def work_reconcile(self, *, token: str, work_id: str, to: str, reason: str,
                       inspection: dict[str, Any] | None = None) -> dict[str, Any]:
        """Non-mutating Tickets are reconciled on their attempt, not a workspace (nothing is inferred)."""
        if inspection is None:
            state = self.k.store.current()
            unit = state["work"].get(work_id)
            if unit is not None and is_nm_ticket(unit):
                inspection = self._inspect_attempt(state, work_id, unit)
        return self.work.work_reconcile(token=token, work_id=work_id, to=to, reason=reason,
                                      inspection=inspection)

    def _inspect_attempt(self, state: dict[str, Any], work_id: str, unit: dict[str, Any]) -> dict[str, Any]:
        execution = unit.get("execution") or {}
        inv_id = execution.get("invocation")
        records, _ = E.scan(self.k.aew_root, work_id)
        return {"workspace": "none (non-mutating: one read-only observation per invocation)",
                "attempt": execution.get("attempt"), "executor": inv_id,
                "executor_status": (state["invocations"].get(inv_id or "") or {}).get("status"),
                "records_submitted": [e["id"] for e in records if inv_id and e["producer"]["invocation"] == inv_id],
                "next": "records of an ended attempt are history; continue with "
                        f"`{transitions.operation_command('work.redispatch', work_id)}`"}

    def _executor_card(self, state: dict[str, Any], work_id: str, card: str | None) -> tuple[Any, str]:
        chosen = self.roles.resolve_card(state, work_id, "execute", card_id=card, role=None)
        stored = {e["card"]: e for e in ((state["work"][work_id].get("role_plan") or {}).get("execute") or [])}
        if chosen.id in stored:
            selected_by = stored[chosen.id]["selected_by"]
        elif card:
            selected_by = "lead"
        else:
            selected_by = "workflow-default"
        return chosen, selected_by

    # ---- the dispatch guards of the non-mutating entrypoints (M4-A): the checks these routes always made, in order

    _WHAT = {"work.dispatch": "`aew work dispatch`", "work.redispatch": "`aew work redispatch`"}

    def dispatch_guards(self) -> list[DispatchGuard]:
        return [DispatchGuard("nm.kind", self._g_kind),
                DispatchGuard("redispatch.state", self._g_redispatch_state),
                DispatchGuard("ref.pin", self._g_ref_pin),
                DispatchGuard("plan.binding", self._g_plan_binding),
                DispatchGuard("dependencies", self._g_dependencies),
                DispatchGuard("card.executor", self._g_card),
                DispatchGuard("cap.non_mutating", self._g_cap),
                DispatchGuard("nm.invoke", self._g_invoke),
                DispatchGuard("assess.unit", self._g_assess_unit),
                DispatchGuard("assess.card", self._g_assess_card),
                DispatchGuard("assess.once", self._g_assess_once)]

    def _g_kind(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        return checked(lambda: self._require_nm_ticket(state["work"][work_id], work_id,
                                                       self._WHAT[facts["entrypoint"]]))

    @staticmethod
    def _g_redispatch_state(state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        unit = state["work"][work_id]
        if unit["state"] not in EXECUTE_STATES:
            return blocker_from(IllegalTransition(
                f"{work_id} is {unit['state']}; a new attempt starts from ASSIGNED or RUNNING "
                "(reconcile an INTERRUPTED Ticket first)"))
        return None

    def _g_ref_pin(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        """A ref review's attempt is pinned to the commit its ref points at now, with its merge-base against the
        authoritative commit (``ref_review.pin``; register E168). ``facts["base"]`` stays the authoritative commit,
        which readiness, dependencies and inputs judge; the observation, and the untrusted-filter guard, read
        ``observe_at``."""
        ref = state["work"][work_id].get("review_ref")
        if not ref:
            return None

        def resolve() -> None:
            facts["ref_pin"] = R.pin(self.k.repo_root, ref, authoritative_branch=self.k.authoritative_branch,
                                     authoritative_commit=facts["base"])
            facts["observe_at"] = facts["ref_pin"]["commit"]
        return checked(resolve)

    def _g_plan_binding(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        return checked(lambda: self.units.require_plan_binding(state, work_id))

    def _g_dependencies(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        """A redispatch starts a new attempt, too: its dependencies must be in the source it will observe (B2)."""
        commit = facts["base"]
        blockers = dependency_blockers(state, state["work"][work_id], repo_root=self.k.repo_root,
                                       base_commit=commit, work_id=work_id)
        if blockers:
            return blocker_from(DependencyUnsatisfied(
                f"{work_id} cannot start a new attempt: a dependency is not satisfied in {str(commit)[:12]}",
                blockers=blockers))
        return None

    def _g_card(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        def resolve() -> None:
            facts["card"], facts["selected_by"] = self._executor_card(state, work_id, facts.get("card_id"))
            facts["archetype"] = facts["card"].archetype
        return checked(resolve)

    def _g_cap(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        """Every attempt start (dispatch or redispatch) takes a slot under the policy cap. The unit's own current
        attempt does not count: it is retired before the new one starts, so a redispatch may replace its own active
        executor but never adds one beyond the cap (M2 re-review)."""
        limit = self.k.policy("gates").get("non_mutating_concurrency")
        if not limit:
            return None
        busy = sorted(wid for wid, u in state["work"].items() if wid != work_id and is_nm_ticket(u)
                      and state["invocations"].get((u.get("execution") or {}).get("invocation") or "", {}).get(
                          "status") == "active")
        if len(busy) >= limit:
            return blocker_from(ConcurrencyLimit(f"non-mutating concurrency is capped at {limit} by policy",
                                                 holding=busy))
        return None

    def _g_invoke(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        """``invoke create`` for a non-mutating Ticket: a reviewer or verifier of its current record."""
        def check() -> None:
            unit = state["work"][work_id]
            self._require_nm_ticket(unit, work_id, "this dispatch")
            if facts.get("scope", "ticket") != "ticket":
                raise UsageError("--scope integration applies to mutating Tickets only")
            st = unit["state"]
            if st in EXECUTE_STATES:
                raise IllegalTransition(f"{work_id}'s executor is dispatched per attempt (one active executor per "
                                        f"attempt): use `{transitions.operation_command('work.redispatch', work_id)}`")
            slot = {"REVIEW_PENDING": "review", "VERIFY_PENDING": "verify"}.get(st)
            if slot is None:
                raise IllegalTransition(f"no role is dispatched for {work_id} in state {st}")
            gc = self.gates.gate_context(state, work_id)
            chosen = self.roles.resolve_card(state, work_id, slot, card_id=facts.get("card_id"),
                                             role=facts.get("role"), gc=gc)
            self.invocations.require_free_assurance_card(state, work_id, chosen.archetype, chosen.id,
                                                         scope="observation")
            record = (unit.get("execution") or {}).get("record")
            if not record:
                raise IllegalTransition(f"{work_id} has no accepted record to {slot}")
            ev = self.inputs.find_unit_evidence(work_id, record["id"])
            facts.update(card=chosen, archetype=chosen.archetype, record=record, evidence=ev)
            if unit.get("review_ref"):  # it observes the pinned commit, which the untrusted-filter guard reads (E168)
                facts["observe_at"] = ev["evaluated_snapshot"]["base_revision"]
        return checked(check)

    # ---- the plan assessor's entrypoint (E160 slice 2; SYS-43): `aew plan assess <W>`, for a Ticket or a parent

    def _g_assess_unit(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        """An assessment challenges the unit's accepted plan revision: a live unit with one. The assessor observes the
        authoritative source as it is now, and is pinned to the revision it assesses."""
        def check() -> None:
            unit = state["work"][work_id]
            if unit["state"] in H.TERMINAL:
                raise IllegalTransition(f"{work_id} is {unit['state']}; there is no plan left to assess",
                                        reason="unit_terminal", work_id=work_id)
            binding = E.plan_binding(unit.get("plan"))
            if binding is None:
                raise IllegalTransition(
                    f"{work_id} has no accepted plan revision to assess; a plan assessment challenges the accepted "
                    f"revision, so propose a plan (`aew plan propose {work_id} --file <file> --assurance none "
                    f"`, or with its review and verification cards) and accept it (`aew plan accept "
                    f"{work_id} --revision <n> --approval-digest <shown digest>`) first",
                    reason="no_accepted_plan", work_id=work_id)
            facts["plan_revision"] = binding
            intake = RequirementIntake(self.k)
            requirements = intake.scoped_inputs(state, work_id)
            if requirements is None and intake.ticket_has_intake(state, work_id):
                raise GateUnsatisfied(f"{work_id} needs a current requirements trace before plan assessment",
                                      reason="requirement_trace_stale", work_id=work_id)
            open_questions = [question["id"] for question in (requirements or {}).get("questions", [])
                              if question["answer"] is None]
            if open_questions:
                raise GateUnsatisfied(f"{work_id}'s plan assessment depends on open requirements questions",
                                      reason="requirement_question_open", work_id=work_id, questions=open_questions)
            facts["assessment_requirements"] = requirements
            facts["base"] = self.k.authoritative_commit()
        return checked(check)

    def _g_assess_card(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        """The assessor's card: the one named, else the built-in assessor card. It must be of the assessor archetype and
        list the plan assessment among its outputs, so a code reviewer's card is never dispatched to assess a plan."""
        def check() -> None:
            card = self.roles.role_catalog().get(facts.get("card_id") or E.ASSESSOR_CARD)
            if card.archetype != E.ASSESSOR_ARCHETYPE or E.PLAN_ASSESSMENT not in (card.meta.get("outputs") or []):
                raise UsageError(
                    f"card {card.id} ({card.archetype}) does not assess plans: an assessor's card extends "
                    f"{E.ASSESSOR_ARCHETYPE} and lists {E.PLAN_ASSESSMENT} among its outputs; omit --card for the "
                    f"built-in {E.ASSESSOR_CARD}", reason="card_not_an_assessor", card=card.id)
            if facts.get("role") and facts["role"] != card.archetype:
                raise UsageError(f"card {card.id} extends {card.archetype}, not {facts['role']}")
            forbidden = {f["card"] for f in (state["work"][work_id].get("role_plan") or {}).get("forbidden", [])}
            if card.id in forbidden:
                raise PermissionDenied(f"{card.id} is forbidden for {work_id}", card=card.id)
            roles.validate_card(card.meta, source=card.path)  # re-checked at dispatch, as every card is
            facts.update(card=card, archetype=card.archetype)
        return checked(check)

    def _g_assess_once(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        """No assessor shopping: once an assessment of the accepted revision counts (``evidence.counting_assessment``:
        the first one recorded, ruling 4 as built), no further assessor of that revision is dispatched. A new plan
        revision is assessed afresh."""
        def check() -> None:
            records, problems = E.scan(self.k.aew_root, work_id)
            if problems:
                raise GateUnsatisfied(f"{work_id}'s evidence has integrity problems, so whether its plan revision "
                                      "is already assessed cannot be read", problems=problems)
            plan = state["work"][work_id].get("plan")
            counted = E.counting_assessment(records, plan)
            if counted is not None:
                raise IllegalTransition(
                    f"{work_id}'s accepted plan v{plan['accepted']} is already assessed: {counted['id']} "
                    f"({counted['result']}) is the assessment that counts for it, and a later one never replaces it. "
                    "To have the plan assessed again, revise it: propose a new revision (`aew plan propose "
                    f"{work_id} --file <file> --reason <reason> --assurance none`, or with its review "
                    "and verification cards) and accept it; a new revision is assessed afresh",
                    reason="plan_revision_assessed", work_id=work_id, counting=counted["id"],
                    result=counted["result"], plan_revision=E.plan_binding(plan))
        return checked(check)

    def plan_assess(self, *, token: str, work_id: str, card: str | None = None,
                    execution_profile: dict[str, Any] | None = None, launch: bool = False,
                    reason: str | None = None) -> dict[str, Any]:
        """Dispatch a plan assessor of ``work_id``'s accepted plan revision (a Ticket, Story or Epic): a reviewer
        invocation at scope ``plan_assessment`` with its own read-only observation of the authoritative source, pinned
        to the revision it assesses. Its legality is the ``plan.assess`` entrypoint's guards (E160 slice 2)."""
        with self.k.lead_txn(token, "plan.assess", reason=reason) as ctx:
            ctx.execution_request, ctx.launch_request = execution_profile, launch
            state = ctx.state
            decision = self.dispatch.decide_in(ctx, "plan.assess", work_id, card_id=card)
            facts = decision.facts
            chosen = facts["card"]
            inv_id, inv_token, snapshot = self.dispatch_observer(ctx, work_id, card=chosen, scope=E.ASSESSMENT_SCOPE,
                                                                 commit=facts["base"],
                                                                 assessment_inputs=facts["assessment_requirements"])
            state["invocations"][inv_id]["plan_revision"] = facts["plan_revision"]
            ctx.summary = (f"{inv_id} ({chosen.id}) dispatched to assess {work_id}'s plan "
                           f"v{facts['plan_revision']['revision']}")
        inv = ctx.state["invocations"][inv_id]
        return {"ok": True, "invocation": inv_id, "invocation_token": inv_token, "role": chosen.archetype,
                "role_card": chosen.id, "scope": E.ASSESSMENT_SCOPE, "plan_revision": facts["plan_revision"],
                "evaluated_snapshot": snapshot, "observation": inv["observation"],
                "pack": slices.for_lead(inv.get("pack")), "dispatch": decision.to_dict(),
                "revision": ctx.session.committed_revision}

    def start_attempt(self, ctx: TxnContext, work_id: str, unit: dict[str, Any], facts: dict[str, Any],
                       commit: str) -> tuple[str, str]:
        """The mechanics of a new attempt, once its dispatch decision allowed it."""
        state = ctx.state
        inputs, chosen, selected_by = facts["inputs"], facts["card"], facts["selected_by"]
        # A previous attempt (ingested, cancelled by a replan, or interrupted) is retired to history first.
        self._end_attempt(state, unit, "a new attempt starts", "superseded")
        attempt = unit.get("attempts", 0) + 1
        unit["attempts"] = attempt
        # A ref review observes the commit its attempt pinned, read with objects only (register E168); every other
        # attempt observes the authoritative commit its dispatch judged.
        ref_pin = facts.get("ref_pin")
        observed = ref_pin["commit"] if ref_pin else commit
        inv_id, inv_token, _ = self.dispatch_observer(ctx, work_id, card=chosen, scope="observation", commit=observed,
                                                      attempt=attempt, inputs=inputs,
                                                      env=R.CHECKOUT_ENV if ref_pin else None)
        unit["execution"] = {
            "attempt": attempt, "invocation": inv_id, "archetype": chosen.archetype,
            "card": {"id": chosen.id, "version": chosen.meta.get("version"), "sha256": chosen.sha256},
            "expected_kind": E.execute_kind(unit, chosen.archetype), "selected_by": selected_by,
            "observed_commit": observed, "record": None, "started_at": utc_now(),
            "dependencies": effective_edge_set(state, work_id),
            **({"ref_pin": ref_pin} if ref_pin else {}),
        }
        # The pack states the attempt's output contract, which exists only now: pin the pack that durable state
        # regenerates (M3-D1; a harness launch refuses a drifted pack).
        self.packs.build_pack(ctx, inv_id)
        return inv_id, inv_token

    def _end_attempt(self, state: dict[str, Any], unit: dict[str, Any], why: str, status: str, *,
                     reason: str | None = None, decision: str | None = None) -> None:
        """Retire the current attempt into history: its executor ends (credential revoked, observation retired).
        ``reason`` and ``decision``: what its credential's revocation records after the status, when ``why`` would
        repeat it: the Lead's reason, bounded, then the id of the decision that records the supersession.

        An attempt whose record was already ingested (or whose executor was cancelled or interrupted) is
        still moved to history, so nothing from it can be mistaken for the next attempt's output.
        """
        execution = unit.pop("execution", None)
        if not execution:
            return
        inv = state["invocations"].get(execution["invocation"])
        if inv and inv["status"] == "active":
            self.invocations.complete_invocation(state, execution["invocation"], status, reason=reason or why,
                                                 decision=decision)
        if not execution.get("ended"):
            execution.update(ended=status if inv and inv["status"] == status else (inv or {}).get("status", status),
                             ended_at=utc_now(), end_reason=why)
        execution["retired_reason"] = why
        unit.setdefault("execution_history", []).append(execution)

    def work_dispatch(self, *, token: str, work_id: str, card: str | None = None,
                      execution_profile: dict[str, Any] | None = None, launch: bool = False) -> dict[str, Any]:
        """READY -> ASSIGNED for a non-mutating Ticket: attempt 1 with its own observation, no mutation workspace."""
        with self.k.lead_txn(token, "work.dispatch") as ctx:
            ctx.execution_request, ctx.launch_request = execution_profile, launch
            state = ctx.state
            unit = self.units.unit(state, work_id)
            decision = self.dispatch.decide_in(ctx, "work.dispatch", work_id, card_id=card)
            commit = decision.facts["base"]
            inv_id, inv_token = self.start_attempt(ctx, work_id, unit, decision.facts, commit)
            execution = unit["execution"]
            change = self.units.set_state(unit, "ASSIGNED", f"dispatched {inv_id} ({execution['card']['id']}, attempt "
                                     f"{execution['attempt']}, expects {execution['expected_kind']}, "
                                     f"selected by {execution['selected_by']})", state=state)
            ctx.summary = f"{work_id} dispatched: {inv_id} observes {execution['observed_commit'][:12]}"
            self.units.before_commit(ctx)
        inv = ctx.state["invocations"][inv_id]
        return {"ok": True, "work_id": work_id, "invocation": inv_id, "invocation_token": inv_token,
                "execution": execution, "observation": inv["observation"], "pack": slices.for_lead(inv.get("pack")),
                "transition": change, "dispatch": decision.to_dict(), "revision": ctx.session.committed_revision}

    def work_redispatch(self, *, token: str, work_id: str, reason: str,
                        card: str | None = None, execution_profile: dict[str, Any] | None = None,
                        launch: bool = False, request_id: str | None = None) -> dict[str, Any]:
        """Supersede the current attempt atomically and start the next one (operator review #2)."""
        missing_reason = not (reason and reason.strip())
        reason_required = "a redispatch supersedes the current attempt; it needs a reason"
        if request_id is None and missing_reason:
            raise UsageError(reason_required)
        request = ControlRequest.prepare(request_id, work_id=work_id, reason=reason, card=card,
                                         execution_profile=execution_profile, launch=launch)
        with self.k.lead_txn(token, "work.redispatch", reason=reason, request=request) as ctx:
            if request is not None and ctx.replayed is not None:
                return ctx.replayed
            if missing_reason:
                raise UsageError(reason_required)
            ctx.execution_request, ctx.launch_request = execution_profile, launch
            state = ctx.state
            unit = self.units.unit(state, work_id)
            decision = self.dispatch.decide_in(ctx, "work.redispatch", work_id, card_id=card)
            previous = dict(unit.get("execution") or {})
            commit = decision.facts["base"]
            record = self.k.new_decision(
                ctx, "attempt_supersession",
                f"{work_id} attempt {previous.get('attempt')} superseded; attempt {unit.get('attempts', 0) + 1} starts",
                work_unit=work_id, reason=reason,
                body=f"Superseded execution: {previous}\n\nNothing produced by the superseded attempt can be ingested "
                     "or satisfy a gate of the new one.\n")
            self._end_attempt(state, unit, f"superseded ({record}): {reason}", "superseded",
                              reason=reason, decision=record)
            inv_id, inv_token = self.start_attempt(ctx, work_id, unit, decision.facts, commit)
            unit.setdefault("history", []).append(
                {"from": unit["state"], "to": unit["state"], "at": utc_now(), "event": "attempt_superseded",
                 "reason": f"{reason} ({record}); attempt {unit['execution']['attempt']} = {inv_id}"})
            ctx.summary = f"{work_id} redispatched: attempt {unit['execution']['attempt']} ({inv_id})"
            self.units.before_commit(ctx)
            if request is not None:
                ctx.request_ref = (work_id, inv_id)
                ctx.request_metadata = {"decision": record, "execution": unit["execution"], "superseded": previous}
        self.prune_observations()
        inv = ctx.state["invocations"][inv_id]
        return {"ok": True, "work_id": work_id, "decision": record, "superseded": previous,
                "invocation": inv_id, "invocation_token": inv_token, "execution": unit["execution"],
                "observation": inv["observation"], "revision": ctx.session.committed_revision}

    def execute_record_binding(self, state: dict[str, Any], inv_id: str, inv: dict[str, Any], kind: str,
                               submitted: dict[str, Any]) -> dict[str, Any]:
        """Engine-owned fields of a discovery/research/plan record (called by ``submit``)."""
        unit = state["work"][inv["work_unit"]]
        execution = unit.get("execution") or {}
        if inv.get("scope") != "observation" or execution.get("invocation") != inv_id \
                or inv.get("attempt") != execution.get("attempt") or execution.get("ended"):
            raise GateUnsatisfied(f"{inv_id} is not the executor of {inv['work_unit']}'s current attempt; its "
                                  "records are history and cannot be submitted now")
        if kind != execution["expected_kind"]:
            raise ValidationFailed(f"attempt {execution['attempt']} of {inv['work_unit']} must produce a "
                                   f"{execution['expected_kind']} (pinned at dispatch), not a {kind}")
        result = submitted.get("result", "pass")
        if result not in E.RECORD_RESULTS:
            raise ValidationFailed(f"a record's result is {E.one_of(E.RECORD_RESULTS)}")
        bound = {"evaluated_snapshot": inv["snapshot"], "attempt": inv["attempt"], "result": result}
        if kind == E.REF_REVIEW:  # the review, its verdict and the pin it reviewed (register E168)
            return {**bound, **E.ref_review_binding(execution["ref_pin"], submitted)}
        section = {"discovery_record": "discovery", "research_record": "research", "plan_proposal": "proposal"}[kind]
        return {**bound, section: submitted.get(section) or {}}

    def _check_execute_record(self, state: dict[str, Any], work_id: str, evidence_id: str) -> dict[str, Any]:
        unit = self.units.unit(state, work_id)
        self._require_nm_ticket(unit, work_id, "`aew evidence ingest`")
        if unit["state"] != "RUNNING":
            raise IllegalTransition(f"{work_id} is {unit['state']}; records are ingested while RUNNING")
        execution = unit.get("execution") or {}
        ev = self.inputs.find_unit_evidence(work_id, evidence_id)
        inv = state["invocations"].get(ev["producer"]["invocation"]) or {}
        problems: dict[str, Any] = {}
        if ev["kind"] != execution.get("expected_kind"):
            problems["kind"] = {"record": ev["kind"], "expected": execution.get("expected_kind")}
        if (ev["producer"]["invocation"] != execution.get("invocation")
                or ev.get("attempt") != execution.get("attempt")):
            problems["attempt"] = {"record_attempt": ev.get("attempt"), "current_attempt": execution.get("attempt")}
        if inv.get("status") != "active" or execution.get("ended"):
            problems["executor"] = f"the attempt's executor is {inv.get('status')}; its records are history"
        plan = unit.get("plan") or {}
        if ev.get("plan_revision") != E.plan_binding(plan):
            problems["plan"] = {"record": ev.get("plan_revision"), "accepted": plan.get("accepted")}
        if ev["evaluated_snapshot"]["relevant_inputs_fingerprint"] != (inv.get("snapshot") or {}).get(
                "relevant_inputs_fingerprint"):
            problems["observation"] = "the record is not bound to its executor's observation snapshot"
        binding = self.units.dispatch_binding_problem(state, work_id)
        if binding:
            problems["dependencies"] = binding
        if problems:
            raise GateUnsatisfied(f"{evidence_id} cannot be accepted for {work_id}'s current attempt; it remains "
                                  "history", **problems)
        self.require_observation_intact(ev["producer"]["invocation"], inv)  # changed since submission?
        return ev

    def evidence_ingest_query(self, state: dict[str, Any], work_id: str, args: dict[str, Any]) -> Any:
        return self.gates.query_report_finality(
            state, args, lambda: self._check_execute_record(state, work_id, str(args.get("evidence"))))

    def evidence_ingest(self, *, token: str, work_id: str, evidence_id: str) -> dict[str, Any]:
        """Lead accepts the current attempt's execute record into control state (it is not yet DONE)."""
        with self.k.lead_txn(token, "evidence.ingest") as ctx:
            ctx.events.append({"kind": "evidence.ingested", "work": work_id, "evidence_kind": "execute",
                               "ids": [evidence_id]})
            record = self.ingest_in(ctx, work_id, evidence_id)
            ctx.summary = f"{work_id} record {evidence_id} ingested ({record['result']})"
            self.units.before_commit(ctx)
        self.prune_observations()
        return {"ok": True, "work_id": work_id, "record": record,
                "revision": ctx.session.committed_revision, **ctx.result_advisories()}

    def ingest_in(self, ctx: TxnContext, work_id: str, evidence_id: str) -> dict[str, Any]:
        """Take the current attempt's record ``evidence_id`` in, inside the caller's transaction: it is pinned as the
        attempt's record and its executor ends (credential revoked, observation retired). The unit stays RUNNING."""
        state = ctx.state
        unit = self.units.unit(state, work_id)
        ev = self._check_execute_record(state, work_id, evidence_id)
        execution = unit["execution"]
        self.gates.pin_evidence(ctx, unit, ev)
        execution["record"] = {"id": ev["id"], "sha256": ev["_sha256"], "kind": ev["kind"], "result": ev["result"]}
        self.invocations.complete_invocation(state, ev["producer"]["invocation"])
        execution.update(ended="completed", ended_at=utc_now(), end_reason=f"record {ev['id']} ingested")
        ctx.refs.append(ev["_path"])
        return dict(execution["record"])

    def execute_record_status(self, state: dict[str, Any], work_id: str, records: dict[str, dict[str, Any]],
                              commit: str | None) -> dict[str, Any]:
        unit = state["work"][work_id]
        execution = unit.get("execution") or {}
        rec = execution.get("record")
        if not rec:
            return {"status": G.MISSING, "expected_kind": execution.get("expected_kind")}
        ev = records.get(rec["id"])
        if ev is None or ev["_sha256"] != rec["sha256"]:
            return {"status": G.FAILED, "evidence": rec["id"], "detail": "record missing or modified"}
        if ev["kind"] != execution.get("expected_kind") or ev.get("attempt") != execution.get("attempt"):
            return {"status": G.FAILED, "evidence": rec["id"], "detail": "not the pinned output of the current attempt"}
        if ev["result"] != "pass":
            return {"status": G.FAILED, "evidence": rec["id"], "detail": f"record result is {ev['result']}"}
        plan_rev = (unit.get("plan") or {}).get("accepted")
        if (ev.get("plan_revision") or {}).get("revision") != plan_rev:
            return {"status": G.STALE, "evidence": rec["id"], "detail": "record was produced under another plan"}
        fresh = F.record_freshness(self.k.repo_root, ev, commit)
        if fresh.get("source_bound") and fresh["status"] != F.CURRENT:
            return {"status": G.STALE, "evidence": rec["id"], "freshness": fresh,
                    "action": f"`{transitions.operation_command('work.redispatch', work_id)}` for a record of the "
                              "current source"}
        return {"status": G.CURRENT, "evidence": rec["id"], "freshness": fresh}

    def evidence_gate_context(self, state: dict[str, Any], work_id: str) -> dict[str, Any]:
        unit = self.units.unit(state, work_id)
        gates_policy = self.k.policy("gates")
        obligations = G.effective_obligations(state, work_id, {**gates_policy, "risk_paths": G.path_table(
            gates_policy, unit)}, None, self.roles.plan_gates(unit))
        evidence, problems = E.scan(self.k.aew_root, work_id)
        commit = self.k.authoritative_commit()
        special = {"accepted_plan": self.gates.plan_gate_status(state, work_id),
                   "execute_record": self.execute_record_status(state, work_id, {e["id"]: e for e in evidence}, commit)}
        subject = (unit.get("execution") or {}).get("record")
        subject_ref = {"id": subject["id"], "sha256": subject["sha256"]} if subject else None

        def is_current(e: dict[str, Any]) -> bool:
            return subject_ref is not None and e.get("subject") == subject_ref

        results = G.evaluate_evidence_unit(state, work_id, evidence, obligations=obligations, special=special,
                                           is_current=is_current)
        return {"snapshot": {"base_revision": commit, "subject": subject_ref,
                             "relevant_inputs_fingerprint": (subject or {}).get("id")},
                "guardrails": dict(NO_GUARDRAILS), "obligations": obligations, "gates": results, "evidence": evidence,
                "evidence_problems": problems, "open_required_findings": G.open_required_findings(unit),
                "plan_binding": self.units.plan_binding_problem(state, work_id),
                "dispatch_binding": self.units.dispatch_binding_problem(state, work_id)}

    NM_PRE_REVIEW = ["accepted_plan", "execute_record"]

    def kind_registrations(self) -> list[KindRegistration]:
        return [KindRegistration(GATE_CONTEXT, NON_MUTATING, self.evidence_gate_context),
                KindRegistration(INVOKE, NON_MUTATING, self.invoke_evidence_unit),
                KindRegistration(INGEST, NON_MUTATING, self.ingest_evidence_unit_report),
                KindRegistration(INGEST_QUERY, NON_MUTATING, self._query_ingest_report)]

    def guard_registrations(self) -> list[GuardRegistration]:
        """Lead-transition guards for non-mutating Tickets (mutating Tickets keep their M1 guards): each replaces the
        general guard of the same name for this kind only. ``evidence_only_complete`` exists only here, for every
        kind (a mutating Ticket is refused by it)."""
        own = [("implementer_active", self._guard_implementer_active, SOURCE),
               ("ready_for_review", self._guard_ready_for_review, GATE),
               ("ready_for_verification_without_review", self._guard_ready_for_verification_without_review, GATE),
               ("review_current", self._guard_review_current, GATE),
               ("commit_ready_without_review_or_verification",
                self._guard_commit_ready_without_review_or_verification, GATE),
               ("commit_ready_without_verification", self._guard_commit_ready_without_verification, GATE),
               ("all_gates_current", self._guard_all_gates_current, GATE)]
        return [GuardRegistration(name, guard, (NON_MUTATING,), replace=True, role=role)
                for name, guard, role in own] + [
            GuardRegistration("evidence_only_complete", self._guard_evidence_only_complete, role=GATE)]

    def _guard_implementer_active(self, ctx, work_id, unit, to) -> None:
        inv = ctx.state["invocations"].get((unit.get("execution") or {}).get("invocation") or "")
        if not inv or inv["status"] != "active":
            raise GateUnsatisfied(f"{work_id} has no active executor for its current attempt")

    def _guard_ready_for_review(self, ctx, work_id, unit, to) -> None:
        gc = self.gates.gate_context(ctx.state, work_id)
        if not self.gates.review_gates(gc):
            raise GateUnsatisfied("no review gate applies; accept the record (`aew work accept`) or verify it")
        self.gates.require_gates(gc, self.NM_PRE_REVIEW, what="RUNNING -> REVIEW_PENDING")
        self.gates.record_relied_on(ctx, unit, gc, self.NM_PRE_REVIEW)

    def _guard_ready_for_verification_without_review(self, ctx, work_id, unit, to) -> None:
        gc = self.gates.gate_context(ctx.state, work_id)
        if self.gates.review_gates(gc):
            raise GateUnsatisfied("independent review is required before verification",
                                  required=self.gates.review_gates(gc))
        if not self.gates.verification_gates(gc):
            raise GateUnsatisfied("no verification gate applies; accept the record (`aew work accept`)")
        self.gates.require_gates(gc, self.NM_PRE_REVIEW, what="RUNNING -> VERIFY_PENDING")
        self.gates.record_relied_on(ctx, unit, gc, self.NM_PRE_REVIEW)

    def _guard_review_current(self, ctx, work_id, unit, to) -> None:
        gc = self.gates.gate_context(ctx.state, work_id)
        self.gates.require_gates(gc, self.NM_PRE_REVIEW + self.gates.review_gates(gc),
                                 what="REVIEW_PASSED -> VERIFY_PENDING")

    def _refuse_commit_ready(self, work_id: str) -> None:
        raise IllegalTransition(f"{work_id} is non-mutating: it is never an integration candidate (COMMIT_READY); "
                                "the Lead completes it with `aew work accept`")

    def _guard_commit_ready_without_review_or_verification(self, ctx, work_id, unit, to) -> None:
        self._refuse_commit_ready(work_id)

    def _guard_commit_ready_without_verification(self, ctx, work_id, unit, to) -> None:
        self._refuse_commit_ready(work_id)

    def _guard_all_gates_current(self, ctx, work_id, unit, to) -> None:
        self._refuse_commit_ready(work_id)

    def _guard_evidence_only_complete(self, ctx, work_id, unit, to) -> None:
        if not is_nm_ticket(unit):
            raise IllegalTransition(f"{work_id} is mutating: it reaches DONE only through controlled integration")
        gc = self.gates.gate_context(ctx.state, work_id)
        self.gates.require_gates(gc, gc["obligations"]["gates"], what="-> DONE (record acceptance)")
        if gc["open_required_findings"]:
            raise GateUnsatisfied("mandatory review findings are unresolved and not waived",
                                  findings=[f["id"] for f in gc["open_required_findings"]])
        self.gates.record_relied_on(ctx, unit, gc, list(gc["gates"]))
        ctx.accepted_gates = gc  # type: ignore[attr-defined]  (read by work_accept for the completion record)

    def work_accept(self, *, token: str, work_id: str, reason: str | None = None,
                    binding: str | None = None) -> dict[str, Any]:
        """The Lead accepts a non-mutating Ticket's record: -> DONE with an evidence-only completion record."""
        with self.k.lead_txn(token, "work.accept", reason=reason) as ctx:
            state = ctx.state
            unit = self.units.unit(state, work_id)
            if unit["kind"] != "ticket":
                raise IllegalTransition("Stories and Epics are closed with `aew work close`")
            rec = (unit.get("execution") or {}).get("record")
            if rec is None and is_nm_ticket(unit):
                raise GateUnsatisfied(f"{work_id} has no execution record to accept", work_id=work_id,
                                      unmet={"execute_record": "MISSING"})
            approval.compare("work.accept", rec["id"] if rec else work_id, binding,
                             approval.execution_record_digest(rec) if rec else None, work_id=work_id)
            decision, path, change = self.complete_in(ctx, work_id, reason=reason, binding=binding)
            ctx.summary = f"{work_id} accepted -> DONE ({decision})"
            self.units.before_commit(ctx)
        self.prune_observations()
        return {"ok": True, "work_id": work_id, "decision": decision, "completion_record": path,
                "transition": change, "revision": ctx.session.committed_revision}

    def complete_in(self, ctx: TxnContext, work_id: str, *, reason: str | None = None,
                    binding: str | None = None) -> tuple[str, str, dict[str, str]]:
        """Accept the unit's ingested record and take it to DONE, inside the caller's transaction, where its guard
        allows (every gate current, no open mandatory finding): the acceptance decision, the evidence-only completion
        record and the transition, as (decision id, completion path, change). A refusal raises before anything
        changes."""
        state = ctx.state
        unit = self.units.unit(state, work_id)
        rule = transitions.check(unit["state"], "DONE", "accept")
        self.units.check_guard(rule.guard, ctx, work_id, unit, "DONE")
        gc = ctx.accepted_gates  # type: ignore[attr-defined]
        execution = unit["execution"]
        decision = self.k.new_decision(
            ctx, "evidence_acceptance", f"{work_id} record {execution['record']['id']} accepted", work_unit=work_id,
            evidence_refs=[r["path"] for r in unit.get("evidence", []) if r["id"] == execution["record"]["id"]],
            reason=reason, body=f"{execution['record']['id']}@record:{binding}\n" if binding else "")
        path = f"work/{work_id}/completion.md"
        text = self._evidence_only_completion(state, work_id, unit, gc, decision)
        ctx.session.write(path, text)
        ctx.refs.append(path)
        unit["completion_record"] = path
        unit["completion_sha256"] = sha256_text(text)
        change = self.units.set_state(unit, "DONE", reason or f"record accepted ({decision})", state=state)
        return decision, path, change

    def _evidence_only_completion(self, state: dict[str, Any], work_id: str, unit: dict[str, Any],
                                  gc: dict[str, Any], decision: str) -> str:
        plan = unit.get("plan") or {}
        execution = unit["execution"]
        meta = {
            "schema": "aew/completion/v1", "work_unit": work_id, "kind": "evidence_only", "at": utc_now(),
            "decision": decision,
            "plan": {"revision": plan.get("accepted"), "sha256": plan.get("sha256")},
            "execution": {k: execution.get(k) for k in ("attempt", "invocation", "archetype", "card", "expected_kind",
                                                        "selected_by", "observed_commit", "ref_pin")
                          if k in execution},
            "accepted_record": execution["record"],
            "record_freshness": (gc["gates"].get("execute_record") or {}).get("freshness"),
            "gates": {g: v["status"] for g, v in gc["gates"].items()},
            "basis": sorted({execution["record"]["id"]} | {v["evidence"] for v in gc["gates"].values()
                                                             if isinstance(v.get("evidence"), str)}),
            "evidence": [{"id": e["id"], "kind": e["kind"], "result": e["result"], "sha256": e["sha256"]}
                         for e in unit.get("evidence", [])],
            "waivers": unit.get("waivers", []),
            "superseded_attempts": [{"attempt": h.get("attempt"), "invocation": h.get("invocation"),
                                     "ended": h.get("ended"), "record": (h.get("record") or {}).get("id"),
                                     "reason": h.get("retired_reason")}
                                    for h in unit.get("execution_history", [])],
        }
        body = (f"# Completion — {work_id}: {unit['title']}\n\nEvidence-only Ticket: the Lead accepted the "
                f"{execution['expected_kind']} produced by attempt {execution['attempt']} "
                f"({execution['card']['id']}, selected by {execution['selected_by']}). No source was changed or "
                "integrated.\n")
        return render_frontmatter(meta, body)

    def invoke_evidence_unit(self, *, token: str, work_id: str, role: str | None,
                             card: str | None, scope: str, execution_profile: dict[str, Any] | None = None,
                             launch: bool = False, _ctx: TxnContext | None = None) -> dict[str, Any]:
        """Review/verify invocations for a non-mutating Ticket, bound to the record they evaluate."""
        txn = self.k.lead_txn(token, "invoke.create") if _ctx is None else nullcontext(_ctx)
        with txn as ctx:
            ctx.execution_request, ctx.launch_request = execution_profile, launch
            decision = self.dispatch.decide_in(ctx, "invoke.create.non_mutating", work_id, role=role, card_id=card,
                                               scope=scope)
            chosen, record, ev = decision.facts["card"], decision.facts["record"], decision.facts["evidence"]
            # The reviewer/verifier observes exactly the source the executor observed.
            inv_id, inv_token, snapshot = self.dispatch_observer(
                ctx, work_id, card=chosen, scope="observation", commit=ev["evaluated_snapshot"]["base_revision"],
                subject={"id": record["id"], "sha256": record["sha256"]},
                env=R.CHECKOUT_ENV if ctx.state["work"][work_id].get("review_ref") else None)  # E168, as its executor's
            ctx.summary = f"{inv_id} ({chosen.id} / {chosen.archetype}) dispatched for {work_id}'s {record['id']}"
        inv = ctx.state["invocations"][inv_id]
        return {"ok": True, "invocation": inv_id, "invocation_token": inv_token, "role": chosen.archetype,
                "role_card": chosen.id, "scope": "observation", "subject": inv["subject"],
                "evaluated_snapshot": snapshot, "observation": inv["observation"],
                "pack": slices.for_lead(inv.get("pack")),
                "revision": ctx.session.committed_revision}

    @staticmethod
    def record_review_findings(unit: dict[str, Any], ev: dict[str, Any], evidence_id: str) -> None:
        """Same finding bookkeeping as M1 review ingest (resolved earlier findings; required vs noted)."""
        findings = unit.setdefault("findings", [])
        known = {f["id"] for f in findings}
        for rid in ev["review"].get("resolved_findings", []):
            target = next((f for f in findings if f["id"] == rid), None)
            if target is None:
                raise ValidationFailed(f"review resolves unknown finding {rid}")
            target.update(status="resolved", resolved_by=evidence_id)
        for f in ev["review"]["findings"]:
            fid = f"{evidence_id}#{f['id']}"
            if fid not in known:
                findings.append({"id": fid, "severity": f["severity"], "summary": f["summary"],
                                 "location": f.get("location"), "required": f["required"],
                                 "status": "open" if f["required"] else "noted", "source": evidence_id})

    def check_ingest_report(self, state: dict[str, Any], work_id: str, evidence_id: str,
                            kind: str) -> dict[str, Any]:
        unit = self.units.unit(state, work_id)
        self._require_nm_ticket(unit, work_id, "this ingest")
        expected_state = "REVIEW_PENDING" if kind == "review" else "VERIFY_PENDING"
        if unit["state"] != expected_state:
            raise IllegalTransition(f"{work_id} is {unit['state']}, not {expected_state}. "
                                    f"{transitions.next_steps(unit['state'], work_id)}".rstrip())
        ev = self.inputs.find_unit_evidence(work_id, evidence_id)
        inv = state["invocations"][ev["producer"]["invocation"]]
        role = "reviewer" if kind == "review" else "verifier"
        if ev["kind"] != kind or inv["role"] != role or inv["work_unit"] != work_id:
            raise IllegalTransition(f"{evidence_id} is not a {kind} of {work_id}")
        record = (unit.get("execution") or {}).get("record") or {}
        if ev.get("subject") != {"id": record.get("id"), "sha256": record.get("sha256")}:
            raise GateUnsatisfied(f"{evidence_id} evaluated {ev.get('subject')}, not {work_id}'s current record "
                                  f"{record.get('id')} (stale)")
        plan = unit.get("plan") or {}
        if ev.get("plan_revision") != E.plan_binding(plan):
            raise GateUnsatisfied(f"{evidence_id} was produced under another plan than the accepted one")
        self.require_observation_intact(ev["producer"]["invocation"], inv)
        return ev

    def _query_ingest_report(self, state: dict[str, Any], work_id: str, args: dict[str, Any], kind: str) -> Any:
        return self.gates.query_report_finality(state, args,
            lambda: self.check_ingest_report(state, work_id, str(args.get("evidence")), kind))

    def ingest_evidence_unit_report(self, *, token: str, work_id: str, evidence_id: str,
                                    kind: str) -> dict[str, Any]:
        """Lead ingests a review/verification of a non-mutating Ticket's accepted record."""
        op = "review.ingest" if kind == "review" else "verify.ingest"
        with self.k.lead_txn(token, op) as ctx:
            ctx.events.append({"kind": "evidence.ingested", "work": work_id,
                               "evidence_kind": "review" if kind == "review" else "verification", "ids": [evidence_id]})
            state = ctx.state
            unit = self.units.unit(state, work_id)
            ev = self.check_ingest_report(state, work_id, evidence_id, kind)
            if kind == "review":
                self.record_review_findings(unit, ev, evidence_id)
            self.gates.pin_evidence(ctx, unit, ev)
            self.invocations.complete_invocation(state, ev["producer"]["invocation"])
            gc = self.gates.gate_context(state, work_id)
            change = None
            if kind == "review":
                open_required = G.open_required_findings(unit)
                pending = G.unmet(gc["gates"], self.gates.review_gates(gc))
                to = "REVIEW_FAILED" if ev["review"]["disposition"] != "pass" or open_required else (
                    None if pending else "REVIEW_PASSED")
                via = "review.ingest"
            else:
                unit["last_verification"] = {"evidence": evidence_id, "result": ev["result"], "scope": "ticket"}
                to = {"pass": "VERIFIED", "fail": "VERIFICATION_FAILED"}.get(ev["result"], "VERIFICATION_INCONCLUSIVE")
                pending = G.unmet(gc["gates"], self.gates.verification_gates(gc)) if to == "VERIFIED" else {}
                if pending:
                    to = None
                via = "verify.ingest"
            if to:
                transitions.check(unit["state"], to, via)
                change = self.units.set_state(unit, to, f"{kind} {evidence_id}: {ev['result']}", state=state)
            ctx.refs.append(ev["_path"])
            ctx.summary = f"{work_id} {kind} {evidence_id} ingested" + (f" -> {to}" if to else " (pending)")
            self.units.before_commit(ctx)
        self.prune_observations()
        return {"ok": True, "work_id": work_id, "transition": change, "pending": pending,
                "revision": ctx.session.committed_revision, **ctx.result_advisories()}

    def plan_adopt(self, *, token: str, work_id: str, evidence_id: str, source: str,
                   reason: str | None = None, review: list[str] | None = None, verify: list[str] | None = None,
                   no_assurance: bool = False) -> dict[str, Any]:
        """Create a *proposed* plan revision on any unit from an accepted Planner plan_proposal (ADR-0008)."""
        with self.k.lead_txn(token, "plan.adopt", reason=reason) as ctx:
            state = ctx.state
            unit = self.units.unit(state, work_id)
            if unit["state"] in H.TERMINAL:
                raise IllegalTransition(f"{work_id} is {unit['state']}")
            assurance = self.roles.resolve_plan_assurance(unit, review=review, verify=verify, none=no_assurance)
            src = self.units.view(state, source)  # the source is usually finished, so archived (R7)
            rec = (src.get("execution") or {}).get("record") or {}
            if not (is_nm_ticket(src) and src["state"] == "DONE" and rec.get("id") == evidence_id
                    and rec.get("kind") == "plan_proposal"):
                raise UsageError(f"{evidence_id} is not the accepted plan_proposal of a DONE planning Ticket {source}")
            ev = self.inputs.find_unit_evidence(source, evidence_id)
            if ev["_sha256"] != rec["sha256"]:
                create = fields_command(
                    "aew work create ticket --non-mutating --card planner --class <0-4> --scope '<path glob>' "
                    "--goal '<goal>'", "title", "<title>",
                )
                raise GateUnsatisfied(
                    f"{evidence_id} no longer matches {source}'s accepted plan proposal. "
                    f"First create a new planning Ticket:\n\n{create}\n\nAccept its plan, then dispatch it with "
                    f"`aew work dispatch <T>`",
                    evidence=evidence_id, expected=rec["sha256"], current=ev["_sha256"],
                )
            commit = self.k.authoritative_commit()
            fresh = F.record_freshness(self.k.repo_root, ev, commit)
            if not F.is_acceptable_input(fresh) and not self.inputs.acknowledged(unit, evidence_id, ev["_sha256"],
                                                                           commit or ""):
                raise InputStale(f"{evidence_id} is {fresh['status']} against the current source; acknowledge it for "
                                 f"{work_id} first (`aew work acknowledge-input`) or plan again", freshness=fresh)
            _, body = parse_frontmatter((self.k.aew_root / ev["_path"]).read_text(encoding="utf-8"))
            proposal = ev.get("proposal") or {}
            producer = ev["producer"]["invocation"]  # the source is finished: its planner may be archived with it
            inv = state["invocations"].get(producer) or self.archive.archived_invocation(state, producer) or {}
            path, revision = self.units.propose(
                ctx, work_id, unit, body=body, reason=reason, affected_paths=proposal.get("affected_paths"),
                assurance=assurance, author={"role": "planner", "invocation": ev["producer"]["invocation"],
                        "card": (inv.get("card") or {}).get("id"), "adopted_by_generation": ctx.actor["generation"]},
                source_evidence={"id": evidence_id, "sha256": ev["_sha256"], "work_unit": source,
                                 "invocation": ev["producer"]["invocation"]})
            ctx.summary = f"{work_id} plan v{revision} adopted from {evidence_id} (proposed)"
            self.units.before_commit(ctx)
        return {"ok": True, "work_id": work_id, "revision_number": revision, "path": path,
                "revision": ctx.session.committed_revision}

    def plan_reconfirm(self, *, token: str, work_id: str, reason: str,
                       binding: str | None = None) -> dict[str, Any]:
        """Rebind an accepted plan to its ancestors' current plans after they changed (fail-closed binding)."""
        if not (reason and reason.strip()):
            raise UsageError("reconfirming a plan under changed ancestor plans needs a reason")
        with self.k.lead_txn(token, "plan.reconfirm", reason=reason) as ctx:
            state = ctx.state
            unit = self.units.unit(state, work_id)
            problem = self.units.plan_binding_problem(state, work_id)
            if problem is None:
                raise UsageError(f"{work_id}'s accepted plan is bound to its ancestors' current plans; nothing to "
                                 "reconfirm")
            snapshot = self.units.ancestor_plan_snapshot(state, work_id)
            approval.compare("plan.reconfirm", work_id, binding, approval.digest(snapshot))
            decision = self.k.new_decision(ctx, "plan_reconfirmation",
                                         f"{work_id} plan v{unit['plan']['accepted']} reconfirmed under current "
                                         "ancestor plans", work_unit=work_id, reason=reason,
                                         body=f"Binding problem resolved: {problem}\n",
                                         evidence_refs=[f"{work_id}@record:{binding}"] if binding else [])
            unit["plan"]["ancestor_plans"] = snapshot
            unit["plan"].pop("bindings_invalidated", None)
            unit["plan"].setdefault("reconfirmations", []).append({"decision": decision, "at": utc_now()})
            ctx.summary = f"{work_id} plan reconfirmed ({decision})"
            self.units.before_commit(ctx)
        return {"ok": True, "work_id": work_id, "decision": decision, "revision": ctx.session.committed_revision}
