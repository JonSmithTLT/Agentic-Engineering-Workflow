"""What the ``aew map`` commands do (plan §4.4; ADR-0015). The CLI only parses and renders.

* ``generate`` is Lead-authenticated (it writes under ``.aew/``): the current Lead's credential, checked against the
  control state it only reads. It never commits a control transition: selection is
  a compare-and-set on the map registry's own revision (T5-INV-11).
* ``select-architecture`` (Lead-authenticated, register F22.1 plan §5.2) records an existing discovery-evidence id
  as the architecture navigation reference. Selection asserts nothing about the record's content (design v0.5 §10),
  and a stale reference is labelled with its evidence's freshness: it never dispatches an investigator and never
  blocks anything.
* ``show`` and ``diff`` are reads open to any context. ``diff`` of a commit generates the record in memory and stores
  nothing.
"""

from __future__ import annotations

import contextlib
import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from aew.engine.authority import require_lead
from aew.errors import (
    AEWError,
    LockTimeout,
    MapArtifactNondeterministic,
    MapRegistryInvalid,
    NotFound,
    StaleAuthority,
    StalePolicy,
    StaleRevision,
    UsageError,
    ValidationFailed,
)
from aew.maps import EVIDENCE_CLASS, gitobjects, query, rules, store, structural
from aew.maps import freshness as F
from aew.maps.canonical import seal
from aew.util import utc_now

ENVELOPE = query.ENVELOPE


def identity() -> dict[str, Any]:
    return structural.generator_identity(rules.load())


def build(repo: Path, commit: str, *, deadline: float | None = None) -> dict[str, Any]:
    """The record for ``commit``, from its Git objects, without ``artifact_sha256``. ``deadline`` bounds the whole
    generation (``gitobjects.open_tree``)."""
    with gitobjects.open_tree(repo, commit, deadline=deadline) as tree:
        return structural.generate(tree, rules.load())


def lead_actor(actor: dict[str, Any]) -> dict[str, Any]:
    """A Lead as the map registry's log names it, from ``require_lead``'s actor."""
    return {"kind": "lead", "id": actor["token_id"], "generation": actor["generation"]}


def _lead_actor(engine: Any, token: str, *, committed: bool = False) -> dict[str, Any]:
    """The current Lead for ``token``, or the refusal (``STALE_AUTHORITY`` for a superseded Lead). ``committed`` reads
    the committed control state without the control lock (``read_committed``): the check repeated at the publication
    and selection boundary, where the map registry's lock is already held."""
    state = engine.store.read_committed() if committed else engine.store.current()
    return lead_actor(require_lead(state, token, archived=engine.archived_credential))


def _default_commit(engine: Any) -> str:
    commit = engine.authoritative_commit()
    if not commit:
        raise UsageError(f"the authoritative branch {engine.authoritative_branch!r} has no commit; pass --commit")
    return commit


def read_context(engine: Any, *, commit: str | None = None, work: str | None = None,
                 recipient: dict[str, Any] | None = None, arguments: str = query.FLAGS,
                 symbols: bool | str = False) -> query.Context:
    """The Lead's and the operator's map read context (register F15.8): ``commit``, else the authoritative head, and
    with ``work`` that Ticket's scope paths. ``aew map show --scope ticket``, ``aew map search`` and the Lead's typed
    ``map`` tool (PR A2) all read here, so they answer at the same basis; a worker's basis is its invocation's
    (``harness_ops.map_read_basis``). ``arguments``: how its refusals name an argument (``query.argument``)."""
    scope_paths = tuple(engine.work_scope_paths(work)) if work else ()
    return query.Context(repo_root=engine.repo_root, aew_root=engine.aew_root, commit=commit or _default_commit(engine),
                         chosen_by=query.EXPLICIT if commit else query.AUTHORITATIVE_HEAD,
                         recipient=recipient or query.CLI_RECIPIENT, workspace=engine.repo_root,
                         scope_paths=scope_paths, arguments=arguments, symbols=symbols)


