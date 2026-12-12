"""Measure app-server behavior against an isolated, scripted loopback model."""

from __future__ import annotations

import argparse
import hashlib
import http.client
import http.server
import itertools
import json
import os
import platform
import select
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any

# Isolated Python execution does not put the script's directory on sys.path.
HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

if __name__ == "__main__":
    sys.modules["probe"] = sys.modules[__name__]

from probe_support import (  # noqa: E402
    NETWORK_MODE_WIN,
    NO_WINDOW,
    ROOT,
    Isolation,
    NetworkSampler,
    Refused,
    descendants,
    git_blob,
    loopback_namespace,
    private_directory,
    scrub,
    sha256,
    windows_parents,
    write_json,
    write_manifest,
)

MODEL = "gpt-probe"
REAL_WINDOW = 20_000
# Feature names that add model-visible surface AEW did not ask for. The lockdown case switches off those of them that
# `features list` names on the binary under test, and records the rest as absent (names drift between pins).
LOCKDOWN_CANDIDATES = (
    "multi_agent", "multi_agent_v2", "collab", "collaboration_modes", "code_mode", "code_mode_host", "code_mode_only",
    "apps", "plugins", "remote_plugin", "memory_tool", "goals", "image_generation", "web_search", "web_search_cached",
    "request_permissions_tool", "default_mode_request_user_input", "tool_suggest", "skill_search", "js_repl",
    "browser_use", "computer_use", "in_app_browser", "send_message_to_user_async", "agent_message_board",
)
USAGE = {"input_tokens": 1234, "input_tokens_details": {"cached_tokens": 200}, "output_tokens": 56,
         "output_tokens_details": {"reasoning_tokens": 7}, "total_tokens": 1290}


# --- the scripted model -------------------------------------------------------------------------------------------

def offered_tools(body: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Every tool a request offers, by name: top-level ``tools``, and any ``additional_tools`` input item's tools and
    namespaces (where 0.160.0 put them). The value says where it was found and whether it was deferred."""
    out: dict[str, dict[str, Any]] = {}

    def add(t: dict[str, Any], where: str) -> None:
        if t.get("type") == "namespace":
            for x in t.get("tools") or []:
                add(x, f"{where}:{t.get('name')}")
            return
        fn = t.get("function") if isinstance(t.get("function"), dict) else t
        if fn.get("name"):
            out[str(fn["name"])] = {"where": where, "type": t.get("type"), "defer": bool(t.get("defer_loading")),
                                    "bytes": len(json.dumps(t)),
                                    "params": sorted(((fn.get("parameters") or {}).get("properties")) or {})}

    for t in body.get("tools") or []:
        if isinstance(t, dict):
            add(t, "tools")
    for item in body.get("input") or []:
        if isinstance(item, dict) and item.get("type") == "additional_tools":
            for t in item.get("tools") or []:
                add(t, "additional_tools")
    return out


def input_text(body: dict[str, Any]) -> str:
    """All text the request's input items carry, flattened (for "did X reach the model" checks)."""
    return json.dumps(body.get("input") or [])


def surface(body: dict[str, Any]) -> dict[str, Any]:
    tools = offered_tools(body)
    instr = body.get("instructions") or ""
    roles = [i.get("role") or i.get("type") for i in body.get("input") or [] if isinstance(i, dict)]
    brief = {k: {x: v[x] for x in ("where", "defer", "bytes")} for k, v in tools.items()}
    return {"tool_count": len(tools), "tools": brief,
            "tools_bytes": len(json.dumps(body.get("tools") or [])), "instructions_bytes": len(instr),
            "input_items": len(body.get("input") or []), "input_roles": roles,
            "input_bytes": len(json.dumps(body.get("input") or [])), "keys": sorted(body)}


class Model:
    """A Responses endpoint answering from ``script`` (one entry per POST, in order; past the end, text "done").

    An entry: ``{"text": s}``, ``{"call": [names], "arguments": {...}}`` (the first offered name; ``"$cmd"`` in a
    value is filled per tool), ``{"hold": True}`` (wait for :meth:`release` before answering, noting whether the
    client went away meanwhile), and any may carry ``"usage"``.
    """

    def __init__(self) -> None:
        self.script: list[dict[str, Any]] = []
        self.requests: list[dict[str, Any]] = []
        self.held = threading.Event()
        self.abandoned = threading.Event()
        self.fallback: dict[str, Any] = {"text": "done"}
        self._release = threading.Event()
        self._lock = threading.Lock()
        self._ids = itertools.count(1)
        model = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_a: Any) -> None:
                pass

            def _json(self, code: int, obj: Any) -> None:
                raw = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(raw)
                self.close_connection = True

            def _capture(self, **extra: Any) -> dict[str, Any]:
                record = {
                    "method": self.command,
                    "path": self.path,
                    "upgrade": self.headers.get("Upgrade"),
                    "content_encoding": self.headers.get("Content-Encoding"),
                    "header_names": sorted({name.lower() for name in self.headers.keys()}),
                    "identity_digests": {
                        name.lower(): hashlib.sha256(value.encode()).hexdigest()
                        for name, value in self.headers.items() if name.lower().startswith("x-codex-")
                    },
                    **extra,
                }
                model.requests.append(record)
                return record

            def do_GET(self) -> None:  # noqa: N802 (http.server's name)
                with model._lock:
                    self._capture()
                if self.path.rstrip("/").endswith("/models"):
                    self._json(200, {"object": "list", "data": [{"id": MODEL, "object": "model"}]})
                else:
                    self._json(404, {"error": {"message": "not served"}})

            def do_POST(self) -> None:  # noqa: N802 (http.server's name)
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                try:
                    body = json.loads(raw or b"{}")
                except (ValueError, UnicodeError):
                    body = {}
                with model._lock:
                    n = sum(r["method"] == "POST" for r in model.requests)
                    turn = model.script[n] if n < len(model.script) else model.fallback
                    rec = self._capture(n=n, t=time.monotonic(), body=body,
                                        auth="present" if self.headers.get("Authorization") else "absent")
                if not self.path.rstrip("/").endswith(("/responses", "/responses/compact")):
                    self._json(404, {"error": {"message": "not served"}})
                    return
                if turn.get("status"):
                    self._json(turn["status"], {"error": {"message": "scripted refusal"}})
                    return
                if turn.get("hold"):
                    self._hold(rec)
                try:
                    self._stream(model.events(turn, body))
                except (BrokenPipeError, ConnectionResetError):
                    rec["client_gone"] = True

            def _hold(self, rec: dict[str, Any]) -> None:
                model.held.set()
                limit = time.monotonic() + 60
                while not model._release.is_set() and time.monotonic() < limit:
                    if self._closed():
                        rec["closed_before_release"] = True
                        model.abandoned.set()
                        break
                    model._release.wait(0.03)
                rec["closed_before_release"] = rec.get("closed_before_release", False) or self._closed()
                rec["released_after_s"] = round(time.monotonic() - rec["t"], 2)

            def _closed(self) -> bool:
                try:
                    ready, _, _ = select.select([self.connection], [], [], 0)
                    return bool(ready) and not self.connection.recv(1, socket.MSG_PEEK)
                except ConnectionResetError:
                    return True

            def _other(self) -> None:
                with model._lock:
                    self._capture()
                self._json(405, {"error": {"message": "method refused"}})

            def __getattr__(self, name: str) -> Any:
                if name.startswith("do_"):
                    return self._other
                raise AttributeError(name)

            def _stream(self, events: list[dict[str, Any]]) -> None:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Connection", "close")
                self.end_headers()
                for ev in events:
                    self.wfile.write(f"event: {ev['type']}\ndata: {json.dumps(ev)}\n\n".encode())
                self.wfile.flush()
                self.close_connection = True

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        self.base_url = f"http://127.0.0.1:{self._server.server_address[1]}/v1"

    def reset(self, script: list[dict[str, Any]], *, status: int | None = None) -> None:
        with self._lock:
            self.script, self.requests = list(script), []
            self.fallback = {"status": status} if status else {"text": "done"}
        self.held.clear()
        self.abandoned.clear()
        self._release.clear()

    def release(self) -> None:
        self._release.set()

    def posts(self) -> list[dict[str, Any]]:
        with self._lock:
            return [r for r in self.requests if r["method"] == "POST"]

    def events(self, turn: dict[str, Any], body: dict[str, Any]) -> list[dict[str, Any]]:
        n = next(self._ids)
        base = {"id": f"resp_{n}", "object": "response", "created_at": 1, "model": str(body.get("model") or MODEL),
                "status": "in_progress", "output": []}
        usage = dict(turn.get("usage") or {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0})
        tools = offered_tools(body)
        name = next((c for c in turn.get("call") or [] if c in tools), None)
        if name is not None:
            args = dict(turn.get("arguments") or {})
            if "$cmd" in args.values():
                args = cmd_args(tools[name]["params"])
            if tools[name]["type"] == "custom":
                done = {"id": f"ct_{n}", "type": "custom_tool_call", "status": "completed",
                        "call_id": f"call_{n}", "name": name, "input": turn["raw_input"]}
                return self.response_events(base, [done], usage)
            raw = json.dumps(args)
            done = {"id": f"fc_{n}", "type": "function_call", "status": "completed", "call_id": f"call_{n}",
                    "name": name, "arguments": raw}
            mid = [{"type": "response.output_item.added", "output_index": 0, "item": {**done, "arguments": ""}},
                   {"type": "response.function_call_arguments.done", "item_id": done["id"], "output_index": 0,
                    "arguments": raw},
                   {"type": "response.output_item.done", "output_index": 0, "item": done}]
        else:
            text = str(turn.get("text") or (f"none of {turn['call']} offered" if turn.get("call") else "done"))
            part = {"type": "output_text", "text": text, "annotations": []}
            done = {"id": f"msg_{n}", "type": "message", "status": "completed", "role": "assistant", "content": [part]}
            mid = [{"type": "response.output_item.added", "output_index": 0,
                    "item": {**done, "status": "in_progress", "content": []}},
                   {"type": "response.content_part.added", "item_id": done["id"], "output_index": 0,
                    "content_index": 0, "part": {**part, "text": ""}},
                   {"type": "response.output_text.delta", "item_id": done["id"], "output_index": 0,
                    "content_index": 0, "delta": text},
                   {"type": "response.output_text.done", "item_id": done["id"], "output_index": 0,
                    "content_index": 0, "text": text},
                   {"type": "response.content_part.done", "item_id": done["id"], "output_index": 0,
                    "content_index": 0, "part": part},
                   {"type": "response.output_item.done", "output_index": 0, "item": done}]
        if name is not None and turn.get("text"):
            held = {"id": f"msg_{n}", "type": "message", "status": "completed", "role": "assistant",
                    "content": [{"type": "output_text", "text": turn["text"], "annotations": []}]}
            return self.response_events(base, [held, done], usage)
        events = [{"type": "response.created", "response": base}, *mid,
                  {"type": "response.completed", "response": {**base, "status": "completed", "output": [done],
                                                              "usage": usage}}]
        for i, ev in enumerate(events):
            ev["sequence_number"] = i
        return events

    @staticmethod
    def response_events(base: dict, items: list[dict], usage: dict) -> list[dict]:
        events = [{"type": "response.created", "response": base}]
        for index, item in enumerate(items):
            events.extend({"type": f"response.output_item.{suffix}", "output_index": index, "item": item}
                          for suffix in ("added", "done"))
        events.append({"type": "response.completed",
                       "response": {**base, "status": "completed", "output": items, "usage": usage}})
        return [{**event, "sequence_number": index} for index, event in enumerate(events)]

    def close(self) -> None:
        self._release.set()
        self._server.shutdown()
        self._server.server_close()


