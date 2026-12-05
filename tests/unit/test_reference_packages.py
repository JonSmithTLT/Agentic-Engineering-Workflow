"""The packages family of the generated reference: one page per package, quoted from the docstrings, on planted sources.

Each rule has its planted case: a missing docstring is shown as missing and listed, never written; an ID in a quoted
docstring is replaced; a docstring holding an absolute path is said to be not shown; quoted text cannot become page
structure or a link; two changes to different docstrings merge to what the merged code renders; and ``resolve`` stages
a page in the ``packages/`` subdirectory.
"""

from __future__ import annotations

import ast
from pathlib import Path

import reference_render
from test_reference_merge import Repo, reference

ROOT = Path(__file__).resolve().parents[2]
common, _pages, _families = reference._families()
from reference_families import packages as P  # noqa: E402  (importable once _families() has set the path)


def source(name: str, text: str, *, package: bool = False) -> common.Source:
    return common.Source(name, Path(name.replace(".", "/") + ".py"), package, text, ast.parse(text), None)


def page_of(*members: common.Source, group: str = "aew.sample") -> tuple[str, list[str], int]:
    quote = P._Quoting(reference.id_pattern(ROOT))
    text, lacking = P.page(group, list(members), quote)
    return text, lacking, quote.replaced


def test_a_missing_docstring_is_shown_as_missing_and_listed_never_written():
    text, lacking, _ = page_of(source("aew.sample", "", package=True),
                               source("aew.sample.bare", "def run():\n    pass\n"),
                               source("aew.sample.done", '"""Done."""\n'))
    assert P.MISSING == "*No docstring.*"
    assert P.MISSING in text and "- `def run`: " + P.MISSING in text
    assert lacking == ["aew.sample", "aew.sample.bare"]
    assert text.rstrip().endswith("- `aew.sample.bare`")


def test_a_package_with_every_docstring_lists_none():
    text, lacking, _ = page_of(source("aew.sample", '"""The sample."""\n', package=True))
    assert lacking == [] and text.rstrip().endswith("None.")


def test_only_public_top_level_names_are_listed_sorted_with_their_first_paragraph():
    text, _, _ = page_of(source("aew.sample.m", '"""M."""\nclass Zed:\n    """Z one.\n    two.\n\n    More."""\n'
                                               'def _hidden():\n    """H."""\nasync def able():\n    """A."""\n'))
    assert "- `def able`: A.\n- `class Zed`: Z one. two.\n" in text
    assert "_hidden" not in text and "More." not in text


def test_an_id_in_a_quoted_docstring_is_replaced_and_counted():
    text, _, replaced = page_of(source("aew.sample.m", '"""Built for E12 and F15.9 (STG-04).\n\nKeeps SHA-256."""\n'
                                                     'def f():\n    """Per CS-07."""\n'))
    assert common.id_hits(text, reference.id_pattern(ROOT)) == [] and replaced == 4
    assert "Built for {id} and {id} ({id})" in text and "SHA-256" in text and "Per {id}." in text


def test_a_docstring_with_an_absolute_path_or_a_timestamp_is_said_to_be_not_shown():
    text, _, _ = page_of(source("aew.sample.m", '"""Reads /var/run/x."""\ndef f():\n    """At 2026-01-02T03:04."""\n'))
    assert text.count(P.NOT_SHOWN) == 2 and "/var/run" not in text
    assert common.text_problems("p", text) == []


def test_quoted_text_cannot_become_page_structure_or_a_link():
    doc = "# Not a heading\\n\\n- not a list ```nested``` and [x](y.md)"
    text, _, _ = page_of(source("aew.sample.m", f'"""{doc}"""\ndef f():\n    """See [x](y.md) and <T>."""\n'))
    assert "````text\n# Not a heading" in text and "\n````\n" in text  # the fence outruns the docstring's backticks
    assert "- `def f`: See [x]\\(y.md) and \\<T>." in text


def _module(doc: str) -> str:
    return f'"""{doc}"""\n'


def test_two_prs_that_change_different_docstrings_of_one_package_merge_to_what_the_merged_code_renders(tmp_path):
    names = [f"aew.sample.m{i}" for i in range(6)]
    base = {n: f"Module {n}." for n in names}
    ours, theirs = {**base, names[1]: "Changed by ours."}, {**base, names[4]: "Changed by theirs."}
    merged_code = {**ours, names[4]: "Changed by theirs."}

    def render(docs: dict[str, str]) -> str:
        return page_of(source("aew.sample", '"""S."""\n', package=True),
                       *(source(n, _module(d)) for n, d in docs.items()))[0]

    repo = Repo(tmp_path / "repo")
    parent = repo.commit({"page.md": render(base)})
    left, right = repo.commit({"page.md": render(ours)}, parent), repo.commit({"page.md": render(theirs)}, parent)
    clean, merged = repo.merged_page(left, right, "page.md")
    assert clean and merged == render(merged_code)


def test_resolve_renders_and_stages_a_page_in_the_packages_directory(tmp_path, monkeypatch):
    page = "docs/reference/packages/sample.md"
    repo = Repo(tmp_path / "repo")
    base = repo.commit({page: "# Package\n\nA.\n"})
    ours, theirs = repo.commit({page: "# Package\n\nB.\n"}, base), repo.commit({page: "# Package\n\nC.\n"}, base)
    repo.git("update-ref", "refs/heads/main", ours)
    repo.git("reset", "-q", "--hard", ours)
    assert repo.git("merge", "--no-edit", theirs, check=False).returncode != 0

    def render(root: Path, out: Path) -> list[str]:
        (out / "packages" / "sample.md").write_text("# Package\n\nBC.\n", encoding="utf-8", newline="\n")
        return ["packages/sample.md"]

    monkeypatch.setattr(reference, "render", render)
    assert reference.resolve(repo.path) == 0
    assert repo.git("diff", "--name-only", "--diff-filter=U").stdout == ""
    assert page in repo.git("diff", "--cached", "--name-only").stdout
    repo.git("commit", "-q", "--no-edit")


def test_every_package_of_the_tree_has_a_page_and_the_readme_links_each():
    files = reference_render.rendered()
    groups = {f"aew.{p.name}" for p in (ROOT / "src" / "aew").iterdir() if (p / "__init__.py").is_file()} | {"aew"}
    pages = {P.page_name(g) for g in groups}
    assert pages == {n for n in files if n.startswith(P.DIRECTORY + "/")}
    readme = files["README.md"].decode("utf-8").split("## Packages", 1)[1]
    assert all(f"]({name})" in readme for name in pages)

