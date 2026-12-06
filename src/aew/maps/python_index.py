"""A repository snapshot backed by reusable Python AST facts.

The local SQLite store publishes a commit and its path membership in one transaction.
The sealed root lists the exact paths and fact hashes. The relational projection lets
map reads find definitions without running the parser or rewriting the root.
"""

from __future__ import annotations

import ast
import json
import sqlite3
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import closing
from dataclasses import replace
from pathlib import Path, PurePosixPath
from typing import Any

from aew.maps import gitobjects, store
from aew.maps.canonical import canonical_json, render_text, seal, sha256
from aew.maps.semantic import LFS_PREFIX, MAX_BLOB_BYTES, MAX_ROWS, SUFFIXES, Symbols
from aew.policy.execution import MAPS_SYMBOLS_PYTHON
from aew.util import glob_any

VERSION = 1
# One build at init or `aew map generate`, end to end. Measured on Windows: 1,137 Python files (19.5 MB) in 7.5 s,
# about 2.6 MB/s, so 30 s covers about 78 MB of Python source on a cold store.
SECONDS = 30.0
# One read's SQLite work (the progress handler's deadline). Chosen, not measured: a read that needs longer answers
# EXHAUSTED_BUDGET rather than holding the caller.
QUERY_SECONDS = 2.0
# How long parsed units wait for their commit during a build: a commit per unit doubled the measured cold build above,
# and a batch held longer keeps another build out of the store for longer.
COMMIT_SECONDS = 1.0
# Source the ctags profile reads and this one does not: counted, so a name lookup that finds nothing can say a name
# from those files is outside this profile rather than absent.
OTHER_SUFFIXES = SUFFIXES - {".py"}
REL = f"{store.MAPS_REL}/semantic/python-ast.sqlite3"
EXTRACTOR = {"id": MAPS_SYMBOLS_PYTHON, "version": str(VERSION), "runtime": sys.implementation.name,
             "python": ".".join(map(str, sys.version_info[:3]))}
KEY = sha256(canonical_json(EXTRACTOR))

_SCHEMA = """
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


def _declarations(tree: ast.Module) -> Iterator[tuple[str, str, str, str, int, int]]:
    pending: list[tuple[ast.AST, tuple[str, ...]]] = [(tree, ())]
    while pending:
        node, parents = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = node.name
            scope = ".".join(parents)
            parents = (*parents, name)
            kind = "class" if isinstance(node, ast.ClassDef) else "function"
            yield name, ".".join(parents), scope, kind, node.lineno, node.end_lineno or node.lineno
        pending.extend((child, parents) for child in reversed(list(ast.iter_child_nodes(node))))


def _extract(source: bytes) -> tuple[list[tuple[str, str, str, str, int, int]], str | None]:
    if source.startswith(LFS_PREFIX):
        return [], "lfs_pointer"
    try:
        return list(_declarations(ast.parse(source))), None
    except (SyntaxError, ValueError, RecursionError):
        return [], "parse_error"


class TimeBudget(TimeoutError):
    """A build that ran out of its time. The facts it parsed are kept, so the next build continues from them."""

    code = "time_budget"


def _unit(db: sqlite3.Connection, tree: gitobjects.TrackedTree, path: str,
          blob: str) -> tuple[str, str | None, int | None]:
    cached = db.execute("SELECT digest, problem FROM unit WHERE extractor = ? AND blob = ?", (KEY, blob)).fetchone()
    if cached is not None:
        return str(cached[0]), cached[1], None
    source = tree.read(path)
    rows, problem = _extract(source)
    digest, data = seal({"extractor": EXTRACTOR, "blob": blob, "definitions": [list(row) for row in rows],
                         "problem": problem})
    added = db.execute("INSERT OR IGNORE INTO unit VALUES (?, ?, ?, ?, ?)", (KEY, blob, digest, data, problem))
    if added.rowcount:  # another build stored this blob meanwhile: its definitions are already there
        db.executemany("INSERT INTO definition VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [(KEY, blob, *row) for row in rows])
    return digest, problem, len(source)


def _reused(existing: tuple[Any, ...], tree: gitobjects.TrackedTree, started: float) -> dict[str, Any]:
    existing_root = json.loads(existing[1])
    return {"status": "reused", "root": existing[0], "commit": tree.commit, "tree": tree.tree,
            "files": len(existing_root["units"]), "reused": len(existing_root["units"]),
            "parsed": 0, "bytes_read": 0, "omitted": existing_root["omitted"],
            "other_sources": existing_root.get("other_sources", 0), "seconds": round(time.monotonic() - started, 3)}


def build(aew_root: Path, repo: Path, commit: str, *, authorize: Callable[[], object] | None = None,
          seconds: float = SECONDS) -> dict[str, Any]:
    """Build one complete snapshot of eligible paths. Parsed units are committed in batches as the walk goes, so a build
    that runs out of time (:class:`TimeBudget`) keeps them for the next one. The snapshot and its members publish in one
    transaction after ``authorize``: a refused or failed publication publishes nothing, and earlier snapshots stay
    queryable."""
    started = time.monotonic()
    deadline = started + seconds
    destination = aew_root / REL
    destination.parent.mkdir(parents=True, exist_ok=True)
    snapshot_query = "SELECT digest, root FROM snapshot WHERE extractor = ? AND revision = ?"
    with closing(sqlite3.connect(destination, timeout=5 * COMMIT_SECONDS)) as db:
        db.execute("PRAGMA trusted_schema = OFF")
        db.executescript(_SCHEMA)
        with gitobjects.open_tree(repo, commit, deadline=deadline) as tree:
            existing = db.execute(snapshot_query, (KEY, tree.commit)).fetchone()
            if existing is not None:
                return _reused(existing, tree, started)
            units = []
            omitted: Counter[str] = Counter()
            parsed = bytes_read = other = 0
            committed = time.monotonic()
            try:
                for entry in tree.entries:
                    if time.monotonic() >= deadline:
                        raise TimeBudget(f"the Python index build ran out of its {seconds:g} s after parsing "
                                         f"{parsed} files, which are kept")
                    if not entry.path.endswith((".py", ".pyi")):
                        other += int(PurePosixPath(entry.path).suffix in OTHER_SUFFIXES)
                        continue
                    digest, problem = None, None
                    if not entry.regular or not entry.utf8 or entry.size is None:
                        problem = "ineligible_blob"
                    elif entry.size > MAX_BLOB_BYTES:
                        problem = "blob_size_cap"
                    else:
                        digest, problem, size = _unit(db, tree, entry.path, entry.oid)
                        parsed += int(size is not None)
                        bytes_read += size or 0
                    if problem:
                        omitted[problem] += 1
                    units.append({"path": entry.path, "blob": entry.oid, "sha256": digest, "problem": problem})
                    if time.monotonic() - committed >= COMMIT_SECONDS:
                        db.commit()
                        committed = time.monotonic()
            finally:  # the parsed units commit whatever stops the walk: keyed by extractor and blob, always reusable
                if db.in_transaction:
                    db.commit()
            root, data = seal({"schema": "aew/python-ast-map/v1", "capability": "map.syntax.python",
                               "source_revision": tree.commit, "source_tree": tree.tree, "extractor": EXTRACTOR,
                               "units": units, "omitted": dict(omitted), "other_sources": other})
            if time.monotonic() >= deadline:
                raise TimeBudget(f"the Python index build ran out of its {seconds:g} s before publishing")
            with db:  # the publication: members and snapshot together, after authorize, or nothing
                db.execute("BEGIN IMMEDIATE")
                existing = db.execute(snapshot_query, (KEY, tree.commit)).fetchone()
                if existing is not None:  # another build published this commit meanwhile
                    return _reused(existing, tree, started)
                db.executemany("INSERT INTO member VALUES (?, ?, ?, ?, ?)",
                               [(KEY, tree.commit, u["path"], u["blob"], u["problem"]) for u in units])
                if authorize is not None:
                    authorize()
                result = {"status": "built", "root": root, "commit": tree.commit, "tree": tree.tree,
                          "files": len(units), "parsed": parsed,
                          "reused": sum(unit["sha256"] is not None for unit in units) - parsed,
                          "bytes_read": bytes_read, "omitted": dict(omitted), "other_sources": other,
                          "seconds": round(time.monotonic() - started, 3)}
                db.execute("INSERT INTO snapshot VALUES (?, ?, ?, ?, ?, ?)",
                           (KEY, tree.commit, tree.tree, root, data, json.dumps(result, sort_keys=True)))
        return result


def missing(commit: str) -> str:
    """The cause a read at a commit with no stored snapshot gives: the step is the Lead's, at that commit."""
    return (f"no Python index is stored for commit {commit}; the Lead builds it with "
            f"aew map generate --commit {commit}")


