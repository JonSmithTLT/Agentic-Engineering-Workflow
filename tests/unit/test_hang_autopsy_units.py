"""The hang autopsy's pieces, without a session (the hang-and-flake diagnosis plan, G3 H1-H5): the one evidence writer
(redacted, capped, never ``.json``), the process set by (pid, start time), the flight recorder, the child's
diagnostics defaults and its bounded stack files, and the nesting rule's checker. The end-to-end guarantees (a hung
test, the session deadline, the sentinel) are in ``tests/integration/test_hang_autopsy.py``."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import bounds
import childdiag
import flight_recorder
import harness_diagnostics as hd
import proctree
import pytest
import session_deadline
from conftest import IS_WINDOWS

TOKEN = "aew1.tk_" + "0" * 16 + "." + "A" * 43  # built here: no credential-shaped string sits in any file
bounds.declare("test.holder_ready", 30, why="a holder of a file announces it holds it")
bounds.declare("test.child_is_a_zombie", 30, why="an ended child is a zombie until it is reaped")
bounds.declare("test.never", 0.2, why="a wait meant to run out, to test bounded_wait itself")
bounds.declare("test.soon", 1, why="a wait whose predicate holds at once")
bounds.declare("test.gone", 5, why="a wait whose gone() holds at once")


# ---------------------------------------------------------------------------------------------- the writer (L1)

def test_everything_the_autopsy_writes_is_redacted_and_never_named_json(tmp_path):
    work = tmp_path / "work"
    (work / ".aew" / "state").mkdir(parents=True)
    (work / ".aew" / "state" / "control.json").write_text(f'{{"token": "{TOKEN}"}}', encoding="utf-8")
    (work / "events.jsonl").write_text(f'{{"exported": "AEW_LEAD_TOKEN={TOKEN}"}}\n', encoding="utf-8")
    (work / "notes.txt").write_text("nothing secret\n", encoding="utf-8")
    dest = tmp_path / "report" / hd.AUTOPSY_DIR / "t"
    copied, failed = hd.copy_tree(work, dest / "workdir")
    hd.write_text(dest, "processes", f"1 python -m aew --token {TOKEN}\n")
    assert not failed
    written = [p for p in dest.rglob("*") if p.is_file()]
    assert sorted(p.name for p in written) == ["control.json.txt", "events.jsonl.txt", "notes.txt", "processes.txt"]
    assert not list(dest.rglob("*.json"))
    for p in written:
        text = p.read_text(encoding="utf-8")
        assert TOKEN not in text, p
    assert "aew1.<redacted>" in (dest / "workdir" / ".aew" / "state" / "control.json.txt").read_text(encoding="utf-8")
    assert (work / ".aew" / "state" / "control.json").exists()  # copied, never moved


def test_a_file_over_its_cap_keeps_its_tail_with_a_note_and_the_total_cap_refuses_the_rest(tmp_path):
    text = "".join(f"line {i}\n" for i in range(2000))
    out = hd.write_text(tmp_path, "big", text, cap=1000)
    assert out is not None
    kept = out.read_text(encoding="utf-8")
    assert kept.startswith(hd.TRUNCATED) and kept.endswith("line 1999\n") and len(kept) < 1100
    budget = hd.Budget(total=50)
    assert hd.write_text(tmp_path, "small", "x" * 40, budget=budget) is not None
    assert hd.write_text(tmp_path, "over", "x" * 40, budget=budget) is None
    assert budget.refused and "over.txt" in budget.refused[0]


def test_the_autopsy_copies_the_watchdogs_dump_for_its_test_and_no_other(tmp_path):
    """The dump's header is the one the watchdog writes; a dump of another test, even one whose id starts the same,
    is left out."""
    import autopsy
    import watchdog

    hang, dest = tmp_path / "hang", tmp_path / "dest"
    hang.mkdir()
    timer = SimpleNamespace(timeout=600.0, started=12.5)
    for name, nodeid in (("hang-mine.txt", "tests/unit/test_a.py::t"), ("hang-other.txt", "tests/unit/test_a.py::t2")):
        (hang / name).write_text(watchdog.HangWatchdog._header(timer, SimpleNamespace(nodeid=nodeid)) + "stacks\n",
                                 encoding="utf-8")
    config = SimpleNamespace(getoption=lambda name, default=None: str(hang) if name == "aew_hang_dir" else default)
    autopsy.AutopsyPlugin._watchdog_dump(SimpleNamespace(config=config), "tests/unit/test_a.py::t", dest, hd.Budget())
    assert sorted(p.name for p in dest.iterdir()) == ["watchdog-dump-hang-mine.txt"]


def test_a_redaction_is_never_cut_through_by_the_cap(tmp_path):
    out = hd.write_text(tmp_path, "edge", "x" * 100 + TOKEN + "\nend\n", cap=60)
    assert out is not None and TOKEN[:20] not in out.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------------------------- the process set (P1)

def P(pid: int, ppid: int, start: int) -> proctree.Proc:
    return proctree.Proc(pid, ppid, start, f"p{pid}")


def test_the_session_set_follows_parents_by_start_time_and_never_takes_in_a_reused_pid():
    controller = P(100, 1, 1000)
    table = [
        controller,
        P(200, 100, 1100),  # a worker
        P(300, 200, 1200),  # its helper child
        P(400, 100, 900),  # "parent" 100, but started before the controller: pid 100 was reused, not ours
        P(500, 400, 950),  # its child: unrelated as well
        P(600, 100, 1300),  # the sentinel: excluded by identity
        P(700, 600, 1400),  # and what descends from it
        P(800, 999, 1500),  # unrelated
    ]
    found = proctree.descendants(controller.identity, table, exclude=[(600, 1300)])
    assert [p.pid for p in found] == [200, 300]
    assert [p.pid for p in proctree.children_first(found)] == [300, 200]


def test_a_reused_pid_is_not_the_same_process():
    me = proctree.identity(os.getpid())
    assert me is not None and proctree.same(me)
    assert not proctree.same((os.getpid(), me[1] + 1))
    assert not proctree.end((os.getpid(), me[1] + 1))  # a mismatched start time is never ended


def test_the_process_table_lists_this_process_and_a_child_under_it():
    kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW} if IS_WINDOWS else {}
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], **kwargs)
    try:
        me = proctree.identity(os.getpid())
        assert me is not None
        under = proctree.descendants(me, proctree.table())
        assert child.pid in {p.pid for p in under}
        ident = proctree.identity(child.pid)
        assert ident is not None and proctree.end(ident)
        child.wait(30)
    finally:
        child.kill()


def test_the_file_holder_lookup_names_the_process_holding_a_file(tmp_path):
    held = tmp_path / "held.txt"
    held.write_text("x", encoding="utf-8")
    ready = tmp_path / "ready"
    kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW} if IS_WINDOWS else {}
    code = (f"import pathlib, time; f = open({str(held)!r}, 'a'); pathlib.Path({str(ready)!r}).write_text('1'); "
            "time.sleep(60)")
    holder = subprocess.Popen([sys.executable, "-c", code], **kwargs)
    try:
        bounds.bounded_wait("test.holder_ready", ready.exists, gone=lambda: holder.poll() is not None)
        found = proctree.holders([str(held)])[str(held)]
        holder_pids = {holder.pid} | {p.pid for p in proctree.descendants(proctree.identity(holder.pid) or (0, 0),
                                                                          proctree.table())}
        assert holder_pids & {p.pid for p in found}, (holder.pid, found)
    finally:
        holder.kill()
        holder.wait(30)


# ---------------------------------------------------------------------------------------------- the flight recorder

def test_the_recorder_keeps_the_last_failed_paths_and_its_codes():
    flight_recorder.clear()
    err = PermissionError(13, "denied")
    flight_recorder.io("replace", "a.txt", err)
    flight_recorder.io("read", "b.txt")
    flight_recorder.io("replace", "c.txt", err)
    flight_recorder.io("replace", "a.txt", err)
    assert flight_recorder.failed_paths() == ["a.txt", "c.txt"]
    last = flight_recorder.snapshot()[-1]
    assert last["kind"] == "io" and last["ok"] is False and last["errno"] == 13
    for _ in range(flight_recorder.CAPACITY + 10):
        flight_recorder.record("noise")
    assert len(flight_recorder.snapshot()) == flight_recorder.CAPACITY  # a ring: bounded whatever happens
    flight_recorder.clear()


# ---------------------------------------------------------------------------------------------- childdiag (L5, P3)

def test_a_childs_periodic_dump_is_at_least_30s_apart_by_default():
    assert childdiag.MIN_INTERVAL_S >= 30


def test_a_childs_stack_file_alternates_two_generations_without_a_rename(tmp_path):
    """faulthandler appends; past the cap the child cancels, truncates the other file, re-arms, then closes the old
    one. Both generations are kept and readable, and nothing is renamed."""
    code = ("import childdiag, time\n"
            "d = childdiag._installed\n"
            "deadline = time.monotonic() + 60\n"
            "while d.rotations < 3 and time.monotonic() < deadline:\n"
            "    time.sleep(0.2)\n"
            "print('rotations', d.rotations)\n")
    env = childdiag.child_env(tmp_path, interval=1)
    kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW} if IS_WINDOWS else {}
    helper = Path(childdiag.__file__)
    proc = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(helper.parent)!r}); "
                           "import childdiag; childdiag.install(cap=200); exec(" + repr(code) + ")"],
                          env=env, capture_output=True, text=True, timeout=120, **kwargs)
    out = "".join(p.read_text(encoding="utf-8") for p in tmp_path.glob("out-*.log"))
    import autopsy  # a native crash names itself (review of #217, m5: the Windows CPython 3.13 faulthandler residual)

    assert proc.returncode == 0, proc.stderr + out + autopsy.native_crashes(tmp_path)
    assert "rotations 3" in out, out
    gens = sorted(tmp_path.glob("stacks-*.txt"))
    assert [g.name.split(".")[-2] for g in gens] == ["a", "b"]
    assert all("Thread" in g.read_text(encoding="utf-8") or "generation" in g.read_text(encoding="utf-8")
               for g in gens)


def test_childdiag_does_nothing_without_a_directory(monkeypatch):
    monkeypatch.delenv(childdiag.ENV_DIR, raising=False)
    assert childdiag._installed is None
    assert childdiag.install() is None


# ---------------------------------------------------------------------------------------------- bounds (H5)

def lane(test_timeout: float | None = 600, deadline: float | None = 900, job_min: float = 20, **kw) -> bounds.Lane:
    return bounds.Lane(workflow="w.yml", job="j", step="s", command="pytest", job_timeout_s=job_min * 60,
                       test_timeout_s=test_timeout, deadline_s=deadline,
                       margin_s=kw.get("margin", bounds.DEADLINE_MARGIN_S),
                       lane=kw.get("lane"), xdist=False, max_worker_restart=None, hang_dir=None, lane_report=None)


@pytest.mark.parametrize(("workers", "margins"), [(None, 1.0), (2, 1.5)], ids=["one_process", "xdist"])
def test_each_timer_sits_half_way_past_its_own_process_acting(tmp_path, workers, margins):
    """The timer's C thread racing a deadline thread that has just woken is an access violation (seen on Windows before
    that thread dropped the timer first). Now the session tests no longer catch a timer at the moment of acting (it
    passed them in five runs of five), so the times are pinned here."""
    config = SimpleNamespace(option=SimpleNamespace(numprocesses=workers),
                             getoption=lambda name, default=None: str(tmp_path) if name == "aew_hang_dir" else default)
    controller = session_deadline.Controller(config, 60.0, 4.0)
    assert controller.stacks.at_mono == controller.mono + margins * 4.0
    worker = session_deadline.Worker(SimpleNamespace(workerinput={"workerid": "gw0"}), time.time() + 60.0,
                                     str(tmp_path), 4.0)
    assert worker.stacks.at_mono == pytest.approx(worker.mono + 2.0)


@pytest.mark.parametrize("taken", [False, True], ids=["free", "taken"])
def test_a_windows_controller_names_its_job_as_its_lane_says_and_never_joins_a_taken_name(tmp_path, monkeypatch, taken):
    """Register E3; review of #573, m1. The cancellation collection opens the session's job by the lane's name, so the
    controller creates its job under that name and records it; a name already taken is never joined (a random one
    stands in, with a note); and no process the session starts inherits the name."""
    lane_name = "aew-session-1-evidence-lane-report"
    created, joined = [], []

    class Job:
        def __init__(self, name, *, exclusive=False):
            if exclusive and taken and name == lane_name:
                raise FileExistsError(f"a job object named {name} already exists")
            self.name = name
            created.append(name)

        def assign_self(self):
            joined.append(self.name)

    config = SimpleNamespace(option=SimpleNamespace(numprocesses=None),
                             getoption=lambda name, default=None: str(tmp_path) if name == "aew_hang_dir" else default)
    controller = session_deadline.Controller(config, 60.0, 4.0)
    monkeypatch.setenv(session_deadline.JOB_NAMESPACE_ENV, lane_name)
    monkeypatch.setattr(proctree, "IS_WINDOWS", True)
    monkeypatch.setattr(proctree, "Job", Job, raising=False)
    monkeypatch.setattr(proctree, "outer_job", lambda: "not in any job before the session job", raising=False)
    monkeypatch.setattr(proctree, "start_time", lambda pid: 7)
    # No sentinel, timer or deadline thread in a unit test: the sentinel's readiness is all start waits for.
    monkeypatch.setattr(controller, "_spawn_sentinel",
                        lambda name: session_deadline.marker(controller.dir, session_deadline.READY).touch())
    monkeypatch.setattr(controller.stacks, "arm", lambda: None)
    monkeypatch.setattr(controller, "_watch", lambda: None)
    controller.start()
    recorded = session_deadline.marker(controller.dir, "session-job").read_text().strip()
    assert session_deadline.JOB_NAMESPACE_ENV not in os.environ
    assert created == [recorded] and joined == [recorded]
    if taken:
        assert recorded != lane_name and recorded.startswith(f"aew-session-{os.getpid()}-")
        assert "the lane's job name was taken (FileExistsError)" in controller.job_note
    else:
        assert recorded == lane_name and "taken" not in controller.job_note


def test_the_holders_check_reads_this_sessions_files_before_any_earlier_sessions(tmp_path, monkeypatch):
    """Review of #387's quick check, f1. It reads a capped number of files, and a local hang directory keeps growing."""
    own = tmp_path / "autopsy" / "session-9-b"
    older = tmp_path / "autopsy" / "session-1-a"
    own.mkdir(parents=True)
    older.mkdir()
    (own / "mine.txt").write_text("x", encoding="utf-8")
    for name in "abc":
        (older / f"{name}.txt").write_text("x", encoding="utf-8")
    asked: list[str] = []
    monkeypatch.setattr(session_deadline, "HOLDER_FILES", 2)
    monkeypatch.setattr(proctree, "holders", lambda paths: asked.extend(paths) or {})
    session_deadline._holders_text(own, [])
    assert asked == [str(own / "mine.txt"), str(older / "a.txt")]


