"""The integration queue and its lease (M4-D slice D3; M4 report §2.6, the M4-D plan §1.2; ADR-0004 amendment).

Every COMMIT_READY mutating Ticket has one live queue entry in control state (``queue.entries``), served FIFO by its
``seq``. At most one entry holds the lease (``queue.lease``), and only the lease holder prepares, is post-integration
verified, and publishes. Queue state is scheduling, never eligibility: the integration's legality is the
``integrate.prepare`` dispatch decision, computed at every grant, and every existing check of ``prepare`` and
``publish`` still applies under the lease.

**The custodian.** A lease is held by a dedicated engine custody invocation, ``kind: integration_attempt`` (operator,
2026-10-04): executed by the engine, with no harness, no model, no role and no credential. It is created in the
transaction that grants the lease and ends in the one that releases it; the post-integration verifier is its child
(``custodian``). It is not a role invocation and is never modelled as one (ADR-0003 amendment).

**Death means reconciliation.** When the custodian stops being active while its lease is held (a takeover, a handoff
that did not carry it, an explicit cancel), the lease is marked ``reconcile`` in the same transaction and its
children are cancelled. No timeout releases a lease: ``aew integrate reconcile <T>`` does, after proving what was
published (an interrupted publish finishes through ADR-0004's reconcile first).

**Its custody worker and credential (M4-E E6a; plan v3 §2.3; ADR-0004 amendment 2026-10-10).** The grant mints the
custodian's custody credential (only its hash is stored, on the lease) and, right after its commit, the granting
process spawns the custodian's custody worker and hands it the credential over a pipe (``spawn``). The worker
registers itself in its own first commit. ``sync`` ends a custodian whose registered worker is gone, or that has none
``custody_register_s`` after its grant (S2): that marks the lease ``reconcile``, as any other death does; nothing is
released by time alone. The credential is revoked whenever the lease ends, its custodian dies, the Lead generation
changes or the lease is reconciled.

**VALIDATE_ONLY (E6a).** A candidate that validated clean with no publication to make is kept, and its entry released
to ``VALIDATED``: no lease, the candidate and its validation's identity recorded. The Lead publishes it later under a
fresh lease (``regrant``: the ``integrate.prepare`` decision recomputed, FIFO among runnable entries). A VALIDATED
entry keeps its FIFO place ahead of later entries only while the operator's standing publish confirmation, read from
the operator-local store at each ask, binds its kept candidate and that candidate may be leased afresh now; a stale
confirmation, or none, holds nothing (ADR-0004 amendment 2026-12-06).

**Waiting for the Lead.** An entry routed AWAITING_DISPOSITION on a failing report is disposed of by ingesting that
report, which needs no lease, or by moving its Ticket; a requeue onto the same inputs is refused (``disposal`` names
the routes). Every refusal and hint that says why an entry waits takes its text from ``lease_wait`` or ``disposal``.

**Retirement.** An entry whose Ticket is no longer COMMIT_READY (DONE, CANCELLED, back to RUNNING, VERIFICATION_FAILED,
INTERRUPTED, ...) is retired in the same transaction: it leaves the hot queue for its unit's ``queue_history``, so
archival (ADR-0011) moves it with the unit. A lease it held is released; nothing can have been published unless the
Ticket is DONE, because a publish in progress refuses every other state change (``Integration.before_state_change``).

The queue is kept consistent by ``sync``, a transaction finalizer run before archival, so every route that changes a
Ticket's state (the Lead's own commits included, which call it directly) enqueues and retires in the same commit.
"""

from __future__ import annotations

import os
import socket
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from aew.engine import dependencies as DEP
from aew.engine import operator_decisions as OD
from aew.engine import transitions as T
from aew.engine.authority import mint_custody, revoke, token_id_of
from aew.engine.dispatch import GuardRegistration as DispatchGuard
from aew.engine.dispatch import blocker_from, checked
from aew.errors import IllegalTransition, IntegrityError, LeaseHeld, LeaseNotHeld, LeaseReconcileRequired, QueueOrder
from aew.knowledge.records import format_id
from aew.policy import validation as V
from aew.util import dump_yaml, load_yaml, utc_now

if TYPE_CHECKING:
    from aew.engine.base import Kernel, TxnContext
    from aew.engine.ports import InvocationsPort

LIVE = ("QUEUED", "LEASED", "DEFERRED", "AWAITING_DISPOSITION", "VALIDATED")
CHECKOUT_SYNC_LOCK = "local/checkout-sync.lock"  # AEW-INV-ISO-004
CUSTODIAN = "integration_attempt"


def empty() -> dict[str, Any]:
    return {"next_seq": 1, "lease": None, "entries": {}}


def queued(state: dict[str, Any]) -> bool:
    """Whether integration runs through the queue: control state v2. A v1 project (ADR-0011), which the Lead migrates
    before anything new, cannot hold the v2-only ``queue`` key, so it integrates as before M4-D."""
    return state.get("schema") == "aew/control/v2"


def is_custodian(inv: dict[str, Any] | None) -> bool:
    return (inv or {}).get("kind") == CUSTODIAN