def _entry(record: dict[str, Any], sha: str, root: str) -> dict[str, Any]:
    return {"root": root, "sha256": sha, "source_revision": record["source_revision"],
            "source_tree": record["source_tree"], "object_format": record["object_format"],
            "generator_version": record["generator"]["version"],
            "ruleset_sha256": record["generator"]["ruleset_sha256"]}


def _nondeterministic(registry: dict[str, Any] | None, record: dict[str, Any], sha: str) -> dict[str, Any] | None:
    """The selected map's commit regenerated with the same generator identity, giving other bytes (§4.3)."""
    selected = ((registry or {}).get("selected") or {}).get("structural")
    if not selected or selected["source_revision"] != record["source_revision"] or selected["sha256"] == sha:
        return None
    generator = record["generator"]
    if (selected["generator_version"], selected["ruleset_sha256"]) != (generator["version"],
                                                                        generator["ruleset_sha256"]):
        return None
    return {"code": MapArtifactNondeterministic.code, "selected": selected["sha256"], "generated": sha,
            "source_revision": record["source_revision"]}


def generate(engine: Any, *, token: str, commit: str | None = None, select: bool = False,
             expect: str | None = None, replace_nondeterministic: bool = False) -> dict[str, Any]:
    actor = _lead_actor(engine, token)  # authority first, before any work
    if select and expect is None:
        raise UsageError("--select needs --expect-map-rev <epoch>:<revision> (`aew map show` prints it; none:0 "
                         "before the first selection)")
    if not select and (expect is not None or replace_nondeterministic):
        raise UsageError("--expect-map-rev and --replace-nondeterministic go with --select")
    if expect is not None:
        store.parse_expectation(expect)  # a malformed expectation is refused before the work
    record = build(engine.repo_root, commit or _default_commit(engine))
    # Authority is checked again where the command writes, not only before the work (PR #126, operator finding 1): a
    # handoff or takeover committed during generation refuses the write and the selection (ADR-0015 D4).
    _lead_actor(engine, token, committed=True)
    sha, root = store.write_artifact(engine.aew_root, record)
    forget_failure(engine.aew_root)  # a dispatch at the failed base tries again
    result: dict[str, Any] = {"ok": True, "root": sha, "evidence_class": EVIDENCE_CLASS,
                              "path": f"{engine.aew_root.name}/{root}",
                              "source_revision": record["source_revision"], "source_tree": record["source_tree"],
                              "generator": record["generator"], "limits": record["limits"], "selected": False}
    from aew.policy import execution as X

    policy = None
    with contextlib.suppress(AEWError):
        policy, _ = engine.execution_policy()
    if X.symbol_profile(policy) == X.MAPS_SYMBOLS_PYTHON:
        result["symbol_index"] = refresh_symbol_index(
            engine, commit=record["source_revision"], authorize=lambda: _lead_actor(engine, token, committed=True))
    try:
        registry = store.read_registry(engine.aew_root)
    except MapRegistryInvalid:
        if select:
            raise
        result["map_revision"] = None
        result["registry"] = "invalid"
        return result
    result["map_revision"] = store.revision_of(registry)
    report = _nondeterministic(registry, record, sha)
    if report:
        result["nondeterministic"] = report
    if not select:
        return result
    if report and not replace_nondeterministic:
        raise MapArtifactNondeterministic(
            f"regenerating {record['source_revision']} with the same generator identity gave {sha}, not the selected "
            f"{report['selected']}: the selection is left as it is. The new artifact is stored; select it anyway with "
            "--replace-nondeterministic", **report)
    note = {"replaced_nondeterministic": report} if report else None
    new = store.select_structural(engine.aew_root, expect=str(expect), entry=_entry(record, sha, root), actor=actor,
                                  note=note, authorize=lambda: _lead_actor(engine, token, committed=True))
    result.update(selected=True, map_revision=store.revision_of(new))
    return result


# Who selected a map that no Lead asked for (ADR-0015 D4, amended 2026-11-07 for register E184): the operator's own
# `aew init`, before any Lead exists. A selection grants nothing (D1), so this adds a writer, never an authority.
INIT_ACTOR = {"kind": "operator", "id": "aew init", "generation": None}


