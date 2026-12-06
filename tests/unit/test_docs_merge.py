"""Changes to different rows of the shared status documents merge without conflict (operator, 2026-10-09), but
for two insertions at one place (below).

The register (`future-work.yaml`, rendered to `future-work.md` and `decisions-due.md` by `tools/register.py`) and
`implementation-status.md` are edited by most pull requests. Git's three-way merge conflicts where both sides change
the same or neighbouring lines. As one-line table rows, two pull requests that changed neighbouring rows always
conflicted in the markdown, even when the YAML merged (PR #142 against main, 2026-10-09), and GitHub's merge button
runs no local merge driver. Now every row is a block of its own, a heading and one paragraph per cell with blank lines
between, so an unchanged line always separates two rows.

These tests merge real files with real git (`git merge-tree`, the merge GitHub runs) in a scratch repository: changes
to neighbouring rows merge, and the merge is what rendering the merged YAML gives; the same cell changed on both sides
still conflicts, and the table layout conflicted on the same changes, so the tests are not vacuous; and the register
conflict of 2026-10-09 is replayed from this repository's history and no longer occurs.

The exception, pinned here too: two insertions at one place (two rows closed into the same gap of §Closed's id order,
two new rows appended at one place) conflict in git whatever the layout. For the register `register.py resolve`
settles them, merging the YAML row by row and leaving only the same cell changed on both sides.

The same cell changed on both sides conflicts whatever the layout, and appending to a hub row's Notes cell was the
change almost every pull request made. So a later note is a file of its own under `notes.d/<row id>/`, which no
other branch writes and which changes no shared file: two branches noting the same row merge.
"""

from __future__ import annotations

import copy
import functools
import importlib.util
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
import register_data as RD
import yaml

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("register", ROOT / "tools" / "register.py")
assert _spec is not None and _spec.loader is not None
register = importlib.util.module_from_spec(_spec)
sys.modules["register"] = register
_spec.loader.exec_module(register)


def _reg() -> dict:
    """The register as parsed, shared read-only with the other modules that read it."""
    return RD.parsed(register.YAML)


def _due() -> dict:
    """The decisions due as parsed, shared read-only with the other modules that read it."""
    return RD.parsed(register.DUE_YAML)


NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)  # the same data as safe_load, faster


def load(text: str) -> Any:
    return yaml.load(text, Loader=LOADER)  # noqa: S506  (a safe loader: CSafeLoader or SafeLoader)


REG_YAML, REG_MD = "docs/implementation/future-work.yaml", "docs/implementation/future-work.md"
DUE_YAML, DUE_MD = "docs/implementation/decisions-due.yaml", "docs/implementation/decisions-due.md"
NOTES = "docs/implementation/notes.d"
STATUS = "docs/implementation/implementation-status.md"
STATUS_TEXT = (ROOT / STATUS).read_text(encoding="utf-8")
# A slice named as the plans name them (E3a, S2a, MS2, HS1, D2, L1, P2b, W06), or as "slice 1" / "Slice 2b" /
# "slices S1". A decision id after its ADR ("ADR-0017 D8") and a register row ("register E55") are not slices; both
# are suffix-less, so a suffixed token ("register E5b", "ADR-0016 E5b") is still a slice (review of PR #195, R4-F1).
SLICE_TOKEN = re.compile(r"\b(?:E|S|MS|HS|D|L|P|W)\d+[a-z]\b"
                         r"|(?<!ADR-\d\d\d\d )(?<!register )\b(?:E|S|MS|HS|D|L|P|W)\d+\b(?![a-z])"
                         r"|(?i:\bslices?) [A-Za-z]*\d+[a-z]?\b")
# A part of a capability named by its register row (the dashboard's F20.2 to F20.6).
PART_ID = re.compile(r"\bF\d+\.\d+\b")
LABEL = re.compile(r"^\*\*(.+?)\*\*")
# PR #142's merge of main (d40d802): its two parents, and their merge base.
PR142, MAIN, BASE142 = "be44a7f", "0ff0435", "099a4df"


class Repo:
    """A scratch repository with no system or global git configuration, whose commits are made from file contents."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.mkdir()
        (path.parent / "empty.gitconfig").write_text("", encoding="utf-8")
        self.env = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": str(path.parent / "empty.gitconfig"),
                    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
        self.git("init", "-q")

    def git(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["git", *args], cwd=self.path, env={**os.environ, **self.env}, capture_output=True,
                              text=True, encoding="utf-8", check=check, creationflags=NO_WINDOW)

    def commit(self, files: dict[str, str], parent: str | None = None) -> str:
        for rel, text in files.items():
            (self.path / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.path / rel).write_text(text, encoding="utf-8", newline="\n")
        self.git("add", "-A")
        tree = self.git("write-tree").stdout.strip()
        return self.git("commit-tree", tree, *(["-p", parent] if parent else []), "-m", "c").stdout.strip()

    def merge(self, ours: str, theirs: str) -> tuple[list[str], dict[str, str]]:
        """The paths that conflict when ``theirs`` is merged into ``ours``, and every merged file's content."""
        out = self.git("merge-tree", "--write-tree", "--name-only", ours, theirs, check=False)
        assert out.returncode in (0, 1), out.stderr
        tree, _, rest = out.stdout.partition("\n")
        conflicted = rest.split("\n\n")[0].split() if out.returncode == 1 else []
        return conflicted, self.read(tree)

    def read(self, tree: str) -> dict[str, str]:
        """Every file of ``tree``, in two git calls."""
        listing = self.git("ls-tree", "-r", "-z", "--format=%(objectname) %(path)", tree).stdout.strip("\0")
        oids, paths = zip(*(entry.split(" ", 1) for entry in listing.split("\0")), strict=True)
        batch = subprocess.run(["git", "cat-file", "--batch"], cwd=self.path, env={**os.environ, **self.env},
                               input="\n".join(oids).encode() + b"\n", capture_output=True, check=True,
                               creationflags=NO_WINDOW).stdout
        files, at = {}, 0
        for path in paths:  # each object: "<oid> blob <size>\n<content>\n"
            end = batch.index(b"\n", at)
            size = int(batch[at:end].split()[2])
            files[path] = batch[end + 1:end + 1 + size].decode("utf-8")
            at = end + 2 + size
        return files


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    return Repo(tmp_path / "repo")


