"""The closed writer of ``.aew/local/maps/`` (ADR-0015; design v0.5 §3.1 to §3.3; plan §4.1, §4.2).

This module owns writes of structural artifacts under ``local/maps/`` (design §3.2's ``map.artifact.*``
family) and the registry with its log (``map.registry.*``). The Lead's synchronous ``aew map`` commands and
``aew init``'s first map call it today; F22.2's ``map_service`` will call the same functions under its own
principal (ADR-0015 reconciles §3.2: adoption goes through this closed path, and the principal in front of
it is what F22.2 adds). It also owns every write of the python-ast index (``map.index.*``, ``index/``):
``aew init`` (the operator), ``aew map generate`` (the Lead) and a Lead's dispatch (the dispatching Lead) build it
through :func:`index_writer`, each behind its own ``authorize`` re-check.

* **Placement.** ``.aew/local/`` is git-ignored, rebuildable data (KC §5.3, ``AEW_GITIGNORE``): a committed artifact
  would change the very path listing it describes. Deleting ``local/maps/`` means "no selection", which is safe
  because a map grants nothing (T5-INV-01).
* **Artifacts** are immutable and content-addressed (``structural/<artifact_sha256>.json``, canonical JSON). A second
  identical write succeeds; different bytes under an existing name are ``MAP_ARTIFACT_CORRUPT``.
* **The registry** has its own revision domain: its own lock, an ``epoch`` (random, new whenever the registry is
  created, so an expectation from before a deletion never matches again) and ``map_revision``; a selection is a
  compare-and-set on both (``<epoch>:<rev>``, or ``none:0`` before there is a registry). A refusal is
  ``STALE_REVISION`` with ``details.domain = "map_revision"``. It never touches control state or ``control_revision``
  (T5-INV-11), and each selection is appended to ``registry-log.jsonl`` with its actor and its ``selection_id``,
  which the registry also holds (§3.3: attributable, not workflow
  history).
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import secrets
import sqlite3
import stat
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aew.engine.lock import DEFAULT_TIMEOUT_S, FileLock
from aew.engine.store import MISSING_MID_REPLACE, replace_pending, retry_lock_free
from aew.errors import (
    IntegrityError,
    MapArtifactCorrupt,
    MapRegistryInvalid,
    NotFound,
    StaleRevision,
    UsageError,
    ValidationFailed,
)
from aew.maps.canonical import seal
from aew.schemas import validate
from aew.util import atomic_write, create_exclusive, fsync_dir, utc_now

MAPS_REL = "local/maps"
STRUCTURAL_REL = f"{MAPS_REL}/structural"
REGISTRY_REL = f"{MAPS_REL}/registry.json"
LOG_REL = f"{MAPS_REL}/registry-log.jsonl"
LOCK_REL = f"{MAPS_REL}/registry.lock"
REGISTRY_SCHEMA = "aew/map-registry/v1"
NO_REGISTRY = "none:0"
SHA = re.compile(r"^[0-9a-f]{64}$")
EXPECTATION = re.compile(r"^(none|[0-9a-f]{16}):([0-9]+)$")


def artifact_rel(sha: str) -> str:
    return f"{STRUCTURAL_REL}/{sha}.json"


def _check_sha(sha: str) -> None:
    if not SHA.match(sha):
        raise UsageError(f"{sha!r} is not a structural map root (64 lower-case hex digits)")


# ------------------------------------------------------------------------------------------- artifacts


def write_artifact(aew_root: Path, record: dict[str, Any]) -> tuple[str, str]:
    """Publish ``record`` as an immutable artifact; returns ``(artifact_sha256, root)``. Idempotent: a concurrent or
    repeated write of the same bytes succeeds, and marks the artifact as just made (its modification time)."""
    sha, data = seal(record)
    rel = artifact_rel(sha)
    path = aew_root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        create_exclusive(path, data)
    except IntegrityError:  # the name exists: it must hold exactly these bytes
        if retry_lock_free(path.read_bytes) != data:
            raise MapArtifactCorrupt(
                f"{rel} exists and does not hold the bytes that hash to its name: the stored artifact is corrupt "
                f"(delete it and generate again)", root=sha, reason="hash_mismatch") from None
        # E184 quick check QC-MIN-1: ``find_structural`` reads the newest SCAN_MAX artifacts by modification time, so a
        # map made again because it fell outside them is touched back in; untouched, every later dispatch at its base
        # would make it again. Best effort: a touch that fails costs a later generation, never a wrong map.
        with contextlib.suppress(OSError):
            os.utime(path)
    return sha, rel


def read_artifact(aew_root: Path, sha: str) -> dict[str, Any]:
    """The strict reader (``aew map show --root``): the record, or ``NOT_FOUND`` / ``MAP_ARTIFACT_CORRUPT``. The
    stored bytes must be exactly the canonical JSON of a valid record whose identity is its name."""
    _check_sha(sha)
    rel = artifact_rel(sha)
    try:
        raw = retry_lock_free((aew_root / rel).read_bytes)
    except FileNotFoundError:
        raise NotFound(f"no structural map {sha} in {MAPS_REL}", root=sha) from None
    return parse_artifact(sha, raw)


# The dashboard's bound on one artifact (register F20.8; the change note §4.2): a legitimate map is far below it, and a
# larger one is refused by the dashboard only (``MAP_ARTIFACT_CORRUPT``, ``too_large``); the CLI reads it as before.
MAP_FILE_MAX = 16 << 20

Identity = tuple[int, int, int, int, int]


def file_identity(st: os.stat_result) -> Identity:
    """What says a file is the same file: device, inode (Windows: the file index), size, modification time and
    change time. A freed inode is reused at once, and ``mtime`` has the kernel clock's coarse tick (about 1 ms), so a
    file rewritten at the same size within one tick keeps the other four; ``ctime`` also moves on an ``os.utime``
    restore of ``mtime`` (review of #178, finding A). POSIX only: on Windows ``st_ctime`` is the creation time from
    ``lstat`` but the change time from ``fstat`` (Python 3.13), so it would never match itself, and an NTFS file id
    carries a sequence number, so a freed one is not reused at once."""
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns if os.name != "nt" else 0)


class NotARegularFile(OSError):
    """The bounded read's refusal of a path that is not a regular file of at most its cap (``reason``)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason  # not_a_file | too_large


def lstat_regular(path: Path, cap: int) -> os.stat_result:
    """``lstat`` of a regular file of at most ``cap`` bytes, before any ``open``: a symlink, a FIFO, a device or a
    directory is refused without being opened (``NotARegularFile``); a missing file is ``FileNotFoundError``."""
    st = os.lstat(path)
    if not stat.S_ISREG(st.st_mode):
        raise NotARegularFile("not_a_file")
    if st.st_size > cap:
        raise NotARegularFile("too_large")
    return st


def read_bounded(path: Path, cap: int, st: os.stat_result | None = None) -> tuple[bytes, Identity]:
    """A regular file's bytes, at most ``cap``, read lock-free and never blocking (the change note §4.1 and §4.2):

    * ``lstat`` first (``lstat_regular``, unless the caller already did and passes ``st``);
    * the open follows no symlink and never waits for a writer (``O_NOFOLLOW``, ``O_NONBLOCK`` where the platform has
      them): a FIFO swapped in after the ``lstat`` opens at once, instead of blocking until a writer appears;
    * ``fstat`` must show a regular file with the ``lstat``'s identity, so what is read is what was checked;
    * at most ``cap + 1`` bytes are read, and more than ``cap`` is refused.

    On Windows, where there are no FIFOs and no such flags, the ``fstat`` check alone applies. Returns the bytes and
    the file's identity, which keys a reader's caches."""
    if st is None:
        st = lstat_regular(path, cap)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags)
    try:
        opened = os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode) or file_identity(opened) != file_identity(st):
            raise NotARegularFile("not_a_file")
        chunks: list[bytes] = []
        size = 0
        while size <= cap:  # a regular file's read never blocks, so O_NONBLOCK needs no clearing
            chunk = os.read(fd, min(1 << 20, cap + 1 - size))
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
    finally:
        os.close(fd)
    if size > cap:
        raise NotARegularFile("too_large")
    return b"".join(chunks), file_identity(opened)