def test_two_sessions_with_one_pid_have_two_directories(tmp_path):
    """Review of #387, M1: pids are reused, so the session's directory is not named by its pid alone."""
    config = SimpleNamespace(option=SimpleNamespace(numprocesses=None),
                             getoption=lambda name, default=None: str(tmp_path) if name == "aew_hang_dir" else default)
    assert session_deadline.Controller(config, 60.0, 1.0).dir != session_deadline.Controller(config, 60.0, 1.0).dir


def test_stacks_dropped_stay_dropped_so_a_test_that_ends_cannot_put_them_back(tmp_path):
    """Review of #387, m1. The watchdog re-arms them after each test; a deadline's thread has dropped them for good."""
    path = tmp_path / "stacks.txt"
    stacks = session_deadline.Stacks(path, time.monotonic() + 600)
    stacks.arm()
    assert path.exists()
    stacks.drop()
    assert stacks.left() <= 0 and not path.exists()  # empty, so removed
    stacks.arm()
    assert not path.exists()


def test_the_sentinels_longest_path_is_held_inside_the_job_at_five_margins():
    """Review of #387, m2. Two margins pass the older rule here, and five leave no time to upload: 900 + 5 x 70 = 1250,
    so a 21 minute job (1260 s) has 10 s left. It needs the margin at 60 s for the same deadline to pass."""
    found = bounds.nesting_problems(lane(job_min=21, margin=70.0), [])
    assert [p for p in found if "longest path ends the set at 1250s" in p] == found and len(found) == 1, found
    assert bounds.nesting_problems(lane(job_min=21, margin=60.0), []) == []