def register_files(data: dict[str, Any] | None = None, due: dict[str, Any] | None = None) -> dict[str, str]:
    """What `render` commits for this data (the real register by default): both YAML files normalized, both pages
    rendered."""
    if data is None and due is None:
        return dict(_real_register_files())
    data = register.normalize(copy.deepcopy(_reg() if data is None else data))
    due = register.normalize_due(copy.deepcopy(_due() if due is None else due))
    return {REG_YAML: register.dump(data), REG_MD: register.render_markdown(data),
            DUE_YAML: register.dump(due), DUE_MD: register.render_due(due)}


@functools.cache
def _real_register_files() -> tuple[tuple[str, str], ...]:
    return tuple(register_files(_reg(), _due()).items())


def section(data: dict[str, Any], number: int) -> dict[str, Any]:
    return next(s for s in data["sections"] if s["number"] == number)


def row(data: dict[str, Any], rid: str) -> dict[str, str]:
    return next(r for s in data["sections"] for r in s["rows"] if next(iter(r.values())) == rid)


def neighbours(data: dict[str, Any], number: int) -> tuple[str, str]:
    """Two neighbouring rows of a section, the first with a non-empty last cell: where changes to two different rows
    come closest (the first row's last line, the second row's first cell)."""
    rows = section(data, number)["rows"]
    last = section(data, number)["columns"][-1]
    a, b = next((a, b) for a, b in zip(rows, rows[1:], strict=False) if a[last])
    return next(iter(a.values())), next(iter(b.values()))


def changed(data: dict[str, Any], rid: str, column: str, text: str) -> dict[str, Any]:
    data = copy.deepcopy(data)
    row(data, rid)[column] += text
    return data


def merged_register(files: dict[str, str]) -> dict[str, Any]:
    return load(files[REG_YAML])


# ------------------------------------------------------------------------------------------------------- the register

def test_changes_to_neighbouring_register_rows_merge_and_equal_the_render_of_the_merged_yaml(repo):
    """The closest two changes to different rows can be: the last cell of one row and the first cell after the next
    row's heading."""
    first, second = neighbours(_reg(), 2)
    columns = section(_reg(), 2)["columns"]
    base = repo.commit(register_files())
    ours_data = changed(_reg(), first, columns[-1], " Changed on our side.")
    theirs_data = changed(_reg(), second, columns[1], " Changed on their side.")
    ours = repo.commit(register_files(ours_data), base)
    theirs = repo.commit(register_files(theirs_data), base)
    conflicts, files = repo.merge(ours, theirs)
    assert conflicts == []
    both = changed(ours_data, second, columns[1], " Changed on their side.")
    assert merged_register(files) == both
    assert files[REG_MD] == register.render_markdown(both), "the merged page is the page the merged YAML renders"


def test_closing_a_row_or_adding_one_beside_a_changed_neighbour_merges(repo):
    """The other everyday changes: a row moved to §Closed while its neighbour changes, and a row appended to a section
    whose last row changes."""
    first, second = neighbours(_reg(), 2)
    closed = section(_reg(), 9)
    base = repo.commit(register_files())
    closing = copy.deepcopy(_reg())
    section(closing, 2)["rows"].remove(row(closing, first))
    section(closing, 9)["rows"].append(dict(zip(closed["columns"], [first, "Moved here", "2026-10-09", "This test"],
                                                strict=True)))
    neighbour = changed(_reg(), second, section(_reg(), 2)["columns"][1], " Changed beside the closing.")
    conflicts, files = repo.merge(repo.commit(register_files(closing), base),
                                  repo.commit(register_files(neighbour), base))
    assert conflicts == []
    assert files[REG_MD] == register.render_markdown(merged_register(files))
    assert row(merged_register(files), second) == row(neighbour, second)

    rows = section(_reg(), 2)["rows"]
    last_id, columns = next(iter(rows[-1].values())), section(_reg(), 2)["columns"]
    adding = copy.deepcopy(_reg())
    section(adding, 2)["rows"].append({c: "" for c in columns} | {columns[0]: "F999", columns[1]: "New work",
                                                                   section(_reg(), 2)["target_column"]: "**M6**"})
    last_changed = changed(_reg(), last_id, next(c for c in reversed(columns) if rows[-1][c]),
                           " Changed at the end.")
    conflicts, files = repo.merge(repo.commit(register_files(adding), base),
                                  repo.commit(register_files(last_changed), base))
    assert conflicts == []
    assert files[REG_MD] == register.render_markdown(merged_register(files))
    assert row(merged_register(files), "F999")[columns[1]] == "New work"


def test_neighbouring_decisions_due_items_merge(repo):
    """The closest two changes to different items: the last field of one and the first field of the next."""
    items = _due()["items"]
    base = repo.commit(register_files())
    ours_due, theirs_due = copy.deepcopy(_due()), copy.deepcopy(_due())
    ours_due["items"][0]["blocks"] = [*(items[0].get("blocks") or []), "F3"]  # the item's last field
    theirs_due["items"][1]["needs"] = next(n for n in register.NEEDS if n != items[1]["needs"])  # its first field
    conflicts, files = repo.merge(repo.commit(register_files(_reg(), ours_due), base),
                                  repo.commit(register_files(_reg(), theirs_due), base))
    assert conflicts == []
    merged = load(files[DUE_YAML])
    assert merged["items"][0] == ours_due["items"][0] and merged["items"][1] == theirs_due["items"][1]
    assert files[DUE_MD] == register.render_due(merged)


def test_the_same_cell_changed_on_both_sides_still_conflicts(repo):
    first, _ = neighbours(_reg(), 2)
    last = section(_reg(), 2)["columns"][-1]
    base = repo.commit(register_files())
    conflicts, _ = repo.merge(repo.commit(register_files(changed(_reg(), first, last, " Ours.")), base),
                              repo.commit(register_files(changed(_reg(), first, last, " Theirs.")), base))
    assert sorted(conflicts) == [REG_MD, REG_YAML]