def read_artifact_bounded(aew_root: Path, sha: str, *, cap: int = MAP_FILE_MAX,
                          st: os.stat_result | None = None) -> tuple[dict[str, Any], Identity]:
    """The dashboard's strict reader: ``read_bounded`` then ``parse_artifact``. ``NOT_FOUND`` when there is no
    artifact; ``MAP_ARTIFACT_CORRUPT`` with ``reason`` ``not_a_file`` or ``too_large`` for what the bounded read
    refuses, or the strict reader's own reason. Any other ``OSError`` is a failed read, raised as it is."""
    _check_sha(sha)
    rel = artifact_rel(sha)
    try:
        raw, identity = retry_lock_free(lambda: read_bounded(aew_root / rel, cap, st))
    except FileNotFoundError:
        raise NotFound(f"no structural map {sha} in {MAPS_REL}", root=sha) from None
    except NotARegularFile as exc:
        raise MapArtifactCorrupt(f"{rel} is corrupt ({exc.reason}); delete it and generate the map again", root=sha,
                                 reason=exc.reason) from None
    return parse_artifact(sha, raw), identity


def parse_artifact(sha: str, raw: bytes) -> dict[str, Any]:
    """The strict reader's checks on an artifact's bytes: canonical JSON of a valid record whose identity is ``sha``,
    or ``MAP_ARTIFACT_CORRUPT`` with the reason (``not_json``, ``not_a_record``, ``not_canonical``, ``hash_mismatch``,
    ``schema``)."""
    rel = artifact_rel(sha)

    def corrupt(why: str) -> MapArtifactCorrupt:
        return MapArtifactCorrupt(f"{rel} is corrupt ({why}); delete it and generate the map again", root=sha,
                                  reason=why)

    try:
        record = json.loads(raw)
    except ValueError:
        raise corrupt("not_json") from None
    if not isinstance(record, dict):
        raise corrupt("not_a_record")
    try:
        digest, sealed = seal(record)
    except TypeError:
        raise corrupt("not_canonical") from None
    if digest != sha or record.get("artifact_sha256") != sha or sealed != raw:
        raise corrupt("hash_mismatch")
    try:
        validate("codebase-map", record, source=rel)
    except ValidationFailed:
        raise corrupt("schema") from None
    return record


