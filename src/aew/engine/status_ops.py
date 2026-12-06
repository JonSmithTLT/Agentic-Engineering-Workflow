"""Read-only projections: ``aew status`` (WC §8.3, KC §18)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from aew.engine import ref_review as R
from aew.util import sha256_file

if TYPE_CHECKING:
    from aew.engine.base import Kernel


class StatusViews:
    """Contradictions and the text rendering of `aew status`."""

    def __init__(self, k: Kernel) -> None:
        self.k = k

    def contradictions(self, state: dict[str, Any], manifest: dict[str, Any] | None = None, *,
                       housekeeping: bool = True, pinned_failures: list[str] | None = None) -> list[str]:
        """Detected inconsistencies the Lead must resolve rather than silently pick a side (KC §15.1). A lock-free
        reader passes the manifest it read with ``state``, so the check never takes the control lock. Without
        ``housekeeping``, the lines that report the engine's own retried cleanup (a retired observation's worktree
        still on disk, pruned by a later operation) are left out: they heal themselves, so they are never recorded as
        anomalies (M4-E E5b; PR 182 review, m1). A caller supplying ``pinned_failures`` has already checked the
        files in its own read. It evaluates those findings and contradictions within control state."""
        found = (list(pinned_failures) if pinned_failures is not None
                 else self._file_contradictions(state, manifest, housekeeping))
        for inv_id, inv in sorted(state["invocations"].items()):
            if inv["status"] == "active" and state["lead"]["status"] == "vacant":
                found.append(f"{inv_id}: active invocation but no Lead holds authority")
            obs = inv.get("observation") or {}
            if pinned_failures is None and housekeeping and obs and obs.get("status") != "active" \
                    and Path(obs["path"]).exists():
                found.append(f"{inv_id}: retired observation worktree still on disk at {obs['path']} (it is pruned by "
                             "the next non-mutating operation)")
        found.extend(self._hierarchy_contradictions(state))
        return found

    def _file_contradictions(self, state: dict[str, Any], manifest: dict[str, Any] | None,
                             housekeeping: bool) -> list[str]:
        found: list[str] = []
        if not self.k.manifest_pin_ok(state):
            found.append("project.yaml does not match its pinned hash (modified outside AEW)")
        found += [f"policy file {rel} does not match its pinned hash (modified outside AEW)"
                  for rel in self.k.policy_pin_drift(state, manifest) or []]
        for wid, unit in sorted(state["work"].items()):
            record = self.k.aew_root / unit["record"]
            if sha256_file(record) != unit["record_sha256"]:
                found.append(f"{wid}: record {unit['record']} was modified or removed outside AEW")
            plan = unit.get("plan") or {}
            if plan.get("accepted"):
                if sha256_file(self.k.aew_root / plan["path"]) != plan["sha256"]:
                    found.append(f"{wid}: accepted plan v{plan['accepted']} was modified outside AEW")
            ws = unit.get("workspace")
            if ws and unit["state"] not in {"DONE", "CANCELLED"} and ws.get("status") == "active":
                if not Path(ws["path"]).exists():
                    found.append(f"{wid}: workspace {ws['id']} is missing at {ws['path']}")
            if ws and str(ws.get("status", "")).startswith("retained") and Path(ws["path"]).exists():
                found.append(f"{wid}: workspace {ws['id']} was retained after integration because it holds changes "
                             f"that are not in the integrated commit ({ws['path']}); inspect them, then carry them "
                             "into a new Ticket or discard them")
        for r in state.get("retained_workspaces", []):  # of archived Tickets (R7): reported until resolved
            if Path(r["path"]).exists():
                found.append(f"{r['work_id']}: workspace {r['id']} was retained after integration because it holds "
                             f"changes that are not in the integrated commit ({r['path']}); inspect them, then carry "
                             "them into a new Ticket or discard them")
        for o in state.get("retired_observations", []) if housekeeping else []:  # archived invocations': until removed
            if Path(o["path"]).exists():
                found.append(f"{o['invocation']}: retired observation worktree still on disk at {o['path']} (its "
                             "removal is retried at every Lead commit)")
        return found

    @staticmethod
    def _hierarchy_contradictions(state: dict[str, Any]) -> list[str]:
        from aew.engine import hierarchy as H

        found = []
        for wid, unit in sorted(state["work"].items()):
            if unit["kind"] != "ticket" and unit["state"] != "OPEN":
                derived = H.derive_parent(state, wid)["state"]
                if derived != unit["state"]:
                    found.append(f"{wid}: stored state {unit['state']} disagrees with its derivation {derived}")
        return found

    def notifier(self) -> dict[str, Any] | None:
        """The operator notifier's deliveries as the endpoint's watcher last summarized them (M4-E E7a; operator
        decision 1): counts, the last failure, what was dropped, and ``attention`` while the latest delivery failed.
        ``None`` when no endpoint has watched this project. Display only: a delivery failure has no workflow effect."""
        from aew.harness import notify

        return notify.summary(self.k.aew_root)

    def render_status(self, report: dict[str, Any]) -> str:
        if "work_unit" in report:
            unit = report["work_unit"]
            summary = (report.get("coverage") or {}).get("summary") or {}
            line = R.moved_line(report.get("ref_review"))
            moved = [f"ref_review: {line}"] if line else []
            return "\n".join([*(f"{k}: {v}" for k, v in unit.items() if k != "coverage"), *moved,
                              *summary.get("lines", []), *([summary["headline"]] if summary else [])])
        lead = report["lead"]
        lines = [
            f"Project: {report['project']['name']} ({report['project']['id']})",
            f"Control revision: {report['revision']}",
            f"Lead authority: {lead['status']} (generation {lead['generation']}"
            + (f", {lead['session_label']}" if lead.get("session_label") else "") + ")",
            "",
            *report["work_graph"],
        ]
        for wid, coverage in (report.get("validation_coverage") or {}).items():
            summary = coverage["summary"]
            lines += ["", f"{wid}: {summary['headline']}", *summary["lines"]]
        steering = report.get("steering")
        if steering:  # M4-E E2: the effective mode, a raise pending at the endpoint, and the endpoint's label
            endpoint = steering.get("operator_endpoint") or {}
            lines += ["", f"Steering: effective {steering['effective'] or 'none'} (policy default "
                          f"{steering['default'] or 'none'}; {steering['source']}"
                          + (f", {steering['record']}" if steering.get("record") else "") + ")"]
            if steering.get("pending_raise"):
                lines.append(f"  {steering['pending_raise']}")
            lines += [f"  request {r['id']}: {r['kind']} {r.get('mode') or r.get('action_ref')} ({r['rationale']})"
                      for r in steering.get("requests") or []]
            loop = steering.get("loop")
            if loop:  # M4-E E7b: the steering loop's state, and why it stopped
                stop = loop.get("stop") or {}
                lines.append(f"  steering loop: {loop.get('status')} ({loop.get('mode')}, {loop.get('actions')} "
                             "auto-run action(s) this activation)"
                             + (f"; stopped: {stop.get('code')}: {stop.get('message')}" if stop.get("code") else ""))
            lines.append(f"  operator endpoint: running (pid {endpoint.get('pid')}, guarantee "
                         f"{endpoint.get('guarantee')}; its process is alive, and `aew doctor` checks it answers)"
                         if endpoint.get("running") else
                         "  operator endpoint: not running (`aew operator serve --dev`)")
            problems = steering.get("run_problems")
            if problems is not None:  # what Run lacks, before and under Run, each with its fix
                in_force = " (Run is in force, and cannot act)" if steering["effective"] == "run" else ""
                lines += ["  Run: ready"] if not problems else [f"  Run: not ready{in_force}:",
                                                                *(f"    - {p}" for p in problems)]
        if "relay" in report:
            from aew.harness import relay_status

            lines += ["", *relay_status.render(report["relay"])]
        notifier = report.get("notifier")
        if notifier:  # M4-E E7a: delivery failures are visible here and in the dashboard's attention, and move nothing
            dropped = ", ".join(f"{n} {why}" for why, n in sorted(notifier["dropped"].items()))
            lines += ["", f"Notifier: {notifier['delivered']} delivered, {notifier['failed']} failed"
                          + (f"; dropped: {dropped}" if dropped else "")]
            last = notifier.get("last_failure") or {}
            failing = notifier.get("pass_error")
            if failing:
                lines.append(f"  ! the notifier's watcher cannot read {', '.join(failing['sources'])} "
                             f"({notifier['consecutive_pass_failures']} pass(es) in a row, last at {failing['at']}: "
                             f"{failing['error']}); its other sources still deliver")
            if notifier.get("consecutive_failures"):
                lines.append(f"  ! the latest delivery failed ({last.get('event')} at {last.get('at')}: "
                             f"{last.get('reason')}{'; ' + last['detail'] if last.get('detail') else ''}); check the "
                             "execution policy's `notify.command` and `.aew/local/notify/deliveries.jsonl`")
        wakes = report.get("lead_wakes")
        if wakes:  # steering design §1: a wake that never lands is visible
            from aew.harness import wake_queue

            lines += ["", *wake_queue.render(wakes)]
        usage = report.get("usage")
        if usage:  # F25 R9: one line for the hot state, rendered with the summary; `aew usage show` has the rest
            lines += ["", usage["line"]]
            if usage.get("pricing_problem"):
                lines.append(f"  ! the price table cannot be used ({usage['pricing_problem']}); see `aew doctor`")
        if report.get("attention"):  # A-44 S1: the attention module's items, as the dashboard's overview lists them
            from aew.engine import attention

            lines += ["", *attention.render(report["attention"])]
        if report.get("hierarchy"):
            lines += ["", "Hierarchy", *(f"  {h}" for h in report["hierarchy"])]
        if report["next_actions"]:
            lines += ["", "Next actions", *(f"  {a}" for a in report["next_actions"])]
        if report["contradictions"]:
            lines += ["", "CONTRADICTIONS (resolve before proceeding)", *(f"  ! {c}" for c in report["contradictions"])]
        return "\n".join(lines)
