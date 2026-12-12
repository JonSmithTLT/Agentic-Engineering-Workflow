"""The AEW engine facade: the single state authority used by every adapter.

The CLI (and a future MCP adapter) call these methods; neither implements
workflow semantics of its own (WC §15.6, invariant 21).

``Engine`` is the composition root (register E5): it builds the Kernel and the collaborators, each given
exactly the collaborators it uses, fills the seams between them (``seams``) in a fixed order, and delegates
every public operation to the one collaborator that owns it. No collaborator holds a reference to the Engine.
"""

from __future__ import annotations

import os
import re
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager
from pathlib import Path
from typing import TYPE_CHECKING, Any

from aew import SPEC_SET
from aew.engine import approval, gate_ops, operator_decisions, pinned_copies, transitions, usage_ops
from aew.engine import steering as steering_mod
from aew.engine.archive_ops import Archive
from aew.engine.assurance_ops import Assurance
from aew.engine.base import POLICY_PINS, Kernel, TxnContext, check_policy_bytes, policy_digests_of, policy_files
from aew.engine.configuration import CLI_ENVIRONMENT, Configuration
from aew.engine.consult_ops import Consults
from aew.engine.context_ops import ContextPacks
from aew.engine.coordination_ops import Coordination
from aew.engine.custody_ops import Custody, spawn_worker
from aew.engine.dispatch import Dispatch
from aew.engine.disposition_ops import Dispositions
from aew.engine.evidence_ops import EvidenceCommands, Gates
from aew.engine.gate_ops import GateRepair
from aew.engine.guards import GuardQueries
from aew.engine.harness_ops import Harness
from aew.engine.hierarchy_ops import Hierarchy
from aew.engine.history_ops import HistoryCommands
from aew.engine.integration_ops import Integration
from aew.engine.lead_ops import Lead, seat_doctor
from aew.engine.migrate_ops import Migration
from aew.engine.nonmutating_ops import Inputs, NonMutating
from aew.engine.plan_assurance import PlanAssurance
from aew.engine.ports import ArchivePort, CoordinationPort, RolesPort, SteeringPort
from aew.engine.queue_ops import Queue, entry_of
from aew.engine.readiness import readiness_checks
from aew.engine.reports import Reports
from aew.engine.requirement_ops import RequirementIntake
from aew.engine.resume_ops import Resume, WorkerNeeded
from aew.engine.role_ops import Roles
from aew.engine.scope_ops import ScopeCorrections
from aew.engine.seams import GuardTable, KindRegistry, StateHooks
from aew.engine.stage_intents import StageIntents
from aew.engine.status_ops import StatusViews
from aew.engine.steering import OperatorPrincipal, Steering, check_stage_admission
from aew.engine.store import STORE_DIR_MODE, STORE_FILE_MODE, ControlStore
from aew.engine.usage_read import UsageReads
from aew.engine.validation_ops import Validation
from aew.engine.work_ops import WorkCommands, WorkUnits
from aew.engine.workspace_ops import Assignment, Invocations, mutating_cap
from aew.errors import AEWError, IllegalTransition, IntegrityError, NotFound, PermissionDenied, UsageError
from aew.harness import contract as K
from aew.harness.delivery import DEFAULT_WHEN
from aew.history import manifest as history_manifest
from aew.knowledge import discovery
from aew.knowledge.manifest import (
    AEW_DIR,
    DEFAULT_CHECKS,
    DEFAULT_GATES,
    DEFAULT_GUARDRAILS,
    MANIFEST,
    default_manifest,
    load_manifest,
    open_questions_template,
    project_overview_template,
    render_manifest,
    roles_readme,
)
from aew.operator import require_operator_attribution
from aew.policy import checks as C
from aew.policy import execution as X
from aew.schemas import validate
from aew.util import dump_yaml, load_yaml, sha256_bytes, sha256_text, utc_now
from aew.workspace import git

if TYPE_CHECKING:
    from aew.engine.first_configuration import FirstConfiguration
    from aew.harness.lead_wait import Cap

AEW_GITIGNORE = "# Rebuildable/runtime data (KC §5.3) and spent redo records.\nlocal/\nstate/txn/\n"
AUTHORITY_CLASSES = ("contracts", "decisions", "schemas", "source", "orientation")
# Both doctor rows share the short ping introduced by #481. The endpoint answers from memory on its own thread
# (review measurement on an idle Windows host: median 0.5 ms, max 8 ms). This is shorter than a Run activation's
# `operator_client.PING_TIMEOUT_S` to keep doctor quick. A slower reply is reported as no answer.
# Rerun doctor to recheck.
DOCTOR_PING_S = 2.0


def _slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9._-]+", "-", name.lower()).strip("-._")
    return slug or "project"


