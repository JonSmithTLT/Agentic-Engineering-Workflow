"""Harness runs of invocations (ADR-0009): launch, credential rotation, custody handoff, status.

A run ``R-<INV>-<n>`` is one harness execution of an invocation, recorded in control state as
``inv.runs[] = {run, harness, token_id, launched_at, kind, generation}``. The engine records runs and
rotates credentials; it never infers anything from a harness: a run that ends, crashes or is lost changes
no AEW state (success is never inferred, WC §8.2). What happened in a run is local telemetry
(``.aew/local/harness/runs/<run>/``), never read by a gate.

Credential custody: the credential of a launched run exists only in the launching process's memory,
then in the supervisor's memory (handed over through the supervisor's stdin pipe). It is never printed,
written, placed in an environment, or given to a model-controlled process.

* ``--launch`` on a dispatch records run 1, which adopts the credential the dispatch issued in-process.
* Every ``aew harness launch`` rotates the credential in the same commit that records the new run: the old
  credential is revoked (``rotated: R-…``), so at most one run can act for an invocation. A credential
  that was ever printed (a dispatch without ``--launch``) dies at the first launch.
"""

from __future__ import annotations

import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from aew import process_kind
from aew.engine import approval, faults, outbox
from aew.engine import hierarchy as H
from aew.engine.authority import ROLE_OPERATIONS, require_invocation, require_lead, rotate_invocation_token
from aew.engine.dispatch import GuardRegistration as DispatchGuard
from aew.engine.dispatch import blocker_from, checked
from aew.engine.nonmutating_ops import is_nm_ticket
from aew.engine.request_ids import ControlRequest
from aew.engine.store import Transition
from aew.errors import (
    AEWError,
    HarnessLaunchFailed,
    IllegalTransition,
    MessagingSnapshotMismatch,
    NotFound,
    RunLive,
    TurnEndNeedsMessaging,
    UsageError,
)
from aew.harness import containment, procs, registry, runlog, wake_queue
from aew.harness import contract as K
from aew.harness import delivery as L
from aew.harness import progress as P
from aew.harness.base import LAUNCH_REFUSALS, RELAY_FAMILY_SHOWN
from aew.harness.bridge import MAP_OPERATIONS, MAP_SEMANTIC_OPERATIONS
from aew.harness.lead_wait import Cap, capped_result
from aew.knowledge import context as ctxmod
from aew.knowledge import evidence as E
from aew.policy import execution as X
from aew.roles import archetype, granted_capabilities
from aew.skills import plan as skills_plan
from aew.snapshot.fingerprint import changed_paths
from aew.util import IS_WINDOWS, sha256_text, utc_now

if TYPE_CHECKING:
    from aew.engine.base import Kernel
    from aew.engine.ports import (
        ArchivePort,
        ContextPacksPort,
        CoordinationPort,
        DispatchPort,
        GatesPort,
        InvocationsPort,
    )

# Never handed to a supervisor (and therefore never to a harness or an agent).
SCRUBBED_ENV = K.CREDENTIAL_ENV
ACK_WAIT_S = float(os.environ.get("AEW_LAUNCH_ACK_S", "90"))


def record_told(aew_root: Path, result: Mapping[str, Any], *, lead: bool) -> None:
    """What a wait's ``result`` returned, recorded in the run's directory so that neither a later wait nor a wake says
    it again: the newest trigger it returned (``runlog.write_returned``), or, for a run's end, every trigger the run
    had. With ``lead`` (the Lead's own wait: its typed tool, or a shell wait its broker relayed), the Lead has the end
    too (``runlog.write_end_returned``), so no ``run_ended`` wake follows. Any other wait, such as the operator's at a
    terminal, leaves the Lead to be woken. A store writer's call: a relayed read's process writes nothing, and the
    broker that served it records what it printed."""
    run = result.get("run")
    if result.get("timed_out") is not False or not isinstance(run, str):
        return
    directory = runlog.run_dir(aew_root, run)
    triggers = result.get("triggers")
    if isinstance(triggers, list):  # a trigger: the run still works
        seqs = [t["seq"] for t in triggers if isinstance(t, Mapping) and type(t.get("seq")) is int]
        if seqs:
            try:
                runlog.write_returned(directory, max(seqs))
            except PermissionError:
                pass  # the completed wait is still deliverable
        return
    if lead:
        runlog.write_end_returned(directory)
    digest = (result.get("runs") or {}).get(run)
    if isinstance(digest, Mapping) and type(digest.get("trigger_seq")) is int:  # the run is over: none of it is news
        try:
            runlog.write_returned(directory, digest["trigger_seq"])
        except PermissionError:
            pass  # the end receipt above remains valid


def scrubbed_env(base: dict[str, str] | None = None) -> dict[str, str]:
    """The launching process's environment minus every credential-bearing variable."""
    return K.scrub_credentials(dict(os.environ if base is None else base))


def supervisor_env(base: dict[str, str] | None = None) -> dict[str, str]:
    """A run supervisor's environment: :func:`scrubbed_env`, with its import path pinned to the engine's own
    (``procs.engine_imports``), since the supervisor receives the run's credential. What it hands the harness is built
    from an allow-list (``agentenv``, ``server_env``), so the pin never reaches a harness or a check."""
    return procs.engine_imports(scrubbed_env(base))


