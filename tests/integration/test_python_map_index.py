"""The stored map exists after init and refreshes by committed source identity."""

import json
import sqlite3
import time
from contextlib import closing
from dataclasses import replace
from types import SimpleNamespace

import pytest
from aewflow import create_investigation, sample_project
from conftest import Project, git, make_git_repo
from fake_harness import POLICY, HarnessLab
from test_map_context import advance_main, select_map
from test_map_query import ctx
from test_map_refresh_at_use import LEAD

from aew.engine.api import Engine
from aew.harness import contract as K
from aew.harness.contract import maps_reads_snapshot
from aew.maps import python_index, query, service, slices, store
from aew.surface import contract as surface_contract
from aew.surface.context import SurfaceContext, switches_for
from aew.surface.run import run_tool


def test_init_publishes_a_repo_wide_index_and_reads_it_without_extracting(tmp_path, monkeypatch):
    source = "class Handler:\n    def run(self):\n        pass\n"
    repo = make_git_repo(tmp_path / "repo", {"src/run.py": source, "other/run.py": source, "src/empty.py": ""})
    project = Project(repo)
    result = project.ok("init", "--map-symbols", "python-ast", "--fetch-tool", "none")
    index = result["symbol_index"]
    assert (index["status"], index["files"], index["parsed"], index["reused"]) == ("built", 3, 2, 1)
    assert (repo / ".aew" / python_index.REL).is_file()
    engine = Engine.discover(repo)
    policy, _ = engine.execution_policy()
    assert maps_reads_snapshot(policy) == {"maps": {"reads": "structural", "symbols": "python-ast"}}

    # The in-process reads below (query.serve and the typed tool) prove a read parses nothing: the CLI reads run in a
    # subprocess this patch does not reach, and are checked here for their answers only.
    def unexpected_parse(_source):
        pytest.fail("map queries must not parse source")

    monkeypatch.setattr(python_index, "_extract", unexpected_parse)
    (repo / "src/run.py").write_text("class Uncommitted: pass\n", encoding="utf-8")
    all_rows = project.ok("map", "symbol", "Handler.run", "--json")
    assert [row["path"] for row in all_rows["items"]] == ["other/run.py", "src/run.py"]
    assert all_rows["freshness"]["semantic"]["index_root"] == index["root"]
    assert all_rows["coverage"]["complete"]
    assert len(all_rows["items"][0]["at"]["fact_sha256"]) == 64
    absent = project.ok("map", "symbol", "Absent", "--json")  # only Python here: an absent name is NOT_FOUND
    assert absent["terminal"] == "NOT_FOUND" and absent["coverage"]["complete"]
    context = replace(ctx(repo, engine.aew_root, scope=("src/**",)), symbols="python-ast")
    scoped = query.serve(context, "map.symbol", {"text": "Handler.run"})
    assert [row["path"] for row in scoped["items"]] == ["src/run.py"]
    assert scoped["omitted"]["by_scope"] == 1 and all_rows["omitted"]["by_scope"] == 0  # other/run.py
    lead = SurfaceContext.outside_session(switches=switches_for(engine))
    typed = run_tool(engine, lead, "map", {"read": "symbol", "text": "Handler.run"})
    assert typed["result"]["items"] == all_rows["items"]
    with closing(sqlite3.connect(engine.aew_root / python_index.REL)) as db:
        root, build_stats = db.execute("SELECT root, build FROM snapshot").fetchone()
        assert json.loads(root)["artifact_sha256"] == index["root"]
        assert json.loads(build_stats) == index


def test_refresh_reuses_unchanged_units_and_keeps_the_old_root(tmp_path):
    repo = make_git_repo(tmp_path / "repo", {
        "src/keep.py": "def same(): pass\n", "src/edit.py": "def old(): pass\n",
    })
    project = Project(repo)
    old = project.ok("init", "--map-symbols", "python-ast", "--fetch-tool", "none")["symbol_index"]
    project.token = project.ok("lead", "acquire", "--session-label", "index fixture")["token"]
    (repo / "src/edit.py").write_text("def new(): pass\n", encoding="utf-8")
    git("add", "src/edit.py", cwd=repo)
    git("commit", "-qm", "edit one definition", cwd=repo)
    pending = project.ok("map", "symbol", "new", "--json")
    head = git("rev-parse", "HEAD", cwd=repo)
    assert pending["terminal"] == "NOT_SUPPORTED"  # the step is the Lead's, at the commit read
    assert pending["coverage"]["cause"] == python_index.missing(head)
    assert f"the Lead builds it with aew map generate --commit {head}" in pending["coverage"]["cause"]

    new = project.lead("map", "generate", "--json")["symbol_index"]
    assert (new["status"], new["parsed"], new["reused"]) == ("built", 1, 1)
    assert new["root"] != old["root"]
    assert project.lead("map", "generate", "--json")["symbol_index"]["status"] == "reused"
    assert project.ok("map", "symbol", "new", "--json")["items"][0]["name"] == "new"
    answer = project.ok("map", "symbol", "old", "--commit", old["commit"], "--json")
    assert answer["items"][0]["name"] == "old" and answer["freshness"]["semantic"]["index_root"] == old["root"]