class ProjectAdmin:
    """The project's authority registry, manifest adoption and `aew doctor`."""

    def __init__(self, k: Kernel, *, roles: RolesPort, steering: SteeringPort, archive: ArchivePort,
                 coordination: CoordinationPort) -> None:
        self.k = k
        self.roles = roles
        self.steering = steering
        self.archive = archive
        self.coordination = coordination

    def authority_list(self) -> dict[str, Any]:
        self.k.store.current()  # recovery + integrity
        return {"accepted": self.k.manifest["authority"]["accepted"],
                "candidates": self.k.manifest["authority"]["candidates"]}

    def _rewrite_manifest(self, ctx, manifest: dict[str, Any]) -> None:
        validate("project", manifest, source="updated manifest")
        text = render_manifest(manifest)
        ctx.session.write(MANIFEST, text, immutable=False)
        ctx.state["manifest_sha256"] = sha256_text(text)
        # The new pin's bytes, for the diff the operator's next adoption shows (register E331).
        ctx.after_commit.append(lambda: pinned_copies.keep(self.k.aew_root, text.encode("utf-8")))

    def authority_candidate(self, candidate_id: str) -> dict[str, Any]:
        return self._candidate_subject(self._candidate(self._fresh_manifest(), candidate_id))

    def _candidate_subject(self, candidate: dict[str, Any]) -> dict[str, Any]:
        path = candidate["path"]
        if path.endswith("/"):
            digest = approval.digest(candidate)
            return {"path": path, "kind": "directory", "digest": digest, "ref": f"{path}@record:{digest}"}
        source = self.k.repo_root / path
        try:
            if source.is_file():
                digest = sha256_bytes(source.read_bytes())
                return {"path": path, "kind": "file", "digest": digest, "ref": f"{path}@{digest}"}
        except (FileNotFoundError, IsADirectoryError, PermissionError):
            if source.is_file():
                raise
        digest = approval.digest(candidate)
        return {"path": path, "kind": "file, missing", "digest": digest, "ref": f"{path}@record:{digest}"}

    def _check_decider(self, token: str | None, decided_by: str, authorization: dict[str, str] | None) -> None:
        """An authority decision runs as the Lead's transaction, with its credential, or with none as the operator's own
        at their terminal (register E331), which only an operator decision can be."""
        if decided_by not in {"lead", "operator"}:
            raise UsageError("an authority decision must name lead or operator as the decider")
        require_operator_attribution(decided_by == "operator", authorization, "an authority decision")
        if token is None and decided_by != "operator":
            raise UsageError("a decision recorded as the Lead's needs the Lead credential; the operator's own decision "
                             "(`--decided-by operator`, the default) needs none", reason="lead_credential_required")

    @staticmethod
    def _decider(ctx: TxnContext, token: str | None, decided_by: str,
                 authorization: dict[str, str] | None) -> dict[str, Any]:
        """Who decided, as the record says: the operator's own decision names no Lead actor (register E331)."""
        if token is None:
            return {"kind": "operator", **(authorization or {})}
        return dict(ctx.actor, kind="operator" if decided_by == "operator" else "lead", recorded_by_lead=True,
                    **(authorization or {}))

    def authority_accept(self, *, token: str | None = None, candidate_id: str, klass: str,
                         decided_by: str, reason: str | None = None,
                         authorization: dict[str, str] | None = None,
                         binding: str | None = None) -> dict[str, Any]:
        if klass not in AUTHORITY_CLASSES:
            raise UsageError(f"class must be one of {AUTHORITY_CLASSES}")
        self._check_decider(token, decided_by, authorization)
        with (self.k.lead_txn(token, "authority.accept", reason=reason) if token is not None
              else self.k.operator_txn(authorization, "authority.accept", reason=reason)) as ctx:
            manifest = self._fresh_manifest()
            candidate = self._candidate(manifest, candidate_id)
            if candidate["status"] != "proposed":
                raise IllegalTransition(f"{candidate_id} is already {candidate['status']}")
            path = candidate["path"]
            if path.endswith("/") and not (self.k.repo_root / path).is_dir():
                raise IllegalTransition(f"authority candidate {path} is no longer a directory", path=path)
            ref = path
            subject = self._candidate_subject(candidate)
            approval.compare("authority.accept", path, binding,
                             subject["digest"] if subject["kind"] != "file, missing" else None)
            ref = subject["ref"]
            by = self._decider(ctx, token, decided_by, authorization)
            decision = self.k.new_decision(
                ctx, "authority_acceptance",
                f"Accepted {candidate['path']} as {klass} authority",
                decided_by=by, reason=reason, evidence_refs=[ref],
            )
            candidate["status"] = "accepted"
            manifest["authority"]["accepted"].append(
                {"id": candidate_id, "path": candidate["path"], "class": klass, "decision": decision})
            self._rewrite_manifest(ctx, manifest)
            ctx.summary = f"authority accepted: {candidate['path']} ({klass})"
        return {"ok": True, "decision": decision, "revision": ctx.session.committed_revision}

    def authority_reject(self, *, token: str | None = None, candidate_id: str, decided_by: str,
                         reason: str | None = None, authorization: dict[str, str] | None = None,
                         binding: str | None = None) -> dict[str, Any]:
        self._check_decider(token, decided_by, authorization)
        with (self.k.lead_txn(token, "authority.reject", reason=reason) if token is not None
              else self.k.operator_txn(authorization, "authority.reject", reason=reason)) as ctx:
            manifest = self._fresh_manifest()
            candidate = self._candidate(manifest, candidate_id)
            if candidate["status"] != "proposed":
                raise IllegalTransition(f"{candidate_id} is already {candidate['status']}")
            path = candidate["path"]
            ref = path
            subject = self._candidate_subject(candidate)
            approval.compare("authority.reject", path, binding, subject["digest"])
            ref = subject["ref"]
            by = self._decider(ctx, token, decided_by, authorization)
            decision = self.k.new_decision(ctx, "authority_rejection",
                                         f"Rejected {path} as project authority", reason=reason,
                                         decided_by=by, evidence_refs=[ref])
            candidate["status"] = "rejected"
            self._rewrite_manifest(ctx, manifest)
            ctx.summary = f"authority candidate rejected: {candidate['path']}"
        return {"ok": True, "decision": decision, "revision": ctx.session.committed_revision}

    def manifest_approval(self) -> dict[str, str | None]:
        """The paths and byte SHAs the operator is about to approve."""
        return {rel: f["now"] for rel, f in self.manifest_offer()["files"].items()}

    def manifest_offer(self) -> dict[str, Any]:
        """What an adoption would pin now, from one read of the committed state: each file it would pin, with its pin in
        force (``pinned``: None for a policy file never pinned, or one pinned absent) and its digest now (``now``:
        None for an absent file); every pin in force (``pins``); and whether this is the first pin of the policy
        files. The operator's terminal
        adoption shows each file's diff between the two and binds ``now`` (register E331)."""
        state = self.k.store.current()
        _, current, changed, first_pin = self._manifest_subject(state)
        pins = {**(state.get(POLICY_PINS) or {}), MANIFEST: state["manifest_sha256"]}
        rels = sorted(current) if first_pin else changed
        return {"first_pin": first_pin, "pins": pins,
                "files": {rel: {"pinned": pins.get(rel), "now": current.get(rel)} for rel in rels}}

    def _manifest_subject(
        self, state: dict[str, Any], binding: dict[str, str | None] | None = None,
    ) -> tuple[dict[str, Any], dict[str, str | None], list[str], bool]:
        path = self.k.aew_root / MANIFEST
        raw = path.read_bytes()
        sha = sha256_bytes(raw)
        if binding is not None and MANIFEST in binding:
            approval.compare("manifest.adopt", MANIFEST, binding[MANIFEST], sha)
        manifest = load_yaml(raw.decode("utf-8"), source=str(path))
        validate("project", manifest, source=str(path))
        previous = state.get(POLICY_PINS)
        pins = self._read_policy_pins(manifest, previous or {}, binding)
        current = {MANIFEST: sha, **pins}
        drift = [] if previous is None else sorted(
            rel for rel in previous.keys() | pins.keys() if previous.get(rel) != pins.get(rel)
        )
        changed = ([MANIFEST] if current[MANIFEST] != state["manifest_sha256"] else []) + drift
        return manifest, current, changed, previous is None

    def manifest_adopt(self, *, token: str | None = None, reason: str, authorization: dict[str, str] | None = None,
                       only: list[str] | None = None,
                       binding: dict[str, str | None] | None = None) -> dict[str, Any]:
        """Accept a reviewed manual edit of project.yaml or of the policy files it names by re-pinning them (recorded
        decision). A project whose policy files were never pinned has them pinned here. The operator's decision, always
        confirmed at their own terminal: whoever can edit the policy must not also approve the edit, and a Lead holding
        the raw credential is refused like a Lead session (PR #118 review, finding 1). ``only`` is the switch offer's:
        the exact files it wrote, checked in this transaction, so nothing else that drifted is pinned unseen. With no
        ``token`` it is the operator's own transaction (register E331): no Lead credential, no Lead actor on the
        record, and the seat left to its holder; with one, the Lead transaction the switch offer still runs."""
        require_operator_attribution(True, authorization, "adopting an edit of project.yaml or the policy files")
        # Current Lead authority is checked before any state-dependent answer.
        txn = (self.k.lead_txn(token, "manifest.adopt", reason=reason, _adopting_manifest=True) if token is not None
               else self.k.operator_txn(authorization, "manifest.adopt", reason=reason, _adopting_manifest=True))
        with txn as ctx:
            binding = approval.require_binding("manifest.adopt", "project policy", "approval subject", binding)
            manifest, current, changed, first_pin = self._manifest_subject(ctx.state, binding)
            manifest_sha = current[MANIFEST]
            pins = {rel: sha for rel, sha in current.items() if rel != MANIFEST}
            required = current.keys() if first_pin else set(changed)
            for rel in sorted(required | binding.keys()):
                expected = binding.get(rel)
                actual = current.get(rel)
                if rel not in binding or rel not in required:
                    approval.refuse_change(
                        "manifest.adopt", rel, "adoption set", expected, actual,
                        next_step="Read the changed files again and decide anew.",
                    )
                if rel not in current:
                    approval.compare("manifest.adopt", rel, expected, actual)
            if not changed and not first_pin:
                raise IllegalTransition("project.yaml and the policy files match their pins; nothing to adopt")
            if only is not None and (first_pin or set(changed) != set(only)):
                raise IllegalTransition(f"this adoption is of {', '.join(sorted(only))} only, and "
                                        f"{'no file was ever pinned' if first_pin else ', '.join(changed)} differ; "
                                        "nothing is adopted", reason="other_files_changed", changed=changed)
            what = ", ".join(changed) + (" (policy files pinned for the first time)" if first_pin else "")
            title = f"Adopted {what} at the switch offer" if only is not None \
                else f"Adopted a reviewed manual edit of {what}"
            decision = self.k.new_decision(ctx, "manifest_adoption", title,
                                         reason=reason, decided_by=self._decider(ctx, token, "operator", authorization),
                                         evidence_refs=[f"{rel}@{sha if sha is not None else 'missing'}"
                                                        for rel, sha in sorted((binding or {}).items())])
            ctx.state["manifest_sha256"] = manifest_sha
            ctx.state[POLICY_PINS] = pins
            # The adopted bytes, for the diff the next adoption shows (register E331): kept only if still those bytes.
            ctx.after_commit.append(lambda: pinned_copies.keep_files(self.k.aew_root, current))
            policy = self.k._execution_policy(manifest, pins)[0]
            # An adopted steering default takes effect here only if it is not a raise (M4-E plan v3 §2.1, N1).
            self.steering.on_adopt(ctx, policy)
            # Adopting messaging switched on registers the project (F9-A plan D-39), in this same commit.
            self.coordination.on_adopt(ctx, policy, decision)
            ctx.summary = f"manifest and policy re-pinned: {what}"
        return {"ok": True, "decision": decision, "revision": ctx.session.committed_revision, "adopted": changed}

    def _read_policy_pins(self, manifest: dict[str, Any], current: dict[str, str | None],
                          binding: dict[str, str | None] | None = None) -> dict[str, str | None]:
        """The policy files' pins, each hashed from the same bytes it is validated from: a file that does not parse or
        match its schema is refused, never pinned."""
        names = {rel: name for name, rel in (manifest.get("policy") or {}).items()}
        pins: dict[str, str | None] = {}
        optional = X.policy_path(self.k.aew_root, manifest).relative_to(self.k.aew_root).as_posix()
        for rel in policy_files(manifest):
            path = self.k.aew_root / rel
            raw = path.read_bytes() if path.is_file() else None
            sha = sha256_bytes(raw) if raw is not None else None
            if binding is not None and rel in binding:
                approval.compare("manifest.adopt", rel, binding[rel], sha)
            if raw is None:
                if rel != optional:  # only the execution policy may be absent (PR #118 review, finding 3)
                    raise IntegrityError(f"{AEW_DIR}/{rel} is missing: project.yaml names it as required policy; "
                                         "restore it or change project.yaml before adopting", files=[rel])
                pins[rel] = None
                continue
            name = names.get(rel, "execution")
            if name == "execution" and current.get(rel) == sha:
                X.parse(raw, source=str(path))  # already adopted, so only the in-force checks apply
            else:
                data = check_policy_bytes(name, raw, source=str(path))
                if name == "checks":
                    commit = git.rev_parse(f"refs/heads/{manifest['repository']['authoritative_branch']}",
                                           cwd=self.k.repo_root)
                    C.validate_caches(data, repo=self.k.repo_root, commit=commit, source=str(path))
            pins[rel] = sha
        return pins

    def _fresh_manifest(self) -> dict[str, Any]:
        return load_manifest(self.k.aew_root)

    @staticmethod
    def _candidate(manifest: dict[str, Any], candidate_id: str) -> dict[str, Any]:
        for c in manifest["authority"]["candidates"]:
            if c["id"] == candidate_id:
                return c
        raise NotFound(f"no authority candidate {candidate_id}")

    def _git_drivers_doctor(self) -> tuple[str, str]:
        """Every configured git driver and whether AEW's own git runs it (M4-B review)."""
        drivers: dict[str, dict[str, Any]] = {}
        effective = {d["config"]: d for d in git.configured_drivers(self.k.repo_root)}  # the last definition wins
        for d in effective.values():
            entry = drivers.setdefault(d["driver"], {"kinds": set(), "commands": []})
            entry["kinds"].add(d["kind"])
            if d["key"] in {"clean", "smudge", "process", "command", "textconv", "driver"} and d["value"]:
                entry["commands"].append(f"{d['config']} = `{d['value']}` ({d['origin']})")
        if not drivers:
            return "PASS", "no git filter, diff or merge drivers are configured"
        trusted = git.trusted_drivers()

        def describe(name: str) -> str:
            return f"{name} ({'/'.join(sorted(drivers[name]['kinds']))}: {'; '.join(drivers[name]['commands'])})"
        on = [n for n in sorted(drivers) if n in trusted]
        off = [n for n in sorted(drivers) if n not in trusted]
        listing = (f"AEW's git runs: {', '.join(map(describe, on)) or 'none'}. Switched off (not in "
                   f"containment.trusted_git_drivers): {', '.join(map(describe, off)) or 'none'}")
        risky = [n for n in on for c in drivers[n]["commands"]
                 if (cmd := c.split("`")[1].split()[0] if "`" in c else "") and not Path(cmd).is_absolute()
                 and ("/" in cmd or "\\" in cmd)]
        if risky:
            return "WARN", (f"trusted driver(s) {sorted(set(risky))} run a program by a relative path, which resolves "
                            "inside the repository where agents can edit it: point them at an installed program. "
                            + listing)
        commit = self.k.authoritative_commit()
        try:
            needed = git.untrusted_filters(self.k.repo_root, commit) if commit else []
        except AEWError:
            needed = []
        if needed:
            path = X.policy_path(self.k.aew_root, self.k.manifest)
            inside = path.is_relative_to(self.k.repo_root)
            shown = path.relative_to(self.k.repo_root).as_posix() if inside else str(path)
            return "FAIL", git.untrusted_filters_message(needed, shown, from_doctor=True)
        return "PASS", listing

    def _probe_operator_endpoint(self) -> tuple[dict[str, Any] | None, str | None]:
        """One bounded ping of a live process, shared by doctor's endpoint and Run checks."""
        from aew.harness import operator_client

        if not operator_client.status(self.k.aew_root).get("running"):
            return None, steering_mod.ENDPOINT_DOWN
        try:
            return operator_client.ping(self.k.aew_root, timeout_s=DOCTOR_PING_S), None
        except PermissionDenied as exc:
            return None, exc.message
        except AEWError as exc:
            return None, steering_mod.endpoint_silent(exc.message)

    def _endpoint_doctor(self, state: dict[str, Any], info: dict[str, Any] | None, problem: str | None,
                         *, configured: bool) -> tuple[str, str]:
        """Report endpoint health and the same-uid residuals of its dev guarantee (M4-E plan v3 §2.1)."""
        if info is None:
            if problem == steering_mod.ENDPOINT_DOWN and not configured:
                return "PASS", "not running (steering is not configured; the endpoint is needed only to raise it)"
            assert problem is not None
            return "WARN", problem
        host = state["lead"].get("host_uid")
        same = host is None or host == info.get("uid")
        return "WARN", (f"running (pid {info['pid']}), guarantee {info['guarantee']}: not A1/F18 production authority "
                        f"until F18.6{' (the Lead host runs as the same uid)' if same and host is not None else ''}; "
                        f"process dumpable: {info.get('dumpable')}; same-uid residuals: "
                        + "; ".join(info.get("residuals") or []))

    def run_problems(self, state: dict[str, Any], *, endpoint: str | None) -> list[str]:
        """Run readiness for the adopted policy, current seat, and caller's endpoint observation."""
        seat_held = state["lead"]["status"] != "vacant"
        try:
            policy, _ = self.k.execution_policy()
        except Exception as exc:  # noqa: BLE001  reported as Run's problem, and by policy:execution in doctor
            unreadable = f"the execution policy cannot be read: {getattr(exc, 'code', type(exc).__name__)}: {exc}"
            return [p for p in ([] if seat_held else [steering_mod.SEAT_VACANT]) + [unreadable, endpoint] if p]
        return steering_mod.run_problems(policy, seat_held=seat_held, endpoint=endpoint)

    def _run_ready_doctor(self, state: dict[str, Any], endpoint: str | None, *, configured: bool) -> tuple[str, str]:
        """Whether a raise to Run would be accepted and could act, using doctor's shared endpoint probe."""
        if not configured:
            return "PASS", "steering is not configured: Run is not available until the policy names `steering.mode`"
        problems = self.run_problems(state, endpoint=endpoint)
        if problems:
            return "WARN", "Run is not ready: " + "; ".join(f"({i}) {p}" for i, p in enumerate(problems, 1))
        try:
            policy, _ = self.k.execution_policy()
        except Exception:  # noqa: BLE001 (unreachable: an unreadable policy is a problem above)
            policy = None
        return "PASS", ("Run is ready: a Lead holds the seat, the notifier can deliver as judged in this terminal's "
                        f"environment ({steering_mod.notifier_check(policy)}), every profile routing can pick has a "
                        "deadline_s, and the operator endpoint answers a ping; the operator raises it with "
                        "`aew lead mode raise run`")

    def doctor_checks(self) -> list[dict[str, str]]:
        checks: list[dict[str, str]] = []

        def add(name: str, status: str, detail: str) -> None:
            checks.append({"check": name, "status": status, "detail": detail})

        try:
            state = self.k.store.current()
            add("control-state", "PASS", f"revision {state['revision']}, checksum and schema valid")
        except Exception as exc:  # report, never crash
            add("control-state", "FAIL", f"{getattr(exc, 'code', type(exc).__name__)}: {exc}")
            return checks
        wide = self.k.store.mode_problems()  # the store is owner-only; None where there are no such modes (Windows)
        if wide is not None and self.k.store.modes_kept is False:  # said once, not for every path (review of #256, F1)
            add("store-modes", "WARN", "the file system that holds the store keeps no permission bits (`chmod` "
                "changes nothing there), so AEW cannot make the store owner-only, and other accounts on this host may "
                "read it. Keep the project on a file system that keeps them (ext4 or xfs; under WSL, a Linux path, or "
                "a Windows drive mounted with `metadata`)")
        elif wide is not None:
            add("store-modes", "WARN" if wide else "PASS",
                f"{len(wide)} path(s) in the store are not owner-only, so accounts other than yours may read them: "
                f"{', '.join(wide[:5])}{' ...' if len(wide) > 5 else ''}. AEW writes the store owner-only "
                f"({STORE_FILE_MODE:04o} files, {STORE_DIR_MODE:04o} directories); narrow them with "
                "`chmod -R go-rwx .aew/state` (a path owned by another account needs that account, or `chown`)"
                if wide else
                "every path in the store is owner-only (no group or other permission bits)")
        try:
            _ = self.k.manifest
            add("manifest", "PASS", "project.yaml parses and matches its schema")
        except Exception as exc:
            add("manifest", "FAIL", f"{getattr(exc, 'code', type(exc).__name__)}: {exc}")
            return checks
        add("manifest-pin", "PASS" if self.k.manifest_pin_ok(state) else "FAIL",
            "project.yaml matches its pinned hash" if self.k.manifest_pin_ok(state)
            else f".aew/project.yaml modified outside AEW; the operator reviews it, then runs {K.MANIFEST_ADOPT}")
        drift = self.k.policy_pin_drift(state)
        if drift is None:
            add("policy-pin", "WARN",
                "the policy files under .aew/ are not pinned (a project initialized before the pin). "
                f"The operator reviews them, then runs {K.MANIFEST_ADOPT} to pin them")
        else:
            add("policy-pin", "FAIL" if drift else "PASS",
                f"modified outside AEW: {', '.join(f'.aew/{rel}' for rel in drift)}; "
                f"the operator reviews them, then runs {K.MANIFEST_ADOPT}"
                if drift else "the policy files match their pinned hashes")
        for name in ("guardrails", "checks", "gates"):
            try:
                self.k.policy(name)
                add(f"policy:{name}", "PASS", "valid")
            except Exception as exc:
                add(f"policy:{name}", "FAIL", str(exc))
        found = self.roles.policy_problems()
        add("policy:consistency", "FAIL" if found else "PASS",
            " ".join(found) if found else "gates, checks and role cards agree")
        try:  # ITEMS 55: units stuck on an inherited gate that can never be satisfied, and the route that repairs them
            add("gates:satisfiable", *gate_ops.doctor(state, self.roles.gate_catalogue()))
        except AEWError as exc:  # an invalid policy or catalogue is reported above
            add("gates:satisfiable", "FAIL", f"{exc.code}: {exc}")
        try:
            execution, _ = self.k.execution_policy()
            if execution is None or not execution["configured"]:
                add("policy:execution", "WARN", "execution policy unconfigured: harness launch is refused until "
                    f"{X.REL_PATH} is configured (or the Lead pins --profile/--model on dispatch)")
            else:
                add("policy:execution", "PASS", f"configured; default profile {execution['routing']['default']}")
        except Exception as exc:
            add("policy:execution", "FAIL", _with_violations(exc))
        else:
            checks += readiness_checks(execution)
        # F25 (the cost and usage ledger design v0.2 R4, R6): the price table, the snapshots usage records name (the
        # hot state and the recent ring: a bounded read; `aew usage show --all` covers the whole archive), and the
        # hot runs' copy state.
        add("policy:pricing", *usage_ops.pricing_doctor(self.k.manifest, self.k.pricing))
        try:
            recent = [b for r in state.get("recent") or [] if (b := self.archive.bundle(state, r["id"])) is not None]
            add("pricing-snapshots", *usage_ops.snapshot_doctor(state, self.k.aew_root, recent))
        except Exception as exc:  # report, never crash
            add("pricing-snapshots", "FAIL", f"{getattr(exc, 'code', type(exc).__name__)}: {exc}")
        add("usage-ledger", *usage_ops.ledger_doctor(state, usage_ops.Reader(self.k.aew_root, None)))
        from aew.harness import containment
        try:
            policy_now = self.k.execution_policy()[0]
        except Exception:
            policy_now = None
        # The actual guarantee, probed live and never implied (AEW-INV-ISO-001, M4-B). Its sandbox also checks the
        # capability register's tools inside and records what it found, which the capability lines then read.
        for name, status, detail in containment.doctor_checks(policy_now, K.CONTAINMENT_NOTE,
                                                                project=self.k.repo_root):
            add(name, status, detail)
        add("git-drivers", *self._git_drivers_doctor())
        from aew.engine.coverage import checks_at_pin, doctor_rows

        checks_policy: dict[str, Any] | None = None
        declaration_pin: dict[str, Any] | None = None
        try:
            checks_policy, declaration_pin = checks_at_pin(self.k)
            unconfigured = [k for k, v in checks_policy["checks"].items() if not v.get("configured")]
            if unconfigured:
                add("checks-configured", "WARN",
                    f"unconfigured checks {unconfigured}: gates requiring them stay blocked")
            else:
                add("checks-configured", "PASS", "all declared checks configured")
        except Exception as exc:  # report, never crash
            checks_policy = None
            add("checks-configured", "FAIL", f"{getattr(exc, 'code', type(exc).__name__)}: {exc}")
        try:
            cap = mutating_cap(self.k.policy("gates"))
            add("mutating-concurrency", "PASS",
                f"{cap}: up to {cap} mutating Ticket(s) hold a live workspace at once, each in its own worktree; "
                "integration stays serialized (gates.yaml mutating_concurrency)")
        except Exception as exc:  # report, never crash
            add("mutating-concurrency", "FAIL", f"{getattr(exc, 'code', type(exc).__name__)}: {exc}")
        if checks_policy is not None:  # the project's CI declaration, in a guard of its own: its error is reported
            try:
                declaration = declaration_pin["declaration"] if declaration_pin else {}
                for status, detail in doctor_rows(checks_policy, declaration, self.k.repo_root):
                    add("checks-configured", status, detail)
            except Exception as exc:  # noqa: BLE001 (report, never crash)
                add("checks-configured", "WARN", "the project's CI declaration was not checked: "
                    f"{getattr(exc, 'code', type(exc).__name__)}: {exc}")
        from aew.engine import log_compact
        add("transition-log", *log_compact.window_status(self.k.aew_root, state["revision"]))  # ADR-0012 D6
        lead = state["lead"]
        add("lead", "PASS" if lead["status"] == "active" else "WARN",
            f"{lead['status']} (generation {lead['generation']})")
        seat_row = seat_doctor(lead)  # register E384: a seat held by a session that is gone names it and the fix
        if seat_row is not None:
            add("lead-seat", *seat_row)
        try:
            configured = self.steering.policy_default() is not None
        except Exception:  # noqa: BLE001 (an unreadable policy is reported above)
            configured = False
        configured = configured or "steering" in state
        endpoint_info, endpoint_problem = self._probe_operator_endpoint()
        add("operator-endpoint", *self._endpoint_doctor(state, endpoint_info, endpoint_problem, configured=configured))
        add("steering:run-ready", *self._run_ready_doctor(state, endpoint_problem, configured=configured))
        try:  # absent where messaging was never enabled and no thread exists (F9-A: off means absent)
            coordination = self.coordination.doctor_check(state)
        except Exception as exc:  # report, never crash
            coordination = ("FAIL", f"{getattr(exc, 'code', type(exc).__name__)}: {exc}")
        if coordination is not None:
            add("coordination", *coordination)
        proposed = [c["id"] for c in self.k.manifest["authority"]["candidates"] if c["status"] == "proposed"]
        if proposed:
            add("authority", "WARN", f"unclassified authority candidates: {proposed}")
        return checks