class Harness:
    """Harness runs of invocations (ADR-0009) and the next action each run implies."""

    def __init__(self, k: Kernel, *, invocations: InvocationsPort, packs: ContextPacksPort, gates: GatesPort,
                 archive: ArchivePort, dispatch: DispatchPort, coordination: CoordinationPort) -> None:
        self.k = k
        self.dispatch = dispatch
        # Only for `harness send`'s route: the project's adopted messaging switch (F9-A plan v4 amendment 2 §3.1). It
        # comes through the port so that this module never imports coordination (F9 invariant 1).
        self.coordination = coordination
        self.invocations = invocations
        self.packs = packs
        self.gates = gates
        self.archive = archive

    # ---- the dispatch guards of ``harness launch`` (M4-A): a run receives the invocation's (rotated) authority

    def dispatch_guards(self) -> list[DispatchGuard]:
        return [DispatchGuard("launch.launchable", self._g_launchable),
                DispatchGuard("launch.pack", self._g_pack),
                DispatchGuard("launch.not_live", self._g_not_live)]

    def _g_launchable(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        def check() -> None:
            inv = self.invocations.require_launchable(state, facts["invocation"])
            facts.update(inv=inv, archetype=inv["role"])
        return checked(check)

    def _g_pack(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        inv, invocation = facts["inv"], facts["invocation"]
        pack = self._regenerated_pack(state, invocation)
        if pack["sha256"] != (inv.get("pack") or {}).get("sha256"):
            return blocker_from(IllegalTransition(
                f"{invocation}'s context pack no longer matches the pack pinned at dispatch (its inputs or AEW's pack "
                "text changed); dispatch a new invocation rather than relaunching this one",
                pinned=(inv.get("pack") or {}).get("sha256"), now=pack["sha256"]))
        return None

    def _g_not_live(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        runs = facts["inv"].get("runs") or []
        previous = runs[-1] if runs else None
        invocation = facts["invocation"]
        if previous and not facts.get("replace") and runlog.may_be_live(
                runlog.run_dir(self.k.aew_root, previous["run"]), previous["launched_at"]):
            stop = K.fields_command(f"aew harness stop {previous['run']}", "reason", "superseded run is still live")
            return blocker_from(RunLive(
                f"{previous['run']} may still be running; stop it with:\n\n{stop}\n\n"
                f"or relaunch with `aew harness launch {invocation} --prior-value {previous['run']} "
                "--replace` (its credential is revoked either way)", run=previous["run"]))
        return None

    def harness_launch(self, *, token: str, invocation: str, replace: bool = False,
                       request_id: str | None = None, prior_value: str | None = None) -> dict[str, Any]:
        """Launch (or relaunch) a harness run: rotate the credential, record the run, hand custody over. Its legality
        is the ``harness.launch`` dispatch entrypoint's guards (M4-A)."""
        request = ControlRequest.prepare(request_id, invocation=invocation, replace=replace)
        with self.k.lead_txn(token, "harness.launch", request=request) as ctx:
            approval.require_binding("harness.launch", invocation, "run", prior_value)
            if request is not None and ctx.replayed is not None:
                replay = ctx.replayed
                invocation = replay["invocation"]
                run = replay["run_record"]
                status_command = f"aew harness status {invocation}"
                status, _ = runlog.observed_status(runlog.run_dir(self.k.aew_root, run["run"]))
                target = ctx.state["invocations"][invocation]
                recovery = ({"recovery": self._unconfirmed_recovery(invocation, run)}
                            if status == K.UNCONFIRMED and target["status"] == "active"
                            and target["runs"][-1]["run"] == run["run"] else {})
                return replay | recovery | {"ok": status not in (K.UNCONFIRMED, K.UNREADABLE), "spawn": status,
                                            "supervisor_status": status_command,
                                            "next_action": f"Check `{status_command}`."}
            state = ctx.state
            target = state["invocations"].get(invocation)
            if target is None:
                raise NotFound(f"no invocation {invocation}")
            approval.prior("harness.launch", invocation, "run", prior_value, approval.run_value(target),
                           root=self.k.aew_root, state=ctx.state,
                           event=lambda e: e["kind"] == "run.added" and e["invocation"] == invocation)
            self.dispatch.decide_in(ctx, "harness.launch", target["work_unit"], invocation=invocation,
                                    replace=replace)
            inv = state["invocations"][invocation]
            runs = inv.setdefault("runs", [])
            previous = runs[-1] if runs else None
            run = K.run_id(invocation, len(runs) + 1)
            stop_old = self._record_request(previous, "stop", {"reason": f"superseded by {run}"}) if previous else None
            credential = rotate_invocation_token(state, invocation, f"rotated: {run}")
            run_record = {"run": run, "harness": inv["execution_profile"]["harness"], "token_id": inv["token_id"],
                          **self.invocations.provider_key_admission(ctx.dispatch_decisions[-1].facts["inv"]),
                          "launched_at": utc_now(),
                          "kind": "relaunch" if previous else "launch", "generation": state["lead"]["generation"]}
            runs.append(run_record)
            if self.coordination.project_switch(state) == X.MESSAGING_ENABLED:
                runs[-1]["coordination"] = {"messaging": X.MESSAGING_ENABLED}
            runs[-1].update(maps_launch_snapshot(self.k))
            ctx.refs.append(f"run:{run}")
            ctx.summary = f"{run} launched for {invocation}; credential rotated" + (
                f" (supersedes {previous['run']})" if previous else "")
            if request is not None:
                ctx.request_ref = (target["work_unit"], run)
        revision = ctx.session.committed_revision
        old_dir = runlog.run_dir(self.k.aew_root, previous["run"]) if previous else None
        if old_dir is not None and old_dir.exists() and stop_old:  # best effort: its credential is already dead,
            runlog.deliver_request(old_dir, *stop_old)  # and its supervisor notices on its own
        launched = self._spawn_run(invocation, run, credential)
        del credential
        return self._with_readiness({"ok": True, "invocation": invocation, **launched,
                                     "superseded": previous["run"] if previous else None, "revision": revision,
                                     "next_action": self._wait_on([run])})

    def wakes_reach_lead(self) -> bool:
        """Whether a live broker is confirmed to post wakes for the Lead."""
        return self._wake_posting() is True

    def _wake_posting(self) -> bool | None:
        """Whether a wake would reach the Lead now: the policy has push wakes on, and a live broker posts them (steering
        design r4 §1). Otherwise the Lead waits with `harness_wait`, which is its fallback. It costs no second parse of
        the control state. None means the broker's posting state could not be checked. **Limit:** right after
        a takeover the old mark can count until the old broker's watchdog closes its record, within a poll (0.83 s and
        0.88 s, measured), and longer only if that watchdog is stuck on the control lock."""
        try:
            if X.push_wake(self.k.execution_policy()[0]) != X.PUSH_WAKE_ON:
                return False
        except AEWError:
            return False
        return wake_queue.some_broker_posts(self.k.aew_root)

    def _wait_on(self, runs: list[str], state: dict[str, Any] | None = None) -> str:
        """The next step while ``runs`` work: the turn's end where AEW wakes the Lead, else the wait, which says when it
        is the fallback for a broker that isn't posting (steering design r4 §1). Reuse a caller's ``state`` rather
        than re-parsing control state for guidance (OBX-38)."""
        posting = self._wake_posting()
        if posting:
            return K.wake_step(runs)
        messaging = self.coordination.project_switch(
            self.k.store.current() if state is None else state) == X.MESSAGING_ENABLED
        try:
            fallback = X.wakes_post_here(self.k.execution_policy()[0])
        except AEWError:
            fallback = False
        return (K.no_broker_step(runs, messaging=messaging) if fallback and posting is False
                else K.wait_step(runs, messaging=messaging))

    def launch_dispatched(self, result: dict[str, Any]) -> dict[str, Any]:
        """Finish ``--launch`` on a dispatch: the dispatch-issued credential goes to the run's supervisor and
        is removed from the command's output."""
        if result.get("replayed"):
            return result
        credential = result.pop("invocation_token")
        inv_id = result["invocation"]
        run = self.k.store.current()["invocations"][inv_id]["runs"][-1]["run"]
        result["launch"] = self._spawn_run(inv_id, run, credential)
        del credential
        result["next_action"] = self._wait_on([run])  # after a dispatch, the wait (E122), or the turn's end
        return self._with_readiness(result)

    def _with_readiness(self, result: dict[str, Any]) -> dict[str, Any]:
        """A launch that started carries each FAIL and WARN readiness row it did not refuse on (another profile's,
        say), with its fix, in ``readiness``: every launch the Lead makes, `--launch` and the stages included (register
        E125; review of #360, m1). It never refuses, and a policy it cannot read adds nothing."""
        from aew.engine.readiness import START, readiness_findings

        try:
            execution, _ = self.k.execution_policy()
            findings = readiness_findings(execution, START, admitted=self.invocations.admitted_key_sources(result))
        except Exception:  # the launch's own checks report an unreadable policy; this only adds to them
            return result
        return {**result, "readiness": findings} if findings else result

    def _spawn_run(self, inv_id: str, run: str, credential: str) -> dict[str, Any]:
        """Start the run's supervisor and hand it the credential over its stdin pipe. Never raises after the
        launch commit without saying which run was recorded."""
        faults.hit("harness.launch.after_commit")
        directory = runlog.run_dir(self.k.aew_root, run)
        directory.mkdir(parents=True, exist_ok=True)
        # The launch (and, with --launch, the dispatch) is committed: every failure below names what was recorded.
        base = {"run": run, "invocation": inv_id, "committed": True, "run_dir": str(directory)}
        with (directory / "supervisor.log").open("ab") as log:
            try:
                # It imports the engine and the standard library only: never its run directory (its cwd), an inherited
                # PYTHONPATH or a user site (`procs.ENGINE_PYTHON_FLAGS`, `supervisor_env`).
                proc = procs.spawn_detached(
                    [sys.executable, *procs.ENGINE_PYTHON_FLAGS, "-m", "aew.harness.supervisor", "--run-dir",
                     str(directory)], env=supervisor_env(), cwd=str(directory),
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log)
            except OSError as exc:
                raise HarnessLaunchFailed(f"{run} was recorded but its supervisor could not start: {exc}; relaunch "
                                           f"with `aew harness launch {inv_id} --prior-value {run}` (the credential "
                                           "rotates)", **base,
                                          **_launcher_code()) from None
        faults.hit("harness.launch.after_spawn")
        handoff = {"credential": credential, "run": run, "invocation": inv_id,
                   "repo_root": str(self.k.repo_root), "aew_root": str(self.k.aew_root)}
        try:
            assert proc.stdin is not None
            proc.stdin.write((json.dumps(handoff) + "\n").encode("utf-8"))
            proc.stdin.close()
        except OSError:
            pass
        finally:
            handoff.clear()
        faults.hit("harness.launch.after_handoff")
        acks = _read_acks(proc, ACK_WAIT_S)
        custody = next((a for a in acks if "custody" in a), None)
        started = next((a for a in acks if "started" in a), None)
        out = {**base, "supervisor_pid": proc.pid}
        # Each failure carries a closed `reason_code` (M4-E E8a; plan v3 n8) and where it came from: the supervisor's
        # acknowledgement, over this pipe, or this launcher's own. Never the run record's code: the run directory is
        # model-writable (amendment 1, R2-m2 and R3-n1).
        if custody is None:  # no acknowledgement at all: make sure no process holds the credential
            proc.kill()
            raise HarnessLaunchFailed(f"{run}'s supervisor never acknowledged custody; it was stopped. Relaunch "
                                      f"with `aew harness launch {inv_id} --prior-value {run}` "
                                      "(the credential rotates)", **out, **_launcher_code())
        if not custody["custody"]:
            raise HarnessLaunchFailed(f"{run}'s supervisor refused custody: {custody.get('reason')}", **out,
                                      reason=custody.get("reason"), **_acknowledged_code(custody))
        if started is None:  # still starting, or the supervisor ended without a final word: its record says which
            status, record = runlog.observed_status(runlog.run_dir(self.k.aew_root, run))
            if status in K.TERMINAL:  # the reason is the record's, for reading; its code is never taken from there
                raise HarnessLaunchFailed(f"{run} failed to start: {(record or {}).get('reason')}", **out,
                                          status=status, reason=(record or {}).get("reason"),
                                          reason_code=K.UNKNOWN_LAUNCH_FAILURE, reason_code_source="run_record")
            return {**out, "status": K.STARTING}
        if not started["started"]:
            raise HarnessLaunchFailed(f"{run} failed to start: {started.get('reason')}", **out,
                                      status=started.get("status"), reason=started.get("reason"),
                                      **_acknowledged_code(started), **_acknowledged_report(started))
        return {**out, "status": K.RUNNING, **{k: v for k, v in started.items() if k in {"harness", "session"}},
                **_acknowledged_report(started)}

    def _regenerated_pack(self, state: dict[str, Any], inv_id: str) -> dict[str, Any]:
        inputs, _ = self.packs.pack_inputs(state, inv_id)
        text = ctxmod.render(inputs)
        return {"text": text, "sha256": sha256_text(text), "path": self.packs.pack_rel(inv_id)}

    def expected_kinds(self, state: dict[str, Any], inv: dict[str, Any]) -> list[str]:
        pinned = E.pinned_kind(state, inv)
        if pinned:
            return [pinned]
        return sorted(E.kinds_for(inv["role"], inv.get("scope")))  # a plan assessor's run expects its assessment

    def operations_of(self, inv: dict[str, Any], *, expected: str | None = None) -> list[str]:
        """The engine operations a run of ``inv`` is offered; ``expected``: the kind its attempt was pinned to, for a
        non-mutating executor (``evidence.pinned_kind``), so it is offered that kind's submission alone (E168)."""
        ops = set(ROLE_OPERATIONS.get(inv["role"], frozenset()))
        if inv.get("allowed_operations") is not None:
            ops &= set(inv["allowed_operations"])
        runs = inv.get("runs") or []
        if runs and run_messaging_snapshot(runs[-1]) == X.MESSAGING_ENABLED:
            ops |= {"message.reply", "message.read", "message.wait"}
        # The map reads ride context.read (register F15.8): a role that reads context, in a run launched with them on
        if runs and "context.read" in ops and K.run_maps_reads(runs[-1]) == X.MAPS_READS_STRUCTURAL:
            ops |= set(MAP_OPERATIONS)
            if X.maps_symbols(runs[-1]):
                ops |= set(MAP_SEMANTIC_OPERATIONS)
        return sorted(E.submit_operations(ops, inv["role"], inv.get("scope"), expected))  # what it may submit (#581 F1)

    def map_read_basis(self, *, invocation_token: str) -> dict[str, Any]:
        """What a worker's map read answers at (register F15.8): its invocation's workspace and base commit
        (``invocation_workspace``, the one owner), the Ticket's effective scope paths, and who asks. The credential is
        checked for ``context.read``, the operation the map reads ride. Reads the state; writes nothing."""
        state = self.k.store.current()
        inv_id, inv, _ = require_invocation(state, invocation_token, "context.read",
                                            archived=self.archive.archived_credential)
        workspace, _, base = self.invocations.invocation_workspace(state, inv)
        if not base:
            raise IllegalTransition(f"{inv_id} has no base commit to read the map at", invocation=inv_id)
        scope: list[str] | None
        try:
            scope = list((self.gates.record_meta(state["work"][inv["work_unit"]]).get("scope") or {}).get("paths")
                         or [])
        except Exception:  # noqa: BLE001 - a record that cannot be read: the answer says its scope is unknown (m9)
            scope = None
        profile = X.symbol_profile(inv["runs"][-1] if inv.get("runs") else None)
        symbols = X.MAPS_SYMBOLS_PYTHON if profile == X.MAPS_SYMBOLS_PYTHON else profile == X.MAPS_SYMBOLS_CTAGS
        return {"workspace": str(workspace), "base": base, "scope_paths": scope,
                "symbols": symbols,
                "recipient": {"kind": "worker", "invocation": inv_id, "role": inv["role"],
                              "work_unit": inv["work_unit"]}}

    def work_scope_paths(self, work_id: str) -> list[str]:
        """A work unit's effective scope paths, read lock-free from committed state, for the Lead's and the operator's
        ``aew map show --scope ticket --work`` (register F15.8)."""
        state = self.k.store.read_committed()
        unit = state["work"].get(work_id)
        if unit is None:
            raise NotFound(f"no work unit {work_id}", work_id=work_id)
        return list((self.gates.record_meta(unit).get("scope") or {}).get("paths") or [])

    def harness_contract(self, state: dict[str, Any], inv_id: str, run: str) -> K.LaunchContract:
        inv = state["invocations"][inv_id]
        pack = self._regenerated_pack(state, inv_id)
        if pack["sha256"] != (inv.get("pack") or {}).get("sha256"):
            raise IllegalTransition(f"{inv_id}'s context pack no longer matches the pack pinned at dispatch")
        workspace, _, base = self.invocations.invocation_workspace(state, inv)
        runs = inv.get("runs") or []
        messaging = any(r["run"] == run and run_messaging_snapshot(r) == X.MESSAGING_ENABLED for r in runs)
        symbols = X.symbol_profile(next((r for r in runs if r["run"] == run), None))
        continuation = None
        carried = None
        if len(runs) > 1:
            mine = [e for e in E.scan(self.k.aew_root, inv["work_unit"])[0] if e["producer"]["invocation"] == inv_id]
            changed = None
            if inv["role"] == "implementer" and base:
                try:
                    changed = changed_paths(workspace, base, **self.k.check_cache_inputs())
                except Exception:
                    changed = None
            # Evidence evaluated on a workspace state that is no longer the current one satisfies no gate: say so,
            # or a relaunched agent reads "pass" and stops (found live in M3 step 8).
            current = self.invocations.current_snapshot(state["work"][inv["work_unit"]]) or {}
            now = current.get("relevant_inputs_fingerprint")

            def entry(e: dict[str, Any]) -> dict[str, Any]:
                out = {"id": e["id"], "kind": e["kind"], "result": e["result"]}
                seen = (e.get("evaluated_snapshot") or {}).get("relevant_inputs_fingerprint")
                if now and seen and seen != now:
                    out["stale"] = True
                return out

            continuation = {"previous_runs": [r["run"] for r in runs[:-1]],
                            "evidence": [entry(e) for e in mine], "changed_paths": changed}
            if messaging:
                carried, omitted, thread_lines = self.coordination.continuation_messages(state, inv_id)
                if carried:
                    continuation.update(messages=[message["id"] for message in carried], messages_omitted=omitted,
                                        message_categories={message["id"]: message["category"] for message in carried},
                                        message_thread_lines=thread_lines)
        card = inv.get("card")
        content = (card or {}).get("content") or {}
        capabilities = set(granted_capabilities(archetype(inv["role"]), content))
        policy, _ = self.k.execution_policy()
        # For the run's progress digest (steering design §2): the Ticket's scope paths, so it can tell a write outside
        # them (`out_of_scope`), and the workspace's base, so it can read what is changed now. None when unreadable:
        # the digest then says `unknown`, never "inside".
        try:
            scope_paths: list[str] | None = list(
                (self.gates.record_meta(state["work"][inv["work_unit"]]).get("scope") or {}).get("paths") or [])
        except Exception:  # noqa: BLE001 - a record that cannot be read gives no scope, and the digest says so
            scope_paths = None
        return K.LaunchContract(
            run=run, invocation=inv_id, work_unit=inv["work_unit"], role=inv["role"],
            scope=inv.get("scope") or "ticket",
            card={k: card[k] for k in ("id", "version", "sha256")} if card else None,
            execution_profile=inv["execution_profile"], workspace=str(workspace),
            expected_kinds=self.expected_kinds(state, inv),
            operations=self.operations_of(inv, expected=E.pinned_kind(state, inv)),
            pack_path=str(self.k.aew_root / pack["path"]), pack_sha256=pack["sha256"], pack_text=pack["text"],
            continuation=continuation, run_dir=str(runlog.run_dir(self.k.aew_root, run)),
            coordination_text=tuple(message["text"] for message in carried or []),
            scratch=str(runlog.run_dir(self.k.aew_root, run) / "scratch"),
            # For the harness projection: the pinned card's skills and capabilities, and the NAMES of the provider
            # variables the harness server needs (never their values; the policy's current list, not a pin). `skills`
            # is what this run gets of them, decided once here for every caller (the copy, the projection, the launch
            # record and `aew harness config`: the 2026-11-04 ruling, §1). A card pinned before `optional_skills`
            # existed has none.
            extra={"card_skills": sorted(content.get("skills") or []),
                   "card_optional_skills": sorted(content.get("optional_skills") or []),
                   "skills": skills_plan(content.get("skills") or [], content.get("optional_skills") or []),
                   "card_capabilities": sorted(capabilities),
                   "provider_env": list((policy or {}).get("provider_env") or []),
                   **({"coordination": {"messaging": X.MESSAGING_ENABLED}} if messaging else {}),
                   K.SCOPE_PATHS: scope_paths, K.WORKSPACE_BASE: base,
                   **({K.MAP_SYMBOLS: symbols} if symbols != X.MAPS_SYMBOLS_OFF else {}),
                   **({K.CONSULT: True} if H.is_consult(state["work"][inv["work_unit"]]) else {}),
                   **(self.k.check_cache_inputs() if base else {})})

    def run_authority_problem(self, state: dict[str, Any], inv_id: str, run: str, token_id: str) -> str | None:
        """Why a run may no longer act (None while it may). The engine's credential checks remain authoritative;
        this lets a supervisor stop its harness and close its bridge as soon as authority ends."""
        inv = state["invocations"].get(inv_id)
        if inv is None:
            return "invocation unknown"
        if inv["status"] != "active":
            return f"invocation {inv['status']}"
        runs = inv.get("runs") or []
        if not runs or runs[-1]["run"] != run:
            return f"superseded by {runs[-1]['run'] if runs else 'nothing'}"
        tok = state["tokens"].get(token_id) or {}
        if tok.get("revoked_at") or inv["token_id"] != token_id:
            return f"credential revoked: {tok.get('revoke_reason')}"
        if (tok.get("scope") or {}).get("generation") != state["lead"]["generation"]:
            return "issued under a superseded Lead generation"
        return None

    def invocation_whoami(self, *, invocation_token: str) -> dict[str, Any]:
        state = self.k.store.current()
        inv_id, inv, _ = require_invocation(state, invocation_token, None,
                                            archived=self.archive.archived_credential)
        run = next((r["run"] for r in reversed(inv.get("runs") or []) if r["token_id"] == inv["token_id"]), None)
        return {"invocation": inv_id, "run": run, "role": inv["role"], "role_card": self.invocations.card_ref(inv),
                "work_unit": inv["work_unit"], "scope": inv.get("scope"), "workspace": inv.get("workspace"),
                "expected_kinds": self.expected_kinds(state, inv),
                "operations": self.operations_of(inv, expected=E.pinned_kind(state, inv)),
                "execution_profile": inv.get("execution_profile")}

    def run_evidence(self, work_unit: str, run: str,
                     _cache: dict[str, list[dict[str, Any]]] | None = None) -> list[str]:
        """A run's evidence, read from the evidence store (sealed, engine-stamped ``producer.run``). A run record is
        telemetry in a directory model-controlled processes can write, so its own evidence list is never shown."""
        cache = {} if _cache is None else _cache
        if work_unit not in cache:
            cache[work_unit] = E.scan(self.k.aew_root, work_unit)[0]
        return sorted(e["id"] for e in cache[work_unit] if e["producer"].get("run") == run)

    def run_results(self, work_unit: str, run: str, _cache: dict[str, list[dict[str, Any]]] | None = None
                    ) -> dict[str, str | None]:
        """Each of a run's evidence items with its result (pass, fail, blocked), from the same store: a Lead must see
        a `blocked` report before it acts on the run (M3 dogfood report §6.6, E8)."""
        cache = {} if _cache is None else _cache
        if work_unit not in cache:
            cache[work_unit] = E.scan(self.k.aew_root, work_unit)[0]
        return {e["id"]: e.get("result") for e in cache[work_unit] if e["producer"].get("run") == run}

    def harness_status(self, invocation: str | None = None) -> dict[str, Any]:
        state = self.k.store.current()
        if invocation and invocation not in state["invocations"]:  # the runs of an archived invocation (R7)
            state = self.archive.rehydrate_invocation(state, invocation) or state
        elif not invocation:  # and the runs of the most recently finished work (bounded: ``recent``)
            for r in state.get("recent", []):
                if r["id"] not in state["work"]:
                    state = self.archive.rehydrate(state, r["id"]) or state
        cache: dict[str, list[dict[str, Any]]] = {}
        out = []
        for inv_id, inv in sorted(state["invocations"].items()):
            if (invocation and inv_id != invocation) or not inv.get("runs"):
                continue
            for i, r in enumerate(inv["runs"]):
                directory = runlog.run_dir(self.k.aew_root, r["run"])
                observed, record = runlog.observed_status(directory)
                current = i == len(inv["runs"]) - 1 and inv["status"] == "active" and r["token_id"] == inv["token_id"]
                tok = state["tokens"].get(r["token_id"]) or {}
                out.append({"run": r["run"], "invocation": inv_id, "work_unit": inv["work_unit"], "role": inv["role"],
                            "harness": r["harness"], "launched_at": r["launched_at"], "kind": r["kind"],
                            "status": observed, "reason": (record or {}).get("reason"),
                            "reason_code": _reason_code(record),
                            **({"cause": (record or {}).get("cause")}
                               if isinstance((record or {}).get("cause"), str)
                               and (record or {}).get("cause") in K.PLAN_LOGIN_FAILURES else {}),
                            # its missing tools are the Lead's one list, `missing_tools` (review of #356, m2)
                            "containment": {k: v for k, v in containment.normalize(
                                (record or {}).get("containment")).items() if k != "missing_tools"},
                            "authority": "current" if current
                            else f"none ({tok.get('revoke_reason') or inv['status']})",
                            "supervisor_pid": (record or {}).get("supervisor_pid"),
                            "heartbeat_age_s": runlog.heartbeat_age(directory),
                            "evidence": self.run_evidence(inv["work_unit"], r["run"], cache),
                            "results": self.run_results(inv["work_unit"], r["run"], cache),
                            **_missing_capabilities(record),
                            "model_check": _field(record, "model_check").get("status"),
                            "foreign_sessions": _list(_field(record, "result").get("foreign_sessions")),
                            "run_dir": str(directory),
                            **({"next_action": self._unconfirmed_recovery(inv_id, r)}
                               if current and observed == K.UNCONFIRMED else {})})
        if invocation and not out and invocation not in state["invocations"]:
            raise NotFound(f"no invocation {invocation}")
        answer = {"runs": out}
        if invocation and state["invocations"][invocation]["status"] == "active":
            prior = approval.run_value(state["invocations"][invocation])
            answer["launch_argv"] = approval.bound_argv(("harness", "launch", invocation), prior)
        return answer

    @staticmethod
    def _unconfirmed_recovery(invocation: str, run: dict[str, Any]) -> str:
        launch = f"aew harness launch {invocation} --prior-value {run['run']}"
        if runlog.possibly_live(K.UNCONFIRMED, run["launched_at"]):
            return (f"Wait for the {runlog.UNCONFIRMED_GRACE_S:g}-second launch grace period. "
                    f"If the run is still unconfirmed, relaunch with `{launch}`.")
        return f"Relaunch the unconfirmed run with `{launch}`."

    def _find_run(self, state: dict[str, Any], run: str) -> tuple[str, dict[str, Any]]:
        for inv_id, inv in state["invocations"].items():
            if any(r["run"] == run for r in inv.get("runs") or []):
                return inv_id, inv
        inv_id = K.invocation_of_run(run)  # a run of archived work (R7): its invocation names it
        inv = self.archive.archived_invocation(state, inv_id) if inv_id else None
        if inv_id and inv is not None and any(r["run"] == run for r in inv.get("runs") or []):
            return inv_id, inv
        raise NotFound(f"no run {run}")

    def harness_wait(self, runs: str | list[str], *, timeout: float = 600.0, any_: bool = False,
                     triggers: bool = False, lead: bool = False,
                     message_after: dict[str, int] | None = None, record_return: bool = True,
                     cap: Cap | None = None, lowered_from: float | None = None) -> dict[str, Any]:
        """Wait until a run is no longer running (it ended, failed, was never confirmed, or was lost); with several runs
        and ``any_``, until the first of them is (register E1; ADR-0012 D4, D5 and D8; M4 report §2.9).

        Woken by the advisory wake file (``local/wake``: bumped after every commit and every run-record write), with
        a coarse re-check every 2 s instead of the old 0.2 s poll. Each check reads two lanes (ADR-0012 D5): the runs'
        own records (did one end), and committed control state (did an invocation that a run serves stop being
        active: cancelled, interrupted by a takeover, completed). The control state is parsed only when
        ``control.yaml`` changed since the last check, so a wait parses nothing between commits (OBX-38).

        A run launched moments ago whose supervisor has not written its first record yet is possibly live, as
        the launch preconditions treat it: it is waited on, not reported unconfirmed at once (found by CI).

        The control lane is `--any`'s (ADR-0012 D5). The single-run form waits for the run itself: its record ends, or
        it goes stale and reads as lost. A supervisor ends its run on its own once the invocation stops being active,
        and a caller that waits on one run acts on that run's end (nightly 2026-10-06: a retired implementer's run
        read `running` from a wait that had returned).

        ``triggers`` (the Lead's waits, the typed tool's and the CLI's, steering PR 1): a wait also returns when a
        named run's progress digest holds a trigger it has not returned yet and whose condition still holds
        (``progress.holds``: no stale wakes). The result has the wake's shape (``progress.wake``): `why`, `runs`
        (each named run's digest), `messages` (none while messaging is off), `next` (the wake guide's keys for its
        `why`), and `next_action`. What a wait returned is recorded per run (`record_told`), so a trigger is
        returned once, and one that fired between two waits is returned by the next. ``lead``: the Lead's own wait
        (its typed tool), whose returned end is then no wake. A non-writer (a read relayed for the contained Lead)
        records nothing: its broker records what it returned. The lanes are checked in
        order: a run's record, then (with `--any`) the control state, then the triggers, so a run whose invocation
        ended is returned as ended, never as one to steer.

        Every return carries the named runs' digests (`runs`; a timeout's statuses are `statuses`) and their recorded
        delivery (`run_capabilities`). A run's end always carries a `next_action`, even when `aew status` no longer
        lists the run (E122 review, m1).

        ``cap``: the Lead's wait runs to its cap (``aew.harness.lead_wait``; A-58 CL-04.c). Every return then states
        it (`cap`, with ``lowered_from`` when the time asked for was more), and a return at it takes the route's step:
        where wakes post, the turn's end; elsewhere, the wait again. Neither asks for a line to the operator."""
        names = [runs] if isinstance(runs, str) else list(runs)
        if not names:
            raise UsageError("name the run(s) to wait on")
        if len(set(names)) != len(names):
            raise UsageError("a run is named twice")
        if len(names) > 1 and not any_:
            raise UsageError("waiting on several runs needs --any: it returns the first of them to end")
        # The identity is taken before the read it stands for: a commit between the two then shows as a change and
        # costs one more parse, instead of being taken as already seen without its snapshot being examined.
        seen = self._control_identity()
        state = self.k.store.current()
        targets: dict[str, tuple[str, dict[str, Any], str | None]] = {}
        for run in names:
            inv_id, inv = self._find_run(state, run)
            targets[run] = (inv_id, inv, next((r.get("launched_at") for r in inv["runs"] if r["run"] == run), None))
        messaging = (triggers and K.WORKER_MESSAGE in K.waited_on(
            self.coordination.project_switch(state) == X.MESSAGING_ENABLED))
        invocation_ids = {target[0] for target in targets.values()}
        cursor = message_after
        if messaging and cursor is None:
            cursor = (self.coordination.message_cursor(state, invocation_ids)
                      if process_kind.kind() == process_kind.STORE_WRITER else {})

        def messages(*, ended: bool = False) -> dict[str, Any] | None:
            view = (self.coordination.delivery_view(self.k.store.current(), invocations=invocation_ids,
                                                     after=None if ended else cursor, runs=set(names))
                     if messaging else None)
            if view is not None:
                eligible = {m["id"] for m in view["awaiting_lead"]}
                view["awaiting_lead"] = [m for m in view["awaiting_lead"] if P.holds(
                    None, {"why": K.WORKER_MESSAGE, "message": m["id"]}, eligible_messages=eligible)]
            return view
        unexamined: dict[str, Any] | None = state  # the first check examines the initial snapshot itself
        try:
            returned = {run: runlog.read_returned(runlog.run_dir(self.k.aew_root, run)) for run in names}
        except PermissionError as exc:
            remedy = "retry the wait" if IS_WINDOWS else "check the watermark file permissions"
            raise IllegalTransition(f"the returned progress watermark cannot be read; {remedy}",
                                    reason="run_progress_unreadable") from exc

        def digests() -> dict[str, Any]:
            return {r: runlog.read_progress(runlog.run_dir(self.k.aew_root, r)) for r in names}

        def capabilities() -> dict[str, Any]:
            # Progress digests are not delivered contracts. Keep both lists per named run, including the others in
            # wait-any, without changing `runs` or reading control state on a timeout/trigger return.
            return {r: _missing_capabilities(runlog.observed_status(runlog.run_dir(self.k.aew_root, r))[1])
                    for r in names}

        def control_end(fresh: dict[str, Any], run: str) -> str | None:
            inv_id = targets[run][0]
            inv = fresh["invocations"].get(inv_id)
            status = inv["status"] if inv is not None else "archived"
            return None if status == "active" else f"invocation {inv_id} is {status}"

        def ended_by_control(fresh: dict[str, Any]) -> tuple[str, str] | None:
            for run in targets:
                why = control_end(fresh, run)
                if why is not None:
                    return run, why
            return None

        woke: dict[str, Any] = {}

        def check() -> tuple[str, str, dict[str, Any] | None, str | None] | None:
            nonlocal seen, unexamined
            for run, (_inv_id, _inv, launched) in targets.items():
                status, record = runlog.observed_status(runlog.run_dir(self.k.aew_root, run))
                if not runlog.possibly_live(status, launched):
                    return run, status, record, None
            if any_:  # the control lane before the triggers: an ended invocation's run is no run to steer
                fresh, unexamined = unexamined, None
                if fresh is None:
                    now = self._control_identity()
                    if now != seen:  # a commit happened: the one parse a wake may cost (OBX-38)
                        seen = now
                        fresh = self.k.store.current()
                if fresh is not None:
                    ended = ended_by_control(fresh)
                    if ended is not None:
                        status, record = runlog.observed_status(runlog.run_dir(self.k.aew_root, ended[0]))
                        return ended[0], status, record, ended[1]
            if triggers:  # a live run that needs the Lead (steering PR 1)
                view = messages()
                bodies = (view or {}).get("awaiting_lead") or []
                if bodies:
                    run = bodies[0]["run"]
                    woke.update(run=run, triggers=[{"why": K.WORKER_MESSAGE, "message": m["id"]} for m in bodies],
                                messages=view)
                    status, record = runlog.observed_status(runlog.run_dir(self.k.aew_root, run))
                    return run, status, record, None
                for run in targets:
                    found, newest = P.pending(runlog.read_progress(runlog.run_dir(self.k.aew_root, run)),
                                              returned[run])
                    if found:
                        woke.update(run=run, triggers=found, newest=newest)
                        status, record = runlog.observed_status(runlog.run_dir(self.k.aew_root, run))
                        return run, status, record, None
            return None

        found = outbox.wait_for(check, self.k.aew_root, timeout=timeout)
        if not found:
            statuses = {r: runlog.observed_status(runlog.run_dir(self.k.aew_root, r))[0] for r in names}
            # A timeout is not an end: the runs still work, and `WAIT_TIMED_OUT` says what to do (E122). Text and the
            # runs' own files only, no state read: the broker's wait calls this with a timeout of 0 on every
            # observation.
            if cap is not None:  # the route was decided once, before the wait: no state read here
                step = (K.wake_step(names, after_a_start=False) if cap.wake
                        else K.wait_step(names, again=True, messaging=messaging, tell=False))
            else:
                step = (K.wake_step(names) if wake_queue.some_broker_posts(self.k.aew_root)
                        else K.wait_step(names, again=True, messaging=messaging))
            again = {"timed_out": True, "runs": digests(), "run_capabilities": capabilities(), "next_action": step}
            timed_out = ({"run": names[0], "status": statuses[names[0]], **again} if len(names) == 1
                         else {"statuses": statuses, **again})
            return timed_out if cap is None else capped_result(timed_out, cap, lowered_from)
        run, status, record, control = found
        if woke:  # a trigger: the run still works, and the wake's shape says what it needs (steering PR 1)
            view = woke.get("messages")
            shape = P.wake([t["why"] for t in woke["triggers"]], digests(),
                           messages=(view or {}).get("awaiting_lead"))
            others = [r for r in names if r != run]
            result = {"run": run, "status": status, "timed_out": False, **shape, "triggers": woke["triggers"],
                      "run_capabilities": capabilities(),
                       "next_action": K.trigger_step(shape["why"], run, others, then=(
                          K.wake_step([run, *others], after_a_start=False)
                           if wake_queue.some_broker_posts(self.k.aew_root) else None), messaging=messaging)}
            if view is not None:
                result["coordination"] = view
            if record_return and process_kind.kind() == process_kind.STORE_WRITER:
                record_told(self.k.aew_root, result, lead=lead)
            # A return before the cap states it only when the time asked for was lowered: otherwise it reads as at
            # the operator's terminal.
            return result if cap is None or lowered_from is None else capped_result(result, cap, lowered_from)
        inv = targets[run][1]
        out: dict[str, Any] = {}
        headline = _headline(run, status, record)
        if headline:  # first, so it is the first line a caller reads (register U8)
            out["headline"] = headline
        out.update({"run": run, "status": status, "reason": (record or {}).get("reason"),
                    "evidence": self.run_evidence(inv["work_unit"], run),
                    "results": self.run_results(inv["work_unit"], run), "timed_out": False,
                     **P.wake([K.RUN_ENDED], digests()), "run_capabilities": capabilities()})
        view = messages(ended=True)
        if view is not None:
            out["coordination"] = view
            bodies = view["awaiting_lead"]
            out.update(P.wake([K.RUN_ENDED, *([K.WORKER_MESSAGE] if bodies else [])], digests(), messages=bodies))
        if record_return and process_kind.kind() == process_kind.STORE_WRITER:
            record_told(self.k.aew_root, out, lead=lead)
        if _reason_code(record):
            out["reason_code"] = _reason_code(record)
        recorded = _missing_capabilities(record)
        for field in ("missing_tools", "missing_skills"):
            missing = recorded[field]
            if missing:  # keep the single ended run's existing top-level lists, beside the per-run collection
                out[field] = missing
        if control is not None:
            # `reason`, not `why`: a wait result's `why` is the wake enum (E122 review, n3)
            out["ended_by"] = {"lane": "control", "reason": control}  # the run record may still show it running
        # The wait is over, so the control state is read once more, now: the run-record lane can return before a
        # commit since the last examined snapshot was looked at, and both the other runs' liveness and the next
        # action are answered from the state as it is (independent review of #79).
        current = self.k.store.current()
        if len(names) > 1:
            # Only the runs observed live in both lanes: a run whose record ended, or whose invocation the control
            # state shows ended, is not still running.
            out["still_running"] = sorted(
                r for r in names if r != run
                and runlog.possibly_live(runlog.observed_status(runlog.run_dir(self.k.aew_root, r))[0], targets[r][2])
                and control_end(current, r) is None)
        # the run's next action, as `aew status` gives it
        action = next((h["action"] for h in self.harness_resume(current) if h["run"] == run), None)
        if action is None:  # `aew status` no longer lists the run: say why (E122 review, m1)
            action = self._unlisted_run(current, run, targets[run][0])
        if out.get("still_running"):  # the others still work: after this one, the wait goes on (E122)
            action = f"{action}; then {self._wait_on(out['still_running'], current)}"
        out["next_action"] = K.run_ended_step(action)
        return out if cap is None or lowered_from is None else capped_result(out, cap, lowered_from)

    @staticmethod
    def _unlisted_run(state: dict[str, Any], run: str, inv_id: str) -> str:
        """Why a run that ended has no action in ``harness_resume``: its invocation is no longer active, or a newer run
        replaced it."""
        inv = state["invocations"].get(inv_id)
        if inv is None:
            return f"{run} ended, and its invocation {inv_id} is archived: nothing more to do for it"
        if inv["status"] != "active":
            return f"{run} ended, and its invocation {inv_id} is {inv['status']}: nothing more to do for it"
        latest = (inv.get("runs") or [{}])[-1].get("run")
        if latest and latest != run:
            return f"{run} ended, and {latest} replaced it for {inv_id}: wait on {latest} instead"
        return f"{run} ended for {inv_id}: see `aew status` for what comes next"

    def _control_identity(self) -> tuple[int, int, int] | None:
        """``control.yaml``'s identity (mtime, file id, size): every commit replaces the file, so it changes."""
        try:
            st = os.stat(self.k.store.control_path)
        except OSError:
            return None
        return st.st_mtime_ns, st.st_ino, st.st_size

    @staticmethod
    def _record_request(entry: dict[str, Any], kind: str, payload: dict[str, Any]) -> tuple[str, str]:
        """Record a Lead request on its run, in the transaction that authorizes it: the supervisor acts only on a
        request file whose name and digest are recorded here (independent review R1). The file carries the payload,
        so a message's text never enters control state."""
        name, text = runlog.new_request(kind, payload)
        entry.setdefault("requests", []).append({"file": name, "kind": kind, "sha256": sha256_text(text),
                                                 "at": utc_now()})
        return name, text

    def _lead_request(self, token: str, run: str, kind: str, payload: dict[str, Any], *, current: bool,
                      reason: str | None = None, send_when: str | None = None,
                      idempotency_id: str | None = None) -> dict[str, Any]:
        """Record and deliver a Lead request for a run. Work and invocation state do not change. Like the Lead seat
        operations, it needs no expected revision: it names one run and is checked against the state it commits on.

        A send selects the request or coordination-record path here, with the authority and run check under the same
        lock. A refused record never reaches the request writer (G4)."""
        directory = runlog.run_dir(self.k.aew_root, run)
        with self.k.store.session() as s:
            actor = require_lead(s.state, token, archived=self.archive.archived_credential)
            inv_id, inv = self._find_run(s.state, run)
            entry = next(r for r in inv["runs"] if r["run"] == run)
            route = "request"
            if send_when is not None:
                route = send_route(self.coordination.project_switch(s.state), run_messaging_snapshot(entry), send_when,
                                   invocation=inv_id, run=run)
            if current:
                if inv["status"] != "active" or inv["runs"][-1]["run"] != run:
                    raise IllegalTransition(f"{run} is not {inv_id}'s current run (invocation {inv['status']}, "
                                            f"latest run {inv['runs'][-1]['run']})")
                status, _ = runlog.observed_status(directory)
                if status == K.UNREADABLE:
                    raise IllegalTransition(f"{run}'s status is unreadable; check `aew harness status {inv_id}`")
                if status not in K.LIVE_RUNS:
                    raise IllegalTransition(
                        f"{run} is {status}; relaunch with `aew harness launch {inv_id} --prior-value {run}` "
                        "to continue its invocation")
            if send_when is not None:
                body = payload["text"]
                if route == "coordination":
                    return self.coordination.record_harness_send(s.state, actor, inv_id, body, when=send_when,
                                                                  idempotency_id=idempotency_id) | {"run": run}
                if idempotency_id is not None:
                    raise UsageError("`--idempotency-id` needs coordination messaging", reason="messaging_off")
                if len(body) > MAX_SEND_CHARS:
                    raise UsageError(f"a message to an agent is at most {MAX_SEND_CHARS} characters; this one has "
                                     f"{len(body)}. Put the material in a file in the agent's workspace and send its "
                                     "path instead")
            name, text = self._record_request(entry, kind, payload)
            revision = s.commit(Transition(op=f"harness.{kind}", actor=actor, summary=f"{kind} requested for {run}",
                                           reason=reason, refs=[f"run:{run}"]))
        runlog.deliver_request(directory, name, text)
        return {"ok": True, "run": run, "requested": kind, "file": name, "revision": revision}

    def harness_stop(self, *, token: str, run: str, reason: str) -> dict[str, Any]:
        """Ask a run's supervisor to stop its harness. The invocation stays as it is."""
        if not (reason and reason.strip()):
            raise UsageError("stopping a run needs a reason")
        if len(reason) > MAX_SEND_CHARS:  # every request file fits the supervisor's bounded read
            raise UsageError(f"a stop reason is at most {MAX_SEND_CHARS} characters; this one has {len(reason)}")
        return self._lead_request(token, run, "stop", {"reason": reason}, current=False, reason=reason)

    def harness_send(self, *, token: str, run: str, text: str, when: str = L.DEFAULT_WHEN,
                     idempotency_id: str | None = None) -> dict[str, Any]:
        """Deliver a Lead message to a running agent. ``when`` is its timing (F9-A plan v4 amendment 2 §1, §3, §4;
        register E55): ``next-step``, the default, reaches the agent at its next step boundary without interrupting it
        (OpenCode ``steer``); ``turn-end`` reaches it after its current turn (OpenCode ``queue``), and exists only
        through the coordination message store.

        The path a send takes is decided under the control lock from two values, the project's adopted messaging
        switch and the named run's launch snapshot of it (``send_route``):

        * both off (M4-H's treatment, G1): ``next-step`` is a supervisor request file of up to ``MAX_SEND_CHARS``, as
          before; ``turn-end`` is refused ``TURN_END_NEEDS_MESSAGING``;
        * both on (G4): every send is recorded in the message store, failing closed;
        * they disagree: refused ``MESSAGING_SNAPSHOT_MISMATCH``, before any timing's own refusal. The Lead relaunches
          the run to record a launch snapshot matching the current adopted switch.

        A refusal writes nothing: no request file, no control-state entry, nothing posted. Work and invocation state
        do not change."""
        if when not in L.WHEN_DELIVERY:
            raise UsageError(f"--when is one of {', '.join(L.WHEN_DELIVERY)}, not {when!r}")
        if not (text and text.strip()):
            raise UsageError("nothing to send")
        if K.CREDENTIAL_RE.search(text):
            raise UsageError("refusing to send an AEW credential to an agent (its harness would persist it)")
        # Only `next-step` reaches a request file (send_route), so its payload is unchanged and the supervisor posts
        # every request-file send as `steer`.
        return self._lead_request(token, run, "send", {"text": text}, current=True, send_when=when,
                                  idempotency_id=idempotency_id)

    def harness_interrupt(self, *, token: str, run: str) -> dict[str, Any]:
        """Stop a run's current turn, keeping its session: `harness send` continues it. Work and invocation state do
        not change."""
        return self._lead_request(token, run, "interrupt", {}, current=True)

    def harness_config(self, harness: str, *, invocation: str | None = None, lead: bool = False,
                       lead_projection: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        """The exact projection a harness receives, for inspection (read-only; prints no secret): an invocation's
        next run's, from the adapter of the harness it is pinned to (``HarnessAdapter.describe_projection``), which
        must be the harness named. The Lead's projection describes the whole Engine
        (``aew opencode``), so the facade supplies it as ``lead_projection``."""
        known = sorted(registry.specs())
        if harness not in known:
            raise UsageError(f"no projection for harness {harness!r}; known: {', '.join(known)}")
        if lead == bool(invocation):
            raise UsageError("name an invocation, or pass --lead")
        if lead:
            on = registry.LEAD_HARNESS
            if harness != on:
                raise UsageError(f"no Lead projection for harness {harness!r}: the Lead runs on {on}")
            return {"harness": harness, "target": "lead", **lead_projection()}
        state = self.k.store.current()
        inv = state["invocations"].get(invocation or "")
        if inv is None:
            raise NotFound(f"no invocation {invocation}")
        if not inv.get("execution_profile"):
            raise IllegalTransition(f"{invocation} has no execution profile, so it has no harness projection")
        pinned = inv["execution_profile"].get("harness")
        if harness != pinned:
            raise UsageError(f"{invocation} runs on harness {pinned!r}, not {harness!r}: "
                             f"`aew harness config {pinned} {invocation}` prints the projection it receives",
                             reason="other_harness", harness=pinned)
        runs = inv.get("runs") or []
        contract = self.harness_contract(state, invocation or "", K.run_id(invocation or "", len(runs) + 1))
        state_dir = os.path.realpath(runlog.run_dir(self.k.aew_root, contract.run) / "harness")
        described = registry.load(harness).describe_projection(contract, state_dir)
        return {"harness": harness, "target": invocation, "for_run": contract.run, **described}

    def harness_resume(self, state: dict[str, Any]) -> list[dict[str, Any]]:
        """The latest harness run of every active invocation that has runs (ADR-0009; empty without runs).

        Local telemetry, never read by a gate. A harness that ended, crashed or was lost changes no AEW state and
        is not an interruption (M3-B1): the invocation keeps its authority and is relaunched or cancelled."""
        from aew.harness import contract as K
        from aew.harness import runlog

        out = []
        provider_env: list[str] | None = None
        for inv_id, inv in sorted(state["invocations"].items()):
            if inv["status"] != "active" or not inv.get("runs"):
                continue
            run = inv["runs"][-1]["run"]
            status, record = runlog.observed_status(runlog.run_dir(self.k.aew_root, run))
            produced = [e for e in E.scan(self.k.aew_root, inv["work_unit"])[0]  # the store, not the record
                        if e["producer"].get("run") == run]
            evidence = sorted(e["id"] for e in produced)
            if status in K.LIVE_RUNS:
                action = f"{run} is running for {inv_id}: {self._wait_on([run], state)}"
            elif status == K.UNREADABLE:
                action = f"{run}'s record is unreadable: {K.wait_step([run])}"
            elif status == K.ENDED_WITH_EVIDENCE:
                action = (f"{run} ended with evidence {', '.join(evidence)}: "
                          f"{self._after_run(state, inv, produced, inv_id)} (the run itself decides nothing)")
            elif plan_failure := K.plan_login_failure(
                (record or {}).get("cause"), (inv.get("execution_profile") or {}).get("provider", ""), inv_id, run
            ):
                action = f"{run} ended because {plan_failure}"
            elif (_reason_code(record) == K.PROVIDER_AUTH_FAILED
                  and (inv.get("execution_profile") or {}).get("credential") == "plan_login"):
                action = (f"{run} ended because the provider rejected the operator's plan login. "
                          + K.plan_login_recovery(inv["execution_profile"]["provider"], inv_id, run))
            elif _reason_code(record) == K.PROVIDER_AUTH_FAILED:
                if provider_env is None:  # the policy's current names: a relaunch's server is given these
                    try:
                        policy, _ = self.k.execution_policy()
                        provider_env = [str(n) for n in (policy or {}).get("provider_env") or []]
                    except AEWError:  # a drifted or invalid policy (editing it is a natural fix) never breaks a read
                        provider_env = []
                names = provider_env or [str(n) for n in _list(_field(_field(record, "contract"), "extra").get(
                    "provider_env"))]  # else the names this run was launched with
                cancel = K.fields_command(f"aew invoke cancel {inv_id}",
                                          "reason", "provider credential rejected")
                action = (f"{run} ended because the model provider rejected the credential: check the key in "
                          f"{', '.join(names) or 'the variables'} (the execution policy's provider_env), then "
                          f"relaunch with `{K.launch_command(inv_id, run)}`, or "
                          f"cancel it with:\n\n{cancel}\n\nA relaunch starts a new harness server with the key from "
                          "the environment of the process that launches it; inside a Lead session that is the "
                          "session's own, so restart `aew opencode` with the new key first")
            else:
                cancel = K.fields_command(f"aew invoke cancel {inv_id}",
                                          "reason", "harness run ended")
                action = (f"{inv_id} has no live run ({run}: {status}): relaunch it with "
                          f"`{K.launch_command(inv_id, run)}` (its credential rotates) or cancel it with:\n\n{cancel}")
            out.append({"invocation": inv_id, "work_unit": inv["work_unit"], "role": inv["role"], "run": run,
                        "status": status, "reason": (record or {}).get("reason"), "evidence": evidence,
                        "action": action})
        return out

    @staticmethod
    def unlaunched(state: dict[str, Any], work_id: str) -> list[str]:
        """The active invocations of ``work_id`` no harness was ever launched for: a dispatch made without `--launch`,
        or a stage that stopped before its launch. ``harness_resume`` lists none of them (it reads runs), and a
        `harness launch` starts each (register E233). Never the lease's custodian (``integration_attempt``), which an
        engine process works for, not a harness."""
        return [inv_id for inv_id, inv in sorted(state["invocations"].items())
                if inv["status"] == "active" and inv["work_unit"] == work_id and not inv.get("runs")
                and inv.get("kind") != "integration_attempt"]

    def _after_run(self, state: dict[str, Any], inv: dict[str, Any], produced: list[dict[str, Any]],
                   inv_id: str) -> str:
        """What the Lead does with a finished run's evidence, as the command that applies (M3-D8)."""
        wid = inv["work_unit"]
        unit = state["work"].get(wid) or {}
        if inv.get("scope") == E.ASSESSMENT_SCOPE:
            return self._after_assessment(state, inv, produced, inv_id)
        if H.is_consult(unit):  # the Lead's consult (A-58 CL-R03): the read takes it in and completes it
            return f"read its answer with `consult_show` (work_id {wid}): the read takes it in and completes {wid}"
        if inv["role"] == "implementer":
            blocked = self.implementation_blocker(state, wid)
            if blocked:
                return f"its implementation report is in, but {blocked}"
            return f"its implementation report moves {wid} on by transition: {self.after_implementation(state, wid)}"
        command = {"reviewer": "aew review ingest", "verifier": "aew verify ingest"}.get(inv["role"])
        if command is None and is_nm_ticket(unit):
            command = "aew evidence ingest"
        records = sorted(e["id"] for e in produced if e["kind"] != "check_result") or ["<id>"]
        if command is None:
            return "ingest it"
        return f"ingest it: {self._stage_for_report(state, inv)}" + ", ".join(
            f"`{command} {wid} --evidence {e}`" for e in records)

    def _after_assessment(self, state: dict[str, Any], inv: dict[str, Any], produced: list[dict[str, Any]],
                          inv_id: str) -> str:
        """A plan assessor's finished run (E160; #581 review, F2): nothing ingests a plan assessment, so say whether it
        is the one that counts for the accepted revision (``evidence.counting_assessment``), and end the invocation,
        which retires its observation and credential."""
        wid = inv["work_unit"]
        mine = sorted(e["id"] for e in produced if e["kind"] == E.PLAN_ASSESSMENT)
        plan = (state["work"].get(wid) or {}).get("plan")
        counted = E.counting_assessment(E.scan(self.k.aew_root, wid)[0], plan)
        if counted is not None and counted["id"] in mine:
            standing = (f"{counted['id']} ({counted['result']}) is the assessment that counts for {wid}'s plan "
                        f"v{plan['accepted'] if plan else '?'}")
        elif counted is not None:
            standing = f"{counted['id']} already counts for {wid}'s accepted plan, so it is history"
        else:
            standing = f"it is bound to a plan revision that is no longer {wid}'s accepted one, so it counts for none"
        end = K.fields_command(f"aew invoke cancel {inv_id}", "reason",
                               "its plan assessment is recorded")
        return (f"its plan assessment {', '.join(mine) or '(none)'} is recorded and nothing ingests it: {standing}. "
                f"End {inv_id}, which retires its observation and credential, with:\n\n{end}\n")

    def _stage_for_report(self, state: dict[str, Any], inv: dict[str, Any]) -> str:
        """The stage that accepts a Ticket's report, in front of its command, where it is a whole step for that Ticket
        (E130; #331 review F1): it does the whole step, so a Lead that ingests from the shell first finds it refuses."""
        edge = {"reviewer": ("REVIEW_PENDING", "REVIEW_PASSED"),
                "verifier": ("COMMIT_READY", "DONE") if inv.get("scope") == "integration"
                else ("VERIFY_PENDING", "VERIFIED")}.get(inv["role"])
        stage = self.gates.stage_for(state, inv["work_unit"], *edge) if edge else None
        return f"`{stage}`, or " if stage else ""

    def after_implementation(self, state: dict[str, Any], wid: str) -> str:
        """The transition(s) that take a mutating Ticket on once its implementer's report and checks are in."""
        unit = state["work"][wid]
        try:
            gc = self.gates.gate_context(state, wid)
            to = ("REVIEW_PENDING" if self.gates.review_gates(gc)
                  else "VERIFY_PENDING" if self.gates.verification_gates(gc) else "COMMIT_READY")
            step = f"`aew work transition {wid} --to {to} --prior-value RUNNING`"
            stage = self.gates.stage_for(state, wid, "RUNNING", to)
            step = f"`{stage}`, or {step}" if stage else step
        except AEWError:
            step = (f"`aew work transition {wid} --to REVIEW_PENDING|VERIFY_PENDING|COMMIT_READY "
                    "--prior-value RUNNING` (as its gates require)")
        if unit["state"] == "ASSIGNED":
            return f"`aew work transition {wid} --to RUNNING --prior-value ASSIGNED`, then {step}"
        return step

    def implementation_blocker(self, state: dict[str, Any], wid: str) -> str | None:
        """Why a mutating Ticket cannot move on although its implementer has reported, or None: a report that is not
        a pass, or a gate the next transition would refuse. A next action never proposes a transition its gates will
        refuse (M3 dogfood report §6.6, E8: `aew status` proposed one, twice)."""
        unit = state["work"][wid]
        try:
            gc = self.gates.gate_context(state, wid)
        except AEWError:
            return None
        reasons = []
        reports = [e for e in gc["evidence"] if e["kind"] == "implementation_report"
                   and e["producer"].get("invocation") == unit.get("implementer_invocation")]
        if reports:
            report = max(reports, key=lambda e: e.get("seq") or 0)
            if report.get("result") != "pass":
                deviations = (report.get("implementation") or {}).get("deviations") or []
                first = str(deviations[0]) if deviations else ""
                reasons.append(f"its implementer's report is {report.get('result')}"
                               + (f" ({first[:160]}{'...' if len(first) > 160 else ''})" if first else ""))
        try:
            self.gates.require_gates(gc, self.gates.PRE_REVIEW, what="the next transition")
        except AEWError as exc:
            reasons.append(exc.message)
        if not reasons:
            return None
        return f"{wid} cannot move on yet: {'; '.join(reasons)}. `aew gate show {wid}` shows what blocks it"


def _launcher_code() -> dict[str, str]:
    """``HarnessLaunchFailed``'s code when no supervisor acknowledged custody: none is known, so ``unknown``."""
    return {"reason_code": K.launch_failure_code(K.LAUNCHER), "reason_code_source": "launcher"}


def _acknowledged_code(ack: dict[str, Any]) -> dict[str, str]:
    """``HarnessLaunchFailed``'s code from the supervisor's acknowledgement: ``unknown`` unless it is one of the
    closed launch-failure codes."""
    code = ack.get("reason_code")
    if not isinstance(code, str) or code not in K.LAUNCH_FAILURE_CODES:
        code = K.UNKNOWN_LAUNCH_FAILURE
    return {"reason_code": code, "reason_code_source": "acknowledgement"}


def _acknowledged_report(ack: dict[str, Any]) -> dict[str, str]:
    """What the launch reports beside its status, from the supervisor's acknowledgement (register E143), closed like
    its code: a started launch's relay-route check of the pinned model's family (``unverified`` says nothing decided
    it), and a refused launch's own reason (``refusal``). A value outside ``aew.harness.base``'s closed sets is not
    passed on."""
    out: dict[str, str] = {}
    family, refusal = ack.get("relay_family"), ack.get("refusal")
    if ack.get("started") and isinstance(family, str) and family in RELAY_FAMILY_SHOWN:
        out["relay_family"] = family
    if not ack.get("started") and isinstance(refusal, str) and refusal in LAUNCH_REFUSALS:
        out["refusal"] = refusal
    return out


def _read_acks(proc: subprocess.Popen[bytes], wait_s: float) -> list[dict[str, Any]]:
    """The supervisor's acknowledgement lines: ``{"custody": ...}`` then ``{"started": ...}``."""
    lines: queue.Queue[bytes | None] = queue.Queue()

    def pump() -> None:
        assert proc.stdout is not None
        for raw in iter(proc.stdout.readline, b""):
            lines.put(raw)
        lines.put(None)

    threading.Thread(target=pump, daemon=True).start()
    acks: list[dict[str, Any]] = []
    deadline = time.monotonic() + wait_s
    while time.monotonic() < deadline:
        try:
            raw = lines.get(timeout=max(0.05, deadline - time.monotonic()))
        except queue.Empty:
            break
        if raw is None:
            break
        try:
            acks.append(json.loads(raw.decode("utf-8")))
        except ValueError:
            continue
        if "started" in acks[-1]:
            break
    return acks


# A request file is read up to runlog.MAX_RECORD_BYTES (16 MiB); a character is at most 12 bytes once JSON-escaped (a
# surrogate pair), so a message this long always arrives (#138 review, F1).
MAX_SEND_CHARS = 1 << 20


def maps_launch_snapshot(k: Kernel) -> dict[str, Any]:
    """A new run entry's ``maps.reads`` launch snapshot (register F15.8), from the adopted execution policy the
    recording transaction holds (``contract.maps_reads_snapshot``): ``harness launch`` and a dispatch's ``--launch``
    both record it here. A policy that cannot be read turns nothing on."""
    try:
        policy, _ = k.execution_policy()
    except Exception:  # noqa: BLE001 - an unreadable policy offers no map reads, as an absent key reads
        return {}
    return K.maps_reads_snapshot(policy)


def run_messaging_snapshot(run_entry: dict[str, Any]) -> str:
    """The immutable launch snapshot; an old or absent snapshot is off, never today's project policy."""
    snapshot = run_entry.get("coordination")
    return (X.MESSAGING_ENABLED if isinstance(snapshot, dict) and snapshot.get("messaging") == X.MESSAGING_ENABLED
            else X.MESSAGING_DISABLED)


def send_route(project: str, snapshot: str, when: str, *, invocation: str | None = None,
               run: str | None = None) -> str:
    """The path a ``harness send`` takes, from the project's adopted messaging switch and the run's launch snapshot
    (F9-A plan v4 amendment 2 §3.1, §3.3): ``"request"``, the supervisor request file, only when both are off and the
    timing is ``next-step``. Both on goes through the coordination record. Mismatch has priority over a timing's
    refusal and calls for a relaunch, which records the adopted switch in the new run's snapshot."""
    on, launched_on = project == X.MESSAGING_ENABLED, snapshot == X.MESSAGING_ENABLED
    if on != launched_on:
        remedy = (f"Relaunch the run (`aew harness launch {invocation or '<invocation from aew harness status>'} "
                  f"--prior-value {run or '<run from aew harness status>'}`) and send to the new run")
        raise MessagingSnapshotMismatch(
            f"the project's messaging switch ({project}) and this run's launch snapshot of it ({snapshot}) disagree; "
            f"nothing was sent. {remedy}", project=project, snapshot=snapshot, when=when)
    if on:
        return "coordination"
    if when == L.TURN_END:
        raise TurnEndNeedsMessaging(
            "`--when turn-end` needs coordination messaging, which this project has not enabled; nothing was sent. "
            "Use `--when next-step`, or ask the operator to enable messaging", when=when)
    return "request"


_SKILL_NAME = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?")  # a skill id, at most 64 ASCII characters


def _missing_capabilities(record: dict[str, Any] | None) -> dict[str, Any]:
    """Recorded delivery, not a claim that an absent/legacy plan provided everything. Flags qualify each list;
    the lists keep their existing display semantics. Advisory only, never a run outcome."""
    label = _field(record, "containment")
    skills = _field(_field(_field(record, "contract"), "extra"), "skills")
    return {"recorded": isinstance(record, dict),
            "tools_recorded": isinstance(label.get("missing_tools"), dict),
            "skills_recorded": isinstance(skills.get("unavailable"), list),
            "missing_tools": _missing_tools(record), "missing_skills": _missing_skills(record)}


def _missing_skills(record: dict[str, Any] | None) -> list[dict[str, str]]:
    """Requested skills the run did not receive, with reasons from its delivered contract, never today's install.

    Old runs without a recorded plan have no facts to project. Optional offers are not requests (ADR-0006).
    """
    from aew.skills import REASONS

    plan = _field(_field(_field(record, "contract"), "extra"), "skills")
    reasons = _field(plan, "reasons")
    out = []
    for name in _list(plan.get("unavailable")):
        reason = reasons.get(name) if isinstance(name, str) else None
        shown = name if isinstance(name, str) and _SKILL_NAME.fullmatch(name) else "not shown"
        out.append({"name": shown, "reason": reason if reason in REASONS else "not_known"})
    return out


def _missing_tools(record: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The tools a run went without, from its label, as the Lead's results say them (``capability.ops.results``)."""
    from aew.capability import ops as capability

    return capability.results(_field(record, "containment").get("missing_tools"))


def _reason_code(record: dict[str, Any] | None) -> str | None:
    """The record's ``reason_code`` (register V1), if it is one: the record is written in the run's own directory."""
    code = (record or {}).get("reason_code")
    return code if isinstance(code, str) and code else None


def _headline(run: str, status: str, record: dict[str, Any] | None) -> str | None:
    """One line for a run that ended without its expected output in a way a caller could miss (register U8; V1)."""
    cause = (record or {}).get("cause")
    if status != K.ENDED_WITH_EVIDENCE and isinstance(cause, str) and cause in K.PLAN_LOGIN_FAILURES:
        provider = _field(record, "execution_profile").get("provider", "")
        return f"{run} FAILED: the operator's {provider} plan login {K.PLAN_LOGIN_FAILURES[cause]}. See next_action"
    if _reason_code(record) == K.PROVIDER_AUTH_FAILED and status != K.ENDED_WITH_EVIDENCE:
        if ((record or {}).get("execution_profile") or {}).get("credential") == "plan_login":
            return f"{run} FAILED: the model provider rejected the operator's plan login"
        return (f"{run} FAILED: the model provider rejected the credential ({K.PROVIDER_AUTH_FAILED}); its "
                "expected output was not recorded. See next_action")
    if status != K.ENDED_WITHOUT_EVIDENCE:
        return None
    kinds = [str(k) for k in _list(_field(record, "contract").get("expected_kinds"))]
    return (f"{run} ENDED WITHOUT EVIDENCE: it recorded no {' or '.join(kinds) or 'expected output'}, so it is not "
            "progress and no AEW state moved. See next_action")


def _field(record: dict[str, Any] | None, key: str) -> dict[str, Any]:
    """An object field of a run record, or ``{}``: the record is written in the run's own directory, so a field of
    another shape lists as absent rather than failing ``harness runs``."""
    value = (record or {}).get(key)
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []
