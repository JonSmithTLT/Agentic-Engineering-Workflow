"""Bounded C/C++ syntax facts from the Git tree, through the pinned Ctags bundle."""

from __future__ import annotations

import json
import os
import selectors
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aew.errors import AEWError
from aew.maps import gitobjects
from aew.maps.canonical import render_text, sha256
from aew.util import glob_any

PROVIDER = "universal-ctags"
LANGUAGES = ("C", "C++")
SUFFIXES = frozenset({".c", ".h", ".cc", ".cpp", ".cxx", ".hh", ".hpp", ".hxx"})
OPTIONS = ("--options=NONE", "--output-format=json", "--languages=C,C++", "--fields=+nKls",
           "--extras=-p", "--sort=no", "-f", "-")
MAX_FILES, MAX_BLOB_BYTES, MAX_INPUT_BYTES = 180, 256 * 1024, 2 * 1024 * 1024
MAX_OUTPUT_BYTES, SECONDS = 2 * 1024 * 1024, 8.0
MAX_ROWS = 512
LFS_PREFIX = b"version https://git-lfs.github.com/spec/v1\n"


@dataclass(frozen=True)
class Symbols:
    items: list[dict[str, Any]]
    files: int = 0
    skipped: int = 0
    out_of_scope: int = 0
    provider: dict[str, str] | None = None
    cause: str | None = None
    exhausted: bool = False
    omitted: int = 0


def _provider() -> tuple[Path, dict[str, str]] | None:
    from aew.capability import ops, records, status

    shipped = records.shipped()[PROVIDER]
    payload = shipped["payloads"].get(records.platform_key())
    if not payload:
        return None
    view = ops.listing()
    installed = next((item["aew_copy"] for item in view["providers"] if item["name"] == PROVIDER), None)
    if not installed or installed.get("status") not in status.USABLE or not installed.get("path"):
        return None
    return Path(installed["path"]), {"id": PROVIDER, "version": shipped["version"], "sha256": payload["sha256"]}


