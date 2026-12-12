"""CI lanes and shards (docs/implementation/testing-and-ci-strategy.md): every test runs in exactly one
lane and one shard, serial tests never run under xdist, and a session that changes shared state fails."""

from __future__ import annotations

import importlib.util
import json
import os
import random
import statistics
import subprocess
import sys
from pathlib import Path

import lanes
import pytest
from conftest import IS_WINDOWS

HELPERS = Path(lanes.__file__).resolve().parent


# ------------------------------------------------------------------ pure rules


@pytest.mark.parametrize(("path", "markers", "lane"), [
    ("tests/unit/test_store.py", [], "fast"),
    ("tests/test_spec_pin.py", ["parametrize"], "fast"),
    ("tests/integration/test_integration.py", [], "integration"),
    ("tests/integration/test_integration.py", ["acceptance"], "acceptance"),
    ("tests/acceptance/test_at1_serial_lifecycle.py", ["acceptance"], "acceptance"),
    ("tests/integration/test_store_processes.py", ["serial", "acceptance"], "serial"),
    ("tests/regression/test_compositions.py", [], "regression"),
    ("tests/regression/test_composition_walk.py", ["exploratory", "parametrize"], "adversarial"),
    ("tests/unit/test_x.py", ["serial"], "serial"),
    ("tests/live/test_opencode_live.py", [], "live"),
    ("tests/live/test_opencode_live.py", ["serial", "acceptance"], "live"),
])
def test_lane_rules_first_match_wins(path, markers, lane):
    assert lanes.lane_of(path, markers) == lane


class _Config:
    def __init__(self, root: Path, live: bool) -> None:
        self.rootpath, self._live = root, live

    def getoption(self, name: str) -> bool:
        assert name == "aew_live"
        return self._live


def test_the_live_lane_is_collected_only_on_request(tmp_path):
    (tmp_path / "tests" / "live").mkdir(parents=True)
    live_test = tmp_path / "tests" / "live" / "test_x.py"
    assert lanes.ignore_collect(live_test, _Config(tmp_path, live=False)) is True
    assert lanes.ignore_collect(live_test, _Config(tmp_path, live=True)) is None
    assert lanes.ignore_collect(tmp_path / "tests" / "unit" / "test_y.py", _Config(tmp_path, live=False)) is None


@pytest.mark.parametrize("path", ["tests/test_new_thing.py", "tests/acceptance/test_x.py", "tests/e2e/test_y.py"])
def test_a_test_outside_every_lane_is_unclassified(path):
    with pytest.raises(lanes.Unclassified, match="belongs to no CI lane"):
        lanes.lane_of(path, [])


def test_partition_is_total_disjoint_and_deterministic():
    rng = random.Random(7)
    ids = [f"tests/regression/test_{i:03d}.py::t[{j}]" for i in range(40) for j in range(3)]
    durations = {n: rng.uniform(0.01, 40) for n in ids if rng.random() < 0.8}  # some tests have no record
    for shards in range(1, 7):
        bins = lanes.partition(ids, durations, shards)
        flat = [n for b in bins for n in b]
        assert sorted(flat) == sorted(ids) and len(flat) == len(set(flat))
        assert bins == lanes.partition(list(reversed(ids)), dict(durations), shards)  # input order irrelevant
    weight = lanes.weights(ids, durations)
    loads = [sum(weight[n] for n in b) for b in lanes.partition(ids, durations, 4)]
    assert max(loads) - min(loads) <= max(weight.values()) + 1e-9  # greedy LPT: within one test of balance


def test_an_untimed_test_weighs_what_its_file_then_its_directory_then_the_suite_takes():
    """The nightly of 2026-10-28: the suite's mean put 2,516 untimed tests at 6.02 s each, about ten times their cost,
    and a new unit test costs a unit test's time."""
    durations = {"tests/unit/test_a.py::x": 0.2, "tests/unit/test_a.py::y": 0.4, "tests/unit/test_b.py::x": 0.6,
                 "tests/integration/test_c.py::x": 30.0}
    new = ["tests/unit/test_a.py::z", "tests/unit/test_new.py::x", "tests/regression/test_new.py::x"]
    weight = lanes.weights([*durations, *new], durations)
    assert weight["tests/unit/test_a.py::z"] == pytest.approx(0.3)  # its file's
    assert weight["tests/unit/test_new.py::x"] == pytest.approx(0.4)  # its directory's
    assert weight["tests/regression/test_new.py::x"] == pytest.approx(statistics.fmean(durations.values()))
    assert {n: weight[n] for n in durations} == durations  # a recorded one is its own