def cmd_args(params: list[str]) -> dict[str, Any]:
    """Arguments for a shell tool, whichever spelling the offered tool uses."""
    if "cmd" in params:
        return {"cmd": "echo aew-probe"}
    if "command" in params:
        return {"command": "echo aew-probe"}
    return {params[0] if params else "command": "echo aew-probe"}


# --- the app-server client ----------------------------------------------------------------------------------------

class AppServer:
    """One ``codex app-server`` over stdio (newline JSON-RPC). Notifications and server requests are kept in arrival
    order; a server request is answered by :func:`answer` at once so a turn never blocks on the probe."""

    def __init__(self, process: subprocess.Popen[str], wire: Any = None) -> None:
        self.p = process
        self.wire = wire
        self.initialized = False
        self.read_error: str | None = None
        self.replies: dict[int, dict[str, Any]] = {}
        self.notes: list[dict[str, Any]] = []
        self.server_requests: list[dict[str, Any]] = []
        self.lock = threading.Lock()
        self.ids = itertools.count(1)
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _lines(self) -> Any:
        if self.wire:
            try:
                while line := self.wire.read_text():
                    yield line
            except (OSError, EOFError, ValueError) as exc:
                self.read_error = f"{type(exc).__name__}: {exc}"
                return
        else:
            assert self.p.stdout is not None
            yield from self.p.stdout

    def _read(self) -> None:
        for line in self._lines():
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            with self.lock:
                if "method" in msg and "id" in msg:
                    self.server_requests.append(msg)
                elif "method" in msg:
                    self.notes.append({**msg, "t": time.time()})
                elif "id" in msg:
                    self.replies[msg["id"]] = msg
            if "method" in msg and "id" in msg:
                self._send({"jsonrpc": "2.0", "id": msg["id"], **answer(msg)})

    def _send(self, msg: dict[str, Any]) -> None:
        if self.wire:
            try:
                self.wire.send_text(json.dumps(msg))
            except OSError:
                pass
            return
        assert self.p.stdin is not None
        try:
            self.p.stdin.write(json.dumps(msg) + "\n")
            self.p.stdin.flush()
        except (BrokenPipeError, ValueError):
            pass

    def request(self, method: str, params: dict[str, Any] | None = None, timeout: float = 30) -> dict[str, Any]:
        if method != "initialize" and not self.initialized:
            return {"error": {"message": "initialize did not complete"}}
        rid = next(self.ids)
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
        end = time.time() + timeout
        while time.time() < end:
            with self.lock:
                if rid in self.replies:
                    return self.replies.pop(rid)
            if self.p.poll() is not None:
                return {"error": {"message": f"app-server exited {self.p.returncode}"}}
            if self.read_error:
                return {"error": {"message": f"transport closed: {self.read_error}"}}
            time.sleep(0.05)
        return {"error": {"message": f"timeout: {method}"}}

    def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params or {}})

    def wait(self, method: str, since: int = 0, timeout: float = 30) -> dict[str, Any] | None:
        end = time.time() + timeout
        while time.time() < end:
            with self.lock:
                hit = next((n for n in self.notes[since:] if n.get("method") == method), None)
            if hit is not None:
                return hit
            if self.read_error or self.p.poll() is not None:
                return None
            time.sleep(0.05)
        return None

    def mark(self) -> int:
        with self.lock:
            return len(self.notes)

    def methods(self, since: int = 0) -> list[str]:
        with self.lock:
            return [str(n.get("method")) for n in self.notes[since:]]

    def warnings(self) -> list[str]:
        with self.lock:
            return [json.dumps(n.get("params"))[:400] for n in self.notes
                    if any(w in str(n.get("method")).lower() for w in ("warning", "error", "deprecat"))]

    def close(self) -> None:
        if self.wire:
            self.wire.close()
            self.reader.join(timeout=2)
            return
        try:
            assert self.p.stdin is not None
            self.p.stdin.close()
        except (OSError, ValueError):
            pass
        try:
            self.p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait(timeout=5)
        self.reader.join(timeout=2)
        if self.p.stdout is not None:
            self.p.stdout.close()


