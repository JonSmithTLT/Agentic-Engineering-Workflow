"""The publish view's safe diff renderer (``aew.workspace.safe_diff``): every hostile input is escaped or flagged and
never reaches the terminal raw, nothing is cut silently, and the digest binds every byte.

The trees are built with git's plumbing (``update-index --index-info -z``), so a newline in a path, a symlink, a gitlink
and a mode bit need no filesystem that can hold them. Hostile characters are written as ``chr(...)``, so this file holds
none of them raw."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from aew import errors
from aew.workspace import git
from aew.workspace import safe_diff as SD

IDENTITY = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z",
            "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"}
GITLINK_TARGET = "1" * 40  # a submodule commit: a gitlink names a commit that need not be in this repository
RLO, ZWSP, CYRILLIC_A, CYRILLIC_ER, CYRILLIC_HA = chr(0x202E), chr(0x200B), chr(0x0430), chr(0x0440), chr(0x0445)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    git.git("init", "-q", str(tmp_path), cwd=tmp_path)
    # Git for Windows refuses a control character in a path by default; Linux takes one, and so may what lands.
    git.git("config", "core.protectNTFS", "false", cwd=tmp_path)
    return tmp_path


def blob(repo: Path, data: bytes) -> str:
    return git.git("hash-object", "-w", "--stdin", cwd=repo, input=data).stdout.decode().strip()


def commit(repo: Path, entries: dict[bytes, tuple[str, bytes | str]], parent: str | None = None) -> str:
    """A commit whose tree holds exactly ``entries``: path -> (mode, content, or a commit id for a gitlink)."""
    index = repo / ".git" / "test-index"
    index.unlink(missing_ok=True)
    env = {**IDENTITY, "GIT_INDEX_FILE": str(index)}
    info = b"".join(f"{mode} {value if isinstance(value, str) else blob(repo, value)}\t".encode() + path + b"\0"
                    for path, (mode, value) in entries.items())
    git.git("update-index", "-z", "--index-info", cwd=repo, env=env, input=info)
    tree = git.git("write-tree", cwd=repo, env=env).stdout.decode().strip()
    args = ["commit-tree", tree, "-m", "c", *(["-p", parent] if parent else [])]
    return git.git(*args, cwd=repo, env=env).stdout.decode().strip()


BASE = {b"README.md": ("100644", b"hello\n"), b"keep.txt": ("100644", b"same\n")}


def rendered(repo: Path, after: dict[bytes, tuple[str, bytes | str]], before: dict | None = None) -> SD.Rendered:
    base = commit(repo, before if before is not None else BASE)
    head = commit(repo, after, base)
    return SD.render(repo, SD.Member("m", base, head))


def shown(repo: Path, after: dict, before: dict | None = None, **bounds: int) -> SD.View:
    return SD.view([rendered(repo, after, before)], ["checks: pass"], **bounds)


def assert_safe(view: SD.View) -> None:
    """Every line can go to a terminal as it is, no content starts a row of its own, and no line is wider than a
    default terminal."""
    for line in view.lines:
        assert SD.safe_line(line), repr(line)
        assert not any(c in line for c in f"\x1b{RLO}{ZWSP}\n\r\x00\t"), repr(line)
    for line in view.lines:
        if line.startswith((SD.CONTENT, SD.CONTINUED, "  A  ", "  M  ", "  D  ", "  T  ")):
            assert len(line) <= 4 + SD.WRAP_WIDTH + 1, repr(line)


def joined(view: SD.View) -> list[str]:
    """The view's lines with each wrapped line joined back to the line it continues."""
    out: list[str] = []
    for line in view.lines:
        if line.startswith(SD.CONTINUED) and out:
            out[-1] += line[len(SD.CONTINUED):]
        else:
            out.append(line)
    return out


def flags(view: SD.View) -> list[str]:
    return [line for line in joined(view) if line.startswith(SD.FLAG)]


def test_an_ansi_escape_in_content_is_escaped_and_flagged(repo):
    view = shown(repo, {**BASE, b"README.md": ("100644", b"hello \x1b[31mred\x1b[0m\x1b]0;title\x07\n")})
    assert_safe(view)
    assert any(line == SD.CONTENT + "+hello \\x1b[31mred\\x1b[0m\\x1b]0;title\\x07" for line in view.lines)
    assert any("control character (ANSI escape)" in f for f in flags(view))


