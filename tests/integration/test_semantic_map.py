"""UAT slice for committed, scope-bounded syntax reads."""

import json
import shutil
import sys
import time
from dataclasses import replace

import pytest
from aewflow import sample_project
from test_map_query import ctx, g, make_repo

from aew.cli.main import main
from aew.engine.api import Engine
from aew.harness import bridge, contract
from aew.maps import query, semantic
from aew.maps.canonical import sha256
from aew.surface import contract as surface
from aew.surface.context import SurfaceContext, switches_for
from aew.surface.run import run_tool
from aew.util import dump_yaml, load_yaml


def test_symbol_reads_use_committed_blobs_and_preserve_their_path_and_scope(tmp_path, monkeypatch):
    repo = make_repo(tmp_path / "repo", {
        "src/main.c": b"int run_job(void) { return 1; }\n",
        "src/copy.c": b"int run_job(void) { return 1; }\n",
        "other/main.c": b"int hidden_job(void) { return 2; }\n",
        "src/skip.c": semantic.LFS_PREFIX + b"oid sha256:1234\nsize 10\n",
    })
    original = g("rev-parse", "HEAD", cwd=repo)
    (repo / "src/main.c").write_text("int worktree_only(void) { return 7; }\n", encoding="utf-8")
    binary = tmp_path / "provider"
    binary.write_bytes(b"fixture extractor")
    digest = sha256(binary.read_bytes())
    monkeypatch.setattr(semantic, "_sandbox", lambda: "/unused")
    monkeypatch.setattr(semantic, "_provider", lambda: (binary, {"id": "fixture", "version": "1", "sha256": digest}))

    def run(_bwrap, scratch, names, _deadline):
        assert len(names) == 1 and names[0].endswith(".c")
        assert (scratch / "inputs" / names[0]).read_bytes() == b"int run_job(void) { return 1; }\n"
        return json.dumps({"_type": "tag", "path": names[0], "name": "run_job", "kind": "function", "line": 1}).encode()

    monkeypatch.setattr(semantic, "_run", run)
    basis = replace(ctx(repo, repo / ".aew", scope=("src/**",), commit=original), symbols=True)
    got = query.serve(basis, "map.symbol", {"text": "run_job"})
    assert got["terminal"] == "SATISFIED" and got["observation"] == "static_inference"
    assert got["evidence_class"] == "AGENT_REACHABLE_DERIVED"
    assert [(row["path"], row["line"]) for row in got["items"]] == [("src/copy.c", 1), ("src/main.c", 1)]
    assert got["basis"]["commit"] == original
    assert got["freshness"]["semantic"]["extractor"]["sha256"] == digest
    assert got["omitted"]["by_scope"] == 1 and got["coverage"]["skipped"] == {"lfs_pointer": 1}
    assert not got["coverage"]["complete"]
    assert query.serve(basis, "map.symbol", {"text": "worktree_only"})["terminal"] == "NOT_SUPPORTED"
    outline = query.serve(basis, "map.outline", {"text": "./src/main.c"})
    assert outline["coverage"]["complete"] and [row["name"] for row in outline["items"]] == ["run_job"]
    assert query.serve(basis, "map.outline", {"text": "src/nonexistent.c"})["terminal"] == "NOT_FOUND"
    hidden = query.serve(basis, "map.outline", {"text": "other/missing.c"})
    assert hidden["terminal"] == "NOT_SUPPORTED" and "outside" in hidden["coverage"]["cause"]


def test_opt_in_is_pinned_at_worker_launch_and_leaves_the_existing_map_schema_intact(tmp_path):
    project = sample_project(tmp_path)
    engine = Engine.discover(project.root)
    structural = {"maps": {"reads": "structural"}}
    opted_in = {"maps": {"reads": "structural", "symbols": "ctags"}}
    runs = [{"run": "R-1", **contract.maps_reads_snapshot(policy)} for policy in (structural, opted_in)]
    for run_entry, enabled in zip(runs, (False, True), strict=True):
        operations = engine._harness.operations_of({"role": "investigator", "runs": [run_entry]})
        assert ("map.symbol" in operations and "map.outline" in operations) == enabled
        assert set(bridge.MAP_OPERATIONS) <= set(operations)
    for switches, names in (({surface.MAPS}, ["show", "search"]),
                            ({surface.MAPS, surface.MAP_SYMBOLS}, ["show", "search", "symbol", "outline"])):
        assert surface.catalog(frozenset(switches))["map"].input_schema["properties"]["read"]["enum"] == names
    assert project.aew("map", "symbol", "main", "--json").json["terminal"] == "NOT_SUPPORTED"


@pytest.mark.parametrize(("spelling", "path"), [(r"./src/file\name.c", r"src/file\name.c"),
                                               (r"\leading.c", r"\leading.c")])
def test_outline_preserves_literal_path_and_reports_file_budget_separately(tmp_path, monkeypatch, spelling, path):
    repo = make_repo(tmp_path / "repo", {"src/other.c": b"int other;\n"})

    def definitions(_repo, _commit, *, scope, **selector):
        assert selector == {"path": path} and not scope
        return semantic.Symbols([], skipped={"blob_size_cap": 1})

    monkeypatch.setattr(semantic, "definitions", definitions)
    answer = query.serve(replace(ctx(repo, repo / ".aew"), symbols=True), "map.outline", {"text": spelling})
    assert answer["terminal"] == "EXHAUSTED_BUDGET"
    assert answer["coverage"]["skipped"] == {"blob_size_cap": 1}
    assert answer["omitted"]["by_cap"] == 0 and answer["omitted"]["unknown"] == ["by_cap"]