def _run(bwrap: str, scratch: Path, filenames: list[str], deadline: float) -> bytes:
    """Mount the verified binary and the staged blobs alone. The process cannot read the project or use network."""
    from aew.harness.procs import ProcessTree

    argv = [bwrap, "--unshare-all", "--die-with-parent", "--new-session", "--clearenv", "--cap-drop", "ALL",
            "--ro-bind", str(scratch / "ctags"), "/ctags", "--ro-bind", str(scratch / "inputs"), "/inputs",
            "--dev", "/dev", "--tmpfs", "/scratch", "--setenv", "TMPDIR", "/scratch",
            "--chdir", "/inputs", "--setenv", "LC_ALL", "C",
            "/ctags", *OPTIONS, *filenames]
    tree = ProcessTree()
    try:
        child = tree.spawn(argv, env={"LC_ALL": "C"}, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        assert child.stdout is not None
        data = bytearray()
        with child.stdout, selectors.DefaultSelector() as reader:
            reader.register(child.stdout, selectors.EVENT_READ)
            while reader.select(max(0, deadline - time.monotonic())):
                block = os.read(child.stdout.fileno(), 65_536)
                if not block:
                    break
                data.extend(block)
                if len(data) > MAX_OUTPUT_BYTES or time.monotonic() >= deadline:
                    raise TimeoutError("extractor output or time budget exhausted")
            else:
                raise TimeoutError("extractor time budget exhausted")
        if child.wait(timeout=max(0, deadline - time.monotonic())) != 0:
            raise OSError("the contained Ctags process failed")
        return bytes(data)
    finally:
        tree.close(timeout_s=0.5)


def _parse(data: bytes, staged: dict[str, list[str]], commit: str, name: str | None) -> tuple[
    list[dict[str, Any]], int, int,
]:
    rows: list[dict[str, Any]] = []
    malformed = 0
    omitted = 0
    for line in data.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            malformed += 1
            continue
        if isinstance(row, dict) and row.get("_type") == "ptag":
            continue
        if (not isinstance(row, dict) or row.get("_type") != "tag" or not isinstance(row.get("name"), str)
                or not isinstance(row.get("path"), str) or type(row.get("line")) is not int or row["line"] < 1):
            malformed += 1
            continue
        paths = staged.get(row["path"].removeprefix("./"))
        if not paths:
            malformed += 1
            continue
        qualified = f"{row['scope']}::{row['name']}" if isinstance(row.get("scope"), str) else row["name"]
        if name is not None and name not in {row["name"], qualified}:
            continue
        facts = {field: render_text(value, 200) for field in ("name", "kind", "scope", "language")
                 if isinstance(value := row.get(field), str)}
        remaining = MAX_ROWS - len(rows)
        rows.extend({**facts, "path": path, "line": row["line"], "at": {"commit": commit}}
                    for path in paths[:remaining])
        omitted += max(0, len(paths) - remaining)
    return sorted(rows, key=lambda row: (row["path"], row["line"], row["name"])), malformed, omitted


def definitions(repo: Path, commit: str, *, path: str | None = None, name: str | None = None,
                scope: tuple[str, ...] = ()) -> Symbols:
    """A fresh, disposable extraction. Results are approximate syntax and qualify only the named tree."""
    from aew.harness.containment.layout import find_bwrap

    bwrap = find_bwrap()
    if bwrap is None:
        return Symbols([], cause="isolated Ctags extraction requires Linux bubblewrap")
    deadline = time.monotonic() + SECONDS
    try:
        found = _provider()
        if found is None:
            return Symbols([], cause="the pinned Universal Ctags bundle is unavailable")
        executable, provider = found
        with tempfile.TemporaryDirectory(prefix="aew-map-syntax-") as temporary:
            scratch = Path(temporary)
            with executable.open("rb") as source:
                binary = source.read(8 * 1024 * 1024 + 1)
            if len(binary) > 8 * 1024 * 1024 or sha256(binary) != provider["sha256"]:
                return Symbols([], cause="the installed Universal Ctags bytes do not match the bundle pin")
            copy = scratch / "ctags"
            copy.write_bytes(binary)
            copy.chmod(0o500)
            return _extract(repo, commit, path, name, scope, bwrap, scratch, provider, deadline)
    except (TimeoutError, subprocess.TimeoutExpired):
        return Symbols([], cause="the extraction budget expired", exhausted=True)
    except (AEWError, OSError) as exc:
        expired = getattr(exc, "details", {}).get("reason") == "timeout"
        return Symbols([], cause="the tree or the contained extractor could not be read", exhausted=expired)


def _extract(repo: Path, commit: str, path: str | None, name: str | None, scope: tuple[str, ...], bwrap: str,
             scratch: Path, provider: dict[str, str], deadline: float) -> Symbols:
    files, skipped, outside, size = 0, 0, 0, 0
    staged: dict[str, list[str]] = {}
    patterns = list(scope)
    inputs = scratch / "inputs"
    inputs.mkdir()
    exact_exists = path is None
    with gitobjects.open_tree(repo, commit, deadline=deadline) as tree:
        for entry in tree.entries:
            if path is not None and entry.path != path:
                continue
            exact_exists = True
            suffix = Path(entry.path).suffix.lower()
            if patterns and not glob_any(entry.path, patterns):
                outside += int(suffix in SUFFIXES)
                continue
            if suffix not in SUFFIXES:
                if path is not None:
                    return Symbols([], cause="the file type is outside the C/C++ syntax profile")
                continue
            if not entry.regular or not entry.utf8 or entry.size is None or entry.size > MAX_BLOB_BYTES:
                skipped += 1
                continue
            if files >= MAX_FILES or size + entry.size > MAX_INPUT_BYTES:
                skipped += 1
                continue
            staged_name = f"{entry.oid}{suffix}"
            if staged_name not in staged:
                contents = tree.read(entry.path)
                if contents.startswith(LFS_PREFIX) or b"\0" in contents:
                    skipped += 1
                    continue
                (inputs / staged_name).write_bytes(contents)
                staged[staged_name] = []
            staged[staged_name].append(entry.path)
            files += 1
            size += entry.size
    if not staged:
        cause = "the requested path is outside the Ticket scope" if outside and not skipped else None
        if path is None and not skipped and not outside:
            cause = "this tree has no C/C++ source in the syntax profile"
        if not exact_exists:
            cause = None  # an exact tracked path was absent over a complete listing
        return Symbols([], skipped=skipped, out_of_scope=outside, provider=provider, cause=cause)
    rows, malformed, omitted = _parse(_run(bwrap, scratch, sorted(staged), deadline), staged, commit, name)
    return Symbols(rows, files, skipped + malformed, outside, provider, omitted=omitted)
