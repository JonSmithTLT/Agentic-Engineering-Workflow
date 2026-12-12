"""The qualifier's legs on a timed-out shell command (``tools/harness_qualify/background.py``): each measurement runs
end to end against a scripted server seam at second-scale timings, and each verdict fails when its controls did not
hold. The real binary's run (the default 120 s path, bubblewrap for leg 2a, the real event names) is the operator's
Linux VM's."""

from __future__ import annotations

import contextlib
import json
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "harness_qualify"
FIXTURES = ROOT / "tests" / "fixtures" / "opencode"
if str(TOOL.parent) not in sys.path:
    sys.path.append(str(TOOL.parent))

from harness_qualify import background as B  # noqa: E402
from harness_qualify import core  # noqa: E402
from harness_qualify import opencode as OC  # noqa: E402

FAST = B.Timing(command_s=2.5, post_kill_s=3.5, window_s=0.5, call_s=20.0, mcp_hold_s=0.4, timeout_ms=200)
CALL_ENDS_S = 0.2  # the seam's foreground timeout
HOME_INTERPRETER = "/home/someone/.venv/bin/python"  # an interpreter path a shared record must not keep


class Seam:
    """A scripted server: a prompt starts the leg's command (its markers written as the command would write them),
    ends the call at its timeout while the command runs on, and admits later prompts. ``mutation`` breaks one
    observation. Leaving its block is the tree's kill."""

    def __init__(self, work: Path, llm, mutation: str) -> None:
        self.client = self
        self.work, self.llm, self.mutation = work, llm, mutation
        self.project = work / "project"
        self.proc = SimpleNamespace(pid=4242)
        self.messages: list[dict] = []
        self.held: list[dict] = []
        self.active: set[str] = set()
        self.listeners: list = []
        self.killed = threading.Event()
        self.mcp = False

    def alive(self) -> bool:
        return not self.killed.is_set()

    def emit(self, kind: str, data: dict) -> None:
        for listener in list(self.listeners):
            listener({"type": kind, "data": data})

    def get(self, path, params=None):
        if path == "/api/model":
            return {"data": [{"id": OC.MODEL}]}
        if path == "/api/session/active":
            return {"data": {s: {} for s in self.active}}
        if path.endswith("/message"):
            return {"data": list(self.messages)}
        return {}

    def request(self, body: dict, tools=("bash",)) -> None:
        self.llm.requests.append({"main": True, "tools": list(tools), "body": body})

    def post(self, path, body):
        if path == "/api/session":
            return {"id": "ses_hq"}
        sid = path.split("/")[3]
        if body.get("resume") is False:
            self.held.append({"type": "user", "id": body["id"]})
            return {}
        if not self.messages:
            self.messages.append({"type": "user", "id": body["id"]})
            self.active.add(sid)
            self.emit("session.execution.started", {"sessionID": sid})
            target = self.mcp_turn if self.mcp else self.turn
            threading.Thread(target=target, args=(sid,), daemon=True).start()
            return {}
        self.messages += self.held + [{"type": "user", "id": body["id"]}]
        self.held = []
        self.emit("session.execution.started", {"sessionID": sid} if self.mutation != "deaf_detector" else {})
        last = {"input": [{"role": "user", "content": body["text"]}]}
        if self.mutation == "result_in_request":
            last["input"].append({"role": "user", "content": B.COMPLETED_OUTPUT})
        self.request(last)
        return {}

    def turn(self, sid: str) -> None:
        command = next(self.project.glob("hq_background.py"))
        ids = {"pid": 4343, "pgid": 4343, "sid": 4343} if '"pid"' in command.read_text() or "'pid'" in \
            command.read_text() else {}
        self.request({"input": [{"role": "user", "content": "go"}]})
        (self.project / "started").write_text(json.dumps(ids))
        self.emit("shell.created", {"info": {"id": "shl_1", "command": "python " + str(command)}})
        threading.Thread(target=self.command, args=(sid,), daemon=True).start()
        time.sleep(CALL_ENDS_S if self.mutation != "completed_early" else FAST.command_s + 0.2)
        text = "Command timed out; it is still running. " + str(self.work)
        self.messages.append({"type": "assistant", "id": "msg_a", "content": [{"type": "tool", "state": {
            "status": "completed", "metadata": {"status": "timeout"}, "content": [{"type": "text", "text": text}]}}]})
        self.request({"input": [{"type": "function_call_output", "output": text}]})
        self.active.discard(sid)

    def command(self, sid: str) -> None:
        ends = not self.killed.wait(FAST.command_s) or self.mutation == "escape"
        if not ends:
            return
        if self.killed.is_set() and self.mutation == "escape":
            time.sleep(1.0)  # well after the kill, well before the post-kill read
        (self.project / "completed").touch()
        time.sleep(0.05)
        if self.mutation == "home_interpreter":  # a frame naming an interpreter under a home directory
            self.emit("shell.exited", {"id": "shl_1", "status": "exited", "shell": {
                "command": HOME_INTERPRETER + " " + str(next(self.project.glob("hq_background.py")))}})
        elif self.mutation != "no_completion_frame":
            self.emit("shell.exited", {"id": "shl_1", "status": "exited"})
        if self.mutation == "wake":
            self.messages.append({"type": "synthetic", "id": "msg_wake"})
            self.emit("session.execution.started", {"sessionID": sid})
            self.request({"input": []})
        if self.mutation in ("compaction", "idle_marker"):  # a type no list of waking types named; the idle marker
            self.messages.append({"type": "compaction" if self.mutation == "compaction" else B.IDLE_MESSAGE,
                                  "id": "msg_" + self.mutation, "content": [{"type": "text", "text": "x"}]})
        if self.mutation == "held_admitted":
            self.messages += self.held
            self.held = []

    def mcp_turn(self, sid: str) -> None:
        self.request({"input": []}, tools=("bash", "hq_harness_wait"))
        time.sleep(FAST.mcp_hold_s if self.mutation != "ended_early" else 0.05)
        text = "HQ_MCP_HELD" if self.mutation != "ended_early" else "MCP error: request timed out"
        self.messages.append({"type": "assistant", "id": "msg_a", "content": [{"type": "tool", "state": {
            "status": "completed" if self.mutation != "ended_early" else "error",
            "content": [{"type": "text", "text": text}]}}]})
        self.active.discard(sid)