def test_selected_cpp_suffix_and_answer_byte_cap(tmp_path, monkeypatch):
    sources = {f"src/{number:02d}{'x' * 170}.C": b"namespace store { int version() { return 1; } }\n"
               for number in range(8)}
    repo = make_repo(tmp_path / "repo", sources)
    binary = tmp_path / "provider"
    binary.write_bytes(b"fixture")
    digest = sha256(binary.read_bytes())
    monkeypatch.setattr(semantic, "_sandbox", lambda: "/unused")
    monkeypatch.setattr(semantic, "_provider", lambda: (binary, {"id": "fixture", "version": "1", "sha256": digest}))

    def run(_bwrap, _scratch, names, _deadline):
        [filename] = names
        assert filename.endswith(".C")
        return json.dumps({"_type": "tag", "path": filename, "name": "version", "scope": "store", "line": 1}).encode()

    monkeypatch.setattr(semantic, "_run", run)
    monkeypatch.setattr(query, "MAX_ANSWER_BYTES", 3000)
    basis = replace(ctx(repo, repo / ".aew"), symbols=True)
    answer = query.serve(basis, "map.symbol", {"text": "store::version"})
    assert 0 < len(answer["items"]) < len(sources)
    assert answer["omitted"]["by_budget"] > 0 and not answer["coverage"]["complete"]


def test_opted_in_cli_and_typed_lead_share_the_same_python_map_facts(tmp_path, monkeypatch, capsys):
    project = sample_project(tmp_path)
    policy = project.root / ".aew/policy/execution.yaml"
    doc = load_yaml(policy.read_text(encoding="utf-8"))
    doc["maps"].update(reads="structural", symbols="ctags")
    policy.write_text(dump_yaml(doc), encoding="utf-8")
    project.pin_policy()
    engine = Engine.discover(project.root)
    calls = []

    def definitions(_repo, commit, *, name=None, path=None, scope=()):
        calls.append((name, path, scope))
        return semantic.Symbols([{"name": "plus", "path": "calc/core.py", "line": 1,
                                  "at": {"commit": commit}, "language": "Python"}], files=1,
                                provider={"id": "fixture", "version": "1", "sha256": "1" * 64})

    monkeypatch.setattr(semantic, "definitions", definitions)
    context = SurfaceContext.outside_session(switches=switches_for(engine))
    for read, text in (("symbol", "plus"), ("outline", "calc/core.py")):
        assert main(["-C", str(project.root), "map", read, text, "--json"]) == 0
        cli = json.loads(capsys.readouterr().out)
        typed = run_tool(engine, context, "map", {"read": read, "text": text})
        assert typed["ok"] and typed["result"]["terminal"] == "SATISFIED"
        assert cli["items"] == typed["result"]["items"]
        assert cli["basis"]["commit"] == typed["result"]["basis"]["commit"]
    assert calls == [("plus", None, ()), ("plus", None, ()), (None, "calc/core.py", ()), (None, "calc/core.py", ())]


@pytest.mark.skipif(not sys.platform.startswith("linux") or shutil.which("bwrap") is None,
                    reason="the contained extractor runs under Linux bubblewrap")
def test_the_real_contained_extractor_starts_and_a_failure_names_bubblewraps_own_complaint(tmp_path):
    """The real ``_run``, with the real bubblewrap: every option it passes is accepted (bubblewrap refuses an unknown
    one before it runs anything), and the extractor, here bytes no kernel can execute, fails with bubblewrap's own
    line in the cause instead of a bare failure."""
    (tmp_path / "inputs").mkdir()
    (tmp_path / "inputs" / "a.c").write_text("int a;\n")
    (tmp_path / "ctags").write_bytes(b"not an executable\n")
    (tmp_path / "ctags").chmod(0o500)
    with pytest.raises(semantic.ExtractorFailed) as failed:
        semantic._run(shutil.which("bwrap"), tmp_path, ["a.c"], time.monotonic() + semantic.SECONDS)
    assert failed.value.reason.startswith("bwrap: execvp /ctags: "), failed.value.reason
    assert "Unknown option" not in failed.value.reason


def test_a_failed_extractor_is_named_in_the_symbols_cause(tmp_path, monkeypatch):
    repo = make_repo(tmp_path / "repo", {"src/main.c": b"int run_job(void) { return 1; }\n"})
    binary = tmp_path / "provider"
    binary.write_bytes(b"fixture extractor")
    monkeypatch.setattr(semantic, "_sandbox", lambda: "/unused")
    monkeypatch.setattr(semantic, "_provider", lambda: (binary, {"id": "fixture", "version": "1",
                                                                  "sha256": sha256(binary.read_bytes())}))

    def run(*_args):
        raise semantic.ExtractorFailed("bwrap: Unknown option --example")

    monkeypatch.setattr(semantic, "_run", run)
    got = semantic.definitions(repo, g("rev-parse", "HEAD", cwd=repo))
    assert got.items == [] and got.cause == "the contained extractor failed: bwrap: Unknown option --example"
