"""`aew status` shows the Lead's wakes (steering design r4 §1): a wake that never lands is visible to the operator."""

from __future__ import annotations

import json
import threading
import time
from types import SimpleNamespace

import bounds
import pytest
from conftest import IS_WINDOWS

from aew.errors import IntegrityError
from aew.harness import contract as K
from aew.harness import progress as P
from aew.harness import runlog
from aew.harness import wake_queue as Q


def _plant_outstanding_wake(project) -> None:
    path = project.root / ".aew" / Q.WAKES_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema": Q.SCHEMA, "marks": {"run-1": {}},
                                "wake": {"id": "wake-1", "phase": Q.PENDING, "why": ["out_of_scope"]}}),
                    encoding="utf-8", newline="\n")


def test_status_shows_an_outstanding_wake_and_says_nothing_before_any(project, monkeypatch):
    _wakes_are_posted_on_this_platform(monkeypatch)
    engine = _engine_of(project)
    report = engine.status()
    assert "lead_wakes" not in report
    assert "Lead wakes" not in engine.render_status(report)
    _plant_outstanding_wake(project)
    report = engine.status()
    assert report["lead_wakes"]["outstanding"] == {"id": "wake-1", "phase": Q.PENDING, "why": ["out_of_scope"]}
    text = engine.render_status(report)
    assert "Lead wakes: watching run-1; none posted yet; no broker is posting them" in text
    assert "! outstanding wake wake-1: pending (out_of_scope)" in text


def _wakes_are_posted_on_this_platform(monkeypatch) -> None:
    """Windows is a declared gap (test_lead_wake). Only the switch's own reading of the platform: patching
    `sys.platform` itself sends the whole engine down its POSIX paths on Windows."""
    from aew.policy import execution as X

    monkeypatch.setattr(X, "sys", SimpleNamespace(platform="linux"))


def _wakes_do_not_post_on_this_platform(monkeypatch) -> None:
    from aew.policy import execution as X

    monkeypatch.setattr(X, "sys", SimpleNamespace(platform="win32"))


@pytest.mark.parametrize("has_queue", [False, True], ids=["no_queue", "outstanding_wake"])
def test_status_says_no_wakes_post_on_this_route(project, monkeypatch, has_queue):
    _wakes_do_not_post_on_this_platform(monkeypatch)
    if has_queue:
        _plant_outstanding_wake(project)

    engine = _engine_of(project)
    report = engine.status()
    text = engine.render_status(report)
    assert report["lead_wakes"] == {"posts_here": False}
    assert Q.NO_WAKE_LINE in text.splitlines()
    assert "Lead wakes: watching" not in text
    assert "! outstanding wake" not in text


@pytest.mark.parametrize("has_queue", [False, True], ids=["no_queue", "outstanding_wake"])
@pytest.mark.parametrize("route", [_wakes_do_not_post_on_this_platform, _wakes_are_posted_on_this_platform])
def test_status_shows_off_on_a_no_wake_route(project, monkeypatch, route, has_queue):
    route(monkeypatch)
    if has_queue:
        _plant_outstanding_wake(project)
    _write_wakes_off(project)
    project.adopt_policy()

    engine = _engine_of(project)
    report = engine.status()
    text = engine.render_status(report)
    assert report["lead_wakes"] == {"off": True}
    assert 'Lead wakes: off, by `lead.push_wake: "off"` in the execution policy' in text.splitlines()
    assert Q.NO_WAKE_LINE not in text
    assert "Lead wakes: watching" not in text
    assert "! outstanding wake" not in text


@pytest.mark.parametrize("route", [_wakes_do_not_post_on_this_platform, _wakes_are_posted_on_this_platform])
def test_unadopted_policy_edit_blocks_posting_but_retains_a_held_wake(project, monkeypatch, route):
    route(monkeypatch)
    _write_wakes_off(project)

    engine = _engine_of(project)
    with pytest.raises(IntegrityError, match="modified outside AEW"):
        engine.execution_policy()
    report = engine.status()
    assert report["lead_wakes"] == {"posts_here": False}
    assert Q.NO_WAKE_LINE in engine.render_status(report).splitlines()
    _plant_outstanding_wake(project)
    report = engine.status()
    assert report["lead_wakes"]["outstanding"]["id"] == "wake-1"
    assert "! outstanding wake wake-1: pending (out_of_scope)" in engine.render_status(report)


