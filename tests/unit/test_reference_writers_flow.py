"""The writers family of the generated reference (STG-12 S12-2, DOC-01), on planted sources.

The family reads write primitives with ``ast`` (``tools/reference_families/writers.py``), follows each destination
(``writers_flow.py``), finds which entry points can reach each writer (``writers_reach.py``), and is cross-checked by a
second detector written over tokens (``writers_text.py``). Every rule here has its planted right case, wrong case and
missing case, so a rule that stopped working would fail; the tree-wide guarantees (the two detectors agreeing on every
module, the declared set of top-level entries, the conventions the reading relies on) are in
``tests/integration/test_reference_writers.py``.
"""

from __future__ import annotations

import ast
import copy
import re
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _tools():
    here = str(ROOT / "tools")
    sys.path.insert(0, here)
    try:
        from reference_families import common, writers, writers_flow, writers_reach, writers_roles, writers_text
    finally:
        sys.path.remove(here)
    return common, writers, writers_flow, writers_reach, writers_roles, writers_text


C, W, F, R, K, T = _tools()
TOP = frozenset({"state", "local", "work", "evidence", "records", "project.yaml"})
KINDS = {"aew": "store_writer", "aew lead mcp": "non_writer", "aew (worker run)": "non_writer",
         "aew.harness.supervisor": "store_writer", "aew.stg02.server": "non_writer"}
HEAD = ("import os\nimport shutil\nimport sqlite3\nimport tempfile\nfrom pathlib import Path\n"
        "from aew.util import atomic_write, create_exclusive\n")


def program(sources: dict[str, str]) -> Any:
    return F.Program.of({name: (ast.parse(text), False) for name, text in sources.items()})


def analysed(source: str, *, extra: dict[str, str] | None = None, top=TOP, roots=None) -> Any:
    return W.analyse(program({"aew.m": HEAD + source, **(extra or {})}), top, roots or {}, KINDS)


def writers_of(a: Any, template: str) -> list[tuple[str, str, str, tuple[str, ...]]]:
    return [(w.module, w.symbol, w.mechanism, w.via) for w in a.writers.get(template, [])]


def reasons(a: Any) -> list[str]:
    return [reason for _, reason in a.unresolved.values()]


def cap_text(name: str) -> str:
    """The cap as a reason names it: its constant, its number and where the number comes from, read from `caps()`."""
    cap = next(c for c in F.caps() if c.name == f"writers_flow.{name}")
    return f"(cap `{cap.name}` = {cap.value}: {cap.source})"


# ----------------------------------------------------------------------------------- the write primitives, both readers

def counts(source: str) -> tuple[Counter[str], Counter[str]]:
    """(the AST reading's primitive calls, the token reading's) of one module's source."""
    return W.primitive_counts(program({"aew.m": source}))["aew.m"], T.sites(source)


PRIMITIVES = [
    # (source, the labels both readers find)
    ("Path(p).write_text('x')", {"Path.write_text": 1}),
    ("p.write_bytes(b'x')", {"Path.write_bytes": 1}),
    ("p.mkdir(parents=True, exist_ok=True)", {"Path.mkdir": 1}),
    ("p.unlink(missing_ok=True)", {"Path.unlink": 1}),
    ("p.touch()", {"Path.touch": 1}),
    ("p.rmdir()", {"Path.rmdir": 1}),
    ("a.replace(b)", {"Path.replace": 1}),
    ("a.rename(b)", {"Path.rename": 1}),
    ("open(p, 'w')", {"open": 1}),
    ("open(p, mode='ab')", {"open": 1}),
    ("open(p, 'r+b')", {"open": 1}),
    ("p.open('w')", {"Path.open": 1}),
    ("os.open(p, os.O_WRONLY | os.O_CREAT)", {"os.open": 1}),
    ("os.replace(a, b)", {"os.replace": 1}),
    ("os.makedirs(d, exist_ok=True)", {"os.makedirs": 1}),
    ("shutil.rmtree(d)", {"shutil.rmtree": 1}),
    ("shutil.copy2(a, b)", {"shutil.copy2": 1}),
    ("sqlite3.connect(p)", {"sqlite3.connect": 1}),
    ("sqlite3.connect(f'{p.as_uri()}?mode=ro')", {"sqlite3.connect": 1}),  # without uri=True the text is a file name
    ("sqlite3.connect(f'{p.as_uri()}?mode=rwc', uri=True)", {"sqlite3.connect": 1}),
    ("atomic_write(p, 'x')", {"atomic_write": 1}),
    ("create_exclusive(p, 'x')", {"create_exclusive": 1}),
    ("write_file(store, p, 'x')", {"write_file": 1}),
    ("session.write('work/x', 'y')", {"session.write": 1}),
    ("ctx.session.write(rel, text)", {"session.write": 1}),
    ("a.replace(b); a.rename(c); open(p, 'a')", {"Path.replace": 1, "Path.rename": 1, "open": 1}),
    # F3 (review of #254): a mode or flags that is a local name is read through the function's assignments
    ("def f(p):\n    flags = os.O_WRONLY | os.O_CREAT\n    os.open(p, flags, 0o644)", {"os.open": 1}),
    ("def f(p):\n    flags = os.O_RDONLY\n    flags |= os.O_CREAT\n    os.open(p, flags)", {"os.open": 1}),
    ("def f(p):\n    mode = 'w'\n    open(p, mode)", {"open": 1}),
    ("def f(p, x):\n    mode = 'w' if x else 'r'\n    open(p, mode)", {"open": 1}),
    ("def f(p, x):\n    p.open('w' if x else 'r')", {"Path.open": 1}),
    ("from os import O_CREAT\nos.open(p, O_CREAT)", {"os.open": 1}),
    # ... and one that cannot be read is marked, never taken for a read
    ("def f(p, flags):\n    os.open(p, flags)", {"os.open?": 1}),
    ("def f(p, mode):\n    open(p, mode)", {"open?": 1}),
    ("def f(p, mode):\n    open(p, mode=mode)", {"open?": 1}),
    ("def f(p, m):\n    p.open(mode=m)", {"Path.open?": 1}),
    ("def f(p):\n    flags = os.O_RDONLY | extra\n    os.open(p, flags)", {"os.open?": 1}),
    # P1 (quick check of #254): a name that is only augmented started as something the function does not show
    ("def f(p, flags):\n    flags |= os.O_NOFOLLOW\n    os.open(p, flags)", {"os.open?": 1}),
    ("def f(p, mode):\n    mode += 'b'\n    open(p, mode)", {"open?": 1}),
]
NOT_WRITES = [
    "text.replace('a', 'b')",                    # str.replace takes two arguments
    "when.replace(tzinfo=None)",                 # datetime.replace takes keywords only
    "open(p)", "open(p, 'r')", "open(p, 'rb')",  # reads
    "p.open()", "p.open('rb')",
    "def f(p):\n    mode = 'r'\n    open(p, mode)",
    "def f(p):\n    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)\n    flags |= os.O_NONBLOCK\n"
    "    os.open(p, flags)",
    # a flags name is read in its own function: the write flags of another function's `flags` are not this one's
    "def a(p):\n    flags = os.O_WRONLY\n\ndef b(p):\n    flags = os.O_RDONLY\n    os.open(p, flags)",
    "os.open(p, os.O_RDONLY)",                   # a read
    "sqlite3.connect(f'{p.as_uri()}?mode=ro', uri=True)",  # a read-only database: SQLite refuses its writes
    "def f(p):\n    uri = p.absolute().as_uri() + '?mode=ro'\n    sqlite3.connect(uri, uri=True, timeout=0.25)",
    "os.write(fd, b'x')", "fh.write('x')", "out.write('x')",   # a descriptor or a stream, not a path
    "os.chmod(p, 0o700)", "fsync_dir(d)",        # permission and durability, not writes
    "p.read_text()", "p.exists()",
    "'os.replace(a, b)'", "# os.replace(a, b)", "'''open(p, \"w\")'''",  # a string and a comment are not code
]


@pytest.mark.parametrize(("source", "expected"), PRIMITIVES)
def test_a_write_primitive_is_found_by_both_readers_with_the_same_label(source, expected):
    imports = "from aew.util import atomic_write, create_exclusive\nfrom aew.engine.store import write_file\n"
    ast_found, text_found = counts(imports + source + "\n")
    assert dict(ast_found) == expected, source
    assert dict(text_found) == expected, source


@pytest.mark.parametrize("source", NOT_WRITES)
def test_what_is_not_a_write_is_found_by_neither_reader(source):
    ast_found, text_found = counts(source + "\n")
    assert (dict(ast_found), dict(text_found)) == ({}, {}), source


def test_a_primitive_called_through_an_alias_is_the_ast_readings_alone_and_pinned_as_such():
    """The asymmetry the two readers have by construction: tokens cannot follow an import alias, so the AST reading
    finds `mv(a, b)` as `os.replace` and the token reading does not. The agreement test over the tree holds the two to
    equal counts, so a tree that used an alias would fail it until this is decided."""
    ast_found, text_found = counts("from os import replace as mv\nmv(a, b)\n")
    assert dict(ast_found) == {"os.replace": 1} and dict(text_found) == {}


PROBES = {
    # the classes of the family's `cannot see` list that are about a primitive: both readers find nothing
    "conditional-callee": "(create_exclusive if x else atomic_write)(p, 'x')",
    "local-name-primitive": "put = atomic_write\nput(p, 'x')",
    "computed-method": "getattr(p, 'write_text')('x')",
    "subprocess": "subprocess.run(['cp', a, b])",
    "other-openers": "codecs.open(p, 'w')",
    "tempfile-in-aew": "tempfile.mkstemp(dir=d)",
    "keyword-target": "a.rename(target=b)",
    "other-session-spelling": "s.write('work/x', 'y')",
    "positional-open-mode": "def f(p, req):\n    OPENER.open(req, timeout=3)",
    "metadata-calls": "os.utime(p)\nos.chmod(p, 0o700)\nfsync_dir(d)",
}
THE_REST = {"cross-function-path", "handler-by-name", "list-and-dict-edits"}  # about a destination or a handler


def test_the_cannot_see_list_has_a_probe_for_each_class_and_nothing_else():
    assert set(PROBES) | THE_REST == {name for name, _ in W.CANNOT_SEE}
    assert len({name for name, _ in W.CANNOT_SEE}) == len(W.CANNOT_SEE)


@pytest.mark.parametrize("name", sorted(PROBES))
def test_what_neither_reader_can_see_is_pinned_by_a_probe_each(name):
    """Each class is missed by both readers, so they agree and the tree check cannot flag it: it is listed on the page
    (from the one tuple the probes read) and pinned here."""
    ast_found, text_found = counts("from aew.util import atomic_write, create_exclusive\nimport subprocess\n"
                                   + PROBES[name] + "\n")
    assert (dict(ast_found), dict(text_found)) == ({}, {}), name


EDITS = {
    "a list extended": "    names = ['a']\n    names.extend(['b'])\n",
    "a list grown with +=": "    names = ['a']\n    names += ['b']\n",
    "a list with an insert": "    names = ['a']\n    names.insert(0, 'b')\n",
}


@pytest.mark.parametrize("edit", EDITS.values(), ids=list(EDITS))
def test_a_local_list_grown_by_extend_plus_equals_or_insert_is_read_as_its_literal_and_pinned_as_such(edit):
    """Review of the placement pull request, F7: the limit is stated on the page (`list-and-dict-edits`) and pinned: the
    elements added that way are not read, and nothing marks the site."""
    a = analysed("def f(aew_root):\n" + edit
                 + "    for n in names:\n        (aew_root / 'state' / n).write_text('x')\n")
    assert sorted(a.writers) == ["state/a"] and not reasons(a)


def test_a_list_argument_a_caller_grows_and_a_dict_key_reassigned_after_its_literal_are_read_as_the_literal():
    grown = analysed("def drop(paths):\n    for p in paths:\n        p.unlink()\n\n"
                     "def f(aew_root):\n    xs = [aew_root / 'state' / 'a']\n"
                     "    xs.extend([aew_root / 'local' / 'b'])\n    drop(xs)\n")
    assert sorted(grown.writers) == ["state/a"] and not reasons(grown)
    for edit in ("unit['record'] = 'work/b.md'", "unit.update(record='work/b.md')"):
        a = analysed("def f(aew_root):\n    unit = {'record': 'work/a.md'}\n    " + edit + "\n"
                     "    (aew_root / unit['record']).write_text('x')\n")
        assert sorted(a.writers) == ["work/a.md"] and not reasons(a), edit


def test_a_path_written_where_it_was_not_built_is_an_unresolved_record_not_a_miss():
    a = analysed("def f(a):\n    (a.run_dir / 'x').write_text('x')\n")
    assert a.writers == {} and any("not a value this reading can follow" in r for r in reasons(a))


def test_the_page_says_each_class_of_what_it_cannot_see_and_names_the_primitives_it_reads():
    a = analysed("REL = 'state/x.yaml'\n\ndef f(aew_root):\n    atomic_write(aew_root / REL, 'x')\n")
    page = W.page(a, W.records_of(a), tuple(sorted(TOP)))
    assert all(text in page for _, text in W.CANNOT_SEE)
    assert all(f"`{label}`" in page for label in W.primitive_labels()) and "`session.write`" in page


def test_a_one_argument_replace_is_a_path_move_and_a_two_argument_one_is_not():
    for source, label in (("a.replace(b)", "Path.replace"), ("a.replace(b, c)", None), ("a.replace(*b)", None),
                          ("a.replace(x=b)", None)):
        found, _ = counts(source + "\n")
        assert (dict(found) == {label: 1}) if label else (dict(found) == {}), source


# ------------------------------------------------------------------------------------------- destinations, resolved

def test_a_constant_joined_to_the_root_is_a_record_and_the_constant_names_it():
    a = analysed("REL = 'state/x.yaml'\n\ndef f(aew_root):\n    atomic_write(aew_root / REL, 'x')\n")
    assert writers_of(a, "state/x.yaml") == [("aew.m", "f", W.DIRECT, ("atomic_write",))]
    assert a.named == {"state/x.yaml": [("aew.m", "REL")]}


def test_a_constant_that_is_not_used_to_build_a_path_does_not_name_it():
    """`named_by` holds constants that are joined, interpolated or passed to a path call; a label that merely holds
    the same text (a key, a state name) does not name the path."""
    a = analysed("LABEL = 'state/x.yaml'\nREL = 'state/x.yaml'\n\n"
                 "def f(aew_root):\n    atomic_write(aew_root / REL, 'x')\n")
    assert a.named == {"state/x.yaml": [("aew.m", "REL")]}


def test_a_computed_segment_is_a_placeholder_and_a_literal_one_is_kept():
    a = analysed("def f(aew_root, wid):\n"
                 "    create_exclusive(aew_root / f'evidence/{wid}/x.md', 'x')\n"
                 "    create_exclusive(aew_root / 'evidence' / wid, 'x')\n")
    assert sorted(a.writers) == ["evidence/{}", "evidence/{}/x.md"]


def test_a_store_transaction_path_is_relative_to_the_root_by_construction():
    a = analysed("def f(session, wid):\n    session.write(f'work/{wid}/done.md', 'x')\n")
    assert writers_of(a, "work/{}/done.md") == [("aew.m", "f", W.STORE_TRANSACTION, ("session.write",))]


def test_a_move_writes_its_destination_and_not_its_source():
    a = analysed("def f(aew_root):\n    tmp = aew_root / 'local' / 'x.tmp'\n"
                 "    os.replace(tmp, aew_root / 'local' / 'x.json')\n")
    assert sorted(a.writers) == ["local/x.json"]


