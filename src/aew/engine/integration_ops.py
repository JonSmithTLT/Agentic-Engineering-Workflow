"""Lead-controlled integration: prepare -> post-integration verification -> publish (CAS) -> DONE.

WC §8, §8.1, §13; decision D-op-2 (validate, then publish); plan review §2 (atomic CAS).

A mutating Ticket reaches DONE only when its accepted output is in the
authoritative lineage *and* the required post-integration verification passed
for the integrated snapshot. The authoritative ref is the single publication
point and only moves by compare-and-swap from the commit the candidate was
built on. Each phase is recorded in control state, so a crash anywhere can be
reconciled by inspecting git — success is never inferred.
"""

from __future__ import annotations

import copy
import textwrap
import unicodedata
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from aew.engine import approval, faults, transitions
from aew.engine import coverage as CV
from aew.engine import operator_decisions as OD
from aew.engine import queue_ops as Q
from aew.engine.dispatch import GuardRegistration as DispatchGuard
from aew.engine.dispatch import checked
from aew.engine.guards import AVAILABLE, UNKNOWN, refusal, require
from aew.engine.guards import checked as guard_checked
from aew.errors import (
    AEWError,
    GateUnsatisfied,
    GitError,
    IllegalTransition,
    IntegrityError,
    LeaseNotHeld,
    LeaseReconcileRequired,
    StaleCandidate,
    UsageError,
)
from aew.harness.contract import redact
from aew.knowledge import evidence as E
from aew.policy import checks as C
from aew.policy import guardrails as GR
from aew.policy import validation as V
from aew.util import render_frontmatter, utc_now
from aew.workspace import git, worktrees
from aew.workspace import integration as I

if TYPE_CHECKING:
    from aew.engine.base import Kernel
    from aew.engine.dispatch import DispatchDecision
    from aew.engine.ports import DispatchPort, GatesPort, InvocationsPort, QueuePort, WorkUnitsPort


PUBLISH_UNFINISHED = "publish_unfinished"  # the reason a refusal carries when the Ticket is left `publishing`

# Match the rebuild summary's SHA length in _moved_head.
_MOVED_HEAD_SHA = 12
# Match readable.py's ROW and WHY_ROWS. Reserve one row after the names for the refusal's remedy.
_MOVED_HEAD_ROW = 72
_MOVED_HEAD_ROWS = 6
# Follow _build_candidate's persisted conflict-path cap. The readable row budget usually binds first.
_MOVED_HEAD_PATHS = 50
# The message owns the curly quote delimiters around each displayed name.
_MOVED_NAME_PUNCTUATION = str.maketrans({"`": "｀", "“": "′", "”": "′", '"': "′"})


def _display_name(text: str) -> str:
    return redact("".join(c for c in text if not unicodedata.category(c).startswith("C"))).translate(
        _MOVED_NAME_PUNCTUATION)