def test_status_shows_the_dead_broker_and_its_outstanding_wake(project, monkeypatch):
    import subprocess
    import sys

    from aew.harness import broker_liveness
    from aew.harness.lead_broker import POLL_S

    _wakes_are_posted_on_this_platform(monkeypatch)
    _plant_outstanding_wake(project)
    engine = _engine_of(project)
    generation = int(engine.store.current()["lead"]["generation"])
    root = project.root / ".aew"
    Q.mark_serving(root, generation)
    beat = broker_liveness.Beat(root, generation=generation, poll_s=POLL_S, wedge_after_s=62)
    beat.start()
    try:
        assert engine.status()["lead_wakes"]["broker_posting"] is True
    finally:
        beat.close()

    # A short-lived process leaves a real heartbeat behind without writing a clean close.
    child = ("from pathlib import Path; import sys; from aew.harness.broker_liveness import Beat; "
             "Beat(Path(sys.argv[1]), generation=int(sys.argv[2]), poll_s=30, wedge_after_s=62).start()")
    subprocess.run([sys.executable, "-B", "-c", child, str(root), str(generation)], check=True,
                   timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    record = broker_liveness.read(root)
    verdict = broker_liveness.judge(record, generation=generation, poll_s=POLL_S)
    assert verdict is not None and verdict.reason == "crash"
    report = engine.status()
    text = engine.render_status(report)
    assert report["lead_wakes"]["broker_posting"] is False
    assert "no broker is posting them" in text
    assert "! outstanding wake wake-1: pending (out_of_scope)" in text


@pytest.mark.skipif(not IS_WINDOWS, reason="requires the Windows status CLI route")
def test_windows_status_cli_says_no_wakes_post_on_this_route(project):
    for has_queue in (False, True):
        if has_queue:
            _plant_outstanding_wake(project)
        text = project.aew("status")
        assert text.returncode == 0, text.stderr
        assert Q.NO_WAKE_LINE in text.stdout.splitlines()
        assert "Lead wakes: watching" not in text.stdout
        assert "! outstanding wake" not in text.stdout
        assert project.ok("status", "--json")["lead_wakes"] == {"posts_here": False}


@pytest.mark.skipif(IS_WINDOWS, reason="requires the native posting route")
def test_linux_status_cli_shows_a_held_wake_only_after_it_exists(project):
    before = project.aew("status")
    assert before.returncode == 0, before.stderr
    assert "Lead wakes" not in before.stdout
    assert "lead_wakes" not in project.ok("status", "--json")
    _plant_outstanding_wake(project)
    after = project.aew("status")
    assert after.returncode == 0, after.stderr
    assert "Lead wakes: watching run-1; none posted yet; no broker is posting them" in after.stdout
    assert "! outstanding wake wake-1: pending (out_of_scope)" in after.stdout
    assert project.ok("status", "--json")["lead_wakes"]["outstanding"]["id"] == "wake-1"


def _next_after_launch(project) -> str:
    from aew.engine.api import Engine

    engine = Engine.discover(project.root)
    return engine._harness._wait_on(["run-1"])


def test_a_lead_is_told_to_end_its_turn_only_while_a_wake_would_reach_it(project, monkeypatch):
    """The fallback (steering design r4 §1): the switch off, or no broker posting, and the Lead waits with
    `harness_wait`. A crashed broker's mark doesn't count: its liveness record says it is gone."""
    from aew.harness import broker_liveness
    from aew.policy import execution as X

    _wakes_are_posted_on_this_platform(monkeypatch)
    assert _next_after_launch(project) == K.no_broker_step(["run-1"], messaging=True)
    assert "no broker is posting wakes here" in _next_after_launch(project)
    monkeypatch.setattr(X, "push_wake", lambda policy: X.PUSH_WAKE_OFF)
    assert _next_after_launch(project).startswith("wait on run-1 with `harness_wait`")  # off: no fallback to explain
    monkeypatch.setattr(X, "push_wake", lambda policy: X.PUSH_WAKE_ON)
    from aew.engine.api import Engine

    generation = int(Engine.discover(project.root).store.current()["lead"]["generation"])
    Q.mark_serving(project.root / ".aew", generation)
    monkeypatch.setattr(broker_liveness, "read", lambda root: {"generation": generation})
    monkeypatch.setattr(broker_liveness, "judge", lambda record, **kw: None)
    assert _next_after_launch(project).startswith("end your turn: AEW wakes you when run-1")
    text = "\n".join(Q.render({"broker_posting": True}))
    assert "the broker posts them" in text and '`lead.push_wake: "off"`' in text  # the off switch, where it's read
    monkeypatch.setattr(X, "push_wake", lambda policy: X.PUSH_WAKE_OFF)
    assert _next_after_launch(project).startswith("wait on run-1")  # a broker posts, and the switch says off
    monkeypatch.setattr(X, "push_wake", lambda policy: X.PUSH_WAKE_ON)
    assert Q.status(project.root / ".aew", generation=generation) is None  # no wake was ever recorded
    monkeypatch.setattr(broker_liveness, "judge", lambda record, **kw: object())  # crashed, stale or closed
    assert _next_after_launch(project) == K.no_broker_step(["run-1"], messaging=True)


def _engine_of(project):
    from aew.engine.api import Engine

    return Engine.discover(project.root)


def test_a_project_that_names_no_lead_key_has_wakes_on_after_an_upgrade(project, monkeypatch):
    """The migration (steering PR 3): `aew init` never wrote the key, so this is every existing project. Its digests
    are the goldens' (test_coordination_store), and its Lead is told of wakes and gets a poster."""
    from aew.harness.opencode import lead as L
    from aew.harness.opencode import projection as P
    from aew.policy import execution as X

    _wakes_are_posted_on_this_platform(monkeypatch)
    engine = _engine_of(project)
    policy = engine.execution_policy()[0]
    assert "lead" not in (policy or {})
    switches = engine.configuration("execution")["controls"]["switches"]
    [published] = [s for s in switches if s["path"] == "/lead/push_wake"]
    assert published["default"] == X.PUSH_WAKE_ON  # what the operator's view reports for a switch that's on
    assert X.push_wake(policy) == X.PUSH_WAKE_ON and L.pushes_wakes(engine) is True
    assert L.lead_poster(policy, "password", unix="socket") is not None
    assert Q.HEADER in P.lead_config(push_wake=L.pushes_wakes(engine))["agents"][P.LEAD_AGENT]["system"]


def test_a_project_with_a_typed_off_stays_off_and_keeps_the_wait(project, monkeypatch):
    from aew.harness.opencode import lead as L
    from aew.harness.opencode import projection as P
    from aew.policy import execution as X

    _wakes_are_posted_on_this_platform(monkeypatch)
    path = project.root / ".aew" / X.REL_PATH
    path.write_bytes(path.read_bytes().rstrip(b"\n") + b'\nlead:\n  push_wake: "off"\n')
    project.adopt_policy()
    engine = _engine_of(project)
    policy = engine.execution_policy()[0]
    assert X.push_wake(policy) == X.PUSH_WAKE_OFF and L.pushes_wakes(engine) is False
    assert L.lead_poster(policy, "password", unix="socket") is None
    assert engine._harness._wait_on(["run-1"]) == K.wait_step(["run-1"], messaging=True)
    system = P.lead_config(push_wake=L.pushes_wakes(engine))["agents"][P.LEAD_AGENT]["system"]
    assert Q.HEADER not in system and "do not end your turn" in system


def test_a_mark_from_another_generations_broker_says_nothing_of_this_one(project, monkeypatch):
    """A crash leaves its mark, and the record is the next broker's, which judge passes as another generation's."""
    from aew.harness import broker_liveness

    root = project.root / ".aew"
    Q.mark_serving(root, 3)
    monkeypatch.setattr(broker_liveness, "read", lambda r: {"generation": 4})
    monkeypatch.setattr(broker_liveness, "judge", lambda record, **kw: None)
    assert Q.some_broker_posts(root) is False


class _Poster:
    """A poster whose server keeps failing: the session goes on, and the status line says so."""

    def __init__(self) -> None:
        self.asked = threading.Event()

    def new_id(self) -> str:
        return "msg_1"

    def busy(self) -> bool:
        return True

    def post(self, wake_id: str, text: str) -> str:
        raise AssertionError("nothing to post")

    def landed(self, wake_id: str) -> str:
        self.asked.set()
        raise OSError("the server hiccuped")


def test_the_brokers_wake_thread_survives_a_failing_pass_and_clears_its_mark_on_close(project):
    from aew.engine.api import Engine
    from aew.harness.lead_broker import LeadBroker

    root = project.root / ".aew"
    path = root / Q.WAKES_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema": Q.SCHEMA, "wake": {"id": "msg_1", "phase": Q.POSTED, "why": ["quiet"],
                                                             "runs": {}}}), encoding="utf-8", newline="\n")
    engine = Engine.discover(project.root)
    broker = LeadBroker(engine, project.token)
    poster = _Poster()
    broker.start()
    try:
        broker.start_wakes(poster)
        assert Q.serving(root) == broker.generation
        assert poster.asked.wait(30)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and not (Q.status(root) or {}).get("last_failure"):
            time.sleep(0.1)
        assert Q.status(root)["last_failure"]["why"] == "OSError: the server hiccuped"
        assert broker._wakes.is_alive()
    finally:
        broker.close()
    assert Q.serving(root) is None and not broker._wakes.is_alive()


