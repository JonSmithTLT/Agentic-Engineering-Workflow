"""A review of a named local ref, as a non-mutating Ticket (register E168; SYS-45; the designer's decision of
2026-11-06, (d); ADR-0008, amended).

A non-mutating Ticket may name a ref (``review_ref``). The name is fixed at creation (``resolve``): one full ref name,
never a commit, so a later checkout never changes what the Ticket reviews. The commit is fixed at each dispatch
(``pin``): the ref's commit then, with its merge-base against the authoritative branch, so each attempt reviews one
commit and says which. The executor's observation is a detached, read-only worktree at that commit, and its pack holds
the diff from the merge-base to it (``pack_view``).

AEW fetches nothing: a ref is what the operator's repository holds now, and every git call here reads through
``git.object_git`` (no replace refs, no lazy fetch, no window). What a ref name means (its accepted namespaces, its full
name, its commit) is ``aew.workspace.git``'s; what this module adds is what AEW refuses to review: the authoritative
branch, which an investigator Ticket observes, and AEW's own Ticket branches, whose change is reviewed through that
Ticket's own review.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from aew.engine import freshness as F
from aew.engine import transitions as T
from aew.errors import GitError, IllegalTransition, NotFound, PermissionDenied, Unavailable, UsageError
from aew.knowledge.evidence import REF_REVIEW
from aew.workspace import git, worktrees

# A ref review's diff, from the merge-base to the pinned commit, is in its pack whole up to this many bytes; above it,
# the pack holds its stat and changed paths with the command that reads the rest in the observation. A stated choice
# (E168 plan §3.7): a pack is read by a model, and a diff this size is already a long read.
REF_DIFF_MAX_BYTES = 256 * 1024
# The git environment of a ref review's observation checkouts, its executor's and its reviewers' and verifiers': objects
# only (no replace refs, no lazy fetch: ``git.OBJECT_ENV``), and no LFS download, since a trusted LFS filter would
# otherwise fetch the objects from wherever the reviewed commit's own LFS configuration points. LFS-tracked files are
# then checked out as their pointer files, which is what the commit holds (ADR-0008, amendment of 2026-11-27).
CHECKOUT_ENV = {**git.OBJECT_ENV, "GIT_LFS_SKIP_SMUDGE": "1"}
# The diff of two pinned commits: never an external diff tool or a text conversion, never renames guessed differently
# from one git to the next.
DIFF_ARGS = ("diff", "--no-ext-diff", "--no-textconv", "--no-color", "--no-renames")


def _aew_branch(full: str) -> bool:
    return full.startswith("refs/heads/" + worktrees.BRANCH_PREFIX)


def refuse_unreviewable(full: str, *, authoritative_branch: str) -> None:
    """Refuse a full ref name AEW does not review: the authoritative branch (``USAGE``, ``authoritative_ref``) and an
    AEW Ticket branch (``PERMISSION_DENIED``, ``aew_managed_ref``), each saying what to do instead."""
    if full == f"refs/heads/{authoritative_branch}":
        raise UsageError(f"{full} is the authoritative branch: its source is observed by an investigator Ticket (a "
                         "non-mutating Ticket without --review-ref), not reviewed as a ref", reason="authoritative_ref",
                         ref=full)
    if _aew_branch(full):
        raise PermissionDenied(
            f"{full} is an AEW Ticket branch: that Ticket's change is reviewed through its own review (`aew invoke "
            "create <T> --role reviewer`, or the `ticket_request_review` tool), and its unintegrated work stays "
            "invisible to other Tickets (ADR-0008)", reason="aew_managed_ref", ref=full)


def resolve(repo_root: Path, name: str, *, authoritative_branch: str) -> str:
    """The full ref name a Ticket created with ``--review-ref name`` records (``git.full_ref_name``), refused when AEW
    does not review it (``refuse_unreviewable``)."""
    full = git.full_ref_name(name, cwd=repo_root)
    refuse_unreviewable(full, authoritative_branch=authoritative_branch)
    return full


def pin(repo_root: Path, full: str, *, authoritative_branch: str, authoritative_commit: str) -> dict[str, Any]:
    """The pin of a ref review's attempt (``execution.ref_pin``): the commit ``full`` points at now, its merge-base with
    the authoritative commit (the first ``git merge-base --all`` prints, with how many there are), the authoritative
    branch and commit it was judged against, and any uncommitted work where the branch is checked out (reported, never
    refused: the review is of the commit). Refused, with ``reason`` in the details: a partial clone on a git that could
    fetch lazily (``UNAVAILABLE``, ``lazy_fetch_possible``), the ref gone (``NOT_FOUND``, ``unknown_ref``), a ref that
    is not a commit or lacks its objects (``git.ref_commit``), no merge-base (``ILLEGAL_TRANSITION``, ``no_merge_base``)
    and a ref already in the authoritative branch (``ILLEGAL_TRANSITION``, ``ref_already_contained``)."""
    refuse_unreviewable(full, authoritative_branch=authoritative_branch)
    if git.lazy_fetch_possible(repo_root):
        raise Unavailable("this repository is a partial clone and this git (older than 2.44) cannot be stopped from "
                          "fetching missing objects lazily, and AEW fetches nothing: review the ref in a full clone, "
                          "or upgrade git", reason="lazy_fetch_possible", ref=full)
    commit = git.ref_commit(full, cwd=repo_root)
    if commit is None:
        raise NotFound(f"{full} no longer exists; AEW fetches nothing: create or fetch it yourself and dispatch again, "
                       "or cancel the Ticket", reason="unknown_ref", ref=full)
    bases = git.merge_bases(authoritative_commit, commit, cwd=repo_root)
    if not bases:
        raise IllegalTransition(f"{full} shares no history with {authoritative_branch}, so there is no diff to review: "
                                "an investigator Ticket (without --review-ref) can study it", reason="no_merge_base",
                                ref=full, commit=commit)
    if bases[0] == commit:
        raise IllegalTransition(f"every commit of {full} ({commit[:12]}) is already in {authoritative_branch}: nothing "
                                "lies between the merge-base and the ref", reason="ref_already_contained", ref=full,
                                commit=commit)
    return {"name": full, "commit": commit, "merge_base": bases[0], "merge_bases": len(bases),
            "authoritative_branch": authoritative_branch, "authoritative_commit": authoritative_commit,
            "uncommitted": git.uncommitted_on(full, cwd=repo_root)}


def pack_view(repo_root: Path, ref_pin: dict[str, Any]) -> dict[str, Any]:
    """What a ref review's pack shows of its pin: the pin, and the diff from the merge-base to the pinned commit, whole
    up to ``REF_DIFF_MAX_BYTES``, otherwise its stat and changed paths. A pure function of two pinned commits, so a
    regenerated pack is the same."""
    base, commit = ref_pin["merge_base"], ref_pin["commit"]
    diff = git.object_git(*DIFF_ARGS, base, commit, cwd=repo_root).stdout
    view = {**ref_pin, "diff_bytes": len(diff), "diff_bound": REF_DIFF_MAX_BYTES,
            "read_rest": f"git diff {base} {commit} -- <path>"}
    if len(diff) <= REF_DIFF_MAX_BYTES:
        return {**view, "diff": diff.decode("utf-8", "replace")}
    stat = git.object_git(*DIFF_ARGS, "--stat", base, commit, cwd=repo_root).stdout.decode("utf-8", "replace")
    names = git.object_git(*DIFF_ARGS, "--name-only", base, commit, cwd=repo_root).stdout.decode("utf-8", "replace")
    return {**view, "diff": None, "stat": stat, "paths": names.splitlines()}


def attempt_view(repo_root: Path, work_id: str, unit: dict[str, Any]) -> dict[str, Any] | None:
    """What ``work show``, ``status`` and ``resume`` say of a ref review's current attempt: its pin (the ref, the
    pinned commit and merge-base) and the ref's freshness against it (``freshness.record_freshness``, the rule its
    record's freshness follows). When the ref has moved: how (``moved``), "the ref has moved since this review"
    (``detail``), and ``next``, the step that reviews the new commit (``next_step``). None for a Ticket that names no
    ref, or has no pinned attempt yet. A git that cannot be read leaves the status UNKNOWN with git's message."""
    pin = (unit.get("execution") or {}).get("ref_pin")
    if not unit.get("review_ref") or not pin:
        return None
    view = {"ref": pin["name"], "pinned_commit": pin["commit"], "merge_base": pin["merge_base"]}
    try:
        fresh = F.record_freshness(repo_root, {"kind": REF_REVIEW, "reviewed_ref": pin}, None)
    except GitError as exc:
        return {**view, "status": F.UNKNOWN, "detail": exc.message}
    view |= {"status": fresh["status"], "current_commit": fresh["current_commit"]}
    if fresh["status"] == F.CURRENT:
        return view
    return {**view, "moved": fresh["moved"], "detail": F.REF_MOVED,
            **({"next": step} if (step := next_step(work_id, unit, fresh["moved"])) else {})}