class Stream:
    def __init__(self, seam: Seam, on_event, alive) -> None:
        self.seam, self.on_event = seam, on_event
        self.connected = threading.Event()
        self.last_error = None

    def start(self) -> None:
        self.seam.listeners.append(self.on_event)
        self.connected.set()

    def close(self) -> None:
        if self.on_event in self.seam.listeners:
            self.seam.listeners.remove(self.on_event)


@pytest.fixture
def seam(tmp_path, monkeypatch):
    """Patches the qualifier's server, model and stream with the seam; returns a setter for the mutation."""
    state: dict = {"mutation": "none", "seams": []}
    llm = SimpleNamespace(requests=[], base_url="http://127.0.0.1:1/v1", close=lambda: None)

    @contextlib.contextmanager
    def serve(binary, work, env, config=None, extra_env=None, *, layout=None):
        s = Seam(work, llm, state["mutation"])
        s.mcp = "mcp" in (config or {})
        state["seams"].append(s)
        state["layout"] = layout
        try:
            yield s
        finally:
            s.killed.set()

    monkeypatch.setattr(OC, "serve", serve)
    monkeypatch.setattr(B.model, "start", lambda *a, **k: llm)
    monkeypatch.setattr(B, "EventStream", lambda client, on_event, alive: Stream(client, on_event, alive))
    monkeypatch.setattr(B, "contained_layout", lambda work, env: "the implementer layout")
    monkeypatch.setattr(B, "DEFAULT", FAST)
    monkeypatch.setattr(B, "process_alive", lambda pid: False)  # the seam's pids are not processes
    state["ctx"] = core.Context(tmp_path / "binary", tmp_path / "work", {}, "2.4.5")
    state["llm"] = llm
    return state