def answer(req: dict[str, Any]) -> dict[str, Any]:
    """The probe's reply to a server request: a dynamic tool call gets a fixed text output; an approval is declined
    (the config asks for none, so one arriving is itself a finding, kept in the record)."""
    method = str(req.get("method"))
    if method == "item/tool/call":
        return {"result": {"contentItems": [{"type": "inputText", "text": "aew-probe-tool-output"}], "success": True}}
    if method.endswith("requestApproval"):
        return {"result": {"decision": "decline"}}
    return {"error": {"code": -32601, "message": f"the probe does not serve {method}"}}


# --- cases --------------------------------------------------------------------------------------------------------


class RefusalServer:
    """A proxy that serves no remote destination and only forwards the scripted loopback model."""

    def __init__(self, model: Model) -> None:
        self.attempts = 0
        self.forwarded = 0
        self.lock = threading.Lock()
        service = self
        target = urllib.parse.urlsplit(model.base_url)

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_args: Any) -> None:
                pass

            def respond(self) -> None:
                url = urllib.parse.urlsplit(self.path)
                if (self.command in {"GET", "POST"} and url.scheme == "http" and url.netloc == target.netloc
                        and url.path.startswith("/v1/")):
                    with service.lock:
                        service.forwarded += 1
                    self.forward(url)
                else:
                    with service.lock:
                        service.attempts += 1
                    self.send_error(403, "probe refuses this route")

            def forward(self, url: urllib.parse.SplitResult) -> None:
                connection = http.client.HTTPConnection(target.hostname, target.port, timeout=90)
                try:
                    body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                    headers = {k: v for k, v in self.headers.items() if k.lower() not in {"connection", "host"}}
                    path = urllib.parse.urlunsplit(("", "", url.path, url.query, ""))
                    connection.request(self.command, path, body or None, headers)
                    upstream = connection.sock
                    assert upstream is not None
                    deadline = time.monotonic() + 90
                    while time.monotonic() < deadline:
                        ready, _, _ = select.select([self.connection, upstream], [], [], 0.2)
                        if self.connection in ready:
                            # The client abandoned the request, or sent an unsupported second request.
                            break
                        if upstream in ready:
                            data = upstream.recv(65536)
                            if not data:
                                break
                            self.connection.sendall(data)
                except (OSError, http.client.HTTPException):
                    pass
                finally:
                    self.close_connection = True
                    connection.close()

            do_GET = do_POST = do_CONNECT = do_HEAD = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = respond

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()


def command_line(*parts: str | Path) -> str:
    argv = [str(part) for part in parts]
    if sys.platform == "win32":
        # PowerShell's literal quoting also preserves spaces in the executable path.
        return "& " + " ".join("'" + arg.replace("'", "''") + "'" for arg in argv)
    return shlex.join(argv)


