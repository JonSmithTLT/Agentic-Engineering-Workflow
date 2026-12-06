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


def test_a_pushed_call_counts_once_even_when_its_read_is_dropped(tmp_path: Path):
    """A read the meter drops (another commit came first) changes nothing: the next read counts the same calls once,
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