def test_tests_recorded_at_zero_are_spread_over_the_shards_never_piled_into_one():
    """A weight of 0 never raises a shard's load, so every such test went to the same shard: all 2,147 recorded zeros
    of the 10-25 nightly ran in its Windows shard 1/8 (2,806 tests, about 660 in each other)."""
    durations = {f"tests/unit/test_z.py::t{i}": 0.0 for i in range(30)}
    assert [len(b) for b in lanes.partition(list(durations), durations, 3)] == [10, 10, 10]
    assert set(lanes.weights(list(durations), durations).values()) == {lanes.LEAST_WEIGHT_S}


def test_partition_without_durations_is_round_robin_by_nodeid():
    ids = [f"t{i}" for i in range(7)]
    assert lanes.partition(ids, {}, 3) == [["t0", "t3", "t6"], ["t1", "t4"], ["t2", "t5"]]


@pytest.mark.parametrize("spec", ["0/2", "3/2", "a/b", "2"])
def test_bad_shard_spec_is_a_usage_error(spec):
    with pytest.raises(pytest.UsageError):
        lanes.parse_shard(spec)


def test_durations_prefer_the_platform_and_fill_from_others():
    data = {"platforms": {"linux": {"a": 1.0, "b": 2.0}, "win32": {"a": 5.0}}}
    assert lanes.durations_for("win32", data) == {"a": 5.0, "b": 2.0}
    assert lanes.durations_for("darwin", {}) == {}


@pytest.mark.parametrize(("phases", "outcome"), [
    ({"setup": "passed", "call": "passed", "teardown": "passed"}, "passed"),
    ({"setup": "skipped"}, "skipped"),
    ({"setup": "passed", "call": "failed", "teardown": "passed"}, "failed"),
    ({"setup": "failed"}, "error"),
    ({"setup": "passed", "call": "passed", "teardown": "failed"}, "error"),
    ({"setup": "passed", "call": "xfailed", "teardown": "passed"}, "xfailed"),
    ({"setup": "passed", "call": "xpassed", "teardown": "passed"}, "xpassed"),
])
def test_outcome_of_phases(phases, outcome):
    assert lanes.outcome_of(phases) == outcome


# ------------------------------------------------------------------ the plugin, black-box in a scratch project

CONFTEST = f'''
import sys
sys.path.insert(0, {str(HELPERS)!r})
import lanes
from lanes import process_isolation


def pytest_addoption(parser):
    lanes.addoption(parser)


def pytest_configure(config):
    lanes.configure(config)
'''
PYPROJECT = '''[tool.pytest.ini_options]
addopts = "--strict-markers"
markers = ["acceptance(id): a", "serial: s", "exploratory: e"]
'''
FILES = {
    "tests/unit/test_a.py": "def test_a1(): pass\ndef test_a2(): pass\ndef test_a3(): pass\n",
    "tests/integration/test_b.py": ("import pytest\n\ndef test_b1(): pass\n\n"
                                    "@pytest.mark.serial\ndef test_b_serial(): pass\n"),
    "tests/regression/test_c.py": "import pytest\n\n@pytest.mark.parametrize('i', range(5))\ndef test_c(i): pass\n",
}


def scratch(tmp_path: Path, extra: dict[str, str] | None = None) -> Path:
    root = tmp_path / "proj"
    for rel, text in {"pyproject.toml": PYPROJECT, "tests/conftest.py": CONFTEST, **FILES, **(extra or {})}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def inner_pytest(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "AEW_"))}
    kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW} if IS_WINDOWS else {}
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *args], cwd=root,
                          env=env, capture_output=True, text=True, timeout=300, **kwargs)


def test_lane_report_records_the_whole_collection_and_only_the_lane_results(tmp_path):
    root = scratch(tmp_path)
    proc = inner_pytest(root, "--lane", "integration", "--lane-report", "out/r.json")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    report = json.loads((root / "out/r.json").read_text(encoding="utf-8"))
    assert report["schema"] == lanes.REPORT_SCHEMA and report["lane"] == "integration"
    assert len(report["collected"]) == 10
    assert list(report["results"]) == ["tests/integration/test_b.py::test_b1"]
    assert report["results"]["tests/integration/test_b.py::test_b1"]["outcome"] == "passed"
    # Every collected test's lane, so assurance can require exactly a reduced tier's lanes (CI redesign P1).
    assert set(report["lanes"]) == set(report["collected"])
    assert report["lanes"]["tests/integration/test_b.py::test_b_serial"] == "serial"
    assert report["lanes"]["tests/unit/test_a.py::test_a1"] == "fast"