class Lab:
    def __init__(self, codex: str, out: Path, model: Model, isolation: Isolation,
                 features: list[str] | None, aew_src: Path | None = None) -> None:
        self.codex, self.out, self.model, self.features = codex, out, model, features
        self.failed_stage: str | None = None
        self.isolation, self.aew_src = isolation, aew_src
        self.work = Path(tempfile.mkdtemp(prefix="aew-codex-probe-"))
        self.refuser = RefusalServer(model)
        self.provider_url, self.refusal_url = model.base_url, self.refuser.url
        self.repo = self.work / "repo"
        self.repo.mkdir()
        (self.repo / "README.md").write_bytes(b"probe project\n")
        for folder in ("requests", "logs"):
            (out / folder).mkdir(mode=0o700, parents=True, exist_ok=True)
        self.samples: list[NetworkSampler] = []
        self.launch_number = itertools.count(1)
        self.tree: Any = None
        self.wrap: list[str] = []
        self.shell_set: dict[str, str] = {}
        self.network: dict[str, Any] = {}
        self.metadata_home = self.work / "metadata" / ".codex"
        private_directory(self.metadata_home)
        self.exe = [sys.executable, "-B", "-I", codex] if Path(codex).suffix == ".py" else [codex]
        self.layout_enabled = False
        self.case_home: Path | None = None

    def env(self, home: Path, *, key: bool = True) -> dict[str, str]:
        return self.isolation.environment(home, self.refusal_url, fake_key=key)

    def launch(self, home: Path, argv: list[str], *, env: dict[str, str] | None = None,
               **kwargs: Any) -> subprocess.Popen[Any]:
        env = self.env(home) if env is None else env
        self.isolation.verify_child(home, env, self.refusal_url)
        args = [*self.wrap, *argv]
        if self.tree is not None:
            process = self.tree.spawn(args, cwd=str(self.repo), env=env, **kwargs)
        else:
            process = subprocess.Popen(args, cwd=str(self.repo), env=env, creationflags=NO_WINDOW,
                                       start_new_session=sys.platform != "win32", **kwargs)
        if sys.platform == "win32":
            self.samples.append(NetworkSampler(process, env))
        return process

    def execute(self, home: Path, argv: list[str], *, timeout: float = 60) -> subprocess.CompletedProcess[str]:
        with self.launch(home, argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         encoding="utf-8", errors="replace") as child:
            try:
                stdout, stderr = child.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                self.kill(child)
                raise
        return subprocess.CompletedProcess(argv, child.returncode, stdout, stderr)

    def kill(self, process: subprocess.Popen[Any]) -> None:
        if self.tree is not None:
            self.tree.kill()
        elif sys.platform == "win32":
            for pid in descendants({process.pid}, windows_parents()) - {process.pid}:
                try:
                    os.kill(pid, signal.SIGTERM)
                except OSError:
                    pass
            if process.poll() is None:
                process.kill()
        else:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        process.wait(timeout=5)

    def close(self) -> None:
        for sampler in self.samples:
            sampler.close()
        self.samples.clear()
        self.refuser.close()
        shutil.rmtree(self.work, ignore_errors=True)

    def lockdown(self) -> tuple[list[str], list[str]]:
        known = set(self.features or [])
        off = [f for f in LOCKDOWN_CANDIDATES if not known or f in known]
        return off, [f for f in LOCKDOWN_CANDIDATES if known and f not in known]

    def home(self, case: str, *, window: int = REAL_WINDOW * 50, lockdown: bool = False, history: str = "none",
             fresh: bool = True, sandbox: str | None = None, shell_default: bool = False,
             switches: tuple[str, ...] = (), sections: tuple[str, ...] = ()) -> Path:
        home = self.case_home or self.work / case / ".codex"
        self.isolation.verify_home(home)
        if fresh and home.exists() and self.case_home is None:
            shutil.rmtree(home)
        private_directory(home)
        sandbox = sandbox or self.default_sandbox
        features = dict.fromkeys(("apps", "plugins", "remote_plugin"), False)
        if sys.platform == "win32":
            features.update(dict.fromkeys(("windows_sandbox_service", "prefer_mxc"), False))
        if lockdown:
            features.update(dict.fromkeys(self.lockdown()[0], False))
        features.update(dict.fromkeys(switches, False))
        lines = [f'model = "{MODEL}"', 'model_provider = "probe"', 'approval_policy = "never"',
                 *(["default_permissions = \"probe\""] if any("[permissions.probe." in s for s in sections)
                   else [f'sandbox_mode = "{sandbox}"']), f"model_context_window = {window}",
                 'cli_auth_credentials_store = "file"', "check_for_update_on_startup = false",
                 f'chatgpt_base_url = "{self.refusal_url}/backend-api"', f'openai_base_url = "{self.refusal_url}/v1"',
                 'web_search = "disabled"', "", "[analytics]", "enabled = false", "",
                 "[model_providers.probe]", 'name = "AEW probe"', f'base_url = "{self.provider_url}"',
                 'wire_api = "responses"', f'env_key = "{self.isolation.key_var}"', "request_max_retries = 0",
                 "stream_max_retries = 0", "supports_websockets = false", "requires_openai_auth = false",
                 "", "[features]", "hooks = false", *(f"{name} = false" for name in features)]
        if lockdown:
            lines += ["", "[agents]", "enabled = false"]
        if not shell_default:
            path = self.isolation.safe_os().get("PATH") or os.defpath
            variables = {"PATH": path, **self.shell_set}
            settings = ", ".join(f"{name} = {json.dumps(value, ensure_ascii=False)}"
                                 for name, value in variables.items())
            lines += ["", "[shell_environment_policy]", 'inherit = "none"', f"set = {{ {settings} }}"]
        lines += ["", "[history]", f'persistence = "{history}"', *sections]
        (home / "config.toml").write_bytes(("\n".join(lines) + "\n").encode())
        return home

    @property
    def default_sandbox(self) -> str:
        return "danger-full-access" if sys.platform == "win32" else "read-only"

    def server_process(self, case: str, home: Path, extra: list[str] | None = None) -> subprocess.Popen[Any]:
        log = self.out / "logs" / f"{case}-{next(self.launch_number)}.log"
        with log.open("wb") as err:
            return self.launch(home, [*self.exe, "app-server", *(extra or [])], stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=err, text=True, encoding="utf-8",
                               errors="replace", bufsize=1)

    def initialize(self, srv: AppServer, home: Path, *, experimental: bool = False,
                   name: str = "aew-codex-probe") -> dict[str, Any]:
        reply = srv.request("initialize", {"clientInfo": {"name": name, "title": "AEW probe", "version": "0"},
                                          "capabilities": {"experimentalApi": experimental}})
        if "result" in reply:
            self.isolation.settled_home(home, reply)
            srv.initialized = True
            srv.notify("initialized")
        else:
            self.failed_stage = "initialize"
        result = reply.get("result")
        return {"initialize": {k: v for k, v in result.items() if len(json.dumps(v)) < 300}
                if result is not None else reply.get("error")}

    def start(self, case: str, home: Path, *, experimental: bool = False,
              extra: list[str] | None = None) -> tuple[AppServer, dict[str, Any]]:
        srv = AppServer(self.server_process(case, home, extra))
        try:
            return srv, self.initialize(srv, home, experimental=experimental)
        except BaseException:
            self.kill(srv.p)
            srv.close()
            raise

    def thread(self, srv: AppServer, **extra: Any) -> tuple[str | None, dict[str, Any]]:
        params = {"cwd": str(self.repo), "model": MODEL, "approvalPolicy": "never",
                  "sandbox": self.default_sandbox, **extra}
        if "permissions" in params:
            del params["sandbox"]
        r = srv.request("thread/start", params, timeout=60)
        res = r.get("result") or {}
        th = res.get("thread") or {}
        if not th.get("id") and not self.failed_stage:
            self.failed_stage = "thread/start"
        keep = {k: res.get(k) for k in ("model", "modelProvider", "sandbox", "approvalPolicy", "reasoningEffort",
                                        "instructionSources") if k in res}
        return th.get("id"), ({"thread_start": keep, "cliVersion": th.get("cliVersion")} if res
                              else {"thread_start_error": r.get("error"),
                                    "thread_start_rejected": "error" in r if "id" in r else None})

    def turn(self, srv: AppServer, tid: str, text: str, timeout: float = 60) -> dict[str, Any]:
        since = srv.mark()
        r = srv.request("turn/start", {"threadId": tid, "input": [{"type": "text", "text": text}]})
        done = srv.wait("turn/completed", since, timeout)
        return {"turn_start": "ok" if "result" in r else r.get("error"),
                "turn_id": ((r.get("result") or {}).get("turn") or {}).get("id"),
                "completed": ((done or {}).get("params") or {}).get("turn", {}).get("status") if done else None,
                "notifications": sorted(set(srv.methods(since)))}

    def save(self, case: str) -> list[dict[str, Any]]:
        posts = self.model.posts()
        for r in posts:
            write_json(self.out / "requests" / f"{case}-{r['n']}.json", r["body"])
        return [{"n": r["n"], "path": r["path"], "auth": r["auth"], "client_gone": r.get("client_gone", False),
                 "bytes": len(json.dumps(r["body"]))} for r in posts]


