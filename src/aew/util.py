"""Small shared helpers: time, hashing, YAML/frontmatter I/O, crash-safe file writes."""

from __future__ import annotations

import codecs
import hashlib
import os
import re
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from aew.errors import IntegrityError, UsageError, ValidationFailed

IS_WINDOWS = sys.platform == "win32"
_BYTE_ORDER_MARKS = ((codecs.BOM_UTF8, "utf-8"), (codecs.BOM_UTF16_LE, "utf-16-le"), (codecs.BOM_UTF16_BE, "utf-16-be"))


def escape_display_controls(text: str) -> str:
    """Escape terminal and bidi controls while preserving tabs and line feeds."""
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]",
                  lambda match: f"\\u{ord(match[0]):04x}", text)


def code_fence(content: str) -> str:
    """A Markdown code fence for ``content``: longer than any run of backticks in it, so no line of it can close the
    fence; three backticks when it holds no run of three. The one owner of the rule, for every block of generated or
    recorded text a pack fences (``knowledge.context``, ``maps.slices``)."""
    return "`" * max(3, 1 + max((len(run) for run in re.findall("`+", content)), default=0))


def decode_text(raw: bytes, *, source: str) -> str:
    """Text given to AEW is UTF-8. A byte-order mark is honoured and removed: UTF-8's, which Windows PowerShell 5.1
    writes for ``-Encoding utf8``, and UTF-16's, which it writes for ``>`` and ``Out-File``. Anything else that is
    not UTF-8 is refused: it is never decoded with a platform code page."""
    encoding = "utf-8"
    for mark, codec in _BYTE_ORDER_MARKS:
        if raw.startswith(mark):
            raw, encoding = raw[len(mark):], codec
            break
    try:
        return raw.decode(encoding)
    except UnicodeDecodeError as exc:
        raise UsageError(f"{source} is not {encoding.upper()} text (an undecodable byte at offset {exc.start}); "
                         "AEW reads text as UTF-8", source=source) from None


_STDIN_ONLY: ContextVar[bool] = ContextVar("aew_stdin_only", default=False)


@contextmanager
def stdin_only() -> Iterator[None]:
    """While a broker runs a relayed command: :func:`read_text_input` takes ``-`` and refuses a path, because a relayed
    command's file arguments reach it as bytes from the client."""
    previous = _STDIN_ONLY.set(True)
    try:
        yield
    finally:
        _STDIN_ONLY.reset(previous)


def read_text_input(value: str | None) -> str:
    """A ``--file``-style argument: a path, or ``-`` for stdin. Read once, as bytes (:func:`decode_text`)."""
    if not value:
        return ""
    if value == "-":
        stream = getattr(sys.stdin, "buffer", None)
        return decode_text(stream.read(), source="stdin") if stream is not None else sys.stdin.read()
    if _STDIN_ONLY.get():
        raise UsageError(f"a relayed command takes text, not a path ({value}): give - as the file, and send the text "
                         "on stdin (in the typed cli tool, its stdin argument)", path=value, reason="relayed_path")
    try:
        raw = Path(value).read_bytes()
    except OSError as exc:
        raise UsageError(f"cannot read {value}: {exc.strerror or exc}", path=value) from None
    return decode_text(raw, source=value)


_UTC_STAMP = "%Y-%m-%dT%H:%M:%S"


def utc_now() -> str:
    return datetime.now(UTC).strftime(f"{_UTC_STAMP}Z")


def utc_now_precise() -> str:
    """Return a UTC timestamp with six fractional digits for measured intervals."""
    return datetime.now(UTC).strftime(f"{_UTC_STAMP}.%fZ")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def sha256_file(path: Path) -> str | None:
    """Return the file's sha256, or None when it does not exist."""
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                digest.update(chunk)
    except FileNotFoundError:
        return None
    return digest.hexdigest()


# --------------------------------------------------------------------------- YAML