def test_shards_partition_a_lane_exactly_once(tmp_path):
    root = scratch(tmp_path)
    ran = []
    for k in (1, 2, 3):
        proc = inner_pytest(root, "--lane", "regression", "--shard", f"{k}/3", "--lane-report", f"r{k}.json")
        assert proc.returncode == 0, proc.stdout + proc.stderr
        ran += json.loads((root / f"r{k}.json").read_text(encoding="utf-8"))["results"]
    assert sorted(ran) == [f"tests/regression/test_c.py::test_c[{i}]" for i in range(5)]


def test_an_unclassified_test_stops_the_run(tmp_path):
    root = scratch(tmp_path, {"tests/misc/test_d.py": "def test_d(): pass\n"})
    proc = inner_pytest(root)
    assert proc.returncode == pytest.ExitCode.USAGE_ERROR
    assert "tests/misc/test_d.py belongs to no CI lane" in proc.stderr


def test_a_leaked_environment_variable_fails_the_leaking_test(tmp_path):
    root = scratch(tmp_path,
                   {"tests/unit/test_leak.py": "import os\n\ndef test_leak():\n    os.environ['AEW_X'] = '1'\n"})
    proc = inner_pytest(root, "tests/unit/test_leak.py")
    assert proc.returncode == 1 and "test leaked process state" in proc.stdout


def test_a_leaked_git_variable_fails_the_leaking_test(tmp_path):
    """The variable that redirected the 2026-11-08 run's git: no test may leave one for the tests after it."""
    root = scratch(tmp_path,
                   {"tests/unit/test_leak.py": "import os\n\ndef test_leak():\n    os.environ['GIT_DIR'] = 'x'\n"})
    proc = inner_pytest(root, "tests/unit/test_leak.py")
    assert proc.returncode == 1 and "test leaked process state" in proc.stdout


def test_a_session_that_writes_into_the_checkout_fails_the_isolation_guard(tmp_path):
    root = scratch(tmp_path, {"tests/unit/test_w.py": ("from pathlib import Path\n\n"
                                                       "def test_w():\n    Path('stray.txt').write_text('x')\n")})
    for args in (["init", "-q"], ["add", "-A"],
                 ["-c", "user.name=t", "-c", "user.email=t@invalid", "commit", "-qm", "i"]):
        subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)
    proc = inner_pytest(root, "tests/unit/test_w.py")
    assert proc.returncode == 1 and "isolation guard" in proc.stdout


@pytest.mark.skipif(importlib.util.find_spec("xdist") is None, reason="pytest-xdist not installed (extra: parallel)")
def test_serial_tests_are_refused_under_xdist(tmp_path):
    root = scratch(tmp_path)
    proc = inner_pytest(root, "tests/integration", "-n", "2")
    assert proc.returncode == 1
    assert "1 passed, 1 error" in proc.stdout and "must never share the machine" in proc.stdout


def test_isolation_guard_reports_only_what_changed():
    before = {"status": 0, "dirty": {" M a.py": "1", "?? b.txt": "2"}, "global_git_config": (0, "x")}
    after = {"status": 0, "dirty": {" M a.py": "9", "?? c.txt": "3"}, "global_git_config": (0, "y")}
    assert lanes.describe_change(before, after) == [
        "content changed:  M a.py", "vanished: ?? b.txt", "appeared: ?? c.txt", "the global git config changed"]
    assert lanes.describe_change(before, dict(before)) == []


@pytest.mark.parametrize("workers", [[], ["-n", "2"]], ids=["in-process", "xdist"])
def test_the_lane_report_counts_each_tests_cli_calls_including_its_fixtures(tmp_path, workers):
    """The cost record's "CLI calls per test" (register E43): counted where the test runs, reported by the process that
    writes the lane report, with xdist in between."""
    root = scratch(tmp_path, {"tests/integration/test_calls.py": (
        "import pytest\nimport lanes\n\n@pytest.fixture\ndef started():\n    lanes.count_cli_call()\n\n"
        "def test_three(started):\n    lanes.count_cli_call()\n    lanes.count_cli_call()\n\n"
        "def test_none():\n    pass\n")})
    proc = inner_pytest(root, "--lane", "integration", *workers, "--lane-report", "r.json")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    report = json.loads((root / "r.json").read_text(encoding="utf-8"))
    assert report["cli_calls"] == {"tests/integration/test_calls.py::test_three": 3}