def _a_broker_posting_wakes(project):
    from aew.engine.api import Engine
    from aew.harness.lead_broker import LeadBroker

    broker = LeadBroker(Engine.discover(project.root), project.token)
    broker.start()
    try:
        broker.start_wakes(_Poster())
    except BaseException:
        broker.close()
        raise
    assert Q.serving(project.root / ".aew") == broker.generation
    return broker


def test_a_broker_close_clears_its_mark_while_a_reader_holds_it(project):
    """A reader holding the serving mark refuses its removal on Windows (main push run 45941273545, job 140316044983):
    the close waits it out, and the mark is gone once the close returns."""
    from windows_sharing import held_by_a_reader

    root = project.root / ".aew"
    broker = _a_broker_posting_wakes(project)
    try:
        with held_by_a_reader(root / Q.SERVING_REL):
            broker.close()
    except BaseException:
        broker.close()  # only on a failure: a second close would clear the mark the test looks at
        raise
    assert Q.serving(root) is None and not broker._wakes.is_alive() and broker.server.closed


def test_a_reader_that_outlasts_the_wait_never_stops_a_broker_close(project, capsys):
    """The close finishes all the same, the bridge and the liveness record included, and the mark it leaves posts
    nothing: the closed record says no broker is there."""
    from windows_sharing import held_by_a_reader

    from aew.harness import broker_liveness

    root = project.root / ".aew"
    broker = _a_broker_posting_wakes(project)
    try:
        with held_by_a_reader(root / Q.SERVING_REL, release_after=None):
            broker.close()
    except BaseException:
        broker.close()  # only on a failure: a second close would clear the mark the test looks at
        raise
    assert broker.server.closed and not broker._wakes.is_alive()
    assert Q.serving(root) == broker.generation and "could not remove its wake mark" in capsys.readouterr().err
    record = broker_liveness.read(root)
    assert isinstance(record, dict) and record.get("closed_at") is not None
    assert Q.some_broker_posts(root) is False