def run(seam, check_id: str, mutation: str = "none") -> core.Outcome:
    seam["mutation"] = mutation
    check = next(c for c in B.checks() if c.id == check_id)
    return check.run(seam["ctx"])


@pytest.mark.parametrize(("mutation", "status"), [("none", core.PASS), ("completed_early", core.FAIL)])
def test_leg_1_records_what_the_model_receives_from_a_call_that_timed_out_with_no_host_path(seam, mutation, status):
    out = run(seam, "background.model_view", mutation)
    assert out.status == status, out
    view = out.facts["background.model_view"]
    assert view["part"]["status"] == "completed" and view["part"]["shell_status"] == "timeout"
    assert "<work>" in view["model_received"][0]
    assert json.dumps(str(seam["ctx"].work))[1:-1] not in json.dumps(view)


@pytest.mark.parametrize(("check_id", "mutation", "status"), [
    ("background.contained_kill", "none", core.PASS), ("background.contained_kill", "escape", core.FAIL),
    ("background.uncontained_kill", "none", core.PASS), ("background.uncontained_kill", "escape", core.FAIL),
    ("background.contained_kill", "completed_early", core.FAIL)])
def test_leg_2_passes_only_on_an_absent_marker_after_a_kill_while_the_command_ran(seam, check_id, mutation, status):
    out = run(seam, check_id, mutation)
    assert out.status == status, out
    if check_id == "background.contained_kill":
        assert seam["layout"] == "the implementer layout"  # the contained route: the layout option
    else:
        observed = out.facts["background.uncontained_kill"]
        assert observed["command"] == {"pid": 4343, "pgid": 4343, "sid": 4343}
        assert isinstance(observed["command_alive_after_kill"], bool)
    controls = [n for n in out.notes if n.startswith("control:")]
    assert bool(controls) is (mutation == "completed_early"), out.notes  # an escape fails on the marker itself


@pytest.mark.parametrize(("check_id", "mutation", "status"), [
    ("background.no_wake", "none", core.PASS), ("background.no_wake", "wake", core.FAIL),
    ("background.no_wake", "result_in_request", core.FAIL),
    ("background.no_wake", "no_completion_frame", core.FAIL), ("background.no_wake", "deaf_detector", core.FAIL),
    ("background.no_wake_held", "none", core.PASS), ("background.no_wake_held", "held_admitted", core.FAIL),
    ("background.no_wake", "compaction", core.FAIL), ("background.no_wake", "idle_marker", core.PASS),
    ("background.no_wake", "home_interpreter", core.PASS)])
def test_leg_3_passes_only_on_a_quiet_window_with_both_controls_holding(seam, check_id, mutation, status):
    out = run(seam, check_id, mutation)
    assert out.status == status, out
    if mutation == "none" and check_id == "background.no_wake":
        observed = out.facts[check_id]
        assert [f["type"] for f in observed["frames_after_turn"]] == ["shell.exited"]  # every frame, in order
        assert observed["messages_after_turn"] == []
    if mutation == "home_interpreter":  # the record is shared: no frame keeps a command or the host path in it
        frames = out.facts[check_id]["frames_after_turn"]
        assert [f["type"] for f in frames] == ["shell.exited"] and not any("command" in f for f in frames)
        assert "/home/someone" not in json.dumps(out.facts)
    if mutation in ("compaction", "idle_marker"):  # every new message is recorded: id, type and part types only
        assert out.facts[check_id]["messages_after_turn"] == [
            {"id": "msg_" + mutation, "type": "compaction" if mutation == "compaction" else B.IDLE_MESSAGE,
             "parts": ["text"]}]
    controls = [n for n in out.notes if n.startswith("control:")]
    if mutation in ("no_completion_frame", "deaf_detector"):
        assert controls and controls == out.notes  # a failed leg, never a quiet "none"
    else:  # a wake (any type but the idle marker), a result in the request, an admitted held prompt: each fails
        assert not controls and (out.notes == []) is (status == core.PASS), out.notes