def test_the_nesting_rule_names_each_broken_link():
    assert bounds.nesting_problems(lane(), []) == []
    assert "not below --session-deadline" in bounds.nesting_problems(lane(test_timeout=900), [])[0]
    assert "before the job's timeout-minutes" in bounds.nesting_problems(lane(deadline=1000), [])[0]
    assert "no --session-deadline" in bounds.nesting_problems(lane(deadline=None), [])[0]
    chat = bounds.Bound("vertical.chat", 1800.0, None, frozenset({"vertical"}))
    found = bounds.nesting_problems(lane(test_timeout=1800, deadline=2400, job_min=45, lane="vertical"), [chat])
    assert found and "bound vertical.chat (1800s) is not below --test-timeout 1800s" in found[0]
    inner = bounds.Bound("inner", 50.0, "outer")
    outer = bounds.Bound("outer", 40.0)
    assert any("not below its enclosing bound outer" in p for p in bounds.nesting_problems(lane(), [inner, outer]))


def test_a_bounded_wait_names_its_bound_and_records_how_it_ended():
    flight_recorder.clear()
    with pytest.raises(bounds.BoundExpired, match="bound test.never"):
        bounds.bounded_wait("test.never", lambda: False, poll_s=0.01)
    assert bounds.bounded_wait("test.soon", lambda: "yes") == "yes"
    assert bounds.bounded_wait("test.gone", lambda: False, gone=lambda: True) is None
    ended = [(e["name"], e["ended"]) for e in flight_recorder.snapshot() if e["kind"] == "wait"]
    assert ended == [("test.never", "timeout"), ("test.soon", "ok"), ("test.gone", "gone")]
    flight_recorder.clear()