class _CountingPoster(_Poster):
    """A poster that takes every wake and counts it: nothing is ever busy, and each wake lands."""

    def __init__(self) -> None:
        super().__init__()
        self.posts: list[str] = []

    def busy(self) -> bool:
        return False

    def landed(self, wake_id: str) -> str:
        return Q.DELIVERED

    def post(self, wake_id: str, text: str) -> str:
        self.posts.append(text)
        return "ses_1"


def _a_run_with_news(root, monkeypatch) -> None:
    """A live run the queue watches, with a trigger waiting to be told."""
    run = "run-seed"
    monkeypatch.setattr(Q, "live_runs", lambda state: [Q.Watched(run, "T-seed", "implementer", "now")])
    directory = runlog.run_dir(root, run)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / runlog.RECORD).write_text(json.dumps({"status": K.RUNNING}), encoding="utf-8")
    runlog.beat(directory)
    (directory / runlog.PROGRESS_FILE).write_text(json.dumps({
        "schema": P.SCHEMA, "run": run, "state": P.WORKING, "steps": 3, "out_of_scope": ["src/b/x.py"],
        "red_commands": [], "counts": {"steps": 3, "files": 1, "commands": 1, "tests": 0, "triggers": 1},
        "since_last_wake": {"suppressed": {}},
        "triggers": [{"seq": 1, "why": K.OUT_OF_SCOPE, "path": "src/b/x.py"}]}), encoding="utf-8")