def entry_of(state: dict[str, Any], work_id: str) -> tuple[str, dict[str, Any]] | tuple[None, None]:
    """The live queue entry of ``work_id``, if any."""
    for qid, entry in ((state.get("queue") or {}).get("entries") or {}).items():
        if entry["work"] == work_id:
            return qid, entry
    return None, None


def lease_of(state: dict[str, Any], work_id: str) -> dict[str, Any] | None:
    """The lease, when ``work_id``'s entry holds it."""
    lease = (state.get("queue") or {}).get("lease")
    qid, _ = entry_of(state, work_id)
    return lease if lease and qid and lease["entry"] == qid else None


def unfinished_publish(state: dict[str, Any], holder: str | None) -> str | None:
    """What frees the lease when ``holder``, its holder, recorded a publish's intent and has not finished (review of
    E137, F2): nothing else moves it, so waiting for it to publish would never end. None for any other holder."""
    integ = ((state.get("work") or {}).get(holder) or {}).get("integration") or {}
    if integ.get("status") != "publishing":
        return None
    return (f"its publish recorded its intent and did not finish: `aew integrate reconcile {holder}` "
            "finishes it first")


def lease_wait(state: dict[str, Any], holder: str | None) -> str:
    """What frees the lease that ``holder`` holds, as its integration stands now: an unfinished publish is reconciled; a
    candidate validated under the lease publishes next or is deferred; a prepared one is released when its validation
    after integration is routed. Each names the command that takes it on."""
    unfinished = unfinished_publish(state, holder)
    if unfinished:
        return unfinished
    integ = ((state.get("work") or {}).get(holder) or {}).get("integration") or {}
    if integ.get("status") == "validated":
        return (f"its candidate validated under the lease and publishes next (`integration_publish`, or "
                f"`aew integrate publish {holder} --candidate {integ.get('candidate')}`), or the Lead defers it "
                f"(`aew integrate defer {holder} --reason <reason> --prior-value LEASED`): ask again after either")
    if integ.get("status") == "prepared":
        custodian = ((state.get("queue") or {}).get("lease") or {}).get("custodian")
        verifiers = sorted(i for i, inv in (state.get("invocations") or {}).items()
                           if custodian and inv.get("custodian") == custodian and inv.get("status") == "active")
        if verifiers:
            return (f"its integration verifier {verifiers[-1]} is validating its candidate; when that run ends its "
                    "custodian routes the report and releases the lease (to VALIDATED or AWAITING_DISPOSITION): ask "
                    "again then")
        return (f"its candidate awaits its validation after integration (`aew status {holder}` names that step); the "
                "lease is released once the validation is routed: ask again then")
    return (f"it holds the lease until it publishes, is deferred (`aew integrate defer {holder} --reason <reason> "
            "--prior-value LEASED`) or leaves COMMIT_READY")


def routed_report(entry: dict[str, Any] | None) -> dict[str, Any] | None:
    """The integration verifier's report its custodian routed ``entry`` to AWAITING_DISPOSITION with, as recorded
    (``{"report", "result"}``), or None. An entry deferred from there carries the route with it (``defer``)."""
    disposition = (entry or {}).get("disposition") or {}
    if (entry or {}).get("state") == "DEFERRED":
        disposition = ((disposition.get("detail") or {}).get("routed")) or {}
    detail = disposition.get("detail") or {}
    if disposition.get("reason") != "verification_not_clean" or not detail.get("report"):
        return None
    return {"report": detail["report"], "result": detail.get("result")}


def disposal(work_id: str, qid: str | None, entry: dict[str, Any], *, failed: dict[str, Any] | None) -> str:
    """The Lead's routes on from ``entry``, a DEFERRED or AWAITING_DISPOSITION queue entry of ``work_id``, as commands
    that are taken from its state. ``failed`` is the failed integration verification the entry was routed on, as
    ``Integration.routed_failure`` resolves it (None: it was not routed on one). Its report is ingested while the
    ingest takes it, which moves the Ticket to VERIFICATION_FAILED; the entry is requeued only once something the
    failed candidate was built from has changed (``Integration.integrate_requeue``)."""
    state = entry["state"]
    why = (entry.get("disposition") or {}).get("reason")
    head = f"{work_id}'s queue entry {qid} is {state}" + (f" ({why})" if why else "")
    running = T.command("COMMIT_READY", "RUNNING", work_id)
    replan = T.command("COMMIT_READY", "REPLAN_REQUIRED", work_id)
    rework = f"return it to RUNNING for a new implementation attempt (`{running}`) or replan it (`{replan}`)"
    requeue = f"`aew integrate requeue {work_id} --reason <reason> --prior-value {state}`"
    if failed is not None:
        report = failed["report"]
        if not failed["ingestible"]:
            return (f"{head}: its integration verifier's report {report} failed, and its ingest is refused "
                    f"({failed.get('refused') or 'the report cannot be ingested now'}). Requeue it ({requeue}) to "
                    f"rebuild and revalidate, or {rework}")
        said = (f"{head}: its integration verifier's report {report} failed. Ingest it (`aew verify ingest {work_id} "
                f"--evidence {report}`), which moves {work_id} to VERIFICATION_FAILED to be classified, or {rework}")
        return said + (f"; the authoritative branch has moved since, so it may also be requeued ({requeue})"
                       if failed["moved"] else "")
    if state == "DEFERRED":
        return f"{head}: {requeue} returns it to its place, or {rework}"
    return f"{head}: the Lead disposes of it: {requeue} once the cause is settled, or {rework}"


