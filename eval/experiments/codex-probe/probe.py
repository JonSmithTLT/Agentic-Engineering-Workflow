"""Phase 0 of the Codex adapter (register F24, its F24.1 slice): re-probe the Codex app-server at a current pin.

The October probes (Codex 0.160.0 and 0.162.1; ``docs/archive/reviews/architecture-review-2026-10-04/
t9-live-probe-2-codex.md`` and F24's note of 2026-11-07) left the questions below open or measured them on a pin
fourteen minor versions old. This script measures each one against the binary it is given, with no key, no provider
and no network beyond loopback: the model is a scripted Responses endpoint on 127.0.0.1 that answers from a per-case
script and logs every request body. Nothing here is product code; the record it writes is evidence for F24.

Cases (``--only`` takes a comma list of these names):

- ``facts``: version, binary SHA-256, ``app-server --help``, ``features list``, the generated app-server JSON schema
  (with experimental methods where the flag exists) and how often it names each method and field the cases use.
- ``tools.baseline``: what the first model request carries with Codex's defaults (tools, namespaces, instructions).
- ``tools.lockdown``: the same with every sub-agent, collaboration, code-mode, app, plugin and memory feature that
  ``features list`` names switched off, and every listed skill disabled through ``skills/config/write``.
- ``tools.dynamic``: lockdown plus ``experimentalApi`` and one ``dynamicTools`` entry on ``thread/start``: is it a
  direct function tool or deferred, how is it called back (``item/tool/call``), and does its output reach the model.
- ``tools.base_instructions``: lockdown plus ``baseInstructions``: does it replace Codex's base prompt.
- ``compaction.small`` / ``compaction.large``: the designer's D4 lever. The model reports 95% of a declared context
  window; ``small`` declares 20,000 tokens, ``large`` 2,000,000. Does Codex compact in the first and not the second?
- ``steer``: a held model call, then ``turn/start`` on the busy thread, ``turn/steer`` with ``expectedTurnId``, and
  whether the held call is aborted and re-sent with the input (D5); then ``thread/inject_items`` with a developer
  message and whether it reaches the next request.
- ``interrupt``: a held call and ``turn/interrupt``.
- ``progress``: a scripted shell call and a scripted usage: the item notifications and ``thread/tokenUsage/updated``.
- ``resume``: history saved, server restarted on the same home, ``thread/resume``: does the next request carry the
  first turn.
- ``model_list``: ``model/list`` with only the probe provider configured.
- ``listen``: ``app-server --listen unix://<path>``: does the socket appear (the Lead launch shape, F24's note of
  2026-11-08).

Run (see this folder's README for the VM steps)::

    python eval/experiments/codex-probe/probe.py --codex <path-to-bin/codex> --out <fresh-dir> [--no-network]

``--no-network`` re-runs the script under ``bwrap --unshare-net`` (loopback only) and records that an outside connect
fails. The record is ``<out>/record.json`` plus ``<out>/report.md``; request bodies go to ``<out>/requests/``. Codex's
own base prompt is in those bodies, so keep ``<out>`` outside the checkout.
"""

from __future__ import annotations

import argparse
import hashlib
import http.server
import itertools
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

MODEL = "gpt-probe"
KEY = "sk-probe-not-a-key"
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
            "instructions_head": instr[:160], "input_items": len(body.get("input") or []), "input_roles": roles,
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

            def do_GET(self) -> None:  # noqa: N802 (http.server's name)
                with model._lock:
                    model.requests.append({"method": "GET", "path": self.path,
                                           "upgrade": (self.headers.get("Upgrade") or "").lower() == "websocket"})
                if self.path.rstrip("/").endswith("/models"):
                    self._json(200, {"object": "list", "data": [{"id": MODEL, "object": "model"}]})
                else:
                    self._json(404, {"error": {"message": "not served"}})

            def do_POST(self) -> None:  # noqa: N802
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                with model._lock:
                    n = len([r for r in model.requests if r["method"] == "POST"])
                    turn = model.script[n] if n < len(model.script) else {"text": "done"}
                    rec = {"method": "POST", "n": n, "path": self.path, "t": time.time(), "body": body,
                           "auth": "present" if self.headers.get("Authorization") else "absent"}
                    model.requests.append(rec)
                if not self.path.rstrip("/").endswith("/responses"):
                    self._json(404, {"error": {"message": f"not served: {self.path}"}})
                    return
                if turn.get("hold"):
                    model.held.set()
                    model._release.wait(60)
                    rec["released_after_s"] = round(time.time() - rec["t"], 2)
                try:
                    self._stream(model.events(turn, body))
                except (BrokenPipeError, ConnectionResetError):
                    rec["client_gone"] = True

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

    def reset(self, script: list[dict[str, Any]]) -> None:
        with self._lock:
            self.script, self.requests = list(script), []
        self.held.clear()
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
        events = [{"type": "response.created", "response": base}, *mid,
                  {"type": "response.completed", "response": {**base, "status": "completed", "output": [done],
                                                              "usage": usage}}]
        for i, ev in enumerate(events):
            ev["sequence_number"] = i
        return events

    def close(self) -> None:
        self._release.set()
        self._server.shutdown()
        self._server.server_close()


