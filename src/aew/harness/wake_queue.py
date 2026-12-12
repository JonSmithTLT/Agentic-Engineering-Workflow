"""The Lead's wake queue (steering design r4 §1, §2, §5; steering PR 2): how a run's news reaches an idle Lead.

The Lead ends its turn after a dispatch, and the Lead broker posts a **wake** into its session on a real event. This
module owns everything about that except the post itself, which is a harness's (:class:`Poster`).

- **Durable.** ``local/lead-wakes.json`` holds the one outstanding wake and each watched run's mark. It is written
  before a post, so a broker that starts again neither loses a wake nor posts one twice: a wake recorded as ``posting``
  is first looked for in the session (:meth:`Poster.landed`), and posted only if it is not there.
- **At most one undelivered wake.** A trigger that arrives while a wake is ``pending`` is merged into it, so a burst of
  events costs one turn. While a wake is ``posted`` and not yet delivered, nothing new is gathered: the triggers stay in
  the runs' digests until it lands.
- **No stale wakes.** A wake is checked when it is gathered and again immediately before the post, because input the
  harness has admitted can't be withdrawn. ``progress.holds`` is the rule for what a digest detects; this module adds
  the rest: a ``quiet`` wake gives way to any other wake for that run, and a ``run_ended`` wake to a later attempt of
  the same Ticket and role. What fails is dropped. A stale run trigger is named in the next wake's ``since_last_wake``
  (the queue's ``folded``), except a ``run_ended``, whose end the Lead already has or a later attempt replaced; a loop
  stop that moved on, or that another wake told, is named nowhere.
- **`dropped` counts withheld reasons, not lost events.** The queue's file and its status hold ``dropped``: how many
  reasons the check before a post took out of a wake (each stale run trigger, and each loop stop dropped as above),
  since the file was made. It is never reset. Nothing it counts was an event the Lead still needed: each was already
  told, superseded or no longer true.
- **An ended run is told once.** Its invocation stays active until the Lead accepts or cancels it, so its mark stays
  too, recording that the end was told (``ended_told``), and goes once the run is no longer its invocation's live one.
  An end the Lead already has is no wake: its own wait returned it (``runlog.end_returned``: the typed wait, or a
  shell wait its broker relayed; the operator's wait at a terminal doesn't count), or the Lead closed the invocation.
  An invocation AEW closed on its own (:func:`closed_by_aew`) did not tell the Lead, so its run's end still wakes it.
  A run that reads as ended and then goes on, as a stalled heartbeat does, is watched again.
- **The broker's own mark.** Each run's mark is the newest trigger the Lead has been shown by a wake or by a wait
  (``runlog.read_returned``: a post moves that mark too, so neither repeats the other), with the absolute counts
  ``since_last_wake`` is computed from. ``told_outside`` settles what the digest alone cannot: a path reverted and then
  written outside the scope again wakes the Lead again (steering PR 1's stated limit).
- **`quiet` is the backstop.** A live run with no wake for ``quiet_s`` wakes the Lead, and the digest shows whether it
  still moves. A wake of any kind for that run restarts its clock.
- **The steering loop's stop, `loop_waiting`** (A-58 ``CL-R07``). A stop the loop recorded (``loop.json``: anything
  but idle, and but the Lead's own step, ``CONFIRMATION_UNAVAILABLE``: ``steering_loop.LEADS_OWN_STEP``) waits on
  the Lead's judgment, and belongs to no run, so it rides in the wake's own ``loop`` slot beside ``runs``. It **still
  holds** while ``loop.json`` shows the same occurrence of the stop for the current Lead generation. A Lead call does
  not clear it: only ``status`` and the steering view show the loop's stop, so a stop that arose during the Lead's
  turn would otherwise be lost after its next call (review of E228's PR, M1). It is **told once** per occurrence,
  keyed by the generation, the stop's condition (``steering_loop.condition_key``) and the loop's occurrence number
  (``SteeringLoop._occurrence``). A Lead that is woken, reads and ends its turn is not woken again for the same stop;
  the loop acting on its subject and stopping there again is a new occurrence.
- **A run the loop takes in itself** is not the Lead's: under Run, a ``run_ended`` whose Ticket the loop will advance
  by a step whose guard ingests the run (``SteeringLoop.will_ingest``) does not wake (CL-R07). If that step stops,
  the loop's stop does.

**Text in a wake grants nothing.** The header says it is not the operator, and vouches only for AEW's own text. What a
wake quotes (a command, a file name, the worker's last message) sits in the JSON, where it is framed as data.
Verified coordination bodies additionally have escaped readable data frames; per-run lines hold only AEW's values.
"""

from __future__ import annotations

import json
import logging
import re
import time
import uuid
from collections.abc import Callable, Collection, Mapping
from contextlib import AbstractContextManager, nullcontext, suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NamedTuple, Protocol

from aew.harness import contract as K
from aew.harness import progress as P
from aew.harness import runlog
from aew.util import atomic_write, unlink_with_retry

WAKES_REL = "local/lead-wakes.json"
SERVING_REL = "local/lead-wakes.serving"  # the generation whose broker posts wakes (the Lead's fallback reads it)
SCHEMA = "aew/lead-wakes/v1"
HEADER = "AEW wake (not the operator)"
PENDING, POSTING, POSTED = "pending", "posting", "posted"
# What a harness says of a wake it was given.
WAITING, DELIVERED, UNKNOWN, UNAVAILABLE = "waiting", "delivered", "unknown", "unavailable"
SESSION_GONE = "session_gone"
# ADR-0009, bounded uncertain wake recovery (2026-11-11, M1): local liveness bound, not an admission guarantee.
# At expiry news can be repeated; no consumed/posted fact is invented. One deadline survives read/new/restart.
UNCERTAIN_HOLD_S = 60.0
COUNT_KEYS = ("steps", "files", "commands", "tests")
# Under a checkpoint whose summary this wake changed (the scrub) or could not vouch for (its digest).
SUMMARY_REDACTED = "(part of this summary was redacted in this wake; its record holds it whole)"
SUMMARY_WITHHELD = "summary withheld: record no longer matches its digest"
OFF_SWITCH = '`lead.push_wake: "off"` in the execution policy'
NO_WAKE_LINE = "Lead wakes: none post on this route, so the Lead waits with `harness_wait`"


