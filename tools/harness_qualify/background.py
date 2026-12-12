"""What becomes of a shell command whose foreground call timed out, run against the real binary with the scripted
loopback model and no provider: what the model is shown (leg 1), whether killing the server's tree ends the command,
contained (leg 2a) and not (leg 2b), and whether its later end wakes or reaches a session (leg 3), with the MCP call
held past the longest typed wait.

Each leg's facts are a record for the designer, kept apart from the pinned messaging semantics (``background.*``,
never ``messaging.*``). Each verdict is computed from the measurement alone, and a leg whose controls did not hold
fails: a marker that is absent because nothing could have written it, or a quiet window on a stream that would not
have shown a wake, proves nothing.

The contained route for leg 2a is a layout option the qualifier gained: ``opencode.serve(layout=...)`` starts the
server through ``procs.ProcessTree(layout=...)`` in an implementer run's layout (``containment.for_run``), as a
dispatched worker's harness starts. Its pass signal is the ``completed`` marker in the run's workspace, read from the
host, never a pid: a pid inside the sandbox's PID namespace names nothing outside it.
"""

from __future__ import annotations

import json
import os
import shlex
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aew.harness.opencode.client import EventStream

from . import model, opencode
from .core import FAIL, PASS, VM, Check, Context, Outcome
from .messaging import main_requests, process_alive, session, until

COMPLETED_OUTPUT = "HQ_BACKGROUND_COMPLETED"  # the command prints it when it completes: a model that saw it was told
BACKGROUND_TAG = "<background-result"
IDLE_MESSAGE = "idle"  # the one message type a quiet session may add after its turn: any other new one is a wake


@dataclass(frozen=True)
class Timing:
    """The legs' durations, in seconds. ``command_s`` must outlast the foreground default (~120 s on 2.2.6 and 2.4.5),
    and ``post_kill_s`` the command, measured from its start; ``call_s`` bounds the wait for the call to end."""
    command_s: float = 150.0
    post_kill_s: float = 160.0
    window_s: float = 30.0
    call_s: float = 175.0
    mcp_hold_s: float = 600.0
    timeout_ms: int | None = None  # None: the foreground default (the legs' subject); a test passes a short one


DEFAULT = Timing()


def scrub(value: Any, work: Path) -> Any:
    """``value`` with the run's private directory replaced, so a shared record carries no host path."""
    if isinstance(value, str):
        for spelled in {str(work.resolve()), str(work)}:
            value = value.replace(spelled, "<work>")
        return value
    if isinstance(value, list):
        return [scrub(v, work) for v in value]
    if isinstance(value, dict):
        return {k: scrub(v, work) for k, v in value.items()}
    return value


def command(work: Path, timing: Timing, *, ids: bool = False) -> str:
    """A command that writes ``started`` (with its pid, pgid and sid when ``ids``), sleeps ``command_s``, then writes
    ``completed`` and prints :data:`COMPLETED_OUTPUT`. The markers sit in the server's project directory, the run's
    workspace, which the host and a contained run both see."""
    project = work / "project"
    project.mkdir(parents=True, exist_ok=True)
    script = project / "hq_background.py"
    script.write_bytes((
        "import json,os,pathlib,sys,time\n"
        "root=pathlib.Path(__file__).resolve().parent\n"
        + ("ids={'pid':os.getpid(),'pgid':os.getpgid(0),'sid':os.getsid(0)}\n" if ids else "ids={}\n")
        + "(root/'started.tmp').write_text(json.dumps(ids))\n"
        "(root/'started.tmp').replace(root/'started')\n"
        f"time.sleep({timing.command_s!r})\n"
        "(root/'completed').touch()\n"
        f"print({COMPLETED_OUTPUT!r}, flush=True)\n").encode())
    return shlex.join([sys.executable, str(script)])


def shell_call(cmd: str, timing: Timing) -> dict[str, Any]:
    arguments: dict[str, Any] = {"command": cmd, "description": "a command past its foreground timeout"}
    if timing.timeout_ms is not None:
        arguments["timeout"] = timing.timeout_ms
    return {"call": ["bash", "shell"], "arguments": arguments}


def tool_part(server: Any, sid: str) -> dict[str, Any] | None:
    """The session's first tool part once its call has ended (completed or error), else None."""
    for message in opencode._messages(server, sid):
        for part in message.get("content") or []:
            if isinstance(part, dict) and part.get("type") == "tool":
                state = part.get("state") or {}
                if (state.get("status") or part.get("status")) in ("completed", "error"):
                    return part
    return None