def _with_violations(exc: Exception) -> str:
    """An error's message with the violations it lists, so a doctor line names the field and the fix."""
    found = (getattr(exc, "details", None) or {}).get("violations")
    return str(exc) + (": " + "; ".join(map(str, found)) if isinstance(found, list) and found else "")


class Engine:
    """The facade over the Engine's collaborators; see the module docstring."""

    def __init__(self, repo_root: Path, aew_root: Path) -> None:
        k = self._k = Kernel(repo_root, aew_root)
        hooks, guards, kinds = StateHooks(), GuardTable(), KindRegistry()
        self._archive = archive = Archive(k)
        # Coordination messages (F9-A): recording commits nothing; sealing joins the finalizers and the direct paths.
        self._coordination = coordination = Coordination(k, archive=archive)
        self._units = units = WorkUnits(k, hooks=hooks, guards=guards, archive=archive)
        self._requirement_intake = RequirementIntake(k, archive=archive)
        self._history = history = HistoryCommands(k, units=units, archive=archive, coordination=coordination)
        self._roles = roles = Roles(k, units=units)
        self._invocations = invocations = Invocations(k, roles=roles, coordination=coordination)
        self._queue = queue = Queue(k, invocations=invocations)
        self._inputs = inputs = Inputs(k)
        self._packs = packs = ContextPacks(k, units=units, archive=archive)
        self._gates = gates = Gates(k, units=units, roles=roles, invocations=invocations, kinds=kinds, guards=guards,
                                    archive=archive, coordination=coordination)
        self._dispatch = dispatch = Dispatch(k)
        self._assurance = assurance = Assurance(k, gates=gates)
        self._scope = scope = ScopeCorrections(k, units=units, gates=gates, assurance=assurance,
                                                coordination=coordination)  # register E126
        self._gate_repair = gate_repair = GateRepair(k, units=units, roles=roles)  # ITEMS 55
        self._work = work = WorkCommands(k, units=units, roles=roles, invocations=invocations, archive=archive,
                                         coordination=coordination)
        self._assignment = assignment = Assignment(k, units=units, roles=roles, invocations=invocations,
                                                   inputs=inputs, packs=packs, dispatch=dispatch)
        self._nm = nm = NonMutating(k, units=units, roles=roles, invocations=invocations, inputs=inputs, packs=packs,
                                    gates=gates, work=work, archive=archive, dispatch=dispatch)
        self._consults = Consults(k, units=units, roles=roles, work=work, nm=nm)  # the Lead's consult (A-58 CL-R03)
        self._hierarchy = hierarchy = Hierarchy(k, units=units, roles=roles, invocations=invocations, inputs=inputs,
                                                gates=gates, nm=nm, archive=archive, history=history,
                                                dispatch=dispatch)
        self._evidence = evidence = EvidenceCommands(k, units=units, roles=roles, invocations=invocations,
                                                     inputs=inputs, packs=packs, gates=gates, nm=nm, kinds=kinds,
                                                     archive=archive, dispatch=dispatch, queue=queue,
                                                     coordination=coordination)
        self._integration = integration = Integration(k, units=units, invocations=invocations, gates=gates,
                                                      dispatch=dispatch, queue=queue)
        queue.legal = integration.require_legal
        # M4-E E6a: a VALIDATED entry's fresh lease is the `integrate.prepare` decision's, and each grant's custody
        # worker is started by the granting process right after its commit.
        queue.decide = dispatch.decide

        def spawn(custodian: str, credential: str) -> None:
            spawn_worker(k.repo_root, k.aew_root, custodian, credential)

        queue.spawn = spawn
        self._validation = Validation(k, units=units, invocations=invocations, gates=gates, queue=queue)
        self._custody = Custody(k, units=units, gates=gates, queue=queue, validation=self._validation,
                                mode=integration.validation_mode)
        self._harness = harness = Harness(k, invocations=invocations, packs=packs, gates=gates, archive=archive,
                                          dispatch=dispatch, coordination=coordination)
        self._lead = lead = Lead(k, archive=archive, queue=queue, coordination=coordination)
        self._views = views = StatusViews(k)
        self._usage = UsageReads(k, archive=archive)  # the ledger's read surfaces (F25 R9)
        self._reports = Reports(k)
        self._resume = resume = Resume(k, units=units, roles=roles, inputs=inputs, gates=gates, hierarchy=hierarchy,
                                       lead=lead, views=views, harness=harness, history=history, kinds=kinds,
                                       coordination=coordination)
        self._steering = steering = Steering(k)
        self._configuration = Configuration(k)  # the configuration read projection (F46.1)
        self._project = ProjectAdmin(k, roles=roles, steering=steering, archive=archive, coordination=coordination)
        self._migration = Migration(k, hierarchy=hierarchy, archive=archive, coordination=coordination,
                                    steering=steering)
        # Dispositions and the anomaly record (M4-E E5b; plan v3 §2.4).
        self._dispositions = dispositions = Dispositions(k, gates=gates, archive=archive, views=views)
        self._stages = stages = StageIntents(
            k, archive=archive, obligations=lambda state, wid: gates.gate_context(state, wid)["obligations"],
            automation_guard=check_stage_admission, run_evidence=invocations.run_evidence_binding)
        # The seams, in their documented order (tests/unit/test_engine_composition.py pins them).
        hooks.before.append(integration.before_state_change)
        hooks.after.extend([invocations.on_state_change, integration.on_state_change])
        guards.register_all(units.guard_registrations())
        guards.register_all(gates.guard_registrations())
        guards.register_all(nm.guard_registrations())
        for owner in (gates, evidence, nm, hierarchy, resume):
            kinds.register_all(owner.kind_registrations())
        kinds.require_complete()
        # M4-A: every dispatch entrypoint's guards, by the collaborator that owns each check.
        self._plan_assurance = plan_assurance = PlanAssurance(k)
        for owner in (assignment, nm, evidence, hierarchy, harness, assurance, gate_repair, integration, queue,
                      self._requirement_intake, plan_assurance):
            dispatch.register_all(owner.dispatch_guards())
        dispatch.require_complete()
        # M4-E E4: the migrated transition and ingest guards, each the query its own execute path calls first.
        self._guard_queries = queries = GuardQueries(dispatch.decide)
        queries.register("work.transition", units.transition_query)
        queries.register("review.ingest", evidence.review_ingest_query)
        queries.register("evidence.ingest", nm.evidence_ingest_query)
        queries.register("work.create", work.create_query)
        queries.register("plan.propose", work.propose_query)
        queries.register("work.gate_replace", gate_repair.replace_query)
        queries.register("work.scope_add", scope.add_query)
        queries.register("verify.ingest", evidence.scoped_verify_query("ticket"))
        queries.register("integrate.prepare", integration.prepare_query)
        queries.register("verify.ingest.integration", evidence.scoped_verify_query("integration"))
        queries.register("integrate.publish", integration.publish_query)
        # The dispatch check first (a new invocation or run needs an allowed decision), then the integration queue
        # (M4-D: entries follow their Tickets, a dead custodian marks its lease for reconciliation), then archival
        # (ADR-0011: finished work leaves the hot state, with its retired queue entries; plan R6). The usage copy
        # (F25 R5) runs just before archival, so a bundle carries every run's usage into the cold state. The stage
        # journal comes first (M4-E E3): a stage step is refused for what it is (STALE_POLICY, a stale owner) before
        # any other finalizer judges the commit, and a completed stage's record is on its unit before archival. The
        # coordination seal (F9-A plan D-16) runs after every finalizer that can end an invocation (the queue's ends a
        # custodian and its children) and immediately before archival, so a seal's pointer is on its unit when
        # archival bundles it; a finalizer added later that can end an invocation goes before it.
        # The anomaly record (M4-E E5b) runs before the seal: it only adds what is signalled to the hot state, ends
        # nothing, and reads the contradictions of the committed state the transaction starts from.
        k.finalizers.steps.extend([stages.finalize, dispatch.finalize, queue.finalize, self._validation.finalize,
                                   usage_ops.UsageCopy(k.aew_root, k.pricing).finalize, dispositions.finalize,
                                   coordination.finalize, archive.finalize])
        # A Lead transaction refused with a recorded signal (WORKSPACE_MUTATED, OBSERVATION_MUTATED) records it.
        k.refusal_hooks.append(dispositions.record_refusal)
        # Session.commit's seal check seals a missed ending through it (D-16, R3).
        k.store.seal = coordination.seal_ending
        k.archived_credential = archive.archived_credential  # an archived credential stays stale authority (R7)

    @classmethod
    def discover(cls, start: Path) -> Engine:
        """The Engine of the authoritative project for ``start`` (``Kernel.locate``)."""
        return cls(*Kernel.locate(start))

    @classmethod
    def initialize(
        cls,
        repo_root: Path,
        *,
        project_id: str | None = None,
        name: str | None = None,
        branch: str | None = None,
        workspaces_root: str | None = None,
        first_configuration: FirstConfiguration | None = None,
    ) -> Engine:
        repo_root = repo_root.resolve()
        top = git.toplevel(repo_root)
        if top is None or top.resolve() != repo_root:
            raise UsageError(f"{repo_root} is not the top level of a git repository")
        if git.is_linked_worktree(repo_root):
            raise UsageError("initialize AEW in the main worktree, not a linked worktree")
        aew_root = repo_root / AEW_DIR
        if (aew_root / "state" / "control.yaml").exists():
            from aew.engine.first_configuration import already_initialized  # only this refusal needs its tables

            raise IntegrityError(already_initialized(aew_root))
        branch = branch or git.current_branch(repo_root)
        if not branch:
            raise UsageError("HEAD is detached; pass --branch to name the authoritative branch")
        project_id = project_id or _slug(repo_root.name)
        name = name or repo_root.name
        workspaces_root = workspaces_root or f"../.aew-workspaces/{project_id}"

        manifest = default_manifest(project_id, name, branch, workspaces_root)
        from aew.engine.usage_ops import bundled_table  # local: usage_ops is the ledger's, read only here at init

        table = bundled_table()
        if table is None:  # the design's §11: a project may have no table, and nothing optional fails init
            del manifest["policy"]["pricing"]
        candidates = discovery.discover_candidates(repo_root)
        manifest["authority"]["candidates"] = candidates
        validate("project", manifest, source="new manifest")
        manifest_text = render_manifest(manifest)
        files = {
            MANIFEST: manifest_text,
            ".gitignore": AEW_GITIGNORE,
            "knowledge/PROJECT.md": project_overview_template(name),
            "knowledge/OPEN-QUESTIONS.md": open_questions_template() + discovery.open_questions_for(candidates),
            "policy/guardrails.yaml": dump_yaml(DEFAULT_GUARDRAILS),
            "policy/checks.yaml": dump_yaml(DEFAULT_CHECKS),
            "policy/gates.yaml": dump_yaml(DEFAULT_GATES),
            "policy/pricing.yaml": (table or b"").decode("utf-8"),
            X.REL_PATH: X.TEMPLATE,
            "roles/README.md": roles_readme(),
        }
        if table is None:
            del files["policy/pricing.yaml"]
        if first_configuration is not None:  # written before the pin, so checked before the pin (register E119)
            files.update(first_configuration.files())
            names = {rel: name for name, rel in manifest["policy"].items()}
            for rel in policy_files(manifest):
                if rel in files:  # the bytes that are pinned below, checked as an adoption would check them
                    source = f"{AEW_DIR}/{rel}"
                    logical_name = names.get(rel, "execution")
                    data = check_policy_bytes(logical_name, files[rel].encode("utf-8"), source=source)
                    if logical_name == "checks":
                        commit = git.rev_parse(f"refs/heads/{branch}", cwd=repo_root)
                        C.validate_caches(data, repo=repo_root, commit=commit, source=source)
        state = {
            "schema": "aew/control/v2",
            "project_id": project_id,
            "spec_set": SPEC_SET,
            "revision": 0,
            "manifest_sha256": sha256_text(manifest_text),
            POLICY_PINS: {rel: sha256_text(files[rel]) if rel in files else None for rel in policy_files(manifest)},
            "lead": {"schema": "aew/lead/v1", "status": "vacant", "generation": 0, "session_label": None,
                     "token_id": None, "acquired_at": None, "handoff": None},
            "tokens": {},
            "counters": {"ticket": 0, "story": 0, "epic": 0, "invocation": 0, "decision": 0, "handoff": 0},
            "latest_handoff": None,
            "next_action": None,
            "work": {},
            "invocations": {},
            "cold": {"root": history_manifest.empty_root()},  # ADR-0011: finished work is archived here
            "last_transition": {
                "revision": 0, "at": utc_now(), "actor": {"kind": "operator", "command": "aew init"},
                "op": "init", "summary": f"AEW project '{project_id}' initialized", "reason": None,
                "refs": [], "txn": None,
            },
        }
        # The pinned policy's steering default is recorded where the pin is first written, as adopt and migrate record
        # theirs, so a later adopt acts only on a real change of it (#432's merge check, M1).
        raws = {rel: files[rel].encode("utf-8") if rel in files else None for rel in policy_files(manifest)}
        rel = (manifest.get("policy") or {}).get("execution") or X.REL_PATH
        raw = raws.get(rel)
        policy = X.parse(raw, source=f"{AEW_DIR}/{rel}") if raw is not None else None
        Coordination.register_at_init(state, policy)
        files.update(steering_mod.seed_at_init(state, policy, policy_digests_of(manifest, raws, aew_root)))
        ControlStore(aew_root).create(state, files)
        pinned_copies.keep_files(aew_root, {MANIFEST: state["manifest_sha256"], **state[POLICY_PINS]})  # register E331
        return cls(repo_root, aew_root)

    # ------------------------------------------------------------------ delegation (one owner per operation)

    @property
    def repo_root(self) -> Path:
        return self._k.repo_root

    @property
    def aew_root(self) -> Path:
        return self._k.aew_root

    @property
    def store(self) -> ControlStore:
        return self._k.store

    @property
    def authoritative_branch(self) -> Any:
        return self._k.authoritative_branch

    def authoritative_commit(self) -> str | None:
        return self._k.authoritative_commit()

    def workspaces_root(self) -> Path:
        return self._k.workspaces_root()

    def authority_accept(self, *, token: str | None = None, candidate_id: str, klass: str, decided_by: str,
                         reason: str | None = None, authorization: dict[str, str] | None = None,
                         binding: str | None = None) -> dict[str, Any]:
        return self._project.authority_accept(token=token, candidate_id=candidate_id,
                                              klass=klass, decided_by=decided_by, reason=reason,
                                              authorization=authorization, binding=binding)

    def authority_candidate(self, candidate_id: str) -> dict[str, Any]:
        return self._project.authority_candidate(candidate_id)

    def authority_list(self) -> dict[str, Any]:
        return self._project.authority_list()

    def authority_reject(self, *, token: str | None = None, candidate_id: str, decided_by: str,
                         reason: str | None = None, authorization: dict[str, str] | None = None,
                         binding: str | None = None) -> dict[str, Any]:
        return self._project.authority_reject(token=token, candidate_id=candidate_id,
                                              decided_by=decided_by, reason=reason, authorization=authorization,
                                              binding=binding)

    def check_manifest_pin(self, state: dict[str, Any]) -> None:
        return self._k.check_manifest_pin(state)

    def check_run(self, *, invocation_token: str, check_id: str, env: dict[str, str] | None = None,
                  layout: Any = None, trees: Any = None, ending: Any = None,
                  label: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._evidence.check_run(invocation_token=invocation_token, check_id=check_id, env=env, layout=layout,
                                        trees=trees, ending=ending, label=label)

    def checkpoint(self, *, token: str, note: str = "", next_action: str | None = None) -> dict[str,
                   Any]:
        return self._resume.checkpoint(token=token, note=note, next_action=next_action)

    def report_write(self, *, token: str, title: str, body: str,
                     session_id: str | None = None) -> dict[str, Any]:
        return self._reports.write(token=token, title=title, body=body, session_id=session_id)

    def report_show(self, report_id: str) -> dict[str, str]:
        return self._reports.show(report_id)

    def classify_parent_verification(self, *, token: str, work_id: str, classification: str,
                                     reason: str, binding: str | None = None) -> dict[str, Any]:
        return self._hierarchy.classify_parent_verification(token=token, work_id=work_id,
                                                            classification=classification, reason=reason,
                                                            binding=binding)

    def context_pack(self, inv_id: str) -> dict[str, Any]:
        return self._packs.context_pack(inv_id)

    def context_show(self, inv_id: str, section: str | None = None) -> str:
        return self._packs.context_show(inv_id, section)

    def dispatch_binding_problem(self, state: dict[str, Any], work_id: str) -> dict[str, Any] | None:
        return self._units.dispatch_binding_problem(state, work_id)

    def doctor_checks(self) -> list[dict[str, str]]:
        return self._project.doctor_checks()

    def configuration(self, document: str | None = None, *, observed_in: str = CLI_ENVIRONMENT,
                      env: Mapping[str, str] | None = None) -> dict[str, Any]:
        return self._configuration.configuration(document, observed_in=observed_in, env=env)

    def evidence_gate_context(self, state: dict[str, Any], work_id: str) -> dict[str, Any]:
        return self._gates.evidence_gate_context(state, work_id)

    def consult_start(self, *, token: str, card: str, question: str, paths: list[str] | None = None,
                      profile: str | None = None, launch: bool = False) -> dict[str, Any]:
        return self._consults.consult_start(token=token, card=card, question=question, paths=paths, profile=profile,
                                            launch=launch)

    def consult_show(self, *, token: str, work_id: str) -> dict[str, Any]:
        return self._consults.consult_show(token=token, work_id=work_id)

    def evidence_ingest(self, *, token: str, work_id: str, evidence_id: str) -> dict[str, Any]:
        return self._nm.evidence_ingest(token=token, work_id=work_id, evidence_id=evidence_id)

    def execution_policy(self) -> tuple[dict[str, Any] | None, str | None]:
        return self._k.execution_policy()

    def gate_context(self, state: dict[str, Any], work_id: str) -> dict[str, Any]:
        return self._gates.gate_context(state, work_id)

    def stage_fit(self, state: dict[str, Any], work_id: str) -> transitions.Fit | None:
        """What a stage may be named for on this Ticket now (E130): see ``transitions.stage_for``."""
        return self._gates.stage_fit(state, work_id)

    def guard_query(self, primitive: str, work_id: str | None, args: dict[str, Any] | None = None, *,
                    state: dict[str, Any] | None = None) -> dict[str, Any]:
        """Whether ``primitive`` with ``args`` is legal now (AVAILABLE, BLOCKED or UNKNOWN), asked of the guard its own
        commit evaluates (M4-E E4; ``aew.engine.guards``). ``state`` defaults to the committed state; a stage's
        availability passes the state a later step would see. The query records what it found in ``args``."""
        state = self._k.store.current() if state is None else state
        return self._guard_queries.answer(state, primitive, work_id, {} if args is None else args)

    def gate_memo(self) -> AbstractContextManager[None]:
        """Within this block, a gate context asked again of the same control state is reused (a read-only answer)."""
        return self._gates.memo()

    def validation_mode(self, work_id: str | None, *, state: dict[str, Any] | None = None) -> str | None:
        """The Ticket's resolved post-integration validation mode (``checks`` or ``verifier``), or None."""
        return self._integration.validation_mode(self._k.store.current() if state is None else state, work_id or "")

    def candidate_overlay(self, state: dict[str, Any], work_id: str) -> dict[str, Any] | None:
        """A copy of ``state`` with ``work_id``'s integration candidate prepared under its entry's lease, as a later
        stage step's guard takes it produced (M4-E E4b): None when no lease could be granted on it."""
        return self._integration.candidate_overlay(state, work_id)

    def validation_overlay(self, state: dict[str, Any], work_id: str, evidence_id: str) -> dict[str, Any] | None:
        """A copy of ``state`` with ``work_id``'s integration verification ``evidence_id`` accepted under a live
        lease, as `integration_publish`'s publish step takes it produced (M4-E E6a): None when no lease could be
        granted."""
        return self._integration.validation_overlay(state, work_id, evidence_id)

    def stage_cards(self, work_id: str | None, slot: str, *, state: dict[str, Any] | None = None) -> dict[str, Any]:
        """The cards a request stage launches for ``work_id``'s ``slot`` now (M4-E E5b; ``Roles.planned_cards``)."""
        state = self._k.store.current() if state is None else state
        unit = self._units.unit(state, work_id or "")
        if unit["kind"] != "ticket" or not unit.get("mutating"):  # a request stage is a mutating Ticket's
            return {"cards": [], "unresolved": []}
        return self._roles.planned_cards(state, work_id or "", slot, self._gates.gate_context(state, work_id or ""))

    def guard_queries(self) -> list[str]:
        """The primitives whose guard is migrated to a query (beyond the dispatch decisions)."""
        return self._guard_queries.migrated()

    def dispatch_explain(self, work_id: str, *, entrypoint: str | None = None, role: str | None = None,
                         card: str | None = None, scope: str = "ticket",
                         invocation: str | None = None) -> dict[str, Any]:
        """The dispatch decision the named (or the unit's next) dispatch would get now: the same predicate the
        dispatch evaluates in its own transaction (M4-A)."""
        state = self._k.store.current()
        if invocation is None and not work_id:
            raise UsageError("name a work unit, or --invocation for a harness launch")
        if invocation is not None:
            inv = state["invocations"].get(invocation)
            if inv is None:
                raise NotFound(f"no invocation {invocation}")
            return self._dispatch.explain("harness.launch", inv["work_unit"], invocation=invocation)
        unit = self._units.unit(state, work_id)
        name = entrypoint or self._next_entrypoint(unit)
        return self._dispatch.explain(name, work_id, role=role, card_id=card, scope=scope)

    @staticmethod
    def _next_entrypoint(unit: dict[str, Any]) -> str:
        if unit["kind"] != "ticket":
            return "invoke.create.parent"
        if not unit.get("mutating"):
            return "work.dispatch" if unit["state"] in {"READY", "BLOCKED"} else (
                "work.redispatch" if unit["state"] in {"ASSIGNED", "RUNNING"} else "invoke.create.non_mutating")
        return "work.assign" if unit["state"] in {"READY", "BLOCKED"} else "invoke.create.mutating"

    def plan_lint(self, work_id: str, *, revision: int | None = None) -> dict[str, Any]:
        """Deterministic plan lint (v0.4 §18) of a Ticket's accepted plan, or of the named revision."""
        state = self._k.store.current()
        unit = self._units.unit(state, work_id)
        if unit["kind"] != "ticket":
            if revision is not None:
                raise UsageError("a parent's plan lint reads its children; it takes no --revision")
            return self._parent_lint(state, work_id)
        plans = {p["revision"]: p for p in unit.get("plans") or []}
        chosen = plans.get(revision) if revision is not None else plans.get((unit.get("plan") or {}).get("accepted"))
        if revision is not None and chosen is None:
            raise NotFound(f"{work_id} has no plan revision {revision}")
        from aew.engine import assurance as A
        from aew.knowledge.records import read_record

        affected = list(read_record(self._k.aew_root / chosen["path"], "plan").meta.get("affected_paths") or []) \
            if chosen else []
        findings = A.plan_lint(meta=self._gates.record_meta(unit), affected=affected,
                               guardrails=self._k.policy("guardrails"), checks=self._k.policy("checks"),
                               mutating=bool(unit.get("mutating")))
        return {"ok": True, "work_id": work_id, "revision": chosen["revision"] if chosen else None,
                "clean": not findings, "errors": [f for f in findings if f["severity"] == "error"],
                "warnings": [f for f in findings if f["severity"] == "warning"]}

    def _parent_lint(self, state: dict[str, Any], work_id: str) -> dict[str, Any]:
        """A Story's or Epic's decomposition lint, warnings only: requirement coverage from the children's traces, and,
        among the children of each one parent at or below it, open mutating Tickets whose accepted plans can name a
        common path while no dependency orders them. Tickets under different parents are not compared. An open
        mutating child with no accepted plan, or whose plan names no affected paths, is reported as unknown when it
        has an open mutating sibling."""
        from aew.engine import assurance as A
        from aew.engine import hierarchy as H
        from aew.knowledge.records import read_record

        findings = self._requirement_intake.decomposition_findings(state, work_id)
        fold = self._assurance.case_insensitive()
        for parent in [work_id, *H.descendants(state, work_id)]:
            affected: dict[str, list[str]] = {}
            unknown: list[str] = []
            for child in H.children(state, parent):
                unit = state["work"][child]
                if unit["kind"] != "ticket" or not unit.get("mutating") or unit["state"] in H.TERMINAL:
                    continue
                accepted = (unit.get("plan") or {}).get("accepted")
                chosen = next((p for p in unit.get("plans") or [] if p["revision"] == accepted), None)
                paths = list(read_record(self._k.aew_root / chosen["path"], "plan").meta.get("affected_paths") or []) \
                    if chosen else []
                if paths:
                    affected[child] = paths
                else:
                    unknown.append(child)
            if unknown and len(affected) + len(unknown) >= 2:
                findings.append({"code": "LINT_SIBLING_OVERLAP_UNKNOWN", "severity": "warning",
                                 "message": f"open Ticket(s) {unknown} under {parent} have no accepted plan naming "
                                            "affected paths, so their overlap with siblings is unknown",
                                 "work_ids": unknown})
            findings += A.sibling_overlaps(affected, lambda later, earlier: self._waits_on(state, later, earlier),
                                           fold=fold)
        return {"ok": True, "work_id": work_id, "revision": (state["work"][work_id].get("plan") or {}).get("accepted"),
                "clean": not findings, "errors": [], "warnings": findings}

    @staticmethod
    def _waits_on(state: dict[str, Any], later: str, earlier: str) -> bool:
        """Whether ``later`` waits on ``earlier`` through dependency edges, its own or inherited, followed
        transitively. An edge to a Story or Epic waits on everything below it, since it finishes only after them."""
        from aew.engine import hierarchy as H

        seen: set[str] = set()
        queue = [later]
        while queue:
            for edge in H.effective_edges(state, queue.pop()):
                if edge["id"] not in state["work"]:
                    continue
                for target in [edge["id"], *H.descendants(state, edge["id"])]:
                    if target == earlier:
                        return True
                    if target not in seen:
                        seen.add(target)
                        queue.append(target)
        return False

    def approval_subject(self, work_id: str, op: str, *, gate: str | None = None,
                         evidence: str | None = None, source: str | None = None) -> dict[str, Any] | None:
        if op == "input.acknowledge":
            rows = self.input_status(self.store.current(), work_id)
            for row in rows:
                if row["id"] == evidence and row["from"] == source and "approval_digest" in row:
                    return {"subject": row["acknowledgement_subject"], "digest": row["approval_digest"]}
            if evidence is None or source is None:
                return None
            try:
                report = self._inputs.find_unit_evidence(source, evidence)
            except AEWError:
                return None
            return approval.input_subject(evidence, report["_sha256"], self.authoritative_commit())
        if op in {"work.close", "waive"}:
            view = self.gate_show(work_id)
            if op == "work.close":
                digest = view.get("closeout_approval_digest")
                subject = view.get("snapshot")
            else:
                digest = view["gate_approval_digests"].get(gate)
                subject = {"gate": gate, "result": view["gates"].get(gate), "snapshot": view.get("snapshot")}
            return {"subject": subject, "digest": digest} if digest else None
        shown = self.status(work_id, usage=False).get("approval_subjects", {}).get(op)
        return {"subject": {k: v for k, v in shown.items() if k not in {"digest", "argv"}},
                "digest": shown["digest"]} if shown else None

    def gate_show(self, work_id: str) -> dict[str, Any]:
        return self._gates.gate_show(work_id)

    def harness_config(self, harness: str, *, invocation: str | None = None, lead: bool = False) -> dict[str, Any]:
        from aew.harness.opencode import lead as oclead

        return self._harness.harness_config(harness, invocation=invocation, lead=lead,
                                            lead_projection=lambda: oclead.describe(self, provider_env=[]))

    def harness_contract(self, state: dict[str, Any], inv_id: str, run: str) -> K.LaunchContract:
        return self._harness.harness_contract(state, inv_id, run)

    def harness_interrupt(self, *, token: str, run: str) -> dict[str, Any]:
        return self._harness.harness_interrupt(token=token, run=run)

    def harness_launch(self, *, token: str, invocation: str, replace: bool = False,
                       request_id: str | None = None,
                       prior_value: str | None = None) -> dict[str, Any]:
        return self._harness.harness_launch(token=token, invocation=invocation, replace=replace,
                                            request_id=request_id, prior_value=prior_value)

    def wakes_reach_lead(self) -> bool:
        return self._harness.wakes_reach_lead()

    def harness_resume(self, state: dict[str, Any]) -> list[dict[str, Any]]:
        return self._harness.harness_resume(state)

    def worker_needed(self, state: dict[str, Any], work_id: str) -> WorkerNeeded | None:
        """The fresh worker a mutating Ticket's state waits on, with its dispatch command, or None
        (``Resume.worker_needed``; register E233)."""
        unit = state["work"].get(work_id)
        if unit is None or unit["kind"] != "ticket" or not unit.get("mutating"):
            return None
        return self._resume.worker_needed(state, work_id, unit)

    def launch_refusal(self, state: dict[str, Any], work_id: str, role: str) -> AEWError | None:
        """Why a `--launch` dispatch of ``role`` for ``work_id`` would be refused at its launch now, or None
        (``Invocations.launch_refusal``)."""
        return self._invocations.launch_refusal(state, work_id, role)

    def harness_unlaunched(self, state: dict[str, Any], work_id: str) -> list[str]:
        """The active invocations of ``work_id`` no harness was ever launched for (``Harness.unlaunched``)."""
        return self._harness.unlaunched(state, work_id)

    def harness_send(self, *, token: str, run: str, text: str, when: str = DEFAULT_WHEN,
                     idempotency_id: str | None = None) -> dict[str, Any]:
        return self._harness.harness_send(token=token, run=run, text=text, when=when, idempotency_id=idempotency_id)

    def harness_status(self, invocation: str | None = None) -> dict[str, Any]:
        out = self._harness.harness_status(invocation)
        view = self.message_attention(invocations={invocation} if invocation is not None else None)
        return out | {"coordination": view} if view is not None else out

    def harness_stop(self, *, token: str, run: str, reason: str) -> dict[str, Any]:
        return self._harness.harness_stop(token=token, run=run, reason=reason)

    def harness_wait(self, runs: str | list[str], *, timeout: float = 600.0, any_: bool = False,
                     triggers: bool = False, lead: bool = False,
                     message_after: dict[str, int] | None = None, record_return: bool = True,
                     cap: Cap | None = None, lowered_from: float | None = None) -> dict[str, Any]:
        return self._harness.harness_wait(runs, timeout=timeout, any_=any_, triggers=triggers, lead=lead,
                                          message_after=message_after, record_return=record_return, cap=cap,
                                          lowered_from=lowered_from)

    def ingest_evidence_unit_report(self, *, token: str, work_id: str, evidence_id: str,
                                    kind: str) -> dict[str, Any]:
        return self._evidence.ingest_evidence_unit_report(token=token, work_id=work_id,
                                                          evidence_id=evidence_id, kind=kind)

    def input_status(self, state: dict[str, Any], work_id: str) -> list[dict[str, Any]]:
        return self._inputs.input_status(state, work_id)

    def integrate_prepare(self, *, token: str, work_id: str) -> dict[str, Any]:
        return self._integration.integrate_prepare(token=token, work_id=work_id)

    def integrate_publish(self, *, token: str, work_id: str,
                          candidate: str | None = None) -> dict[str, Any]:
        return self._integration.integrate_publish(token=token, work_id=work_id,
                                                   candidate=candidate)

    def integrate_reconcile(self, *, token: str, work_id: str) -> dict[str, Any]:
        return self._integration.integrate_reconcile(token=token, work_id=work_id)

    def integrate_validate(self, *, token: str, work_id: str, wait: bool = False,
                           diagnostic: bool = False) -> dict[str, Any]:
        return self._validation.integrate_validate(token=token, work_id=work_id, wait=wait,
                                                   diagnostic=diagnostic)

    def custody_run(self, custodian: str, credential: str, *, poll_s: float | None = None,
                    timeout_s: float | None = None) -> dict[str, Any]:
        """The custody worker of ``custodian`` (M4-E E6a; ``aew integrate custody``): register, then validate or route
        under the custody credential until the custody ends."""
        from aew.engine.custody_ops import POLL_S

        return self._custody.run(custodian, credential, poll_s=POLL_S if poll_s is None else poll_s,
                                 timeout_s=timeout_s)

    def custody_register(self, credential: str) -> dict[str, Any]:
        return self._custody.register(credential)

    def custody_step(self, custodian: str, credential: str) -> tuple[str, dict[str, Any] | None]:
        """One pass of the custody worker's work (tests drive a worker this way, in process)."""
        return self._custody.step(custodian, credential)

    def integrate_breaker_status(self) -> dict[str, Any]:
        return self._validation.breaker_status()

    def integrate_breaker_reset(self, *, token: str, reason: str,
                                authorization: dict[str, str], binding: str | None = None) -> dict[str, Any]:
        return self._validation.breaker_reset(token=token, reason=reason,
                                              authorization=authorization, binding=binding)

    def integrate_defer(self, *, token: str, work_id: str, reason: str,
                        prior_value: str | None = None) -> dict[str, Any]:
        return self._integration.integrate_defer(token=token, work_id=work_id, reason=reason,
                                                 prior_value=prior_value)

    def integrate_requeue(self, *, token: str, work_id: str, reason: str,
                          prior_value: str | None = None) -> dict[str, Any]:
        return self._integration.integrate_requeue(token=token, work_id=work_id, reason=reason,
                                                   prior_value=prior_value)

    def integrate_reorder(self, *, token: str, work_id: str, before: str | None,
                          reason: str) -> dict[str, Any]:
        return self._integration.integrate_reorder(token=token, work_id=work_id, before=before,
                                                   reason=reason)

    def invocation_whoami(self, *, invocation_token: str) -> dict[str, Any]:
        return self._harness.invocation_whoami(invocation_token=invocation_token)

    def map_read_basis(self, *, invocation_token: str) -> dict[str, Any]:
        return self._harness.map_read_basis(invocation_token=invocation_token)

    def work_scope_paths(self, work_id: str) -> list[str]:
        return self._harness.work_scope_paths(work_id)

    def invoke_cancel(self, *, token: str, invocation: str, reason: str) -> dict[str, Any]:
        return self._evidence.invoke_cancel(token=token, invocation=invocation, reason=reason)

    def invoke_create(self, *, token: str, work_id: str, role: str | None = None,
                      card: str | None = None, scope: str = "ticket", execution_profile: dict[str, Any] | None = None,
                      launch: bool = False, request_id: str | None = None) -> dict[str, Any]:
        return self._evidence.invoke_create(token=token, work_id=work_id, role=role, card=card,
                                            scope=scope, execution_profile=execution_profile, launch=launch,
                                            request_id=request_id)

    def invoke_evidence_unit(self, *, token: str, work_id: str, role: str | None, card: str | None,
                             scope: str, execution_profile: dict[str, Any] | None = None,
                             launch: bool = False, request_id: str | None = None) -> dict[str, Any]:
        return self._evidence.invoke_evidence_unit(token=token, work_id=work_id, role=role,
                                                   card=card, scope=scope, execution_profile=execution_profile,
                                                   launch=launch, request_id=request_id)

    def invoke_show(self, invocation: str) -> dict[str, Any]:
        return self._evidence.invoke_show(invocation)

    def launch_dispatched(self, result: dict[str, Any]) -> dict[str, Any]:
        return self._harness.launch_dispatched(result)

    def lead_acquire(self, *, session_label: str | None = None,
                     kind: str = "lead_acquire") -> dict[str, Any]:
        return self._lead.lead_acquire(session_label=session_label, kind=kind)

    def lead_guide_document(self, stages: Sequence[Any], *, messaging: bool = False, uses: Sequence[Any] = (),
                            plan_assessment: str | None = None) -> Any:
        return self._resume.lead_guide_document(stages, messaging=messaging, uses=uses, plan_assessment=plan_assessment)

    def lead_handoff_accept(self, *, offer: str, session_label: str | None = None) -> dict[str, Any]:
        return self._lead.lead_handoff_accept(offer=offer, session_label=session_label)

    def lead_handoff_cancel(self, *, token: str) -> dict[str, Any]:
        return self._lead.lead_handoff_cancel(token=token)

    def lead_handoff_offer(self, *, token: str, note: str = "",
                           carry_invocations: list[str] | None = None) -> dict[str, Any]:
        return self._lead.lead_handoff_offer(token=token, note=note,
                                             carry_invocations=carry_invocations)

    def lead_release(self, *, token: str) -> dict[str, Any]:
        return self._lead.lead_release(token=token)

    def lead_resume(self, *, session_label: str | None = None) -> dict[str, Any]:
        return self._lead.lead_resume(session_label=session_label)

    def lead_show(self) -> dict[str, Any]:
        return self._lead.lead_show()

    def lead_takeover(self, *, reason: str, session_label: str | None = None) -> dict[str, Any]:
        return self._lead.lead_takeover(reason=reason, session_label=session_label)

    def lead_txn(self, token: str, op: str, *, reason: str | None = None,
                 allow_pending: bool = False, _adopting_manifest: bool = False) -> AbstractContextManager[TxnContext]:
        return self._k.lead_txn(token, op, reason=reason, allow_pending=allow_pending,
                                _adopting_manifest=_adopting_manifest)

    @property
    def manifest(self) -> Any:
        return self._k.manifest

    def manifest_approval(self) -> dict[str, str | None]:
        return self._project.manifest_approval()

    def manifest_offer(self) -> dict[str, Any]:
        return self._project.manifest_offer()

    def manifest_adopt(self, *, token: str | None = None, reason: str, authorization: dict[str, str] | None = None,
                       only: list[str] | None = None,
                       binding: dict[str, str | None] | None = None) -> dict[str, Any]:
        return self._project.manifest_adopt(token=token, reason=reason,
                                            authorization=authorization, only=only, binding=binding)

    def manifest_pin_ok(self, state: dict[str, Any]) -> bool:
        return self._k.manifest_pin_ok(state)

    def policy_pin_drift(self, state: dict[str, Any], manifest: dict[str, Any] | None = None) -> list[str] | None:
        return self._k.policy_pin_drift(state, manifest)

    def message_record_lead(self, *, token: str, to: str, body: str, kind: str | None = None,
                            in_reply_to: str | None = None, refs: list[str] | None = None,
                            idempotency_id: str | None = None, channel: str = "cli",
                            when: str = DEFAULT_WHEN) -> dict[str, Any]:
        return self._coordination.message_record_lead(token=token, to=to, body=body, kind=kind,
                                                      in_reply_to=in_reply_to, refs=refs,
                                                      idempotency_id=idempotency_id, channel=channel, when=when)

    def message_record_worker(self, *, invocation_token: str, in_reply_to: str | None, body: str,
                              kind: str | None = None, refs: list[str] | None = None,
                              idempotency_id: str | None = None, channel: str = "run_bridge") -> dict[str, Any]:
        return self._coordination.message_record_worker(invocation_token=invocation_token, in_reply_to=in_reply_to,
                                                        body=body, kind=kind, refs=refs,
                                                        idempotency_id=idempotency_id, channel=channel)

    def message_thread(self, invocation: str) -> dict[str, Any]:
        return self._coordination.message_thread(invocation)

    def message_read_worker(self, *, invocation_token: str) -> dict[str, Any]:
        return self._coordination.message_read_worker(invocation_token=invocation_token)

    def message_attention(self, *, work_id: str | None = None,
                          invocations: set[str] | None = None) -> dict[str, Any] | None:
        return self._coordination.attention(self._k.store.read_committed(), work_id=work_id, invocations=invocations)

    def message_result_ids(self, result: Any, *, work_id: str | None = None,
                           invocations: set[str] | None = None, runs: set[str] | None = None) -> list[str]:
        return self._coordination.result_messages(result, work_id=work_id, invocations=invocations, runs=runs)

    def message_delivery_view(self, *, invocations: set[str] | None = None,
                              after: dict[str, int] | None = None,
                              runs: set[str] | None = None) -> dict[str, Any] | None:
        return self._coordination.delivery_view(self._k.store.read_committed(), invocations=invocations,
                                                after=after, runs=runs)

    def message_available_ids(self, ids: set[str]) -> set[str]:
        return self._coordination.available_message_ids(self._k.store.read_committed(), ids)

    def message_waiting(self, *, invocation_token: str, after: str) -> dict[str, Any]:
        return self._coordination.message_waiting(invocation_token=invocation_token, after=after)

    def message_deliver_wait(self, *, invocation_token: str, after: str, send: Any) -> None:
        self._coordination.message_deliver_wait(invocation_token=invocation_token, after=after, send=send)

    def message_next_post(self, *, credential: str, run: str, permit: Callable[[], bool],
                          blocked: set[str] | None = None) -> dict[str, Any]:
        return self._coordination.message_next_post(credential=credential, run=run, permit=permit, blocked=blocked)

    def message_confirm_delivery(self, *, credential: str, run: str, ids: list[str],
                                 via: str, transport_ref: str) -> None:
        self._coordination.message_confirm_delivery(credential=credential, run=run, ids=ids, via=via,
                                                    transport_ref=transport_ref)

    def message_final_check(self, *, credential: str, run: str, admitted: dict[str, str],
                            lock_timeout: float | None = None) -> None:
        self._coordination.message_final_check(credential=credential, run=run, admitted=admitted,
                                               lock_timeout=lock_timeout)

    def message_list(self, work_id: str) -> dict[str, Any]:
        return self._coordination.message_list(work_id)

    def message_unseen(self, *, token: str | None = None) -> dict[str, Any]:
        return self._coordination.message_unseen(token=token)

    def message_lost(self) -> dict[str, Any]:
        return self._coordination.message_lost(self._k.store.read_committed())

    def message_mark_shown(self, *, token: str, messages: list[str]) -> dict[str, Any]:
        return self._coordination.message_mark_shown(token=token, messages=messages)

    def coordination_reads_on(self) -> bool:
        """Whether the coordination reads exist for this project (F9-A plan D-31): the switch is on or a thread
        exists. The CLI registers `aew message` only then."""
        return self._coordination.reads_on(self._k.store.read_committed())

    def messaging_enabled(self) -> bool:
        """The adopted messaging switch for presentation snapshots; recording checks it again under the lock."""
        return self._coordination.project_switch(self._k.store.read_committed()) == "enabled"

    def new_decision(self, ctx: TxnContext, decision_type: str, summary: str, *, work_unit: str | None = None,
                     classification: str | None = None, evidence_refs: list[str] | None = None,
                     resulting_transition: dict[str, Any] | None = None, reason: str | None = None,
                     decided_by: dict[str, Any] | None = None, body: str = "") -> str:
        return self._k.new_decision(ctx, decision_type, summary, work_unit=work_unit, classification=classification,
                                    evidence_refs=evidence_refs, resulting_transition=resulting_transition,
                                    reason=reason, decided_by=decided_by, body=body)

    def plan_accept(self, *, token: str, work_id: str, revision: int,
                    binding: str | None = None) -> dict[str, Any]:
        return self._work.plan_accept(token=token, work_id=work_id, revision=revision,
                                      binding=binding)

    def plan_adopt(self, *, token: str, work_id: str, evidence_id: str, source: str,
                   reason: str | None = None, review: list[str] | None = None, verify: list[str] | None = None,
                   no_assurance: bool = False) -> dict[str, Any]:
        return self._nm.plan_adopt(token=token, work_id=work_id, evidence_id=evidence_id,
                                   source=source, reason=reason, review=review, verify=verify,
                                   no_assurance=no_assurance)

    def plan_assess(self, *, token: str, work_id: str, card: str | None = None,
                    execution_profile: dict[str, Any] | None = None, launch: bool = False,
                    reason: str | None = None) -> dict[str, Any]:
        return self._nm.plan_assess(token=token, work_id=work_id, card=card,
                                    execution_profile=execution_profile, launch=launch, reason=reason)

    def plan_assessment_approval(self, work_id: str, assessment_id: str) -> dict[str, Any]:
        return self._plan_assurance.approval_subject(work_id, assessment_id)

    def plan_assessment_decide(
        self, *, work_id: str, assessment_id: str, reason: str, authorization: dict[str, str] | None,
        risk_class: int | None = None, dismiss: str | None = None, binding: str | None = None,
    ) -> dict[str, Any]:
        return self._plan_assurance.decide(work_id=work_id, assessment_id=assessment_id, reason=reason,
                                           authorization=authorization, risk_class=risk_class, dismiss=dismiss,
                                           binding=binding)

    def plan_binding_problem(self, state: dict[str, Any], work_id: str) -> dict[str, Any] | None:
        return self._units.plan_binding_problem(state, work_id)

    def requirements_show(self, work_id: str) -> dict[str, Any]:
        return self._requirement_intake.read(work_id)

    def requirements_intake_enabled(self) -> bool:
        return self._requirement_intake.offered()

    def requirements_propose(
        self, *, token: str, objective: str, items: Sequence[dict[str, str]], brief: str,
    ) -> dict[str, Any]:
        return self._requirement_intake.propose(token=token, objective=objective, items=items, brief=brief)

    def requirements_trace(
        self, *, token: str, work_id: str, digest: str | None, identifiers: Sequence[str],
        plan_revision: dict[str, Any], reason: str,
    ) -> dict[str, Any]:
        return self._requirement_intake.trace(token=token, work_id=work_id, digest=digest, identifiers=identifiers,
                                              plan_revision=plan_revision, reason=reason)

    def requirements_ask(
        self, *, token: str, objective: str, digest: str | None, identifiers: Sequence[str], question: str,
        recommendation: str, alternatives: Sequence[str], reason: str,
    ) -> dict[str, Any]:
        return self._requirement_intake.ask(token=token, objective=objective, digest=digest, identifiers=identifiers,
                                            question=question, recommendation=recommendation,
                                            alternatives=alternatives, reason=reason)

    def requirements_answer(
        self, *, objective: str, digest: str | None, question_id: str, answer: str,
        authorization: dict[str, str] | None,
    ) -> dict[str, Any]:
        return self._requirement_intake.answer(objective=objective, digest=digest, question_id=question_id,
                                               answer=answer, authorization=authorization)

    def requirements_approve(
        self, *, objective: str, digest: str | None, authorization: dict[str, str] | None,
    ) -> dict[str, Any]:
        return self._requirement_intake.approve(objective=objective, digest=digest, authorization=authorization)

    def plan_propose(self, *, token: str, work_id: str, body: str, reason: str | None = None,
                     affected_paths: list[str] | None = None, review: list[str] | None = None,
                     verify: list[str] | None = None, no_assurance: bool = False,
                     request_id: str | None = None) -> dict[str, Any]:
        return self._work.plan_propose(token=token, work_id=work_id, body=body, reason=reason,
                                       affected_paths=affected_paths, review=review, verify=verify,
                                       no_assurance=no_assurance, request_id=request_id)

    def plan_reconfirm(self, *, token: str, work_id: str, reason: str,
                       binding: str | None = None) -> dict[str, Any]:
        return self._nm.plan_reconfirm(token=token, work_id=work_id, reason=reason,
                                       binding=binding)

    def policy(self, name: str) -> dict[str, Any]:
        return self._k.policy(name)

    @property
    def project_id(self) -> Any:
        return self._k.project_id

    def render_resume(self, r: dict[str, Any]) -> str:
        text = self._resume.render_resume(r)
        return self._with_coordination_text(text, r)

    def render_status(self, report: dict[str, Any]) -> str:
        return self._with_coordination_text(self._views.render_status(report), report)

    @staticmethod
    def _with_coordination_text(text: str, report: dict[str, Any]) -> str:
        from aew.coordination.render import attention_text

        view = report.get("coordination")
        return text + "\n\n" + attention_text(view) if view is not None else text

    def resume(self, session: dict[str, Any] | None = None) -> dict[str, Any]:
        out = self._resume.resume(session)
        view = self.message_attention()
        return out | {"coordination": view} if view is not None else out

    def review_ingest(self, *, token: str, work_id: str, evidence_id: str) -> dict[str, Any]:
        return self._evidence.review_ingest(token=token, work_id=work_id,
                                            evidence_id=evidence_id)

    def role_list(self) -> dict[str, Any]:
        return self._roles.role_list()

    def role_show(self, card_id: str) -> dict[str, Any]:
        return self._roles.role_show(card_id)

    def role_validate(self, path: str | None = None) -> dict[str, Any]:
        return self._roles.role_validate(path)

    def run_authority_problem(self, state: dict[str, Any], inv_id: str, run: str, token_id: str) -> str | None:
        return self._harness.run_authority_problem(state, inv_id, run, token_id)

    def snapshot_of(self, path: str | Path, workspace_id: str) -> dict[str, Any]:
        return self._invocations.snapshot_of(path, workspace_id)

    def status(self, work_id: str | None = None, *, usage: bool = True, relay: bool = True) -> dict[str, Any]:
        """Project or work-unit status. A guidance-only caller can omit the usage and relay telemetry reads."""
        out = self._resume.status(work_id)
        if work_id is None:
            state = self._k.store.current()
            view = self._steering.view(state)
            if view["configured"] or "steering" in state:  # legacy/manual projects show nothing new (decision 3)
                from aew.harness import operator_client

                endpoint = operator_client.status(self._k.aew_root)
                problem = None if endpoint.get("running") else steering_mod.ENDPOINT_DOWN
                out["steering"] = view | {"operator_endpoint": endpoint,
                                          "run_problems": self._project.run_problems(state, endpoint=problem)}
            notifier = self._views.notifier()  # M4-E E7a: the operator notifier's deliveries, once it has watched
            if notifier is not None:
                out["notifier"] = notifier
            if relay:
                from aew.harness import relay_status

                out["relay"] = relay_status.summary(self._k.aew_root)
            if usage:
                out["usage"] = self._usage.summary(state)  # F25 R9: the hot state's bounded usage summary
        coordination = self.message_attention(work_id=work_id)
        return out | {"coordination": coordination} if coordination is not None else out

    # ---------------------------------------------------------------- steering (M4-E E2; A1 §1)

    def steering_lower(self, *, token: str, mode: str, rationale: str = "",
                       prior_value: str | None = None) -> dict[str, Any]:
        return self._steering.lower(token=token, mode=mode, rationale=rationale,
                                    prior_value=prior_value)

    def steering_request(self, *, token: str, kind: str, rationale: str, mode: str | None = None,
                         action_ref: str | None = None) -> dict[str, Any]:
        return self._steering.request(token=token, kind=kind, rationale=rationale, mode=mode,
                                      action_ref=action_ref)

    def steering_raise_preview(self, mode: str) -> dict[str, Any]:
        return self._steering.raise_preview(mode)

    def steering_raise(self, principal: OperatorPrincipal, *, mode: str, generation: int,
                       legality_digest: str) -> dict[str, Any]:
        """The operator endpoint's commit of a raise; ``principal`` only the endpoint constructs (A1 §1.1)."""
        return self._steering.raise_mode(principal, mode=mode, generation=generation, legality_digest=legality_digest)

    def operator_confirmation_preview(self, decision: str, work_id: str,
                                      revision: int | None = None) -> dict[str, Any]:
        """What the operator's confirmation of a plan acceptance or a publish would bind, before they are asked."""
        return operator_decisions.preview(self._k, decision, work_id, revision)

    def operator_publish_view(self, work_id: str, *, full: bool = False) -> dict[str, Any]:
        """The publish view a confirmation of ``work_id``'s publish would bind, and its digest: a read."""
        return operator_decisions.read_publish_view(self._k, work_id, full=full)

    def operator_confirm(self, principal: OperatorPrincipal, bound: dict[str, Any]) -> dict[str, Any]:
        """The operator endpoint's record of that confirmation; ``principal`` only the endpoint constructs."""
        return operator_decisions.confirm(self._k, principal, bound)

    def steering_view(self) -> dict[str, Any]:
        return self._steering.view(self._k.store.current())

    # ---------------------------------------------------------------- the stage journal (M4-E E3)

    def policy_digests(self) -> dict[str, str]:
        """The legality and operational digests in force (A3), which a stage binds and rechecks."""
        return self._k.policy_digests()

    def stage_open(self, *, token: str, tool: str, contract_digest: str, arguments: dict[str, Any],
                   judgment_inputs: list[str], base_class: str, effective_class: str, plan: list[dict[str, Any]],
                   subject: str | None, ingress: str, auto_run: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._stages.open(token=token, tool=tool, contract_digest=contract_digest,
                                 arguments=arguments, judgment_inputs=judgment_inputs, base_class=base_class,
                                 effective_class=effective_class, plan=plan, subject=subject, ingress=ingress,
                                 auto_run=auto_run)

    def stage_stop(self, *, token: str, intent: str, n: int, boundary: str, code: str, message: str,
                   reason: str | None = None) -> dict[str, Any]:
        return self._stages.stop(token=token, intent=intent, n=n, boundary=boundary,
                                 code=code, message=message, reason=reason)

    def stage_close(self, *, token: str, intent: str) -> dict[str, Any]:
        return self._stages.close(token=token, intent=intent)

    def stage_abandon(self, *, token: str, intent: str, rationale: str) -> dict[str, Any]:
        return self._stages.abandon(token=token, intent=intent, rationale=rationale)

    def stage_continue(self, *, token: str, intent: str, contract_digest: str | None,
                       plan: list[dict[str, Any]] | None, rationale: str, binding: str | None = None) -> dict[str, Any]:
        return self._stages.continue_(token=token, intent=intent,
                                      contract_digest=contract_digest, plan=plan, rationale=rationale, binding=binding)

    def stage_recheck(self, intent: str, *, contract_digest: str | None,
                      plan: list[dict[str, Any]] | None) -> dict[str, Any]:
        """What continuing an unfinished stage would meet now (read-only: ``resume``, and the surface before a
        continue)."""
        return self._stages.recheck_active(self._k.store.current(), intent, contract_digest=contract_digest, plan=plan)

    # ---------------------------------------------------------------- dispositions and anomalies (M4-E E5b)

    def disposition_approval(self, subject: str, *, state: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._dispositions.approval_subject(self._k.store.current() if state is None else state, subject)

    def work_dispose(self, *, token: str, subject: str, choice: str, rationale: str,
                     follow_up: str | None = None, binding: str | None = None) -> dict[str, Any]:
        """The Lead's disposition of a finding or claim policy marks ``requires_disposition``, or of an anomaly."""
        return self._dispositions.dispose(token=token, subject=subject, choice=choice,
                                          rationale=rationale, follow_up=follow_up, binding=binding)

    def disposition(self, ref: str) -> dict[str, Any]:
        """A disposition record, by its id or its subject (TIS-35: found without scanning)."""
        return self._dispositions.read(self._k.store.current(), ref)

    def anomaly_disposal_refusal(self, anomaly: str) -> dict[str, Any] | None:
        """Why the open anomaly cannot be disposed of now (its refusal's code, message and details), or None: the
        query the disposal's own refusal uses (PR 182 review, m4)."""
        refused = self._dispositions.disposal_refusal(self._k.store.current(), anomaly)
        return None if refused is None else {"code": refused.code, "message": refused.message,
                                             "details": dict(refused.details)}

    def anomaly_record_violation(self, *, token: str, subject: str | None, detail: str,
                                 details: dict[str, Any] | None = None) -> dict[str, Any]:
        """The steering loop's runtime declaration check found an undeclared effect (M4-E E7b; SAE-07): a high
        anomaly, recorded under the Lead credential the loop acts for."""
        return self._dispositions.record_violation(token=token, subject=subject, detail=detail, details=details)

    def anomalies_view(self, state: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """The open anomalies (hot), by id."""
        state = self._k.store.current() if state is None else state
        return [dict(a) for _, a in sorted((state.get("anomalies") or {}).items())]

    def disposition_items(self, work_id: str, *, state: dict[str, Any] | None = None,
                          evidence: list[str] | None = None) -> list[dict[str, Any]]:
        """The items policy marks ``requires_disposition`` that the Lead has not disposed of for ``work_id``: those
        recorded on the Ticket, and those of the named reports (``evidence``), which their ingest would record."""
        from aew.engine import disposition_ops as DO

        state = self._k.store.current() if state is None else state
        unit = state["work"].get(work_id)
        if unit is None:
            return []
        marked = DO.marks(self._k.policy("gates"))
        items = DO.unit_items(marked, unit)
        for eid in evidence or []:
            ev = self._gates.find_evidence(work_id, eid)
            items += DO.report_items(marked, ev, advances=DO.report_advances(ev))
        seen: set[str] = set()
        return [i for i in DO.undisposed(items, unit) if DO.still_gated(unit, i)
                and not (i["id"] in seen or seen.add(i["id"]))]

    def stage_intents_view(self) -> list[dict[str, Any]]:
        return self._stages.view(self._k.store.current())

    def stage_intent(self, intent: str) -> dict[str, Any]:
        return self._stages.read(self._k.store.current(), intent)

    def submit(self, *, invocation_token: str, kind: str, text: str,
               admitted: dict[str, str] | None = None,
               continued: tuple[str, list[str]] | None = None) -> dict[str, Any]:
        """Only the supervisor supplies observed live and continuation admissions."""
        return self._evidence.submit(invocation_token=invocation_token, kind=kind, text=text,
                                     admitted=admitted, continued=continued)

    # ---------------------------------------------------------------- history (ADR-0011)

    def usage_show(self, target: str | None = None, *, walk_all: bool = False, since: str | None = None,
                   until: str | None = None) -> dict[str, Any]:
        """``aew usage show`` (F25 R9): one projection of the usage ledger, for a run, an invocation, a unit's tree or
        the project."""
        return self._usage.show(target, walk_all=walk_all, since=since, until=until)

    def history_show(self, record_id: str) -> dict[str, Any]:
        return self._history.history_show(record_id)

    def record_body(self, record_id: str, *, plan: int | None = None) -> dict[str, Any]:
        return self._history.record_body(record_id, plan=plan)

    def history_log(self, *, since: int, kinds: list[str] | None = None, follow: bool = False, timeout: float = 30.0,
                    limit: int = 500) -> dict[str, Any]:
        """The transition log after revision ``since`` (ADR-0012 D3): each logical transition in order, its complete
        events (an overflow resolved and verified), the chain checked. The cursor is the revision: pass the returned
        ``next`` as the next ``since``. ``follow`` waits up to ``timeout`` seconds for a transition after ``since``
        (woken by ``local/wake``, re-checked every 2 s regardless). Reading takes no control lock beyond the brief
        read that finds the current revision."""
        from aew.engine import outbox

        if since < 0:
            raise UsageError("--since is a revision number, 0 or more")
        if not 1 <= limit <= 5000:
            raise UsageError("--limit must be 1 to 5000")
        unknown = sorted(set(kinds or []) - set(outbox.DERIVED_KINDS) - set(outbox.DECLARED_KINDS))
        if unknown:
            raise UsageError(f"unknown event kind(s) {unknown}: one of "
                             f"{', '.join(outbox.DERIVED_KINDS + outbox.DECLARED_KINDS)}")
        seen = self._control_identity()  # before the read: a commit in between changes it, and is then noticed
        state = self._k.store.current()
        if since > state["revision"]:
            raise UsageError(f"--since {since} is after the current revision {state['revision']}")
        if follow and since == state["revision"]:
            def committed() -> dict[str, Any] | None:
                """Lock-free until control.yaml itself changed (ADR-0012 D3: the authority file's identity, not a
                locked read per wake; D1 review F3). Every commit replaces the file, so its identity changes."""
                nonlocal seen
                now = self._control_identity()
                if now == seen:
                    return None
                seen = now
                s = self._k.store.current()
                return s if s["revision"] > since else None

            state = outbox.wait_for(committed, self._k.aew_root, timeout=timeout) or state
        through = min(state["revision"], since + limit)
        wanted = set(kinds or []) or None
        found = []
        for record in outbox.read_transitions(self._k.aew_root, since, through, outbox=state.get("outbox")):
            if record["revision"] == state["revision"] and {k: v for k, v in record.items() if k != "events"} != {
                    k: v for k, v in state["last_transition"].items() if k != "events"}:
                raise IntegrityError(f"the newest log record (revision {record['revision']}) is not the committed "
                                     "last transition", revision=record["revision"])
            narrowed = outbox.matches(record, wanted)
            if narrowed is not None:
                found.append(narrowed)
        return {"ok": True, "since": since, "through": through, "revision": state["revision"], "next": through,
                "transitions": found}

    def _control_identity(self) -> tuple[int, int, int] | None:
        """``control.yaml``'s identity (mtime, size, file id): a commit replaces the file, so it changes."""

        try:
            st = os.stat(self._k.store.control_path)
        except OSError:
            return None
        return st.st_mtime_ns, st.st_size, st.st_ino

    def history_compact(self) -> dict[str, Any]:
        """Seal the transition log's revisions older than its 4,096-revision window into 256-transition segments
        (ADR-0012 D6). Maintenance, off the commit path: it changes the log's physical representation only, never a
        logical transition, and needs no Lead credential (``aew.engine.log_compact``)."""
        from aew.engine import log_compact

        return log_compact.compact(self._k.store)

    def history_list(self, *, kind: str | None = None, since: str | None = None, until: str | None = None,
                     limit: int = 50, before: int | None = None) -> dict[str, Any]:
        return self._history.history_list(kind=kind, since=since, until=until, limit=limit, before=before)

    def history_links(self, record_id: str, *, depth: int = 1) -> dict[str, Any]:
        return self._history.history_links(record_id, depth=depth)

    def history_load(self, *, token: str, record_id: str, into: str, reason: str) -> dict[str, Any]:
        return self._history.history_load(token=token, record_id=record_id, into=into,
                                          reason=reason)

    def history_audit(self, *, full: bool = False, token: str | None = None,
                      ) -> dict[str, Any]:
        return self._history.history_audit(full=full, token=token)

    def history_reindex(self) -> dict[str, Any]:
        return self._history.history_reindex()

    def history_search(self, terms: list[str], *, kinds: list[str] | None = None, since: str | None = None,
                       until: str | None = None, limit: int = 10) -> dict[str, Any]:
        """Register F21's Arm B prototype: explicit raw-history search, only while switched on
        (``aew.engine.recall``)."""
        return self._history.history_search(terms, kinds=kinds, since=since, until=until, limit=limit)

    def history_search_committed(self, state: dict[str, Any], terms: list[str], *, kinds: list[str] | None = None,
                                 since: str | None = None, until: str | None = None, limit: int = 10,
                                 enabled: bool, fts5: bool, deadline: float | None = None,
                                 budget_s: float | None = None, budget_docs: int | None = None,
                                 candidates: int | None = None,
                                 fence_token: Callable[[list[str]], str] | None = None,
                                 clock: Callable[[], float] = time.monotonic) -> dict[str, Any]:
        """The same search for a lock-free reader of committed ``state`` (the dashboard, register F20.8 S2): it never
        resets, discards or deletes the substrate, and answers within ``deadline``, a reading of ``clock``. ``enabled``
        and ``fts5`` are the caller's snapshot's answers, never re-read here."""
        return self._history.history_search_committed(state, terms, kinds=kinds, since=since, until=until,
                                                      limit=limit, deadline=deadline, budget_s=budget_s,
                                                      budget_docs=budget_docs, candidates=candidates,
                                                      enabled=enabled, fts5=fts5, fence_token=fence_token,
                                                      clock=clock)

    def migrate(self, *, token: str) -> dict[str, Any]:
        return self._migration.migrate(token=token)

    # ---------------------------------------------------------------- read collaborators (the dashboard, F20.2)
    # The dashboard projects committed state through the same collaborators every command reads with; it never
    # mutates, and it reads the state itself lock-free (``ControlStore.read_committed``).

    @property
    def archive(self) -> Archive:
        return self._archive

    @property
    def units(self) -> WorkUnits:
        return self._units

    def audit_status(self, state: dict[str, Any], *, policy: dict[str, Any] | None = None) -> dict[str, Any] | None:
        return self._history.audit_status(state, policy=policy)

    def contradictions(self, state: dict[str, Any], manifest: dict[str, Any] | None = None, *,
                       pinned_failures: list[str] | None = None) -> list[str]:
        return self._views.contradictions(state, manifest, pinned_failures=pinned_failures)

    def next_actions(self, state: dict[str, Any]) -> list[str]:
        return self._resume.next_actions(state)

    def archived_credential(self, state: dict[str, Any], token_id: str) -> dict[str, Any] | None:
        """A credential archived with finished work (ADR-0011 R7), for checks outside the engine (the Lead broker, a
        run's supervisor): presenting it again is stale authority, never an unknown credential."""
        return self._archive.archived_credential(state, token_id)

    def verify_classify(self, *, token: str, work_id: str, classification: str,
                        reason: str, binding: str | None = None) -> dict[str, Any]:
        return self._evidence.verify_classify(token=token, work_id=work_id,
                                              classification=classification, reason=reason, binding=binding)

    def verify_ingest(self, *, token: str, work_id: str, evidence_id: str,
                      scope: str | None = None) -> dict[str, Any]:
        """``scope``: the primitive's (``ticket``: `verify.ingest`, ``integration``: `verify.ingest.integration`), whose
        query must pass; None (the CLI): the report's own scope decides."""
        return self._evidence.verify_ingest(token=token, work_id=work_id,
                                            evidence_id=evidence_id, scope=scope)

    def waive(self, *, token: str, work_id: str, reason: str, gate: str | None = None,
              finding: str | None = None, binding: str | None = None) -> dict[str, Any]:
        return self._evidence.waive(token=token, work_id=work_id, reason=reason, gate=gate,
                                    finding=finding, binding=binding)

    def work_accept(self, *, token: str, work_id: str, reason: str | None = None,
                    binding: str | None = None) -> dict[str, Any]:
        return self._nm.work_accept(token=token, work_id=work_id, reason=reason, binding=binding)

    def work_acknowledge_input(self, *, token: str, work_id: str, evidence_id: str, source: str,
                               reason: str, binding: str | None = None) -> dict[str, Any]:
        return self._nm.work_acknowledge_input(token=token, work_id=work_id,
                                               evidence_id=evidence_id, source=source, reason=reason, binding=binding)

    def work_assign(self, *, token: str, work_id: str, execution_profile: dict[str, Any] | None = None,
                    launch: bool = False) -> dict[str, Any]:
        return self._assignment.work_assign(token=token, work_id=work_id,
                                            execution_profile=execution_profile, launch=launch)

    def work_cancel(self, *, token: str, work_id: str, reason: str,
                    binding: str | None = None) -> dict[str, Any]:
        return self._hierarchy.work_cancel(token=token, work_id=work_id, reason=reason,
                                           binding=binding)

    def work_close(self, *, token: str, work_id: str, reason: str | None = None,
                   binding: str | None = None) -> dict[str, Any]:
        return self._hierarchy.work_close(token=token, work_id=work_id, reason=reason,
                                          binding=binding)

    def work_create(self, *, token: str, kind: str, title: str, risk_class: int,
                    mutating: bool | None = None, parent: str | None = None, depends_on: list[str] | None = None,
                    scope_paths: list[str] | None = None, goal_backwards: list[str] | None = None,
                    contract: list[str] | None = None, mandatory_gates: list[str] | None = None,
                    min_descendant_class: int | None = None, rationale: str | None = None,
                    external_refs: list[str] | None = None, body: str = "", card: str | None = None,
                    promoted_from: str | None = None, acceptance_checks: list[str] | None = None,
                    acceptance_inputs: list[str] | None = None,
                    class0_assertions: list[str] | None = None, priority: str | None = None,
                    priority_reason: str | None = None, review_ref: str | None = None,
                    request_id: str | None = None) -> dict[str, Any]:
        return self._work.work_create(token=token, kind=kind, title=title, risk_class=risk_class,
                                      mutating=mutating, parent=parent, depends_on=depends_on, scope_paths=scope_paths,
                                      goal_backwards=goal_backwards, contract=contract, mandatory_gates=mandatory_gates,
                                      min_descendant_class=min_descendant_class, rationale=rationale,
                                      external_refs=external_refs, body=body, card=card, promoted_from=promoted_from,
                                      acceptance_checks=acceptance_checks, acceptance_inputs=acceptance_inputs,
                                      class0_assertions=class0_assertions, priority=priority,
                                      priority_reason=priority_reason, review_ref=review_ref,
                                      request_id=request_id)

    def work_depend(self, *, token: str, work_id: str, add: list[str] | None = None,
                    remove: list[str] | None = None, reason: str) -> dict[str, Any]:
        return self._hierarchy.work_depend(token=token, work_id=work_id, add=add, remove=remove,
                                           reason=reason)

    def work_dispatch(self, *, token: str, work_id: str, card: str | None = None,
                      execution_profile: dict[str, Any] | None = None, launch: bool = False) -> dict[str, Any]:
        return self._nm.work_dispatch(token=token, work_id=work_id, card=card,
                                      execution_profile=execution_profile, launch=launch)

    def work_list(self, *, state_filter: str | None = None) -> dict[str, Any]:
        return self._work.work_list(state_filter=state_filter)

    def work_move(self, *, token: str, work_id: str, parent: str | None, reason: str,
                  prior_value: str | None = None) -> dict[str,
                  Any]:
        return self._hierarchy.work_move(token=token, work_id=work_id, parent=parent,
                                         reason=reason, prior_value=prior_value)

    def work_promote(self, *, token: str, work_id: str, to: str, title: str, reason: str,
                     risk_class: int | None = None, request_id: str | None = None,
                     prior_value: str | None = None) -> dict[str, Any]:
        return self._hierarchy.work_promote(token=token, work_id=work_id, to=to, title=title,
                                            reason=reason, risk_class=risk_class, request_id=request_id,
                                            prior_value=prior_value)

    def work_gate_replace(self, *, token: str, subject: str, replacement: str | None,
                          rationale: str, binding: str | None = None) -> dict[str, Any]:
        """Replace a parent's mandatory gate that can never be satisfied, on the record (ITEMS 55, option (b)): the
        `resolve` tool's `replace_gate`."""
        return self._gate_repair.gate_replace(token=token, subject=subject,
                                              replacement=replacement, rationale=rationale, binding=binding)

    def work_scope_add(self, *, token: str, subject: str, rationale: str,
                       signed: bool = False) -> dict[str, Any]:
        """Add one exact test path to one Ticket's scope, on the record (register E126): the `resolve` tool's
        `add_scope`, or `add_scope_signed` with a sign-off cited in the rationale."""
        return self._scope.scope_add(token=token, subject=subject, rationale=rationale,
                                     signed=signed)

    def gate_items(self, subject: str | None = None, *, state: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """The open stuck-gate items (ITEMS 55): resume, status and doctor name them; `resolve` settles them."""
        return self._gate_repair.gate_items(self._k.store.current() if state is None else state, subject)

    def work_reclassify(self, *, token: str, work_id: str, risk_class: int,
                        reason: str) -> dict[str, Any]:
        return self._work.work_reclassify(token=token, work_id=work_id, risk_class=risk_class,
                                          reason=reason)

    def work_reconcile(self, *, token: str, work_id: str, to: str, reason: str,
                       inspection: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._nm.work_reconcile(token=token, work_id=work_id, to=to, reason=reason,
                                       inspection=inspection)

    def work_redispatch(self, *, token: str, work_id: str, reason: str, card: str | None = None,
                        execution_profile: dict[str, Any] | None = None, launch: bool = False,
                        request_id: str | None = None) -> dict[str, Any]:
        return self._nm.work_redispatch(token=token, work_id=work_id, reason=reason, card=card,
                                        execution_profile=execution_profile, launch=launch, request_id=request_id)

    def work_roles(self, work_id: str) -> dict[str, Any]:
        return self._gates.work_roles(work_id)

    def prior_value(self, method: str, subject: str) -> str:
        """Read the binding for a standalone terminal command from committed control state."""
        state = self._k.store.current()
        if method == "harness_launch":
            return approval.run_value(state["invocations"].get(subject) or {})
        if method in {"integrate_defer", "integrate_requeue"}:
            return (entry_of(state, subject)[1] or {}).get("state", "none")
        unit = self._units.view(state, subject)
        return {
            "work_transition": lambda: unit["state"],
            "work_move": lambda: approval.parent_value(unit),
            "work_promote": lambda: approval.promotion_value(unit),
            "work_staff": lambda: approval.role_plan_digest(unit),
        }[method]()

    def work_show(self, work_id: str) -> dict[str, Any]:
        return self._work.work_show(work_id)

    def work_staff(self, *, token: str, work_id: str, execute: list[str] | None = None,
                   review: list[str] | None = None, verify: list[str] | None = None, forbid: list[str] | None = None,
                   remove: list[str] | None = None, selected_by: str = "lead", pin: bool = False,
                   reason: str | None = None, authorization: dict[str, str] | None = None,
                   prior_value: str | None = None) -> dict[str, Any]:
        return self._roles.work_staff(token=token, work_id=work_id, execute=execute,
                                      review=review, verify=verify, forbid=forbid, remove=remove,
                                      selected_by=selected_by, pin=pin, reason=reason, authorization=authorization,
                                      prior_value=prior_value)

    def work_transition(self, *, token: str, work_id: str, to: str,
                        reason: str | None = None,
                        prior_value: str | None = None) -> dict[str, Any]:
        return self._work.work_transition(token=token, work_id=work_id, to=to, reason=reason,
                                          prior_value=prior_value)

    def work_tree(self, root: str | None = None) -> dict[str, Any]:
        return self._hierarchy.work_tree(root)

    def _require_gates(self, gc: dict[str, Any], names: list[str], *, what: str) -> None:
        return self._gates.require_gates(gc, names, what=what)