def test_a_sibling_with_a_computed_name_is_the_same_path_so_a_write_protocol_is_one_record():
    """A temporary file named by the process (`f".s.{os.getpid()}.tmp"`) is part of the write protocol of its target."""
    a = analysed("def f(aew_root):\n"
                 "    path = aew_root / 'local' / 's.json'\n"
                 "    tmp = path.with_name(f'.s.{os.getpid()}.tmp')\n"
                 "    tmp.write_text('x')\n"
                 "    os.replace(tmp, path)\n"
                 "    twin = path.with_name(f'.{path.name}.{os.getpid()}.tmp')\n"
                 "    twin.write_text('x')\n")
    assert sorted(a.writers) == ["local/s.json"]
    assert writers_of(a, "local/s.json") == [("aew.m", "f", W.DIRECT, ("Path.write_text", "os.replace"))]


def test_a_sibling_with_a_fixed_name_is_a_file_of_its_own():
    """Review of #254, F2: `with_name("endpoint.lock")`, a fixed `with_suffix`, and the path's own name plus a fixed
    suffix (the turnstile's `.queue`) name files that are not the path they came from."""
    a = analysed("LOCK_NAME = 'endpoint.lock'\n\n"
                 "def f(aew_root):\n"
                 "    locator = aew_root / 'local' / 'operator' / 'endpoint.json'\n"
                 "    locator.with_name(LOCK_NAME).write_text('x')\n"
                 "    locator.with_suffix('.tmp').write_text('x')\n"
                 "    locator.with_stem('endpoint2').write_text('x')\n"
                 "    open(locator.with_name(locator.name + '.queue'), 'a+b')\n")
    assert sorted(a.writers) == ["local/operator/endpoint.json.queue", "local/operator/endpoint.lock",
                                 "local/operator/endpoint.tmp", "local/operator/endpoint2.json"]


def test_a_write_provably_outside_aew_is_a_record_with_its_root_and_a_site_in_both_places_is_two():
    """Placement PR: the sites the page lists as outside `.aew` are records, so the trace need not take them as
    unplaced."""
    a = analysed("def f(aew_root):\n    d = tempfile.mkdtemp()\n    (Path(d) / 'x').write_text('x')\n"
                 "    (aew_root / 'state' / 'y').write_text('y')\n\n"
                 "def g():\n    open(os.devnull, 'w')\n")
    by_key = {r.key: r for r in W.records_of(a)}
    assert by_key["outside:aew.m:f:Path.write_text"].fact == {
        "primitive": "Path.write_text", "mechanism": W.DIRECT, "root": "a temporary directory"}
    assert by_key["outside:aew.m:g:open"].fact["root"] == "the null device"
    assert [w.symbol for w in a.writers["state/y"]] == ["f"], "the same function is a path record too"
    assert not any(k.startswith("unresolved") for k in by_key)


def test_a_site_that_is_outside_in_two_places_names_both_roots():
    """Found by ablation of the pull request: the root is every place the site can write, not the first."""
    a = analysed("def f(flag):\n    p = Path(os.devnull) if flag else Path(tempfile.mkdtemp())\n"
                 "    p.write_text('x')\n")
    [record] = [r for r in W.records_of(a) if r.key.startswith("outside:")]
    assert record.fact["root"] == "a temporary directory; the null device"  # type: ignore[index]


def test_the_stores_apply_step_is_the_write_mechanism_and_not_a_writer():
    """Placement PR: `ControlStore._apply` writes what a transaction staged (data from the redo record); the staging
    sites are the writers. Another function of the store that writes a path of its own is a writer."""
    store = ("def write_file(store, path, data):\n    pass\n\n"
             "class ControlStore:\n    def _abs(self, rel):\n        return self.root / rel\n\n"
             "    def _apply(self, staged):\n        for w in staged:\n"
             "            write_file(self.store_dir, self._abs(w['path']), w['content'])\n\n"
             "    def log(self, aew_root):\n        write_file(aew_root, aew_root / 'state' / 'log', 'x')\n")
    a = analysed("pass\n", extra={"aew.engine.store": store})
    assert sorted(a.writers) == ["state/log"] and a.unresolved == {}
    assert [w.symbol for w in a.writers["state/log"]] == ["ControlStore.log"]


def test_a_sibling_named_from_the_paths_own_name_suffix_or_stem_with_a_fixed_end_is_a_file_of_its_own():
    """Quick check of #254, P2: the f-string and `.suffix +` spellings of the forms the fixed-name rule already has."""
    a = analysed("def f(aew_root):\n"
                 "    p = aew_root / 'local' / 'operator' / 'endpoint.json'\n"
                 "    open(p.with_name(f'{p.name}.queue'), 'a+b')\n"
                 "    p.with_suffix(p.suffix + '.bak').write_text('x')\n"
                 "    p.with_suffix(f'{p.suffix}.old').write_text('x')\n"
                 "    p.with_stem(p.stem + '2').write_text('x')\n")
    assert sorted(a.writers) == ["local/operator/endpoint.json.bak", "local/operator/endpoint.json.old",
                                 "local/operator/endpoint.json.queue", "local/operator/endpoint2.json"]


def test_many_own_name_siblings_are_each_a_record_whatever_the_allocator_does():
    """The fixed end of an own-name sibling is a node the evaluator makes; its memo is keyed by node id, so a node freed
    early lets a later one be answered with the earlier one's value (found by a flaky ablation: 15 of 200 records were
    lost). The nodes are kept."""
    n = 200
    src = "def f(aew_root):\n    p = aew_root / 'local' / 'endpoint.json'\n" + "".join(
        f"    p.with_name(f'{{p.name}}.s{i}').write_text('x')\n" for i in range(n))
    a = analysed(src)
    assert sorted(a.writers) == sorted(f"local/endpoint.json.s{i}" for i in range(n))


def test_a_sibling_named_by_a_value_that_is_neither_fixed_nor_made_by_the_process_cannot_be_placed():
    """Quick check of #254, P2: a name held in a parameter used to fold into the path it came from, which hid a file of
    its own. One built from the process (through a local name too) is still the write protocol of its path."""
    a = analysed("def f(aew_root, name):\n    p = aew_root / 'local' / 's.json'\n"
                 "    p.with_name(name).write_text('x')\n")
    assert a.writers == {} and any("neither fixed nor made by the process" in r for r in reasons(a))
    b = analysed("def f(aew_root):\n    p = aew_root / 'local' / 's.json'\n    suffix = f'.{os.getpid()}.tmp'\n"
                 "    p.with_name(p.name + suffix).write_text('x')\n")
    assert sorted(b.writers) == ["local/s.json"] and b.unresolved == {}


def test_the_page_states_the_rule_for_siblings():
    a = analysed("def f(aew_root):\n    (aew_root / 'local' / 'x').write_text('x')\n")
    assert "A sibling of a path" in W.page(a, W.records_of(a), tuple(sorted(TOP)))


def test_a_with_statements_implicit_calls_are_not_followed_and_an_explicit_call_is():
    """Review of #258, F1: the limit the reach states and the page names. `with Lock():` runs `Lock.__enter__`, which
    no call names; `Lock().__enter__()` is a call."""
    src = ("def lock_write(aew_root):\n    (aew_root / 'local' / 'l').write_text('x')\n\n"
           "class Lock:\n    def __enter__(self):\n        lock_write(None)\n        return self\n\n"
           "    def __exit__(self, *a):\n        pass\n\n"
           "def by_with():\n    with Lock():\n        pass\n\n"
           "def by_name():\n    Lock().__enter__()\n\n"
           "def main():\n    by_with()\n\ndef main2():\n    by_name()\n")
    a = analysed(src, roots={("aew.m", "main"): {"aew.harness.supervisor"}, ("aew.m", "main2"): {"aew.stg02.server"}})
    assert a.reach[("aew.m", "lock_write")] == {"aew.stg02.server"}
    assert ("aew.m", "Lock.__enter__") not in {k for k, v in a.reach.items() if "aew.harness.supervisor" in v}


def test_the_page_states_the_with_limit_and_names_its_live_case():
    a = analysed("def f(aew_root):\n    (aew_root / 'local' / 'x').write_text('x')\n")
    page = W.page(a, W.records_of(a), tuple(sorted(TOP)))
    assert "`with` statement's implicit `__enter__` and `__exit__` calls are not followed" in page
    assert f"`{W.WITH_CASE[0]}:{W.WITH_CASE[1]}`" in page and all(f"`{key}`" in page for key in W.WITH_CASE[2])
    assert ("a write whose destination is not placed (the unresolved records) carries no role reach and is not "
            "checked") in page, "the designer's stated limit: the unresolved records are not checked"


def test_a_sibling_of_a_path_that_is_a_parameter_follows_every_path_the_callers_pass():
    a = analysed("class Lock:\n    def __init__(self, path):\n        self.path = path\n"
                 "    def open_queue(self):\n        open(self.path.with_name(self.path.name + '.queue'), 'a+b')\n\n"
                 "def f(aew_root):\n    Lock(aew_root / 'local' / 'a.lock').open_queue()\n"
                 "    Lock(aew_root / 'local' / 'b.lock').open_queue()\n")
    assert sorted(a.writers) == ["local/a.lock.queue", "local/b.lock.queue"]


def test_a_path_that_joins_the_dot_aew_directory_is_the_root_whatever_the_left_side_is():
    a = analysed("def f(repo_root):\n    (repo_root / '.aew' / 'state' / 'x').write_text('x')\n")
    assert sorted(a.writers) == ["state/x"] and a.outside == {}


def test_the_parent_of_the_dot_aew_directory_is_the_repository_not_the_root():
    """Review of #254, N1: `aew_root.parent / "state"` is a path in the repository's tree, not a record under `.aew`."""
    a = analysed("def f(aew_root):\n    (aew_root.parent / 'state' / 'x').write_text('x')\n")
    assert a.writers == {} and "the repository's working tree" in a.outside


def test_the_repositorys_own_tree_is_outside_and_listed_not_a_record():
    a = analysed("def f(repo_root):\n    (repo_root / 'src' / 'x').write_text('x')\n")
    assert a.writers == {} and "the repository's working tree" in a.outside


@pytest.mark.parametrize(("source", "why"), [
    ("def f():\n    d = tempfile.mkdtemp()\n    (Path(d) / 'x').write_text('x')\n", "a temporary directory"),
    ("def f():\n    open(os.devnull, 'w')\n", "the null device"),
    ("def f():\n    os.open('/dev/tty', os.O_WRONLY)\n", "an absolute path"),
    ("def f():\n    open('CONOUT$', 'w')\n", "the Windows console"),
    ("def f():\n    sqlite3.connect(':memory:')\n", "an in-memory database"),
])
def test_a_destination_provably_outside_aew_is_listed_and_is_no_record_and_no_gap(source, why):
    a = analysed(source)
    assert why in a.outside and a.writers == {} and a.unresolved == {}


def test_a_value_flows_through_assignments_parameters_and_a_helper_that_builds_the_path():
    a = analysed("def build(wid):\n    return f'work/{wid}/x.md'\n\n"
                 "def _put(path):\n    path.write_text('x')\n\n"
                 "def f(aew_root, wid):\n    _put(aew_root / build(wid))\n")
    assert writers_of(a, "work/{}/x.md") == [("aew.m", "_put", W.DIRECT, ("Path.write_text",))]


def test_a_self_attribute_takes_the_argument_of_every_construction():
    a = analysed("class Log:\n    def __init__(self, path):\n        self.path = path\n"
                 "    def add(self):\n        self.path.write_text('x')\n\n"
                 "def f(aew_root):\n    Log(aew_root / 'local' / 'log').add()\n")
    assert writers_of(a, "local/log") == [("aew.m", "Log.add", W.DIRECT, ("Path.write_text",))]


def test_a_dataclass_field_is_the_constructors_argument_and_a_base_class_attribute_is_inherited():
    a = analysed("from dataclasses import dataclass\n\n"
                 "@dataclass\nclass Run:\n    run_dir: Path\n\n"
                 "class Base:\n    def __init__(self, d):\n        self.d = d\n\n"
                 "class Sub(Base):\n    def go(self):\n        (self.d / 'a').write_text('x')\n\n"
                 "def g(r: Run):\n    (r.run_dir / 'b').write_text('x')\n\n"
                 "def f(aew_root):\n    Sub(aew_root / 'local' / 'sub').go()\n    g(Run(aew_root / 'local' / 'run'))\n")
    assert sorted(a.writers) == ["local/run/b", "local/sub/a"]


def test_a_loop_over_a_directorys_entries_or_a_mappings_keys_takes_them_as_the_path():
    a = analysed("def f(aew_root):\n    for p in (aew_root / 'state').iterdir():\n        p.unlink()\n\n"
                 "def put(root, files):\n    for rel, text in files.items():\n        (root / rel).write_text(text)\n\n"
                 "def g(aew_root):\n    put(aew_root, {'local/a.md': 'x', 'work/b.md': 'y'})\n")
    assert sorted(a.writers) == ["local/a.md", "state/{}", "work/b.md"]


def test_a_method_of_a_receiver_whose_class_is_evident_is_followed_and_one_of_an_unknown_class_is_not():
    a = analysed("class Box:\n    def put(self, aew_root):\n        (aew_root / 'local' / 'b').write_text('x')\n\n"
                 "def make() -> Box:\n    return Box()\n\n"
                 "def f(aew_root, other):\n    make().put(aew_root)\n    other.put(aew_root)\n",
                 roots={("aew.m", "f"): {"aew"}})
    assert a.reach[("aew.m", "Box.put")] == {"aew"}
    assert W.records_of(a)[0].fact["writers"][0]["entry_points"] == ["aew"]  # type: ignore[index]


def test_a_function_annotated_with_a_class_types_its_result_even_when_its_returns_do_not_show_one():
    a = analysed("class Box:\n    def put(self, aew_root):\n        (aew_root / 'local' / 'b').write_text('x')\n\n"
                 "def make(registry) -> Box:\n    return registry.get('box')\n\n"
                 "def main(aew_root, registry):\n    make(registry).put(aew_root)\n",
                 roots={("aew.m", "main"): {"aew"}})
    assert a.reach[("aew.m", "Box.put")] == {"aew"}
    unannotated = ("class Box:\n    def put(self, aew_root):\n        pass\n\n"
                   "def make(registry):\n    return registry.get('box')\n\n"
                   "def main(aew_root, registry):\n    make(registry).put(aew_root)\n")
    bare = analysed(unannotated, roots={("aew.m", "main"): {"aew"}})
    assert ("aew.m", "Box.put") not in bare.reach, "without the annotation nothing types the result"


def test_the_caps_on_callers_and_on_values_make_a_name_unknown_rather_than_slow_or_wrong():
    callers = ("def put(path):\n    path.write_text('x')\n\n"
               + "".join(f"def c{i}(aew_root):\n    put(aew_root / 'local' / 'f{i}')\n\n"
                         for i in range(F.CALLERS + 1)))
    a = analysed(callers)
    assert a.writers == {} and any(f"more than {F.CALLERS} call sites" in r and cap_text("CALLERS") in r
                                   for r in reasons(a))
    values = ("def f(aew_root, n):\n"
              + "".join(f"    if n == {i}:\n        p = aew_root / 'local' / 'v{i}'\n" for i in range(F.VALUES + 1))
              + "    p.write_text('x')\n")
    b = analysed(values)
    assert b.writers == {} and any(f"more than {F.VALUES} possible values" in r for r in reasons(b))


