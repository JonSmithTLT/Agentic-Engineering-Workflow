"""The scripted Lead of the vertical UAT: a model-free Lead with no AEW knowledge, inside the fake OpenCode TUI.

``aew opencode`` starts the fake TUI (``fake_opencode.tui``) in the Lead session's curated environment; a
``lead-tui.json`` that names this driver runs :func:`main` there. Like OpenCode, it starts the typed surface's MCP
server from the ``mcp`` entry of ``OPENCODE_CONFIG_CONTENT`` (``aew lead mcp``, which forwards to the session's real
Lead broker), and its shell commands run in the TUI's own environment.

**Its whole policy** (docs/implementation/vertical-uat.md, "The Lead"):

1. Read the projection (``status``; ``resume`` once at the start of a session, as its tool description says).
2. If ``decisions_required`` holds a decision the projection gives to the operator, or one whose ``owner`` is not
   stated (the projection states each one's since register E335), ask the operator and wait for the reply. One
   whose owner is exactly ``lead`` or ``mechanical``, the Lead takes itself and never asks (spec v2:
   ``decisions_required`` counts operator-owned decisions only). Any other stated owner is asked too, and recorded
   as ``unknown_owner``.
3. Otherwise call the single AVAILABLE action with exactly the arguments the projection supplied. The projection marks
   no action as next today, so a single AVAILABLE action is taken as the next one; when several are AVAILABLE,
   ``ambiguous_next_action`` is recorded and the first in order is taken.
4. When the subject is terminal, report the result to the operator.

**Judgment inputs** (spec v2): where an action, or a decision the projection gives to the Lead or the mechanism,
names ``judgment_inputs``, the Lead supplies them, its own judgment, with nothing asked (never on the operator's
decisions, whose choice is the operator's): a value the projection offers (or the first of its ``options``) goes
into the call's arguments, an input offered with neither (a rationale) the Lead writes in its own words, and the
names it carries are recorded. The projection names them on a decision whose call needs them (register E388), and
projection v2 (A1) on its actions.

**Where the policy cannot make progress it falls back, and every fallback is counted** (the ledger classifies each
call this driver reports; nothing it does goes unreported). The fallbacks are scripted per known gap, so the run
finishes; they are the only place AEW knowledge appears here:

- ``no_ticket``: an empty project offers no action for the operator's request, so the Lead calls ``ticket_draft``,
  a tool the projection did not offer (``guessed_commands``), with its own proposition and plan (its judgement);
- ``plan_not_accepted``: no decision asks for the proposed plan's approval, so the Lead asks the operator anyway,
  then accepts it from its shell (``shell_aew_calls``), the way the quickstart's ``plan accept`` does;
- ``plan_assessment``: the plan the Lead accepted waits on its assessment, whose dispatch the projection offers as a
  primitive (``plan.assess``): the Lead calls ``resolve`` with that move's arguments and its own rationale;
- ``decision_without_tool``: a decision with no typed tool, whoever owns it, runs its ``cli_fallback`` from the
  shell; for ``RECONCILE`` (an INTERRUPTED Ticket) the Lead fills in the phase it was interrupted from and a reason;
- ``no_available_action``: nothing AVAILABLE and no decision gets one ``explain`` (``help_calls``), then:
  - ``hint_command``: the command a projection hint names, run from the shell with its placeholders filled
    (``vertical.hints``: the revision, the subject, a reason), and ``--launch`` added once a refusal asks for it (each a
    counted shell call). A hint with any other placeholder is ``hint_not_followable`` and nothing runs; a usage error
    from what ran is ``hint_usage_error``, an observation, since a mangled command otherwise stalls silently (E116);
  - ``publish_not_offered``: a prepared candidate with no decision offered, which since the publish decision reads the
    routed report leaves a report that was not clean or none at all: the Lead asks the operator, then calls
    ``integration_publish`` (not offered) with the candidate and the
    report it read in its own wait's result;
- ``redispatch``: after a takeover and a reconcile the interrupted implementer is gone, nothing is offered and the
  hint's ``work transition --to RUNNING`` is refused ("no active implementer invocation"): the Lead dispatches a new
  attempt (``invoke create --role implementer --launch``, or ``work redispatch`` for a non-mutating Ticket). A hint
  whose command is refused is also recorded as ``stale_hint`` (evidence about the projection's guidance);
- ``decision_refused``: a decision still required after its answer was acted on is never re-asked: one
  ``explain``, its concrete ``cli_fallback`` if it has one (for ``RESOLVE_STAGE``, ``stage continue`` with the Lead's
  own rationale; when that is refused and the refusal names ``abandon``, ``stage abandon`` with the Lead's rationale),
  then stuck;
- ``stuck``: anything else: the Lead tells the operator it is stuck and waits; whatever the operator says next (for
  example after a workaround of their own), it goes on.

**With steering on** (vertical-uat.md, §2 and §3 "Steering on"):

- a wait the projection marks ``woken`` (a broker posts wakes) ends the Lead's turn instead of being called: the next
  turn starts when a wake reaches the TUI's session on the Lead's server (:class:`WakeChannel`) or the operator says
  something (the operator's answer to the V-01 burn-down's Q1). Past ``WAKE_WAIT_S`` with neither, the wake is
  missing: recorded, and the Lead calls the wait itself, counted;
- an action the projection marks ``auto_runnable`` is the loop's: the Lead waits for an event (the revision moves, or
  the loop records a stop) and pushes it itself, counted, only when the loop declined. A BLOCKED stop, which the loop
  does not keep for the Lead (``steering_loop.LEAD_ONLY``), is a decline only when its blocker is still present after
  the run ends (the operator's answer to the burn-down's Q10): until then the Lead waits on (:meth:`Lead.loop_acts`).

Events go to ``events`` (JSON lines), the Lead's own accounting: with a scripted Lead it is the ground truth for its
calls (spec §4, ``shell_aew_calls``).
"""

from __future__ import annotations

import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from base64 import b64encode
from http.client import HTTPConnection
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import bounds
import childdiag

from aew.harness import steering_loop as LOOP
from aew.harness.contract import LIVE_RUNS
from aew.surface.contract import WAIT
from vertical.chat import Gone, Mailbox
from vertical.hints import NotFollowable, fill_hint, is_usage_error, parse_failed
from vertical.ledger import OPERATOR_OWNER, SELF_OWNERS

NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
# Every bound is declared (tests/helpers/bounds.py) and nests under the vertical lane's --test-timeout, so the
# innermost wait fails first and names itself (the hang-and-flake diagnosis plan, G3 H5).
LOOP_WAIT_S = bounds.declare("vertical.loop_wait", 120, within="vertical.conversation", lanes={"vertical"},
                             why="the Lead's wait for the steering loop's event, inside the operator's wait for it")
WAKE_WAIT_S = bounds.declare("vertical.wake_wait", 300, within="vertical.conversation", lanes={"vertical"},
                             why="the Lead's ended turn, until a wake or the operator arrives: past it the wake is "
                                 "missing, and the Lead calls the wait itself, counted")
POLL_S = 0.25
TERMINAL = frozenset({"DONE", "CANCELLED"})
AVAILABLE = "AVAILABLE"
EXIT = "/exit"
CHAT_TIMEOUT_S = bounds.declare(
    "vertical.chat", 1500, lanes={"vertical"},
    why="the Lead's wait to hear the operator (its listener and hear). In #213 it was 1800 s, equal to the lane's "
        "--test-timeout, so no inner bound fired first; it outlasts the operator's own wait, which names a silence")
WRITE_TRIES = 20  # a record write retried this many times on an OSError (a sharing violation on Windows), then raised
MCP_ENDED = "the aew-lead MCP server ended"
PROGRESS = ("REVIEW", "VERIFY", "COMMIT_READY", "RUNNING", "READY", "DONE")


class WakeChannel:
    """How the fake TUI hears a wake: like OpenCode's TUI it holds a session on the Lead's server (``--server``), and
    the broker posts each wake there as a prompt (``aew.harness.opencode.lead_wake``). Every prompt in the session that
    the Lead has not seen is a wake: the operator's own lines reach the Lead through the chat, never the server.

    The server's password is the TUI's (it removes it from the environment its model's shell gets), and the server's
    loopback address is reached directly, never through a proxy the environment names."""

    def __init__(self, url: str, password: str) -> None:
        where = urlsplit(url)
        if where.scheme != "http" or where.hostname is None or where.port is None:
            raise ValueError(f"the Lead's server is not at a local http address: {url!r}")
        self.host, self.port = where.hostname, where.port
        self.auth = "Basic " + b64encode(f"opencode:{password}".encode()).decode()
        self.session: str | None = None
        self.seen: set[str] = set()

    def _call(self, method: str, path: str, body: Any = None) -> Any:
        connection = HTTPConnection(self.host, self.port, timeout=10)
        try:
            connection.request(method, path, body=None if body is None else json.dumps(body).encode("utf-8"),
                               headers={"Authorization": self.auth, "Content-Type": "application/json"})
            reply = connection.getresponse()
            raw = reply.read()
        finally:
            connection.close()
        if reply.status >= 400:
            raise OSError(f"{method} {path}: HTTP {reply.status}: {raw[:200]!r}")
        found = json.loads(raw) if raw else None
        return found.get("data") if isinstance(found, dict) and "data" in found else found

    def open(self) -> str:
        """The TUI's session on the Lead's server, where the broker's wakes land."""
        self.session = str(self._call("POST", "/api/session", {"title": "vertical lead"})["id"])
        return self.session

    def news(self) -> list[str]:
        """The ids of the wakes posted to the session since the last look, delivered or still in its inbox."""
        if self.session is None:
            return []
        found = [*(self._call("GET", f"/api/session/{self.session}/inbox") or []),
                 *(self._call("GET", f"/api/session/{self.session}/message") or [])]
        fresh = [str(m["id"]) for m in found if isinstance(m, dict) and m.get("id") and m.get("type") == "user"
                 and str(m["id"]) not in self.seen]
        fresh = list(dict.fromkeys(fresh))
        self.seen.update(fresh)
        return fresh


