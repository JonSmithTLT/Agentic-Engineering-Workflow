"""The live meter's reader seam (``aew.harness.usage_live``): the meter owns the sample, its state and the progress
digest, and a harness adapter's reader fills them. OpenCode's reader polls its server (``test_usage_live.py`` drives it
against the fake server and probe P1's cases); a harness that pushes its usage feeds a ``PushReader``, driven here by a
fake adapter. The progress digest takes neutral observations; OpenCode's messages are read into them by
``aew.harness.opencode.observations``."""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any

import pytest

from aew import schemas
from aew.harness import progress as P
from aew.harness import runlog
from aew.harness import usage as U
from aew.harness import usage_live as L
from aew.harness.opencode.observations import observation

ROOT = Path(__file__).resolve().parents[2]
MODEL = ("openai", "gpt-6.1", None)
VERSION = "0.9.1"
DISJOINT = {VERSION: {"openai": "disjoint"}}  # the fake harness's semantics table, pinned to its version


def tokens(i: int = 0, o: int = 0) -> dict[str, int]:
    return {"input": i, "output": o, "reasoning": 0, "cache_read": 0, "cache_write": 0}


def valid(sample: dict[str, Any] | None) -> dict[str, Any]:
    assert sample is not None
    schemas.validate("usage-live", sample, source="live sample")
    assert U.serialized_size(sample) <= L.MAX_SAMPLE_BYTES
    return sample


def meter(tmp_path: Path, reader: L.Reader, *, tracker: P.Tracker | None = None) -> L.Meter:
    return L.Meter(reader, source={"kind": "run", "id": "R-1"}, version=VERSION, semantics_table=DISJOINT, s_pot=1,
                   state_path=tmp_path / "state.json", live_path=tmp_path / runlog.LIVE_FILE, main_session="s-main",
                   pinned_model=MODEL, progress=tracker,
                   progress_path=tmp_path / runlog.PROGRESS_FILE if tracker is not None else None)


def call(i: int, o: int, *, created: float = 1000.0, observation: P.Observation | None = None) -> L.Call:
    return L.Call(kind="assistant", tokens=tokens(i, o), model=MODEL, cost=0.0, created_ms=created,
                  completed_ms=created + 250.0, observation=observation)


def test_a_push_fed_meter_writes_the_sample_a_polled_one_writes(tmp_path: Path):
    """A fake adapter's pushed totals and calls make a valid ``aew/usage-live/v1`` sample, named for its harness, with
    the figure ``max(totals, counted calls)`` and the call statistics the polled reader gives."""
    reader = L.PushReader("fakeharness")
    m = meter(tmp_path, reader)
    assert m.poll() is None  # not connected: nothing to read, and no sample made up
    reader.connect(VERSION)
    reader.call("s-main", call(100, 10))
    reader.call("s-main", call(50, 5, created=2000.0))
    reader.totals("s-main", L.Totals(tokens=tokens(200, 15), model=MODEL))
    reader.active(["s-main"])
    sample = valid(m.poll())
    assert sample["harness"] == {"name": "fakeharness", "version": VERSION}
    assert sample["steps"] == 2 and sample["in_flight"] == 1 and sample["d_min_s"] == 0.25
    assert sample["tokens"]["input"] == 200 and sample["tokens"]["output"] == 15  # the totals hold more than the calls
    assert sample["max_step_tokens"]["input"] == 100
    assert sample["token_semantics"] == "disjoint"
    assert json.loads((tmp_path / runlog.LIVE_FILE).read_text(encoding="utf-8")) == sample


def test_a_pushed_call_counts_once_when_a_read_is_never_committed(tmp_path: Path):
    """A read that is never committed changes nothing: the next read counts the same calls once,
    and a call the meter committed is forgotten by the reader."""
    reader = L.PushReader("fakeharness")
    m = meter(tmp_path, reader)
    reader.connect(VERSION)
    reader.call("s-main", call(100, 10))
    dropped, _gen, _active = m._read(deadline=None, cancellable=True)  # read, never committed
    assert dropped["steps"] == 1 and m.state["steps"] == 0
    assert valid(m.poll())["steps"] == 1
    assert valid(m.poll())["steps"] == 1  # nothing new pushed: nothing counted again
    assert reader._calls[("s-main", "assistant")][1] == []  # committed: forgotten
    reader.call("s-main", call(1, 1, created=3000.0))
    assert valid(m.poll())["steps"] == 2