@dataclass(frozen=True)
class Available:
    record: dict[str, Any]
    entry: dict[str, Any]
    status: str = "AVAILABLE"


@dataclass(frozen=True)
class Unavailable:
    reason: str  # none | missing | corrupt | registry_invalid | unknown
    status: str = "UNAVAILABLE"


def read_selected(aew_root: Path) -> Available | Unavailable:
    """The selected structural map, never raising (plan §5.3): whatever is wrong with ``local/maps/`` becomes a typed
    ``Unavailable`` reason, so a consumer can never be refused or broken by a map (T5-INV-01)."""
    try:
        registry = read_registry(aew_root)
    except MapRegistryInvalid:
        return Unavailable("registry_invalid")
    except Exception:  # never raise: an unreadable registry is an unavailable map
        return Unavailable("unknown")
    entry = (registry or {}).get("selected", {}).get("structural")
    if not entry:
        return Unavailable("none")
    try:
        return Available(read_artifact(aew_root, entry["sha256"]), dict(entry))
    except NotFound:
        return Unavailable("missing")
    except MapArtifactCorrupt:
        return Unavailable("corrupt")
    except Exception:  # never raise (as above)
        return Unavailable("unknown")


# ------------------------------------------------------------------------------------------- the registry


# How many stored artifacts ``find_structural`` reads, newest first. Measured (`python tools/perf/map_artifact_scan.py`,
# Windows, 2026-11-11): about 0.9 ms each at the generator's caps (78 KB, `tests/fixtures/maps/caps.json`), so a scan
# that finds nothing costs about 60 ms: 0.6% of the dispatch refresh's 10 s (``service.REFRESH_S``) and a tenth of a
# 10,000-path generation (0.67 s), which every refresh that finds nothing pays on top. A window of 256 measured 190 ms
# (`--count 256 --newest 256`). 64 holds
# the maps made between one Ticket's dispatches: one per base the dispatches meet (each head an integration or an
# outside commit moves to, and each older base dispatched at). A base older than the 64 newest maps is generated
# again, as before: one generation, never a wrong map.
SCAN_MAX = 64