def active(server: Any, sid: str) -> bool:
    return sid in ((server.client.get("/api/session/active") or {}).get("data") or {})


def part_view(part: dict[str, Any]) -> dict[str, Any]:
    state = part.get("state") or {}
    metadata = state.get("metadata") or {}
    texts = [c.get("text") for c in state.get("content") or [] if isinstance(c, dict) and "text" in c]
    return {"status": state.get("status") or part.get("status"), "shell_status": metadata.get("status"),
            "exit": metadata.get("exit"), "text": "\n".join(str(t) for t in texts),
            "error": state.get("error")}


def call_outputs(body: dict[str, Any]) -> list[Any]:
    """What a model request carries back from tool calls (Responses' ``function_call_output`` items)."""
    return [item.get("output") for item in body.get("input") or []
            if isinstance(item, dict) and item.get("type") == "function_call_output"]


def serve_with_model(ctx: Context, work: Path, llm: Any, **kw: Any) -> Any:
    return opencode.serve(ctx.binary, work, ctx.env, opencode.server_config(llm.base_url),
                          {"OPENAI_API_KEY": opencode.SYNTHETIC_KEY}, **kw)


# ------------------------------------------------------------------------------------- leg 1: what the model sees


def model_view_measurement(ctx: Context, timing: Timing | None = None) -> dict[str, Any]:
    timing = timing or DEFAULT
    work = ctx.work / "model-view"
    cmd = command(work, timing)
    llm = model.start("responses", [shell_call(cmd, timing), {"text": "done"}])
    try:
        with serve_with_model(ctx, work, llm) as server:
            sid = session(server, str((work / "project").resolve()))
            server.client.post(f"/api/session/{sid}/prompt", {"id": "msg_hq_model_view", "text": "HQ_MODEL_VIEW"})
            until((work / "project" / "started").exists, "the command start")
            start = time.monotonic()
            part = until(lambda: tool_part(server, sid), "the timed-out call's end", seconds=timing.call_s)
            seconds = round(time.monotonic() - start, 2)
            completed_at_end = (work / "project" / "completed").exists()
            until(lambda: not active(server, sid), "the turn end")
            after = [call_outputs(r.get("body") or {}) for r in main_requests(llm)[1:]]
            return {"call_seconds": seconds, "completed_when_call_ended": completed_at_end,
                    "part": scrub(part_view(part), work),
                    "model_received": scrub(next((o for o in after if o), None), work)}
    finally:
        llm.close()


def model_view_check(ctx: Context) -> Outcome:
    observed = model_view_measurement(ctx)
    notes = []
    if observed.get("completed_when_call_ended") is not False:
        notes.append("control: the command had completed when the call ended, so this is not a timed-out call")
    part = observed.get("part") or {}
    if not isinstance(part, dict) or part.get("status") not in ("completed", "error"):
        notes.append("no ended tool part recorded")
    if not observed.get("model_received"):
        notes.append("no tool output recorded in the model's next request")
    return Outcome(FAIL if notes else PASS, {"background.model_view": observed}, notes)


# ------------------------------------------------------------------------------------- leg 2: the tree's kill


def contained_layout(work: Path, env: dict[str, str]) -> Any:
    """An implementer run's layout around the qualifier's server: its workspace is the server's project directory."""
    from aew.harness import containment

    run = work / "runs" / "run"
    for d in (work / "repo", run, work / "home"):
        d.mkdir(parents=True, exist_ok=True)
    return containment.for_run(role="implementer", scope="ticket", workspace=str(work / "project"), run_dir=run,
                               scratch=str(run / "scratch"), bridge_dir=None, policy=None,
                               home=env.get("HOME") or str(work / "home"), project=str(work / "repo"),
                               runs=str(run.parent), env=env)


