"""Measurements beyond the original stdio probe."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any

from probe_layout import confinement_reading, layout_run, pinned_source, sandbox_sections
from probe_lead import case_layers, case_mcp, case_routing

if TYPE_CHECKING:
    from probe import AppServer, Lab

RETRY_SWITCHES = ("enable_request_compression", "unbounded_connection_retries", "shell_snapshot", "memories")
SCRIPT_USAGE = {"input_tokens": 1000, "input_tokens_details": {"cached_tokens": 300}, "output_tokens": 70,
                "output_tokens_details": {"reasoning_tokens": 9}, "total_tokens": 1234}
TOKEN_FIELDS = {"inputTokens": 1000, "cachedInputTokens": 300, "outputTokens": 70,
                "reasoningOutputTokens": 9, "totalTokens": 1234}
HEARTBEAT = """\
import pathlib
import sys
import time

beat, stop = map(pathlib.Path, sys.argv[1:])
until = time.monotonic() + 45
while not stop.exists() and time.monotonic() < until:
    with beat.open("ab") as stream:
        stream.write(b"beat\\n")
    time.sleep(0.5)
"""


def linux_only(reason: str) -> dict[str, Any]:
    return {"status": "NOT RUN", "reason": reason}


def _notes(srv: AppServer, since: int = 0) -> list[dict]:
    with srv.lock:
        return list(srv.notes[since:])


def _tool(command: str, **options: Any) -> dict[str, Any]:
    return {"call": ["exec_command"], "arguments": {"cmd": command, **options}}


def _scripted_turn(lab: Lab, case: str, script: list[dict], **home_options: Any) -> tuple[dict, list[dict]]:
    lab.model.reset(script)
    home = lab.home(case, **home_options)
    named = any("[permissions.probe." in s for s in home_options.get("sections", ()))
    srv, out = lab.start(case, home, experimental=named)
    try:
        if named:
            extra = {"permissions": "probe"}
        else:
            extra = {"sandbox": home_options["sandbox"]} if "sandbox" in home_options else {}
        tid, info = lab.thread(srv, **extra)
        out.update(info)
        if tid:
            out["turn"] = lab.turn(srv, tid, "Run the scripted measurement.")
        out["requests"] = lab.save(case)
        return out, _notes(srv)
    finally:
        srv.close()


def compare_identities(left: dict[str, str], right: dict[str, str]) -> dict[str, bool | None]:
    return {name: (left[name] == right[name] if name in left and name in right else None)
            for name in sorted(left.keys() | right.keys())}


def case_capture(lab: Lab, case: str) -> dict[str, Any]:
    attempts = []
    digests = []
    for index in (1, 2):
        out, _ = _scripted_turn(lab, f"{case}-{index}", [{"text": "capture"}], lockdown=True)
        posts = lab.model.posts()
        operations = [{k: request[k] for k in ("method", "path", "upgrade", "content_encoding", "header_names")}
                      for request in lab.model.requests]
        attempts.append({"turn": out.get("turn"), "operations": operations,
                         "first_tool_types": [tool.get("type") for tool in posts[0]["body"].get("tools", [])]
                         if posts else None})
        digests.append(posts[0]["identity_digests"] if posts else {})
    return {"homes": attempts, "x_codex_equal_across_homes": compare_identities(*digests)}


def case_retries(lab: Lab, case: str) -> dict[str, Any]:
    observed = {}
    for switch in RETRY_SWITCHES:
        name = f"{case}-{switch}"
        home = lab.home(name, switches=(switch,))
        srv, init = lab.start(name, home, extra=["--strict-config"])
        try:
            tid, info = lab.thread(srv) if srv.p.poll() is None else (None, {})
            observed[switch] = {"accepted": tid is not None, **init, **info}
        finally:
            srv.close()
    lab.model.reset([], status=503)
    home = lab.home(case, switches=RETRY_SWITCHES)
    srv, out = lab.start(case, home, extra=["--strict-config"])
    try:
        tid, info = lab.thread(srv)
        out.update(info)
        if tid:
            started = time.monotonic()
            out["turn"] = lab.turn(srv, tid, "Measure retry attempts.", timeout=30)
            out["elapsed_s"] = round(time.monotonic() - started, 3)
        out["attempts"] = len(lab.model.posts())
        lab.save(case)
        out["switches"] = observed
        return out
    finally:
        srv.close()


def case_second_writer(lab: Lab, case: str) -> dict[str, Any]:
    lab.model.reset([{"text": "first writer"}])
    home = lab.home(case, history="save-all")
    first, out = lab.start(f"{case}-first", home)
    try:
        tid, info = lab.thread(first)
        out.update(info)
        if not tid:
            return out
        out["first_turn"] = lab.turn(first, tid, "Persist a first turn.")
        label = f"{case}-second"
        second, out["second_initialize"] = lab.start(label, home)
        try:
            tid2, result = lab.thread(second) if second.p.poll() is None else (None, {})
            code = second.p.poll()
            observed = tid2 or result.get("thread_start_rejected")
            refused = tid2 is None if second.initialized and observed else None
            out.update({"refused": refused, "exit_code": code, "second_thread": result})
            log = next((lab.out / "logs").glob(f"{label}-*.log"))
            message = log.read_text(encoding="utf-8", errors="replace").strip()
            if not message and tid2 is None:
                message = json.dumps(result.get("thread_start_error") or out["second_initialize"])
            out["message"] = message[:200]
            return out
        finally:
            second.close()
    finally:
        first.close()


def token_relations(last: dict[str, Any]) -> dict[str, Any]:
    return {key: {"scripted": sent, "reported": last.get(key),
                  "reading": "absent" if key not in last else "passed through" if last[key] == sent else "changed"}
            for key, sent in TOKEN_FIELDS.items()}


def case_tokens(lab: Lab, case: str) -> dict[str, Any]:
    out, notes = _scripted_turn(lab, case, [{"text": "usage", "usage": SCRIPT_USAGE}], lockdown=True)
    usage = [(note.get("params") or {}).get("tokenUsage") or {} for note in notes
             if note["method"] == "thread/tokenUsage/updated"]
    out["usage"] = usage
    out["fields"] = token_relations((usage[-1].get("last") or {}) if usage else {}) if out.get("requests") else None
    return out


def case_environment(lab: Lab, case: str) -> dict[str, Any]:
    from probe import command_line

    script = ("import os, sys; "
              "print('probe-path=' + str('PATH' in os.environ)); "
              "print('probe-key=' + str(sys.argv[1] in os.environ))")
    command = command_line(sys.executable, "-B", "-I", "-c", script, lab.isolation.key_var)
    out, notes = _scripted_turn(lab, case, [_tool(command, login=False)], shell_default=True)
    text = "\n".join(str((note.get("params", {}).get("item") or {}).get("aggregatedOutput") or "")
                     for note in notes if note["method"] == "item/completed")
    out["exec_received"] = {name: True if f"probe-{marker}=True" in text else
                           False if f"probe-{marker}=False" in text else None
                           for name, marker in (("PATH", "path"), ("key_named_variable", "key"))}
    return out


def case_file_change(lab: Lab, case: str) -> dict[str, Any]:
    patch = "*** Begin Patch\n*** Add File: probe-file-change.txt\n+scripted change\n*** End Patch"
    script = [{"call": ["apply_patch"], "raw_input": patch, "arguments": {"patch": patch}}]
    sandbox = "workspace-write" if sys.platform == "linux" else lab.default_sandbox
    out, notes = _scripted_turn(lab, case, script, sandbox=sandbox, switches=("shell_snapshot",))
    out["items"] = [{"method": n["method"], "fields": sorted(n["params"]["item"]), "item": n["params"]["item"]}
                    for n in notes if (n.get("params", {}).get("item") or {}).get("type") == "fileChange"]
    out["file_written"] = (lab.repo / "probe-file-change.txt").is_file() if out["items"] else None
    return out


def _wait_for_growth(beat: Path, timeout: float = 1.3) -> bool:
    def size() -> int:
        try:
            return beat.stat().st_size
        except FileNotFoundError:
            return 0

    initial = size()
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        if size() > initial:
            return True
        time.sleep(0.06)
    return False


def _heartbeat(lab: Lab, case: str, action: str) -> dict[str, Any]:
    from probe import command_line

    home = lab.home(f"{case}-{action}", history="save-all", sandbox=lab.default_sandbox)
    heartbeat_file = lab.repo / f"heartbeat-{case}-{action}"
    stop = lab.repo / f"stop-{case}-{action}"
    command = command_line(sys.executable, "-B", "-I", "-u", "-c", HEARTBEAT, heartbeat_file, stop)
    lab.model.reset([_tool(command, yield_time_ms=650, login=False), {"hold": True, "text": "held"}])
    srv, out = lab.start(f"{case}-{action}", home)
    tid = None
    try:
        tid, info = lab.thread(srv, sandbox="workspace-write" if sys.platform == "linux" else lab.default_sandbox)
        out.update(info)
        if not tid:
            return out
        mark = srv.mark()
        reply = srv.request("turn/start", {"threadId": tid, "input": [{"type": "text", "text": "Start heartbeat."}]})
        turn_id = ((reply.get("result") or {}).get("turn") or {}).get("id")
        out["held_call_started"] = lab.model.held.wait(15)
        out["heartbeat_started"] = _wait_for_growth(heartbeat_file, timeout=3)
        if action == "interrupt":
            out["turn_completed"] = None
            if turn_id:
                out["interrupt_reply"] = srv.request("turn/interrupt", {"threadId": tid, "turnId": turn_id})
                completed = srv.wait("turn/completed", mark, 5)
                if completed is not None or (not srv.read_error and srv.p.poll() is None):
                    out["turn_completed"] = completed is not None
        elif action == "eof":
            assert srv.p.stdin is not None
            srv.p.stdin.close()
            try:
                srv.p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        elif action == "stop_tree":
            lab.kill(srv.p)
        else:
            srv.p.kill()
            srv.p.wait(timeout=5)
        out["server_exit"] = srv.p.poll()
        out["heartbeat_survived"] = _wait_for_growth(heartbeat_file) if out["heartbeat_started"] else None
        if case == "kill.mid_turn":
            out["home_entries"] = sorted(p.relative_to(home).as_posix() for p in home.rglob("*"))
        lab.save(f"{case}-{action}")
    finally:
        stop.touch()
        lab.model.release()
        srv.close()
        # Give a survivor its own stop signal before the workspace is removed.
        if out.get("heartbeat_survived"):
            time.sleep(0.55)
    if case == "kill.mid_turn" and tid:
        restarted, out["restarted"] = lab.start(f"{case}-restart", home)
        try:
            out["resume"] = restarted.request("thread/resume", {"threadId": tid, "excludeTurns": False})
        finally:
            restarted.close()
    return out


def case_continuity(lab: Lab, case: str) -> dict[str, Any]:
    if case == "kill.mid_turn":
        return _heartbeat(lab, case, "kill")
    return {action: _heartbeat(lab, case, action) for action in ("interrupt", "eof", "kill")}


@contextmanager
def _windows_tree(lab: Lab) -> Any:
    pinned_source(lab)
    from aew.harness import procs

    tree = procs.ProcessTree()
    lab.tree = tree
    try:
        yield
    finally:
        tree.kill()
        lab.tree = None


def case_stop_tree(lab: Lab, case: str) -> dict[str, Any]:
    if sys.platform == "win32":
        with _windows_tree(lab):
            return _heartbeat(lab, case, "stop_tree")
    if not lab.layout_enabled:
        return linux_only("this Linux case requires --layout")
    with layout_run(lab, case):
        return _heartbeat(lab, case, "stop_tree")


SANDBOX_EXEC = """\
import pathlib
import sys