def find_structural(aew_root: Path, *, source_revision: str, generator: dict[str, Any],
                    deadline: float | None = None, newest: int = SCAN_MAX) -> tuple[str, dict[str, Any]] | None:
    """A stored artifact made from ``source_revision`` by ``generator`` (``{name, version, ruleset_sha256}``), as
    ``(artifact_sha256, record)``, or None. Reads and writes nothing else: no index, so the store keeps its two
    kinds of file (register E184 review MAJ-1; ADR-0015, amended 2026-11-11). Reads at most ``newest`` artifacts,
    newest first by modification time, and none once ``deadline`` (``time.monotonic``) has passed. A file is matched on
    the two fields' canonical bytes, then read strictly (``parse_artifact``), so a damaged artifact is passed over,
    never returned. Never raises."""
    import time

    from aew.maps.canonical import canonical_json

    want = (b'"source_revision":' + canonical_json(source_revision),
            b'"generator":' + canonical_json({k: generator[k] for k in ("name", "ruleset_sha256", "version")}))
    try:
        with os.scandir(aew_root / STRUCTURAL_REL) as listing:
            found = [(e.stat(follow_symlinks=False).st_mtime_ns, e.name) for e in listing
                     if e.name.endswith(".json") and SHA.match(e.name[:-5])]
    except OSError:
        return None

    def match(name: str) -> dict[str, Any] | None:
        try:
            raw, _ = retry_lock_free(lambda: read_bounded(aew_root / STRUCTURAL_REL / name, MAP_FILE_MAX))
            if not all(w in raw for w in want):
                return None
            record = parse_artifact(name[:-5], raw)
        except Exception:  # a file that vanished, is damaged or is not a regular file: never this base's map
            return None
        same = record["source_revision"] == source_revision and all(
            record["generator"].get(k) == generator[k] for k in ("name", "ruleset_sha256", "version"))
        return record if same else None

    for _, name in sorted(found, reverse=True)[:newest]:
        if deadline is not None and time.monotonic() >= deadline:
            return None
        record = match(name)
        if record is not None:
            return name[:-5], record
    return None


def read_registry(aew_root: Path) -> dict[str, Any] | None:
    """The registry, or None when there is none; ``MAP_REGISTRY_INVALID`` when it is malformed."""
    path = aew_root / REGISTRY_REL
    try:
        raw = retry_lock_free(path.read_bytes, also=MISSING_MID_REPLACE, missing_when=lambda: replace_pending(path))
    except FileNotFoundError:
        return None
    try:
        data = json.loads(raw)
        validate("map-registry", data, source=REGISTRY_REL)
    except (ValueError, ValidationFailed) as exc:
        raise MapRegistryInvalid(f"{REGISTRY_REL} is malformed; delete {MAPS_REL}/registry.json to clear the "
                                 "selection (a map grants nothing, so this is safe) and select again",
                                 problem=str(exc)[:400]) from None
    return data


def revision_of(registry: dict[str, Any] | None) -> str:
    """The registry's revision as ``--expect-map-rev`` takes it: ``<epoch>:<map_revision>``, or ``none:0``."""
    return NO_REGISTRY if registry is None else f"{registry['epoch']}:{registry['map_revision']}"


