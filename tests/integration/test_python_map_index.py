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
from test_map_query import ctx

from aew.engine.api import Engine
from aew.harness import contract as K
from aew.harness.contract import maps_reads_snapshot
from aew.maps import python_index, query, service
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


def test_a_dispatch_builds_its_bases_snapshot_and_a_failed_build_never_fails_the_dispatch(tmp_path):
    lab = HarnessLab.create(sample_project(tmp_path), tmp_path, policy={
        **POLICY, "maps": {"reads": "structural", "symbols": "python-ast"},
    })
    try:
        project = lab.project
        store_path = project.root / ".aew" / python_index.REL
        store_path.mkdir(parents=True)  # a directory where the store goes: every build there fails
        blocked = create_investigation(project, tmp_path)
        assert lab.lead("work", "dispatch", blocked)["invocation"]
        store_path.rmdir()
        ticket = create_investigation(project, tmp_path)
        invocation = lab.lead("work", "dispatch", ticket)["invocation"]
        base = Engine.discover(project.root).store.read()["invocations"][invocation]["snapshot"]["base_revision"]
        with closing(sqlite3.connect(store_path)) as db:
            assert db.execute("SELECT revision FROM snapshot").fetchall() == [(base,)]
    finally:
        lab.cleanup()
