"""Multi-client routing and presentation of a local MCP tool."""

from __future__ import annotations

import json
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path
from typing import TYPE_CHECKING, Any

from probe_layout import WINDOWS_SYSTEM, planted_system_mounts
from probe_wire import WebSocket

if TYPE_CHECKING:
    from probe import AppServer, Lab

FORMS = ("--ignore-user-config", "--ignore-rules")
TOOL = {"name": "aew_probe_route", "description": "Return a fixed probe value.",
        "inputSchema": {"type": "object", "properties": {}}}
HERE = Path(__file__).resolve().parent


def owner(clients: tuple[AppServer, AppServer], marks: tuple[int, int]) -> list[str]:
    return [label for label, client, mark in zip(("A", "B"), clients, marks, strict=True)
            if any(req.get("method") == "item/tool/call" and
                   (req.get("params") or {}).get("tool") == TOOL["name"]
                   for req in client.server_requests[mark:])]


def _remote(lab: Lab, home: Path, endpoint: str, thread: str, help_text: str,
            token: str | None) -> dict[str, Any]:
    from probe import command_line

    if token is not None:
        return {"status": "GAP", "reason": "a Windows terminal attach is pending an isolated transport"}
    if "--remote " not in help_text or "unix://" not in help_text:
        return {"status": "NOT RUN", "reason": "CLI help names no Unix remote form"}
    script = shutil.which("script")
    if not script:
        return {"status": "NOT RUN", "reason": "the Linux script utility is required for the PTY"}
    invocation = command_line(*lab.exe, "--remote", endpoint, "resume", thread)
    log = lab.out / "logs" / "lead-remote.log"
    with log.open("wb") as output:
        child = lab.launch(home, [script, "-q", "-e", "-c", invocation, "/dev/null"],
                           stdin=subprocess.PIPE, stdout=output, stderr=output)
        try:
            time.sleep(1.5)
            code = child.poll()
        finally:
            lab.kill(child)
            if child.stdin:
                child.stdin.close()
    return {"status": "OBSERVED", "running_at_sample": code is None, "exit_code_before_stop": code,
            "terminal_output_bytes": log.stat().st_size}


def _connect(address: Path | int, token: str | None, process: Any) -> WebSocket:
    deadline = time.monotonic() + 10
    while True:
        try:
            return WebSocket.connect(address, token)
        except OSError:
            if process.poll() is not None or time.monotonic() >= deadline:
                raise
            time.sleep(0.05)


def case_routing(lab: Lab, case: str) -> dict[str, Any]:
    from probe import AppServer, offered_tools

    home = lab.home(case, lockdown=True)
    cli_help = lab.execute(home, [*lab.exe, "--help"]).stdout
    server_help = lab.execute(home, [*lab.exe, "app-server", "--help"]).stdout
    token = None
    out: dict[str, Any] = {}
    with ExitStack() as stack:
        if sys.platform == "win32":
            if not all(option in server_help for option in ("ws://", "--ws-auth", "--ws-token-file")):
                return {"status": "GAP", "reason": "app-server help has no token-authenticated loopback listener"}
            with socket.socket() as reservation:
                reservation.bind(("127.0.0.1", 0))
                address: Path | int = reservation.getsockname()[1]
            endpoint = f"ws://127.0.0.1:{address}"
            token = secrets.token_hex(32)
            token_file = home / "socket-token"
            token_file.write_bytes(token.encode())
            flags = ["--ws-auth", "capability-token", "--ws-token-file", str(token_file)]
        else:
            temp = stack.enter_context(tempfile.TemporaryDirectory(prefix="aew-cdx-"))
            address = Path(temp) / "app.sock"
            endpoint = f"unix://{address}"
            flags = []
        proc = lab.server_process(case, home, ["--listen", endpoint, *flags])

        def stop() -> None:
            lab.kill(proc)
            for pipe in (proc.stdin, proc.stdout):
                if pipe:
                    pipe.close()

        stack.callback(stop)
        try:
            a = AppServer(proc, _connect(address, token, proc))
            stack.callback(a.close)
            b = AppServer(proc, _connect(address, token, proc))
            stack.callback(b.close)
        except (ValueError, OSError, EOFError) as exc:
            return {"error": f"WebSocket framing or listener failure: {type(exc).__name__}: {exc}"}
        out["clients"] = {label: lab.initialize(client, home, experimental=True, name=f"probe-{label}")
                          for label, client in (("A", a), ("B", b))}
        tid, details = lab.thread(a, dynamicTools=[TOOL])
        out.update(details)
        if not tid:
            return out
        listed = b.request("thread/list", {"limit": 20})
        threads = (listed.get("result") or {}).get("data")
        out["thread_visible_to_b"] = any(item.get("id") == tid for item in threads) if threads is not None else None
        resume = b.request("thread/resume", {"threadId": tid})
        out["b_resume_accepted"] = "result" in resume if "id" in resume else None
        if "error" in resume:
            out["b_resume_error"] = resume["error"]
        # Reset per turn as a missing tool changes the number of follow-up model calls.
        for label, client in (("A", a), ("B", b)):
            lab.model.reset([{"call": [TOOL["name"]]}, {"text": label}])
            marks = (len(a.server_requests), len(b.server_requests))
            b_mark = b.mark()
            out[f"turn_{label.lower()}"] = lab.turn(client, tid, f"Call the probe tool on {label}.")
            posts = lab.model.posts()
            out[f"tool_present_for_{label.lower()}"] = (TOOL["name"] in offered_tools(posts[0]["body"])
                                                       if posts else None)
            if label == "A":
                seen = b.wait("turn/started", b_mark, timeout=1)
                out["b_saw_a_turn"] = (seen is not None if posts and not b.read_error and b.p.poll() is None
                                       else None)
            out[f"tool_call_delivered_to_{label.lower()}"] = owner((a, b), marks)
            lab.save(f"{case}-{label.lower()}")
        out["b_resume_kept_dynamic_tools"] = out["tool_present_for_b"] if out["b_resume_accepted"] else None
        out["remote"] = _remote(lab, lab.home("lead-remote"), endpoint, tid, cli_help, token)
    if token is not None:
        out.update(status="GAP", reason="Windows loopback attaches are configuration-only")
    return out