def kill_measurement(ctx: Context, timing: Timing | None = None, *, contained: bool) -> dict[str, Any]:
    """Run the command, end the server's tree right after its call ends, wait until ``post_kill_s`` after the command
    started, then read the markers from the host."""
    timing = timing or DEFAULT
    work = ctx.work / ("contained" if contained else "uncontained")
    cmd = command(work, timing, ids=not contained)
    project = work / "project"
    started, completed = project / "started", project / "completed"
    llm = model.start("responses", [shell_call(cmd, timing), {"text": "done"}])
    observed: dict[str, Any] = {"route": "containment.for_run implementer layout" if contained else "uncontained"}
    try:
        layout = contained_layout(work, ctx.env) if contained else None
        with serve_with_model(ctx, work, llm, layout=layout) as server:
            sid = session(server, str(project.resolve()))
            server.client.post(f"/api/session/{sid}/prompt", {"id": "msg_hq_kill", "text": "HQ_KILL"})
            until(started.exists, "the command start (the marker, read from the host)")
            began = time.time()
            if not contained:
                pid = server.proc.pid
                observed["tree"] = {"pid": pid, "pgid": group("getpgid", pid), "sid": group("getsid", pid)}
                observed["command"] = json.loads(started.read_text(encoding="utf-8"))
            part = until(lambda: tool_part(server, sid), "the timed-out call's end", seconds=timing.call_s)
            observed["part"] = scrub(part_view(part), work)
            observed["completed_when_call_ended"] = completed.exists()
        # Leaving the block killed the server's tree.
        observed["completed_at_kill"] = completed.exists()
        command_ids = observed.get("command") or {}
        if isinstance(command_ids.get("pid"), int):
            observed["command_alive_after_kill"] = process_alive(command_ids["pid"])
        time.sleep(max(0.0, began + timing.post_kill_s - time.time()))
        observed["started_seen_from_host"] = started.exists()
        observed["completed_after_wait"] = completed.exists()
        return observed
    finally:
        llm.close()


def group(name: str, pid: int) -> int | None:
    """A process's group or session id (POSIX), or None where there is none to read."""
    try:
        return getattr(os, name)(pid)
    except (AttributeError, OSError):
        return None


