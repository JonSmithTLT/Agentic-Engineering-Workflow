"""Live run usage, ``aew/usage-live/v1``: one bounded sample shape and one meter for every harness source (F25 for
M4-H, slice L1; the cost and usage ledger design v0.2; Q7 v0.3.1 §16 and §9.2).

Everything here is non-authoritative local telemetry. The meter measures; it never terminates, charges a cap or
computes a guard (that is the M4-H evaluator's, F19). A sample carries R1's fields from :func:`usage.normalize`, so the
same tokens price the same whether they come from a run's live file or an evaluator-owned session.

**The meter and its reader.** The :class:`Meter` owns what every harness shares: the sample's shape and bounds, the
persisted high-water state, the run's progress digest, the lock and the one writer of the live file. What a sample
counts comes from its :class:`Reader`, the harness adapter's: one read of the harness into a private copy of the state,
through :func:`observe_totals` (a session's reported totals) and :func:`count_call` (one model call or compaction that
ended, as a neutral :class:`Call`). A reader that polls a server (OpenCode's, :mod:`aew.harness.opencode.meter`) reads
it on each poll; a harness that pushes its usage feeds a :class:`PushReader`, which the meter drains on each poll.

**The figure**, per session and per category, is recomputed every sample and never accumulated:
``max(high-water reported totals, sum of counted calls)``. Any part of the totals on no counted call is priced on the
pinned model only when the caller proved the harness pinned to it; otherwise it is a partition with no model, which
never prices.

The meter's own state (cursors, high-water marks, per-model sums) is persisted at ``state_path`` and is not part of the
contract. A restarted meter carries it forward under a new ``epoch``. A decrease of a session's totals is recorded as
``integrity_pending`` once and as ``integrity`` when the next poll still sees it; it never lowers the figure.
"""

from __future__ import annotations

import copy
import json
import secrets
import threading
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from aew.harness import progress as P
from aew.harness import runlog
from aew.harness import usage as U
from aew.util import atomic_write

SCHEMA = "aew/usage-live/v1"
STATE_SCHEMA = "aew/usage-live-state/v1"  # the meter's own file; not part of the contract

MAX_SAMPLE_BYTES = 4096        # §3.1: one source's sample, at its worst case (tests/unit/test_usage_live.py)
MAX_STATE_BYTES = 512 << 10    # §2.1 (R3-n2): past this the state is not kept and the source is `truncated`
MAX_SESSIONS = 256             # tracked sessions per source; a 257th makes the source `truncated`
MAX_ID = 64                    # a session id, message id or source id the meter keeps; longer ones are not kept
MAX_CURSOR = 512               # an opaque cursor the meter keeps; a longer one is not kept (`truncated`)
MAX_VERSION = 32
MAX_HARNESS = U.MAX_SOURCE - len("harness:")  # the sample's harness.name: its R1 source is "harness:<name>"
MAX_EPOCH = 64
MAX_COUNT = U.MAX_COUNT

TYPES = ("assistant", "compaction")
STATES = ("live", "final", "server_gone")
PROMPT_STATES = ("unsent", "posting", "posted")
SOURCE_KINDS = ("run", "session")
CATEGORIES = U.CATEGORIES
NAMED = U.NAMED
NO_MODEL: tuple[str | None, str | None, str | None] = (None, None, None)
ModelKey = tuple[str | None, str | None, str | None]  # (provider, model, effort)


class MeterError(Exception):
    """A request the meter needed failed: no sample was taken."""


def _iso_ms(ts: float | None = None) -> str:
    moment = datetime.fromtimestamp(time.time() if ts is None else ts, UTC)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z"


def _zeros() -> dict[str, int]:
    return dict.fromkeys(CATEGORIES, 0)


def _add(into: dict[str, int], tokens: Mapping[str, int]) -> None:
    for cat in CATEGORIES:
        into[cat] = min(into.get(cat, 0) + int(tokens.get(cat, 0)), U.MAX_TOKENS)


def number(value: Any) -> float | None:
    """A non-negative finite number as a float, or None."""
    if isinstance(value, bool) or not isinstance(value, int | float) or value != value or value < 0:
        return None
    return float(value)


def _empty_type() -> dict[str, Any]:
    # cursor: the opaque cursor of the page that holds the next message to count (None: the first ascending page);
    # anchor: the id of the message that cursor follows (2.0.18 returns an empty page once it is gone);
    # last/last_created: the last message passed, skipped when its page is read again; floor: after a revert deleted
    # it, messages created at or before this time were passed already and are skipped; n: messages counted;
    # held: counting stopped at a message still in progress; more: a full page was read, so more may follow;
    # by_model: [[provider, model, effort, {category: tokens}], ...], at most U.MAX_EFFECTIVE; cost: their cost.
    return {"cursor": None, "anchor": None, "last": None, "last_created": None, "floor": None, "n": 0,
            "held": False, "more": False, "by_model": [], "cost": 0.0}