def test_a_switch_turned_off_mid_session_stops_the_posts_and_on_again_resumes_them(project, monkeypatch):
    """Read each pass (the review's note for PR 3): the mark goes, so `aew status` and the Lead's next step agree."""
    from aew.harness.lead_broker import POLL_S, LeadBroker
    from aew.policy import execution as X

    root = project.root / ".aew"
    engine = _engine_of(project)
    broker = LeadBroker(engine, project.token)
    state = {"switch": X.PUSH_WAKE_ON}
    monkeypatch.setattr(X, "push_wake", lambda policy: state["switch"])
    broker.start()
    try:
        poster = _CountingPoster()
        broker.start_wakes(poster)

        assert Q.serving(root) == broker.generation
        state["switch"] = X.PUSH_WAKE_OFF
        bounds.until(lambda: Q.serving(root) is None, "wait.chain", "the serving mark cleared")
        _a_run_with_news(root, monkeypatch)
        time.sleep(3 * POLL_S)  # passes that would have posted it
        assert poster.posts == []
        state["switch"] = X.PUSH_WAKE_ON
        bounds.until(lambda: Q.serving(root) == broker.generation, "wait.chain", "the serving mark set again")
        bounds.until(lambda: len(poster.posts) == 1, "wait.chain", "the held wake posted")
    finally:
        broker.close()


def test_an_edit_not_yet_adopted_is_no_broker_posting_and_a_wait_doesnt_say_end_your_turn(project):
    """Every pass fails on a policy that doesn't match its pin, so nothing may say a wake will come (review, m7)."""
    from aew.harness.lead_broker import LeadBroker
    from aew.policy import execution as X

    root = project.root / ".aew"
    broker = LeadBroker(_engine_of(project), project.token)
    broker.start()
    try:
        broker.start_wakes(_CountingPoster())
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and not Q.some_broker_posts(root):
            time.sleep(0.05)
        assert Q.some_broker_posts(root)
        path = root / X.REL_PATH
        path.write_bytes(path.read_bytes().rstrip(b"\n") + b'\nlead:\n  push_wake: "off"\n')
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and Q.serving(root) is not None:
            time.sleep(0.05)
        assert Q.serving(root) is None and Q.some_broker_posts(root) is False
    finally:
        broker.close()


@pytest.mark.skipif(not IS_WINDOWS, reason="requires Windows handle sharing")
def test_a_held_liveness_record_does_not_make_a_live_broker_look_absent(tmp_path, caplog):
    from windows_sharing import blocked_read

    path = _live_broker_record(tmp_path)
    with blocked_read(path):
        assert Q.some_broker_posts(tmp_path) is True
    with blocked_read(path, replace_gap=True):
        assert Q.some_broker_posts(tmp_path) is True
    with blocked_read(path, release=False):
        assert Q.some_broker_posts(tmp_path) is None
    assert "broker_liveness_unreadable" in caplog.text


def _live_broker_record(tmp_path):
    import os

    from aew.harness import broker_liveness, procs

    generation = 7
    Q.mark_serving(tmp_path, generation)
    now = time.time()
    broker_liveness.write(tmp_path, {
        "schema": broker_liveness.SCHEMA, "pid": os.getpid(), "start_id": procs.start_id(os.getpid()),
        "generation": generation, "beat_at": now, "watchdog_tick_at": now, "wedge_after_s": 30,
    })
    return broker_liveness.path(tmp_path)


@pytest.mark.skipif(not IS_WINDOWS, reason="requires Windows handle sharing")
def test_an_unreadable_serving_mark_is_unknown_and_is_not_removed(tmp_path, caplog):
    from windows_sharing import blocked_read

    _live_broker_record(tmp_path)
    marker = tmp_path / Q.SERVING_REL
    with blocked_read(marker):
        assert Q.some_broker_posts(tmp_path) is True
    with blocked_read(marker, release=False):
        assert Q.some_broker_posts(tmp_path) is None
        assert Q.broker_posts(tmp_path, 7) is None
        Q.clear_serving(tmp_path, 7)
        assert marker.is_file()
    assert "broker_serving_unreadable" in caplog.text