# libyaml when PyYAML was built with it: about 6x faster in both directions on AEW's
# control state, with the same Python constructors and representers, so the values read and the bytes written are
# identical (checked on every YAML document of a large project; tests/unit/test_yaml_backends.py).
_SafeLoader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
_SafeDumperBase = getattr(yaml, "CSafeDumper", yaml.SafeDumper)

# How deep a YAML document AEW reads or writes may nest, an implementation bound. libyaml's composer recurses in C with
# no depth check: on Windows it overflows the stack and kills the process, with no RecursionError to catch, from about
# 2,660 levels on Python 3.11 and 3,970 on 3.13 (PyYAML 6.0.3, main thread). The pure-Python
# composer raises RecursionError from about 490 levels (two frames a level; fewer from a deeper call stack), and the
# pure-Python representer from about 330. The deepest document AEW has is 13 levels (the dashboard contract), and a
# test keeps every YAML file in the repository within the bound. AEW's writer holds the same bound, so nothing AEW
# wrote is ever refused when it is read back: control state has free-form objects, and with a bound on reading alone
# one deep value committed there would make the project's own store unreadable.
#
# The bound is on the document's syntax: one level per mapping or sequence opened. An alias is a leaf, so a value built
# from aliases can be deeper than the document that holds it; nothing that reads YAML may assume a value's depth is
# within the bound.
YAML_MAX_DEPTH = 64
YAML_TOO_DEEP = "yaml_too_deep"  # the reason code a ValidationFailed carries for a document past the bound
_OPENS = (yaml.SequenceStartEvent, yaml.MappingStartEvent)
_CLOSES = (yaml.SequenceEndEvent, yaml.MappingEndEvent)


class _TooDeepToWrite(Exception):
    """Raised inside the representer; :func:`_bounded_dump` turns it into the refusal, which names the document."""


class _Bounded(yaml.representer.SafeRepresenter):
    """A representer that refuses a collection nested deeper than :data:`YAML_MAX_DEPTH`: AEW never writes a document
    it would not read back. It counts as reading does, one level per mapping or sequence written; an object written
    again is an alias, a leaf."""

    _depth = 0

    def represent_mapping(self, tag: str, mapping: Any, flow_style: Any = None) -> yaml.MappingNode:
        self._enter()
        try:
            return super().represent_mapping(tag, mapping, flow_style)
        finally:
            self._depth -= 1

    def represent_sequence(self, tag: str, sequence: Any, flow_style: Any = None) -> yaml.SequenceNode:
        self._enter()
        try:
            return super().represent_sequence(tag, sequence, flow_style)
        finally:
            self._depth -= 1

    def _enter(self) -> None:
        self._depth += 1
        if self._depth > YAML_MAX_DEPTH:
            self._depth -= 1
            raise _TooDeepToWrite


class _Dumper(_Bounded, _SafeDumperBase):  # type: ignore[valid-type,misc]
    pass


class _PyYAMLLayoutDumper(_Bounded, yaml.SafeDumper):
    pass


def yaml_backend() -> str:
    """``libyaml`` when PyYAML was built with it, else ``pure-python`` (``aew doctor`` reports it)."""
    return "libyaml" if _SafeLoader is getattr(yaml, "CSafeLoader", None) else "pure-python"


def _str_representer(dumper: yaml.SafeDumper, value: str) -> yaml.ScalarNode:
    style = "|" if "\n" in value else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)


_Dumper.add_representer(str, _str_representer)


def dump_yaml(data: Any, *, source: str | None = None) -> str:
    """``data`` as YAML in AEW's layout; nesting deeper than :data:`YAML_MAX_DEPTH` is a ValidationFailed (reason
    :data:`YAML_TOO_DEEP`), raised before anything is written. ``source`` names the document in that refusal."""
    return _bounded_dump(data, source, Dumper=_Dumper, sort_keys=False, allow_unicode=True, default_flow_style=False,
                         width=100)