def test_a_workflow_loop_repeats_its_pytest_and_folded_commands_are_parsed(tmp_path):
    wf = tmp_path / "w.yml"
    wf.write_text("""jobs:
  a:
    timeout-minutes: 60
    steps:
      - run: >-
          python -m pytest -q --lane fast --test-timeout 600
          --session-deadline 900 --hang-dir "${{ runner.temp }}/h"
      - shell: bash
        run: |
          for i in $(seq 1 10); do
            python -m pytest -q --lane serial --test-timeout 240 \\
              --session-deadline 270 || exit 1
          done
""", encoding="utf-8")
    found = bounds.workflow_lanes(tmp_path)
    assert [(x.lane, x.test_timeout_s, x.deadline_s, x.repeats) for x in found] == [
        ("fast", 600, 900, 1), ("serial", 240, 270, 10)]
    assert found[0].hang_dir == "X/h"


@pytest.mark.skipif(not IS_WINDOWS, reason="the job object is Windows'; Linux's set is the subreaper and start times, "
                                           "tested above with a synthetic table")
def test_a_session_job_lists_exactly_its_members_and_refuses_breakaway():
    code = ("import os, subprocess, sys, time\n"
            f"sys.path.insert(0, {str(Path(proctree.__file__).parent)!r})\n"
            "import proctree\n"
            "job = proctree.Job('aew-test-' + str(os.getpid()))\n"
            "job.assign_self()\n"
            "c = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'], creationflags=0x08000000)\n"
            "try:\n"
            "    subprocess.Popen([sys.executable, '-c', 'pass'], creationflags=0x08000000 | 0x01000000)\n"
            "    print('breakaway allowed')\n"
            "except OSError:\n"
            "    print('breakaway refused')\n"
            "print('members', sorted(job.pids()), 'mine', os.getpid(), c.pid)\n"
            "c.kill()\n")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60,
                         creationflags=subprocess.CREATE_NO_WINDOW)
    assert "breakaway refused" in out.stdout, out.stdout + out.stderr
    line = next(x for x in out.stdout.splitlines() if x.startswith("members"))
    mine = line.split("mine")[1].split()
    assert all(m in line.split("mine")[0] for m in mine), line


