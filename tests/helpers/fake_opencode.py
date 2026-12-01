"""A fake OpenCode V2 server for CI: the real OpenCode adapter, supervisor and bridge, and a scripted "model".

Started exactly like ``opencode-cli serve --stdio --hostname 127.0.0.1 --port 0``: it prints one
``{"url"}`` line, requires basic auth with ``OPENCODE_PASSWORD`` (and removes it from its own environment,
as ``--stdio`` does), and exits when its stdin closes. It serves the operations the adapter uses, with
V2's shapes, and its ``/openapi.json`` is the real 2.0.18 document (trimmed).

Its "model" runs the run's fake-agent script. Each step is one tool call, executed as
``fake_agent.py --step-file`` with **the session's shell environment when one was PUT, else the server's
own environment**, which is V2's rule. An adapter that forgot to curate the environment would leak the
server's provider secret, and the conformance scenarios would catch it.

Behaviour comes from the same script files as the fake harness (``<scripts>/<run>.json`` |
``<invocation>.json`` | ``default.json``): a list of steps, or ``{"steps", "effective", "health", "server"}``.
``server`` knobs: ``catalog_delay_s`` (counted from the first catalog request, not from server start, so a
slow start cannot eat into it), ``models``, ``openapi_drop`` (``["METHOD /path", ...]``), ``version``,
``ignore_config`` (load no configured agent), ``agents_delay_s`` (list no agent at all until this long after the
first agent request), ``plugins_activating_s`` (the location listings, agents and models, answer 2.2.6's 503 "Location
plugins did not finish activating" until this long after the first of them), ``agent_override`` (fields that differ
from the projection),
``appended_rules`` (rules the server appends after the agent's own, as 2.0.22 appends ``browser: deny``),
``stored_credentials`` (serve 2.0.22's ``GET /api/credential`` with these entries),
``subagent`` (the model starts a child session, as V2's subagent tool would),
``drop_events_every`` (close each event connection after N matching frames, optionally by event type),
``tool_parts`` (a ``write`` step records 2.0.18's ``write`` tool parts, which the run's progress digest reads),
``ask`` (a permission request before the first step), ``form`` (a form before the first step),
``queue_gap_s`` (pause at the end of a turn,
before its queued prompts are taken), ``provider_auth`` (``{"variable", "rejected_sha256": [...]}``: when the
server's own value of that variable hashes to one of these, the provider rejects it at the first model call, as
2.0.18 reports a 401: the turn fails with ``provider.auth``, no retry; optional ``status``, ``type`` and ``message``
override the failed turn's error, and ``"shape": "2.2.6"`` adds the provider's raw body, ``response.body``, which
2.2.6's ``Session.StructuredError`` carries), ``live_usage`` (F25 L1: sessions carry the
pinned ``TokenUsage.Info`` totals, and each model step adds its tokens to its session's totals; ``{"order":
"message_first" | "totals_first", "gap_s": s}`` says which of the two a reader can see first, and for how long; 2.0.18
commits a step's message and totals together, P1(e), so ``gap_s`` 0 is the pinned behaviour).

Live usage (F25 L1) is served as 2.0.18 serves it, for the paths the meter uses: ``GET /api/session`` pages in
``time.updated`` order from an opaque cursor when ``order``, ``limit`` or ``cursor`` is given, and
``GET /api/session/{id}/message`` filters by ``type`` and pages from an opaque cursor when ``type`` or ``cursor`` is
given (a cursor combined with ``order`` is a 400, as pinned). Without those parameters both answer as before. In
process, :func:`local_app` and :class:`LocalClient` serve the same routes without HTTP, and ``add_session``,
``start_call``, ``end_call``, ``record_usage``, ``fork``, ``revert`` and ``remove`` script the usage facts probe P1
pinned (``tests/fixtures/opencode/live-usage-2.0.18.json``).

Run as ``opencode --server <url> <dir>`` (what ``aew opencode`` starts) it is the Lead's TUI: its "model" runs
``<scripts>/lead-tui.json`` with the environment AEW gave the server and the TUI alike, and records the
steps in ``<scripts>/lead-tui.jsonl``. A ``lead-tui.json`` of the form
``{"driver": "vertical", ...}`` runs the vertical UAT's scripted Lead instead (``vertical/lead.py``): a policy that
reads the projection and asks the operator, not a fixed list of steps. Its top-level options are the pinned
release's, as recorded from the real binary (``tests/fixtures/opencode/tui-argv-<version>.json``): any other it refuses
as that release does, before the TUI starts (:func:`tui_refusal`).
"""

from __future__ import annotations

import base64
import http.server
import importlib.util
import json
import os
import queue
import re
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
AGENT = HERE / "fake_agent.py"


def _pinned() -> str:
    """The pinned OpenCode version, from this tree's ``capabilities.TESTED_VERSIONS`` (its one owner), loaded by path:
    the fake runs as its own process, whose ``aew`` import could be another checkout's."""
    path = HERE.parents[1] / "src" / "aew" / "harness" / "opencode" / "capabilities.py"
    spec = importlib.util.spec_from_file_location("_fake_opencode_capabilities", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # its dataclasses look their module up while it loads
    try:
        spec.loader.exec_module(module)
    finally:
        del sys.modules[spec.name]
    return str(module.TESTED_VERSIONS[0])


PINNED = _pinned()
# OpenCode 2.0.18's credential table as its migrations create it (pinned bundle, 2026-10-25).
CREDENTIAL_TABLE = ("CREATE TABLE credential (id text PRIMARY KEY, integration_id text, label text NOT NULL, value "
                    "text NOT NULL, connector_id text, method_id text, active integer, time_created integer NOT NULL, "
                    "time_updated integer NOT NULL)")
SPEC = HERE.parent / "fixtures" / "opencode" / f"openapi-{PINNED}.min.json"
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
DEFAULT_MODELS = [
    {"id": "fake-model", "modelID": "fake-model", "providerID": "fakeprov", "name": "Fake", "enabled": True,
     "variants": [{"id": "low"}, {"id": "medium"}, {"id": "high"}]},
    {"id": "cheaper-model", "modelID": "cheaper-model", "providerID": "other", "name": "Cheaper", "enabled": True,
     "variants": []},
]


def now_ms() -> float:
    return time.time() * 1000


TOOL_INPUT = "fake-tool-input-must-not-be-logged"


def tool_parts(step: dict[str, Any]) -> list[dict[str, Any]] | None:
    """The tool parts 2.0.18 records for a ``write`` step, one ``write`` part per file, shaped as the steering PR 1
    probe measured them (``state.input.path``, ``time.completed``): what the run's progress digest reads. Served only
    with the ``tool_parts`` knob; otherwise, and for other steps, the bare ``shell`` part, which the digest skips."""
    if step.get("do") != "write":
        return None
    at = now_ms()
    return [{"type": "tool", "id": new_id("call"), "name": "write", "executed": True,
             "time": {"created": at, "ran": at, "completed": at},
             "state": {"status": "completed", "input": {"path": path, "content": ""},
                       "metadata": {"truncated": False},
                       "content": [{"type": "text", "text": f"Created file successfully: {path}"}]}}
            for path in sorted(step.get("files") or {})]


def skill_parts(step: dict[str, Any]) -> list[dict[str, Any]] | None:
    """The tool part a completed ``skill`` call leaves (``{"do": "skill", "id": ID}``): what a run's ``loaded`` record
    counts (``adapter.skill_loads``: ``state.status`` and ``state.input.id``). The fake applies no skill rules, so the
    script says which id the "model" loaded; whether the run exposed it is the reader's question."""
    if step.get("do") != "skill":
        return None
    at = now_ms()
    return [{"type": "tool", "id": new_id("call"), "name": "skill", "executed": True,
             "time": {"created": at, "ran": at, "completed": at},
             "state": {"status": "completed", "input": {"id": step.get("id")}, "metadata": {"truncated": False},
                       "content": [{"type": "text", "text": "loaded"}]}}]


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(12)}"