def safe_dump_yaml(data: Any, *, source: str | None = None) -> str:
    """``data`` as YAML in PyYAML's own ``safe_dump`` layout, byte for byte, with :func:`dump_yaml`'s bound. The
    disposition records and ended stage intents have always been written in this layout, and their hashes are pinned
    where they are cited."""
    return _bounded_dump(data, source, Dumper=_PyYAMLLayoutDumper, sort_keys=False, allow_unicode=True)


def _bounded_dump(data: Any, source: str | None, **options: Any) -> str:
    try:
        return yaml.dump(data, **options)
    except _TooDeepToWrite:
        # Named here, not in the representer: the refusal says what was refused. The key is found
        # again only on this path, so writing costs nothing for it.
        key = _top_level_key_too_deep(data)
        try:
            where = f" under its top-level key {key!r}" if key is not None else ""
        except RecursionError:  # a key nested past the interpreter's own limit has no repr: refuse without naming it
            where = ""
        raise ValidationFailed(f"{source + ': ' if source else ''}the data nests deeper than {YAML_MAX_DEPTH} levels"
                               f"{where}: AEW does not write a YAML document it would not read back; give that value "
                               "less nesting", reason=YAML_TOO_DEEP, limit=YAML_MAX_DEPTH) from None


def _top_level_key_too_deep(data: Any) -> Any:
    """The top-level key of a mapping under which the writer refused, or None. It walks as the writer writes: in
    insertion order, a mapping's key before its value (a top-level key too), each object expanded where it is first met
    and an alias, a leaf, wherever it is met again, the top-level mapping included. The empty tuple is the one
    object never aliased.
    Walked with a stack, not recursion: the data may be nested far deeper than Python's recursion limit."""
    if not isinstance(data, dict):
        return None
    seen = {id(data)}  # the writer registers the top-level mapping before it writes a value
    for key, value in data.items():
        stack = [(value, 2), (key, 2)]  # the top-level mapping is level 1; the key is popped first, then the value
        while stack:
            obj, depth = stack.pop()
            # A tuple is written as a sequence (SafeRepresenter). The types are named, not derived from
            # _Dumper.yaml_representers: the walk needs its mapping and sequence branches anyway, so deriving is larger.
            if not isinstance(obj, (dict, list, tuple, set)):
                continue
            if not (isinstance(obj, tuple) and not obj):  # the writer never aliases ()
                if id(obj) in seen:
                    continue
                seen.add(id(obj))
            if depth > YAML_MAX_DEPTH:
                return key
            children = [part for item in obj.items() for part in item] if isinstance(obj, dict) else list(obj)
            stack.extend((child, depth + 1) for child in reversed(children))  # popped first to last, as written
    return None


def yaml_too_deep(text: str, *, loader: Any = _SafeLoader, limit: int = YAML_MAX_DEPTH) -> int | None:
    """The 1-based line where ``text`` first nests deeper than ``limit``, or None. It reads the event stream, which
    libyaml and PyYAML both parse without recursing, so it is safe on a document that composing would crash on. Call
    it before composing anything that may be hostile; a syntax error raises ``yaml.YAMLError`` as composing would. The
    bound is syntactic: an alias counts as a leaf, so the value composed may be deeper than ``limit``."""
    depth = 0
    try:
        for event in yaml.parse(text, Loader=loader):  # noqa: S506 - events only, nothing is constructed
            if isinstance(event, _OPENS):
                depth += 1
                if depth > limit:
                    return event.start_mark.line + 1
            elif isinstance(event, _CLOSES):
                depth -= 1
    # PyYAML loads its scanner with the loaders. Keep the bare yaml import used by the loader census.
    except yaml.scanner.ScannerError as exc:  # pyright: ignore[reportAttributeAccessIssue]
        # libyaml 0.2.6 can reach its own nesting limit during scanner lookahead, before delivering our
        # first over-limit event. Recover that event's line without composing or changing libyaml's global limit.
        if loader is not yaml.SafeLoader and exc.problem == "exceeded maximum nesting depth":
            line = yaml_too_deep(text, loader=yaml.SafeLoader, limit=limit)
            if line is not None:
                return line
        raise
    return None