def case_facts(lab: Lab) -> dict[str, Any]:
    out: dict[str, Any] = {"sha256": hashlib.sha256(Path(lab.codex).read_bytes()).hexdigest()}

    home = lab.home("facts")
    for key, argv in {"version": ["--version"], "app_server_help": ["app-server", "--help"],
                      "features_list": ["features", "list"], "remote_help": ["--help"]}.items():
        p = lab.execute(home, [*lab.exe, *argv])
        text = (p.stdout or p.stderr).strip()
        out[key] = text if key == "features_list" else text[:6000]

    schema = lab.out / "logs" / "schema"
    for flags in (["--experimental"], []):
        shutil.rmtree(schema, ignore_errors=True)
        argv = [*lab.exe, "app-server", "generate-json-schema", "--out", str(schema), *flags]
        p = lab.execute(home, argv, timeout=120)
        if p.returncode == 0:
            out["schema_flags"] = flags
            break
        out.setdefault("schema_errors", []).append((p.stderr or p.stdout)[-600:])
    blob = "".join(f.read_text(encoding="utf-8", errors="replace") for f in sorted(schema.rglob("*.json"))) \
        if schema.exists() else ""
    out["schema_files"] = len(list(schema.rglob("*.json"))) if schema.exists() else 0
    out["schema_mentions"] = {k: blob.count(k) for k in (
        "dynamicTools", "DynamicToolSpec", "baseInstructions", "developerInstructions", "thread/inject_items",
        "turn/steer", "expectedTurnId", "model/list", "skills/config/write", "item/tool/call", "thread/compacted",
        "contextCompaction", "collaborationMode", "experimentalApi", "thread/resume", "remoteAuthToken")}
    return out


def features_from(listing: str) -> list[str]:
    """The feature names a ``codex features list`` output gives (its first column), or [] when it gave none."""
    names = []
    for line in listing.splitlines():
        word = line.strip().split()[0] if line.strip() else ""
        if word and all(c.isalnum() or c == "_" for c in word) and word.lower() == word:
            names.append(word)
    return names


def case_tools(lab: Lab, case: str) -> dict[str, Any]:
    lockdown = case != "tools.baseline"
    dynamic = case == "tools.dynamic"
    script: list[dict[str, Any]] = [{"call": ["aew_probe_echo"], "arguments": {"text": "hello"}}, {"text": "done"}] \
        if dynamic else [{"text": "ready"}]
    lab.model.reset(script)
    home = lab.home(case, lockdown=lockdown)
    out: dict[str, Any] = {}
    if lockdown:
        out["features_off"], out["features_absent"] = lab.lockdown()
    srv, out["init"] = lab.start(case, home, experimental=dynamic)
    try:
        if lockdown:
            r = srv.request("skills/list", {"cwds": [str(lab.repo)]})
            listed = json.dumps(r.get("result") or r.get("error"))
            names = sorted({s.get("name") for e in (r.get("result") or {}).get("data") or []
                            for s in e.get("skills") or [] if isinstance(s, dict) and s.get("name")})
            out["skills_listed"] = names or listed[:400]
            out["skills_disabled"] = {n: "ok" if "result" in (w := srv.request(
                "skills/config/write", {"name": n, "enabled": False})) else w.get("error") for n in names}
        extra: dict[str, Any] = {}
        if dynamic:
            extra["dynamicTools"] = [{"name": "aew_probe_echo", "description": "Echo text back (AEW probe).",
                                      "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}},
                                                      "required": ["text"]}}]
        if case == "tools.base_instructions":
            extra["baseInstructions"] = "AEW-PROBE-BASE: you are a probe. Reply with one word."
        tid, info = lab.thread(srv, **extra)
        out.update(info)
        if tid:
            out["turn"] = lab.turn(srv, tid, "Reply with one word: ready.")
        out["server_requests"] = [{"method": q.get("method"), "params": json.dumps(q.get("params"))[:400]}
                                  for q in srv.server_requests]
        out["warnings"] = srv.warnings()
    finally:
        srv.close()
    posts = lab.model.posts()
    out["requests"] = lab.save(case)
    if posts:
        out["first_request"] = surface(posts[0]["body"])
        if case == "tools.base_instructions":
            first = posts[0]["body"]
            out["base_replaced"] = {"marker_in_instructions": "AEW-PROBE-BASE" in (first.get("instructions") or ""),
                                    "marker_in_input": "AEW-PROBE-BASE" in input_text(first)}
    if dynamic and len(posts) > 1:
        out["tool_output_reached_model"] = "aew-probe-tool-output" in input_text(posts[1]["body"])
    return out


def case_compaction(lab: Lab, case: str) -> dict[str, Any]:
    window = REAL_WINDOW if case == "compaction.small" else 2_000_000
    big = {"input_tokens": int(REAL_WINDOW * 0.95), "output_tokens": 10, "total_tokens": int(REAL_WINDOW * 0.95) + 10,
           "input_tokens_details": {"cached_tokens": 0}, "output_tokens_details": {"reasoning_tokens": 0}}
    lab.model.reset([{"text": "first", "usage": big}, {"text": "second", "usage": big}, {"text": "third"}])
    home = lab.home(case, window=window, lockdown=True)
    srv, out = lab.start(case, home)
    try:
        tid, info = lab.thread(srv)
        out.update(info)
        if tid:
            out["turn1"] = lab.turn(srv, tid, "First message: AEW-LAUNCH-CONTRACT-MARKER.")
            out["turn2"] = lab.turn(srv, tid, "Second message.")
            out["turn3"] = lab.turn(srv, tid, "Third message.")
        out["compaction_notes"] = [m for m in srv.methods() if "compact" in m.lower()]
        out["warnings"] = srv.warnings()
    finally:
        srv.close()
    posts = lab.model.posts()
    out["requests"] = lab.save(case)
    out["declared_window"] = window
    out["per_request"] = [{"n": r["n"], "path": r["path"], "input_items": len(r["body"].get("input") or []),
                           "launch_marker": "AEW-LAUNCH-CONTRACT-MARKER" in input_text(r["body"]),
                           "mentions_summary": "summar" in input_text(r["body"]).lower()} for r in posts]
    return out