@pytest.mark.skipif(not IS_WINDOWS, reason="membership of a job object is Windows'; the cancellation collection's "
                                           "use of it is tested on every platform in test_evidence_states")
def test_a_job_the_lane_named_holds_a_member_by_identity_and_its_name_is_never_joined_twice(tmp_path, monkeypatch):
    name = f"aew-test-holds-{os.getpid()}"
    job = proctree.Job(name, exclusive=True)
    child = None
    try:
        with pytest.raises(FileExistsError):
            proctree.Job(name, exclusive=True)
        code = (f"import sys, time\nsys.path.insert(0, {str(Path(proctree.__file__).parent)!r})\nimport proctree\n"
                f"proctree.Job.open({name!r}).assign_self()\nprint('in', flush=True)\ntime.sleep(30)\n")
        child = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True,
                                 creationflags=subprocess.CREATE_NO_WINDOW)
        assert child.stdout is not None and child.stdout.readline().strip() == "in"
        member = proctree.identity(child.pid)
        assert member is not None and job.holds(member)
        assert not job.holds((member[0], member[1] + 1)), "another start time is another process"
        assert not job.holds(proctree.identity(os.getpid()) or (os.getpid(), 0))
        (tmp_path / "session-job.txt").write_text(name + "\n")
        monkeypatch.setenv(session_deadline.JOB_NAMESPACE_ENV, name)
        with session_deadline.session_job(tmp_path, named_by_lane=True) as opened:
            assert opened is not None and opened.holds(member)
        child.kill()
        child.wait(timeout=30)
        assert not job.holds(member)
    finally:
        if child is not None and child.poll() is None:
            child.kill()
        job.close()