class PostRejected(Exception):
    """An explicit transport rejection that guarantees the input was not admitted (not a timeout/unknown read)."""


class Poster(Protocol):
    """A harness's way into the session the operator talks to (the `push_wake` feature's capabilities)."""

    def busy(self) -> bool:
        """Whether a turn is running in the session: a wake is held until it is not."""
        ...

    def post(self, wake_id: str, text: str) -> str:
        """Admit the wake as input that starts the session's next turn, and say which session it went to."""
        ...

    def landed(self, wake_id: str) -> str:
        """``waiting`` (admitted, its turn has not started), ``delivered``, or ``unknown`` (this session does not know
        it: it was never admitted, or the Lead has resumed in a new session)."""
        ...

    def new_id(self) -> str:
        """A wake's id, in the form the harness's input takes."""
        ...

    def session(self) -> str | None: ...
    def busy_in(self, session: str) -> bool: ...
    def post_to(self, session: str, wake_id: str, text: str) -> str: ...
    def landed_in(self, session: str, wake_id: str) -> str: ...


class Watched(NamedTuple):
    """A run the queue watches: the live run of an active invocation."""

    run: str
    work_unit: Any
    role: Any
    launched_at: Any


def live_runs(state: Mapping[str, Any]) -> list[Watched]:
    """The run each active invocation is on, from the control state."""
    out: list[Watched] = []
    for inv in (state.get("invocations") or {}).values():
        runs = inv.get("runs") or []
        if inv.get("status") == "active" and runs:
            last = runs[-1]
            out.append(Watched(last["run"], inv.get("work_unit"), inv.get("role"), last.get("launched_at")))
    return out


def closed_by_aew(state: Mapping[str, Any]) -> set[str]:
    """The runs whose invocation AEW closed, not the Lead: a child of a queue lease's custodian (the post-integration
    verifier) is closed with its custodian, which the engine itself ends when its worker is gone (``queue_ops.sync``).
    The Lead learns of such an end only from a wake."""
    invocations = state.get("invocations") or {}
    out: set[str] = set()
    for inv in invocations.values():
        custodian = invocations.get(inv.get("custodian")) if isinstance(inv.get("custodian"), str) else None
        if inv.get("status") != "active" and custodian is not None and custodian.get("status") != "active":
            out.update(r["run"] for r in inv.get("runs") or [] if isinstance(r, Mapping) and r.get("run"))
    return out


def mark_serving(aew_root: Path, generation: int) -> None:
    """This generation's broker posts wakes. Liveness is the broker's record: a crash leaves this file, and the record
    says the broker is gone."""
    path = Path(aew_root) / SERVING_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, str(int(generation)))


def clear_serving(aew_root: Path, generation: int) -> None:
    """This generation's broker no longer posts. A later generation's mark is that broker's, and stays."""
    try:
        marked = serving(aew_root)
    except PermissionError:
        return  # an unreadable mark could belong to a newer broker
    if marked == generation:  # a reader holding the mark refuses a removal on Windows: wait it out, as a replace does
        unlink_with_retry(Path(aew_root) / SERVING_REL)


def serving(aew_root: Path) -> int | None:
    """The generation whose broker posts wakes, or None if there is no valid mark."""
    from aew.engine.store import read_replaced

    path = Path(aew_root) / SERVING_REL
    try:
        return int(read_replaced(path))
    except PermissionError as exc:
        logging.getLogger(__name__).warning("broker_serving_unreadable: errno=%s winerror=%s",
                                           exc.errno, getattr(exc, "winerror", None))
        raise
    except (OSError, ValueError):
        return None


def broker_posts(aew_root: Path, generation: int) -> bool | None:
    """Whether this generation's broker is live and posts wakes: its mark, and its liveness record's verdict at the
    observation's start. A slow file/process check must not age the snapshot it just sampled."""
    from aew.harness import broker_liveness
    from aew.harness.lead_broker import POLL_S

    observed_at = time.time()  # judge this snapshot at observation, not after potentially slow file/process checks
    try:
        if serving(aew_root) != generation:
            return False
    except PermissionError:
        return None
    record = broker_liveness.read(aew_root)
    if isinstance(record, broker_liveness.Unreadable):
        return None
    return (record is not None and record.get("generation") == generation
            and broker_liveness.judge(record, generation=generation, poll_s=POLL_S, now=observed_at) is None)


def some_broker_posts(aew_root: Path) -> bool | None:
    """Whether the generation that marked itself is live and posts wakes, from files alone: a wait's own results read no
    state, since the broker's wait calls that code on every observation."""
    try:
        generation = serving(aew_root)
    except PermissionError:
        return None
    return generation is not None and broker_posts(aew_root, generation)


def _empty() -> dict[str, Any]:
    return {"schema": SCHEMA, "wake": None, "marks": {}, "folded": {}, "last_posted": None, "last_delivered": None,
            "last_failure": None, "dropped": 0, "loop": None}


def read(aew_root: Path) -> dict[str, Any] | None:
    """The queue's file, or None: missing, unreadable, or not this module's. The queue then starts empty: the runs'
    returned marks stop it repeating what the Lead has seen, and the worst case is one more wake."""
    from aew.engine.store import MISSING_MID_REPLACE, replace_pending, retry_lock_free

    path = Path(aew_root) / WAKES_REL
    try:
        doc = json.loads(retry_lock_free(path.read_bytes, also=MISSING_MID_REPLACE,
                                        missing_when=lambda: replace_pending(path)))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        return None
    return {**_empty(), **doc}


def posted_messages(aew_root: Path, generation: int) -> set[str]:
    """Confirmed generation-local admissions only. Missing, old or malformed local state suppresses nothing."""
    from aew.harness import told_messages

    doc = read(aew_root) or {}
    return told_messages.ids({"generation": doc.get("generation"), "messages": doc.get("posted_messages")}, generation)


