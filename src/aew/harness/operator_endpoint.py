"""``aew operator serve``: the operator endpoint (M4-E plan v3 §2.1; A1 §1.1; F18 §2.1 to §2.3).

The one place an :class:`~aew.engine.steering.OperatorPrincipal` is constructed (a static test pins it), so the one way
an autonomy increase reaches the engine. Three layers, each doing one job (operator, 2026-10-07):

- **Who is authorized:** the peer check. POSIX: an AF_UNIX socket in a directory the service creates 0700, and each
  connection's peer credentials (``SO_PEERCRED``) must equal the uid that runs the service. Windows: a named pipe,
  whose default access list admits the creating user, administrators and SYSTEM; there is no peer check beyond it,
  which the ``dev`` label says.
- **Did that human intend this exact action:** a one-time code shown on **this process's console** and typed at the
  requesting terminal. It is held only in this process's memory (Linux: the process is made non-dumpable, so a
  same-uid process cannot read it through ``ptrace`` or ``/proc/<pid>/mem``) and never written to the requester.
- **What the approval applies to:** the Lead generation and legality digest shown with the challenge; the engine's
  commit refuses if either moved, and records both digests, the revision and this endpoint's pid and start time.

**One endpoint, never from a Lead session.** It refuses to start inside a Lead session (the broker's environment, or
a Lead session's broker or harness among its ancestors) and while another endpoint for the project is live: the live
endpoint holds the project's endpoint lock (``.aew/local/operator/endpoint.lock``) for its whole life, and writes its
locator (``endpoint.json``) only under it. The locator only locates: it never authorizes. A locator found while the lock
is free is stale by proof (the OS releases the lock when its holder dies) and is overwritten.

**The label.** Every record is ``guarantee: dev``, and the endpoint starts only with ``--dev``: until F18.6 the
operator principal cannot be shown distinct from the Lead host's. What a same-uid Lead can still do is
:data:`RESIDUALS`; none of these barriers is a security boundary against it (plan v3 §2.1).

The protocol is the dashboard control channel's (F20.3): one JSON request per connection, ``{op, args}``, never pickle,
bounded size, one challenge at a time. E2's operations are ``ping`` and ``mode_raise``; there is no ``confirm``,
publication grant or relaunch breaker reset (E7c and E6b lapsed on 2026-11-06, and E8b's relaunch is register F15.6's,
so none of them is built here; register E183). ``capability_change``
is the capability register's operator changes (CAP-1; the designer's ruling 1): the register is per host, so a
project's endpoint authorizes a change every project on the host reads.

**Started by a Lead session** (``aew opencode``, :mod:`aew.harness.operator_autostart`): the same endpoint with the
same refusals, in the background, reparented so that no Lead session is its ancestor. Once no session it serves is
live it delivers what the session's end left to tell (plan v3 §2.8), bounded, then looks once more and stops. A G3
approval needs no console. A typed code does: on Windows it has a console of its own, shown when a challenge needs it
(:mod:`aew.harness.operator_window`). On Linux it has no terminal, so it says to run `aew operator serve --dev` and
stops, so that command can take the lock.

**G3** (:mod:`aew.harness.g3_adapter`): where G3 counts and the operation is bound, a consumed approval stands in for
the typed code, for that one challenge. No code is made, and the console shows only the outcome, as the typed path's
does: the operator's PIN goes only in G3's confirmer. A requester that has gone ends the wait, as it voids a typed code.
Everything else here is unchanged, and the engine's checks all still run.

**Notification** (plan v3 §2.8; M4-E E7a). The endpoint runs the notifier's watcher (``aew.harness.notify``) for its
whole life, on threads of its own and through an engine of its own: it reads control state, the event spool and the
broker's liveness record, commits nothing, and never takes ``_authorizing`` or ``_engine_lock``, so a slow notifier
never delays a challenge.
"""

from __future__ import annotations

import hmac
import json
import logging
import os
import socket
import struct
import sys
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from multiprocessing.connection import Client, Listener
from typing import Any
from uuid import uuid4