_FLATTEN_IT = f"flatten it to at most {YAML_MAX_DEPTH} levels of mappings and sequences"


def load_yaml(text: str, *, source: str = "<yaml>", remedy: str = _FLATTEN_IT) -> Any:
    """``text`` as YAML, safely: a syntax error, or a nesting deeper than :data:`YAML_MAX_DEPTH` (reason
    :data:`YAML_TOO_DEEP`), is a ValidationFailed, never a crash. ``remedy`` ends that refusal: what to do instead,
    for a file whose remedy is not flattening it. Every read in AEW passes the bound, the
    control store's own files included: their checksums keep out damage, not a writer (a same-account process, a worker
    on Windows, or a git checkout can write them and recompute the hash), so skipping the pass would turn a deep file
    into a process killed with no error. The pass costs 28-43% of a parse, once per version of a
    file a process parses (once per CLI command; again after each commit for a long-lived reader): 39 ms at 50 units,
    379 ms at 500 (control state, Windows, libyaml)."""
    try:
        line = yaml_too_deep(text)
        if line is not None:
            raise ValidationFailed(f"{source}: the YAML nests deeper than {YAML_MAX_DEPTH} levels (at line {line}): "
                                   f"AEW does not read a document that deep; {remedy}", reason=YAML_TOO_DEEP,
                                   limit=YAML_MAX_DEPTH, line=line)
        return yaml.load(text, Loader=_SafeLoader)  # noqa: S506 (_SafeLoader is a SafeLoader subclass)
    except yaml.YAMLError as exc:
        raise ValidationFailed(f"{source}: invalid YAML: {exc}") from exc


def read_yaml(path: Path) -> Any:
    return load_yaml(path.read_text(encoding="utf-8"), source=str(path))


# --------------------------------------------------------------------------- frontmatter

_FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n?(.*)\Z", re.DOTALL)


def parse_frontmatter(text: str, *, source: str = "<document>") -> tuple[dict[str, Any], str]:
    text = text.replace("\r\n", "\n")
    match = _FRONTMATTER.match(text)
    if not match:
        raise ValidationFailed(f"{source}: missing YAML frontmatter")
    meta = load_yaml(match.group(1), source=source) or {}
    if not isinstance(meta, dict):
        raise ValidationFailed(f"{source}: frontmatter must be a mapping")
    return meta, match.group(2)


def render_frontmatter(meta: dict[str, Any], body: str) -> str:
    body = body.replace("\r\n", "\n")
    if body and not body.endswith("\n"):
        body += "\n"
    return f"---\n{dump_yaml(meta)}---\n{body}"


# --------------------------------------------------------------------------- crash-safe writes


def fsync_dir(path: Path) -> None:
    """Persist a directory entry change (rename/create). No-op on Windows."""
    if IS_WINDOWS:  # pragma: windows-only
        return
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


# The suffix of the temporary file of an :func:`atomic_write` made without the control lock. The store's recovery,
# which runs under the lock, removes every other ``.*.tmp`` in the directories it sweeps as left by a dead writer; it
# never removes one with this suffix, whose writer may still be about to rename it.
LOCK_FREE_TEMP_SUFFIX = ".lockfree.tmp"


def make_dirs(directory: Path) -> None:
    """Create ``directory`` and every missing directory above it, top-down, fsyncing the parent of each one created
    (:func:`fsync_dir`): a file later written into it, and a record that names that file, then never outlive the
    directory's own entry after a crash."""
    missing = []
    d = directory
    while not d.is_dir() and d.parent != d:
        missing.append(d)
        d = d.parent
    for d in reversed(missing):
        d.mkdir(exist_ok=True)
        fsync_dir(d.parent)


