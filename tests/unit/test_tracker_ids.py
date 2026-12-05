"""Tracker ids in the docstrings and comments of ``src/`` (``tools/ci/tracker_ids.py``): held to a per-file allowance
that only shrinks.

The committed allowance is the gate the fast lane runs. Each kind the regex reads has its planted case, each id it
must leave alone (a lint directive, a standard, an adopted document's stable id) is pinned, and the ratchet is ablated:
a rise fails, a fall without lowering the allowance fails, and an allowance raised by hand fails against the base.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("tracker_ids_under_test", ROOT / "tools" / "ci" / "tracker_ids.py")
assert _spec is not None and _spec.loader is not None
T = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(T)
PUBLISHED = T.published_positions(ROOT)
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def test_every_file_of_src_is_at_its_allowance():
    """The gate. A rise: say what the code does instead. A fall: lower the allowance in the same change
    (``python tools/ci/tracker_ids.py write``)."""
    problems = T.differences(T.counts(ROOT), T.load(ROOT))
    assert problems == [], "\n".join(problems)


@pytest.mark.parametrize(("text", "want"), [
    ("register E400", ["E400"]), ("row F15.9 says", ["F15.9"]), ("(M4-E E3c)", ["M4-E", "E3c"]),
    ("STG-04, SYS-12 and HOLD-09", ["STG-04", "SYS-12", "HOLD-09"]), ("the M3 dogfood", ["M3"]),
    ("F9-A MS2", ["F9-A", "MS2"]),
    ("review of #384", ["#384"]), ("#296 F1 to F4", ["#296 F1 to F4"]), ("the review, m1", ["review, m1"]),
    ("review F3", ["review F3"]), ("A-35 says", ["A-35"]), ("E12/F3", ["E12", "F3"])])
def test_each_kind_of_tracker_id_is_counted(text, want):
    assert T.tracker_ids(text, PUBLISHED) == want


@pytest.mark.parametrize("text", [
    "noqa: E501", "noqa: F401  (re-exported)", "noqa: BLE001, S603", "type: ignore[attr-defined]", "ruff: noqa: E402",
    "ADR-0011", "ADR-0006 as amended", "A-25 D-01 0.3.4", "CS-07", "CAPR-01", "CB-03", "INV-02", "O-01", "D-CS1-12",
    "G3", "SHA-256", "UTF-8", "ISO-8601", "IPv4", "FTS5", "0xE5", "1e5", "&#123;", "item #", "a.E12", "PRE12",
    "E12x9", "M4A1", "C1 and R2", "an ordinary sentence."])
def test_what_is_no_tracker_id_is_left_alone(text):
    assert T.tracker_ids(text, PUBLISHED) == [], text


def test_a_published_contract_position_is_a_document_id_and_an_unpublished_one_is_not():
    assert "A-25" in PUBLISHED and "A-35" not in PUBLISHED
    assert T.tracker_ids("A-25 and A-35", PUBLISHED) == ["A-35"]


def test_docstrings_and_comments_are_read_and_code_strings_are_not():
    source = '"""Module E1."""\nX = "E2"  # E3\nclass C:\n    """E4."""\n    def f(self):\n        """E5."""\n'
    assert sorted(i for text in T.prose(source) for i in T.tracker_ids(text, PUBLISHED)) == ["E1", "E3", "E4", "E5"]


# ------------------------------------------------------------------------------------------------ the ratchet

def test_a_rise_fails():
    assert "its allowance is 2" in " ".join(T.differences({"src/a.py": 3}, {"src/a.py": 2}))
    assert T.differences({"src/new.py": 1}, {})  # a file with none before is a rise from zero


def test_a_fall_without_lowering_the_allowance_fails():
    assert "lower it in this change" in " ".join(T.differences({"src/a.py": 1}, {"src/a.py": 2}))
    assert T.differences({}, {"src/gone.py": 2})  # a file that lost its last id, or went, keeps no entry


def test_counts_at_their_allowance_pass():
    assert T.differences({"src/a.py": 2}, {"src/a.py": 2}) == []


def test_an_allowance_raised_against_the_base_fails_and_a_lowered_one_passes():
    assert T.risen({"src/a.py": 3}, {"src/a.py": 2}) and T.risen({"src/new.py": 1}, {"src/a.py": 2})
    assert T.risen({"src/a.py": 1}, {"src/a.py": 2, "src/b.py": 4}) == []


def test_the_allowance_file_is_one_file_to_a_line_sorted_and_refuses_a_zero_or_another_schema():
    text = T.dumps({"src/b.py": 1, "src/a.py": 2})
    assert text.splitlines()[3:5] == ['    "src/a.py": 2,', '    "src/b.py": 1']
    assert T.parse(text) == {"src/a.py": 2, "src/b.py": 1}
    with pytest.raises(ValueError, match="above zero"):
        T.parse(json.dumps({"schema": T.SCHEMA, "files": {"src/a.py": 0}}))
    with pytest.raises(ValueError, match="schema"):
        T.parse(json.dumps({"schema": "other", "files": {}}))


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True, env=os.environ,
                          creationflags=NO_WINDOW).stdout.strip()


def test_the_command_ratchets_end_to_end(tmp_path, monkeypatch, capsys):
    """write introduces the allowance; a rise fails check and write; a fall fails check until write lowers it; an
    allowance raised by hand fails ``check --base`` against the commit before it."""
    code = tmp_path / "src" / "aew" / "m.py"
    code.parent.mkdir(parents=True)
    code.write_text('"""Built for E1."""\n# per #12\n', encoding="utf-8")
    monkeypatch.setattr(T, "ROOT", tmp_path)
    assert T.main(["write"]) == 0 and T.main(["check"]) == 0
    assert T.load(tmp_path) == {"src/aew/m.py": 2}

    code.write_text('"""Built for E1 and E2."""\n# per #12\n', encoding="utf-8")
    assert T.main(["check"]) == 1 and T.main(["write"]) == 1  # a rise: neither passes nor is written in
    code.write_text('"""Reads the file."""\n# per #12\n', encoding="utf-8")
    assert T.main(["check"]) == 1  # a fall, the allowance not yet lowered
    assert T.main(["write"]) == 0 and T.main(["check"]) == 0 and T.load(tmp_path) == {"src/aew/m.py": 1}

    _git(tmp_path, "init", "-q")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "add", "-A")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "base")
    code.write_text('"""Built for E1."""\n# per #12\n', encoding="utf-8")
    (tmp_path / T.ALLOWANCE).write_bytes(T.dumps({"src/aew/m.py": 2}).encode())  # raised by hand to match
    assert T.main(["check"]) == 0  # the counts alone cannot see it
    capsys.readouterr()
    assert T.main(["check", "--base", "HEAD"]) == 1
    assert "rose from 1 to 2" in capsys.readouterr().err


def test_a_refused_write_lists_only_the_files_that_rose(tmp_path, monkeypatch, capsys):
    """A file that fell beside the one that rose is not why the write is refused, so the refusal names only the rise."""
    rising, falling = tmp_path / "src" / "aew" / "up.py", tmp_path / "src" / "aew" / "down.py"
    rising.parent.mkdir(parents=True)
    rising.write_text('"""Built for E1."""\n', encoding="utf-8")
    falling.write_text('"""Built for E1 and E2."""\n', encoding="utf-8")
    monkeypatch.setattr(T, "ROOT", tmp_path)
    assert T.main(["write"]) == 0
    rising.write_text('"""Built for E1 and E2."""\n', encoding="utf-8")
    falling.write_text('"""Reads the file."""\n', encoding="utf-8")
    capsys.readouterr()
    assert T.main(["write"]) == 1
    err = capsys.readouterr().err
    assert "src/aew/up.py: 2 tracker id(s), its allowance is 1" in err
    assert "down.py" not in err and "below its allowance" not in err


def test_check_base_passes_while_the_base_has_no_allowance_and_refuses_a_ref_that_is_no_commit(
        tmp_path, monkeypatch, capsys):
    (tmp_path / "src").mkdir()
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty",
         "-m", "b")
    monkeypatch.setattr(T, "ROOT", tmp_path)
    assert T.main(["write"]) == 0
    assert T.main(["check", "--base", "HEAD"]) == 0  # the change that introduces the allowance
    capsys.readouterr()
    assert T.main(["check", "--base", "no-such-ref"]) == 2
    assert "not a commit" in capsys.readouterr().err