def test_a_job_that_runs_pytest_without_its_absolute_deadline_is_named(tmp_path):
    """Review of #217, M1: the pin names a job whose sessions have no AEW_JOB_DEADLINE, one that sets it after its
    first pytest step, and one whose value does not match its timeout."""
    good = 'echo "AEW_JOB_DEADLINE=$(( $(date +%s) + 960 ))" >> "$GITHUB_ENV"'
    (tmp_path / "w.yml").write_text(f"""jobs:
  none:
    timeout-minutes: 20
    steps:
      - run: python -m pytest -q
  late:
    timeout-minutes: 20
    steps:
      - run: python -m pytest -q
      - shell: bash
        run: '{good}'
  wrong:
    timeout-minutes: 30
    steps:
      - shell: bash
        run: '{good}'
      - run: python -m pytest -q
  right:
    timeout-minutes: 20
    steps:
      - shell: bash
        run: '{good}'
      - run: python -m pytest -q
""", encoding="utf-8")
    found = bounds.job_deadline_problems(tmp_path)
    assert [p.split(":")[0] for p in found] == ["w.yml none", "w.yml late", "w.yml wrong"], found


def test_a_helper_childs_native_crash_names_itself(tmp_path):
    """Review of #217, m5: a child's fatal-error dump (childdiag's ``fatal-<pid>.txt``) is named in the failure, so the
    known faulthandler residual reads as itself, never as an unexplained failure."""
    import autopsy

    assert autopsy.native_crashes(tmp_path) == ""
    (tmp_path / "fatal-41.txt").write_text("", encoding="utf-8")  # armed, nothing happened
    (tmp_path / "fatal-42.txt").write_text("Windows fatal exception: access violation\n\nThread 0x1 ...\n",
                                           encoding="utf-8")
    assert autopsy.native_crashes(tmp_path) == ("fatal-42.txt: Windows fatal exception: access violation "
                                                "(see the file for every thread's stack)")


LINUX_ONLY = pytest.mark.skipif(not sys.platform.startswith("linux"),
                                reason="the session's subreaper and its reaper are Linux's; Windows uses the job")


def _status_with_a_reap_in_the_record_window(own) -> tuple[int, int]:
    """Create a child through ``own``'s wrapper that exits at once, and run a reaper pass while the child is a zombie
    and not yet recorded (the seam, ordered by events). Returns its ``wait()`` status and how many the pass reaped."""
    import threading
    import types

    import session_deadline as sd

    fake = types.SimpleNamespace(spawn=lambda: subprocess.Popen([sys.executable, "-c", "raise SystemExit(3)"]))
    own._wrap(fake, "spawn", lambda proc: proc.pid)
    reaper = sd.Reaper(own)
    passed = threading.Event()

    def seam(pid):
        bounds.bounded_wait("test.child_is_a_zombie", lambda: (proctree.linux_state(pid) or ("",))[0] == "Z")
        threading.Thread(target=lambda: (reaper.poll(), passed.set()), daemon=True).start()
        passed.wait(2)  # unlocked: the pass reaps here; locked: it waits for the recording, after this seam

    own.seam = seam
    proc = fake.spawn()
    status = proc.wait(30)
    passed.wait(30)
    return status, reaper.reaped


@LINUX_ONLY
def test_a_child_that_exits_before_it_is_recorded_keeps_its_exit_status():
    """Review of #217, F1: a child that ends between its creating call's return and its recording was reaped by the
    session's reaper, and ``wait()`` then said 0. Creation and recording are now one step for the reaper (its lock).
    Differential, in one test: without the lock the same sequence loses the status."""
    import contextlib

    import session_deadline as sd

    assert _status_with_a_reap_in_the_record_window(sd.OwnChildren()) == (3, 0)
    unlocked = sd.OwnChildren()
    unlocked.lock = contextlib.nullcontext()  # the earlier code: nothing holds the reaper off
    status, reaped = _status_with_a_reap_in_the_record_window(unlocked)
    assert reaped >= 1 and status != 3, (status, reaped)