@pytest.mark.parametrize("args", [[], ["-n", "2"]], ids=["serial", "xdist"])
def test_failed_setup_teardown_and_collection_keep_pytest_causes(tmp_path, args, monkeypatch):
    root = scratch(tmp_path, {"tests/unit/test_broken.py": """
import pytest

@pytest.fixture
def broken():
    raise LookupError("fixture setup cause")

@pytest.fixture
def cleanup():
    yield
    raise OSError("fixture teardown cause")

def test_setup(broken): pass
def test_teardown(cleanup): raise AssertionError("call cause")
"""})
    report = tmp_path / "report.json"
    proc = inner_pytest(root, *args, "tests/unit/test_broken.py", f"--lane-report={report}")
    assert proc.returncode == 1, proc.stdout + proc.stderr
    doc = json.loads(report.read_text())
    assert doc["complete"] is True
    phases = {failure["phase"]: failure for result in doc["results"].values() for failure in result["failures"]}
    expected = {"setup": "fixture setup cause", "call": "call cause", "teardown": "fixture teardown cause"}
    for phase, message in expected.items():
        assert message in phases[phase]["crash"] and message in phases[phase]["longrepr"]

    from test_ci_tools import _load

    # The ordinary collector and lane reporter observe independent sides of the native collection notification.
    conf = root / "tests/conftest.py"
    conf.write_text(conf.read_text() + "    import autopsy\n    autopsy.configure(config)\n")
    raw = tmp_path / "raw"
    raw.mkdir()
    report = raw / "report.json"
    (root / "tests/unit/test_broken.py").write_text('raise RuntimeError("module collection cause")\n')
    proc = inner_pytest(root, *args, "tests/unit/test_broken.py", f"--lane-report={report}")
    assert proc.returncode != 0, proc.stdout + proc.stderr
    result = json.loads(report.read_text())["results"]["tests/unit/test_broken.py"]
    assert result["outcome"] == "error"
    [failure] = result["failures"]
    assert failure["phase"] == "collect" and "module collection cause" in failure["longrepr"]
    assert "module collection cause" in failure["crash"]
    assert proc.returncode == (1 if args else 2)
    assert list(raw.rglob("reason.collect.*.txt"))
    (raw / "runner-resources-test-exit.txt").write_text(json.dumps({"lane_exit": proc.returncode}))
    artifacts = tmp_path / "published"
    artifacts.mkdir()
    _load("evidence_inputs").prepare(raw, artifacts / "case-watchdog-input", job="my job", copy_priority=False)
    (artifacts / "case-names").rename(artifacts / "case-running")
    stage = _load("stage_evidence")
    monkeypatch.setattr(stage, "scan", lambda *args: {})
    stage.stage(raw, artifacts / "case")
    stage.stage(raw, artifacts / "lane-report-case", reports_only=True)
    jobs = [{"name": "my job", "conclusion": "failure"}]
    check = _load("check_evidence_run").check_jobs
    assert check(artifacts, jobs) == []
    for copy in artifacts.rglob("report.json"):
        doc = json.loads(copy.read_text())
        doc["results"] = {}
        copy.write_text(json.dumps(doc))
    defects = check(artifacts, jobs)
    assert any("[failure-report]" in defect and "(collect)" in defect for defect in defects)
    assert any("[job-kind]" in defect for defect in defects) == (proc.returncode == 2)


def test_native_multi_fixture_teardown_keeps_the_exception_group_line(tmp_path):
    from test_ci_tools import _load

    root = scratch(tmp_path, {"tests/unit/test_group.py": """import pytest

@pytest.fixture
def first():
    yield
    raise ValueError("first cleanup failed")

@pytest.fixture
def second():
    yield
    raise ValueError("second cleanup failed")

def test_case(first, second): pass
"""})
    path = tmp_path / "report.json"
    proc = inner_pytest(root, "-p", "no:xdist", "tests/unit/test_group.py", f"--lane-report={path}")
    assert proc.returncode == 1
    doc = json.loads(path.read_text())
    [failure] = doc["results"]["tests/unit/test_group.py::test_case"]["failures"]
    assert "ExceptionGroup:" in failure["crash"] and failure["phase"] == "teardown"
    assert all(message in failure["longrepr"] for message in ("first cleanup failed", "second cleanup failed"))
    check = _load("evidence_problems").failure_problems
    assert check(path, doc) == []
    failure["longrepr"] = "with pytest.raises(ExceptionGroup):\n    compare()"
    assert any("[failure-text]" in defect for defect in check(path, doc))