from aew import errors, operator
from aew.engine.lock import FileLock
from aew.engine.steering import GUARANTEE, OperatorPrincipal
from aew.errors import LockTimeout
from aew.harness import g3_adapter, notify, procs
from aew.harness.bridge import private_address
from aew.harness.operator_client import (
    CHALLENGE_TIMEOUT_S,
    LIFECYCLE_LOG,
    LOCATOR_SCHEMA,
    LOCK_NAME,
    MAX_MESSAGE,
    OPERATIONS,
    RESIDUALS,
    WAKE_TIMEOUT_S,
    _request,
    confirmation_lines,
    confirmation_text,
    lead_session_problem,
    locator_path,
    no_session_left,
    no_session_live,
    read_locator,
    withdraw_locator,
)
from aew.util import utc_now_precise

Console = Callable[[str], None]
log = logging.getLogger(__name__)
CLAIM_TIMEOUT_S = 0.5  # long enough to ride out another starter's failed claim, never a wait for a live endpoint
# A claim rides out an endpoint that is stopping: `close`'s three bounded waits, then the ordinary claim. A flush adds
# nothing here: it comes before the decision to stop, with the locator in place, and a hand-over ends it.
STOPPING_S = 3 * WAKE_TIMEOUT_S + CLAIM_TIMEOUT_S
NO_CONSOLE = ("this operator endpoint runs in the background and cannot show a confirmation code here ({why}), so it "
              "is stopping. Run `aew operator serve --dev` in another terminal, and ask again")


_UCRED = struct.Struct("iII")  # Linux struct ucred: pid_t is signed, uid_t and gid_t are not


def peer_uid(conn: Any) -> int | None:
    """The peer's uid on a connected AF_UNIX socket (Linux ``SO_PEERCRED``)."""
    sock = socket.socket(fileno=os.dup(conn.fileno()))
    try:
        raw = sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _UCRED.size)  # type: ignore[attr-defined]
    finally:
        sock.close()
    return _ucred_uid(raw)


def _ucred_uid(raw: bytes) -> int:
    """The uid in a packed ``struct ucred``, read unsigned as the kernel's ``uid_t`` is."""
    return int(_UCRED.unpack(raw)[1])


def harden() -> None:
    """PR_SET_DUMPABLE 0 (Linux): a same-uid process cannot read the challenge code, held only in this process's
    memory, through ``ptrace`` or ``/proc/<pid>/mem`` (Rocky 8's default ``yama.ptrace_scope`` is 0; plan v3 §2.1)."""
    procs.harden_current_process()


def _dumpable() -> bool | None:
    if not sys.platform.startswith("linux"):  # pragma: windows-only
        return None
    import ctypes  # pragma: posix-only

    return bool(ctypes.CDLL(None, use_errno=True).prctl(3, 0, 0, 0, 0))  # PR_GET_DUMPABLE