def cmd_args(params: list[str]) -> dict[str, Any]:
    """Arguments for a shell tool, whichever spelling the offered tool uses."""
    if "cmd" in params:
        return {"cmd": "echo aew-probe"}
    if "command" in params:
        return {"command": ["bash", "-lc", "echo aew-probe"]}
    return {params[0] if params else "command": "echo aew-probe"}


# --- the app-server client ----------------------------------------------------------------------------------------

class AppServer:
    """One ``codex app-server`` over stdio (newline JSON-RPC). Notifications and server requests are kept in arrival
    order; a server request is answered by :func:`answer` at once so a turn never blocks on the probe."""

    def __init__(self, codex: str, home: Path, cwd: Path, log: Path, extra: list[str] | None = None) -> None:
        env = {k: v for k, v in os.environ.items() if k in ("PATH", "USER", "LANG", "TERM", "TMPDIR")}
        env.update({"HOME": str(home.parent), "CODEX_HOME": str(home), "PROBE_API_KEY": KEY})
        self.p = subprocess.Popen([codex, "app-server", *(extra or [])], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=log.open("wb"), env=env, cwd=str(cwd), text=True,
                                  bufsize=1)
        self.replies: dict[int, dict[str, Any]] = {}
        self.notes: list[dict[str, Any]] = []
        self.server_requests: list[dict[str, Any]] = []
        self.lock = threading.Lock()
        self.ids = itertools.count(1)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        assert self.p.stdout is not None
        for line in self.p.stdout:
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
        assert self.p.stdin is not None
        try:
            self.p.stdin.write(json.dumps(msg) + "\n")
            self.p.stdin.flush()
        except (BrokenPipeError, ValueError):
            pass

    def request(self, method: str, params: dict[str, Any] | None = None, timeout: float = 30) -> dict[str, Any]:
        rid = next(self.ids)
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
        end = time.time() + timeout
        while time.time() < end:
            with self.lock:
                if rid in self.replies:
                    return self.replies.pop(rid)
            if self.p.poll() is not None:
                return {"error": {"message": f"app-server exited {self.p.returncode}"}}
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
            if self.p.poll() is not None:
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

