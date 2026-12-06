"""The safe rendering of what a commit changes against its base, and the publish view built from it.

The view is what the operator reads before confirming a publish, so everything in it is data and nothing in it can act
on the terminal that shows it:

* **What is compared.** Three reads of the exact commits, through :func:`aew.workspace.git.object_git` (replace refs
  off, no lazy fetch, a timeout), each naming its settings so a repository's configuration cannot change what is shown:
  ``--raw -z`` gives the paths, modes and object ids, ``--numstat -z`` which paths are binary (both with
  :data:`BASE_ARGS` only), and ``--text --patch`` the content (with :data:`PATCH_ARGS` as well). Renames are not
  detected: a rename is the deletion of one path and the addition of another. A type change (a file becoming a symlink
  or a gitlink) is one path in ``--raw`` and two sections of the patch, which this module shows under that one path.
* **Escaping** (:func:`escape`). Each control, format and line- or paragraph-separator character (ANSI escapes, other
  C0 and C1 controls, bidi controls, zero-width characters), each Default_Ignorable_Code_Point
  (:data:`IGNORABLE_RANGES`: fillers, variation selectors, U+034F) and each invalid UTF-8 byte becomes ``\\xNN`` per
  byte; a tab becomes ``\\t`` and a backslash ``\\\\``. The escaping is injective, so two different inputs never
  render alike.
* **Lines.** A line that starts with :data:`FLAG` is AEW's, never content. Every content line follows :data:`CONTENT`,
  every path its status letter, and a line longer than :data:`WRAP_WIDTH` characters continues on lines that start with
  :data:`CONTINUED`, so on a terminal at least 80 columns wide no content can start a row.
* **Flags.** An added, deleted or type-changed path; a mode change; an executable file; a symlink and its target; a
  gitlink (a submodule commit); a binary file (shown as text, escaped); and in a path or a content line, a control,
  bidi, zero-width, default-ignorable or other format character, an invalid UTF-8 byte, and any other non-ASCII
  character (a possible confusable or invisible one), with up to :data:`MAX_LISTED` of its code points. Every flag is
  also listed, with its path and patch line, in the view's flags section, which no bound cuts.
* **Bounds.** Paths and flags are never cut. Content is bounded by :data:`MAX_BODY_LINES` and :data:`MAX_LINE_CHARS`,
  spent per file so that every file shows at least its first :data:`FILE_FLOOR` lines whatever the order; what a bound
  leaves out is named on a flagged line with the command that prints the whole view, and the view's digest binds the
  full, unbounded rendering as well as what is shown. A change larger than :data:`MAX_DIFF_BYTES` is refused, with the
  next step.
* **Digest.** The SHA-256 of the view's canonical JSON: its schema, the lines shown, and the SHA-256 of each member's
  full rendering. It is stable for the same input and changes with any byte of it.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from aew.errors import GitError, IllegalTransition
from aew.maps.canonical import ESCAPED_RANGES, GITLINK_MODE, SYMLINK_MODE
from aew.workspace import git

SCHEMA = "aew/publish-view/v2"
FLAG = "!! "  # AEW's own lines: no content line or path line starts with it
CONTENT = "  | "  # every content line of the diff is shown after this
CONTINUED = "  : "  # the rest of a line longer than WRAP_WIDTH
# Characters of data on one line before it continues: with its four-character prefix a line is at most 80 columns, the
# width a terminal opens at by default, so a terminal never wraps one and content never starts a row of its own.
WRAP_WIDTH = 76
# Display bounds, chosen so a reader at a terminal can scroll the whole view: this module's policy, not a protocol or
# storage limit. What they leave out is named in the view and still bound into the digest.
MAX_BODY_LINES = 4000  # content lines of the patch over the whole view
FILE_FLOOR = 20  # content lines every file shows, whatever its place in the order, before the rest is spent in order
MAX_LINE_CHARS = 2000  # characters of one content line (a minified file can be one line of megabytes)
MAX_LISTED = 8  # code points a flag lists, then how many more
# A work bound: the bytes of the patch the view reads and renders, three times per publish and once inside its
# transaction. Chosen as this module's policy: a change larger than this is not one an operator reads at a terminal.
MAX_DIFF_BYTES = 16 * 1024 * 1024
# The reads of paths and of binary paths: no renames, no relative paths, every gitlink, no program but git's own.
BASE_ARGS = ("--no-renames", "--no-relative", "--ignore-submodules=none", "--no-ext-diff", "--no-textconv")
# The content read adds the patch's own settings.
PATCH_ARGS = ("--text", "--no-color", "--full-index", "--submodule=short", "--diff-algorithm=myers",
              "--indent-heuristic", "--inter-hunk-context=0", "-U3", "--src-prefix=a/", "--dst-prefix=b/")
EXECUTABLE_MODE = "100755"
# Default_Ignorable_Code_Point, frozen from Unicode 15.1.0 (DerivedCoreProperties.txt) for the reason
# ``maps.canonical`` freezes its ranges: the rendering is part of the digest and must not depend on the interpreter.
IGNORABLE_RANGES = (
    (0x00AD, 0x00AD), (0x034F, 0x034F), (0x061C, 0x061C), (0x115F, 0x1160), (0x17B4, 0x17B5), (0x180B, 0x180F),
    (0x200B, 0x200F), (0x202A, 0x202E), (0x2060, 0x206F), (0x3164, 0x3164), (0xFE00, 0xFE0F), (0xFEFF, 0xFEFF),
    (0xFFA0, 0xFFA0), (0xFFF0, 0xFFF8), (0x1BCA0, 0x1BCA3), (0x1D173, 0x1D17A), (0xE0000, 0xE0FFF),
)
_ESCAPED = frozenset(c for lo, hi in (*ESCAPED_RANGES, *IGNORABLE_RANGES) for c in range(lo, hi + 1))
_IGNORABLE = frozenset(c for lo, hi in IGNORABLE_RANGES for c in range(lo, hi + 1))
_BIDI = frozenset({0x061C, 0x200E, 0x200F, *range(0x202A, 0x202F), *range(0x2066, 0x206A)})
_ZERO_WIDTH = frozenset({0x180E, 0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF})
_ASCII_CONTROL = re.compile(rb"[\x00-\x08\x0a-\x0c\x0e-\x1f\x7f]")  # tab and carriage return are escaped, not flagged
_ASCII_CONTROL_IN_PATH = re.compile(rb"[\x00-\x1f\x7f]")
_ESCAPE_TOKEN = re.compile(r"\\(x[0-9a-f]{2}|u[0-9a-f]{4}|t|\\)")  # one escape of this module's, never split


@dataclass(frozen=True)
class Member:
    """One commit that lands, against its base: the candidate of a publish, or one member of a batch."""

    label: str
    base: str
    commit: str


@dataclass(frozen=True)
class File:
    """One changed path: its status, its escaped name, its notes (flags on the path), and its content lines, each
    escaped with its own flags."""

    status: str
    path: str
    notes: tuple[str, ...]
    lines: tuple[tuple[str, tuple[str, ...]], ...]


@dataclass(frozen=True)
class Rendered:
    """One member's full rendering, unbounded."""

    member: Member
    files: tuple[File, ...]

    @property
    def flags(self) -> int:
        return sum(len(f.notes) + sum(len(flags) for _, flags in f.lines) for f in self.files)

    @property
    def sha256(self) -> str:
        data = [[f.status, f.path, list(f.notes), [[text, list(flags)] for text, flags in f.lines]]
                for f in self.files]
        return _sha256(json.dumps(data, ensure_ascii=True, separators=(",", ":")).encode("ascii"))


