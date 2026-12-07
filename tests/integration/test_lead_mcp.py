"""The `aew-lead` MCP server inside a real Lead session (F15.1 slice C; typed-lead-surface-design-v0.2 §4.1, §4.3):
the Lead's harness (a scripted MCP client here) spawns `aew lead mcp`, which holds no credential and forwards every
call to the session's broker. Custody is checked the way the Lead-session tests check it: no credential in the
server's environment, the transcript, the output or any file; the server refuses to start without a live broker or
with a credential in its environment; after a takeover the harness keeps running and the server never fabricates an
answer."""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from aewflow import create_planned_ticket, lead_project
from conftest import IS_WINDOWS, clean_env, run_aew
from fake_harness import contains_credential, credential_hits
from invariants import assert_control_invariants
from lead_text import lead_json

from aew.engine import reports
from aew.surface import readable

PROBE = Path(__file__).resolve().parents[1] / "helpers" / "mcp_probe_agent.py"
HANDSHAKE = [{"rpc": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                              "clientInfo": {"name": "probe", "version": "0"}}},
             {"notify": "notifications/initialized"}, {"rpc": "tools/list"}]


def _argv(tmp_path: Path, name: str, steps: list[dict], profile: str = "normal") -> tuple[list[str], Path]:
    script, transcript = tmp_path / f"{name}.json", tmp_path / f"{name}.jsonl"
    script.write_text(json.dumps(steps), encoding="utf-8")
    return ["lead", "session", "--", sys.executable, str(PROBE), "--script", str(script), "--transcript",
            str(transcript), "--profile", profile], transcript


def _records(transcript: Path) -> list[dict]:
    return [json.loads(line) for line in transcript.read_text(encoding="utf-8").splitlines()]


def _content(record: dict) -> dict:
    return record["reply"]["result"]["structuredContent"]


def _rev(p) -> int:
    return p.ok("lead", "show")["revision"]


def test_through_the_real_adapter_the_text_is_readable_and_the_structured_content_is_the_result(tmp_path):
    """E121, through a real session's `aew lead mcp`: the head, the Lead's JSON, the last two lines; and a refusal."""
    p = lead_project(tmp_path)
    wid = create_planned_ticket(p, tmp_path)
    argv, transcript = _argv(tmp_path, "readable", [*HANDSHAKE, {"call": "status", "arguments": {"work_id": wid}},
                                                    {"call": "work_show", "arguments": {"work_id": "T-9999"}}])
    res = run_aew("-C", str(p.root), *argv, env={"AEW_LEAD_TOKEN": p.token}, timeout=600)
    assert res.returncode == 0, res.stderr
    r = _records(transcript)
    shown, refused = r[3]["reply"]["result"], r[4]["reply"]["result"]
    lines = shown["content"][0]["text"].split("\n")
    assert lines[0] == f"status: done ({wid}: READY)" and lines[1].startswith("next: ") and lines[-2:] == lines[:2]
    full = shown["structuredContent"]
    assert full["surface"] == "aew/surface/v1" and full["policy_binding"] is None and not shown["isError"]
    assert lead_json(shown["content"][0]["text"]) == readable.for_the_lead(full)
    assert refused["isError"] and refused["content"][0]["text"].startswith(
        "work_show: stopped at work_show (not_found): no work unit T-9999")