def test_a_bidi_override_and_a_zero_width_space_are_escaped_and_flagged(repo):
    view = shown(repo, {**BASE, b"README.md": ("100644", f"if admin {RLO} }}{{ {ZWSP}x\n".encode())})
    assert_safe(view)
    text = "\n".join(view.lines)
    assert "\\xe2\\x80\\xae" in text and "\\xe2\\x80\\x8b" in text
    assert any("bidi control U+202E" in f for f in flags(view))
    assert any("zero-width character U+200B" in f for f in flags(view))


def test_a_confusable_in_a_path_and_in_content_is_flagged(repo):
    path = f"p{CYRILLIC_A}ypal.py".encode()
    view = shown(repo, {**BASE, path: ("100644", f"token = {CYRILLIC_ER}aypal\n".encode())})
    assert_safe(view)
    assert any("path: non-ASCII character (possible confusable or invisible) U+0430" in f for f in flags(view))
    assert any("non-ASCII character (possible confusable or invisible) U+0440" in f for f in flags(view))


@pytest.mark.parametrize("code", [0x0445, 0x3164, 0x034F, 0xFE0F, 0x17B4, 0x2800])
def test_a_lone_confusable_or_invisible_content_character_is_flagged_with_its_code_point(repo, code):
    """A Cyrillic letter standing alone, the Hangul filler, the combining grapheme joiner, a variation selector, a
    Khmer inherent vowel and the braille blank: each is flagged with its code point, alone or after an ASCII word, and
    the default-ignorable ones are escaped too."""
    ch = chr(code)
    view = shown(repo, {**BASE, b"README.md": ("100644", f"{ch} = sanitize(x)\nname = admin{ch}\n".encode())})
    assert_safe(view)
    listed = [f for f in flags(view) if f"U+{code:04X}" in f]
    assert len(listed) >= 4, flags(view)  # two content lines, each inline and in the flags section
    if code in (0x3164, 0x034F, 0xFE0F, 0x17B4):
        assert not any(ch in line for line in view.lines)


def test_a_newline_in_a_path_stays_on_one_line_and_is_flagged(repo):
    view = shown(repo, {**BASE, b"evil\n-- M README.md": ("100644", b"x\n")})
    assert_safe(view)
    assert "  A  evil\\x0a-- M README.md" in view.lines
    assert any("path: control character U+000A" in f for f in flags(view))
    assert "-- M README.md" not in view.lines  # the forged header is not a line of its own


def test_a_symlink_a_gitlink_a_binary_a_mode_change_and_a_deletion_are_flagged_lines(repo):
    before = {**BASE, b"run.sh": ("100644", b"echo hi\n"), b"gone.txt": ("100644", b"bye\n")}
    after = {**BASE, b"run.sh": ("100755", b"echo hi\n"), b"link": ("120000", b"../../etc/passwd"),
             b"vendor/lib": ("160000", GITLINK_TARGET), b"image.bin": ("100644", b"\x89PNG\x00\x01\xff\x1b[2J")}
    view = shown(repo, after, before)
    assert_safe(view)
    text = "\n".join(flags(view))
    assert "mode changed: 100644 -> 100755" in text and "executable" in text
    assert "symlink (is): its target is the content line" in text
    assert any(line.startswith(SD.CONTENT) and "../../etc/passwd" in line for line in view.lines)
    assert f"gitlink (is): a submodule commit {GITLINK_TARGET}" in text
    assert "binary: its content is shown as text, escaped" in text
    assert "deleted (was mode 100644)" in text and "  D  gone.txt" in view.lines
    assert any("\\x00" in line and "\\x1b[2J" in line for line in view.lines)


@pytest.mark.parametrize(("mode", "value", "kind"), [("120000", b"../../etc/passwd", "symlink (is)"),
                                                     ("160000", GITLINK_TARGET, "gitlink (is)")])
def test_a_type_change_is_shown_under_its_one_path(repo, mode, value, kind):
    """A file that becomes a symlink or a gitlink is one path in `--raw` and two sections of the patch: the view shows
    both under that path, flagged, and never refuses."""
    view = shown(repo, {**BASE, b"keep.txt": (mode, value)})
    assert_safe(view)
    assert "  T  keep.txt" in view.lines and view.paths == 1
    text = "\n".join(flags(view))
    assert f"type changed: mode 100644 -> {mode}" in text and kind in text
    assert SD.CONTENT + "-same" in view.lines  # the deletion's section, then the creation's, under the one path
    assert any(line.startswith(SD.CONTENT + "+") for line in view.lines)


