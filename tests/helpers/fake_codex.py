"""A stand-in for ``codex`` (CLI and ``app-server``), enough for the harness qualifier's Codex pack to run every check
against it: ``--version``, ``features list``, ``app-server generate-json-schema``, ``app-server --listen unix://``
and the stdio JSON-RPC server (threads, turns, steer, interrupt, injected items, dynamic tools, a shell tool,
token usage, compaction at the declared window, resume from its own home).

It calls the provider its ``config.toml`` names, as Codex does, so the pack's scripted model sees real requests. What
it does is what the pack's checks expect of 0.174.0, read by the probe in ``eval/experiments/codex-probe/``; a test
that wants the opposite reading sets a ``behaviour`` switch in its launcher. It is not Codex: passing against it shows
the pack's logic, never a binary's behaviour.
"""

from __future__ import annotations

import http.client
import itertools
import json
import os
import socket
import stat
import subprocess
import sys
import threading
import tomllib
import urllib.parse
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
VERSION = "0.174.0"
FEATURES = ("hooks", "multi_agent", "multi_agent_v2", "collab", "collaboration_modes", "code_mode", "code_mode_host",
            "code_mode_only", "apps", "plugins", "remote_plugin", "memory_tool", "goals", "image_generation",
            "web_search", "web_search_cached", "request_permissions_tool", "default_mode_request_user_input",
            "tool_suggest", "skill_search", "js_repl", "browser_use", "computer_use", "in_app_browser",
            "send_message_to_user_async", "shell_snapshot", "memories", "web_search_request", "standalone_web_search",
            "plugin_discovery_prefetch", "recommended_plugins", "remote_control")  # no agent_message_board, no retries
SCHEMA_METHODS = ("initialize", "initialized", "thread/start", "thread/resume", "turn/start", "turn/steer",
                  "turn/interrupt", "thread/inject_items", "model/list", "skills/list", "skills/config/write",
                  "item/tool/call", "item/tool/requestUserInput", "item/commandExecution/requestApproval",
                  "turn/started", "turn/completed", "item/started", "item/completed", "thread/tokenUsage/updated",
                  "thread/status/changed", "thread/compacted")
SCHEMA_FIELDS = ("threadId", "dynamicTools", "baseInstructions", "expectedTurnId", "experimentalApi", "approvalPolicy",
                 "sandbox", "effort", "model", "cwd")
DEFAULT_BASE = "You are Codex, a coding agent. " * 200


def main(argv: list[str], behaviour: dict[str, Any]) -> int:
    if argv == ["--version"]:
        print(f"codex-cli {VERSION}")
        return 0
    if argv == ["features", "list"]:
        for name in FEATURES:
            print(f"{name:<36} stable      false")
        return 0
    if argv[:2] == ["app-server", "generate-json-schema"]:
        return schema(Path(argv[argv.index("--out") + 1]), "--experimental" in argv)
    if argv[:2] == ["app-server", "--listen"]:
        return listen(argv[2])
    if argv == ["app-server"]:
        Server(behaviour).serve()
        return 0
    sys.stderr.write(f"fake codex: unsupported {argv}\n")
    return 2


def schema(out: Path, experimental: bool) -> int:
    out.mkdir(parents=True, exist_ok=True)
    fields = SCHEMA_FIELDS if experimental else tuple(f for f in SCHEMA_FIELDS if f != "dynamicTools")
    for i, method in enumerate(SCHEMA_METHODS):
        doc = {"title": method, "type": "object",
               "properties": {"method": {"type": "string", "enum": [method]}, "params": {"type": "object"}}}
        (out / f"m{i:03}.json").write_text(json.dumps(doc), encoding="utf-8")
    (out / "params.json").write_text(json.dumps({"type": "object", "properties": {f: {} for f in fields}}),
                                     encoding="utf-8")
    return 0


def listen(where: str) -> int:
    path = Path(where.removeprefix("unix://"))
    if stat.S_IMODE(path.parent.stat().st_mode) & 0o077:
        sys.stderr.write("socket parent is writable by others\n")
        return 1
    s = socket.socket(socket.AF_UNIX)
    s.bind(str(path))
    path.chmod(0o600)
    s.listen(1)
    threading.Event().wait()
    return 0