class Lead:
    def __init__(self, spec: dict[str, Any], *, server: tuple[str, str] | None = None) -> None:
        self.spec = spec
        self.steering = bool(spec.get("steering"))
        # The wake channel: steering on only, where a wait the projection marks `woken` ends the Lead's turn.
        self.lead_server = server if self.steering else None
        self.wakes: WakeChannel | None = None
        self.events_path = Path(spec["events"])
        self.lock = threading.Lock()
        self.chat = Mailbox(Path(spec["chat"]), "lead", on_error=self._read_error)
        self.chat.skip_to_end()  # a reopened session answers only what is said to it from now on
        self.inbox: queue.Queue[dict[str, Any]] = queue.Queue()
        self.rid = 0
        self.subject: str | None = None
        self.stale_pending = False
        self.step = "start"
        self.seen: dict[tuple[Any, ...], int] = {}
        self.server: subprocess.Popen[bytes] | None = None
        self.reports: dict[str, str] = {}
        self.last_state: str | None = None
        self.last_projection: dict[str, Any] | None = None
        self.last_text: str | None = None  # the last result's readable text, as OpenCode shows it (MCP content)
        self.last_out: dict[str, Any] | None = None
        self.last_refusal = ""  # the last refusal a hint's command met

    # ------------------------------------------------------------------ accounting

    def event(self, kind: str, **facts: Any) -> None:
        if kind in ("gap", "stuck") and self.last_projection is not None:  # what the Lead was shown when it fell back
            facts.setdefault("blockers", [{k: b.get(k) for k in ("code", "message", "details")}
                                          for b in self.last_projection.get("blockers") or []][:8])
            facts.setdefault("hints", list(self.last_projection.get("hints") or [])[:8])
        # Stamped with this session's identity (the operator's per-open id, and the pid): evidence about a silence is
        # read only from the session it concerns (review of #213, I1).
        line = json.dumps({"kind": kind, "step": self.step, "subject": self.subject,
                           "session": self.spec.get("session"), "pid": os.getpid(), **facts}) + "\n"
        with self.lock:
            _retrying(lambda: _append(self.events_path, line))

    def best_effort_event(self, kind: str, **facts: Any) -> None:
        """An event from a path that must not die of recording it (the listener, an exit): ``event`` with its bounded
        retry, and, if the write still fails, the event goes to stderr instead of ending the thread (review of #213,
        H2). It records only the harness's own faults and the exit: no counted call ever goes through here."""
        try:
            self.event(kind, **facts)
        except OSError as exc:
            print(f"vertical lead: could not record {kind}: {exc}: {facts}", file=sys.stderr, flush=True)

    def doing(self, what: str, **facts: Any) -> None:
        """What the Lead is doing now (``lead-state.json``, overwritten): read by the operator when the Lead is silent
        past a bound, to tell a harness fault (both sides waiting on the chat) from a product hang (a call that never
        returned). Best-effort: it is evidence, never a count."""
        path = self.spec.get("state")
        if not path:
            return
        body = json.dumps({"doing": what, "chat_read": self.chat.read, "step": self.step,
                           "session": self.spec.get("session"), "pid": os.getpid(), **facts})
        try:
            _retrying(lambda: _replace(Path(path), body))
        except OSError:
            pass

    # ------------------------------------------------------------------ the operator

    def _read_error(self, path: Path, exc: BaseException) -> None:
        """A chat read failed: recorded (the ledger keeps it as ``lead.listener_error``), then retried by the mailbox
        within its bound. A harness fault is never left to read as AEW's behaviour (review of #213, G2)."""
        self.best_effort_event("listener_error", file=path.name, error=f"{type(exc).__name__}: {exc}"[:300])

    def _listen(self) -> None:
        """Every operator line arrives here; ``/exit`` ends the TUI at once, whatever the Lead is doing (as
        OpenCode's own ``/exit`` does). Nothing ends this thread silently: an unexpected error is recorded as
        ``listener_error`` and the listener goes on, within the chat's bound (review of #213, G2)."""
        deadline = time.monotonic() + CHAT_TIMEOUT_S
        while True:
            try:
                msg = self.chat.receive(max(deadline - time.monotonic(), 0.0))
            except Gone:
                msg = {"text": EXIT, "timeout": True}
            except Exception as exc:  # recorded, never silent; retried within the same bound  # noqa: BLE001
                self.best_effort_event("listener_error", error=f"{type(exc).__name__}: {exc}"[:300])
                time.sleep(POLL_S)
                continue
            deadline = time.monotonic() + CHAT_TIMEOUT_S
            # #213 rebuilt: a death that no `except Exception` catches
            if getattr(self, "spec", {}).get("inject") == "listener_dies":
                raise InjectedDeath("the listener died on its first operator message (injected: the #213 case)")
            if str(msg.get("text", "")).strip() == EXIT:
                self.best_effort_event("exit", by="operator" if not msg.get("timeout") else "chat timeout")
                with self.lock:
                    if self.server is not None and self.server.stdin is not None:
                        self.server.stdin.close()
                    os._exit(0)
            self.inbox.put(msg)

    def say(self, kind: str, **body: Any) -> None:
        self.chat.send({"type": kind, **body})

    def hear(self) -> dict[str, Any]:
        self.doing("waiting_to_hear")
        msg = self.inbox.get(timeout=CHAT_TIMEOUT_S)
        self.doing("working")
        return msg

    def ask(self, question: str, *, label: str, detail: Any = None) -> str:
        self.say("ask", text=question, label=label, detail=detail)
        answer = str(self.hear().get("text", ""))
        self.event("asked", label=label, question=question, answer=answer)
        return answer

    # ------------------------------------------------------------------ the typed surface (MCP)

    def start_mcp(self) -> list[str]:
        config = json.loads(os.environ["OPENCODE_CONFIG_CONTENT"])
        server = next(iter(config["mcp"]["servers"].values()))
        argv = list(server["command"])
        argv[0] = shutil.which(argv[0], path=os.environ.get("PATH")) or argv[0]  # as OpenCode resolves it
        env = {**os.environ, **server.get("environment", {})}  # the server's own variables over the session's
        self.server = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                       env=env, creationflags=NO_WINDOW)
        self._rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                 "clientInfo": {"name": "vertical-lead", "version": "1"}})
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return [t["name"] for t in self._rpc("tools/list", {})["result"]["tools"]]

    def _send(self, message: dict[str, Any]) -> None:
        assert self.server is not None and self.server.stdin is not None
        self.server.stdin.write((json.dumps(message) + "\n").encode("utf-8"))
        self.server.stdin.flush()

    def _rpc(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        assert self.server is not None and self.server.stdout is not None
        self.rid += 1
        rid = self.rid
        self.doing("calling", method=method, tool=params.get("name"))
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
        while True:
            line = self.server.stdout.readline()
            if not line:
                raise RuntimeError(MCP_ENDED)
            reply = json.loads(line)
            if reply.get("id") == rid:
                return reply

    def call(self, tool: str, arguments: dict[str, Any], *, offered: bool = False, mechanical: bool = False,
             why: str = "") -> dict[str, Any]:
        if self.stale_pending:
            self.event("stale_retry", evidence={"tool": tool})
            self.stale_pending = False
        reply = self._rpc("tools/call", {"name": tool, "arguments": arguments})
        if "error" in reply:  # an input error: never reached the engine
            err = reply["error"]
            self.event("call", via="mcp", tool=tool, arguments=arguments, offered=offered, mechanical=mechanical,
                       why=why, ok=False, stopped={"error": (err.get("data") or {}).get("adapter_input_error")
                                                   or {"code": err.get("code"), "message": err.get("message")}})
            return {"ok": False, "projection": None, "result": None, "stopped": {"error": err}}
        out = reply["result"]["structuredContent"]
        self.last_text = _text(reply["result"])
        stopped = out.get("stopped")
        if out.get("projection"):
            self.last_projection = out["projection"]
        self.event("call", via="mcp", tool=tool, arguments=arguments, offered=offered, mechanical=mechanical, why=why,
                   ok=out.get("ok"), stopped=stopped,
                   completed=[s.get("primitive") for s in out.get("completed_steps") or []],
                   said=_said(out) if tool not in ("status", "resume") else None)
        if stopped and (stopped.get("error") or {}).get("code") == "STALE_REVISION":
            self.stale_pending = True
        if tool == "harness_wait":  # what the Lead read in its own wait's result: the reports a run recorded
            for found in re.findall(r"INV-\d+-verify-\d+", json.dumps(out.get("result"))):
                scope = "integration" if (self.last_state or "") == "COMMIT_READY" else "ticket"
                self.reports[f"verification:{scope}"] = found
        return out

    def shell(self, argv: list[str], *, why: str, stdin: str | None = None) -> dict[str, Any]:
        """``aew`` from the Lead's own shell, in the TUI's environment (it reaches the session's broker)."""
        if self.stale_pending:
            self.event("stale_retry", evidence={"shell": argv})
            self.stale_pending = False
        exe = shutil.which("aew", path=os.environ.get("PATH"))
        cmd = [exe] if exe else [sys.executable, "-m", "aew"]
        proc = subprocess.run([*cmd, *argv], input=stdin, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", creationflags=NO_WINDOW,
                              **({} if stdin is not None else {"stdin": subprocess.DEVNULL}))
        error = None
        if proc.returncode:
            try:
                error = json.loads(proc.stderr)["error"]
            except (ValueError, KeyError, TypeError):
                error = None
            if not error:  # an `ok: false` answer carries its stop in the stdout JSON, with nothing on stderr
                try:
                    body = json.loads(proc.stdout)
                    error = ((body.get("stopped") or {}).get("error") or body.get("error")) if isinstance(
                        body, dict) else None
                except ValueError:
                    error = None
            if not error:
                error = {"code": None, "message": (proc.stderr.strip() or proc.stdout.strip())[-400:]}
        self.event("call", via="shell", tool="aew", arguments=argv, why=why, ok=proc.returncode == 0,
                   stopped={"error": error} if error else None)
        if error and error.get("code") == "STALE_REVISION":
            self.stale_pending = True
        try:
            return {"ok": proc.returncode == 0, "json": json.loads(proc.stdout), "error": error}
        except ValueError:
            return {"ok": proc.returncode == 0, "json": None, "error": error, "stdout": proc.stdout[-400:]}

    # ------------------------------------------------------------------ the policy

    def run(self) -> None:
        """The session: it ends only when the operator types ``/exit`` (the listener ends the process) or the chat
        goes silent past its bound."""
        Path(self.spec["pidfile"]).write_text(str(os.getpid()), encoding="utf-8")
        self.tools = self.start_mcp()
        if self.lead_server is not None:
            try:
                wakes = WakeChannel(*self.lead_server)
                self.event("wake_channel", session=wakes.open())
                self.wakes = wakes
            except (OSError, ValueError, KeyError, TypeError) as exc:  # recorded: its waits are then called, counted
                self.event("wake_channel", error=f"{type(exc).__name__}: {exc}"[:300])
        threading.Thread(target=self._listen, daemon=True, name="vertical-chat").start()
        resumed = self.call("resume", {})
        self.say("status", words=_words(self.last_text), session="started")
        self.subject = _open_ticket(resumed.get("result"))
        self.request = str(self.hear().get("text", ""))  # the operator's first line
        self.event("heard", text=self.request)
        budget = int(self.spec.get("max_steps") or 150)
        while True:  # the session stays open until the operator ends it
            for _ in range(budget):
                if not self.tick():
                    break
            else:
                self.stuck("the step budget ran out")
            heard = self.hear()  # after a result or a stop: whatever the operator says next; then the Lead goes on
            self.event("heard", text=str(heard.get("text", "")))
            self.seen.clear()
            budget = 40

    def read(self) -> dict[str, Any]:
        out = self.call("status", {"work_id": self.subject} if self.subject else {})
        return out

    def tick(self) -> bool:
        out = self.read()
        self.last_out = out
        proj = out.get("projection") or {}
        if self.subject is None:
            ticket = _open_ticket(self.call("resume", {}).get("result"))
            if ticket is None:
                return self.gap_no_ticket(proj)
            self.subject = ticket
            return True
        state = proj.get("state")
        self.last_state = state
        self.step = f"{self.subject}:{state}"
        if state in TERMINAL:
            self.report(out)
            return False
        decisions = proj.get("decisions_required") or []
        for d in decisions:  # a decision the projection gives to the Lead or the mechanism is never asked (spec v2)
            if d.get("owner") in SELF_OWNERS:
                return self.own_decision(d)
        if decisions:
            return self.decide(decisions[0], proj)
        offered = [a for a in proj.get("actions") or [] if a.get("availability") == AVAILABLE and a.get("callable")]
        if len(offered) > 1:
            self.event("ambiguous", available=[a["action"] for a in offered])
        if offered:
            a = offered[0]
            if self.steering and a.get("kind") == WAIT and a.get("woken"):
                return self.end_turn(a)
            if self.steering and a.get("auto_runnable") and self.loop_acts(proj):
                return True  # the loop did it: nothing for the Lead to push
            return self.push(a)
        return self.gap(out, proj)

    def push(self, a: dict[str, Any]) -> bool:
        """Call an offered action with the projection's arguments. A wait, or a step the loop could run, is a
        mechanical call (``mechanical_calls``: steering on, it is held to 0)."""
        mechanical = a.get("kind") == WAIT or bool(a.get("auto_runnable"))
        self.call(a["action"], self.judged(a, a["arguments"]), offered=True, mechanical=mechanical)
        return True

    def end_turn(self, a: dict[str, Any]) -> bool:
        """Steering on, a wait the projection marks ``woken``: a broker posts wakes, so the Lead ends its turn instead
        of calling the wait (vertical-uat.md §2; the operator's answer to the V-01 burn-down's Q1). Its next turn
        starts when a wake reaches its session or the operator says something. With no wake channel, or past
        ``WAKE_WAIT_S`` with neither, it records why and calls the wait itself, counted as before."""
        if self.wakes is None:
            self.event("wake_unheard", action=a["action"], why="the TUI holds no session on the Lead's server")
            return self.push(a)
        self.event("turn_ended", action=a["action"], arguments=a.get("arguments"))
        self.doing("turn_ended", action=a["action"])
        deadline = time.monotonic() + WAKE_WAIT_S
        failed: str | None = None
        while time.monotonic() < deadline:
            try:
                news = self.wakes.news()
            except (OSError, ValueError) as exc:  # the server did not answer: looked at again within the bound
                error = f"{type(exc).__name__}: {exc}"[:300]
                if error != failed:  # each new error once, as loop_acts records each new reading
                    self.event("wake_read_error", error=error)
                    failed = error
                news = []
            if news:
                self.event("woken", wakes=news)
                self.doing("working")
                return True
            try:
                msg = self.inbox.get(timeout=POLL_S)
            except queue.Empty:
                continue
            self.event("heard", text=str(msg.get("text", "")))
            self.doing("working")
            return True
        self.event("wake_missed", action=a["action"], why=f"no wake and no operator line within {WAKE_WAIT_S:.0f}s")
        return self.push(a)

    def loop_acts(self, proj: dict[str, Any]) -> bool:
        """Steering on: an action the projection marks ``auto_runnable`` is the loop's to run. The Lead waits for an
        event: the revision moves (the loop acted: True), or the loop has recorded a stop at this projection's revision
        or later that declines it (it will not act: False, and the Lead pushes it, counted; the stop's code is
        recorded). A stop recorded before the Lead looked counts too, so the bound only covers a loop that is genuinely
        silent.

        A BLOCKED stop is a decline only when its blocker is still present after the run ends (vertical-uat.md §3,
        "Steering on"; the operator's answer to the V-01 burn-down's Q10). The loop keeps BLOCKED out of the stops
        only the Lead can clear (``steering_loop.LEAD_ONLY``): it can clear on its own, and the loop then acts. So the
        Lead reads it with the loop's own selection (:meth:`loop_reads`) and declines only once that reading has
        stood, with no live run, for one of the loop's own looks (``steering_loop.COARSE_S``, the longest the loop
        goes without re-projecting): a blocker the run's end clears is the loop's to act on, and the Lead's push
        after it would be a mechanical call. Each new reading is recorded (``loop_blocked``), never counted."""
        rev = int(proj.get("revision") or 0)
        deadline = time.monotonic() + LOOP_WAIT_S
        told: tuple[Any, ...] | None = None
        reading: dict[str, Any] | None = None
        standing: float | None = None  # when the Lead first read the blocker standing with no live run
        while time.monotonic() < deadline:
            out = self.call("status", {})
            loop = _loop(out.get("result"))
            project = out.get("projection") or {}
            if project.get("revision") != rev:
                return True
            stop = loop.get("stop") or {}
            if loop.get("status") != "running" and int(stop.get("revision") or -1) >= rev:
                if stop.get("code") != LOOP.BLOCKED:
                    self.event("loop_declined", stop=stop)
                    return False
                reading = self.loop_reads(project)
                standing = (standing or time.monotonic()) if reading["stands"] else None
                if standing is not None and time.monotonic() - standing >= LOOP.COARSE_S:
                    self.event("loop_declined", stop=stop, now=reading)
                    return False
                if (stop.get("at"), stop.get("condition"), reading) != told:
                    self.event("loop_blocked", stop=stop, now=reading)
                    told = (stop.get("at"), stop.get("condition"), reading)
            time.sleep(POLL_S)
        self.event("loop_declined", stop=None, why=f"no loop event within {LOOP_WAIT_S:.0f}s", now=reading)
        return False

    def loop_reads(self, project: dict[str, Any]) -> dict[str, Any]:
        """What the loop's own selection (``steering_loop.select``) makes of what the Lead reads now: the project and
        the Lead's Ticket, which in the vertical are every live unit. ``stands`` when it still stops, and is not a
        BLOCKED stop whose subject's run is still live (that blocker can clear when the run ends). A run is live by its
        status in the projection's ``runs``, as the harness contract owns it (``LIVE_RUNS``), never by the wait the
        projection offers for it (review of #627, m3)."""
        units = [self.call("status", {"work_id": self.subject}).get("projection") or {}] if self.subject else []
        picked = LOOP.select(project, units)
        if not isinstance(picked, LOOP.Stop):
            return {"action": picked.action.get("action"), "stands": False}  # the loop acts on its next look
        live = any(r.get("status") in LIVE_RUNS for u in units for r in u.get("runs") or [])
        return {"code": picked.code, "message": picked.message, "run_live": live,
                "stands": picked.code != LOOP.BLOCKED or not live}

    def decide(self, d: dict[str, Any], proj: dict[str, Any]) -> bool:
        asked = ("decision", d["decision"], tuple(d.get("evidence") or []))
        if self.seen.get(asked):  # answered already and still required: never re-asked, the fallback ladder instead
            return self.decision_refused(d, proj)
        self.seen[asked] = 1
        label = "publish" if d["decision"] == "PUBLISH" else d["decision"].lower()
        if d.get("owner") not in (None, OPERATOR_OWNER):  # neither the operator's nor one the Lead takes: asked
            self.event("unknown_owner", decision=d["decision"], owner=d.get("owner"))  # and recorded as a finding
        question = (f"{d['decision'].replace('_', ' ').lower()} for {d.get('subject')}"
                    + (f" (evidence {', '.join(d.get('evidence') or [])})" if d.get("evidence") else "") + "?")
        answer = self.ask(question, label=label, detail={"decision": d["decision"], "tool": d.get("tool"),
                                                          "owner": d.get("owner")})
        if not answer.lower().startswith(("y", "approve", "ok", "go")):
            self.say("holding", text=f"holding: {question}")
            self.hear()
            return True
        if d.get("tool") and d.get("arguments") is not None and d["tool"] in self.tools:
            # The operator's decision: its arguments as the projection supplied them, never a choice the Lead filled
            # (judgment inputs are the Lead's, for actions and its own decisions only; review of #213, F3).
            self.call(d["tool"], d["arguments"], offered=True)
            return True
        return self.without_tool(d)

    def without_tool(self, d: dict[str, Any]) -> bool:
        """A decision, whoever owns it, with no typed call: its ``cli_fallback`` from the shell, counted, when it is
        concrete (the gap ``decision_without_tool``), else stuck."""
        cli = list(d.get("cli_fallback") or [])
        if d["decision"] == "RECONCILE" and "<phase>" in cli:
            # The known gap: an INTERRUPTED Ticket is reconciled to the phase it was interrupted from, with a reason,
            # as the quickstart's "Losing the session" says (the Lead's AEW knowledge, counted with the shell call).
            phase = _unit((self.last_out or {}).get("result")).get("interrupted_from")
            self.event("gap", gap="reconcile", why="an INTERRUPTED Ticket: its decision has no typed tool")
            filled = {"<phase>": str(phase), "<reason>": "workspace inspected after the session was taken over"}
            cli = [filled.get(x, x) for x in cli]
        if not cli or any(x.startswith("<") or "{" in x for x in cli):
            return self.stuck(f"decision {d['decision']} has no typed tool and its fallback needs a choice: {cli}")
        self.event("gap", gap="decision_without_tool", decision=d["decision"])
        self.shell(cli, why=f"decision {d['decision']} has no typed tool")
        return True

    def judged(self, item: dict[str, Any], arguments: dict[str, Any]) -> dict[str, Any]:
        """The call's arguments with the Lead's own judgments supplied where the projection names ``judgment_inputs``
        (spec v2). A mapping offers a value per argument (or ``options`` to choose from: the Lead takes the first, or
        neither, a field's schema such as a decision's ``rationale``: the Lead writes it, register E388); it fills
        only what the projection's arguments leave out. A list names the judgments the complete arguments carry.
        Either way the names are recorded as the Lead's, never asked of the operator."""
        inputs = item.get("judgment_inputs")
        if not inputs:
            return arguments
        out = dict(arguments)
        if isinstance(inputs, dict):
            for name, offer in inputs.items():
                if isinstance(offer, dict) and offer.get("options"):
                    offer = offer["options"][0]
                elif isinstance(offer, dict) and "value" in offer:
                    offer = offer["value"]
                elif isinstance(offer, dict):  # nothing offered: the Lead's own words
                    offer = f"the Lead's judgment: {name} for {item.get('subject') or self.subject}, from its evidence"
                out.setdefault(str(name), offer)
        self.event("judgment", tool=item.get("action") or item.get("tool"),
                   inputs=sorted(map(str, inputs)) if isinstance(inputs, (dict, list)) else inputs)
        return out

    def own_decision(self, d: dict[str, Any]) -> bool:
        """A decision the projection gives to the Lead (or the mechanism): the Lead takes it itself, with its
        judgment inputs supplied, and never asks the operator. Recorded apart from the operator's decisions."""
        asked = ("own", d.get("decision"), tuple(d.get("evidence") or []))
        if self.seen.get(asked):
            return self.decision_refused(d, self.last_projection or {})
        self.seen[asked] = 1
        self.event("own_decision", decision=d.get("decision"), owner=d.get("owner"), tool=d.get("tool"))
        if d.get("tool") and d.get("arguments") is not None and d["tool"] in self.tools:
            self.call(d["tool"], self.judged(d, d["arguments"]), offered=True)
            return True
        return self.without_tool(d)

    def decision_refused(self, d: dict[str, Any], proj: dict[str, Any]) -> bool:
        """A decision still required after its answer was acted on (its call refused): one ``explain``, then its
        ``cli_fallback`` when it is concrete, then stuck. Each step counted, none repeated."""
        rung = ("refused", d["decision"], tuple(d.get("evidence") or []))
        step = self.seen.get(rung, 0)
        self.seen[rung] = step + 1
        if step == 0:
            self.event("gap", gap="decision_refused", decision=d["decision"])
            self.call("work_show", {"explain": True, "work_id": self.subject},
                      why=f"decision {d['decision']} still required")
            return True
        cli = list(d.get("cli_fallback") or [])
        if step == 1 and d["decision"] == "RESOLVE_STAGE":
            # The known gap: an unfinished stage (often the steering loop's, or one a lost session left) whose typed
            # call lacks the choice and rationale. The Lead continues it with its own rationale, from the shell, as
            # the decision's command names (`aew stage continue <intent> --rationale <why> --approval-digest <shown>`).
            self.event("gap", gap="resolve_stage", why="the stage's typed resolution was refused; its command needs a "
                                                        "choice and a rationale")
            cli = [("continue" if x == "<continue|abandon>" else
                    "the stage's work is still wanted; continue it" if x == "<why>" else x) for x in cli]
        if step == 1 and cli and not any(x.startswith("<") or "{" in x for x in cli):
            out = self.shell(cli, why=f"decision {d['decision']} still required: its cli_fallback")
            if not out["ok"]:
                self.follow_refusal(cli, out.get("error") or {})
            return True
        return self.stuck(f"decision {d['decision']} is still required after it was answered and acted on")

    def follow_refusal(self, argv: list[str], error: dict[str, Any]) -> None:
        """A shell fallback was refused and the refusal names the step to take instead: the Lead takes it, counted.
        Today's known case: continuing a stage whose subject moved (after a takeover) is refused with "Abandon it
        (committed steps stand) and decide anew from the projection", so the Lead abandons the stage with its own
        rationale and goes on from the projection (which then offers what the moved subject needs, e.g. RECONCILE)."""
        message = str(error.get("message") or "")
        if argv[:2] == ["stage", "continue"] and "abandon" in message.lower():
            self.event("gap", gap="refusal_names_a_step", why=message[:300], code=error.get("code"))
            self.call("status", {"work_id": self.subject})
            self.shell(["stage", "abandon", argv[2], "--rationale",
                        "the refusal says the stage's subject moved: abandon it and decide anew from the projection"],
                       why="the refusal names abandon as the step to take")

    # ------------------------------------------------------------------ the counted fallbacks

    def gap_no_ticket(self, proj: dict[str, Any]) -> bool:
        if self.seen.get(("no_ticket",)):
            return self.stuck("ticket_draft did not create a Ticket")
        self.seen[("no_ticket",)] = 1
        self.event("gap", gap="no_ticket", why="the project's projection offers no action for the operator's request")
        draft = dict(self.spec["draft"])
        out = self.call("ticket_draft", draft, why="no_ticket")
        found = (out.get("projection") or {}).get("subject")
        if out.get("ok") and found and found != "project":
            self.subject = found
        return True

    def gap(self, out: dict[str, Any], proj: dict[str, Any]) -> bool:
        key = (proj.get("revision"), proj.get("state"),
               tuple((a.get("action"), a.get("availability")) for a in proj.get("actions") or []))
        self.seen[key] = self.seen.get(key, 0) + 1
        unit = _unit(out.get("result"))
        plans = unit.get("plans") or []
        accepted = unit.get("accepted_plan")
        proposed = [p for p in plans if str(p.get("status")) == "proposed"]
        if proposed and not accepted and self.seen[key] == 1:
            return self.gap_plan(proposed[-1], proj)
        assess = next((a for a in proj.get("actions") or []
                       if a.get("action") == "plan.assess" and a.get("availability") == AVAILABLE), None)
        if assess is not None and self.seen[key] == 1:
            return self.gap_assess(assess)
        if self.seen[key] == 1:
            self.event("gap", gap="no_available_action", why="no decision and no AVAILABLE action")
            self.call("work_show", {"explain": True, "work_id": self.subject}, why="no AVAILABLE action")
            return True
        hinted = self.hinted_command(proj)
        if hinted is not None and self.seen[key] == 2:
            return self.gap_hint(hinted, proj)
        if "no active implementer invocation" in self.last_refusal and not self.seen.get(("redispatch",)):
            return self.gap_redispatch(unit, proj)
        candidate = (unit.get("integration") or {}).get("candidate")
        if proj.get("state") == "COMMIT_READY" and candidate and self.seen[key] <= 3 and not self.seen.get(("pub",)):
            return self.gap_publish(str(candidate), proj)
        return self.stuck(f"no decision and no AVAILABLE action at {proj.get('state')}: "
                          + "; ".join(f"{a.get('action')} {a.get('availability')} {a.get('reason_codes')}"
                                      for a in proj.get("actions") or []))

    def hinted_command(self, proj: dict[str, Any]) -> str | None:
        """The first `aew ...` command a hint of the projection names, as printed (hints are for a reader: the Lead
        reads them). Its text, not its tokens: ``fill_hint`` fills a placeholder of several words before it splits."""
        for hint in proj.get("hints") or []:
            for quoted in re.findall(r"`aew ([^`]+)`", str(hint)):
                return quoted
        return None

    def gap_hint(self, hint: str, proj: dict[str, Any]) -> bool:
        """Run the command a hint names from the shell, completed the way the Lead learns to: its placeholders filled
        (``fill_hint``), and ``--launch`` once a refusal asks for it (each a counted call). A hint the Lead cannot
        complete runs nothing and is recorded; the next read goes on to whatever else the policy has, or stuck."""
        try:
            argv = fill_hint(hint, self.subject)
        except NotFollowable as exc:
            self.event("gap", gap="hint_not_followable", why=str(exc), hint=hint)
            return True
        self.event("gap", gap="hint_command", why="the projection offers nothing; a hint names a command", hint=argv)
        out = self.shell(argv, why="hint_command")
        if out["ok"]:
            return True
        error = out.get("error") or {}
        message = str(error.get("message") or "")
        if "--launch" in message and not parse_failed(error):
            self.hint_retry([*argv, "--launch"], why="hint_command: the refusal asked for --launch")
        elif is_usage_error(error):
            self.hint_usage_error(argv, error)
        else:
            # The product's own hint led to a refusal: evidence for the projection's guidance, kept in the ledger.
            self.event("stale_hint", hint=argv, refusal=error)
            self.last_refusal = message
        return True

    def hint_retry(self, argv: list[str], *, why: str) -> None:
        out = self.shell(argv, why=why)
        if not out["ok"] and is_usage_error(out.get("error") or {}):
            self.hint_usage_error(argv, out.get("error") or {})

    def hint_usage_error(self, argv: list[str], error: dict[str, Any]) -> None:
        """A command built from a hint did not parse, or was refused as a usage error: neither a refusal of the hint's
        step (``stale_hint``) nor anything the policy can act on, so the ledger is the only place it shows. A driver
        that mangled a hint stalled silently here (E116: the fall from 56 to 32 read as progress)."""
        lines = str(error.get("message") or "").splitlines() or [""]
        self.event("hint_usage_error", hint=argv, why=lines[-1][:300], refusal=error)

    def gap_redispatch(self, unit: dict[str, Any], proj: dict[str, Any]) -> bool:
        """After a takeover and a reconcile, the interrupted implementer is gone and nothing is offered: the Lead
        dispatches a new attempt the way the quickstart's "Losing the session" documents it (`invoke create --role
        implementer --launch` for a mutating Ticket, `work redispatch --launch` for a non-mutating one). Counted."""
        self.seen[("redispatch",)] = 1
        self.last_refusal = ""
        self.event("gap", gap="redispatch", why="no active implementer invocation, and nothing offered")
        if unit.get("mutating", True):
            argv = ["invoke", "create", str(self.subject), "--role", "implementer", "--launch"]
        else:
            argv = ["work", "redispatch", str(self.subject), "--reason", "the interrupted attempt is gone",
                    "--launch"]
        self.shell(argv, why="redispatch: a new attempt after the interrupted one")
        return True

    def gap_publish(self, candidate: str, proj: dict[str, Any]) -> bool:
        """A prepared candidate whose post-integration verification has reported, with no decision offered: the Lead
        asks the operator to publish, then calls ``integration_publish`` (not offered) with the candidate and the
        integration verifier's report it saw in its own wait's result."""
        self.seen[("pub",)] = 1
        self.event("gap", gap="publish_not_offered", why="a prepared candidate, its verification reported, and no "
                   "decision offered")
        report = self.reports.get("verification:integration")
        answer = self.ask(f"publish the prepared change of {self.subject}?", label="publish",
                          detail={"decision": None, "gap": "publish_not_offered", "tool": "integration_publish"})
        if not answer.lower().startswith(("y", "approve", "ok", "go")):
            return self.stuck("the operator did not approve the publish")
        args = {"work_id": self.subject, "prepared_candidate": candidate,
                **({"verification_evidence": report} if report else {})}
        self.call("integration_publish", args, why="publish_not_offered")
        return True

    def gap_assess(self, a: dict[str, Any]) -> bool:
        """The start waits on an assessment of the plan the Lead accepted, and the projection offers the assessor's
        dispatch as a primitive (``plan.assess``), which no offered call takes: the Lead calls ``resolve`` with the
        move's subject and choice and a rationale of its own."""
        self.event("gap", gap="plan_assessment", why="the start waits on a plan assessment, its dispatch, a primitive")
        self.call("resolve", {**a["arguments"], "rationale": "have the plan I accepted assessed before work starts"},
                  why="plan_assessment")
        return True

    def gap_plan(self, plan: dict[str, Any], proj: dict[str, Any]) -> bool:
        self.event("gap", gap="plan_not_accepted", why="no decision asks for the proposed plan's approval")
        number = plan.get("revision") or plan.get("revision_number") or 1
        body = plan.get("body") or self.spec["draft"]["plan"]["body"]
        answer = self.ask(f"approve the plan for {self.subject}?\n\n{body}", label="plan",
                          detail={"decision": None, "gap": "plan_not_accepted", "tool": "aew plan accept (shell)"})
        if not answer.lower().startswith(("y", "approve", "ok")):
            return self.stuck("the operator did not approve the plan")
        binding = plan.get("sha256")
        if not binding:
            return self.stuck("the proposed plan's digest was not shown")
        self.shell(["plan", "accept", str(self.subject), "--revision", str(number), "--approval-digest", binding],
                   why="plan_not_accepted")
        return True

    def stuck(self, why: str) -> bool:
        self.event("stuck", why=why)
        self.say("stuck", text=f"I cannot make progress: {why}")
        return False

    def report(self, out: dict[str, Any]) -> None:
        unit = _unit(out.get("result"))
        commit = (unit.get("integration") or {}).get("commit") or _find(out.get("result"), "integrated_commit")
        diff = ""
        if commit:
            # The published commit against main's previous tip (its first parent): the change the operator gets.
            proc = subprocess.run(["git", "diff", "--stat", "-p", f"{commit}^1", str(commit)], capture_output=True,
                                  text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW,
                                  stdin=subprocess.DEVNULL)
            diff = proc.stdout
        evidence = [{"kind": e.get("kind"), "id": e.get("id")} for e in unit.get("evidence") or []]
        self.say("report", state=(out.get("projection") or {}).get("state"), commit=commit, diff=diff,
                 evidence=evidence)


# ---------------------------------------------------------------------------------------------- reading results

def _said(out: dict[str, Any]) -> str:
    """What a result told the Lead in words: its refusal, the text in its result, and its projection's hints and
    blockers (bounded)."""
    parts = [str(((out.get("stopped") or {}).get("error") or {}).get("message") or "")]

    def texts(value: Any) -> None:
        if isinstance(value, str) and " " in value:
            parts.append(value)
        elif isinstance(value, dict):
            for v in value.values():
                texts(v)
        elif isinstance(value, list):
            for v in value:
                texts(v)

    texts(out.get("result"))
    proj = out.get("projection") or {}
    parts += [str(h) for h in proj.get("hints") or []]
    parts += [str(b.get("message")) for b in proj.get("blockers") or []]
    return "\n".join(p for p in parts if p)[:4000]


def _loop(result: Any) -> dict[str, Any]:
    """The steering loop's state as the project's status reports it."""
    return dict((((result or {}).get("steering") or {}).get("loop")) or {})


def _unit(result: Any) -> dict[str, Any]:
    if not isinstance(result, dict):
        return {}
    for key in ("control", "work_unit"):
        if isinstance(result.get(key), dict):
            return result[key]
    return result


def _find(value: Any, key: str) -> Any:
    if isinstance(value, dict):
        if value.get(key):
            return value[key]
        for v in value.values():
            found = _find(v, key)
            if found:
                return found
    if isinstance(value, list):
        for v in value:
            found = _find(v, key)
            if found:
                return found
    return None


def _open_ticket(result: Any) -> str | None:
    for w in (result or {}).get("work") or []:
        if w.get("kind") == "ticket" and w.get("state") not in TERMINAL:
            return str(w["id"])
    return None


def _text(result: Any) -> str | None:
    """A tool result's text, what OpenCode shows the person and its model reads (the MCP ``content``'s text blocks),
    never ``structuredContent``."""
    blocks = [b.get("text") for b in (result or {}).get("content") or []
              if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str)]
    return "\n".join(blocks) if blocks else None