def zero_usage() -> dict[str, Any]:
    """The pinned ``TokenUsage.Info`` shape, all zeros."""
    return {"input": 0, "output": 0, "reasoning": 0, "cache": {"read": 0, "write": 0}}


def add_usage(info: dict[str, Any], tokens: Any, cost: Any) -> None:
    """A session's totals grow by a call's usage (2.0.18's ``SessionProjector`` adds each category and the cost)."""
    if not isinstance(tokens, dict):
        return
    total = info.get("tokens") if isinstance(info.get("tokens"), dict) else {}
    cache, more = dict(total.get("cache") or {}), tokens.get("cache") or {}
    info["tokens"] = {k: (total.get(k) or 0) + (tokens.get(k) or 0) for k in ("input", "output", "reasoning")}
    info["tokens"]["cache"] = {k: (cache.get(k) or 0) + (more.get(k) or 0) for k in ("read", "write")}
    info["cost"] = (info.get("cost") or 0) + (cost or 0)


def encode_cursor(value: dict[str, Any]) -> str:
    return base64.urlsafe_b64encode(json.dumps(value).encode()).decode()


def decode_cursor(raw: str) -> dict[str, Any]:
    try:
        value = json.loads(base64.urlsafe_b64decode(raw.encode()))
    except (ValueError, TypeError) as exc:
        raise ValueError("invalid cursor") from exc
    if not isinstance(value, dict):
        raise ValueError("invalid cursor")
    return value


class Session:
    def __init__(self, info: dict[str, Any]) -> None:
        self.info = info
        self.env: dict[str, str] | None = None
        self.messages: list[dict[str, Any]] = []
        self.inbox: list[dict[str, Any]] = []
        self.prompts: list[dict[str, Any]] = []  # every prompt POST as it arrived: its id and `delivery`, for tests
        self.running = False
        self.interrupted = threading.Event()
        self.contract_done = False
        self.proc: subprocess.Popen[bytes] | None = None
        self.tool_failed = False
        self.permissions: dict[str, dict[str, Any]] = {}
        self.replies: dict[str, str] = {}
        self.forms: dict[str, dict[str, Any]] = {}
        self.error: dict[str, Any] | None = None  # why the current execution failed (`session.execution.failed`)