@dataclass(frozen=True)
class View:
    """The publish view as shown: its lines, its digest, and its totals."""

    lines: tuple[str, ...]
    digest: str
    paths: int
    flags: int
    truncated: bool

    def totals(self) -> str:
        return (f"{self.paths} path(s), {self.flags} flag(s), "
                + ("cut by its display bounds" if self.truncated else "nothing cut"))


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _escape_char(ch: str) -> str:
    code = ord(ch)
    if ch == "\\":
        return "\\\\"
    if ch == "\t":
        return "\\t"
    if 0xDC80 <= code <= 0xDCFF:  # an invalid byte, carried by surrogateescape
        return f"\\x{code - 0xDC00:02x}"
    if code in _ESCAPED:
        return "".join(f"\\x{b:02x}" for b in ch.encode("utf-8"))
    if 0xD800 <= code <= 0xDFFF:
        return f"\\u{code:04x}"
    return ch


def _tokens(raw: bytes) -> list[str]:
    return [_escape_char(ch) for ch in raw.decode("utf-8", "surrogateescape")]


def escape(raw: bytes) -> str:
    """Repository bytes as one safe line (the module's escaping)."""
    return "".join(_tokens(raw))


def _wrapped(prefix: str, raw: bytes | str) -> list[str]:
    """``raw`` escaped after ``prefix``, in lines of at most :data:`WRAP_WIDTH` characters of data, the rest after
    :data:`CONTINUED`; an escape is never split."""
    tokens = _tokens(raw.encode("utf-8", "surrogateescape") if isinstance(raw, str) else raw)
    rows, row = [], ""
    for token in tokens:
        if row and len(row) + len(token) > WRAP_WIDTH:
            rows.append(row)
            row = ""
        row += token
    rows.append(row)
    return [prefix + rows[0], *(CONTINUED + r for r in rows[1:])]