def lead_still_seated(engine: Any, lead: dict[str, Any]) -> None:
    """The dispatch's re-check before the Python index publishes: ``lead`` (``require_lead``'s actor, the Lead the
    dispatch's transaction authenticated) still holds the seat in the committed control state, by its credential and
    generation. Raises ``STALE_AUTHORITY`` otherwise."""
    state = engine.store.read_committed()
    seat = state["lead"]
    record = state["tokens"].get(lead.get("token_id")) or {}
    if (seat.get("status") == "vacant" or seat.get("token_id") != lead.get("token_id")
            or seat.get("generation") != lead.get("generation") or record.get("revoked_at") is not None):
        raise StaleAuthority("the Lead that dispatched no longer holds the seat: the Python index is not published",
                             token_id=lead.get("token_id"), current_generation=seat.get("generation"))


def policy_pins(state: dict[str, Any]) -> dict[str, Any]:
    """The project's pins in a control state: the manifest's and each policy file's (an adopt moves them)."""
    from aew.engine.base import POLICY_PINS

    return {"manifest": state.get("manifest_sha256"), **(state.get(POLICY_PINS) or {})}


def pins_unchanged(engine: Any, pins: dict[str, Any]) -> None:
    """Init's re-check before the Python index publishes: the pins ``aew init`` wrote (``policy_pins``) are still the
    ones in force in the committed control state. Raises ``STALE_POLICY`` otherwise."""
    now = policy_pins(engine.store.read_committed())
    if now != pins:
        raise StalePolicy("the project's pins changed after `aew init` wrote them: the Python index is not published",
                          changed=sorted(k for k in now.keys() | pins.keys() if now.get(k) != pins.get(k)))


# The last Python index build that did not publish, at init, `aew map generate` or a dispatch: its answer, so the Lead
# reads why and the step (``index_note``). A build that publishes or finds its snapshot removes it.
INDEX_FAILED_REL = f"{store.MAPS_REL}/index-failed.json"


def refresh_symbol_index(engine: Any, *, commit: str | None = None, authorize: Callable[[], object] | None = None,
                         seconds: float | None = None) -> dict[str, Any]:
    """The Python index's snapshot of ``commit`` (default: the authoritative head), built or found stored: at init, by
    ``aew map generate``, and by a Lead's dispatch for the work's base (``seconds``: its share of the dispatch's
    bound). ``authorize`` is the caller's re-check, run inside the publication: it refuses by raising, and what it
    returns is ignored. Never raises: anything that stops it is one ``unavailable`` answer with its reason, recorded at
    ``INDEX_FAILED_REL``, so init, generation and the dispatch go on. No read path builds it."""
    from aew.maps import python_index

    start = time.monotonic()
    revision = commit
    try:
        revision = revision or engine.authoritative_commit()
        if not revision:
            return {"status": "unavailable", "reason": "no_commit"}
        out = python_index.build(engine.aew_root, engine.repo_root, revision, authorize=authorize,
                                 **({"seconds": seconds} if seconds is not None else {}))
        store.forget_refresh_failure(engine.aew_root, INDEX_FAILED_REL)
        return out
    except Exception as exc:  # optional map work must leave init and the structural artifact usable
        # a busy wait cut by the time left fails as "database is locked", not as a timeout: the clock says which
        timed_out = (isinstance(exc, python_index.TimeBudget)
                     or (getattr(exc, "details", None) or {}).get("reason") == "timeout"
                     or (seconds is not None and time.monotonic() - start >= seconds))
        reason = "time_budget" if timed_out else getattr(exc, "code", type(exc).__name__)
        out = {"status": "unavailable", "reason": reason, "commit": revision,
               "seconds": round(time.monotonic() - start, 3),
               "next": (f"the Lead runs `aew map generate --commit {revision}`"
                        + (" again: the files parsed so far are kept, so each run continues from them"
                           if timed_out else ""))}
        store.remember_refresh_failure(engine.aew_root, INDEX_FAILED_REL, {**out, "at": utc_now()})
        return out