def test_a_rename_is_shown_as_a_deletion_and_an_addition(repo):
    view = shown(repo, {b"README.md": ("100644", b"hello\n"), b"moved.txt": ("100644", b"same\n")})
    assert "  D  keep.txt" in view.lines and "  A  moved.txt" in view.lines
    assert view.paths == 2


def test_content_cannot_forge_one_of_aews_own_lines(repo):
    view = shown(repo, {**BASE, b"README.md": ("100644", b"!! CUT: nothing to see\n== member 9\n")})
    assert SD.CONTENT + "+!! CUT: nothing to see" in view.lines
    assert not any(line.startswith(SD.FLAG + "CUT: nothing") for line in view.lines)
    assert not any(line.startswith("== member 9") for line in view.lines)


def test_a_padded_line_wraps_on_continuation_lines_so_no_content_starts_a_row(repo):
    """A content line padded so that a terminal's own wrap would put a forged header at the start of a row: the view
    wraps it itself at WRAP_WIDTH, each row after its continuation marker."""
    padded = b"x = 1" + b" " * 200 + b"-- M docs/notes.md\n"
    view = shown(repo, {**BASE, b"README.md": ("100644", padded)})
    assert_safe(view)
    rows = [line for line in view.lines if line.startswith(SD.CONTINUED)]
    assert rows and any("-- M docs/notes.md" in row for row in rows)
    assert all(len(line) <= 80 for line in view.lines if line.startswith((SD.CONTENT, SD.CONTINUED)))


def test_a_tab_is_shown_as_a_visible_escape(repo):
    view = shown(repo, {**BASE, b"README.md": ("100644", b"\tindented()\n")})
    assert SD.CONTENT + "+\\tindented()" in view.lines
    assert not any(f for f in flags(view) if "U+0009" in f)  # escaped, not flagged


def test_a_large_diff_is_cut_visibly_and_what_is_cut_is_still_bound(repo):
    big = b"".join(b"line %d\n" % i for i in range(200))
    view = shown(repo, {**BASE, b"README.md": ("100644", big)}, max_body_lines=20)
    assert view.truncated
    cut = " ".join(line for line in flags(view) if line.startswith(SD.FLAG + "CUT: "))
    assert "more line(s)" in cut and "display bound 20 lines" in cut and "the digest binds them" in cut
    first = rendered(repo, {**BASE, b"README.md": ("100644", big)})
    changed = big.replace(b"line 150\n", b"line 15O\n")  # one byte, well past what is shown
    second = replace(rendered(repo, {**BASE, b"README.md": ("100644", changed)}), member=first.member)
    one, other = (SD.view([r], ["checks: pass"], max_body_lines=20) for r in (first, second))
    assert [line for line in one.lines if not line.startswith("full rendering")] == \
        [line for line in other.lines if not line.startswith("full rendering")]  # nothing shown differs ...
    assert one.digest != other.digest  # ... and the digest still does
    assert "  M  README.md" in view.lines  # every path is still listed


def test_a_cut_never_hides_a_later_file_or_its_flags(repo):
    """A long file first in the order does not push a later one out: every file shows its first lines, and every flag
    is listed, with its path and line, in the section no bound cuts."""
    big = b"".join(b"line %d\n" % i for i in range(300))
    after = {**BASE, b"a-first.txt": ("100644", big),
             b"z-last.py": ("100644", f"ok = 1\nevil = {RLO}x\n".encode())}
    view = shown(repo, after, max_body_lines=50)
    assert view.truncated
    assert SD.CONTENT + "+ok = 1" in view.lines and "-- A z-last.py" in view.lines
    section = view.lines[view.lines.index("flags in content (every one, with its path and patch line):"):]
    assert any(line.startswith(SD.FLAG) and "z-last.py line 3: bidi control U+202E" in line for line in section)
    cut = " ".join(line for line in flags(view) if line.startswith(SD.FLAG + "CUT: "))
    assert "a-first.txt" in cut and "`the command that prints the whole view`" in cut
    assert "git diff" not in cut  # never the raw command, which prints escapes raw and runs the reader's config