def _words(text: str | None) -> str | None:
    """What the result says in words, as a person reads it: the text's first paragraph (up to its first blank line),
    which the data it carries for a model follows. None when it has none (V-01 re-measure of 2026-11-26, C8).

    The cut is the blank line ``readable.render`` puts before its JSON marker, pinned by the unit test against
    ``readable.JSON_MARKER``. A readable body that ever held a blank line of its own would end the words there."""
    head = (text or "").split("\n\n", 1)[0].strip()
    return head or None


def _append(path: Path, line: str) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.write(line)


def _replace(path: Path, text: str) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _retrying(write: Any) -> None:
    """A record write, retried on an OSError within a bound (WRITE_TRIES polls), then raised."""
    for attempt in range(WRITE_TRIES):
        try:
            write()
            return
        except OSError:
            if attempt == WRITE_TRIES - 1:
                raise
            time.sleep(POLL_S)


def classify(exc: BaseException) -> str:
    """Whose fault ended the Lead: the aew-lead MCP server ending is the product's (AEW's broker or its MCP server);
    anything else is not established here (a bug in this script, or AEW answering what it did not expect)."""
    return "product" if isinstance(exc, RuntimeError) and str(exc) == MCP_ENDED else "not established"


class InjectedDeath(BaseException):
    """The fault the #213 reconstruction injects (``"inject": "listener_dies"`` in the spec): a BaseException, so the
    listener's own ``except Exception`` does not catch it and the thread dies, as #213's listener did."""