def case_steer(lab: Lab) -> dict[str, Any]:
    held_text, held_tool = "AEW-STEER-HELD-REPLY", "aew_probe_held"
    lab.model.reset([{"hold": True, "text": held_text, "call": [held_tool]},
                     {"text": "after steer"}, {"text": "after inject"}])
    home = lab.home("steer", lockdown=True)
    srv, out = lab.start("steer", home, experimental=True)
    try:
        tid, info = lab.thread(srv, dynamicTools=[{"name": held_tool, "description": "Return a fixed probe value.",
                                                   "inputSchema": {"type": "object", "properties": {}}}])
        out.update(info)
        if not tid:
            return out
        since = srv.mark()
        r = srv.request("turn/start", {"threadId": tid, "input": [{"type": "text", "text": "Start."}]})
        turn_id = ((r.get("result") or {}).get("turn") or {}).get("id")
        out["held"] = lab.model.held.wait(30)
        r2 = srv.request("turn/start", {"threadId": tid, "input": [{"type": "text", "text": "BUSY-TURN-START"}]})
        out["turn_start_while_busy"] = {"accepted": r2["result"]} if "result" in r2 else r2.get("error")
        out["held_call_aborted_before_explicit_steer"] = lab.model.abandoned.is_set() if out["held"] else None
        r3 = srv.request("turn/steer", {"threadId": tid, "expectedTurnId": turn_id,
                                        "input": [{"type": "text", "text": "AEW-STEER-MARKER"}]})
        out["steer"] = "ok" if "result" in r3 else r3.get("error")
        out["held_call_aborted"] = lab.model.abandoned.wait(1) if out["held"] else None
        lab.model.release()
        done = srv.wait("turn/completed", since, 60)
        with srv.lock:
            reply_items = [(note.get("params") or {}).get("item") or {} for note in srv.notes[since:]
                           if note["method"] == "item/completed"]
            calls = list(srv.server_requests)
        if done and out["held"]:
            out["held_reply_surfaced"] = any(
                item.get("type") == "agentMessage" and held_text in (item.get("text") or "")
                for item in reply_items)
            out["held_tool_call_executed"] = any(
                call["method"] == "item/tool/call" and (call.get("params") or {}).get("tool") == held_tool
                for call in calls)
        else:
            out.update(held_reply_surfaced=None, held_tool_call_executed=None)
        out["turn_status"] = ((done or {}).get("params") or {}).get("turn", {}).get("status") if done else None
        out["notifications"] = sorted(set(srv.methods(since)))
        item = {"type": "message", "role": "developer",
                "content": [{"type": "input_text", "text": "AEW-INJECT-MARKER"}]}
        r4 = srv.request("thread/inject_items", {"threadId": tid, "items": [item]})
        out["inject_items"] = "ok" if "result" in r4 else r4.get("error")
        out["turn_after_inject"] = lab.turn(srv, tid, "Continue.")
        out["warnings"] = srv.warnings()
    finally:
        lab.model.release()
        srv.close()
    posts = lab.model.posts()
    out["requests"] = lab.save("steer")
    out["per_request"] = [{"n": r["n"], "client_gone": r.get("client_gone", False),
                           "steer_marker": "AEW-STEER-MARKER" in input_text(r["body"]),
                           "busy_marker": "BUSY-TURN-START" in input_text(r["body"]),
                           "inject_marker": "AEW-INJECT-MARKER" in input_text(r["body"]),
                           "inject_role": next((i.get("role") for i in r["body"].get("input") or []
                                                if "AEW-INJECT-MARKER" in json.dumps(i)), None)} for r in posts]
    return out


def case_interrupt(lab: Lab) -> dict[str, Any]:
    lab.model.reset([{"hold": True, "text": "held"}, {"text": "next"}])
    home = lab.home("interrupt", lockdown=True)
    srv, out = lab.start("interrupt", home)
    try:
        tid, info = lab.thread(srv)
        out.update(info)
        if not tid:
            return out
        since = srv.mark()
        r = srv.request("turn/start", {"threadId": tid, "input": [{"type": "text", "text": "Start."}]})
        turn_id = ((r.get("result") or {}).get("turn") or {}).get("id")
        out["held"] = lab.model.held.wait(30)
        r2 = srv.request("turn/interrupt", {"threadId": tid, "turnId": turn_id})
        out["interrupt"] = "ok" if "result" in r2 else r2.get("error")
        done = srv.wait("turn/completed", since, 30)
        out["turn_status"] = ((done or {}).get("params") or {}).get("turn", {}).get("status") if done else None
        lab.model.release()
        out["turn_after"] = lab.turn(srv, tid, "Again.")
    finally:
        lab.model.release()
        srv.close()
    out["requests"] = lab.save("interrupt")
    return out


def case_progress(lab: Lab) -> dict[str, Any]:
    lab.model.reset([{"call": ["exec_command", "shell", "shell_command", "local_shell"], "arguments": {"cmd": "$cmd"},
                      "usage": USAGE}, {"text": "done", "usage": USAGE}])
    home = lab.home("progress", lockdown=True)
    srv, out = lab.start("progress", home)
    try:
        tid, info = lab.thread(srv)
        out.update(info)
        if tid:
            since = srv.mark()
            out["turn"] = lab.turn(srv, tid, "Run echo.")
            with srv.lock:
                notes = srv.notes[since:]
            out["items"] = [{"method": n["method"], "type": ((n.get("params") or {}).get("item") or {}).get("type"),
                             "status": ((n.get("params") or {}).get("item") or {}).get("status")}
                            for n in notes if str(n.get("method")).startswith("item/")][:30]
            out["command_items"] = [json.dumps((n.get("params") or {}).get("item"))[:600] for n in notes
                                    if ((n.get("params") or {}).get("item") or {}).get("type") == "commandExecution"
                                    and n["method"] == "item/completed"]
            out["token_usage"] = [n.get("params") for n in notes if n.get("method") == "thread/tokenUsage/updated"]
            out["scripted_usage"] = USAGE
        out["server_requests"] = [q.get("method") for q in srv.server_requests]
    finally:
        srv.close()
    out["requests"] = lab.save("progress")
    return out


def case_resume(lab: Lab) -> dict[str, Any]:
    lab.model.reset([{"text": "first"}, {"text": "second"}])
    home = lab.home("resume", lockdown=True, history="save-all")
    srv, out = lab.start("resume", home)
    try:
        tid, info = lab.thread(srv)
        out.update(info)
        if tid:
            out["turn1"] = lab.turn(srv, tid, "AEW-RESUME-MARKER first turn.")
    finally:
        srv.close()
    if not tid:
        return out
    srv, out["restart"] = lab.start("resume", home)
    try:
        r = srv.request("thread/resume", {"threadId": tid})
        out["thread_resume"] = "ok" if "result" in r else r.get("error")
        out["turn2"] = lab.turn(srv, tid, "Second turn after restart.")
    finally:
        srv.close()
    posts = lab.model.posts()
    out["requests"] = lab.save("resume")
    out["second_request_has_first_turn"] = ("AEW-RESUME-MARKER" in input_text(posts[-1]["body"])
                                             if len(posts) > 1 else None)
    return out


def case_model_list(lab: Lab) -> dict[str, Any]:
    lab.model.reset([])
    home = lab.home("model_list", lockdown=True)
    srv, out = lab.start("model_list", home)
    try:
        r = srv.request("model/list", {})
        data = (r.get("result") or {}).get("data")
        out["model_list"] = [{k: m.get(k) for k in ("id", "model", "displayName", "isDefault", "hidden")}
                             for m in data][:40] if isinstance(data, list) else (r.get("result") or r.get("error"))
    finally:
        srv.close()
    with lab.model._lock:
        out["provider_requests"] = [{"method": r["method"], "path": r["path"]} for r in lab.model.requests]
    return out