def test_the_lead_drives_aew_through_mcp_and_nothing_in_it_holds_the_credential(tmp_path):
    p = lead_project(tmp_path)
    wid = create_planned_ticket(p, tmp_path)
    blocked = create_planned_ticket(p, tmp_path, title="A running Ticket without report evidence")
    p.lead("work", "assign", blocked)
    p.lead("work", "transition", blocked, "--to", "RUNNING")
    rev = _rev(p)
    env_file = tmp_path / "server-env.json"
    argv, transcript = _argv(tmp_path, "lead", [
        *HANDSHAKE,
        {"call": "status", "arguments": {}},
        {"call": "checkpoint", "arguments": {"note": "paused", "next": "start T-0001"}},
        {"call": "work_show", "arguments": {"work_id": wid, "explain": True}},
        {"call": "nope", "arguments": {}},
        # every catalog row is built since E6a: a stage call naming no Ticket instead
        {"call": "ticket_prepare", "arguments": {}},
        {"call": "cli", "arguments": {"argv": ["status"]}},
        {"call": "checkpoint", "arguments": {"bogus": True}},
        {"server_env": str(env_file)},
        {"call": "status", "arguments": {"work_id": wid}},
        # The binding matches, so the request reaches the step and its ordinary gate refuses the missing evidence.
        {"call": "ticket_request_review", "arguments": {"work_id": blocked, "prior_value": "RUNNING"}},
    ])
    res = run_aew("-C", str(p.root), *argv, env={"AEW_LEAD_TOKEN": p.token}, timeout=600)
    assert res.returncode == 0, res.stderr
    r = _records(transcript)
    init, listed = r[0]["reply"]["result"], r[2]["reply"]["result"]
    assert init["serverInfo"]["name"] == "aew-lead"
    # No cli; `map` because a new project's maps.reads is on (F15.8).
    assert [t["name"] for t in listed["tools"]] == [
        "status", "resume", "work_show", "harness_status", "harness_wait", "checkpoint", "report_write", "consult",
        "consult_show", "steering", "resolve", "ticket_draft", "ticket_start", "ticket_request_review",
        "ticket_request_verification", "ticket_prepare", "integration_publish", "message_send", "map"]
    assert _content(r[3])["ok"] and _content(r[3])["revision"] == rev
    assert _content(r[4])["ok"] and _content(r[4])["revision"] == rev + 1
    explained = _content(r[5])
    assert explained["result"]["channel"] == "lead_mcp" and explained["result"]["entrypoint"] == "work.assign"
    codes = [r[i]["reply"]["error"]["data"]["adapter_input_error"]["code"] for i in (6, 7, 8, 9)]
    assert codes == ["UNKNOWN_TOOL", "INVALID_ARGUMENTS", "TOOL_NOT_EXPOSED", "INVALID_ARGUMENTS"]
    refused = _content(r[12])  # opened and stopped its intent (two commits), committing no step of its own
    assert not refused["ok"] and refused["stopped"]["at"] == "work.transition" and refused["completed_steps"] == []
    from aew.engine.api import Engine

    assert Engine.discover(p.root).stage_intent(refused["stage_intent_id"])["ingress"] == "mcp"
    assert _rev(p) == rev + 3  # the refused calls committed nothing; the stage only its journal
    start = next(a for a in _content(r[11])["projection"]["actions"] if a["action"] == "ticket_start")
    assert start["callable"] is True and start["cli_fallback"][:2] == ["work", "assign"]  # built (M4-E E5a)
    # Custody: the server's environment, the transcript, the session's output and every file.
    env = json.loads(env_file.read_text(encoding="utf-8"))
    assert "AEW_LEAD_TOKEN" not in env["names"] and not env["credential_shaped"], env
    assert {"AEW_LEAD_BROKER", "AEW_LEAD_BROKER_KEY"} <= set(env["names"])
    assert not {"AEW_INVOCATION_TOKEN", "AEW_AGENT_ENDPOINT", "AEW_AGENT_KEY"} & set(env["names"])
    end = r[-1]
    assert end["i"] == "end" and end["server_exit"] == 0, end
    assert "AEW_LEAD_TOKEN" not in end["own_env"]["names"] and not end["own_env"]["credential_shaped"]
    for blob in (transcript.read_text(encoding="utf-8"), res.stdout, res.stderr, end["server_stderr"]):
        assert p.token not in blob and not contains_credential(blob)
    assert not credential_hits(tmp_path), "a credential string was left in a file"
    assert_control_invariants(p)


def test_mcp_report_write_uses_the_live_brokers_session_and_returns_an_explicit_read(tmp_path):
    p = lead_project(tmp_path)
    body = "A report written through the live MCP broker.\n\x1b[31mred\x1b[0m"
    argv, transcript = _argv(tmp_path, "report", [
        *HANDSHAKE,
        {"call": "status", "arguments": {}},
        {"call": "report_write", "arguments": {"title": "Answer", "body": body}},
        {"call": "resume", "arguments": {}},
    ])
    res = run_aew("-C", str(p.root), *argv, env={"AEW_LEAD_TOKEN": p.token}, timeout=600)
    assert res.returncode == 0, res.stderr
    records = _records(transcript)
    written, resumed = _content(records[4]), _content(records[5])
    assert written["ok"] and resumed["ok"]
    report_id = written["result"]["id"]
    assert "-LS-" in report_id
    assert resumed["projection"]["reports"] == {"label": reports.LABEL,
                                                "items": [{"id": report_id, "title": "Answer"}]}
    assert "reports" not in resumed["result"]
    assert body.splitlines()[0] not in json.dumps(resumed)
    command = shlex.split(written["result"]["show"])
    assert command[0] == "aew"
    shown = p.aew(*command[1:])
    assert shown.returncode == 0, shown.stderr
    assert reports.LABEL in shown.stdout and "\\u001b[31m" in shown.stdout and "\x1b" not in shown.stdout
    assert p.ok(*command[1:], "--json")["body"] == body