def index_note(answer: dict[str, Any] | None) -> str | None:
    """The pack's map line for a Python index build at dispatch that did not publish or find the base's snapshot, or
    None when it did (or none ran)."""
    if not answer or answer.get("status") in ("built", "reused"):
        return None
    step = answer.get("next")
    return (f"python index at dispatch: no snapshot of the work's base ({answer.get('reason')}, after "
            f"{answer.get('seconds', 0):g} s)" + (f"; {step}" if step else ""))


def first_map(engine: Any) -> dict[str, Any]:
    """`aew init`'s first structural map (register E184): generated from the authoritative branch's head and
    selected, when there is a head and no map has been selected yet. Never raises: anything that stops it is one
    labelled line in init's report, and the project works without a map (T5-INV-01; the Lead makes one later with
    ``aew map generate --select``, at the registry's own revision)."""
    try:
        commit = engine.authoritative_commit()
        if not commit:
            return {"selected": False, "reason": "no_commit",
                    "detail": f"the authoritative branch {engine.authoritative_branch!r} has no commit yet; after the "
                              f"first commit, the Lead runs {_select_step(engine)}"}
        registry = store.read_registry(engine.aew_root)
        if ((registry or {}).get("selected") or {}).get("structural"):
            return {"selected": False, "reason": "already_selected",
                    "detail": "a structural map is already selected; left as it is"}
        # a leftover registry that selects no structural map (only an architecture reference) takes the first map at
        # its own revision (E184 review: `already_selected` named only a registry that selects one)
        record = build(engine.repo_root, commit)
        sha, root = store.write_artifact(engine.aew_root, record)
        new = store.select_structural(engine.aew_root, expect=store.revision_of(registry),
                                      entry=_entry(record, sha, root), actor=INIT_ACTOR)
        return {"selected": True, "root": sha, "source_revision": record["source_revision"],
                "map_revision": store.revision_of(new)}
    except Exception as exc:  # init never fails over a map; the line says what to run instead
        return {"selected": False, "reason": getattr(exc, "code", "generation_failed"),
                "detail": f"{type(exc).__name__}: {exc}; the project works without a map, and "
                          f"{_select_step(engine)} makes one"}


def _select_step(engine: Any) -> str:
    """The command that selects a map here, at the registry's own revision: ``none:0`` only when there is no registry
    (E184 review MIN-3: a leftover registry refused the ``none:0`` that init used to print)."""
    try:
        rev = store.revision_of(store.read_registry(engine.aew_root))
    except Exception:  # a malformed registry: `aew map show` says what is wrong with it, and there is no revision
        return "`aew map show` (it says what is wrong with the registry), then `aew map generate --select`"
    return f"`aew map generate --select --expect-map-rev {rev}`"


# The bound on one refresh at dispatch (refresh_at_dispatch), over the whole generation. Measured
# (`python tools/perf/structural_map.py`, Windows, E184 notes of 2026-11-07 and -08): 0.67 s at 10,000 tracked paths,
# 3.0 s at 100,000, about 5 s at 100,000 on a loaded host. 10 s is twice the loaded figure: a dispatch holds the
# control lock while it builds the pack, so a repository past it keeps its STALE map with the line that says why,
# instead of holding every other writer for longer. It is also the one bound on all of a dispatch's map work: the
# structural refresh goes first, and a python-ast project's index build then gets only the time left (``slices.pin``'s
# ``deadline``), with its SQLite lock waits counted against it, so one dispatch's map work holds the control lock for
# at most REFRESH_S.
REFRESH_S = 10.0
# The last refresh at dispatch that failed: its base, the generator it ran, why and how long it took. A later dispatch
# at the same base, by the same generator, reads it here and does not try again, so a repository the bound can't cover
# (or a failure that recurs the same way) costs one dispatch REFRESH_S, not every one. A refresh that succeeds, at
# dispatch or by `aew map generate`, removes it; a new base never matches it. Local, like the rest of local/maps/.
REFRESH_FAILED_REL = f"{store.MAPS_REL}/refresh-failed.json"