class OperatorEndpoint:
    """The serving side. ``engine`` is the project's engine; ``console`` writes to this process's own terminal."""

    def __init__(self, engine: Any, *, console: Console, dev: bool, timeout: float = CHALLENGE_TIMEOUT_S,
                 background: bool = False, console_done: Callable[[], None] | None = None,
                 code_problem: Callable[[], str | None] | None = None,
                 show_challenge: Console | None = None) -> None:
        if not dev:
            raise errors.OperatorAuthorizationRequired(
                "the operator endpoint starts only with --dev: on this host the operator principal cannot be shown "
                "distinct from the Lead host's (F18.6 has not built that check), so every record it makes is "
                "labelled `guarantee: dev` and is not A1/F18 production authority", guarantee=GUARANTEE)
        problem = lead_session_problem()
        if problem:
            raise errors.PermissionDenied(f"`aew operator serve` refuses to start: {problem}. The operator endpoint "
                                          "runs outside any Lead session: run it in your own terminal, not from "
                                          "this session")
        if not sys.platform.startswith("linux") and sys.platform != "win32":
            raise errors.UsageError("the operator endpoint needs peer credentials (Linux) or a named pipe (Windows)")
        self.engine = engine
        self.console = console
        self.console_done = console_done or (lambda: None)  # a challenge ended: a window may close
        self.code_problem = code_problem or (lambda: None)  # why no code can be shown here; an outcome line needs none
        self.show_challenge = show_challenge or console  # may raise, unlike an outcome line: a code must be seen
        self.background = background  # started by a Lead session: it ends with the sessions it serves
        self._retiring_by: threading.Thread | None = None  # the request whose reply goes before this endpoint stops
        self._retired = threading.Event()
        self.timeout = timeout
        self.uid = os.getuid() if sys.platform != "win32" else None
        self.pid = os.getpid()
        self.instance_id = uuid4().hex
        self.started_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        self._started = procs.started_at(self.pid)
        self._start_id = procs.start_id(self.pid)
        self._locator = locator_path(engine.aew_root)
        self._closed = threading.Event()
        self._authorizing = threading.Lock()  # one challenge at a time
        self._awaiting: str | None = None  # the G3 approval the current challenge waits on, for the busy message
        self._engine_lock = threading.Lock()
        self._listener: Any = None
        self._lock: FileLock | None = None
        self._thread: threading.Thread | None = None
        self._recorded_start = False
        self._watcher_started = False
        self.watcher: notify.Watcher | None = None
        self.address = ""
        self.family = ""
        self._private_dir: str | None = None
        self.refused = 0

    # ------------------------------------------------------------------ lifecycle

    def start(self) -> None:
        """Claim the project's endpoint lock, then serve. ``aew operator serve`` hardens its process first
        (:func:`harden`)."""
        self._claim()
        try:
            self.address, self.family, self._private_dir = private_address()
            self._listener = Listener(self.address, family=self.family)  # no key: the peer check authorizes
            self.watcher = notify.Watcher(self.engine.repo_root, self.engine.aew_root)
            self._lifecycle("start")  # before publishing the locator or accepting a challenge
            self._recorded_start = True
            self._write_locator()  # under the lock: whatever locator was there is stale
            self._thread = threading.Thread(target=self._serve, name="aew-operator-endpoint", daemon=True)
            self._thread.start()
            self.watcher.start()
            self._watcher_started = True
        except BaseException:
            self.close(reason="startup_failed")
            raise

    def serve_forever(self) -> None:
        """Serve until stopped, handed over to a terminal, or no Lead session remains."""
        reason = "closed"
        try:
            while not self._closed.wait(0.5):
                if self._retired.is_set():
                    reason = "terminal_handover"
                    return
                if self.background and self._no_session_left():
                    reason = "no_lead_sessions"
                    return
        except KeyboardInterrupt:
            reason = "interrupted"
            raise
        except BaseException:
            reason = "serve_failed"
            raise
        finally:
            self.close(reason=reason)

    def _no_session_left(self) -> bool:
        """A challenge in hand finishes first. So does telling the operator how the session ended (plan v3 §2.8): the
        watcher's pass would come after this stop, so it runs here, with the locator in place. A session arriving
        meanwhile is seen by the look that decides."""
        if self._authorizing.locked() or not no_session_live(self.engine.aew_root):
            return False
        if self.watcher is not None:
            self.watcher.flush(until=self._retired.is_set)
        return not self._authorizing.locked() and no_session_left(self.engine.aew_root)

    def close(self, *, reason: str = "closed") -> None:
        if self._closed.is_set():
            return
        self._closed.set()
        try:
            if self._watcher_started and self.watcher is not None:
                self.watcher.close(WAKE_TIMEOUT_S)  # bounded: a delivery in flight is killed, never waited for
            if self._thread is not None and self._thread.is_alive():
                # The serving thread observes the closure only after an accept. Wake it on its own thread so
                # a stuck connection never makes closing wait indefinitely.
                waker = threading.Thread(target=self._wake, daemon=True)
                waker.start()
                waker.join(WAKE_TIMEOUT_S)
                self._thread.join(WAKE_TIMEOUT_S)
            try:
                if self._listener is not None:
                    self._listener.close()
            except OSError:
                pass
            if self._private_dir:
                import shutil

                shutil.rmtree(self._private_dir, ignore_errors=True)
        finally:
            try:
                if self._recorded_start:
                    self._lifecycle("stop", reason=reason)
            except OSError as exc:
                log.warning("operator endpoint %s could not record its stop (errno=%s, winerror=%s)",
                            self.instance_id, exc.errno, getattr(exc, "winerror", None))
            finally:
                self._release()

    def _lifecycle(self, event: str, *, reason: str | None = None) -> None:
        """Append the listener's identity while holding its lock. Only endpoint-owned metadata enters this record."""
        entry = {"schema": "aew/operator-endpoint-lifecycle/v1", "event": event, "at": utc_now_precise(),
                 "instance_id": self.instance_id, "pid": self.pid, "started_at": self.started_at,
                 "address": self.address, "family": self.family, "reason": reason}
        with self._locator.with_name(LIFECYCLE_LOG).open("ab") as journal:
            journal.write((json.dumps(entry) + "\n").encode("utf-8"))

    def _release(self) -> None:
        """Remove this endpoint's locator and release the lock; only the lock's holder ever wrote the locator."""
        if self._lock is None:
            return
        self._locator.unlink(missing_ok=True)
        self._lock.__exit__(None, None, None)
        self._lock = None

    def _wake(self) -> None:
        try:
            Client(self.address, family=self.family).close()
        except Exception:  # noqa: S110, BLE001 (best effort)
            pass

    def _claim(self) -> None:
        """Hold the project's endpoint lock for this endpoint's lifetime (review of #134, finding 1). Holding it is
        being the project's endpoint: a second starter is refused while it is held, and once it is free (the OS
        releases it when its holder dies), any locator left behind is proven stale and is simply overwritten. Claiming
        and replacing are therefore serialized, and an unreadable locator is never mistaken for a claim."""
        self._locator.parent.mkdir(parents=True, exist_ok=True)
        lock = self._within(STOPPING_S if self.background else CLAIM_TIMEOUT_S)
        if lock is None and read_locator(self._locator) is None:  # one that is stopping has taken its locator away
            lock = self._within(STOPPING_S)
        if lock is None:
            raise self._claimed(read_locator(self._locator) or {})
        self._lock = lock

    def _within(self, timeout: float) -> FileLock | None:
        lock = FileLock(self._locator.with_name(LOCK_NAME), timeout=timeout)
        try:
            lock.__enter__()
        except LockTimeout:
            return None
        return lock

    @staticmethod
    def _claimed(other: dict[str, Any]) -> errors.PermissionDenied:
        named = f" (pid {other.get('pid')}, started {other.get('started_at')})" if other.get("pid") else ""
        if not other.get("background"):
            return errors.PermissionDenied(f"another operator endpoint for this project is live or starting{named}; "
                                           "one endpoint per project: use it, or stop it first", pid=other.get("pid"))
        then = ("it shows a typed code in its own window, so use it" if sys.platform == "win32" else
                "the first request that needs a typed code hands over to this command: make that request, then run "
                "this again")
        return errors.PermissionDenied(f"`aew opencode` started this project's operator endpoint in the background"
                                       f"{named}, one endpoint per project. It stops when the Lead sessions it serves "
                                       f"end; until then, {then}", pid=other.get("pid"))

    def _locator_data(self) -> dict[str, Any]:
        return {"schema": LOCATOR_SCHEMA, "address": self.address, "family": self.family, "pid": self.pid,
                "process_started": self._started, "start_id": self._start_id, "started_at": self.started_at,
                "uid": self.uid, "guarantee": GUARANTEE, "background": self.background}

    def _write_locator(self) -> None:
        data = self._locator_data()
        tmp = self._locator.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, self._locator)

    # ------------------------------------------------------------------ serving

    def _serve(self) -> None:
        while True:
            try:
                conn = self._listener.accept()
            except (OSError, EOFError):
                if self._closed.is_set():
                    return
                continue
            if self._closed.is_set():
                conn.close()
                return
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _peer_problem(self, conn: Any) -> str | None:
        if self.family != "AF_UNIX":  # pragma: windows-only (the pipe's access list; labelled dev)
            return None
        try:
            uid = peer_uid(conn)
        except OSError as exc:
            return f"the peer's credentials could not be read ({exc})"
        if uid != self.uid:
            return f"the connecting process runs as uid {uid}, not the operator principal (uid {self.uid})"
        return None

    def _handle(self, conn: Any) -> None:
        try:
            try:
                refusal = self._peer_problem(conn)  # before anything is read or shown
                if refusal:
                    raise errors.PermissionDenied(f"the operator endpoint refused the connection: {refusal}",
                                                  reason="peer_check")
                op, args = _request(conn.recv_bytes(MAX_MESSAGE))
                if op == "ping":
                    reply: dict[str, Any] = {"ok": True, "result": self.ping()}
                elif op == "mode_raise":
                    reply = {"ok": True, "result": self._mode_raise(conn, args)}
                elif op == "capability_change":
                    reply = {"ok": True, "result": self._capability_change(conn, args)}
                elif op == "decision_confirm":
                    reply = {"ok": True, "result": self._decision_confirm(conn, args)}
                else:
                    raise errors.PermissionDenied(f"the operator endpoint does not offer {op!r}",
                                                  offered=list(OPERATIONS))
            except errors.AEWError as exc:
                self.refused += 1
                reply = {"ok": False, "error": exc.to_dict()}
            except Exception as exc:  # noqa: BLE001 (never let a request kill the endpoint)
                self.refused += 1
                reply = {"ok": False, "error": {"code": "AEW_ERROR", "message": f"{type(exc).__name__}: {exc}"}}
            conn.send_bytes(json.dumps(reply, default=str).encode("utf-8"))
        except (OSError, EOFError):
            pass
        finally:
            conn.close()
            if self._retiring_by is threading.current_thread():  # another request ending says nothing of this reply
                self._retired.set()

    def ping(self) -> dict[str, Any]:
        """Liveness and the label; no challenge, and nothing secret."""
        return {"alive": True, "pid": self.pid, "started_at": self.started_at, "uid": self.uid,
                "guarantee": GUARANTEE, "dumpable": _dumpable(), "operations": list(OPERATIONS),
                "residuals": list(RESIDUALS)}

    def _new_code(self, why_not_g3: str | None = None) -> str:
        """The one place a code is made. An endpoint that cannot show one makes none, so none can reach a log."""
        why = self.code_problem()
        if why:
            raise self._cannot_show(why, why_not_g3)
        return operator.new_code()

    def _show_challenge(self, text: str) -> None:
        """A background console that cannot take the challenge refuses, rather than ask for a code nobody saw."""
        try:
            self.show_challenge(text)
        except (OSError, ValueError) as exc:
            if not self.background:
                raise
            raise self._cannot_show(f"its console cannot be written ({exc})") from None

    def _cannot_show(self, why: str, why_not_g3: str | None = None) -> errors.OperatorAuthorizationRequired:
        """Says what to run, and gives the lock up, after this reply, so that can start."""
        withdraw_locator(self.engine.aew_root)
        self._retiring_by = threading.current_thread()
        message = NO_CONSOLE.format(why=why)
        return errors.OperatorAuthorizationRequired(f"{why_not_g3}. {message}" if why_not_g3 else message, detail=why)

    def _busy(self) -> errors.PermissionDenied:
        """The refusal while another challenge is open, naming what ends it."""
        approval = self._awaiting
        if approval:
            return errors.PermissionDenied(f"another request is waiting on {approval} in G3's confirmer (AEW "
                                           "approvals): approve or decline it there, or stop the terminal that asked, "
                                           "and try again", approval_ref=approval)
        return errors.PermissionDenied("another request is waiting for the operator at this endpoint; try again "
                                       "after it is answered or times out")

    def _mode_raise(self, conn: Any, args: dict[str, Any]) -> dict[str, Any]:
        mode = str(args.get("mode") or "")
        requester = str(args.get("requester") or "unknown")
        if not self._authorizing.acquire(blocking=False):
            raise self._busy()
        try:
            with self._engine_lock:
                bound = self.engine.steering_raise_preview(mode)  # refused here before the operator is asked
                policy, _ = self.engine.execution_policy()
            by_g3, why_not = g3_adapter.choose("mode_raise", policy)  # the one choice of this challenge's path
            if by_g3:
                return self._mode_raise_by_g3(conn, mode, bound)
            code = self._new_code(why_not)
            self._show_challenge(operator.challenge(
                code,
                f"Project '{bound['project']}': RAISE the Lead's steering mode {bound['previous'] or 'none'} -> "
                f"{mode}\n"
                f"  for Lead generation : {bound['generation']} (ends with that generation)\n"
                f"  legality digest     : {bound['legality_digest']}\n"
                f"  guarantee           : {GUARANTEE} (not production authority until F18.6)",
                requested_by=requester, requester_reported=True,
                destination="a steering mode record (no credential is issued)",
                instruction=f"Type the confirmation code {code} into the terminal that ran `aew lead mode raise` "
                            "(not here); anything else there refuses."))
            conn.send_bytes(json.dumps({"ok": True, "result": {"challenge": "shown", "timeout_s": self.timeout,
                                                               "bound": bound, "g3": why_not}}).encode("utf-8"))
            principal = self._await_code(conn, code, "aew lead mode raise")
            with self._engine_lock:
                out = self.engine.steering_raise(principal, mode=mode, generation=bound["generation"],
                                                 legality_digest=bound["legality_digest"])
            self.console(f"\n(steering mode raised to {mode} for Lead generation {bound['generation']}: "
                         f"{out['record']})\n")
            return out
        finally:
            self.console_done()
            self._authorizing.release()

    def _mode_raise_by_g3(self, conn: Any, mode: str, bound: dict[str, Any]) -> dict[str, Any]:
        """The raise on the G3 path, which never moves to the code: the operator approves in the confirmer, and the
        approval is consumed once. Whatever has moved since they approved refuses before consume, and the approval is
        not spent; ``raise_mode`` then gets the values the consent bound. A requester that has gone ends the wait, and
        nothing consumes its approval, so a raise never lands with no terminal to tell."""
        approval = ""

        def on_pending(pending: dict[str, Any]) -> None:
            nonlocal approval
            approval = self._awaiting = pending["approval_ref"]
            shown = {"challenge": "g3", "approval_ref": approval, "expires_at": pending["expires_at"], "bound": bound}
            try:
                conn.send_bytes(json.dumps({"ok": True, "result": shown}).encode("utf-8"))
            except OSError:
                raise g3_adapter.requester_gone(approval) from None

        def wait(seconds: float) -> None:
            """The time between looks at the service, on the requester's connection. It sends nothing on this path, so
            anything readable there is its end."""
            try:
                ended = conn.poll(seconds)
            except (EOFError, OSError):
                ended = True
            if ended:
                raise g3_adapter.requester_gone(approval)

        try:
            approved, record = g3_adapter.approve(g3_adapter.raise_set(bound), on_pending, wait,
                                                  project=str(self.engine.manifest["project"]["id"]),
                                                  say=lambda text: self.console(f"\n({text})\n"))
            wait(0)
            with self._engine_lock:
                changed = g3_adapter.moved(approved, self.engine.steering_raise_preview(mode))
                policy, _ = self.engine.execution_policy()
            if changed:
                raise g3_adapter.refused(f"{changed} moved after the approval, which was not spent")
            origin = g3_adapter.consume_member(approved, record, policy)
            values = g3_adapter.bound_values(approved)
            with self._engine_lock:
                out = self.engine.steering_raise(self._principal(origin), mode=values.mode,
                                                 generation=values.generation, legality_digest=values.legality_digest)
        except errors.AEWError as exc:
            self.console(f"\n(the `aew lead mode raise` request ended: {exc.message})\n")
            raise
        finally:
            self._awaiting = None
        self.console(f"\n(steering mode raised to {mode} for Lead generation {values.generation} on G3 approval "
                     f"{approval}: {out['record']})\n")
        return out

    def _principal(self, origin: dict[str, Any] | None = None) -> OperatorPrincipal:
        return OperatorPrincipal(uid=self.uid, method="peer_credentials" if self.family == "AF_UNIX" else "named_pipe",
                                 endpoint_pid=self.pid, endpoint_started_at=self.started_at, origin=origin,
                                 endpoint_instance_id=self.instance_id)

    def _await_code(self, conn: Any, code: str, command: str) -> OperatorPrincipal:
        """The code typed back at the requesting terminal, within the timeout: the operator principal of this one
        request, or refused."""
        if not conn.poll(self.timeout):
            self.console(f"\n(the `{command}` request timed out; the code is void)\n")
            raise errors.PermissionDenied("operator authorization timed out")
        op, answer = _request(conn.recv_bytes(MAX_MESSAGE))
        given = str(answer.get("code", "")).strip().upper() if op == "answer" else ""
        if not hmac.compare_digest(given, code):
            self.console(f"\n(the `{command}` request was refused: wrong code)\n")
            raise errors.PermissionDenied("operator refused or mistyped the confirmation code")
        return self._principal()

    def _capability_change(self, conn: Any, args: dict[str, Any]) -> dict[str, Any]:
        """One change to this host's capability register (CAP-1; the designer's ruling 1): previewed here, shown on
        this console, and applied here, exactly as shown, once the operator typed its code back at the requesting
        terminal. Its import's archives are the bytes this process read for the preview, never read again."""
        from aew.capability import ops

        kind = str(args.get("change") or "")
        change_args: dict[str, Any] = args["args"] if isinstance(args.get("args"), dict) else {}
        requester = str(args.get("requester") or "unknown")
        command = f"aew capability {kind.replace('_', '-')}"
        if not self._authorizing.acquire(blocking=False):
            raise self._busy()
        try:
            change = ops.preview(kind, change_args)  # refused here before the operator is asked
            code = self._new_code()
            self._show_challenge(operator.challenge(
                code,
                ["CHANGE this host's capability register, which every project and every contained run on this host "
                 "reads:", *change.lines, f"  change digest       : {change.digest}",
                 f"  guarantee           : {GUARANTEE} (not production authority until F18.6)"],
                requested_by=requester, requester_reported=True,
                destination="the capability register (no credential is issued)",
                instruction=f"Type the confirmation code {code} into the terminal that ran `{command}` (not here); "
                            "anything else there refuses."))
            conn.send_bytes(json.dumps({"ok": True, "result": {"challenge": "shown", "timeout_s": self.timeout,
                                                               "change": change.lines, "digest": change.digest}},
                                       default=str).encode("utf-8"))
            principal = self._await_code(conn, code, command)
            out = ops.apply(principal, change)
            self.console(f"\n(capability register changed by `{command}`, recorded at {out['recorded']})\n")
            return out
        finally:
            self.console_done()
            self._authorizing.release()

    def _decision_confirm(self, conn: Any, args: dict[str, Any]) -> dict[str, Any]:
        """The operator's confirmation of a plan acceptance or a publish (the operator's ruling of 2026-11-26; register
        E350): previewed by the engine, shown on this console with its code, and recorded, bound to exactly what was
        shown, once the operator typed the code back at the requesting terminal. A Lead session's `plan accept` or
        publish then uses it up. G3 has no binding for these yet (``g3_adapter.BINDINGS``): the wire track's
        DECIDE_WORK_PROPOSAL and APPROVE_INTEGRATION would stand in for the code here, as SET_STEERING_MODE does."""
        from aew.engine import operator_decisions as OD

        decision, work_id = str(args.get("decision") or ""), str(args.get("work_id") or "")
        revision = args.get("revision")
        requester = str(args.get("requester") or "unknown")
        command = OD.command(decision, work_id)
        if not self._authorizing.acquire(blocking=False):
            raise self._busy()
        try:
            with self._engine_lock:  # refused here before the operator is asked
                bound = self.engine.operator_confirmation_preview(
                    decision, work_id, int(revision) if isinstance(revision, int) else None)
            code = self._new_code()
            self._show_challenge(operator.challenge(
                code, [f"Project '{bound['project']}': CONFIRM {confirmation_text(bound)}",
                       *confirmation_lines(bound),
                       f"  guarantee           : {GUARANTEE} (not production authority until F18.6)"],
                requested_by=requester, requester_reported=True,
                purpose=f"the Lead may then carry out this {decision} once (no credential is issued)",
                instruction=f"Type the confirmation code {code} into the terminal that ran `{command}` (not here); "
                            "anything else there refuses."))
            conn.send_bytes(json.dumps({"ok": True, "result": {"challenge": "shown", "timeout_s": self.timeout,
                                                               "bound": bound}}, default=str).encode("utf-8"))
            principal = self._await_code(conn, code, command)
            with self._engine_lock:
                out = self.engine.operator_confirm(principal, bound)
            self.console(f"\n(the operator confirmed the {decision} of {work_id}: {out['confirmation']})\n")
            return out
        finally:
            self.console_done()
            self._authorizing.release()

