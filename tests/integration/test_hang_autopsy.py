"""A hang or a deadline explains itself the first time, from the kept files alone (the hang-and-flake diagnosis plan,
G3 H1-H4, its G3a acceptance).

Each test runs an inner pytest session in a scratch project (as the hang watchdog's own tests do) with the
real helpers, and judges only by what the session left under its hang directory: the autopsy, the session deadline's
markers and the sentinel's records. Every process any of them starts has no window (``CREATE_NO_WINDOW``), and every
wait is bounded and ends on an event (a file, a process's end), never on a sleep.
"""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import bounds
import lanes
import proctree
import pytest
import session_deadline
from conftest import IS_WINDOWS
from racing_read import read_text_or_none

HELPERS = Path(lanes.__file__).resolve().parent
NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if IS_WINDOWS else {}
DEADLINE_EXIT = 70
# The margin the lanes run their session deadline with. Where the controller's own exit is what a test checks, the
# sentinel acts only two of these after the deadline, so a runner slow to collect is not ended for it (a Windows run
# of 2026-10-24, under 3 s margins). A test of the sentinel acting sets its own small margin.
MARGIN = f"{bounds.DEADLINE_MARGIN_S:g}"
bounds.declare("test.sentinel_exits", 60, why="a session's sentinel exits after its session ended")
bounds.declare("test.inner_started", 120, why="the inner session's controller writes its pid")
bounds.declare("test.snapshot_has_child", 60, why="the sentinel's snapshot lists the session's child")
bounds.declare("test.abnormal_exit", 60, why="the sentinel records the controller's abnormal exit")

CONFTEST = f'''
import sys
sys.path.insert(0, {str(HELPERS)!r})
import pytest
import autopsy, harness_diagnostics, lanes, session_deadline, watchdog


def pytest_addoption(parser):
    lanes.addoption(parser)
    watchdog.addoption(parser)
    session_deadline.addoption(parser)
    harness_diagnostics.addoption(parser)


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    session_deadline.configure(config)
    lanes.configure(config)
    watchdog.configure(config)
    autopsy.configure(config)
'''


def project(tmp_path: Path, tests: str, files: dict[str, str] | None = None, conftest_extra: str = "") -> Path:
    root = tmp_path / "proj"
    (root / "tests" / "integration").mkdir(parents=True)
    (root / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    (root / "tests" / "conftest.py").write_text(CONFTEST + conftest_extra, encoding="utf-8")
    (root / "tests" / "integration" / "test_x.py").write_text(tests, encoding="utf-8")
    for name, text in (files or {}).items():
        (root / name).write_text(text, encoding="utf-8")
    return root


def env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "AEW_"))}


def inner(proj: Path, hangs: Path, *args: str, timeout: float = 240,
          extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--hang-dir", str(hangs),
                           *args, "tests"], cwd=proj, env={**env(), **(extra_env or {})}, capture_output=True,
                          text=True, timeout=timeout, **NO_WINDOW)


def start_inner(proj: Path, hangs: Path, *args: str) -> subprocess.Popen[str]:
    return subprocess.Popen([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--hang-dir", str(hangs),
                             *args, "tests"], cwd=proj, env=env(), stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, text=True, **NO_WINDOW)


def texts(directory: Path, pattern: str = "*") -> str:
    return "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in sorted(directory.rglob(pattern))
                     if p.is_file())


def autopsy_of(hangs: Path, test: str) -> Path:
    prefix = f"tests_integration_test_x.py_{test}-"
    found = [d for d in (hangs / "autopsy").iterdir() if d.is_dir() and d.name.startswith(prefix)]
    assert len(found) == 1, sorted(p.name for p in (hangs / "autopsy").iterdir())
    return found[0]


def test_xdist_collection_and_execution_have_distinct_live_worker_receipts(tmp_path):
    import worker_evidence

    hangs = tmp_path / "out"
    held = """
import bounds
from pathlib import Path

def hold(stage):
    Path(stage + "-ready").touch()
    bounds.bounded_wait("inner.worker_phase", Path(stage + "-release").exists, seconds=60)
"""
    hooks = """
def pytest_collection_modifyitems():
    hold('collect')

@pytest.hookimpl(tryfirst=True)
def pytest_runtest_protocol():
    hold('protocol')
"""
    proj = project(tmp_path, held + "\ndef test_running():\n    hold('call')\n", conftest_extra=held + hooks)
    proc = start_inner(proj, hangs, "-n", "1", "--session-deadline", "120")
    try:
        checkpoints = (("collect", "collecting"), ("protocol", "execution-started"), ("call", "execution-started"))
        for gate, phase in checkpoints:
            bounds.bounded_wait("test.inner_started", (proj / f"{gate}-ready").exists,
                                gone=lambda: proc.poll() is not None)
            [worker] = worker_evidence.phases_at_signal(hangs, session_deadline.phase_clock_ns())
            assert worker["worker"] == "worker-gw0" and worker["phase"] == phase
            (proj / f"{gate}-release").touch()
        assert proc.wait(timeout=60) == 0
    finally:
        for gate in ("collect", "protocol", "call"):
            (proj / f"{gate}-release").touch()
        proc.wait(timeout=60)