@pytest.mark.parametrize(("mutation", "status"), [("none", core.PASS), ("ended_early", core.FAIL)])
def test_the_mcp_hold_runs_under_the_leads_projected_call_timeout(seam, mutation, status):
    from aew.harness.opencode import projection

    out = run(seam, "background.mcp_hold", mutation)
    assert out.status == status, out
    [lead] = projection.lead_config()["mcp"]["servers"].values()
    assert out.facts["background.mcp_hold"]["execution_ms"] == lead["timeout"]["execution"]


def test_serve_runs_every_process_of_the_server_in_the_layout_it_is_given(tmp_path, monkeypatch):
    """Leg 2a's contained route: the layout reaches the process tree the server is spawned from."""
    seen: list = []

    class Tree:
        def __init__(self, *, layout=None) -> None:
            seen.append(("tree", layout))

        def spawn(self, *args, **kwargs):
            raise AssertionError("the fake server spawns nothing")

        def kill(self) -> None:
            seen.append(("killed", None))

    class Server:
        @classmethod
        def start(cls, spawn, argv, **kwargs):
            seen.append(("spawn_from", spawn.__self__))
            return cls()

        def close(self) -> None:
            seen.append(("closed", None))

    monkeypatch.setattr(OC.procs, "ProcessTree", Tree)
    monkeypatch.setattr(OC, "Server", Server)
    layout = object()
    with OC.serve(tmp_path / "opencode", tmp_path / "work", {}, layout=layout):
        pass
    assert seen[0] == ("tree", layout) and isinstance(seen[1][1], Tree)
    assert [k for k, _ in seen] == ["tree", "spawn_from", "closed", "killed"]


@pytest.mark.parametrize("missing", ["started_seen_from_host", "completed_at_kill", "part"])
def test_a_kill_leg_without_its_controls_fails(missing):
    observed = {"started_seen_from_host": True, "completed_when_call_ended": False, "completed_at_kill": False,
                "part": {"status": "completed"}, "completed_after_wait": False}
    assert B.kill_verdict(dict(observed))[1] == []
    broken = {**observed, missing: None if missing == "part" else not observed[missing]}
    notes = B.kill_verdict(broken)[1]
    assert notes and all(n.startswith("control:") for n in notes)


@pytest.mark.parametrize("missing", ["completed", "completion_frame_after_marker", "detector"])
def test_a_background_leg_without_its_controls_fails_and_is_never_a_none(missing):
    observed = {"held": False, "completed": True, "completion_frame_after_marker": True,
                "completed_when_call_ended": False,
                "detector": {"messages": ["user"], "execution_starts": 1, "model_requests": 1},
                "window": {"messages": [], "execution_starts": 0, "model_requests": 0},
                "detector_messages": ["msg_hq_after"],
                "final_request": {"background_tag": False, "completed_output": False}}
    assert B.background_verdict(observed) == []
    broken = {**observed, missing: {} if missing == "detector" else False}
    notes = B.background_verdict(broken)
    assert notes and all(n.startswith("control:") for n in notes)


def test_the_legs_are_opt_in_slow_and_only_the_contained_one_needs_the_vm():
    checks = [c for c in OC.OpenCodePack(FIXTURES).checks() if c.id.startswith("background.")]
    assert [c.id for c in checks] == [c.id for c in B.checks()] and all(c.slow for c in checks)
    assert [c.id for c in checks if c.platform == core.VM] == ["background.contained_kill"]
    assert all(c.measures == (c.id,) and not c.id.startswith("messaging.") for c in checks)