def test_an_unborn_branch_can_initialize_with_the_index_selected(tmp_path):
    git("init", "-q", "-b", "main", cwd=tmp_path)
    out = Project(tmp_path).ok("init", "--map-symbols", "python-ast", "--fetch-tool", "none")
    assert out["symbol_index"] == {"status": "unavailable", "reason": "no_commit"}


def test_refused_publication_publishes_no_snapshot_and_leaves_the_prior_one(tmp_path):
    repo = make_git_repo(tmp_path / "repo", {"code.py": "def old(): pass\n"})
    project = Project(repo)
    old = project.ok("init", "--map-symbols", "python-ast", "--fetch-tool", "none")["symbol_index"]
    (repo / "code.py").write_text("def new(): pass\n", encoding="utf-8")
    git("add", "code.py", cwd=repo)
    git("commit", "-qm", "edit one definition", cwd=repo)
    head = git("rev-parse", "HEAD", cwd=repo)
    aew_root = repo / ".aew"

    def refused():
        raise PermissionError("authorisation changed")

    with pytest.raises(PermissionError, match="authorisation changed"):
        python_index.build(aew_root, repo, head, authorize=refused)
    with closing(sqlite3.connect(aew_root / python_index.REL)) as db:
        assert db.execute("SELECT digest FROM snapshot").fetchall() == [(old["root"],)]
        assert db.execute("SELECT count(*) FROM member WHERE revision = ?", (head,)).fetchone() == (0,)
    # the parsed facts are kept (keyed by blob, never by commit), so the next build parses nothing again
    assert python_index.build(aew_root, repo, head)["parsed"] == 0


def test_a_build_out_of_time_keeps_what_it_parsed_and_the_next_one_continues(tmp_path, monkeypatch):
    repo = make_git_repo(tmp_path / "repo", {"a.py": "def a(): pass\n", "b.py": "def b(): pass\n"})
    head = git("rev-parse", "HEAD", cwd=repo)
    aew_root = tmp_path / ".aew"
    skew = [0.0]
    extract, real = python_index._extract, time.monotonic

    def slow_extract(source):
        skew[0] += python_index.SECONDS  # each parse uses the whole budget, on the index's clock only
        return extract(source)

    monkeypatch.setattr(python_index, "_extract", slow_extract)
    monkeypatch.setattr(python_index, "time", SimpleNamespace(monotonic=lambda: real() + skew[0]))
    engine = SimpleNamespace(aew_root=aew_root, repo_root=repo, authoritative_commit=lambda: head)
    first = service.refresh_symbol_index(engine)
    assert (first["status"], first["reason"]) == ("unavailable", "time_budget")
    assert f"aew map generate --commit {head}" in first["next"]
    with closing(sqlite3.connect(aew_root / python_index.REL)) as db:
        assert db.execute("SELECT count(*) FROM unit").fetchone() == (1,)
        assert db.execute("SELECT count(*) FROM snapshot").fetchone() == (0,)
    monkeypatch.undo()
    second = python_index.build(aew_root, repo, head)
    assert (second["status"], second["parsed"], second["reused"]) == ("built", 1, 1)


def test_python_ast_names_only_what_it_reads_and_answers_a_c_name_as_not_supported(tmp_path):
    repo = make_git_repo(tmp_path / "repo", {"lib/impl.c": "int cfunc(void) { return 0; }\n",
                                             "src/run.py": "def pyfunc():\n    pass\n"})
    project = Project(repo)
    assert project.ok("init", "--map-symbols", "python-ast", "--fetch-tool", "none")["symbol_index"][
        "other_sources"] == 1
    c_name = project.ok("map", "symbol", "cfunc", "--json")
    assert c_name["terminal"] == "NOT_SUPPORTED" and not c_name["coverage"]["complete"]
    assert "1 C/C++ source files are not read" in c_name["coverage"]["cause"]
    assert "macro expansion" not in c_name["coverage"]["unsupported"]
    assert c_name["freshness"]["semantic"]["configuration"] == "stored Python definitions and outlines"
    assert project.ok("map", "symbol", "pyfunc", "--json")["terminal"] == "SATISFIED"
    description = surface_contract.tool("map", switches_for(Engine.discover(repo))).description
    assert "stored Python definitions and outlines" in description and "C/C++" not in description
    rules = "\n".join(K.run_rules(K.LaunchContract(
        run="R-1", invocation="INV-1", work_unit="T-1", role="investigator", scope="observation", card=None,
        execution_profile={"harness": "fake"}, workspace="/w", expected_kinds=["discovery_record"],
        operations=["map.show", "map.search", "map.symbol", "map.outline"], pack_path="/p", pack_sha256="1" * 64,
        pack_text="PACK", continuation=None, run_dir="/r", extra={K.MAP_SYMBOLS: "python-ast"}, scratch="/r/s")))
    assert "stored Python definitions and outlines" in rules and "C/C++" not in rules


