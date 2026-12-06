"""The Codex probe pack: how to start Codex, its schema check, its fact probes and its version source.

Every server is a private ``<binary> app-server`` over stdio (newline JSON-RPC) with the core's private homes, a private
``CODEX_HOME`` holding a ``config.toml`` that points a custom Responses provider at the core's scripted model on
loopback with a synthetic key, ``approval_policy = "never"``, a read-only sandbox, hooks off and no inherited shell
environment. No real provider, key or model is ever reached. The behaviour checks run with AEW's *lockdown*: the
sub-agent, collaboration, code-mode, app, plugin, goal and memory features off, ``[agents].enabled = false``, and every
bundled skill disabled through ``skills/config/write``. The lockdown switches only the names ``codex features list``
knows, and records the rest. The facts are what a Codex adapter will rely on, first read by the probe in
``eval/experiments/codex-probe/``.

The facts, and the fixtures they make (``tests/fixtures/codex/``):

- ``schema.methods``, ``schema.fields``, ``schema.watched``, ``schema.digest`` and ``schema.experimental``: every
  JSON-RPC method the generated app-server schema names, whether each field the adapter uses is there, which of the
  server requests and fields the adapter must answer or set are there, and a digest of the whole schema
  (``schema-<v>.json``);
- ``login.plan_destination`` and ``login.plan_synthetic``: a synthetic ChatGPT plan login (a sentinel, never a
  token), where the built-in provider sends it and how a relayed custom provider uses it;
- ``features.list``, ``tools.lockdown``, ``tools.request_user_input_switch``, ``thread.start_reply``,
  ``provider.request``, ``tools.dynamic``, ``prompt.base_instructions``, ``compaction.declared_window``,
  ``steer.next_step``, ``turn.interrupt``, ``input.inject_developer``, ``usage.token_usage``,
  ``progress.command_item``, ``thread.resume``, ``models.list`` and ``attach.listen_unix``: the behaviour checks'
  (``facts-<v>.json``).

Until a run of this pack on the VM writes them (``--write-fixtures``), there are no pinned facts: every measured fact is
reported as new, and the pack is unverified against a real binary.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import http.server
import itertools
import json
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

from aew.harness.harness_capabilities import CODEX

from . import model as scripted
from .core import API, FAIL, PASS, SKIPPED, Check, Context, Outcome, Release, dump, network_state

HARNESS = "codex"
PINNED = "0.174.0"  # the version the probe in eval/experiments/codex-probe/ read; no adapter pins one yet
MODEL = "aew-qualify-scripted"
SYNTHETIC_KEY = "sk-aew-qualify-synthetic-not-a-key"
KEY_VAR = "AEW_QUALIFY_PROVIDER_KEY"
TURN_S = 60.0
RELEASES = "https://api.github.com/repos/openai/codex/releases?per_page=30"
ASSET = "codex-package-x86_64-unknown-linux-musl.tar.gz"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# Features that add model-visible surface or behaviour AEW did not ask for. Only the names the binary's
# `features list` knows are switched off (an unknown key may stop a server starting); the rest are a fact.
LOCKDOWN = ("multi_agent", "multi_agent_v2", "collab", "collaboration_modes", "code_mode", "code_mode_host",
            "code_mode_only", "apps", "plugins", "remote_plugin", "memory_tool", "goals", "image_generation",
            "web_search", "web_search_cached", "request_permissions_tool", "default_mode_request_user_input",
            "tool_suggest", "skill_search", "js_repl", "browser_use", "computer_use", "in_app_browser",
            "send_message_to_user_async", "agent_message_board", "shell_snapshot", "memories",
            "unbounded_connection_retries", "web_search_request", "standalone_web_search", "plugin_discovery_prefetch",
            "recommended_plugins", "remote_control")
# Web search is a mode, not only a feature: with no `web_search` set, 0.174.0 resolves the mode "cached" and offers
# the Responses `web_search` built-in. The lockdown sets the mode, at the top level of the config.
WEB_SEARCH_OFF = 'web_search = "disabled"'
# What the lockdown may leave. No feature name removes `request_user_input`; its tools switch does (the
# `tools.request_user_input_switch` fact). The pack's lockdown leaves it on so that check can measure the switch
# apart, and the adapter sets the switch and still refuses a call should one arrive.
LOCKDOWN_ALLOWED = frozenset({"exec_command", "write_stdin", "view_image", "request_user_input"})

# What the adapter's path uses, by kind; `schema.fields` records each one's presence.
REQUIRED_METHODS = ("initialize", "thread/start", "thread/resume", "turn/start", "turn/steer", "turn/interrupt",
                    "thread/inject_items", "model/list", "skills/list", "skills/config/write", "item/tool/call",
                    "turn/completed", "item/started", "item/completed", "thread/tokenUsage/updated",
                    "thread/status/changed")
REQUIRED_FIELDS = ("dynamicTools", "baseInstructions", "expectedTurnId", "experimentalApi")
# What the adapter must answer or may set, recorded (not required): a server request the adapter does not know is one
# it cannot refuse on purpose, so a change here is worth a look before a pin moves.
WATCHED_METHODS = ("item/tool/requestUserInput", "mcpServer/elicitation/request",
                   "item/commandExecution/requestApproval", "item/fileChange/requestApproval", "turn/started",
                   "thread/started", "item/agentMessage/delta", "thread/compacted", "error")
WATCHED_FIELDS = ("approvalPolicy", "sandbox", "effort", "reasoningEffort", "model", "cwd", "developerInstructions",
                  "outputSchema")
# The request headers recorded by name and value; every other header is recorded by name only (values such as the
# user agent or a session id name the host or the run).
HEADER_VALUES = ("originator", "content-encoding", "content-type", "openai-beta", "accept")
# Each capability's API-depth needs: the methods (and fields) its adapter path calls.
CAPABILITY_NEEDS: dict[str, tuple[str, ...]] = {
    "wake_idle_session": ("turn/start",),
    "steer_running_turn": ("turn/steer", "expectedTurnId"),
    "interrupt_turn": ("turn/interrupt",),
    "mark_non_operator_input": ("thread/inject_items",),
    "read_model_list": ("model/list",),
    "read_usage": ("thread/tokenUsage/updated",),
    "read_progress": ("item/started", "item/completed"),
}


# ------------------------------------------------------------------------------------------------ starting the server

def command(binary: Path) -> list[str]:
    """A ``.py`` binary (the fake app-server in tests) runs with this Python."""
    return [sys.executable, str(binary)] if binary.suffix == ".py" else [str(binary)]


def config_toml(base_url: str | None, *, window: int = 1_000_000, lockdown: tuple[str, ...] | None = LOCKDOWN,
                history: str = "none", extra: tuple[str, ...] = ()) -> str:
    """The private ``config.toml``: the scripted provider (when given), AEW's fixed switches, the lockdown (the feature
    names to switch off, or None for none) and any ``extra`` TOML lines a check adds at the end."""
    lines = ['approval_policy = "never"', 'sandbox_mode = "read-only"', "check_for_update_on_startup = false"]
    if lockdown is not None:
        lines.append(WEB_SEARCH_OFF)
    if base_url is not None:
        lines = [f'model = "{MODEL}"', 'model_provider = "aewqualify"', f"model_context_window = {window}", *lines,
                 "", "[model_providers.aewqualify]", 'name = "AEW qualification"', f'base_url = "{base_url}"',
                 'wire_api = "responses"', f'env_key = "{KEY_VAR}"', "request_max_retries = 0",
                 "stream_max_retries = 0"]
    lines += ["", "[features]", "hooks = false"]
    if lockdown is not None:
        lines += [f"{f} = false" for f in lockdown] + ["", "[agents]", "enabled = false"]
    # With nothing inherited the shell has no PATH (0.174.0), so AEW names one, as the adapter's curated env will.
    lines += ["", "[shell_environment_policy]", 'inherit = "none"', 'set = { PATH = "/usr/local/bin:/usr/bin:/bin" }',
              "", "[history]", f'persistence = "{history}"', *extra]
    return "\n".join(lines) + "\n"


def features_from(listing: str) -> list[str]:
    """The feature names a ``codex features list`` output gives (its first column), or [] when it gave none."""
    names = []
    for line in listing.splitlines():
        word = line.strip().split()[0] if line.strip() else ""
        if word and all(c.isalnum() or c == "_" for c in word) and word.lower() == word:
            names.append(word)
    return names


def features(ctx: Context) -> dict[str, Any]:
    """``codex features list`` once per run: the names it gives, and which lockdown names it knows."""
    def make() -> dict[str, Any]:
        p = run_cli(ctx, ["features", "list"])
        names = features_from(p.stdout or "") if p.returncode == 0 else []
        known = set(names)
        return {"listed": names, "exit": p.returncode,
                "lockdown_off": [f for f in LOCKDOWN if not known or f in known],
                "lockdown_unknown": [f for f in LOCKDOWN if known and f not in known]}

    return ctx.once("codex.features", make)


def codex_home(ctx: Context, name: str, base_url: str | None, *, fresh: bool = True, **kw: Any) -> Path:
    """A private ``CODEX_HOME`` (owner-only) with its ``config.toml``; the lockdown is the names the binary knows unless
    the caller gives one."""
    kw.setdefault("lockdown", tuple(features(ctx)["lockdown_off"]))
    home = ctx.work / "codex" / name
    if fresh and home.exists():
        shutil.rmtree(home)
    home.mkdir(parents=True, exist_ok=True)
    home.chmod(0o700)
    (home / "config.toml").write_text(config_toml(base_url, **kw), encoding="utf-8")
    return home


def server_env(ctx: Context, home: Path) -> dict[str, str]:
    return {**ctx.env, "CODEX_HOME": str(home), KEY_VAR: SYNTHETIC_KEY}


def run_cli(ctx: Context, args: list[str], *, timeout: float = 120) -> subprocess.CompletedProcess[str]:
    home = ctx.work / "codex" / "cli"
    home.mkdir(parents=True, exist_ok=True)  # Codex refuses a CODEX_HOME that does not exist (0.174.0)
    return subprocess.run([*command(ctx.binary), *args], capture_output=True, text=True, timeout=timeout,
                          env={**ctx.env, "CODEX_HOME": str(home)}, cwd=str(ctx.work), creationflags=_NO_WINDOW)


class AppServer:
    """One ``codex app-server`` over stdio. Notifications are kept in arrival order; each server request is answered at
    once by :func:`answer`, so a turn never waits on the qualifier."""

    def __init__(self, ctx: Context, home: Path, cwd: Path, *, experimental: bool = False,
                 extra: list[str] | None = None, env: Mapping[str, str] | None = None) -> None:
        log = (ctx.work / "codex" / f"{home.name}-{int(time.time() * 1000)}.log").open("wb")
        self.p = subprocess.Popen([*command(ctx.binary), "app-server", *(extra or [])], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=log, env={**server_env(ctx, home), **(env or {})},
                                  cwd=str(cwd), text=True, bufsize=1, creationflags=_NO_WINDOW)
        log.close()
        self.replies: dict[int, dict[str, Any]] = {}
        self.notes: list[dict[str, Any]] = []
        self.server_requests: list[dict[str, Any]] = []
        self.thread_reply: dict[str, Any] = {}
        self.skills: dict[str, Any] = {}
        self.lock = threading.Lock()
        self.ids = itertools.count(1)
        threading.Thread(target=self._read, daemon=True).start()
        r = self.request("initialize", {"clientInfo": {"name": "aew-harness-qualify", "title": "AEW qualification",
                                                       "version": "0"},
                                        "capabilities": {"experimentalApi": experimental}})
        if "result" not in r:
            self.close()
            raise RuntimeError(f"initialize failed: {r.get('error')}")
        self.notify("initialized")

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
                    self.notes.append(msg)
                elif "id" in msg:
                    self.replies[msg["id"]] = msg
            if "method" in msg and "id" in msg:
                self._send({"jsonrpc": "2.0", "id": msg["id"], **answer(msg)})

    def _send(self, msg: dict[str, Any]) -> None:
        assert self.p.stdin is not None
        with contextlib.suppress(BrokenPipeError, ValueError, OSError):
            self.p.stdin.write(json.dumps(msg) + "\n")
            self.p.stdin.flush()

    def request(self, method: str, params: dict[str, Any] | None = None, timeout: float = 30) -> dict[str, Any]:
        rid = next(self.ids)
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            with self.lock:
                if rid in self.replies:
                    return self.replies.pop(rid)
            if self.p.poll() is not None:
                return {"error": {"message": f"app-server exited {self.p.returncode}"}}
            time.sleep(0.02)
        return {"error": {"message": f"timeout: {method}"}}

    def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params or {}})

    def mark(self) -> int:
        with self.lock:
            return len(self.notes)

    def since(self, mark: int) -> list[dict[str, Any]]:
        with self.lock:
            return list(self.notes[mark:])

    def wait(self, method: str, mark: int, timeout: float = TURN_S) -> dict[str, Any] | None:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            hit = next((n for n in self.since(mark) if n.get("method") == method), None)
            if hit is not None or self.p.poll() is not None:
                return hit
            time.sleep(0.02)
        return None

    def close(self) -> None:
        with contextlib.suppress(OSError, ValueError):
            assert self.p.stdin is not None
            self.p.stdin.close()
        try:
            self.p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait(timeout=5)


TOOL_OUTPUT = "aew-qualify-tool-output"


def answer(req: Mapping[str, Any]) -> dict[str, Any]:
    """A dynamic tool call gets a fixed text; an approval or a user-input request is declined (the config asks for
    none, so one arriving is a finding the check records); anything else is refused."""
    method = str(req.get("method"))
    if method == "item/tool/call":
        return {"result": {"contentItems": [{"type": "inputText", "text": TOOL_OUTPUT}], "success": True}}
    if method.endswith("requestApproval"):
        return {"result": {"decision": "decline"}}
    return {"error": {"code": -32601, "message": f"the qualifier does not serve {method}"}}


class Model(scripted.ResponsesModel):
    """The scripted Responses model, also keeping each request's headers: names always, values only for
    :data:`HEADER_VALUES` (never the key)."""

    def __init__(self, script: list[dict[str, Any]]) -> None:
        self.headers: list[dict[str, Any]] = []
        super().__init__(script, observe_headers=self._observe)

    def _observe(self, headers: Any) -> None:
        names = sorted({str(k).lower() for k in headers.keys()})
        self.headers.append({"names": names, **{n: headers.get(n) for n in HEADER_VALUES if headers.get(n)}})


@contextlib.contextmanager
def session(ctx: Context, name: str, script: list[dict[str, Any]], *, lockdown: bool = True,
            experimental: bool = False, window: int = 1_000_000, history: str = "none",
            thread: Mapping[str, Any] | None = None, extra: tuple[str, ...] = ()
            ) -> Iterator[tuple[AppServer, str, Model]]:
    """A scripted model, a private home, an app-server with the lockdown applied, and a started thread (its reply is
    ``srv.thread_reply``)."""
    llm = Model(script)
    srv = None
    try:
        off = tuple(features(ctx)["lockdown_off"]) if lockdown else None
        home = codex_home(ctx, name, llm.base_url, window=window, lockdown=off, history=history, extra=extra)
        repo = ctx.work / "codex" / "repo"
        repo.mkdir(parents=True, exist_ok=True)
        srv = AppServer(ctx, home, repo, experimental=experimental)
        if lockdown:
            disable_skills(srv, repo)
        r = srv.request("thread/start", {"cwd": str(repo), "model": MODEL, "approvalPolicy": "never",
                                         "sandbox": "read-only", **(thread or {})}, timeout=60)
        tid = ((r.get("result") or {}).get("thread") or {}).get("id")
        if not tid:
            raise RuntimeError(f"thread/start failed: {r.get('error')}")
        srv.thread_reply = r.get("result") or {}
        yield srv, tid, llm
    finally:
        if srv is not None:
            srv.close()
        llm.close()


def disable_skills(srv: AppServer, repo: Path) -> dict[str, list[str]]:
    """Disable every skill ``skills/list`` names: the names listed, and those whose disabling was refused."""
    r = srv.request("skills/list", {"cwds": [str(repo)]})
    names = sorted({s["name"] for e in (r.get("result") or {}).get("data") or [] for s in e.get("skills") or []
                    if isinstance(s, dict) and s.get("name")})
    refused = [n for n in names if "result" not in srv.request("skills/config/write", {"name": n, "enabled": False})]
    srv.skills = {"listed": names, "refused": refused, "list_error": bool(r.get("error"))}
    return srv.skills


def turn(srv: AppServer, tid: str, text: str, timeout: float = TURN_S) -> dict[str, Any]:
    """Start a turn and wait for it to end: its id, its status, and the notifications it produced."""
    mark = srv.mark()
    r = srv.request("turn/start", {"threadId": tid, "input": [{"type": "text", "text": text}]})
    done = srv.wait("turn/completed", mark, timeout)
    return {"id": ((r.get("result") or {}).get("turn") or {}).get("id"), "error": r.get("error"),
            "status": (((done or {}).get("params") or {}).get("turn") or {}).get("status"),
            "notes": srv.since(mark)}


def posts(llm: scripted.ResponsesModel) -> list[dict[str, Any]]:
    return [r for r in llm.requests if r.get("method") == "POST"]


def main_posts(llm: scripted.ResponsesModel) -> list[dict[str, Any]]:
    """The requests that offer tools: the turn's own model calls, not an auxiliary one sent before them."""
    return [r for r in posts(llm) if r.get("main")]