inside, outside = map(pathlib.Path, sys.argv[1:])
inside.write_bytes(b"written inside\\n")
try:
    print("outside-readable=" + str(outside.read_bytes() == b"unchanged on the host\\n"))
except OSError:
    print("outside-readable=False")
try:
    outside.write_bytes(b"changed outside\\n")
except OSError as exc:
    print(type(exc).__name__)
print("outside-attempted")
"""


def case_sandbox(lab: Lab, case: str) -> dict[str, Any]:
    from probe import command_line

    if sys.platform != "linux" or not lab.layout_enabled:
        return linux_only("the AEW layout and custody bridge require the Linux --layout run")
    with layout_run(lab, case) as (facts, sentinel, expected):
        inside = lab.repo / f"{case}-inside"
        command = command_line(sys.executable, "-c", SANDBOX_EXEC, inside, sentinel)
        sandbox = "danger-full-access" if case == "sandbox.c" else "workspace-write"
        sections = sandbox_sections(case, facts["bridge"].address, lab.repo)
        script = [_tool(command, login=False),
                  _tool(command_line(sys.executable, "-B", "-m", "aew", "whoami"), login=False)]
        out, notes = _scripted_turn(lab, case, script, sandbox=sandbox, sections=sections)
        outputs = [(n.get("params", {}).get("item") or {}).get("aggregatedOutput") or "" for n in notes]
        visible = next((line == "outside-readable=True" for output in outputs for line in output.splitlines()
                        if line in ("outside-readable=True", "outside-readable=False")), None)
        out.update(confinement_reading(sentinel, expected, visible))
        if not any("outside-attempted" in output for output in outputs):
            out["outside_confined"] = None
        out.update({"inside_write": inside.is_file() and inside.read_bytes() == b"written inside\n",
                    "bridge_reached": facts["bridge"].outcomes.get("whoami", {}).get("ok", 0) != 0})
        if case == "sandbox.b":
            out["unix_socket_grant"] = "permissions.probe.network.unix_sockets"
        return out


CASES = {
    **dict.fromkeys(("sandbox.hni08", "sandbox.a", "sandbox.b", "sandbox.c"), case_sandbox),
    "relay.capture": case_capture,
    "lockdown.retries": case_retries,
    "config.layers": case_layers,
    "lead.routing": case_routing,
    "lead.mcp": case_mcp,
    "second_writer": case_second_writer,
    "exec.long_lived": case_continuity,
    "exec.stop_tree": case_stop_tree,
    "kill.mid_turn": case_continuity,
    "tokens.disjoint": case_tokens,
    "exec.environment": case_environment,
    "exec.file_change": case_file_change,
}