class FakeOpenCode:
    def __init__(self, scripts: Path) -> None:
        self.catalog_asked: float | None = None
        self.agents_asked: float | None = None
        self.plugins_asked: float | None = None
        # A worker's run sets it, and so does the contained Lead. The Lead that isn't contained keeps the operator's,
        # which may name none, and the real server then uses its own default: the fake's is in the lab.
        self.data_home = Path(os.environ.get("XDG_DATA_HOME") or scripts / "lead-server" / "harness" / "xdg-data")
        self.state = self.data_home.parent            # <run>/harness
        self.run = self.state.parent.name             # R-<INV>-<n>
        inv = self.run.rsplit("-", 1)[0][2:]
        path = next((p for p in (scripts / f"{self.run}.json", scripts / f"{inv}.json", scripts / "default.json")
                     if p.exists()), None)
        spec = json.loads(path.read_text(encoding="utf-8")) if path else []
        self.steps: list[dict[str, Any]] = spec["steps"] if isinstance(spec, dict) else spec
        self.effective: list[dict[str, Any]] | None = spec.get("effective") if isinstance(spec, dict) else None
        self.knobs: dict[str, Any] = (spec.get("server") if isinstance(spec, dict) else None) or {}
        if isinstance(spec, dict) and spec.get("health") == "incompatible":
            self.knobs.setdefault("openapi_drop", ["PUT /api/session/{sessionID}/environment"])
        self.password = os.environ.pop("OPENCODE_PASSWORD", "")
        os.environ.pop("OPENCODE_SERVER_PASSWORD", None)
        self.sessions: dict[str, Session] = {}
        self.lock = threading.RLock()
        self.message_reads = 0  # message-list requests answered with a type or cursor (F25 L1)
        self.persist_lock = threading.Lock()
        self.listeners: list[queue.Queue[dict[str, Any] | None]] = []
        (self.data_home / "opencode").mkdir(parents=True, exist_ok=True)
        # What the server was started with, for tests: variable NAMES (never values), the projection, the flags.
        started = {"env_names": sorted(os.environ), "config": json.loads(os.environ.get("OPENCODE_CONFIG_CONTENT")
                                                                        or "null"),
                   "flags": {k: os.environ.get(k) for k in ("OPENCODE_CONFIG_PROJECT_DISABLE",
                                                             "OPENCODE_DISABLE_PROJECT_CONFIG",
                                                             "OPENCODE_DISABLE_AUTOUPDATE", "XDG_CONFIG_HOME",
                                                             "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME",
                                                             "TEMP", "AEW_CONTEXT")},
                   # the variables whose value is a relay sentinel (F28 §3.6 row 6): a name, never a value
                   "sentinel_names": sorted(k for k, v in os.environ.items() if v.startswith("aew-relay-")),
                   "proxy": {k: os.environ.get(k) for k in ("HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY")},
                   "cwd": os.getcwd()}
        (self.data_home.parent / "fake-server.json").write_text(json.dumps(started, indent=1), encoding="utf-8")
        self.config = started["config"] or {}

    # ------------------------------------------------------------------ persistence and events

    def persist(self) -> None:
        with self.lock:
            db = json.loads(json.dumps({sid: {"info": s.info, "messages": s.messages, "prompts": s.prompts}
                                        for sid, s in self.sessions.items()}))
        target = self.data_home / "opencode" / "fake-db.json"
        with self.persist_lock:  # a server killed mid-write leaves the previous database, never half of one
            tmp = target.with_suffix(".tmp")
            tmp.write_text(json.dumps(db, indent=1), encoding="utf-8")
            for _ in range(100):
                try:
                    os.replace(tmp, target)
                    return
                except PermissionError:  # Windows: a reader has the file open for a moment
                    time.sleep(0.02)

    def emit(self, kind: str, data: dict[str, Any]) -> None:
        frame = {"id": new_id("evt"), "created": now_ms(), "type": kind, "data": data}
        with self.lock:
            listeners = list(self.listeners)
        for q in listeners:
            q.put(frame)

    # ------------------------------------------------------------------ the model

    def pin(self, s: Session, i: int) -> dict[str, Any]:
        if self.effective:
            e = self.effective[i % len(self.effective)]
            ref = {"providerID": e["provider"], "id": e["model"], "variant": e.get("effort") or "default"}
            return ref
        return dict(s.info["model"])

    def assistant(self, s: Session, i: int, finish: str, tool: str | None = None,
                  parts: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        msg = {"id": new_id("msg"), "type": "assistant", "agent": s.info.get("agent") or "build",
               "model": self.pin(s, i), "time": {"created": now_ms(), "completed": now_ms()},
               "content": parts or ([{"type": "tool", "name": tool}] if tool else [{"type": "text", "text": "ok"}]),
               "tokens": {"input": 100 + i, "output": 10, "reasoning": 0, "cache": {"read": 0, "write": 0}},
               "cost": 0, "finish": finish}
        live = self.knobs.get("live_usage")
        if live is not None:  # the step's usage reaches the session's totals too, in the configured order
            first, then = ((self._add_totals, self._append) if live.get("order") == "totals_first"
                           else (self._append, self._add_totals))
            first(s, msg)
            time.sleep(float(live.get("gap_s") or 0))
            then(s, msg)
        else:
            with self.lock:
                s.messages.append(msg)
        self.emit("session.step.started", {"sessionID": s.info["id"], "model": msg["model"],
                                           "assistantMessageID": msg["id"]})
        if tool is None:
            self.emit("session.step.ended", {"sessionID": s.info["id"], "assistantMessageID": msg["id"],
                                             "finish": finish, "tokens": msg["tokens"]})
        return msg

    def _append(self, s: Session, msg: dict[str, Any]) -> None:
        with self.lock:
            s.messages.append(msg)

    def _add_totals(self, s: Session, msg: dict[str, Any]) -> None:
        with self.lock:
            add_usage(s.info, msg.get("tokens"), msg.get("cost"))

    def deliver(self, s: Session, *, boundary: bool = False) -> int:
        """Steer inputs join at step boundaries. At a turn boundary one queued input follows any steers."""
        with self.lock:
            items = [i for i in s.inbox if i["delivery"] == "steer"]
            if not boundary and not items:
                items = s.inbox[:1]
            s.inbox = [i for i in s.inbox if i not in items]
            for item in items:
                s.messages.append({"id": item["id"], "type": "user", "text": item["payload"]["text"],
                                   "time": {"created": item["time"]["created"]},
                                   **({"metadata": item["payload"]["metadata"]}
                                      if "metadata" in item["payload"] else {})})
        for item in items:
            self.emit("session.inbox.delivered", {"sessionID": s.info["id"], "inboxID": item["id"]})
        return len(items)

    def provider_rejects(self, s: Session) -> str | None:
        """The ``provider_auth`` knob: a rejected key fails the first model call as pinned 2.0.18 was observed to do
        (2026-10-09, a local provider answering HTTP 401; no retry): the step's assistant message ends ``error`` with
        ``{type: provider.auth, message, status: 401}``, then ``session.step.failed`` and ``session.execution.failed``
        carry the same error. The message quotes part of the key, as OpenAI's does."""
        knob = self.knobs.get("provider_auth")
        if not knob:
            return None
        import hashlib

        if knob.get("plan_login"):
            assert "OPENAI_API_KEY" not in os.environ
            [row] = self.plan_credentials()
            key = row["value"]["access"]
        else:
            key = os.environ.get(knob["variable"]) or ""
        base = provider_base(s.info["model"])
        if knob.get("require_sentinel"):
            from aew.harness.containment.relay import SENTINEL_PREFIX

            assert key.startswith(SENTINEL_PREFIX), "the fake harness did not receive a relay sentinel"
            assert base and base.startswith("http://127.0.0.1:"), "the fake harness needs a local relay"
        if base is not None:  # a network of the run's own (F28): the relay holds the key, and the provider answers
            if call_provider(base, key, knob["rejected_sha256"]) < 400:
                return None
        elif hashlib.sha256(key.encode()).hexdigest() not in knob["rejected_sha256"]:
            return None
        message = knob.get("message") or f"Incorrect API key provided: {key[:3]}***{key[-4:]}."
        error: dict[str, Any] = {"type": knob.get("type") or "provider.auth", "message": message,
                                 "status": int(knob.get("status") or 401)}
        if knob.get("shape") == "2.2.6":  # the provider's own body, as 2.2.6 keeps it beside the message
            error["response"] = {"body": json.dumps({"error": {"message": message, "type": "invalid_request_error",
                                                               "code": knob.get("code") or "invalid_api_key"}})}
        msg = {"id": new_id("msg"), "type": "assistant", "agent": s.info.get("agent") or "build",
               "model": self.pin(s, 0), "time": {"created": now_ms(), "completed": now_ms()}, "content": [],
               "finish": "error", "error": error}
        with self.lock:
            s.messages.append(msg)
            s.error = error
        self.emit("session.step.started", {"sessionID": s.info["id"], "model": msg["model"],
                                           "assistantMessageID": msg["id"]})
        self.emit("session.step.failed", {"sessionID": s.info["id"], "assistantMessageID": msg["id"], "error": error})
        return "failed"

    def gate(self, s: Session) -> str | None:
        """A permission request or form before the first step, if the knobs ask for one."""
        sid = s.info["id"]
        if self.knobs.get("subagent"):  # a child session the parent's model started (V2: parentID)
            child = "ses_" + secrets.token_hex(12)
            with self.lock:
                self.sessions[child] = Session({**s.info, "id": child, "parentID": sid, "title": "subagent"})
            self.persist()
            self.emit("session.created", {"sessionID": child})
        if self.knobs.get("ask"):
            rid = new_id("per")
            with self.lock:
                s.permissions[rid] = {"id": rid, "sessionID": sid, "action": "shell", "resources": ["rm -rf /"]}
            self.emit("permission.asked", {"sessionID": sid, "id": rid, "action": "shell"})
            while rid not in s.replies and not s.interrupted.is_set():  # an ask blocks until answered (V2)
                time.sleep(0.05)
            if s.replies.get(rid) == "reject":
                return "interrupted"
        if self.knobs.get("form"):
            fid = new_id("frm")
            with self.lock:
                s.forms[fid] = {"id": fid, "sessionID": sid, "title": "choose", "fields": []}
            while fid in s.forms and not s.interrupted.is_set():
                time.sleep(0.05)
        return None

    def run_step(self, s: Session, i: int, step: dict[str, Any]) -> str | None:
        """One tool call. Returns an outcome to end the turn with, or None to continue."""
        msg = self.assistant(s, i, "tool-calls", tool="shell",
                             parts=skill_parts(step) or (tool_parts(step) if self.knobs.get("tool_parts") else None))
        call = new_id("call")  # V2: a tool is named when its input starts; `called` carries the call id and input
        self.emit("session.tool.input.started", {"sessionID": s.info["id"], "id": call, "name": "shell",
                                                 "assistantMessageID": msg["id"]})
        self.emit("session.tool.called", {"sessionID": s.info["id"], "id": call, "input": {"command": TOOL_INPUT},
                                          "executed": True, "assistantMessageID": msg["id"]})
        s.tool_failed = False
        try:
            return self._run_tool(s, i, step)
        finally:
            self.emit("session.tool.failed" if s.interrupted.is_set() or s.tool_failed else "session.tool.success",
                      {"sessionID": s.info["id"], "id": call, "assistantMessageID": msg["id"]})
            self.emit("session.step.ended", {"sessionID": s.info["id"], "assistantMessageID": msg["id"],
                                             "finish": "tool-calls", "tokens": msg["tokens"]})

    def _run_tool(self, s: Session, i: int, step: dict[str, Any]) -> str | None:
        do = step["do"]
        if do == "exit":
            if step.get("code", 0):
                os._exit(int(step["code"]))  # the harness crashed
            return "succeeded"
        if do == "hang":
            s.interrupted.wait()
            return "interrupted"
        if do in ("model_step", "skill"):  # a skill call runs no process of the agent's
            return None
        step_file = self.state / "steps" / f"{i}.json"
        step_file.parent.mkdir(exist_ok=True)
        step_file.write_text(json.dumps(step), encoding="utf-8")
        env = dict(s.env) if s.env is not None else dict(os.environ)  # V2: sessionEnvironment ?? process.env
        s.proc = subprocess.Popen([sys.executable, str(AGENT), "--step-file", str(step_file), "--index", str(i),
                                   "--transcript", str(self.state / "transcript.jsonl")],
                                  cwd=s.info["location"]["directory"], env=env, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
        s.proc.wait()
        s.tool_failed = s.proc.returncode != 0
        if do == "shell":
            rows = [json.loads(line) for line in (self.state / "transcript.jsonl").read_text(
                encoding="utf-8").splitlines()]
            result = next(row["result"] for row in reversed(rows) if row["i"] == i)
            s.tool_failed = bool(result.get("timed_out") or result.get("exit"))
        s.proc = None
        return "interrupted" if s.interrupted.is_set() else None

    def execute(self, s: Session) -> None:
        sid = s.info["id"]
        self.emit("session.execution.started", {"sessionID": sid})
        outcome = "succeeded"
        try:
            self.deliver(s)
            if not s.contract_done:
                s.contract_done = True
                outcome = self.gate(s) or self.provider_rejects(s) or "succeeded"
                for i, step in enumerate(self.steps if outcome == "succeeded" else []):
                    ended = self.run_step(s, i, step)
                    if ended:
                        outcome = ended
                        break
                    self.deliver(s, boundary=True)
            if outcome == "succeeded":
                self.assistant(s, len(self.steps), "stop")
            requeue = self.knobs.get("idle_before_queue_s")
            while outcome == "succeeded" and requeue is None:  # queued prompts: answered in the same execution
                time.sleep(float(self.knobs.get("queue_gap_s") or 0))
                if not self.deliver(s):
                    break
                self.assistant(s, len(self.steps), "stop")
        finally:
            with self.lock:
                s.messages.append({"id": new_id("msg"), "type": "idle", "outcome": outcome,
                                   "time": {"created": now_ms()}})
                s.info["outcome"] = outcome
            # Saved before the session stops being active: a client that sees the turn end may stop the server at
            # once, and the saved conversation must already hold everything the turn did (a CI race, PR #5).
            self.persist()
            with self.lock:
                s.running = False
                s.interrupted.clear()
                pending = bool(s.inbox)
                error, s.error = s.error, None
            self.emit(f"session.execution.{outcome}", {"sessionID": sid, **({"error": error} if error else {})})
        if pending and outcome == "succeeded" and self.knobs.get("idle_before_queue_s") is not None:
            # The race a real server has: the turn is idle, a prompt queued during it is not yet delivered, and
            # a new execution starts a moment later. A client that saw only "idle" would call the run finished.
            time.sleep(float(self.knobs["idle_before_queue_s"]))
            with self.lock:
                s.running = True
            self.execute(s)

    def prompt(self, s: Session, body: dict[str, Any]) -> dict[str, Any]:
        item = {"id": body.get("id") or new_id("msg"), "sessionID": s.info["id"], "time": {"created": now_ms()},
                "type": "user", "payload": {"text": body["text"]}, "delivery": body.get("delivery") or "steer"}
        if "metadata" in body:
            item["payload"]["metadata"] = body["metadata"]
        with self.lock:
            earlier = next((p for p in s.inbox if p["id"] == item["id"]), None)
            delivered = next((p for p in s.messages if p["id"] == item["id"] and p["type"] == "user"), None)
            if delivered is not None:
                return {**item, "time": delivered["time"], "payload": {"text": delivered["text"]}}
            if earlier is None:
                s.inbox.append(item)
                s.prompts.append({"id": item["id"], "delivery": body.get("delivery")})  # None when absent
            start = not s.running and body.get("resume") is not False
            s.running = s.running or start
        if earlier is None:
            self.persist()  # a test reads what was posted even when the server is stopped before the turn ends
            self.emit("session.inbox.enqueued", {"sessionID": s.info["id"], "inboxID": item["id"]})
        if start:
            threading.Thread(target=self.execute, args=(s,), daemon=True).start()
        return earlier or item

    # ------------------------------------------------------------------ API

    def spec(self) -> dict[str, Any]:
        spec = json.loads(SPEC.read_text(encoding="utf-8"))
        for entry in self.knobs.get("openapi_drop") or []:
            method, path = entry.split(" ", 1)
            spec["paths"].get(path, {}).pop(method.lower(), None)
        if "stored_credentials" in self.knobs or self.knobs.get("plan_credentials"):  # 2.0.22's credential store
            spec["paths"]["/api/credential"] = {"get": {"operationId": "credential.list"}}
        return spec

    def plan_credentials(self) -> list[dict[str, Any]]:
        import sqlite3
        from contextlib import closing

        from aew.harness.opencode import login

        path = self.data_home / "opencode" / login.DB
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as con:
            return [{"id": row_id, "value": json.loads(value)}
                    for row_id, value in con.execute("SELECT id, value FROM credential")]

    def plugins_activating(self) -> bool:
        """The ``plugins_activating_s`` knob: still activating, counted from the first location listing."""
        now = time.monotonic()
        if self.plugins_asked is None:
            self.plugins_asked = now
        return now - self.plugins_asked < float(self.knobs.get("plugins_activating_s") or 0)

    def agents(self) -> list[dict[str, Any]]:
        """Agents as V2 reports them: its defaults, then the configuration's rules, then the agent's own."""
        defaults = [{"action": "*", "resource": "*", "effect": "allow"},
                    {"action": "external_directory", "resource": "*", "effect": "ask"},
                    {"action": "read", "resource": "*.env", "effect": "ask"}]
        now = time.monotonic()
        if self.agents_asked is None:
            self.agents_asked = now
        if now - self.agents_asked < float(self.knobs.get("agents_delay_s") or 0):
            return []
        out = [{"id": "build", "name": "build", "mode": "primary", "permissions": defaults}]
        if self.knobs.get("ignore_config"):
            return out
        for name, agent in (self.config.get("agents") or {}).items():
            model = agent.get("model") or {}
            info = {"id": name, "name": name, "mode": agent.get("mode"), "system": agent.get("system"),
                    "steps": agent.get("steps"),
                    "model": {"providerID": model.get("providerID"), "id": model.get("model"),
                              "variant": model.get("variant") or "default"} if model else None,
                    "permissions": defaults + list(self.config.get("permissions") or [])
                    + list(agent.get("permissions") or [])}
            if name == "aew":
                info.update(self.knobs.get("agent_override") or {})
                info["permissions"] = info["permissions"] + list(self.knobs.get("appended_rules") or [])
            out.append(info)
        return out

    def models(self) -> list[dict[str, Any]]:
        now = time.monotonic()
        if self.catalog_asked is None:
            self.catalog_asked = now
        if now - self.catalog_asked < float(self.knobs.get("catalog_delay_s") or 0):
            return []
        offered = list(self.knobs.get("models") or DEFAULT_MODELS)
        # As 2.0.18 does (measured, 2026-10-24): a model the configuration names is listed even when the catalog does
        # not offer it, made up from the provider's defaults: no family, no release time, its name its id.
        known = {(m.get("providerID"), m.get("id")) for m in offered}
        for provider, entry in (self.config.get("providers") or {}).items():
            for model in (entry.get("models") or {}):
                if (provider, model) not in known:
                    offered.append({"id": model, "providerID": provider, "name": model, "enabled": True,
                                    "time": {"released": 0}, "variants": []})
        # Each model's address as 2.0.18 shows it (measured 2026-11-06): the configuration's for that model, else the
        # catalog's own, else the configuration's for its provider. So on the relay route the pinned model shows the
        # relay's, and its catalog neighbours their own.
        providers = self.config.get("providers") or {}
        shown = []
        for model in offered:
            entry = providers.get(model.get("providerID")) or {}
            named = (((entry.get("models") or {}).get(model.get("id")) or {}).get("settings") or {}).get("baseURL")
            address = named or (model.get("settings") or {}).get("baseURL") or (entry.get("settings") or {}).get(
                "baseURL")
            shown.append({**model, "settings": {**(model.get("settings") or {}), "baseURL": address}} if address
                         else model)
        return shown

    def route(self, method: str, path: str, query: dict[str, list[str]], body: Any) -> tuple[int, Any]:
        m = re.fullmatch(r"/api/session/(ses[^/]+)(/.*)?", path)
        if m:
            with self.lock:
                s = self.sessions.get(m.group(1))
            if s is None:
                return 404, {"message": f"Session not found: {m.group(1)}"}
            return self.session_route(method, s, m.group(2) or "", query, body)
        if (method, path) == ("GET", "/openapi.json"):
            return 200, self.spec()
        if (method, path) == ("GET", "/api/credential") and "stored_credentials" in self.knobs:
            return 200, {"data": self.knobs["stored_credentials"]}
        if (method, path) == ("GET", "/api/credential") and self.knobs.get("plan_credentials"):
            return 200, {"data": self.plan_credentials()}
        if (method, path) == ("GET", "/api/info"):
            return 200, {"version": self.knobs.get("version") or PINNED, "pid": os.getpid(), "urls": [],
                         "paths": {"tmp": str(self.state / "tmp")}}
        if (method, path) in (("GET", "/api/agent"), ("GET", "/api/model")) and self.plugins_activating():
            # 2.2.6's body, as served on the Rocky VM (2026-11-07)
            return 503, {"_tag": "ServiceUnavailableError", "message": "Location plugins did not finish activating",
                         "service": "plugin"}
        if (method, path) == ("GET", "/api/agent"):
            return 200, {"location": {"directory": (query.get("location[directory]") or [""])[0]},
                         "data": self.agents()}
        if (method, path) == ("GET", "/api/model"):
            return 200, {"location": {"directory": (query.get("location[directory]") or [""])[0]},
                         "data": self.models()}
        if (method, path) == ("POST", "/api/session"):
            sid = "ses_" + secrets.token_hex(12)
            info = {"id": sid, "projectID": "fake", "title": body.get("title"), "agent": body.get("agent"),
                    "model": {"variant": "default", **(body.get("model") or {})}, "location": body.get("location"),
                    "permissions": body.get("permissions") or [], "metadata": body.get("metadata") or {},
                    "cost": 0, "tokens": {"input": 0, "output": 0},
                    # `updated` is required in the pinned schema (Session.Info.time): the Lead broker's poster picks
                    # the session to wake by it (`lead_wake.LeadPoster.session`)
                    "time": {"created": now_ms()}}
            info["time"]["updated"] = info["time"]["created"]
            if self.knobs.get("live_usage") is not None:
                info["tokens"] = zero_usage()
            with self.lock:
                self.sessions[sid] = Session(info)
            self.persist()
            self.emit("session.created", {"sessionID": sid})
            return 200, {"data": info}
        if (method, path) == ("GET", "/api/session"):
            if {"order", "limit", "cursor"} & set(query):
                return self.list_sessions(query)
            with self.lock:
                return 200, {"data": [s.info for s in self.sessions.values()]}
        if (method, path) == ("GET", "/api/session/active"):
            with self.lock:
                return 200, {"data": {sid: {"type": "running"} for sid, s in self.sessions.items() if s.running}}
        return 404, {"message": f"no route {method} {path}"}

    def session_route(self, method: str, s: Session, rest: str, query: dict[str, list[str]],
                      body: Any) -> tuple[int, Any]:
        if (method, rest) == ("GET", ""):
            return 200, {"data": s.info}
        if (method, rest) == ("PUT", "/environment"):
            s.env = dict(body["variables"])
            return 204, None
        if (method, rest) == ("POST", "/prompt"):
            return 200, {"data": self.prompt(s, body)}
        if (method, rest) == ("POST", "/interrupt"):
            was = s.running
            s.interrupted.set()
            proc = s.proc
            if proc is not None:
                proc.kill()
            return 200, {"interrupted": was}
        if (method, rest) == ("GET", "/message") and ({"type", "cursor"} & set(query)):
            return self.list_messages(s, query)
        if (method, rest) == ("GET", "/message"):
            with self.lock:
                msgs = list(s.messages)
            if (query.get("order") or ["asc"])[0] == "desc":
                msgs.reverse()
            limit = int((query.get("limit") or ["1000"])[0])
            return 200, {"data": msgs[:limit], "cursor": {}}
        mm = re.fullmatch(r"/message/(msg_[^/]+)", rest)
        if mm and method == "GET":
            with self.lock:
                found = next((x for x in s.messages if x["id"] == mm.group(1)), None)
            return (200, {"data": found}) if found else (
                404, {"_tag": "MessageNotFoundError", "message": "Message not found"})
        if (method, rest) == ("GET", "/inbox"):
            with self.lock:
                return 200, {"data": list(s.inbox)}
        if (method, rest) == ("GET", "/permission"):
            with self.lock:
                return 200, {"data": [p for rid, p in s.permissions.items() if rid not in s.replies]}
        pm = re.fullmatch(r"/permission/(per_[^/]+)/reply", rest)
        if pm and method == "POST":
            s.replies[pm.group(1)] = body["decision"]
            return 204, None
        if (method, rest) == ("GET", "/form"):
            with self.lock:
                return 200, {"data": list(s.forms.values())}
        fm = re.fullmatch(r"/form/(frm_[^/]+)", rest)
        if fm and method == "DELETE":
            with self.lock:
                s.forms.pop(fm.group(1), None)
            return 204, None
        return 404, {"message": f"no route {method} {rest}"}

    # ------------------------------------------------------------------ live usage (F25 L1)

    def list_sessions(self, query: dict[str, list[str]]) -> tuple[int, Any]:
        """``session.list`` as 2.0.18 pages it: ordered and anchored on ``(time.updated, id)``; the cursor carries the
        order and the anchor (not the limit, which each request gives or defaults to 50)."""
        limit = int((query.get("limit") or ["50"])[0])
        raw = (query.get("cursor") or [None])[0]
        if raw is not None:
            try:
                cur = decode_cursor(raw)
            except ValueError:
                return 400, {"message": "Invalid cursor"}
            order, anchor = cur["order"], (cur["time"], cur["id"])
        else:
            order, anchor = (query.get("order") or ["desc"])[0], None
        with self.lock:
            infos = [dict(s.info) for s in self.sessions.values()]

        def key(i: dict[str, Any]) -> tuple[float, str]:
            t = i.get("time") or {}
            return float(t.get("updated") or t.get("created") or 0), str(i["id"])

        infos.sort(key=key, reverse=order == "desc")
        if anchor is not None:
            infos = [i for i in infos if (key(i) > tuple(anchor) if order == "asc" else key(i) < tuple(anchor))]
        page = [json.loads(json.dumps(i)) for i in infos[:limit]]
        cursor: dict[str, Any] = {}
        if page:
            last = key(page[-1])
            cursor["next"] = encode_cursor({"order": order, "time": last[0], "id": last[1]})
        return 200, {"data": page, "cursor": cursor}

    def list_messages(self, s: Session, query: dict[str, list[str]]) -> tuple[int, Any]:
        """``session.message.list`` as 2.0.18 pages it (``SessionStore.messages``): in position order, filtered by
        ``type``, with a cursor on the last item of every non-empty page (an empty page ends the list) that carries
        only the anchor's id and the order and is never combined with ``order``. The anchor is looked up among all
        the session's messages; **when it is gone (a revert deleted it) the page is empty, for good**
        (``if(r.cursor&&!c)return[]``)."""
        raw = (query.get("cursor") or [None])[0]
        if raw is not None and "order" in query:
            return 400, {"message": "Cursor cannot be combined with order"}
        limit = min(int((query.get("limit") or ["100"])[0]), 200)
        kind = (query.get("type") or [None])[0]
        with self.lock:
            self.message_reads += 1
            every = list(s.messages)
        positions = list(range(len(every)))
        if raw is not None:
            try:
                cur = decode_cursor(raw)
            except ValueError:
                return 400, {"message": "Invalid cursor"}
            order = cur["order"]
            ids = [m["id"] for m in every]
            if cur["id"] not in ids:
                return 200, {"data": [], "cursor": {}}
            at = ids.index(cur["id"])
            positions = [i for i in positions if (i > at if order == "asc" else i < at)]
        else:
            order = (query.get("order") or ["desc"])[0]
        if order != "asc":
            positions.reverse()
        ordered = [every[i] for i in positions if kind is None or every[i].get("type") == kind]
        page = [json.loads(json.dumps(m)) for m in ordered[:limit]]
        cursor: dict[str, Any] = {}
        if page:
            cursor["next"] = encode_cursor({"order": order, "id": page[-1]["id"], "direction": "next"})
        return 200, {"data": page, "cursor": cursor}

    def add_session(self, *, model: dict[str, Any] | None = None, parent: str | None = None,
                    created: float | None = None) -> str:
        sid = "ses_" + secrets.token_hex(12)
        at = now_ms() if created is None else created
        info: dict[str, Any] = {"id": sid, "projectID": "fake", "title": "scripted", "agent": "build",
                                "model": dict(model or {"providerID": "fakeprov", "id": "fake-model",
                                                        "variant": "default"}),
                                "location": {"directory": str(self.state)}, "cost": 0, "tokens": zero_usage(),
                                "time": {"created": at, "updated": at}}
        if parent is not None:
            info["parentID"] = parent
        with self.lock:
            self.sessions[sid] = Session(info)
        return sid

    def start_call(self, sid: str, *, model: dict[str, Any] | None = None, kind: str = "assistant",
                   created: float | None = None) -> str:
        """A model call begins: its message exists, with no tokens and (for an assistant call) no ``time.completed``;
        a compaction is ``running`` (P1(a), (f))."""
        s = self.sessions[sid]
        mid = new_id("msg")
        at = now_ms() if created is None else created
        if kind == "assistant":
            msg: dict[str, Any] = {"id": mid, "type": "assistant", "agent": "build",
                                   "model": dict(model or s.info["model"]), "time": {"created": at}, "content": []}
        else:
            msg = {"id": mid, "type": "compaction", "status": "running", "reason": "auto", "summary": "",
                   "recent": "", "time": {"created": at}}
        with self.lock:
            s.messages.append(msg)
        return mid

    def end_call(self, sid: str, mid: str, *, tokens: dict[str, Any] | None, cost: float = 0.0,
                 error: dict[str, Any] | None = None, parts: tuple[str, ...] = ("message", "totals"),
                 completed: float | None = None, model: dict[str, Any] | None = None) -> None:
        """A model call ends. An assistant call's message gets ``time.completed``, ``finish`` and its tokens, and the
        session's totals grow by them in the same transaction (P1(a), (e)); a failure with no usage carries none and
        leaves the totals alone (P1(c)). ``parts`` applies only one of the two halves, to stage a reader's skew (a
        compaction's totals are recorded before its message completes, P1(e))."""
        s = self.sessions[sid]
        with self.lock:
            msg = next(m for m in s.messages if m["id"] == mid)
            if "message" in parts:
                if msg["type"] == "assistant":
                    msg["time"]["completed"] = now_ms() if completed is None else completed
                    msg["finish"] = "error" if error else "stop"
                    if error:
                        msg["error"] = error
                else:
                    msg["status"] = "failed" if error else "completed"
                    if error:
                        msg["error"] = error
                    else:
                        msg["model"] = dict(model or s.info["model"])
                if tokens is not None:
                    msg["tokens"], msg["cost"] = json.loads(json.dumps(tokens)), cost
            if "totals" in parts and tokens is not None:
                add_usage(s.info, tokens, cost)

    def record_usage(self, sid: str, tokens: dict[str, Any], cost: float = 0.0) -> None:
        """``session.usage.recorded``: a title (or compaction) call's usage reaches the totals, on no message."""
        with self.lock:
            add_usage(self.sessions[sid].info, tokens, cost)

    def fork(self, sid: str, *, created: float | None = None) -> str:
        """``session.fork``: a new root session whose totals start at zero, holding copies (new ids, the original
        creation times) of the source's finished messages (P1(d))."""
        src = self.sessions[sid]
        fid = self.add_session(model=src.info["model"], created=created)
        with self.lock:
            f = self.sessions[fid]
            f.info["fork"] = {"sessionID": sid, "boundary": {"type": "through", "messageID": src.messages[-1]["id"]}}
            for m in src.messages:
                done = ((m.get("time") or {}).get("completed") is not None if m["type"] == "assistant"
                        else m.get("status") != "running")
                if done:
                    f.messages.append({**json.loads(json.dumps(m)), "id": new_id("msg")})
        return fid

    def revert(self, sid: str, mid: str) -> None:
        """``session.revert.committed``: messages from ``mid`` on are deleted; the totals stay (P1(d))."""
        with self.lock:
            s = self.sessions[sid]
            at = next(i for i, m in enumerate(s.messages) if m["id"] == mid)
            del s.messages[at:]

    def remove(self, sid: str) -> None:
        with self.lock:
            self.sessions.pop(sid, None)

    def set_totals(self, sid: str, tokens: dict[str, Any], cost: float | None = None) -> None:
        """Totals written directly (``session.import`` sets them, and the REST store is model-writable)."""
        with self.lock:
            info = self.sessions[sid].info
            info["tokens"] = json.loads(json.dumps(tokens))
            if cost is not None:
                info["cost"] = cost

    def set_running(self, sid: str, running: bool) -> None:
        with self.lock:
            self.sessions[sid].running = running


def handler_for(app: FakeOpenCode) -> type[http.server.BaseHTTPRequestHandler]:
    expected = "Basic " + base64.b64encode(f"opencode:{app.password}".encode()).decode()

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args: Any) -> None:
            pass

        def _reply(self, status: int, body: Any) -> None:
            raw = b"" if body is None else json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _handle(self, method: str) -> None:
            if self.headers.get("Authorization") != expected:
                return self._reply(401, {"message": "Unauthorized"})
            url = urlparse(self.path)
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length)) if length else None
            if (method, url.path) == ("GET", "/api/event"):
                return self._events()
            status, out = app.route(method, url.path, parse_qs(url.query), body)
            self._reply(status, out)

        def _events(self) -> None:
            q: queue.Queue[dict[str, Any] | None] = queue.Queue()
            with app.lock:
                app.listeners.append(q)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            drop = app.knobs.get("drop_events_every") or 0
            event_type = drop["type"] if isinstance(drop, dict) else None
            every = int(drop["count"] if isinstance(drop, dict) else drop)
            sent = 0
            try:
                frame: dict[str, Any] | None = {"id": new_id("evt"), "type": "server.connected", "data": {}}
                while frame is not None:
                    self.wfile.write(f"data: {json.dumps(frame)}\n\n".encode())
                    self.wfile.flush()
                    if event_type is None or frame["type"] == event_type:
                        sent += 1
                    if every and sent >= every:  # the stream is lost; the client must not depend on it
                        break
                    frame = q.get()
            except OSError:
                pass
            finally:
                with app.lock:
                    app.listeners.remove(q)
                self.close_connection = True

        def do_GET(self) -> None:
            self._handle("GET")

        def do_POST(self) -> None:
            self._handle("POST")

        def do_PUT(self) -> None:
            self._handle("PUT")

        def do_DELETE(self) -> None:
            self._handle("DELETE")

    return Handler