def _listed(codes: list[int]) -> str:
    unique = sorted(set(codes))
    shown = " ".join(f"byte 0x{c - 0xDC00:02X}" if 0xDC80 <= c <= 0xDCFF else f"U+{c:04X}"
                     for c in unique[:MAX_LISTED])
    return shown + (f" and {len(unique) - MAX_LISTED} more" if len(unique) > MAX_LISTED else "")


def _char_flags(raw: bytes, *, path: bool) -> list[str]:
    """What in ``raw`` is flagged: each kind of character the module flags, with its code points."""
    if raw.isascii() and not (_ASCII_CONTROL_IN_PATH if path else _ASCII_CONTROL).search(raw):
        return []
    found: dict[str, list[int]] = {}
    for ch in raw.decode("utf-8", "surrogateescape"):
        code = ord(ch)
        if code < 0x80 and (code >= 0x20 and code != 0x7F or (not path and code in (0x09, 0x0D))):
            continue
        if 0xDC80 <= code <= 0xDCFF:
            kind = "invalid UTF-8 byte"
        elif code in _BIDI:
            kind = "bidi control"
        elif code in _ZERO_WIDTH:
            kind = "zero-width character"
        elif code < 0x20 or 0x7F <= code <= 0x9F:
            kind = "control character" + (" (ANSI escape)" if code == 0x1B else "")
        elif code in _IGNORABLE:
            kind = "default-ignorable character"
        elif code in _ESCAPED:
            kind = "format character"
        else:
            kind = "non-ASCII character (possible confusable or invisible)"
        found.setdefault(kind, []).append(code)
    return [f"{kind} {_listed(codes)}" for kind, codes in sorted(found.items())]


def _diff(repo_root: Path, member: Member, *args: str) -> bytes:
    out = git.object_git("diff", *args, member.base, member.commit, "--", cwd=repo_root).stdout
    if len(out) > MAX_DIFF_BYTES:
        raise IllegalTransition(
            f"the change from {member.base[:12]} to {member.commit[:12]} is over the publish view's size bound "
            f"({MAX_DIFF_BYTES} bytes of diff, this module's policy for what an operator reads at a terminal), so it "
            "is not shown for a confirmation: the operator publishes it themselves at their own terminal (`aew "
            "integrate publish <T>`, which needs no confirmation), or the work is split into smaller Tickets",
            reason="publish_view_too_large", bound=MAX_DIFF_BYTES, size=len(out))
    return out


def _raw(repo_root: Path, member: Member) -> list[tuple[str, str, str, str, str, bytes]]:
    """``(old mode, new mode, old oid, new oid, status, path)`` for each changed path, read from ``--raw -z``."""
    fields = _diff(repo_root, member, "--raw", "-z", "--no-abbrev", *BASE_ARGS).split(b"\0")
    entries = []
    i = 0
    while i + 1 < len(fields) and fields[i]:
        meta = fields[i].decode("ascii").lstrip(":").split(" ")
        if len(meta) != 5:
            raise GitError("git diff --raw gave a record the publish view cannot read",
                           record=fields[i].decode("ascii", "replace"))
        entries.append((meta[0], meta[1], meta[2], meta[3], meta[4][:1], fields[i + 1]))
        i += 2
    return entries