def index_failure(aew_root):
    path = aew_root / service.INDEX_FAILED_REL
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def index_told(pack):
    """What a dispatch's result tells the Lead of its index build, from the pack's sources: None when it published."""
    told = [s for s in (pack or {}).get("sources") or [] if s.get("name") == slices.INDEX_SOURCE]
    return told[0]["symbol_index"] if told else None


def test_a_dispatch_builds_its_bases_snapshot_and_a_failed_build_never_fails_the_dispatch(tmp_path):
    lab = HarnessLab.create(sample_project(tmp_path), tmp_path, policy={
        **POLICY, "maps": {"reads": "structural", "symbols": "python-ast"},
    })
    try:
        project = lab.project
        aew_root = project.root / ".aew"
        store_path = aew_root / python_index.REL
        store_path.mkdir(parents=True)  # a directory where the store goes: every build there fails
        blocked = lab.lead("work", "dispatch", create_investigation(project, tmp_path))
        assert blocked["invocation"]
        # the Lead is told, in the dispatch's result and in the pack's map line, and the store records it
        told = index_told(blocked["pack"])
        assert told["status"] == "unavailable" and "aew map generate --commit" in told["next"]
        assert index_failure(aew_root)["commit"] == told["commit"]
        store_path.rmdir()
        ticket = create_investigation(project, tmp_path)
        out = lab.lead("work", "dispatch", ticket)
        base = Engine.discover(project.root).store.read()["invocations"][out["invocation"]]["snapshot"]["base_revision"]
        with closing(sqlite3.connect(store_path)) as db:
            assert db.execute("SELECT revision FROM snapshot").fetchall() == [(base,)]
        assert index_told(out["pack"]) is None and index_failure(aew_root) is None
    finally:
        lab.cleanup()


def test_a_dispatch_publishes_the_index_only_while_its_lead_holds_the_seat(tmp_path, monkeypatch):
    """The dispatch caller's re-check: the Lead its transaction authenticated must still hold the seat when the index
    publishes. Refused, nothing is published and the dispatch goes on, telling the Lead."""
    lab = HarnessLab.create(sample_project(tmp_path), tmp_path, policy={
        **POLICY, "maps": {"reads": "structural", "symbols": "python-ast"},
    })
    try:
        project = lab.project
        aew_root = project.root / ".aew"
        engine = Engine.discover(project.root)
        seat = engine.store.read_committed()["lead"]
        checked, real = [], service.lead_still_seated

        def taken_over(k, lead):
            real(k, lead)  # the real check passes: the seat is this Lead's
            checked.append(lead)
            moved = SimpleNamespace(store=SimpleNamespace(read_committed=lambda: {
                **k.store.read_committed(), "lead": {**seat, "generation": seat["generation"] + 1}}))
            real(moved, lead)  # and a takeover since refuses

        monkeypatch.setattr(service, "lead_still_seated", taken_over)
        out = engine.work_dispatch(token=project.token, work_id=create_investigation(project, tmp_path))
        assert out["invocation"]
        assert [lead["token_id"] for lead in checked] == [seat["token_id"]]
        assert index_told(out["pack"])["reason"] == "STALE_AUTHORITY"
        with closing(sqlite3.connect(aew_root / python_index.REL)) as db:
            assert db.execute("SELECT count(*) FROM snapshot").fetchone() == (0,)
    finally:
        lab.cleanup()


