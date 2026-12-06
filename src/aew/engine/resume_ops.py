"""Lead reconstruction (`aew resume`), deterministic next actions, and checkpoints (WC §15.5; KC §15.1, §12.4).

A new Lead session rebuilds its context *only* from durable artifacts, in the
Knowledge Contract §15.1 order, and is shown the contradictions it must resolve
instead of silently choosing one artifact over another. Resume is read-only: it
never assumes authority; transfer requires a handoff or an operator-authorized
takeover.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any, NamedTuple

from aew import SPEC_SET
from aew.engine import approval, gate_ops, reports
from aew.engine import coverage as CV
from aew.engine import gates as G
from aew.engine import hierarchy as H
from aew.engine import priority as PRIORITY
from aew.engine import ref_review as R
from aew.engine import scope_ops as SC
from aew.engine import transitions as T
from aew.engine import validation_ops as VO
from aew.engine.dependencies import dependency_blockers
from aew.engine.nonmutating_ops import is_nm_ticket
from aew.engine.queue_ops import unfinished_publish
from aew.engine.seams import MUTATING, NEXT_ACTIONS, NON_MUTATING, PARENT, KindRegistration
from aew.errors import AEWError, IntegrityError
from aew.harness import contract as K
from aew.harness.contract import HELD_SEAT, MANIFEST_ADOPT
from aew.knowledge import evidence as E
from aew.knowledge.manifest import MANIFEST
from aew.knowledge.render import finished_summary, work_graph_lines
from aew.policy import validation as V
from aew.util import parse_frontmatter

if TYPE_CHECKING:
    from aew.engine.base import Kernel
    from aew.engine.ports import (
        CoordinationPort,
        GatesPort,
        HarnessPort,
        HierarchyPort,
        HistoryCommandsPort,
        InputsPort,
        LeadPort,
        RolesPort,
        StatusViewsPort,
        WorkUnitsPort,
    )
    from aew.engine.seams import KindRegistry

RESUME_ORDER = [
    "project_manifest", "control_state", "active_work", "accepted_plans", "latest_handoff",
    "open_review_findings", "verification_failures", "authority_and_guardrails", "derived_knowledge",
    "next_actions",
]
# A pending handoff's next step, in words: its whole command would carry the offer secret, which goes on no command line
# a hint prints, and a bare command in a next action is offered to be run as given (D2's O-CMD; E140's flip).
HANDOFF_ACCEPT = "the successor accepts it with the offer secret the outgoing Lead gave it (`lead handoff accept`)"
# The ways onto a vacant seat: one text, for `aew status` and `aew resume` both (review of #329, F3).
VACANT_SEAT = (f"`aew opencode --acquire` takes it for a Lead session, with no credential shown, or `aew lead acquire "
               f"` shows one for Lead commands at your own terminal. {HELD_SEAT}")


def _scope_added(unit: dict[str, Any]) -> dict[str, Any]:
    """The test paths the Lead added to a live Ticket's scope on the record, listed, not counted (register E126): absent
    when there are none, so the usual Ticket's entry stays as small as it was."""
    listed = SC.added_listing(unit)
    return {"scope_added": listed} if listed else {}


def _priority(unit: dict[str, Any]) -> dict[str, Any]:
    """A Ticket's priority in the status report when it isn't the default (register E227), with the age of a `low` one
    that has not started: absent means normal, so every status read stays as small as it was for the usual Ticket,
    and a finished Ticket's entry never grows with history (E231's one pool)."""
    if unit.get("kind") != "ticket":
        return {}
    found = PRIORITY.of(unit)
    if found["level"] == PRIORITY.DEFAULT:
        return {}
    waited = PRIORITY.waiting_age(unit, dt.datetime.now(dt.UTC))
    if waited is not None:
        found["age"] = waited
    return {"priority": found}


def _bound_command(command: str, digest: str | None) -> str:
    return f"{command} --approval-digest {digest}" if digest else command


class WorkerNeeded(NamedTuple):
    """A fresh worker a Ticket waits on (``Resume.worker_needed``): its role, its scope, and the whole command that
    dispatches and launches it."""

    role: str
    scope: str
    command: str


# The role whose report a pending state waits on, and that report's evidence kind.
_REPORT_OF = {"REVIEW_PENDING": ("reviewer", "review"), "VERIFY_PENDING": ("verifier", "verification")}