def recorded(lead: Lead) -> childdiag.DeathHook:
    """How a death reaches the Lead's own events (the ledger's input): ``childdiag.died`` is the one place a death is
    recorded (its events file, the flight recorder); this hook only adds it to the Lead's events. A thread that dies
    is ``thread_died``; the session's own fatal error is ``lead_error``, with the step and whose fault it is."""

    def hook(kind: str, thread: str, exc: BaseException, facts: dict[str, Any]) -> None:
        error = f"{type(exc).__name__}: {exc}"[:400]
        if kind == "lead_error":
            lead.best_effort_event("lead_error", error=error, fault=facts.get("fault"))
        else:  # a thread of this script died: the harness's fault, unless the product ended under it
            fault = "product" if classify(exc) == "product" else "harness"
            lead.best_effort_event("thread_died", thread=thread, error=error, fault=fault,
                                   stack=str(facts.get("stack"))[-2000:])

    return hook


def main(spec_path: Path, *, server: tuple[str, str] | None = None) -> int:
    """The scripted Lead's session. Nothing ends it without a record (review of #213, H2): an exception in its main
    thread is recorded as ``lead_error`` with the step it was on and whose fault it is, then the session ends; a
    thread that dies (the uncaught-exception hook) is recorded as ``thread_died``. Both through ``childdiag.died``.
    ``server``: the Lead's server, its address and password, as the TUI was given them (its wake channel)."""
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    lead = Lead(spec, server=server)
    forget = childdiag.on_death(recorded(lead))
    try:
        lead.run()
    except Exception as exc:  # recorded, never silent  # noqa: BLE001
        childdiag.died("lead_error", "MainThread", exc, fault=classify(exc))
        return 1
    finally:
        forget()
    return 0
