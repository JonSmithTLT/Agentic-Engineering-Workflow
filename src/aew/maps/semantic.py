"""Bounded syntax facts from the Git tree, through the pinned Ctags bundle."""

from __future__ import annotations

import json
import os
import selectors
import subprocess
import sys
import tempfile
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from aew.errors import AEWError
from aew.maps import gitobjects
from aew.maps.canonical import render_text, sha256
from aew.util import glob_any

PROVIDER = "universal-ctags"
LANGUAGES = ("C", "C++", "Python")
# Source extensions from the pinned release. In particular, .C and .c select different parsers.
SUFFIXES = frozenset({".c", ".h", ".cc", ".cp", ".cpp", ".cxx", ".c++", ".h++", ".hh", ".hp", ".hpp", ".hxx",
                      ".inl", ".C", ".H", ".CPP", ".CXX", ".py"})
OPTIONS = ("--options=NONE", "--output-format=json", f"--languages={','.join(LANGUAGES)}", "--fields=+nKls",
           "--extras=-p", "--sort=no", "-f", "-")
MAX_FILES, MAX_BLOB_BYTES, MAX_INPUT_BYTES = 180, 256 * 1024, 2 * 1024 * 1024
MAX_OUTPUT_BYTES, SECONDS = 2 * 1024 * 1024, 8.0
MAX_ROWS = 512
LFS_PREFIX = b"version https://git-lfs.github.com/spec/v1\n"


@dataclass(frozen=True)
class Symbols:
    items: list[dict[str, Any]]
    files: int = 0
    skipped: dict[str, int] = field(default_factory=dict)
    out_of_scope: int = 0
    provider: dict[str, str] | None = None
    cause: str | None = None
    exhausted: bool = False
    omitted: int = 0
    index_root: str | None = None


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