class Resume:
    """`aew resume`, `aew status`, deterministic next actions and checkpoints."""

    def __init__(self, k: Kernel, *, units: WorkUnitsPort, roles: RolesPort, inputs: InputsPort, gates: GatesPort,
                 hierarchy: HierarchyPort, lead: LeadPort, views: StatusViewsPort, harness: HarnessPort,
                 history: HistoryCommandsPort, kinds: KindRegistry, coordination: CoordinationPort) -> None:
        self.k = k
        self.units = units
        self.roles = roles
        self.inputs = inputs
        self.gates = gates
        self.hierarchy = hierarchy
        self.lead = lead
        self.views = views
        self.harness = harness
        self.history = history
        self.kinds = kinds
        self.coordination = coordination

    def kind_registrations(self) -> list[KindRegistration]:
        return [KindRegistration(NEXT_ACTIONS, MUTATING, self._ticket_next_actions),
                KindRegistration(NEXT_ACTIONS, NON_MUTATING, self._nm_ticket_next_actions),
                KindRegistration(NEXT_ACTIONS, PARENT, self._parent_actions)]

    def next_actions(self, state: dict[str, Any]) -> list[str]:
        actions: list[str] = []
        lead = state["lead"]
        if lead["status"] == "vacant":
            actions.append(f"no Lead holds the seat: {VACANT_SEAT}")
        elif lead["status"] == "handoff_pending":
            actions.append(f"a Lead handoff is pending: {HANDOFF_ACCEPT}")
        if not H.is_v2(state):  # ADR-0011: the Lead's other mutations are refused until then
            actions.append("migrate the control state to v2 (finished work leaves the hot state): the operator runs "
                           "`aew migrate` at their own terminal (a Lead session is refused it)")
        if any(c["status"] == "proposed" for c in self.k.manifest["authority"]["candidates"]):
            actions.append("classify authority candidates (the operator, at their own terminal; a Lead session is "
                           "refused it, and it blocks nothing). It needs no Lead credential and leaves the Lead seat "
                           "with its holder, so the operator classifies whenever they like, a Lead running or not: "
                           "`aew authority list`, and for each `aew authority accept <candidate> "
                           "--class <contracts|decisions|schemas|source|orientation>` or "
                           "`aew authority reject <candidate> --reason <reason>`")
        try:
            unconfigured = [k for k, v in self.k.policy("checks")["checks"].items() if not v.get("configured")]
            if unconfigured:
                actions.append(f"configure checks {unconfigured} in .aew/policy/checks.yaml (gates needing them stay "
                               f"blocked); the operator then accepts the edit with {MANIFEST_ADOPT}")
        except IntegrityError:  # differs from its pin: an edit nobody adopted yet, not a broken file
            actions.append(".aew/policy/checks.yaml differs from what was adopted. Review the edit and either have "
                           f"the operator accept it with {MANIFEST_ADOPT} at their terminal or restore the file")
        except AEWError:
            actions.append("fix invalid policy/checks.yaml")
        actions.extend(f"fix the policy: {problem}" for problem in self.roles.policy_problems())
        try:  # ITEMS 55: a parent's gate that can never be satisfied, and the route that settles it
            items = gate_ops.open_items(state, self.roles.gate_catalogue())
        except AEWError:  # reported by doctor
            items = []
        actions.extend(f"{i['work_id']}: mandatory gate `{i['gate']}` {i['verdict']} ({i['why']}): {i['route']}"
                       for i in items)
        for wid, u in sorted(state["work"].items()):
            actions.extend(f"{wid}: {a}" for a in self.kinds.resolve(NEXT_ACTIONS, u)(state, wid, u))
        for sid, si in sorted((state.get("stage_intents") or {}).items()):  # rule 8 (M4-E E3c): never inferred
            wid = si["subject"]["id"]
            owner = (f", left by Lead generation {si['generation']}"
                     if si["generation"] != lead["generation"] else "")
            actions.append(f"{wid + ': ' if wid else ''}stage {si['tool']} ({sid}) is unfinished after "
                           f"{len(si['steps'])} of {len(si['plan'])} step(s){owner}: resolve it, continue or abandon "
                           f"with a rationale via `resolve` or "
                           f"`aew stage continue {sid} --rationale <reason> --approval-digest <shown digest>` "
                           f"or `aew stage abandon {sid} --rationale <reason>`. "
                           "`aew resume --json` shows the approval digest for continuing and whether it is safe")
        actions.extend(f"{h['work_unit']}: {h['action']}" for h in self.harness.harness_resume(state))
        audit = self.history.audit_status(state)
        if audit and audit["over_policy"]:  # backlog against policy, not an alarm (ADR-0011 invariant 11)
            audit_command = ("`aew history audit --record --full`" if any(
                "full" in o for o in audit["over_policy"]) else "`aew history audit --record`")
            actions.append("the history audit is behind policy (" + "; ".join(audit["over_policy"])
                           + f"): {audit_command}")
        return actions

    def _ticket_next_actions(self, state: dict[str, Any], wid: str, u: dict[str, Any]) -> list[str]:
        return self._ticket_actions(state, wid, u) + self._common_actions(state, wid, u)

    def _nm_ticket_next_actions(self, state: dict[str, Any], wid: str, u: dict[str, Any]) -> list[str]:
        return self._nm_ticket_actions(state, wid, u) + self._ref_moved(wid, u) + self._common_actions(state, wid, u)

    def _ref_moved(self, wid: str, u: dict[str, Any]) -> list[str]:
        """A ref review whose ref has moved since its attempt was pinned, with the step that reviews the new commit
        (``ref_review.attempt_view``). Unfinished Tickets only: a finished review is shown by `work show`."""
        if u["state"] in H.TERMINAL or not u.get("review_ref"):
            return []
        line = R.moved_line(R.attempt_view(self.k.repo_root, wid, u))
        return [line] if line else []

    def _common_actions(self, state: dict[str, Any], wid: str, u: dict[str, Any]) -> list[str]:
        """Plan bindings and stale inputs, for every Ticket (ADR-0007/0008)."""
        out = []
        if u["state"] in H.TERMINAL:
            return out
        if self.units.plan_binding_problem(state, wid):
            reconfirm = _bound_command(f"aew plan reconfirm {wid} --reason <reason>",
                                       approval.digest(self.units.ancestor_plan_snapshot(state, wid)))
            out.append(f"an ancestor's plan changed after this plan was accepted: `{reconfirm}` or a new plan revision")
        if self.units.dispatch_binding_problem(state, wid):
            out.append("this attempt was dispatched with other dependencies than the Ticket now has: a new dispatch "
                       "is required (REPLAN_REQUIRED and a plan revision, or "
                       f"`{T.operation_command('work.redispatch', wid)}` if non-mutating)")
        if u["state"] in {"READY", "ASSIGNED", "RUNNING"}:
            for i in self.inputs.input_status(state, wid):
                if i["blocks_dispatch"]:
                    command = _bound_command(f"aew work acknowledge-input {wid} --input {i['id']} "
                                             f"--from {i['from']} --reason <reason>",
                                             i.get("approval_digest"))
                    out.append(f"input {i['id']} from {i['from']} is {i['freshness']}: the next executor dispatch "
                               f"is refused until it is refreshed or acknowledged (`{command}`)")
        return out

    def _nm_ticket_actions(self, state: dict[str, Any], wid: str, u: dict[str, Any]) -> list[str]:
        st = u["state"]
        execution = u.get("execution") or {}
        record = execution.get("record")
        accept = _bound_command(f"aew work accept {wid}",
                                approval.execution_record_digest(record) if record else None)
        executor = state["invocations"].get(execution.get("invocation") or "", {})
        if st in {"BLOCKED", "REVIEW_PENDING", "REVIEW_FAILED", "REVIEW_PASSED", "VERIFY_PENDING",
                  "VERIFICATION_FAILED", "VERIFICATION_INCONCLUSIVE", "INTERRUPTED", "REPLAN_REQUIRED", "ESCALATED"}:
            actions = self._ticket_actions(state, wid, u)
            if st == "REVIEW_PASSED":
                actions = [f"advance to VERIFY_PENDING (`{T.command(st, 'VERIFY_PENDING', wid)}`), "
                           f"or accept the record (`{accept}`) "
                           "if no verification applies"]
            if st == "VERIFIED":
                actions = [f"accept the record (`{accept}`)"]
            if st == "INTERRUPTED":
                actions.append(f"then start a new attempt (`{T.operation_command('work.redispatch', wid)}`)")
            return actions
        if st == "READY":
            return [f"dispatch it (`aew work dispatch {wid} --launch`); the executor card is pinned "
                    "with its output kind"]
        if st == "ASSIGNED":
            return [f"launch executor {execution.get('invocation')} (attempt {execution.get('attempt')}, "
                    f"{execution.get('expected_kind')}) from its pack, then move to RUNNING"]
        if st == "RUNNING":
            if execution.get("record"):
                gc = self.gates.gate_context(state, wid)
                unmet = G.unmet(gc["gates"]) | ({"accepted_plan": G.STALE} if gc.get("plan_binding") else {})
                if unmet:
                    return [f"record {execution['record']['id']} ingested; unmet gates {unmet}"]
                return [f"advance to review or verification (`aew work transition {wid} "
                        f"--to REVIEW_PENDING|VERIFY_PENDING --prior-value RUNNING`), "
                        f"or accept the record (`{accept}`)"]
            if executor.get("status") == "active":
                pending = self._submitted(state, wid, u, execution.get("expected_kind") or "")
                if pending:
                    return [f"ingest record {e} (`{T.operation_command('evidence.ingest', wid, e)}`)" for e in pending]
                return [f"executor {execution['invocation']} (attempt {execution['attempt']}) in progress"]
            return [f"no live executor for the current attempt: start a new one "
                    f"(`{T.operation_command('work.redispatch', wid)}`)"]
        if st == "VERIFIED":
            return [f"accept the record (`{accept}`)"]
        return []

    def _parent_actions(self, state: dict[str, Any], wid: str, u: dict[str, Any]) -> list[str]:
        st = u["state"]
        out = list(f"attention: {a}" for a in u.get("attention", []))
        if st in H.TERMINAL:
            return []
        if self.units.plan_binding_problem(state, wid):
            reconfirm = _bound_command(f"aew plan reconfirm {wid} --reason <reason>",
                                       approval.digest(self.units.ancestor_plan_snapshot(state, wid)))
            out.append(f"an ancestor's plan changed after this plan was accepted: `{reconfirm}`")
        if st in {"PLANNING", "OPEN"}:
            out.append(f"plan it and create its children (`aew plan propose {wid} --file - "
                       f"--assurance none|--review <card>|--verify <card>`, "
                       f"`aew plan accept {wid} --revision <n> --approval-digest <shown digest>`, "
                       f"`aew work create ticket --parent {wid} --title <title> --class <0-4>`)")
        elif st == "IN_PROGRESS" and u.get("blocked_descendants"):
            out.append("every open descendant is BLOCKED: check their dependencies")
        elif st == "ACCEPTANCE_PENDING":
            try:
                gc = self.gates.gate_context(state, wid)
            except AEWError as exc:
                return out + [f"cannot evaluate parent gates: {exc.message}"]
            unmet = G.unmet(gc["gates"]) | ({"accepted_plan": G.STALE} if gc.get("plan_binding") else {})
            waiting = dependency_blockers(state, u, repo_root=self.k.repo_root,
                                          base_commit=self.k.authoritative_commit(),
                                          work_id=wid)
            closeout = _bound_command(f"aew work close {wid}", approval.closeout_digest(gc["snapshot"]))
            if failed := (u.get("parent_verification") or {}).get("awaiting_classification"):
                classification = _bound_command(f"aew verify classify {wid} --as <CLASS> --reason <reason>",
                                                approval.failure_digest(u, failed))
                out.append(f"classify the failed parent verification (`{classification}`)")
            elif waiting:  # acceptance is a downstream assignment: review, verification and closeout all wait
                pass
            elif unmet:
                out.append(f"all children are DONE/CANCELLED; satisfy parent gates {unmet} "
                           f"(`{T.dispatch_command(wid, 'reviewer|verifier')}`, ingest)")
            elif gc["open_required_findings"]:
                out.append("resolve parent-level findings before closeout")
            elif u["kind"] == "epic" and self.history.audit_backlog(state):
                out.append(f"all parent gates are CURRENT: audit the history through the current root "
                           f"(`aew history audit --record`), then close it (`{closeout}`)")
            else:
                out.append(f"all parent gates are CURRENT: close it (`{closeout}`)")
            out += [f"waiting on {b['id']} ({b['reason']}) before its acceptance review, verification and closeout"
                    for b in waiting]
        return out

    def _submitted(self, state: dict[str, Any], wid: str, u: dict[str, Any], kind: str) -> list[str]:
        """Evidence submitted by active invocations but not yet ingested by the Lead."""
        ingested = {e["id"] for e in u.get("evidence", [])}
        active = {i for i in u.get("invocations", []) if state["invocations"][i]["status"] == "active"}
        records, _ = E.scan(self.k.aew_root, wid)
        available = []
        for ev in records:
            if ev["kind"] != kind or ev["producer"]["invocation"] not in active or ev["id"] in ingested:
                continue
            try:
                self.coordination.require_final(state, ev)
            except (AEWError, OSError):
                continue  # report_view names the reason in resume, rather than suggesting a refused ingest
            available.append(ev["id"])
        return available

    def _ticket_actions(self, state: dict[str, Any], wid: str, u: dict[str, Any]) -> list[str]:
        st = u["state"]
        active = [i for i in u.get("invocations", []) if state["invocations"][i]["status"] == "active"]
        if st == "BLOCKED":
            out = []
            for b in u.get("blocked_by", []):
                if b["kind"] == "plan_not_accepted":
                    out.append(f"propose and accept a plan (`aew plan propose {wid} --file - "
                               f"--assurance none|--review <card>|--verify <card>`, the plan "
                               f"in a quoted heredoc, then `aew plan accept {wid} --revision <n> "
                               "--approval-digest <shown digest>`)")
                elif b["kind"] == "plan_binding_stale":
                    reconfirm = _bound_command(f"aew plan reconfirm {wid} --reason <reason>",
                                       approval.digest(self.units.ancestor_plan_snapshot(state, wid)))
                    out.append(f"an ancestor's plan changed: `{reconfirm}` or a new plan revision")
                else:
                    out.append(f"waiting on {b['id']} ({b['reason']})")
            return out
        if st == "READY":
            return [f"{self._led(state, wid, 'READY', 'ASSIGNED', f'aew work assign {wid} --launch')}, "
                    f"after staffing it if the defaults do not fit (`aew work roles {wid}` / `aew work staff {wid} "
                    f"--execute <card> --prior-value {approval.role_plan_digest(u)}`)"]
        implementer = u.get("implementer_invocation")
        if st == "ASSIGNED":
            running = T.command("ASSIGNED", "RUNNING", wid)
            invocation = state["invocations"].get(implementer) or {}
            if invocation.get("runs"):  # launched by a harness (M3-D8)
                return [f"implementer {implementer} was launched: `{running}`"]
            launch = K.launch_command(str(implementer), approval.run_value(invocation))
            return [f"launch the implementer from its pack ({implementer}): `{launch}` "
                    f"launches it; then move to RUNNING (`{running}`)"]
        if st == "RUNNING":
            if implementer in active:
                if self._submitted(state, wid, u, "implementation_report"):
                    blocked = self.harness.implementation_blocker(state, wid)
                    if blocked:
                        return [f"implementer {implementer} reported, but {blocked}"]
                    return [f"implementer {implementer} reported: {self.harness.after_implementation(state, wid)}"]
                return [f"implementer {implementer} in progress; when its report and checks are in, advance to "
                        "REVIEW_PENDING (or VERIFY_PENDING / COMMIT_READY, as its gates require)"]
            return [f"dispatch a fresh implementer (`{self._needed(state, wid, u)}`)"]
        if st == "REVIEW_PENDING":
            pending = self._submitted(state, wid, u, "review")
            if pending:
                return [f"ingest review {e}: " + self._led(state, wid, "REVIEW_PENDING", "REVIEW_PASSED",
                                                           T.operation_command("review.ingest", wid, e))
                        for e in pending]
            if active:
                return [f"review in progress ({', '.join(active)})"]
            return [f"dispatch the next planned reviewer card (`{self._needed(state, wid, u)}`)"]
        if st == "REVIEW_FAILED":
            return ["return to RUNNING and dispatch an implementer with the findings "
                    f"({self._moves(st, wid)})"]
        if st == "REVIEW_PASSED":
            return ["advance to VERIFY_PENDING (or COMMIT_READY if no verification is required)"]
        if st == "VERIFY_PENDING":
            pending = self._submitted(state, wid, u, "verification")
            if pending:
                return [f"ingest verification {e}: " + self._led(state, wid, "VERIFY_PENDING", "VERIFIED",
                                                                 T.operation_command("verify.ingest", wid, e))
                        for e in pending]
            if active:
                return [f"verification in progress ({', '.join(active)})"]
            return [f"dispatch the next planned verifier card (`{self._needed(state, wid, u)}`)"]
        if st == "VERIFICATION_FAILED":
            failure = (u.get("last_verification") or {}).get("evidence")
            classification = _bound_command(f"aew verify classify {wid} --as <CLASS> --reason <reason>",
                                            approval.failure_digest(u, failure) if failure else None)
            return [f"classify the failure (Lead only): `{classification}`"]
        if st == "VERIFICATION_INCONCLUSIVE":
            return ["resolve the environment/evidence blocker, then return to VERIFY_PENDING, or to RUNNING for "
                    f"more work (one of {self._moves(st, wid)})"]
        if st == "VERIFIED":
            return ["advance to COMMIT_READY"]
        if st == "COMMIT_READY":
            status = (u.get("integration") or {}).get("status")
            held = self._candidate_held(state, wid, u)
            if held:
                return [held]
            checks_mode = V.obligation(state, wid, self.k.policy("gates"))["mode"] == V.CHECKS
            # Every command here is offered to be run as given, so each is written whole (D2's O-CMD; E140's triage).
            prepare = f"`aew integrate prepare {wid}`"
            return [{
                None: f"integrate: {prepare}",
                "discarded": f"integrate: {prepare}",
                "stale_candidate": f"the candidate is stale: {prepare} again, then revalidate",
                "conflict": "integration conflict: return to RUNNING (rebase) or REPLAN_REQUIRED",
                # M4-E E6a (plan v3 §2.3): the lease's custodian validates; the Lead never does, save for recovery.
                "prepared": (self._custodian_validates(state, wid) if checks_mode
                             else self._integration_verifier(state, wid)),
                "validation_unavailable": "post-integration validation could not run (infrastructure): fix the "
                                          f"environment, then `{T.operation_command('integrate.requeue', wid)}`",
                "validation_inconclusive": "resolve the post-integration verification blocker, then run "
                                           f"{prepare} (a new candidate) and verify it",
                "validated": f"publish: {self._publish(state, wid)}",
                "publishing": f"an interrupted publish: `aew integrate reconcile {wid}`",
            }.get(status, f"integration status {status}")]
        if st == "INTERRUPTED":
            return [f"inspect workspace/artifacts and reconcile (interrupted in {u.get('interrupted_from')}); "
                    "success is never assumed"]
        if st == "REPLAN_REQUIRED":
            return ["propose and accept a new plan revision"]
        if st == "ESCALATED":
            return ["record the escalation outcome and return the Ticket, no later than the phase it left (one of "
                    f"{self._moves(st, wid)})"]
        return []

    @staticmethod
    def _moves(st: str, wid: str) -> str:
        """The Lead's own transitions on from ``st`` (``transitions.lead_moves``), each as its whole command."""
        return ", or ".join(f"`{T.command(st, dst, wid)}`" for dst in T.lead_moves(st))

    def worker_needed(self, state: dict[str, Any], wid: str, u: dict[str, Any]) -> WorkerNeeded | None:
        """The fresh worker a mutating Ticket's state waits on, or None: the role whose report moves the Ticket on,
        where none is submitted and no invocation works on it (a prepared candidate's integration verifier, in
        verifier mode, where none is routed or running and the queue holds nothing up). The hints tell a Lead to
        dispatch it and the action projection offers the same command, both from here (register E233)."""
        st = u["state"]
        active = [i for i in u.get("invocations", []) if state["invocations"][i]["status"] == "active"]
        if st == "RUNNING":
            waits_on, idle = "implementer", u.get("implementer_invocation") not in active
        elif st in _REPORT_OF:
            waits_on = _REPORT_OF[st][0]
            idle = not active and not self._submitted(state, wid, u, _REPORT_OF[st][1])
        elif st == "COMMIT_READY":
            return self._integration_verifier_needed(state, wid, u)
        else:
            return None
        return WorkerNeeded(waits_on, "ticket", T.dispatch_command(wid, waits_on)) if idle else None

    def _needed(self, state: dict[str, Any], wid: str, u: dict[str, Any]) -> str:
        """The command of the dispatch ``worker_needed`` names, for a hint whose branch is that case."""
        found = self.worker_needed(state, wid, u)
        assert found is not None  # the hint's branch and `worker_needed` read the same facts
        return found.command

    def _led(self, state: dict[str, Any], wid: str, frm: str, dst: str, command: str) -> str:
        """The way to take ``frm -> dst``: the stage first, where it is a whole step for this Ticket (E130; #331 review
        F1), then the command, which alone is never wrong."""
        stage = self.gates.stage_for(state, wid, frm, dst)
        return f"`{stage}` (`{command}`)" if stage else f"`{command}`"

    def _publish(self, state: dict[str, Any], wid: str, report: str | None = None) -> str:
        """Publication of a COMMIT_READY Ticket's candidate, with what the stage takes: the candidate it prepared and,
        in verifier mode, the integration verifier's report (#331 review F6: a Lead told only the report is refused
        once, or reads `work_show` first). The command is written whole: a bare `aew integrate publish` does not parse
        (D2's O-CMD; E140's triage)."""
        candidate = ((state["work"].get(wid) or {}).get("integration") or {}).get("candidate")
        command = T.operation_command("integrate.publish", wid).replace("<shown candidate commit>",
                                                                      candidate or "<shown candidate commit>")
        stage = self.gates.stage_for(state, wid, "COMMIT_READY", "DONE")
        if stage is None:
            return f"`{command}`"
        named = ([f"{report} as `verification_evidence`"] if report else []) + (
            [f"{candidate} as `prepared_candidate`"] if candidate else [])
        return f"`{stage}`" + (f" with {' and '.join(named)}" if named else "") + f" (`{command}`)"

    def _integration_verifier(self, state: dict[str, Any], wid: str) -> str:
        """A prepared verifier-mode candidate's next step (E130). `ticket_prepare` launches its verifier, and a shell
        `aew integrate prepare` does not: only that last case needs one dispatched, and telling a Lead to dispatch one
        the stage launched is refused (LEASE_NOT_HELD, once its custodian released the lease to VALIDATED)."""
        report, running = self._integration_verifier_standing(state, wid)
        if report:
            return (f"its integration verifier's report {report} is clean: "
                    f"{self._publish(state, wid, report)}")
        if running:
            # True whether its run is still going or has ended and its report waits to be routed (#331 review F7).
            return (f"integration verifier {running[0]} checks the candidate: once its run has ended (`harness_wait`), "
                    f"{self._publish(state, wid, '<its report>')}")
        return f"dispatch post-integration verification (`{self._integration_dispatch(wid).command}`)"

    @staticmethod
    def _integration_verifier_standing(state: dict[str, Any], wid: str) -> tuple[str | None, list[str]]:
        """A prepared candidate's integration verification as it stands: the report its entry was routed, and the
        active integration verifiers under the lease's custodian."""
        queue = state.get("queue") or {}
        entry = next((e for e in (queue.get("entries") or {}).values() if e["work"] == wid), {})
        custodian = (queue.get("lease") or {}).get("custodian")
        return (entry.get("validated") or {}).get("report"), [
            i for i, inv in state["invocations"].items()
            if custodian and inv.get("custodian") == custodian and inv.get("scope") == "integration"
            and inv.get("status") == "active"]

    @staticmethod
    def _integration_dispatch(wid: str) -> WorkerNeeded:
        return WorkerNeeded("verifier", "integration", f"aew invoke create {wid} --scope integration --launch")

    def _integration_verifier_needed(self, state: dict[str, Any], wid: str, u: dict[str, Any]) -> WorkerNeeded | None:
        """``worker_needed`` for a COMMIT_READY Ticket: the hint's own last case (``_integration_verifier``), reached
        the way ``_ticket_actions`` reaches it."""
        if (u.get("integration") or {}).get("status") != "prepared" or self._candidate_held(state, wid, u):
            return None
        if V.obligation(state, wid, self.k.policy("gates"))["mode"] == V.CHECKS:
            return None
        report, running = self._integration_verifier_standing(state, wid)
        return None if report or running else self._integration_dispatch(wid)

    def _candidate_held(self, state: dict[str, Any], wid: str, u: dict[str, Any]) -> str | None:
        """What comes before a COMMIT_READY Ticket's own next step, or None: a checks-mode validation run left running
        (M4-D5), which is settled before anything else, or what the integration queue says of it."""
        integration = u.get("integration") or {}
        stuck = next((s for s in (VO.stuck_run(integration.get(slot), wid) for slot in VO.SLOTS) if s), None)
        if stuck:
            return stuck
        waiting = self._queue_wait(state, wid)
        return waiting if waiting and integration.get("status") != "publishing" else None

    def _custodian_validates(self, state: dict[str, Any], wid: str) -> str:
        """A prepared checks-mode candidate's next step (M4-E E6a; plan v3 §2.3): its lease's custodian validates it,
        then the Lead publishes the VALIDATED candidate. `aew integrate validate` is recovery only: for a custodian
        with no registered custody worker."""
        lease = (state.get("queue") or {}).get("lease") or {}
        custodian = lease.get("custodian")
        worker = (state["invocations"].get(custodian or "") or {}).get("worker")
        said = (f"the lease's custodian {custodian} validates the candidate with the policy's checks; once its entry "
                f"is VALIDATED, publish it: {self._publish(state, wid)}")
        if worker:
            return said
        return said + (" (recovery, while no custody worker has registered for it: "
                       f"`{T.operation_command('integrate.validate', wid)}`)")

    @staticmethod
    def _queue_wait(state: dict[str, Any], wid: str) -> str | None:
        """What the integration queue says about this COMMIT_READY Ticket, when it is not simply its turn (M4-D)."""
        queue = state.get("queue") or {}
        entries, lease = queue.get("entries") or {}, queue.get("lease")
        qid, entry = next(((q, e) for q, e in entries.items() if e["work"] == wid), (None, None))
        if entry is None:
            return None
        if lease and lease["reconcile"] is not None:
            holder = (entries.get(lease["entry"]) or {}).get("work")
            return (f"the integration lease of {holder} lost its custodian ({lease['reconcile']['reason']}): "
                    f"`aew integrate reconcile {holder}` first")
        if entry["state"] == "AWAITING_DISPOSITION":
            return (f"its queue entry {qid} awaits the Lead ({(entry.get('disposition') or {}).get('reason')}): "
                    f"`aew integrate requeue {wid} --reason <reason> "
                    "--prior-value AWAITING_DISPOSITION` to try again once the cause is "
                    "settled, return it to RUNNING for "
                    "a new implementation attempt, or REPLAN_REQUIRED")
        if entry["state"] == "DEFERRED":
            return (f"its queue entry {qid} is deferred by the Lead: `aew integrate requeue {wid} --reason <reason> "
                    "--prior-value DEFERRED` returns it to its "
                    "place")
        if lease and lease["entry"] != qid:
            holder = (entries.get(lease["entry"]) or {}).get("work")
            return (f"queued ({qid}): {holder} holds the integration lease; "
                    + (unfinished_publish(state, holder) or "integrate once it publishes or leaves"))
        return None

    def _plan_brief(self, u: dict[str, Any]) -> dict[str, Any] | None:
        plan = u.get("plan")
        if not plan:
            return None
        _, body = parse_frontmatter((self.k.aew_root / plan["path"]).read_text(encoding="utf-8"))
        return {"revision": plan["accepted"], "path": plan["path"], "sha256": plan["sha256"], "text": body.strip()}

    def _freshness(self, name: str, rel: str | None) -> dict[str, Any]:
        if not rel:
            return {"name": name, "path": None, "freshness": "UNAVAILABLE", "detail": "not generated"}
        path = self.k.aew_root / rel
        if not path.exists():
            return {"name": name, "path": rel, "freshness": "UNAVAILABLE", "detail": "missing"}
        try:
            meta, _ = parse_frontmatter(path.read_text(encoding="utf-8"))
        except AEWError:
            meta = {}
        source = meta.get("source_revision")
        if not source:
            return {"name": name, "path": rel, "freshness": "AUTHORED", "detail": "maintained by people, not derived"}
        current = self.k.authoritative_commit()
        return {"name": name, "path": rel, "freshness": "CURRENT" if source == current else "STALE",
                "source_revision": source, "authoritative_revision": current}

    def _derived_knowledge(self) -> list[dict[str, Any]]:
        """The derived knowledge rows. With the execution policy's ``maps.pack_slices`` on (register F22.1 plan
        §5.4), the codebase_map row is the selected structural map with its freshness and qualification (T5-INV-10);
        off (a project initialized before maps were on by default, until it takes the switch offer), the rows are
        exactly what they were before maps existed. Never raises for a map."""
        rows = [self._freshness(n, r) for n, r in sorted(self.k.manifest["knowledge"].items())]
        try:
            policy, _ = self.k.execution_policy()
        except Exception:  # an unreadable policy turns nothing on
            return rows
        from aew.maps import slices
        from aew.policy import execution as X

        if X.pack_slices(policy) != X.PACK_SLICES_STRUCTURAL:
            return rows
        row = slices.resume_row(self.k.aew_root, self.k.repo_root, self.k.authoritative_commit())
        return [row if r["name"] == slices.NAME else r for r in rows]

    def resume(self, session: dict[str, Any] | None = None) -> dict[str, Any]:
        """``session``: inside a Lead session, whether its broker holds Lead authority (``lead_broker.
        session_authority``; M3-D10). ``None`` (outside a Lead session) keeps the guidance for a fresh reader."""
        state = self.k.store.current()
        lead = state["lead"]
        work = []
        findings = []
        failures = []
        for wid, u in sorted(state["work"].items()):
            entry: dict[str, Any] = {"id": wid, "kind": u["kind"], "title": u["title"], "state": u["state"],
                                     "risk_class": u["risk_class"], "parent": u.get("parent"),
                                     "depends_on": u.get("depends_on", []), "blocked_by": u.get("blocked_by", [])}
            if intake := u.get("requirements_intake"):
                entry["requirements"] = {"version": intake["draft"]["version"], "digest": intake["draft"]["digest"],
                                         "questions": [{"id": q["id"], "baseline": q["baseline"],
                                                        "requirements": q["requirements"],
                                                        "answer_decision": (q["answer"] or {}).get("decision")}
                                                       for q in intake.get("questions", [])]}
            if u["kind"] == "ticket":
                gc = None
                if u["state"] not in {"DONE", "CANCELLED"}:
                    try:
                        gc = self.gates.gate_context(state, wid)
                    except AEWError:
                        gc = None
                entry.update(
                    accepted_plan=self._plan_brief(u),
                    role_plan={k: v for k, v in self.roles.effective_role_plan(state, wid, gc)["effective"].items()},
                    workspace={k: u["workspace"][k] for k in ("id", "path", "base_commit", "status")}
                    if u.get("workspace") else None,
                    active_invocations=[{"id": i, "role": state["invocations"][i].get("role")
                                         or state["invocations"][i].get("kind"),
                                         "card": (state["invocations"][i].get("card") or {}).get("id")}
                                        for i in u.get("invocations", [])
                                        if state["invocations"][i]["status"] == "active"],
                    integration=(u.get("integration") or {}).get("status"),
                    completion_record=u.get("completion_record"),
                    unmet_gates=G.unmet(gc["gates"]) if gc and gc["snapshot"] else None,
                )
                findings += [dict(f, work_unit=wid) for f in u.get("findings", []) if f["status"] == "open"]
                if u["state"] in {"VERIFICATION_FAILED", "VERIFICATION_INCONCLUSIVE"} or \
                        (u.get("integration") or {}).get("status") == "validation_failed":
                    failures.append({"work_unit": wid, "state": u["state"],
                                     "evidence": (u.get("last_verification") or {}).get("evidence"),
                                     "classifications": u.get("classifications", [])})
                if is_nm_ticket(u):
                    entry["execution"] = u.get("execution")
                    entry["attempts"] = u.get("attempts", 0)
                entry["plan_binding"] = self.units.plan_binding_problem(state, wid)
                entry["dispatch_binding"] = self.units.dispatch_binding_problem(state, wid)
                if u["state"] not in H.TERMINAL:
                    entry["inputs"] = self.inputs.input_status(state, wid)
                if u.get("input_acknowledgements"):
                    entry["input_acknowledgements"] = u["input_acknowledgements"]
            else:
                entry["rollup"] = self.units.rollup(state, wid)
                entry.update(accepted_plan=self._plan_brief(u), attention=u.get("attention", []),
                             blocked_descendants=u.get("blocked_descendants", False),
                             children=H.children(state, wid), closeout=u.get("closeout"),
                             cancellation=u.get("cancellation"),
                             plan_binding=self.units.plan_binding_problem(state, wid))
                findings += [dict(f, work_unit=wid) for f in u.get("findings", []) if f["status"] == "open"]
            work.append(entry)
        # Finished work is archived: the most recent units, bounded, and the counts (ADR-0011; operator 2026-10-01).
        work += [{**r, "archived": True} for r in state.get("recent", []) if r["id"] not in state["work"]]
        work.sort(key=lambda w: w["id"])
        latest = state.get("latest_handoff")
        handoff = None
        if latest and (self.k.aew_root / latest).exists():
            handoff = {"path": latest, "text": (self.k.aew_root / latest).read_text(encoding="utf-8")}
        label = f" ({lead['session_label']})" if lead.get("session_label") else ""
        holder = f"generation {lead['generation']}{label}"
        guidance = {
            "vacant": f"No Lead holds authority: {VACANT_SEAT}.",
            "handoff_pending": "A cooperative handoff is pending; the successor accepts with the offer secret.",
        }.get(lead["status"], (
            f"Lead authority is held by {holder}. This session must not act as Lead unless authority is "
            "transferred: a cooperative `aew lead handoff accept`, or — if the previous session is lost — an "
            "operator-authorized `aew lead takeover` run by the operator at an interactive terminal."))
        reachable = "unknown"
        if session is not None and lead["status"] == "active":
            if session.get("holds"):
                reachable = "this_session"
                guidance = (f"This session holds Lead authority ({holder}) through its Lead session broker: act as "
                            f"the Lead. Mutations still take ``.")
            else:
                reachable = "no"
                guidance = (f"This session's Lead broker does not hold Lead authority ({session.get('detail')}). "
                            f"{guidance}")
        catalog = self.roles.role_catalog()
        report_finality = [row | {"work_unit": wid} for wid in state["work"]
                           for row in self.coordination.report_view(state, wid, active_only=True)]
        try:
            lost = self.coordination.message_lost(state, resume=True)
        except IntegrityError as exc:
            lost = {"messages": [], "problem": exc.message}
        waits = [f"{row['work_unit']} report {row['id']}: {row['next']}" for row in report_finality if row.get("next")]
        return {
            "order": RESUME_ORDER,
            "spec_set": SPEC_SET,
            "project": {"id": self.k.project_id, "name": self.k.manifest["project"]["name"], "manifest": MANIFEST},
            "control": {"revision": state["revision"], "last_transition": state["last_transition"]},
            "lead": {"status": lead["status"], "generation": lead["generation"],
                     "session_label": lead.get("session_label"), "holder_reachable": reachable},
            "authority_guidance": guidance,
            "work": work,
            **({"finished": finished} if (finished := finished_summary(state)) else {}),
            "latest_handoff": handoff,
            **({"reports": summaries} if (summaries := reports.summaries(state)) else {}),
            "open_review_findings": findings,
            "verification_failures": failures,
            "accepted_authority": self.k.manifest["authority"]["accepted"],
            "authority_candidates_pending": [c for c in self.k.manifest["authority"]["candidates"]
                                             if c["status"] == "proposed"],
            "guardrails": self.k.manifest["policy"]["guardrails"],
            "derived_knowledge": self._derived_knowledge(),
            "role_catalog": [{"id": c.id, "display_name": c.meta["display_name"], "extends": c.archetype,
                              "use_when": c.meta.get("use_when", [])}
                             for c in sorted(catalog.cards.values(), key=lambda c: c.id)],
            "role_catalog_problems": catalog.problems,
            "tree": self.hierarchy.work_tree()["lines"],
            "lead_note": state.get("next_action"),
            "next_actions": waits + self.next_actions(state),
            **({"report_finality": report_finality} if report_finality else {}),
            **({"lost_lead_messages": lost} if len(lost) > 1 or lost["messages"] else {}),
            "contradictions": self.views.contradictions(state) + [f"evidence: {p}" for u in state["work"]
                                                            for p in E.scan(self.k.aew_root, u)[1]],
            **({"harness_runs": runs} if (runs := self.harness.harness_resume(state)) else {}),
        }

    def lead_guide_document(self, stages: Sequence[Any], *, messaging: bool = False,
                            uses: Sequence[Any] = (), plan_assessment: str | None = None) -> Any:
        """How work flows in AEW for this project's Lead, from its own policy (F16) and the typed stages, tool uses and
        plan assessment route the caller hands in (E130: the engine never imports the surface): the core and its
        sections (E231). Read-only."""
        from aew.engine import guide

        return guide.document(self.k.policy("gates"), self.k.policy("checks"), stages, messaging=messaging, uses=uses,
                              plan_assessment=plan_assessment)

    def render_resume(self, r: dict[str, Any]) -> str:
        lines = [f"# AEW resume — {r['project']['name']} (control revision {r['control']['revision']})", "",
                 f"Lead: {r['lead']['status']} (generation {r['lead']['generation']})", r["authority_guidance"], ""]
        if r.get("tree"):
            lines += ["## Hierarchy", "", "```text", *r["tree"], "```", ""]
        lines.append("## Work")
        for w in r["work"]:
            lines.append(f"- {w['id']} [{w['state']}] {w['title']}")
            if w.get("role_plan"):
                staffed = "; ".join(f"{slot}: {', '.join(e['card'] for e in es) or '-'}"
                                    for slot, es in w["role_plan"].items())
                lines.append(f"    roles: {staffed}")
            if w.get("unmet_gates"):
                lines.append(f"    unmet gates: {w['unmet_gates']}")
            if intake := w.get("requirements"):
                opened = [q["id"] for q in intake["questions"] if q["answer_decision"] is None]
                answered = [f"{q['id']} ({q['answer_decision']})" for q in intake["questions"] if q["answer_decision"]]
                lines.append(f"    requirements v{intake['version']}: {', '.join(opened) or 'no open questions'}; "
                             f"answers: {', '.join(answered) or 'none'}; read `aew requirements show {w['id']}`")
        if r["open_review_findings"]:
            lines += ["", "## Open review findings", *(f"- {f['id']} [{f['severity']}] {f['summary']}"
                                                       for f in r["open_review_findings"])]
        if r["verification_failures"]:
            lines += ["", "## Verification failures / blockers", *(f"- {f['work_unit']}: {f['state']}"
                                                                   for f in r["verification_failures"])]
        if listed := r.get("reports"):
            lines += ["", f"## Recent Lead reports — {listed['label']}",
                      *(f"- {entry['id']}: {entry['title']}" for entry in listed["items"])]
        if r.get("harness_runs"):
            lines += ["", "## Harness runs (local telemetry; a run decides nothing)",
                      *(f"- {h['run']} ({h['invocation']}, {h['role']}, {h['work_unit']}): {h['status']}"
                        + (f" — {h['reason']}" if h.get("reason") else "") for h in r["harness_runs"])]
        if r.get("stage_intents"):  # added by the typed surface's assessment (aew.surface.stage; M4-E E3c)
            lines += ["", "## Unfinished stages (resolve each: continue or abandon)"]
            for s in r["stage_intents"]:
                failing = [f"{k}: {s['checks'][k]['status']}" for k in s["failing"]]
                lines.append(f"- {s['intent']} ({s['tool']}, {s['subject'] or 'project'}): {s['steps_committed']} of "
                             f"{s['steps_planned']} step(s), generation {s['owner_generation']}; safe to continue: "
                             f"{'yes' if s['safe_to_continue'] else 'no (' + '; '.join(failing) + ')'}")
        if lost := r.get("lost_lead_messages"):
            lines += ["", "## Unadmitted Lead messages"]
            lines.extend(f"- {m['id']} ({m['when']}, {m['work_unit']}): {m['next']}" for m in lost["messages"])
            if omitted := lost.get("omitted"):
                lines.append(f"- At least {omitted['at_least']} more.")
            if note := lost.get("note") or lost.get("problem"):
                lines.append(f"- {note}")
        lines += ["", "## Next actions", *(f"- {a}" for a in r["next_actions"] or ["(none)"])]
        if r["lead_note"]:
            lines += ["", f"Lead's note: {r['lead_note']}"]
        if r["contradictions"]:
            lines += ["", "## CONTRADICTIONS (resolve before proceeding)", *(f"- {c}" for c in r["contradictions"])]
        return "\n".join(lines)

    def checkpoint(self, *, token: str, note: str = "",
                   next_action: str | None = None) -> dict[str, Any]:
        with self.k.lead_txn(token, "checkpoint") as ctx:
            if next_action is not None:
                ctx.state["next_action"] = next_action or None
            path = self.lead.write_handoff(ctx, note, [])
            ctx.summary = f"checkpoint {path}"
        return {"ok": True, "checkpoint": path, "revision": ctx.session.committed_revision}

    def status(self, work_id: str | None = None) -> dict[str, Any]:
        """``aew status``: one unit's control record, or the project report with role catalog health."""
        out = self._status_report(work_id)
        if work_id is None:
            out["role_catalog_problems"] = self.roles.role_catalog().problems
            from aew.harness import wake_queue  # local, as the notifier's summary is
            from aew.policy import execution as X

            try:
                off = X.push_wake(self.k.execution_policy()[0]) == X.PUSH_WAKE_OFF
            except AEWError:  # an edit not yet adopted: the status line's own failure says so
                off = False
            wakes = wake_queue.status(self.k.aew_root, generation=out["lead"]["generation"], off=off)
            if wakes is not None:  # the operator always sees what the Lead is waiting on (steering design §1)
                out["lead_wakes"] = wakes
        return out

    def _status_report(self, work_id: str | None) -> dict[str, Any]:
        state = self.k.store.current()
        if work_id:
            unit = self.units.view(state, work_id)  # hot, or archived as it stands now (R7)
            subjects = {}
            plan_accept_argv = {
                plan["revision"]: approval.command("plan.accept", work_id, plan["sha256"],
                                                   "--revision", str(plan["revision"]))
                for plan in unit.get("plans", []) if plan.get("status") == "proposed"
            }
            if work_id in state["work"]:
                if integration := (unit.get("integration") or {}).get("candidate"):
                    subjects["integrate.publishing"] = {"candidate": integration, "digest": integration}
                if unit["kind"] != "ticket":
                    subjects["work.cancel"] = self.hierarchy.cancellation_subject(state, work_id)
                if record := (unit.get("execution") or {}).get("record"):
                    subjects["work.accept"] = {"record": record, "digest": approval.execution_record_digest(record)}
                parent_failure = (unit.get("parent_verification") or {}).get("awaiting_classification")
                ticket_failure = (unit.get("last_verification") or {}).get("evidence") \
                    if unit["state"] == "VERIFICATION_FAILED" else None
                if failure := parent_failure or ticket_failure:
                    subjects["verify.classify"] = {"evidence": failure,
                                                   "digest": approval.failure_digest(unit, failure)}
                if (unit.get("plan") or {}).get("accepted"):
                    snapshot = self.units.ancestor_plan_snapshot(state, work_id)
                    subjects["plan.reconfirm"] = {"ancestors": snapshot, "digest": approval.digest(snapshot)}
            for op, shown in subjects.items():
                if op == "integrate.publishing":
                    continue
                options = ("--as", "<CLASS>", "--reason", "<reason>") if op == "verify.classify" else (
                    ("--reason", "<reason>") if op in {"work.cancel", "plan.reconfirm"} else ())
                shown["argv"] = approval.command(op, work_id, shown["digest"], *options)
            inputs = self.inputs.input_status(state, work_id) if work_id in state["work"] else []
            hierarchy_argv = {}
            if unit["kind"] != "epic" and work_id in state["work"]:
                hierarchy_argv = {
                    "work.move": approval.bound_argv(
                        ("work", "move", work_id, "--parent", "<parent>", "--reason", "<reason>"),
                        approval.parent_value(unit)),
                    "work.promote": approval.bound_argv(
                        ("work", "promote", work_id, "--to", "<kind>", "--title", "<title>", "--reason", "<reason>"),
                        approval.promotion_value(unit)),
                }
            ref = R.attempt_view(self.k.repo_root, work_id, unit)
            return {"revision": state["revision"], "work_unit": dict(unit, id=work_id),
                    **({"ref_review": ref} if ref else {}),
                    **({"plan_accept_argv": plan_accept_argv} if plan_accept_argv else {}),
                    **({"hierarchy_argv": hierarchy_argv} if hierarchy_argv else {}),
                    **({"approval_subjects": subjects} if subjects else {}),
                    **({"inputs": inputs} if inputs else {}),
                    **({"coverage": CV.for_unit(self.k.aew_root, unit, full=True)}
                       if unit["kind"] == "ticket" and unit.get("mutating") else {})}
        lead = state["lead"]
        return {
            "project": {"id": self.k.project_id, "name": self.k.manifest["project"]["name"]},
            "revision": state["revision"],
            "lead": {"status": lead["status"], "generation": lead["generation"],
                     "session_label": lead.get("session_label")},
            "work_graph": work_graph_lines(state, now=dt.datetime.now(dt.UTC)),
            "hierarchy": (self.hierarchy.work_tree()["lines"]
                          if any(u["kind"] != "ticket" for u in state["work"].values()) else []),
            "work": {wid: {"state": u["state"], "kind": u["kind"], "title": u["title"],
                           "blocked_by": u.get("blocked_by", []), **_priority(u), **_scope_added(u)}
                     for wid, u in sorted(state["work"].items())},
            "validation_coverage": {wid: CV.for_unit(self.k.aew_root, u) for wid, u in sorted(state["work"].items())
                                    if u["kind"] == "ticket" and u.get("mutating")},
            "active_invocations": sorted(i for i, inv in state["invocations"].items() if inv["status"] == "active"),
            "next_actions": self.next_actions(state),
            "contradictions": self.views.contradictions(state),
            **({"finished": finished} if (finished := finished_summary(state)) else {}),
            **({"history_audit": audit} if (audit := self.history.audit_status(state)) else {}),
        }