def test_two_branches_noting_the_same_row_merge_with_no_conflict(repo):
    """The failure of 2026-10-10: almost every pull request appended a sentence to the Notes cell of one of a few hub
    rows, which conflicts in both files whatever the layout (the test above). A note is a file of its own
    (notes.d/<row id>/<date>-<branch slug>.md), and the page does not change when one is added, so two branches that
    note the same row on the same day merge, the merge is exactly both notes, and every shared file is untouched."""
    rid = "F19"
    base_files = register_files()
    base = repo.commit(base_files)
    ours_note, theirs_note = f"{NOTES}/{rid}/2026-10-10-impl-ours.md", f"{NOTES}/{rid}/2026-10-10-impl-theirs.md"
    ours = repo.commit({ours_note: "Ours.\n", **register_files()}, base)
    theirs = repo.commit({theirs_note: "Theirs.\n", **register_files()}, base)
    conflicts, files = repo.merge(ours, theirs)
    assert conflicts == []
    assert files[ours_note] == "Ours.\n" and files[theirs_note] == "Theirs.\n"
    assert {p: files[p] for p in base_files} == base_files, "a note changes no shared file"
    notes = [(p.removeprefix(f"{NOTES}/"), t) for p, t in files.items() if p.startswith(f"{NOTES}/")]
    assert register.note_problems(load(files[REG_YAML]), notes) == []
    shown = register.show(load(files[REG_YAML]), load(files[DUE_YAML]), rid, notes) or ""
    assert shown.index("Ours.") < shown.index("Theirs.")