def test_after_a_takeover_the_harness_keeps_running_and_the_server_never_fabricates_an_answer(tmp_path, monkeypatch):
    import aew.operator
    from aew.engine.api import Engine

    p = lead_project(tmp_path)
    sync = tmp_path / "sync"
    sync.mkdir()
    argv, transcript = _argv(tmp_path, "takeover", [
        *HANDSHAKE, {"call": "status", "arguments": {}}, {"touch": str(sync / "ready")},
        {"wait_file": str(sync / "go")}, {"call": "status", "arguments": {}}, {"call": "status", "arguments": {}},
        {"rpc": "ping"}])
    kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW} if IS_WINDOWS else {"start_new_session": True}
    proc = subprocess.Popen([sys.executable, "-m", "aew", "-C", str(p.root), *argv],
                            env=clean_env({"AEW_LEAD_TOKEN": p.token}), stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True, encoding="utf-8", **kwargs)
    deadline = time.monotonic() + 120
    while not (sync / "ready").exists() and time.monotonic() < deadline:
        time.sleep(0.1)
    assert (sync / "ready").exists(), "the Lead session never became ready"
    monkeypatch.setattr(aew.operator, "authorize", lambda challenge, **_: {"authorized_by": "operator (test)"})
    Engine.discover(p.root).lead_takeover(reason="session lost", session_label="operator")
    time.sleep(1.5)  # the broker's watchdog notices within a second and closes its bridge
    (sync / "go").touch()
    out, err = proc.communicate(timeout=300)
    assert json.loads(out)["superseded"], err
    r = _records(transcript)
    assert _content(r[3])["ok"]
    for record in (r[6], r[7]):
        reply = record["reply"]
        if "result" in reply:  # answered from committed state: a real StageResult that says so
            assert _content(record)["stopped"]["boundary"] == "stale_authority"
        else:  # the bridge is gone: a transport error, with no state claimed
            assert reply["error"]["code"] == -32001 and "structuredContent" not in json.dumps(reply)
    assert "error" in r[7]["reply"]  # once closed, it stays closed
    assert r[8]["reply"]["result"] == {}  # and the harness's server is still serving (read-only now)
    assert r[-1]["i"] == "end"


def test_a_wait_through_mcp_never_queues_the_next_call_on_the_same_connection(tmp_path, monkeypatch):
    """The real `aew lead mcp` process and its stdio, in front of a real broker. A `harness_wait` is in flight on the
    broker, and its run reports running until the test lets it end. A status sent then on the same connection is
    answered while the wait still waits, and the wait answers after (PR #95 review). The order is the proof, with no
    clock in it: a status queued behind the wait could only come after the wait's own answer, which comes only once
    the status has been read, or at the wait's deadline. Before 2026-11-12 this test timed the status (`< 3 s` from
    the send, which counted the MCP process's start too) and failed at 5.1 s on a loaded Windows runner."""
    from aew.engine import outbox
    from aew.engine.api import Engine
    from aew.harness import lead_broker

    p = lead_project(tmp_path)
    engine = Engine.discover(p.root)
    in_flight, released = threading.Event(), threading.Event()

    def held(runs, *, timeout=600.0, any_=False, triggers=False, lead=False, message_after=None, record_return=True,
             cap=None, lowered_from=None):
        assert message_after == {}, "a new project's typed wait observes the coordination lane"
        in_flight.set()  # each check the broker's cooperative wait makes, under its serialization
        run = runs if isinstance(runs, str) else runs[0]
        if released.is_set():
            return {"run": run, "status": "ended", "timed_out": False}
        return {"run": run, "status": "running", "timed_out": True}

    monkeypatch.setattr(engine, "harness_wait", held)
    broker = lead_broker.LeadBroker(engine, p.token)
    broker.start()
    try:
        env = clean_env(broker.env)
        env.pop("AEW_LEAD_TOKEN", None)
        kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW} if IS_WINDOWS else {}
        server = subprocess.Popen([sys.executable, "-m", "aew", "lead", "mcp"], cwd=str(p.root), env=env,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kwargs)
        assert server.stdin is not None and server.stdout is not None

        def send(rid: int, name: str, arguments: dict) -> None:
            assert server.stdin is not None
            server.stdin.write((json.dumps({"jsonrpc": "2.0", "id": rid, "method": "tools/call",
                                            "params": {"name": name, "arguments": arguments}}) + "\n").encode())
            server.stdin.flush()

        send(1, "harness_wait", {"runs": ["R-INV-0009-1"], "timeout_s": 60})  # the deadline bounds a failure only
        assert in_flight.wait(60), "the wait never reached the broker"
        send(2, "status", {})
        first = json.loads(server.stdout.readline())
        released.set()
        outbox.bump_wake(Path(engine.aew_root))  # the wait looks again now, not at its next re-check
        second = json.loads(server.stdout.readline())
        server.stdin.close()
        assert server.wait(timeout=30) == 0
    finally:
        broker.close()
    assert first["id"] == 2 and first["result"]["structuredContent"]["ok"], first
    assert second["id"] == 1, second
    assert second["result"]["structuredContent"]["result"]["timed_out"] is False, "the wait ended at its deadline"