def write_temp(directory: Path, data: bytes, prefix: str, *, suffix: str = ".tmp") -> Path:
    """A new temporary file in ``directory`` holding ``data``, fsynced. ``mkstemp`` creates it ``0600`` whatever the
    umask, so every file AEW publishes through it is owner-only (the store's files too, ``store.STORE_FILE_MODE``)."""
    if not directory.is_dir():
        make_dirs(directory)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=prefix, suffix=suffix)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return Path(tmp)


SHARING_WAIT_S = 5.0  # how long a replace or a removal waits out a Windows sharing refusal before it raises
SHARING_PAUSE_S = 0.05  # the pause between two attempts within that wait


def replace_with_retry(src: Path, dst: Path) -> None:
    # Windows refuses to replace a file another process holds open (editors,
    # indexers, antivirus). Retry briefly instead of failing the transition.
    deadline = time.monotonic() + SHARING_WAIT_S
    while True:
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if not IS_WINDOWS or time.monotonic() > deadline:
                raise
            time.sleep(SHARING_PAUSE_S)


def unlink_with_retry(path: Path) -> None:
    """Remove ``path`` if present, waiting out a Windows sharing refusal as :func:`replace_with_retry` does: Python's
    ``open`` never grants ``FILE_SHARE_DELETE``, so any reader that has the file open (a lock-free reader in this or
    another process, an indexer, antivirus) makes a removal fail with WinError 32 for as long as it holds it. The last
    refusal is raised."""
    deadline = time.monotonic() + SHARING_WAIT_S
    while True:
        try:
            path.unlink(missing_ok=True)
            return
        except PermissionError:
            if not IS_WINDOWS or time.monotonic() > deadline:
                raise
            time.sleep(SHARING_PAUSE_S)


def atomic_write(path: Path, data: bytes | str, *, lock_free: bool = False) -> None:
    """Replace ``path`` so readers see either the old or the complete new content. A caller that does not hold the
    control lock and writes in the AEW root passes ``lock_free``: its temporary file then ends in
    :data:`LOCK_FREE_TEMP_SUFFIX`, which the store's recovery sweep leaves alone."""
    raw = data.encode("utf-8") if isinstance(data, str) else data
    tmp = write_temp(path.parent, raw, prefix=f".{path.name}.", suffix=LOCK_FREE_TEMP_SUFFIX if lock_free else ".tmp")
    try:
        replace_with_retry(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    fsync_dir(path.parent)


def create_exclusive(path: Path, data: bytes | str) -> None:
    """Atomically publish a new immutable file; fail if ``path`` already exists."""
    raw = data.encode("utf-8") if isinstance(data, str) else data
    tmp = write_temp(path.parent, raw, prefix=f".{path.name}.")
    try:
        if IS_WINDOWS:  # pragma: windows-only
            os.rename(tmp, path)  # never overwrites on Windows
        else:  # pragma: posix-only
            os.link(tmp, path)  # atomic "publish if absent"
            tmp.unlink()
    except FileExistsError:
        tmp.unlink(missing_ok=True)
        raise IntegrityError(f"refusing to overwrite immutable file {path}") from None
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    fsync_dir(path.parent)


# --------------------------------------------------------------------------- paths & globs


def to_posix(path: str | Path) -> str:
    return str(path).replace("\\", "/")


@lru_cache(maxsize=512)
def _glob_regex(pattern: str) -> re.Pattern[str]:
    out = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out) + r"\Z")


def glob_match(path: str, pattern: str) -> bool:
    """Match a repo-relative POSIX path against a glob supporting ``**``."""
    return _glob_regex(to_posix(pattern)).match(to_posix(path)) is not None


def glob_any(path: str, patterns: list[str]) -> bool:
    return any(glob_match(path, p) for p in patterns)