def test_init_publishes_the_index_only_while_its_pins_are_in_force(tmp_path, monkeypatch):
    """The init caller's re-check: the pins `aew init` wrote must still be in force when the index publishes."""
    from aew.cli import commands
    from aew.cli.main import build_parser

    repo = make_git_repo(tmp_path / "repo", {"code.py": "def f(): pass\n"})
    checked, real = [], service.pins_unchanged

    def moved(engine, pins):
        real(engine, pins)  # the real check passes: init's own pins are in force
        checked.append(pins)
        real(engine, {**pins, "manifest": "0" * 64})  # and an adopt since refuses

    monkeypatch.setattr(service, "pins_unchanged", moved)
    args = build_parser().parse_args(["-C", str(repo), "init", "--map-symbols", "python-ast", "--fetch-tool", "none"])
    out = commands._init(args)
    assert len(checked) == 1 and checked[0]["manifest"]
    assert (out["symbol_index"]["status"], out["symbol_index"]["reason"]) == ("unavailable", "STALE_POLICY")
    with closing(sqlite3.connect(repo / ".aew" / python_index.REL)) as db:
        assert db.execute("SELECT count(*) FROM snapshot").fetchone() == (0,)
    assert index_failure(repo / ".aew")["reason"] == "STALE_POLICY"


@pytest.mark.serial  # how long this takes is what it asserts
def test_a_dispatchs_map_work_shares_one_bound_and_the_index_gets_only_the_time_left(tmp_path, monkeypatch):
    p = sample_project(tmp_path)
    select_map(p)
    head = advance_main(p, "moved.txt")
    monkeypatch.setattr(service, "REFRESH_S", 2.0)
    real_build, given = service.build, []

    def slow_structural(repo, commit, **kw):
        time.sleep(1.2)
        return real_build(repo, commit, **kw)

    monkeypatch.setattr(service, "build", slow_structural)
    monkeypatch.setattr(python_index, "_extract", lambda source: (time.sleep(0.5), ([], None))[1])
    engine = SimpleNamespace(aew_root=p.root / ".aew", repo_root=p.root, authoritative_commit=lambda: head)

    def index(seconds):
        given.append(seconds)
        return service.refresh_symbol_index(engine, commit=head, seconds=seconds)

    start = time.monotonic()
    entry, lines = slices.pin(p.root / ".aew", p.root, head, [], lead=LEAD, head=head, index=index)
    took = time.monotonic() - start
    assert len(given) == 1 and given[0] <= 2.0 - 1.2  # the index has only what the refresh left
    assert took < 2.0 + 0.75, took  # one bound on both, plus the freshness reads around them
    # the pack's map line tells the worker and the Lead, and a regenerated pack renders the same line
    assert "python index at dispatch: no snapshot of the work's base (time_budget" in entry["refresh"]
    assert any("python index at dispatch" in line for line in lines)
    assert slices.lines(p.root / ".aew", p.root, entry, []) == lines


@pytest.mark.serial  # how long this takes is what it asserts
def test_a_build_waits_for_another_writers_lock_only_for_its_time_left(tmp_path):
    repo = make_git_repo(tmp_path / "repo", {"a.py": "def a(): pass\n"})
    head = git("rev-parse", "HEAD", cwd=repo)
    aew_root = tmp_path / ".aew"
    with store.index_writer(aew_root, lock_wait_s=1.0):
        pass  # the store exists
    with closing(sqlite3.connect(aew_root / python_index.REL)) as other:
        other.execute("BEGIN IMMEDIATE")  # another build holds the write lock
        start = time.monotonic()
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            python_index.build(aew_root, repo, head, seconds=0.5)
        took = time.monotonic() - start
        other.rollback()
    assert took < 0.5 + 0.75, took  # not the 5 s a single wait allows


def test_units_parsed_before_the_first_batch_commit_are_kept_when_the_build_stops(tmp_path, monkeypatch):
    """The writer keeps what it holds when it closes, whatever stopped the build: here before any batch commit."""
    repo = make_git_repo(tmp_path / "repo", {"a.py": "def a(): pass\n", "b.py": "def b(): pass\n"})
    head = git("rev-parse", "HEAD", cwd=repo)
    aew_root = tmp_path / ".aew"
    skew = [0.0]
    extract, real = python_index._extract, time.monotonic

    def slow_extract(source):
        skew[0] += python_index.SECONDS
        return extract(source)

    monkeypatch.setattr(python_index, "COMMIT_SECONDS", 1e9)  # no batch commit during the walk
    monkeypatch.setattr(python_index, "_extract", slow_extract)
    monkeypatch.setattr(python_index, "time", SimpleNamespace(monotonic=lambda: real() + skew[0]))
    with pytest.raises(python_index.TimeBudget):
        python_index.build(aew_root, repo, head)
    with closing(sqlite3.connect(aew_root / python_index.REL)) as db:
        assert db.execute("SELECT count(*) FROM unit").fetchone() == (1,)