def moved_line(view: dict[str, Any] | None) -> str | None:
    """``attempt_view``'s one line when the ref has moved: the design's words, how it moved, the commit reviewed and
    the step that reviews the new one. None while the ref is where the attempt pinned it."""
    if not view or "moved" not in view:
        return None
    return (f"{view['detail']} ({view['ref']} {view['moved']}, reviewed {view['pinned_commit'][:12]})"
            + (f": {view['next']}" if view.get("next") else ""))


# States from which the Ticket's next step is a dispatch (after a plan revision, from REPLAN_REQUIRED), which pins the
# ref's current commit itself, so a redispatch on top of it would be a needless extra attempt.
NEXT_DISPATCH_PINS = frozenset({"READY", "BLOCKED", "REPLAN_REQUIRED"})


def next_step(work_id: str, unit: dict[str, Any], moved: str) -> str | None:
    """The step that reviews a moved ref's new commit: a redispatch, which re-pins (``work redispatch``), from the
    states it starts from; none beyond the next dispatch from ``NEXT_DISPATCH_PINS``; from INTERRUPTED, the
    reconcile first; from ESCALATED, when the Ticket left a phase before RUNNING, the replan (a return from escalation
    goes no later than the phase it left); from another state, the Lead's edge back to RUNNING (from
    VERIFICATION_FAILED, the one classification that leads there), then the redispatch; for a DONE Ticket a new ref
    review Ticket, since a finished review stays the review of its commit. None when the ref is gone (a redispatch is
    refused until it exists again) or the Ticket is CANCELLED."""
    from aew.engine.nonmutating_ops import EXECUTE_STATES  # local: that module dispatches through this one

    state = unit["state"]
    if moved == F.DELETED or state == "CANCELLED":
        return None
    if state == "DONE":
        return (f"a new ref review Ticket reviews the new commit (`aew work create ticket --non-mutating "
                f"--review-ref {unit['review_ref']} --class <0-4> --title <title>`), then plan and dispatch it")
    redispatch = f"`{T.operation_command('work.redispatch', work_id)}`"
    if state in EXECUTE_STATES:
        return f"{redispatch} reviews the new commit"
    if state in NEXT_DISPATCH_PINS:
        return f"{work_id}'s next dispatch pins the ref's current commit, so it reviews the new one"
    if state == "INTERRUPTED":
        return (f"after inspection, `aew work reconcile {work_id} --to <phase> --reason <reason>` (ASSIGNED or "
                f"RUNNING, no later than the phase it was interrupted in), then {redispatch} reviews the new commit")
    if state == "ESCALATED" and T.PHASE_ORDER.get(unit.get("escalated_from") or "", -1) < T.PHASE_ORDER["RUNNING"]:
        # A return from escalation goes no later than the phase the Ticket left, so one that left before RUNNING
        # cannot take the edge back to RUNNING: it replans, and the dispatch after the plan pins the new commit.
        return (f"`{T.command(state, 'REPLAN_REQUIRED', work_id)}` (a return from escalation goes no later than the "
                f"phase {work_id} left, which is before RUNNING), then a plan revision: {work_id}'s next dispatch pins "
                "the ref's current commit, so it reviews the new one")
    back = T.command(state, "RUNNING", work_id)
    if back:
        back = back.replace("<CLASS>", next(c for c, to in T.VERIFICATION_CLASSIFICATIONS.items() if to == "RUNNING"))
        return f"`{back}`, then {redispatch} reviews the new commit"
    return None
