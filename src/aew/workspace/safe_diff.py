"""The safe rendering of what a commit changes against its base, and the publish view built from it.

The view is what the operator reads before confirming a publish, so everything in it is data and nothing in it can act
on the terminal that shows it:

* **What is compared.** ``git diff --text --no-renames`` between the base and the commit, with the comparison's
  settings named on the command line (algorithm, context, prefixes, no external diff, no textconv, no colour), so a
  repository's configuration cannot change what is shown. A rename is shown as the deletion of one path and the
  addition of another. Paths, modes and object ids are read from ``--raw -z``, never from the patch's headers.
* **Escaping.** Every path and every content line is escaped with :func:`aew.maps.canonical.render_bytes`: each control,
  format and line- or paragraph-separator character (ANSI escapes, other C0 and C1 controls, bidi controls, zero-width
  characters) and each invalid UTF-8 byte becomes ``\\xNN``, and a backslash becomes ``\\\\``. The escaping is
  injective, so two different inputs never render alike.
* **Flags.** A line that starts with :data:`FLAG` is AEW's, never content: every content line is shown after
  :data:`CONTENT`, and every path after its status letter. Flagged: an added, deleted or type-changed path; a mode
  change; an executable file; a symlink and its target; a gitlink (a submodule commit); a binary file (shown as text,
  escaped); a control, bidi, zero-width or other format character in content or in a path; an invalid UTF-8 byte; and
  a possible confusable: any non-ASCII character in a path, and in content any word that mixes ASCII letters with
  non-ASCII letters. The confusable rule is this module's own, stated here: it flags by script mixing and code point,
  and holds no table of look-alike characters.
* **Bounds.** The list of paths is never cut. Content is bounded by :data:`MAX_BODY_LINES` and :data:`MAX_LINE_CHARS`;
  anything past a bound is replaced by a flagged line that says how much is not shown and how to read it, and the
  view's digest binds the full, unbounded rendering as well as what is shown, so a change to a byte that is not shown
  still changes the digest.
* **Digest.** The SHA-256 of the view's canonical JSON: its schema, the lines shown, and the SHA-256 of each member's
  full rendering. It is stable for the same input and changes with any byte of it.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from aew.errors import GitError
from aew.maps.canonical import GITLINK_MODE, SYMLINK_MODE, render_bytes
from aew.workspace import git

SCHEMA = "aew/publish-view/v1"
FLAG = "!! "  # AEW's own lines: no content line or path line starts with it
CONTENT = "  | "  # every content line of the diff is shown after this
# A display bound, chosen so a reader at a terminal can scroll the whole view: the policy of this module, not a protocol
# or storage limit. What it leaves out is named in the view and still bound into the digest.
MAX_BODY_LINES = 4000
# A display bound on one content line (a minified file can be one line of megabytes), of the same type and source.
MAX_LINE_CHARS = 2000
# The comparison's settings, named so the repository's configuration cannot change what is shown.
DIFF_ARGS = ("--no-renames", "--no-color", "--no-relative", "--full-index", "--ignore-submodules=none",
             "--submodule=short", "--diff-algorithm=myers", "--indent-heuristic", "--inter-hunk-context=0", "-U3")
EXECUTABLE_MODE = "100755"
_BIDI = frozenset({0x061C, 0x200E, 0x200F, *range(0x202A, 0x202F), *range(0x2066, 0x206A)})
_ZERO_WIDTH = frozenset({0x180E, 0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF})


@dataclass(frozen=True)
class Member:
    """One commit that lands, against its base: the candidate of a publish, or one member of a batch."""

    label: str
    base: str
    commit: str


@dataclass(frozen=True)
class Rendered:
    """One member's full rendering: the lines of its paths, and of its content (unbounded), and its flag count."""

    member: Member
    paths: tuple[str, ...]
    body: tuple[str, ...]
    flags: int

    @property
    def sha256(self) -> str:
        return _sha256("\n".join((*self.paths, *self.body)).encode("utf-8"))