def test_a_restarted_push_fed_meter_keeps_its_figure_and_counts_its_new_readers_calls(tmp_path: Path):
    """The state persists: a meter restarted with a new reader carries the figure forward, and the new reader's calls
    are counted from its first, whatever the old reader's cursor said."""
    first = L.PushReader("fakeharness")
    m = meter(tmp_path, first)
    first.connect(VERSION)
    for n in range(3):
        first.call("s-main", call(10, 1, created=1000.0 + n))
    assert valid(m.poll())["steps"] == 3
    second = L.PushReader("fakeharness")
    again = meter(tmp_path, second)
    second.connect(VERSION)
    second.call("s-main", call(10, 1, created=5000.0))
    sample = valid(again.poll())
    assert sample["steps"] == 4 and sample["tokens"]["input"] == 40 and sample["epoch"] != m.epoch


def test_a_pushed_call_s_steps_reach_the_progress_digest(tmp_path: Path):
    """What the worker did in a pushed call reaches the run's progress digest as it does from a polled message."""
    tracker = P.Tracker(run="R-1", workspace=str(tmp_path), scope_paths=["src/**"], clock=lambda: 10.0)
    reader = L.PushReader("fakeharness")
    m = meter(tmp_path, reader, tracker=tracker)
    reader.connect(VERSION)
    seen = P.Observation(text="Done with the edit.", steps=(
        P.ToolStep(id="t1", kind=P.FILE, status="completed", paths=(str(tmp_path / "docs" / "x.md"),)),
        P.ToolStep(id="t2", kind=P.COMMAND, status="completed", command="make lint", exit=2, completed_s=11.0)))
    reader.call("s-main", call(10, 1, observation=seen))
    valid(m.poll())
    digest = runlog.read_progress(tmp_path)
    assert digest is not None
    assert digest["files_touched"]["paths"] == ["docs/x.md"]
    assert digest["last_command"] == {"text": "make lint", "exit": 2, "at": 11.0}
    assert digest["out_of_scope"] == ["docs/x.md"]


def test_an_opencode_message_and_its_neutral_observation_fill_the_digest_alike():
    """OpenCode's tool parts read into the same observation a push-fed adapter hands over: the digest's state is the
    same either way, and a running ``write`` waits until it completes."""
    message = {"type": "assistant", "content": [
        {"type": "text", "text": "  "}, {"type": "text", "text": "Fixed it."},
        {"type": "tool", "id": "p1", "name": "edit", "time": {"completed": 12_000},
         "state": {"status": "completed", "input": {"path": "/w/src/a.py"},
                   "metadata": {"files": [{"file": "src/b.py"}]}}},
        {"type": "tool", "id": "p2", "name": "write", "state": {"status": "running", "input": {"path": "src/c.py"}}},
        {"type": "tool", "id": "p3", "name": "shell", "time": {"completed": 13_500},
         "state": {"status": "completed", "input": {"command": "pytest -q"}, "metadata": {"exit": 1},
                   "content": [{"type": "text", "text": "FAILED tests/test_a.py::test_x"}]}},
        {"type": "tool", "id": "p4", "name": "read", "state": {"status": "completed", "input": {"path": "x"}}}]}
    neutral = P.Observation(text="Fixed it.", steps=(
        P.ToolStep(id="p1", kind=P.FILE, status="completed", paths=("/w/src/a.py", "src/b.py"), completed_s=12.0),
        P.ToolStep(id="p2", kind=P.FILE, status="running", paths=("src/c.py",)),
        P.ToolStep(id="p3", kind=P.COMMAND, status="completed", command="pytest -q", exit=1,
                   output="FAILED tests/test_a.py::test_x", completed_s=13.5),
        P.ToolStep(id="p4", kind=P.OTHER, status="completed")))
    assert observation(message) == neutral
    states = []
    for seen in (observation(message), neutral):
        tracker = P.Tracker(run="R-1", workspace="/w", scope_paths=["src/**"], clock=lambda: 0.0)
        state = P.empty_state(started_at=0.0)
        tracker.record(state, seen)
        states.append(state)
    assert states[0] == states[1]
    assert states[0]["files"] == ["src/a.py", "src/b.py"] and "p2" not in states[0]["seen"]
    assert states[0]["last_test"]["failing"] == ["tests/test_a.py::test_x"]