def chained(n):
    src = "def h0(p):\n    p.write_text('x')\n\n" + "".join(f"def h{k}(p):\n    h{k - 1}(p)\n\n" for k in range(1, n))
    return src + f"def top(aew_root):\n    h{n - 1}(aew_root / 'local' / 'd')\n"


def test_a_parameter_passed_down_more_calls_than_the_depth_limit_is_unknown_and_one_within_it_is_placed():
    assert sorted(analysed(chained(3)).writers) == ["local/d"]
    deep = analysed(chained(F.DEPTH + 2))
    assert deep.writers == {} and any(f"resolution depth limit: more than {F.DEPTH} calls or parameters" in r
                                      and cap_text("DEPTH") in r for r in reasons(deep))


# -------------------------------------------------------------------------------------------------------- the caps
# The designer's rule (workspace e350605): past a cap the reading gives a marked item or fails the check, never silence,
# with one planted case per kind of cap. The value, caller and depth caps mark the unresolved write; the typing depth
# marks the writer that only it could reach; the parser reader's two caps mark the registration (the roles module's
# tests). The keys of a mapping parameter read the first callers only until the cap was made to mark (review of the cap
# sweep): the case below is that one.

def keyed(n: int) -> str:
    calls = "".join(f"def c{i}(aew_root):\n    put(aew_root, {{'local/a{i}': 'x'}})\n\n" for i in range(n))
    put = ("def put(aew_root, files):\n    for rel, text in files.items():\n"
           "        (aew_root / rel).write_text(text)\n\n")
    return put + calls


def test_the_keys_of_a_mapping_passed_from_more_call_sites_than_the_cap_are_unknown_and_not_the_first_few():
    assert sorted(analysed(keyed(F.CALLERS)).writers) == sorted(f"local/a{i}" for i in range(F.CALLERS))  # at the cap
    over = analysed(keyed(F.CALLERS + 1))
    assert over.writers == {}, "a partial answer that looks complete is the silence the cap must not make"
    assert [site for site in over.unresolved] == [("aew.m", "put", "Path.write_text")], "the site is marked"


def callbacks(n: int) -> str:
    """`run(aew_root, render)` writes a file for each key of what `render()` returns; `n` functions pass it `views`."""
    calls = "".join(f"def c{i}(aew_root):\n    run(aew_root, views)\n\n" for i in range(n))
    return ("def views():\n    return {'state/A.md': 'a'}\n\n"
            "def run(aew_root, render):\n    for rel, text in render().items():\n"
            "        (aew_root / rel).write_text(text)\n\n" + calls)


def callback_chain(links: int) -> str:
    """The callback is handed down `links` functions before `run` calls it."""
    src = ("def views():\n    return {'state/A.md': 'a'}\n\n"
           "def h0(aew_root, render):\n    for rel, text in render().items():\n"
           "        (aew_root / rel).write_text(text)\n\n")
    src += "".join(f"def h{k}(aew_root, render):\n    h{k - 1}(aew_root, render)\n\n" for k in range(1, links))
    return src + f"def top(aew_root):\n    h{links - 1}(aew_root, views)\n"


def test_the_callbacks_a_parameter_names_are_unknown_past_the_call_site_cap_and_past_the_depth_cap():
    assert sorted(analysed(callbacks(F.CALLERS)).writers) == ["state/A.md"]
    over = analysed(callbacks(F.CALLERS + 1))
    assert over.writers == {} and list(over.unresolved) == [("aew.m", "run", "Path.write_text")], "the site is marked"
    assert sorted(analysed(callback_chain(2)).writers) == ["state/A.md"]
    deep = analysed(callback_chain(F.DEPTH + 2))
    assert deep.writers == {} and list(deep.unresolved) == [("aew.m", "h0", "Path.write_text")], "the site is marked"
    # a callback reached by a short route and by one past the depth cap: the short one alone would look complete
    both = analysed(callback_chain(F.DEPTH + 2) + "def direct(aew_root):\n    h0(aew_root, views)\n")
    assert both.writers == {} and list(both.unresolved) == [("aew.m", "h0", "Path.write_text")]


def typed_chain(links: int) -> str:
    """`L0().nxt().nxt()...put(aew_root)`: each link's class is known only by the previous link's result annotation."""
    src = "".join(f"class L{k}:\n    def nxt(self) -> L{k + 1}:\n        return L{k + 1}()\n\n" for k in range(links))
    src += f"class L{links}:\n    def put(self, aew_root):\n        (aew_root / 'local' / 'end').write_text('x')\n\n"
    return src + "def main(aew_root):\n    L0()" + ".nxt()" * links + ".put(aew_root)\n"


def named_chain(links: int) -> str:
    """The same, through local names: `r1 = r0.nxt()`, `r2 = r1.nxt()`, ... `rN.put(aew_root)`."""
    src = "".join(f"class L{k}:\n    def nxt(self) -> L{k + 1}:\n        return L{k + 1}()\n\n" for k in range(links))
    src += f"class L{links}:\n    def put(self, aew_root):\n        (aew_root / 'local' / 'end').write_text('x')\n\n"
    body = "    r0 = L0()\n" + "".join(f"    r{i} = r{i - 1}.nxt()\n" for i in range(1, links + 1))
    return src + "def main(aew_root):\n" + body + f"    r{links}.put(aew_root)\n"


def attribute_chain(hops: int) -> str:
    """`self.a1.a2...aN.take(root)`: each attribute is an object of the next class, `take` returns a lock."""
    src = "class T:\n    def take(self, root):\n        return FileLock(root / 'local' / 't.lock')\n\n"
    for k in range(hops - 1, 0, -1):  # A_k holds attribute a_{k+1}: an object of the next class, the last a T
        held = "T()" if k + 1 == hops else f"A{k + 1}()"
        src += f"class A{k}:\n    def __init__(self):\n        self.a{k + 1} = {held}\n\n"
    path = "self.a1" + "".join(f".a{k}" for k in range(2, hops + 1))
    first = "T()" if hops == 1 else "A1()"
    run = f"    def run(self, root):\n        {path}.take(root)\n"
    return src + f"class M:\n    def __init__(self):\n        self.a1 = {first}\n" + run


def attribute_chain_from_a_local(hops: int) -> str:
    """`m = M(); m.a1.a2...aN.take(root)`: the same chain, rooted at a local name instead of `self`."""
    src = attribute_chain(hops).split("    def run(self, root):")[0]
    path = "m.a1" + "".join(f".a{k}" for k in range(2, hops + 1))
    return src + f"\ndef main(root):\n    m = M()\n    {path}.take(root)\n"


def returned_chain(links: int) -> str:
    """`fN().put(aew_root)` where `fN` returns `fN-1()` ... returns `K()`: no annotation names the class."""
    src = "class K:\n    def put(self, aew_root):\n        (aew_root / 'local' / 'k').write_text('x')\n\n"
    src += "def f0():\n    return K()\n\n" + "".join(f"def f{i}():\n    return f{i - 1}()\n\n" for i in range(1, links))
    return src + f"def main(aew_root):\n    f{links - 1}().put(aew_root)\n"


@pytest.fixture
def typing_cap(monkeypatch):
    """A small cap, so a planted chain one past it is a few lines: the rule is the same at any number."""
    monkeypatch.setattr(F, "TYPING_DEPTH", 3)
    return 3


def edges(source: str) -> set[tuple[str, str]]:
    """The functions some call statically names, as the program indexes them."""
    return set(program({"aew.m": HEAD + source}).callers)


def fails_naming_the_typing_cap(source: str) -> str:
    with pytest.raises(C.ReferenceError) as refused:
        program({"aew.m": HEAD + source})
    return str(refused.value)


# A receiver typed through more receivers than `TYPING_DEPTH` would be a call edge dropped as if the receiver were
# unknown, and an edge can carry no mark, so the reading fails where the cap binds (addendum 7); the three shapes are
# the three places it counts (nested calls, named receivers and attribute hops, the class a function returns).

def test_receivers_typed_through_calls_to_the_cap_are_followed_and_one_more_fails_the_reading(typing_cap):
    assert ("aew.m", f"L{typing_cap - 1}.put") in edges(typed_chain(typing_cap - 1))
    said = fails_naming_the_typing_cap(typed_chain(typing_cap))
    assert cap_text("TYPING_DEPTH") in said and f"more than {typing_cap} receivers" in said


def test_receivers_typed_through_local_names_to_the_cap_are_followed_and_one_more_fails_the_reading(typing_cap):
    assert ("aew.m", "L1.put") in edges(named_chain(1))
    assert cap_text("TYPING_DEPTH") in fails_naming_the_typing_cap(named_chain(2))


def test_attributes_typed_to_the_cap_are_followed_and_one_hop_more_fails_the_reading(typing_cap):
    assert ("aew.m", "T.take") in edges(attribute_chain(typing_cap))
    said = fails_naming_the_typing_cap(attribute_chain(typing_cap + 1))
    assert cap_text("TYPING_DEPTH") in said and f"more than {typing_cap} hops" in said


def test_a_local_that_roots_a_chain_of_attributes_is_one_more_hop_and_past_the_cap_fails_the_reading(typing_cap):
    """Review of #267, Q-2: the local name is a hop of its own (the `_level` of the Name branch of `receiver_class`)."""
    assert ("aew.m", "T.take") in edges(attribute_chain_from_a_local(typing_cap - 1))
    said = fails_naming_the_typing_cap(attribute_chain_from_a_local(typing_cap))
    assert cap_text("TYPING_DEPTH") in said and f"more than {typing_cap} hops" in said


def test_a_class_a_function_returns_through_calls_to_the_cap_is_followed_and_one_more_fails_the_reading(typing_cap):
    assert ("aew.m", "K.put") in edges(returned_chain(typing_cap))
    assert cap_text("TYPING_DEPTH") in fails_naming_the_typing_cap(returned_chain(typing_cap + 1))


STEP = "class L:\n    def step(self):\n        return L()\n\n"


def held(init: str) -> str:
    """`M.run` calls `self.nxt.step()`; ``init`` is what `__init__` assigns."""
    return (STEP + "class M:\n    def __init__(self):\n" + "".join(f"        {line}\n" for line in init.split(";"))
            + "    def run(self):\n        self.nxt.step()\n")


def locals_of(body: str) -> str:
    return STEP + "def main(aew_root):\n" + "".join(f"    {line}\n" for line in body.split(";"))


# Each cycle with the same code typed (the control: the call is an edge), so that a cycle that is not an edge is the
# cycle's doing. A cycle is unknown, and it is not the cap's: three checks stop it (`_enter_typing` for a call receiver,
# `receiver_class` for an attribute and for a local name), and every one is planted (review of #267, Q-2).
TYPING_CYCLES = {
    "an attribute assigned itself": (held("self.nxt = self.nxt"), held("self.nxt = L()")),
    "two attributes assigned each other": (held("self.nxt = self.b;self.b = self.nxt"),
                                           held("self.nxt = self.b;self.b = L()")),
    "an attribute assigned the result of a call on itself": (held("self.nxt = L();self.nxt = self.nxt.step()"),
                                                             held("self.nxt = L()")),
    "a local used before it is assigned": (locals_of("a = a.step();a.step()"), locals_of("a = L();a.step()")),
    "a local assigned a call on itself": (locals_of("cur = L();cur = cur.step();cur.step()"),
                                          locals_of("cur = L();cur.step()")),
}


@pytest.mark.parametrize("name", sorted(TYPING_CYCLES))
def test_a_receiver_whose_typing_needs_itself_is_unknown_and_is_not_the_caps(typing_cap, name):
    cycle, typed = TYPING_CYCLES[name]
    assert ("aew.m", "L.step") in edges(typed), "the same code typed is a call edge"
    assert ("aew.m", "L.step") not in edges(cycle), "a cycle is not typed, and the reading does not fail for it"


def test_a_cap_reason_names_the_cap_and_a_value_set_past_it_is_all_or_nothing():
    values = ("def f(aew_root, n):\n"
              + "".join(f"    if n == {i}:\n        p = aew_root / 'local' / 'v{i}'\n" for i in range(F.VALUES + 1))
              + "    p.write_text('x')\n")
    over = analysed(values)
    assert over.writers == {}, "not the first VALUES of them: the set is unknown, and the site is an unresolved write"
    named = f"more than {F.VALUES} possible values of one expression {cap_text('VALUES')}"
    assert any(named in r for r in reasons(over))


# --------------------------------------------------------------------- a capped value keeps its reason (addendum 6)
# A join, a sum or a format turns an unknown part into a computed one, so a site a cap stopped would read "computed"
# where the cause is the cap, and a reader would take it for a genuinely dynamic path. The reason of a value a cap
# stopped names the cap, its number and its source (read from `caps()`), takes precedence over a later "computed", and
# is stated beside it where the site is both.

COMPUTED = "first directory or file name is computed"


def many(body: str, n: int | None = None) -> str:
    """A name that takes more values than `VALUES` allows, then `body`, which uses it."""
    n = F.VALUES + 1 if n is None else n
    names = "".join(f"    if n == {i}:\n        name = 'v{i}'\n" for i in range(n))
    return "def f(aew_root, n):\n    other = os.environ['X']\n" + names + body


CAPPED_JOINS = {
    "a tail": "    (aew_root / 'state' / name).write_text('x')\n",
    "the first segment": "    (aew_root / name).write_text('x')\n",
}


@pytest.mark.parametrize("body", CAPPED_JOINS.values(), ids=list(CAPPED_JOINS))
def test_a_part_a_cap_stopped_keeps_the_caps_reason_through_a_join_and_is_not_called_computed(body):
    a = analysed(many(body))
    assert a.writers == {}, "not a record with a computed segment: nothing is known of the part"
    [reason] = reasons(a)
    assert f"more than {F.VALUES} possible values" in reason and cap_text("VALUES") in reason
    assert "computed" not in reason


def test_a_part_a_cap_stopped_after_a_computed_one_states_both_in_one_reason():
    a = analysed(many("    (aew_root / other / name).write_text('x')\n"))
    [reason] = reasons(a)
    assert cap_text("VALUES") in reason and "the path before it is also computed" in reason


PIECES = {
    "a sum": "    (aew_root / ('x' + name)).write_text('x')\n",
    "an f-string": "    (aew_root / f'{name}.md').write_text('x')\n",
}


@pytest.mark.parametrize("body", PIECES.values(), ids=list(PIECES))
def test_a_site_both_capped_and_computed_states_the_cap_beside_the_computed_segment(body):
    a = analysed(many(body))
    assert a.writers == {}
    [reason] = reasons(a)
    assert cap_text("VALUES") in reason and COMPUTED in reason


def test_a_sibling_named_by_a_value_a_cap_stopped_states_the_cap_beside_the_sibling_it_cannot_place():
    a = analysed(many("    p = aew_root / 'local' / 'a'\n    p.with_name(name).write_text('x')\n"))
    assert a.writers == {}
    [reason] = reasons(a)
    assert cap_text("VALUES") in reason and "neither fixed nor made by the process" in reason


def alternatives(n: int) -> str:
    names = "".join(f"    if n == {i}:\n        kind = 'k{i}'\n" for i in range(n))
    return "def f(aew_root, n):\n" + names + "    (aew_root / 'state' / f'{kind}.md').write_text('x')\n"