def _empty_session() -> dict[str, Any]:
    return {"hw": _zeros(), "hw_cost": 0.0, "full": True, "model": None, "fork_after": None, "pending": False,
            "breached": False, "types": {t: _empty_type() for t in TYPES}}


def _empty_state() -> dict[str, Any]:
    return {"schema": STATE_SCHEMA, "truncated": False, "integrity": 0, "steps": 0, "compactions": 0, "retries": 0,
            "d_min_ms": None, "max_step": dict.fromkeys(NAMED, 0), "sessions": {},
            "progress": None}  # the run's progress digest (aew.harness.progress), when the meter keeps one


def _is_count(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v


def _is_num(v: Any) -> bool:
    return number(v) is not None


def _is_opt_str(v: Any, limit: int) -> bool:
    return v is None or (isinstance(v, str) and len(v) <= limit)


def _valid_type(t: Any) -> bool:
    if not isinstance(t, dict) or set(t) != set(_empty_type()):
        return False
    if not (_is_opt_str(t["cursor"], MAX_CURSOR) and _is_opt_str(t["anchor"], MAX_ID)
            and _is_opt_str(t["last"], MAX_ID) and _is_count(t["n"]) and _is_num(t["cost"])
            and isinstance(t["held"], bool) and isinstance(t["more"], bool)
            and all(v is None or _is_num(v) for v in (t["last_created"], t["floor"]))
            and isinstance(t["by_model"], list) and len(t["by_model"]) <= U.MAX_EFFECTIVE):
        return False
    return all(isinstance(e, list) and len(e) == 4 and all(_is_opt_str(x, U.MAX_MODEL) for x in e[:3])
               and _valid_tokens(e[3]) for e in t["by_model"])


def _valid_tokens(tokens: Any) -> bool:
    return isinstance(tokens, dict) and set(tokens) == set(CATEGORIES) and all(_is_count(v) for v in tokens.values())


def _valid_session(s: Any) -> bool:
    if not isinstance(s, dict) or set(s) != set(_empty_session()):
        return False
    model = s["model"]
    return (_valid_tokens(s["hw"]) and _is_num(s["hw_cost"]) and isinstance(s["full"], bool)
            and isinstance(s["pending"], bool) and isinstance(s["breached"], bool)
            and (s["fork_after"] is None or _is_num(s["fork_after"]))
            and (model is None or (isinstance(model, list) and len(model) == 2
                                   and all(_is_opt_str(x, U.MAX_MODEL) for x in model)))
            and isinstance(s["types"], dict) and set(s["types"]) == set(TYPES)
            and all(_valid_type(s["types"][t]) for t in TYPES))


def _valid_state(state: Any) -> bool:
    """The persisted state's whole shape: a file the meter did not write as it writes it is not trusted (m3)."""
    if not isinstance(state, dict) or set(state) != set(_empty_state()) or state["schema"] != STATE_SCHEMA:
        return False
    sessions = state["sessions"]
    max_step = state["max_step"]
    return (isinstance(state["truncated"], bool)
            and all(_is_count(state[k]) for k in ("integrity", "steps", "compactions", "retries"))
            and (state["d_min_ms"] is None or _is_num(state["d_min_ms"]))
            and isinstance(max_step, dict) and set(max_step) == set(NAMED)
            and all(_is_count(v) for v in max_step.values())
            and isinstance(sessions, dict) and len(sessions) <= MAX_SESSIONS
            and all(isinstance(k, str) and len(k) <= MAX_ID and _valid_session(v) for k, v in sessions.items())
            and (state["progress"] is None or P.valid_state(state["progress"])))


# ---------------------------------------------------------------------- what a reader hands the meter


@dataclass(frozen=True)
class Totals:
    """A session's totals as its harness reports them: ``tokens`` as :func:`usage.normalize_tokens` reads them (a
    category not reported is not a count), its cost, the session's model, and, for a fork that copies its source's
    finished calls, the time from which its own calls start (epoch ms; copies made before it are never counted)."""

    tokens: Any
    cost: float | None = None
    model: ModelKey = NO_MODEL
    fork_after: float | None = None


@dataclass(frozen=True)
class Call:
    """One model call (``assistant``) or compaction (``compaction``) that ended: its tokens (as :class:`Totals`
    reads them), model, cost, creation and completion times (epoch ms), the retries it took, whether a compaction
    completed (a failed one is no compaction), and, for a model call, what the worker did in it (the progress digest's
    neutral record)."""

    kind: str
    tokens: Any
    model: ModelKey = NO_MODEL
    cost: float | None = None
    created_ms: float | None = None
    completed_ms: float | None = None
    retries: int = 0
    completed: bool = False
    observation: P.Observation | None = None


def tracked(state: dict[str, Any], sid: str) -> tuple[dict[str, Any] | None, bool]:
    """The session's state, and whether it is new; ``(None, False)`` past :data:`MAX_SESSIONS` (the source is then
    ``truncated``) or for an id the meter cannot keep."""
    if U.identifier(sid, MAX_ID) is None:
        state["truncated"] = True  # a session the meter cannot name cannot be tracked
        return None, False
    sessions: dict[str, Any] = state["sessions"]
    s = sessions.get(sid)
    if s is not None:
        return s, False
    if len(sessions) >= MAX_SESSIONS:
        state["truncated"] = True  # the 257th session
        return None, False
    s = sessions[sid] = _empty_session()
    return s, True


def observe_totals(state: dict[str, Any], s: dict[str, Any], totals: Totals) -> bool:
    """Raise the session's high-water marks; record a decrease (§2.4). Returns whether the totals moved up."""
    tokens, trust = U.normalize_tokens(totals.tokens)
    s["full"] = trust == "harness_reported"
    hw = s["hw"]
    down = any(tokens[c] < hw[c] for c in CATEGORIES)
    up = any(tokens[c] > hw[c] for c in CATEGORIES)
    if down:
        if s["pending"]:
            if not s["breached"]:  # one breach per persisting decrease, seen on two consecutive polls
                state["integrity"] = min(state["integrity"] + 1, MAX_COUNT)
                s["breached"] = True
        else:
            s["pending"] = True
    else:
        s["pending"] = s["breached"] = False
    for c in CATEGORIES:
        hw[c] = max(hw[c], tokens[c])
    cost = number(totals.cost)
    if cost is not None:
        s["hw_cost"] = max(float(s["hw_cost"]), cost)
    s["model"] = list(totals.model[:2]) if totals.model != NO_MODEL else None
    if totals.fork_after is not None:
        s["fork_after"] = float(totals.fork_after)
    return up


def copied(s: Mapping[str, Any], call: Call) -> bool:
    """A call a fork copied from its source session: created before the fork was, so it is not the fork's usage."""
    return s["fork_after"] is not None and (call.created_ms or 0.0) < float(s["fork_after"])


def count_call(state: dict[str, Any], st: dict[str, Any], call: Call, progress: P.Tracker | None) -> None:
    """Count one call that ended into its session's ``st`` (``s["types"][call.kind]``), and hand what the worker did
    in it to the run's progress digest."""
    tokens, trust = U.normalize_tokens(call.tokens)
    st["n"] = min(st["n"] + 1, MAX_COUNT)
    if call.kind == "assistant":
        state["steps"] = min(state["steps"] + 1, MAX_COUNT)
        if progress is not None and state["progress"] is not None and call.observation is not None:
            progress.record(state["progress"], call.observation)
        if call.retries > 0:
            state["retries"] = min(state["retries"] + call.retries, MAX_COUNT)
        if trust != "absent":  # a call that billed: its duration and its size (an aborted call carries none)
            created, completed = number(call.created_ms), number(call.completed_ms)
            if created is not None and completed is not None and completed >= created:
                d = completed - created
                state["d_min_ms"] = d if state["d_min_ms"] is None else min(float(state["d_min_ms"]), d)
            for c in NAMED:
                state["max_step"][c] = max(int(state["max_step"][c]), tokens[c])
    elif call.completed:
        state["compactions"] = min(state["compactions"] + 1, MAX_COUNT)
    key = call.model
    if key == NO_MODEL or trust == "absent":
        return  # no model (a failed compaction) or no usage: whatever it billed is in the totals (P1(b))
    cost = number(call.cost)
    if cost is not None:
        st["cost"] = float(st["cost"]) + cost
    for entry in st["by_model"]:
        if tuple(entry[:3]) == key:
            _add(entry[3], tokens)
            return
    if len(st["by_model"]) < U.MAX_EFFECTIVE:
        st["by_model"].append([*key, dict(tokens)])
    else:  # a ninth model in one session: its tokens price nothing (a partition with no model)
        for entry in st["by_model"]:
            if tuple(entry[:3]) == NO_MODEL:
                _add(entry[3], tokens)
                return
        st["by_model"][-1] = [*NO_MODEL, _merge(st["by_model"][-1][3], tokens)]


class Reader(Protocol):
    """What a meter reads: a harness adapter's source of usage.

    ``harness`` names the harness in the sample. ``ready()`` says whether there is anything to read yet (a run's meter
    exists before its server does). ``read(meter, state)`` reads the harness once into ``state``, a private copy of the
    meter's state, through :func:`tracked`, :func:`observe_totals` and :func:`count_call`, sets ``meter.server_version``
    once it is known, and returns the sessions in flight. Each request it makes takes ``meter.timeout()``, which raises
    :class:`MeterError` once the read must stop; a failed request raises :class:`MeterError` too. A read may be dropped
    (another commit came first), so it changes nothing but ``state`` and ``meter.server_version``. ``committed(state)``
    is told each state the meter commits."""

    @property
    def harness(self) -> str: ...

    def ready(self) -> bool: ...

    def read(self, meter: Meter, state: dict[str, Any]) -> set[str]: ...

    def committed(self, state: Mapping[str, Any]) -> None: ...


class Meter:
    """One source's live usage: a run's private server (``source.kind == "run"``) or an evaluator-owned server
    (``"session"``, its id the root session), read through its harness adapter's ``reader``. ``poll()`` takes one
    sample; ``final()`` the last one."""

    def __init__(self, reader: Reader, *, source: Mapping[str, str], version: str,
                 semantics_table: U.SemanticsTable, s_pot: int, k_assumed: int = 2,
                 state_path: Path, live_path: Path | None = None, request_timeout_s: float = 2.0,
                 clock: Callable[[], float] = time.monotonic, main_session: str | None = None,
                 pinned_model: ModelKey | None = None, progress: P.Tracker | None = None,
                 progress_path: Path | None = None) -> None:
        if U.identifier(reader.harness, MAX_HARNESS) is None:
            raise ValueError(f"a sample names its harness in at most {MAX_HARNESS} bytes with no whitespace, not "
                             f"{reader.harness!r}")
        kind, sid = source.get("kind"), source.get("id")
        if kind not in SOURCE_KINDS or U.identifier(sid, MAX_ID) is None:
            raise ValueError(f"a live usage source is {{kind: run|session, id}} with an id of at most {MAX_ID} "
                             f"bytes, not {dict(source)!r}")
        if isinstance(s_pot, bool) or not isinstance(s_pot, int) or s_pot < 1 \
                or isinstance(k_assumed, bool) or not isinstance(k_assumed, int) or k_assumed < 1:
            raise ValueError("s_pot and k_assumed are positive integers (the plan's A2 and A3)")
        self.reader = reader  # not ready until its harness is: a run's meter exists before its server does (L2)
        self.source = {"kind": str(kind), "id": str(sid)}
        self.version = str(version)
        self.semantics_table = semantics_table
        # ``{(provider, model): route}`` for a provider declared per route (``U.resolve_semantics``): bound once the
        # server's catalog is read, as the reader is. Unbound, such a provider's tokens read ``unknown``.
        self.routes: dict[tuple[str, str], str] = {}
        self.s_pot, self.k_assumed = s_pot, k_assumed
        self.state_path, self.live_path = Path(state_path), Path(live_path) if live_path is not None else None
        self.request_timeout_s = request_timeout_s
        self.clock = clock
        self.main_session = main_session
        # The model a remainder of the totals is priced on, only when preflight proved every model the server can
        # call pinned to it (M2). None: such a remainder is a partition with no model, which never prices.
        self.pinned = tuple(pinned_model) if pinned_model is not None else None
        self.server_version: str | None = None
        self.prompt_state: str | None = "unsent" if kind == "run" else None
        self.errors = 0
        self.last_error: str | None = None
        self.last_success: float | None = None  # self.clock() at the last successful poll
        # The lock guards the committed state and the published sample only, and is never held across a request
        # (PR #197 review, M1): a poll reads the server into a copy outside it, then commits under it if no other
        # commit came first (`_gen`). So set_prompt_state() and final() never wait on a poll's network I/O.
        self._lock = threading.RLock()
        self._ended = False
        self._gen = 0  # committed reads; a poll whose read started before another commit is dropped
        self._polls_cancelled = threading.Event()  # set by cancel_polls(): an in-flight poll stops at its next request
        self._read_ctx = threading.local()  # this thread's read: its deadline, and whether it is a cancellable poll
        # The run's progress digest (steering design §2): kept inside the meter's state, so a dropped read leaves no
        # trace in it and a restarted meter carries it forward; written beside the sample by the same poll.
        self.progress = progress
        self.progress_path = Path(progress_path) if progress_path is not None else None
        self.progress_errors = 0
        self._wake_owed = False  # a trigger whose digest write failed wakes with the next write that succeeds
        self.state = self._load_state()
        if progress is not None and self.state["progress"] is None:
            self.state["progress"] = P.empty_state(started_at=progress.clock())
        started = time.time()
        self.epoch = f"m-{secrets.token_hex(6)}:{_iso_ms(started)}"
        self.seq = -1
        self.observed_at = _iso_ms(started)
        self.sample: dict[str, Any] | None = None
        self._active: set[str] = set()

    # ------------------------------------------------------------------ state

    def _load_state(self) -> dict[str, Any]:
        """The persisted high-water state, read with the run directory's guards (no link followed, a regular file,
        at most 16 MiB). A missing file is a fresh meter; a file that is not this meter's state, in its whole shape, is
        not trusted: the source starts `truncated`, so it is unknown rather than counted from zero (m2, PR #186 m3)."""
        try:
            text = runlog._read_text(self.state_path)  # noqa: SLF001 - the run directory's guarded read
        except OSError:
            text = ""
        if text is None:
            return _empty_state()
        try:
            loaded = json.loads(text)
        except (ValueError, RecursionError):
            loaded = None
        if isinstance(loaded, dict) and "progress" not in loaded:
            loaded["progress"] = None  # a state written before the run's progress digest existed: still this meter's
        if not isinstance(loaded, dict) or not _valid_state(loaded):
            return {**_empty_state(), "truncated": True}
        return loaded

    def _persist(self, state: dict[str, Any]) -> None:
        text = json.dumps(state, sort_keys=True, separators=(",", ":"))
        if len(text.encode("utf-8")) > MAX_STATE_BYTES:
            state["truncated"] = True
            text = json.dumps({**_empty_state(), "truncated": True}, sort_keys=True, separators=(",", ":"))
        atomic_write(self.state_path, text)

    # ------------------------------------------------------------------ requests

    def timeout(self) -> float:
        """One request's timeout, for the reader: ``request_timeout_s``, cut to what is left of this read's deadline
        (``final()``'s budget), if any. A poll's read stops at its next request once polls are cancelled."""
        ctx = self._read_ctx
        if getattr(ctx, "cancellable", False) and self._polls_cancelled.is_set():
            raise MeterError("the poll was cancelled: the final sample is being taken")
        deadline = getattr(ctx, "deadline", None)
        if deadline is None:
            return self.request_timeout_s
        left = deadline - self.clock()
        if left <= 0:
            raise MeterError("the final sample's time budget ran out")
        return min(self.request_timeout_s, left)

    def cancel_polls(self) -> None:
        """Stop any poll in flight at its next request, and take no more: the run is ending (``final()`` follows)."""
        self._polls_cancelled.set()

    def _read(self, *, deadline: float | None, cancellable: bool) -> tuple[dict[str, Any], int, set[str]]:
        """Read the harness into a copy of the committed state, holding the lock only to take that copy."""
        with self._lock:
            base, gen = copy.deepcopy(self.state), self._gen
        ctx = self._read_ctx
        ctx.deadline, ctx.cancellable = deadline, cancellable
        try:
            active = set(self.reader.read(self, base))
            # What is changed now in the run's workspace (the progress digest), read here in the read phase and never
            # under the lock. Not in the final sample's budgeted read: a git read has no deadline of its own, and the
            # polls before it have read the workspace since the worker's last step.
            if self.progress is not None and base["progress"] is not None and deadline is None:
                self.progress.refresh_changed(base["progress"], busy=bool(active))
            return base, gen, active
        finally:
            ctx.deadline, ctx.cancellable = None, False

    # ------------------------------------------------------------------ the poll

    def poll(self) -> dict[str, Any] | None:
        """One sample. A failed request or write takes no sample: the last published one is returned, and its
        ``observed_at`` ages; before any sample is published that is ``None``, never a sample made up (PR #186 m2).
        A failed request or write is counted in ``errors``, never raised (a meter never ends the run, L2)."""
        if self._ended or not self.reader.ready() or self._polls_cancelled.is_set():
            return self.sample
        try:
            state, gen, active = self._read(deadline=None, cancellable=True)
        except MeterError as exc:
            with self._lock:
                if not self._polls_cancelled.is_set():  # a cancelled poll is the run ending, not a failure
                    self.errors += 1
                    self.last_error = str(exc)[:300]
                return self.sample
        observed = _iso_ms()
        with self._lock:
            # Overtaken: final() or another poll committed a newer read. Or cancelled: once cancel_polls() has run, no
            # poll commits, so final()'s own read starts from the newest committed state and nothing is written after
            # terminate(), even when final()'s write failed and `_ended` is still false (PR #197 review, N1).
            if self._ended or gen != self._gen or self._polls_cancelled.is_set():
                return self.sample
            try:
                sample = self._publish("live", state=state, observed_at=observed, active=active)
            except OSError as exc:
                self.errors += 1
                self.last_error = f"write: {exc}"[:300]
                return self.sample
            self.last_success = self.clock()
            return sample

    def final(self, budget_s: float | None = None) -> dict[str, Any]:
        """The final sample: ``final`` after a successful last poll, else ``server_gone`` with the last figures.
        A failed write raises ``OSError`` and ends nothing: ``final()`` can be called again (PR #186 m4).
        ``budget_s`` bounds the last poll's requests in all (the adapter's share of ``TERMINATE_S``, plan v4 §4.2); a
        poll that runs out of it is a failed poll. It never waits for a poll in flight: polls are cancelled, its own
        read runs beside them, and a poll that has not committed by then never does. One that committed before the
        cancel is kept: ``server_gone`` publishes the committed state as it is at the final commit, never an older
        copy, so the figure and the persisted high-water marks never go down (plan v4 §2.4; PR #197 review, N1)."""
        with self._lock:
            if self._ended and self.sample is not None:
                return self.sample
            ready, prompt_state = self.reader.ready(), self.prompt_state
        self.cancel_polls()
        run_state = "server_gone"
        # None: publish the committed state, observed_at and in-flight set as they are under the commit's lock.
        state: dict[str, Any] | None = None
        observed: str | None = None
        active: set[str] | None = None
        if ready:
            deadline = None if budget_s is None else self.clock() + budget_s
            try:
                state, _gen, active = self._read(deadline=deadline, cancellable=False)
                observed, run_state = _iso_ms(), "final"
            except MeterError as exc:
                with self._lock:
                    self.errors += 1
                    self.last_error = str(exc)[:300]
        elif prompt_state == "unsent":
            run_state = "final"  # no server was started: nothing could have been spent (never launched)
        with self._lock:
            if self._ended and self.sample is not None:
                return self.sample
            sample = self._publish(run_state, state=state, observed_at=observed, active=active)
            if run_state == "final" and ready:
                self.last_success = self.clock()
            self._ended = True
            return sample

    def set_prompt_state(self, prompt_state: str) -> None:
        """A run's prompt state, written at once with the next ``seq`` (M6, R2-m3). A failed write raises and leaves
        the prompt state as it was: the launch refuses before its server starts (R3-m3)."""
        if self.source["kind"] != "run":
            raise ValueError("only a run source has a prompt state")
        if prompt_state not in PROMPT_STATES:
            raise ValueError(f"a prompt state is one of {PROMPT_STATES}, not {prompt_state!r}")
        with self._lock:
            previous, self.prompt_state = self.prompt_state, prompt_state
            try:
                self._publish(self.sample["state"] if self.sample is not None else "live")
            except BaseException:
                self.prompt_state = previous  # memory never runs ahead of the file (PR #186 m4)
                raise

    # ------------------------------------------------------------------ the sample

    def _publish(self, run_state: str, *, state: dict[str, Any] | None = None, observed_at: str | None = None,
                 active: set[str] | None = None) -> dict[str, Any]:
        """Persist the state, then write the sample with the next ``seq``, under the lock (file writes only, never a
        request). Nothing in memory changes unless both writes succeed, so a failed write is retried from where it was
        and a ``seq`` is never reused. A new ``state`` (a read) is a commit: it advances ``_gen``."""
        new_read = state is not None
        state = self.state if state is None else state
        observed = self.observed_at if observed_at is None else observed_at
        active = self._active if active is None else active
        fired: list[str] = []
        if self.progress is not None and state["progress"] is not None:
            # A private copy: memory changes only once both writes succeed, as for the rest of the state.
            state = {**state, "progress": copy.deepcopy(state["progress"])}
            fired = self.progress.advance(state["progress"], run_state=run_state, active=bool(active),
                                          prompt_posted=self.prompt_state in (None, "posted"))
        self._persist(state)  # first: a state past its cap marks the source truncated in this very sample
        held = self.observed_at, self._active
        self.observed_at, self._active = observed, active
        try:
            sample = self._build(state, run_state, self.seq + 1)
        finally:
            self.observed_at, self._active = held
        if self.live_path is not None:
            runlog.write_live(self.live_path, sample)  # the live file's only writer (F25 L2, R2-m3)
        self.state, self.observed_at, self._active = state, observed, active
        self.seq, self.sample = self.seq + 1, sample
        if new_read:
            self._gen += 1
        self.reader.committed(state)
        self._write_progress(state, run_state, active, sample, fired)
        return sample

    def _write_progress(self, state: dict[str, Any], run_state: str, active: set[str], sample: Mapping[str, Any],
                        fired: list[str]) -> None:
        """The progress digest, after the sample. A failed write is counted and costs no sample: the digest is
        rewritten at the next poll, and a trigger it carried is still in its ``triggers``."""
        if self.progress is None or self.progress_path is None or state["progress"] is None:
            return
        digest = self.progress.digest(state["progress"], run_state=run_state, active=bool(active),
                                      steps=int(state["steps"]), tokens=sample.get("tokens"),
                                      observed_at=str(sample.get("observed_at")))
        woke = bool(fired) or self._wake_owed
        try:
            runlog.write_progress(self.progress_path, digest, woke=woke)
        except OSError as exc:
            self.progress_errors += 1
            self.last_error = f"progress write: {exc}"[:300]
            self._wake_owed = woke
            return  # nobody was shown this digest: since_last_wake still counts from the last one written
        self._wake_owed = False
        if woke:  # what the digest showed with this wake is what the next one counts from (persisted next poll)
            self.progress.mark_woken(state["progress"], steps=int(state["steps"]))

    def _build(self, state: dict[str, Any], run_state: str, seq: int) -> dict[str, Any]:
        effective: list[dict[str, Any]] = []
        partitions: dict[tuple[str | None, str | None], dict[str, int]] = {}
        total, foreign = _zeros(), _zeros()
        cost = 0.0
        full = True

        def to(key: tuple[str | None, str | None, str | None], tokens: Mapping[str, int]) -> None:
            if not any(tokens.values()):
                return
            _add(partitions.setdefault((key[0], key[1]), _zeros()), tokens)
            if key != NO_MODEL:
                entry = {"provider": key[0], "model": key[1], "effort": key[2]}
                if entry not in effective:
                    effective.append(entry)

        for sid, s in sorted(state["sessions"].items()):
            full = full and bool(s.get("full", True))
            counted = _zeros()
            counted_cost = 0.0
            for kind in TYPES:
                st = s["types"][kind]
                counted_cost += float(st["cost"])
                for entry in st["by_model"]:
                    _add(counted, entry[3])
            figure = {c: max(int(s["hw"][c]), counted[c]) for c in CATEGORIES}
            for kind in TYPES:
                for entry in s["types"][kind]["by_model"]:
                    to(tuple(entry[:3]), entry[3])  # type: ignore[arg-type]
            remainder = {c: figure[c] - counted[c] for c in CATEGORIES}
            if any(remainder.values()):
                to(self._remainder_model(s), remainder)
            _add(total, figure)
            if self.main_session is not None and sid != self.main_session:
                _add(foreign, figure)
            cost += max(float(s["hw_cost"]), counted_cost)
        providers = [(p, m) for (p, m) in partitions if p is not None]
        version = self.server_version if self.server_version == self.version else None
        semantics = U.resolve_semantics(self.semantics_table, version, providers, self.routes)
        record = U.normalize({"tokens": total, "cost": round(cost, 9)}, None, effective, semantics,
                             source=f"harness:{self.reader.harness}", truncated=bool(state.get("truncated")),
                             tokens_by_model=[{"provider": p, "model": m, "tokens": t}
                                              for (p, m), t in partitions.items()] or None)
        d_min = state.get("d_min_ms")
        sample: dict[str, Any] = {
            "schema": SCHEMA, "source": dict(self.source),
            "harness": {"name": self.reader.harness,
                        "version": self.server_version or U.identifier(self.version, MAX_VERSION) or "unknown"},
            "epoch": self.epoch, "seq": seq, "observed_at": self.observed_at, "state": run_state,
            "s_pot": self.s_pot, "k_assumed": self.k_assumed,
            "sessions": len(state["sessions"]), "truncated": bool(state.get("truncated")),
            "in_flight": len(self._active), "steps": int(state["steps"]), "compactions": int(state["compactions"]),
            "retries": int(state["retries"]),
            "d_min_s": None if d_min is None else round(float(d_min) / 1000.0, 3),
            "max_step_tokens": {c: int(state["max_step"][c]) for c in NAMED},
            "integrity_pending": sum(1 for s in state["sessions"].values() if s.get("pending")),
            "integrity": int(state["integrity"]),
            "foreign_tokens": foreign if self.main_session is not None else None,
        }
        if self.source["kind"] == "run":
            sample["prompt_state"] = self.prompt_state
        for field in ("effective", "effective_truncated", "tokens_by_model", "token_semantics", "tokens",
                      "tokens_trust", "provider_cost_usd", "provider_cost_trust"):
            sample[field] = record[field]
        if not full and sample["tokens_trust"] == "harness_reported":
            sample["tokens_trust"] = "partial"  # some session's totals lacked a category: their zeros are not counts
        if U.serialized_size(sample) > MAX_SAMPLE_BYTES:  # the partition is optional, the bound is not (as R1's)
            sample["tokens_by_model"] = None
        return sample

    def _remainder_model(self, s: Mapping[str, Any]) -> ModelKey:
        """Where a session's totals exceed its counted messages, the excess is priced on the pinned model, and only
        when the session's own model is that model (or unreported); otherwise it prices nothing (M2)."""
        if self.pinned is None or self.pinned == NO_MODEL:
            return NO_MODEL
        own = s.get("model")
        if own is not None and tuple(own) != self.pinned[:2]:
            return NO_MODEL
        return self.pinned  # type: ignore[return-value]


def _merge(a: Mapping[str, int], b: Mapping[str, int]) -> dict[str, int]:
    out = _zeros()
    _add(out, a)
    _add(out, b)
    return out


class PushReader:
    """A reader its adapter feeds: for a harness that pushes its usage as it goes, not a server the meter polls.

    The adapter tells it, from its own event thread: ``connect(version)`` once the harness is up, ``totals(session,
    Totals)`` whenever a session's totals are reported, ``call(session, Call)`` for each model call or compaction once
    it has ended (never one still in progress), and ``active(sessions)`` for the sessions in flight. Each poll counts
    the calls pushed since the state's own cursor, in the order they were pushed (so the digest's last words and
    command are the latest), so a read the meter drops counts nothing, and the next read counts those calls again from
    the committed state. A call the meter has committed is forgotten, and at each commit so is everything pushed for a
    session the committed state cannot hold (past :data:`MAX_SESSIONS`, or an id it cannot keep): the source is
    ``truncated`` already.

    The cursor names this reader's epoch: a meter restarted with its persisted state and a new reader counts the new
    reader's calls from its first, and the calls the old reader had not committed are lost to the counted sums (the
    session's totals still cover them)."""

    def __init__(self, harness: str) -> None:
        self.harness = harness
        self._lock = threading.Lock()
        self._epoch = secrets.token_hex(6)
        self._version: str | None = None
        self._connected = False
        self._seq = 0  # the order calls were pushed in, across sessions
        self._totals: dict[str, Totals] = {}
        # (session, kind): (index of the first call kept, [(push order, call), ...])
        self._calls: dict[tuple[str, str], tuple[int, list[tuple[int, Call]]]] = {}
        self._active: set[str] = set()

    def connect(self, version: str | None) -> None:
        with self._lock:
            self._version, self._connected = version, True

    def totals(self, session: str, totals: Totals) -> None:
        with self._lock:
            self._totals[session] = totals

    def call(self, session: str, call: Call) -> None:
        if call.kind not in TYPES:
            raise ValueError(f"a call is one of {TYPES}, not {call.kind!r}")
        with self._lock:
            _first, calls = self._calls.setdefault((session, call.kind), (0, []))
            self._seq += 1
            calls.append((self._seq, call))

    def active(self, sessions: Iterable[str]) -> None:
        with self._lock:
            self._active = set(sessions)

    def ready(self) -> bool:
        with self._lock:
            return self._connected

    def _start(self, cursor: Any) -> int:
        """Where the state's cursor says this reader's counting resumes: past the calls it counted, or at this reader's
        first call when the cursor is another epoch's (or none)."""
        if isinstance(cursor, str) and cursor.startswith(self._epoch + ":"):
            n = cursor[len(self._epoch) + 1:]
            if n.isdigit():
                return int(n)
        return 0

    def read(self, meter: Meter, state: dict[str, Any]) -> set[str]:
        meter.timeout()  # a cancelled poll stops here, as a polled reader's request would
        with self._lock:
            version, active = self._version, set(self._active)
            totals = dict(self._totals)
            calls = {key: (first, list(log)) for key, (first, log) in self._calls.items()}
        if meter.server_version is None and version is not None:
            meter.server_version = U.identifier(version, MAX_VERSION) or "unknown"
        pending: list[tuple[int, dict[str, Any], dict[str, Any], Call]] = []
        for sid in sorted(set(totals) | {sid for sid, _ in calls}):
            s, _new = tracked(state, sid)
            if s is None:
                continue
            if sid in totals:
                observe_totals(state, s, totals[sid])
            for kind in TYPES:
                first, log = calls.get((sid, kind), (0, []))
                st = s["types"][kind]
                start = max(self._start(st["cursor"]), first)
                pending += [(seq, s, st, call) for seq, call in log[start - first:]]
                st["cursor"] = f"{self._epoch}:{first + len(log)}"
        for _seq, s, st, call in sorted(pending, key=lambda item: item[0]):
            if not copied(s, call):
                count_call(state, st, call, meter.progress)
        return active

    def committed(self, state: Mapping[str, Any]) -> None:
        """Forget the calls the committed state has counted, and what was pushed for a session it can never hold, once
        a read has met such a session (the state is ``truncated``). Only a committed state decides that: its sessions
        only grow, so one it cannot hold now it never will."""
        sessions = state.get("sessions") or {}
        full = len(sessions) >= MAX_SESSIONS

        def never(sid: str) -> bool:  # a read met it and could not track it: the source is truncated already
            return bool(state.get("truncated")) and sid not in sessions and (full or U.identifier(sid, MAX_ID) is None)

        with self._lock:
            for sid in [sid for sid in self._totals if never(sid)]:
                del self._totals[sid]
            for (sid, kind), (first, log) in list(self._calls.items()):
                s = sessions.get(sid)
                if s is None:
                    if never(sid):
                        del self._calls[(sid, kind)]
                    continue
                done = self._start(s["types"][kind]["cursor"])
                if done > first:
                    self._calls[(sid, kind)] = (done, log[done - first:])