def _binary(repo_root: Path, member: Member) -> set[bytes]:
    """The paths git counts as binary (``--numstat`` gives ``-`` for their line counts)."""
    found = set()
    for record in _diff(repo_root, member, "--numstat", "-z", *BASE_ARGS).split(b"\0"):
        added, _, rest = record.partition(b"\t")
        deleted, _, path = rest.partition(b"\t")
        if added == b"-" and deleted == b"-":
            found.add(path)
    return found


def _bodies(repo_root: Path, member: Member, statuses: list[str]) -> list[list[bytes]]:
    """Each changed path's content lines (from its first hunk on), in the order ``--raw`` lists the paths. A patch line
    that starts a section is ``diff --git``: no content line can, since git prefixes each with a space, ``+``, ``-`` or
    ``\\``. A type change has two sections, its deletion and its creation, which go to its one path."""
    out = _diff(repo_root, member, "--patch", *BASE_ARGS, *PATCH_ARGS)
    sections: list[list[bytes]] = []
    in_body = False
    for line in out.split(b"\n"):
        if line.startswith(b"diff --git "):
            sections.append([])
            in_body = False
        elif sections and (in_body or line.startswith(b"@@")):
            in_body = True
            sections[-1].append(line)
    if sections and sections[-1] and sections[-1][-1] == b"":
        sections[-1].pop()  # the patch's final newline
    wanted = sum(2 if status == "T" else 1 for status in statuses)
    if len(sections) != wanted:
        raise GitError("git diff's patch and its path list disagree, so the publish view is not shown: report this "
                       "with the two commits, and publish at your own terminal meanwhile", paths=len(statuses),
                       sections=len(sections), wanted=wanted)
    bodies, at = [], 0
    for status in statuses:
        take = 2 if status == "T" else 1
        bodies.append([line for section in sections[at:at + take] for line in section])
        at += take
    return bodies


def render(repo_root: Path, member: Member) -> Rendered:
    """``member``'s commit against its base, rendered safely and in full (the module's rules)."""
    entries = _raw(repo_root, member)
    binary = _binary(repo_root, member)
    bodies = _bodies(repo_root, member, [entry[4] for entry in entries])
    files = []
    for (old_mode, new_mode, _old_oid, new_oid, status, raw_path), lines in zip(entries, bodies, strict=True):
        notes = [f"path: {note}" for note in _char_flags(raw_path, path=True)]
        if status == "A":
            notes.append(f"added (mode {new_mode})")
        elif status == "D":
            notes.append(f"deleted (was mode {old_mode})")
        elif status == "T":
            notes.append(f"type changed: mode {old_mode} -> {new_mode}")
        elif old_mode != new_mode:
            notes.append(f"mode changed: {old_mode} -> {new_mode}")
        if new_mode == EXECUTABLE_MODE and old_mode != EXECUTABLE_MODE:
            notes.append("executable")
        for mode, when in ((old_mode, "was"), (new_mode, "is")):
            if mode == SYMLINK_MODE:
                notes.append(f"symlink ({when}): its target is the content line")
            if mode == GITLINK_MODE:
                notes.append(f"gitlink ({when}): a submodule commit" + (f" {new_oid}" if when == "is" else ""))
        if raw_path in binary:
            notes.append("binary: its content is shown as text, escaped")
        files.append(File(status, escape(raw_path), tuple(notes),
                          tuple((escape(raw), tuple(_char_flags(raw, path=False))) for raw in lines)))
    return Rendered(member, tuple(files))


def _shares(files: tuple[File, ...], budget: int | None) -> list[int]:
    """How many content lines each file shows: every file its first :data:`FILE_FLOOR`, then the rest of ``budget``
    in order (``None``: every line)."""
    if budget is None:
        return [len(f.lines) for f in files]
    shares = [min(len(f.lines), FILE_FLOOR) for f in files]
    left = max(0, budget - sum(shares))
    for i, f in enumerate(files):
        more = min(len(f.lines) - shares[i], left)
        shares[i] += more
        left -= more
    return shares