class Server:
    def __init__(self, behaviour: dict[str, Any]) -> None:
        self.behaviour = behaviour
        self.home = Path(os.environ["CODEX_HOME"])
        self.config = tomllib.loads((self.home / "config.toml").read_text(encoding="utf-8"))
        self.out_lock = threading.Lock()
        self.ids = itertools.count(1000)
        self.waiting: dict[int, tuple[threading.Event, list[dict[str, Any]]]] = {}
        self.threads: dict[str, dict[str, Any]] = {}
        self.turns = itertools.count(1)

    # ----------------------------------------------------------------------------------------------- the wire

    def send(self, msg: dict[str, Any]) -> None:
        with self.out_lock:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", **msg}) + "\n")
            sys.stdout.flush()

    def note(self, method: str, params: dict[str, Any]) -> None:
        self.send({"method": method, "params": params})

    def ask(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        rid = next(self.ids)
        done: tuple[threading.Event, list[dict[str, Any]]] = (threading.Event(), [])
        self.waiting[rid] = done
        self.send({"id": rid, "method": method, "params": params})
        done[0].wait(30)
        return done[1][0] if done[1] else {}

    def serve(self) -> None:
        for line in sys.stdin:
            msg = json.loads(line)
            if "method" not in msg:
                hit = self.waiting.pop(msg.get("id"), None)
                if hit is not None:
                    hit[1].append(msg)
                    hit[0].set()
                continue
            if "id" not in msg:
                continue
            try:
                result = self.handle(msg["method"], msg.get("params") or {})
                self.send({"id": msg["id"], "result": result})
            except LookupError as e:
                self.send({"id": msg["id"], "error": {"code": -32601, "message": str(e)}})

    # -------------------------------------------------------------------------------------------- the methods

    def handle(self, method: str, p: dict[str, Any]) -> dict[str, Any]:
        if method == "initialize":
            return {"userAgent": f"fake-codex/{VERSION}"}
        if method == "skills/list":
            return {"data": [{"cwd": c, "skills": [{"name": "skill-creator"}]} for c in p.get("cwds") or []]}
        if method == "skills/config/write":
            return {}
        if method == "model/list":
            return {"data": [{"id": "gpt-5.5"}, {"id": "gpt-5.5-mini"}]}
        if method == "thread/start":
            tid = f"thread-{len(self.threads) + 1}"
            self.threads[tid] = {"history": [], "base": p.get("baseInstructions"), "dynamic": p.get("dynamicTools")
                                 or [], "turn": None, "pending": [], "compact": False}
            return {"thread": {"id": tid}, "model": p.get("model"), "reasoningEffort": "medium",
                    "approvalPolicy": p.get("approvalPolicy"), "sandbox": {"type": "readOnly"}, "cwd": p.get("cwd")}
        if method == "thread/resume":
            saved = self.home / "sessions" / f"{p['threadId']}.json"
            self.threads[p["threadId"]] = {**json.loads(saved.read_text(encoding="utf-8")), "turn": None,
                                           "pending": [], "compact": False}
            return {"thread": {"id": p["threadId"]}}
        if method == "thread/inject_items":
            items = p["items"]
            if self.behaviour.get("inject_as_user"):
                items = [{**i, "role": "user"} for i in items]
            self.threads[p["threadId"]]["history"].extend(items)
            return {}
        if method in ("turn/start", "turn/steer"):
            t = self.threads[p["threadId"]]
            text = [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": i["text"]}]}
                    for i in p.get("input") or []]
            if t["turn"] is not None:
                t["pending"].extend(text)
                return {"turnId": t["turn"]["id"]} if method == "turn/steer" else {"turn": {"id": t["turn"]["id"]}}
            if method == "turn/steer":
                raise LookupError("no active turn to steer")
            turn = {"id": f"turn-{next(self.turns)}", "interrupted": threading.Event()}
            t["turn"] = turn
            t["history"].extend(text)
            threading.Thread(target=self.run_turn, args=(p["threadId"], t, turn), daemon=True).start()
            return {"turn": {"id": turn["id"], "status": "inProgress"}}
        if method == "turn/interrupt":
            t = self.threads[p["threadId"]]
            if t["turn"] is not None and t["turn"]["id"] == p.get("turnId"):
                t["turn"]["interrupted"].set()
            return {}
        raise LookupError(f"fake codex does not serve {method}")

    # ---------------------------------------------------------------------------------------------- one turn

    def tools(self, t: dict[str, Any]) -> list[dict[str, Any]]:
        out = [{"type": "function", "name": "exec_command",
                "parameters": {"type": "object", "properties": {"cmd": {"type": "string"}}}},
               {"type": "function", "name": "write_stdin", "parameters": {"type": "object", "properties": {}}},
               {"type": "function", "name": "view_image", "parameters": {"type": "object", "properties": {}}}]
        rui = ((self.config.get("tools") or {}).get("experimental_request_user_input") or {}).get("enabled", True)
        if rui or not self.behaviour.get("rui_switch_works"):
            out.append({"type": "function", "name": "request_user_input",
                        "parameters": {"type": "object", "properties": {}}})
        if (self.config.get("features") or {}).get("multi_agent", True) or self.behaviour.get("ignore_lockdown"):
            out.append({"type": "function", "name": "spawn_agent", "parameters": {"type": "object", "properties": {}}})
        # as 0.174.0: with no `web_search` mode set, the mode is "cached" and the built-in is offered
        if self.config.get("web_search", "cached") != "disabled" or self.behaviour.get("web_search_builtin"):
            out.append({"type": "web_search"})
        out += [{"type": "function", "name": d["name"], "description": d.get("description", ""),
                 "parameters": d.get("inputSchema") or {}} for d in t["dynamic"]]
        return out

    def post(self, body: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """POST ``<base_url>/responses`` (plain HTTP on loopback: the pack's scripted model, or its plan route) and
        read its stream. With no custom provider, the built-in one: ``chatgpt.com`` through the proxy the environment
        names, as a ChatGPT login does. With ``requires_openai_auth``, the login's access token is the bearer, a 401
        posts a refresh to the override, and the turn fails."""
        name = self.config.get("model_provider")
        if name is None:
            if not self.behaviour.get("plan_no_tunnel"):
                self.tunnel("chatgpt.com:443")
            raise ConnectionError("the built-in provider was refused")
        provider = self.config["model_providers"][name]
        url = urllib.parse.urlsplit(provider["base_url"])
        if provider.get("requires_openai_auth"):
            tokens = json.loads((self.home / "auth.json").read_text(encoding="utf-8"))["tokens"]
            bearer = "not-the-sentinel" if self.behaviour.get("plan_wrong_bearer") else tokens["access_token"]
            if self.behaviour.get("plan_side_wrong_bearer"):
                self.side_call("wham/settings/user", "not-the-sentinel")
            if self.behaviour.get("plan_side_call"):
                self.side_call("wham/usage")
            if self.behaviour.get("plan_settings_read"):
                self.side_call("wham/settings/user", bearer)
        else:
            bearer = os.environ.get(provider["env_key"], "")
        conn = http.client.HTTPConnection(url.hostname or "127.0.0.1", url.port or 80, timeout=120)
        conn.request("POST", url.path.rstrip("/") + "/responses", body=json.dumps(body).encode(), headers={
            "Content-Type": "application/json", "Accept": "text/event-stream", "originator": "codex_cli_rs",
            "version": VERSION, "Authorization": f"Bearer {bearer}"})
        output: list[dict[str, Any]] = []
        usage: dict[str, Any] = {}
        r = conn.getresponse()
        if r.status == 401 and provider.get("requires_openai_auth"):
            r.read()
            conn.close()
            self.refresh()
            raise ConnectionError("401, and the refresh was refused")
        for raw in r:
            line = raw.decode().strip()
            if line.startswith("data: "):
                ev = json.loads(line[6:])
                if ev.get("type") == "response.completed":
                    output = ev["response"].get("output") or []
                    usage = ev["response"].get("usage") or {}
        conn.close()
        return output, usage

    def tunnel(self, target: str) -> None:
        """Ask the environment's proxy for a tunnel to ``target`` (it refuses)."""
        proxy = urllib.parse.urlsplit(os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or "")
        if not proxy.hostname:
            raise ConnectionError(f"no proxy, and no network to reach {target}")
        conn = http.client.HTTPConnection(proxy.hostname, proxy.port or 80, timeout=30)
        conn.request("CONNECT", target, headers={"Host": target})
        conn.getresponse().read()
        conn.close()

    def side_call(self, path: str, bearer: str | None = None) -> None:
        """A call to ``chatgpt_base_url`` (an account read), as a side feature left on makes; with ``bearer``, as
        0.174.0's user-settings read sends the login's token."""
        url = urllib.parse.urlsplit(str(self.config.get("chatgpt_base_url") or ""))
        conn = http.client.HTTPConnection(url.hostname or "127.0.0.1", url.port or 80, timeout=30)
        conn.request("GET", url.path.rstrip("/") + "/" + path,
                     headers={"Authorization": f"Bearer {bearer}"} if bearer is not None else {})
        conn.getresponse().read()
        conn.close()

    def refresh(self) -> None:
        url = urllib.parse.urlsplit(os.environ.get("CODEX_REFRESH_TOKEN_URL_OVERRIDE") or "")
        if not url.hostname:
            self.tunnel("auth.openai.com:443")
            return
        conn = http.client.HTTPConnection(url.hostname, url.port or 80, timeout=30)
        conn.request("POST", url.path, body=b'{"grant_type":"refresh_token","refresh_token":""}',
                     headers={"Content-Type": "application/json"})
        conn.getresponse().read()
        conn.close()

    def request(self, t: dict[str, Any], body: dict[str, Any], turn: dict[str, Any]) -> Any:
        """The provider call, abandoned when the turn is interrupted (the in-flight call is cancelled)."""
        box: list[Any] = []
        done = threading.Event()

        def call() -> None:
            try:
                box.append(self.post(body))
            except Exception as e:  # noqa: BLE001 (a fake: any failure ends the turn as failed)
                box.append(e)
            done.set()

        threading.Thread(target=call, daemon=True).start()
        while not done.wait(0.05):
            if turn["interrupted"].is_set():
                return None
        return box[0]

    def run_turn(self, tid: str, t: dict[str, Any], turn: dict[str, Any]) -> None:
        self.note("turn/started", {"threadId": tid, "turn": {"id": turn["id"]}})
        window = int(self.config.get("model_context_window") or 0)
        total = {"inputTokens": 0, "cachedInputTokens": 0, "outputTokens": 0, "reasoningOutputTokens": 0,
                 "totalTokens": 0}
        status = "completed"
        if t["compact"]:
            self.compact(tid, t)
        while True:
            default = DEFAULT_BASE + (" End with a brief summary." if self.behaviour.get("summary_in_base") else "")
            base = [{"type": "message", "role": "developer",
                     "content": [{"type": "input_text", "text": t["base"] or default}]}]
            body = {"model": self.config.get("model"), "input": base + t["history"], "tools": self.tools(t),
                    "stream": True}
            got = self.request(t, body, turn)
            if got is None:
                status = "interrupted"
                break
            if isinstance(got, Exception):
                status = "failed"
                break
            output, usage = got
            last = {"inputTokens": usage.get("input_tokens", 0),
                    "cachedInputTokens": (usage.get("input_tokens_details") or {}).get("cached_tokens", 0),
                    "outputTokens": usage.get("output_tokens", 0),
                    "reasoningOutputTokens": (usage.get("output_tokens_details") or {}).get("reasoning_tokens", 0),
                    "totalTokens": usage.get("total_tokens", 0)}
            total = {k: total[k] + last[k] for k in total}
            self.note("thread/tokenUsage/updated", {"threadId": tid, "turnId": turn["id"], "tokenUsage": {
                "last": last, "total": total, "modelContextWindow": window}})
            if window and last["inputTokens"] >= 0.9 * window and not self.behaviour.get("never_compact"):
                t["compact"] = True
            t["history"].extend(output)
            calls = [o for o in output if o.get("type") == "function_call"]
            for o in output:
                if o.get("type") == "message":
                    text = "".join(c.get("text", "") for c in o.get("content") or [])
                    self.note("item/completed", {"threadId": tid, "turnId": turn["id"], "item": {
                        "type": "agentMessage", "id": o.get("id"), "text": text}})
            for c in calls:
                t["history"].append({"type": "function_call_output", "call_id": c["call_id"],
                                     "output": self.call(tid, t, turn, c)})
            if t["pending"]:
                t["history"].extend(t["pending"])
                t["pending"].clear()
                continue
            if not calls:
                break
        t["turn"] = None
        self.save(tid, t)
        self.note("turn/completed", {"threadId": tid, "turn": {"id": turn["id"], "status": status}})

    def call(self, tid: str, t: dict[str, Any], turn: dict[str, Any], c: dict[str, Any]) -> str:
        args = json.loads(c.get("arguments") or "{}")
        if c["name"] == "exec_command":
            item = {"type": "commandExecution", "id": c["call_id"], "command": args.get("cmd"), "cwd": os.getcwd(),
                    "status": "inProgress"}
            self.note("item/started", {"threadId": tid, "turnId": turn["id"], "item": item})
            shell = ["cmd", "/c"] if sys.platform == "win32" else ["sh", "-c"]
            p = subprocess.run([*shell, str(args.get("cmd"))], capture_output=True, text=True, timeout=30,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self.note("item/completed", {"threadId": tid, "turnId": turn["id"], "item": {
                **item, "status": "completed", "aggregatedOutput": p.stdout, "exitCode": p.returncode,
                "durationMs": 1}})
            return p.stdout
        if any(d["name"] == c["name"] for d in t["dynamic"]):
            r = self.ask("item/tool/call", {"threadId": tid, "turnId": turn["id"], "callId": c["call_id"],
                                            "tool": c["name"], "arguments": args})
            return "".join(i.get("text", "") for i in (r.get("result") or {}).get("contentItems") or [])
        return f"unsupported tool {c['name']}"

    def compact(self, tid: str, t: dict[str, Any]) -> None:
        body = {"model": self.config.get("model"), "stream": True, "input": t["history"] + [{
            "type": "message", "role": "user",
            "content": [{"type": "input_text", "text": "Summarize the conversation so far."}]}]}
        output, _usage = self.post(body)
        summary = "".join(c.get("text", "") for o in output for c in o.get("content") or [])
        t["history"] = t["history"][:1] + [{"type": "message", "role": "user",
                                            "content": [{"type": "input_text", "text": summary}]}]
        t["compact"] = False
        self.note("item/completed", {"threadId": tid, "item": {"type": "contextCompaction", "id": "compact-1"}})

    def save(self, tid: str, t: dict[str, Any]) -> None:
        where = self.home / "sessions"
        where.mkdir(exist_ok=True)
        keep = {k: t[k] for k in ("history", "base", "dynamic")}
        (where / f"{tid}.json").write_text(json.dumps(keep), encoding="utf-8")


LAUNCHER = """import sys
sys.path.insert(0, {helpers!r})
import fake_codex
sys.exit(fake_codex.main(sys.argv[1:], {behaviour!r}))
"""


def write_launcher(directory: Path, **behaviour: Any) -> Path:
    """A ``codex`` entry point (the pack runs a ``.py`` binary with the current Python), with ``behaviour`` switches:
    ``ignore_lockdown``, ``inject_as_user``, ``never_compact``, ``rui_switch_works``, ``web_search_builtin``,
    ``summary_in_base`` (the default base prompt mentions a summary, as a real one may), ``plan_wrong_bearer``,
    ``plan_side_call``, ``plan_settings_read`` (the user-settings read 0.174.0 makes), ``plan_side_wrong_bearer``,
    ``plan_no_tunnel``."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "fake-codex.py"
    path.write_text(LAUNCHER.format(helpers=str(HERE), behaviour=behaviour), encoding="utf-8")
    return path