@dataclass(frozen=True)
class View:
    """The publish view as shown: its lines, its digest, and what it holds."""

    lines: tuple[str, ...]
    digest: str
    paths: int
    flags: int
    truncated: bool


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def escape(raw: bytes) -> str:
    """Repository bytes as one safe line (the module's escaping)."""
    return render_bytes(raw)[0]


def _char_flags(raw: bytes, *, path: bool) -> list[str]:
    """What in ``raw`` is flagged: the kinds of escaped character it holds, an invalid byte, and a possible
    confusable."""
    text = raw.decode("utf-8", "surrogateescape")
    found: dict[str, list[int]] = {}
    for ch in text:
        code = ord(ch)
        if 0xDC80 <= code <= 0xDCFF:
            kind = "invalid UTF-8 byte"
        elif code in _BIDI:
            kind = "bidi control"
        elif code in _ZERO_WIDTH:
            kind = "zero-width character"
        elif code in (0x09, 0x0D) and not path:
            continue  # a tab or a carriage return in content is escaped, and common enough not to flag
        elif code < 0x20 or 0x7F <= code <= 0x9F:
            kind = "control character" + (" (ANSI escape)" if code == 0x1B else "")
        elif render_bytes(ch.encode("utf-8", "surrogateescape"))[0] != ch and ch != "\\":
            kind = "format character"
        elif path and code > 0x7F:
            kind = "non-ASCII character (possible confusable)"
        else:
            continue
        found.setdefault(kind, []).append(code)
    if not path and any(_mixed(word) for word in text.split()):
        found.setdefault("mixed-script word (possible confusable)", [])
    return [f"{kind}" + (" " + " ".join(f"U+{c:04X}" if c < 0xDC80 or c > 0xDCFF else f"byte 0x{c - 0xDC00:02X}"
                                         for c in sorted(set(codes))[:8]) if codes else "")
            for kind, codes in sorted(found.items())]


def _mixed(word: str) -> bool:
    letters = [c for c in word if c.isalpha()]
    return any(c.isascii() for c in letters) and any(not c.isascii() for c in letters)


def _raw(repo_root: Path, base: str, commit: str) -> list[tuple[str, str, str, str, str, bytes]]:
    """``(old mode, new mode, old oid, new oid, status, path)`` for each changed path, read from ``--raw -z``."""
    out = git.git("diff", "--raw", "-z", "--no-abbrev", *DIFF_ARGS, base, commit, "--", cwd=repo_root).stdout
    fields = out.split(b"\0")
    entries = []
    i = 0
    while i + 1 < len(fields) and fields[i]:
        meta = fields[i].decode("ascii").lstrip(":").split(" ")
        if len(meta) != 5:
            raise GitError("git diff --raw gave a record this renderer cannot read", record=fields[i].decode(
                "ascii", "replace"))
        entries.append((meta[0], meta[1], meta[2], meta[3], meta[4][:1], fields[i + 1]))
        i += 2
    return entries


def _binary(repo_root: Path, base: str, commit: str) -> set[bytes]:
    """The paths git counts as binary (``--numstat`` gives ``-`` for their line counts)."""
    out = git.git("diff", "--numstat", "-z", *DIFF_ARGS, base, commit, "--", cwd=repo_root).stdout
    found = set()
    for record in out.split(b"\0"):
        added, _, rest = record.partition(b"\t")
        deleted, _, path = rest.partition(b"\t")
        if added == b"-" and deleted == b"-":
            found.add(path)
    return found


def _bodies(repo_root: Path, base: str, commit: str, count: int) -> list[list[bytes]]:
    """Each changed path's content lines (from its first hunk on), in the order ``--raw`` lists the paths. A patch line
    that starts a file is ``diff --git``: no content line can, since git prefixes each with a space, ``+``, ``-`` or
    ``\\``."""
    out = git.git("diff", "--text", "--patch", "--src-prefix=a/", "--dst-prefix=b/", *DIFF_ARGS, base, commit, "--",
                  cwd=repo_root).stdout
    files: list[list[bytes]] = []
    in_body = False
    for line in out.split(b"\n"):
        if line.startswith(b"diff --git "):
            files.append([])
            in_body = False
        elif files and (in_body or line.startswith(b"@@")):
            in_body = True
            files[-1].append(line)
    if files and files[-1] and files[-1][-1] == b"":
        files[-1].pop()  # the patch's final newline
    if len(files) != count:
        raise GitError("git diff's patch and its path list disagree; the view is not shown", paths=count,
                       patches=len(files))
    return files