@pytest.mark.parametrize(("extra", "why"), [
    ({}, "live Lead session"),
    ({"AEW_LEAD_BROKER": "nowhere", "AEW_LEAD_BROKER_KEY": "00" * 32, "AEW_LEAD_TOKEN": "aew1.x"}, "AEW_LEAD_TOKEN"),
    ({"AEW_LEAD_BROKER": r"\\.\pipe\aew-nowhere" if IS_WINDOWS else "/nonexistent/aew-bridge",
      "AEW_LEAD_BROKER_KEY": "00" * 32}, "not live"),
])
def test_without_a_live_broker_or_with_a_credential_it_refuses_to_start(tmp_path, extra, why):
    p = lead_project(tmp_path)
    env = clean_env(extra)
    for name in ("AEW_LEAD_BROKER", "AEW_LEAD_BROKER_KEY"):
        if name not in extra:
            env.pop(name, None)
    res = subprocess.run([sys.executable, "-m", "aew", "-C", str(p.root), "lead", "mcp"], env=env,
                         input="", capture_output=True, text=True, timeout=120,
                         creationflags=subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0)
    assert res.returncode != 0 and why in res.stderr, res.stderr
    assert res.stdout == ""  # stdout is the protocol's, and nothing was served


def test_the_projected_server_runs_this_aew_whatever_aew_comes_first_on_the_sessions_path(tmp_path):
    """E180: the Lead's MCP server is started from the projected configuration as OpenCode starts it (its command's
    first word looked up on the session's PATH, its `environment` over the session's). A stale `aew` first on that
    PATH, and a stale `aew` package on the session's PYTHONPATH, are both passed by: the server is this interpreter's,
    with this process's code, and answers the handshake. A bare `aew lead mcp` ran the stale one, and the Lead's typed
    tools failed with only "connection closed"."""
    import os
    import shutil

    from aew.engine.api import Engine
    from aew.harness import lead_broker
    from aew.harness.opencode import projection

    stale_bin = tmp_path / "stale-bin"
    stale_bin.mkdir()
    (stale_bin / "aew").write_text("#!/bin/sh\necho stale aew >&2\nexit 3\n", encoding="utf-8")
    (stale_bin / "aew").chmod(0o755)
    (stale_bin / "aew.cmd").write_text("@echo stale aew 1>&2\r\n@exit /b 3\r\n", encoding="utf-8")
    stale_pkg = tmp_path / "stale-src" / "aew"
    stale_pkg.mkdir(parents=True)
    (stale_pkg / "__init__.py").write_text("", encoding="utf-8")
    (stale_pkg / "__main__.py").write_text("import sys\nsys.stderr.write('stale aew package')\nsys.exit(3)\n",
                                           encoding="utf-8")

    p = lead_project(tmp_path)
    broker = lead_broker.LeadBroker(Engine.discover(p.root), p.token)
    broker.start()
    try:
        env = clean_env(broker.env)
        env.pop("AEW_LEAD_TOKEN", None)
        env["PATH"] = os.pathsep.join([str(stale_bin), env.get("PATH", "")])
        env["PYTHONPATH"] = str(stale_pkg.parent)
        assert shutil.which("aew", path=env["PATH"]).startswith(str(stale_bin))  # the stale one comes first
        server = projection.lead_config()["mcp"]["servers"][projection.LEAD_MCP_SERVER]
        argv = list(server["command"])
        argv[0] = shutil.which(argv[0], path=env["PATH"]) or argv[0]  # as OpenCode resolves it
        kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW} if IS_WINDOWS else {}
        proc = subprocess.Popen(argv, cwd=str(p.root), env={**env, **server.get("environment", {})},
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kwargs)
        hello = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                 "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                            "clientInfo": {"name": "probe", "version": "0"}}}
        out, err = proc.communicate((json.dumps(hello) + "\n").encode(), timeout=120)
    finally:
        broker.close()
    assert b"stale" not in err, err.decode(errors="replace")
    lines = [json.loads(line) for line in out.decode().splitlines() if line.strip()]
    assert lines and lines[0]["id"] == 1 and "serverInfo" in lines[0]["result"], (out, err)