class Lab:
    def __init__(self, codex: str, out: Path, model: Model, features: list[str] | None) -> None:
        self.codex, self.out, self.model, self.features = codex, out, model, features
        self.work = Path(tempfile.mkdtemp(prefix="aew-codex-probe-"))
        self.repo = self.work / "repo"
        self.repo.mkdir()
        (self.repo / "README.md").write_text("probe project\n", encoding="utf-8")
        subprocess.run(["git", "init", "-q", str(self.repo)], check=False)
        (self.out / "requests").mkdir(parents=True, exist_ok=True)
        (self.out / "logs").mkdir(parents=True, exist_ok=True)

    def lockdown(self) -> tuple[list[str], list[str]]:
        known = set(self.features or [])
        off = [f for f in LOCKDOWN_CANDIDATES if not known or f in known]
        return off, [f for f in LOCKDOWN_CANDIDATES if known and f not in known]

    def home(self, case: str, *, window: int = REAL_WINDOW * 50, lockdown: bool = False, history: str = "none",
             fresh: bool = True) -> Path:
        home = self.work / case / ".codex"
        if fresh and home.exists():
            shutil.rmtree(home)
        home.mkdir(parents=True, exist_ok=True)
        lines = [f'model = "{MODEL}"', 'model_provider = "probe"', 'approval_policy = "never"',
                 'sandbox_mode = "read-only"', f"model_context_window = {window}",
                 "check_for_update_on_startup = false", "",
                 "[model_providers.probe]", 'name = "AEW probe"', f'base_url = "{self.model.base_url}"',
                 'wire_api = "responses"', 'env_key = "PROBE_API_KEY"', "request_max_retries = 0",
                 "stream_max_retries = 0", "", "[features]", "hooks = false"]
        if lockdown:
            # 0.174.0 deprecates `multi_agent` for sub-agents and names `[agents].enabled` instead (its own warning).
            lines += [f"{f} = false" for f in self.lockdown()[0]] + ["", "[agents]", "enabled = false"]
        # With nothing inherited the shell has no PATH (0.174.0's first run: `grep: command not found`), so the probe
        # sets one, as an adapter's curated environment would.
        lines += ["", "[shell_environment_policy]", 'inherit = "none"',
                  'set = { PATH = "/usr/local/bin:/usr/bin:/bin" }', "", "[history]", f'persistence = "{history}"']
        (home / "config.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return home

    def start(self, case: str, home: Path, *, experimental: bool = False,
              extra: list[str] | None = None) -> tuple[AppServer, dict[str, Any]]:
        log = self.out / "logs" / f"{case}-{int(time.time() * 1000)}.log"
        srv = AppServer(self.codex, home, self.repo, log, extra)
        r = srv.request("initialize", {"clientInfo": {"name": "aew-codex-probe", "title": "AEW probe", "version": "0"},
                                       "capabilities": {"experimentalApi": experimental}})
        srv.notify("initialized")
        res = r.get("result")
        return srv, {"initialize": {k: v for k, v in (res or {}).items() if len(json.dumps(v)) < 300}
                     if res is not None else r.get("error")}

    def thread(self, srv: AppServer, **extra: Any) -> tuple[str | None, dict[str, Any]]:
        r = srv.request("thread/start", {"cwd": str(self.repo), "model": MODEL, "approvalPolicy": "never",
                                         "sandbox": "read-only", **extra}, timeout=60)
        res = r.get("result") or {}
        th = res.get("thread") or {}
        keep = {k: res.get(k) for k in ("model", "modelProvider", "sandbox", "approvalPolicy", "reasoningEffort",
                                        "instructionSources") if k in res}
        return th.get("id"), ({"thread_start": keep, "cliVersion": th.get("cliVersion")} if res
                              else {"thread_start_error": r.get("error")})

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
            (self.out / "requests" / f"{case}-{r['n']}.json").write_text(json.dumps(r["body"], indent=1),
                                                                         encoding="utf-8")
        return [{"n": r["n"], "path": r["path"], "auth": r["auth"], "client_gone": r.get("client_gone", False),
                 "bytes": len(json.dumps(r["body"]))} for r in posts]


def case_facts(lab: Lab) -> dict[str, Any]:
    out: dict[str, Any] = {"sha256": hashlib.sha256(Path(lab.codex).read_bytes()).hexdigest()}
    home = lab.work / "facts-home"
    home.mkdir(exist_ok=True)  # Codex refuses a CODEX_HOME that does not exist (0.174.0)
    # The same filtered environment as every app-server the probe starts: no operator home, no provider variable.
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "USER", "LANG", "TERM", "TMPDIR")}
    env.update({"HOME": str(home.parent), "CODEX_HOME": str(home)})
    for key, argv in {"version": ["--version"], "app_server_help": ["app-server", "--help"],
                      "features_list": ["features", "list"], "remote_help": ["--help"]}.items():
        p = subprocess.run([lab.codex, *argv], capture_output=True, text=True, timeout=60, env=env)
        text = (p.stdout or p.stderr).strip()
        out[key] = text if key == "features_list" else text[:6000]  # 0.174.0's feature list alone passes 6,000
    schema = lab.out / "schema"
    for flags in (["--experimental"], []):
        shutil.rmtree(schema, ignore_errors=True)
        p = subprocess.run([lab.codex, "app-server", "generate-json-schema", "--out", str(schema), *flags],
                           capture_output=True, text=True, timeout=120, env=env)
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
    lab.model.reset([{"hold": True, "text": "held"}, {"text": "after steer"}, {"text": "after inject"}])
    home = lab.home("steer", lockdown=True)
    srv, out = lab.start("steer", home, experimental=True)
    try:
        tid, info = lab.thread(srv)
        out.update(info)
        if not tid:
            return out
        since = srv.mark()
        r = srv.request("turn/start", {"threadId": tid, "input": [{"type": "text", "text": "Start."}]})
        turn_id = ((r.get("result") or {}).get("turn") or {}).get("id")
        out["held"] = lab.model.held.wait(30)
        r2 = srv.request("turn/start", {"threadId": tid, "input": [{"type": "text", "text": "BUSY-TURN-START"}]})
        out["turn_start_while_busy"] = {"accepted": r2["result"]} if "result" in r2 else r2.get("error")
        r3 = srv.request("turn/steer", {"threadId": tid, "expectedTurnId": turn_id,
                                        "input": [{"type": "text", "text": "AEW-STEER-MARKER"}]})
        out["steer"] = "ok" if "result" in r3 else r3.get("error")
        time.sleep(2)
        lab.model.release()
        done = srv.wait("turn/completed", since, 60)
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
    out["second_request_has_first_turn"] = len(posts) > 1 and "AEW-RESUME-MARKER" in input_text(posts[-1]["body"])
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
    home = lab.home("listen", lockdown=True)
    sock = lab.work / "listen" / "app.sock"
    # 0.174.0 refuses a socket whose parent other users could write to, as AEW's own 0700 run directories are not.
    sock.parent.chmod(0o700)
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "USER", "LANG")}
    env.update({"HOME": str(home.parent), "CODEX_HOME": str(home), "PROBE_API_KEY": KEY})
    log = (lab.out / "logs" / "listen.log").open("wb")
    p = subprocess.Popen([lab.codex, "app-server", "--listen", f"unix://{sock}"], stdin=subprocess.PIPE,
                         stdout=log, stderr=subprocess.STDOUT, env=env, cwd=str(lab.repo))
    end = time.time() + 10
    while time.time() < end and not sock.exists() and p.poll() is None:
        time.sleep(0.1)
    out: dict[str, Any] = {"socket_appeared": sock.exists(), "exited": p.poll()}
    if sock.exists():
        out["socket_mode"] = oct(sock.stat().st_mode & 0o777)
        out["parent_mode"] = oct(sock.parent.stat().st_mode & 0o777)
    p.terminate()
    try:
        p.wait(timeout=10)
    except subprocess.TimeoutExpired:
        p.kill()
    log.close()
    out["log_tail"] = (lab.out / "logs" / "listen.log").read_text(errors="replace")[-800:]
    return out