def case_listen(lab: Lab) -> dict[str, Any]:
    if sys.platform != "linux":
        return {"status": "NOT RUN", "reason": "the Phase 0 listener uses a Linux Unix socket"}
    home = lab.home("listen", lockdown=True)
    sock = Path(tempfile.mkdtemp(prefix="aew-codex-socket-")) / "app.sock"
    try:
        process = lab.server_process("listen", home, ["--listen", f"unix://{sock}"])
        try:
            deadline = time.monotonic() + 10
            while not sock.exists() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(0.05)
            out: dict[str, Any] = {"socket_appeared": sock.exists(), "exited": process.poll()}
            if sock.exists():
                out["socket_mode"] = oct(sock.stat().st_mode & 0o777)
                out["parent_mode"] = oct(sock.parent.stat().st_mode & 0o777)
            return out
        finally:
            lab.kill(process)
            for pipe in (process.stdin, process.stdout):
                if pipe:
                    pipe.close()
    finally:
        shutil.rmtree(sock.parent, ignore_errors=True)


PHASE_ZERO = {
    "facts": case_facts, "tools.baseline": case_tools, "tools.lockdown": case_tools, "tools.dynamic": case_tools,
    "tools.base_instructions": case_tools, "compaction.small": case_compaction, "compaction.large": case_compaction,
    "steer": case_steer, "interrupt": case_interrupt, "progress": case_progress, "resume": case_resume,
    "model_list": case_model_list, "listen": case_listen,
}


def utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def provenance(lab: Lab) -> dict[str, Any]:
    marker = (lab.aew_src.parent if lab.aew_src else ROOT) / ".aew-commit"
    if sys.platform != "win32" and marker.is_file():
        commit = marker.read_text(encoding="ascii").strip()
        clean = None
    else:
        git = ["git", "-C", str(ROOT)]
        revision = lab.execute(lab.metadata_home, [*git, "rev-parse", "HEAD"])
        status = lab.execute(lab.metadata_home, [*git, "status", "--porcelain"])
        if revision.returncode or status.returncode:
            raise RuntimeError("cannot establish probe checkout provenance")
        commit, clean = revision.stdout.strip(), not status.stdout.strip()
    if len(commit) not in (40, 64) or any(c not in "0123456789abcdef" for c in commit):
        raise RuntimeError("invalid probe checkout commit")
    if sys.platform == "win32" and not clean:
        raise Refused("the Windows probe checkout must be clean")
    source = lab.aew_src or ROOT / "src"
    return {"commit": commit, "clean": clean,
            "containment_blob": git_blob(source / "aew" / "harness" / "containment" / "__init__.py")}


def record_cases(lab: Lab, wanted: list[str], network: str, metadata: dict[str, Any],
                 *, startup_refusal: Refused | None = None, startup_error: str | None = None) -> int:
    from probe_cases import CASES as new_cases

    record: dict[str, Any] = {"schema": "aew/codex-probe/v2", "started": utc_now(), "network": network,
                              "python": sys.version.split()[0], "platform": sys.platform, "cases": {}}
    files = []
    status = 0
    (lab.out / "cases").mkdir(mode=0o700)
    for case in wanted:
        lab.failed_stage = None
        refusal = startup_refusal
        lab.network = {}
        result: dict[str, Any] = {}
        started = utc_now()
        t0 = time.monotonic()
        refused_before = lab.refuser.attempts
        forwarded_before = lab.refuser.forwarded
        try:
            if refusal:
                raise refusal
            if startup_error:
                raise RuntimeError(startup_error)
            if case in PHASE_ZERO:
                runner = PHASE_ZERO[case]
                result = runner(lab, case) if case.startswith(("tools.", "compaction.")) else runner(lab)
                if case == "facts":
                    lab.features = features_from(result.get("features_list", ""))
            else:
                result = new_cases[case](lab, case)
        except Refused as exc:
            refusal = startup_refusal = exc
            status = 3
        except Exception as exc:
            result = {"error": f"{type(exc).__name__}: {exc}"}
            status = status or 1
        if refusal:
            result = {"error": str(refusal), "status": "REFUSED"}
        elif lab.failed_stage:
            result.update(status="NOT MEASURED", error=f"{lab.failed_stage} failed")
            status = status or 1
        elif "error" in result:
            status = status or 1
        sampled = [sampler.close() for sampler in lab.samples]
        lab.samples.clear()
        result["seconds"] = round(time.monotonic() - t0, 2)
        entry = {
            **result, **metadata, "started": started, "ended": utc_now(),
            "isolation": {**lab.isolation.fact, "refused": bool(refusal),
                          **({"reason": str(refusal)} if refusal else {})},
            "network": {"mode": network, **lab.network, "refusing_requests": lab.refuser.attempts - refused_before,
                        "loopback_proxy_requests": lab.refuser.forwarded - forwarded_before,
                        **({"sampled": sampled} if sys.platform == "win32" else {})},
        }
        entry = scrub(entry, lab.isolation.homes, lab.isolation.parent)
        record["cases"][case] = entry
        path = lab.out / "cases" / f"{case}.json"
        write_json(path, entry)
        files.append(path)
    record["ended"] = utc_now()
    write_json(lab.out / "record.json", record)
    (lab.out / "report.md").write_bytes(report(record).encode())
    write_manifest(lab.out, [*files, lab.out / "record.json", lab.out / "report.md"])
    return status