class LocalClient:
    """The fake's routes in process, with the adapter ``Client``'s ``get`` signature and errors (F25 L1's meter
    tests). ``requests`` records every ``(method, path, params)`` sent, for the pinned-operation check; ``down``
    makes every request fail as an unreachable server does."""

    def __init__(self, app: FakeOpenCode) -> None:
        self.app = app
        self.requests: list[tuple[str, str, dict[str, str]]] = []
        self.down = False

    def get(self, path: str, params: dict[str, str] | None = None, **_kw: Any) -> Any:
        from aew.harness.opencode.client import OpenCodeError, OpenCodeUnavailable

        self.requests.append(("GET", path, dict(params or {})))
        if self.down:
            raise OpenCodeUnavailable(f"GET {path}: the fake server is down")
        status, body = self.app.route("GET", path, {k: [v] for k, v in (params or {}).items()}, None)
        if status >= 400:
            raise OpenCodeError("GET", path, status, body)
        return json.loads(json.dumps(body))


def local_app(root: Path, knobs: dict[str, Any] | None = None) -> FakeOpenCode:
    """A fake server in process, for tests that drive its routes through :class:`LocalClient`. Its files live under
    ``root``; the process environment is left as it was."""
    run = root / "R-LOCAL-1"
    data = run / "harness" / "xdg-data"
    data.mkdir(parents=True, exist_ok=True)
    scripts = root / "scripts"
    scripts.mkdir(exist_ok=True)
    (scripts / "default.json").write_text(json.dumps({"steps": [], "server": {"live_usage": {}, **(knobs or {})}}),
                                          encoding="utf-8")
    saved = {k: os.environ.get(k) for k in ("XDG_DATA_HOME", "OPENCODE_PASSWORD", "OPENCODE_SERVER_PASSWORD")}
    os.environ["XDG_DATA_HOME"] = str(data)
    try:
        return FakeOpenCode(scripts)
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def read_db(path: Path) -> dict[str, Any]:
    """The fake server's database as a test reads it, ``{}`` before the first write. Every reader goes through here:
    on Windows, a read that meets ``persist``'s ``os.replace`` gets PermissionError for that moment (the file is
    being swapped), so the reader waits it out the way ``persist`` waits out a reader. Bounded: 100 tries 20 ms
    apart, then the error stands."""
    for attempt in range(100):
        try:
            return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        except PermissionError:
            if attempt == 99:
                raise
            time.sleep(0.02)
    raise AssertionError("unreachable")