def test_an_f_string_piece_with_more_alternatives_than_the_limit_is_marked_with_the_cap_beside_its_coarser_path():
    at = analysed(alternatives(F.FSTRING_LIMIT))
    assert sorted(at.writers) == sorted(f"state/k{i}.md" for i in range(F.FSTRING_LIMIT)) and not reasons(at)
    over = analysed(alternatives(F.FSTRING_LIMIT + 1))
    assert sorted(over.writers) == ["state/{}.md"], "the coarser path is still a record"
    [reason] = reasons(over)
    assert f"more than {F.FSTRING_LIMIT} alternatives of one f-string piece" in reason
    assert cap_text("FSTRING_LIMIT") in reason


def named_through(links: int) -> str:
    """`p.with_name(n)` where `n` is made by the process, `links` assignments back: `n0 = os.getpid()`, `n1 = n0`..."""
    chain = "".join(f"    n{i} = n{i - 1}\n" for i in range(1, links))
    return ("def f(aew_root):\n    p = aew_root / 'local' / 'a'\n    n0 = os.getpid()\n" + chain
            + f"    p.with_name(n{links - 1}).write_text('x')\n")


def test_a_sibling_named_through_more_assignments_than_the_cap_is_unresolved_and_the_reason_names_the_cap():
    within = analysed(named_through(F.ASSIGNMENT_DEPTH))
    assert sorted(within.writers) == ["local/a"], "made by the process, so a temporary of its path"
    over = analysed(named_through(F.ASSIGNMENT_DEPTH + 1))
    assert over.writers == {}
    [reason] = reasons(over)
    assert f"more than {F.ASSIGNMENT_DEPTH} assignments deep" in reason and cap_text("ASSIGNMENT_DEPTH") in reason
    assert "neither fixed nor made by the process" in reason, "and the sibling is still unplaced: both are stated"


def hierarchy(classes: int) -> Any:
    src = "class B0:\n    pass\n\n" + "".join(f"class B{i}(B{i - 1}):\n    pass\n\n" for i in range(1, classes))
    return program({"aew.m": src})


def test_the_bases_of_a_class_are_followed_to_the_cap_and_a_hierarchy_one_level_deeper_is_refused():
    """Addendum 7: a list of classes can carry no mark, so the arm past `MRO_DEPTH` is that the reading fails, naming
    the cap, its source and its bound (the headroom test only warns before the tree gets there)."""
    at = hierarchy(F.MRO_DEPTH + 1)  # the class and MRO_DEPTH bases
    chain = [cls for _, cls in at.mro(at.modules["aew.m"], f"B{F.MRO_DEPTH}")]
    assert chain == [f"B{F.MRO_DEPTH - i}" for i in range(F.MRO_DEPTH + 1)] and chain[-1] == "B0"
    over = hierarchy(F.MRO_DEPTH + 2)
    with pytest.raises(C.ReferenceError) as refused:
        over.mro(over.modules["aew.m"], f"B{F.MRO_DEPTH + 1}")
    assert cap_text("MRO_DEPTH") in str(refused.value) and f"more than {F.MRO_DEPTH} levels deep" in str(refused.value)
    assert "aew.m.B1" in str(refused.value), "it names the class whose bases are cut"


def test_every_cap_takes_exactly_one_of_the_two_arms_and_the_page_names_it():
    caps = (*F.caps(), *K.caps())
    assert {cap.arm for cap in caps} == {F.MARKED, F.FAILS}
    failing = ["writers_flow.MRO_DEPTH", "writers_flow.TYPING_DEPTH"]  # a list of classes, a call edge: no item to mark
    assert sorted(cap.name for cap in caps if cap.arm == F.FAILS) == sorted(failing)


def peaks_of(source: str) -> dict[str, int]:
    with F.measuring() as peaks:
        analysed(source)
    return dict(peaks)


def test_the_figures_the_page_prints_for_a_measured_cap_are_what_a_planted_source_needs():
    """What the tree tests hold each measured cap to (twice the figure): the figure is the planted source's own."""
    assert peaks_of(alternatives(5))["alternatives"] == 5
    assert peaks_of(many("    (aew_root / 'state' / name).write_text('x')\n", 7))["values"] == 7
    assert peaks_of(named_through(3))["assignments"] == 3
    assert peaks_of(named_through(F.ASSIGNMENT_DEPTH + 1))["assignments"] == F.ASSIGNMENT_DEPTH + 1, "one past: cut"
    assert 0 < peaks_of(chained(3))["depth"] < peaks_of(chained(6))["depth"] <= F.DEPTH
    prog = program({"aew.m": "class B0:\n    pass\n\n" + "".join(f"class B{i}(B{i - 1}):\n    pass\n\n"
                                                                  for i in range(1, 5))})
    with F.measuring() as bases:
        prog.mro(prog.modules["aew.m"], "B4")
    assert bases["mro"] == 4
    with F.measuring() as quiet:
        pass
    assert quiet == dict.fromkeys(F.MEASURED, 0), "a block that follows nothing measures nothing"


def dict_chain(links: int) -> str:
    """`d_k()['a']` where each function returns the next one's dict, beside a placed alternative."""
    src = "def d0():\n    return {'a': 'x'}\n\n"
    src += "".join(f"def d{k}():\n    return d{k - 1}()\n\n" for k in range(1, links))
    return src + (f"def use(aew_root):\n    rel = 'fixed'\n    rel = d{links - 1}()['a']\n"
                  "    (aew_root / 'local' / rel).write_text('x')\n")


def test_a_dict_returned_through_more_calls_than_the_depth_cap_is_marked_with_the_cap_and_not_a_computed_segment():
    """Review of #267, C-2: the cut read as "not a dict literal", then as a computed segment (`local/{}`), no reason."""
    assert sorted(analysed(dict_chain(F.DEPTH - 2)).writers) == ["local/fixed", "local/x"]
    deep = analysed(dict_chain(F.DEPTH + 2))
    assert sorted(deep.writers) == ["local/fixed"] and kinds_of(deep) == {"DEPTH"}
    assert not any("not a dict literal" in r for r in reasons(deep))


def value_chain(links: int) -> str:
    src = "def v0(root):\n    return root / 'local' / 'x'\n\n"
    src += "".join(f"def v{k}(root):\n    return v{k - 1}(root)\n\n" for k in range(1, links))
    return src + (f"def use(aew_root):\n    p = aew_root / 'local' / 'fixed'\n    p = v{links - 1}(aew_root)\n"
                  "    p.write_text('x')\n")


def test_the_value_a_call_returns_through_more_calls_than_the_depth_cap_is_marked_with_the_cap(monkeypatch):
    monkeypatch.setattr(F, "DEPTH", 6)  # the receiver of `p.write_text` is typed through the chain too: stay under
    assert sorted(analysed(value_chain(3)).writers) == ["local/fixed", "local/x"]
    deep = analysed(value_chain(F.DEPTH + 2))
    assert sorted(deep.writers) == ["local/fixed"] and kinds_of(deep) == {"DEPTH"}


def exactly_callers(sites: int) -> str:
    return ("def put(path):\n    path.write_text('x')\n\n"
            + "".join(f"def c{i}(aew_root):\n    put(aew_root / 'local' / 'f{i}')\n\n" for i in range(sites)))


def test_exactly_the_call_site_cap_is_read_and_one_more_is_not():
    at = analysed(exactly_callers(F.CALLERS))
    assert sorted(at.writers) == sorted(f"local/f{i}" for i in range(F.CALLERS)) and not reasons(at)
    assert kinds_of(analysed(exactly_callers(F.CALLERS + 1))) == {"CALLERS"}


def test_exactly_the_value_cap_is_read_and_one_more_is_not():
    body = "    (aew_root / 'state' / name).write_text('x')\n"
    at = analysed(many(body, F.VALUES))
    assert len(at.writers) == F.VALUES and not reasons(at)
    assert kinds_of(analysed(many(body, F.VALUES + 1))) == {"VALUES"}


def test_the_depth_figure_of_a_chain_is_its_length_plus_one():
    for links in (1, 4, 10):
        assert peaks_of(chained(links))["depth"] == links + 1, links


def test_every_cap_reason_comes_from_cap_reason_and_is_told_by_is_cap():
    for cap in F.caps():
        name = cap.name.removeprefix("writers_flow.")
        text = F.cap_reason(name, "something was cut")
        assert F.is_cap(text) and text == f"something was cut {cap_text(name)}"
    assert not F.is_cap("a loop variable over `names`, a list this reading cannot read")
    assert F.cap_unknowns({F.Val(F.UNK, F.cap_reason("DEPTH", "x")), F.Val(F.UNK, "y"), F.Val(F.STR, "z")}) == {
        F.Val(F.UNK, F.cap_reason("DEPTH", "x"))}


# One planted case per site that a cap can stop, each with a union (a placed alternative beside the capped one) so a
# site that went silent shows as a lost mark and not as a different answer (review of the placement pull request, F4).

def kinds_of(a: Any) -> set[str]:
    """The caps the reasons of the unresolved writes name."""
    return {c.name.removeprefix("writers_flow.") for c in F.caps() if any(cap_text(c.name.split(".")[1]) in r
                                                                         for r in reasons(a))}


def loop_over_param(sites: int) -> str:
    calls = "".join(f"def c{i}(aew_root):\n    run(aew_root, ['a{i}'])\n\n" for i in range(sites))
    return ("def run(aew_root, names):\n    pick = 'fixed'\n    for pick in names:\n        pass\n"
            "    (aew_root / 'local' / pick).write_text('x')\n\n" + calls)


def test_a_loop_over_a_list_parameter_with_more_call_sites_than_the_cap_is_marked_and_names_the_cap(monkeypatch):
    # each call site adds a value of `pick`, so the values cap is lifted clear of it: the call-site cap is the one met
    monkeypatch.setattr(F, "VALUES", 4 * F.CALLERS)
    at = analysed(loop_over_param(F.CALLERS))
    assert "local/fixed" in at.writers and "local/a0" in at.writers and not reasons(at)
    over = analysed(loop_over_param(F.CALLERS + 1))
    assert sorted(over.writers) == ["local/fixed"], "the first few would be a partial answer that looks complete"
    assert kinds_of(over) == {"CALLERS"}
    assert any(f"more than {F.CALLERS} call sites" in r for r in reasons(over))


def list_chain(links: int) -> str:
    src = ("def h0(aew_root, names):\n    pick = 'fixed'\n    for pick in names:\n        pass\n"
           "    (aew_root / 'local' / pick).write_text('x')\n\n")
    src += "".join(f"def h{k}(aew_root, names):\n    h{k - 1}(aew_root, names)\n\n" for k in range(1, links))
    return src + f"def top(aew_root):\n    h{links - 1}(aew_root, ['a'])\n"


def test_a_list_parameter_handed_down_more_calls_than_the_depth_cap_is_marked_with_the_cap():
    assert sorted(analysed(list_chain(2)).writers) == ["local/a", "local/fixed"]
    deep = analysed(list_chain(F.DEPTH + 2))
    assert sorted(deep.writers) == ["local/fixed"] and kinds_of(deep) == {"DEPTH"}


def typed_attribute_chain(links: int) -> str:
    src = "class A0:\n    def __init__(self, aew_root):\n        self.path = aew_root / 'local' / 'a'\n\n"
    src += "".join(f"class A{k}:\n    def __init__(self, inner: A{k - 1}):\n        self.path = inner.path\n\n"
                   for k in range(1, links))
    return src + (f"def use(aew_root, box: A{links - 1}):\n    path = aew_root / 'local' / 'fixed'\n"
                  "    path = box.path\n    path.write_text('x')\n")


def test_an_attribute_typed_through_more_classes_than_the_depth_cap_is_marked_with_the_cap():
    assert sorted(analysed(typed_attribute_chain(2)).writers) == ["local/a", "local/fixed"]
    deep = analysed(typed_attribute_chain(F.DEPTH + 2))
    assert sorted(deep.writers) == ["local/fixed"] and kinds_of(deep) == {"DEPTH"}


def keys_chain(links: int) -> str:
    src = ("def h0(aew_root, files):\n    rel = 'local/fixed'\n    for rel, text in files.items():\n        pass\n"
           "    (aew_root / rel).write_text('x')\n\n")
    src += "".join(f"def h{k}(aew_root, files):\n    h{k - 1}(aew_root, files)\n\n" for k in range(1, links))
    return src + f"def top(aew_root):\n    h{links - 1}(aew_root, {{'local/a': 'x'}})\n"


def test_the_keys_of_a_mapping_handed_down_more_calls_than_the_depth_cap_are_marked_with_the_cap():
    assert sorted(analysed(keys_chain(2)).writers) == ["local/a", "local/fixed"]
    deep = analysed(keys_chain(F.DEPTH + 2))
    assert sorted(deep.writers) == ["local/fixed"] and kinds_of(deep) == {"DEPTH"}


def element_chain(links: int) -> str:
    src = "def r0():\n    return ('local/a', 1)\n\n"
    src += "".join(f"def r{k}():\n    return (r{k - 1}()[0], 1)\n\n" for k in range(1, links))
    return src + (f"def use(aew_root):\n    rel = 'local/fixed'\n    rel = r{links - 1}()[0]\n"
                  "    (aew_root / rel).write_text('x')\n")


def test_the_element_of_a_tuple_returned_through_more_calls_than_the_depth_cap_is_marked_with_the_cap():
    assert sorted(analysed(element_chain(2)).writers) == ["local/a", "local/fixed"]
    deep = analysed(element_chain(F.DEPTH + 2))
    assert sorted(deep.writers) == ["local/fixed"] and kinds_of(deep) == {"DEPTH"}


def test_a_callback_stopped_by_the_depth_cap_or_the_call_site_cap_says_so_in_the_reason_of_the_keys():
    assert kinds_of(analysed(callbacks(F.CALLERS + 1))) == {"CALLERS"}
    assert kinds_of(analysed(callback_chain(F.DEPTH + 2))) == {"DEPTH"}
    assert kinds_of(analysed(keyed(F.CALLERS + 1))) == {"CALLERS"}


def test_a_row_that_is_not_a_tuple_literal_is_marked_beside_the_rows_that_are():
    a = analysed("def f(aew_root, other):\n    for rel, text in (('a', '1'), other):\n"
                 "        (aew_root / 'local' / rel).write_text(text)\n")
    assert sorted(a.writers) == ["local/a", "local/{}"], "the row nothing can read is a computed segment"


MIXED_ARGS = SUPERVISOR_ARGS = (
    "import argparse\nfrom pathlib import Path\n\n"
    "def write_it(run_dir):\n    (run_dir / 'heartbeat').write_text('x')\n\n"
    "def main(parser, other):\n    args = parser.parse_args()\n    args = other\n    write_it(Path(args.run_dir))\n")


def test_a_name_bound_to_parsed_arguments_in_one_place_and_to_something_else_in_another_is_not_a_command_line_value():
    start = ("import sys\n\ndef launch(aew_root):\n    directory = aew_root / 'local' / 'runs' / 'r'\n"
             "    spawn([sys.executable, '-m', 'aew.sup', '--run-dir', str(directory)])\n")
    a = analysed(start, extra={"aew.sup": MIXED_ARGS})
    assert a.writers == {}, "`args` might not be what parse_args returns, so its run_dir is not the start's value"
    assert all("which no AEW start of it passes" not in r for r in reasons(a))


def test_a_refusal_that_lists_problems_says_how_many_it_left_out():
    assert C.shown(["a", "b"], 5) == ["a", "b"]
    assert C.shown(["a", "b", "c"], 2) == ["a", "b", "... and 1 more"]
    assert C.shown([f"p{i}" for i in range(25)]) == [*(f"p{i}" for i in range(20)), "... and 5 more"]


