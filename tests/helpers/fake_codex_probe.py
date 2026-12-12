"""Extend the qualification fake for the eval probe without changing the pack's fake."""

from __future__ import annotations

import http.client
import json
import os
import re
import shlex
import socket
import subprocess
import sys
import threading
import tomllib
import urllib.parse
from pathlib import Path
from typing import Any

import fake_codex

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "eval" / "experiments" / "codex-probe"))
from probe_wire import WebSocket  # noqa: E402

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
HELD_TEXT = "AEW-STEER-HELD-REPLY"


class ProbeServer(fake_codex.Server):
    def __init__(self, behaviour: dict[str, Any], argv: list[str]) -> None:
        super().__init__(behaviour)
        self.argv = argv
        self.clients: list[WebSocket] = []
        self.local = threading.local()
        self.active_connections: dict[str, http.client.HTTPConnection] = {}
        self.children: list[subprocess.Popen[Any]] = []
        self.observed_mcp = False
        if "--ignore-user-config" in argv:
            system = Path("/etc/codex/config.toml")
            if system.is_file():
                self.config = tomllib.loads(system.read_text(encoding="utf-8"))

    def handle(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        tid = params.get("threadId")
        current = getattr(self.local, "client", None)
        if method == "initialize":
            return {"userAgent": f"fake-codex-probe/{fake_codex.VERSION}",
                    "codexHome": str(self.home.parent if self.behaviour.get("wrong_home") else self.home)}
        if method == "thread/list":
            return {"data": [{"id": key} for key in self.threads]}
        if method == "thread/read":
            return {"thread": {"id": tid, "turns": [{"items": self.threads[tid]["history"]}]}}
        if method == "thread/start":
            if self.behaviour.get("no_thread"):
                return {}
            response = super().handle(method, params)
            key = response["thread"]["id"]
            self.threads[key]["owner"] = current
            mode = params.get("sandbox") or self.config.get("sandbox_mode") or "read-only"
            response["sandbox"] = {"type": {"read-only": "readOnly", "workspace-write": "workspaceWrite",
                                           "danger-full-access": "dangerFullAccess"}[mode]}
            self.save(key, self.threads[key])
            return response
        if method == "thread/resume" and tid in self.threads:
            if self.behaviour.get("drop_dynamic_on_resume"):
                self.threads[tid]["dynamic"] = []
            return {"thread": {"id": tid}}
        if method == "turn/start" and tid in self.threads:
            self.threads[tid]["requester"] = current
        if method == "turn/steer" and self.behaviour.get("steer_abort"):
            self.interrupt_connection(tid)
        if method == "turn/interrupt":
            self.interrupt_connection(tid)
            if not self.behaviour.get("heartbeat_survives"):
                self.stop_children()
        return super().handle(method, params)

    def interrupt_connection(self, tid: str) -> None:
        connection = self.active_connections.get(tid)
        if connection is not None and connection.sock is not None:
            try:
                connection.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def stop_children(self) -> None:
        for child in self.children:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)

    def send_to(self, client: WebSocket | None, message: dict) -> None:
        if client is None:
            super().send(message)
        else:
            try:
                client.send_text(json.dumps({"jsonrpc": "2.0", **message}))
            except OSError:
                pass

    def note(self, method: str, params: dict[str, Any]) -> None:
        if not self.clients:
            super().note(method, params)
            return
        targets = [self.local.turn_client] if self.behaviour.get("private_notifications") else list(self.clients)
        for client in targets:
            self.send_to(client, {"method": method, "params": params})

    def ask(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        if not self.clients:
            return super().ask(method, params)
        route = self.behaviour.get("routing")
        targets = list(self.clients) if route == "both" else [
            self.local.turn_client if route == "requester" else self.threads[params["threadId"]]["owner"]]
        rid = next(self.ids)
        done: tuple[threading.Event, list[dict[str, Any]]] = (threading.Event(), [])
        self.waiting[rid] = done
        for client in targets:
            self.send_to(client, {"id": rid, "method": method, "params": params})
        done[0].wait(5)
        return done[1][0] if done[1] else {}

    def client(self, sock: socket.socket, token: str | None) -> None:
        with sock:
            try:
                wire = WebSocket.accept(sock, token)
                self.clients.append(wire)
                self.local.client = wire
                try:
                    while line := wire.read_text():
                        msg = json.loads(line)
                        if "method" not in msg:
                            hit = self.waiting.pop(msg.get("id"), None)
                            if hit:
                                hit[1].append(msg)
                                hit[0].set()
                        elif "id" in msg:
                            self.local.turn_client = wire
                            try:
                                result = self.handle(msg["method"], msg.get("params") or {})
                                self.send_to(wire, {"id": msg["id"], "result": result})
                            except LookupError as exc:
                                self.send_to(wire, {"id": msg["id"], "error": {"message": str(exc)}})
                finally:
                    wire.close()
            except (EOFError, OSError, ValueError):
                return

    def serve_socket(self, endpoint: str, token: str | None) -> None:
        if endpoint.startswith("unix://"):
            address = endpoint.removeprefix("unix://")
            listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        else:
            address = ("127.0.0.1", int(endpoint.rsplit(":", 1)[1]))
            listener = socket.socket()
        with listener:
            listener.bind(address)
            if isinstance(address, str):
                Path(address).chmod(0o600)
            listener.listen()
            while True:
                sock, _ = listener.accept()
                threading.Thread(target=self.client, args=(sock, token), daemon=True).start()

    def mcp_tools(self) -> list[dict]:
        site = self.config.get("mcp_servers", {}).get("probe")
        if site and not self.observed_mcp:
            self.observed_mcp = True
            requests = [{"id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
                        {"id": 2, "method": "tools/list"}]
            result = subprocess.run([site["command"], *site["args"]], text=True, capture_output=True,
                                    input="".join(json.dumps(msg) + "\n" for msg in requests),
                                    creationflags=NO_WINDOW, timeout=10, check=True)
            self.discovered = json.loads(result.stdout.splitlines()[1])["result"]["tools"]
        return getattr(self, "discovered", [])

    def tools(self, thread: dict[str, Any]) -> list[dict[str, Any]]:
        tools = super().tools(thread)
        if not self.behaviour.get("omit_apply_patch"):
            tools.append({"type": "custom", "name": "apply_patch"})
        for tool in self.mcp_tools():
            offered = {"type": "function", "name": "mcp__probe__" + tool["name"], "parameters": tool["inputSchema"]}
            if self.behaviour.get("mcp_deferred"):
                tools.append({"type": "namespace", "name": "probe", "tools": [{**offered, "defer_loading": True}]})
            else:
                tools.append(offered)
        return tools

    def post_probe(self, tid: str, body: dict) -> dict[str, Any]:
        source = self.config["model_providers"]["probe"]
        url = urllib.parse.urlsplit(source["base_url"])
        if url.scheme != "http" or url.hostname != "127.0.0.1":
            raise ValueError("the stand-in only permits a loopback script")
        key = "fixed" if not self.behaviour.get("changing_identity") else str(self.home)
        headers = {"Content-Type": "application/json", "X-Codex-Installation-ID": key,
                   "Authorization": "Bearer " + os.environ[source["env_key"]]}
        if self.behaviour.get("upgrade"):
            headers["Upgrade"] = "websocket"
        if self.behaviour.get("content_encoding"):
            headers["Content-Encoding"] = "gzip"
        proxy = os.environ.get("HTTP_PROXY") if self.behaviour.get("use_probe_proxy") else None
        target = urllib.parse.urlsplit(proxy) if proxy else url
        if target.scheme != "http" or target.hostname != "127.0.0.1":
            raise ValueError("the stand-in only permits a loopback proxy")
        prefix = f"{url.scheme}://{url.netloc}{url.path}" if proxy else url.path
        for counter in range(self.behaviour.get("retry_count", 0) + 1):
            conn = http.client.HTTPConnection(target.hostname, target.port, timeout=45)
            try:
                if self.behaviour.get("extra_operation"):
                    conn.request("GET", prefix + "/models")
                    conn.getresponse().read()
                    conn.close()
                conn.request("POST", prefix + "/responses", json.dumps(body), headers)
                self.active_connections[tid] = conn
                resp = conn.getresponse()
                if resp.status == 503:
                    if counter == self.behaviour.get("retry_count", 0):
                        raise ConnectionError("scripted retries exhausted")
                    continue
                for raw in resp:
                    if raw.startswith(b"data: "):
                        event = json.loads(raw[6:])
                        if event["type"] == "response.completed":
                            return event["response"]
                raise ConnectionError("provider stream ended")
            finally:
                self.active_connections.pop(tid, None)
                conn.close()
        raise AssertionError("retry loop did not return")

    def call(self, tid: str, thread: dict, turn: dict, call: dict) -> str:
        if call["type"] == "custom_tool_call":
            item = {"type": "fileChange", "id": call["call_id"], "status": "inProgress",
                    "changes": [{"path": "probe-file-change.txt", "kind": {"type": "add"},
                                 "diff": "+scripted change"}]}
            self.note("item/started", {"threadId": tid, "turnId": turn["id"], "item": item})
            Path("probe-file-change.txt").write_bytes(b"scripted change\n")
            self.note("item/completed", {"threadId": tid, "turnId": turn["id"],
                                         "item": {**item, "status": "completed"}})
            return "patched"
        args = json.loads(call.get("arguments") or "{}")
        if call["name"] != "exec_command":
            return super().call(tid, thread, turn, call)
        command = args["cmd"]
        item = {"type": "commandExecution", "id": call["call_id"], "command": command, "cwd": os.getcwd(),
                "status": "inProgress"}
        self.note("item/started", {"threadId": tid, "turnId": turn["id"], "item": item})
        heartbeat = "yield_time_ms" in args
        if heartbeat:
            argv = ([arg.replace("''", "'") for arg in re.findall(r"'((?:''|[^'])*)'", command)]
                    if sys.platform == "win32" else shlex.split(command))
            if not self.behaviour.get("heartbeat_survives"):
                argv[argv.index("-c") + 1] = (
                    "import os, sys, threading\n"
                    "def stop_at_eof():\n"
                    "    sys.stdin.buffer.read()\n"
                    "    os._exit(0)\n"
                    "threading.Thread(target=stop_at_eof, daemon=True).start()\n"
                    + argv[argv.index("-c") + 1])
        elif sys.platform == "win32":
            argv = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command]
        else:
            argv = ["sh", "-c", command]
        env = {k: v for k, v in os.environ.items() if "_KEY" not in k and not k.endswith("_TOKEN")}
        if self.behaviour.get("shell_keeps_keys"):
            env = dict(os.environ)
        env.update((self.config.get("shell_environment_policy") or {}).get("set") or {})
        with open(os.devnull, "wb") as devnull:
            child = subprocess.Popen(argv, stdin=subprocess.PIPE
                                     if heartbeat and not self.behaviour.get("heartbeat_survives") else
                                     subprocess.DEVNULL, stdout=devnull if heartbeat else subprocess.PIPE,
                                     stderr=devnull if heartbeat else subprocess.STDOUT,
                                     text=True, env=env, creationflags=NO_WINDOW)
        self.children.append(child)
        output = ""
        if not heartbeat:
            output = child.communicate(timeout=15)[0]
        else:
            threading.Event().wait(0.7)
        self.note("item/completed", {"threadId": tid, "turnId": turn["id"],
                                     "item": {**item, "status": "completed", "aggregatedOutput": output,
                                              "exitCode": child.poll()}})
        return output

    def run_turn(self, tid: str, thread: dict, turn: dict) -> None:
        self.local.turn_client = thread.get("requester")
        params = {"threadId": tid, "turnId": turn["id"]}
        self.note("turn/started", {**params, "turn": {"id": turn["id"]}})
        status = "completed"
        total: dict[str, int] = {}
        for _ in range(5):
            instructions = self.config.get("developer_instructions", "")
            project = Path("AGENTS.md")
            if project.is_file():
                instructions += "\n" + project.read_text(encoding="utf-8")
            body = {"model": self.config.get("model"), "input": thread["history"], "tools": self.tools(thread),
                    "instructions": instructions}
            try:
                response = self.post_probe(tid, body)
            except (OSError, http.client.HTTPException):
                if self.behaviour.get("steer_abort") and thread["pending"] and not turn["interrupted"].is_set():
                    thread["history"].extend(thread["pending"])
                    thread["pending"].clear()
                    continue
                status = "interrupted" if turn["interrupted"].is_set() else "failed"
                break
            usage = response.get("usage") or {}
            last = {"inputTokens": usage.get("input_tokens", 0),
                    "cachedInputTokens": (usage.get("input_tokens_details") or {}).get("cached_tokens", 0),
                    "outputTokens": usage.get("output_tokens", 0),
                    "reasoningOutputTokens": (usage.get("output_tokens_details") or {}).get("reasoning_tokens", 0),
                    "totalTokens": usage.get("total_tokens", 0)}
            if self.behaviour.get("token_recompute"):
                last["totalTokens"] = last["inputTokens"] + last["outputTokens"]
            total = {name: total.get(name, 0) + count for name, count in last.items()}
            self.note("thread/tokenUsage/updated", {**params, "tokenUsage": {"last": last, "total": total}})
            calls = 0
            for item in response.get("output", []):
                if item["type"] == "message":
                    text = "".join(part.get("text", "") for part in item.get("content", []))
                    if text == HELD_TEXT and self.behaviour.get("steer_drop_reply"):
                        continue
                    self.note("item/completed", {**params, "item": {"type": "agentMessage", "text": text}})
                elif item["type"] in {"function_call", "custom_tool_call"}:
                    calls += 1
                    if item["name"] == "aew_probe_held" and self.behaviour.get("steer_drop_tool"):
                        continue
                    self.call(tid, thread, turn, item)
                thread["history"].append(item)
            pending = bool(thread["pending"])
            thread["history"].extend(thread["pending"])
            thread["pending"].clear()
            if not calls and not pending:
                break
        thread["turn"] = None
        self.save(tid, thread)
        self.note("turn/completed", {**params, "turn": {"id": turn["id"], "status": status}})


def main(argv: list[str], behaviour: dict[str, Any]) -> int:
    if "--help" in argv:
        options = "--ignore-user-config --ignore-rules" if behaviour.get("ignore_flags") else ""
        attach = "--remote <ADDRESS> unix://" if behaviour.get("remote_help") else ""
        print("--listen unix:// ws:// --ws-auth --ws-token-file", options, attach)
        return 0
    if argv == ["features", "list"]:
        for name in (*fake_codex.FEATURES, "enable_request_compression", "unbounded_connection_retries"):
            print(f"{name} stable false")
        return 0
    if not argv or argv[0] != "app-server" or "generate-json-schema" in argv:
        return fake_codex.main(argv, behaviour)
    if behaviour.get("exit_at_launch"):
        return 1
    server = ProbeServer(behaviour, argv)
    marker = server.home / "active-fake-probe"
    if marker.exists() and behaviour.get("second_writer_refuses"):
        print("second writer refused", file=sys.stderr, flush=True)
        return 19
    marker.touch()
    try:
        if "--strict-config" in argv and behaviour.get("reject_switch") in server.config.get("features", {}):
            print("strict config refused switch", file=sys.stderr, flush=True)
            return 20
        if "--listen" in argv:
            where = argv[argv.index("--listen") + 1]
            token = None
            if "--ws-token-file" in argv:
                token = Path(argv[argv.index("--ws-token-file") + 1]).read_text(encoding="ascii")
            server.serve_socket(where, token)
        else:
            server.serve()
    finally:
        if not behaviour.get("heartbeat_survives"):
            server.stop_children()
        marker.unlink(missing_ok=True)
    return 0


def write_launcher(directory: Path, **behaviour: Any) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / "fake-codex-probe.py"
    target.write_bytes((f"import sys\nsys.path.insert(0, {str(Path(__file__).parent)!r})\n"
                        f"import fake_codex_probe\nsys.exit(fake_codex_probe.main(sys.argv[1:], {behaviour!r}))\n"
                        ).encode())
    return target