TUI_SCRIPT, TUI_TRANSCRIPT, TUI_ARGV = "lead-tui.json", "lead-tui.jsonl", "lead-tui-argv.json"
TUI_RECORD = HERE.parent / "fixtures" / "opencode" / f"tui-argv-{PINNED}.json"


def recorded_tui_options(record: Path = TUI_RECORD) -> dict[str, bool]:
    """The pinned release's top-level options, each with whether it takes a value, read from its recorded ``--help``
    (the FLAGS and GLOBAL FLAGS sections: ``  --session, -s string    Session ID ...``)."""
    lines = json.loads(record.read_text(encoding="utf-8"))["help"]
    options: dict[str, bool] = {}
    section = ""
    for line in lines:
        if line and not line.startswith(" "):
            section = line.strip()
            continue
        if section not in ("FLAGS", "GLOBAL FLAGS") or not line.strip():
            continue
        head = re.split(r"\s{2,}", line.strip())[0]
        parts = [part.partition(" ") for part in head.split(", ")]
        takes = any(rest for _name, _sep, rest in parts)
        options.update(dict.fromkeys((name for name, _sep, _rest in parts), takes))
    return options


def tui_refusal(argv: list[str], options: dict[str, bool] | None = None) -> str | None:
    """The pinned release's refusal of a top-level option it does not take, as it words it, or None."""
    options = recorded_tui_options() if options is None else options
    i = 0
    while i < len(argv):
        name, eq, _value = argv[i].partition("=")
        if name.startswith("-"):
            if name not in options:
                return f"Unrecognized flag: {name} in command opencode"
            i += 1 if eq or not options[name] else 2
            continue
        i += 1
    return None