CASES = ["facts", "tools.baseline", "tools.lockdown", "tools.dynamic", "tools.base_instructions", "compaction.small",
         "compaction.large", "steer", "interrupt", "progress", "resume", "model_list", "listen"]


def network_proof() -> str:
    try:
        socket.create_connection(("1.1.1.1", 443), timeout=3).close()
        return "outside connect succeeded: the network is NOT blocked"
    except OSError as exc:
        return f"outside connect failed ({type(exc).__name__}): blocked"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--codex", required=True, help="path to the codex binary under test")
    ap.add_argument("--out", required=True, type=Path, help="a fresh directory outside the checkout")
    ap.add_argument("--only", default="", help="comma list of cases (default: all)")
    ap.add_argument("--no-network", action="store_true", help="re-run under bwrap --unshare-net")
    ap.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.no_network and not a.inside:
        bwrap = shutil.which("bwrap")
        if not bwrap:
            print("--no-network needs bwrap on PATH", file=sys.stderr)
            return 2
        argv = [bwrap, "--unshare-net", "--die-with-parent", "--dev-bind", "/", "/", "--proc", "/proc",
                sys.executable, "-I", *sys.argv, "--inside"]
        return subprocess.call(argv)
    codex = str(Path(a.codex).expanduser().resolve())
    a.out.mkdir(parents=True, exist_ok=True)
    wanted = [c for c in (a.only.split(",") if a.only else CASES) if c]
    model = Model()
    started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    record: dict[str, Any] = {"schema": "aew/codex-probe/v1", "started": started,
                              "network": network_proof() if a.inside else "not isolated (run without --no-network)",
                              "python": sys.version.split()[0], "platform": sys.platform, "cases": {}}
    lab = Lab(codex, a.out, model, None)
    try:
        facts = case_facts(lab)
        record["cases"]["facts"] = facts
        lab.features = features_from(facts.get("features_list", ""))
        for case in wanted:
            if case == "facts":
                continue
            print(f"== {case}", flush=True)
            t0 = time.time()
            try:
                if case.startswith("tools."):
                    res = case_tools(lab, case)
                elif case.startswith("compaction."):
                    res = case_compaction(lab, case)
                else:
                    res = {"steer": case_steer, "interrupt": case_interrupt, "progress": case_progress,
                           "resume": case_resume, "model_list": case_model_list, "listen": case_listen}[case](lab)
            except Exception as exc:  # a case's failure is a finding; the next case still runs
                res = {"error": f"{type(exc).__name__}: {exc}"}
            res["seconds"] = round(time.time() - t0, 1)
            record["cases"][case] = res
    finally:
        model.close()
        shutil.rmtree(lab.work, ignore_errors=True)
        (a.out / "record.json").write_text(json.dumps(record, indent=1, default=str), encoding="utf-8")
        (a.out / "report.md").write_text(report(record), encoding="utf-8")
    print(f"wrote {a.out / 'record.json'} and {a.out / 'report.md'}")
    return 0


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
        f"| Compaction at a 2M declared window (D4 lever) | notes {get('compaction.large', 'compaction_notes')}; "
        f"paths {[r.get('path') for r in get('compaction.large', 'per_request') or []]} |",
        f"| `turn/start` on a busy thread | {get('steer', 'turn_start_while_busy')} |",
        f"| Steer aborts and re-sends (D5) | {get('steer', 'per_request')} |",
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
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
