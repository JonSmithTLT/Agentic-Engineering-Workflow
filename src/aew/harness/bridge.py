"""Credential custody bridges (ADR-0009; ADR-0005 amendment).

Invariant: **an agent can exercise exactly its invocation's authorized operations without possessing, or
being able to print, the raw AEW credential.** The same holds for the Lead: the Lead's harness session
requests Lead operations through the *Lead bridge* (``aew.harness.lead_broker``), which is this same
server, protocol, key challenge, redaction and drain with a different operation table.

The run supervisor holds the invocation credential in memory. It serves this bridge on a local
endpoint (a named pipe on Windows, an AF_UNIX socket in a private directory on POSIX) guarded by a
per-run random key: ``multiprocessing.connection``'s HMAC challenge, so the key itself never crosses
the connection. The agent's environment carries only the endpoint and the key; the ``aew`` CLI routes
``check run``, ``submit`` and ``whoami`` here when no credential is supplied.

* Requests are **structured JSON** (``send_bytes``/``recv_bytes``): never pickle, which would let an
  authenticated client run code inside the credential-holding supervisor.
* Operations have exact arguments; enabled worker snapshots additionally offer reply/read/wait, and the map
  reads. A request cannot
  name an invocation, run or credential: the bridge acts only as its own run.
* The supervisor executes each request through the AEW engine with the held credential, so the engine's
  authority and scope checks stay authoritative. The bridge adds no authority.
* The key is a run-scoped capability deliberately usable by every process the agent starts (they are the
  agent). It is not the AEW credential, and it is useless once the run ends, rotates or is revoked:
  the supervisor refuses and closes the bridge.
* Requests run one at a time. A server may declare **cooperative** operations (the Lead broker's ``lead.tool``,
  F15.1): their handler is called outside that serialization and takes it itself, through :meth:`BridgeServer.
  serialized`, around every engine call, so a long wait blocks no other request while no two engine calls ever run
  at once. A server that declares none behaves exactly as before.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import sys
import tempfile
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from multiprocessing import AuthenticationError
from multiprocessing.connection import Client, Listener
from typing import Any

from aew import errors
from aew.harness.contract import redact
from aew.util import read_text_input

ENV_ENDPOINT = "AEW_AGENT_ENDPOINT"
ENV_KEY = "AEW_AGENT_KEY"
# Operation -> exact arguments and their types. A request can never name an invocation, run or credential.
Operations = dict[str, dict[str, type]]
OPERATIONS: Operations = {
    "whoami": {},
    "check.run": {"check_id": str},
    "submit": {"kind": str, "text": str},
}
MESSAGE_OPERATIONS: Operations = {
    "message.reply": {"in_reply_to": str, "kind": str, "body": str, "refs": list, "idempotency_id": str},
    "message.read": {},
    "message.wait": {"after": str, "timeout_s": str},
}
# The worker's map reads (register F15.8; the mapping series' PR A), offered only to a run whose launch snapshot has
# ``maps.reads`` on and whose role reads context (``harness_ops.operations_of``). String arguments only, and none names
# a commit, root, repository or workspace: a worker's basis is always its invocation's base (``aew.maps.query``).
# ``map.show``: the orientation when ``section`` is empty, else that section; ``scope: ticket`` gives the Ticket's own
# directories. ``map.search``: exact paths first, then a lexical search of the run's workspace. Both are cooperative in
# the supervisor (they never hold ``check.run`` or ``submit``), and neither ever writes map state.
MAP_OPERATIONS: Operations = {
    "map.show": {"section": str, "scope": str},
    "map.search": {"text": str, "kind": str, "limit": str},
}
MAP_SEMANTIC_OPERATIONS: Operations = {
    "map.symbol": {"text": str, "limit": str},
    "map.outline": {"text": str, "limit": str},
}
MAP_ALL_OPERATIONS = MAP_OPERATIONS | MAP_SEMANTIC_OPERATIONS
MAX_REQUEST = 16 * 1024 * 1024
REQUEST_TOO_LARGE = "request_too_large"  # the reason code of ``call``'s refusal of a request over MAX_REQUEST
IS_WINDOWS = sys.platform == "win32"


def _error_classes() -> dict[str, type[errors.AEWError]]:
    out: dict[str, type[errors.AEWError]] = {}
    stack: list[type[errors.AEWError]] = [errors.AEWError]
    while stack:
        cls = stack.pop()
        out.setdefault(cls.code, cls)
        stack.extend(cls.__subclasses__())
    return out


def rebuild_error(err: dict[str, Any]) -> errors.AEWError:
    cls = _error_classes().get(err.get("code", ""), errors.AEWError)
    exc = cls(err.get("message", "AEW bridge error"), **(err.get("details") or {}))
    if cls is errors.AEWError:
        exc.code = err.get("code", exc.code)
    return exc


def validate_request(request: Any, operations: Operations = OPERATIONS) -> tuple[str, dict[str, Any]]:
    if not isinstance(request, dict) or set(request) != {"op", "args"} or not isinstance(request["args"], dict):
        raise errors.UsageError("a bridge request is exactly {op, args}")
    op, args = request["op"], request["args"]
    if op not in operations:
        raise errors.PermissionDenied(f"this AEW bridge does not offer {op!r}", offered=sorted(operations))
    spec = operations[op]
    if set(args) != set(spec):
        raise errors.UsageError(f"{op} takes exactly {sorted(spec)}; a bridge acts only as its own holder "
                                "(no invocation, run or credential can be named)", got=sorted(args))
    for name, kind in spec.items():
        value = args[name]
        if not isinstance(value, kind) or (kind is list and not all(isinstance(v, str) for v in value)):
            what = {list: "a list of strings", str: "a string", int: "an integer", float: "a number"}.get(kind, "valid")
            raise errors.UsageError(f"{op}: {name} must be {what}")
    return op, args


@dataclass
class ResultDelivery:
    """A host handler that must check lifetime immediately before sending and record receipt only after success.
    ``deliver`` calls its supplied sender exactly once. No such object can arrive through the JSON protocol."""

    deliver: Callable[[Callable[[Any], None]], None]


class BridgeServer:
    """The supervisor side. ``handler(op, args)`` runs one request with the held credential."""

    def __init__(self, handler: Callable[[str, dict[str, Any]], Any], operations: Operations = OPERATIONS,
                 cooperative: frozenset[str] = frozenset(), *,
                 connection_handlers: dict[str, Callable[[dict[str, Any], Any], Any]] | None = None) -> None:
        self.handler = handler
        self.operations = operations
        if not cooperative <= set(operations):
            raise ValueError(f"cooperative operations must be operations: {sorted(cooperative - set(operations))}")
        self.cooperative = cooperative
        self.connection_handlers = connection_handlers or {}
        if not self.connection_handlers.keys() <= cooperative:
            raise ValueError("connection handlers must be cooperative operations")
        self.key = secrets.token_bytes(32)
        self.address, family, self._private_dir = private_address()
        self._listener = Listener(self.address, family=family, authkey=self.key)
        self._closed = threading.Event()
        self._closing = threading.Lock()  # close() sets ``_closed`` and starts ``_stopper`` as one step
        self._serial = threading.Lock()  # one engine operation at a time
        self._thread = threading.Thread(target=self._serve, name="aew-bridge", daemon=True)
        self._stopper = threading.Thread(target=self._wake, name="aew-bridge-stop", daemon=True)
        self.requests = 0
        self.refused = 0
        # Telemetry: per operation, how many requests succeeded ("ok") or were refused, by error code. Never
        # arguments or output.
        self.outcomes: dict[str, dict[str, int]] = {}
        self._in_flight = 0
        self._idle = threading.Condition()

    @property
    def key_hex(self) -> str:
        return self.key.hex()

    @property
    def private_dir(self) -> str | None:
        """The private directory holding the POSIX socket (None for a Windows named pipe)."""
        return self._private_dir

    @property
    def closed(self) -> bool:
        return self._closed.is_set()

    def start(self) -> None:
        self._thread.start()

    def _serve(self) -> None:
        serve_listener(self._listener, self._closed, self._handle)

    def _count(self, op: str, outcome: str) -> None:
        with self._idle:
            by_op = self.outcomes.setdefault(op, {})
            by_op[outcome] = by_op.get(outcome, 0) + 1

    def _handle(self, conn: Any) -> None:
        with self._idle:
            self._in_flight += 1
        try:
            raw = conn.recv_bytes(MAX_REQUEST)
            op = "invalid"
            sent = False

            def send_result(value: Any) -> None:
                nonlocal sent
                if sent:
                    raise RuntimeError("a bridge request can return only one result")
                conn.send_bytes(redact(json.dumps({"ok": True, "result": value}, default=str)).encode("utf-8"))
                sent = True

            try:
                op, args = validate_request(json.loads(raw.decode("utf-8")), self.operations)
                if op in self.cooperative:  # it serializes its own engine calls (``serialized``)
                    with self._idle:
                        self.requests += 1
                    connected = self.connection_handlers.get(op)
                    result = connected(args, conn) if connected is not None else self.handler(op, args)
                else:
                    with self._serial:
                        if self._closed.is_set():
                            raise errors.StaleAuthority("this run's AEW bridge is closed: the run ended, was "
                                                        "superseded, or its invocation ended")
                        self.requests += 1
                        result = self.handler(op, args)
                if isinstance(result, ResultDelivery):
                    result.deliver(send_result)
                    if not sent:
                        raise RuntimeError("a deferred bridge result must send its response")
                    self._count(op, "ok")
                    return
                reply: dict[str, Any] = {"ok": True, "result": result}
            except errors.AEWError as exc:
                self.refused += 1
                reply = {"ok": False, "error": exc.to_dict()}
            except (ValueError, UnicodeDecodeError):
                self.refused += 1
                reply = {"ok": False, "error": {"code": "USAGE", "message": "a bridge request is one JSON object"}}
            except Exception as exc:  # never let a request kill the supervisor
                self.refused += 1
                reply = {"ok": False, "error": {"code": "BRIDGE_ERROR", "message": f"{type(exc).__name__}: {exc}"}}
            if sent:  # a post-send record failed: never send a contradictory second response
                self._count(op, "record_failed_after_send")
                return
            self._count(op, "ok" if reply["ok"] else str(reply["error"].get("code")))  # op: "invalid" until validated
            conn.send_bytes(redact(json.dumps(reply, default=str)).encode("utf-8"))
        except (OSError, EOFError):
            pass
        finally:
            conn.close()
            with self._idle:
                self._in_flight -= 1
                self._idle.notify_all()

    @contextmanager
    def serialized(self, *, timeout: float | None = None) -> Iterator[None]:
        """The one-request-at-a-time section, for a cooperative operation's engine calls. It does not refuse a closed
        bridge: a request already being handled may still answer from committed state (its handler checks)."""
        acquired = self._serial.acquire() if timeout is None else self._serial.acquire(timeout=timeout)
        if not acquired:
            raise TimeoutError("the bridge's serialization remained busy")
        try:
            yield
        finally:
            self._serial.release()

    def drain(self, timeout: float) -> bool:
        """Wait for requests already being handled to finish (each is refused or completed by the engine)."""
        with self._idle:
            return self._idle.wait_for(lambda: self._in_flight == 0, timeout)

    def close(self) -> None:
        """Stop serving. Requests already waiting are refused; new connections fail."""
        with self._closing:
            if self._closed.is_set():
                return
            # No waiting for an operation in flight: the engine re-checks the credential under the control lock
            # before it writes anything, so an operation that races a revocation is refused there. The stop runs on
            # its own thread, so a handler or watchdog that closes the bridge is never held; the owner waits for it
            # with ``wait_stopped`` when its session ends.
            self._closed.set()
            self._stopper.start()

    def wait_stopped(self, timeout: float | None = None) -> bool:
        """Wait, at most ``timeout`` (``STOP_BOUND_S`` by default, ``stop_listener``'s own bound), for :meth:`close`'s
        stop: the listener closed and its private directory removed. True once stopped; False tells the owner the
        directory may be left, which it records. The owner calls it when its session ends: a process that exits right
        after a close otherwise exits while the stop is still running on a daemon thread, and leaves the private
        directory behind (E128: 4 refusals in 10 on the Rocky VM left theirs)."""
        with self._closing:
            started = self._closed.is_set()
        if not started:
            return False
        if self._stopper is not threading.current_thread():
            self._stopper.join(STOP_BOUND_S if timeout is None else timeout)
        return not self._stopper.is_alive()

    def _wake(self) -> None:
        stop_listener(self._listener, self.address, "AF_PIPE" if IS_WINDOWS else "AF_UNIX", self.key,
                      self._private_dir, serving=self._thread)


# How long stopping a listener waits for the serving thread to take the wake connection. It is taken at once unless
# the serving thread has already gone; the bound only stops a stop from waiting forever.
WAKE_TIMEOUT_S = 5.0
# How long a whole stop can take (``stop_listener``): its two waits for the wake, each bounded by WAKE_TIMEOUT_S,
# and the private directory's removal, given a second. An owner waits this long at most (``wait_stopped``).
STOP_BOUND_S = 2 * WAKE_TIMEOUT_S + 1.0


def serve_listener(listener: Listener, closed: threading.Event, handle: Callable[[Any], None]) -> None:
    """Accept connections until a connection arrives after ``closed`` is set, handing each to ``handle`` on a thread.

    The closure is observed only after an ``accept``, never between two: a serving thread that left its loop between
    accepts would leave the wake connection (``stop_listener``) with nobody to answer its handshake. That race hung
    CI's integration lanes (2026-10-08)."""
    while True:
        try:
            conn = listener.accept()
        except (AuthenticationError, OSError, EOFError):
            if closed.is_set():
                return  # the listener is closed, or a closing race: stop_listener's bound covers the wake
            continue  # a client without the key, or one that went away mid-handshake
        if closed.is_set():
            conn.close()
            return
        threading.Thread(target=handle, args=(conn,), daemon=True).start()


def stop_listener(listener: Listener, address: str, family: str, key: bytes, private_dir: str | None, *,
                  serving: threading.Thread | None) -> None:
    """Wake a serving thread blocked in ``accept`` (the caller has set its ``closed`` event), then close the listener.

    The wake is a keyed connection to ourselves. Its handshake needs the serving thread to accept it, so it runs on
    its own thread and is waited for at most ``WAKE_TIMEOUT_S``: closing the listener afterwards resets a connection
    nobody accepted, and the wake ends with it. Nothing here waits forever."""
    def wake() -> None:
        try:
            Client(address, family=family, authkey=key).close()
        except Exception:  # noqa: S110, BLE001 (best effort: the serving thread may already have stopped)
            pass

    waker = None
    if serving is not None and serving.is_alive():
        waker = threading.Thread(target=wake, name="aew-listener-wake", daemon=True)
        waker.start()
        waker.join(WAKE_TIMEOUT_S)
    try:
        listener.close()
    except OSError:
        pass
    if waker is not None:
        waker.join(WAKE_TIMEOUT_S)
    if private_dir:
        shutil.rmtree(private_dir, ignore_errors=True)


def available() -> bool:
    return bool(os.environ.get(ENV_ENDPOINT))


def request_bytes(op: str, args: dict[str, Any]) -> bytes:
    """One request as the client sends it, which is what ``MAX_REQUEST`` bounds: JSON, with its escapes."""
    return json.dumps({"op": op, "args": args}).encode("utf-8")


def call(op: str, args: dict[str, Any], *, endpoint: str | None = None, key: str | None = None,
         env_names: tuple[str, str] = (ENV_ENDPOINT, ENV_KEY)) -> Any:
    """The client side: forward one operation to the bridge named by ``env_names`` (or given explicitly).

    A request over ``MAX_REQUEST`` is refused here, before anything is sent, on every route (register E241): the
    server would drop the connection without an answer, which reads as a closed bridge."""
    endpoint = endpoint or os.environ.get(env_names[0])
    key = key or os.environ.get(env_names[1])
    if not endpoint or not key:
        raise errors.UsageError(f"no AEW bridge: {env_names[0]} and {env_names[1]} are not set")
    family = "AF_PIPE" if endpoint.startswith("\\\\.\\pipe\\") else "AF_UNIX"
    try:
        authkey = bytes.fromhex(key)
    except ValueError:
        raise errors.UsageError(f"{ENV_KEY} is not a bridge key") from None
    payload = request_bytes(op, args)
    if len(payload) > MAX_REQUEST:
        raise errors.UsageError(f"this {op} request is {len(payload)} bytes with its text, and an AEW bridge takes at "
                                f"most {MAX_REQUEST}: nothing was sent, so split the text or shorten it",
                                op=op, size=len(payload), limit=MAX_REQUEST, reason=REQUEST_TOO_LARGE)
    try:
        conn = Client(endpoint, family=family, authkey=authkey)
    except AuthenticationError:
        raise errors.PermissionDenied("the AEW bridge refused this key: it belongs to a different holder") from None
    except (OSError, EOFError):
        raise errors.StaleAuthority("this AEW bridge is closed: its run or session ended, was superseded, or lost "
                                    "its authority; nothing more can be done through it", endpoint=endpoint) from None
    try:
        conn.send_bytes(payload)
        reply = json.loads(conn.recv_bytes(MAX_REQUEST).decode("utf-8"))
    except (OSError, EOFError):
        raise errors.StaleAuthority("the AEW bridge closed during the request; its outcome was not confirmed",
                                    endpoint=endpoint) from None
    finally:
        conn.close()
    if not reply.get("ok"):
        raise rebuild_error(reply.get("error") or {})
    return reply["result"]


def read_submission(path: str) -> str:
    """``--file`` is read by the client, in the agent's own working directory, exactly as the CLI reads it."""
    return read_text_input(path)


def private_address() -> tuple[str, str, str | None]:
    """(address, family, private directory to remove) for a new bridge endpoint."""
    if IS_WINDOWS:  # pragma: windows-only
        return r"\\.\pipe\aew-bridge-" + secrets.token_hex(16), "AF_PIPE", None
    # Under /tmp, whatever TMPDIR says: each contained run has a private /tmp, so no sandbox sees another's socket.
    # mkdtemp makes a fresh, unpredictable directory (0700 below), so a shared /tmp is safe here.
    tmp = "/tmp"  # noqa: S108
    directory = tempfile.mkdtemp(prefix="aew-bridge-", dir=tmp if os.path.isdir(tmp) else None)
    os.chmod(directory, 0o700)
    return os.path.join(directory, "s"), "AF_UNIX", directory