def parse_expectation(text: str) -> tuple[str, int]:
    m = EXPECTATION.match(text or "")
    if not m:
        raise UsageError(f"--expect-map-rev takes <epoch>:<revision> as `aew map show` prints it (or {NO_REGISTRY} "
                         f"before the first selection), not {text!r}")
    return m.group(1), int(m.group(2))


CAPABILITIES = {"structural": "sha256", "architecture": "evidence_id"}  # what identifies each capability's selection


def select_structural(aew_root: Path, *, expect: str, entry: dict[str, Any], actor: dict[str, Any],
                      note: dict[str, Any] | None = None, authorize: Callable[[], object] | None = None,
                      lock_timeout: float = DEFAULT_TIMEOUT_S) -> dict[str, Any]:
    """Select ``entry`` as the structural map (``select``)."""
    return select(aew_root, "structural", expect=expect, entry=entry, actor=actor, note=note, authorize=authorize,
                  lock_timeout=lock_timeout)


def select(aew_root: Path, capability: str, *, expect: str, entry: dict[str, Any], actor: dict[str, Any],
           note: dict[str, Any] | None = None, authorize: Callable[[], object] | None = None,
           lock_timeout: float = DEFAULT_TIMEOUT_S) -> dict[str, Any]:
    """Select ``entry`` for ``capability`` (``structural`` or ``architecture``): compare-and-set on the registry's
    epoch and revision, under the registry's own lock. ``authorize`` is called under that lock, after the compare and
    before anything is written, and refuses by raising: the writer's authority is proven at the moment of the write,
    not only when its command began (ADR-0015 D4). Appends the log line, then replaces the registry atomically. Returns
    the new registry. One revision domain covers every capability: a selection of either moves ``map_revision``."""
    key = CAPABILITIES[capability]
    expected = parse_expectation(expect)
    # ``lock_timeout``: the wait for the registry lock, ``FileLock``'s own by default; a dispatch's refresh passes the
    # time it has left (``service.refresh_at_dispatch``), so its selection stays inside its one bound. One
    # construction: the concurrency reference counts each as an opener (E184 review, CI at a0d92878)
    with FileLock(aew_root / LOCK_REL, timeout=lock_timeout) as lock:
        registry = read_registry(aew_root)
        current = revision_of(registry)
        if expected != parse_expectation(current):
            raise StaleRevision(f"expected map revision {expect}, current is {current}: read it again with "
                                "`aew map show`", domain="map_revision", expected=expect, current=current)
        if authorize is not None:
            authorize()
        if registry is None:  # the first selection creates the registry and its epoch, under the lock
            registry = {"schema": REGISTRY_SCHEMA, "epoch": secrets.token_hex(8), "map_revision": 0,
                        "selection_id": None, "selected": {}}
        previous = registry["selected"].get(capability)
        new = {**registry, "map_revision": registry["map_revision"] + 1, "selection_id": secrets.token_hex(8),
               "selected": {**registry["selected"], capability: entry}}
        validate("map-registry", new, source="new map registry")
        if not lock.intact():
            raise IntegrityError(f"the map registry lock {LOCK_REL} was removed while held; nothing was written. "
                                 "Retry (and do not delete .aew/local/maps while a map command runs)")
        line = {"epoch": new["epoch"], "map_revision": new["map_revision"], "selection_id": new["selection_id"],
                "previous_selection_id": registry["selection_id"], "capability": capability,
                "previous": previous[key] if previous else None, "new": entry[key], "actor": actor,
                "at": utc_now(), **(note or {})}
        _append_log(aew_root, line)
        atomic_write(aew_root / REGISTRY_REL, json.dumps(new, indent=2, sort_keys=True) + "\n")
    return new