def _moved_head_diagnostic(repo: Path, moved: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    current = moved["current"]
    subject, count = I.head_subject_and_count(repo, moved["expected"], current) if current is not None else (None, None)
    if current is None:
        prefix = "The moved commit couldn't be named because the authoritative ref is gone."
    elif subject is None:
        prefix = (f"Moved head {current[:_MOVED_HEAD_SHA]}. The commit couldn't be named fully because Git could not "
                  "read its subject.")
    else:
        shown = " ".join(_display_name(subject).split())
        if len(shown) > _MOVED_HEAD_ROW:
            shown = shown[:_MOVED_HEAD_ROW - 1] + "…"
        prefix = f"Moved head {current[:_MOVED_HEAD_SHA]} “{shown or '(no subject)'}”"
        if count is None:
            prefix += " (Git could not count the intervening commits)"
        elif count > 1:
            prefix += f" ({count} commits)"
        prefix += "."
    if moved.get("why") == "conflict":
        paths = moved["paths"]
        prefix += f" Conflicting paths ({len(paths)}):"
        names: list[str] = []
        for path in paths:
            name = " ".join(_display_name(path).split())
            name = f"“{name}”"
            trial = f"{prefix} {', '.join([*names, name])}."
            if len(textwrap.wrap(trial, _MOVED_HEAD_ROW)) < _MOVED_HEAD_ROWS:
                names.append(name)
                if len(names) == _MOVED_HEAD_PATHS:
                    break
        prefix += f" {', '.join(names)}." if names else " see paths in the details."
    return prefix, {"head_subject": subject, "commit_count": count}


def _publish_unfinished(work_id: str) -> str:
    """What a Lead reads when a publish recorded its intent and did not finish (E137): where the Ticket stands, and the
    one call that finishes it. Nothing else moves it, and the lease holds up other integrations meanwhile."""
    return (f"{work_id} is publishing: a publish recorded its intent and did not finish. Publishing again is refused "
            f"and nothing is decided anew: `aew integrate reconcile {work_id}` finishes it, by inspecting "
            "the authoritative ref")


# An integration record is "open" until it is published or retired; each belongs to one COMMIT_READY.
OPEN_INTEGRATION = frozenset({"prepared", "validated", "validation_inconclusive", "validation_failed", "conflict",
                              "stale_candidate", "discarded", "validation_unavailable"})
# The default most paths one candidate may change (gates.yaml `max_publish_paths`; register E34). A publish syncs each
# changed path into the authoritative checkout under the control lock, measured at about 4.5 to 5.5 ms a path on the
# Windows reference machine (tools/perf/publish_sync.py), so 2,000 paths keep the hold near 10 s, well inside the
# 31 s other writers wait for the lock.
MAX_PUBLISH_PATHS = 2000
PRODUCED_CANDIDATE = "<candidate produced by integrate.prepare>"  # a placeholder: the overlay merges nothing
# States a Ticket may enter while keeping its open integration record: still at (or interrupted in, or
# awaiting classification of a post-integration failure for) the COMMIT_READY the candidate was built from.
KEEPS_INTEGRATION = frozenset({"COMMIT_READY", "DONE", "INTERRUPTED", "VERIFICATION_FAILED"})


def _end_running_validation(record: dict[str, Any], why: str) -> None:
    """End any checks-mode run still marked running on an integration record whose candidate is retired or published:
    it can never commit (its transaction 2 finds it no longer running and records nothing), so it ends here, abandoned
    as SUPERSEDED (never a breaker event), and the validation finalizer writes its immutable record in this same
    transaction (M4-D5)."""
    for slot in ("current_validation_run", "diagnostic_run"):
        run = record.get(slot)
        if run and run.get("state") == "running":
            record[slot] = {**run, "state": "abandoned", "reason": "SUPERSEDED", "ended_at": utc_now(),
                            "detail": why}


class Integration:
    """Lead-controlled integration: prepare -> post-integration verification -> publish (CAS) -> DONE."""

    def __init__(self, k: Kernel, *, units: WorkUnitsPort, invocations: InvocationsPort, gates: GatesPort,
                 dispatch: DispatchPort, queue: QueuePort) -> None:
        self.k = k
        self.units = units
        self.invocations = invocations
        self.gates = gates
        self.dispatch = dispatch
        self.queue = queue
        # The ingest's own guard (`verify.ingest.integration`'s query, ``GuardQueries.answer``), set by the composition
        # root: whether a routed failing report is ingested now is its answer, never a copy of its checks.
        self.ingest_answer: Callable[[dict[str, Any], str, str], dict[str, Any]] | None = None
        self._resolving: set[str] = set()

    def _ref(self) -> str:
        return f"refs/heads/{self.k.authoritative_branch}"

    def before_state_change(self, unit: dict[str, Any], change: dict[str, str]) -> Any:
        """State hook, a pure refusal (its blocker, or None): no state change while a publish of the Ticket's candidate
        is in progress. The guard queries ask it too (PR #170 review, finding 1)."""
        if (unit.get("integration") or {}).get("status") == "publishing" and change["to"] != "DONE":
            return refusal(IllegalTransition(
                "a publish of this Ticket's integration candidate is in progress; run `aew integrate reconcile` "
                "before changing its state", from_state=change["from"], to_state=change["to"]))
        return None

    def on_state_change(self, state: dict[str, Any], unit: dict[str, Any], change: dict[str, str],
                        reason: str | None) -> None:
        """State hook: a Ticket leaving COMMIT_READY retires its open integration candidate (review B1)."""
        if change["to"] not in KEEPS_INTEGRATION and (unit.get("integration") or {}).get("status") in OPEN_INTEGRATION:
            self._retire_integration(state, unit, f"Ticket left COMMIT_READY ({change['from']} -> {change['to']})"
                                     + (f": {reason}" if reason else ""))

    def _retire_integration(self, state: dict[str, Any], unit: dict[str, Any], why: str) -> None:
        """Move the open candidate to history: it can never be published for a later acceptance.

        Retirement also ends the write authority of every invocation dispatched for the candidate
        (re-review M2); their reports stay durable history but can no longer be written or accepted.
        """
        record = dict(unit["integration"])
        if record.get("status") in OPEN_INTEGRATION - {"validation_failed", "discarded"}:
            record["status"] = "superseded"
        record["retired"] = {"at": utc_now(), "reason": why}
        _end_running_validation(record, why)
        for inv_id in unit.get("invocations", []):
            inv = state["invocations"].get(inv_id) or {}
            if inv.get("status") == "active" and inv.get("scope") == "integration":
                self.invocations.complete_invocation(state, inv_id, "cancelled")
        unit.setdefault("integration_history", []).append(record)
        unit["integration"] = None

    def _prune_retired_candidates(self, unit: dict[str, Any]) -> None:
        """Remove integration worktrees of retired candidates (never one referenced by an open record)."""
        live = (unit.get("integration") or {}).get("workspace")
        for record in unit.get("integration_history", []):
            path = record.get("workspace")
            if path and path != live and Path(path).exists():
                worktrees.remove(self.k.repo_root, path)

    # ---- the dispatch guards of ``integrate.prepare`` (M4-D): the checks prepare made before the queue, in order

    def dispatch_guards(self) -> list[DispatchGuard]:
        return [DispatchGuard("integrate.ticket", self._g_ticket), DispatchGuard("integrate.gates", self._g_gates)]

    def _g_ticket(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        return checked(lambda: self._require_integrable(state, work_id, regrant=bool(facts.get("regrant"))))

    def _g_gates(self, state: dict[str, Any], work_id: str, facts: dict[str, Any]) -> Any:
        return checked(lambda: self._require_gated(state, work_id))

    # ---- `integrate.prepare`'s guard as a query (M4-E E4b; aew.engine.guards)

    def prepare_query(self, state: dict[str, Any], work_id: str, args: dict[str, Any]) -> Any:
        """``integrate.prepare`` now: what its own transaction does before anything else (bring the queue in line
        with the state, then decide the ``integrate.prepare`` entrypoint and require it), on a deep copy, so asking
        grants no lease, starts no custodian and enqueues nothing. Its blocker is the decision's own refusal (its
        first migrated check's error, or ``DISPATCH_REFUSED`` naming every condition). The candidate's build is not
        a guard: a conflict or an admission refusal is the prepare's outcome."""
        return guard_checked(lambda: self._prepare_admission(copy.deepcopy(state), work_id,
                                                             self.dispatch.decide).require())

    def _prepare_admission(self, state: dict[str, Any], work_id: str,
                           decide: Callable[[dict[str, Any], str, str], DispatchDecision]) -> DispatchDecision:
        """The prepare's admission, shared by its query (on a deep copy, with ``decide``) and its execution (on the
        transaction's state, with ``decide_in``, which records and requires the decision): bring the queue in line
        with ``state``, then decide the ``integrate.prepare`` entrypoint (PR #171 review, finding 3)."""
        self.queue.sync(state)
        return decide(state, "integrate.prepare", work_id)

    def candidate_overlay(self, state: dict[str, Any], work_id: str) -> dict[str, Any] | None:
        """A deep copy of ``state`` with ``work_id``'s integration candidate as ``integrate.prepare`` would leave it:
        the queue in line, the entry's lease granted to a custodian, and a prepared candidate bound to the Ticket's
        acceptance (its worktree and commit are placeholders: nothing is merged or checked out). A later stage step's
        guard (the integration verifier's dispatch decision) is asked on it (M4-E E4b, plan v3 E4). None when no lease
        could be granted (no entry, or another entry holds it): the prepare step is BLOCKED there anyway."""
        scratch = copy.deepcopy(state)
        self.queue.sync(scratch)
        unit = scratch["work"].get(work_id)
        if unit is None:
            return None
        if Q.queued(scratch):
            if Q.entry_of(scratch, work_id)[0] is None:
                return None
            try:
                self.queue.grant(SimpleNamespace(state=scratch, refs=[]), work_id)  # type: ignore[arg-type]
            except AEWError:
                return None
        attempt = 1 + max([r.get("attempt", 0) for r in unit.get("integration_history", [])], default=0)
        unit["integration"] = {"status": "prepared", "binding": self.gates.integration_binding(unit),
                               "attempt": attempt, "candidate": PRODUCED_CANDIDATE,
                               "workspace": PRODUCED_CANDIDATE, "workspace_id": PRODUCED_CANDIDATE}
        return scratch

    def validation_overlay(self, state: dict[str, Any], work_id: str, evidence_id: str) -> dict[str, Any] | None:
        """A deep copy of ``state`` with ``work_id``'s integration verification ``evidence_id`` accepted as
        ``verify.ingest.integration`` would leave it: a VALIDATED entry leased afresh, and the candidate ``validated``
        on that report (M4-E E6a). The publish step of `integration_publish` is asked on it. None when no lease could
        be granted (the ingest step is BLOCKED there anyway)."""
        scratch = copy.deepcopy(state)
        self.queue.sync(scratch)
        unit = scratch["work"].get(work_id)
        if unit is None or not unit.get("integration"):
            return None
        try:
            self.queue.regrant_view(scratch, work_id)
        except AEWError:
            return None
        unit["integration"].update(status="validated", post_integration_evidence=evidence_id)
        return scratch

    def validation_mode(self, state: dict[str, Any], work_id: str) -> str | None:
        """The Ticket's resolved post-integration validation mode (``checks`` or ``verifier``), or None for no unit."""
        if work_id not in state.get("work", {}):
            return None
        return V.obligation(state, work_id, self.k.policy("gates"))["mode"]

    def require_legal(self, state: dict[str, Any], work_id: str) -> None:
        """Whether ``work_id``'s integration could be prepared now, apart from the queue (raises when not)."""
        self._require_integrable(state, work_id)
        self._require_gated(state, work_id)

    def require_regrantable(self, state: dict[str, Any], work_id: str) -> None:
        """Whether ``work_id``'s VALIDATED entry's kept candidate may be leased afresh to publish it now, apart from
        the queue (raises when not): what the regrant's ``integrate.prepare`` decision asks, its candidate still open
        and its worktree there, and the Ticket's gates (``require_legal``'s two halves)."""
        self._require_integrable(state, work_id, regrant=True)
        self._require_gated(state, work_id)

    def _require_integrable(self, state: dict[str, Any], work_id: str, *, regrant: bool = False) -> None:
        """Whether ``work_id``'s integration may be prepared now. With ``regrant`` (M4-E E6a), whether its VALIDATED
        entry's kept candidate may be leased afresh to publish it: still open and its worktree still there."""
        unit = self.units.unit(state, work_id)
        if unit["state"] != "COMMIT_READY":
            raise IllegalTransition(f"{work_id} is {unit['state']}; only COMMIT_READY candidates are integrated")
        if not unit.get("mutating"):
            raise IllegalTransition(f"{work_id} is a non-mutating (evidence-only) Ticket; "
                                    "it never integrates source")
        integ = unit.get("integration") or {}
        if integ.get("status") == "publishing":
            raise IllegalTransition(f"{work_id} is publishing; run `aew integrate reconcile`")
        lost = bool(integ.get("workspace")) and not Path(integ["workspace"]).is_dir()
        entry = Q.entry_of(state, work_id)[1] if Q.queued(state) else None
        if regrant:
            if (entry or {}).get("state") != "VALIDATED" or integ.get("status") not in {"prepared", "validated"}:
                raise IllegalTransition(f"{work_id} has no VALIDATED candidate to lease afresh",
                                        entry=(entry or {}).get("state"), integration=integ.get("status"))
            if lost:
                raise IllegalTransition(f"{work_id}'s VALIDATED candidate lost its integration worktree "
                                        f"({integ['workspace']}): requeue it (`aew integrate requeue {work_id} "
                                        "--reason <reason> --prior-value VALIDATED`) to "
                                        "build a new candidate", workspace=integ["workspace"])
            return
        # Under the queue, an open candidate is held by its entry's lease. One with no lease was prepared before the
        # queue existed (an upgraded project): prepare replaces it under fresh checks and custody, never adopts it.
        # A VALIDATED entry's candidate is the exception: it is kept for publication (M4-E E6a, plan v3 §2.3).
        unleased = (Q.queued(state) and Q.lease_of(state, work_id) is None
                    and (entry or {}).get("state") != "VALIDATED")
        if (integ.get("status") in {"prepared", "validated"} and self.gates.binding_problem(unit) is None
                and not lost and not unleased):
            raise IllegalTransition(f"{work_id} already has an integration in state {integ['status']}")

    def _require_gated(self, state: dict[str, Any], work_id: str) -> None:
        unit = self.units.unit(state, work_id)
        gc = self.gates.gate_context(state, work_id)
        self.gates.require_gates(gc, gc["obligations"]["gates"], what="integration")
        if gc["open_required_findings"]:
            raise GateUnsatisfied("mandatory review findings are unresolved")
        gated = (unit.get("commit_ready_snapshot") or {}).get("relevant_inputs_fingerprint")
        current = gc["snapshot"]["relevant_inputs_fingerprint"]
        if gated != current:
            raise GateUnsatisfied("the workspace changed after COMMIT_READY; adopted policy can also change its "
                                  "snapshot. Return it to RUNNING and revalidate",
                                  gated=gated, current=current)

    def _admission_refusal(self, unit: dict[str, Any], changed: list[str]) -> GateUnsatisfied | None:
        """Why a merged candidate may not be admitted, or None: the publish path bound (register E34), protected
        paths, and case-only renames this checkout cannot hold."""
        limit = self.k.policy("gates").get("max_publish_paths") or MAX_PUBLISH_PATHS
        if len(changed) > limit:
            return GateUnsatisfied(
                f"the candidate changes {len(changed)} paths, more than the {limit} one publish may sync into "
                "the authoritative checkout while it holds the control lock (gates.yaml `max_publish_paths`): "
                "split the change into smaller Tickets, or raise the limit knowing a larger publish blocks "
                "every other writer for longer", changed=len(changed), limit=limit)
        meta = self.gates.record_meta(unit)
        verdict = GR.evaluate(changed, self.k.policy("guardrails"), list((meta.get("scope") or {}).get(
            "paths") or []), (meta.get("acceptance") or {}).get("inputs"))
        protected = [v for v in verdict["violations"] if v["rule"] != "outside_ticket_scope"]
        if protected:
            return GateUnsatisfied("the integrated change touches protected paths", violations=protected)
        clashes = I.case_only_renames(self.k.repo_root, changed)
        if clashes:
            return GateUnsatisfied(
                "the change renames paths only by letter case, which this checkout's case-insensitive "
                "filesystem cannot hold side by side, so the authoritative worktree could never be synced. "
                "Rename in two steps (to a different name, then to the target), or integrate on a "
                "case-sensitive filesystem", paths=clashes[:50])
        return None

    def _build_candidate(self, ctx: Any, work_id: str, *, unleased: bool = False,
                         retire_why: str = "replaced by a new candidate", admission: dict[str, Any] | None = None
                         ) -> tuple[dict[str, Any], dict[str, Any] | None, GateUnsatisfied | None]:
        """Retire any open candidate and build a new one on the current authoritative head, under the lease the
        entry holds (prepare, and D4's one automatic rebuild). Returns the unit, the conflict (None if the merge was
        clean) and the admission refusal (None if admitted). A conflict or refusal is committed: the lease is
        released and the entry waits for the Lead's disposition."""
        state = ctx.state
        conflict: dict[str, Any] | None = None
        refused: GateUnsatisfied | None = None
        unit = self.units.unit(state, work_id)
        integ = unit.get("integration") or {}
        if integ:
            lost = bool(integ.get("workspace")) and not Path(integ["workspace"]).is_dir()
            why = ("its integration worktree is gone" if lost
                   else "prepared before the integration queue, so no lease held it; replaced under the queue"
                   if unleased and integ.get("status") in {"prepared", "validated"}
                   else retire_why)
            self._retire_integration(state, unit, f"{why} (was {integ.get('status')})")
        gated = (unit.get("commit_ready_snapshot") or {}).get("relevant_inputs_fingerprint")
        ws = unit["workspace"]
        ws_path = Path(ws["path"])
        ticket_commit = I.commit_workspace(ws_path, f"aew({work_id}): {unit['title']}", **self.k.check_cache_inputs())
        committed = self.invocations.snapshot_of(ws_path, ws["id"])["relevant_inputs_fingerprint"]
        if committed != gated:
            raise IntegrityError("committed tree differs from the gated evaluated snapshot",
                                 gated=gated, committed=committed)
        base = self.k.authoritative_commit()
        if base is None:
            raise IntegrityError(f"the authoritative branch {self.k.authoritative_branch} has no commit")
        attempt = 1 + max([r.get("attempt", 0) for r in unit.get("integration_history", [])], default=0)
        name = f"{work_id}-int-{attempt}"
        referenced = {u["integration"]["workspace"] for u in state["work"].values()
                      if (u.get("integration") or {}).get("status") in {"prepared", "validated", "publishing"}}
        int_ws = worktrees.allocate_detached(
            repo_root=self.k.repo_root, aew_root=self.k.aew_root, workspaces_root=self.k.workspaces_root(),
            work_id=work_id, name=name, workspace_id=f"int-{work_id}-{attempt}", commit=base,
            referenced_paths=referenced)
        try:
            merged = I.merge_candidate(self.k.repo_root, Path(int_ws["path"]), ticket_commit,
                                       f"aew: integrate {work_id} ({unit['title']})")
        except GitError:
            worktrees.remove(self.k.repo_root, int_ws["path"])
            raise
        record = {"attempt": attempt, "base": base, "ticket_commit": ticket_commit,
                  "workspace": int_ws["path"], "workspace_id": int_ws["workspace_id"], "prepared_at": utc_now(),
                  "binding": self.gates.integration_binding(unit)}
        record["coverage"] = CV.build(
            subject={"work_id": work_id, "scope": "integration", "base": base}, configured=[], checks=[],
            changed_files=CV.files(None, source="candidate_diff", reason="candidate_not_prepared"),
            capabilities={}, result="not validated", declaration_pin=None, checkless=True, complete=False)
        if admission is not None:  # a rebuild's own decision; a granted build's is on its custodian
            record["admission"] = admission
        candidate: str = merged.get("commit") or ""
        changed: list[str] = []
        if merged["conflict"]:
            worktrees.remove(self.k.repo_root, int_ws["path"])
            conflict = {"paths": merged["paths"]}
            unit["integration"] = {**record, "status": "conflict", "conflict_paths": merged["paths"]}
            # A conflict releases the lease and returns the entry to the Lead; it is never auto-resolved.
            self.queue.record_attempt(state, work_id, unit["integration"])
            self.queue.release(state, work_id, to="AWAITING_DISPOSITION", result="conflict",
                               detail={"paths": merged["paths"][:50]})
            ctx.summary = f"{work_id} integration conflict on {merged['paths']}"
        else:
            changed = I.changed_between(self.k.repo_root, base, candidate)
            refused = self._admission_refusal(unit, changed)
            if refused is not None and not Q.queued(state):
                worktrees.remove(self.k.repo_root, int_ws["path"])
                raise refused  # v1: no queue entry to hold the refusal, so nothing is committed
        if refused is not None:
            # Like a conflict, a refused candidate is the Lead's to settle: the lease is released and the entry
            # waits for disposition, committed, so it never holds up an independent entry behind it (FIFO).
            worktrees.remove(self.k.repo_root, int_ws["path"])
            self.queue.record_attempt(state, work_id, {**record, "status": "refused"})
            self.queue.release(state, work_id, to="AWAITING_DISPOSITION", result="refused",
                               detail={"code": refused.code, "reason": refused.message})
            ctx.summary = f"{work_id} integration candidate refused at admission: {refused.message}"
        elif not merged["conflict"]:
            snap = self.invocations.snapshot_of(int_ws["path"], int_ws["workspace_id"])
            unit["integration"] = {**record, "status": "prepared", "candidate": candidate,
                                   "candidate_snapshot": snap, "changed_paths": changed}
            unit["integration"]["coverage"] = CV.build(
                subject={"work_id": work_id, "scope": "integration", "base": base, "candidate": candidate,
                         "snapshot": snap}, configured=[], checks=[],
                changed_files=CV.files(changed, source=f"candidate_diff_from:{base}"), capabilities={},
                result="not validated", declaration_pin=None, checkless=True, complete=False)
            self.queue.record_attempt(state, work_id, unit["integration"])
            ctx.summary = f"{work_id} integration candidate {candidate[:12]} prepared on {base[:12]}"
        return unit, conflict, refused

    def integrate_prepare(self, *, token: str, work_id: str) -> dict[str, Any]:
        with self.k.lead_txn(token, "integrate.prepare") as ctx:
            state = ctx.state
            # Legality and queue order are the decision's (M4-D); the lease it grants is held by a new custodian. The
            # admission is the query's own (M4-E E4b): decide_in records the decision and requires it.
            decision = self._prepare_admission(state, work_id,
                                               lambda _state, entrypoint, wid: self.dispatch.decide_in(ctx, entrypoint,
                                                                                                       wid))
            unleased = Q.queued(state) and Q.lease_of(state, work_id) is None
            self.queue.grant(ctx, work_id)
            unit, conflict, refused = self._build_candidate(ctx, work_id, unleased=unleased)
            self.units.before_commit(ctx)
        self._prune_retired_candidates(unit)
        if refused is not None:
            refused.details.update(queue=self._queue_brief(ctx.state, work_id), revision=ctx.session.committed_revision,
                                   next="the entry waits for disposition: change the Ticket (return it to RUNNING, "
                                        "which retires the entry) or the policy, then make it COMMIT_READY again")
            raise refused
        result = {"ok": conflict is None, "work_id": work_id, "integration": unit["integration"],
                  "queue": self._queue_brief(ctx.state, work_id), "dispatch": decision.to_dict(),
                  "revision": ctx.session.committed_revision}
        if conflict:
            result["next"] = "resolve by returning the Ticket to RUNNING (rebase) or REPLAN_REQUIRED"
        return result

    # ------------------------------------------------------------------ the Lead's queue commands (M4-D4)

    def integrate_defer(self, *, token: str, work_id: str, reason: str,
                          prior_value: str | None = None) -> dict[str, Any]:
        """Set a queue entry aside: the Ticket stays COMMIT_READY and holds up nobody. A LEASED entry gives up its
        lease, and its open candidate, which nothing published, is retired."""
        if not (reason and reason.strip()):
            raise UsageError("deferring needs a reason")
        with self.k.lead_txn(token, "integrate.defer", reason=reason) as ctx:
            self.queue.sync(ctx.state)
            qid, entry = Q.entry_of(ctx.state, work_id)
            approval.prior("integrate.defer", qid or work_id, "queue entry state", prior_value,
                           entry["state"] if entry else "none",
                           root=self.k.aew_root, state=ctx.state, work_id=work_id,
                           event=lambda e: e["kind"] == "queue.entry"
                               and (e.get("work") == work_id or e["id"] == qid))
            unit = self.units.unit(ctx.state, work_id)
            integ = unit.get("integration") or {}
            if integ.get("status") == "publishing":
                raise IllegalTransition(f"{work_id} is publishing; run `aew integrate reconcile` first")
            held = Q.lease_of(ctx.state, work_id) is not None or \
                (Q.entry_of(ctx.state, work_id)[1] or {}).get("state") == "VALIDATED"  # a kept candidate (E6a)
            if held and integ.get("status") in OPEN_INTEGRATION:
                self._retire_integration(ctx.state, unit, f"deferred by the Lead: {reason}")
            moved = self.queue.defer(ctx.state, work_id, reason=reason)
            ctx.summary = f"{work_id} queue entry {moved['entry']} deferred ({moved['from']}): {reason}"
            self.units.before_commit(ctx)
        self._prune_retired_candidates(unit)
        return {"ok": True, "work_id": work_id, **moved, "queue": self._queue_brief(ctx.state, work_id),
                "revision": ctx.session.committed_revision}

    def integrate_requeue(self, *, token: str, work_id: str, reason: str,
                          prior_value: str | None = None) -> dict[str, Any]:
        """Return a DEFERRED, AWAITING_DISPOSITION or VALIDATED entry to the queue in its own place: the Lead's
        disposition when the cause is settled (a head that moved twice, a lost run, an inconclusive result to retry).
        An entry routed on a failed integration verification is refused while its inputs are unchanged
        (:meth:`_require_new_inputs`): its report is ingested and the failure classified, which is also how a flaky
        failure is handled (ADR-0004, amendment 2026-12-06)."""
        if not (reason and reason.strip()):
            raise UsageError("requeueing needs a reason")
        with self.k.lead_txn(token, "integrate.requeue", reason=reason) as ctx:
            self.queue.sync(ctx.state)
            qid, entry = Q.entry_of(ctx.state, work_id)
            approval.prior("integrate.requeue", qid or work_id, "queue entry state", prior_value,
                           entry["state"] if entry else "none",
                           root=self.k.aew_root, state=ctx.state, work_id=work_id,
                           event=lambda e: e["kind"] == "queue.entry"
                               and (e.get("work") == work_id or e["id"] == qid))
            if entry is not None:
                self._require_new_inputs(ctx.state, work_id, qid, entry)
            moved = self.queue.requeue(ctx.state, work_id, reason=reason)
            ctx.summary = f"{work_id} queue entry {moved['entry']} requeued from {moved['from']}: {reason}"
            self.units.before_commit(ctx)  # a dependent's blocker names this entry's queue state
        return {"ok": True, "work_id": work_id, **moved, "queue": self._queue_brief(ctx.state, work_id),
                "revision": ctx.session.committed_revision,
                "next": f"`aew integrate prepare {work_id}` when it is next in the queue"}

    def requeue_refusal(self, state: dict[str, Any], work_id: str) -> AEWError | None:
        """Why a requeue of ``work_id``'s queue entry would be refused for its inputs now (:meth:`_require_new_inputs`),
        or None; read-only."""
        qid, entry = Q.entry_of(state, work_id) if Q.queued(state) else (None, None)
        if entry is None:
            return None
        try:
            self._require_new_inputs(state, work_id, qid, entry)
        except AEWError as refused:
            return refused
        return None

    def routed_failure(self, state: dict[str, Any], work_id: str) -> dict[str, Any] | None:
        """The failed integration verification ``work_id``'s waiting queue entry (AWAITING_DISPOSITION, or DEFERRED
        from there) was routed on, or None: the report's result is read from the sealed report, and from the result
        recorded on the route only where the report cannot be read. ``{"report", "ingestible", "refused", "moved"}``:
        ``ingestible`` while the ingest's own guard (:attr:`ingest_answer`) takes the report now, else ``refused`` is
        the first line of its refusal (a stale snapshot, a changed acceptance, a report that cannot be read, a Lead
        message the report did not account for, ...); ``moved`` once the authoritative head is not the one the
        candidate was built on. Read-only. The guard's lease check reads the entry's disposal text, which resolves
        this again: a nested resolution of the same Ticket answers None."""
        entry = Q.entry_of(state, work_id)[1] if Q.queued(state) else None
        routed = Q.routed_report(entry)
        if routed is None or work_id in self._resolving:
            return None
        try:
            ev: dict[str, Any] | None = self.gates.find_evidence(work_id, routed["report"])
        except AEWError:
            ev = None
        if (ev["result"] if ev is not None else routed["result"]) != "fail":
            return None
        integ = self.units.unit(state, work_id).get("integration") or {}
        self._resolving.add(work_id)
        try:
            answer = (self.ingest_answer(state, work_id, routed["report"]) if self.ingest_answer is not None
                      else {"availability": UNKNOWN, "unanswered": {"message": "the ingest's guard is not wired"}})
        finally:
            self._resolving.discard(work_id)
        refused = None
        if answer["availability"] != AVAILABLE:
            said = ((answer.get("blocking_conditions") or [{}])[0].get("message")
                    or (answer.get("unanswered") or {}).get("message") or answer["availability"])
            refused = str(said).splitlines()[0].rstrip(".")
        return {"report": routed["report"], "ingestible": refused is None, "refused": refused,
                "moved": integ.get("base") != self.k.authoritative_commit()}

    def _require_new_inputs(self, state: dict[str, Any], work_id: str, qid: str | None,
                            entry: dict[str, Any]) -> None:
        """Refuse to requeue an entry its custodian routed on a failed integration verification while nothing the
        failed candidate was built from has changed (ADR-0004, amendment 2026-12-06): the authoritative head it was
        built on, the acceptance it is bound to, and the candidate its report evaluated (:meth:`routed_failure`).
        The next prepare would rebuild the same candidate; its report is ingested instead. A run that was lost, not
        failed, is requeued as before, and so is one whose report can no longer be ingested."""
        failed = self.routed_failure(state, work_id)
        if failed is None or failed["moved"] or not failed["ingestible"]:
            return
        integ = self.units.unit(state, work_id).get("integration") or {}
        raise IllegalTransition(
            f"{work_id}'s integration verification failed (report {failed['report']}) on a candidate built on "
            f"{str(integ.get('base'))[:12]}, and nothing it was built from has changed: a requeue would rebuild the "
            "same candidate. " + Q.disposal(work_id, qid, entry, failed=failed), entry=qid, state=entry["state"],
            report=failed["report"], reason="requeue_unchanged_inputs")

    def integrate_reorder(self, *, token: str, work_id: str, before: str | None,
                          reason: str) -> dict[str, Any]:
        """Move a queue entry ahead of another (or to the front). Order is scheduling, never eligibility: the work
        graph still decides what may integrate (M4 report §2.6)."""
        if not (reason and reason.strip()):
            raise UsageError("reordering needs a reason")
        with self.k.lead_txn(token, "integrate.reorder", reason=reason) as ctx:
            self.queue.sync(ctx.state)
            moved = self.queue.reorder(ctx.state, work_id, before=before)
            ctx.summary = (f"{work_id} queue entry {moved['entry']} moved "
                           f"{'to the front' if before is None else 'ahead of ' + before}: {reason}")
            self.units.before_commit(ctx)
        return {"ok": True, "work_id": work_id, **moved, "revision": ctx.session.committed_revision}

    @staticmethod
    def _queue_brief(state: dict[str, Any], work_id: str) -> dict[str, Any] | None:
        qid, entry = Q.entry_of(state, work_id)
        if qid is None or entry is None:
            return None
        lease = (state.get("queue") or {}).get("lease")
        return {"entry": qid, "state": entry["state"], "seq": entry["seq"],
                "custodian": lease["custodian"] if lease and lease["entry"] == qid else None}

    def _post_integration_ok(self, state: dict[str, Any], work_id: str, unit: dict[str, Any]) -> None:
        policy = self.k.policy("gates")["post_integration"]
        integ = unit["integration"]
        fp = integ["candidate_snapshot"]["relevant_inputs_fingerprint"]
        if not Path(integ["workspace"]).is_dir():
            raise GateUnsatisfied(f"the integration worktree of {work_id} is gone ({integ['workspace']}); run "
                                  "`aew integrate prepare` to build the candidate again", workspace=integ["workspace"])
        now = self.invocations.snapshot_of(integ["workspace"], integ["workspace_id"])["relevant_inputs_fingerprint"]
        if now != fp:
            raise GateUnsatisfied("the integration candidate changed after it was prepared", prepared=fp, current=now)
        if not policy["verification"] and not policy["checks"]:
            self._require_checks_policy(state, work_id)  # checks mode with nothing listed is never "none required"
            return
        if integ.get("status") != "validated":
            raise GateUnsatisfied("post-integration verification has not passed for the integrated snapshot",
                                  status=integ.get("status"))
        self._require_bound_validation(state, work_id, unit)

    def _require_obligations_at_acceptance(self, state: dict[str, Any], work_id: str, unit: dict[str, Any]) -> None:
        """Every effective obligation — including any added after validation — is met at the accepted snapshot."""
        gc = self.gates.accepted_gate_context(state, work_id)
        self.gates.require_gates(gc, gc["obligations"]["gates"], what="publication")
        if gc["open_required_findings"]:
            raise GateUnsatisfied("publication: mandatory review findings are unresolved and not waived",
                                  findings=[f["id"] for f in gc["open_required_findings"]])

    def _publication_blocker(self, state: dict[str, Any], work_id: str, unit: dict[str, Any]) -> GateUnsatisfied | None:
        try:
            self._require_obligations_at_acceptance(state, work_id, unit)
            self._require_bound_validation(state, work_id, unit)
        except GateUnsatisfied as exc:
            return exc
        return None

    def _require_bound_validation(self, state: dict[str, Any], work_id: str, unit: dict[str, Any]) -> None:
        """The recorded post-integration report passed for THIS candidate, under its plan (re-review R1). In checks
        mode (M4-D5) the engine's own check evidence does, bound to the current identity; a verifier's passing report
        is accepted in either mode, since it is never weaker."""
        policy = self.k.policy("gates")["post_integration"]
        if not policy["verification"] and not policy["checks"]:
            self._require_checks_policy(state, work_id)  # checks mode with nothing listed is never "none required"
            return
        integ = unit["integration"]
        if (integ.get("validation") or {}).get("mode") == V.CHECKS:
            # An empty check set never satisfies checks mode; a verifier's pass (the branch below) still does, in
            # either mode (PR #91 re-review, finding 1).
            self._require_checks_policy(state, work_id)
            self._require_checks_validation(state, work_id, unit)
            return
        fp = integ["candidate_snapshot"]["relevant_inputs_fingerprint"]
        evidence = {e["id"]: e for e in E.scan(self.k.aew_root, work_id)[0]}
        ver = evidence.get(integ.get("post_integration_evidence") or "")
        if ver is None or ver["evaluated_snapshot"]["relevant_inputs_fingerprint"] != fp or ver["result"] != "pass":
            raise GateUnsatisfied("post-integration verification is not bound to the integrated snapshot")
        self.gates.require_bound_report(state, unit, ver, scope="integration")
        cited = {cid for c in ver["verification"]["claims"] for cid in c.get("checks", [])}
        definitions = C.current_definitions(self.k.policy("checks"), self.k.policy("guardrails"))
        passed = {evidence[c]["check"]["check_id"] for c in cited
                  if c in evidence and evidence[c]["result"] == "pass"
                  and evidence[c]["evaluated_snapshot"]["relevant_inputs_fingerprint"] == fp
                  and C.proves_current_definition(evidence[c], definitions)}  # independent audit I1
        missing = [c for c in policy["checks"] if c not in passed]
        if missing:
            raise GateUnsatisfied("policy-required post-integration checks are missing, or ran under a check "
                                  "definition that policy/checks.yaml has since changed", missing=missing)

    def _require_checks_policy(self, state: dict[str, Any], work_id: str) -> None:
        """A Ticket whose validation resolves to `checks` with no checks listed is never validated by checks: an empty
        set would pass vacuously, so publication is refused rather than treating no validation as success (PR #91).
        A verifier's passing report is still accepted (``_require_bound_validation``)."""
        if V.obligation(state, work_id, self.k.policy("gates"))["mode"] == V.CHECKS and \
                not self.k.policy("gates")["post_integration"].get("checks"):
            raise GateUnsatisfied("post-integration validation resolves to `checks`, but gates.post_integration.checks "
                                  "lists none: list the checks, or validate with the verifier",
                                  code_reason="VALIDATION_CHECKS_EMPTY")

    def _require_checks_validation(self, state: dict[str, Any], work_id: str, unit: dict[str, Any]) -> None:
        """Checks-mode validation (M4-D5) holds for THIS candidate now: its run committed a pass under the exact current
        identity (candidate, snapshot, check set, obligation binding), and every policy check has a passing engine
        ``check_result`` of that run, under the lease's custodian, for its current definition."""
        integ = unit["integration"]
        validation = integ["validation"]
        ob = V.obligation(state, work_id, self.k.policy("gates"))
        if ob["mode"] != V.CHECKS:
            raise GateUnsatisfied("this Ticket's post-integration validation must now be a verifier's ("
                                  + ("; ".join(ob["sources"]) or "the policy changed")
                                  + "): the checks-mode validation no longer satisfies it", sources=ob["sources"])
        post = self.k.policy("gates")["post_integration"]
        check_set = V.check_set(post, self.k.policy("checks"), self.k.policy("guardrails"))
        fp = integ["candidate_snapshot"]["relevant_inputs_fingerprint"]
        current = {"candidate": integ["candidate"], "snapshot": fp, "check_set": check_set["digest"],
                   "binding": ob["binding"]}
        pinned = validation["identity"]
        if {"candidate": pinned["candidate"], "snapshot": pinned["snapshot"], "check_set": pinned["check_set"],
                "binding": pinned["obligation"]["binding"]} != current:
            raise GateUnsatisfied("the checks-mode validation was for another candidate, check set or obligation: it "
                                  f"must be validated again (recovery: `aew integrate validate {work_id}`)",
                                  validated=pinned, current=current)
        run = integ.get("current_validation_run") or {}
        if run.get("id") != validation["run"] or run.get("state") != "committed" or run.get("result") != "pass":
            raise GateUnsatisfied("the checks-mode validation run did not commit a pass", run=validation["run"])
        evidence = {e["id"]: e for e in E.scan(self.k.aew_root, work_id)[0]}
        definitions = C.current_definitions(self.k.policy("checks"), self.k.policy("guardrails"))
        passed = set()
        for eid in validation["evidence"]:
            ev = evidence.get(eid)
            if (ev is not None and ev["kind"] == "check_result" and ev["result"] == "pass"
                    and ev["producer"].get("kind") == "engine" and ev["producer"].get("validation_run") == run["id"]
                    and ev["producer"]["invocation"] == run["custodian"]
                    and ev["evaluated_snapshot"]["relevant_inputs_fingerprint"] == fp
                    and C.proves_current_definition(ev, definitions)):
                passed.add(ev["check"]["check_id"])
        missing = [c for c in post["checks"] if c not in passed]
        if missing:
            raise GateUnsatisfied("policy-required post-integration checks have no passing engine result of the "
                                  "committed validation run for the current definition", missing=missing)

    def _moved_head(self, ctx: Any, work_id: str, current: str | None) -> dict[str, Any]:
        """The authoritative head moved under a candidate that was not published (M4-D4; the M4 report §2.6 and §2.7).

        Under the queue, the first move is answered by the one automatic rebuild: nothing was published (the ref does
        not contain the candidate), legality is recomputed as a grant would, and the candidate is rebuilt on the new
        head under the same lease, custodian and queue position (no release, no new ``seq`` or ``commit_ready_seq``).
        The Ticket's work product is reused; the integration candidate and its validation are not, so validation reruns
        on the rebuilt candidate. A second move, changed legality, a conflict or a refusal releases the lease to
        AWAITING_DISPOSITION for the Lead. A v1 project has no queue and is stale as before M4-D.

        Returns the outcome: ``rebuilt``, ``disposition`` or ``stale`` (v1)."""
        state = ctx.state
        unit = self.units.unit(state, work_id)
        integ = unit["integration"]
        base, candidate = integ["base"], integ.get("candidate")
        integ["status"] = "stale_candidate"
        ctx.op = "integrate.stale"
        _, entry = Q.entry_of(state, work_id)
        if entry is None:  # v1: no queue; the Lead prepares again, as before M4-D
            ctx.summary = f"{work_id} candidate stale: authoritative ref moved"
            return {"outcome": "stale", "expected": base, "current": current}
        lease = Q.lease_of(state, work_id)
        if lease is None or lease["reconcile"] is not None:
            # A reconcile under a dead custodian (or no lease at all) never rebuilds: nothing was published, so the
            # entry returns to its place, as D3 reconciles a dead custodian.
            self.queue.release(state, work_id, to="QUEUED", result="stale_candidate")
            ctx.summary = f"{work_id} candidate stale: authoritative ref moved (lease reconciled)"
            return {"outcome": "stale", "expected": base, "current": current}

        def dispose(why: str, **detail: Any) -> dict[str, Any]:
            self.queue.release(state, work_id, to="AWAITING_DISPOSITION", result=why,
                               detail={"expected": base, "current": current, **detail})
            ctx.summary = f"{work_id} candidate stale ({why}): its queue entry waits for the Lead"
            return {"outcome": "disposition", "why": why, "expected": base, "current": current, **detail}

        if current is None or (candidate and git.is_ancestor(candidate, current, cwd=self.k.repo_root)):
            # Not provably unpublished: the ref is gone, or it already holds the candidate (published outside AEW).
            return dispose("not_provably_unpublished")
        if entry["rebuilds_used"] >= 1:
            return dispose("head_moved_again")
        decision = self.dispatch.decide(state, "integrate.prepare", work_id)
        if not decision.allowed:
            return dispose("legality_changed", blocking=[b.message for b in decision.blocking])
        ctx.dispatch_decisions.append(decision)
        entry["rebuilds_used"] += 1
        # The rebuild keeps its custodian, so Dispatch.finalize (which records a decision on what it creates) has
        # nowhere to put this one: it is retained here, on the attempt and on the rebuilt candidate, set once and
        # never overwritten, while the custodian keeps the grant's (ADR-0004: the fresh decision is recorded).
        admission = {**decision.provenance(), "dependency_digests": dict(decision.dependency_digests),
                     "rebuild": True, "moved_from": base, "head": current}
        entry["attempts"][-1]["rebuild_admission"] = admission
        _, conflict, refused = self._build_candidate(
            ctx, work_id, retire_why="the authoritative head moved; rebuilt once under the same lease (M4-D4)",
            admission=admission)
        if conflict is not None:
            return {"outcome": "disposition", "why": "conflict", "expected": base, "current": current, **conflict}
        if refused is not None:
            return {"outcome": "disposition", "why": "refused", "expected": base, "current": current,
                    "code": refused.code, "refusal": refused.message}
        ctx.op = "integrate.rebuild"
        ctx.summary = (f"{work_id} candidate rebuilt on the moved head {current[:12]} under the same lease (the one "
                       "automatic rebuild)")
        return {"outcome": "rebuilt", "expected": base, "current": current}

    def _moved_head_result(self, ctx: Any, work_id: str, moved: dict[str, Any]) -> dict[str, Any]:
        """What ``publish`` answers after :meth:`_moved_head` committed: the rebuilt candidate, or StaleCandidate."""
        unit = self.units.unit(ctx.state, work_id)
        self._prune_retired_candidates(unit)
        queue = self._queue_brief(ctx.state, work_id)
        revision = ctx.session.committed_revision
        if moved["outcome"] == "rebuilt":
            return {"ok": False, "work_id": work_id, "rebuilt": True, "integration": unit["integration"],
                    "queue": queue, "revision": revision,
                    "next": "the authoritative head moved, so the candidate was rebuilt on it under the same lease "
                            "(the one automatic rebuild): " + (
                                "the lease's custodian validates it, and its entry returns to VALIDATED for you to "
                                "publish (M4-E E6a)" if V.obligation(
                                    ctx.state, work_id, self.k.policy("gates"))["mode"] == V.CHECKS
                                else "rerun post-integration verification on it, then publish")}
        names, detail = _moved_head_diagnostic(self.k.repo_root, moved)
        detail.update((k, v) for k, v in moved.items() if k != "outcome")
        if moved["outcome"] == "stale":
            raise StaleCandidate(f"{names} The authoritative ref moved since the candidate was built. Rebuild and "
                                 "revalidate.", revision=revision, **detail)
        reasons = {"head_moved_again": "the authoritative head moved again after the one automatic rebuild",
                   "legality_changed": "the integration is no longer legal on the moved head",
                   "conflict": "the rebuild on the moved head conflicts",
                   "refused": "the rebuilt candidate was refused at admission",
                   "not_provably_unpublished": "the ref no longer proves the candidate unpublished"}
        raise StaleCandidate(f"{names} {reasons[moved['why']].capitalize()}: the queue entry waits for the Lead's "
                             "disposition (`aew integrate requeue` to try again, or return the Ticket to RUNNING)",
                             queue=queue, revision=revision, **detail)

    # ---- `integrate.publish`'s guard as a query (M4-E E4b; aew.engine.guards)

    SUPERSEDED, MOVED_HEAD, PUBLISH = "superseded", "moved_head", "publish"

    def publish_query(self, state: dict[str, Any], work_id: str, args: dict[str, Any]) -> Any:
        """``integrate.publish`` now: the Ticket is COMMIT_READY with a prepared or validated candidate; with the queue
        in line (on a deep copy: nothing is released, reconciled or ended by asking), its entry holds a live lease;
        the candidate is bound to the current acceptance; the authoritative head is the candidate's base; every
        obligation is met at the accepted snapshot; post-integration validation passed for this candidate; and the
        authoritative worktree holds the base on the paths the candidate changes. It records ``found["outcome"]``:
        ``publish``, or, for the two refusals the publish answers by committing a disposition first,
        ``superseded`` (it retires the candidate and requeues the entry, then raises this blocker's error) and
        ``moved_head`` (it rebuilds the candidate once under the same lease, or leaves the entry for disposition, and
        publishes nothing). Those two blockers carry ``disposition`` (``requeue``, ``rebuild``): BLOCKED, and what the
        call commits instead (``aew.engine.guards``; PR #171 review, finding 1). An authoritative worktree with local
        changes is an integrity failure, as it always was (UNKNOWN to a query, raised by the publish)."""
        found = args.setdefault("found", {})

        def check() -> None:
            unit = self.units.unit(state, work_id)
            integ = unit.get("integration") or {}
            if integ.get("status") == "publishing":  # E137: a publish recorded its intent and did not finish
                raise IllegalTransition(_publish_unfinished(work_id), reason=PUBLISH_UNFINISHED,
                                        candidate=integ.get("candidate"))
            if unit["state"] != "COMMIT_READY" or integ.get("status") not in {"prepared", "validated"}:
                raise IllegalTransition(f"{work_id} has no validated integration candidate to publish",
                                        state=unit["state"], integration=integ.get("status"))
            if "candidate" in args:
                approval.compare("integrate.publishing", work_id, args["candidate"], integ.get("candidate"),
                                 next_step="Read its projection and decide on the current one.",
                                 reason="candidate_mismatch", named=args["candidate"])
            scratch = copy.deepcopy(state)
            self.queue.sync(scratch)
            # A VALIDATED entry is published under a fresh lease, granted in the publish's own first commit (M4-E
            # E6a): asked here as that grant would decide it.
            self.queue.regrant_view(scratch, work_id)
            self.queue.require_live_lease(scratch, work_id, "publishing")
            superseded = self.gates.binding_problem(unit)
            current = self.k.authoritative_commit()
            found["current"] = current
            if superseded:
                found["outcome"] = self.SUPERSEDED
                raise StaleCandidate("the integration candidate was built from an earlier COMMIT_READY or plan; run "
                                     "`aew integrate prepare` again",
                                     reason="candidate built from an earlier COMMIT_READY or plan", **superseded,
                                     disposition="requeue")
            if current != integ["base"]:
                found["outcome"] = self.MOVED_HEAD
                raise StaleCandidate("the authoritative ref moved since the candidate was built: publishing now "
                                     "publishes nothing; it rebuilds the candidate on the new head once under the same "
                                     "lease, or leaves the entry for the Lead's disposition",
                                     expected=integ["base"], current=current, disposition="rebuild")
            synced = scratch["work"][work_id]
            self._require_obligations_at_acceptance(scratch, work_id, synced)
            self._post_integration_ok(scratch, work_id, synced)
            if I.authoritative_worktree_applies(self.k.repo_root, self.k.authoritative_branch):
                I.precheck_sync(self.k.repo_root, integ["base"], integ["changed_paths"])
            found["outcome"] = self.PUBLISH

        return guard_checked(check)

    def integrate_publish(self, *, token: str, work_id: str,
                          candidate: str | None = None) -> dict[str, Any]:
        """Publish the candidate the Lead named. A missing or changed candidate commits nothing."""
        # Phase 1: record intent (publishing H -> M) after re-validating everything: the guard's query first (M4-E
        # E4b), whose refusal is raised unchanged, except the two it answers with a committed disposition.
        stale = None
        moved: dict[str, Any] | None = None
        with self.k.lead_txn(token, "integrate.publishing") as ctx:
            # A VALIDATED entry first gets its fresh lease, in this same commit (M4-E E6a; plan v3 §2.3): the
            # `integrate.prepare` decision recomputed and recorded for the custodian it admits. A refusal below rolls
            # the grant back with everything else.
            self.queue.regrant(ctx, work_id, lambda state, entrypoint, wid, **kw: self.dispatch.decide_in(
                ctx, entrypoint, wid, **kw))
            args: dict[str, Any] = {"candidate": candidate}
            refused = self.publish_query(ctx.state, work_id, args)
            outcome = (args.get("found") or {}).get("outcome")
            if refused is not None and outcome not in (self.SUPERSEDED, self.MOVED_HEAD):
                require(refused)
            unit = ctx.state["work"][work_id]
            integ = unit["integration"]
            self.queue.sync(ctx.state)
            # The query's outcome alone decides the branch (PR #171 review, finding 7): no fall-through publishes.
            if outcome == self.SUPERSEDED:
                superseded = self.gates.binding_problem(unit) or {}
                self._retire_integration(ctx.state, unit, "bound to an earlier COMMIT_READY or plan")
                self.queue.release(ctx.state, work_id, to="QUEUED", result="superseded")
                stale = {"reason": "candidate built from an earlier COMMIT_READY or plan", **superseded,
                         "disposition": "requeue"}
                ctx.op = "integrate.superseded"
                ctx.summary = f"{work_id} candidate superseded (bound to an earlier COMMIT_READY)"
            elif outcome == self.MOVED_HEAD:
                moved = self._moved_head(ctx, work_id, args["found"]["current"])
            elif outcome == self.PUBLISH:
                # The operator's decision (the ruling of 2026-11-26): a Lead session's publish needs their confirmation
                # of exactly this candidate, given at the operator endpoint, and uses it up.
                confirmed = OD.consume(self.k, ctx, OD.PUBLISH, work_id, integ["candidate"])
                integ["status"] = "publishing"
                integ["publishing_at"] = utc_now()
                ctx.summary = f"{work_id} publishing {integ['candidate'][:12]} over {integ['base'][:12]}"
                if confirmed:
                    ctx.summary += f", confirmed by the operator ({confirmed})"
                if candidate is not None:
                    ctx.summary += f" ({work_id}@record:{candidate})"
            else:
                raise IntegrityError(f"engine defect: the publish query of {work_id} answered no outcome",
                                     outcome=outcome)
        if moved is not None:
            return self._moved_head_result(ctx, work_id, moved)
        if stale:
            raise StaleCandidate("the integration candidate was built from an earlier COMMIT_READY or plan; run "
                                 "`aew integrate prepare` again", **stale)
        faults.hit("integrate.after_publishing_record")
        # Final publication is a separate guarded commit, not a step in the stage journal.
        from aew.engine.stage_intents import unarmed

        with unarmed():
            return self._finish_publish(token, work_id)

    def _finish_publish(self, token: str, work_id: str, *,
                        reconciling: bool = False) -> dict[str, Any]:
        """CAS, worktree sync and DONE as ONE Lead transaction (review 2026-09-26 M1).

        Authority, the publish intent, its pinned inputs and the manifest pin are verified under the
        control-state lock *before* any ref or worktree side effect, and the lock is held until DONE
        commits. A rejected call therefore never moves the ref, and no other writer can interleave
        between publication and completion. A crash at any fault point leaves ``publishing`` for
        ``integrate reconcile``; a refused sync aborts the transaction, so nothing is overwritten.
        """
        stale: StaleCandidate | None = None
        moved: dict[str, Any] | None = None
        withdrawn: GateUnsatisfied | None = None
        sync: dict[str, Any] = {}  # set on the path that completes; the others raise below
        remove_ticket_workspace = False
        with self.k.lead_txn(token, "integrate.publish") as ctx:
            unit = self.units.unit(ctx.state, work_id)
            integ = unit.get("integration") or {}
            if integ.get("status") != "publishing":
                raise IllegalTransition(f"{work_id} is not publishing (integration {integ.get('status')})")
            self.queue.sync(ctx.state)
            lease = self._publishing_lease(ctx.state, work_id, reconciling)
            ref, base, candidate = self._ref(), integ["base"], integ["candidate"]
            applies = I.authoritative_worktree_applies(self.k.repo_root, self.k.authoritative_branch)
            current = git.rev_parse(ref, cwd=self.k.repo_root)
            cas = "already_published"
            mismatch = self.gates.binding_problem(unit)
            if mismatch and current != base:
                raise IntegrityError("CONTRADICTION: the published candidate is not bound to the Ticket's current "
                                     "COMMIT_READY acceptance; operator inspection required", ref=ref, **mismatch)
            if mismatch:
                self._retire_integration(ctx.state, unit,
                                         "bound to an earlier COMMIT_READY or plan (found at finalization)")
                stale = StaleCandidate("the integration candidate was built from an earlier COMMIT_READY or plan; "
                                       "run `aew integrate prepare` again", **mismatch)
            elif current == base:
                withdrawn = self._publication_blocker(ctx.state, work_id, unit)
                if withdrawn:
                    # Nothing was published (the ref is still H): withdraw the intent so the Lead can act on
                    # the unmet obligation instead of being held in `publishing`.
                    integ["status"] = "validated"
                    integ.pop("publishing_at", None)
                    ctx.op = "integrate.withdrawn"
                    ctx.summary = f"{work_id} publish withdrawn: {withdrawn.message}"
                else:
                    if applies:
                        I.precheck_sync(self.k.repo_root, base, integ["changed_paths"])
                    try:
                        I.cas_publish(self.k.repo_root, ref, candidate, base, f"aew: integrate {work_id}")
                        cas = "published"
                    except StaleCandidate:  # the ref moved between the check and the CAS: nothing was published
                        moved = self._moved_head(ctx, work_id, git.rev_parse(ref, cwd=self.k.repo_root))
            elif current is None or not git.is_ancestor(candidate, current, cwd=self.k.repo_root):
                moved = self._moved_head(ctx, work_id, current)
            if stale:  # the binding mismatch: superseded, the entry keeps its place (D3)
                self.queue.release(ctx.state, work_id, to="QUEUED", result="superseded")
                ctx.op = "integrate.stale"
                ctx.summary = f"{work_id} candidate superseded (found at finalization)"
            elif withdrawn or moved is not None:
                pass
            else:
                faults.hit("integrate.after_cas")
                sync = {"status": "not_applicable (authoritative branch not checked out here)"}
                if applies:
                    # AEW-INV-ISO-004: syncing into the shared checkout is serialized by a lock held for this bounded
                    # step only, in the lease custodian's name. It grants nothing (M4-B6).
                    with self.queue.checkout_sync_lock(ctx.state, lease=lease, work_id=work_id):
                        try:
                            sync = I.sync_worktree(self.k.repo_root, base, candidate, integ["changed_paths"],
                                                   head=current if cas == "already_published" else None,
                                                   on_first=lambda: faults.hit("integrate.mid_sync"))
                        except IntegrityError as exc:
                            raise IntegrityError(exc.message, published=candidate, ref=ref, **exc.details) from None
                    sync["status"] = "synced"
                faults.hit("integrate.before_done")
                transitions.check(unit["state"], "DONE", "integrate.publish")
                integ.update(status="integrated", commit=candidate, integrated_at=utc_now(), cas=cas,
                             worktree_sync=sync)
                # A checks run still marked running (one interrupted before the Lead validated through the verifier)
                # ends with the publication, never archived as running (PR #91 re-review R1).
                _end_running_validation(integ, f"{work_id} was published while the run was marked running")
                completion = self._completion_record(ctx.state, work_id, unit)
                ctx.session.write(f"work/{work_id}/completion.md", completion)
                ctx.refs.append(f"work/{work_id}/completion.md")
                unit["completion_record"] = f"work/{work_id}/completion.md"
                self.units.set_state(unit, "DONE",
                                     f"integrated as {candidate[:12]}; post-integration verification passed",
                                state=ctx.state)
                remove_ticket_workspace = self._settle_ticket_workspace(unit, integ["ticket_commit"])
                ctx.summary = f"{work_id} DONE: integrated {candidate[:12]} into {self.k.authoritative_branch}"
                self.units.before_commit(ctx)
        if moved is not None:
            return self._moved_head_result(ctx, work_id, moved)
        if stale:
            raise stale
        if withdrawn:
            raise withdrawn
        worktrees.remove(self.k.repo_root, integ["workspace"])
        self._prune_retired_candidates(unit)
        if remove_ticket_workspace:
            worktrees.remove(self.k.repo_root, unit["workspace"]["path"])
        return {"ok": True, "work_id": work_id, "state": "DONE", "integrated_commit": candidate, "cas": cas,
                "worktree_sync": sync, "revision": ctx.session.committed_revision,
                "coverage": CV.load(self.k.aew_root, integ.get("coverage") or CV.legacy())}

    def _settle_ticket_workspace(self, unit: dict[str, Any], ticket_commit: str) -> bool:
        """At DONE: the Ticket workspace is removable only if it holds exactly the integrated commit.

        ``worktrees.inspect`` compares HEAD with both the working content (index flags neutralized, never
        ``git status``) and the index as staged; if either differs, or cannot be verified, the workspace is
        retained and reported as a contradiction. Integration cleanup never deletes newer engineering
        output — working, flag-hidden or staged-only (review B1, re-review, foundation review).
        """
        ws = unit.get("workspace")
        if not ws:
            return False
        found = worktrees.inspect(ws["path"], ws.get("base_commit"), **self.k.check_cache_inputs())
        if not found.get("exists"):
            ws["status"] = "integrated"
            return False
        if found["head"] == ticket_commit and found["dirty"] is False:
            ws["status"] = "integrated"
            return True
        ws["status"] = ("retained (content could not be verified)" if found["dirty"] is None
                        else "retained (differs from integrated commit)")
        ws["retained"] = {"head": found["head"], "dirty": found["dirty"], "staged": found.get("staged"),
                          "integrated_ticket_commit": ticket_commit,
                          **({"reason": found["dirty_unknown"]} if found.get("dirty_unknown") else {})}
        return False

    def _completion_record(self, state: dict[str, Any], work_id: str, unit: dict[str, Any]) -> str:
        integ = unit["integration"]
        coverage = CV.load(self.k.aew_root, integ.get("coverage") or CV.legacy())
        plan = unit.get("plan") or {}
        meta = {
            "schema": "aew/completion/v1",
            "coverage": coverage,
            "work_unit": work_id,
            "at": utc_now(),
            "plan": {"revision": plan.get("accepted"), "sha256": plan.get("sha256")},
            "base_commit": integ["base"],
            "ticket_commit": integ["ticket_commit"],
            "integrated_commit": integ["candidate"],
            "gated_snapshot": (unit.get("commit_ready_snapshot") or {}).get("relevant_inputs_fingerprint"),
            "integrated_snapshot": integ["candidate_snapshot"]["relevant_inputs_fingerprint"],
            "post_integration_evidence": integ.get("post_integration_evidence"),
            "evidence": [{"id": e["id"], "kind": e["kind"], "result": e["result"], "sha256": e["sha256"]}
                         for e in unit.get("evidence", [])],
            "classifications": unit.get("classifications", []),
            "waivers": unit.get("waivers", []),
        }
        body = (f"# Completion — {work_id}: {unit['title']}\n\n"
                f"Accepted by the Lead under the applicable gates and integrated into "
                f"`{self.k.authoritative_branch}`.\n"
                "The recorded validation scope and limitations follow; a workflow acceptance is not wider evidence.\n\n"
                + "\n".join([*coverage["summary"]["lines"], coverage["summary"]["headline"]]) + "\n")
        return render_frontmatter(meta, body)

    def _publishing_lease(self, state: dict[str, Any], work_id: str, reconciling: bool) -> dict[str, Any] | None:
        """The lease a publish in progress runs under. Reconciling an interrupted publish needs no live custodian
        (that is what it reconciles), and a publish begun before the queue existed has no lease at all."""
        lease = Q.lease_of(state, work_id)
        if reconciling or not Q.queued(state):
            return lease
        if lease is None:
            raise LeaseNotHeld(f"publishing {work_id} needs its integration lease")
        if lease["reconcile"] is not None:
            raise LeaseReconcileRequired(
                f"{work_id}'s integration lease lost its custodian ({lease['reconcile']['reason']}): run `aew "
                f"integrate reconcile {work_id}`", entry=lease["entry"])
        return lease

    def integrate_reconcile(self, *, token: str, work_id: str) -> dict[str, Any]:
        """Resume an interrupted publish by inspecting git: CAS pending, already done, or stale. A lease whose
        custodian died, with no publish in progress, is reconciled instead: nothing was published, so its open
        candidate is retired and the entry returns to the queue in its place (M4-D: never a timeout)."""
        state = self.k.store.current()
        unit = state["work"].get(work_id) or {}
        lease = Q.lease_of(state, work_id)
        if (unit.get("integration") or {}).get("status") == "publishing" or not (lease and lease["reconcile"]):
            return self._finish_publish(token, work_id, reconciling=True)
        with self.k.lead_txn(token, "integrate.reconcile") as ctx:
            unit = self.units.unit(ctx.state, work_id)
            lease = Q.lease_of(ctx.state, work_id)
            if lease is None or lease["reconcile"] is None or \
                    (unit.get("integration") or {}).get("status") == "publishing":
                raise IllegalTransition(f"{work_id}'s integration changed while reconciling; run it again")
            why = lease["reconcile"]["reason"]
            if (unit.get("integration") or {}).get("status") in OPEN_INTEGRATION:
                self._retire_integration(ctx.state, unit, f"its lease's custodian died ({why})")
            self.queue.release(ctx.state, work_id, to="QUEUED", result=f"reconciled: {why}")
            ctx.summary = f"{work_id} integration lease reconciled ({why}); the entry keeps its place in the queue"
            self.units.before_commit(ctx)
        self._prune_retired_candidates(unit)
        return {"ok": True, "work_id": work_id, "reconciled": "lease", "reason": why,
                "queue": self._queue_brief(ctx.state, work_id), "revision": ctx.session.committed_revision}