def kill_verdict(observed: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Controls: the command started (its marker seen from the host, so the marker's directory is one both sides
    see), and its call ended and the tree was killed while it was still running. Then the leg passes if the command
    never completed."""
    notes = []
    if observed.get("started_seen_from_host") is not True:
        notes.append("control: the started marker was not seen from the host")
    if observed.get("completed_when_call_ended") is not False or observed.get("completed_at_kill") is not False:
        notes.append("control: the command had completed before the tree was killed")
    if (observed.get("part") or {}).get("status") not in ("completed", "error"):
        notes.append("control: the call's end was not recorded")
    if notes:
        return observed, notes
    if observed.get("completed_after_wait") is not False:
        notes.append("the command completed after its server's tree was killed")
    return observed, notes


def contained_kill_check(ctx: Context) -> Outcome:
    observed, notes = kill_verdict(kill_measurement(ctx, contained=True))
    return Outcome(FAIL if notes else PASS, {"background.contained_kill": observed}, notes)


def uncontained_kill_check(ctx: Context) -> Outcome:
    observed, notes = kill_verdict(kill_measurement(ctx, contained=False))
    ids = observed.get("command") or {}
    if not all(isinstance(ids.get(k), int) for k in ("pid", "pgid", "sid")) or not isinstance(
            observed.get("command_alive_after_kill"), bool):
        notes.append("control: the command's pid, pgid and sid, or its liveness after the kill, were not recorded")
    tree = observed.get("tree") or {}
    if ids and tree:
        observed["command_in_tree_group"] = ids.get("pgid") == tree.get("pgid")
    return Outcome(FAIL if notes else PASS, {"background.uncontained_kill": observed}, notes)


# ------------------------------------------------------------------------------------- leg 3: the background result


def frame(event: dict[str, Any]) -> dict[str, Any]:
    """The fields of an event leg 3 keeps: its type, session, shell or job, and status, with the time it arrived."""
    body = event.get("data") or {}
    info = body.get("info") if isinstance(body.get("info"), dict) else {}
    shell = body.get("shell") if isinstance(body.get("shell"), dict) else {}
    return {"type": event.get("type"), "session": body.get("sessionID") or info.get("sessionID"),
            "shell": body.get("id") if event.get("type") == "shell.exited" else
            (info.get("shellID") or info.get("id") if info else shell.get("id")),
            "kind": info.get("kind"), "status": body.get("status") or info.get("status") or shell.get("status"),
            "command": info.get("command") or shell.get("command"), "at": event.get("_at")}


def ours(f: dict[str, Any], shells: set[str], script: str) -> bool:
    return bool(f.get("shell") in shells or (f.get("command") and script in str(f["command"])))


def completion_frame(frames: list[dict[str, Any]], shells: set[str], script: str, marker_at: float) -> bool:
    """A frame for the command's shell or job that says it ended, arriving after its ``completed`` marker existed:
    ``shell.exited`` with ``exited``, or a shell job's update with ``completed``."""
    return any(ours(f, shells, script) and (f.get("at") or 0) >= marker_at and (
        (f["type"] == "shell.exited" and f.get("status") == "exited") or
        (f["type"] == "experimental.job.updated" and f.get("kind") == "shell" and f.get("status") == "completed"))
        for f in frames)


def message_view(message: dict[str, Any]) -> dict[str, Any]:
    """A message as leg 3 records it: its id, type and the types of its parts, never their content."""
    parts = message.get("content") or message.get("parts") or []
    return {"id": message.get("id"), "type": message.get("type"),
            "parts": [p.get("type") for p in parts if isinstance(p, dict)] if isinstance(parts, list) else []}


def waking(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The messages a quiet session would not add: every type but the idle marker."""
    return [m for m in messages if m.get("type") != IDLE_MESSAGE]


def wake_signals(frames: list[dict[str, Any]], messages: list[dict[str, Any]], requests: int, sid: str
                 ) -> dict[str, Any]:
    """What a wake shows: new messages of any type but the idle marker, execution starts for the session, and model
    requests."""
    return {"messages": [m.get("type") for m in waking(messages)],
            "execution_starts": sum(f["type"] == "session.execution.started" and f.get("session") == sid
                                    for f in frames),
            "model_requests": requests}


def background_measurement(ctx: Context, timing: Timing | None = None, *, held: bool = False) -> dict[str, Any]:
    """Run the command and let the turn end; with ``held``, post one prompt held (``resume: false``) after it. Keep the
    server and one event stream open until ``window_s`` after the ``completed`` marker, then post one more prompt (the
    detector control: a known wake on the same instruments) and read what its model request carries."""
    timing = timing or DEFAULT
    work = ctx.work / ("background-held" if held else "background")
    cmd = command(work, timing)
    project = work / "project"
    script = "hq_background.py"
    llm = model.start("responses", [shell_call(cmd, timing), {"text": "done"}, {"text": "after"}])
    events: list[dict[str, Any]] = []
    lock = threading.Lock()

    def keep(event: dict[str, Any]) -> None:
        with lock:
            events.append({**event, "_at": time.time()})

    def frames_since(at: float) -> list[dict[str, Any]]:
        with lock:
            return [frame(e) for e in events if e["_at"] >= at]

    observed: dict[str, Any] = {"held": held}
    try:
        with serve_with_model(ctx, work, llm) as server:
            sid = session(server, str(project.resolve()))
            stream = EventStream(server.client, keep, server.alive)
            try:
                stream.start()
                if not stream.connected.is_set() or stream.last_error:
                    raise RuntimeError("the event stream was not connected")
                server.client.post(f"/api/session/{sid}/prompt", {"id": "msg_hq_background", "text": "HQ_BACKGROUND"})
                until((project / "started").exists, "the command start")
                until(lambda: tool_part(server, sid), "the timed-out call's end", seconds=timing.call_s)
                observed["completed_when_call_ended"] = (project / "completed").exists()
                until(lambda: not active(server, sid), "the turn end")
                ended = time.time()
                seen = {m.get("id") for m in opencode._messages(server, sid)}
                requests = len(main_requests(llm))
                if held:
                    server.client.post(f"/api/session/{sid}/prompt",
                                       {"id": "msg_hq_held", "text": "HQ_HELD", "resume": False})
                until((project / "completed").exists, "the command's completion",
                      seconds=timing.command_s + timing.call_s)
                marker_at = (project / "completed").stat().st_mtime
                time.sleep(max(0.0, marker_at + timing.window_s - time.time()))
                window = frames_since(ended)
                shells = {f["shell"] for f in frames_since(0) if f.get("shell") and ours(f, set(), script)}
                new = [m for m in opencode._messages(server, sid) if m.get("id") not in seen]
                observed["window"] = wake_signals(window, new, len(main_requests(llm)) - requests, sid)
                # Each frame without its time or command: a command names the interpreter's host path.
                observed["frames_after_turn"] = scrub(
                    [{k: v for k, v in f.items() if k not in ("at", "command")} for f in window], work)
                observed["messages_after_turn"] = [message_view(m) for m in new]
                observed["completion_frame_after_marker"] = completion_frame(window, shells, script, marker_at)
                observed["completed"] = (project / "completed").exists()
                # The detector control, and the request after the window.
                posted = time.time()
                before = len(main_requests(llm))
                seen |= {m.get("id") for m in new}
                server.client.post(f"/api/session/{sid}/prompt", {"id": "msg_hq_after", "text": "HQ_AFTER"})
                until(lambda: len(main_requests(llm)) > before, "the detector prompt's model request")
                until(lambda: not active(server, sid), "the detector turn end")
                after = [m for m in opencode._messages(server, sid) if m.get("id") not in seen - {"msg_hq_held"}]
                ids = [m.get("id") for m in waking(after)]
                # Up to the detector's own prompt: what follows it is its turn's answer.
                observed["detector"] = wake_signals(frames_since(posted), after, len(main_requests(llm)) - before,
                                                    sid)
                observed["detector_messages"] = ids[:ids.index("msg_hq_after") + 1] if "msg_hq_after" in ids else ids
                observed["messages_after_window"] = [message_view(m) for m in after]
                body = json.dumps(main_requests(llm)[before].get("body") or {})
                observed["final_request"] = {"background_tag": BACKGROUND_TAG in body,
                                             "completed_output": COMPLETED_OUTPUT in body}
            finally:
                stream.close()
        return observed
    finally:
        llm.close()


def background_verdict(observed: dict[str, Any]) -> list[str]:
    notes = []
    if observed.get("completed") is not True or observed.get("completion_frame_after_marker") is not True:
        notes.append("control: no completion frame for the command arrived after its completed marker")
    detector = observed.get("detector") or {}
    if not (detector.get("messages") and detector.get("execution_starts") and detector.get("model_requests")):
        notes.append("control: the known wake did not show as a message, an execution start and a model request")
    if observed.get("completed_when_call_ended") is not False:
        notes.append("control: the command had completed when its call ended")
    if notes:
        return notes  # a leg without its controls fails: never a "none"
    window = observed.get("window") or {}
    if window.get("messages") or window.get("execution_starts") or window.get("model_requests"):
        notes.append("the session saw a new message, execution or model request after the turn's end")
    expected = (["msg_hq_held"] if observed.get("held") else []) + ["msg_hq_after"]
    if observed.get("detector_messages") != expected:
        notes.append("another message came before the prompt after the window")
    final = observed.get("final_request") or {}
    if final.get("background_tag") is not False or final.get("completed_output") is not False:
        notes.append("the request after the window carried the background command's result")
    return notes


def background_check(ctx: Context, *, held: bool) -> Outcome:
    observed = background_measurement(ctx, held=held)
    notes = background_verdict(observed)
    return Outcome(FAIL if notes else PASS, {"background.no_wake" + ("_held" if held else ""): observed}, notes)


# ------------------------------------------------------------------------------------- the MCP hold


def mcp_server_script(work: Path, hold_s: float) -> Path:
    """A stdio MCP server with one tool, ``harness_wait``, that answers after ``hold_s``: the typed wait's longest
    hold, carried by the call the Lead's projected MCP config bounds."""
    work.mkdir(parents=True, exist_ok=True)
    script = work / "hq_mcp.py"
    script.write_bytes((
        "import json,sys,time\n"
        "def send(m):\n"
        " sys.stdout.write(json.dumps(m)+'\\n'); sys.stdout.flush()\n"
        "for line in sys.stdin:\n"
        " m=json.loads(line); i=m.get('id'); meth=m.get('method')\n"
        " if i is None: continue\n"
        " if meth=='initialize':\n"
        "  send({'jsonrpc':'2.0','id':i,'result':{'protocolVersion':m['params'].get('protocolVersion','2024-11-05'),"
        "'capabilities':{'tools':{}},'serverInfo':{'name':'hq','version':'1'}}})\n"
        " elif meth=='tools/list':\n"
        "  send({'jsonrpc':'2.0','id':i,'result':{'tools':[{'name':'harness_wait','description':'wait',"
        "'inputSchema':{'type':'object','properties':{}}}]}})\n"
        " elif meth=='tools/call':\n"
        f"  time.sleep({hold_s!r})\n"
        "  send({'jsonrpc':'2.0','id':i,'result':{'content':[{'type':'text','text':'HQ_MCP_HELD'}]}})\n"
        " else:\n"
        "  send({'jsonrpc':'2.0','id':i,'result':{}})\n").encode())
    return script


def mcp_config(base_url: str, script: Path) -> dict[str, Any]:
    """The qualifier's config with one MCP server, set as the Lead's projected server is (its timeout among them),
    with this probe's command in place of AEW's."""
    from aew.harness.opencode import projection

    [lead] = projection.lead_config()["mcp"]["servers"].values()
    server = {**{k: v for k, v in lead.items() if k != "environment"}, "command": [sys.executable, str(script)]}
    return {**opencode.server_config(base_url), "mcp": {"servers": {"hq": server}}}


def mcp_hold_measurement(ctx: Context, timing: Timing | None = None) -> dict[str, Any]:
    timing = timing or DEFAULT
    work = ctx.work / "mcp-hold"
    script = mcp_server_script(work, timing.mcp_hold_s)
    llm = model.start("responses", [{"call": ["hq_harness_wait", "hq.harness_wait", "harness_wait"], "arguments": {}},
                                    {"text": "done"}])
    observed: dict[str, Any] = {"hold_seconds": timing.mcp_hold_s}
    try:
        config = mcp_config(llm.base_url, script)
        observed["execution_ms"] = config["mcp"]["servers"]["hq"].get("timeout", {}).get("execution")
        with opencode.serve(ctx.binary, work, ctx.env, config, {"OPENAI_API_KEY": opencode.SYNTHETIC_KEY}) as server:
            sid = session(server, str((work / "project").resolve()))
            server.client.post(f"/api/session/{sid}/prompt", {"id": "msg_hq_mcp", "text": "HQ_MCP"})
            until(lambda: main_requests(llm), "the model request")
            start = time.monotonic()
            try:
                part = until(lambda: tool_part(server, sid), "the MCP call's end",
                             seconds=timing.mcp_hold_s + timing.call_s)
            except TimeoutError:
                part = None
            observed["call_ended"] = part is not None
            observed["call_seconds"] = round(time.monotonic() - start, 2) if part is not None else None
            observed["part"] = scrub(part_view(part), work) if part is not None else None
            observed["tool_offered"] = any(t.endswith("harness_wait") for r in main_requests(llm)[:1]
                                           for t in r.get("tools") or [])
        return observed
    finally:
        llm.close()


def mcp_hold_verdict(observed: dict[str, Any]) -> list[str]:
    if observed.get("tool_offered") is not True:
        return ["control: the probe's MCP tool was not offered to the model"]
    if not isinstance(observed.get("execution_ms"), int):
        return ["control: the projected MCP config set no execution timeout"]
    part = observed.get("part") or {}
    if observed.get("call_ended") is not True:
        return ["the MCP call did not end within the hold and the margin"]
    if part.get("status") != "completed" or "HQ_MCP_HELD" not in str(part.get("text")):
        return ["the MCP call ended before the held wait answered"]
    return []


def mcp_hold_check(ctx: Context) -> Outcome:
    observed = mcp_hold_measurement(ctx)
    notes = mcp_hold_verdict(observed)
    return Outcome(FAIL if notes else PASS, {"background.mcp_hold": observed}, notes)


def checks() -> list[Check]:
    """Slow and opt-in: each runs past the foreground default (and the MCP hold past 600 s)."""
    return [Check("background.model_view", model_view_check, slow=True, measures=("background.model_view",),
                  says="leg 1: the timed-out call's part status and the output text the model receives"),
            Check("background.contained_kill", contained_kill_check, slow=True, platform=VM,
                  measures=("background.contained_kill",),
                  says="leg 2a: in an implementer run's layout, killing the server's tree ends the command (marker)"),
            Check("background.uncontained_kill", uncontained_kill_check, slow=True,
                  measures=("background.uncontained_kill",),
                  says="leg 2b: uncontained, the same, with the command's pid, pgid and sid against the tree's"),
            Check("background.no_wake", lambda c: background_check(c, held=False), slow=True,
                  measures=("background.no_wake",),
                  says="leg 3: the command's later end wakes no session and reaches no model request"),
            Check("background.no_wake_held", lambda c: background_check(c, held=True), slow=True,
                  measures=("background.no_wake_held",),
                  says="leg 3, held: a held prompt stays held through the command's end"),
            Check("background.mcp_hold", mcp_hold_check, slow=True, measures=("background.mcp_hold",),
                  says="the typed wait's MCP call, under the Lead's projected config, outlives a 600 s hold")]