def _failed_before(aew_root: Path, base: str, generator: dict[str, Any]) -> dict[str, Any] | None:
    try:
        doc = json.loads((aew_root / REFRESH_FAILED_REL).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if (isinstance(doc, dict) and doc.get("base") == base and doc.get("generator") == generator
            and isinstance(doc.get("failed"), str) and isinstance(doc.get("seconds"), int | float)):
        return doc
    return None


def _remember_failure(aew_root: Path, base: str, generator: dict[str, Any], failed: str, seconds: float) -> None:
    store.remember_refresh_failure(aew_root, REFRESH_FAILED_REL, {
        "base": base, "generator": generator, "failed": failed, "seconds": seconds, "at": utc_now()})


def forget_failure(aew_root: Path) -> None:
    store.forget_refresh_failure(aew_root, REFRESH_FAILED_REL)


def refresh_at_dispatch(aew_root: Path, repo_root: Path, base: str, *, actor: dict[str, Any], select: bool,
                        limit: float | None = None) -> dict[str, Any]:
    """The map of ``base``, made for a pack whose selected map is STALE or absent (ADR-0015, amended 2026-11-11 for
    register E62/E184: refreshed at use, never at publish). Only a Lead's dispatch calls it, under the control lock the
    dispatch holds, with ``actor`` the Lead its transaction authenticated: it writes the artifact and, with ``select``
    (the base is the authoritative head), selects it as that Lead. A base that is not the head is stored and pinned
    only, so the project's selection never moves back to an older commit and two bases never trade it. A map already
    stored for ``base`` by this generator is used as it is (``store.find_structural``): a base that is not the head is
    never selected, so the next dispatch at it, in any process, finds its map there instead of making it again.

    Returns ``{"record", "sha256", "root", "selected", "seconds"}``, or ``{"failed": <reason>, "seconds"}``, with
    ``"remembered": True`` when an earlier dispatch's failure at this base by this generator was read instead of trying
    again (``REFRESH_FAILED_REL``). Never
    raises: a map never refuses or breaks the dispatch it would have helped (T5-INV-01). ``limit`` bounds the whole
    call: the scan, the generation's git processes and the wait for the registry lock. Two dispatches cannot race
    here (the control lock serialises them, and the second finds the first's map); an ``aew map generate --select``
    that lands between the read and the selection, or holds the registry lock past the time left, wins, and this
    pack still pins the map it has, which is correct for its base."""
    limit = REFRESH_S if limit is None else limit
    start = time.monotonic()
    deadline = start + limit
    generator = None
    try:
        generator = identity()
        before = _failed_before(aew_root, base, generator)
        if before is not None:
            return {"failed": before["failed"], "seconds": before["seconds"], "remembered": True}
        registry = store.read_registry(aew_root) if select else None
        expect = store.revision_of(registry)
        found = store.find_structural(aew_root, source_revision=base, generator=generator, deadline=deadline)
        if found is not None:
            sha, record = found
            root = store.artifact_rel(sha)
        else:
            made = build(repo_root, base, deadline=deadline)
            sha, root = store.write_artifact(aew_root, made)
            record = {**made, "artifact_sha256": sha}
        selected = False
        if select and _nondeterministic(registry, record, sha) is None:
            try:
                store.select_structural(aew_root, expect=expect, entry=_entry(record, sha, root),
                                        actor=lead_actor(actor), note={"by": "dispatch_refresh"},
                                        lock_timeout=max(0.0, deadline - time.monotonic()))
                selected = True
            except (StaleRevision, LockTimeout):  # another selection landed, or holds the lock past the time left:
                pass  # it stands, and this pack pins the map it has, which is correct for its base
        forget_failure(aew_root)
        return {"record": record, "sha256": sha, "root": root, "selected": selected, "reused": found is not None,
                "seconds": round(time.monotonic() - start, 2)}
    except Exception as exc:  # the pack keeps the map it had, with the line that says why
        details = getattr(exc, "details", None) or {}
        # a blob read the deadline's watchdog stopped fails as a broken pipe, not as a timeout: the clock says which
        over = details.get("reason") == "timeout" or time.monotonic() - start >= limit
        reason = "timeout" if over else str(getattr(exc, "code", type(exc).__name__))
        seconds = round(time.monotonic() - start, 2)
        if generator is not None:
            _remember_failure(aew_root, base, generator, reason, seconds)
        return {"failed": reason, "seconds": seconds}


DISCOVERY = "discovery_record"


def _evidence(engine: Any, evidence_id: str) -> dict[str, Any]:
    """An existing evidence record by id: in a hot unit's evidence, or held by finished work in the history."""
    from aew.knowledge import evidence as E

    state = engine.store.current()
    for wid in sorted(state["work"]):
        for e in E.scan(engine.aew_root, wid)[0]:
            if e["id"] == evidence_id:
                return e
    try:
        shown = engine.history_show(evidence_id)
    except NotFound:
        raise NotFound(f"no evidence record {evidence_id}: select the id of an existing discovery record",
                       evidence_id=evidence_id) from None
    if shown.get("kind") != "evidence":
        raise ValidationFailed(f"{evidence_id} is a historical {shown.get('kind')}, not an evidence record: select a "
                               "discovery record's id", reason="not_discovery_evidence", evidence_id=evidence_id)
    return dict(shown["record"]["meta"])


def select_architecture(engine: Any, *, token: str, evidence_id: str, expect: str) -> dict[str, Any]:
    """Record ``evidence_id`` as the architecture navigation reference (plan §5.2): it must exist and be discovery
    evidence; nothing else about it is checked or asserted."""
    actor = _lead_actor(engine, token)
    store.parse_expectation(expect)
    record = _evidence(engine, evidence_id)
    if record.get("kind") != DISCOVERY:
        raise ValidationFailed(f"{evidence_id} is a {record.get('kind')}, not discovery evidence: the architecture "
                               "reference is an investigator's discovery record (design v0.5 §10)",
                               reason="not_discovery_evidence", evidence_id=evidence_id, kind=record.get("kind"))
    new = store.select(engine.aew_root, "architecture", expect=expect, entry={"evidence_id": evidence_id},
                       actor=actor, authorize=lambda: _lead_actor(engine, token, committed=True))
    return {"ok": True, "architecture": architecture(engine, new), "map_revision": store.revision_of(new)}


def architecture(engine: Any, registry: dict[str, Any] | None, *,
                 evidence: Callable[[str], dict[str, Any]] | None = None,
                 head: Callable[[], str | None] | None = None,
                 freshness: Callable[[dict[str, Any], str | None], dict[str, Any]] | None = None,
                 ) -> dict[str, Any] | None:
    """The selected architecture reference with its evidence's freshness against the authoritative commit, or None.
    Never raises: a reference whose evidence is gone is reported UNAVAILABLE, and a stale one is labelled STALE.

    The CLI uses the defaults. The dashboard (register F20.8) injects its own collaborators, so both read one
    semantics: ``evidence`` finds a record's metadata by id without the control lock (``_evidence`` reads through the
    engine's locked paths), ``head`` gives the authoritative commit it already resolved, and ``freshness`` is
    ``record_freshness`` bounded by a timeout and cached."""
    ref = ((registry or {}).get("selected") or {}).get("architecture")
    if not ref:
        return None
    from aew.engine.freshness import record_freshness

    find = evidence or (lambda evidence_id: _evidence(engine, evidence_id))
    commit = head or engine.authoritative_commit
    fresh_of = freshness or (lambda record, against: record_freshness(engine.repo_root, record, against))
    try:
        record = find(ref["evidence_id"])
        fresh = fresh_of(record, commit())
    except (AEWError, OSError, KeyError) as exc:
        return {"evidence_id": ref["evidence_id"], "freshness": {"status": "UNAVAILABLE",
                                                                 "detail": getattr(exc, "code", type(exc).__name__)}}
    return {"evidence_id": ref["evidence_id"], "freshness": fresh,
            "note": "navigation reference: selection is not truth, and a stale reference blocks nothing"}


def _registry_revision(aew_root: Path) -> tuple[dict[str, Any] | None, str]:
    try:
        registry = store.read_registry(aew_root)
    except MapRegistryInvalid:
        return None, "invalid"
    return registry, store.revision_of(registry)


def show(engine: Any, *, commit: str | None = None, root: str | None = None,
         section: str | None = None) -> dict[str, Any]:
    against = commit or _default_commit(engine)
    registry, revision = _registry_revision(engine.aew_root)
    selected_sha = (((registry or {}).get("selected") or {}).get("structural") or {}).get("sha256")
    if root is not None:
        record = store.read_artifact(engine.aew_root, root)  # the strict reader: corrupt is an error here
    else:
        found = store.read_selected(engine.aew_root)
        if isinstance(found, store.Unavailable):
            return {"ok": True, "status": found.status, "reason": found.reason, "map_revision": revision,
                    **_architecture_field(engine, registry)}
        record = found.record
    # ``commit`` is what the map's freshness is compared against, never a map of it: a map of another commit is
    # `aew map generate --commit` (stored) or `aew map diff --commit` (in memory). The class is the reader's label,
    # the same selected or not (A-14 P01-37, P01-38; register E293).
    return {"ok": True, "status": "AVAILABLE", "root": record["artifact_sha256"], "evidence_class": EVIDENCE_CLASS,
            "selected": record["artifact_sha256"] == selected_sha, "map_revision": revision,
            "freshness": F.freshness(engine.repo_root, record, against, identity()),
            **_architecture_field(engine, registry), "record": query.record_section(record, section)}


def _architecture_field(engine: Any, registry: dict[str, Any] | None) -> dict[str, Any]:
    ref = architecture(engine, registry)
    return {"architecture": ref} if ref else {}


def _operand(engine: Any, kind: str, value: str) -> dict[str, Any]:
    if kind == "root":
        return store.read_artifact(engine.aew_root, value)
    record = build(engine.repo_root, value)  # in memory only: nothing is stored
    sha, _ = seal(record)
    return {**record, "artifact_sha256": sha}


def _diff_value(a: Any, b: Any) -> dict[str, Any]:
    if isinstance(a, list) and isinstance(b, list):
        return {"added": [i for i in b if i not in a], "removed": [i for i in a if i not in b]}
    return {"from": a, "to": b}


def diff(engine: Any, operands: list[tuple[str, str]]) -> dict[str, Any]:
    if len(operands) != 2:
        raise UsageError("map diff compares exactly two maps: give two of --root SHA and --commit H")
    a, b = (_operand(engine, kind, value) for kind, value in operands)
    envelope = {k: _diff_value(a.get(k), b.get(k)) for k in ENVELOPE if a.get(k) != b.get(k)}
    if a["inputs"]["path_listing_sha256"] != b["inputs"]["path_listing_sha256"]:
        envelope["path_listing_sha256"] = _diff_value(a["inputs"]["path_listing_sha256"],
                                                      b["inputs"]["path_listing_sha256"])
    sections: dict[str, Any] = {}
    for name in structural.SECTIONS:
        x, y = a["sections"][name], b["sections"][name]
        if x == y:
            sections[name] = {"changed": False}
            continue
        fields = {k: _diff_value(x.get(k), y.get(k)) for k in sorted(set(x) | set(y)) if x.get(k) != y.get(k)}
        sections[name] = {"changed": True, "fields": fields}
    # Every map read is labelled with its class, a diff of generated-in-memory records included (the review of #567, m1)
    return {"ok": True, "evidence_class": EVIDENCE_CLASS,
            "a": {k: a[k] for k in ("artifact_sha256", "source_revision", "source_tree")},
            "b": {k: b[k] for k in ("artifact_sha256", "source_revision", "source_tree")},
            "identical": a["artifact_sha256"] == b["artifact_sha256"], "envelope": envelope, "sections": sections}