@pytest.mark.skipif(not IS_WINDOWS, reason="requires Windows handle sharing")
def test_a_clean_broker_close_waits_out_a_held_liveness_record(tmp_path):
    from windows_sharing import blocked_read

    from aew.engine.store import READ_RETRIES
    from aew.harness.broker_liveness import Beat, path, read

    beat = Beat(tmp_path, generation=7, poll_s=1, wedge_after_s=30)
    beat._write(None)
    with blocked_read(path(tmp_path), release_after=READ_RETRIES):
        beat.close()
    closed = read(tmp_path)
    assert isinstance(closed, dict) and closed["closed_at"] is not None


def test_broker_posting_does_not_age_its_snapshot_during_the_process_identity_check(project, monkeypatch):
    """A delayed identity check must not compare an earlier heartbeat snapshot with a later clock."""
    from notifier import Clock, Steps

    from aew.harness import broker_liveness, operator_client
    from aew.harness.lead_broker import POLL_S

    root = project.root / ".aew"
    generation = _engine_of(project).lead_show()["generation"]
    clock = Clock()
    beat = broker_liveness.Beat(root, generation=generation, poll_s=POLL_S, wedge_after_s=62.0,
                                clock=clock, idle=Steps)
    beat.start()
    Q.mark_serving(root, generation)
    same_process = operator_client.same_process
    monkeypatch.setattr(Q, "time", SimpleNamespace(time=clock), raising=False)
    monkeypatch.setattr(broker_liveness, "time", SimpleNamespace(time=clock))
    checked = []

    def delayed_identity(record):
        alive = same_process(record)  # the actual host's process check, including Windows' native checks
        checked.append(alive)
        clock.advance(3 * POLL_S)  # force preemption/slow identity observation without sleeping or retries
        return alive

    monkeypatch.setattr(operator_client, "same_process", delayed_identity)
    try:
        assert Q.some_broker_posts(root)
        assert checked == [True]
        # At the next observation the unchanged record really is stale; the threshold is not widened.
        monkeypatch.setattr(operator_client, "same_process", same_process)
        assert Q.some_broker_posts(root) is False
    finally:
        beat.close()
        Q.clear_serving(root, generation)


def _write_wakes_off(project) -> None:
    from aew.policy import execution as X

    path = project.root / ".aew" / X.REL_PATH
    path.write_bytes(path.read_bytes().rstrip(b"\n") + b'\nlead:\n  push_wake: "off"\n')


def test_a_project_with_wakes_off_shows_only_that_and_no_stale_wake(project, monkeypatch):
    """Nothing runs the queue with the switch off, so what it last held isn't an alarm (review, m8)."""
    _wakes_are_posted_on_this_platform(monkeypatch)
    engine = _engine_of(project)
    root = project.root / ".aew"
    queue = root / Q.WAKES_REL
    queue.parent.mkdir(parents=True, exist_ok=True)
    queue.write_text(json.dumps({"schema": Q.SCHEMA, "marks": {"run-1": {}},
                                 "wake": {"id": "wake-1", "phase": Q.POSTED, "why": ["quiet"]}}),
                     encoding="utf-8", newline="\n")
    assert "! outstanding wake" in engine.render_status(engine.status())
    _write_wakes_off(project)
    project.adopt_policy()
    text = engine.render_status(engine.status())
    assert 'Lead wakes: off, by `lead.push_wake: "off"`' in text and "outstanding wake" not in text


def test_a_real_takeover_ends_the_old_brokers_wake_thread_and_its_close_leaves_the_new_mark(project, monkeypatch):
    """The seat is taken through the engine, as `aew lead takeover` takes it. A superseded session must spend no more
    turns, and its exit must not tell the new Lead that no broker posts."""
    from notifier import takeover

    from aew.engine.api import Engine
    from aew.harness.lead_broker import POLL_S, LeadBroker

    root = project.root / ".aew"
    poster = _Poster()
    broker = LeadBroker(Engine.discover(project.root), project.token)
    broker.start()
    try:
        broker.start_wakes(poster)
        generation = broker.generation
        takeover(project, monkeypatch)
        broker._wakes.join(POLL_S * 20)
        assert not broker._wakes.is_alive(), "still posting into a session that lost the seat"
        Q.mark_serving(root, generation + 1)  # the new session's broker
    finally:
        broker.close()
    assert Q.serving(root) == generation + 1