def test_the_page_lists_each_cap_with_its_value_its_source_and_what_happens_past_it():
    a = analysed("def f(aew_root):\n    (aew_root / 'local' / 'x').write_text('x')\n")
    page = W.page(a, W.records_of(a), tuple(sorted(TOP)))
    assert "## Caps of the reading" in page
    for cap in (*F.caps(), *K.caps()):
        said = f"`{cap.name}` = {cap.value}: {cap.bounds}; source: {cap.source}; past it ({cap.arm}): {cap.past}."
        assert said in page
    measured = W.page(a, W.records_of(a), tuple(sorted(TOP)), F.caps(dict.fromkeys(F.MEASURED, 7)))
    assert measured.count("The largest in this render: 7.") == len([c for c in F.caps(dict.fromkeys(F.MEASURED, 7))
                                                                      if c.measured is not None])


# ---------------------------------------------------------------------- the bounds of the generator, by one method
# One AST walk finds every place the generator can bound how much it follows or shows, and two tests read it: the sweep
# of numbers (a cap is in `caps()`, or the number is excused with its reason) and the depth guards (a planted case, or
# an excuse). They were two walks with a spelling each, and each had a gap its review found: the sweep skipped 0, 1
# and -1 and never saw a negative number, and keyed an excuse by its text in a set, so a second site of one text was
# absorbed (#266, F-1); the guards were `depth <= 0` in one file, one per function (#267, Q-1).

CAP_NAMES = re.compile(r"(DEPTH|CALLERS|VALUES|LIMIT|MAX|CAP|BOUND|BUDGET)", re.I)
LIMIT_CALLS = frozenset({"islice", "nsmallest", "nlargest"})
ORDERINGS = (ast.Lt, ast.LtE, ast.Gt, ast.GtE)
SHAPE_NUMBERS = (0, 1, -1)  # an equality with these is a shape test (`len(x) == 1`); an ordering with them is a bound


def number_of(node: ast.expr) -> int | float | None:
    """A number literal: an integer or a float, with a unary minus or plus on it (`-5`, `+5`; never a Constant)."""
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        inner = number_of(node.operand)
        return None if inner is None else -inner if isinstance(node.op, ast.USub) else inner
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    return None


def holds_a_depth(node: ast.expr) -> bool:
    """A name or attribute whose last word says it counts depth (`depth`, `_depth`, `link_depth`)."""
    name = node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else ""
    return "depth" in name.lower()