@LINUX_ONLY
def test_the_reaper_refuses_to_start_where_it_cannot_record_this_processs_children(monkeypatch):
    """Review of #217, F2: a Python whose ``subprocess`` path is not where the wrapper looks makes the session refuse,
    loudly and before wrapping anything, instead of reaping every child a test starts."""
    import session_deadline as sd

    fork = os.fork
    monkeypatch.delattr(subprocess, "_fork_exec")
    with pytest.raises(RuntimeError, match="subprocess._fork_exec not found"):
        sd.OwnChildren().install()
    assert os.fork is fork  # nothing was wrapped


def _child_can_take_the_lock(own) -> bool:
    """Fork while another thread holds ``own.lock``; the child reports whether it can take the lock (bounded)."""
    import threading

    held, release = threading.Event(), threading.Event()

    def hold():
        with own.lock:
            held.set()
            release.wait(30)  # bounded

    holder = threading.Thread(target=hold, daemon=True)
    holder.start()
    assert held.wait(30)
    try:
        pid = os.fork()
        if pid == 0:  # the child: one thread, the holder's ownership copied
            os._exit(0 if own.lock.acquire(timeout=3) else 1)
        _, status = os.waitpid(pid, 0)
        return os.waitstatus_to_exitcode(status) == 0
    finally:
        release.set()
        holder.join(30)


@LINUX_ONLY
def test_a_forked_child_never_inherits_the_reapers_lock_held():
    """Review of #217 at 9dc585a (hardening): a fork while another thread holds the record's lock would leave it held
    forever in the child, so the child's next creating call would hang. ``os.register_at_fork`` gives the child a
    fresh lock. Differential, in one test: without the reset the child cannot take the lock."""
    import session_deadline as sd

    assert _child_can_take_the_lock(sd.OwnChildren())
    inherited = sd.OwnChildren()
    inherited.reset_in_child = False
    assert not _child_can_take_the_lock(inherited)


def test_a_job_whose_timeout_does_not_carry_the_clearance_is_named(tmp_path):
    """G3a: a job with a deadline step whose timeout is less (or other) than its timeout before G3a plus the session
    deadline's clearance is named, and so is one with no recorded value; the right one is not."""
    step = 'echo "AEW_JOB_DEADLINE=$(( $(date +%s) + 960 ))" >> "$GITHUB_ENV"'
    (tmp_path / "w.yml").write_text(f"""jobs:
  short:
    timeout-minutes: 20
    steps:
      - shell: bash
        run: '{step}'
  right:
    timeout-minutes: 24
    steps:
      - shell: bash
        run: '{step}'
  unrecorded:
    timeout-minutes: 24
    steps:
      - shell: bash
        run: '{step}'
  no_deadline:
    timeout-minutes: 5
    steps:
      - run: echo hello
""", encoding="utf-8")
    found = bounds.restored_timeout_problems(tmp_path, {"w.yml": {"short": 20, "right": 20}})
    assert [p.split(":")[0] for p in found] == ["w.yml short", "w.yml unrecorded"], found
    assert "it would lose test time" in found[0]
    # a stale row: its job is gone, or no longer sets a deadline step (review of #217 at c2685a4)
    stale = bounds.restored_timeout_problems(tmp_path, {"w.yml": {"short": 20, "right": 20, "unrecorded": 20,
                                                                   "gone": 30, "no_deadline": 5}})
    assert [p.split(":")[0] for p in stale] == ["w.yml short", "w.yml gone", "w.yml no_deadline"], stale
    assert "no such job" in stale[1] and "sets no AEW_JOB_DEADLINE" in stale[2]


# ------------------------------------------------------------------------- what the sentinel says, whatever the load
# The end-to-end tests (tests/integration/test_hang_autopsy.py) hold that a session is ended, by real processes under
# 1 s margins. What the sentinel writes as it ends one is here, with nothing to race and no process to end: a margin
# nothing reaches, an empty snapshot and no job.


def _sentinel(tmp_path: Path, *, margin: float = 600.0) -> session_deadline.Sentinel:
    me = proctree.identity(os.getpid())
    assert me is not None
    session = tmp_path / "hangs" / "autopsy" / "session-1-ab"
    session.mkdir(parents=True)
    return session_deadline.Sentinel({"deadline_wall": time.time() + 3600, "margin": margin, "controller": list(me),
                                      "dir": str(session), "job": None,
                                      "after_finish_file": str(tmp_path / "outside.txt")})