def validated_record(integ: dict[str, Any], *, mode: str, custodian: str, run: str | None = None,
                     report: str | None = None, check_set: str | None = None,
                     obligation_binding: str | None = None) -> dict[str, Any]:
    """What a VALIDATED entry keeps (M4-E E6a; plan v3 §2.3): its candidate and snapshot, the head H it was built on,
    its acceptance binding, and the validation's identity: the checks run, or the verifier report routed (never
    accepted), by the custodian that ran or routed it."""
    return {"mode": mode, "candidate": integ["candidate"],
            "snapshot": integ["candidate_snapshot"]["relevant_inputs_fingerprint"], "base": integ["base"],
            "binding": dict(integ.get("binding") or {}), "check_set": check_set,
            "obligation_binding": obligation_binding, **({"run": run} if run else {}),
            **({"report": report} if report else {}), "at": utc_now(), "custodian": custodian}


def _queued_ticket(unit: dict[str, Any]) -> bool:
    return unit.get("kind") == "ticket" and bool(unit.get("mutating")) and unit.get("state") == "COMMIT_READY"


class Queue:
    """The integration queue: entries, the lease and its custodian, and the finalizer that keeps them consistent."""

    def __init__(self, k: Kernel, *, invocations: InvocationsPort) -> None:
        self.k = k
        self.invocations = invocations
        # Whether a Ticket's integration is legal now (raises when not): ``Integration.require_legal``, set by the
        # composition root. The order guard asks it of every earlier entry.
        self.legal: Callable[[dict[str, Any], str], None] | None = None
        # The ``integrate.prepare`` decision (``Dispatch.decide``), set by the composition root: a VALIDATED entry's
        # fresh lease is asked of it (M4-E E6a).
        self.decide: Callable[..., Any] | None = None
        # Whether a VALIDATED entry's kept candidate may be leased afresh to publish it now (raises when not):
        # ``Integration.require_regrantable``, set by the composition root. The order guard asks it of an earlier
        # VALIDATED entry that a publish confirmation holds in its place.
        self.regrantable: Callable[[dict[str, Any], str], None] | None = None
        # The failed integration verification a waiting entry was routed on, resolved from the sealed report
        # (``Integration.routed_failure``), set by the composition root. Every text that names a waiting entry's routes
        # (``disposal``) is given it.
        self.routed_failure: Callable[[dict[str, Any], str], dict[str, Any] | None] | None = None
        # Starts a granted lease's custody worker after the granting commit, with the credential it holds (M4-E E6a,
        # ``custody_ops.spawn_worker``); set by the composition root. None: no worker (S2 then ends the custodian).
        self.spawn: Callable[[str, str], None] | None = None

    # ------------------------------------------------------------------ consistency (a transaction finalizer)

    def finalize(self, ctx: TxnContext) -> None:
        self.sync(ctx.state)

    def sync(self, state: dict[str, Any]) -> None:
        """Enqueue every COMMIT_READY mutating Ticket without a live entry, retire every entry whose Ticket left
        COMMIT_READY, and mark a lease whose custodian is no longer active for reconciliation. Idempotent."""
        if not queued(state):
            return
        if "queue" not in state:
            if not any(_queued_ticket(u) for u in state["work"].values()):
                return  # a project that never queued anything keeps its control state unchanged
            state["queue"] = empty()
        queue = state["queue"]
        live = {e["work"] for e in queue["entries"].values()}
        for wid in sorted(w for w, u in state["work"].items() if _queued_ticket(u) and w not in live):
            self._enqueue(state, wid)
        for qid in sorted(queue["entries"]):
            entry = queue["entries"][qid]
            unit = state["work"].get(entry["work"])
            if unit is None or not _queued_ticket(unit):
                self._retire(state, qid, unit)
        lease = queue["lease"]
        if lease and lease["reconcile"] is None:
            custodian = state["invocations"].get(lease["custodian"]) or {}
            lost = self._lost_worker(lease, custodian) if custodian.get("status") == "active" else None
            if lost is not None:  # S2: a custodian whose worker is gone, or never came, is ended (M4-E E6a)
                custodian["status"] = "interrupted"
            if custodian.get("status") != "active":
                lease["reconcile"] = {"reason": lost or f"custodian {lease['custodian']} is {custodian.get('status')}",
                                      "at": utc_now()}
                self._end_children(state, lease["custodian"], "cancelled")
        self._revoke_custody(state)

    def _lost_worker(self, lease: dict[str, Any], custodian: dict[str, Any]) -> str | None:
        """Why the lease's active custodian has lost its custody worker (S2), or None: its registered worker is gone
        (its pid with its start id, or its start time if it registered before start ids, on this host; a worker on
        another host is not observable here), or no worker
        registered within ``custody_register_s`` of the grant. Liveness data only: it ends the custodian, which marks
        the lease for reconciliation, and never releases anything (plan v3 §2.3)."""
        from aew.harness import procs

        worker = custodian.get("worker")
        if worker is not None:
            if worker.get("host") == socket.gethostname() and not procs.same_process(
                    worker.get("host_pid"), procs.recorded(worker.get("start_id"), worker.get("started_at"))):
                return f"custodian {lease['custodian']}'s custody worker (pid {worker.get('host_pid')}) is gone"
            return None
        granted = datetime.strptime(lease["granted_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
        age = (datetime.now(UTC) - granted).total_seconds()
        if age <= 1:  # the bound is at least a second: no policy read for a grant this fresh
            return None
        try:  # an unreadable policy decides nothing here: the transaction that commits reads it under its pins
            bound = V.custody_register_s(self.k.policy("gates").get("post_integration") or {})
        except Exception:  # noqa: BLE001 (a policy edit awaiting adoption, a missing file: no ending is inferred)
            return None
        if age <= bound:
            return None
        return f"no custody worker registered for custodian {lease['custodian']} within {bound} s of its grant"

    @staticmethod
    def _revoke_custody(state: dict[str, Any]) -> None:
        """Revoke every custody credential that no longer belongs to a live custody (§2.3, revocation): the live
        lease's, while its custodian is active, of the current generation and unmarked, is the only one that stands.
        Each trigger (the custodian's death, a generation change, a cancel or reconcile, the lease's end) is covered,
        in the transaction that causes it."""
        if "tokens" not in state or "lead" not in state:  # a guard's probe of the queue alone (``view``)
            return
        lease = (state.get("queue") or {}).get("lease") or {}
        custodian = state["invocations"].get(lease.get("custodian") or "") or {}
        live = ((lease.get("custody") or {}).get("token_id")
                if lease and lease.get("reconcile") is None and custodian.get("status") == "active"
                and lease.get("generation") == state["lead"]["generation"] else None)
        for token_id, record in (state.get("tokens") or {}).items():
            if record.get("kind") == "custody" and record.get("revoked_at") is None and token_id != live:
                revoke(state, token_id, "custody ended (the lease ended, its custodian died, the Lead generation "
                                        "changed or the lease was reconciled)")

    def _enqueue(self, state: dict[str, Any], wid: str) -> None:
        queue = state["queue"]
        state["counters"]["queue_entry"] = state["counters"].get("queue_entry", 0) + 1
        qid = format_id("Q", state["counters"]["queue_entry"])
        queue["entries"][qid] = {
            "work": wid, "seq": queue["next_seq"], "state": "QUEUED",
            "commit_ready_seq": state["work"][wid].get("commit_ready_seq", 0), "enqueued_at": utc_now(),
            "attempts": [], "rebuilds_used": 0, "disposition": None}
        queue["next_seq"] += 1
        DEP.refresh_queue_reasons(state, wid)

    def _retire(self, state: dict[str, Any], qid: str, unit: dict[str, Any] | None) -> None:
        queue = state["queue"]
        entry = queue["entries"].pop(qid)
        to = (unit or {}).get("state")
        lease = queue["lease"]
        if lease and lease["entry"] == qid:
            done = to == "DONE"
            self._end_lease(state, entry, result="integrated" if done else f"retired ({to})",
                            custodian_status="completed" if done else "cancelled")
        if unit is not None:
            unit.setdefault("queue_history", []).append(
                {"id": qid, **entry, "state": "RETIRED", "retired": {"at": utc_now(), "reason": f"Ticket is {to}"}})
        DEP.refresh_queue_reasons(state, entry["work"])

    # ------------------------------------------------------------------ the dispatch guards of integrate.prepare

    def dispatch_guards(self) -> list[DispatchGuard]:
        return [DispatchGuard("queue.order", self._g_order), DispatchGuard("queue.lease", self._g_lease)]

    def view(self, state: dict[str, Any]) -> dict[str, Any]:
        """The queue as ``sync`` would leave it, without changing ``state`` (guards and reads)."""
        import copy

        probe = {k: state[k] for k in ("schema", "work", "invocations")} | {
            "counters": dict(state["counters"]), "queue": copy.deepcopy(state.get("queue") or empty())}
        probe["work"] = copy.deepcopy(state["work"])
        probe["invocations"] = copy.deepcopy(state["invocations"])
        self.sync(probe)
        return probe["queue"]

    def _g_order(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        """FIFO among runnable entries: no earlier QUEUED entry whose integration is legal now, and no earlier VALIDATED
        entry whose kept candidate the operator's standing publish confirmation binds and which may be leased afresh
        now (ADR-0004, amendment 2026-12-06): one call publishes it. DEFERRED and AWAITING_DISPOSITION entries never
        hold up an independent one (no head-of-line blocking), and neither does a VALIDATED entry with no confirmation
        or a stale one."""
        if not queued(state):
            return None
        queue = self.view(state)
        qid, entry = next(((q, e) for q, e in queue["entries"].items() if e["work"] == work_id), (None, None))
        if entry is None:
            return blocker_from(IllegalTransition(f"{work_id} has no integration queue entry"))
        facts["queue_entry"] = qid
        if entry["state"] in ("DEFERRED", "AWAITING_DISPOSITION"):
            return blocker_from(IllegalTransition(self.disposal(state, work_id, qid, entry), entry=qid,
                                                  state=entry["state"]))
        if entry["state"] == "LEASED":
            return None
        if entry["state"] == "VALIDATED" and not facts.get("regrant"):
            # Its kept candidate is published under a fresh lease, never replaced by a prepare (M4-E E6a, §2.3).
            return blocker_from(IllegalTransition(
                f"{work_id}'s queue entry {qid} is VALIDATED: its candidate validated clean and is kept. Publish it "
                "with `integration_publish` (a fresh lease; a moved head is rebuilt and revalidated), or requeue it "
                f"to build a new candidate (`aew integrate requeue {work_id} --reason <reason> "
                "--prior-value VALIDATED`)",
                entry=qid, state=entry["state"]))
        ahead = self._ahead(state, work_id, entry, queue["entries"])
        return blocker_from(ahead) if ahead is not None else None

    def _ahead(self, state: dict[str, Any], work_id: str, entry: dict[str, Any],
               entries: dict[str, Any]) -> QueueOrder | None:
        """The earlier entry that integrates before ``work_id``'s, as the order guard refuses it, or None: an earlier
        QUEUED entry whose integration is legal now, or an earlier VALIDATED one a standing publish confirmation holds
        in its place (``_confirmed_to_publish``)."""
        for other_id, other in sorted(entries.items(), key=lambda kv: kv[1]["seq"]):
            if other["seq"] >= entry["seq"]:
                break
            if other["state"] == "QUEUED" and self._runnable(state, other["work"]):
                return QueueOrder(
                    f"{other['work']} is ahead of {work_id} in the integration queue ({other_id}, seq {other['seq']}) "
                    f"and can integrate now: prepare it first (`aew integrate prepare {other['work']}`)",
                    ahead=other["work"], entry=other_id)
            if other["state"] == "VALIDATED" and self._confirmed_to_publish(state, other["work"], other):
                ahead = other["work"]
                return QueueOrder(
                    f"{ahead} is ahead of {work_id} in the integration queue ({other_id}, seq {other['seq']}): its "
                    "candidate validated and the operator's confirmation to publish it stands, so it publishes first. "
                    f"Publish it (`integration_publish` for {ahead}, or `aew integrate publish {ahead} --candidate "
                    f"{other['validated']['candidate']}`), set it aside by deferring it (`aew integrate defer {ahead} "
                    "--reason <reason> --prior-value VALIDATED`), or requeue it to build a new candidate (it stays "
                    f"ahead and is prepared next: `aew integrate requeue {ahead} --reason <reason> --prior-value "
                    "VALIDATED`)",
                    ahead=ahead, entry=other_id, reason="publish_confirmed")
        return None

    def disposal(self, state: dict[str, Any], work_id: str, qid: str | None, entry: dict[str, Any]) -> str:
        """:func:`disposal` for ``work_id``'s waiting entry, with the failed verification it was routed on resolved
        now (``routed_failure``)."""
        return disposal(work_id, qid, entry,
                        failed=self.routed_failure(state, work_id) if self.routed_failure is not None else None)

    def wait(self, state: dict[str, Any], work_id: str) -> str | None:
        """What the integration queue says about ``work_id``, a COMMIT_READY Ticket, when it is not simply its turn,
        or None: a lease to reconcile, its waiting entry's routes, the lease another entry holds, or the earlier entry
        the order guard puts first. Each is the text the refusal of its next command gives."""
        queue = state.get("queue") or {}
        entries, lease = queue.get("entries") or {}, queue.get("lease")
        qid, entry = next(((q, e) for q, e in entries.items() if e["work"] == work_id), (None, None))
        if entry is None:
            return None
        if lease and lease["reconcile"] is not None:
            holder = (entries.get(lease["entry"]) or {}).get("work")
            return (f"the integration lease of {holder} lost its custodian ({lease['reconcile']['reason']}): "
                    f"`aew integrate reconcile {holder}` first")
        if entry["state"] in ("AWAITING_DISPOSITION", "DEFERRED"):
            return self.disposal(state, work_id, qid, entry)
        if lease and lease["entry"] != qid:
            holder = (entries.get(lease["entry"]) or {}).get("work")
            return f"queued ({qid}): {holder} holds the integration lease; " + lease_wait(state, holder)
        if entry["state"] == "QUEUED":
            ahead = self._ahead(state, work_id, entry, entries)
            if ahead is not None:
                return f"queued ({qid}): {ahead.message}"
        return None

    def _confirmed_to_publish(self, state: dict[str, Any], work_id: str, entry: dict[str, Any]) -> bool:
        """Whether the operator's standing publish confirmation of ``work_id``, read from the operator-local store now
        (never from control state), binds its VALIDATED entry's kept candidate, and that candidate may be leased afresh
        now. A stale confirmation, or none, holds nothing."""
        kept = (entry.get("validated") or {}).get("candidate")
        held = OD.held(self.k.aew_root, OD.PUBLISH, work_id)
        if not kept or held is None or held["binds"] != kept:
            return False

        def check() -> None:
            assert self.regrantable is not None
            self.regrantable(state, work_id)
        return checked(check) is None

    def _runnable(self, state: dict[str, Any], work_id: str) -> bool:
        def check() -> None:
            assert self.legal is not None
            self.legal(state, work_id)
        return checked(check) is None

    def _g_lease(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        lease = (state.get("queue") or {}).get("lease")
        if lease is None:
            return None
        holder = ((state.get("queue") or {}).get("entries") or {}).get(lease["entry"]) or {}
        if lease["reconcile"] is not None:
            return blocker_from(LeaseReconcileRequired(
                f"the integration lease of {holder.get('work')} lost its custodian ({lease['reconcile']['reason']}): "
                f"run `aew integrate reconcile {holder.get('work')}` first", holder=holder.get("work"),
                entry=lease["entry"]))
        if lease["entry"] != facts.get("queue_entry"):
            return blocker_from(LeaseHeld(
                f"{holder.get('work')} holds the integration lease ({lease['entry']}): "
                + lease_wait(state, holder.get("work")),
                holder=holder.get("work"), entry=lease["entry"]))
        return None

    # ------------------------------------------------------------------ grant and release

    def grant(self, ctx: TxnContext, work_id: str) -> str | None:
        """The lease for ``work_id``'s entry (after an allowed ``integrate.prepare`` decision): its custodian. A
        second prepare under a lease the entry already holds keeps the lease and the custodian. None on v1."""
        state = ctx.state
        if not queued(state):
            return None
        self.sync(state)
        qid, entry = entry_of(state, work_id)
        assert qid is not None and entry is not None  # the decision's queue.order guard found it
        lease = state["queue"]["lease"]
        if lease is not None:
            if lease["entry"] != qid:
                raise LeaseHeld("the integration lease is held by another entry", entry=lease["entry"])
            return lease["custodian"]
        # Its own id series: a custody invocation is not a role invocation, and role invocations keep their numbering.
        state["counters"]["integration_attempt"] = state["counters"].get("integration_attempt", 0) + 1
        custodian = format_id("IA", state["counters"]["integration_attempt"])
        now = utc_now()
        state["invocations"][custodian] = {
            "kind": CUSTODIAN, "execution": "engine", "work_unit": work_id, "status": "active", "created_at": now,
            "generation": state["lead"]["generation"], "queue_entry": qid}
        state["work"][work_id]["invocations"].append(custodian)
        state["queue"]["lease"] = {"entry": qid, "custodian": custodian, "generation": state["lead"]["generation"],
                                   "granted_at": now, "reconcile": None}
        entry["state"] = "LEASED"
        DEP.refresh_queue_reasons(state, work_id)
        entry["rebuilds_used"] = 0  # M4-D4: one automatic rebuild per lease
        entry["attempts"].append({"custodian": custodian, "granted_at": now, "integration_attempt": None,
                                  "base": None, "candidate": None, "result": None, "ended_at": None})
        # The custody credential, minted in this granting commit (M4-E E6a; §2.3 V1): only its hash is committed. The
        # plaintext stays in this process's memory until the spawn after the commit writes it to the worker's pipe,
        # which drops it; an aborted transaction drops it with the record.
        from aew.engine.stage_intents import armed_intent

        credential = [mint_custody(state, custodian=custodian, entry=qid, attempt=len(entry["attempts"]),
                                   lease_at=now)]
        state["queue"]["lease"]["custody"] = {"token_id": token_id_of(credential[0]), "requested_by": armed_intent()}
        after = getattr(ctx, "after_commit", None)  # None: a scratch grant (a query's overlay), never committed
        if after is not None and self.spawn is not None:
            spawn = self.spawn
            after.append(lambda: spawn(custodian, credential.pop()))
        ctx.refs.append(f"invocation:{custodian}")
        return custodian

    def regrant(self, ctx: Any, work_id: str, decide: Callable[..., Any]) -> str | None:
        """A fresh lease for ``work_id``'s VALIDATED entry (M4-E E6a; plan v3 §2.3, "publishing later"), or None when
        the entry is not VALIDATED. ``decide`` is the ``integrate.prepare`` decision recomputed with ``regrant`` (FIFO
        among runnable entries; another entry's lease refuses, naming its holder), and its refusal is raised: the
        execute path's ``decide_in``, which records it for the custodian it admits, or a query's ``decide`` on a
        scratch state. The kept candidate is not rebuilt: it stays the entry's, and what it validated moves to the new
        attempt (``from_validated``)."""
        state = ctx.state
        if not queued(state):
            return None
        self.sync(state)
        qid, entry = entry_of(state, work_id)
        if entry is None or entry["state"] != "VALIDATED":
            return None
        decide(state, "integrate.prepare", work_id, regrant=True).require()
        validated = entry.pop("validated", None)
        custodian = self.grant(ctx, work_id)
        if validated is not None:
            entry["attempts"][-1]["from_validated"] = validated
        return custodian

    def regrant_view(self, state: dict[str, Any], work_id: str) -> None:
        """``regrant`` on ``state``, a query's scratch copy: the lease a VALIDATED entry's publication would be granted
        (nothing committed, no worker), or the decision's refusal raised."""
        assert self.decide is not None
        self.regrant(SimpleNamespace(state=state, refs=[]), work_id, self.decide)

    def record_attempt(self, state: dict[str, Any], work_id: str, integration: dict[str, Any]) -> None:
        """What the lease's current attempt built (``prepare``)."""
        lease = lease_of(state, work_id)
        if lease is None:
            return
        attempt = state["queue"]["entries"][lease["entry"]]["attempts"][-1]
        attempt.update(integration_attempt=integration.get("attempt"), base=integration.get("base"),
                       candidate=integration.get("candidate"), result=integration.get("status"))

    def release(self, state: dict[str, Any], work_id: str, *, to: str, result: str,
                detail: dict[str, Any] | None = None, custodian_status: str = "completed",
                validated: dict[str, Any] | None = None) -> None:
        """End the lease of ``work_id``'s entry: back to QUEUED (same ``seq``), to AWAITING_DISPOSITION, or to VALIDATED
        with what its kept candidate validated (M4-E E6a: ``validated``)."""
        qid, entry = entry_of(state, work_id)
        if entry is None or (state["queue"]["lease"] or {}).get("entry") != qid:
            return
        if (to == "VALIDATED") != (validated is not None):
            raise IntegrityError("engine defect: an entry is VALIDATED exactly when its validation is recorded", to=to)
        self._end_lease(state, entry, result=result, custodian_status=custodian_status)
        entry["state"] = to
        DEP.refresh_queue_reasons(state, work_id)
        entry["disposition"] = {"reason": result, "at": utc_now(), **({"detail": detail} if detail else {})} \
            if to == "AWAITING_DISPOSITION" else None
        if validated is not None:
            entry["validated"] = validated
        else:
            entry.pop("validated", None)

    # ------------------------------------------------------------------ the Lead's queue commands (M4-D4)

    def _live_entry(self, state: dict[str, Any], work_id: str) -> tuple[str, dict[str, Any]]:
        qid, entry = entry_of(state, work_id) if queued(state) else (None, None)
        if qid is None or entry is None:
            raise IllegalTransition(f"{work_id} has no integration queue entry: only a COMMIT_READY mutating Ticket "
                                    "of a v2 project is queued")
        return qid, entry

    def defer(self, state: dict[str, Any], work_id: str, *, reason: str) -> dict[str, Any]:
        """Set the entry aside (QUEUED, AWAITING_DISPOSITION or LEASED to DEFERRED). Scheduling only: the Ticket stays
        COMMIT_READY. A LEASED entry gives up its lease (its custodian completes); the caller retires the open
        candidate first. A publish in progress or a lease awaiting reconciliation is refused."""
        qid, entry = self._live_entry(state, work_id)
        was = entry["state"]
        if was == "DEFERRED":
            raise IllegalTransition(f"{work_id}'s queue entry {qid} is already DEFERRED")
        entry.pop("validated", None)  # a VALIDATED entry's kept candidate is retired by the caller (M4-E E6a)
        if was == "LEASED":
            lease = state["queue"]["lease"]
            if lease["reconcile"] is not None:
                raise LeaseReconcileRequired(f"{work_id}'s lease lost its custodian ({lease['reconcile']['reason']}): "
                                             f"run `aew integrate reconcile {work_id}` first", entry=qid)
            self._end_lease(state, entry, result="deferred", custodian_status="completed")
        routed = entry.get("disposition") if was == "AWAITING_DISPOSITION" and routed_report(entry) else None
        entry["state"] = "DEFERRED"
        DEP.refresh_queue_reasons(state, work_id)
        entry["disposition"] = {"reason": "deferred", "at": utc_now(), "detail": {
            "by_lead": reason, "was": was, **({"routed": routed} if routed else {})}}
        return {"entry": qid, "from": was, "to": "DEFERRED"}

    def requeue(self, state: dict[str, Any], work_id: str, *, reason: str) -> dict[str, Any]:
        """Return a DEFERRED or AWAITING_DISPOSITION entry to QUEUED in its own place (its ``seq`` is kept)."""
        qid, entry = self._live_entry(state, work_id)
        was = entry["state"]
        if was not in ("DEFERRED", "AWAITING_DISPOSITION", "VALIDATED"):
            raise IllegalTransition(f"{work_id}'s queue entry {qid} is {was}; only a DEFERRED, AWAITING_DISPOSITION or "
                                    "VALIDATED entry is requeued")
        entry["state"] = "QUEUED"
        DEP.refresh_queue_reasons(state, work_id)
        entry.pop("validated", None)  # its candidate is no longer kept: the next prepare replaces it (M4-E E6a)
        entry["disposition"] = None  # the reason is the transaction's (``lead_txn`` records it)
        return {"entry": qid, "from": was, "to": "QUEUED", "reason": reason}

    def reorder(self, state: dict[str, Any], work_id: str, *, before: str | None) -> dict[str, Any]:
        """Move the entry ahead of ``before``'s entry (or first, when None). Positions are renumbered in the new order
        from fresh, never reused, numbers, so they stay unique and issued (oracle rule 34)."""
        qid, _ = self._live_entry(state, work_id)
        queue = state["queue"]
        order = [q for q, _ in sorted(queue["entries"].items(), key=lambda kv: kv[1]["seq"]) if q != qid]
        if before is None:
            order.insert(0, qid)
        else:
            target, _ = self._live_entry(state, before)
            if target == qid:
                raise IllegalTransition(f"{work_id} cannot be placed before itself")
            order.insert(order.index(target), qid)
        old = {q: queue["entries"][q]["seq"] for q in order}
        for q in order:
            queue["entries"][q]["seq"] = queue["next_seq"]
            queue["next_seq"] += 1
        return {"entry": qid, "order": [queue["entries"][q]["work"] for q in order],
                "renumbered": {q: [old[q], queue["entries"][q]["seq"]] for q in order}}

    def _end_lease(self, state: dict[str, Any], entry: dict[str, Any], *, result: str, custodian_status: str) -> None:
        lease = state["queue"]["lease"]
        custodian = lease["custodian"]
        attempt = entry["attempts"][-1] if entry["attempts"] else None
        if attempt is not None and attempt["ended_at"] is None:
            attempt.update(result=result, ended_at=utc_now())
        inv = state["invocations"].get(custodian)
        if inv and inv["status"] == "active":
            inv["status"] = custodian_status
        self._end_children(state, custodian, "cancelled")
        revoke(state, (lease.get("custody") or {}).get("token_id"), f"the lease ended ({result})")
        state["queue"]["lease"] = None

    def _end_children(self, state: dict[str, Any], custodian: str, status: str) -> None:
        """A dead custodian's children lose their authority with it."""
        for inv_id, inv in state["invocations"].items():
            if inv.get("custodian") == custodian and inv["status"] == "active":
                self.invocations.complete_invocation(state, inv_id, status)

    # ------------------------------------------------------------------ AEW-INV-ISO-004: the checkout-sync lock

    def checkout_sync_lock_path(self) -> Path:
        return self.k.aew_root / CHECKOUT_SYNC_LOCK

    def checkout_sync_lock(self, state: dict[str, Any], *, lease: dict[str, Any] | None,
                           work_id: str) -> AbstractContextManager[None]:
        return self._checkout_sync_lock(state, lease=lease, work_id=work_id)

    @contextmanager
    def _checkout_sync_lock(self, state: dict[str, Any], *, lease: dict[str, Any] | None,
                            work_id: str) -> Iterator[None]:
        """Serialize syncing a published commit into the authoritative checkout (``AEW-INV-ISO-004``).

        The lock shares the lease custodian's identity, not its lifetime: it is taken for the bounded sync only and
        released right after. It is serialization only, never eligibility or authority (M4-B6): taking it is the
        last step of a publish that every other check already allowed, and holding it lets nothing else happen. A
        holder left by a crash is a stale owner, reconciled here before the lock is taken again: its custodian is
        no longer active (or is this one, retrying), and the sync it was doing is idempotent and re-verified."""
        path = self.checkout_sync_lock_path()
        holder = {"custodian": (lease or {}).get("custodian"), "entry": (lease or {}).get("entry"), "work": work_id,
                  "pid": os.getpid(), "at": utc_now()}
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            found = self._lock_holder(path)
            owner = state["invocations"].get(found.get("custodian") or "") or {}
            if owner.get("status") == "active" and found.get("custodian") != holder["custodian"]:
                raise IntegrityError("the authoritative checkout's sync lock is held by another active integration "
                                     "custodian; nothing was synced", holder=found) from None
            path.unlink(missing_ok=True)  # the stale owner is reconciled: its sync is redone below
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(dump_yaml(holder))
        try:
            yield
        finally:
            path.unlink(missing_ok=True)

    @staticmethod
    def _lock_holder(path: Path) -> dict[str, Any]:
        try:
            found = load_yaml(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return found if isinstance(found, dict) else {}

    # ------------------------------------------------------------------ the lease's checks for publish and verify

    def _unleased(self, state: dict[str, Any], work_id: str) -> str:
        """The route to a lease for ``work_id``, whose entry holds none and none is held: its entry's own, or the
        earlier entry the order guard puts first."""
        qid, entry = entry_of(state, work_id)
        if entry is None:
            return f"{work_id} has no integration queue entry: only a COMMIT_READY mutating Ticket is queued"
        if entry["state"] in ("DEFERRED", "AWAITING_DISPOSITION"):
            return self.disposal(state, work_id, qid, entry)
        if entry["state"] == "VALIDATED":
            return (f"its queue entry {qid} is VALIDATED: publishing it (`integration_publish`) is granted a fresh "
                    "lease")
        ahead = self._ahead(state, work_id, entry, (state.get("queue") or {}).get("entries") or {})
        return ahead.message if ahead is not None else f"run `aew integrate prepare {work_id}`"

    def require_live_lease(self, state: dict[str, Any], work_id: str, what: str) -> dict[str, Any] | None:
        """The live lease ``work_id``'s entry holds (raises when not); None on a v1 project, which has no queue."""
        if not queued(state):
            return None
        lease = lease_of(state, work_id)
        if lease is None:
            held = (state.get("queue") or {}).get("lease")
            holder = ((state.get("queue") or {}).get("entries") or {}).get((held or {}).get("entry") or "") or {}
            raise LeaseNotHeld(f"{what} needs {work_id}'s integration lease; "
                               + (f"{holder.get('work')} holds it: {lease_wait(state, holder.get('work'))}" if held
                                  else self._unleased(state, work_id)), holder=holder.get("work"))
        if lease["reconcile"] is not None:
            raise LeaseReconcileRequired(
                f"{work_id}'s integration lease lost its custodian ({lease['reconcile']['reason']}): run `aew "
                f"integrate reconcile {work_id}`", entry=lease["entry"])
        return lease