def definitions(aew_root: Path, commit: str, tree: str, *, path: str | None = None,
                name: str | None = None, scope: tuple[str, ...] = ()) -> Symbols:
    """Look up a committed snapshot in read-only mode, filtering membership before returning matches."""
    if path is not None and scope and not glob_any(path, list(scope)):
        return Symbols([], cause="the requested path is outside the Ticket scope")
    uri = (aew_root / REL).absolute().as_uri() + "?mode=ro"
    if not (aew_root / REL).is_file():
        return Symbols([], cause=missing(commit))
    deadline = time.monotonic() + QUERY_SECONDS
    try:
        with closing(sqlite3.connect(uri, uri=True, timeout=0.25)) as db:
            db.execute("PRAGMA trusted_schema = OFF")
            db.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
            patterns = list(scope)
            db.create_function("in_scope", 1, lambda file: int(not patterns or glob_any(file, patterns)),
                               deterministic=True)
            snapshot = db.execute("SELECT digest, build FROM snapshot "
                                  "WHERE extractor = ? AND revision = ? AND tree = ?", (KEY, commit, tree)).fetchone()
            if snapshot is None:
                return Symbols([], cause=missing(commit))
            other = int(json.loads(snapshot[1]).get("other_sources") or 0)
            result = _lookup(db, commit, path=path, name=name, other=other)
            return replace(result, provider=EXTRACTOR, index_root=str(snapshot[0]))
    except sqlite3.Error:
        if time.monotonic() >= deadline:
            return Symbols([], cause="the Python index query exceeded its time budget", exhausted=True)
        return Symbols([], cause="the stored Python index could not be read")


def _lookup(db: sqlite3.Connection, commit: str, *, path: str | None, name: str | None, other: int = 0) -> Symbols:
    if path is not None and not path.endswith((".py", ".pyi")):
        return Symbols([], cause="the file type is outside the Python index")
    basis = (KEY, commit, path, path)
    coverage = db.execute("""
        SELECT m.problem, count(*) FROM member m
        WHERE m.extractor = ? AND m.revision = ? AND (? IS NULL OR m.path = ?) AND in_scope(m.path)
        GROUP BY m.problem
    """, basis)
    counts = dict(coverage)
    outside = db.execute("""
        SELECT count(*) FROM member m
        WHERE m.extractor = ? AND m.revision = ? AND (? IS NULL OR m.path = ?) AND NOT in_scope(m.path)
    """, basis).fetchone()[0]
    rows = db.execute("""
        SELECT m.path, m.blob, u.digest, d.name, d.scope, d.kind, d.line, d.end_line
        FROM member m JOIN definition d ON m.extractor = d.extractor AND m.blob = d.blob
            JOIN unit u ON u.extractor = m.extractor AND u.blob = m.blob
        WHERE m.extractor = ? AND m.revision = ? AND (? IS NULL OR m.path = ?) AND in_scope(m.path)
            AND m.problem IS NULL AND (? IS NULL OR d.name = ? OR d.qualified = ?)
        ORDER BY m.path, d.line, d.name LIMIT ?
    """, (*basis, name, name, name, MAX_ROWS + 1)).fetchall()
    items = [{"path": file, "at": {"commit": commit, "blob": blob, "fact_sha256": digest}, "name": render_text(symbol),
              "scope": render_text(scope), "kind": kind, "line": line, "end_line": end_line, "language": "Python"}
             for file, blob, digest, symbol, scope, kind, line, end_line in rows[:MAX_ROWS]]
    if name is not None and not items and other:  # the name may be defined where this profile does not read
        return Symbols([], files=counts.pop(None, 0), skipped=counts, out_of_scope=outside,
                       cause=f"no Python definition has this name, and the python-ast profile reads Python only: "
                             f"this commit's {other} C/C++ source files are not read, so a name defined there is not "
                             "supported here")
    return Symbols(items, files=counts.pop(None, 0), skipped=counts, out_of_scope=outside,
                   omitted=max(0, len(rows) - MAX_ROWS))