def test_the_table_layout_conflicted_on_the_same_neighbouring_changes(repo):
    """The control: the layout this replaced, one table line per row, conflicts on exactly the changes the block
    layout merges. Without it the merge tests above could pass for a reason other than the layout."""
    first, second = neighbours(_reg(), 2)
    columns = section(_reg(), 2)["columns"]

    def table(data: dict[str, Any]) -> dict[str, str]:
        rows = section(data, 2)["rows"]
        return {"table.md": "\n".join(["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
                                      + ["| " + " | ".join(r[c] for c in columns) + " |" for r in rows]) + "\n"}

    base = repo.commit(table(_reg()))
    conflicts, _ = repo.merge(repo.commit(table(changed(_reg(), first, columns[-1], " Ours.")), base),
                              repo.commit(table(changed(_reg(), second, columns[1], " Theirs.")), base))
    assert conflicts == ["table.md"]


def git_show(spec: str) -> str | None:
    got = subprocess.run(["git", "-C", str(ROOT), "show", spec], capture_output=True, text=True, encoding="utf-8",
                         creationflags=NO_WINDOW)
    return got.stdout if got.returncode == 0 else None


def test_the_register_conflict_of_pr_142_against_main_no_longer_occurs(repo):
    """Replayed from history (a shallow clone without the commits skips; CI fetches all of it): PR #142 and main
    changed neighbouring rows (F15.2 against F15 and F15.3). The YAML merged and the table page conflicted; rendered
    in blocks, both sides' pages merge, into the page the merged YAML renders."""
    sides = {sha: (git_show(f"{sha}:{REG_YAML}"), git_show(f"{sha}:{REG_MD}")) for sha in (BASE142, PR142, MAIN)}
    if any(text is None for pair in sides.values() for text in pair):
        pytest.skip("PR #142's merge commits are not in this clone")

    def as_committed(sha: str, parent: str | None = None) -> str:
        return repo.commit({REG_YAML: sides[sha][0] or "", REG_MD: sides[sha][1] or ""}, parent)

    base = as_committed(BASE142)
    conflicts, _ = repo.merge(as_committed(PR142, base), as_committed(MAIN, base))
    assert conflicts == [REG_MD], "the replay reproduces the conflict of 2026-10-09"

    def as_rendered_now(sha: str, parent: str | None = None) -> str:
        data = register.normalize(load(sides[sha][0] or ""))
        return repo.commit({REG_YAML: register.dump(data), REG_MD: register.render_markdown(data)}, parent)

    base = as_rendered_now(BASE142)
    conflicts, files = repo.merge(as_rendered_now(PR142, base), as_rendered_now(MAIN, base))
    assert conflicts == []
    assert files[REG_MD] == register.render_markdown(register.normalize(merged_register(files)))


def old_layout(data: dict[str, Any]) -> dict[str, str]:
    """The register as committed before the block layout: the YAML without blank lines, a table per section."""
    data = register.normalize(copy.deepcopy(data))
    page = [f"# {data['title']}", "", data["preamble"], ""]
    for s in data["sections"]:
        page += [f"## {s['number']}. {s['title']}", "", *([s["intro"], ""] if s.get("intro") else []),
                 "| " + " | ".join(s["columns"]) + " |", "|" + "---|" * len(s["columns"]),
                 *("| " + " | ".join(r[c] for c in s["columns"]) + " |" for r in s["rows"]), ""]
    return {REG_YAML: yaml.dump(data, Dumper=register._Dumper, sort_keys=False, allow_unicode=True, width=118),
            REG_MD: "\n".join(page).rstrip("\n") + "\n"}


def test_resolve_finishes_merging_main_into_a_branch_from_before_the_block_layout(repo, capsys):
    """The pull requests open when the layout changed were written in the old one, so merging main into one conflicts
    in the register's page and YAML once. `register.py resolve` merges each YAML file again from its three sides, each
    in the canonical layout, and renders: both sides' changes, no conflict, nothing to merge by hand."""
    first, second = neighbours(_reg(), 2)
    columns = section(_reg(), 2)["columns"]
    due = {k: v for k, v in register_files().items() if k in (DUE_YAML, DUE_MD)}
    base = repo.commit(old_layout(_reg()) | due)
    branch = repo.commit(old_layout(changed(_reg(), first, columns[-1], " The branch's change.")) | due, base)
    main_data = changed(_reg(), second, columns[1], " Main's change.")
    main = repo.commit(register_files(main_data), base)
    repo.git("checkout", "-q", "-f", "-B", "branch", branch)
    assert repo.git("merge", "-q", "--no-edit", main, check=False).returncode != 0, "the merge stops on the register"
    assert register.resolve(repo.path) == 0, capsys.readouterr().out
    for rel, text in register_files(changed(main_data, first, columns[-1], " The branch's change.")).items():
        assert (repo.path / rel).read_text(encoding="utf-8") == text, rel


def stopped_merge(repo: Repo, base: dict[str, str], ours: dict[str, str], theirs: dict[str, str]) -> None:
    """A real `git merge` of ``theirs`` into ``ours`` in the scratch work tree, which must stop on a conflict."""
    start = repo.commit(base)
    branch, other = repo.commit(ours, start), repo.commit(theirs, start)
    repo.git("checkout", "-q", "-f", "-B", "branch", branch)
    assert repo.git("merge", "-q", "--no-edit", other, check=False).returncode != 0, "the merge stops"


def closed_into(data: dict[str, Any], *ids: str) -> dict[str, Any]:
    """The register with these open rows moved to §Closed."""
    data = copy.deepcopy(data)
    closed = section(data, 9)
    for rid in ids:
        for s in data["sections"]:
            s["rows"] = [r for r in s["rows"] if next(iter(r.values())) != rid]
        closed["rows"].append(dict(zip(closed["columns"], [rid, "Closed by this test", "2026-10-10", "Test"],
                                       strict=True)))
    return register.normalize(data)


def same_gap(data: dict[str, Any]) -> tuple[str, str]:
    """Two open rows of §2 that §Closed's id order puts into the same gap: no closed id sorts between them."""
    closed = [register.id_key(next(iter(r.values()))) for r in section(data, 9)["rows"]]
    ids = [next(iter(r.values())) for r in section(data, 2)["rows"]]
    return next((a, b) for a, b in zip(ids, ids[1:], strict=False)
                if not any(register.id_key(a) < c < register.id_key(b) for c in closed))


def test_rows_closed_into_the_same_gap_conflict_in_git_and_resolve_merges_them(repo, capsys):
    """The exception to "different rows merge" (review of PR #151, 1): two rows closed into the same gap of §Closed's id
    order are two insertions at one place, which git always conflicts on, on GitHub's merge button too (as do two new
    rows appended at one place, or two new decisions-due items in one gap). `resolve` merges the YAML row by row
    instead, so one command settles it: both rows closed, nothing marked."""
    a, b = same_gap(_reg())
    ours, theirs = closed_into(_reg(), a), closed_into(_reg(), b)
    base = repo.commit(register_files())
    conflicts, _ = repo.merge(repo.commit(register_files(ours), base), repo.commit(register_files(theirs), base))
    assert REG_YAML in conflicts and REG_MD in conflicts, "git conflicts on two insertions at one place"
    stopped_merge(repo, register_files(), register_files(ours), register_files(theirs))
    assert register.resolve(repo.path) == 0, capsys.readouterr().out
    for rel, text in register_files(closed_into(_reg(), a, b)).items():
        assert (repo.path / rel).read_text(encoding="utf-8") == text, rel


def test_resolve_marks_only_a_real_conflict_and_never_overwrites_a_resolution(repo, capsys):
    """The same cell changed on both sides is the one thing `resolve` leaves: marked in the YAML, and only there (a
    neighbouring change and a closing into the same gap merge). Run again after the YAML was fixed by hand, `resolve`
    keeps the fix (review of PR #151, 2)."""
    first, second = neighbours(_reg(), 6)  # §6, so that neither row is one the closings move
    columns = section(_reg(), 6)["columns"]
    a, b = same_gap(_reg())
    ours = closed_into(changed(_reg(), first, columns[-1], " Ours."), a)
    theirs = closed_into(changed(changed(_reg(), first, columns[-1], " Theirs."), second, columns[1],
                                 " Theirs too."), b)
    stopped_merge(repo, register_files(), register_files(ours), register_files(theirs))
    assert register.resolve(repo.path) == 1
    out = capsys.readouterr().out
    assert f"1 conflict(s) left, marked: sections 6 rows {first} {columns[-1]}" in out, out
    marked = (repo.path / REG_YAML).read_text(encoding="utf-8")
    assert marked.count("<<<<<<< ours") == 1 and " Theirs too." in marked
    fixed = changed(changed(_reg(), first, columns[-1], " Ours."), second, columns[1], " Theirs too.")
    fixed = closed_into(fixed, a, b)
    (repo.path / REG_YAML).write_text(register.dump(fixed), encoding="utf-8", newline="\n")
    assert register.resolve(repo.path) == 0
    assert "already resolved" in capsys.readouterr().out
    for rel, text in register_files(fixed).items():
        assert (repo.path / rel).read_text(encoding="utf-8") == text, rel


def moved_to_end(data: dict[str, Any], number: int, rid: str) -> dict[str, Any]:
    data = copy.deepcopy(data)
    rows = section(data, number)["rows"]
    rows.append(rows.pop(next(i for i, r in enumerate(rows) if next(iter(r.values())) == rid)))
    return data


def test_resolve_keeps_a_row_moved_on_either_side_and_marks_two_different_moves(repo, capsys):
    """The open sections are ordered by hand, and a merge keeps a move made on one side, as git does (review of PR #151
    at 1546799, 1). With a same-gap closing on each side, so that `resolve` has to run: a row moved to the end of §6 on
    their side stays moved while ours edits another row; two different moves of the same section conflict."""
    rows = [next(iter(r.values())) for r in section(_reg(), 6)["rows"]]
    mover, edited, other = rows[0], rows[2], rows[1]
    column = section(_reg(), 6)["columns"][1]
    a, b = same_gap(_reg())
    ours = closed_into(changed(_reg(), edited, column, " Edited."), a)
    theirs = closed_into(moved_to_end(_reg(), 6, mover), b)
    stopped_merge(repo, register_files(), register_files(ours), register_files(theirs))
    assert register.resolve(repo.path) == 0, capsys.readouterr().out
    expected = closed_into(moved_to_end(changed(_reg(), edited, column, " Edited."), 6, mover), a, b)
    assert load((repo.path / REG_YAML).read_text(encoding="utf-8")) == expected

    other_repo = Repo(repo.path.parent / "other")
    stopped_merge(other_repo, register_files(), register_files(closed_into(moved_to_end(_reg(), 6, mover), a)),
                  register_files(closed_into(moved_to_end(_reg(), 6, other), b)))
    assert register.resolve(other_repo.path) == 1
    assert "marked: sections 6 rows order" in capsys.readouterr().out


def like_named_gates(data: dict[str, Any]) -> dict[str, Any]:
    """The register with a second §1 row named like the last one. §1 held two gates named alike until the register
    rebaseline (2026-10-24) and holds none now, so the test plants the pair its subject needs."""
    data = copy.deepcopy(data)
    gates = section(data, 1)["rows"]
    gates.append(dict(gates[-1]) | {section(data, 1)["columns"][1]: "A second row named alike."})
    return data


def gate_closed(data: dict[str, Any], name: str, nth: int) -> dict[str, Any]:
    """The register with the ``nth`` §1 gate called ``name`` moved to §9 as a closed ``Gate`` row."""
    data = copy.deepcopy(data)
    first, condition = section(data, 1)["columns"][:2]
    gates = section(data, 1)["rows"]
    gate = gates.pop([i for i, r in enumerate(gates) if r[first] == name][nth])
    closed = section(data, 9)
    closed["rows"].append(dict(zip(closed["columns"], ["Gate", f"{gate[first]}: {gate[condition][:40]}",
                                                       "2026-10-10", "This test"], strict=True)))
    return register.normalize(data)


def test_like_named_gates_are_matched_by_content_so_nothing_is_lost(repo, capsys):
    """§1 has two gates named alike and §9 several rows whose first cell is `Gate`: `resolve` matches such rows by
    content, not position (review of PR #151 at 1546799, 2). Closing one like-named gate while the other is edited
    merges, and two gates closed on different sides are both closed, with both §9 records kept: nothing is deleted."""
    base = like_named_gates(_reg())
    column, condition = section(base, 1)["columns"][:2]
    name = Counter(r[column] for r in section(base, 1)["rows"]).most_common(1)[0][0]
    a, b = same_gap(base)
    edited = copy.deepcopy(base)
    [r for r in section(edited, 1)["rows"] if r[column] == name][1][condition] += " Edited."
    stopped_merge(repo, register_files(base), register_files(closed_into(gate_closed(base, name, 0), a)),
                  register_files(closed_into(edited, b)))
    assert register.resolve(repo.path) == 0, capsys.readouterr().out
    assert load((repo.path / REG_YAML).read_text(encoding="utf-8")) == closed_into(gate_closed(edited, name, 0), a, b)

    other_repo = Repo(repo.path.parent / "other")
    first, second = section(base, 1)["rows"][0][column], section(base, 1)["rows"][1][column]
    stopped_merge(other_repo, register_files(base), register_files(gate_closed(base, first, 0)),
                  register_files(gate_closed(base, second, 0)))
    assert register.resolve(other_repo.path) == 0, capsys.readouterr().out
    merged = load((other_repo.path / REG_YAML).read_text(encoding="utf-8"))
    assert merged == gate_closed(gate_closed(base, first, 0), second, 0)
    assert len(section(merged, 9)["rows"]) == len(section(base, 9)["rows"]) + 2


def test_like_named_rows_that_cannot_be_told_apart_are_marked_never_guessed(repo, capsys):
    """Two §9 `Gate` rows closed the same day by the same PR differ only in `Was`. When our side rewords both, each
    resembles both base rows equally, so which is which is a guess, and a wrong guess put their side's correction of
    one gate on the other, silently (review of PR #151 at fdeecc6). `resolve` marks the group instead, naming it, with
    each side's rows whole; a change only one side made to such a group still merges (it needs no pairing)."""
    def twins(data: dict[str, Any]) -> dict[str, Any]:
        data = copy.deepcopy(data)
        columns = section(data, 9)["columns"]
        section(data, 9)["rows"] += [dict(zip(columns, ["Gate", was, "2026-10-08", "PR #200"], strict=True))
                                     for was in ("Twin A was this", "Twin B was that")]
        return register.normalize(data)

    def gate(data: dict[str, Any], was: str) -> dict[str, str]:
        return next(r for r in section(data, 9)["rows"] if r["#"] == "Gate" and r["Was"].startswith(was))

    base = twins(_reg())
    a, b = same_gap(base)
    reworded = copy.deepcopy(base)
    gate(reworded, "Twin A")["Was"] += ", reworded"
    gate(reworded, "Twin B")["Was"] += ", reworded"
    corrected = copy.deepcopy(base)
    gate(corrected, "Twin A")["By"] = "PR #201 (corrected)"
    stopped_merge(repo, register_files(base), register_files(closed_into(reworded, a)),
                  register_files(closed_into(corrected, b)))
    assert register.resolve(repo.path) == 1
    assert "marked: sections 9 rows Gate (rows sharing that first cell, not matched unambiguously)" in \
        capsys.readouterr().out
    marked = (repo.path / REG_YAML).read_text(encoding="utf-8")
    ours_side, theirs_side = marked.split("<<<<<<< ours")[1].split(">>>>>>> theirs")[0].split("=======")
    assert "Twin A was this, reworded" in ours_side and "PR #201 (corrected)" in theirs_side

    other_repo = Repo(repo.path.parent / "other")
    stopped_merge(other_repo, register_files(base), register_files(closed_into(reworded, a)),
                  register_files(closed_into(base, b)))
    assert register.resolve(other_repo.path) == 0, capsys.readouterr().out
    assert load((other_repo.path / REG_YAML).read_text(encoding="utf-8")) == closed_into(reworded, a, b)


def test_resolve_refuses_outside_a_merge(repo, capsys):
    repo.commit(register_files())
    page = (repo.path / REG_MD).read_text(encoding="utf-8")
    (repo.path / REG_MD).write_text("edited by hand\n", encoding="utf-8")
    assert register.resolve(repo.path) == 2
    assert "no merge in progress" in capsys.readouterr().err
    assert (repo.path / REG_MD).read_text(encoding="utf-8") == "edited by hand\n" != page


def test_a_failed_git_merge_file_writes_nothing(repo, capsys, monkeypatch):
    """`git merge-file` reports an error as exit 255 with nothing on stdout; `resolve` must not write that over the
    YAML (review of PR #151, 3)."""
    first, _ = neighbours(_reg(), 2)
    last = section(_reg(), 2)["columns"][-1]
    stopped_merge(repo, register_files(), register_files(changed(_reg(), first, last, " Ours.")),
                  register_files(changed(_reg(), first, last, " Theirs.")))
    before = (repo.path / REG_YAML).read_text(encoding="utf-8")
    git = register._git

    def failing(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
        if args[0] == "merge-file":
            return subprocess.CompletedProcess(["git", *args], 255, "", "error: could not read")
        return git(root, *args)

    monkeypatch.setattr(register, "_git", failing)
    assert register.resolve(repo.path) == 2
    assert "nothing written" in capsys.readouterr().err
    assert (repo.path / REG_YAML).read_text(encoding="utf-8") == before


def test_resolve_stops_before_parsing_a_side_would_lose_its_text(repo, capsys):
    """Review of #225, U2: `resolve` parses each side, so a comment authored on one ("see #999") was gone before the
    conflict was shown. It now names the side and line and writes nothing."""
    first, _ = neighbours(_reg(), 6)
    last = section(_reg(), 6)["columns"][-1]
    theirs = register_files(changed(_reg(), first, last, " Theirs."))
    lines = theirs[REG_YAML].split("\n")
    [at] = [i for i, line in enumerate(lines) if line.rstrip("'").endswith(" Theirs.")]
    lines[at] += " #999"  # a comment, valid YAML after a plain or a quoted cell alike
    theirs[REG_YAML] = "\n".join(lines)
    stopped_merge(repo, register_files(), register_files(changed(_reg(), first, last, " Ours.")), theirs)
    before = (repo.path / REG_YAML).read_text(encoding="utf-8")
    assert register.resolve(repo.path) == 2
    err = capsys.readouterr().err
    assert f"{REG_YAML} (theirs):{at + 1}:" in err and "#999" in err and "nothing written" in err, err
    assert (repo.path / REG_YAML).read_text(encoding="utf-8") == before


@pytest.mark.parametrize("broken", ["\n  - '[unclosed", "\n\t- a tab as indentation"], ids=["parser", "scanner"])
def test_a_side_that_is_not_valid_yaml_is_named_and_nothing_is_written(repo, capsys, broken):
    """Review of #225, X1: a side that is not YAML at all reaches the load's own refusal (exit 2, "not valid YAML",
    nothing written), never a traceback from the side guard's scan, and never the guard's "text it would lose"."""
    first, _ = neighbours(_reg(), 6)
    last = section(_reg(), 6)["columns"][-1]
    theirs = register_files(changed(_reg(), first, last, " Theirs."))
    lines = theirs[REG_YAML].split("\n")
    [at] = [i for i, line in enumerate(lines) if line.rstrip("'").endswith(" Theirs.")]
    lines[at] += broken
    theirs[REG_YAML] = "\n".join(lines)
    stopped_merge(repo, register_files(), register_files(changed(_reg(), first, last, " Ours.")), theirs)
    before = (repo.path / REG_YAML).read_text(encoding="utf-8")
    assert register.resolve(repo.path) == 2
    err = capsys.readouterr().err
    assert "a side is not valid YAML, nothing written" in err, err
    assert (repo.path / REG_YAML).read_text(encoding="utf-8") == before


def test_resolve_merges_but_does_not_render_over_text_a_render_would_lose(repo, capsys):
    """`resolve` renders last; when a file it did not merge holds lost text, the render refuses and says so (the
    merged YAML is written, the pages are not, and quoting the cell then `render` finishes)."""
    a, b = same_gap(_reg())
    stopped_merge(repo, register_files(), register_files(closed_into(_reg(), a)),
                  register_files(closed_into(_reg(), b)))
    due = repo.path / DUE_YAML
    due.write_text(due.read_text(encoding="utf-8").replace("schema: aew/decisions-due/v1\n",
                                                            "schema: aew/decisions-due/v1 #x\n", 1),
                   encoding="utf-8", newline="\n")
    assert register.resolve(repo.path) == 1
    assert "merged, but not rendered" in capsys.readouterr().out


def test_resolve_reports_bad_board_and_renders_after_it_is_fixed(repo, capsys):
    systems = register._systems(ROOT)
    a, b = same_gap(_reg())
    stopped_merge(repo, register_files(), register_files(closed_into(_reg(), a)),
                  register_files(closed_into(_reg(), b)))
    path = repo.path / systems.SYSTEMS
    path.write_text("<<<<<<< ours\nx\n=======\ny\n>>>>>>> theirs\n", encoding="utf-8", newline="\n")
    pages = {rel: (repo.path / rel).read_bytes() for rel in (REG_MD, DUE_MD)}
    assert register.resolve(repo.path) == 1
    out = capsys.readouterr().out
    assert "merged, but not rendered" in out and systems.SYSTEMS in out and "fix it" in out
    assert all((repo.path / rel).read_bytes() == text for rel, text in pages.items())
    assert load((repo.path / REG_YAML).read_text(encoding="utf-8")) == closed_into(_reg(), a, b)
    path.write_text("schema: aew/systems/v1\nwip_limit: 12\nunowned: {}\nsystems: []\n", encoding="utf-8", newline="\n")
    assert register.resolve(repo.path) == 0
    assert "resolved:" in capsys.readouterr().out
    assert (repo.path / systems.MARKDOWN).exists()


# ------------------------------------------------------------------------------------------------ implementation status

CAPABILITY = re.compile(r"^### (.+)$", re.M)
FIELDS = ("**Status:** ", "**Acceptance evidence / next action:** ")


def capabilities(text: str) -> dict[str, list[str]]:
    """Each capability's paragraphs, in order."""
    found: dict[str, list[str]] = {}
    for block in re.split(r"\n(?=### )", text.split("\n## Capabilities\n", 1)[1])[1:]:
        heading, *paragraphs = [p for p in block.split("\n\n") if p.strip()]
        found[heading.removeprefix("### ")] = [p.strip("\n") for p in paragraphs]
    return found


def test_implementation_status_keeps_every_line_apart():
    """The layout that lets changes to different capabilities merge, hand-edited: no line touches another (every
    paragraph is one line, with blank lines between), no table, one section per capability with its Status and its
    evidence, and no 'Last updated' line that every change would edit."""
    lines = STATUS_TEXT.split("\n")
    touching = [f"{n}: {a[:60]}" for n, (a, b) in enumerate(zip(lines, lines[1:], strict=False), 1) if a and b]
    assert touching == [], "keep a blank line between every two lines of implementation-status.md"
    assert not [ln for ln in lines if ln.startswith("|")], "capabilities are sections, not table rows"
    assert "Last updated" not in STATUS_TEXT, "the history is `git log`; a date line conflicts between any two changes"
    names = CAPABILITY.findall(STATUS_TEXT)
    assert len(names) == len(set(names)), "one section per capability"
    for name, paragraphs in capabilities(STATUS_TEXT).items():
        assert [p[:len(f)] for p, f in zip(paragraphs, FIELDS, strict=False)] == list(FIELDS), (
            f"{name}: its first paragraphs are {FIELDS[0].strip()} and {FIELDS[1].strip()}")


def test_changes_to_neighbouring_capabilities_merge_and_the_same_field_still_conflicts(repo):
    names = list(capabilities(STATUS_TEXT))
    first, second = names[0], names[1]
    evidence = capabilities(STATUS_TEXT)[first][1]
    status = capabilities(STATUS_TEXT)[second][0]
    base = repo.commit({STATUS: STATUS_TEXT})
    ours = repo.commit({STATUS: STATUS_TEXT.replace(evidence, evidence + " Ours.", 1)}, base)
    theirs = repo.commit({STATUS: STATUS_TEXT.replace(status, status + " Theirs.", 1)}, base)
    conflicts, files = repo.merge(ours, theirs)
    assert conflicts == []
    both = STATUS_TEXT.replace(evidence, evidence + " Ours.", 1).replace(status, status + " Theirs.", 1)
    assert files[STATUS] == both
    other = repo.commit({STATUS: STATUS_TEXT.replace(evidence, evidence + " Theirs.", 1)}, base)
    conflicts, _ = repo.merge(ours, other)
    assert conflicts == [STATUS]


def _slices_named(label: str) -> set[str]:
    """The slices a paragraph's bold label names: slice ids, "slice N" and register parts, each counted once."""
    found = {m.group(0).lower() for m in SLICE_TOKEN.finditer(label)} | set(PART_ID.findall(label))
    if any(t.startswith("slice") for t in found):  # "slice L1" names L1 once, not twice
        found = {t for t in found if not t.startswith("slice")} or found
    return found


def _parts(heading: str) -> set[str]:
    """The register rows a section's heading names as its parts: every id of a range ("F20.2 to F20.6"). A single id
    in a heading ("register F15.2") is the capability's own row, not a part (review of PR #195, R5-F1)."""
    found: set[str] = set()
    for row, first, last in re.findall(r"\bF(\d+)\.(\d+) to F\1\.(\d+)\b", heading):
        found |= {f"F{row}.{n}" for n in range(int(first), int(last) + 1)}
    return found


def _next_names_another(label: str, paragraph: str) -> list[str]:
    """For a "next" paragraph, the slices its body names besides its own: a "next" paragraph that lists what comes
    after it would be edited by each of those slices."""
    if "next" not in label.lower():
        return []
    own = _slices_named(label)
    body = paragraph[len(label) + 4:]
    return sorted(t for t in _slices_named(body) if t not in own)


def test_a_capability_built_in_slices_names_a_register_row_for_its_later_slices():
    """The shapes found so far that would give a paragraph of a slice-built capability several authors (review of PR
    #195, F1, R2-F1, R3-F1, R4-F1). Refused: a Status or an Acceptance paragraph that names a slice; a label naming
    several slices or none; a label whose only slice is a register row the heading does not name as a part; a "next"
    paragraph whose body names another slice; an unlabelled paragraph; a **Later slices** paragraph missing, not last,
    or naming no existing row. This checks shapes, not meaning: a paragraph in prose about what comes next ("the stage
    tools come next") passes. One author per paragraph is a convention that review keeps."""
    ids = {r["id"] for r in register.rows(_reg(), open_only=False) if r["id"]}
    sliced = {name: paragraphs for name, paragraphs in capabilities(STATUS_TEXT).items()
              if any(p.startswith("**Later slices:**") for p in paragraphs)}
    assert len(sliced) >= 6, "the slice-built capabilities (outbox, F4, dashboard, M4-E, F25, F9)"
    wrong: list[str] = []
    for name, (status, acceptance, *rest) in sliced.items():
        wrong += [f"{name}: its Status names {t!r}" for t in SLICE_TOKEN.findall(status)]
        wrong += [f"{name}: its Acceptance paragraph names {t!r}" for t in SLICE_TOKEN.findall(acceptance)]
        later = [p for p in rest if p.startswith("**Later slices:**")]
        named = [m.group(1) for p in later if (m := re.search(r"register row (\S+) ", p))]
        if len(later) != 1 or rest[-1] != later[0] or len(named) != 1 or named[0] not in ids:
            wrong.append(f"{name}: one **Later slices** paragraph, last, naming a register row that exists")
        for paragraph in rest[:-1]:
            label = LABEL.match(paragraph)
            if label is None:
                wrong.append(f"{name}: a paragraph without a bold label: {paragraph[:50]!r}")
            elif len(slices := _slices_named(label.group(1))) != 1:
                wrong.append(f"{name}: {label.group(1)!r} names {sorted(slices)}, not one slice")
            elif PART_ID.fullmatch(next(iter(slices))) and next(iter(slices)) not in _parts(name):
                wrong.append(f"{name}: {label.group(1)!r} names a register row the heading does not name as a part")
            elif others := _next_names_another(label.group(1), paragraph):
                wrong.append(f"{name}: the next paragraph {label.group(1)!r} also names {others}")
    assert wrong == []


def test_the_slice_rule_refuses_a_paragraph_about_several_slices_and_a_status_that_names_one():
    """The control for the test above: the paragraphs the reviews found are refused, the ones in use are accepted."""
    for label in ("E5 and E6, the stage tools", "E3a and E3b", "MS0 and HS1", "Slice 2a and slice 2b", "the rest"):
        assert len(_slices_named(label)) != 1, label
    for label in ("E3a, the journal", "D2, sealing and compaction", "Slice 2b, the rest (next)",
                  "M4-H live usage, slice L1",
                  "HS1 built (2026-10-10; register E55, the F9-A plan's amendment 2)", "F20.3, the operator session",
                  "S1, the field-group registry, canonicalization and live digests (F4 is dormant everywhere)",
                  "MS0 done (2026-10-10)", "W06"):
        assert len(_slices_named(label)) == 1, label
    for text in ("E3a", "the stage tools are E5 and E6", "S2a", "MS2", "HS1", "sealing and compaction are D2", "L1",
                 "P2b", "W06", "slice 1", "Slice 2b", "slices S1 to S12", "slice L1"):
        assert SLICE_TOKEN.search(text), text
    for text in ("register E5b", "ADR-0016 E5b"):  # suffixed: a slice, whatever precedes it (R4-F1)
        assert SLICE_TOKEN.search(text), text
    assert _parts("The read-only dashboard's server (register F20.2 to F20.6)") == {
        "F20.2", "F20.3", "F20.4", "F20.5", "F20.6"}
    assert _parts("Ticket revisions (register F4)") == set()  # so a label "F20.3, ..." there is refused (R4-F1)
    m4e = "Governed stages on the typed Lead surface: the StageIntent journal (M4-E E3, register F15.2)"
    assert _parts(m4e) == set()  # its own row: "**F15.2:** E5b and E6a built." is refused there (R5-F1)
    assert _slices_named("F15.2") == {"F15.2"} and "F15.2" not in _parts(m4e)
    assert _next_names_another("D2, next", "**D2, next:** sealing and compaction.") == []
    assert _next_names_another("E5b, next", "**E5b, next:** then E6a and E6b.") == ["e6a", "e6b"]
    assert _next_names_another("E5a, the first Ticket stages", "**E5a, the first Ticket stages** then E6a.") == []
    for text in ("M4-D", "M4-H's live usage", "F20.2 to F20.6", "the F9-A plan v4", "ADR-0016", "ADR-0017 D8",
                 "register E55", "§7", "what each slice built is in its paragraph",
                 "the row named under **Later slices**"):
        assert not SLICE_TOKEN.search(text), text


# The board uses the same blank-separated blocks, with counts bound to their members.
def systems_files(data):
    systems = register._systems(ROOT)
    # Separate YAML entries too: a last-field / next-entry change has an unchanged separator.
    text = "schema: aew/systems/v1\nwip_limit: 12\nunowned: {}\nsystems:\n" + "\n".join(
        yaml.safe_dump([e], sort_keys=False) for e in data["systems"])
    return {systems.SYSTEMS: text, systems.MARKDOWN: systems.render_markdown(data, {})}


def merge_board():
    return {"schema": "aew/systems/v1", "wip_limit": 12, "unowned": {}, "systems": [
        {"id": f"SYS-{n:02}", "name": f"System {n}", "register": [], "remaining": [], "decision": "none",
         "recommendation": "finish", "state": {"board_state": "partly_built", "wired": []}, "who": "Lead"}
        for n in range(1, 9)]}


def test_neighbouring_system_blocks_merge_into_the_render_of_merged_yaml(repo):
    systems = register._systems(ROOT)
    data = merge_board()
    base = repo.commit(systems_files(data))
    ours, theirs = copy.deepcopy(data), copy.deepcopy(data)
    ours["systems"][0]["who"] = "builder"  # last field on the first block
    theirs["systems"][1]["name"] += " changed"  # next heading
    conflicts, files = repo.merge(repo.commit(systems_files(ours), base), repo.commit(systems_files(theirs), base))
    assert conflicts == []
    merged = load(files[systems.SYSTEMS])
    assert merged["systems"][0] == ours["systems"][0] and merged["systems"][1] == theirs["systems"][1]
    assert files[systems.MARKDOWN] == systems.render_markdown(merged, {})


def test_two_branches_changing_a_view_count_conflict_even_when_the_number_is_equal(repo):
    systems = register._systems(ROOT)
    data = merge_board()
    base = repo.commit(systems_files(data))
    ours, theirs = copy.deepcopy(data), copy.deepcopy(data)
    ours["systems"][2]["recommendation"] = "done"
    theirs["systems"][5]["recommendation"] = "done"
    conflicts, _ = repo.merge(repo.commit(systems_files(ours), base), repo.commit(systems_files(theirs), base))
    assert systems.MARKDOWN in conflicts, "equal new counts must still conflict through their different members"
    assert systems.SYSTEMS not in conflicts
    # Isolate the summary as well: moving two entries into an empty view can itself conflict and must not
    # accidentally provide the proof that the count and its members are inseparable.

    def summary(board):
        text = systems.render_markdown(board, {})
        soon = text.split("## Finish and switch on soon\n\n", 1)[1].split("\n\n###", 1)[0]
        return {"summary.md": soon + "\n"}

    base = repo.commit(summary(data))
    conflicts, _ = repo.merge(repo.commit(summary(ours), base), repo.commit(summary(theirs), base))
    assert "summary.md" in conflicts, "a count on its own line would merge the identical new number silently"


@pytest.mark.parametrize("count", [4, 6])
def test_finishing_different_slices_conflicts_even_when_the_next_and_rows_are_the_same(repo, count):
    systems = register._systems(ROOT)
    data = merge_board()
    data["systems"] = data["systems"][:1]
    data["systems"][0]["remaining"] = [
        {"slice": f"slice {n}", "row": "row owed", "estimate": "1 PR"} for n in range(1, count + 1)]
    base = repo.commit(systems_files(data))
    ours, theirs = copy.deepcopy(data), copy.deepcopy(data)
    del ours["systems"][0]["remaining"][1]
    del theirs["systems"][0]["remaining"][-1]
    conflicts, files = repo.merge(repo.commit(systems_files(ours), base), repo.commit(systems_files(theirs), base))
    assert conflicts == [systems.MARKDOWN], "the slice texts must distinguish equal counts and identical row ids"
    merged = load(files[systems.SYSTEMS])
    assert [s["slice"] for s in merged["systems"][0]["remaining"]] == [
        f"slice {n}" for n in range(1, count) if n != 2]
    expected_view = "soon" if count == 4 else "more"
    assert systems.views(merged, {})[expected_view] == merged["systems"]
    line = next(line for line in systems.render_markdown(merged, {}).splitlines()
                if line.startswith("**Own slices left:**"))
    assert line.startswith(f"**Own slices left:** {count - 2} — ")
    assert all(s["slice"] in line for s in merged["systems"][0]["remaining"])