class ExtractorFailed(OSError):
    """The contained Ctags process exited non-zero. ``reason`` is bubblewrap's own last line of complaint, when it
    wrote one (for example an option it does not know), else the exit status."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _run(bwrap: str, scratch: Path, filenames: list[str], deadline: float) -> bytes:
    """Mount the verified binary and the staged blobs alone. The process cannot read the project or use network.
    bubblewrap itself starts with only ``LC_ALL`` in its environment, so that and ``TMPDIR`` are all the extractor
    sees (only flags bubblewrap 0.4.0 has: it has no ``--clearenv``)."""
    from aew.harness.procs import ProcessTree

    argv = [bwrap, "--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "ALL",
            "--ro-bind", str(scratch / "ctags"), "/ctags", "--ro-bind", str(scratch / "inputs"), "/inputs",
            "--dev", "/dev", "--tmpfs", "/scratch", "--setenv", "TMPDIR", "/scratch",
            "--chdir", "/inputs", "--setenv", "LC_ALL", "C",
            "/ctags", *OPTIONS, *filenames]
    tree = ProcessTree()
    errors = scratch / "extractor.err"  # outside every bind: the extractor cannot read or replace it
    try:
        with errors.open("wb") as err:
            child = tree.spawn(argv, env={"LC_ALL": "C"}, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=err)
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
        status = child.wait(timeout=max(0, deadline - time.monotonic()))
        if status != 0:
            raise ExtractorFailed(_bwrap_complaint(errors)
                                  or f"the contained Ctags process exited with status {status}")
        return bytes(data)
    finally:
        tree.close(timeout_s=0.5)


def _bwrap_complaint(errors: Path, tail: int = 4096) -> str | None:
    """bubblewrap's last line of complaint (``bwrap: ...``) in the last ``tail`` bytes of the extractor's standard
    error, bounded and escaped, or None. Lines the extractor wrote are never repeated: they may quote the sources."""
    try:
        with errors.open("rb") as f:
            f.seek(max(0, f.seek(0, os.SEEK_END) - tail))
            text = f.read(tail).decode("utf-8", "replace")
    except OSError:
        return None
    lines = [line for line in text.splitlines() if line.startswith("bwrap: ")]
    return render_text(lines[-1]) if lines else None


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
        separator = "." if row.get("language") == "Python" else "::"
        qualified = separator.join((row["scope"], row["name"])) if isinstance(row.get("scope"), str) else row["name"]
        if name is not None and name not in {row["name"], qualified}:
            continue
        facts = {field: render_text(value, 200) for field in ("name", "kind", "scope", "language")
                 if isinstance(value := row.get(field), str)}
        remaining = MAX_ROWS - len(rows)
        rows.extend({**facts, "path": path, "line": row["line"],
                     "at": {"commit": commit, "blob": row["path"].removeprefix("./").split(".", 1)[0]}}
                    for path in paths[:remaining])
        omitted += max(0, len(paths) - remaining)
    return sorted(rows, key=lambda row: (row["path"], row["line"], row["name"])), malformed, omitted


def definitions(repo: Path, commit: str, *, path: str | None = None, name: str | None = None,
                scope: tuple[str, ...] = ()) -> Symbols:
    """A fresh, disposable extraction. Results are approximate syntax and qualify only the named tree."""
    patterns = list(scope)
    if path is not None and patterns and not glob_any(path, patterns):
        return Symbols([], cause="the requested path is outside the Ticket scope")
    bwrap = _sandbox()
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
            return _extract(repo, commit, path, name, patterns, bwrap, scratch, provider, deadline)
    except (TimeoutError, subprocess.TimeoutExpired):
        return Symbols([], cause="the extraction budget expired", exhausted=True)
    except ExtractorFailed as exc:
        return Symbols([], cause=f"the contained extractor failed: {exc.reason}")
    except (AEWError, OSError) as exc:
        expired = getattr(exc, "details", {}).get("reason") == "timeout"
        return Symbols([], cause="the tree or the contained extractor could not be read", exhausted=expired)


def _sandbox() -> str | None:
    from aew.harness.containment.layout import find_bwrap

    return find_bwrap() if sys.platform == "linux" else None


def _extract(repo: Path, commit: str, path: str | None, name: str | None, patterns: list[str], bwrap: str,
             scratch: Path, provider: dict[str, str], deadline: float) -> Symbols:
    files, outside, size = 0, 0, 0
    skipped: Counter[str] = Counter()
    staged: dict[str, list[str]] = {}
    inputs = scratch / "inputs"
    inputs.mkdir()
    exact_exists = path is None
    with gitobjects.open_tree(repo, commit, deadline=deadline) as tree:
        for entry in tree.entries:
            if path is not None and entry.path != path:
                continue
            exact_exists = True
            suffix = PurePosixPath(entry.path).suffix
            if patterns and not glob_any(entry.path, patterns):
                outside += int(suffix in SUFFIXES)
                continue
            if suffix not in SUFFIXES:
                if path is not None:
                    return Symbols([], cause="the file type is outside the syntax profile")
                continue
            if not entry.regular:
                skipped["non_regular"] += 1
                continue
            if not entry.utf8:
                skipped["path_encoding"] += 1
                continue
            if entry.size is None:
                skipped["missing_blob"] += 1
                continue
            if entry.size > MAX_BLOB_BYTES:
                skipped["blob_size_cap"] += 1
                continue
            if files >= MAX_FILES or size + entry.size > MAX_INPUT_BYTES:
                skipped["input_cap"] += 1
                continue
            staged_name = f"{entry.oid}{suffix}"
            if staged_name not in staged:
                contents = tree.read(entry.path)
                if contents.startswith(LFS_PREFIX):
                    skipped["lfs_pointer"] += 1
                    continue
                if b"\0" in contents:
                    skipped["binary_blob"] += 1
                    continue
                (inputs / staged_name).write_bytes(contents)
                staged[staged_name] = []
            staged[staged_name].append(entry.path)
            files += 1
            size += entry.size
    if not staged:
        cause = "no source in scope could be parsed under the syntax profile" if exact_exists else None
        return Symbols([], skipped=dict(skipped), out_of_scope=outside, provider=provider, cause=cause)
    rows, malformed, omitted = _parse(_run(bwrap, scratch, sorted(staged), deadline), staged, commit, name)
    if malformed:
        skipped["extractor_record"] = malformed
    return Symbols(rows, files, dict(skipped), outside, provider, omitted=omitted)