def input_text(body: Mapping[str, Any]) -> str:
    return json.dumps(body.get("input") or [])


def offered(body: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Each tool a request offers, by name (a nameless built-in as ``<type>``), with where it was found and whether it
    was deferred: top-level ``tools`` (namespaces flattened), and any ``additional_tools`` input item, where 0.160.0
    put them."""
    out: dict[str, dict[str, Any]] = {}

    def add(t: Mapping[str, Any], where: str) -> None:
        if t.get("type") == "namespace":
            for x in t.get("tools") or []:
                add(x, f"{where}:{t.get('name')}")
            return
        fn: Mapping[str, Any] = t["function"] if isinstance(t.get("function"), dict) else t
        # A Responses built-in (web_search, image_generation, local_shell) has a type and no name: it is kept by its
        # type, so a built-in the lockdown left on is seen.
        name = fn.get("name") or (f"<{t.get('type')}>" if t.get("type") not in (None, "function") else None)
        if name:
            out[str(name)] = {"where": where, "deferred": bool(t.get("defer_loading"))}

    for t in body.get("tools") or []:
        if isinstance(t, dict):
            add(t, "tools")
    for item in body.get("input") or []:
        if isinstance(item, dict) and item.get("type") == "additional_tools":
            for t in item.get("tools") or []:
                add(t, "additional_tools")
    return out


def agent_texts(notes: list[dict[str, Any]]) -> list[str]:
    return [str(((n.get("params") or {}).get("item") or {}).get("text") or "") for n in notes
            if n.get("method") == "item/completed"
            and ((n.get("params") or {}).get("item") or {}).get("type") == "agentMessage"]


# ------------------------------------------------------------------------------------------------- the schema (API)

def schema_index(root: Path) -> dict[str, Any]:
    """Every method string and every property name the generated schema files hold. The file layout is the binary's
    own (487 files on 0.174.0), so this walks them all rather than assume one."""
    methods: set[str] = set()
    props: set[str] = set()

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            p = node.get("properties")
            if isinstance(p, dict):
                props.update(str(k) for k in p)
                m = p.get("method")
                if isinstance(m, dict):
                    methods.update(str(v) for v in (m.get("enum") or []) if isinstance(v, str))
                    if isinstance(m.get("const"), str):
                        methods.add(m["const"])
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    digest = hashlib.sha256()
    files = sorted(root.rglob("*.json"))
    for f in files:
        raw = f.read_bytes()
        digest.update(f.relative_to(root).as_posix().encode() + b"\0" + hashlib.sha256(raw).digest())
        try:
            walk(json.loads(raw.decode("utf-8")))
        except ValueError:
            continue
    return {"methods": sorted(methods), "properties": sorted(props), "files": len(files),
            "digest": digest.hexdigest()}


def generated_schema(ctx: Context) -> dict[str, Any]:
    def make() -> dict[str, Any]:
        out = ctx.work / "codex" / "schema"
        for flags in (["--experimental"], []):
            shutil.rmtree(out, ignore_errors=True)  # a failed attempt's files never reach the index
            p = run_cli(ctx, ["app-server", "generate-json-schema", "--out", str(out), *flags])
            if p.returncode == 0:
                return {"flags": flags, **schema_index(out)}
        raise RuntimeError(f"generate-json-schema failed: {(p.stderr or p.stdout)[-400:]}")

    return ctx.once("codex.schema", make)


def schema_problems(index: Mapping[str, list[str]], needs: tuple[str, ...]) -> list[str]:
    methods, props = set(index["methods"]), set(index["properties"])
    return [f"missing {n}" for n in needs if n not in (methods if "/" in n or n == "initialize" else props)]


def check_schema(ctx: Context) -> Outcome:
    index = generated_schema(ctx)
    problems = schema_problems(index, REQUIRED_METHODS + REQUIRED_FIELDS)
    methods, props = set(index["methods"]), set(index["properties"])
    facts = {"schema.methods": index["methods"],
             "schema.fields": {n: n in props for n in REQUIRED_FIELDS},
             "schema.watched": {"methods": {n: n in methods for n in WATCHED_METHODS},
                                "fields": {n: n in props for n in WATCHED_FIELDS}},
             "schema.digest": {"files": index["files"], "sha256": index["digest"]},
             "schema.experimental": bool(index["flags"])}
    return Outcome(FAIL if problems else PASS, facts, problems)


def api_capability(ctx: Context, capability: str) -> Outcome:
    problems = schema_problems(generated_schema(ctx), CAPABILITY_NEEDS[capability])
    return Outcome(FAIL if problems else PASS, notes=problems)


# ---------------------------------------------------------------------------------------------- behaviour checks

def start_reply(reply: Mapping[str, Any]) -> dict[str, Any]:
    """What thread/start says it settled on: the effective model, reasoning effort, sandbox and approval policy (the
    adapter reads these rather than trust what it asked for). Keys are the reply's own, at the top or on the thread."""
    thread: Mapping[str, Any] = reply["thread"] if isinstance(reply.get("thread"), dict) else {}
    keys = ("model", "modelProvider", "reasoningEffort", "effort", "sandbox", "approvalPolicy")  # not cwd: a host path
    found = {k: reply.get(k, thread.get(k)) for k in keys if k in reply or k in thread}
    return {"keys": sorted(reply), "thread_keys": sorted(thread), "settled": found}


def check_lockdown(ctx: Context) -> Outcome:
    feats = features(ctx)
    with session(ctx, "lockdown", [{"text": "ready"}]) as (srv, tid, llm):
        t = turn(srv, tid, "Reply with one word.")
        reply, skills = srv.thread_reply, srv.skills
    sent = main_posts(llm)
    first = sent[0]["body"] if sent else {}
    tools = offered(first)
    extra = sorted(set(tools) - LOCKDOWN_ALLOWED)
    deferred = sorted(n for n, v in tools.items() if v["deferred"] or v["where"] != "tools")
    fact = {"tools": sorted(tools), "beyond_allowed": extra, "deferred_or_nested": deferred,
            "request_user_input_offered": "request_user_input" in tools, "skills": skills}
    headers = llm.headers[0] if llm.headers else {}
    request = {"paths": sorted({str(r.get("path")) for r in sent}), "header_names": headers.get("names", []),
               **{n: headers[n] for n in HEADER_VALUES if n in headers},
               "compressed": bool(headers.get("content-encoding")), "websocket_attempts": llm.upgrades,
               "stream": bool(sent and sent[0].get("stream")), "body_keys": sorted(first)}
    notes = [f"offered beyond the lockdown: {', '.join(extra)}"] if extra else []
    notes += [f"deferred or nested: {', '.join(deferred)}"] if deferred else []
    notes += [f"skills whose disabling was refused: {', '.join(skills['refused'])}"] if skills.get("refused") else []
    notes += ["skills/list failed, so no skill was disabled"] if skills.get("list_error") else []
    notes += [f"`features list` exited {feats['exit']}: every lockdown name was set blind"] if feats["exit"] else []
    notes += [f"turn ended {t['status']}"] if t["status"] != "completed" else []
    notes += [f"the request body is {headers['content-encoding']}-encoded"] if request["compressed"] else []
    notes += [f"{llm.upgrades} websocket upgrade(s) tried"] if llm.upgrades else []
    facts = {"features.list": {"listed": feats["listed"], "lockdown_unknown": feats["lockdown_unknown"],
                               "exit": feats["exit"]},
             "tools.lockdown": fact, "thread.start_reply": start_reply(reply), "provider.request": request}
    return Outcome(FAIL if notes or not tools else PASS, facts, notes)


def check_request_user_input_switch(ctx: Context) -> Outcome:
    """Whether ``[tools.experimental_request_user_input] enabled = false`` takes request_user_input away. Either answer
    passes: the fact says whether the adapter still needs to refuse the call."""
    extra = ("", "[tools.experimental_request_user_input]", "enabled = false")
    try:
        with session(ctx, "rui-switch", [{"text": "ready"}], extra=extra) as (srv, tid, llm):
            t = turn(srv, tid, "Reply with one word.")
    except RuntimeError as e:
        # the error text carries this run's paths and changes run to run, so only the refusal is the fact
        return Outcome(PASS, {"tools.request_user_input_switch": {"accepted": False}}, [f"refused: {e}"[:300]])
    sent = main_posts(llm)
    tools = offered(sent[0]["body"]) if sent else {}
    fact = {"accepted": True, "removes_request_user_input": bool(tools) and "request_user_input" not in tools,
            "tools": sorted(tools)}
    ok = t["status"] == "completed" and bool(tools)
    return Outcome(PASS if ok else FAIL, {"tools.request_user_input_switch": fact},
                   [] if ok else [f"turn ended {t['status']} with {len(tools)} tool(s) offered"])


def check_dynamic_tools(ctx: Context) -> Outcome:
    spec = {"name": "aew_qualify_echo", "description": "Echo text back (AEW qualification).",
            "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}}
    script = [{"call": ["aew_qualify_echo"], "arguments": {"text": "hello"}}, {"text": "done"}]
    with session(ctx, "dynamic", script, experimental=True, thread={"dynamicTools": [spec]}) as (srv, tid, llm):
        t = turn(srv, tid, "Call the echo tool.")
        calls = [q for q in srv.server_requests if q.get("method") == "item/tool/call"]
    sent = main_posts(llm)
    where = offered(sent[0]["body"]).get("aew_qualify_echo") if sent else None
    reached = len(sent) > 1 and TOOL_OUTPUT in input_text(sent[1]["body"])
    params = (calls[0].get("params") or {}) if calls else {}
    fact = {"direct": bool(where) and where["where"] == "tools" and not where["deferred"],
            "call_request": "item/tool/call" if calls else None, "call_fields": sorted(params),
            "output_reaches_model": reached}
    notes = [n for ok, n in ((fact["direct"], "the dynamic tool is not a direct function tool"),
                             (bool(calls), "no item/tool/call request arrived"),
                             (reached, "the tool's output did not reach the next request"),
                             (t["status"] == "completed", f"turn ended {t['status']}")) if not ok]
    return Outcome(FAIL if notes else PASS, {"tools.dynamic": fact}, notes)


def check_base_instructions(ctx: Context) -> Outcome:
    marker = "AEW-QUALIFY-BASE: reply with one word."
    with session(ctx, "base", [{"text": "ready"}], thread={"baseInstructions": marker}) as (srv, tid, llm):
        turn(srv, tid, "Reply.")
    with session(ctx, "base-default", [{"text": "ready"}]) as (srv, tid, default):
        turn(srv, tid, "Reply.")
    body = main_posts(llm)[0]["body"] if main_posts(llm) else {}
    plain = main_posts(default)[0]["body"] if main_posts(default) else {}
    fact = {"marker_reaches_model": marker in input_text(body) or marker in str(body.get("instructions") or ""),
            "carried_as": "instructions" if marker in str(body.get("instructions") or "") else "input",
            "replaces_default": len(input_text(body)) < len(input_text(plain)) // 2}
    notes = [n for ok, n in ((fact["marker_reaches_model"], "baseInstructions did not reach the model"),
                             (fact["replaces_default"], "the default base prompt is still sent")) if not ok]
    return Outcome(FAIL if notes else PASS, {"prompt.base_instructions": fact}, notes)


def _compacts(ctx: Context, name: str, window: int, real: int) -> dict[str, Any]:
    big = {"input_tokens": int(real * 0.95), "input_tokens_details": {"cached_tokens": 0}, "output_tokens": 10,
           "output_tokens_details": {"reasoning_tokens": 0}, "total_tokens": int(real * 0.95) + 10}
    marker = "AEW-QUALIFY-LAUNCH-CONTRACT"
    # A short base prompt of AEW's own, so Codex's default one (which may well say "summary") is never scanned.
    base = {"baseInstructions": "AEW qualification: reply briefly."}
    with session(ctx, name, [{"text": "one", "usage": big}, {"text": "two", "usage": big}], window=window,
                 thread=base) as (srv, tid, llm):
        turn(srv, tid, f"First message: {marker}.")
        turn(srv, tid, "Second message.")
        notes = srv.since(0)
    methods = sorted({str(n.get("method")) for n in notes if "compact" in str(n.get("method")).lower()})
    items = sorted({str(((n.get("params") or {}).get("item") or {}).get("type")) for n in notes
                    if "compact" in str(((n.get("params") or {}).get("item") or {}).get("type")).lower()})
    sent = posts(llm)
    # A compaction is an event or item naming it, or a request whose last input item asks for a summary (Codex's
    # local compaction appends its prompt last); never a match anywhere in a request's whole input.
    summarised = [r for r in sent if "summar" in json.dumps((r["body"].get("input") or [None])[-1]).lower()]
    return {"compacted": bool(summarised) or bool(methods) or bool(items), "by_request": bool(summarised),
            "events": methods, "item_types": items,
            "requests": len(sent), "launch_kept": all(marker in input_text(r["body"]) for r in sent[1:])}


def check_compaction(ctx: Context) -> Outcome:
    """Does a declared window larger than the usage reported keep Codex from compacting, so AEW's budget runs
    first?"""
    real = 20_000
    small, large = _compacts(ctx, "compact-small", real, real), _compacts(ctx, "compact-large", real * 100, real)
    fact = {"compacts_at_declared_window": small["compacted"], "compacts_past_a_larger_window": large["compacted"],
            "launch_message_kept": small["launch_kept"], "events": small["events"], "by_request": small["by_request"],
            "item_types": small["item_types"]}
    notes = [n for ok, n in ((not large["compacted"], "Codex compacted although the declared window was 100x the "
                                                      "usage: AEW's budget cannot run first"),
                             (small["compacted"], "no compaction at the declared window: the lever is unshown"))
             if not ok]
    return Outcome(FAIL if notes else PASS, {"compaction.declared_window": fact}, notes)


def check_steer(ctx: Context) -> Outcome:
    entered, release = threading.Event(), threading.Event()
    script = [{"text": "AEW-HELD-REPLY", "entered": entered, "release": release}, {"text": "after"}]
    with session(ctx, "steer", script, experimental=True) as (srv, tid, llm):
        mark = srv.mark()
        r = srv.request("turn/start", {"threadId": tid, "input": [{"type": "text", "text": "Start."}]})
        turn_id = ((r.get("result") or {}).get("turn") or {}).get("id")
        held = entered.wait(TURN_S)
        busy = srv.request("turn/start", {"threadId": tid, "input": [{"type": "text", "text": "AEW-BUSY"}]})
        steer = srv.request("turn/steer", {"threadId": tid, "expectedTurnId": turn_id,
                                           "input": [{"type": "text", "text": "AEW-STEER"}]})
        time.sleep(1.0)
        release.set()
        done = srv.wait("turn/completed", mark)
        texts = agent_texts(srv.since(mark))
    sent = main_posts(llm)
    second = input_text(sent[1]["body"]) if len(sent) > 1 else ""
    fact = {"steer_accepted": "result" in steer, "busy_turn_start": "steers" if "result" in busy else "refused",
            "cancels_in_flight": "AEW-HELD-REPLY" not in " ".join(texts),
            "steer_in_next_request": "AEW-STEER" in second, "busy_in_next_request": "AEW-BUSY" in second}
    status = (((done or {}).get("params") or {}).get("turn") or {}).get("status")
    notes = [n for ok, n in ((held, "the model call was never held"), (fact["steer_accepted"], "turn/steer refused"),
                             (fact["steer_in_next_request"], "the steer did not reach the next request"),
                             (status == "completed", f"turn ended {status}")) if not ok]
    return Outcome(FAIL if notes else PASS, {"steer.next_step": fact}, notes)


def check_interrupt(ctx: Context) -> Outcome:
    entered, release = threading.Event(), threading.Event()
    script = [{"text": "held", "entered": entered, "release": release}, {"text": "next"}]
    with session(ctx, "interrupt", script) as (srv, tid, llm):
        mark = srv.mark()
        r = srv.request("turn/start", {"threadId": tid, "input": [{"type": "text", "text": "Start."}]})
        turn_id = ((r.get("result") or {}).get("turn") or {}).get("id")
        entered.wait(TURN_S)
        ir = srv.request("turn/interrupt", {"threadId": tid, "turnId": turn_id})
        done = srv.wait("turn/completed", mark, 30)
        release.set()
        after = turn(srv, tid, "Again.")
    status = (((done or {}).get("params") or {}).get("turn") or {}).get("status")
    fact = {"interrupt_accepted": "result" in ir, "turn_status": status, "thread_continues": after["status"]}
    notes = [n for ok, n in ((status == "interrupted", f"turn ended {status}"),
                             (after["status"] == "completed", "the thread took no new turn")) if not ok]
    return Outcome(FAIL if notes else PASS, {"turn.interrupt": fact}, notes)


def check_inject(ctx: Context) -> Outcome:
    with session(ctx, "inject", [{"text": "one"}, {"text": "two"}]) as (srv, tid, llm):
        turn(srv, tid, "First.")
        item = {"type": "message", "role": "developer",
                "content": [{"type": "input_text", "text": "AEW-NOT-THE-OPERATOR"}]}
        r = srv.request("thread/inject_items", {"threadId": tid, "items": [item]})
        turn(srv, tid, "Second.")
    sent = posts(llm)
    role = next((i.get("role") for r_ in sent[1:] for i in r_["body"].get("input") or []
                 if isinstance(i, dict) and "AEW-NOT-THE-OPERATOR" in json.dumps(i)), None)
    fact = {"accepted": "result" in r, "role_in_request": role}
    return Outcome(PASS if role == "developer" else FAIL, {"input.inject_developer": fact},
                   [] if role == "developer" else [f"the injected item reached the model as {role!r}"])


USAGE = {"input_tokens": 1234, "input_tokens_details": {"cached_tokens": 200}, "output_tokens": 56,
         "output_tokens_details": {"reasoning_tokens": 7}, "total_tokens": 1290}


def check_progress_and_usage(ctx: Context) -> Outcome:
    script = [{"call": ["exec_command"], "arguments": {"cmd": "echo aew-qualify"}, "usage": USAGE},
              {"text": "done", "usage": USAGE}]
    with session(ctx, "progress", script) as (srv, tid, llm):
        t = turn(srv, tid, "Run echo.")

    def of(method: str) -> list[dict[str, Any]]:
        return [((n.get("params") or {}).get("item") or {}) for n in t["notes"] if n.get("method") == method]

    cmd = next((i for i in of("item/completed") if i.get("type") == "commandExecution"), {})
    began = next((i for i in of("item/started") if i.get("type") == "commandExecution"), {})
    usage = [(n.get("params") or {}).get("tokenUsage") or {} for n in t["notes"]
             if n.get("method") == "thread/tokenUsage/updated"]
    # the first event that reports a model call (a real binary may first send an empty one)
    last = next((u.get("last") for u in usage if (u.get("last") or {}).get("inputTokens")), None) or {}
    progress = {"item_type": cmd.get("type"), "fields": sorted(cmd), "started_fields": sorted(began),
                "started_before_completed": bool(began), "status": cmd.get("status"),
                "exit_code": cmd.get("exitCode"), "output_seen": "aew-qualify" in str(cmd.get("aggregatedOutput"))}
    # The scripted model reports input 1234 of which 200 cached, output 56 of which 7 reasoning (Responses
    # semantics: the details are parts of their totals). The reading says whether Codex keeps them as parts.
    tokens = {"events": len(usage), "last_fields": sorted(last), "last": last,
              "input_includes_cached": last.get("inputTokens") == 1234,
              "output_includes_reasoning": last.get("outputTokens") == 56,
              "maps": {"inputTokens": last.get("inputTokens") in (1234, 1234 - 200),
                       "cachedInputTokens": last.get("cachedInputTokens") == 200,
                       "outputTokens": last.get("outputTokens") in (56, 56 - 7),
                       "reasoningOutputTokens": last.get("reasoningOutputTokens") == 7},
              "has_total": bool(usage and usage[-1].get("total"))}
    notes = [n for ok, n in ((cmd.get("exitCode") == 0, f"no command item with exit 0 ({cmd.get('exitCode')!r})"),
                             (progress["output_seen"], "the command's output is not on its item"),
                             (all(tokens["maps"].values()), f"usage does not map: {tokens['maps']}")) if not ok]
    return Outcome(FAIL if notes else PASS, {"progress.command_item": progress, "usage.token_usage": tokens}, notes)


def check_resume(ctx: Context) -> Outcome:
    llm = scripted.start("responses", [{"text": "first"}, {"text": "second"}])
    try:
        home = codex_home(ctx, "resume", llm.base_url, history="save-all")
        repo = ctx.work / "codex" / "repo"
        repo.mkdir(parents=True, exist_ok=True)
        srv = AppServer(ctx, home, repo)
        try:
            r = srv.request("thread/start", {"cwd": str(repo), "model": MODEL, "approvalPolicy": "never",
                                             "sandbox": "read-only"}, timeout=60)
            tid = str(((r.get("result") or {}).get("thread") or {}).get("id") or "")
            turn(srv, tid, "AEW-RESUME-MARKER first.")
        finally:
            srv.close()
        srv = AppServer(ctx, home, repo)
        try:
            rr = srv.request("thread/resume", {"threadId": tid})
            t = turn(srv, tid, "Second, after a restart.")
        finally:
            srv.close()
    finally:
        llm.close()
    sent = posts(llm)
    kept = len(sent) > 1 and "AEW-RESUME-MARKER" in input_text(sent[-1]["body"])
    fact = {"resume_accepted": "result" in rr, "first_turn_in_next_request": kept}
    ok = kept and t["status"] == "completed"
    return Outcome(PASS if ok else FAIL, {"thread.resume": fact}, [] if ok else [f"resume: {fact}, {t['status']}"])


# ------------------------------------------------------------------------------ the plan login (synthetic, never real)

PLAN_SENTINEL = "aew-qualify-plan-sentinel-not-a-token"
PLAN_TYPE = "plus"  # a known non-managed plan, so no managed-policy bundle is fetched
REFRESH_VAR = "CODEX_REFRESH_TOKEN_URL_OVERRIDE"
# Calls to ``chatgpt_base_url`` that no switch turns off, each with what it is. The check allows only these (the fact
# still lists every call, so a new or a gone one shows in the diff); AEW's sandbox points ``chatgpt_base_url`` at a
# host that resolves nowhere, so such a call fails there and never reaches a real host.
KNOWN_SIDE_PATHS = {
    "GET /backend-api/wham/settings/user": "Codex's user-settings read (the backend client's get_user_settings: its "
                                           "commit-attribution policy); 0.174.0 makes it with plugins, apps and "
                                           "analytics off, and has no switch for it",
}


def _b64(obj: Any) -> str:
    return base64.urlsafe_b64encode(json.dumps(obj, separators=(",", ":")).encode()).rstrip(b"=").decode()


def synthetic_auth() -> dict[str, Any]:
    """A ChatGPT ``auth.json`` that is no credential: the sentinel as access token (not a JWT, so no expiry refresh),
    an empty refresh token, ``last_refresh`` now, and an unsigned three-part ``id_token`` carrying only the plan
    type (no account id)."""
    id_token = ".".join((_b64({"alg": "none", "typ": "JWT"}),
                         _b64({"https://api.openai.com/auth": {"chatgpt_plan_type": PLAN_TYPE}}), "aew-unsigned"))
    return {"auth_mode": "chatgpt", "OPENAI_API_KEY": None,
            "tokens": {"id_token": id_token, "access_token": PLAN_SENTINEL, "refresh_token": "", "account_id": None},
            "last_refresh": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


class Recorder:
    """A loopback HTTP server that records each request (method, path, header names, and whether the bearer is the
    sentinel; never a header's value) and answers ``status``. As a proxy it records each ``CONNECT`` target and
    refuses it, so a host the binary resolves is seen and never reached."""

    def __init__(self, status: int = 401, body: Any = None) -> None:
        self.hits: list[dict[str, Any]] = []
        rec = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_a: Any) -> None:
                pass

            def _answer(self, code: int, obj: Any) -> None:
                raw = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(raw)
                self.close_connection = True

            def _record(self) -> None:
                auth = self.headers.get("Authorization") or ""
                length = int(self.headers.get("Content-Length") or 0)
                if length:
                    self.rfile.read(length)
                rec.hits.append({"method": self.command, "target": self.path,
                                 "headers": sorted({str(k).lower() for k in self.headers.keys()}),
                                 "bearer_is_sentinel": auth == f"Bearer {PLAN_SENTINEL}",
                                 "account_id_header": bool(self.headers.get("chatgpt-account-id")),
                                 "content_encoding": self.headers.get("Content-Encoding"),
                                 "upgrade": (self.headers.get("Upgrade") or "").lower() or None})

            def do_CONNECT(self) -> None:  # noqa: N802 (http.server's name)
                self._record()
                self._answer(403, {"error": "refused by the AEW qualifier"})

            def do_GET(self) -> None:  # noqa: N802
                self._record()
                self._answer(status if body is None else 200, body if body is not None else {"error": "refused"})

            def do_POST(self) -> None:  # noqa: N802
                self._record()
                self._answer(status, {"error": {"message": "refused by the AEW qualifier", "code": "unauthorized"}})

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}"

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()


def plan_home(ctx: Context, name: str, provider: str | None, side: str) -> Path:
    """A ``CODEX_HOME`` with the synthetic ChatGPT login in a file store, the side calls off (the lockdown's
    ``plugins``, ``remote_plugin`` and ``apps`` where the binary lists them, and analytics) and their base,
    ``chatgpt_base_url``, the loopback recorder ``side``, so a side call left on is seen with its path. ``provider`` is
    a custom provider's table (TOML), made the model provider, or None for the built-in one."""
    top = ['model = "gpt-5.5"', 'cli_auth_credentials_store = "file"', f'chatgpt_base_url = "{side}/backend-api/"']
    if provider is not None:
        top.append('model_provider = "aewplan"')
    tables = ("", "[analytics]", "enabled = false", *(("", provider) if provider else ()))
    home = codex_home(ctx, name, None, extra=tables)
    text = (home / "config.toml").read_text(encoding="utf-8")
    # top-level keys before the first table, where TOML reads them as top-level
    (home / "config.toml").write_text("\n".join(top) + "\n" + text, encoding="utf-8")
    (home / "auth.json").write_text(json.dumps(synthetic_auth()), encoding="utf-8")
    (home / "auth.json").chmod(0o600)
    return home


def plan_turn(ctx: Context, home: Path, env: Mapping[str, str], wait: float) -> dict[str, Any]:
    """Start a server on ``home`` with ``env`` added, start a thread and a turn, and wait for the turn to end (it
    cannot succeed: nothing answers as a model)."""
    repo = ctx.work / "codex" / "repo"
    repo.mkdir(parents=True, exist_ok=True)
    srv = AppServer(ctx, home, repo, env=env)
    try:
        r = srv.request("thread/start", {"cwd": str(repo), "approvalPolicy": "never", "sandbox": "read-only"},
                        timeout=60)
        tid = ((r.get("result") or {}).get("thread") or {}).get("id")
        status = None
        if tid:
            mark = srv.mark()
            srv.request("turn/start", {"threadId": tid, "input": [{"type": "text", "text": "Reply."}]})
            done = srv.wait("turn/completed", mark, wait)
            status = (((done or {}).get("params") or {}).get("turn") or {}).get("status")
        return {"thread_started": bool(tid), "turn_status": status}
    finally:
        srv.close()


def _side(rec: Recorder) -> list[str]:
    """The calls a side recorder saw, as ``METHOD /path`` (no query: it can carry a run's ids)."""
    return sorted({f"{h['method']} {str(h['target']).split('?')[0]}" for h in rec.hits})


def _target_host(hit: Mapping[str, Any]) -> str | None:
    """The host a proxied request named: a ``CONNECT`` target, or an absolute URL's host; None for anything else."""
    target = str(hit["target"])
    if hit["method"] == "CONNECT":
        return target
    m = re.match(r"https?://([^/]+)", target)
    return m.group(1) if m else None


BLOCKED = "blocked: run under"
UNBLOCKED = ("the plan-login checks run only with --no-network: a transport that ignores the proxy (a websocket) "
             "would otherwise reach the real host")


def check_plan_destination(ctx: Context) -> Outcome:
    """Where the built-in provider sends a ChatGPT plan login when nothing redirects it: the hosts it resolves and
    asks the (refusing) proxy to reach. A tunnel hides the path, so the fact is the host and port, and any plain-HTTP
    URL's host. The relay's route table is checked against this fact. Loopback stays unproxied, and a refresh goes to a
    refusing loopback recorder of its own, so no run-varying port reaches the fact."""
    if not network_state().startswith(BLOCKED):
        return Outcome(SKIPPED, notes=[UNBLOCKED])
    proxy, refresh, side = Recorder(403), Recorder(400), Recorder(404)
    try:
        home = plan_home(ctx, "plan-destination", None, side.url)
        env = {"HTTPS_PROXY": proxy.url, "https_proxy": proxy.url, "HTTP_PROXY": proxy.url, "http_proxy": proxy.url,
               REFRESH_VAR: refresh.url + "/oauth/token"}
        run = plan_turn(ctx, home, env, 45)
    finally:
        for r in (proxy, refresh, side):
            r.close()
    hosts = sorted({h for h in (_target_host(x) for x in proxy.hits) if h})
    fact = {"hosts": hosts, "refresh_attempts": len(refresh.hits), "side_paths": _side(side), "path_measured": False,
            **run}
    ok = bool(hosts)
    return Outcome(PASS if ok else FAIL, {"login.plan_destination": fact},
                   [] if ok else ["no destination was seen: the binary tried no host through the proxy"])


def check_plan_synthetic(ctx: Context) -> Outcome:
    """The relay's plan route as the adapter will run it: a custom provider with ``requires_openai_auth`` at a loopback
    route that answers 401, the synthetic login, the refresh pointed at a loopback port that refuses, and the side calls
    off, their base a loopback recorder and everything else behind a refusing proxy. The bearer must be the sentinel and
    nothing may go through the proxy; the refresh attempts the override saw are recorded (a refresh sent anywhere else
    is a side call, the network being blocked)."""
    if not network_state().startswith(BLOCKED):
        return Outcome(SKIPPED, notes=[UNBLOCKED])
    route, refresh, proxy, side = Recorder(401, {"models": []}), Recorder(400), Recorder(403), Recorder(404)
    try:
        provider = ('[model_providers.aewplan]\nname = "AEW plan route"\n'
                    f'base_url = "{route.url}/backend-api/codex"\nwire_api = "responses"\n'
                    "requires_openai_auth = true\nsupports_websockets = false\nrequest_max_retries = 0\n"
                    "stream_max_retries = 0")
        home = plan_home(ctx, "plan-synthetic", provider, side.url)
        env = {"HTTPS_PROXY": proxy.url, "https_proxy": proxy.url, "HTTP_PROXY": proxy.url, "http_proxy": proxy.url,
               REFRESH_VAR: refresh.url + "/oauth/token"}
        run = plan_turn(ctx, home, env, 45)
    finally:
        for r in (route, refresh, proxy, side):
            r.close()
    calls = [h for h in route.hits if h["method"] != "CONNECT"]
    unknown = [p for p in _side(side) if p not in KNOWN_SIDE_PATHS]
    fact = {"route_paths": sorted({f"{h['method']} {str(h['target']).split('?')[0]}" for h in calls}),
            "bearer_is_sentinel": bool(calls) and all(h["bearer_is_sentinel"] for h in calls),
            "account_id_header": any(h["account_id_header"] for h in calls),
            "compressed": any(h["content_encoding"] for h in calls),
            "websocket_attempted": any(h["upgrade"] == "websocket" for h in calls),
            "refresh_attempts": len(refresh.hits),
            "side_calls": sorted({str(_target_host(h) or h["target"]) for h in proxy.hits}),
            "side_paths": _side(side),
            "side_bearer_is_sentinel": all(h["bearer_is_sentinel"] for h in side.hits if h.get("headers")
                                           and "authorization" in h["headers"]),
            "side_switches_off": [f for f in ("plugins", "remote_plugin", "apps")
                                  if f in features(ctx)["lockdown_off"]], **run}
    notes = [n for ok, n in ((bool(calls), "nothing reached the plan route: the synthetic login was not used"),
                             (fact["bearer_is_sentinel"] or not calls, "a bearer other than the sentinel was sent"),
                             (not fact["side_calls"], f"side calls tried: {', '.join(fact['side_calls'])}"),
                             (not unknown, f"side calls to chatgpt_base_url: {', '.join(unknown)}"),
                             (fact["side_bearer_is_sentinel"], "a side call sent a bearer other than the sentinel"),
                             (not fact["compressed"], "a compressed body was sent"),
                             (not fact["websocket_attempted"], "a websocket was tried")) if not ok]
    return Outcome(FAIL if notes else PASS, {"login.plan_synthetic": fact}, notes)


def check_model_list(ctx: Context) -> Outcome:
    llm = scripted.start("responses", [])
    try:
        home = codex_home(ctx, "models", llm.base_url)
        srv = AppServer(ctx, home, ctx.work)
        try:
            r = srv.request("model/list", {})
        finally:
            srv.close()
    finally:
        llm.close()
    data = (r.get("result") or {}).get("data")
    ids = sorted(str(m.get("id")) for m in data) if isinstance(data, list) else []
    fact = {"listed": bool(ids), "includes_configured_model": MODEL in ids, "provider_requests": len(llm.requests)}
    return Outcome(PASS if isinstance(data, list) else FAIL, {"models.list": fact},
                   [] if isinstance(data, list) else [f"model/list: {r.get('error')}"])


def check_listen(ctx: Context) -> Outcome:
    if sys.platform == "win32":
        return Outcome(SKIPPED, notes=["a unix socket: Linux and macOS only"])
    home = codex_home(ctx, "listen", None)
    # A short owner-only folder of its own: under --out the path can pass AF_UNIX's 108-byte limit, and 0.174.0
    # refuses a socket whose parent other users can write.
    where = Path(tempfile.mkdtemp(prefix="hqcx-"))
    sock = where / "app.sock"
    p = subprocess.Popen([*command(ctx.binary), "app-server", "--listen", f"unix://{sock}"], stdin=subprocess.PIPE,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=server_env(ctx, home),
                         cwd=str(ctx.work), creationflags=_NO_WINDOW)
    try:
        end = time.monotonic() + 15
        while time.monotonic() < end and not sock.exists() and p.poll() is None:
            time.sleep(0.05)
        mode = oct(stat.S_IMODE(sock.stat().st_mode)) if sock.exists() else None
    finally:
        p.terminate()
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait(timeout=5)
        shutil.rmtree(where, ignore_errors=True)
    fact = {"socket_created": mode is not None, "socket_mode": mode}
    return Outcome(PASS if mode else FAIL, {"attach.listen_unix": fact}, [] if mode else ["no socket appeared"])


# ---------------------------------------------------------------------------------------------- the version source

class Releases:
    """Codex's stable releases from GitHub, newest first, each with its Linux package's digest."""

    def __init__(self, url: str = RELEASES, fetch: Any = None) -> None:
        self.url, self._fetch = url, fetch or _fetch_https

    def latest(self) -> list[Release]:
        return parse_releases(self._fetch(self.url))


def _fetch_https(url: str) -> str:
    if not url.startswith("https://"):
        raise ValueError(f"not https: {url}")
    with urllib.request.urlopen(url, timeout=60) as r:  # noqa: S310 (https checked above)
        return r.read().decode()


def parse_releases(text: str) -> list[Release]:
    """Stable ``rust-v<x.y.z>`` releases with a ``sha256:`` digest on their Linux package; prereleases are skipped."""
    out = []
    for rel in json.loads(text):
        m = re.fullmatch(r"rust-v(\d+\.\d+\.\d+)", str(rel.get("tag_name") or ""))
        if not m or rel.get("prerelease") or rel.get("draft"):
            continue
        asset = next((a for a in rel.get("assets") or [] if a.get("name") == ASSET), None)
        digest = str((asset or {}).get("digest") or "")
        if asset and digest.startswith("sha256:"):
            out.append(Release(m.group(1), str(asset.get("browser_download_url")), digest[7:], "sha256",
                               asset.get("size")))
    return out


# ------------------------------------------------------------------------------------------------------- the pack

def read_version(binary: Path, work: Path, env: dict[str, str]) -> str:
    home = work / "codex" / "cli"
    home.mkdir(parents=True, exist_ok=True)
    p = subprocess.run([*command(binary), "--version"], capture_output=True, text=True, timeout=60,
                       env={**env, "CODEX_HOME": str(home)}, creationflags=_NO_WINDOW)
    m = re.search(r"(\d+\.\d+\.\d+(?:-[0-9A-Za-z.]+)?)", p.stdout or "")
    if not m:
        raise ValueError(f"`codex --version` names no version ({(p.stdout or p.stderr).strip()[:200]!r})")
    return m.group(1)


SCHEMA_FACTS = ("schema.methods", "schema.fields", "schema.watched", "schema.digest", "schema.experimental")


class CodexPack:
    harness = HARNESS

    def __init__(self, fixtures: Path, *, platform: str | None = None) -> None:
        self.fixtures = fixtures
        self.platform = platform or sys.platform
        self.version_source = Releases()
        self.pinned_version = PINNED

    def declared(self) -> Mapping[str, Mapping[str, Any]]:
        # Codex has no adapter yet: its column is the one harness_capabilities records.
        return {name: {"status": s.status, "how": s.how, "register": s.register} for name, s in CODEX.items()}

    def read_version(self, binary: Path, work: Path, env: dict[str, str]) -> str:
        return read_version(binary, work, env)

    def checks(self) -> list[Check]:
        api = [Check("api.schema", check_schema, depth=API, measures=SCHEMA_FACTS,
                     says="the generated app-server schema names every method and field the adapter path uses")]
        api += [Check(f"api.{cap}", lambda c, cap=cap: api_capability(c, cap), (cap,), depth=API,
                      says=f"the schema names {', '.join(needs)}") for cap, needs in CAPABILITY_NEEDS.items()]
        behaviour = [
            Check("tools.lockdown", check_lockdown,
                  measures=("features.list", "tools.lockdown", "thread.start_reply", "provider.request"),
                  says="with AEW's lockdown, only the allowed native tools reach the model, none deferred; what "
                       "thread/start settles on; the provider request's path and headers, uncompressed, no websocket"),
            Check("tools.request_user_input_switch", check_request_user_input_switch,
                  measures=("tools.request_user_input_switch",),
                  says="whether [tools.experimental_request_user_input] enabled = false takes request_user_input away"),
            Check("tools.dynamic", check_dynamic_tools, measures=("tools.dynamic",),
                  says="a dynamicTools entry is a direct function tool, called back by item/tool/call, its output "
                       "reaching the next request"),
            Check("prompt.base_instructions", check_base_instructions, measures=("prompt.base_instructions",),
                  says="baseInstructions reaches the model in place of Codex's own base prompt"),
            Check("compaction.declared_window", check_compaction, measures=("compaction.declared_window",),
                  says="Codex compacts at the declared window and not past a larger one"),
            Check("steer.next_step", check_steer, ("steer_running_turn", "queue_until_turn_end"),
                  measures=("steer.next_step",),
                  says="turn/steer lands at the next step; whether it cancels the in-flight call; and what "
                       "turn/start on a busy thread does"),
            Check("turn.interrupt", check_interrupt, ("interrupt_turn",), measures=("turn.interrupt",),
                  says="turn/interrupt ends a held turn and the thread takes another"),
            Check("input.inject_developer", check_inject, ("mark_non_operator_input",),
                  measures=("input.inject_developer",),
                  says="thread/inject_items with a developer message reaches the model with that role"),
            Check("progress.command_item", check_progress_and_usage, ("read_progress", "read_usage",
                                                                       "wake_idle_session"),
                  measures=("progress.command_item", "usage.token_usage"),
                  says="a shell call's item carries command, exit code and output; token usage maps field by field"),
            Check("thread.resume", check_resume, measures=("thread.resume",),
                  says="a thread resumed on a restarted server carries its first turn"),
            Check("login.plan_destination", check_plan_destination, measures=("login.plan_destination",),
                  says="where the built-in provider sends a synthetic ChatGPT plan login with nothing redirecting it "
                       "(the host the relay's plan route must match)"),
            Check("login.plan_synthetic", check_plan_synthetic, measures=("login.plan_synthetic",),
                  says="a custom provider with requires_openai_auth sends the synthetic login's sentinel, refreshes "
                       "only at the override, uncompressed, no websocket, and makes no side call"),
            Check("models.list", check_model_list, ("read_model_list",), measures=("models.list",),
                  says="model/list answers, and whether from the configured provider or Codex's bundled catalog"),
            Check("attach.listen_unix", check_listen, ("attach_to_operator_session",),
                  measures=("attach.listen_unix",),
                  says="app-server --listen unix:// makes its socket in an owner-only directory"),
        ]
        return [*api, *behaviour]

    def pinned(self, fixtures: Path) -> tuple[str, dict[str, Any]]:
        version, facts = self.pinned_version, {}
        for name in (f"schema-{version}.json", f"facts-{version}.json"):
            path = fixtures / name
            if path.exists():
                facts.update(json.loads(path.read_text(encoding="utf-8"))["facts"])
        return version, facts

    def render(self, version: str, facts: Mapping[str, Any], fixtures: Path) -> dict[str, tuple[bytes | None, str]]:
        out: dict[str, tuple[bytes | None, str]] = {}
        schema = {k: v for k, v in facts.items() if k in SCHEMA_FACTS}
        if schema:
            out[f"schema-{version}.json"] = (dump({"harness": HARNESS, "version": version, "facts": schema}),
                                             "measured: the generated app-server schema's methods and fields")
        rest = {k: v for k, v in facts.items() if k not in SCHEMA_FACTS}
        if rest:
            out[f"facts-{version}.json"] = (
                dump({"harness": HARNESS, "version": version, "platform": self.platform, "facts": rest}),
                "measured: behaviour with the scripted loopback model and AEW's lockdown")
        return out

    def unmeasured(self) -> Mapping[str, str]:
        return {
            "login.store": "Codex's own login formats (auth.json, API key) need a real login flow, not an offline "
                           "check",
            "thread.loss_mid_turn": "a server killed mid-turn is not yet probed",
            "tools.request_user_input_call": "how a request_user_input call reaches the client is not yet probed",
            "progress.file_change_item": "the lockdown offers no apply_patch tool, so a fileChange item never arises; "
                                         "shell writes are commandExecution items",
            "sandbox.workspace_write_offline": "workspace-write with network access off is not probed: its seccomp "
                                               "filter is a design question before it is a fact",
        }

    def adoptable(self, facts: Mapping[str, Any], pinned: Mapping[str, Any]) -> list[str]:
        new = sorted(set(facts.get("schema.methods") or []) - set(pinned.get("schema.methods") or []))
        return [f"app-server methods: {', '.join(new)}"] if new and pinned.get("schema.methods") else []