def status(aew_root: Path, *, generation: int | None = None, off: bool = False) -> dict[str, Any] | None:
    """What the operator's status line shows (steering design §1), or None for an empty enabled route: the
    outstanding wake, the last posted and the last delivered, the runs being watched, and whether the broker posts
    wakes now (for ``generation``, the current Lead's). With wakes ``off`` nothing runs this queue, so what it last held
    is stale: only that they are off."""
    if off:
        return {"off": True}
    doc = read(aew_root)
    if doc is None:
        return None
    wake = doc["wake"]
    outstanding = None if wake is None else {k: wake.get(k) for k in ("id", "phase", "why")}
    if wake is not None and outstanding is not None and wake["phase"] == POSTING:
        outstanding["uncertain_until"] = float(wake.get("posting_at", wake["at"])) + UNCERTAIN_HOLD_S
    return {"outstanding": outstanding,
            "last_posted": doc["last_posted"], "last_delivered": doc["last_delivered"],
            "last_failure": doc["last_failure"], "dropped": doc["dropped"],
            "watching": sorted(run for run, mark in doc["marks"].items() if not mark.get("ended_told")),
            "broker_posting": generation is not None and broker_posts(aew_root, generation)}


def render(status_: Mapping[str, Any]) -> list[str]:
    """The status line, as text: one for the session, and one more for a wake still outstanding, so a wake that never
    lands is visible."""
    if status_.get("off"):
        return [f"Lead wakes: off, by {OFF_SWITCH}"]
    if status_.get("posts_here") is False:
        return [NO_WAKE_LINE]
    last = status_.get("last_delivered") or status_.get("last_posted")
    said = "none posted yet"
    if last:
        said = (f"last {'delivered' if status_.get('last_delivered') else 'posted'} {last['id']} at {_when(last['at'])}"
                + (f" to session {last['session']}" if last.get("session") else ""))
    watching = status_.get("watching") or []
    posting = status_.get("broker_posting", False)
    posting = ("broker posting could not be checked" if posting is None else
               f"the broker posts them ({OFF_SWITCH} stops them)" if posting else f"{K.NO_BROKER} them")
    lines = [f"Lead wakes: watching {', '.join(watching) or 'no run'}; {said}; {posting}"]
    wake = status_.get("outstanding")
    if wake:
        lines.append(f"  ! outstanding wake {wake['id']}: {wake['phase']} ({', '.join(wake.get('why') or [])})")
        if "uncertain_until" in wake:
            lines.append(f"  ! admission uncertain; held until {_when(wake['uncertain_until'])} "
                         f"(at most {UNCERTAIN_HOLD_S:g}s); then retry news without marking receipt")
    failure = status_.get("last_failure")
    if failure:
        lines.append(f"  ! the last pass failed: {failure['why']}")
    return lines