def test_xdist_worker_crash_is_a_synthetic_report_for_the_specific_node(tmp_path):
    from test_ci_tools import _load

    root = scratch(tmp_path, {"tests/unit/test_crash.py": "import os\ndef test_crash(): os._exit(73)\n"})
    path = tmp_path / "report.json"
    node = "tests/unit/test_crash.py::test_crash"
    run = inner_pytest(root, "-n", "1", "--max-worker-restart=0", node, f"--lane-report={path}")
    assert run.returncode == 1, run.stdout + run.stderr
    doc = json.loads(path.read_text())
    [failure] = doc["results"][node]["failures"]
    assert failure["phase"] == "???"
    check = _load("evidence_problems").failure_problems
    assert check(path, doc) == []
    doc["results"]["tests/unit/test_crash.py::test_other"] = doc["results"].pop(node)
    assert any("[failure-report]" in problem for problem in check(path, doc))


def test_partial_lane_report_survives_controller_exit_after_a_failed_phase(tmp_path):
    root = scratch(tmp_path, {"tests/unit/test_broken.py": """
import os
def test_first(): raise AssertionError("retained before death")
def test_then_exit(): os._exit(73)
"""})
    report = tmp_path / "report.json"
    proc = inner_pytest(root, "-p", "no:xdist", "tests/unit/test_broken.py", f"--lane-report={report}")
    assert proc.returncode == 73, proc.stdout + proc.stderr
    doc = json.loads(report.read_text())
    assert doc["complete"] is False and doc["exitstatus"] is None
    [failure] = doc["results"]["tests/unit/test_broken.py::test_first"]["failures"]
    assert "retained before death" in failure["crash"]


def test_the_deadlines_partial_report_leaves_out_the_running_test_and_nothing_replaces_it(tmp_path):
    """The report the session deadline writes before its exit: the finished tests only, marked partial and not
    complete. The running test then failing as the deadline ends its processes writes nothing over it."""
    import time
    from types import SimpleNamespace

    done, running = "tests/unit/test_a.py::test_a1", "tests/unit/test_a.py::test_a2"
    plugin = object.__new__(lanes.LanePlugin)
    plugin.__dict__.update(
        config=SimpleNamespace(getoption=lambda name, default=None: default,
                               pluginmanager=SimpleNamespace(hasplugin=lambda name: False)),
        lane=None, shard=(1, 2), report_path=str(tmp_path / "r.json"), collected=[done, running], lanes={},
        phases={done: {"setup": "passed", "call": "passed", "teardown": "passed"}, running: {"setup": "passed"}},
        failures={}, durations={done: 2.0, running: 0.5}, cli_calls={}, started=time.perf_counter(),
        job_remaining_s=None, partial_written=False)
    plugin.write_partial_report()
    written = (tmp_path / "r.json").read_text(encoding="utf-8")
    report = json.loads(written)
    assert (report["partial"], report["complete"], report["exitstatus"]) == (True, False, 70)
    assert report["results"] == {done: {"outcome": "passed", "duration": 2.0}}
    plugin.phases[running]["call"] = "failed"
    plugin.failures[running] = [{"phase": "call", "crash": "ended by the deadline"}]
    plugin._write_report(None)  # what a failure's record does
    assert (tmp_path / "r.json").read_text(encoding="utf-8") == written


def test_the_lane_helper_loads_where_aew_is_not_installed():
    """The nightly's planning jobs (``shard_plan.py --reference``, the flake queue) import this module, the shard plan
    and the flake register with PyYAML and pytest alone; an import of ``aew`` at load time stopped every nightly from
    2026-11-23 on. Each entry point those jobs load is held to it here, since PR CI installs AEW (#550's review)."""
    helpers = Path(lanes.__file__).resolve().parent
    root = helpers.parent.parent
    blocker = ("import sys\n"
               "class _NoAew:\n"
               "    def find_spec(self, name, path=None, target=None):\n"
               "        if name == 'aew' or name.startswith('aew.'):\n"
               "            raise ModuleNotFoundError(\"No module named 'aew'\", name=name)\n"
               "sys.meta_path.insert(0, _NoAew())\n"
               f"sys.path.insert(0, {str(helpers)!r})\n"
               f"sys.path.insert(0, {str(root / 'tools' / 'ci')!r})\n"
               f"sys.path.insert(0, {str(root / 'tools')!r})\n"
               "import lanes, shard_plan, flake_register\n"
               "shard_plan._lanes_module()\n"
               "flake_register.lane_policy()\n"
               "print(len(lanes.LANES))\n")
    done = subprocess.run([sys.executable, "-c", blocker], capture_output=True, text=True, timeout=60,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == str(len(lanes.LANES))
