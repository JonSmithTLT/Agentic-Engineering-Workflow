"""Assignment, mutation workspaces, evaluated snapshots and invocations (WC §8, §8.1, §9.9, §15.4)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

from aew.engine import gates as G
from aew.engine import transitions
from aew.engine.authority import issue_token, revoke
from aew.engine.base import TxnContext
from aew.engine.conflicts import live_mutating_tickets
from aew.engine.dependencies import effective_edge_set, readiness_blockers
from aew.engine.dispatch import GuardRegistration as DispatchGuard
from aew.engine.dispatch import blocker_from, checked
from aew.engine.harness_ops import maps_launch_snapshot
from aew.engine.queue_ops import is_custodian
from aew.engine.requirement_ops import RequirementIntake
from aew.errors import (
    ConcurrencyLimit,
    ContainmentUnavailable,
    DependencyUnsatisfied,
    GateUnsatisfied,
    HarnessIncompatible,
    IllegalTransition,
    NotFound,
    PermissionDenied,
)
from aew.harness import agentenv, base, registry, runlog
from aew.harness import contract as K
from aew.knowledge import evidence as E
from aew.knowledge.records import format_id
from aew.policy import execution as X
from aew.roles import NON_MUTATING_EXECUTORS
from aew.snapshot import fingerprint
from aew.util import utc_now
from aew.workspace import worktrees

if TYPE_CHECKING:
    from aew.engine.base import Kernel
    from aew.engine.ports import (
        ContextPacksPort,
        CoordinationPort,
        DispatchPort,
        InputsPort,
        InvocationsPort,
        RolesPort,
        WorkUnitsPort,
    )


REVOKE_REASON_MAX = 300  # the characters kept of a reason recorded with an invocation's revoked credential


def _one_line(reason: str) -> str:
    """``reason`` as one line (every run of whitespace a space), cut to ``REVOKE_REASON_MAX`` with the cut counted."""
    line = " ".join(reason.split())
    more = len(line) - REVOKE_REASON_MAX
    return line if more <= 0 else f"{line[:REVOKE_REASON_MAX]} [… {more} more characters]"


class Invocations:
    """Evaluated snapshots and invocations: issue, pin, complete, the workspace an invocation may act in, and recording
    run 1 of a `--launch` dispatch (ADR-0009)."""

    def __init__(self, k: Kernel, *, roles: RolesPort, coordination: CoordinationPort) -> None:
        self.k = k
        self.roles = roles
        self.coordination = coordination

    def snapshot_of(self, path: str | Path, workspace_id: str) -> dict[str, Any]:
        fp = self.k.manifest.get("fingerprint") or {}
        return fingerprint.evaluated_snapshot(Path(path), workspace_id, exclude=list(fp.get("exclude", [])),
                                              **self.k.check_cache_inputs())

    def current_snapshot(self, unit: dict[str, Any]) -> dict[str, Any] | None:
        ws = unit.get("workspace")
        if not ws or ws.get("status") != "active" or not Path(ws["path"]).exists():
            return None
        return self.snapshot_of(ws["path"], ws["id"])

    @staticmethod
    def require_free_assurance_card(state: dict[str, Any], work_id: str, archetype: str, card_id: str, *,
                                    scope: str) -> None:
        """Ticket and candidate verification occupy separate slots even when they use the same card."""
        if archetype not in {"reviewer", "verifier"}:
            return
        for invocation in state["work"][work_id].get("invocations", []):
            current = state["invocations"].get(invocation) or {}
            if (current.get("status") == "active" and current.get("role") == archetype
                    and current.get("scope", "ticket") == scope
                    and (current.get("card") or {}).get("id") == card_id):
                cancel = K.fields_command(f"aew invoke cancel {invocation}", "reason",
                                          "why this active invocation must end")
                raise IllegalTransition(
                    f"{invocation} is still active for {work_id}'s {card_id} card. "
                    f"Pass --card <card> to dispatch a different {archetype} card, or cancel it with:\n\n{cancel}",
                    holding=invocation,
                )

    def new_invocation(
        self,
        ctx: TxnContext,
        role: str,
        work_id: str,
        *,
        scope: str = "ticket",
        specialty: str | None = None,
        workspace: str | None = None,
        workspace_id: str | None = None,
        snapshot: dict[str, Any] | None = None,
        card: Any = None,
    ) -> tuple[str, str]:
        state = ctx.state
        state["counters"]["invocation"] = state["counters"].get("invocation", 0) + 1
        inv_id = format_id("INV", state["counters"]["invocation"])
        token = issue_token(state, "invocation", {"invocation_id": inv_id, "role": role, "work_unit": work_id,
                                                  "generation": state["lead"]["generation"]})
        state["invocations"][inv_id] = {
            "role": role, "work_unit": work_id, "status": "active", "token_id": token.split(".")[1],
            "created_at": utc_now(), "generation": state["lead"]["generation"], "scope": scope,
            "specialty": specialty, "workspace": workspace, "workspace_id": workspace_id, "snapshot": snapshot,
            "pack": None,
        }
        state["invocations"][inv_id]["execution_profile"] = self._resolve_execution(ctx, role, work_id, card)
        if role == "verifier" and scope == "ticket":
            intake = RequirementIntake(self.k)
            trace = intake.scoped_inputs(state, work_id)
            if trace is None and intake.ticket_has_intake(state, work_id):
                raise GateUnsatisfied(f"{work_id} needs a current requirements trace before verification",
                                      reason="requirement_trace_stale", work_id=work_id)
            if trace is not None:
                unresolved = [question["id"] for question in trace["questions"] if question["answer"] is None]
                if unresolved:
                    raise GateUnsatisfied(f"{work_id}'s verification depends on open requirements questions",
                                          reason="requirement_question_open", work_id=work_id, questions=unresolved)
                state["invocations"][inv_id]["verification_requirements"] = trace
        state["work"][work_id]["invocations"].append(inv_id)
        if card is not None:
            self.roles.pin_on(ctx, inv_id, card)
        if ctx.launch_request:
            self._record_launch_run(ctx, inv_id)
        ctx.refs.append(f"invocation:{inv_id}")
        return inv_id, token

    def _resolve_execution(self, ctx: TxnContext, archetype: str, work_id: str, card: Any) -> dict[str, Any] | None:
        """The harness/provider/model/effort pin for a new invocation (ADR-0010); never changed afterwards."""
        return self._execution(ctx.state, archetype, work_id, getattr(card, "id", None), ctx.execution_request)

    def _execution(self, state: dict[str, Any], archetype: str, work_id: str, card_id: str | None,
                   request: dict[str, Any] | None) -> dict[str, Any] | None:
        policy, sha = self.k.execution_policy()
        return X.resolve(policy, sha, archetype=archetype, card_id=card_id,
                         risk_class=G.effective_class(state, work_id), request=request,
                         identity=registry.model_identity)  # the adapter's model identity (ADR-0010, 2026-10-11)

    @staticmethod
    def unprofiled(what: str) -> IllegalTransition:
        """The refusal of a launch with no execution profile: what cannot be launched, why, and what to configure."""
        return IllegalTransition(
            f"{what} has no execution profile, so no harness, provider or model is pinned for it: configure "
            "policy/execution.yaml, or dispatch a new invocation with --profile or --model (ADR-0010)")

    def launch_refusal(self, state: dict[str, Any], work_id: str, role: str) -> IllegalTransition | None:
        """Why a dispatch of ``role`` for ``work_id`` made with `--launch` and no selection of its own would be
        refused at its launch now, or None: the execution policy pins no profile for it, so the run it would launch
        has no harness (``require_launchable``'s refusal, which a `--launch` dispatch meets in its own transaction;
        register E233). The dispatch decision does not ask this: it decides the invocation, not its run. With no
        selection of its own a dispatch is pinned nothing only while the policy is unconfigured, whatever its card."""
        if self._execution(state, role, work_id, None, None):
            return None
        article = "an" if role[:1] in "aeiou" else "a"
        return self.unprofiled(f"{article} {role} dispatched for {work_id}")

    def complete_invocation(self, state: dict[str, Any], inv_id: str, status: str = "completed", *,
                            reason: str | None = None, decision: str | None = None) -> None:
        """``reason``: why it was ended (the Lead's words for `invoke cancel` and a redispatch, the engine's for a
        released workspace), kept with the credential's revocation, the one record of why an invocation's authority
        ended; a replacement's recovery section quotes it (register F36). It is recorded as one line of at most
        ``REVOKE_REASON_MAX`` characters with the cut counted, since the Lead's text is free: the same record is the
        refusal the ended worker's next call gets, the `credential.revoked` event, its run's stop reason and the
        dashboard's authority line (review of #614, m5). ``decision``: the id of the decision that records the ending
        (a redispatch's), appended after the bounded reason, so a long reason never cuts it off (quick check, m7)."""
        inv = state["invocations"][inv_id]
        if inv["status"] == "active":
            inv["status"] = status
            if inv.get("token_id"):  # an engine custody invocation holds no credential (M4-D)
                revoke(state, inv["token_id"], f"invocation {status}" + (f": {_one_line(reason)}" if reason else "")
                       + (f" ({decision})" if decision else ""))
        obs = inv.get("observation")
        if obs and obs.get("status") == "active":
            obs["status"] = "retired"  # its read-only worktree is removed after the commit (ADR-0008)

    def on_state_change(self, state: dict[str, Any], unit: dict[str, Any], change: dict[str, str],
                        reason: str | None) -> None:
        """State hook: a unit that becomes terminal keeps no live invocation."""
        if change["to"] in transitions.TERMINAL:
            # A finished Ticket has no assignments left: no credential outlives it (re-review walk finding). Its
            # lease custodian is ended by the queue in the same transaction, as published or cancelled (M4-D).
            for inv_id in unit.get("invocations", []):
                if not is_custodian(state["invocations"].get(inv_id)):
                    self.complete_invocation(state, inv_id, "cancelled")

    def inspect_workspace(self, unit: dict[str, Any]) -> dict[str, Any]:
        ws = unit.get("workspace")
        if not ws:
            return {"workspace": "none"}
        found = worktrees.inspect(ws["path"], ws.get("base_commit"), **self.k.check_cache_inputs())
        out = {"workspace": ws["id"], **found}
        if found.get("exists"):
            snap = self.snapshot_of(ws["path"], ws["id"])
            out["fingerprint"] = snap["relevant_inputs_fingerprint"]
            out["changed_since_assignment"] = (
                snap["relevant_inputs_fingerprint"] != ws["base_snapshot"]["relevant_inputs_fingerprint"])
        return out

    def release_workspace(self, ctx: TxnContext, unit: dict[str, Any], why: str) -> None:
        """End the current attempt: the workspace stops being live and every active invocation of the
        Ticket is cancelled (credentials revoked). The worktree is left on disk for inspection; the
        branch preserves provenance."""
        ws = unit.get("workspace")
        if ws and ws.get("status") == "active":
            ws["status"] = f"released ({why})"
        for inv_id in unit.get("invocations", []):
            if not is_custodian(ctx.state["invocations"].get(inv_id)):  # the queue ends it (M4-D)
                self.complete_invocation(ctx.state, inv_id, "cancelled", reason=why)

    def require_launchable(self, state: dict[str, Any], inv_id: str, *, relaunch: bool = True) -> dict[str, Any]:
        inv = state["invocations"].get(inv_id)
        if inv is None:
            raise NotFound(f"no invocation {inv_id}")
        if inv["status"] != "active":
            raise IllegalTransition(f"{inv_id} is {inv['status']}; only an active invocation is launched")
        profile = inv.get("execution_profile")
        if not profile:
            raise self.unprofiled(inv_id)
        adapter = registry.load(profile["harness"])  # fails before any commit when it cannot even be loaded
        admission = self._require_provider_key(profile, adapter.PROVIDER_RELAY)
        if relaunch:  # at dispatch the workspace or observation is being allocated in this same transaction
            self.invocation_workspace(state, inv)  # its workspace, candidate or observation is still live
        return {**inv, "provider_key_admission": admission} if admission else inv

    def _require_provider_env(self, names: list[str], *, stored_detail: str | None = None) -> None:
        """Refuse a launch, before anything is committed, when a variable the execution policy's ``provider_env``
        names cannot reach the run's harness server from this process's environment, which is the one the run's
        supervisor inherits (``harness_ops.supervisor_env``). Before, the server started without it and the run failed
        as ``provider_auth_failed``, blaming the provider (M4 user acceptance test). The names are the policy's current
        ones, as the launch contract's are."""
        problems = agentenv.provider_env_problems(names, os.environ)
        if problems:
            raise HarnessIncompatible("the execution policy's provider_env cannot reach the run: "
                                      + "; ".join(why for _, why in problems)
                                      + (f". {stored_detail}." if stored_detail else ""),
                                      reason=base.PROVIDER_ENV_UNUSABLE,
                                      variables=[name for name, _ in problems])

    def _require_provider_key(self, profile: dict[str, Any], provider_relay: bool) -> dict[str, Any] | None:
        """Refuse a launch, before anything is committed, whose pinned provider would get no key on the relay route
        (``netns.provider_key_missing``; the operator's decision of 2026-11-06: AEW does not rely on OpenCode's free
        models, which refused a keyless contained worker), or whose provider needs a client certificate that only the
        relay presents, when the run would have no relay (register E123). The run's supervisor checks both again
        (``_contain``)."""
        from aew.harness.containment import client_cert, netns

        policy, _ = self.k.execution_policy()
        relayed = netns.relay_route(policy, provider_relay)
        provider = profile.get("provider")
        names = netns.worker_provider_names(provider, map(str, (policy or {}).get("provider_env") or []))
        if profile.get("credential") == "plan_login":
            netns.check_plan_login(profile, policy, os.environ, on_relay_route=relayed)
            self._require_provider_env([name for name in names if name != netns.PROVIDER_KEY_ENV.get(str(provider))])
            return {"provider": provider, "credential": "plan_login"}
        stored, unavailable = netns.resolve_worker_key(provider, names, os.environ, policy, on_relay_route=relayed)
        selected = netns.PROVIDER_KEY_ENV.get(str(provider))
        needs_relay = selected in names and selected is not None and not relayed and not agentenv.lookup(
            os.environ, selected,
        )
        self._require_provider_env(
            [name for name in names if (stored is None and unavailable is None) or name != selected],
            stored_detail=(netns.STORED_REQUIRES_RELAY if needs_relay else
                           netns.STORED_REQUIRES_BUILTIN
                           if selected in names and netns.stored_key_override(provider, policy) else None),
        )
        missing = netns.provider_key_missing(provider, names, os.environ, on_relay_route=relayed,
                                              stored=stored is not None)
        if missing is not None:
            message = netns.provider_key_message(str(provider), missing, stored_detail=unavailable)
            if profile.get("rule") == "lead:model" and provider in netns.REFRESHING_UPSTREAMS:
                message += ". To use a plan login, dispatch with `--profile <a plan_login profile>`."
            raise HarnessIncompatible(message,
                                      reason=netns.PROVIDER_KEY_MISSING, variable=missing)
        no_relay = client_cert.no_relay(profile.get("provider"), policy, on_relay_route=relayed)
        if no_relay is not None:
            raise ContainmentUnavailable(no_relay, provider=profile.get("provider"), reason=client_cert.NO_RELAY)
        return {"provider": provider, "generation": list(stored.generation)} if stored else None

    def provider_key_admission(self, inv: dict[str, Any]) -> dict[str, Any]:
        """The name-only admission result, copied to the run entry by the committing caller."""
        result = inv.get("provider_key_admission")
        return {"provider_key_admission": result} if result else {}

    def admitted_key_sources(self, result: dict[str, Any]) -> set[str]:
        launch = result.get("launch") or result
        inv = self.k.store.current()["invocations"].get(launch.get("invocation")) or {}
        entry = next((row for row in inv.get("runs", []) if row["run"] == launch.get("run")), {})
        admission = entry.get("provider_key_admission") or {}
        if admission.get("credential") == "plan_login":
            return set()
        provider = admission.get("provider")
        return {provider} if isinstance(provider, str) else set()

    def _record_launch_run(self, ctx: TxnContext, inv_id: str) -> None:
        """``--launch`` on a dispatch: run 1 adopts the credential this transaction issued."""
        inv = self.require_launchable(ctx.state, inv_id, relaunch=False)
        run = K.run_id(inv_id, 1)
        ctx.state["invocations"][inv_id]["runs"] = [{
            "run": run, "harness": inv["execution_profile"]["harness"], "token_id": inv["token_id"],
            "launched_at": utc_now(), "kind": "dispatch", "generation": ctx.state["lead"]["generation"],
            **self.provider_key_admission(inv),
        }]
        if self.coordination.project_switch(ctx.state) == X.MESSAGING_ENABLED:
            inv["runs"][-1]["coordination"] = {"messaging": X.MESSAGING_ENABLED}
        # the run's map-reads snapshot, as `harness launch` records it (register F15.8)
        ctx.state["invocations"][inv_id]["runs"][-1].update(maps_launch_snapshot(self.k))
        ctx.refs.append(f"run:{run}")

    def invocation_workspace(self, state: dict[str, Any], inv: dict[str, Any]) -> tuple[Path, str, str | None]:
        """The workspace this invocation was dispatched for — and only while it is still live (review M2).

        An invocation is never retargeted to a later workspace or candidate of the same Ticket.
        """
        unit = state["work"][inv["work_unit"]]
        if inv.get("scope") in E.OBSERVER_SCOPES:
            obs = inv.get("observation") or {}
            if obs.get("status") != "active" or not obs.get("path"):
                raise PermissionDenied("this invocation's read-only observation workspace has been retired",
                                       observation=obs.get("id"))
            execution = unit.get("execution") or {}
            if inv["role"] in NON_MUTATING_EXECUTORS and (execution.get("attempt") != inv.get("attempt")
                                                          or execution.get("ended")):
                raise PermissionDenied(f"this executor belongs to attempt {inv.get('attempt')}, which is not "
                                       f"{inv['work_unit']}'s current attempt ({execution.get('attempt')})")
            return Path(obs["path"]), obs["id"], obs.get("commit")
        if inv.get("scope") == "integration":
            integ = unit.get("integration") or {}
            if not integ or integ.get("workspace") != inv.get("workspace") \
                    or inv.get("integration_attempt") != integ.get("attempt"):
                raise PermissionDenied(
                    f"this invocation was dispatched for integration candidate {inv.get('workspace_id')}, which is "
                    "no longer the Ticket's live candidate", dispatched_for=inv.get("workspace"))
            return Path(integ["workspace"]), integ["workspace_id"], integ.get("base")
        ws = unit.get("workspace") or {}
        if ws.get("status") != "active" or ws.get("path") != inv.get("workspace"):
            raise PermissionDenied(
                f"this invocation was dispatched for workspace {inv.get('workspace_id') or inv.get('workspace')}, "
                f"which is no longer the Ticket's live workspace", dispatched_for=inv.get("workspace"),
                current=ws.get("id"), current_status=ws.get("status"))
        return Path(ws["path"]), ws["id"], ws.get("base_commit")

    def run_evidence_binding(self, state: dict[str, Any], run: str) -> dict[str, Any] | None:
        """What a run that ended with its evidence left, for a stage's continue over it (register E400): the run's
        invocation, role and scope, the ids of the evidence it produced (from the sealed store, as ``harness_resume``
        selects them), and whether its expected output is bound to the snapshot its invocation evaluates now: the
        latest record of each kind its run record's contract expected (``expected_kinds``, the set that made its
        supervisor call it ``ended_with_evidence``), each ``gates.bound_to`` that snapshot (#651 review, M1: a check
        run after the report is not the report). ``taken`` lists what is bound. None when that cannot be told: no such
        invocation, no record of the run or of its expected output, a seal the store refuses (``find_evidence``'s
        rule: any integrity problem), or a workspace that is retired or gone. A caller then takes nothing."""
        inv_id = K.invocation_of_run(run)
        inv = state["invocations"].get(inv_id) if inv_id else None
        if inv is None or inv["work_unit"] not in state["work"]:
            return None
        records, problems = E.scan(self.k.aew_root, inv["work_unit"])
        produced = [e for e in records if e["producer"].get("run") == run]
        record = runlog.read_record(runlog.run_dir(self.k.aew_root, run)) or {}
        expected = set((record.get("contract") or {}).get("expected_kinds") or [])
        latest = {e["kind"]: e for e in produced if e["kind"] in expected}  # the scan is in recording order
        if problems or not latest:
            return None
        try:
            path, ws_id, _ = self.invocation_workspace(state, inv)
        except PermissionDenied:
            return None
        if not path.exists():
            return None
        now = self.snapshot_of(path, ws_id)["relevant_inputs_fingerprint"]
        return {"invocation": inv_id, "work_unit": inv["work_unit"], "role": inv["role"],
                "scope": inv.get("scope") or "ticket", "evidence": [e["id"] for e in produced],
                "taken": [e["id"] for e in produced if G.bound_to(e, now)],
                "bound": all(G.bound_to(e, now) for e in latest.values())}

    @staticmethod
    def execution_provenance(inv: dict[str, Any]) -> dict[str, Any]:
        """Engine-owned producer fields (ADR-0010), taken from control state and never from the submission:
        the execution pinned at dispatch, the credential that presented the request, and the harness run
        holding that credential (None for a scripted role)."""
        run = next((r["run"] for r in reversed(inv.get("runs") or []) if r.get("token_id") == inv["token_id"]), None)
        return {"execution_profile": inv.get("execution_profile"), "run": run, "credential": inv["token_id"]}

    @staticmethod
    def card_ref(inv: dict[str, Any]) -> dict[str, Any] | None:
        card = inv.get("card")
        return {k: card[k] for k in ("id", "version", "sha256")} if card else None


def mutating_cap(gates: dict[str, Any]) -> int:
    """The policy's mutating concurrency (``gates.yaml`` ``mutating_concurrency``; absent, the default AEW writes,
    ``DEFAULT_GATES``). Each mutating Ticket works in its own worktree and integrates through the serialized,
    CAS-published path, so more than one may hold a live workspace (M4-C, m4-ambiguity-report.md §2.5), and the launch
    conflict check holds a pair whose scopes overlap (E151). Admission and ``doctor`` both read it here, so what
    ``doctor`` reports is what admission enforces."""
    from aew.knowledge.manifest import DEFAULT_GATES  # local, as gates.py's: manifest imports nothing from engine

    return max(1, int(gates.get("mutating_concurrency") or DEFAULT_GATES["mutating_concurrency"]))


class Assignment:
    """Assigning a mutating Ticket: its mutation workspace and implementer (WC §8, §8.1). Its legality is the
    ``work.assign`` dispatch entrypoint's guards (M4-A), evaluated in the order the checks always ran."""

    def __init__(self, k: Kernel, *, units: WorkUnitsPort, roles: RolesPort, invocations: InvocationsPort,
                 inputs: InputsPort, packs: ContextPacksPort, dispatch: DispatchPort) -> None:
        self.k = k
        self.units = units
        self.roles = roles
        self.invocations = invocations
        self.inputs = inputs
        self.packs = packs
        self.dispatch = dispatch

    @staticmethod
    def _mutating_slots_in_use(state: dict[str, Any]) -> list[str]:
        """Mutating Tickets holding a live workspace, whatever their state (review M2)."""
        return live_mutating_tickets(state)

    def mutating_cap(self) -> int:
        return mutating_cap(self.k.policy("gates"))

    # ---- the work.assign guards (the shared ones serve the non-mutating entrypoints too)

    def dispatch_guards(self) -> list[DispatchGuard]:
        return [DispatchGuard("assign.kind", self._g_kind),
                DispatchGuard("transition.assign", self._g_transition),
                DispatchGuard("source.commit", self._g_source),
                DispatchGuard("readiness", self._g_readiness),
                DispatchGuard("workspace.free", self._g_workspace_free),
                DispatchGuard("cap.mutating", self._g_cap),
                DispatchGuard("card.implementer", self._g_card),
                DispatchGuard("inputs.current", self._g_inputs)]

    @staticmethod
    def _g_kind(state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        unit = state["work"][work_id]
        if unit["kind"] != "ticket":
            return blocker_from(IllegalTransition("only Tickets are assigned"))
        if not unit["mutating"]:
            # Assignment allocates a mutation workspace and an implementer; an evidence-only Ticket must
            # never receive either (it would bypass the mutating cap). It is dispatched instead:
            # investigator/researcher/planner card, read-only observation, no workspace (ADR-0008).
            return blocker_from(IllegalTransition(
                f"{work_id} is a non-mutating (evidence-only) Ticket; it never receives a mutation workspace or an "
                f"implementer. Dispatch it with `aew work dispatch {work_id}` (the M2 non-mutating "
                "path)"))
        facts["archetype"] = "implementer"
        return None

    @staticmethod
    def _g_transition(state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        return checked(lambda: transitions.check(state["work"][work_id]["state"], "ASSIGNED", "assign"))

    def _g_source(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        base = self.k.authoritative_commit()
        if base is None:
            return blocker_from(IllegalTransition(f"authoritative branch {self.k.authoritative_branch} has no commits"))
        facts["base"] = facts["inputs_at"] = base
        facts["digests"]["source"] = base
        return None

    def _g_readiness(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        base = facts["base"]
        blockers = readiness_blockers(state, state["work"][work_id], repo_root=self.k.repo_root, base_commit=base,
                                      work_id=work_id, plan_problem=self.units.plan_binding_problem)
        if not blockers:
            return None
        if facts["entrypoint"] == "work.assign":
            return blocker_from(DependencyUnsatisfied(
                f"{work_id} cannot be assigned: its recorded source snapshot would not contain every "
                "satisfied dependency", blockers=blockers, base_commit=base))
        return blocker_from(DependencyUnsatisfied(f"{work_id} cannot be dispatched", blockers=blockers))

    def _g_workspace_free(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        unit = state["work"][work_id]
        if work_id in self._mutating_slots_in_use(state):
            return blocker_from(IllegalTransition(
                f"{work_id} still holds live workspace {unit['workspace']['id']}; release it before a new assignment"))
        return None

    def _g_cap(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        busy = self._mutating_slots_in_use(state)
        cap = self.mutating_cap()
        if len(busy) >= cap:
            return blocker_from(ConcurrencyLimit(
                f"mutating concurrency is {cap} (gates policy `mutating_concurrency`); {busy} still hold "
                "unintegrated workspaces; integrate or cancel one of them to free a place", holding=busy, cap=cap))
        return None

    def _g_card(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        def resolve() -> None:
            facts["card"] = self.roles.resolve_card(state, work_id, "execute", card_id=None, role="implementer")
        return checked(resolve)

    def _g_inputs(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        """Consumed non-mutating records must still describe the source the dispatch uses (ADR-0008)."""
        if facts.get("inputs_skip"):
            facts["inputs"] = []
            return None

        def current() -> None:
            facts["inputs"] = self.inputs.dispatch_inputs(state, work_id, facts.get("inputs_at"))
        return checked(current)

    # ---- the route

    def work_assign(self, *, token: str, work_id: str,
                    execution_profile: dict[str, Any] | None = None, launch: bool = False) -> dict[str, Any]:
        with self.k.lead_txn(token, "work.assign") as ctx:
            ctx.execution_request, ctx.launch_request = execution_profile, launch
            state = ctx.state
            unit = self.units.unit(state, work_id)
            decision = self.dispatch.decide_in(ctx, "work.assign", work_id)
            base, card, inputs = decision.facts["base"], decision.facts["card"], decision.facts["inputs"]
            unit["attempts"] = unit.get("attempts", 0) + 1
            referenced = {u["workspace"]["path"] for u in state["work"].values()
                          if (u.get("workspace") or {}).get("status") == "active"}
            ws = worktrees.allocate(
                repo_root=self.k.repo_root, aew_root=self.k.aew_root, workspaces_root=self.k.workspaces_root(),
                work_id=work_id, attempt=unit["attempts"], base_commit=base, referenced_paths=referenced,
            )
            try:
                snapshot = self.invocations.snapshot_of(ws["path"], ws["id"])
                ws["base_snapshot"] = snapshot
                # The dependencies this attempt is dispatched with; completion re-checks them (M2 review B2).
                ws["dependencies"] = effective_edge_set(state, work_id)
                unit["workspace"] = ws
                inv_id, inv_token = self.invocations.new_invocation(ctx, "implementer", work_id, workspace=ws["path"],
                                                         workspace_id=ws["id"], snapshot=snapshot, card=card)
                unit["implementer_invocation"] = inv_id
                state["invocations"][inv_id]["inputs"] = inputs
                self.packs.build_pack(ctx, inv_id)
                change = self.units.set_state(unit, "ASSIGNED", f"assigned to {inv_id} in {ws['id']}", state=state)
                ctx.summary = f"{work_id} assigned: {ws['id']} at {base[:12]}"
                self.units.before_commit(ctx)
            except BaseException:
                worktrees.remove(self.k.repo_root, ws["path"])
                raise
        return {"ok": True, "work_id": work_id, "workspace": ws, "invocation": inv_id,
                "invocation_token": inv_token, "role_card": card.id, "transition": change,
                "dispatch": decision.to_dict(), "revision": ctx.session.committed_revision}