@pytest.mark.parametrize("module", ["usage_live", "progress"])
def test_the_generic_meter_and_digest_import_no_harness_adapter(module: str):
    """The shared meter and progress digest read every harness through its reader: neither imports an adapter."""
    tree = ast.parse((ROOT / "src" / "aew" / "harness" / f"{module}.py").read_text(encoding="utf-8"))
    imported = {node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    imported |= {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    assert not [name for name in imported if name.startswith("aew.harness.opencode")], imported


def test_a_pushed_call_of_another_kind_is_refused():
    with pytest.raises(ValueError, match="a call is one of"):
        L.PushReader("fakeharness").call("s", L.Call(kind="title", tokens=tokens(1)))


def test_pushed_calls_reach_the_digest_in_the_order_they_were_pushed(tmp_path: Path):
    """Calls on two sessions within one poll are recorded as they were pushed, whatever the sessions' ids: the digest's
    last words are the latest ones."""
    tracker = P.Tracker(run="R-1", workspace=str(tmp_path), scope_paths=None, clock=lambda: 10.0)
    reader = L.PushReader("fakeharness")
    m = meter(tmp_path, reader, tracker=tracker)
    reader.connect(VERSION)
    reader.call("s-z", call(1, 1, observation=P.Observation(text="first, in s-z")))
    reader.call("s-a", call(1, 1, observation=P.Observation(text="second, in s-a")))
    valid(m.poll())
    digest = runlog.read_progress(tmp_path)
    assert digest is not None and "second, in s-a" in json.dumps(digest["last_message"])


def test_what_is_pushed_for_a_session_the_meter_cannot_track_is_forgotten_at_each_commit(tmp_path: Path):
    """A session past the meter's bound makes the source truncated, and each commit forgets what was pushed for it."""
    reader = L.PushReader("fakeharness")
    m = meter(tmp_path, reader)
    reader.connect(VERSION)
    for n in range(L.MAX_SESSIONS):
        reader.totals(f"s-{n:04d}", L.Totals(tokens=tokens(1)))
    reader.call("s-zzzz", call(1, 1))  # sorts last: the 257th session
    assert valid(m.poll())["truncated"]
    assert not [k for k in reader._calls if k[0] == "s-zzzz"]
    reader.call("s-zzzz", call(1, 1))
    reader.totals("s-zzzz", L.Totals(tokens=tokens(5)))
    assert valid(m.poll())["steps"] == 0
    assert ("s-zzzz", "assistant") not in reader._calls and "s-zzzz" not in reader._totals


def test_a_dropped_read_at_the_session_bound_never_costs_a_tracked_session_its_calls(tmp_path: Path):
    """A read whose stale base gives the last slot to another session is dropped, and the session the committed state
    tracks keeps every call pushed for it: only a committed state decides what can never be held."""
    reader = L.PushReader("fakeharness")
    m = meter(tmp_path, reader)
    reader.connect(VERSION)
    for n in range(L.MAX_SESSIONS - 1):
        reader.totals(f"s-{n:04d}", L.Totals(tokens=tokens(1)))
    assert not valid(m.poll())["truncated"]
    real = reader.read
    nested = []

    def read_after_another_commit(meter_: L.Meter, state: dict[str, Any]) -> set[str]:
        if not nested:  # the outer poll's base has 255 sessions; another poll commits s-x as the 256th first
            nested.append(True)
            reader.call("s-x", call(1, 1))
            m.poll()
            reader.call("s-w", call(1, 1))  # sorts before s-x: the stale read gives it the last slot
        return real(meter_, state)

    reader.read = read_after_another_commit  # type: ignore[method-assign]
    m.poll()
    reader.read = real  # type: ignore[method-assign]
    reader.call("s-x", call(1, 1, created=5000.0))
    sample = valid(m.poll())
    assert sample["steps"] == 2 and sample["truncated"]  # both of s-x's calls; s-w is past the bound


def test_a_read_overtaken_by_a_commit_that_trimmed_the_reader_counts_nothing_twice(tmp_path: Path):
    """A poll whose base was copied before another poll committed (and the reader forgot what that commit counted) is
    dropped; the next poll and the final sample count every pushed call once."""
    reader = L.PushReader("fakeharness")
    m = meter(tmp_path, reader)
    reader.connect(VERSION)
    real = reader.read
    nested = []

    def read_after_another_commit(meter_: L.Meter, state: dict[str, Any]) -> set[str]:
        if not nested:  # the outer poll's base is copied; another poll commits and trims before it reads
            nested.append(True)
            assert valid(m.poll())["steps"] == 3
            reader.call("s-main", call(1, 1, created=9000.0))
        return real(meter_, state)

    for n in range(3):
        reader.call("s-main", call(1, 1, created=1000.0 + n))
    reader.read = read_after_another_commit  # type: ignore[method-assign]
    assert valid(m.poll())["steps"] == 3  # the outer poll was overtaken: it committed nothing
    reader.read = real  # type: ignore[method-assign]
    reader.call("s-main", call(1, 1, created=9500.0))
    assert valid(m.poll())["steps"] == 5
    assert valid(m.final())["steps"] == 5


def test_a_harness_name_the_sample_cannot_carry_is_refused_and_the_bound_is_the_schema_s(tmp_path: Path):
    schema = json.loads((ROOT / "src" / "aew" / "schemas" / "usage-live.schema.json").read_text(encoding="utf-8"))
    assert schema["properties"]["harness"]["properties"]["name"]["maxLength"] == L.MAX_HARNESS
    meter(tmp_path, L.PushReader("h" * L.MAX_HARNESS))
    for name in ("h" * (L.MAX_HARNESS + 1), "two words", ""):
        with pytest.raises(ValueError, match="names its harness"):
            meter(tmp_path, L.PushReader(name))


def test_a_session_id_the_meter_cannot_keep_is_forgotten_below_the_bound(tmp_path: Path):
    reader = L.PushReader("fakeharness")
    m = meter(tmp_path, reader)
    reader.connect(VERSION)
    long_id = "s" * (L.MAX_ID + 1)
    reader.call(long_id, call(1, 1))
    reader.call("s-main", call(1, 1))
    sample = valid(m.poll())
    assert sample["truncated"] and sample["steps"] == 1 and sample["sessions"] == 1
    assert not [k for k in reader._calls if k[0] == long_id]


def test_a_session_pushed_between_a_read_and_its_commit_at_the_bound_makes_the_source_truncated(tmp_path: Path):
    """A new session pushed while a full state's read is being committed is not forgotten unseen: the next read meets
    it and the source says it is truncated."""
    reader = L.PushReader("fakeharness")
    m = meter(tmp_path, reader)
    reader.connect(VERSION)
    for n in range(L.MAX_SESSIONS):
        reader.totals(f"s-{n:04d}", L.Totals(tokens=tokens(1)))
    assert not valid(m.poll())["truncated"]
    real = reader.read

    def push_after_the_read(meter_: L.Meter, state: dict[str, Any]) -> set[str]:
        active = real(meter_, state)
        reader.call("s-zzzz", call(1, 1))  # lands before this read's commit
        return active

    reader.read = push_after_the_read  # type: ignore[method-assign]
    assert not valid(m.poll())["truncated"]
    reader.read = real  # type: ignore[method-assign]
    assert valid(m.poll())["truncated"]