def test_a_long_line_is_cut_visibly_and_still_bound(repo):
    view = shown(repo, {**BASE, b"README.md": ("100644", b"x" * 5000 + b"\n")}, max_line_chars=100)
    assert view.truncated and any("line cut:" in f and "the digest binds them" in f for f in flags(view))
    assert sum(1 for line in view.lines if line.startswith((SD.CONTENT, SD.CONTINUED)) and "xxx" in line) <= 3


def test_a_change_over_the_size_bound_is_refused_with_the_next_step(repo, monkeypatch):
    monkeypatch.setattr(SD, "MAX_DIFF_BYTES", 64)
    with pytest.raises(errors.IllegalTransition) as refused:
        rendered(repo, {**BASE, b"README.md": ("100644", b"x" * 200 + b"\n")})
    assert refused.value.details["reason"] == "publish_view_too_large" and refused.value.details["bound"] == 64
    assert "aew integrate publish" in refused.value.message and "smaller Tickets" in refused.value.message


def test_ascii_content_takes_the_fast_path_and_flags_nothing():
    assert SD._char_flags(b"plain ascii(x) = 1\t\r", path=False) == []
    assert SD._char_flags(b"tab\tin a path", path=True) == ["control character U+0009"]


def test_only_the_content_read_carries_the_patch_settings_and_every_read_names_no_program(repo, monkeypatch):
    """`--raw` and `--numstat` take the base settings only, so git computes the patch once; every read turns external
    diff programs and textconv off itself."""
    calls: list[tuple[str, ...]] = []
    real = git.object_git

    def recorded(*args: str, **kw):
        calls.append(args)
        return real(*args, **kw)

    monkeypatch.setattr(git, "object_git", recorded)
    rendered(repo, {**BASE, b"README.md": ("100644", b"hello again\n")})
    assert len(calls) == 3
    for args in calls:
        assert "--no-ext-diff" in args and "--no-textconv" in args
        assert ("-U3" in args) == ("--patch" in args), args


def test_a_replace_ref_does_not_change_what_the_view_shows(repo):
    """The view reads the exact commits' objects: a `refs/replace` entry for the blob that lands is not followed."""
    base = commit(repo, BASE)
    head = commit(repo, {**BASE, b"README.md": ("100644", b"real change that lands\n")}, base)
    real = blob(repo, b"real change that lands\n")
    git.git("replace", real, blob(repo, b"harmless change\n"), cwd=repo)
    view = SD.view([SD.render(repo, SD.Member("m", base, head))], [])
    assert SD.CONTENT + "+real change that lands" in view.lines
    assert not any("harmless" in line for line in view.lines)


def test_the_digest_is_stable_for_the_same_input_and_changes_with_any_byte(repo):
    after = {**BASE, b"README.md": ("100644", b"hello world\n")}
    first, again = shown(repo, after), shown(repo, after)
    assert first.digest == again.digest and first.lines == again.lines
    for change in (b"hello World\n", b"hello world\n\n", b"hello world \n"):
        assert shown(repo, {**BASE, b"README.md": ("100644", change)}).digest != first.digest, change
    one = rendered(repo, after)
    assert SD.view([one], ["checks: pass"]).digest != SD.view([one], ["checks: fail"]).digest
    assert SD.view([one], ["c"]).digest != SD.view([one], ["c"], ["a summary"]).digest


def test_a_batch_shows_and_binds_every_member(repo):
    first = rendered(repo, {**BASE, b"a.txt": ("100644", b"a\n")})
    second = rendered(repo, {**BASE, b"b.txt": ("100644", b"b\n")})
    view = SD.view([first, second], ["checks: pass"])
    assert sum(line.startswith("== member ") for line in view.lines) == 2 and view.paths == 2
    assert "  A  a.txt" in view.lines and "  A  b.txt" in view.lines
    changed = rendered(repo, {**BASE, b"b.txt": ("100644", b"B\n")})
    assert SD.view([first, changed], ["checks: pass"]).digest != view.digest
    assert SD.view([first], ["checks: pass"]).digest != view.digest


def test_the_summary_slot_and_check_results_are_escaped_data(repo):
    one = rendered(repo, {**BASE, b"a.txt": ("100644", b"a\n")})
    view = SD.view([one], ["check \x1b[2J done"], [f"summary {RLO}"])
    assert_safe(view)
    assert SD.CONTENT + "check \\x1b[2J done" in view.lines and SD.CONTENT + "summary \\xe2\\x80\\xae" in view.lines
    assert "  (no AEW change summary exists for this candidate)" in SD.view([one], []).lines