def main() -> int:
    from probe_cases import CASES as new_cases
    from probe_layout import clean_system_mounts

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", required=True, type=Path, help="pinned Codex binary")
    parser.add_argument("--out", required=True, type=Path, help="a fresh directory outside the checkout")
    parser.add_argument("--only", help="comma-separated case names")
    parser.add_argument("--no-network", action="store_true", help="use a loopback-only Linux namespace")
    parser.add_argument("--layout", action="store_true", help="run Linux cases through the AEW layout")
    parser.add_argument("--aew-src", type=Path, help="the pinned source copy's src directory")
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    wanted = args.only.split(",") if args.only else [*PHASE_ZERO, *new_cases]
    unknown = set(wanted) - (PHASE_ZERO.keys() | new_cases.keys())
    if unknown or len(wanted) != len(set(wanted)):
        parser.error("unknown or duplicate case names")
    layout_cases = {case for case in wanted if case.startswith("sandbox.") or case == "exec.stop_tree"}
    if args.layout and (args.no_network or not args.aew_src or any(case not in layout_cases for case in wanted)):
        parser.error("--layout requires --aew-src and accepts only sandbox and process-tree cases")
    isolation = Isolation(os.environ)
    refusal = None
    try:
        isolation.verify_parent(linux_child=args.inside)
        if sys.platform == "linux":
            if args.no_network and not args.inside:
                bwrap = shutil.which("bwrap")
                if not bwrap:
                    raise Refused("--no-network requires bubblewrap")
                masks = [arg for home in isolation.homes if os.path.lexists(home / ".codex")
                         for arg in ("--tmpfs", str(home / ".codex"))]
                masks += clean_system_mounts()
                env = isolation.safe_os()
                # The outer wrapper is the boundary. Preserve only the identity needed to verify its mask.
                env.update({key: value for key, value in isolation.parent.items()
                            if key in {"HOME", "USER", "LOGNAME"}})
                argv = [bwrap, "--unshare-net", "--unshare-pid", "--die-with-parent", "--dev-bind", "/", "/",
                        "--proc", "/proc", *masks, sys.executable, "-B", "-I", str(Path(__file__).resolve()),
                        *sys.argv[1:], "--inside"]
                result = subprocess.call(argv, env=env, creationflags=NO_WINDOW)
                if result == 0 or args.out.exists():
                    return result
                raise Refused("the loopback-only namespace did not start")
            if args.inside and not loopback_namespace():
                raise Refused("the Linux network namespace is not loopback-only")
            if not args.inside and not args.layout:
                raise Refused("Linux requires --no-network or --layout")
        elif sys.platform != "win32":
            raise Refused("the probe supports Linux and Windows")
        elif args.no_network or args.layout:
            raise Refused("Linux isolation options are unavailable on Windows")
    except Refused as exc:
        refusal = exc
    network = (NETWORK_MODE_WIN if sys.platform == "win32" else
               "AEW private layout per case" if args.layout else "loopback only" if args.inside else "not started")
    return run(args.codex.resolve(), args.out.resolve(), wanted, isolation, network, args.aew_src, refusal,
               layout=args.layout)


def run(codex: Path, out: Path, wanted: list[str], isolation: Isolation, network: str,
        aew_src: Path | None = None, refusal: Refused | None = None, *, layout: bool = False) -> int:
    if out.exists():
        raise ValueError("--out must name a fresh directory")
    private_directory(out)
    model = Model()
    lab = Lab(str(codex), out, model, isolation, None, aew_src)
    lab.layout_enabled = layout
    try:
        metadata = {"platform": sys.platform, "os_release": platform.release(), "binary_sha256": None,
                    "probe_blob": git_blob(Path(__file__)), "aew": None}
        evidence_error = None
        if not refusal:
            try:
                isolation.verify_parent()
                lab.execute(lab.metadata_home, ["git", "init", "-q", str(lab.repo)]).check_returncode()
                metadata.update(binary_sha256=sha256(codex), aew=provenance(lab))
                if "facts" not in wanted:
                    pin = json.loads((ROOT / "tests/fixtures/codex/facts-0.174.0.json").read_bytes())
                    lab.features = pin["facts"]["features.list"]["listed"]
            except Refused as exc:
                refusal = exc
            except (ValueError, KeyError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
                evidence_error = f"{type(exc).__name__}: {exc}"
        return record_cases(lab, wanted, network, metadata, startup_refusal=refusal, startup_error=evidence_error)
    finally:
        lab.close()
        model.close()


def report(record: dict[str, Any]) -> str:
    """A short reading of the record, one line per question. The record is the evidence; this only points into it."""
    c = record["cases"]
    f = c.get("facts", {})

    def get(case: str, *path: str) -> Any:
        v: Any = c.get(case, {})
        for p in path:
            v = v.get(p) if isinstance(v, dict) else None
        return v

    first = {k: get(k, "first_request") or {} for k in ("tools.baseline", "tools.lockdown", "tools.dynamic")}
    dyn = (first["tools.dynamic"].get("tools") or {}).get("aew_probe_echo")
    lines = [
        "# Codex app-server probe", "",
        f"- Codex: {f.get('version')}; sha256 {f.get('sha256')}; network: {record.get('network')}",
        f"- Schema files: {f.get('schema_files')} (flags {f.get('schema_flags')})",
        f"- Schema mentions: {f.get('schema_mentions')}",
        "",
        "| Question | Reading |", "|---|---|",
        f"| Baseline tools reaching the model | {first['tools.baseline'].get('tool_count')} tools, "
        f"{first['tools.baseline'].get('instructions_bytes')} B instructions |",
        f"| Lockdown removes surface | {first['tools.lockdown'].get('tool_count')} tools: "
        f"{sorted(first['tools.lockdown'].get('tools') or {})} |",
        f"| Skills disabled | {get('tools.lockdown', 'skills_disabled')} |",
        f"| `dynamicTools` is a direct tool | {dyn} |",
        f"| Dynamic tool output reaches the model | {get('tools.dynamic', 'tool_output_reached_model')} |",
        f"| `baseInstructions` replaces the base prompt | {get('tools.base_instructions', 'base_replaced')} |",
        f"| Compaction at a 20k declared window | notes {get('compaction.small', 'compaction_notes')}; "
        f"paths {[r.get('path') for r in get('compaction.small', 'per_request') or []]} |",
        f"| Compaction at a 2M declared window | notes {get('compaction.large', 'compaction_notes')}; "
        f"paths {[r.get('path') for r in get('compaction.large', 'per_request') or []]} |",
        f"| `turn/start` on a busy thread | {get('steer', 'turn_start_while_busy')} |",
        f"| Steer call closed before release | {get('steer', 'held_call_aborted')} |",
        f"| Steer held reply surfaced | {get('steer', 'held_reply_surfaced')} |",
        f"| Steer held tool executed | {get('steer', 'held_tool_call_executed')} |",
        f"| `thread/inject_items` developer message | {get('steer', 'inject_items')} |",
        f"| Interrupt | {get('interrupt', 'interrupt')}, turn {get('interrupt', 'turn_status')} |",
        f"| Command item and usage events | {len(get('progress', 'command_items') or [])} command items; "
        f"usage {json.dumps(get('progress', 'token_usage'))[:300]} |",
        f"| Resume keeps the first turn | {get('resume', 'second_request_has_first_turn')} |",
        f"| `model/list` | {json.dumps(get('model_list', 'model_list'))[:300]} |",
        f"| `--listen unix://` socket | {get('listen', 'socket_appeared')} ({get('listen', 'socket_mode')}) |",
        "", "Errors: " + json.dumps({k: v["error"] for k, v in c.items() if isinstance(v, dict) and v.get("error")}),
        "",
    ]
    if get("steer", "held_tool_call_executed") is True and get("steer", "held_reply_surfaced") is False:
        lines[2:2] = ["**The held tool executed while the held reply text was dropped.**", ""]
    lines.extend(["## Case records", ""])
    for case, entry in c.items():
        status = entry.get("status") or ("ERROR" if entry.get("error") else "RECORDED")
        lines.append(f"- [{case}](cases/{case}.json) — {status}")
    lines.extend([
        "", "## Qualification pack facts", "",
        "- The pack pins the request-user-input switch, the read-only start reply, provider requests and Unix listen.",
        "- The pack also owns plan-login destination and synthetic auth. Its synthetic 401 run recorded zero",
        "  refresh attempts and a remaining settings side path.",
        "",
    ])
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