def tui(argv: list[str], scripts: Path) -> int:
    """The Lead's TUI (``--server``): the Lead's model acts in the server's environment, which AEW sets to the TUI's,
    without the password the real server removes from it (``--stdio``, measured on 2.2.6)."""
    (scripts / TUI_ARGV).write_text(json.dumps(argv), encoding="utf-8")
    if refused := tui_refusal(argv):
        print(f"ERROR\n  {refused}", file=sys.stderr)
        return 1
    popped = [os.environ.pop(name, None) for name in ("OPENCODE_PASSWORD", "OPENCODE_SERVER_PASSWORD")]
    password = next((p for p in popped if p), "")
    spec = json.loads((scripts / TUI_SCRIPT).read_text(encoding="utf-8"))
    if isinstance(spec, dict) and spec.get("driver") == "vertical":  # the vertical UAT's scripted Lead (a policy)
        from vertical import lead

        # The TUI keeps the password to reach its server, where the broker posts wakes; its model's shell never
        # gets it (vertical-uat.md §2: the wake channel).
        url = argv[argv.index("--server") + 1] if "--server" in argv[:-1] else None
        return lead.main(scripts / TUI_SCRIPT, server=(url, password) if url else None)
    import fake_agent

    sys.argv = ["fake_agent", "--script", str(scripts / TUI_SCRIPT), "--transcript", str(scripts / TUI_TRANSCRIPT)]
    return fake_agent.main()