def view(rendered: list[Rendered], checks: list[str], summary: list[str] | None = None, *,
         full_command: str = "the command that prints the whole view", max_body_lines: int | None = MAX_BODY_LINES,
         max_line_chars: int | None = MAX_LINE_CHARS) -> View:
    """The publish view of ``rendered`` (one member, or each member of a batch): every path and every flag, the check
    results (``checks``, escaped), the slot for AEW's change summary (``summary``, escaped; none yet for a publish),
    and each member's content within the bounds (``None``: unbounded), a cut naming ``full_command``. Pure."""
    total_paths = sum(len(r.files) for r in rendered)
    flags = sum(r.flags for r in rendered)
    lines = [f"publish view ({SCHEMA}): {len(rendered)} member(s), {total_paths} path(s), {flags} flag(s)", "summary:"]
    if summary:
        for s in summary:
            lines += _wrapped(CONTENT, s)
    else:
        lines.append("  (no AEW change summary exists for this candidate)")
    lines.append("checks:")
    for c in checks:
        lines += _wrapped(CONTENT, c)
    if not checks:
        lines.append("  (no check results recorded)")
    budget = max_body_lines
    truncated = False
    for n, r in enumerate(rendered, 1):
        m = r.member
        lines += _wrapped(f"== member {n} of {len(rendered)}: ", m.label)
        lines += [f"   commit {m.commit}", f"   over base {m.base}", "paths:"]
        for f in r.files:
            lines += _rows(f"  {f.status}  ", f.path)
            lines += [row for note in f.notes for row in _rows(f"{FLAG}  ^ ", note)]
        if not r.files:
            lines.append("  (no path changes)")
        lines.append("flags in content (every one, with its path and patch line):")
        listed = [(f, i, flag) for f in r.files for i, (_, fl) in enumerate(f.lines, 1) for flag in fl]
        for f, i, flag in listed:
            lines += _rows(f"{FLAG}  ", f"{f.path} line {i}: {flag}")
        if not listed:
            lines.append("  (none)")
        lines.append("diff:")
        shares = _shares(r.files, budget)
        if budget is not None:
            budget = max(0, budget - sum(shares))
        for f, share in zip(r.files, shares, strict=True):
            lines += _rows(f"-- {f.status} ", f.path)
            for text, fl in f.lines[:share]:
                if max_line_chars is not None and len(text) > max_line_chars:
                    lines += _rows(CONTENT, text[:max_line_chars])
                    lines.append(f"{FLAG}  ^ line cut: {len(text) - max_line_chars} more characters not shown (the "
                                 "digest binds them)")
                    truncated = True
                else:
                    lines += _rows(CONTENT, text)
                lines += [f"{FLAG}  ^ {flag}" for flag in fl]
            if share < len(f.lines):
                rest = f.lines[share:]
                lines += _rows(f"{FLAG}CUT: ", f"{len(rest)} more line(s) ({sum(len(t) + 1 for t, _ in rest)} "
                                               f"characters) of {f.path} are not shown (display bound "
                                               f"{max_body_lines} lines, {FILE_FLOOR} per file at least); their flags "
                                               f"are listed above and the digest binds them; read them with "
                                               f"`{full_command}`")
                truncated = True
    lines.append(f"full rendering SHA-256: {' '.join(r.sha256 for r in rendered) or 'none'}")
    body = json.dumps({"schema": SCHEMA, "lines": lines, "full": [r.sha256 for r in rendered]},
                      ensure_ascii=True, separators=(",", ":"), sort_keys=True)
    return View(tuple(lines), _sha256(body.encode("ascii")), total_paths, flags, truncated)


def _rows(prefix: str, text: str) -> list[str]:
    """Already-escaped ``text`` after ``prefix``, in lines of at most :data:`WRAP_WIDTH` characters of data, the rest
    after :data:`CONTINUED`; an escape is never split."""
    rows, row, i = [], "", 0
    while i < len(text):
        piece = text[i]
        if piece == "\\" and i + 1 < len(text):
            m = _ESCAPE_TOKEN.match(text, i)
            piece = m.group(0) if m else piece
        if row and len(row) + len(piece) > WRAP_WIDTH:
            rows.append(row)
            row = ""
        row += piece
        i += len(piece)
    rows.append(row)
    return [prefix + rows[0], *(CONTINUED + r for r in rows[1:])]


def safe_line(line: str) -> bool:
    """Whether ``line`` can go to a terminal as it is: it holds no character this module would escape."""
    return all(_escape_char(ch) == ch or ch == "\\" for ch in line)