def test_the_backstop_says_what_it_did(tmp_path, monkeypatch):
    sentinel = _sentinel(tmp_path)
    exits = []
    monkeypatch.setattr(session_deadline.os, "_exit", exits.append)
    sentinel.backstop_at = time.monotonic() - 1
    sentinel._backstop()
    assert exits == [0]
    said = (sentinel.dir / "sentinel-backstop.txt").read_text(encoding="utf-8")
    assert "had not ended the session by its time" in said and "ended 0 of 0 matching members" in said


def test_a_sentinel_acting_at_the_deadline_says_so_and_records_the_set_it_ended(tmp_path, monkeypatch):
    sentinel = _sentinel(tmp_path)
    monkeypatch.setattr(session_deadline.Sentinel, "_backstop", lambda self: None)
    # The set stays empty: the "controller" is this test's own process, which must not be ended.
    monkeypatch.setattr(session_deadline.Sentinel, "refresh", lambda self: None)
    sentinel.act_mono = time.monotonic() - 1
    assert sentinel.run() == 0
    assert "written by the sentinel" in (sentinel.dir / "session-deadline.txt").read_text(encoding="utf-8")
    assert (sentinel.dir / "sentinel-processes-deadline.txt").exists()
    assert "(deadline)" in (sentinel.dir / "sentinel-log.txt").read_text(encoding="utf-8")


def test_a_child_reparented_as_the_controller_exits_mid_refresh_is_still_ended(tmp_path, monkeypatch):
    """Main's runs 42720386402 and 42726170238: the controller exits right after writing `session-finished`, between
    the last refresh's look at it and its read of the table. The read then has the controller (a zombie its launcher
    has not reaped) and the child re-parented away from it, and a refresh that replaced the set dropped the child, so
    nothing ended it and it held the step's output. Forced here with a fake table: no real process is read or ended."""
    sentinel = _sentinel(tmp_path, margin=0.05)
    controller = proctree.Proc(4_000_001, 10, 500, cmdline="python -m pytest")
    child = proctree.Proc(4_000_002, controller.pid, 600, cmdline="python -c import time; time.sleep(120)")
    sentinel.controller = controller.identity
    live = {controller.identity, child.identity}
    tables = iter([[controller, child], [controller, child],  # a refresh while the session runs
                   # `after_finish`'s refresh: alive at its check, then gone (unreaped) and its child re-parented
                   [controller, proctree.Proc(child.pid, 1, child.start, cmdline=child.cmdline)]])
    last: list[list[proctree.Proc]] = []

    def table() -> list[proctree.Proc]:
        last[:] = [next(tables, last[0] if last else [])]
        return last[0]

    def same(ident: tuple[int, int]) -> bool:
        if ident == controller.identity and last and last[0][1].ppid == 1:
            live.discard(controller.identity)  # by the read of the third table, the controller has exited
        return ident in live

    ended = []
    monkeypatch.setattr(proctree, "table", table)
    monkeypatch.setattr(proctree, "same", same)
    monkeypatch.setattr(proctree, "end", lambda ident: ended.append(ident) or live.discard(ident) or True)
    sentinel.refresh()
    assert child.identity in {p.identity for p in sentinel.snapshot}, "the set while the session ran"
    assert sentinel.after_finish() == 0
    assert ended == [child.identity], "the child holding the step's output is ended"
    assert str(child.pid) in (sentinel.dir / f"{session_deadline.LEFT_RUNNING}.txt").read_text(encoding="utf-8")


def test_a_stuck_controllers_stacks_are_in_the_folder_before_the_set_is_ended(tmp_path, monkeypatch):
    """Review of #392, m3: the ending may hang, or end what's holding the file, so they come first."""
    sentinel = _sentinel(tmp_path, margin=0.01)  # the "controller" is this process, so it never exits in time
    recorded = 'Thread 123:\n  File "tests/unit/test_wait.py", line 1 in test_wait\n'
    sentinel.after_finish_file.write_text(recorded, encoding="utf-8")
    monkeypatch.setattr(session_deadline.Sentinel, "refresh", lambda self: None)
    seen = []

    def end_set(self: session_deadline.Sentinel, why: str) -> None:
        seen.append((why, (self.dir / session_deadline.AFTER_FINISH_STACKS).read_text(encoding="utf-8")))

    monkeypatch.setattr(session_deadline.Sentinel, "end_set", end_set)
    assert sentinel.after_finish() == 0
    assert seen == [("after-finish", recorded)]
    assert "the session finished, but" in (sentinel.dir / "stuck-after-finish.txt").read_text(encoding="utf-8")