def case_mcp(lab: Lab, case: str) -> dict[str, Any]:
    from probe import offered_tools

    command = json.dumps(sys.executable)
    arguments = json.dumps(["-B", "-I", str(HERE / "mcp_stub.py")])
    lab.model.reset([{"text": "mcp"}])
    home = lab.home(case, lockdown=True, sections=("", "[mcp_servers.probe]", f"command = {command}",
                                                   f"args = {arguments}", "startup_timeout_sec = 10"))
    srv, out = lab.start(case, home)
    try:
        tid, info = lab.thread(srv)
        out.update(info)
        if tid:
            out["turn"] = lab.turn(srv, tid, "Read the available tools.")
        posts = lab.model.posts()
        tools = offered_tools(posts[0]["body"]) if posts else {}
        found = {name: info for name, info in tools.items() if name.endswith("probe_status")}
        out["mcp_tools"] = found
        out["direct_function"] = any(v["where"] == "tools" and v["type"] == "function" and not v["defer"]
                                     for v in found.values()) if posts else None
        out["requests"] = lab.save(case)
        return out
    finally:
        srv.close()


def _markers(body: dict[str, Any]) -> dict[str, Any]:
    from probe import offered_tools

    target = json.dumps({"instructions": body.get("instructions"), "input": body.get("input", [])})
    markers = ("probe-project-doc", "probe-project-config", "probe-home-config", "probe-home-skill",
               "probe-hook", "probe-system-config")
    return {"tools": offered_tools(body), "instructions_bytes": len(body.get("instructions") or ""),
            "input_items": [{"type": item.get("type"), "role": item.get("role")}
                            for item in body.get("input", []) if isinstance(item, dict)],
            "markers": {marker: marker in target for marker in markers}}


def case_layers(lab: Lab, case: str) -> dict[str, Any]:
    config = lab.home(case)
    help_results = [lab.execute(config, [*lab.exe, *args]).stdout for args in (["--help"], ["app-server", "--help"])]
    out: dict[str, Any] = {"flags_in_help": {flag: any(flag in result for result in help_results) for flag in FORMS}}
    if sys.platform == "win32":
        out["system"] = {"status": "NOT RUN", "path": WINDOWS_SYSTEM, "reason": "Linux mount-only system fixture"}
    project = lab.repo / ".codex"
    skill = config / "skills" / "probe-home-skill"
    for path in (project, skill):
        path.mkdir(parents=True, exist_ok=True)
    (lab.repo / "AGENTS.md").write_bytes(b"# Probe\n\nprobe-project-doc\n")
    (project / "config.toml").write_bytes(b'developer_instructions = "probe-project-config"\n')
    (skill / "SKILL.md").write_bytes(b"---\nname: probe-home-skill\ndescription: probe-home-skill\n---\n")
    (config / "hooks.json").write_bytes(b'{"hooks":{"SessionStart":[{"hooks":[{"type":"command",'
                                        b'"command":"echo probe-hook"}]}]}}\n')
    baseline = (config / "config.toml").read_bytes()
    # Top-level settings must precede the projects table.
    (config / "config.toml").write_bytes(
        b'developer_instructions = "probe-home-config"\n' + baseline
        + b"\n[projects." + json.dumps(str(lab.repo)).encode() + b']\ntrust_level = "trusted"\n')
    previous = lab.wrap
    try:
        if sys.platform == "linux":
            plant = lab.work / case / "system"
            plant.mkdir()
            (plant / "config.toml").write_bytes(b'developer_instructions = "probe-system-config"\n' + baseline)
            (plant / "requirements.toml").write_bytes(b'allowed_approval_policies = ["never"]\n')
            bwrap = shutil.which("bwrap")
            if not bwrap:
                return {**out, "error": "the Linux system-layer case requires bubblewrap"}
            mounts, method = planted_system_mounts(plant)
            lab.wrap = [*previous, bwrap, "--die-with-parent", "--dev-bind", "/", "/", *mounts, "--"]
            out["system"] = {"mount": method, "files": ["config.toml", "requirements.toml"]}
        for tag, flags in (("baseline", []), ("ignored", [f for f in FORMS if out["flags_in_help"][f]])):
            if tag == "ignored" and not flags:
                out[tag] = {"status": "NOT RUN", "reason": "neither ignore flag appears in CLI help"}
                continue
            if sys.platform == "win32" and "--ignore-user-config" in flags:
                flags.remove("--ignore-user-config")
                if not flags:
                    out[tag] = {"status": "NOT RUN", "reason": "no probe-owned Windows system config"}
                    continue
            lab.model.reset([{"text": "layers"}])
            srv, result = lab.start(f"{case}-{tag}", config, extra=flags)
            try:
                tid, reading = lab.thread(srv)
                result.update(reading)
                if tid:
                    result["turn"] = lab.turn(srv, tid, "Read the configuration.")
                posts = lab.model.posts()
                if posts:
                    result["first_request"] = _markers(posts[0]["body"])
                lab.save(f"{case}-{tag}")
                out[tag] = result
            finally:
                srv.close()
    finally:
        lab.wrap = previous
    return out
