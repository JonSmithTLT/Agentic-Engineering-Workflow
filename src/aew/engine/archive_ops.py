"""ADR-0011 archival: finished work leaves the hot state at the commit that finishes it (implementation plan R3–R7).

``Archive.finalize`` is a transaction finalizer (R6). Inside every Lead transaction, just before the commit, it
moves each unit that is DONE or CANCELLED (deepest first) out of what is serialized:
- its bundle (``work/<id>/archive.yaml``: the unit, its invocations and their credentials) is written immutably and
  appended to the history manifest (``aew.history``), whose new root replaces ``cold.root``;
- each ancestor's summary is updated: archived child counts and the pinned additive digest accumulator (R3), the
  transitive count of DONE Tickets below it, and its integration frontier (R5);
- a hot dependency edge to an archived unit keeps the facts it needs in ``archived_refs`` (R4);
- a workspace retained after integration stays visible in ``retained_workspaces`` until its directory is gone (R7);
- ``recent`` keeps the last few archived units for views.

The working state the operation's own code holds is never changed (R6): the finalizer hands the store a projection
(``ctx.commit_state``). A v1 project is never archived; ``aew migrate`` (P2d) moves it to v2.

The cold side is also read here: an archived unit's bundle by id, and the bundle that holds an archived invocation
or credential, through the derived index (``aew.history.index``).
"""

from __future__ import annotations

import copy
import hashlib
import threading
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any

from aew.coordination import layout as coordination
from aew.engine import hierarchy as H
from aew.engine.request_ids import prune_archived
from aew.errors import HistoryMoved, IntegrityError, LockTimeout, ValidationFailed
from aew.history import manifest as M
from aew.history import store as history_store
from aew.history.index import INDEX_REL, HistoryIndex
from aew.history.store import History, annotation_rel, bundle_rel
from aew.history.store import prewrite as prewrite_record
from aew.knowledge import evidence as E
from aew.knowledge.records import format_id
from aew.maps import slices
from aew.schemas import validate
from aew.util import dump_yaml, load_yaml, parse_frontmatter, sha256_bytes, sha256_file, utc_now
from aew.workspace import git, worktrees

if TYPE_CHECKING:
    from aew.engine.base import Kernel, TxnContext

V2 = "aew/control/v2"
ARCHIVE_SCHEMA = "aew/archive/v2"  # v2: the bundle always records ``cited_evidence`` (independent P3 re-review)
LEGACY_ARCHIVE_SCHEMA = "aew/archive/v1"  # archived before that: a CLOSURE annotation records its cited checks
ARCHIVE_SCHEMAS = frozenset({ARCHIVE_SCHEMA, LEGACY_ARCHIVE_SCHEMA})
CLOSURE = "cited_evidence"  # the annotation that pins a legacy bundle's cited checks (``aew migrate`` on v2)
ANNOTATION_SCHEMA = "aew/annotation/v1"
LEAD_SCHEMA = "aew/lead-archive/v1"
LEAD_KINDS = frozenset({"lead", "handoff_offer"})
RECENT = 20
BUSY_WAIT_IN_TXN_S = 2.0  # how long a transaction waits on a busy history index before building a private one
ACC_MOD = 2 ** 256


def is_v2(state: dict[str, Any]) -> bool:
    return state.get("schema") == V2


VERIFIER_MASK = "<redacted>"