@pytest.mark.skipif(IS_WINDOWS, reason="a graceful interrupt is SIGINT to the session's process group, POSIX's")
@pytest.mark.parametrize("observed", ["at the signal", "at the collection"])
def test_a_start_up_interrupted_gracefully_is_typed_before_tests_from_its_real_bundle(tmp_path, monkeypatch, observed):
    """A real xdist session interrupted while its workers collect ends gracefully: it writes ``session-finished`` and a
    complete lane report with no results. Its record that no test started, taken at the signal from the live workers'
    receipts or at the collection from the finished session's files, is accepted as its complete death evidence from
    its published bundle (register E3; review of #579, M1)."""
    import signal

    import worker_evidence
    from evidence_files import CANCEL_COLLECTION, WARNING

    root = tmp_path / "lane"
    root.mkdir()
    module = """
import os
import bounds
from pathlib import Path

Path(f"collect-ready-{os.getpid()}").touch()
bounds.bounded_wait("inner.worker_phase", Path("never").exists, seconds=60)

def test_never_reached():
    pass
"""
    proj = project(tmp_path, module)
    proc = subprocess.Popen([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-n", "2",
                             "--max-worker-restart", "0", "--session-deadline", "120", "--hang-dir", str(root),
                             f"--lane-report={root / 'report.json'}", "--running-tests-dir", str(root), "tests"],
                            cwd=proj, env=env(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            start_new_session=True)
    try:
        bounds.bounded_wait("test.inner_started", lambda: len(list(proj.glob("collect-ready-*"))) == 2,
                            gone=lambda: proc.poll() is not None)
        rows = worker_evidence.phases_at_signal(root, session_deadline.phase_clock_ns())
        assert sorted(row["phase"] for row in rows) == ["collecting", "collecting"], rows
        os.killpg(proc.pid, signal.SIGINT)
        if observed == "at the signal":
            assert worker_evidence.before_tests(root, time.time(), rows, observer=WARNING)
        assert proc.wait(timeout=60) != 0
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait(timeout=60)
    [session] = (root / "autopsy").glob("session-*")
    assert (session / "session-finished.txt").is_file()
    report = (root / "report.json").read_text(encoding="utf-8")
    assert '"complete": true' in report and '"results": {}' in report
    if observed == "at the collection":
        # The workers are gone, so their live phases are indeterminate: the finished session's files decide.
        late = worker_evidence.phases_at_signal(root, session_deadline.phase_clock_ns())
        assert worker_evidence.before_tests(root, time.time(), late, observer=CANCEL_COLLECTION)

    tools = Path(lanes.__file__).resolve().parents[2] / "tools" / "ci"
    monkeypatch.syspath_prepend(str(tools))
    import check_evidence_run
    import stage_evidence

    name = "integration 1/1 (ubuntu-latest)"
    (root / "runner-resources-job.txt").write_text(f'{{"job_label": "{name}"}}\n', encoding="utf-8")
    monkeypatch.setattr(stage_evidence, "scan", lambda *args: {})
    published = tmp_path / "published"
    published.mkdir()
    stage_evidence.stage(root, published / "evidence-real-attempt-1")
    stage_evidence.stage(root, published / "lane-report-evidence-real-attempt-1", reports_only=True)
    reason = {"kind": "superseded", "run": 1, "head_sha": "0" * 40, "event": "pull_request"}
    job = {"id": 1, "name": name, "conclusion": "cancelled", "steps": [], "cancel_reason": reason}
    rows = []
    assert check_evidence_run.check_jobs(published, [job], score_rows=rows) == []
    assert rows[0]["kind"] == "superseded (by run 1) before tests" and rows[0]["A2"] == "yes"


@pytest.mark.parametrize("cancelled", [
    pytest.param("interrupted while collecting", marks=pytest.mark.skipif(
        IS_WINDOWS, reason="a graceful interrupt is SIGINT to the session's process group, POSIX's")),
    "killed while collecting", "killed in a test"])
def test_a_real_serial_session_is_typed_before_tests_only_until_its_first_test(tmp_path, monkeypatch, cancelled):
    """A real serial session's controller runs its tests itself and keeps a worker's lifecycle receipt. Cancelled while
    it collects, whether it then ends gracefully or is killed outright, its lane is typed ``before tests`` from the
    record taken off its live receipt and its published bundle. Cancelled inside a test, its receipt stands at
    execution, nothing is recorded, and the lane still owes its worker observation (register E3: PR #608's serial
    lane, job 139788422783, killed 2.4 s into its pytest step). The killed cases run on every platform: on Windows
    the receipt's live writer is found by who holds the file, and a hosted cancel there ends the lane outright."""
    import signal

    import worker_evidence
    from evidence_files import BEFORE_TESTS, CONTROLLER, WARNING

    root = tmp_path / "lane"
    root.mkdir()
    hold = """
Path(f"ready-{os.getpid()}").touch()
bounds.bounded_wait("inner.worker_phase", Path("never").exists, seconds=60)
"""
    in_test = cancelled == "killed in a test"
    module = f"""
import os
import bounds
from pathlib import Path
{"" if in_test else hold}
def test_held():
    {hold.strip().replace(chr(10), chr(10) + "    ") if in_test else "pass"}
"""
    proj = project(tmp_path, module)
    proc = subprocess.Popen([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "no:xdist",
                             "--session-deadline", "120", "--hang-dir", str(root),
                             f"--lane-report={root / 'report.json'}", "--running-tests-dir", str(root), "tests"],
                            cwd=proj, env=env(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            **(NO_WINDOW if IS_WINDOWS else {"start_new_session": True}))
    try:
        bounds.bounded_wait("test.inner_started", lambda: any(proj.glob("ready-*")),
                            gone=lambda: proc.poll() is not None)
        session = session_dir(root)
        # The controller by its own registration, not by the launched pid: a launcher may stand between them.
        controller = alive_identity(session / "controller-pid.txt")
        rows = worker_evidence.phases_at_signal(root, session_deadline.phase_clock_ns())
        assert [(row["worker"], row["pid"], row["start"], row["phase"]) for row in rows] == [
            (CONTROLLER, *controller, "execution-started" if in_test else "collecting")], rows
        assert not (session / "worker-count.txt").exists()
        assert worker_evidence.before_tests(root, time.time(), rows, observer=WARNING) is not in_test
        if cancelled.startswith("interrupted"):
            os.killpg(proc.pid, signal.SIGINT)
        else:
            assert proctree.end(controller)  # abrupt, as a hosted cancel ends a lane: no hook runs
        assert proc.wait(timeout=60) != 0 or not cancelled.startswith("interrupted")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=60)
    if cancelled.startswith("interrupted"):
        assert (session / "session-finished.txt").is_file()
    else:
        # The sentinel sees the controller gone and records it before it exits; nothing then holds the folder.
        bounds.bounded_wait("test.abnormal_exit", (session / "abnormal-exit.txt").is_file)
        sentinel_ends(session)
        assert not (session / "session-finished.txt").exists()
    assert (root / BEFORE_TESTS).is_file() is not in_test

    tools = Path(lanes.__file__).resolve().parents[2] / "tools" / "ci"
    monkeypatch.syspath_prepend(str(tools))
    import check_evidence_run
    import stage_evidence

    name = f"serial 1/1 ({'windows' if IS_WINDOWS else 'ubuntu'}-latest)"
    (root / "runner-resources-job.txt").write_text(f'{{"job_label": "{name}"}}\n', encoding="utf-8")
    monkeypatch.setattr(stage_evidence, "scan", lambda *args: {})
    published = tmp_path / "published"
    published.mkdir()
    stage_evidence.stage(root, published / "evidence-real-attempt-1")
    stage_evidence.stage(root, published / "lane-report-evidence-real-attempt-1", reports_only=True)
    reason = {"kind": "superseded", "run": 1, "head_sha": "0" * 40, "event": "pull_request"}
    job = {"id": 1, "name": name, "conclusion": "cancelled", "steps": [], "cancel_reason": reason}
    scored = []
    defects = check_evidence_run.check_jobs(published, [job], score_rows=scored)
    if in_test:
        # Its watchdog header and running name are in the bundle; with no observation of it, the defect stays.
        assert scored[0]["kind"] == "superseded (by run 1)" and scored[0]["A2"] == "no"
        assert any("[death-record] cancel: no pre-cleanup worker observation" in d for d in defects), defects
        assert not any("[running]" in d for d in defects), defects
    else:
        assert defects == []
        assert scored[0]["kind"] == "superseded (by run 1) before tests" and scored[0]["A2"] == "yes"


def test_an_unwritable_phase_receipt_preserves_a_real_xdist_test_failure(tmp_path):
    output = tmp_path / "out"
    # An existing directory at the receipt path prevents creation on either OS.
    hook = """
def pytest_sessionstart(session):
    if hasattr(session.config, "workerinput"):
        plugin = session.config.pluginmanager.get_plugin(session_deadline.PLUGIN_NAME)
        plugin.lifecycle.mkdir()
"""
    proj = project(tmp_path, "from pathlib import Path\ndef test_fails():\n    Path('ran').touch()\n    assert False\n",
                   conftest_extra=hook)
    result = inner(proj, output, "-n", "1", "--session-deadline", "120")
    assert result.returncode == 1 and (proj / "ran").exists(), result.stdout + result.stderr


def test_an_unmarked_failure_keeps_hidden_harness_stdout_in_a_visible_bundle(tmp_path):
    planted = """
import subprocess
import sys

def test_fails(tmp_path):
    harness = tmp_path / ".aew/local/harness/runs/R-INV-0001-1/harness"
    harness.mkdir(parents=True)
    with (harness / "shell-2.stdout").open("w") as output:
        subprocess.run([sys.executable, "-c", "print('planted shell diagnostic')"], stdout=output, check=True)
    (harness.parent / "supervisor.log").write_text("x" * 70000 + "\\nplanted supervisor diagnostic\\n")
    (harness.parent / "run.json").write_text('{"status": "lost"}')
    (harness.parent / "events.jsonl").write_text('{"event": "exit"}')
    secret = "ghp_" + "0123456789abcdefghijklmnopqrstuvwxyz"
    with (harness / "provider.stderr").open("w") as output:
        subprocess.run([sys.executable, "-c", "import sys; print(sys.argv[1], file=sys.stderr)", secret],
                       stderr=output, check=True)
    (harness / "private.db").write_bytes(b"private database contents")
    assert False, "planted assertion failure"
"""
    hangs = tmp_path / "hangs"
    proc = inner(project(tmp_path, planted), hangs, "-p", "no:xdist")
    assert proc.returncode == 1, proc.stdout + proc.stderr
    bundle = autopsy_of(hangs, "test_fails")
    [output] = list((bundle / "harness").rglob("shell-2.stdout.txt"))
    assert "planted shell diagnostic" in output.read_text(encoding="utf-8")
    [supervisor] = list((bundle / "harness").rglob("supervisor.log.txt"))
    assert "planted supervisor diagnostic" in supervisor.read_text(encoding="utf-8")
    assert list((bundle / "harness").rglob("run.json.txt"))
    assert list((bundle / "harness").rglob("events.jsonl.txt"))
    assert "planted assertion failure" in texts(bundle, "failure.*.txt")
    [provider] = list(bundle.rglob("provider.stderr.txt"))
    assert provider.read_text(encoding="utf-8").strip() == "<redacted>"
    assert ("ghp_" + "0123456789abcdefghijklmnopqrstuvwxyz") not in texts(bundle, "*.txt")
    assert not list(bundle.rglob("*.db*"))


@pytest.mark.parametrize("phase", ["setup", "teardown"])
def test_a_fixture_failure_keeps_the_tests_own_temp_tree(tmp_path, phase):
    planted = f"""
import pytest

@pytest.fixture
def broken(tmp_path):
    if {phase!r} == "teardown":
        yield
    (tmp_path / "fixture.log").write_text("planted {phase} diagnostic")
    raise RuntimeError("planted {phase} failure")

def test_fails(broken):
    pass
"""
    hangs = tmp_path / "hangs"
    proc = inner(project(tmp_path, planted), hangs, "-p", "no:xdist")
    assert proc.returncode == 1, proc.stdout + proc.stderr
    bundle = autopsy_of(hangs, "test_fails")
    assert f"failed in {phase}" in texts(bundle, "reason.txt")
    assert f"planted {phase} failure" in texts(bundle, "failure.*.txt")
    assert f"planted {phase} diagnostic" in texts(bundle, "fixture.log.txt")


def session_dir(hangs: Path) -> Path:
    found = sorted((hangs / "autopsy").glob("session-*"))
    assert len(found) == 1, found
    return found[0]


def sentinel_ends(session: Path) -> None:
    """The sentinel has gone (by its pid and start time), so nothing holds the scratch directory open. It is found by
    its command line, which names the session's folder, and never by reading the folder: until it has gone it may be
    looking up who holds each of the session's files (``proctree.holders``), and on Windows the Restart Manager's
    lookup makes a read of that file fail with a sharing violation (`main`, 2026-11-10: ``PermissionError`` reading
    ``session-started.txt`` just after ``abnormal-exit``).

    Its limit: a sentinel the table lists with no command line is not waited on. The table reads a command line from
    ``/proc/<pid>/cmdline`` or the process's own handle, and the sentinel is this user's unprotected child started at
    configure, before the inner session returned, so it is either listed with its command line or already gone. Its pid
    is not used instead: only the controller knew it, and the controller has exited, leaving it only in the folder."""
    for ident in [p.identity for p in proctree.table() if "sentinel" in p.cmdline and session.name in p.cmdline]:
        bounds.bounded_wait("test.sentinel_exits", lambda ident=ident: not proctree.same(ident))


def unrelated() -> subprocess.Popen[bytes]:
    """A process started outside the inner session: nothing the session does may end it."""
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"], **NO_WINDOW)


# ---------------------------------------------------------------------------------------------- a hung test (H1)

CHILD = '''import os, threading


def listen():
    raise RuntimeError("the listener died: synthetic, before its first message")


def block_on_pipe():
    r, w = os.pipe()
    print("child ready", flush=True)
    os.read(r, 1)  # a C-level call nobody will answer


threading.Thread(target=listen, name="listener").start()
block_on_pipe()
'''

HUNG = '''import sys, threading
from pathlib import Path

import autopsy, bounds, childdiag, pytest


@pytest.mark.autopsy
def test_waits_for_an_event_that_never_comes(tmp_path):
    where = autopsy.child_dir()
    child = childdiag.spawn([sys.executable, str(Path(__file__).parent.parent.parent / "child_helper.py")], where,
                            interval=1)
    try:
        # by event: the child has dumped its stacks once, blocked, and its listener's death is on record
        bounds.bounded_wait("inner.child_dumped", lambda: any(
            "block_on_pipe" in p.read_text(encoding="utf-8", errors="replace") for p in where.glob("stacks-*.txt"))
            and any(where.glob("events-*.jsonl")), seconds=60, gone=lambda: child.poll() is not None)
        assert child.poll() is None, f"the child ended with {child.returncode} before it blocked"
        never = threading.Event()
        assert never.wait(12), "the event never came"
    finally:
        child.kill()
        child.wait(30)
'''


@pytest.mark.serial  # real processes against a 4 s test timeout and a 1 s dump: alone on its runner
def test_a_hung_test_names_its_blocked_frame_the_childs_blocked_frame_and_the_dead_thread(tmp_path):
    """The deliberately hung test: the test process waits on an event that never comes, a child Python helper is
    blocked in a C call (``os.read`` on a pipe), and a child thread died of an uncaught exception. The autopsy names all
    three from its files alone."""
    hangs = tmp_path / "hangs"
    proc = inner(project(tmp_path, HUNG, {"child_helper.py": CHILD}), hangs, "--test-timeout", "4", "-p", "no:xdist")
    out = proc.stdout + proc.stderr
    assert proc.returncode == 1, out
    assert "aew autopsy" in out, out  # the failure names its autopsy directory
    kept = autopsy_of(hangs, "test_waits_for_an_event_that_never_comes")
    stacks = texts(kept, "stacks.*")
    assert "test_waits_for_an_event_that_never_comes" in stacks and "never.wait(12)" in stacks, stacks
    child_stacks = texts(kept / "children", "stacks-*")
    assert "block_on_pipe" in child_stacks, child_stacks  # faulthandler's C thread dumped it during the block
    events = texts(kept / "children", "events-*")
    assert "thread_exception" in events and '"listener"' in events, events
    assert "the listener died: synthetic" in events and "in listen" in events, events
    assert "child ready" in texts(kept / "children", "out-*")  # its output was kept
    assert not list(hangs.rglob("*.json"))  # nothing an assurance tool would read as a lane report


# ---------------------------------------------------------------------------------------------- the file holder

HOLDER = '''import os, subprocess, sys

import bounds, flight_recorder, pytest

NO_WINDOW = {"creationflags": 0x08000000} if sys.platform == "win32" else {}


@pytest.fixture
def holder(tmp_path):
    """Another process holding the state file open, until after the failure is reported (teardown)."""
    target, ready = tmp_path / "state.txt", tmp_path / "ready"
    target.write_text("old", encoding="utf-8")
    code = (f"import pathlib, time; f = open({str(target)!r}, 'a'); pathlib.Path({str(ready)!r}).write_text('1'); "
            "time.sleep(120)")
    proc = subprocess.Popen([sys.executable, "-c", code], **NO_WINDOW)
    bounds.bounded_wait("inner.holder_ready", ready.exists, seconds=60, gone=lambda: proc.poll() is not None)
    yield target
    proc.kill()
    proc.wait(30)


@pytest.mark.autopsy
def test_cannot_replace_a_file_another_process_holds(tmp_path, holder):
    new = tmp_path / "state.tmp"
    new.write_text("new", encoding="utf-8")
    try:
        os.replace(new, holder)
        # POSIX lets a replace through an open file: the failure is simulated there, the holder lookup is real
        flight_recorder.io("replace", holder, PermissionError(13, "simulated: POSIX replaced an open file"))
    except PermissionError as exc:
        flight_recorder.io("replace", holder, exc)
    pytest.fail("the state file could not be replaced")
'''


def test_a_file_another_process_holds_is_named_with_its_holder(tmp_path):
    hangs = tmp_path / "hangs"
    root = project(tmp_path, HOLDER)
    proc = inner(root, hangs, "-p", "no:xdist")
    assert proc.returncode == 1, proc.stdout + proc.stderr
    kept = autopsy_of(hangs, "test_cannot_replace_a_file_another_process_holds")
    holders = texts(kept, "file-holders.*")
    assert "state.txt" in holders and "held by pid" in holders, holders
    pids = {int(p) for p in re.findall(r"held by pid (\d+)", holders)}
    tree = texts(kept, "processes.*")
    assert any(re.search(rf"^\s*{pid}\s", tree, re.M) for pid in pids), (holders, tree)  # a process of the test's


# ---------------------------------------------------------------------------------------------- the session deadline

OUTLIVES = '''import os, threading
from pathlib import Path

import pytest


@pytest.mark.autopsy
def test_outlives_the_session():
    if os.environ.get("G3_TEST_DEADLINE_GATE"):  # running now, so the deadline may act (DEADLINE_GATE_ENV)
        Path(os.environ["G3_TEST_DEADLINE_GATE"]).write_text("running", encoding="utf-8")
    threading.Event().wait(120)
'''


def test_a_test_that_outlives_the_session_deadline_leaves_its_autopsy_and_the_controller_exits_by_itself(tmp_path,
                                                                                                         monkeypatch):
    hangs = tmp_path / "hangs"
    # The deadline acts once the test is running (the gate): it counts from configure, and on a loaded Windows runner
    # the 5 s once passed before the test began, which left no test autopsy to judge (#443, 2026-11-11)
    report = hangs / "reference-Windows-1.json"  # beside the evidence, as the nightly's shards write it
    finishes_first = "def test_finishes_first():\n    pass\n\n\n" + OUTLIVES
    proc = inner(project(tmp_path, finishes_first), hangs, "--session-deadline", "5", "--session-deadline-margin",
                 MARGIN, "-p", "no:xdist", f"--lane-report={report}",
                 extra_env={session_deadline.DEADLINE_GATE_ENV: str(tmp_path / "running")})
    assert proc.returncode == DEADLINE_EXIT, proc.stdout + proc.stderr
    # the lane report of the tests that finished, marked partial: the running test's time is not a duration
    written = json.loads(report.read_text(encoding="utf-8"))
    assert (written["partial"], written["complete"], written["exitstatus"]) == (True, False, DEADLINE_EXIT)
    assert list(written["results"]) == ["tests/integration/test_x.py::test_finishes_first"], written["results"]
    assert len(written["collected"]) == 2
    session = session_dir(hangs)
    sentinel_ends(session)
    names = {p.name for p in session.iterdir()}
    assert {"session-started.txt", "session-deadline.txt", "session-finished.txt"} <= names, names
    assert not any(n.startswith("sentinel-processes") for n in names), names  # the controller was not ended
    assert "abnormal-exit.txt" not in names
    kept = autopsy_of(hangs, "test_outlives_the_session")
    assert "the session deadline (5s) passed" in texts(kept, "reason*")
    assert "test_outlives_the_session" in texts(kept, "stacks.*")
    # pytest prints no summary after the deadline's exit: the session says why itself (review of #217)
    said = proc.stdout + proc.stderr
    assert "aew session deadline: the session reached its --session-deadline (5s)" in said, said
    assert "before pytest could print its summary" in said, said
    # the lane action's report staging carries it, and the durations history loads it
    monkeypatch.syspath_prepend(str(Path(lanes.__file__).resolve().parents[2] / "tools" / "ci"))
    import stage_evidence
    import update_durations

    monkeypatch.setattr(stage_evidence, "scan", lambda *args: {})
    (tmp_path / "published").mkdir()
    stage_evidence.stage(hangs, tmp_path / "published" / "nightly-reference-Windows-1", reports_only=True)
    assert update_durations.load_reports([tmp_path / "published"]) == [written]


def test_the_ci_jobs_deadline_caps_the_session_and_the_exit_names_it(tmp_path):
    """Review of #217 (the `core` job's serial step ended with exit 70 and no summary): ``AEW_JOB_DEADLINE``, the job's
    own deadline, caps a session whose ``--session-deadline`` is later, and the exit names that cause on stderr."""
    import time

    hangs = tmp_path / "hangs"
    proc = inner(project(tmp_path, OUTLIVES), hangs, "--session-deadline", "600", "--session-deadline-margin", MARGIN,
                 "-p", "no:xdist", extra_env={"AEW_JOB_DEADLINE": str(int(time.time()) + 6)})
    assert proc.returncode == DEADLINE_EXIT, proc.stdout + proc.stderr
    assert "the session reached the CI job's deadline (AEW_JOB_DEADLINE" in proc.stdout + proc.stderr, proc.stdout
    session = session_dir(hangs)
    sentinel_ends(session)
    assert "capped by the CI job's deadline" in texts(session, "session-started*")


PARTIAL_REPORT_FAILS = '''

def _refuse(self):
    raise OSError("the report's disk is full")


lanes.LanePlugin.write_partial_report = _refuse
'''


def test_a_partial_report_that_fails_leaves_the_marker_the_ending_and_the_exit(tmp_path):
    """The deadline's partial lane report is best effort: when it raises, the controller says so in its
    ``session-deadline`` marker, still ends the session's other members and still exits with ``DEADLINE_EXIT``."""
    hangs = tmp_path / "hangs"
    proc = inner(project(tmp_path, OUTLIVES, conftest_extra=PARTIAL_REPORT_FAILS), hangs, "--session-deadline", "5",
                 "--session-deadline-margin", MARGIN, "-p", "no:xdist", f"--lane-report={hangs / 'report.json'}",
                 extra_env={session_deadline.DEADLINE_GATE_ENV: str(tmp_path / "running")})
    assert proc.returncode == DEADLINE_EXIT, proc.stdout + proc.stderr
    session = session_dir(hangs)
    sentinel_ends(session)
    assert "the partial lane report failed: OSError: the report's disk is full" in texts(session, "session-deadline*")
    assert "members:" in texts(session, "controller-ended*")  # the ending still ran
    assert not (hangs / "report.json").exists()


SESSION_SET = '''import os, subprocess, sys, threading
from pathlib import Path

import bounds

OUT = Path(os.environ["G3_OUT"])
NO_WINDOW = {"creationflags": 0x08000000} if sys.platform == "win32" else {}
SLEEP = [sys.executable, "-c", "import time; time.sleep(300)"]
DETACH = ("import os, sys, pathlib; from aew.harness.procs import spawn_detached; "
          "p = spawn_detached(sys.argv[2:], env=dict(os.environ)); pathlib.Path(sys.argv[1]).write_text(str(p.pid))")


def test_records_its_worker():
    (OUT / f"worker-{os.getpid()}").write_text("1", encoding="utf-8")


def test_spawns_a_detached_supervisor_and_hangs():
    (OUT / f"worker-{os.getpid()}").write_text("1", encoding="utf-8")
    # the supervisor's own launcher exits at once: only containment (the job, the subreaper) still holds it
    subprocess.run([sys.executable, "-c", DETACH, str(OUT / "supervisor.pid"), *SLEEP], check=True, timeout=60,
                   **NO_WINDOW)
    child = subprocess.Popen(SLEEP, **NO_WINDOW)
    (OUT / "child.pid").write_text(str(child.pid), encoding="utf-8")
    threading.Event().wait(120)
'''


def alive_identity(path: Path) -> tuple[int, int]:
    ident = proctree.identity(int(path.read_text(encoding="utf-8")))
    assert ident is not None, f"{path.name}: already gone"
    return ident


@pytest.mark.parametrize("mode", [("-p", "no:xdist"), ("-n", "2", "--max-worker-restart", "0")],
                         ids=["one_process", "xdist"])
def test_the_deadline_ends_only_the_sessions_own_processes(tmp_path, monkeypatch, mode):
    """A session with a detached supervisor (``spawn_detached``, whose launcher already exited) and an unrelated
    process started outside it hits its deadline: the supervisor is listed and ended, the unrelated process lives.
    Under xdist, every worker was in the session's set from its start (Windows: the job's list)."""
    hangs, out = tmp_path / "hangs", tmp_path / "out"
    out.mkdir()
    monkeypatch.setenv("G3_OUT", str(out))
    other = unrelated()
    try:
        other_id = proctree.identity(other.pid)
        assert other_id is not None
        # The deadline counts from the session's start, so it leaves room for xdist's workers to start cold; the
        # margin leaves the controller time to finish after its workers exit, before the sentinel would act (an
        # earlier 3 s margin let a slow controller be ended by the sentinel, which is that path working, not this).
        deadline = "20" if "-n" in mode else "8"
        proc = inner(project(tmp_path, SESSION_SET), hangs, "--session-deadline", deadline,
                     "--session-deadline-margin", MARGIN, *mode)
        session = session_dir(hangs)
        sentinel_ends(session)  # before the message reads the session's files
        why = f"{proc.stdout}{proc.stderr}\n--- kept files:\n{texts(session)}"
        assert proc.returncode == DEADLINE_EXIT, why
        assert (out / "supervisor.pid").exists(), why
        supervisor = int((out / "supervisor.pid").read_text(encoding="utf-8"))
        listed = texts(session, "controller-processes*")
        assert re.search(rf"^\s*{supervisor}\s", listed, re.M), why  # the detached supervisor was in the set
        assert proctree.identity(supervisor) is None, why  # and was ended
        assert proctree.identity(int((out / "child.pid").read_text(encoding="utf-8"))) is None, why
        assert proctree.same(other_id)  # the unrelated process survives
        assert "session-finished.txt" in {p.name for p in session.iterdir()}, why
        if "-n" in mode:
            workers = texts(session, "workers*")
            assert workers.count(" in the session") == 2 and "NOT in" not in workers, why
    finally:
        other.kill()
        other.wait(30)


CRASH = '''import os


def test_a_worker_dies():
    os._exit(3)


def test_later():
    pass
'''


def test_a_worker_crash_ends_the_run_and_leaves_the_crashed_tests_autopsy(tmp_path):
    hangs = tmp_path / "hangs"
    proc = inner(project(tmp_path, CRASH), hangs, "-n", "1", "--max-worker-restart", "0", "--session-deadline", "120")
    out = proc.stdout + proc.stderr
    assert proc.returncode != 0, out
    assert "crashed while running 'tests/integration/test_x.py::test_a_worker_dies'" in out, out
    assert "1 failed" in out and "passed" not in out, out  # no replacement worker ran test_later: the run ended
    kept = autopsy_of(hangs, "test_a_worker_dies")
    assert "its xdist worker crashed" in texts(kept, "reason*")
    assert "went down" in texts(hangs / "autopsy", "worker-*-down*")
    sentinel_ends(session_dir(hangs))


ABNORMAL = '''import os, subprocess, sys, threading
from pathlib import Path

OUT = Path(os.environ["G3_OUT"])
NO_WINDOW = {"creationflags": 0x08000000} if sys.platform == "win32" else {}


def test_waits_while_its_controller_is_killed():
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"], **NO_WINDOW)
    (OUT / "child.pid").write_text(str(child.pid), encoding="utf-8")
    (OUT / "controller.pid.part").write_text(str(os.getpid()), encoding="utf-8")
    os.replace(OUT / "controller.pid.part", OUT / "controller.pid")  # last, and whole: the outer test waits on it
    threading.Event().wait(200)
'''


def test_a_controller_killed_abruptly_leaves_no_session_process_alive(tmp_path, monkeypatch):
    """Q1: the controller dies before the deadline without ``session-finished`` (killed from outside). The sentinel
    writes ``abnormal-exit`` and ends the set; an unrelated process still survives."""
    hangs, out = tmp_path / "hangs", tmp_path / "out"
    out.mkdir()
    monkeypatch.setenv("G3_OUT", str(out))
    other = unrelated()
    session = start_inner(project(tmp_path, ABNORMAL), hangs, "--session-deadline", "150", "-p", "no:xdist")
    try:
        other_id = proctree.identity(other.pid)
        assert other_id is not None
        # controller.pid is the inner test's last file, so both are there (a CI run of 2026-10-24 waited for
        # child.pid alone and read controller.pid before it was written)
        bounds.bounded_wait("test.inner_started", lambda: (out / "controller.pid").exists(),
                            gone=lambda: session.poll() is not None)
        child = alive_identity(out / "child.pid")
        controller = alive_identity(out / "controller.pid")
        sdir = session_dir(hangs)
        if not IS_WINDOWS:  # by event: the sentinel's snapshot (its view of the set on Linux) includes the child
            snapshot = sdir / "sentinel-snapshot.txt"
            bounds.bounded_wait("test.snapshot_has_child", lambda: re.search(
                rf"^\s*{child[0]}\s", read_text_or_none(snapshot) or "", re.M))
        assert proctree.end(controller)  # abrupt: no hook runs
        bounds.bounded_wait("test.abnormal_exit", lambda: (sdir / "abnormal-exit.txt").exists())
        sentinel_ends(sdir)
        assert not proctree.same(child)  # the session's process was ended
        assert proctree.same(other_id)  # the unrelated one was not
        assert "session-finished.txt" not in {p.name for p in sdir.iterdir()}
        assert any(p.name.startswith("sentinel-processes-abnormal-exit") for p in sdir.iterdir())
    finally:
        session.kill()
        session.wait(60)
        other.kill()
        other.wait(30)


def test_without_a_session_deadline_nothing_is_created(tmp_path):
    hangs = tmp_path / "hangs"
    proc = inner(project(tmp_path, "def test_ok():\n    pass\n"), hangs, "-p", "no:xdist")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert not list(hangs.glob("autopsy/session-*"))
    assert "aew session deadline" not in proc.stdout


HELD_OPEN = '''import threading
from pathlib import Path

RELEASED = Path(__file__).with_name("released")
MEASURED = Path(__file__).with_name("measured")


def measured():
    try:
        import coverage
    except ImportError:
        return False
    return coverage.Coverage.current() is not None


def hold():
    threading.Event().wait(40)
    RELEASED.write_text("1")  # only a worker that was not killed gets here


def test_leaves_a_thread_that_holds_its_worker_open():
    MEASURED.write_text(str(measured()))  # the worker's own view: was coverage started in it at all?
    # Non-daemon, so the worker cannot exit when its session ends: past xdist's 10 s exit wait, teardown kills it.
    threading.Thread(target=hold, name="holder").start()
'''

SAVE_WORKER_COVERAGE = '''
from worker_coverage import pytest_sessionfinish  # the suite's own hook, as tests/conftest.py imports it
'''

# Another session-finish implementation that raises, in the worker only: pluggy then skips the plain implementations
# after it, which a save among them would be (review of #232, F2).
RAISES_AT_FINISH = '''
def pytest_sessionfinish(session):
    if getattr(session.config, "workerinput", None) is not None:
        raise RuntimeError("synthetic: a session-finish hook failed")
'''


@pytest.mark.parametrize("finish", ["clean", "a_hook_raises"])
def test_a_worker_killed_at_teardown_keeps_its_coverage_and_names_what_held_it(tmp_path, finish):
    """The 2026-10-22 gate drop: a worker that has not exited 10 s after teardown starts is killed, and its coverage
    (saved at exit) was lost. Saved at the end of its session (``worker_coverage``), it is kept, even when another
    session-finish hook raises; and the worker's exit note names the non-daemon thread that held it open."""
    files = {".coveragerc": "[run]\nparallel = true\npatch = subprocess\n"}
    if finish == "a_hook_raises":
        files["tests/integration/conftest.py"] = RAISES_AT_FINISH
    proj = project(tmp_path, HELD_OPEN, files=files, conftest_extra=SAVE_WORKER_COVERAGE)
    hangs, data = tmp_path / "hangs", tmp_path / "cov"
    data.mkdir()
    clean = {k: v for k, v in env().items() if not k.startswith("COVERAGE_")}  # this session's own coverage, if any
    proc = subprocess.run([sys.executable, "-m", "coverage", "run", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                           "--hang-dir", str(hangs), "-n", "1", "--max-worker-restart", "0", "--session-deadline",
                           "120", "tests"], cwd=proj, env={**clean, "COVERAGE_FILE": str(data / ".coverage")},
                          capture_output=True, text=True, timeout=240, **NO_WINDOW)
    why = proc.stdout + proc.stderr
    assert "1 passed" in proc.stdout, why
    assert not (proj / "tests" / "integration" / "released").exists(), "the worker was not killed: nothing was tested"
    # Coverage starts in a subprocess only from the .pth file it installs into site-packages (`patch = subprocess`). A
    # coverage reached only through PYTHONPATH (as `pip install --target` leaves it) never starts in the worker, which
    # then has nothing to save: name that, not a lost save (a local run of 2026-11-24 read as a flaky loss).
    assert (proj / "tests" / "integration" / "measured").read_text(encoding="utf-8") == "True", (
        "the worker was never measured, so nothing was tested: coverage must be installed into site-packages "
        "(as `pip install -e .[coverage]` does), not reached through PYTHONPATH")
    session = session_dir(hangs)
    pid = (session / "worker-gw0-pid.txt").read_text(encoding="utf-8").strip()
    assert "holder" in (session / "worker-gw0-exit.txt").read_text(encoding="utf-8"), why
    assert [p.name for p in data.iterdir() if f".pid{pid}." in p.name], sorted(p.name for p in data.iterdir())
    sentinel_ends(session)


ORPHAN = '''import os, subprocess, sys, time
from pathlib import Path

NO_WINDOW = {"creationflags": 0x08000000} if sys.platform == "win32" else {}
OUT = Path(os.environ["G3_OUT"])
# The orphan waits for its exit file (bounded); its launcher ends at once, so it is adopted before anyone sees it.
ORPHAN = ("import pathlib, sys, time; p = pathlib.Path(sys.argv[1]); d = time.monotonic() + 60\\n"
          "while not p.exists() and time.monotonic() < d:\\n    time.sleep(0.02)\\n")
LAUNCH = ("import subprocess, sys; d = subprocess.DEVNULL; p = subprocess.Popen([sys.executable, '-c', sys.argv[1], "
          "sys.argv[2]], start_new_session=True, stdin=d, stdout=d, stderr=d); print(p.pid, flush=True)")
ALIVE = "import sys; from aew.harness.procs import pid_alive; print(pid_alive(int(sys.argv[1])))"


def alive_elsewhere(pid):
    """As another process (an `aew` command, a worker) sees it: never this one, which would reap its own zombie."""
    out = subprocess.run([sys.executable, "-c", ALIVE, str(pid)], capture_output=True, text=True, check=True,
                         timeout=60, **NO_WINDOW)
    return out.stdout.strip() == "True"


def test_an_orphan_adopted_at_once_that_exits_is_seen_gone():
    exit_file = OUT / "orphan-exit"
    pid = int(subprocess.run([sys.executable, "-c", LAUNCH, ORPHAN, str(exit_file)], capture_output=True, text=True,
                             check=True, timeout=60, **NO_WINDOW).stdout)  # the launcher has ended: adopted already
    gate = os.environ.get("G3_TEST_REAP_GATE")
    if gate:
        Path(gate).write_text("1", encoding="utf-8")  # only now does the reaper look: it never saw another parent
    exit_file.write_text("1", encoding="utf-8")  # by event: the orphan ends now
    deadline = time.monotonic() + 30
    while alive_elsewhere(pid) and time.monotonic() < deadline:
        time.sleep(0.2)  # bounded: the deadline above
    assert not alive_elsewhere(pid)
'''


@pytest.mark.parametrize("mode", [("-p", "no:xdist"), ("-n", "1")], ids=["one_process", "xdist"])
def test_an_orphan_adopted_at_once_and_ended_is_seen_gone_by_every_process(tmp_path, monkeypatch, mode):
    """Linux: the controller is a subreaper, so a detached process whose launcher already ended is re-parented to it.
    When that orphan exits, the controller must reap it, or it stays a zombie that ``procs.pid_alive`` in any other
    process (a worker, an ``aew`` command) reports as alive. Liveness is judged from a separate process.

    The case CI met (review of #217: a launcher that crashed at once): the orphan is adopted before the reaper ever
    sees it, which the test makes certain by events (the reaper's start waits for a gate the test opens after the
    launcher ended). The earlier rule, which reaped only a zombie it had seen with another parent, fails this test;
    the controller now knows every child it created (``OwnChildren``) and reaps any other. The same test holds on
    Windows, where nothing is re-parented."""
    hangs, out = tmp_path / "hangs", tmp_path / "out"
    out.mkdir()
    monkeypatch.setenv("G3_OUT", str(out))
    monkeypatch.setenv("G3_TEST_REAP_GATE", str(out / "reap-gate"))
    proc = inner(project(tmp_path, ORPHAN), hangs, "--session-deadline", "120", *mode)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    sentinel_ends(session_dir(hangs))


OWN_CHILD = '''

import os, subprocess, sys


def pytest_sessionstart(session):
    if not hasattr(session.config, "workerinput"):  # the controller's own child, which it waits for later
        session.config.g3_child = subprocess.Popen([sys.executable, "-c", "raise SystemExit(3)"])


def pytest_sessionfinish(session):
    if not hasattr(session.config, "workerinput"):
        rc = session.config.g3_child.wait(timeout=60)
        with open(os.path.join(os.environ["G3_OUT"], "rc"), "w", encoding="utf-8") as fh:
            fh.write(str(rc))
'''


@pytest.mark.parametrize("mode", [("-p", "no:xdist"), ("-n", "1")], ids=["one_process", "xdist"])
def test_the_reaper_never_takes_the_status_of_a_child_the_controller_started(tmp_path, monkeypatch, mode):
    """Review of #217, m1: a child the controller started itself, and waits for after it exited, keeps its exit
    status: the reaper takes only orphans it saw adopted, never the controller's own children (before the fix, under
    xdist, ``wait()`` returned 0 for a child that exited 3)."""
    hangs, out = tmp_path / "hangs", tmp_path / "out"
    out.mkdir()
    monkeypatch.setenv("G3_OUT", str(out))
    tests = "import time\n\n\ndef test_lets_the_reaper_poll():\n    time.sleep(1)  # several reaper polls\n"
    proc = inner(project(tmp_path, tests, conftest_extra=OWN_CHILD), hangs, "--session-deadline", "120", *mode)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert (out / "rc").read_text(encoding="utf-8") == "3"
    sentinel_ends(session_dir(hangs))


LEAKS = '''import os, subprocess, sys
from pathlib import Path

import pytest

NO_WINDOW = {"creationflags": 0x08000000} if sys.platform == "win32" else {}


def test_leaves_a_process(tmp_path):
    script = tmp_path / "sleeper.py"
    script.write_text("import time\\ntime.sleep(120)\\n", encoding="utf-8")
    child = subprocess.Popen([sys.executable, str(script)], cwd=tmp_path, **NO_WINDOW)  # never ended: the leak
    (Path(os.environ["G3_OUT"]) / "leaked.pid").write_text(str(child.pid), encoding="utf-8")


@pytest.fixture
def managed(tmp_path):
    """A process a fixture starts and ends in its teardown, as HarnessLab does: never a leak."""
    script = tmp_path / "managed.py"
    script.write_text("import time\\ntime.sleep(120)\\n", encoding="utf-8")
    # the base interpreter, not a venv's launcher: ending it ends the one process
    proc = subprocess.Popen([getattr(sys, "_base_executable", sys.executable), str(script)], cwd=tmp_path,
                            **NO_WINDOW)
    (Path(os.environ["G3_OUT"]) / "managed.pid").write_text(str(proc.pid), encoding="utf-8")
    yield proc
    proc.kill()
    proc.wait(30)


def test_uses_a_process_its_fixture_ends(managed):  # the module's last test: its teardown precedes the scan
    assert managed.poll() is None
'''


def test_a_process_a_test_leaves_running_is_reported_by_its_test_directory(tmp_path, monkeypatch):
    """Review of #217, (a), report-only: a process still running after its test, whose command line or working
    directory is in the session's base temporary directory, is listed at its module's end with the test directory
    it is in (pytest's numbered name). A process a fixture ends in its teardown is not listed: the scan runs after the
    module's last teardown (N1). Nothing fails for a leak yet (G3b enforces)."""
    hangs, out = tmp_path / "hangs", tmp_path / "out"
    out.mkdir()
    monkeypatch.setenv("G3_OUT", str(out))
    proc = inner(project(tmp_path, LEAKS), hangs, "-p", "no:xdist", "--basetemp", str(tmp_path / "base"))
    try:
        assert proc.returncode == 0, proc.stdout + proc.stderr  # report-only: the run stays green
        pid = int((out / "leaked.pid").read_text(encoding="utf-8"))
        report = texts(hangs / "autopsy", "leaked-processes.*")
        assert re.search(rf"test_leaves_a_process\d*: pid {pid} .*sleeper\.py", report), report
        assert "managed.py" not in report, report  # ended by its fixture's teardown: not a leak (review, N1)
    finally:
        ident = proctree.identity(int((out / "leaked.pid").read_text(encoding="utf-8")))
        if ident is not None:
            proctree.end(ident)


def test_a_controller_slower_than_its_margins_is_ended_by_the_sentinel_and_says_so(tmp_path, monkeypatch):
    """Review of #217, (b): the suspected cause of the one unexplained session-set failure, made deterministic. The
    controller's collect outlasts both margins, so the sentinel ends the session, and the controller never writes
    ``session-finished``. What the sentinel writes as it acts is `test_hang_autopsy_units.py`'s: with a 1 s margin here,
    a busy runner can have the backstop end it mid-note, and that loses a note, not the ending."""
    hangs = tmp_path / "hangs"
    monkeypatch.setenv("G3_TEST_SLOW_COLLECT_S", "60")
    proc = inner(project(tmp_path, OUTLIVES), hangs, "--session-deadline", "4", "--session-deadline-margin", "1",
                 "-p", "no:xdist")
    session = session_dir(hangs)
    sentinel_ends(session)
    names = {p.name for p in session.iterdir()}
    why = f"{proc.returncode}\n{proc.stdout}{proc.stderr}\n--- kept files:\n{texts(session)}"
    assert proc.returncode in (DEADLINE_EXIT, -9, 137), why  # ended by the sentinel: its job code, or SIGKILL
    assert "session-finished.txt" not in names and "abnormal-exit.txt" not in names, why
    said = session / "session-deadline.txt"
    if said.exists() and said.stat().st_size:  # whatever it says, not the controller's: its collect is still going
        assert "written by the sentinel" in said.read_text(encoding="utf-8"), why


# Native code holding the GIL, for as long as any of these sessions lasts, and bounded: no Python thread runs meanwhile.
HOLD_THE_GIL = ("import ctypes, sys\n"
                "    if sys.platform == 'win32':\n"
                "        ctypes.PyDLL('kernel32').Sleep(120000)\n"
                "    else:\n"
                "        ctypes.PyDLL(None).sleep(120)\n")


@pytest.mark.parametrize("before", ["", "def test_first():\n    pass\n\n\n"], ids=["its_first_test", "a_later_test"])
def test_a_worker_hung_in_native_code_holding_the_gil_leaves_its_stack(tmp_path, before):
    """The deadline's Python threads can't run, so nothing but faulthandler's C thread can say what hung: from the
    worker's start (its first test), and still after the watchdog has had the timer for a test (a later one)."""
    tests = f"{before}def test_holds_the_gil_in_native_code():\n    {HOLD_THE_GIL}"
    hangs = tmp_path / "hangs"
    proc = inner(project(tmp_path, tests), hangs, "--session-deadline", "20", "--session-deadline-margin", "3",
                 "--test-timeout", "600", "-n", "1", "--max-worker-restart", "0")
    session = session_dir(hangs)
    sentinel_ends(session)
    why = f"{proc.returncode}\n{proc.stdout}{proc.stderr}\n--- kept files:\n{texts(session)}"
    assert proc.returncode == DEADLINE_EXIT, why
    assert "test_holds_the_gil_in_native_code" in texts(session, "worker-gw0-deadline-stacks*"), why


def test_a_controller_hung_in_native_code_holding_the_gil_leaves_its_stack(tmp_path):
    extra = f'''

def pytest_runtest_logreport(report):
    if report.when == "call":
        controller_holds_the_gil()


def controller_holds_the_gil():
    {HOLD_THE_GIL}'''
    hangs = tmp_path / "hangs"
    proc = inner(project(tmp_path, "def test_reported():\n    pass\n", conftest_extra=extra), hangs,
                 "--session-deadline", "20", "--session-deadline-margin", "3", "-n", "1", "--max-worker-restart", "0")
    session = session_dir(hangs)
    sentinel_ends(session)
    why = f"{proc.returncode}\n{proc.stdout}{proc.stderr}\n--- kept files:\n{texts(session)}"
    assert proc.returncode in (DEADLINE_EXIT, -9, 137), why  # ended by the sentinel: its job code, or SIGKILL
    assert "controller_holds_the_gil" in texts(session, "controller-deadline-stacks*"), why


CANNOT_EXIT = '''

def pytest_unconfigure(config):
    import threading

    threading.Thread(target=keeps_the_interpreter_from_exiting).start()  # not a daemon


def keeps_the_interpreter_from_exiting():
    import time

    time.sleep(120)  # bounded
'''


def test_a_controller_that_cannot_exit_after_its_session_finished_is_ended_and_names_what_held_it(tmp_path):
    """Two Windows jobs (2026-11-08) ran past their deadlines to the job's timeout. One way there: everything after
    ``session-finished``, which the sentinel used to take for the end of the session."""
    hangs = tmp_path / "hangs"
    proc = inner(project(tmp_path, "def test_passes():\n    pass\n", conftest_extra=CANNOT_EXIT), hangs,
                 "--session-deadline", "600", "--session-deadline-margin", "2", "-p", "no:xdist")
    session = session_dir(hangs)
    sentinel_ends(session)
    names = {p.name for p in session.iterdir()}
    why = f"{proc.returncode}\n{proc.stdout}{proc.stderr}\n--- kept files:\n{texts(session)}"
    assert proc.returncode in (DEADLINE_EXIT, -9, 137), why  # a clean session, and still not over: never a pass
    assert {"session-finished.txt", "stuck-after-finish.txt"} <= names, why
    assert "keeps_the_interpreter_from_exiting" in texts(session, "controller-after-finish-stacks*"), why


LARGE_HEAP = '''

HEAP = [[] for _ in range(200_000)]  # what a serial session keeps: containers the collector tracks


def pytest_sessionstart(session):
    import atexit

    atexit.register(at_exit)  # registered before the controller finishes, so run after its own (last in, first out)


def at_exit():
    import gc, os

    with open(os.environ["HEAP_AT_EXIT"], "w", encoding="utf-8") as fh:
        fh.write(f"{gc.get_freeze_count()} {len(gc.get_objects())}")
'''


def test_a_controller_never_collects_its_sessions_heap_at_exit_so_a_large_one_exits_within_the_margin(tmp_path):
    """The nightly's Linux reference shards, 2026-11-17 to 11-22 (register E3): each session had finished, and a
    margin after ``session-finished`` the controller was still in interpreter finalization's collection
    (``Garbage-collecting``, no Python frame), so the sentinel ended it. Measured locally on a shard's collection alone
    (5.1 M tracked objects), the time from the last ``atexit`` callback to the process's end fell from 10.5 s to 0.6 s
    with the heap frozen; the time itself is load-bound, so this holds the mechanism: what is left for finalization to
    collect is not the session's heap."""
    hangs, at_exit = tmp_path / "hangs", tmp_path / "heap-at-exit"
    proc = inner(project(tmp_path, "def test_passes():\n    pass\n", conftest_extra=LARGE_HEAP), hangs,
                 "--session-deadline", "600", "--session-deadline-margin", MARGIN, "-p", "no:xdist",
                 extra_env={"HEAP_AT_EXIT": str(at_exit)})
    session = session_dir(hangs)
    sentinel_ends(session)
    why = f"{proc.returncode}\n{proc.stdout}{proc.stderr}\n--- kept files:\n{texts(session)}"
    assert proc.returncode == 0, why
    assert not (session / "stuck-after-finish.txt").exists(), why
    frozen, collectable = (int(n) for n in at_exit.read_text(encoding="utf-8").split())
    assert frozen >= 200_000, why  # the session's heap, planted lists and all
    assert collectable < 20_000, f"{collectable} objects left to collect at exit; {why}"


def real_interpreter() -> tuple[str, dict[str, str]]:
    """This Python as CI runs it. On Windows a venv's python.exe is a launcher that keeps its child in a kill-on-close
    job, which ends any leftover child as the session exits, so through it the test below could not fail. So the base
    interpreter, with this one's import path; and that test checks the nesting it got (testing strategy §3)."""
    base = getattr(sys, "_base_executable", sys.executable)
    return base, {**env(), "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}


def test_a_child_left_holding_the_steps_output_after_a_clean_session_is_ended_and_named(tmp_path):
    """Read as a CI runner reads a step: over only at the end of its output. Pytest exits 0 and a child it left holds
    the output: without the sentinel, the step would last until the job's timeout, and its uploads would never run."""
    hangs, out = tmp_path / "hangs", tmp_path / "out"
    out.mkdir()
    extra = f'''

def pytest_sessionstart(session):
    import subprocess, sys
    from pathlib import Path

    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"], stdin=subprocess.DEVNULL,
                             stdout=1, stderr=2, **{NO_WINDOW!r})  # -s: these are the step's own
    Path({str(out)!r}, "child.pid").write_text(str(child.pid), encoding="utf-8")
'''
    # The sentinel's Linux snapshot is taken every few seconds, and has to have seen the child.
    tests = f'''import sys
from pathlib import Path

import bounds


def test_passes():
    if sys.platform != "win32":
        pid = Path({str(out)!r}, "child.pid").read_text(encoding="utf-8")
        hangs = Path({str(hangs)!r}, "autopsy")
        bounds.bounded_wait("test.snapshot", lambda: any(
            pid in p.read_text(encoding="utf-8") for p in hangs.glob("session-*/sentinel-snapshot*")), seconds=60)
'''
    python, variables = real_interpreter()
    proc = subprocess.Popen([python, "-m", "pytest", "-q", "-s", "-p", "no:cacheprovider", "--hang-dir", str(hangs),
                             "--session-deadline", "600", "--session-deadline-margin", "2", "-p", "no:xdist", "tests"],
                            cwd=project(tmp_path, tests, conftest_extra=extra), env=variables,
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **NO_WINDOW)
    try:
        output, _ = proc.communicate(timeout=90)  # to the end of its output: this is what would not come
    except subprocess.TimeoutExpired:
        proc.kill()
        pytest.fail(f"the step's output was still open 90 s on; pytest exit {proc.poll()}; kept files:\n{texts(hangs)}")
    session = session_dir(hangs)
    sentinel_ends(session)
    why = f"{proc.returncode}\n{output!r}\n--- kept files:\n{texts(session)}"
    # Never by accident through a job that would have ended the child anyway: the session prints how it nested.
    assert "KILL_ON_JOB_CLOSE" not in texts(session, "session-started*"), f"not the nesting this tests: {why}"
    assert proc.returncode == 0, why  # the session did pass: this is not its failure
    pid = (out / "child.pid").read_text(encoding="utf-8")
    assert pid in texts(session, "left-running*"), why
    assert proctree.identity(int(pid)) is None, why


def test_a_child_started_as_the_session_finishes_is_seen_and_ended(tmp_path):
    """Review of #387, m3. The sentinel's Linux snapshot can be seconds old when the session finishes, so it takes a new
    one first. The controller lingers here, as the sentinel can only do that while it lives (the module docstring)."""
    hangs, out = tmp_path / "hangs", tmp_path / "out"
    out.mkdir()
    extra = f'''

@pytest.hookimpl(tryfirst=True)
def pytest_unconfigure(config):
    import subprocess, threading, time
    from pathlib import Path

    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"], stdin=subprocess.DEVNULL,
                             stdout=1, stderr=2, **{NO_WINDOW!r})
    Path({str(out)!r}, "child.pid").write_text(str(child.pid), encoding="utf-8")
    threading.Thread(target=time.sleep, args=(1.5,)).start()  # not a daemon: the exit waits, and well inside a margin
'''
    python, variables = real_interpreter()
    proc = subprocess.Popen([python, "-m", "pytest", "-q", "-s", "-p", "no:cacheprovider", "--hang-dir", str(hangs),
                             "--session-deadline", "600", "--session-deadline-margin", "3", "-p", "no:xdist", "tests"],
                            cwd=project(tmp_path, "def test_passes():\n    pass\n", conftest_extra=extra),
                            env=variables, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            **NO_WINDOW)
    try:
        output, _ = proc.communicate(timeout=90)  # to the end of its output: this is what would not come
    except subprocess.TimeoutExpired:
        proc.kill()
        pytest.fail(f"the step's output was still open 90 s on; pytest exit {proc.poll()}; kept files:\n{texts(hangs)}")
    session = session_dir(hangs)
    sentinel_ends(session)
    why = f"{proc.returncode}\n{output!r}\n--- kept files:\n{texts(session)}"
    assert proc.returncode == 0, why
    pid = (out / "child.pid").read_text(encoding="utf-8")
    assert pid in texts(session, "left-running*"), why
    assert proctree.identity(int(pid)) is None, why


def test_the_sentinel_ends_the_session_even_if_collecting_its_evidence_hangs(tmp_path, monkeypatch):
    """The controller and the sentinel both collect before they end anything, and collecting can hang. A job that
    reaches its timeout uploads nothing at all, so the ending can't wait on what's collected on the way. The backstop's
    own note is `test_hang_autopsy_units.py`'s: the note may be what hangs, so its loss isn't a failure to end."""
    hangs = tmp_path / "hangs"
    monkeypatch.setenv("G3_TEST_HANG_EVIDENCE_S", "120")
    proc = inner(project(tmp_path, OUTLIVES), hangs, "--session-deadline", "4", "--session-deadline-margin", "1",
                 "-p", "no:xdist", timeout=60)
    session = session_dir(hangs)
    sentinel_ends(session)
    names = {p.name for p in session.iterdir()}
    why = f"{proc.returncode}\n{proc.stdout}{proc.stderr}\n--- kept files:\n{texts(session)}"
    assert proc.returncode in (DEADLINE_EXIT, -9, 137), why
    assert "session-finished.txt" not in names, why


def test_the_backstop_moves_with_a_session_that_finished_long_before_its_deadline(tmp_path, monkeypatch):
    """Review of #387, m4. The backstop's first time is past the deadline, here ten minutes off. A controller stuck
    after finishing and evidence that hangs too would then keep the step open that long."""
    hangs = tmp_path / "hangs"
    monkeypatch.setenv("G3_TEST_HANG_EVIDENCE_S", "120")
    proc = inner(project(tmp_path, "def test_passes():\n    pass\n", conftest_extra=CANNOT_EXIT), hangs,
                 "--session-deadline", "600", "--session-deadline-margin", "2", "-p", "no:xdist", timeout=60)
    session = session_dir(hangs)
    sentinel_ends(session)
    names = {p.name for p in session.iterdir()}
    why = f"{proc.returncode}\n{proc.stdout}{proc.stderr}\n--- kept files:\n{texts(session)}"
    assert proc.returncode in (DEADLINE_EXIT, -9, 137), why
    assert "session-finished.txt" in names, why  # ended well before its deadline: the backstop moved with the finish


@pytest.mark.parametrize("marker", ["session-finished", "session-deadline", "job-unavailable", "sentinel-ready"])
def test_a_marker_an_earlier_session_with_this_pid_left_says_nothing_to_this_session(tmp_path, marker):
    """Review of #387, M1: Windows reuses pids, and hang directories are shared. A session reads only what it wrote:
    planted under the name a pid alone would give, the earlier marker doesn't end this healthy session, doesn't reach
    its directory, and stays as that session's evidence."""
    hangs = tmp_path / "hangs"
    extra = f'''

import os
from pathlib import Path

stale = Path({str(hangs)!r}, "autopsy", f"session-{{os.getpid()}}")
stale.mkdir(parents=True)
(stale / {marker + ".txt"!r}).write_text("planted", encoding="utf-8")
'''
    proc = inner(project(tmp_path, "import time\n\n\ndef test_outlasts_a_margin():\n    time.sleep(3)\n",
                         conftest_extra=extra),
                 hangs, "--session-deadline", "600", "--session-deadline-margin", "1", "-p", "no:xdist")
    found = {p.name: p for p in (hangs / "autopsy").glob("session-*")}
    stale = next(p for name, p in found.items() if (p / f"{marker}.txt").exists()
                 and (p / f"{marker}.txt").read_text(encoding="utf-8") == "planted")
    own = [p for p in found.values() if p != stale]
    assert len(own) == 1, f"{proc.returncode}\n{proc.stdout}{proc.stderr}\n--- found: {sorted(found)}"
    sentinel_ends(own[0])  # before the message reads the session's files
    why = f"{proc.returncode}\n{proc.stdout}{proc.stderr}\n--- found: {sorted(found)}\n{texts(hangs / 'autopsy')}"
    assert proc.returncode == 0, why
    assert "planted" not in texts(own[0]), why
    assert not (own[0] / "stuck-after-finish.txt").exists(), why


@pytest.mark.parametrize(("tests", "args", "code"), [
    ("def test_passes():\n    pass\n", ("-p", "no:xdist"), 0),
    ("def test_passes():\n    pass\n", ("-n", "1", "--max-worker-restart", "0"), 0),
    (OUTLIVES, ("-n", "1", "--max-worker-restart", "0"), DEADLINE_EXIT),
    (OUTLIVES, ("-p", "no:xdist"), DEADLINE_EXIT),
], ids=["healthy_one_process", "healthy_worker", "deadline_worker", "deadline_one_process"])
def test_nothing_hung_so_no_stacks_file_is_left_empty(tmp_path, tests, args, code):
    """Review of #387, m5. A worker's drop as its session ends, a worker's drop as its deadline's thread starts, and the
    after-finish file, which reaches the folder only if the timer wrote to it, each have a case here. The controller's
    drop doesn't: `finish` drops as well, so that one is `test_a_deadline_thread_that_is_running_...`'s."""
    hangs = tmp_path / "hangs"
    deadline = "600" if code == 0 else "5"
    proc = inner(project(tmp_path, tests), hangs, "--session-deadline", deadline, "--session-deadline-margin", "6",
                 *args)
    session = session_dir(hangs)
    sentinel_ends(session)
    why = f"{proc.returncode}\n{proc.stdout}{proc.stderr}\n--- kept: {sorted(p.name for p in session.iterdir())}"
    assert proc.returncode == code, why
    assert not [p.name for p in session.iterdir() if p.name.endswith("stacks.txt") and p.stat().st_size == 0], why


def test_a_deadline_thread_that_is_running_takes_the_timer_off_before_it_collects(tmp_path, monkeypatch):
    """Review of #387, m1. The timer fires half way to the sentinel, and that C thread racing a collector whose threads
    start and end is an access violation. Here the collect outlasts the timer's time: it must not fire at all."""
    hangs = tmp_path / "hangs"
    monkeypatch.setenv("G3_TEST_SLOW_COLLECT_S", "3")
    proc = inner(project(tmp_path, OUTLIVES), hangs, "--session-deadline", "4", "--session-deadline-margin", "2.5",
                 "-p", "no:xdist")
    session = session_dir(hangs)
    sentinel_ends(session)
    why = f"{proc.returncode}\n{proc.stdout}{proc.stderr}\n--- kept files:\n{texts(session)}"
    assert proc.returncode == DEADLINE_EXIT, why
    assert not (session / "controller-deadline-stacks.txt").exists(), why


def test_the_after_finish_timer_is_off_before_finalization(tmp_path):
    """Review of #387, m6: the timer's C thread must not read thread state while the interpreter is tearing it down. An
    ``atexit`` callback registered earlier runs after the cancel, so one outlasting the timer shows it didn't fire."""
    extra = '''

import atexit, time

atexit.register(time.sleep, 2)  # past the timer's half margin, and inside the sentinel's one margin
'''
    hangs = tmp_path / "hangs"
    proc = inner(project(tmp_path, "def test_passes():\n    pass\n", conftest_extra=extra), hangs,
                 "--session-deadline", "600", "--session-deadline-margin", "3", "-p", "no:xdist")
    session = session_dir(hangs)
    sentinel_ends(session)
    why = f"{proc.returncode}\n{proc.stdout}{proc.stderr}\n--- kept files:\n{texts(session)}"
    assert proc.returncode == 0, why
    assert not (session / "controller-after-finish-stacks.txt").exists(), why


@pytest.mark.skipif(sys.platform != "linux", reason="the after-finish stack request uses a Linux process signal")
def test_a_blocked_atexit_callback_leaves_its_frame_threads_and_children_in_the_autopsy(tmp_path):
    extra = '''

import atexit, subprocess, sys, threading, time


def background_during_atexit():
    time.sleep(120)  # bounded


def blocks_during_atexit():
    threading.Thread(target=background_during_atexit, daemon=True).start()
    subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)", "atexit-autopsy-child"],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(120)  # bounded


atexit.register(blocks_during_atexit)
'''
    hangs = tmp_path / "hangs"
    proc = inner(project(tmp_path, "def test_passes():\n    pass\n", conftest_extra=extra), hangs,
                 "--session-deadline", "600", "--session-deadline-margin", "4", "-p", "no:xdist")
    session = session_dir(hangs)
    sentinel_ends(session)
    why = f"{proc.returncode}\n{proc.stdout}{proc.stderr}\n--- kept files:\n{texts(session)}"
    assert proc.returncode in (-9, 137) and "1 passed" in proc.stdout, why
    assert (session / "stuck-after-finish.txt").exists(), why
    assert "atexit-autopsy-child" in texts(session, "sentinel-processes-after-finish.txt"), why
    stacks = texts(session, "controller-after-finish-stacks.txt")
    assert "in blocks_during_atexit" in stacks, why
    assert "in background_during_atexit" in stacks, why


# The controller's last Python: registered early, so it runs after `finish`'s own callback. What it lists is what an
# upload starting the moment the step ends could list.
LISTS_THE_FOLDER_LAST = '''

import atexit, glob, os


def list_the_folder():
    if "PYTEST_XDIST_WORKER" not in os.environ:
        with open(os.environ["G3_TEST_LISTING"], "w", encoding="utf-8") as f:
            f.write("\\n".join(glob.glob(os.environ["G3_TEST_FOLDER"])))


atexit.register(list_the_folder)
'''


@pytest.mark.parametrize("args", [("-p", "no:xdist"), ("-n", "1", "--max-worker-restart", "0")],
                         ids=["one_process", "worker"])
def test_nothing_in_the_uploaded_folder_disappears_after_the_controller_exits(tmp_path, args):
    """An upload lists its folder and then reads each file, so one removed between the two fails the job with every test
    passed: main's run 42537250768 (`ENOENT`, an empty after-finish stacks file). So all the controller's last listing
    holds is there once the sentinel has gone, and its scratch file isn't left behind."""
    hangs, listing = tmp_path / "hangs", tmp_path / "listing.txt"
    folder = str(hangs / "autopsy" / "session-*" / "*")
    proc = inner(project(tmp_path, "def test_passes():\n    pass\n", conftest_extra=LISTS_THE_FOLDER_LAST), hangs,
                 "--session-deadline", "600", "--session-deadline-margin", "2", *args,
                 extra_env={"G3_TEST_LISTING": str(listing), "G3_TEST_FOLDER": folder})
    session = session_dir(hangs)
    sentinel_ends(session)
    last = {Path(p).name for p in listing.read_text(encoding="utf-8").splitlines()}
    assert proc.returncode == 0, f"{proc.stdout}{proc.stderr}"
    assert "session-finished.txt" in last, last  # it did list the folder, at the end
    assert last <= {p.name for p in session.iterdir()}, last
    assert not list(Path(tempfile.gettempdir()).glob(f"aew-{session.name}-*"))


def test_stacks_written_before_a_slow_exit_still_reach_the_folder(tmp_path):
    """The controller exits, late: past the timer's half margin and inside the sentinel's one. No hang to end, and
    the stacks are the only word on what held it, so they're kept."""
    extra = CANNOT_EXIT.replace("time.sleep(120)  # bounded", "time.sleep(4.5)  # past the timer's 3, inside the 6")
    hangs = tmp_path / "hangs"
    proc = inner(project(tmp_path, "def test_passes():\n    pass\n", conftest_extra=extra), hangs,
                 "--session-deadline", "600", "--session-deadline-margin", "6", "-p", "no:xdist")
    session = session_dir(hangs)
    sentinel_ends(session)
    why = f"{proc.returncode}\n{proc.stdout}{proc.stderr}\n--- kept files:\n{texts(session)}"
    assert proc.returncode == 0 and not (session / "stuck-after-finish.txt").exists(), why
    assert "keeps_the_interpreter_from_exiting" in texts(session, "controller-after-finish-stacks*"), why
    assert not list(Path(tempfile.gettempdir()).glob(f"aew-{session.name}-*")), why


def test_the_sentinel_removes_nothing_but_its_own_file_outside_the_folder():
    """What the sentinel does runs after the controller exits, so anything it removes under the folder is the race
    above. This reads its class, since a removal on a path it only sometimes takes wouldn't show in a run."""
    tree = ast.parse((Path(bounds.__file__).parent / "session_deadline.py").read_text(encoding="utf-8"))
    sentinel = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Sentinel")
    removals = [ast.unparse(n.func) for n in ast.walk(sentinel) if isinstance(n, ast.Call)
                and isinstance(n.func, ast.Attribute)
                and n.func.attr in {"unlink", "remove", "rename", "replace", "rmtree", "rmdir", "move"}]
    assert removals == ["self.after_finish_file.unlink"], removals


TREE = '''import os, subprocess, sys
from pathlib import Path

from aew.harness.procs import ProcessTree

GRANDCHILD = ("import subprocess, sys; d = subprocess.DEVNULL; subprocess.Popen([sys.executable, '-c', "
              "'import time; time.sleep(60)'], stdin=d, stdout=d, stderr=d, "
              "creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))")


def test_a_process_tree_whose_member_was_orphaned_closes_completely():
    tree = ProcessTree()
    tree.spawn([sys.executable, "-c", GRANDCHILD]).wait(60)  # it has ended: its child is an orphan, adopted
    gate = os.environ.get("G3_TEST_REAP_GATE")
    if gate:
        Path(gate).write_text("1", encoding="utf-8")  # only now does the reaper look
    tree.close()  # ends the orphan, and waits (at most 10 s) until no member of its process group runs
    if sys.platform != "win32":  # Windows re-parents nothing, and a closed tree's job is gone
        assert tree.active() == 0  # before E247 a zombie still in the group read as a live member
'''


@pytest.mark.parametrize("mode", [("-p", "no:xdist"), ("-n", "1")], ids=["one_process", "xdist"])
def test_a_process_tree_whose_member_was_orphaned_closes_under_the_session(tmp_path, monkeypatch, mode):
    """The second shape the CI met (review of #217): ``ProcessTree.close`` waits until its process group is gone, and
    a killed member that the subreaper adopted stayed a zombie in that group, so every close ran out its 10 s (the
    fast lane's eval-scoring tests, about 3 minutes in all). The controller now reaps every child it did not create;
    the earlier first-seen rule fails this test."""
    hangs, out = tmp_path / "hangs", tmp_path / "out"
    out.mkdir()
    monkeypatch.setenv("G3_TEST_REAP_GATE", str(out / "reap-gate"))
    proc = inner(project(tmp_path, TREE), hangs, "--session-deadline", "120", *mode)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    sentinel_ends(session_dir(hangs))


def test_ordinary_oserror_records_raising_operation_and_its_path_holder(tmp_path):
    hangs = tmp_path / "hangs"
    fixture = HOLDER.split("@pytest.mark.autopsy")[0]
    root = project(tmp_path, fixture + '''
def test_ordinary_io(holder):
    raise PermissionError(13, "planted operation on an open file", str(holder))
''')
    proc = inner(root, hangs, "-p", "no:xdist")
    assert proc.returncode == 1, proc.stdout + proc.stderr
    report = texts(autopsy_of(hangs, "test_ordinary_io"), "file-holders.*")
    assert "test_ordinary_io" in report and "raise PermissionError" in report, report
    assert "state.txt" in report and "held by pid" in report, report