class Bounds(C.Scoped):
    """Everything in one module that can bound what the generator follows or shows.

    ``numbers``: an ordering against any number (an integer or a float; 0, 1, negative and unary-plus numbers
    included), an equality against any number but 0, 1 and -1, and a number as a parameter default (a function, an
    async function or a lambda) but 0, counted per file and text (a second site of one text is a second entry).
    ``guards``: a depth tested against 0 or 1 by an ordering or an equality (either side, floats too), by membership in
    a literal that holds 0 or 1 (``depth in (0, 1)``), by negation (``not depth``) or by truth (``if depth:``, a
    boolean operand, a conditional's test), counted per function.

    Not seen, and stated (each is pinned in ``UNSEEN_BOUNDS``): a bound spelled through a local name (``limit = 5;
    n <= limit``) or arithmetic (``n <= 2 * 25``); a depth counter that is not named for depth (``not hops``,
    ``hops == 0``: a guard is found by its name); a number given to a call (``range(50)``, ``textwrap.shorten(s,
    60)``, ``deque(xs, maxlen=50)``, ``xs[:min(len(xs), 50)]``), which is every ``rsplit(".", 1)`` and ``.get(k, 0)``
    too; and a bound with no literal at all (a recursion with no depth parameter, a loop ended by a condition elsewhere,
    a cap through an imported constant, which only the constants rule sees)."""

    def __init__(self, stem: str) -> None:
        super().__init__()
        self.stem = stem
        self.numbers: Counter[str] = Counter()
        self.guards: Counter[str] = Counter()

    def _guard(self) -> None:
        self.guards[f"{self.stem}:{self.symbol or ''}"] += 1

    def _truth(self, test: ast.expr) -> None:
        if holds_a_depth(test):
            self._guard()

    def visit_Compare(self, node: ast.Compare) -> None:
        operands = [node.left, *node.comparators]
        for op, left, right in zip(node.ops, operands, operands[1:], strict=False):
            values = [v for v in (number_of(left), number_of(right)) if v is not None]
            members = [number_of(e) for e in right.elts] if isinstance(right, (ast.Tuple, ast.List, ast.Set)) else []
            if isinstance(op, (ast.In, ast.NotIn)) and holds_a_depth(left) and any(v in (0, 1) for v in members):
                self._guard()
            elif any(holds_a_depth(x) for x in (left, right)) and any(v in (0, 1) for v in values):
                self._guard()
            elif values and (isinstance(op, ORDERINGS) or any(v not in SHAPE_NUMBERS for v in values)):
                self.numbers[f"{self.stem}:{ast.unparse(node)}"] += 1
        self.generic_visit(node)

    def visit_UnaryOp(self, node: ast.UnaryOp) -> None:
        if isinstance(node.op, ast.Not):
            self._truth(node.operand)
        self.generic_visit(node)

    def visit_If(self, node: ast.If) -> None:
        self._truth(node.test)
        self.generic_visit(node)

    visit_While = visit_IfExp = visit_If

    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        for operand in node.values:
            self._truth(operand)
        self.generic_visit(node)

    def _defaults(self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda) -> None:
        args = node.args
        name = node.name if not isinstance(node, ast.Lambda) else "lambda"
        named = [*zip(args.args[len(args.args) - len(args.defaults):], args.defaults, strict=True),
                 *((a, d) for a, d in zip(args.kwonlyargs, args.kw_defaults, strict=True) if d is not None)]
        for arg, default in named:
            value = number_of(default)
            if value not in (None, 0):
                self.numbers[f"{self.stem}:{name}({arg.arg}={value})"] += 1

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._defaults(node)
        super().visit_FunctionDef(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._defaults(node)
        super().visit_AsyncFunctionDef(node)

    def visit_Lambda(self, node: ast.Lambda) -> None:
        self._defaults(node)
        self.generic_visit(node)


def bounds_of(path: Path, tree: ast.Module) -> tuple[set[str], Counter[str], Bounds]:
    """(number constants named like a cap, at module or class level, annotated or not, in any case; slices cut at a
    number, a constant or from the end (any unary minus, a name too: `xs[-WORDS:]`), and `islice`-like calls with a
    number, counted; the numbers and the depth guards)."""
    constants: set[str] = set()
    cuts: Counter[str] = Counter()
    stem = path.stem
    for scope in (tree, *(n for n in ast.walk(tree) if isinstance(n, ast.ClassDef))):
        for node in scope.body:
            targets: Sequence[ast.expr] = []
            if isinstance(node, ast.Assign):
                targets, value = node.targets, node.value
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                targets, value = [node.target], node.value
            else:
                continue
            if number_of(value) is not None:
                constants |= {f"{stem}.{t.id}" for t in targets if isinstance(t, ast.Name) and CAP_NAMES.search(t.id)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice):
            upper, lower = node.slice.upper, node.slice.lower
            if upper is not None and number_of(upper) is not None:
                cuts[f"{stem}:{ast.unparse(node)}"] += 1
            elif (isinstance(upper, ast.Name) and upper.id.isupper()) or (
                    isinstance(lower, ast.UnaryOp) and isinstance(lower.op, ast.USub)):
                cuts[f"{stem}:{ast.unparse(node)}"] += 1
        elif isinstance(node, ast.Call) and ast.unparse(node.func).split(".")[-1] in LIMIT_CALLS:
            cuts[f"{stem}:{ast.unparse(node)}"] += 1
    found = Bounds(stem)
    found.visit(tree)
    return constants, cuts, found


def generator_bounds() -> tuple[set[str], Counter[str], Counter[str], Counter[str]]:
    """(constants, cuts, numbers, guards) over `tools/reference_families` and `tools/reference.py`."""
    constants: set[str] = set()
    cuts: Counter[str] = Counter()
    numbers: Counter[str] = Counter()
    guards: Counter[str] = Counter()
    for path in sorted([*(ROOT / "tools" / "reference_families").glob("*.py"), ROOT / "tools" / "reference.py"]):
        found = bounds_of(path, ast.parse(path.read_text(encoding="utf-8")))
        constants |= found[0]
        cuts += found[1]
        numbers += found[2].numbers
        guards += found[2].guards
    return constants, cuts, numbers, guards


def counted(roster: dict[str, tuple[int, str]]) -> Counter[str]:
    return Counter({key: n for key, (n, _why) in roster.items()})


def test_every_cap_and_every_cut_of_the_generator_is_listed_or_excused_one_by_one():
    """The sweep, made mechanical, over `tools/reference_families` and `tools/reference.py`: an integer constant named
    like a cap, a slice cut at a number or from the end, and a number in a comparison or as a parameter default (review
    of the placement pull request, F2). Each is a cap of `caps()` (and so on the page, with its source and what the
    reading does past it) or is named below, with how many sites carry that text in that file and why it bounds nothing
    the reading follows. A new one, or a second site of an excused text, fails this test until it is decided."""
    constants, cuts, numbers, _guards = generator_bounds()
    assert constants == {cap.name for cap in (*F.caps(), *K.caps())}
    assert cuts == counted(EXCUSED_SLICES), "decide each new cut: a cap goes in caps(), anything else is excused below"
    assert numbers == counted(EXCUSED_NUMBERS), "decide each new number: a cap goes in caps(), anything else is excused"


def test_every_depth_guard_of_the_generator_is_held_to_a_planted_case_or_excused():
    """Every comparison of a depth against 0 or 1 and every `not depth`, in every module of the generator, counted per
    function: each is held to a planted case in this module or in the roles module (its test is named here and must
    exist) or excused with its reason. F4 listed the value flow's by hand and missed one (review of #267, C-2); the
    first test of the class saw one spelling in one file, one per function (Q-1)."""
    _constants, _cuts, _numbers, guards = generator_bounds()
    assert guards == counted(DEPTH_GUARDS), "decide each new guard: a planted case that marks it, or an excuse here"
    roles = names_of_tests("test_reference_writers_roles.py")
    for _count, held in DEPTH_GUARDS.values():
        if held.startswith("excused:"):
            continue
        module, _, name = held.partition("::")
        assert name in (set(globals()) if module == "this" else roles), (module, name)


PLANTED_BOUNDS = (
    "import itertools\n"
    "NEW_LIMIT: int = 5\nmax_items = 5\nWORDS = 5\nNAMED = 'x'\nRATIO_CAP = 0.5\n"
    "class Box:\n    CAP = 7\n"
    "def f(xs, depth=3, flag=1, other=None, start=0):\n"
    "    if depth > 9 or len(xs) <= 4 or depth == 0 or len(xs) >= 1 or len(xs) == 1 or len(xs) == 5:\n"
    "        return xs[-5:] + xs[:7] + xs[1:] + xs[:i + 1] + xs[-WORDS:]\n"
    "    if len(xs) <= 1 or len(xs) > -5 or len(xs) <= 1:\n        return list(itertools.islice(xs, 5))\n"
    "def g(*, window: int = 12):\n    return window\n"
    "def h(n, link_depth):\n"
    "    if link_depth < 1 or not link_depth or link_depth <= 0 or 1 > link_depth:\n        return None\n"
    "def k(xs, depth, hops):\n"
    "    if depth:\n        return 1\n"
    "    if depth in (0, 1):\n        return 2\n"
    "    if hops or depth and xs:\n        return 3\n"
    "    if depth <= 0.0 or len(xs) <= 50.0 or len(xs) <= +5:\n        return 4\n"
    "    return 1 if depth else 2\n"
    "async def a(xs, limit=50.5):\n    return limit\n"
    "late = lambda xs, n=7: n\n")


def test_the_one_method_sees_each_spelling_a_bound_can_take():
    """The spellings that escaped the first sweeps (#264 F2, #266 F-1, #267 Q-1, review of #268 M-3): a number in a
    comparison or a default (a function's, an async function's, a lambda's), an annotated, class-level, lower-case or
    float constant, a slice from the end (through a literal or a name), an `islice`, an ordering against 0, 1, a
    negative, a positive-signed or a float number, a second site of one text, a depth tested as `< 1`, `not depth`,
    `1 >`, `<= 0.0`, `depth in (0, 1)`, `if depth:` (or as an operand or a conditional's test)."""
    constants, cuts, found = bounds_of(Path("m.py"), ast.parse(PLANTED_BOUNDS))
    assert constants == {"m.NEW_LIMIT", "m.max_items", "m.CAP", "m.RATIO_CAP"}, "a name with no cap in it is none"
    assert set(cuts) == {"m:xs[-5:]", "m:xs[:7]", "m:xs[-WORDS:]", "m:itertools.islice(xs, 5)"}
    assert set(cuts.values()) == {1}
    assert found.numbers == Counter({
        "m:depth > 9": 1, "m:len(xs) <= 4": 1, "m:len(xs) >= 1": 1, "m:len(xs) == 5": 1, "m:len(xs) <= 1": 2,
        "m:len(xs) > -5": 1, "m:f(depth=3)": 1, "m:f(flag=1)": 1, "m:g(window=12)": 1, "m:len(xs) <= 50.0": 1,
        "m:len(xs) <= +5": 1, "m:a(limit=50.5)": 1, "m:lambda(n=7)": 1}), "a second site counts twice"
    assert found.guards == Counter({"m:f": 1, "m:h": 4, "m:k": 5}), (
        "per function: `== 0`; `< 1`, `not`, `<= 0`, `1 >`; truth, membership, an operand, `<= 0.0`, a conditional")


# What the one method does not see, stated in `Bounds`' docstring and pinned: each of these passes both tests, so that
# seeing one is a decision (review of #268, M-3).
UNSEEN_BOUNDS = (
    "import textwrap\nfrom collections import deque\n"
    "def f(xs, s, n, hops):\n"
    "    limit = 5\n"
    "    if n <= limit or n <= 2 * 25:\n        return xs\n"
    "    if not hops or hops == 0:\n        return xs\n"
    "    for _ in range(50):\n        xs = xs[1:]\n"
    "    return (textwrap.shorten(s, 60), deque(xs, maxlen=50), xs[:min(len(xs), 50)])\n")


def test_what_the_one_method_does_not_see_is_stated_and_pinned():
    """A bound through a local name or arithmetic, a depth counter not named for depth (`not hops`, `hops == 0`), and a
    number given to a call (`range(50)`, `textwrap.shorten(s, 60)`, `deque(xs, maxlen=50)`, `xs[:min(len(xs), 50)]`)."""
    constants, cuts, found = bounds_of(Path("m.py"), ast.parse(UNSEEN_BOUNDS))
    assert (constants, cuts, found.numbers, found.guards) == (set(), Counter(), Counter(), Counter())
    said = " ".join((Bounds.__doc__ or "").split())
    for text in ("limit = 5", "2 * 25", "not hops", "hops == 0", "range(50)", "shorten(s, 60)", "maxlen=50",
                 "min(len(xs), 50)"):
        assert text in said, text


# A slice of the generator that bounds nothing it follows: what it shows (the text of an expression quoted in a reason,
# the cut marked by `...`) or a position (the first parameter, `self` or `cls`). The refusals that list problems cut
# through `common.shown`, which says how many it left out; its `limit` is a parameter, not a constant, so the sweep
# does not see those cuts, and a raw `[:20]` written instead of it is seen. Each is (how many sites, why).
EXCUSED_SLICES: dict[str, tuple[int, str]] = {
    "writers_flow:text[:57]": (1, "an expression quoted in a reason, cut with `...`"),
    "control_keys:target.params[:1]": (1, "a position: the first parameter, `self` or `cls`"),
    "common:module.split('.')[:-1]": (1, "a position: the package of a module, its name without the last word"),
    "reference:name.split('/')[:-1]": (1, "a position: the directories of a generated file, its path without the file"),
    "concurrency:kept[:-1]": (1, "a position: a sentence without its closing colon"),
    "modules:name.split('.')[:2]": (1, "a position: the second-level package of a module, the first two words"),
    "writers:primitive[:-1]": (1, "a position: a primitive label without its closing `?` mark"),
}
# A number in a comparison or a default that bounds nothing the reading follows: the arity a syntactic form needs, a
# position, a shape, or how much of a quoted expression or of a refusal is shown (the refusal says how many it left
# out). Each is (how many sites of that text in that file, why).
ARITY = "arity: the call has an argument beyond the first"
ARITY_2 = "arity: the call has its second argument"
POSITION = "a position: a token with one before it"
NO_CAUSE = "arity: a refusal call without its cause, the second argument, is not read"
EXCUSED_NUMBERS: dict[str, tuple[int, str]] = {
    "common:ids.count(i) > 1": (1, "a duplicate: an id that occurs more than once"),
    "common:keep < 1": (1, "a position: a relative import that climbs above the top package"),
    "common:shown(limit=20)": (1, "how many problems a refusal lists; it says how many it left out"),
    "concurrency:end < 0": (1, "a search result: `str.find` gives -1 for no match"),
    "concurrency:start < 0": (1, "a search result: `str.find` gives -1 for no match"),
    "concurrency:len(call.args) > 1": (1, ARITY),
    "concurrency_text:i > 0": (1, POSITION),
    "entry_points:len(node.elts) >= 2": (1, "arity: a (key, value) pair"),
    "entry_points:len(words) >= 2": (1, "arity: a command and its subcommand"),
    "layout_reads:len(call.args) > 1": (2, ARITY),
    "layout_reads_text:i > 0": (1, POSITION),
    "layout_reads_text:len(positional) > 1": (2, ARITY),
    "stg02_commands:len(call.args) < 2": (1, NO_CAUSE),
    "stg02_commands:len(call.args) >= 2": (1, "arity: the call has its second argument, the cause"),
    "stg02_commands:len(node.args) < 2": (1, NO_CAUSE),
    "writers:len(call.args) > 1": (2, ARITY),
    "writers:len(call.args) >= 2": (1, ARITY_2),
    "writers:len(expr.args) >= 2": (1, ARITY_2),
    "writers_flow:len(text) <= 60": (1, "an expression quoted in a reason, cut with `...`"),
    "writers_flow:len(text) > 1": (1, "a shape: a drive letter has a character after it (`C:`), not a bound"),
    "writers_text:i > 0": (1, POSITION),
    "writers_text:i >= 2": (1, "a position: two tokens back, for a dotted name"),
    "writers_text:k > 0": (1, POSITION),
    "writers_text:len(arg) >= 2": (1, "arity: the token reader's argument has a second token"),
    "writers_text:len(positional) > 1": (2, ARITY),
    "writers_text:len(positional) >= 2": (1, ARITY_2),
}
NESTING = "excused: nesting of brackets or braces in a backward or forward scan, with no limit"
# A depth guard: (how many in that function, the test that plants it or why it is excused). `this::` is a test of this
# module and `writers_roles::` one of the roles module's.
DEPTH_GUARDS: dict[str, tuple[int, str]] = {
    "concurrency:last_comma_outside": (1, NESTING),
    "interfaces_dashboard_text:_slice_end": (1, NESTING),
    "stg02_commands_text:_callee": (1, NESTING),
    "writers_flow:_format_template": (2, NESTING),
    "writers_text:_arguments": (3, NESTING),
    "writers_text:_mode": (1, NESTING),
    "writers_flow:Evaluator._call":
        (1, "this::test_the_value_a_call_returns_through_more_calls_than_the_depth_cap_is_marked_with_the_cap"),
    "writers_flow:Evaluator._call_element":
        (1, "this::test_the_element_of_a_tuple_returned_through_more_calls_than_the_depth_cap_is_marked_with_the_cap"),
    "writers_flow:Evaluator._callables":
        (1, "this::test_a_callback_stopped_by_the_depth_cap_or_the_call_site_cap_says_so_in_the_reason_of_the_keys"),
    "writers_flow:Evaluator._dict_sources":
        (1, "this::test_a_dict_returned_through_more_calls_than_the_depth_cap_is_marked_"
            "with_the_cap_and_not_a_computed_segment"),
    "writers_flow:Evaluator._elements_of_param":
        (1, "this::test_a_list_parameter_handed_down_more_calls_than_the_depth_cap_is_marked_with_the_cap"),
    "writers_flow:Evaluator._keys":
        (1, "this::test_the_keys_of_a_mapping_handed_down_more_calls_than_the_depth_cap_are_marked_with_the_cap"),
    "writers_flow:Evaluator._keys_of_call":
        (1, "this::test_a_callback_stopped_by_the_depth_cap_or_the_call_site_cap_says_so_in_the_reason_of_the_keys"),
    "writers_flow:Evaluator._param":
        (1, "this::test_a_parameter_passed_down_more_calls_than_the_depth_limit_is_"
            "unknown_and_one_within_it_is_placed"),
    "writers_flow:Evaluator._process_computed":
        (1, "this::test_a_sibling_named_through_more_assignments_than_the_cap_is_"
            "unresolved_and_the_reason_names_the_cap"),
    "writers_flow:Evaluator._typed_attribute":
        (1, "this::test_an_attribute_typed_through_more_classes_than_the_depth_cap_is_marked_with_the_cap"),
    "writers_flow:Program._level":
        (1, "this::test_attributes_typed_to_the_cap_are_followed_and_one_hop_more_fails_the_reading"),
    "writers_roles:_Reader.paths":
        (1, "writers_roles::test_a_chain_of_parsers_is_followed_to_the_guard_of_the_paths_and_no_further"),
    "writers_roles:_Reader.strings":
        (1, "writers_roles::test_a_chain_of_words_is_followed_to_the_guard_of_the_strings_and_no_further"),
}


def names_of_tests(path: str) -> set[str]:
    """The test functions of a module of tests, by name, read from its source."""
    tree = ast.parse((ROOT / "tests" / "unit" / path).read_text(encoding="utf-8"))
    return {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}


# BOUNDS-END


def test_the_token_reader_imports_nothing_of_the_package_and_not_the_ast():
    """The second reader is independent only if it shares no code with the first: standard library tokenizing alone."""
    tree = ast.parse((ROOT / "tools" / "reference_families" / "writers_text.py").read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
    assert imported <= {"__future__", "io", "tokenize", "collections", "collections.abc"}, imported


def test_a_super_constructor_and_a_facade_attribute_built_from_a_local_are_followed():
    a = analysed("class Base:\n    def __init__(self, d):\n        self.d = d\n\n"
                 "class Sub(Base):\n    def __init__(self, d):\n        super().__init__(d)\n"
                 "    def go(self):\n        (self.d / 'x').write_text('x')\n\n"
                 "class Hier:\n    def close(self, aew_root):\n        (aew_root / 'work' / 'c').write_text('x')\n\n"
                 "class Facade:\n    def __init__(self):\n        h = Hier()\n        self._h = h\n"
                 "    def close(self, aew_root):\n        return self._h.close(aew_root)\n\n"
                 "def main(aew_root):\n    Sub(aew_root / 'local' / 'sub').go()\n    Facade().close(aew_root)\n",
                 roots={("aew.m", "main"): {"aew"}})
    assert sorted(a.writers) == ["local/sub/x", "work/c"]
    assert a.reach[("aew.m", "Hier.close")] == {"aew"} and a.reach[("aew.m", "Sub.go")] == {"aew"}


def test_a_function_whose_returns_build_one_class_types_its_result_without_an_annotation():
    a = analysed("class E:\n    @classmethod\n    def find(cls):\n        return cls()\n"
                 "    def put(self, aew_root):\n        (aew_root / 'local' / 'e').write_text('x')\n\n"
                 "def _e():\n    return E.find()\n\n"
                 "def main(aew_root):\n    _e().put(aew_root)\n", roots={("aew.m", "main"): {"aew"}})
    assert a.reach[("aew.m", "E.put")] == {"aew"}


def test_an_attribute_of_a_local_built_from_a_class_takes_the_constructors_arguments():
    a = analysed("class Index:\n    def __init__(self, aew_root):\n        self.path = aew_root / 'local' / 'idx'\n\n"
                 "def f(aew_root):\n    index = Index(aew_root)\n    index.path.unlink()\n")
    assert writers_of(a, "local/idx") == [("aew.m", "f", W.DIRECT, ("Path.unlink",))]


def test_the_keys_of_a_mapping_passed_to_a_method_of_a_constructed_class_are_the_paths_it_writes():
    a = analysed("class Store:\n    def __init__(self, root):\n        self.root = root\n"
                 "    def create(self, files):\n        for rel, text in files.items():\n"
                 "            (self.root / rel).write_text(text)\n\n"
                 "def init(aew_root):\n    files = {'knowledge/P.md': 'a', 'policy/g.yaml': 'b'}\n"
                 "    Store(aew_root).create(files)\n", top=TOP | {"knowledge", "policy"})
    assert sorted(a.writers) == ["knowledge/P.md", "policy/g.yaml"]


def test_a_value_cut_short_by_the_depth_limit_is_not_reused_where_there_was_depth_to_spare():
    """The memo keys the depth left: an answer given with none (unknown, at the depth limit) must not be the answer of
    the same expression asked later with plenty, or a result would depend on the order the sites are read in."""
    prog = program({"aew.m": HEAD + "def helper(aew_root):\n    return aew_root / 'local' / 'h'\n\n"
                                    "def f(aew_root):\n    p = helper(aew_root)\n    p.write_text('x')\n"})
    evaluator = F.Evaluator(prog)
    func = prog.modules["aew.m"].funcs["f"]
    expr, env = func.assigns["p"][0], F.Env("aew.m", func.key)
    shallow = evaluator._ev(expr, env, 0, frozenset())
    deep = evaluator._ev(expr, env, F.DEPTH, frozenset())
    assert any(v.kind == F.UNK for v in shallow) and {(v.kind, v.text) for v in deep} == {(F.TPL, "local/h")}


def test_a_temporary_directory_bound_by_with_is_outside():
    a = analysed("def f():\n    with tempfile.TemporaryDirectory() as d:\n        (Path(d) / 'x').write_text('x')\n")
    assert "a temporary directory" in a.outside and a.writers == {} and a.unresolved == {}


# ----------------------------------------------------------------------------------------- destinations, unresolved

@pytest.mark.parametrize(("source", "fragment"), [
    ("def f(path):\n    path.write_text('x')\n", "which no static call binds"),
    ("def f():\n    open(os.environ.get('P'), 'w')\n", "a callee this reading cannot name"),
    ("def f(thing):\n    thing.where().write_text('x')\n", "a callee this reading cannot name"),
    ("def f():\n    Path('x.txt').write_text('x')\n", "a relative path"),
    ("def f(aew_root, name):\n    (aew_root / name).write_text('x')\n", "first directory or file name is computed"),
    ("def f(aew_root):\n    (aew_root / 'newdir' / 'x').write_text('x')\n", "not in the declared set"),
    ("def f(a):\n    (a.run_dir / 'x').write_text('x')\n", "is not a value this reading can follow"),
])
def test_a_destination_this_reading_cannot_place_is_an_unresolved_record_with_its_reason(source, fragment):
    a = analysed(source)
    assert a.writers == {} and any(fragment in r for r in reasons(a)), (source, reasons(a))
    records = W.records_of(a)
    assert [r.key for r in records] == [f"unresolved:aew.m:f:{(r.fact or {})['primitive']}" for r in records]
    assert all(fragment in r.coverage["unresolved"][0]["why"] for r in records if r.key.startswith("unresolved"))


def test_a_destination_with_a_placed_alternative_and_an_unplaced_one_is_both():
    a = analysed("def f(aew_root, other, flag):\n    p = aew_root / 'local' / 'a' if flag else other\n"
                 "    p.write_text('x')\n")
    assert sorted(a.writers) == ["local/a"] and a.unresolved


def test_a_write_at_module_level_is_refused_rather_than_given_a_fake_anchor():
    with pytest.raises(C.ReferenceError, match="writes at import time"):
        analysed("open('x', 'w')\n")


def test_the_write_mechanism_is_not_a_writer_and_its_callers_are():
    extra = {"aew.util": "import os\n\ndef atomic_write(path, data):\n    os.replace(str(path) + '.t', path)\n",
             "aew.engine.store": "def write_file(store, path, data):\n    path.write_text(data)\n"}
    a = analysed("from aew.engine.store import write_file\n\n"
                 "def f(aew_root):\n    write_file(aew_root, aew_root / 'state' / 'k', 'x')\n"
                 "    atomic_write(aew_root / 'local' / 'j', 'x')\n", extra=extra)
    assert sorted(a.writers) == ["local/j", "state/k"] and a.unresolved == {}
    assert {w.module for ws in a.writers.values() for w in ws} == {"aew.m"}


# --------------------------------------------------------- values through destructuring, returns and the command line

def test_a_tuple_assignment_binds_each_target_to_its_own_element():
    """Placement PR: `a, b = x, y` is `a = x; b = y`, not both names to both values."""
    a = analysed("def f(aew_root):\n    first, second = 'one', 'two'\n"
                 "    (aew_root / 'state' / first).write_text('x')\n"
                 "    (aew_root / 'local' / second).write_text('x')\n")
    assert sorted(a.writers) == ["local/two", "state/one"] and a.unresolved == {}


def test_a_tuple_assignment_to_self_attributes_is_what_the_class_assigns():
    """`self.state_path, self.live_path = Path(state_path), Path(live_path) if ... else None` (the usage meter)."""
    a = analysed("class M:\n    def __init__(self, state_path, live_path=None):\n"
                 "        self.state_path, self.live_path = Path(state_path), live_path\n"
                 "    def save(self):\n        atomic_write(self.state_path, 'x')\n\n"
                 "def f(aew_root):\n    M(aew_root / 'local' / 'meter.json').save()\n")
    assert sorted(a.writers) == ["local/meter.json"] and a.unresolved == {}


def test_a_name_bound_by_a_starred_or_unreadable_destructuring_is_unknown_not_a_guess():
    a = analysed("def f(aew_root, rows):\n    first, *rest = rows\n    (aew_root / 'state' / first).write_text('x')\n"
                 "    one, two = mystery()\n    (aew_root / 'local' / two).write_text('x')\n")
    assert sorted(a.writers) == ["local/{}", "state/{}"], "the unknown element is a computed segment, not a value"


def test_the_element_of_a_tuple_a_call_returns_is_read_in_the_function_that_returns_it():
    a = analysed("def mk(wid):\n    return wid, f'work/{wid}/record.md'\n\n"
                 "def f(aew_root):\n    wid, rel = mk('W1')\n    (aew_root / rel).write_text('x')\n")
    assert sorted(a.writers) == ["work/W1/record.md"] and a.unresolved == {}


def test_a_function_that_returns_something_else_than_a_tuple_leaves_its_element_unknown():
    a = analysed("def mk():\n    return 'state/x'\n\ndef f(aew_root):\n    first, second = mk()\n"
                 "    (aew_root / second).write_text('x')\n")
    assert a.writers == {} and any("first directory or file name is computed" in r for r in reasons(a))


def test_a_function_with_one_return_that_is_a_tuple_and_one_that_is_not_leaves_the_site_marked_not_half_placed():
    """Found by ablation of the pull request: with the unreadable return dropped, the tuple's element was placed and
    nothing said the other return was not read."""
    a = analysed("def pair(flag, p, other):\n    if flag:\n        return p, 'x'\n    return other\n\n"
                 "def f(aew_root, flag, other):\n    first, second = pair(flag, aew_root / 'local' / 'a', other)\n"
                 "    (first / 'f').write_text('x')\n")
    assert sorted(a.writers) == ["local/a/f"]
    assert any("returns something other than a tuple literal" in r for r in reasons(a)), "the other return is marked"


def test_a_key_of_a_dict_a_call_returns_is_its_value_whether_the_dict_is_named_or_returned_in_a_tuple():
    a = analysed("def draft(wid):\n    unit: dict = {'record': f'work/{wid}/record.md', 'other': 'state/o'}\n"
                 "    return wid, unit, 'text'\n\n"
                 "def solo():\n    return {'path': 'local/p'}\n\n"
                 "def f(aew_root):\n    wid, unit, text = draft('W1')\n"
                 "    (aew_root / unit['record']).write_text(text)\n"
                 "    (aew_root / solo()['path']).write_text('x')\n")
    assert sorted(a.writers) == ["local/p", "work/W1/record.md"] and a.unresolved == {}


def test_a_computed_key_of_a_dict_constant_is_each_of_its_values():
    a = analysed("NAMES = {'a': 'ticket.md', 'b': 'story.md'}\n\n"
                 "def f(aew_root, kind):\n    (aew_root / 'work' / NAMES[kind]).write_text('x')\n")
    assert sorted(a.writers) == ["work/story.md", "work/ticket.md"]


def test_a_dict_from_a_parameter_is_not_read():
    a = analysed("def f(aew_root, unit):\n    (aew_root / unit['record']).write_text('x')\n")
    assert a.writers == {} and any("first directory or file name is computed" in r for r in reasons(a))


def test_a_loop_over_literal_rows_takes_the_element_of_each_row_for_each_target():
    a = analysed("def f(aew_root):\n    for name, text in (('a', '1'), ('b', '2')):\n"
                 "        (aew_root / 'state' / name).write_text(text)\n")
    assert sorted(a.writers) == ["state/a", "state/b"]


def test_a_loop_over_rows_takes_the_element_at_the_targets_own_position_and_not_the_first():
    """Found by ablation of the pull request: the second target of each row, not only the first."""
    a = analysed("def f(aew_root):\n    for kind, name in (('x', 'a'), ('y', 'b')):\n"
                 "        (aew_root / 'state' / name).write_text(kind)\n")
    assert sorted(a.writers) == ["state/a", "state/b"]


DROP ="def drop(paths):\n    for path in paths:\n        path.unlink()\n\n"


def test_a_loop_over_a_list_passed_as_an_argument_takes_the_elements_the_caller_built():
    """Placement PR: the signal files `finalize` collects and hands to `_unlink`: a conditional, a slice, `sorted` and a
    glob on the way, and a local list built with `append`."""
    a = analysed(DROP + "def f(aew_root):\n    spool = aew_root / 'local' / 'signals'\n    folded = []\n"
                 "    for entry in sorted(spool.glob('*.json'))[:5] if spool.is_dir() else []:\n"
                 "        folded.append(entry)\n    drop(folded)\n")
    assert sorted(a.writers) == ["local/signals/{}"] and a.unresolved == {}


def test_a_conditional_iterable_is_the_elements_of_either_arm():
    a = analysed("def f(aew_root, cond):\n    for name in ('a', 'b') if cond else ('c',):\n"
                 "        (aew_root / 'state' / name).write_text('x')\n")
    assert sorted(a.writers) == ["state/a", "state/b", "state/c"]


@pytest.mark.parametrize("calls", [
    "",                                                     # nothing calls it
    "def f():\n    drop(load())\n",                         # a list from a call this reading cannot read
    "def f(aew_root):\n    drop(aew_root / 'local')\n",     # not a list at all
])
def test_a_list_argument_this_reading_cannot_read_leaves_the_loop_variable_unknown(calls):
    a = analysed(DROP + calls)
    assert a.writers == {} and a.unresolved


STORE = ("class Store:\n    def __init__(self, root, renderer=None):\n        self.root = root\n"
         "        self.renderer = renderer\n"
         "    def commit(self):\n        for rel, text in self.renderer().items():\n"
         "            (self.root / rel).write_text(text)\n\n"
         "def views():\n    out = {'state/A.md': 'a'}\n    out['state/B.md'] = 'b'\n    return out\n\n")


def test_the_keys_of_the_mapping_a_callback_returns_are_the_paths_it_names():
    """Placement PR: the store's renderer is a callback a constructor stores; a path written for each key of what it
    returns is each key (a dict literal and the keys added to it)."""
    a = analysed(STORE + "def f(aew_root):\n    Store(aew_root, renderer=views).commit()\n")
    assert sorted(a.writers) == ["state/A.md", "state/B.md"] and a.unresolved == {}


def test_a_callback_that_is_a_bound_method_is_followed_too():
    a = analysed(STORE + "class Kernel:\n    def render(self):\n        return views()\n\n"
                 "    def start(self, aew_root):\n        Store(aew_root, renderer=self.render).commit()\n")
    assert sorted(a.writers) == ["state/A.md", "state/B.md"] and a.unresolved == {}


@pytest.mark.parametrize("start", [
    "def f(aew_root):\n    Store(aew_root).commit()\n",                                   # no callback is ever passed
    "def f(aew_root, cb):\n    Store(aew_root, renderer=cb).commit()\n",                  # a callback nothing names
    "def f(aew_root):\n    Store(aew_root, renderer=lambda: {'state/L.md': 'l'}).commit()\n",  # a lambda
])
def test_a_callback_this_reading_cannot_name_leaves_the_keys_unknown(start):
    a = analysed(STORE + start)
    assert a.writers == {} and a.unresolved


# A value on the command line: the supervisor reads `--run-dir`, and the start of it spells the value.
SUPERVISOR = ("import argparse\nfrom pathlib import Path\n\n"
              "def write_it(run_dir):\n    (run_dir / 'heartbeat').write_text('x')\n\n"
              "def main():\n    parser = argparse.ArgumentParser()\n    parser.add_argument('--run-dir')\n"
              "    args = parser.parse_args()\n    write_it(Path(args.run_dir))\n")
START = ("import sys\n\ndef launch(aew_root):\n    directory = aew_root / 'local' / 'runs' / 'r'\n"
         "    spawn([sys.executable, '-m', 'aew.sup', '--run-dir', str(directory)])\n")


def test_a_value_on_the_command_line_is_what_the_start_of_that_process_spells():
    a = analysed(START, extra={"aew.sup": SUPERVISOR})
    assert sorted(a.writers) == ["local/runs/r/heartbeat"] and a.unresolved == {}
    again = "\ndef again(aew_root):\n    spawn(['-m', 'aew.sup', '--run-dir', str(aew_root / 'local' / 's')])\n"
    two = analysed(START + again, extra={"aew.sup": SUPERVISOR})
    assert sorted(two.writers) == ["local/runs/r/heartbeat", "local/s/heartbeat"]


STARTS = {
    "another process": "spawn(['-m', 'aew.other', '--run-dir', str(aew_root / 'local' / 'r')])",
    "another flag": "spawn(['-m', 'aew.sup', '--state-dir', str(aew_root / 'local' / 'r')])",
    "no flag": "spawn(['-m', 'aew.sup'])",
    "no start": "pass",
}


@pytest.mark.parametrize("start", [f"def launch(aew_root):\n    {body}\n" for body in STARTS.values()],
                         ids=list(STARTS))
def test_a_command_line_value_no_start_of_the_process_passes_is_named_by_its_starter_and_unresolved(start):
    a = analysed(start, extra={"aew.sup": SUPERVISOR})
    assert a.writers == {} and any("which no AEW start of it passes" in r for r in reasons(a))


def test_an_attribute_of_something_that_is_not_parsed_arguments_is_not_a_command_line_value():
    """`args` is a name like any other unless it is bound to what `parse_args` returns."""
    for src in ("def f(args):\n    (Path(args.name) / 'x').write_text('x')\n",
                "def f():\n    args = make()\n    (Path(args.name) / 'x').write_text('x')\n"):
        a = analysed(src)
        assert a.writers == {} and all("no AEW start" not in r for r in reasons(a)), src
    b = analysed("def f():\n    args, rest = make().parse_known_args()\n    (Path(args.name) / 'x').write_text('x')\n")
    assert any("which no AEW start of it passes" in r for r in reasons(b)), "parse_known_args returns parsed arguments"


# ------------------------------------------------------------------------------------------------ the declared set

def test_the_first_entry_of_every_placed_path_is_what_the_declared_set_is_held_to():
    src = ("def f(aew_root):\n    (aew_root / 'state' / 'a').write_text('x')\n"
           "    (aew_root / 'local' / 'b').write_text('x')\n")
    a = analysed(src)
    assert W.derived_top_level(a.sites) == {"state", "local"}
    narrow = analysed(src, top=frozenset({"state"}))
    assert sorted(narrow.writers) == ["state/a"] and any("`local`" in r for r in reasons(narrow))


# ---------------------------------------------------------------------------------------------------------- reach

REACH = ("def w(aew_root):\n    (aew_root / 'local' / 'w').write_text('x')\n\n"
         "def mid():\n    w(ROOT)\n\ndef main():\n    mid()\n\n"
         "def lonely(aew_root):\n    (aew_root / 'local' / 'l').write_text('x')\n\n"
         "def names_only():\n    cb = w\n    return cb\n\ndef root_b():\n    names_only()\n\n"
         "def inner_user():\n    def helper(aew_root):\n        (aew_root / 'local' / 'i').write_text('x')\n"
         "    helper(ROOT)\n\ndef main2():\n    inner_user()\n")


def test_a_writer_is_reached_by_a_chain_of_calls_from_the_function_that_declares_an_entry_point():
    a = analysed(REACH, roots={("aew.m", "main"): {"aew.harness.supervisor"}, ("aew.m", "main2"): {"aew.stg02.server"}})
    assert a.reach[("aew.m", "w")] == {"aew.harness.supervisor"}
    assert ("aew.m", "lonely") not in a.reach, "a writer nothing calls is unreached"
    assert ("aew.m", "w") not in {k for k, v in a.reach.items() if "aew.stg02.server" in v}, "a name is not a call"
    assert a.reach[("aew.m", "inner_user.helper")] == {"aew.stg02.server"}, "a nested function is reached by its name"


def test_a_writer_no_chain_reaches_is_unresolved_on_its_records_and_a_reached_one_is_not():
    a = analysed(REACH, roots={("aew.m", "main"): {"aew"}})
    by_key = {r.key: r for r in W.records_of(a) if not r.key.startswith("unresolved")}
    lonely, reached = by_key["local/l"], by_key["local/w"]
    assert W.NO_CHAIN in [i["why"] for i in lonely.fact_coverage["writers"]["unresolved"]]  # type: ignore[index]
    assert W.NO_CHAIN not in [i["why"] for i in reached.fact_coverage["writers"]["unresolved"]]  # type: ignore[index]


# ------------------------------------------------------------------------------- the CLI cut per role (addendum 4)

GENERAL, NAMED, WORKER = "aew", "aew lead mcp", "aew (worker run)"
CLI_ROOT = ("aew.m", "cli_main")
CLI = ("import argparse\n\n"
       "def store_write(aew_root):\n    (aew_root / 'state' / 's').write_text('x')\n\n"
       "def local_write(aew_root):\n    (aew_root / 'local' / 'l').write_text('x')\n\n"
       "def common_write(aew_root):\n    (aew_root / 'state' / 'c').write_text('x')\n\n"
       "def cmd_store(a):\n    store_write(None)\n\n"
       "def cmd_mcp(a):\n    local_write(None)\n    store_write(None)\n\n"
       "def register(sub):\n"
       "    p = sub.add_parser('init')\n    p.set_defaults(handler=cmd_store)\n"
       "    lead = sub.add_parser('lead')\n    lsub = lead.add_subparsers(dest='x')\n"
       "    q = lsub.add_parser('mcp')\n    q.set_defaults(handler=lambda a: cmd_mcp(a))\n\n"
       "def build():\n    parser = argparse.ArgumentParser(prog='aew')\n"
       "    register(parser.add_subparsers(dest='command'))\n    common_write(None)\n    return parser\n\n"
       "def cli_main(argv):\n    build()\n")


def role_of(path: tuple[str, ...]) -> str:
    return NAMED if tuple(path[:2]) == ("lead", "mcp") else GENERAL


def cli_analysis(source: str = CLI, extra_roots: dict[tuple[str, str], set[str]] | None = None) -> Any:
    prog = program({"aew.m": HEAD + source})
    roles = K.Roles(GENERAL, frozenset({NAMED}), WORKER)
    cli = ({CLI_ROOT}, roles, K.cut_of(prog, role_of))
    return W.analyse(prog, TOP, {CLI_ROOT: {GENERAL, NAMED, WORKER}, **(extra_roots or {})}, KINDS, cli)


def test_a_handler_is_reached_by_the_role_of_its_command_and_the_clis_own_calls_by_every_role():
    a = cli_analysis()
    assert a.reach[("aew.m", "cmd_store")] == {GENERAL}
    assert a.reach[("aew.m", "cmd_mcp")] == {NAMED}
    assert a.reach[("aew.m", "register.<handler1>")] == {NAMED}, "a lambda handler is a function of its own"
    assert a.reach[("aew.m", "local_write")] == {NAMED}
    assert a.reach[("aew.m", "store_write")] == {GENERAL, NAMED}
    assert a.reach[("aew.m", "register")] == {GENERAL, NAMED, WORKER}, "the parser's construction is every role's"
    assert a.reach[("aew.m", "common_write")] == {GENERAL, NAMED, WORKER}
    assert WORKER not in a.reach[("aew.m", "cmd_store")], "the environment's role is reached by no command"


def test_a_lambda_handler_does_not_put_its_calls_on_the_path_every_command_shares():
    """The lambda is called by the CLI's dispatch, not by the function that registers it: else the engine would be
    on the common path and every role would reach every writer."""
    funcs = program({"aew.m": HEAD + CLI}).modules["aew.m"].funcs
    assert [ast.unparse(c.func) for c in funcs["register.<handler1>"].calls] == ["cmd_mcp"]
    assert "cmd_mcp" not in {ast.unparse(c.func) for c in funcs["register"].calls}


def test_the_store_writes_a_non_writer_role_reaches_are_the_finding_and_its_local_writes_are_permitted():
    a = cli_analysis()
    records = W.records_of(a)
    store, local = W.role_reach(a, records)
    assert store[NAMED] == {("aew.m", "store_write"), ("aew.m", "common_write")}
    assert local[NAMED] == {("aew.m", "local_write")}
    assert store[WORKER] == {("aew.m", "common_write")} and local[WORKER] == set()
    lines = W.page(a, records, tuple(sorted(TOP))).splitlines()
    checked = next(line for line in lines if line.startswith("**Checked:**"))
    permitted = next(line for line in lines if line.startswith("**Permitted:**"))
    assert "`aew.m:store_write`" in checked and "`aew.m:common_write`" in checked
    assert "`aew.m:local_write`" in permitted and "`aew.m:local_write`" not in checked


@pytest.mark.parametrize(("directory", "mechanism", "store"), [
    ("state", W.DIRECT, True), ("state", W.STORE_TRANSACTION, True), ("local", W.DIRECT, False),
    ("local", W.STORE_TRANSACTION, True), (".gitignore", W.DIRECT, True)])
def test_a_write_is_to_the_store_by_its_prefix_and_its_mechanism(directory, mechanism, store):
    assert W.store_class(directory, mechanism) is store


def test_a_store_transaction_write_under_local_that_a_non_writer_role_reaches_is_the_finding():
    a = cli_analysis(CLI + "\ndef txn_local(session):\n    session.write('local/z', 'x')\n\n"
                     "def cmd_txn(a):\n    txn_local(None)\n\n"
                     "def more(sub):\n    lsub = sub.add_parser('lead').add_subparsers()\n"
                     "    lsub.add_parser('mcp').set_defaults(handler=cmd_txn)\n\n"
                     "def build2():\n    more(argparse.ArgumentParser().add_subparsers())\n")
    store, local = W.role_reach(a, W.records_of(a))
    assert ("aew.m", "txn_local") in store[NAMED] and ("aew.m", "txn_local") not in local[NAMED]


def test_a_writer_a_cli_command_reaches_says_the_worker_role_is_given_nothing_by_the_call_graph():
    """The call graph attributes nothing to the environment's role, so a writer any CLI command's handler reaches (the
    named roles' too: every command runs as the worker run when the environment says so) carries one item that says its
    absence from `entry_points` is no evidence and where a non-writer's write is refused, whatever the writer writes;
    one the common path gives every role, and one no CLI command reaches, do not (addendum 5)."""
    a = cli_analysis(CLI + "\ndef local_only(aew_root):\n    (aew_root / 'local' / 'g').write_text('x')\n\n"
                     "def cmd_local(a):\n    local_only(None)\n\n"
                     "def more(sub):\n    sub.add_parser('other').set_defaults(handler=cmd_local)\n\n"
                     "def build2():\n    more(argparse.ArgumentParser().add_subparsers())\n\n"
                     # review of the layout pull request, N-7: the two clauses that say who does not carry it
                     "def no_chain(aew_root):\n    (aew_root / 'state' / 'n').write_text('x')\n\n"
                     "def sup_write(aew_root):\n    (aew_root / 'local' / 'sv').write_text('x')\n\n"
                     "def sup_main(aew_root):\n    sup_write(aew_root)\n",
                     {("aew.m", "sup_main"): {"aew.harness.supervisor"}})
    by_key = {r.key: r for r in W.records_of(a) if not r.key.startswith("unresolved")}
    gate = W.gate_item(a.roles)
    listed = {k: r.fact_coverage["writers"]["unresolved"] for k, r in by_key.items()}  # type: ignore[index]
    assert gate in listed["state/s"], "a store write the general handlers reach"
    assert gate in listed["local/g"], "and a local write they reach: the item is not about the lock alone"
    assert gate in listed["local/l"], "a writer only a non-aew command's handler reaches (addendum 5)"
    assert gate not in listed["state/c"], "the common path gives the worker role this one"
    assert gate not in listed["state/n"], "a writer no root reaches has the no-chain item and not this one"
    assert gate not in listed["local/sv"], "a writer only a process outside the CLI reaches is not a worker run's"
    assert (gate["module"], gate["symbol"]) == W.GATE_SYMBOL and W.GATE_TEST in gate["why"]
    records = {r.id: r.as_json() for r in W.records_of(a)}
    assert W.record_problems(records, KINDS, a.roles, a.undecided) == []
    cut = copy.deepcopy(records)
    cut["writers:state/s"]["fact_coverage"]["writers"]["unresolved"] = [W.pointer_item()]
    problems = W.record_problems(cut, KINDS, a.roles, a.undecided)
    assert any("the call graph gives that role nothing" in p for p in problems), problems


UNREAD = CLI.replace("    lead = sub.add_parser('lead')\n", "    lead = mystery(sub)\n")


def test_a_handler_of_a_command_that_cannot_be_read_is_run_by_every_role_and_its_writers_say_so():
    """Fail closed: the registration's parser comes from a call this reading cannot follow, so its handler may be a
    non-writer's. Its writers list every role and name the function that registers it."""
    assert cli_analysis().undecided == {}
    a = cli_analysis(UNREAD)
    assert a.reach[("aew.m", "cmd_mcp")] == {GENERAL, NAMED, WORKER}
    assert a.undecided[("aew.m", "cmd_mcp")] == {("aew.m", "register")}
    item = W.undecided_item(("aew.m", "register"))
    by_key = {r.key: r for r in W.records_of(a) if not r.key.startswith("unresolved")}
    assert item in by_key["local/l"].fact_coverage["writers"]["unresolved"]  # type: ignore[index]
    store, _ = W.role_reach(a, W.records_of(a))
    assert ("aew.m", "store_write") in store[WORKER], "a handler of no known command is every role's"
    records = {r.id: r.as_json() for r in W.records_of(a)}
    assert W.record_problems(records, KINDS, a.roles, a.undecided) == []
    cut = copy.deepcopy(records)
    cut["writers:local/l"]["fact_coverage"]["writers"]["unresolved"] = [W.pointer_item()]
    problems = W.record_problems(cut, KINDS, a.roles, a.undecided)
    assert any("for a command this reading could not read" in p for p in problems), problems


def test_a_root_that_is_not_the_clis_does_not_reach_the_handler_of_a_command_that_cannot_be_read():
    """Review of #258, N2: the handlers of an unread command are run by every role the CLI declares, and by no other
    entry point (a second, non-CLI root must not be given them)."""
    prog = program({"aew.m": HEAD + UNREAD + "\ndef sup_main():\n    pass\n"})
    roles = K.Roles(GENERAL, frozenset({NAMED}), WORKER)
    cli = ({CLI_ROOT}, roles, K.cut_of(prog, role_of))
    roots = {CLI_ROOT: {GENERAL, NAMED, WORKER}, ("aew.m", "sup_main"): {"aew.harness.supervisor"}}
    a = W.analyse(prog, TOP, roots, KINDS, cli)
    assert a.reach[("aew.m", "cmd_mcp")] == {GENERAL, NAMED, WORKER}
    assert all("aew.harness.supervisor" not in keys for keys in a.reach.values() if keys != {"aew.harness.supervisor"})


BOTH = ("def both(aew_root):\n    (aew_root / 'state' / 'b').write_text('x')\n"
        "    (aew_root / 'local' / 'b').write_text('x')\n\n"
        "def cmd_both(a):\n    both(None)\n\n"
        "def more(sub):\n    lsub = sub.add_parser('lead').add_subparsers()\n"
        "    lsub.add_parser('mcp').set_defaults(handler=cmd_both)\n\n"
        "def build2():\n    more(argparse.ArgumentParser().add_subparsers())\n")


def test_a_function_that_writes_both_the_store_and_local_is_a_store_writer_only():
    """Review of #258, N3: it counts once, as a store writer; it is not also listed as permitted."""
    a = cli_analysis(CLI + "\n" + BOTH)
    store, local = W.role_reach(a, W.records_of(a))
    assert ("aew.m", "both") in store[NAMED] and ("aew.m", "both") not in local[NAMED]
    lines = W.page(a, W.records_of(a), tuple(sorted(TOP))).splitlines()
    permitted = next(line for line in lines if line.startswith("**Permitted:**"))
    assert "`aew.m:both`" not in permitted


BYNAME = ("class Eng:\n    def publish(self, aew_root):\n        (aew_root / 'state' / 'p').write_text('x')\n\n"
          "def eng(a) -> Eng:\n    return Eng()\n\n"
          "def register(sub):\n    for name, method in (('publish', 'publish'),):\n"
          "        sub.add_parser(name).set_defaults(handler=lambda a, m=method: getattr(eng(a), m)(None))\n\n"
          "def build():\n    register(argparse.ArgumentParser().add_subparsers())\n\n"
          "def cli_main(argv):\n    build()\n")


def test_a_handler_that_calls_its_engine_method_by_a_name_held_in_a_variable_is_the_pinned_limit():
    """The `handler-by-name` class of the page's `cannot see` list: the command is read (its lambda is a function of its
    own, reached by its role), the method behind `getattr(...)` is not, so its writer has no chain."""
    a = cli_analysis(BYNAME)
    assert a.cut.handlers == {GENERAL: {("aew.m", "register.<handler1>")}}
    assert a.reach[("aew.m", "register.<handler1>")] == {GENERAL}
    assert ("aew.m", "Eng.publish") not in a.reach
    by_key = {r.key: r for r in W.records_of(a) if not r.key.startswith("unresolved")}
    assert W.NO_CHAIN in [i["why"] for i in by_key["state/p"].fact_coverage["writers"]["unresolved"]]  # type: ignore[index]


def test_the_page_names_unread_registrations_and_the_counts_report_gives_the_totals():
    a = cli_analysis()
    lead = "    lead = sub.add_parser('lead')"
    another = CLI.replace(lead, "    sub.add_parser('other').set_defaults(handler=cmd_store)\n" + lead)
    b = cli_analysis(another)
    page = W.page(a, W.records_of(a), tuple(sorted(TOP)))
    assert page == W.page(b, W.records_of(b), tuple(sorted(TOP)))
    assert "`python tools/reference.py counts`" in page
    assert W.parser_counts(a.cut, a.roles) == {"registrations": 2, "handlers_by_role": {GENERAL: 1, NAMED: 1}}
    assert W.parser_counts(b.cut, b.roles) == {"registrations": 3, "handlers_by_role": {GENERAL: 1, NAMED: 1}}
    line = page.split("The parser cut reports ")[1].splitlines()[0]
    assert "cannot read: none. " in line and line.endswith("can name: none.")
    unread = W.page(cli_analysis(UNREAD), W.records_of(cli_analysis(UNREAD)), tuple(sorted(TOP)))
    said = unread.split("The parser cut reports ")[1].splitlines()[0]
    assert "cannot read: `aew.m:register` (" in said and said.endswith("can name: none.")
    nameless = cli_analysis(CLI.replace("handler=cmd_store", "handler=mystery"))
    page = W.page(nameless, W.records_of(nameless), tuple(sorted(TOP)))
    said = page.split("The parser cut reports ")[1].splitlines()[0]
    assert "cannot read: none. " in said and said.endswith("can name: `aew.m:register`."), said


# ----------------------------------------------------------------------- the family's own record rules, planted

def real_records() -> dict[str, dict[str, Any]]:
    a = analysed("REL = 'state/x.yaml'\n\ndef f(aew_root):\n    atomic_write(aew_root / REL, 'x')\n\n"
                 "def g(a):\n    open(a.p, 'w')\n\n"
                 "def h():\n    (Path(tempfile.mkdtemp()) / 'x').write_text('x')\n", roots={("aew.m", "f"): {"aew"}})
    return {r.id: r.as_json() for r in W.records_of(a)}


def test_the_family_records_of_a_sound_analysis_have_no_problem():
    assert W.record_problems(real_records(), KINDS) == []


def mutate(records: dict[str, Any], rid: str, path: list[Any], value: Any) -> dict[str, Any]:
    out = copy.deepcopy(records)
    node = out[rid]
    for step in path[:-1]:
        node = node[step]
    if value is Ellipsis:
        del node[path[-1]]
    else:
        node[path[-1]] = value
    return out


PATH_ID, UNRESOLVED_ID = "writers:state/x.yaml", "writers:unresolved:aew.m:g:open"
OUTSIDE_ID = "writers:outside:aew.m:h:Path.write_text"
FAULTS = [
    ("a mechanism that is neither", PATH_ID, ["fact", "writers", 0, "mechanism"], "other", "has mechanism 'other'"),
    ("a writer without its entry kinds", PATH_ID, ["fact", "writers", 0, "entry_kinds"], Ellipsis, "is not ["),
    ("an entry point that is not a row of the table", PATH_ID, ["fact", "writers", 0, "entry_points"], ["aew.nope"],
     "is not in the table"),
    ("entry kinds that are not the entry points' kinds", PATH_ID, ["fact", "writers", 0, "entry_kinds"], ["non_writer"],
     "entry kinds that are not"),
    ("a writer that names no primitive", PATH_ID, ["fact", "writers", 0, "via"], [], "names no primitives"),
    ("a path record with no writer", PATH_ID, ["fact", "writers"], [], "at least one writer"),
    ("a prefix that is not the key", PATH_ID, ["fact", "prefix"], "state/y.yaml", "prefix and directory"),
    ("a path record that does not point at the unresolved writes", PATH_ID, ["coverage", "unresolved"], [],
     "coverage does not point"),
    ("writers without their coverage", PATH_ID, ["fact_coverage", "writers"], Ellipsis, "no fact_coverage for writers"),
    ("an unresolved write with an empty reason", UNRESOLVED_ID, ["fact", "reason"], "", "all non-empty"),
    ("a path record whose writers do not point at the unresolved writes", PATH_ID,
     ["fact_coverage", "writers", "unresolved"], [], "its writers do not point at the unresolved writes"),
    ("an unresolved write with a mechanism that is neither", UNRESOLVED_ID, ["fact", "mechanism"], "other",
     "is not one of the two"),
    ("named_by without its coverage", PATH_ID, ["fact_coverage", "named_by"], Ellipsis,
     "no fact_coverage for named_by"),
    ("an unresolved write whose key is not its anchor", UNRESOLVED_ID, ["anchor", "symbol"], "h", "the key is not"),
    ("an unresolved write that carries another reason", UNRESOLVED_ID, ["coverage", "unresolved", 0, "why"], "x",
     "does not carry its own reason"),
    ("an outside write whose key is not its anchor", OUTSIDE_ID, ["anchor", "symbol"], "g", "the key is not"),
    ("an outside write with an empty root", OUTSIDE_ID, ["fact", "root"], "", "all non-empty"),
    ("an outside write with a mechanism that is neither", OUTSIDE_ID, ["fact", "mechanism"], "other",
     "is not one of the two"),
    ("an outside write that claims something unresolved", OUTSIDE_ID, ["coverage", "unresolved"],
     [{"module": "aew", "symbol": None, "why": "x"}], "has nothing unresolved"),
    # the designer: a root names a place, never a path of the machine the reference was made on
    ("an outside write whose root is a drive path", OUTSIDE_ID, ["fact", "root"], "C:\\work\\tmp", "never a path"),
    ("an outside write whose root is a home path", OUTSIDE_ID, ["fact", "root"], "~/work", "never a path"),
    # each alternative of PATH_LIKE alone (review of the placement pull request, F8): a drive, a home, a separator
    ("an outside write whose root is a drive and nothing else", OUTSIDE_ID, ["fact", "root"], "C:", "never a path"),
    ("an outside write whose root is a home and nothing else", OUTSIDE_ID, ["fact", "root"], "~", "never a path"),
    ("an outside write whose root has only a separator", OUTSIDE_ID, ["fact", "root"], "a/b", "never a path"),
    ("an outside write one of whose roots is a path", OUTSIDE_ID, ["fact", "root"],
     "a temporary directory; /var/tmp", "never a path"),
]


@pytest.mark.parametrize(("what", "rid", "path", "value", "fragment"), FAULTS, ids=[f[0] for f in FAULTS])
def test_each_planted_fault_in_a_family_record_is_refused_by_its_own_rule(what, rid, path, value, fragment):
    records = real_records()
    assert W.record_problems(records, KINDS) == []
    problems = W.record_problems(mutate(records, rid, path, value), KINDS)
    assert problems and any(fragment in p for p in problems), (what, problems)