def redact(value: Any) -> Any:
    """A record for display or for a pack: credential verifiers are hashes of secrets and never shown."""
    if isinstance(value, dict):
        return {k: VERIFIER_MASK if k == "verifier" else redact(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [redact(v) for v in value]
    return value


def for_display(record: Any) -> Any:
    """A historical record as the Lead's read views give it (`aew history show`, the history search index):
    :func:`redact`, and every pinned pack as :func:`slices.for_lead` gives it, an invocation's ``pack`` and an archived
    unit's ``invocations[*].pack``. The map slice's body is the worker's navigation, not the Lead's."""
    shown = redact(record)
    if not isinstance(shown, dict):
        return shown
    if "pack" in shown:
        shown["pack"] = slices.for_lead(shown["pack"])
    invocations = shown.get("invocations")
    if isinstance(invocations, dict):
        shown["invocations"] = {inv_id: {**inv, "pack": slices.for_lead(inv["pack"])}
                                if isinstance(inv, dict) and "pack" in inv else inv
                                for inv_id, inv in invocations.items()}
    return shown


def pinned_records(entry: dict[str, Any], raw: bytes,
                   closure: dict[str, dict[str, int]] | None = None) -> list[tuple[str, str]]:
    """The records an archived unit's bundle pins by path and hash, which a verification checks with the bundle
    (ADR-0011: a full verification covers every record reachable from the root): the unit's own record, its plans,
    its ingested evidence, the check results its verification cites, and its completion record; ``evidence_pins``
    adds what each of those pins in turn (a check's log). Not the invocations' context packs: they live in ``local/``,
    which is derived and disposable, and are checked by regenerating them (``context pack``), never by an audit.

    A bundle archived before it recorded its cited checks (``LEGACY_ARCHIVE_SCHEMA``) has them pinned by a later
    ``CLOSURE`` annotation instead, whose pins are returned for that annotation. ``closure``, when given, collects
    both by unit id with their entry's position (``legacy`` and ``closed``), so that an audit can tell a legacy unit
    whose closure was never recorded."""
    if entry["kind"] == "annotation" and entry.get("rel") == CLOSURE:
        doc = _yaml(entry, raw)
        if closure is not None:
            closure["closed"][doc["subject"]["id"]] = entry["seq"]
        return sorted({(e["path"], e["sha256"]) for e in doc.get("cited_evidence") or []})
    if entry["kind"] != "unit":
        return []
    doc = _yaml(entry, raw)
    if closure is not None and doc.get("schema") == LEGACY_ARCHIVE_SCHEMA:
        closure["legacy"][entry["id"]] = entry["seq"]
    return sorted(set(unit_pins(doc["unit"]) + [(e["path"], e["sha256"]) for e in doc.get("cited_evidence") or []]))


def unit_pins(unit: dict[str, Any]) -> list[tuple[str, str]]:
    """Files pinned directly by a committed work unit, whether hot or archived."""
    pins = []
    if unit.get("record") and unit.get("record_sha256"):
        pins.append((unit["record"], unit["record_sha256"]))
    pins += [(p["path"], p["sha256"]) for p in unit.get("plans") or [] if p.get("path") and p.get("sha256")]
    pins += [(e["path"], e["sha256"]) for e in unit.get("evidence") or [] if e.get("path") and e.get("sha256")]
    if unit.get("completion_record") and unit.get("completion_sha256"):
        pins.append((unit["completion_record"], unit["completion_sha256"]))
    pins += [(s["path"], s["sha256"]) for s in unit.get("stage_intents") or []]  # its ended stages (M4-E E3)
    pins += [(d["path"], d["sha256"]) for d in unit.get("dispositions") or []]  # its dispositions (M4-E E5b)
    pins += [(c["path"], c["sha256"]) for c in (unit.get("policy") or {}).get("corrections") or []]  # ITEMS 55
    pins += [(c["record"], c["sha256"]) for c in unit.get("scope_corrections") or []]  # its scope adds (E126)
    pins += [(p["seal"], p["sha256"]) for p in unit.get(coordination.UNIT_KEY) or []]  # its sealed threads (F9-A)
    return sorted(set(pins))


def _yaml(entry: dict[str, Any], raw: bytes) -> dict[str, Any]:
    try:
        return load_yaml(raw.decode("utf-8"), source=entry["path"])
    except UnicodeDecodeError as exc:
        raise IntegrityError(f"{entry['path']} is not UTF-8 text") from exc


def evidence_pins(rel: str, raw: bytes) -> list[tuple[str, str]]:
    """What a pinned record itself pins by path and hash: an evidence record its frontmatter ``evidence`` (a check's
    log, a report's attachments), once its seal is checked, so the record must still be the one the engine sealed; and
    a coordination seal record its thread, once its schema validates (F9-A plan D-16, N4), so a full verification
    covers the thread's bytes. Other records pin nothing further."""
    if coordination.SEAL_RE.match(rel):
        try:
            seal = load_yaml(raw.decode("utf-8"), source=rel)
        except UnicodeDecodeError as exc:
            raise IntegrityError(f"{rel} is not UTF-8 text") from exc
        validate("coordination-seal", seal, source=rel)
        return [(seal["thread"]["path"], seal["thread"]["sha256"])]
    if not (rel.startswith("evidence/") and rel.endswith(".md")):
        return []
    try:
        meta, _ = E.parse_sealed(raw.decode("utf-8"), rel)
    except UnicodeDecodeError as exc:
        raise IntegrityError(f"{rel} is not UTF-8 text") from exc
    return [(p["path"], p["sha256"]) for p in meta.get("evidence") or []
            if isinstance(p, dict) and isinstance(p.get("path"), str) and isinstance(p.get("sha256"), str)]


def cited_checks(aew_root: Path, wid: str, unit: dict[str, Any]) -> list[dict[str, Any]]:
    """The check results ``unit``'s ingested verification reports cite and it did not ingest itself, each pinned by
    its hash now (independent P3 review, P3-2): they are part of the evidence its completion rests on, so the history
    keeps them reachable and a full audit covers them. Nothing is pinned that is not what the engine recorded
    (P3-R1): each report must match the hash recorded at ingest, and each cited check must be a sealed, schema-valid
    check result of this unit under its own id, whose own pins (its log) still hold. Anything else is refused."""
    ingested = {r["id"] for r in unit.get("evidence") or []}
    out: dict[str, dict[str, Any]] = {}
    for ref in unit.get("evidence") or []:
        if ref.get("kind") != "verification":
            continue
        raw = _bytes(aew_root / ref["path"])
        if raw is None or sha256_bytes(raw) != ref["sha256"]:
            raise IntegrityError(f"{wid}'s verification {ref['id']} is missing or not the record it ingested; "
                                 "the unit cannot be archived", path=ref["path"])
        meta, _ = parse_frontmatter(raw.decode("utf-8"), source=ref["path"])
        for claim in (meta.get("verification") or {}).get("claims") or []:
            for cid in claim.get("checks") or []:
                if cid in ingested or cid in out:
                    continue
                rel = f"evidence/{wid}/{cid}.md"
                out[cid] = {"id": cid, "kind": "check_result", "path": rel,
                            "sha256": _sealed_check(aew_root, wid, ref["id"], cid, rel), "cited_by": ref["id"]}
    return [out[c] for c in sorted(out)]


def _bytes(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except OSError:
        return None


def _sealed_check(aew_root: Path, wid: str, by: str, cid: str, rel: str) -> str:
    """The hash of ``wid``'s check result ``cid``, once it is shown to be what the engine recorded (P3-R1)."""
    raw = _bytes(aew_root / rel)
    if raw is None:
        raise IntegrityError(f"{wid}'s verification {by} cites {cid}, which is missing; the unit cannot be archived",
                             path=rel)
    try:
        meta, _ = E.parse_sealed(raw.decode("utf-8"), rel)
        pins = evidence_pins(rel, raw)
    except (UnicodeDecodeError, IntegrityError, ValidationFailed) as exc:
        raise IntegrityError(f"{wid}'s verification {by} cites {cid}, which is not the record the engine sealed "
                             f"({getattr(exc, 'message', exc)}); the unit cannot be archived", path=rel) from exc
    if (meta.get("id"), meta.get("work_unit"), meta.get("kind")) != (cid, wid, "check_result"):
        raise IntegrityError(f"{wid}'s verification {by} cites {cid}, but {rel} records {meta.get('kind')} "
                             f"{meta.get('id')} of {meta.get('work_unit')}; the unit cannot be archived", path=rel)
    for pin_rel, pin_sha in pins:
        if sha256_file(aew_root / pin_rel) != pin_sha:
            raise IntegrityError(f"{wid}'s check {cid} pins {pin_rel}, which is missing or changed; the unit cannot "
                                 "be archived", path=pin_rel)
    return sha256_bytes(raw)


def held_evidence(aew_root: Path, bundle: dict[str, Any], evidence_id: str) -> tuple[dict[str, Any], dict[str, Any],
                                                                                        str]:
    """An archived unit's evidence record (its reference in the bundle, its metadata and body): one it ingested, or
    a check result its verification cites, verified against the hash recorded at ingest or at archival. ``bundle``
    may also be a ``CLOSURE`` annotation, which pins the cited checks of a unit archived before bundles did."""
    ref = next((r for r in [*(bundle.get("unit") or {}).get("evidence", []), *bundle.get("cited_evidence", [])]
                if r["id"] == evidence_id), None)
    if ref is None:
        raise IntegrityError(f"{bundle['id']}'s bundle does not record evidence {evidence_id}")
    path = aew_root / ref["path"]
    found = sha256_file(path)
    if found is None or found != ref.get("sha256", found):
        raise IntegrityError(f"evidence record {evidence_id} is "
                             + ("missing" if found is None else "not the content its unit recorded"),
                             held_by=bundle["id"])
    meta, body = parse_frontmatter(path.read_text(encoding="utf-8"), source=ref["path"])
    return ref, meta, body


def evidence_source(meta: dict[str, Any]) -> str:
    """Who wrote an evidence record: the engine (a check result) or a model (everything an agent submitted)."""
    return "engine" if meta.get("kind") == "check_result" else "model"


def advance_cold(cold: dict[str, Any], root: dict[str, Any], entries: list[dict[str, Any]]) -> dict[str, Any]:
    """``cold`` with its root advanced over ``entries`` (in order), keeping the two dates audit status needs, so that
    ``status`` and ``resume`` never read the history for them (invariant 11): ``first_at``, the first entry's time,
    and ``unverified_since``, the time of the oldest entry the verified root does not cover (absent when it covers
    everything). ``cold["verified"]`` is the verified root this commit makes current."""
    old = cold["root"]["count"]
    out = dict(cold, root=root)
    if old == 0 and entries:
        out["first_at"] = entries[0]["at"]
    verified = (cold.get("verified") or {}).get("count", 0)
    if verified >= root["count"]:
        out.pop("unverified_since", None)
    elif verified >= old:  # the first unverified entry is one of these
        out["unverified_since"] = entries[verified - old]["at"]
    return out


def child_leaf(work_id: str, state: str, completion_sha256: str | None) -> int:
    """An archived child's term in its parent's accumulator (R3); golden vectors pin it."""
    body = M.canonical_json({"id": work_id, "state": state, "completion_sha256": completion_sha256})
    return int.from_bytes(hashlib.sha256(b"aew-child-v2\0" + body).digest(), "big")


def add_leaf(acc_hex: str, leaf: int, sign: int = 1) -> str:
    return f"{(int(acc_hex, 16) + sign * leaf) % ACC_MOD:064x}"


SUBTREE = ("done_tickets_subtree", "cancelled_tickets_subtree")


def tickets_in(unit: dict[str, Any]) -> dict[str, int]:
    """The finished Tickets a unit accounts for, DONE and CANCELLED: itself, or (a parent) every one counted below
    it."""
    if unit["kind"] == "ticket":
        return {"done_tickets_subtree": int(unit["state"] == "DONE"),
                "cancelled_tickets_subtree": int(unit["state"] == "CANCELLED")}
    s = H.archived_summary(unit)
    return {k: s[k] for k in SUBTREE}


def _add_counts(unit: dict[str, Any], counts: dict[str, int], sign: int) -> None:
    s = H.archived_summary(unit)
    for k, n in counts.items():
        s[k] += sign * n
    unit["archived_children"] = s


def integrated_commits(unit: dict[str, Any]) -> dict[str, str]:
    """The integrated commits a unit adds to its ancestors' frontiers (R5): its own, or (a parent) its frontier."""
    if unit["kind"] == "ticket":
        commit = (unit.get("integration") or {}).get("commit")
        return {commit: unit["id"]} if commit and unit.get("mutating") and unit["state"] == "DONE" else {}
    return dict(unit.get("integration_frontier") or {})


def _pending_tail(state: dict[str, Any]) -> dict[str, Any] | None:
    """The history tail's write in ``state``'s own last transition (its ``before`` and ``after`` hashes), or None:
    what a reader of a committed revision whose staged writes are not applied yet finds pending
    (``ControlStore._commit``)."""
    txn = (state.get("last_transition") or {}).get("txn") or {}
    for w in txn.get("writes") or ():
        if isinstance(w, dict) and w.get("path") == M.TAIL_REL:
            return w
    return None


def _os_failure(exc: BaseException) -> bool:
    """Whether a history read failed because the operating system would not let a file be read just then (on Windows,
    a sharing violation during a writer's replace), not because the file is missing or holds the wrong bytes. On POSIX
    such an error is persistent, and damage (review of #178, finding H)."""
    if not history_store.TRANSIENT_READ_ERRORS:
        return False
    cause: BaseException | None = exc
    while cause is not None:
        if isinstance(cause, OSError) and not isinstance(cause, FileNotFoundError):
            return True
        cause = cause.__cause__
    return False


class Archive:
    """Archival at commit time, and the reading of archived records."""

    def __init__(self, k: Kernel) -> None:
        self.k = k
        self.cold = History(k.aew_root)
        self._synced: tuple[tuple[int, str], tuple[int, int] | None, HistoryIndex] | None = None
        self._reader = threading.local()  # a lock-free reader's bound on the index (``lockfree_reads``)

    @contextmanager
    def lockfree_reads(self, wait_s: float) -> Iterator[None]:
        """Archived reads, on this thread, that never take the control lock and never wait long on the derived
        index: an index busy past ``wait_s`` is ``LockTimeout`` on a sync and ``sqlite3.DatabaseError`` on a query of an
        index already synced, and a sync that meets a later commit is ``HistoryMoved`` instead of the re-read of state
        (``store.current()``) that a CLI reader does (register F20.8: the dashboard's ``/maps``, which a reader polls).
        The caller reports these as "read again later"; any other ``IntegrityError`` is damage, reported as such."""
        previous = getattr(self._reader, "wait_s", None)
        self._reader.wait_s = wait_s
        try:
            yield
        finally:
            self._reader.wait_s = previous

    # ------------------------------------------------------------------ the finalizer (R6)

    def finalize(self, ctx: TxnContext) -> None:
        state = ctx.state
        if not is_v2(state):
            return
        work = state["work"]
        order = sorted((w for w, u in work.items() if u["state"] in H.TERMINAL),
                       key=lambda w: (-H.depth(state, w), w))
        retained = self._retained(state, order)
        archived = set(order)
        lead_ended = self._ended_lead_credentials(state)
        retired = self._retired_observations(state, order)
        # Removing a retired observation is an obligation that outlives its invocation: it stays listed until the
        # directory is gone, and every commit retries it, so a crash or a failed removal never loses it.
        ctx.after_commit.extend(lambda p=o["path"]: self._prune_observation(p) for o in retired)
        if not order and not ctx.annotations and not ctx.entries and not lead_ended \
                and retained == state.get("retained_workspaces", []) \
                and retired == state.get("retired_observations", []) and self._refs_unchanged(state, archived):
            return
        # The operation's own entries go first, so the root right after them is known when it is staged (an audit
        # records that root as verified; anything archived in the same commit follows it).
        entries: list[dict[str, Any]] = list(ctx.entries)
        facts, recent, gone_invocations, gone_tokens = {}, [], set(), set()
        issued = self._issued_to(state) if order else {}
        for wid in order:
            unit = work[wid]
            invocations = [i for i in unit.get("invocations", []) if i in state["invocations"]]
            tokens = self._tokens_of(state, invocations, issued)
            if unit.get("completion_record") and not unit.get("completion_sha256"):
                unit["completion_sha256"] = sha256_file(self.k.aew_root / unit["completion_record"])
            cited = cited_checks(self.k.aew_root, wid, unit)
            bundle = dump_yaml({
                "schema": ARCHIVE_SCHEMA, "id": wid, "unit": unit,
                "invocations": {i: state["invocations"][i] for i in invocations},
                "tokens": {t: state["tokens"][t] for t in tokens}, "cited_evidence": cited})
            sha = self._write_record(ctx.session, bundle_rel(wid), bundle, prewrite=ctx.prewrite)
            at = ((unit.get("history") or [{}])[-1].get("at")) or utc_now()
            entries.append(self._entry(wid, unit, sha, at, invocations, tokens, cited))
            facts[wid] = self._facts(unit, sha)
            recent.append({"id": wid, "kind": unit["kind"], "state": unit["state"], "title": unit["title"], "at": at,
                           "parent": unit.get("parent")})
            self._join(state, unit.get("parent"), dict(unit, id=wid), subtree=False)
            gone_invocations.update(invocations)
            gone_tokens.update(tokens)
        entries += self._annotation_entries(ctx)
        if lead_ended:
            entries.append(self._lead_entry(ctx.session, state, lead_ended, prewrite=ctx.prewrite))
            gone_tokens.update(lead_ended)
        root = state["cold"]["root"]
        if entries:
            root = self.cold.append(ctx.session, root, entries)
        hot = {w: u for w, u in work.items() if w not in archived}
        projected = dict(state)
        projected["work"] = hot
        prune_archived(projected, archived)
        projected["invocations"] = {i: v for i, v in state["invocations"].items() if i not in gone_invocations}
        projected["tokens"] = {t: v for t, v in state["tokens"].items() if t not in gone_tokens}
        counts = Counter({"done": 0, "cancelled": 0, **(state["cold"].get("archived") or {})})
        counts.update(work[w]["state"].lower() for w in order)
        projected["cold"] = dict(advance_cold(state["cold"], root, entries), archived=dict(sorted(counts.items())))
        # Most recently finished last: a commit that archives several units (a cascade, a migration) writes them
        # deepest first, which says nothing about when each finished (the sort is stable for equal times).
        recent.sort(key=lambda r: r["at"])
        projected["recent"] = (list(state.get("recent", [])) + recent)[-RECENT:]
        projected["archived_refs"] = self._archived_refs(state, hot, facts)
        projected["retained_workspaces"] = retained
        projected["retired_observations"] = retired
        ctx.commit_state = projected

    # ------------------------------------------------------------------ ended Lead credentials

    @staticmethod
    def _ended_lead_credentials(state: dict[str, Any]) -> list[str]:
        current = state["lead"].get("token_id")
        return sorted(t for t, rec in state["tokens"].items()
                      if rec["kind"] in LEAD_KINDS and rec.get("revoked_at") and t != current)

    def _write_record(self, session: Any, rel: str, content: str, *, prewrite: bool = False) -> str:
        """An immutable history record for this transition: staged in its redo record, or (``prewrite``: a
        migration, R8) written now and referenced by hash. Either way its SHA-256."""
        if prewrite:
            sha = prewrite_record(self.k.aew_root, rel, content)
            session.prewritten(rel, sha)
            return sha
        return self.cold.write_record(session, rel, content)

    def _lead_entry(self, session: Any, state: dict[str, Any], ended: list[str], *,
                    prewrite: bool = False) -> dict[str, Any]:
        """Ended Lead and handoff-offer credentials leave the hot state, one record per change of the seat: a superseded
        Lead presenting one again is told so (R7), and the hot state does not grow with the number of generations."""
        state["counters"]["lead_archive"] = state["counters"].get("lead_archive", 0) + 1
        n = state["counters"]["lead_archive"]
        rid, rel = f"LEAD-{n:04d}", f"history/lead/{n:06d}.yaml"
        sha = self._write_record(session, rel, dump_yaml({
            "schema": LEAD_SCHEMA, "id": rid, "generation": state["lead"]["generation"],
            "tokens": {t: state["tokens"][t] for t in ended}}), prewrite=prewrite)
        return {"kind": "lead", "id": rid, "path": rel, "sha256": sha, "at": utc_now(), "source": "engine",
                "links": {"tokens": ended}}

    def end_lead_credentials(self, session: Any) -> dict[str, Any] | None:
        """For the Lead's own commits outside ``lead_txn`` (acquire, handoff accept, takeover): archive the credentials
        the change of seat just ended, in the same commit. Returns the state to commit (the ended credentials out, the
        history root advanced), or None when nothing ended. The working state is left as it is, like the archival
        finalizer's projection (ADR-0011 R6), so the commit's typed events still see the revocations (ADR-0012 D2)."""
        state = session.state
        if not is_v2(state):
            return None
        ended = self._ended_lead_credentials(state)
        if not ended:
            return None
        entry = self._lead_entry(session, state, ended)
        projected = dict(state)
        projected["tokens"] = {t: rec for t, rec in state["tokens"].items() if t not in ended}
        projected["cold"] = advance_cold(state["cold"], self.cold.append(session, state["cold"]["root"], [entry]),
                                         [entry])
        return projected

    # ------------------------------------------------------------------ annotations (moves of archived units, R3)

    def annotate(self, ctx: TxnContext, subject: str, rel: str, obj: str | None, *, decision: str | None = None,
                 note: str | None = None, cited: list[dict[str, Any]] | None = None) -> str:
        """Record a later fact about an archived unit: an immutable annotation and its manifest entry, written by this
        transition's finalizer. The unit's bundle is never rewritten (ADR-0011). ``cited``: the cited checks a
        ``CLOSURE`` annotation pins."""
        state = ctx.state
        state["counters"]["annotation"] = state["counters"].get("annotation", 0) + 1
        an_id = format_id("AN", state["counters"]["annotation"])
        ctx.annotations.append({"id": an_id, "subject": subject, "rel": rel, "object": obj, "decision": decision,
                                "note": note, "at": utc_now(), "generation": state["lead"]["generation"],
                                **({"cited_evidence": cited} if cited is not None else {})})
        return an_id

    def legacy_units(self, state: dict[str, Any]) -> list[str]:
        """Archived units whose bundle predates ``cited_evidence`` and whose closure no annotation records yet: what
        ``aew migrate`` upgrades on a v2 project (independent P3 re-review, P3-R2). Reads every unit bundle once."""
        if not is_v2(state):
            return []
        index = self._index(state)
        units = index.list(kind="unit")
        if not units:
            return []
        closed = {a["subject"] for a in index.list(kind="annotation") if a.get("rel") == CLOSURE}
        return sorted({e["id"] for e in units
                       if e["id"] not in closed and self.record(e).get("schema") == LEGACY_ARCHIVE_SCHEMA})

    def close_legacy(self, ctx: TxnContext, work_ids: list[str]) -> list[dict[str, Any]]:
        """For each legacy unit, append a ``CLOSURE`` annotation pinning the checks its verification cites, validated
        exactly as archival validates them now (``cited_checks``: the report against its ingest hash from the
        authenticated bundle, each check's seal, identity, unit, kind and log). The bundles are never rewritten. A unit
        whose cited evidence is not what the engine recorded refuses the whole upgrade."""
        out = []
        for wid in work_ids:
            entry = [e for e in self._index(ctx.state).by_id(wid) if e["kind"] == "unit"][-1]
            cited = cited_checks(self.k.aew_root, wid, self.record(entry)["unit"])
            an_id = self.annotate(ctx, wid, CLOSURE, None, cited=cited,
                                  note="the checks its verification cites, pinned after archival (ADR-0011 P3)")
            out.append({"id": wid, "annotation": an_id, "cited": [c["id"] for c in cited]})
        return out

    def _annotation_entries(self, ctx: TxnContext) -> list[dict[str, Any]]:
        if not ctx.annotations:
            return []
        index = self._index(ctx.state)
        written: Counter[str] = Counter()
        out = []
        for a in ctx.annotations:
            subject = [e for e in index.by_id(a["subject"]) if e["kind"] == "unit"][-1]
            written[a["subject"]] += 1
            rel = annotation_rel(a["subject"], len(index.annotations(a["subject"])) + written[a["subject"]])
            record = dump_yaml({"schema": ANNOTATION_SCHEMA, "id": a["id"],
                                "subject": {"id": a["subject"], "entry_seq": subject["seq"],
                                            "bundle_sha256": subject["sha256"]},
                                "rel": a["rel"], "object": a["object"], "at": a["at"],
                                "actor": {"generation": a["generation"]}, "decision": a["decision"],
                                "source": "engine", "note": a["note"],
                                **({CLOSURE: a[CLOSURE]} if CLOSURE in a else {})})
            sha = self.cold.write_record(ctx.session, rel, record)
            links = ({"evidence": sorted(c["id"] for c in a[CLOSURE])} if CLOSURE in a
                     else {a["rel"]: [a["object"]] if a["object"] else []})
            out.append({"kind": "annotation", "id": a["id"], "path": rel, "sha256": sha, "at": a["at"],
                        "subject": a["subject"], "rel": a["rel"], "source": "engine",
                        "links": {k: v for k, v in links.items() if v}})
        return out

    @staticmethod
    def _retired_observations(state: dict[str, Any], order: list[str]) -> list[dict[str, str]]:
        """Observation worktrees whose invocation is archived (by this commit or an earlier one) and that are still on
        disk: ``retired_observations``, until each directory is gone."""
        out = {o["path"]: o for o in state.get("retired_observations", []) if Path(o["path"]).exists()}
        for wid in order:
            for inv_id in state["work"][wid].get("invocations", []):
                path = ((state["invocations"].get(inv_id) or {}).get("observation") or {}).get("path")
                if path and Path(path).exists():
                    out[path] = {"invocation": inv_id, "path": path}
        return [out[p] for p in sorted(out)]

    def _prune_observation(self, path: str) -> None:
        """Remove a retired observation worktree of an archived invocation, after the commit. A failure leaves it
        listed in ``retired_observations``; the next commit retries it."""
        if Path(path).exists():
            worktrees.remove(self.k.repo_root, path)

    @staticmethod
    def _issued_to(state: dict[str, Any]) -> dict[str, list[str]]:
        """The credentials issued to each invocation, by its id: one pass over the tokens per commit, not per unit
        (a migration archives every terminal unit in one commit)."""
        issued: dict[str, list[str]] = {}
        for t, rec in state["tokens"].items():
            if rec["scope"].get("invocation_id"):
                issued.setdefault(rec["scope"]["invocation_id"], []).append(t)
        return issued

    @staticmethod
    def _tokens_of(state: dict[str, Any], invocations: list[str], issued: dict[str, list[str]]) -> list[str]:
        """Every credential an invocation ever held: current, rotated (runs) and any other issued to it."""
        out = {state["invocations"][i].get("token_id") for i in invocations} - {None}  # custodians hold none
        out.update(r["token_id"] for i in invocations for r in state["invocations"][i].get("runs") or []
                   if r.get("token_id"))
        out.update(t for i in invocations for t in issued.get(i, []))
        return sorted(t for t in out if t in state["tokens"])

    @staticmethod
    def _entry(wid: str, unit: dict[str, Any], sha: str, at: str, invocations: list[str],
               tokens: list[str], cited: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        links = {"depends_on": sorted({e["id"] for e in unit.get("depends_on", [])}),
                 "invocations": invocations, "tokens": tokens,
                 "evidence": sorted({e["id"] for e in [*unit.get("evidence", []), *(cited or [])]}),
                 "integration_commit": [c] if (c := (unit.get("integration") or {}).get("commit")) else [],
                 "completion": [unit["completion_record"]] if unit.get("completion_record") else [],
                 "stage_intents": [s["id"] for s in unit.get("stage_intents") or []],
                 # by id and by subject (an anomaly is found by its own id once disposed of: M4-E E5b)
                 "dispositions": sorted({x for d in unit.get("dispositions") or [] for x in (d["id"], d["subject"])})}
        return {"kind": "unit", "id": wid, "path": bundle_rel(wid), "sha256": sha, "at": at, "state": unit["state"],
                "unit_kind": unit["kind"], "title": unit["title"], "parent": unit.get("parent"), "source": "engine",
                "links": {k: v for k, v in links.items() if v}}

    @staticmethod
    def _facts(unit: dict[str, Any], sha: str) -> dict[str, Any]:
        """What a hot dependency edge needs to know about an archived unit (R4)."""
        out: dict[str, Any] = {"kind": unit["kind"], "mutating": unit.get("mutating"), "state": unit["state"],
                               "bundle_sha256": sha}
        if (unit.get("integration") or {}).get("commit"):
            out["integration_commit"] = unit["integration"]["commit"]
        record = (unit.get("execution") or {}).get("record")
        if record:
            out["record"] = record
        if unit.get("integration_frontier"):
            out["integration_frontier"] = unit["integration_frontier"]
        if unit.get("completion_sha256"):
            out["completion_sha256"] = unit["completion_sha256"]
        if unit.get("mode"):
            out["mode"] = unit["mode"]
        return out

    def _join(self, state: dict[str, Any], parent: str | None, unit: dict[str, Any], *, subtree: bool) -> None:
        """An archived child joins ``parent``'s summary (R3): its count and leaf, and for every ancestor from
        ``parent`` up, the DONE Tickets it accounts for and its integrated commits (R5). At archival only the unit
        itself is new to its ancestors (its descendants were counted when they were archived); a move brings its whole
        subtree (``subtree``)."""
        if not parent:
            return
        p = state["work"][parent]
        s = H.archived_summary(p)
        s["done" if unit["state"] == "DONE" else "cancelled"] += 1
        s["acc"] = add_leaf(s["acc"], child_leaf(unit["id"], unit["state"], unit.get("completion_sha256")))
        p["archived_children"] = s
        counts = tickets_in(unit) if subtree or unit["kind"] == "ticket" else {}
        commits = integrated_commits(unit) if subtree or unit["kind"] == "ticket" else {}
        for anc in [parent, *H.ancestors(state, parent)]:
            a = state["work"][anc]
            _add_counts(a, counts, +1)
            for commit, via in sorted(commits.items()):
                a["integration_frontier"] = self._advance_frontier(a.get("integration_frontier") or {}, commit, via)

    def _leave(self, state: dict[str, Any], parent: str | None, unit: dict[str, Any]) -> None:
        """An archived child leaves ``parent``'s summary (a move): its count and leaf, and the DONE Tickets it
        accounts for on every ancestor. The frontiers keep its commits: that over-approximates what those ancestors
        need integrated, so it fails closed (R5)."""
        if not parent:
            return
        p = state["work"][parent]
        s = H.archived_summary(p)
        s["done" if unit["state"] == "DONE" else "cancelled"] -= 1
        s["acc"] = add_leaf(s["acc"], child_leaf(unit["id"], unit["state"], unit.get("completion_sha256")), -1)
        p["archived_children"] = s
        counts = tickets_in(unit)
        for anc in [parent, *H.ancestors(state, parent)]:
            _add_counts(state["work"][anc], counts, -1)

    def move_hot_subtree(self, state: dict[str, Any], unit: dict[str, Any], old: str | None,
                         new: str | None) -> None:
        """A hot Story or Epic moves: the archived Tickets below it (its subtree counts) and their integrated commits
        (its frontier) leave its old ancestors and join its new ones. Its own children summary moves with it."""
        if unit["kind"] == "ticket":
            return
        counts = tickets_in(unit)
        if old:
            for anc in [old, *H.ancestors(state, old)]:
                _add_counts(state["work"][anc], counts, -1)
        if new:
            commits = integrated_commits(unit)
            for anc in [new, *H.ancestors(state, new)]:
                a = state["work"][anc]
                _add_counts(a, counts, +1)
                for commit, via in sorted(commits.items()):
                    a["integration_frontier"] = self._advance_frontier(a.get("integration_frontier") or {}, commit, via)

    def archived_tickets_below(self, state: dict[str, Any], parent: str, finished: str) -> list[str]:
        """The archived Tickets in ``finished`` anywhere below ``parent``, by id (read on request: a refusal names
        them)."""
        out: list[str] = []
        stack = [parent, *H.descendants(state, parent)]
        while stack:
            for wid, u in self.archived_children(state, stack.pop()):
                if u["kind"] != "ticket":
                    stack.append(wid)
                elif u["state"] == finished:
                    out.append(wid)
        return sorted(out)

    def move(self, ctx: TxnContext, work_id: str, unit: dict[str, Any], new_parent: str | None, *,
             decision: str | None, note: str) -> str:
        """Move an archived unit (R3): it leaves its parent's summary, joins the new one with its whole subtree, and the
        move is recorded as a ``moved_to`` annotation; the bundle is never rewritten."""
        subject = dict(unit, id=work_id)
        self._leave(ctx.state, unit.get("parent"), subject)
        self._join(ctx.state, new_parent, subject, subtree=True)
        # The bounded ``recent`` projection is hot state that views read: it follows the move (the bundle and its
        # manifest entry never change; the annotation records the move).
        ctx.state["recent"] = [dict(r, parent=new_parent) if r["id"] == work_id else r
                               for r in ctx.state.get("recent", [])]
        return self.annotate(ctx, work_id, "moved_to", new_parent, decision=decision, note=note)

    def _advance_frontier(self, frontier: dict[str, str], commit: str, via: str) -> dict[str, str]:
        """The antichain of integrated commits under git ancestry (R5): every member being in a base is exactly every
        integrated descendant being in it."""
        repo = self.k.repo_root
        if any(m == commit or git.is_ancestor(commit, m, cwd=repo) for m in frontier):
            return frontier
        kept = {m: v for m, v in frontier.items() if not git.is_ancestor(m, commit, cwd=repo)}
        kept[commit] = via
        return dict(sorted(kept.items()))

    @staticmethod
    def _retained(state: dict[str, Any], order: list[str]) -> list[dict[str, Any]]:
        """Retained workspaces of archived Tickets, until their directory is gone (R7)."""
        out = [r for r in state.get("retained_workspaces", []) if Path(r["path"]).exists()]
        for wid in order:
            ws = state["work"][wid].get("workspace") or {}
            if str(ws.get("status", "")).startswith("retained") and Path(ws["path"]).exists():
                out.append({"work_id": wid, "id": ws["id"], "path": ws["path"], "status": ws["status"]})
        return out

    @staticmethod
    def _edge_targets(hot: dict[str, Any]) -> Counter[str]:
        return Counter(e["id"] for u in hot.values() for e in u.get("depends_on", []) if e["id"] not in hot)

    def _refs_unchanged(self, state: dict[str, Any], archived: set[str]) -> bool:
        current = state.get("archived_refs", {})
        targets = self._edge_targets(state["work"])
        return {k: v["refs"] for k, v in current.items()} == dict(targets)

    def _archived_refs(self, state: dict[str, Any], hot: dict[str, Any],
                       new_facts: dict[str, dict[str, Any]]) -> dict[str, Any]:
        """``archived_refs`` for the hot edges after this commit: each archived target an edge still names, with how
        many edges name it (R4). Facts come from this commit's archival, the previous map, or (an edge created to a
        unit archived earlier) the cold index."""
        previous = state.get("archived_refs", {})
        out = {}
        for target, refs in sorted(self._edge_targets(hot).items()):
            facts = new_facts.get(target) or previous.get(target) or self.facts_from_cold(state, target)
            if facts is None:
                raise IntegrityError(f"a dependency edge names {target}, which is neither hot nor archived")
            out[target] = {**{k: v for k, v in facts.items() if k != "refs"}, "refs": refs}
        return out

    # ------------------------------------------------------------------ reading archived records

    def _index(self, state: dict[str, Any]) -> HistoryIndex:
        """The index synced to the cold root of ``state``. Inside a transaction that root is the committed one; a
        reader outside the lock re-reads the state if a later commit replaced the tail meanwhile."""
        inside = bool(self.k.store.held)
        lockfree: float | None = None if inside else getattr(self._reader, "wait_s", None)
        for attempt in range(3):
            root = state["cold"]["root"]
            key = (root["count"], root["head_h"])
            # A command that reads several archived units syncs once: the index is reused while its root and its file
            # are unchanged (any write to the file changes its size or time, and every result is still authenticated).
            if self._synced and self._synced[0] == key and self._synced[1] == self._index_stat():
                if lockfree is None:
                    return self._synced[2]
                bounded = copy.copy(self._synced[2])  # the same index, queried with the lock-free reader's bound
                bounded.timeout = lockfree
                return bounded
            # Inside the control lock, never wait long on the derived index: a busy one is replaced by a private
            # index built from the history, so an authoritative commit does not fail on it (area 5 F3).
            wait = BUSY_WAIT_IN_TXN_S if inside else lockfree
            index = HistoryIndex(self.k.aew_root, **({"timeout": wait} if wait is not None else {}))
            try:
                index.sync(root, private_when_busy=inside)
                if lockfree is None:  # a lock-free reader's short-bound index is never kept for other readers
                    self._synced = (key, self._index_stat(), index)
                return index
            except IntegrityError as exc:
                if lockfree is not None:
                    # A lock-free reader never re-reads state: a race (``History.race``: the tail on either side of
                    # the snapshot's root, or a tail the OS would not let it read) is reported as such; anything else
                    # the sync met is damage, raised as it is (review of #178, findings E and F).
                    if _os_failure(exc):
                        raise LockTimeout(f"the history could not be read just now: {exc}") from exc
                    revision = (state.get("last_transition") or {}).get("revision")
                    applied = isinstance(revision, int) and self.k.store.applied(revision)
                    race = self.cold.race(root, None if applied else _pending_tail(state))
                    if race == "busy":
                        raise LockTimeout(f"the history could not be read just now: {exc}") from exc
                    if race == "moved":
                        raise HistoryMoved(str(exc)) from exc
                    raise
                if self.k.store.held or attempt == 2:
                    raise
                state = self.k.store.current()
        raise AssertionError("unreachable")

    def _index_stat(self) -> tuple[int, int] | None:
        try:
            st = (self.k.aew_root / INDEX_REL).stat()
        except OSError:
            return None
        return (st.st_mtime_ns, st.st_size)

    def index(self, state: dict[str, Any]) -> HistoryIndex:
        """The derived history index, synced to the cold root of ``state`` (queries stop at that root)."""
        return self._index(state)

    def record(self, entry: dict[str, Any]) -> dict[str, Any]:
        """The record a manifest entry pins (a bundle, an annotation, an audit or a Lead record), verified against
        its hash when it is read: a missing or changed record is a contradiction here, not only at the next audit."""
        rel = entry["path"]
        try:
            raw = (self.k.aew_root / rel).read_bytes()
        except FileNotFoundError:
            raise IntegrityError(f"history record {rel} is missing", path=rel) from None
        except OSError as exc:
            raise IntegrityError(f"history record {rel} cannot be read: {exc.strerror or exc}", path=rel) from exc
        if sha256_bytes(raw) != entry["sha256"]:
            raise IntegrityError(f"history record {rel} does not hold the content its entry pins", path=rel)
        try:
            doc = load_yaml(raw.decode("utf-8"), source=rel)
        except UnicodeDecodeError as exc:
            raise IntegrityError(f"history record {rel} is not UTF-8 text", path=rel) from exc
        if not isinstance(doc, dict) or doc.get("id") != entry["id"]:
            raise IntegrityError(f"{rel} is not the record of {entry['id']}", path=rel)
        return doc

    def bundle(self, state: dict[str, Any], work_id: str) -> dict[str, Any] | None:
        """An archived unit's bundle (verified against its manifest entry), or None if it was never archived."""
        if not is_v2(state):
            return None
        found = self._bundle_entry(state, work_id)
        return found[1] if found else None

    def _bundle_entry(self, state: dict[str, Any], work_id: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
        """An archived unit's manifest entry (authenticated against the root) and its bundle (verified against it)."""
        if not is_v2(state):
            return None
        entries = [e for e in self._index(state).by_id(work_id) if e["kind"] == "unit"]
        return (entries[-1], self._load(entries[-1])) if entries else None

    def bundle_holding(self, state: dict[str, Any], rel: str, target: str) -> dict[str, Any] | None:
        """The bundle of the archived unit whose entry links ``rel`` to ``target`` (an invocation or a credential)."""
        if not is_v2(state):
            return None
        entries = self._index(state).linked(rel, target)
        return self._load(entries[-1]) if entries else None

    def _load(self, entry: dict[str, Any]) -> dict[str, Any]:
        doc = self.record(entry)
        if doc.get("schema") not in ARCHIVE_SCHEMAS | {LEAD_SCHEMA}:
            raise IntegrityError(f"{entry['path']} is not the archive record of {entry['id']}")
        return doc

    def facts_from_cold(self, state: dict[str, Any], work_id: str) -> dict[str, Any] | None:
        found = self._bundle_entry(state, work_id)
        if found is None:
            return None
        entry, doc = found
        return self._facts(doc["unit"], entry["sha256"])  # the hash of the very bundle the facts were read from

    def archived_credential(self, state: dict[str, Any], token_id: str) -> dict[str, Any] | None:
        """The credential record of an archived invocation (R7: a presented archived credential is stale authority,
        never an unknown one)."""
        doc = self.bundle_holding(state, "tokens", token_id)
        return (doc or {}).get("tokens", {}).get(token_id)

    def archived_invocation(self, state: dict[str, Any], inv_id: str) -> dict[str, Any] | None:
        doc = self.bundle_holding(state, "invocations", inv_id)
        return (doc or {}).get("invocations", {}).get(inv_id)

    def archived_unit(self, state: dict[str, Any], work_id: str) -> dict[str, Any] | None:
        """An archived unit as it stands now: its bundled record with later moves applied (``moved_to``
        annotations), marked ``archived``. None if it was never archived."""
        doc = self.bundle(state, work_id)
        if doc is None:
            return None
        unit = dict(doc["unit"], archived=True)
        moves = [a for a in self._index(state).annotations(work_id) if a["rel"] == "moved_to"]
        if moves:
            history = list(unit.get("parent_history") or [])
            for a in moves:
                to = (a.get("links", {}).get("moved_to") or [None])[0]
                history.append({"from": unit.get("parent"), "to": to, "at": a["at"], "annotation": a["id"]})
                unit["parent"] = to
            unit["parent_history"] = history
        return unit

    def rehydrate(self, state: dict[str, Any], work_id: str) -> dict[str, Any] | None:
        """A copy of ``state`` with one archived unit, its invocations and credentials back in it, and its archived
        ancestors (a read walks the unit's ancestry; at most a Story and an Epic): a read about that unit (its gates,
        an invocation's pack, a run) then answers exactly as it did before archival (R7). None if the unit was never
        archived."""
        doc = self.bundle(state, work_id)
        if doc is None:
            return None
        unit = self.archived_unit(state, work_id)
        assert unit is not None  # its bundle exists, so it was archived
        work = {**state["work"], work_id: unit}
        parent = unit.get("parent")
        while parent and parent not in work:  # a hot unit never has an archived ancestor, so this stops at hot work
            ancestor = self.archived_unit(state, parent)
            if ancestor is None:
                raise IntegrityError(f"{work_id}'s ancestor {parent} is neither hot nor archived")
            work[parent] = ancestor
            parent = ancestor.get("parent")
        return dict(state, work=work, invocations={**state["invocations"], **doc.get("invocations", {})},
                    tokens={**state["tokens"], **doc.get("tokens", {})})

    def rehydrate_invocation(self, state: dict[str, Any], inv_id: str) -> dict[str, Any] | None:
        """``rehydrate`` for the unit that archived invocation ``inv_id``."""
        doc = self.bundle_holding(state, "invocations", inv_id)
        return self.rehydrate(state, doc["id"]) if doc else None

    def archived_units(self, state: dict[str, Any], finished: str) -> list[dict[str, Any]]:
        """The manifest entries of every archived unit in ``finished`` (DONE or CANCELLED), each with its current
        parent (later moves applied): an explicit history query."""
        if not is_v2(state):
            return []
        index = self._index(state)
        moves = index.moves()
        return [dict(e, parent=moves[e["id"]]) if e["id"] in moves else e for e in index.units(finished)]

    def archived_child_ids(self, state: dict[str, Any], parent: str) -> list[str]:
        """The ids of the archived units whose current parent is ``parent``, from the index alone (no bundle is read):
        archived under it and not moved since, or moved to it last."""
        if not is_v2(state):
            return []
        index = self._index(state)
        out = []
        candidates = {e["id"]: e.get("parent") for e in index.children(parent)}
        candidates.update({a["subject"]: None for a in index.linked("moved_to", parent)})
        for wid, archived_parent in sorted(candidates.items()):
            if wid in state["work"]:
                continue
            moves = [a for a in index.annotations(wid) if a["rel"] == "moved_to"]
            current = (moves[-1].get("links", {}).get("moved_to") or [None])[0] if moves else archived_parent
            if current == parent:
                out.append(wid)
        return out

    def archived_children(self, state: dict[str, Any], parent: str) -> list[tuple[str, dict[str, Any]]]:
        """The archived units whose current parent is ``parent`` (archived under it, or moved to it since), with their
        records: what a closeout or a tree reads about one parent, never the whole history (R3)."""
        if not is_v2(state):
            return []
        index = self._index(state)
        candidates = {e["id"] for e in index.children(parent)}
        candidates |= {a["subject"] for a in index.linked("moved_to", parent)}
        out = []
        for wid in sorted(candidates - set(state["work"])):
            unit = self.archived_unit(state, wid)
            if unit is not None and unit.get("parent") == parent:
                out.append((wid, unit))
        return out


def reference_summary(entry: dict[str, Any], doc: dict[str, Any]) -> str:
    """What a context pack shows of a historical record loaded as reference (``aew history load``): for an archived
    unit, its outcome and provenance (not its whole bundle); any other record as it was written. Deterministic, so a
    regenerated pack matches the one recorded at dispatch."""
    if entry["kind"] != "unit":
        return dump_yaml(redact({k: v for k, v in doc.items() if k != "schema"}))
    unit = doc["unit"]
    summary: dict[str, Any] = {
        "id": entry["id"], "kind": unit["kind"], "title": unit["title"], "state": unit["state"],
        "parent": unit.get("parent"), "risk_class": unit.get("risk_class"), "mutating": unit.get("mutating"),
        "accepted_record": ((unit.get("execution") or {}).get("record") or {}).get("id"),
        "integration_commit": (unit.get("integration") or {}).get("commit"),
        "completion_record": unit.get("completion_record"),
        "evidence": [{"id": e["id"], "kind": e.get("kind"), "result": e.get("result")}
                     for e in unit.get("evidence", [])],
        "invocations": [{"id": i, "role": inv.get("role"), "status": inv.get("status")}
                        for i, inv in sorted((doc.get("invocations") or {}).items())],
    }
    return dump_yaml(summary)


def evidence_reference(meta: dict[str, Any], body: str) -> str:
    """An archived evidence record as a pack shows it when loaded as reference: the exact record, its metadata and
    its body as written (deterministic, so a regenerated pack matches the recorded one)."""
    return dump_yaml({**redact({k: v for k, v in meta.items() if k != "schema"}), "body": body})