def _when(at: Any) -> str:
    """A record's time as `aew status` shows times."""
    return datetime.fromtimestamp(float(at), UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


_REASON = re.compile(r"[A-Z][A-Z0-9_]*(?=:)")  # a loop stop message's reason code, after any subject it opens with


def plain_line(clean: Mapping[str, Any], by_run: Mapping[str, Collection[str]] | None = None) -> str:
    """One sentence of what the wake is about, for whoever reads the session: each ``why`` as the wake guide means it,
    with the runs it is about (``by_run``: each run's own reasons; without it, every run of the wake), the steering
    loop's stop as its subject, code and the reason code its message opens with, and the work items of its
    checkpoints. Only AEW's own values, read from the scrubbed shape: what a wake quotes stays in its JSON."""
    runs = sorted(clean.get("runs") or {})
    parts = []
    for why in clean.get("why") or []:
        if why == K.LOOP_WAITING and clean.get("loop"):
            loop = clean["loop"]
            # A Ticket's stop message opens with its subject: "T-0002: GATE_UNSATISFIED: ..."
            reason = _REASON.match(str(loop.get("message") or "").removeprefix(f"{loop.get('subject')}: "))
            part = "the steering loop stopped: " + " is ".join(
                str(v) for v in (loop.get("subject"), loop.get("code")) if v)
            parts.append(part + (f" ({reason.group()})" if reason else ""))
            continue
        guide = K.WAKE_GUIDE.get(why)
        if guide is None:
            continue
        about = [r for r in runs if by_run is None or why in by_run.get(r, ())]
        if why == K.OPERATOR_CHECKPOINT:
            about = [str(c.get("work_id")) for c in clean.get("checkpoints") or [] if c.get("work_id")]
        elif why == K.OPERATOR_ANSWER:
            about = [str(a.get("objective")) for a in clean.get("operator_answers") or [] if a.get("objective")]
        elif why == K.WORKER_MESSAGE:
            about = []
        parts.append(guide.means + (f" ({', '.join(about)})" if about else ""))
    if not parts:
        return "AEW has news for the Lead."
    sentence = "; ".join(parts)
    return " ".join((sentence[0].upper() + sentence[1:] + ".").split())


def body_of(text: str) -> dict[str, Any]:
    """A posted wake's JSON: its one line that opens with ``{``, under the header and the plain line (or, in a wake
    written before the plain line, right under the header)."""
    return json.loads(next(line for line in text.splitlines() if line.startswith("{")))


def wake_text(wake_id: str, shape: Mapping[str, Any], by_run: Mapping[str, Collection[str]] | None = None) -> str:
    """The wake as the Lead's session receives it: the fixed header, one plain sentence of what it is about
    (:func:`plain_line`), the JSON, and one line per run of AEW's own values (steering design §2). What it quotes is
    scrubbed as a wait's result is, here, the one way out of this module."""
    clean = K.scrub({"id": wake_id, **shape})
    raw = [item.get("summary") for item in shape.get("checkpoints") or []]
    shown = clean
    if clean.get("checkpoints"):  # a summary is posted once, as text below; its JSON keeps the SHA-256
        shown = {**clean, "checkpoints": [{k: v for k, v in item.items() if k != "summary"}
                                          for item in clean["checkpoints"]]}
    lines = [HEADER, plain_line(clean, by_run),
             json.dumps(shown, sort_keys=True, ensure_ascii=bool(clean.get("messages")))]
    for run, digest in sorted((clean.get("runs") or {}).items()):
        digest = digest or {}
        lines.append(f"- {run}: {digest.get('state', P.UNKNOWN)}, {digest.get('steps', P.UNKNOWN)} steps")
    loop = clean.get("loop")
    if loop:  # its code and subject are the loop's own values; its message stays in the JSON
        lines.append(f"- steering loop: stopped, {loop.get('code')} on {loop.get('subject')}")
    for item, before in zip(clean.get("checkpoints") or [], raw, strict=False):
        lines.append(f"- {item['work_id']} — {item['change']}. {item['next']}")
        if item.get("summary"):  # AEW's own, as its commit recorded it (``plan_summary``)
            lines.append(str(item["summary"]))
            if item["summary"] != before:
                lines.append(SUMMARY_REDACTED)
        elif item.get("summary_withheld"):
            lines.append(SUMMARY_WITHHELD)
    return "\n".join(lines)


class WakeQueue:
    """One Lead broker's wake queue. :meth:`tick` is one pass, and the broker calls it from one thread."""

    def __init__(self, aew_root: Path, *, poster: Poster, state: Callable[[], Mapping[str, Any]],
                  quiet_s: Callable[[], int], clock: Callable[[], float],
                  new_id: Callable[[], str] = lambda: f"wake_{uuid.uuid4().hex}",
                  generation: int | None = None, messages: Callable[[], dict[str, Any] | None] | None = None,
                  available: Callable[[set[str]], set[str]] | None = None,
                  current: Callable[[], bool] | None = None,
                  serial: Callable[[], AbstractContextManager[Any]] = nullcontext,
                  ended_result: Callable[[str], dict[str, Any]] | None = None,
                  verify: Callable[[dict[str, Any]], list[str]] | None = None,
                  loop_ingests: Callable[[Mapping[str, Any], str | None], bool] = lambda state, work_id: False,
                  checkpoint_start: int | None = None,
                  operator_waits: Callable[[Mapping[str, Any]], list[dict[str, Any]]] = lambda state: []) -> None:
        """``loop_ingests``: whether the steering loop will take in a Ticket's ended run itself
        (``SteeringLoop.will_ingest``): such a ``run_ended`` isn't the Lead's (A-58 ``CL-R07``). ``operator_waits``:
        the plans that wait on the operator now, each a checkpoint with its own ``key``
        (``Engine.plan_operator_waits``), posted once each where checkpoints are."""
        self.aew_root = Path(aew_root)
        self.poster, self.state, self.quiet_s, self.clock, self.new_id = poster, state, quiet_s, clock, new_id
        self.loop_ingests = loop_ingests
        self.doc = read(self.aew_root) or _empty()
        self.generation, self.message_source, self.available = generation, messages, available
        self.current, self.serial, self.ended_result = current, serial, ended_result
        self.verify = verify
        self.checkpoint_start = checkpoint_start
        self.operator_waits = operator_waits
        self._initialize_checkpoint_cursor()

    def _initialize_checkpoint_cursor(self) -> bool:
        """A failed write leaves the initial revision pending for the next tick."""
        if self.checkpoint_start is None or "checkpoint_revision" in self.doc:
            return True
        with self.serial():
            self.doc = read(self.aew_root) or _empty()
            if "checkpoint_revision" not in self.doc:
                self.doc["checkpoint_revision"] = self.checkpoint_start
                try:
                    self._save()
                except OSError:
                    self.doc.pop("checkpoint_revision")
                    return False
        return True

    # ---- one pass

    def tick(self) -> None:
        """Settle what was posted, gather what is new, and post when the Lead is idle."""
        if self.current is not None and not self.current():
            return
        if not self._initialize_checkpoint_cursor():
            return
        before = json.dumps(self.doc, sort_keys=True)  # ahead of the clear: a failure's going is a change to save
        self.doc["last_failure"] = None
        view = self._message_view()
        if view is not None:
            self._message_generation()
            if self.available is not None:
                self.doc["posted_messages"] = sorted(self.available(set(self.doc["posted_messages"])))
        settled = self._settle()  # not settled: a posted wake is still waiting to land, at most one undelivered wake
        state = self.state() if settled else {}
        live = live_runs(state)
        news = {w.run for w in live} | closed_by_aew(state)  # the runs whose end the Lead has not closed itself
        if settled:
            self._watch(live)
            self._gather(news)
            self._gather_messages(view)
            self._gather_loop(state)
            self._gather_operator_answers(state)
            self._gather_checkpoints(state)
            self._gather_operator_waits(state)
        if json.dumps(self.doc, sort_keys=True) != before:
            self._save()
        if settled and self.doc["wake"] is not None and not self.poster.busy():
            self._post(live, news, state)

    def failed(self, why: str) -> None:
        """A pass that failed: shown in the status line, and the next pass tries again. Without a post, ``posting``
        stays as it is: the next pass looks for it first."""
        self.doc["last_failure"] = {"at": self.clock(), "why": why}
        self._save()

    def _settle(self) -> bool:
        """Whether nothing is waiting to land. A wake recorded as ``posting`` may have been admitted by a broker that
        died in the post: it is looked for first, so it is never posted twice."""
        wake = self.doc["wake"]
        if wake is None or wake["phase"] == PENDING:
            return True
        if "selected_messages" in wake:
            return self._settle_messages(wake)
        landed = self.poster.landed(wake["id"])
        if landed == WAITING:
            if wake["phase"] == POSTING:
                self._posted(wake)
            return False
        if landed == DELIVERED:
            if wake["phase"] == POSTING:
                self._posted(wake)
            self._record_delivered_intake(wake)
            self.doc["last_delivered"] = {"id": wake["id"], "at": self.clock(), "why": wake["why"],
                                          "session": wake.get("session")}
            self.doc["wake"] = None
        else:  # never admitted, or a new session: it is still news, and the post's check decides that
            wake["phase"] = PENDING
        self._save()
        return True

    def _message_view(self) -> dict[str, Any] | None:
        return self.message_source() if self.message_source is not None else None

    def _message_generation(self) -> None:
        from aew.harness import told_messages

        if type(self.generation) is not int:
            raise ValueError("message wakes need their broker generation")
        if type(self.doc.get("generation")) is not int or self.doc["generation"] != self.generation:
            if self.doc.get("wake") is not None and any(
                    k in self.doc["wake"] for k in ("message_triggers", "selected_messages")):
                self.doc["wake"] = None
            self.doc["generation"] = self.generation
            self.doc["posted_messages"] = []
        else:
            self.doc["posted_messages"] = sorted(told_messages.ids(
                {"generation": self.generation, "messages": self.doc.get("posted_messages")}, self.generation))

    def _gather_messages(self, view: dict[str, Any] | None) -> None:
        if view is None or not view["awaiting_lead"]:
            return
        if self.doc["wake"] is None:
            self.doc["wake"] = {"id": self.new_id(), "phase": PENDING, "at": self.clock(), "why": [], "runs": {}}
        wake = self.doc["wake"]
        held = {t["message"]: t for t in wake.get("message_triggers", [])}
        for m in view["awaiting_lead"]:
            held[m["id"]] = {"why": K.WORKER_MESSAGE, "message": m["id"]}
        wake["message_triggers"] = list(held.values())
        wake["why"] = _ordered(wake)

    def _settle_messages(self, wake: dict[str, Any]) -> bool:
        landed = self.poster.landed_in(wake["session"], wake["id"])
        if landed == SESSION_GONE or (landed != DELIVERED and wake["phase"] == POSTING and
                self.clock() >= float(wake.get("posting_at", wake["at"])) + UNCERTAIN_HOLD_S):
            self.doc["wake"] = None  # bounded recovery; never mark the abandoned selection posted
            self._save()
            return True
        if landed == UNAVAILABLE:
            return False  # uncertain is not admission, absence or permission to allocate another post ID
        if landed == UNKNOWN:
            if wake["phase"] == POSTED:
                self.doc["wake"] = None  # admission was already confirmed; never retry it on a later missing read
                self._save()
                return True
            with self.serial():
                if self.current is not None and not self.current():
                    return False
                view = self._message_view()
                eligible = {m["id"] for m in (view or {}).get("awaiting_lead", [])}
                selected = set(wake["selected_messages"])
                if ((selected and (view is None or not selected <= eligible))
                        or self.poster.session() != wake["session"]):
                    return False  # absence from a read is not proof a timed-out request cannot still be admitted
                reasons = self._selection(wake)
                state = self.state()
                live = live_runs(state)
                checked = json.loads(json.dumps(wake))
                # Checked on a copy, to compare selections only: the held envelope loses nothing, so the queue's own
                # record of what a check dropped (its count, what it folded, an end it let go) stays as it was.
                before = json.loads(json.dumps({k: self.doc[k] for k in ("dropped", "folded", "marks")}))
                self._check(checked, live, {w.run for w in live} | closed_by_aew(state), state)
                self.doc.update(before)
                if reasons != self._selection(checked):
                    return False  # keep the immutable uncertain envelope; do not replace it with a new post ID
            # Retry the identical ID, target and bytes, not a newly selected envelope after a timeout.
            self._admit(wake)
            self._posted(wake)
            self._save()
            return False
        if landed not in (WAITING, DELIVERED):
            return False
        if wake["phase"] == POSTING:
            self._posted(wake)
        if landed == DELIVERED:
            self._record_delivered_intake(wake)
            self.doc["last_delivered"] = {"id": wake["id"], "at": self.clock(), "why": wake["why"],
                                           "session": wake["session"]}
            self.doc["wake"] = None
        self._save()
        return landed == DELIVERED

    def _record_delivered_intake(self, wake: Mapping[str, Any]) -> None:
        if wake.get("operator_answers"):
            delivered = {answer["decision"] for answer in wake["operator_answers"]}
            self.doc["posted_operator_answers"] = sorted(set(self.doc.get("posted_operator_answers") or []) | delivered)
        if "checkpoint_through" in wake:
            self.doc["checkpoint_revision"] = wake["checkpoint_through"]
        waits = {str(item["key"]) for item in wake.get("checkpoints") or [] if item.get("key")}
        if waits:
            self.doc["posted_plan_waits"] = sorted(set(self.doc.get("posted_plan_waits") or []) | waits)

    @staticmethod
    def _selection(wake: Mapping[str, Any]) -> str:
        keys = ("runs", "message_triggers", "loop", "loop_key", "operator_answers", "checkpoints", "checkpoint_through")
        return json.dumps({key: wake.get(key) for key in keys}, sort_keys=True)

    # ---- gathering

    def _watch(self, live: list[Watched]) -> None:
        marks = self.doc["marks"]
        current = {w.run for w in live}
        for run in [r for r, mark in marks.items() if mark.get("ended_told") and r not in current]:
            del marks[run]
        for w in live:
            marks.setdefault(w.run, {"work_unit": w.work_unit, "role": w.role, "launched_at": w.launched_at,
                                     "last_wake_at": self.clock(), "seq": 0, "told_outside": [],
                                     "counts": dict.fromkeys(COUNT_KEYS, 0)})

    def _dir(self, run: str) -> Path:
        return runlog.run_dir(self.aew_root, run)

    def _shown(self, run: str, mark: Mapping[str, Any]) -> int:
        """The newest trigger the Lead has been shown for ``run``, by a wake or by a wait."""
        seq = int(mark["seq"])
        with suppress(PermissionError):
            return max(seq, runlog.read_returned(self._dir(run)))
        return seq

    def _ended(self, run: str, mark: Mapping[str, Any]) -> bool:
        status_, _record = runlog.observed_status(self._dir(run))
        return not runlog.possibly_live(status_, mark.get("launched_at"))

    def _gather(self, news: set[str]) -> None:
        for run, mark in list(self.doc["marks"].items()):
            ended = self._ended(run, mark)
            if ended and run not in news:  # the Lead accepted, cancelled or replaced it: its end is no news to it
                del self.doc["marks"][run]
                continue
            if ended and runlog.end_returned(self._dir(run)):  # a wait already told the Lead
                mark["ended_told"] = True
            if mark.get("ended_told"):
                if ended:
                    continue
                del mark["ended_told"]  # its heartbeat came back: it never ended, so it is watched again
                runlog.forget_end_returned(self._dir(run))
            found: list[dict[str, Any]] = []
            newest = self._shown(run, mark)
            digest = runlog.read_progress(self._dir(run))
            if ended:
                found.append({"why": K.RUN_ENDED})
            else:
                fresh, newest = P.pending(digest, newest)
                found += fresh
                found += self._outside(digest, mark, fresh)
                if not found and self.clock() - float(mark["last_wake_at"]) >= self.quiet_s():
                    found.append({"why": K.QUIET})
            if found:
                self._merge(run, found, newest)

    @staticmethod
    def _outside(digest: Mapping[str, Any] | None, mark: dict[str, Any],
                 fresh: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Paths outside the scope now that the Lead was not told of. A path that left the list is forgotten, so writing
        it outside again is news, which the digest's once-per-path trigger cannot say."""
        outside = (digest or {}).get("out_of_scope")
        if not isinstance(outside, list):
            return []
        mark["told_outside"] = [p for p in mark["told_outside"] if p in outside]
        named = {t.get("path") for t in fresh if t.get("why") == K.OUT_OF_SCOPE}
        return [{"why": K.OUT_OF_SCOPE, "path": p} for p in outside if p not in mark["told_outside"] and p not in named]

    def _wake(self) -> dict[str, Any]:
        """The pending wake, a new one when there is none: at most one undelivered wake."""
        if self.doc["wake"] is None:
            self.doc["wake"] = {"id": self.new_id(), "phase": PENDING, "at": self.clock(), "why": [], "runs": {}}
        return self.doc["wake"]

    def _loop_stop(self, state: Mapping[str, Any]) -> dict[str, Any] | None:
        """The steering loop's recorded stop, when the current Lead generation's loop is stopped (A-58 ``CL-R07``):
        its code, subject, message and occurrence key. An idle loop, another generation's record, or none, is None; so
        is the Lead's own step, which nothing but the Lead acts on (``steering_loop.LEADS_OWN_STEP``)."""
        from aew.engine import steering as S
        from aew.harness.steering_loop import LEADS_OWN_STEP

        generation = (state.get("lead") or {}).get("generation")
        loop = S.loop_state(self.aew_root, generation=generation) if generation is not None else None
        stop = (loop or {}).get("stop")
        if (not loop or loop.get("status") != "stopped" or not stop or not stop.get("condition")
                or not stop.get("occurrence") or stop.get("code") in LEADS_OWN_STEP):
            return None
        return {"code": stop.get("code"), "subject": stop.get("subject"), "message": stop.get("message"),
                "key": f"{generation}:{stop['condition']}:{stop['occurrence']}"}

    def _gather_loop(self, state: Mapping[str, Any]) -> None:
        """A stopped loop's occurrence, put in the wake until a wake that tells it is posted. The occurrence is the
        loop's (``SteeringLoop._occurrence``: a new one when the loop acted on the stop's subject, or recorded another
        stop, in between), so a stop that clears and comes back is told again, between two passes or within one
        activation. The limit: one the loop records again after a different stop is told again too."""
        stop = self._loop_stop(state)
        if stop is None:
            self.doc["loop"] = None
            return
        mark = self.doc["loop"]
        if mark is None or mark["key"] != stop["key"]:
            mark = self.doc["loop"] = {"key": stop["key"], "told": None}
        if not mark["told"]:
            wake = self._wake()
            wake["loop"] = {k: stop[k] for k in ("code", "subject", "message")}
            wake["loop_key"] = stop["key"]
            wake["why"] = _ordered(wake)

    def _gather_operator_answers(self, state: Mapping[str, Any]) -> None:
        """Use committed decisions as stable occurrence identities. Answer text stays on the requirements record."""
        answered = [
            {"objective": objective, "question": question["id"], "decision": question["answer"]["decision"]}
            for objective, unit in (state.get("work") or {}).items()
            for question in (unit.get("requirements_intake") or {}).get("questions", [])
            if question.get("answer") is not None
        ]
        delivered = set(self.doc.get("posted_operator_answers") or [])
        if delivered:
            delivered &= {answer["decision"] for answer in answered}
            self.doc["posted_operator_answers"] = sorted(delivered)
        pending = [answer for answer in answered if answer["decision"] not in delivered][:16]
        if pending:
            wake = self._wake()
            wake["operator_answers"] = pending
            wake["why"] = _ordered(wake)
        elif self.doc["wake"] is not None:
            wake = self.doc["wake"]
            wake.pop("operator_answers", None)
            wake["why"] = _ordered(wake)

    def _gather_checkpoints(self, state: Mapping[str, Any]) -> None:
        from aew.engine import outbox
        from aew.errors import IntegrityError

        if self.checkpoint_start is None:
            if self.doc["wake"] and "checkpoints" in self.doc["wake"]:
                wake = self.doc["wake"]
                wake.pop("checkpoints", None)
                wake.pop("checkpoint_through", None)
                wake["why"] = _ordered(wake)
            return
        after = min(state["revision"], self.doc.get("checkpoint_revision", self.checkpoint_start))
        self.doc["checkpoint_revision"] = after
        if after == state["revision"]:
            return
        try:
            through, checkpoints = outbox.operator_checkpoints(self.aew_root, state, after)
        except IntegrityError:
            self.doc["last_failure"] = {"at": self.clock(), "why": "committed checkpoints could not be read"}
            return
        if not checkpoints:
            self.doc["checkpoint_revision"] = through
            return
        wake = self._wake()
        wake["checkpoints"] = checkpoints
        wake["checkpoint_through"] = through
        wake["why"] = _ordered(wake)

    def _gather_operator_waits(self, state: Mapping[str, Any]) -> None:
        """Each plan that waits on the operator (``operator_waits``) and was not yet delivered, as a checkpoint beside
        the committed ones: posted once, and recorded as delivered with them. A delivered wait that no longer stands
        (cleared, superseded, or its unit finished) is forgotten, so the record holds only the waits that stand."""
        if self.checkpoint_start is None:
            return
        posted = set(self.doc.get("posted_plan_waits") or [])
        try:
            standing = self.operator_waits(state)
        except Exception:  # a wait that cannot be read now is the next tick's: never a lost wake
            self.doc["last_failure"] = {"at": self.clock(),
                                        "why": "the plans waiting on the operator could not be read"}
            return
        keys = {str(w["key"]) for w in standing}
        if posted - keys:
            self.doc["posted_plan_waits"] = sorted(posted & keys)
        waits = [w for w in standing if w["key"] not in posted]
        if not waits:
            return
        wake = self._wake()
        held = {item.get("key") for item in wake.get("checkpoints") or []}
        wake["checkpoints"] = [*(wake.get("checkpoints") or []), *(w for w in waits if w["key"] not in held)]
        wake["why"] = _ordered(wake)

    def _merge(self, run: str, found: list[dict[str, Any]], newest: int) -> None:
        wake = self._wake()
        entry = wake["runs"].setdefault(run, {"triggers": [], "newest": 0})
        for trigger in found:
            same = next((t for t in entry["triggers"] if self._same(t, trigger)), None)
            if same is None:
                entry["triggers"].append(trigger)
        entry["newest"] = max(int(entry["newest"]), newest)
        wake["why"] = _ordered(wake)

    @staticmethod
    def _same(one: Mapping[str, Any], other: Mapping[str, Any]) -> bool:
        return (one.get("why"), one.get("path"), one.get("command")) == (
            other.get("why"), other.get("path"), other.get("command"))

    # ---- the post

    def _post(self, live: list[Watched], news: set[str], state: Mapping[str, Any]) -> None:
        wake = self.doc["wake"]
        with self.serial():
            if self.current is not None and not self.current():
                return
            self._check(wake, live, news, state)
            if not wake["why"]:  # every reason in it went stale: nothing to say
                self.doc["wake"] = None
                self._save()
                return
            shape = self._shape(wake)
            if callable(getattr(self.poster, "post_to", None)):
                target = self.poster.session()
                if target is None or self.poster.busy_in(target):
                    return
                wake["session"] = target
                wake["selected_messages"] = [m["id"] for m in shape["messages"]]
                wake["post_text"] = wake_text(wake["id"], shape, _by_run(wake))
            wake["phase"] = POSTING
            wake["posting_at"] = self.clock()
            self._save()  # immutable ID/target/bytes before admission; no control lock or broker serial across HTTP
        if "selected_messages" in wake:
            self._admit(wake)
        else:
            wake["session"] = self.poster.post(wake["id"], wake_text(wake["id"], shape, _by_run(wake)))
        self._posted(wake)
        self._save()

    def _admit(self, wake: dict[str, Any]) -> None:
        try:
            if self.poster.post_to(wake["session"], wake["id"], wake["post_text"]) != wake["session"]:
                raise ValueError("the wake admission did not confirm its pinned target")
        except PostRejected:
            with self.serial():
                self.doc["wake"] = None  # only explicit non-admission permits another envelope after this attempt
                self._save()
            raise

    def _check(self, wake: dict[str, Any], live: list[Watched], news: set[str], state: Mapping[str, Any]) -> None:
        """No stale wakes: each reason is checked against the run, or the loop, as it is now, immediately before the
        post."""
        if wake.get("loop") is not None:
            stop, mark = self._loop_stop(state), self.doc["loop"]
            # Told by another wake: dropped. Told by this one, which a new session never saw: posted again (m1).
            if (stop is None or mark is None or mark["key"] != stop["key"]
                    or wake.get("loop_key", mark["key"]) != stop["key"]
                    or mark["told"] not in (None, wake["id"])):
                del wake["loop"]  # the loop moved on, or another wake told it
                wake.pop("loop_key", None)
                self.doc["dropped"] = int(self.doc["dropped"]) + 1
        for run, entry in list(wake["runs"].items()):
            digest = runlog.read_progress(self._dir(run))
            mark = self.doc["marks"].get(run) or {}
            kept: list[dict[str, Any]] = []
            for trigger in entry["triggers"]:
                if self._current(trigger, entry, digest, run, mark, live, news, state):
                    kept.append(trigger)
                else:
                    self.doc["dropped"] = int(self.doc["dropped"]) + 1
                    self.doc["folded"].setdefault(run, []).append(trigger["why"])
                    if trigger.get("why") == K.RUN_ENDED:
                        # The Lead has it, or a later attempt superseded it, so it is never said: later, it would be
                        # a stale wake.
                        if run in self.doc["marks"]:
                            self.doc["marks"][run]["ended_told"] = True
                        self.doc["folded"].pop(run, None)
            entry["triggers"] = kept
            if not kept:
                del wake["runs"][run]
        wake["why"] = _ordered(wake)
        if self.message_source is not None:
            view = self._message_view()
            eligible = {m["id"] for m in (view or {}).get("awaiting_lead", [])}
            kept = [t for t in wake.get("message_triggers", []) if P.holds(None, t, eligible_messages=eligible)]
            if "message_triggers" in wake or kept:
                wake["message_triggers"] = kept
            if view is not None:
                ids = {t["message"] for t in kept}
                bodies = [m for m in view["awaiting_lead"] if m["id"] in ids]
                wake["message_view"] = {**view, "awaiting_lead": bodies,
                                        "omitted": view["omitted"] + len(view["awaiting_lead"]) - len(bodies)}
            else:
                wake.pop("message_view", None)
            wake["why"] = _ordered(wake)

    def _current(self, trigger: Mapping[str, Any], entry: Mapping[str, Any], digest: Mapping[str, Any] | None,
                 run: str, mark: Mapping[str, Any], live: list[Watched], news: set[str],
                 state: Mapping[str, Any]) -> bool:
        why = trigger.get("why")
        if why == K.RUN_ENDED:  # current, unless the Lead has it (a wait, its own close), a later attempt replaced it,
            # or the steering loop will take it in itself (CL-R07; never while it is stopped: `will_ingest`); once
            # the loop has, the run is no longer news
            return (run in news and not runlog.end_returned(self._dir(run)) and not any(
                w.run != run and (w.work_unit, w.role) == (mark.get("work_unit"), mark.get("role")) for w in live)
                and not self.loop_ingests(state, mark.get("work_unit")))
        if why == K.QUIET:  # still no other wake for this run
            return len(entry["triggers"]) == 1 and not self._ended(run, mark)
        return digest is not None and P.holds(digest, trigger)

    def _shape(self, wake: Mapping[str, Any]) -> dict[str, Any]:
        """The wake's one shape (``progress.wake``), with ``since_last_wake`` computed from the broker's own mark."""
        runs: dict[str, Any] = {}
        for run in wake["runs"]:
            digest = runlog.read_progress(self._dir(run))
            mark = self.doc["marks"].get(run) or {}
            runs[run] = None if digest is None else {**digest, "since_last_wake": self._since(run, digest, mark)}
        view = wake.get("message_view")
        shape = P.wake(list(wake["why"]), runs, messages=(view or {}).get("awaiting_lead"), loop=wake.get("loop"))
        if wake.get("operator_answers"):
            shape["operator_answers"] = list(wake["operator_answers"])
        if wake.get("checkpoints"):
            shape["checkpoints"] = list(wake["checkpoints"])
        if view is not None:
            shape["coordination"] = view
            if self.ended_result is not None:
                shape["ended"] = {run: {k: v for k, v in self.ended_result(run).items()
                                       if k in {"run", "status", "reason", "evidence", "results", "reason_code",
                                                "headline", "ended_by", "missing_tools", "missing_skills"}}
                                  for run, entry in wake["runs"].items()
                                  if any(t["why"] == K.RUN_ENDED for t in entry["triggers"])}
        return shape

    def _since(self, run: str, digest: Mapping[str, Any], mark: Mapping[str, Any]) -> dict[str, Any]:
        counts = digest.get("counts") or {}
        told = mark.get("counts") or {}
        since: dict[str, Any] = {k: max(0, int(counts.get(k) or 0) - int(told.get(k) or 0)) for k in COUNT_KEYS}
        meter = digest.get("since_last_wake") or {}
        since["suppressed"] = meter.get("suppressed") or {}
        folded = self.doc["folded"].get(run)
        if folded:  # what cleared before it could be said
            since["cleared"] = sorted(set(folded))
        return since

    def _posted(self, wake: dict[str, Any]) -> None:
        """The Lead has been shown it: every run's mark moves, and the wait's with it."""
        if self.current is not None and not self.current():
            return
        if "selected_messages" in wake:
            # A damaged disposable record cannot invent consumed IDs. Re-verify only the exact frozen body batch;
            # typed consumption meanwhile may remove an ID from verification, in which case it needs no suppression.
            try:
                frozen = body_of(wake["post_text"])
                verified = set(self.verify(frozen)) if self.verify is not None else set()
                selected = set(wake["selected_messages"]) if frozen.get("id") == wake["id"] else set()
            except (ValueError, StopIteration, TypeError, AttributeError):
                verified, selected = set(), set()
            ids = set(self.doc.get("posted_messages") or []) | (selected & verified)
            self.doc["posted_messages"] = sorted(self.available(ids) if self.available is not None else ids)
        now = self.clock()
        wake["phase"] = POSTED
        if wake.get("loop") is not None and self.doc["loop"] is not None:
            # once per occurrence: a Lead that reads and stops isn't woken again. The wake's id, not a flag, so the
            # same wake re-posted to a new session that never saw it keeps its loop part (review, m1).
            self.doc["loop"]["told"] = wake["id"]
        self.doc["last_posted"] = {"id": wake["id"], "at": now, "why": wake["why"], "session": wake.get("session")}
        for run, entry in wake["runs"].items():
            mark = self.doc["marks"].get(run)
            if mark is None:
                continue
            mark["seq"] = max(int(mark["seq"]), int(entry["newest"]))
            with suppress(PermissionError):
                runlog.write_returned(self._dir(run), int(mark["seq"]))
            mark["last_wake_at"] = now
            digest = runlog.read_progress(self._dir(run)) or {}
            counts = digest.get("counts") or {}
            mark["counts"] = {k: int(counts.get(k) or mark["counts"].get(k) or 0) for k in COUNT_KEYS}
            outside = {t.get("path") for t in entry["triggers"] if t.get("why") == K.OUT_OF_SCOPE}
            mark["told_outside"] = sorted(set(mark["told_outside"]) | {p for p in outside if p})
            self.doc["folded"].pop(run, None)
        for run, entry in wake["runs"].items():  # an ended run has said all it will: it is watched no more
            if run in self.doc["marks"] and any(t.get("why") == K.RUN_ENDED for t in entry["triggers"]):
                self.doc["marks"][run]["ended_told"] = True

    def _save(self) -> None:
        if self.current is not None and not self.current():
            return
        path = self.aew_root / WAKES_REL
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(path, json.dumps(self.doc, sort_keys=True, separators=(",", ":")))


def _by_run(wake: Mapping[str, Any]) -> dict[str, list[str]]:
    """Each run's own reasons in the wake, for its plain line (:func:`plain_line`)."""
    return {run: [t["why"] for t in entry["triggers"]] for run, entry in wake["runs"].items()}


def _ordered(wake: Mapping[str, Any]) -> list[str]:
    """The ``why`` values a wake holds, in the wake guide's order (the guide owns the enum and its order)."""
    held = {t["why"] for entry in wake["runs"].values() for t in entry["triggers"]}
    held.update(t["why"] for t in wake.get("message_triggers", []))
    if wake.get("loop") is not None:
        held.add(K.LOOP_WAITING)
    if wake.get("operator_answers"):
        held.add(K.OPERATOR_ANSWER)
    if wake.get("checkpoints"):
        held.add(K.OPERATOR_CHECKPOINT)
    return [w for w in K.WHY if w in held]
