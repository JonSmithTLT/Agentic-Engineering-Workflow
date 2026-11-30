"""UAT slice for committed, scope-bounded C/C++ syntax reads."""

import json
from dataclasses import replace

from aewflow import sample_project
from test_map_query import ctx, g, make_repo

from aew.engine.api import Engine
from aew.harness import bridge, contract
from aew.harness.containment import layout
from aew.maps import query, semantic
from aew.maps.canonical import sha256
from aew.surface import contract as surface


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
    monkeypatch.setattr(layout, "find_bwrap", lambda: "/unused")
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
    assert got["omitted"]["by_scope"] == 1 and got["omitted"]["by_cap"] == 1
    assert not got["coverage"]["complete"]
    assert query.serve(basis, "map.symbol", {"text": "worktree_only"})["terminal"] == "NOT_SUPPORTED"
    outline = query.serve(basis, "map.outline", {"text": "src/main.c"})
    assert outline["coverage"]["complete"] and [row["name"] for row in outline["items"]] == ["run_job"]
    assert query.serve(basis, "map.outline", {"text": "src/nonexistent.c"})["terminal"] == "NOT_FOUND"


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