def provider_base(model: dict[str, Any]) -> str | None:
    """The ``baseURL`` AEW projected for the session's model (``projection.relayed``: the provider relay's loopback
    port, in a network of the run's own), or None where it projected none."""
    config = json.loads(os.environ.get("OPENCODE_CONFIG_CONTENT") or "{}")
    provider = (config.get("providers") or {}).get(model.get("providerID")) or {}
    settings = ((provider.get("models") or {}).get(model.get("id")) or {}).get("settings") or provider.get("settings")
    return (settings or {}).get("baseURL")


def call_provider(base: str, key: str, rejected: list[str]) -> int:
    """One model call through the relay, as 2.0.18's OpenAI provider makes it (``POST <baseURL>/responses``, its key
    as a bearer token): the status the provider answered. ``X-Fake-Rejected`` tells :class:`ProviderUpstream` which
    keys to refuse."""
    import urllib.error
    import urllib.request

    req = urllib.request.Request(base.rstrip("/") + "/responses", data=b"{}", method="POST", headers={  # noqa: S310
        "Authorization": f"Bearer {key}", "Content-Type": "application/json", "X-Fake-Rejected": ",".join(rejected)})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=30) as resp:
            return resp.status
    except urllib.error.HTTPError as exc:
        return exc.code


class ProviderUpstream:
    """A model provider for the run's relay to reach (F28, STG-05 CS-3b): a host listener that answers 401 when the
    bearer token the relay sent hashes to one the request's ``X-Fake-Rejected`` lists, else 200. It keeps the hash of
    each token it was given (``seen``), never a token."""

    def __init__(self) -> None:
        import hashlib

        seen: list[str] = []
        self.seen = seen

        self.model_requests: list[tuple[str, str]] = []
        self.models_status: dict[str, int] = {}
        requests, responses = self.model_requests, self.models_status

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802 (http.server's name)
                token = (self.headers.get("Authorization") or "").removeprefix("Bearer ")
                digest = hashlib.sha256(token.encode()).hexdigest()
                requests.append((self.path, digest))
                status = responses.get(digest, 200)
                if not status:  # closes without any response
                    return
                body = b'{"data":[]}' if status == 200 else b'private-provider-error'
                self.send_response(status)
                self.send_header("X-Private-Probe-Header", "upstream-private-value")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self) -> None:  # noqa: N802 (http.server's name)
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                token = (self.headers.get("Authorization") or "").removeprefix("Bearer ")
                digest = hashlib.sha256(token.encode()).hexdigest()
                seen.append(digest)
                status = 401 if digest in (self.headers.get("X-Fake-Rejected") or "").split(",") else 200
                body = b'{"error": {"message": "rejected"}}' if status == 401 else b"{}"
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_args: Any) -> None:
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}/v1"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def main(argv: list[str], scripts: Path) -> int:
    if argv[:1] == ["--version"]:
        print(f"opencode v{PINNED}")
        return 0
    if argv[:1] == ["--server"]:
        return tui(argv, scripts)
    if argv == ["session", "list"]:
        import sqlite3
        from contextlib import closing

        db = Path(os.environ["XDG_DATA_HOME"]) / "opencode" / "opencode.db"
        db.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(db)) as con, con:
            con.execute(CREDENTIAL_TABLE)
        return 0
    if argv[:1] != ["serve"] or "--stdio" not in argv:
        print(f"fake opencode: unsupported arguments {argv}", file=sys.stderr)
        return 2
    app = FakeOpenCode(scripts)
    # the port it is given, as the real server listens: a fixed one in a network of the run's own (F28, CS-3b)
    port = int(argv[argv.index("--port") + 1]) if "--port" in argv else 0
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler_for(app))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    sys.stdout.write(json.dumps({"url": f"http://127.0.0.1:{server.server_address[1]}"}) + "\n")
    if not app.run.startswith("R-"):  # the Lead's server only: a test ends it by this file (a server lost mid-session)
        def dies() -> None:
            while not (scripts / KILL_LEAD_SERVER).exists():
                time.sleep(0.1)
            os._exit(9)

        threading.Thread(target=dies, daemon=True).start()
    sys.stdout.flush()
    sys.stdin.buffer.read()  # the lease: stdin EOF ends the server
    os._exit(0)


# A helper the product starts, with an environment the product curates: its diagnostics (childdiag: periodic stacks,
# uncaught exceptions, its output teed) are installed from ``<scripts>/childdiag-dir.txt`` when the test wrote one
# (G3 H1), and nothing changes when it did not.
KILL_LEAD_SERVER = "kill-lead-server"
LAUNCHER = """import sys
sys.path.insert(0, {helpers!r})
import childdiag
childdiag.install_beside(__import__("pathlib").Path({scripts!r}))
import fake_opencode
sys.exit(fake_opencode.main(sys.argv[1:], __import__("pathlib").Path({scripts!r})))
"""


def write_launcher(directory: Path, scripts: Path) -> Path:
    """A per-lab ``opencode`` entry point (the adapter runs a ``.py`` binary with the current Python)."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "fake-opencode.py"
    path.write_text(LAUNCHER.format(helpers=str(HERE), scripts=str(scripts)), encoding="utf-8")
    return path