def render(repo_root: Path, member: Member) -> Rendered:
    """``member``'s commit against its base, rendered safely and in full (the module's rules)."""
    entries = _raw(repo_root, member.base, member.commit)
    binary = _binary(repo_root, member.base, member.commit)
    bodies = _bodies(repo_root, member.base, member.commit, len(entries))
    paths: list[str] = []
    body: list[str] = []
    flags = 0
    for (old_mode, new_mode, _old_oid, new_oid, status, raw_path), lines in zip(entries, bodies, strict=True):
        shown = escape(raw_path)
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
        paths.append(f"  {status}  {shown}")
        paths.extend(f"{FLAG}  ^ {note}" for note in notes)
        flags += len(notes)
        body.append(f"-- {status} {shown}")
        for raw in lines:
            body.append(CONTENT + escape(raw))
            found = _char_flags(raw, path=False)
            body.extend(f"{FLAG}  ^ {note}" for note in found)
            flags += len(found)
    return Rendered(member, tuple(paths), tuple(body), flags)


def view(rendered: list[Rendered], checks: list[str], summary: list[str] | None = None, *,
         max_body_lines: int = MAX_BODY_LINES, max_line_chars: int = MAX_LINE_CHARS) -> View:
    """The publish view of ``rendered`` (one member, or each member of a batch): every path, the check results
    (``checks``, escaped), the slot for AEW's change summary (``summary``, escaped; none yet for a publish), and each
    member's content within the bounds. Pure."""
    total_paths = sum(sum(1 for p in r.paths if not p.startswith(FLAG)) for r in rendered)
    flags = sum(r.flags for r in rendered)
    lines = [f"publish view ({SCHEMA}): {len(rendered)} member(s), {total_paths} path(s), {flags} flag(s)",
             "summary:"]
    lines += [CONTENT + escape(s.encode("utf-8")) for s in summary] if summary else \
        ["  (no AEW change summary exists for this candidate)"]
    lines.append("checks:")
    lines += [CONTENT + escape(c.encode("utf-8")) for c in checks] or ["  (no check results recorded)"]
    budget = max_body_lines
    truncated = False
    for n, r in enumerate(rendered, 1):
        m = r.member
        lines.append(f"== member {n} of {len(rendered)}: {escape(m.label.encode('utf-8'))}: {m.commit} over base "
                     f"{m.base}")
        lines.append("paths:")
        lines += list(r.paths) or ["  (no path changes)"]
        lines.append("diff:")
        shown = 0
        for line in r.body:
            if shown >= budget:
                break
            if len(line) > max_line_chars:
                lines += [line[:max_line_chars], f"{FLAG}  ^ line cut: {len(line) - max_line_chars} more characters "
                                                 f"not shown (the digest binds them)"]
                truncated = True
            else:
                lines.append(line)
            shown += 1
        budget -= shown
        if shown < len(r.body):
            rest = r.body[shown:]
            lines.append(f"{FLAG}TRUNCATED: {len(rest)} more line(s) ({sum(len(x) + 1 for x in rest)} characters) of "
                         f"this member are not shown (display bound {max_body_lines} lines); the digest binds them; "
                         f"read them with `git diff --text --no-renames {m.base} {m.commit}`")
            truncated = True
    lines.append(f"full rendering SHA-256: {' '.join(r.sha256 for r in rendered) or 'none'}")
    body = json.dumps({"schema": SCHEMA, "lines": lines, "full": [r.sha256 for r in rendered]},
                      ensure_ascii=True, separators=(",", ":"), sort_keys=True)
    return View(tuple(lines), _sha256(body.encode("ascii")), total_paths, flags, truncated)


def safe_line(line: str) -> bool:
    """Whether ``line`` can go to a terminal as it is: it holds no character this module would escape."""
    return "\n" not in line and all(escape(ch.encode("utf-8", "surrogateescape")) == ch or ch == "\\" for ch in line)