def _append_log(aew_root: Path, line: dict[str, Any]) -> None:
    """The log line goes first, so no selection the registry holds is missing from the log. A crash or a failed
    registry write after it leaves a line for a selection that did not take effect, and the next selection may log
    the same ``(epoch, map_revision)`` again (PR #126 review, F2). Each line therefore carries a random
    ``selection_id`` and the ``previous_selection_id`` it replaced: the registry holds the id of the selection in
    effect, and each later line names the one it replaced, so the selections that took effect form one chain back from
    the registry, and a line off that chain is one that never took effect."""
    path = aew_root / LOG_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "ab") as fh:
        fh.write((json.dumps(line, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8"))
        fh.flush()
        os.fsync(fh.fileno())
    fsync_dir(path.parent)


# ------------------------------------------------------------------------------------------- the refresh-failure record


def remember_refresh_failure(aew_root: Path, rel: str, record: dict[str, Any]) -> None:
    """Write a failure record at ``rel``: the last failed structural refresh at dispatch
    (``service.REFRESH_FAILED_REL``) or the last Python index build that did not publish
    (``service.INDEX_FAILED_REL``). A record that can't be written only means the next attempt tries again, or the
    Lead is not told by it."""
    path = aew_root / rel
    with contextlib.suppress(OSError):
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(path, json.dumps(record, sort_keys=True) + "\n")


def forget_refresh_failure(aew_root: Path, rel: str) -> None:
    """Remove the failure record at ``rel`` (``service.REFRESH_FAILED_REL`` or ``service.INDEX_FAILED_REL``), after an
    attempt that succeeded."""
    with contextlib.suppress(OSError):
        (aew_root / rel).unlink(missing_ok=True)


# --------------------------------------------------------------------------------------- the syntax index (map.index.*)

# The python-ast profile's index (ADR-0015, D3 as amended): derived, rebuildable navigation data in one SQLite
# file. A unit is one blob's parsed facts, keyed by extractor and blob; a snapshot is one commit's membership and root,
# published with its members in one transaction. Deleting the file means no index.
INDEX_REL = f"{MAPS_REL}/index"
PYTHON_INDEX_REL = f"{INDEX_REL}/python-ast.sqlite3"
INDEX_SCHEMA = """
CREATE TABLE IF NOT EXISTS unit (
    extractor TEXT, blob TEXT, digest TEXT NOT NULL, facts BLOB NOT NULL, problem TEXT,
    PRIMARY KEY (extractor, blob)
);
CREATE TABLE IF NOT EXISTS definition (
    extractor TEXT, blob TEXT, name TEXT NOT NULL, qualified TEXT NOT NULL, scope TEXT NOT NULL,
    kind TEXT NOT NULL, line INTEGER NOT NULL, end_line INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS definition_blob ON definition (extractor, blob);
CREATE INDEX IF NOT EXISTS definition_name ON definition (extractor, name);
CREATE INDEX IF NOT EXISTS definition_qualified ON definition (extractor, qualified);
CREATE TABLE IF NOT EXISTS snapshot (
    extractor TEXT, revision TEXT, tree TEXT NOT NULL, digest TEXT NOT NULL, root BLOB NOT NULL, build TEXT NOT NULL,
    PRIMARY KEY (extractor, revision)
);
CREATE TABLE IF NOT EXISTS member (
    extractor TEXT, revision TEXT, path TEXT, blob TEXT NOT NULL, problem TEXT,
    PRIMARY KEY (extractor, revision, path)
);
CREATE INDEX IF NOT EXISTS member_blob ON member (extractor, revision, blob);
"""
_SNAPSHOT = "SELECT digest, root FROM snapshot WHERE extractor = ? AND revision = ?"


class IndexWriter:
    """The index's one write connection (:func:`index_writer`). Units are added as they are parsed and kept by
    :meth:`keep` (or when the writer closes, whatever stopped the build); a snapshot and its members publish
    together, after the caller's ``authorize``, or not at all."""

    def __init__(self, db: sqlite3.Connection, *, lock_wait_s: float, deadline: float | None = None) -> None:
        self._db = db
        self._lock_wait_s = lock_wait_s
        self._deadline = deadline

    def _bound(self) -> None:
        """Bound the next statement's wait for another writer's lock by ``lock_wait_s`` and the time left before
        ``deadline``, so a build's waits count against its own bound."""
        wait = self._lock_wait_s
        if self._deadline is not None:
            wait = max(0.0, min(wait, self._deadline - time.monotonic()))
        self._db.execute(f"PRAGMA busy_timeout = {int(wait * 1000)}")

    def snapshot(self, key: str, revision: str) -> tuple[str, bytes] | None:
        """The published snapshot of ``revision`` by this extractor: ``(digest, root)``, or None."""
        row = self._db.execute(_SNAPSHOT, (key, revision)).fetchone()
        return None if row is None else (str(row[0]), row[1])

    def unit(self, key: str, blob: str) -> tuple[str, str | None] | None:
        """A stored unit's ``(digest, problem)``, or None when the blob has not been parsed by this extractor."""
        row = self._db.execute("SELECT digest, problem FROM unit WHERE extractor = ? AND blob = ?",
                               (key, blob)).fetchone()
        return None if row is None else (str(row[0]), row[1])

    def add_unit(self, key: str, blob: str, digest: str, facts: bytes, problem: str | None,
                 definitions: list[tuple[Any, ...]]) -> None:
        """Store one parsed unit with its definitions. A unit another build stored meanwhile is kept as it is. A unit
        that fails half-written takes the uncommitted batch with it, so no unit is ever kept without its definitions."""
        try:
            self._bound()
            added = self._db.execute("INSERT OR IGNORE INTO unit VALUES (?, ?, ?, ?, ?)",
                                     (key, blob, digest, facts, problem))
            if added.rowcount:
                self._db.executemany("INSERT INTO definition VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                                     [(key, blob, *row) for row in definitions])
        except BaseException:
            self._db.rollback()
            raise

    def keep(self) -> None:
        """Keep the units added so far: keyed by extractor and blob, they are reusable whatever the build does next."""
        if self._db.in_transaction:
            self._bound()
            self._db.execute("COMMIT")

    def publish(self, key: str, revision: str, tree: str, digest: str, root: bytes,
                members: list[tuple[str, str, str | None]], *, authorize: Callable[[], object] | None,
                build: Callable[[], dict[str, Any]]) -> tuple[str, bytes] | None:
        """Publish ``revision``'s snapshot and its ``(path, blob, problem)`` members in one transaction, with
        ``authorize`` called inside it before the snapshot is written (it refuses by raising, and then nothing is
        published; what it returns is ignored) and ``build()`` the record stored beside the root. Returns None when
        published, or the snapshot another build published for ``revision`` meanwhile, which stands."""
        self.keep()
        self._bound()
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            existing = self.snapshot(key, revision)
            if existing is not None:
                return existing
            self._db.executemany("INSERT INTO member VALUES (?, ?, ?, ?, ?)",
                                 [(key, revision, path, blob, problem) for path, blob, problem in members])
            if authorize is not None:
                authorize()
            self._db.execute("INSERT INTO snapshot VALUES (?, ?, ?, ?, ?, ?)",
                             (key, revision, tree, digest, root, json.dumps(build(), sort_keys=True)))
        return None


@contextlib.contextmanager
def index_writer(aew_root: Path, *, lock_wait_s: float, deadline: float | None = None) -> Iterator[IndexWriter]:
    """The only way anything writes ``PYTHON_INDEX_REL``: its directory, its schema and its rows. ``lock_wait_s`` bounds
    each wait for another writer's transaction, and ``deadline`` (``time.monotonic``) bounds them all: no wait runs past
    it. Units added and not yet committed are kept when the writer closes, so a build stopped by its time budget
    leaves them for the next one."""
    path = aew_root / PYTHON_INDEX_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    first = lock_wait_s if deadline is None else max(0.0, min(lock_wait_s, deadline - time.monotonic()))
    with contextlib.closing(sqlite3.connect(path, timeout=first)) as db:
        db.execute("PRAGMA trusted_schema = OFF")
        db.executescript(INDEX_SCHEMA)
        writer = IndexWriter(db, lock_wait_s=lock_wait_s, deadline=deadline)
        try:
            yield writer
        finally:
            writer.keep()
