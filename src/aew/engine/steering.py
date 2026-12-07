"""Crawl/Walk/Run steering: the mode, who may change it, and its records (M4-E E2; A1 §1; CWR §5, §6, §8).

**The mode.** The project default is execution policy's ``steering.mode`` (absent: legacy/manual behaviour, not a
fourth mode). The effective mode is always the mode of the latest A1 §1.3 record, held in control state's
``steering`` key:

- ``standing``: the latest record no Lead generation bounds. Only a pinned default that is not a raise makes one, where
  the pin is written: ``aew init``, ``manifest adopt``, or ``aew migrate`` for a v1 project (:func:`take_default`).
- ``override``: an operator raise at the endpoint, or a Lead lowering. It is in force only while its Lead generation
  is current; when that generation ends, the mode falls back to ``standing`` (plan v3 §2.1, P2), so a new generation
  runs above the standing mode only after a fresh raise at the endpoint.

**Who may change it** (A1 §1.1, §1.2). Moving left (``crawl < walk < run``) is a restriction the Lead may make
(:meth:`Steering.lower`). Moving right is an authority increase, made only through the operator endpoint, by a value
only the endpoint constructs (:class:`OperatorPrincipal`, below). An adopted default that is a raise changes nothing
(plan v3 §2.1, N1): ``status`` shows it as pending a raise at the endpoint. The Lead's requests (a raise, a
confirmation) are recorded with their rationale and grant nothing.

**Records.** Every mode change and every closed request is a line in ``records/steering/<date>.jsonl``, append-only,
naming who changed it (with the operator principal's guarantee label), the previous and new mode, the Lead
generation, both policy digests and the revision at which it took effect (A1 §1.3). The steering loop
(``aew.harness.steering_loop``, M4-E E7b) is what reads the mode to act on it: who confirms an already-legal action
(:func:`confirmation_reason`), never whether it is legal. The operator endpoint's notifier (M4-E E7a) reads it only to
say whether Run is effective when the broker is gone.

**The guarantee label.** Every operator record is ``guarantee: dev``: the operator principal cannot yet be shown
distinct from the Lead host's (F18.6 has not built the protected-set ownership check), so none of this is A1/F18
production authority (plan v3 §2.1). Nothing in this module can produce another label.
"""

from __future__ import annotations

import json
import os
import stat
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from aew.engine import approval
from aew.engine.base import POLICY_PINS, V2
from aew.engine.store import Transition
from aew.errors import (
    AEWError,
    ChangedSinceRead,
    IllegalTransition,
    MigrationRequired,
    PermissionDenied,
    StaleAuthority,
    StalePolicy,
    SteeringNotConfigured,
    UsageError,
)
from aew.knowledge.records import format_id
from aew.util import utc_now

if TYPE_CHECKING:
    from pathlib import Path

    from aew.engine.base import Kernel

MODES = ("crawl", "walk", "run")
# Absent and crawl rank together: neither auto-executes anything without a confirmation, so absent to crawl is not a
# raise (plan v3 §2.1, N1).
RANK = {None: 0, "crawl": 0, "walk": 1, "run": 2}
GUARANTEE = "dev"  # until F18.6: the only label any operator record carries in M4-E (plan v3 §2.1, §7)
MAX_REQUESTS = 8
RECORDS_DIR = "records/steering"
_GENERATION_REF_PREFIX = "gen:"
RECORD_SCHEMA = "aew/steering-record/v1"


@dataclass(frozen=True)
class OperatorPrincipal:
    """Who authorized an operator operation, as the operator endpoint established it: the endpoint's peer check and
    the challenge answered, by the code from its console or, where ``origin`` says so, a consumed G3 approval.
    Constructed only by ``aew.harness.operator_endpoint`` (a static test pins
    it); no CLI parser, broker relay, typed tool or recovery escape can build one. ``guarantee`` is not a field: it
    is ``dev`` for every principal until F18.6."""

    uid: int | None
    method: str  # "peer_credentials" (POSIX) or "named_pipe" (Windows)
    endpoint_pid: int
    endpoint_started_at: str
    origin: dict[str, Any] | None = None  # how this one challenge was answered, when not by the typed code (G3-C)

    @property
    def guarantee(self) -> str:
        return GUARANTEE

    def record(self) -> dict[str, Any]:
        out = {"uid": self.uid, "method": self.method, "guarantee": self.guarantee,
               "endpoint": {"pid": self.endpoint_pid, "started_at": self.endpoint_started_at}}
        return out if self.origin is None else {**out, "origin": self.origin}


def is_raise(new: str | None, standing: str | None) -> bool:
    """Whether moving to ``new`` from ``standing`` increases autonomy (A1 §1.2)."""
    return RANK[new] > RANK[standing]


def empty() -> dict[str, Any]:
    return {"default": None, "standing": {"mode": None, "record": None, "rev": 0}, "override": None, "requests": []}


def default_of(policy: dict[str, Any] | None) -> str | None:
    """The steering default an execution policy names (``steering.mode``), or None."""
    return ((policy or {}).get("steering") or {}).get("mode")


def take_default(state: dict[str, Any], default: str | None, *, via: str, revision: int,
                 record: Callable[[dict[str, Any]], str]) -> bool | None:
    """The one rule for recording the pinned policy's default ``default`` in ``state``, wherever a pin is written:
    ``manifest adopt``, ``aew migrate`` and ``aew init``. A default that is not a raise over the standing mode becomes
    the standing mode (and the effective one: the latest record wins), through ``record``; a raise changes nothing but
    the recorded default (plan v3 §2.1, N1). ``None`` when nothing changed, else whether it was a raise left pending.

    Recording the default where the pin is first written keeps ``default`` equal to the pinned policy's, so a later
    adopt acts only on a real change: an operator raise is never dropped by an adopted edit of another file (#432's
    merge check, M1)."""
    s = state.get("steering")
    if s is None:
        if default is None:
            return None  # a project that never configured steering keeps no steering state
        s = state["steering"] = empty()
    if default == s["default"]:
        return None
    previous_default, s["default"] = s["default"], default
    if is_raise(default, s["standing"]["mode"]):
        return True
    before = effective(state)["mode"]
    rid = record({"kind": "mode_change", "source": "default",
                  "by": {"kind": "operator", "via": via, "guarantee": GUARANTEE},
                  "previous": before, "new": default, "generation": None, "previous_default": previous_default})
    s["standing"] = {"mode": default, "record": rid, "rev": revision}
    s["override"] = None
    return False


def record_line(state: dict[str, Any], body: dict[str, Any], digests: dict[str, str],
                revision: int) -> tuple[str, dict[str, Any]]:
    """One A1 §1.3 record for ``body``, its id counted in ``state``: the line and its id."""
    state["counters"]["steering_record"] = state["counters"].get("steering_record", 0) + 1
    rid = format_id("SM", state["counters"]["steering_record"])
    return rid, {"schema": RECORD_SCHEMA, "id": rid, **body, "legality_digest": digests["legality_digest"],
                 "operational_digest": digests["operational_digest"], "revision": revision, "at": utc_now()}


def records_rel() -> str:
    """Today's steering record file, under ``.aew``."""
    return f"{RECORDS_DIR}/{datetime.now(UTC).strftime('%Y-%m-%d')}.jsonl"


def seed_at_init(state: dict[str, Any], policy: dict[str, Any] | None, digests: dict[str, str]) -> dict[str, str]:
    """``aew init``, the operator's: record the default of the policy it pins, by ``take_default``, in revision 0.
    Returns the record file to write with the initial state (nothing when no record is made)."""
    lines: list[dict[str, Any]] = []

    def record(body: dict[str, Any]) -> str:
        rid, line = record_line(state, body, digests, 0)
        lines.append(line)
        return rid

    take_default(state, default_of(policy), via="init", revision=0, record=record)
    if not lines:
        return {}
    return {records_rel(): "".join(json.dumps(x, sort_keys=True, separators=(",", ":")) + "\n" for x in lines)}


# Where the effective mode comes from: an operator raise, a Lead lowering, the adopted default, or nothing set.
RAISED, LOWERED, STANDING_DEFAULT, NO_SOURCE = "raise", "lower", "default", "none"
EFFECTIVE_SOURCES = (RAISED, LOWERED, STANDING_DEFAULT, NO_SOURCE)


def effective(state: dict[str, Any]) -> dict[str, Any]:
    """The effective mode and where it comes from: the override while its generation is current, else the standing
    mode. ``ended`` names an override whose generation has ended (it no longer counts)."""
    s = state.get("steering") or empty()
    generation = int(state["lead"]["generation"])
    override = s.get("override")
    if override and override["generation"] == generation and state["lead"]["status"] != "vacant":
        return {"mode": override["mode"], "source": RAISED if override["by"] == "operator" else LOWERED,
                "record": override["record"], "rev": override["rev"], "generation": override["generation"]}
    out = {"mode": s["standing"]["mode"], "source": STANDING_DEFAULT if s["standing"]["record"] else NO_SOURCE,
           "record": s["standing"]["record"], "rev": s["standing"]["rev"], "generation": None}
    if override:
        out["ended"] = {"mode": override["mode"], "generation": override["generation"], "record": override["record"]}
    return out


def generation_start(state: dict[str, Any]) -> dict[str, Any]:
    """Allocate a Crawl record for the current generation in the caller's working state.

    The inherited slot is reserved for the mission admission check, which refuses a mission while an inherited mode
    is in force. A generation starts without inherited mode.
    """
    counters = state["counters"]
    version = counters["steering_mode_version"] = counters.get("steering_mode_version", 0) + 1
    return {
        "generation": state["lead"]["generation"],
        "mode": "crawl",
        "mode_version": f"mode:{version}",
        "by": "R-01",
        "rev": state["revision"] + 1,
        "inherited": None,
    }


def put_generation_start(state: dict[str, Any]) -> None:
    """Place a fresh generation record in memory when steering is already present."""
    if "steering" in state:
        state["steering"]["generation_record"] = generation_start(state)


def owner_check(state: dict[str, Any], target: dict[str, Any], *, project_ref: str, root: Path) -> str | None:
    """Return the first reason for holding or refusing a mode change against the current generation and its record.

    An unreadable Lead seat is a hold. The prior comparison receives the control root but does not read it
    while its event is None.
    """
    project_id = str(state["project_id"])
    project = "".join(c if c.isascii() and (c.isalnum() or c in "._/-") else "-" for c in project_id)[:96]
    if project_ref != f"project:{project}":
        return "PROJECT_MISMATCH"
    lead = state.get("lead")
    if not isinstance(lead, dict):
        return "LEAD_STATE_UNAVAILABLE"
    generation = lead.get("generation")
    status = lead.get("status")
    if type(generation) is not int or generation < 0 or status not in ("vacant", "active", "handoff_pending"):
        return "LEAD_STATE_UNAVAILABLE"
    if status == "vacant" or target["lead_generation_ref"] != f"{_GENERATION_REF_PREFIX}{generation}":
        return "GENERATION_NOT_CURRENT"
    owner_state = state.get("steering", {})
    if not isinstance(owner_state, dict):
        return "UNKNOWN_OWNER_STATE"
    if "generation_record" not in owner_state:
        return "MODE_STALE"
    record = owner_state["generation_record"]
    if not isinstance(record, dict):
        return "UNKNOWN_OWNER_STATE"
    record_generation = record.get("generation")
    mode = record.get("mode")
    version = record.get("mode_version")
    if (type(record_generation) is not int or record_generation < 0 or mode not in MODES
            or not isinstance(version, str) or not version):
        return "UNKNOWN_OWNER_STATE"
    if record_generation != generation or target["current_mode"].lower() != mode:
        return "MODE_STALE"
    try:
        approval.prior("steering.set_mode", "Lead steering", "mode record", target.get("mode_version"), version,
                       root=root, state=state, record=version)
    except ChangedSinceRead:
        return "MODE_STALE"
    if target["mode"] == target["current_mode"]:
        return "MODE_UNCHANGED"
    return None


# ---------------------------------------------------------------------------------------------- the loop's policy (E7b)
# What the steering loop (``aew.harness.steering_loop``, M4-E E7b) reads of steering to decide who confirms. None of it
# is read by a guard, gate, transition, dispatch or ingest (CWR §2; test_legality_modules_never_import_steering).

# A1 §2: Walk auto-runs an action only when every side effect its primitives declare is in this allow-list.
WALK_ALLOWED = frozenset({"control_state"})
# The side-effect classes this engine version knows (``PrimitiveSpec.side_effect_class``); any other fails closed.
EFFECT_CLASSES = frozenset({"control_state", "credential", "workspace", "harness_process", "authoritative_ref",
                            "coordination_record"})
# Plan v3 E7 (M8.4): the auto-run envelope's defaults (operational policy `execution.steering.envelope`).
ENVELOPE_DEFAULTS = {"loop_deadline_s": 3600, "max_auto_actions": 50, "repetition_n": 2}


def confirmation_reason(mode: str | None, primitives: list[str] | tuple[str, ...]) -> str | None:
    """Why ``confirm_before`` holds for an action that expands to ``primitives`` in ``mode``, or ``None`` when the
    mode lets it run unconfirmed (CWR §3, amended by A1 §2). Walk is an allow-list: a primitive that declares no
    side-effect class, one this engine does not know, or one outside ``WALK_ALLOWED`` needs confirmation."""
    from aew.engine.primitives import spec_for

    if mode == "run":
        return None
    if mode != "walk":
        return f"{mode or 'no mode'} confirms every eligible step before it runs"
    if not primitives:
        return "walk: the action declares no primitives, so none of its effects is declared (fail closed, A1 §2)"
    for p in primitives:
        spec = spec_for(p)
        effects = {e for e in spec.side_effect_class.split("+") if e}
        if not spec.declared or not effects:
            return f"walk: {p} declares no side effects (fail closed, A1 §2)"
        unknown = sorted(effects - EFFECT_CLASSES)
        if unknown:
            return f"walk: {p} declares {', '.join(unknown)}, which this engine does not know (fail closed, A1 §2)"
        outside = sorted(effects - WALK_ALLOWED)
        if outside:
            return f"walk: {p} changes {', '.join(outside)}, outside the bookkeeping allow-list (A1 §2)"
    return None


def check_stage_admission(state: dict[str, Any], digests: dict[str, str], attribution: dict[str, Any],
                          plan: list[dict[str, Any]], effective_class: str) -> None:
    """Check automation authority in the same lock that opens the stage intent."""
    from aew.engine.primitives import JUDGMENT_BEARING

    mode = effective(state)
    bound = (attribution["mode"], attribution["mode_record"], attribution["mode_generation"])
    current = (mode.get("mode"), mode.get("record"), mode.get("generation"))
    if bound != current:
        raise IllegalTransition("steering authority changed after the action was projected", reason="steering_moved")
    for name in ("legality_digest", "operational_digest"):
        if digests[name] != attribution[name]:
            raise StalePolicy("steering policy changed after the action was projected", field=name,
                              bound=attribution[name], current=digests[name])
    refusal = confirmation_reason(mode["mode"], [step["primitive"] for step in plan])
    if refusal or effective_class == JUDGMENT_BEARING:
        raise IllegalTransition("the projected action requires a Lead decision", reason="confirmation_unavailable")


def envelope(policy: dict[str, Any] | None) -> dict[str, int]:
    """The auto-run envelope in force: the adopted `execution.steering.envelope`, each bound defaulted."""
    given = (((policy or {}).get("steering") or {}).get("envelope")) or {}
    return {k: int(given.get(k) or v) for k, v in ENVELOPE_DEFAULTS.items()}


def profiles_without_deadline(policy: dict[str, Any] | None) -> list[str]:
    """The execution profiles policy routing can select that set no `deadline_s` (A1 §3.2: a hard deadline is set
    before unattended execution begins), or ``["<none>"]`` when policy selects no profile at all. Run never auto-starts
    a run while any is left: the routing, not the loop, picks the profile, so every profile it can pick must bound the
    run (fail closed)."""
    if not policy or not policy.get("configured"):
        return ["<none>"]
    routing = policy.get("routing") or {}
    names = {routing.get("default"), *(routing.get("cards") or {}).values(), *(routing.get("classes") or {}).values(),
             *(routing.get("archetypes") or {}).values()} - {None}
    profiles = policy.get("profiles") or {}
    return sorted(n for n in names if not (profiles.get(n) or {}).get("deadline_s"))


ENDPOINT_DOWN = ("the operator endpoint is not running: start `aew operator serve --dev` in the operator's own "
                 "terminal (on Windows, `aew opencode` starts one). Raising the Lead's steering mode needs the "
                 "endpoint, and so does each Run activation. Keep it running while Run is in force so it can also "
                 "deliver notifications")
SEAT_VACANT = ("no Lead holds the seat: start the Lead session with `aew opencode --acquire`. A raise binds its "
               "generation, and the steering loop runs in that session")


def endpoint_silent(why: str) -> str:
    """The problem when the endpoint's process is alive but does not answer a ping, as each Run activation pings it."""
    return (f"the operator endpoint's process is running but it does not answer: {why}. Stop it and start it again "
            "(`aew operator serve --dev`, or on Windows `aew opencode`)")


def run_problems(policy: dict[str, Any] | None, *, seat_held: bool, endpoint: str | None) -> list[str]:
    """What stands between this project and a Run that can act, each with its fix: a Lead in the seat (the raise binds
    its generation, and the loop runs in its session), the notifier, a deadline on every profile routing can pick (A1
    §3.2), and ``endpoint``, the operator endpoint's problem or ``None``. Empty when Run is ready. ``doctor``'s
    `steering:run-ready` and ``status``'s Run line show it, before and under Run; the raise and each Run activation
    refuse on the same functions.

    The notifier is judged in this process's environment; the endpoint judges it in its own, so the text says where."""
    out = [] if seat_held else [SEAT_VACANT]
    notifier = notifier_problem(policy)
    if notifier:
        out.append(f"the notifier cannot deliver, judged in this terminal's environment "
                   f"({notifier_check(policy)}): {notifier}")
    deadline = deadline_problem(policy, seat_held=seat_held)
    if deadline:
        out.append(deadline)
    if endpoint:
        out.append(endpoint)
    return out


def notifier_check(policy: dict[str, Any] | None) -> str:
    """Where the notifier's own judgement is made: the endpoint delivers from its own environment, so the check that
    counts is run from its terminal (AEW's notifiers have `--check`; an operator's own is checked by running it)."""
    from aew.harness import desktop_notifier, file_notifier

    command = ((policy or {}).get("notify") or {}).get("command") or []
    if desktop_notifier.is_default(command):
        return "the endpoint delivers from its own: run `aew notify desktop --check` in the endpoint's terminal"
    if file_notifier.matches(command):
        return (f"the endpoint delivers from its own: run `aew notify file {command[3]} --check` in the endpoint's "
                "terminal")
    return "the endpoint delivers from its own, so check the notifier from the endpoint's terminal"


def deadline_problem(policy: dict[str, Any] | None, *, seat_held: bool = False) -> str | None:
    """Why Run could not auto-start a run under ``policy`` (A1 §3.2: a hard deadline is set before unattended execution
    begins), with the route to fix it, or ``None``. The raise to Run, each Run activation, ``doctor`` and ``status``
    give this one text.

    The fix is an edit of a pinned file, which the operator adopts at their own terminal with no Lead credential and
    the seat left with its holder (register E331). With ``seat_held`` (the raise and the loop always: both need a Lead
    in the seat) the Lead keeps running, and the raise is asked again once adopted; otherwise the route ends with the
    Lead started and the raise asked."""
    from aew.engine.first_configuration import post_pin_route
    from aew.policy import execution as X

    missing = profiles_without_deadline(policy)
    if not missing:
        return None
    if missing == ["<none>"]:
        what = ("the execution policy is not configured: no profile can be routed, so no run has a deadline. Set the "
                "workers' model with its deadline_s (seconds), as first configuration (`aew init` with --model) "
                "writes them")
    else:
        what = (f"execution profile(s) {', '.join(missing)} set no deadline_s, and routing can pick each: give each a "
                "deadline_s (seconds)")
    again = ("raise to Run again" if seat_held
             else "start the Lead with `aew opencode --acquire` and raise to Run")
    return f"{what}. To do that, {post_pin_route(X.REL_PATH)}. Then {again}"


LOOP_REL = "local/steering/loop.json"  # the loop's running/stopped state and why (plan v3 §2.7: never control state)
LOOP_SCHEMA = "aew/steering-loop/v1"


def loop_state(aew_root: Any, generation: int | None = None) -> dict[str, Any] | None:
    """The steering loop's last recorded state, as ``status`` shows it, or ``None``. A local file the broker writes:
    read for display only, field by field. With ``generation``, a record another Lead generation's loop wrote is no
    state of the current session's, and ``None`` (review of PR #199, F8)."""
    from pathlib import Path

    from aew.engine.store import MISSING_MID_REPLACE, replace_pending, retry_lock_free

    path = Path(aew_root) / LOOP_REL

    def read() -> bytes:
        info = path.stat()
        return path.read_bytes() if stat.S_ISREG(info.st_mode) and info.st_size <= 64 * 1024 else b"null"

    try:
        data = json.loads(retry_lock_free(read, also=MISSING_MID_REPLACE, missing_when=lambda: replace_pending(path)))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(data, dict) or data.get("schema") != LOOP_SCHEMA:
        return None
    if generation is not None and data.get("generation") != generation:
        return None
    from aew.harness.contract import redact

    out = {k: data.get(k) for k in ("generation", "status", "mode", "activation", "actions", "updated_at")}
    stop = data.get("stop")
    if isinstance(stop, dict):
        # redacted before it is shortened, so a cut never leaves a credential's fragment (review of E228's PR, m4)
        shown: dict[str, Any] = {k: redact(str(stop.get(k)))[:500] if stop.get(k) is not None else None
                                 for k in ("code", "message", "subject", "revision", "at", "condition")}
        occurrence = stop.get("occurrence")
        shown["occurrence"] = occurrence if isinstance(occurrence, int) and occurrence > 0 else None
        out["stop"] = shown
    return out


def notifier_problem(policy: dict[str, Any] | None) -> str | None:
    """Why the adopted notifier cannot deliver, or ``None``: unattended Run needs a configured notifier whose
    ``command[0]`` resolves to an executable file (operator decision 1; plan v3 E2). The operator endpoint delivers
    through it (``aew.harness.notify``, M4-E E7a), and checks it again before each delivery. The shipped default,
    ``aew notify desktop``, runs the endpoint's own engine (``desktop_notifier.runnable``), so it needs no lookup; it
    must find a desktop session in the environment the endpoint gives it (register E104, BOY-12.d). AEW's headless
    notifier, ``aew notify file PATH``, runs the same way, and needs only a path it can write. A command the operator
    wrote keeps the executable check alone."""
    from aew.harness import desktop_notifier

    command = ((policy or {}).get("notify") or {}).get("command") or []
    if not command:
        return "no notifier is configured (execution policy `notify.command`)"
    if desktop_notifier.is_default(command):  # the shipped default refuses while it cannot deliver (BOY-12.d)
        # Every variable the check reads is one the endpoint passes its notifier (`notify.sanitized_env` keeps PATH
        # and `desktop_notifier.SESSION_VARS`), so the environment here answers as the notifier's would. The limit:
        # a Run activation checks it in the broker's process, not the endpoint's (a register row: BOY-12.d's ping).
        missing = desktop_notifier.problem(os.environ)
        if missing:
            return f"the default desktop notifier is unavailable: {missing}. Fix: {desktop_notifier.FIX}"
        return None
    from aew.harness import file_notifier

    if file_notifier.matches(command):  # AEW's headless notifier: its own engine, so only its path is checked
        missing = file_notifier.problem(str(command[3]))
        return f"{missing}. Fix: {file_notifier.FIX}" if missing else None
    found = desktop_notifier.resolve(command)
    if not found or not os.path.isfile(found) or not os.access(found, os.X_OK):
        return f"the notifier `{command[0]}` does not resolve to an executable file"
    return None


class Steering:
    """The steering state's commands and projection."""

    def __init__(self, k: Kernel) -> None:
        self.k = k

    # ------------------------------------------------------------------ reads

    def policy_default(self) -> str | None:
        return default_of(self.k.execution_policy()[0])

    def view(self, state: dict[str, Any]) -> dict[str, Any]:
        """The steering block of ``status``: the adopted default, the effective mode, a pending raise, open requests.
        ``configured`` is false while the adopted policy names no mode (legacy/manual behaviour)."""
        s = state.get("steering") or empty()
        try:
            default = self.policy_default()
        except Exception:  # noqa: BLE001 (an unreadable or drifted policy is reported by status and doctor)
            default = s.get("default")
        now = effective(state)
        out: dict[str, Any] = {"configured": default is not None, "default": default, "effective": now["mode"],
                               "source": now["source"], "record": now["record"],
                               "override_record": approval.override_value(state)}
        if now["mode"] in ("walk", "run"):
            out["lower_arguments"] = {"action": "lower", "prior_value": out["override_record"]}
        if now.get("ended"):
            out["ended_override"] = now["ended"]
        if default is not None and is_raise(default, now["mode"]):
            out["pending_raise"] = (f"policy default `{default}`; effective `{now['mode'] or 'none'}`; raise pending "
                                    f"at the operator endpoint (`aew lead mode raise {default}`)")
        generation = int(state["lead"]["generation"])
        open_now = [dict(r) for r in s["requests"] if r["generation"] == generation]  # an ended generation's lapse
        if open_now:
            out["requests"] = open_now
        loop = loop_state(self.k.aew_root, generation)
        if loop is not None:  # the steering loop's own state (M4-E E7b): local, never control state (plan v3 §2.7)
            out["loop"] = loop
        return out

    # ------------------------------------------------------------------ adoption (plan v3 §2.1, N1)

    def on_adopt(self, ctx: Any, policy: dict[str, Any] | None) -> None:
        """Inside ``manifest adopt``: when the adopted default changed, record it if it is not a raise over the standing
        mode (it then becomes the standing mode, and the effective one: the latest record wins). A raise changes
        nothing; ``status`` shows it pending at the endpoint."""
        state = ctx.state
        if state.get("schema") != V2:
            return  # steering state is v2-only (the control schema refuses it on v1): `register_on_migrate` records it
        default = default_of(policy)
        if take_default(state, default, via="manifest.adopt", revision=ctx.session.revision + 1,
                        record=lambda body: self._record(ctx, body)):
            ctx.summary = (ctx.summary or "") + f"; steering default `{default}` adopted, pending a raise at the " \
                                                "operator endpoint"

    def register_on_migrate(self, ctx: Any, state: dict[str, Any]) -> None:
        """Inside ``aew migrate``'s v1-to-v2 commit, on the state it commits: a v1 project's adopted default could not
        be recorded at its adoption (the key is v2-only), so the migration records it, by ``take_default``, beside
        coordination's registration. A project whose policy was never pinned records nothing (adopt does, later); an
        unreadable or drifted policy records nothing either (doctor and status report it)."""
        pins = state.get(POLICY_PINS)
        if state.get("schema") != V2 or not isinstance(pins, dict):
            return
        try:
            policy, _ = self.k._execution_policy(self.k.manifest, pins)
        except AEWError:
            return
        take_default(state, default_of(policy), via="migrate", revision=ctx.session.revision + 1,
                     record=lambda body: self._record(ctx, body, state=state))

    # ------------------------------------------------------------------ the operator's raise (A1 §1.1)

    def raise_preview(self, mode: str) -> dict[str, Any]:
        """What a raise to ``mode`` would bind, or the refusal it would get, before the operator is asked: the
        endpoint shows these bindings with its challenge and the commit refuses if any of them moved."""
        state = self.k.store.current()
        self._raise_problem(state, mode)
        digests = self.k.policy_digests()
        now = effective(state)
        return {"project": self.k.project_id, "mode": mode, "previous": now["mode"], "mode_rev": now["rev"],
                "generation": int(state["lead"]["generation"]), "revision": state["revision"],
                "legality_digest": digests["legality_digest"]}

    def raise_mode(self, principal: OperatorPrincipal, *, mode: str, generation: int,
                   legality_digest: str) -> dict[str, Any]:
        """Raise the effective mode to ``mode`` for Lead generation ``generation``: the operator endpoint's commit,
        after its peer check and the challenge it answered. Refused if the generation or the legality digest the
        operator was shown has moved since."""
        if not isinstance(principal, OperatorPrincipal):
            raise PermissionDenied("a steering raise is the operator's, through the operator endpoint "
                                   "(`aew operator serve`); nothing else can authorize it")
        with self.k.store.session() as s:
            state = s.state
            if state.get("schema") != V2:
                raise MigrationRequired("this project's control state is v1: migrate it first")
            self.k.check_manifest_pin(state)
            self._raise_problem(state, mode)
            if int(state["lead"]["generation"]) != generation:
                raise StaleAuthority(
                    f"the operator approved a raise for Lead generation {generation}, but the current generation is "
                    f"{state['lead']['generation']}: run `aew lead mode raise {mode}` again", generation=generation,
                    current=state["lead"]["generation"])
            digests = self.k.policy_digests()  # held to the committed pins, which this session holds the lock over
            if digests["legality_digest"] != legality_digest:
                raise StaleAuthority("the legality-affecting policy changed while the operator was asked: run "
                                     f"`aew lead mode raise {mode}` again", reason="stale_policy")
            actor = {"kind": "operator", "principal": principal.record()}
            ctx = _OperatorTxn(s, actor)
            before = effective(state)["mode"]
            steering = state.setdefault("steering", empty())
            record = self._record(ctx, {"kind": "mode_change", "source": "raise",
                                        "by": {"kind": "operator", "principal": principal.record()},
                                        "previous": before, "new": mode, "generation": generation}, digests=digests)
            steering["override"] = {"mode": mode, "generation": generation, "record": record,
                                    "rev": s.revision + 1, "by": "operator"}
            self._close_requests(ctx, lambda r: r["generation"] != generation, "the Lead generation ended")
            self._close_requests(ctx, lambda r: r["kind"] == "raise" and RANK[r.get("mode")] <= RANK[mode],
                                 f"raised to {mode} by the operator ({record})")
            rev = s.commit(Transition(op="steering.raise", actor=actor,
                                      summary=f"steering mode raised {before or 'none'} -> {mode} for Lead "
                                              f"generation {generation} at the operator endpoint ({record})",
                                      refs=ctx.refs))
        return {"ok": True, "record": record, "previous": before, "mode": mode, "generation": generation,
                "revision": rev, "guarantee": GUARANTEE}

    def _raise_problem(self, state: dict[str, Any], mode: str) -> None:
        if mode not in ("walk", "run"):
            raise UsageError("a raise is to walk or run (lowering is `aew lead mode lower`)")
        policy, _ = self.k.execution_policy()
        if ((policy or {}).get("steering") or {}).get("mode") is None:
            raise SteeringNotConfigured(
                "steering is not configured: the adopted execution policy names no `steering.mode`, so the project "
                "keeps legacy/manual behaviour (decision 3); set it and have the operator adopt it first")
        if state["lead"]["status"] == "vacant":
            raise IllegalTransition("no Lead holds the seat: a raise binds the current Lead generation")
        now = effective(state)["mode"]
        if not is_raise(mode, now):
            raise IllegalTransition(f"the effective mode is already `{now}`: `{mode}` is not a raise",
                                    effective=now)
        if mode == "run":
            problem = notifier_problem(policy)
            if problem:
                raise IllegalTransition(f"unattended Run needs an executable notifier: {problem} (operator decision 1)",
                                        reason="notifier_unavailable")
            # The loop's own fail-closed rule, applied before the operator is asked: a Run in which no run could
            # start is refused here, not found at its first activation (A1 §3.2). The seat is held here (above).
            missing = deadline_problem(policy, seat_held=True)
            if missing:
                raise IllegalTransition(f"Run never auto-starts a run without a hard deadline (A1 §3.2): {missing}",
                                        reason="no_hard_deadline")

    # ------------------------------------------------------------------ the Lead's own (A1 §1.2)

    def lower(self, *, token: str, mode: str, rationale: str = "",
              prior_value: str | None = None) -> dict[str, Any]:
        """The Lead lowers its effective mode for its own generation (a restriction, never authority)."""
        if mode not in ("crawl", "walk"):
            raise UsageError("a Lead lowers to crawl or walk")
        with self.k.lead_txn(token, "steering.lower") as ctx:
            state = ctx.state
            self._require_configured()
            previous = approval.override_value(state)
            approval.prior("steering.lower", "Lead steering", "override record", prior_value, previous,
                           root=self.k.aew_root, state=ctx.state, record=previous if previous != "none" else None)
            now = effective(state)["mode"]
            if not is_raise(now, mode):
                raise IllegalTransition(f"the effective mode is `{now or 'none'}`: `{mode}` is not lower",
                                        effective=now)
            generation = int(state["lead"]["generation"])
            steering = state.setdefault("steering", empty())
            record = self._record(ctx, {"kind": "mode_change", "source": "lower",
                                        "by": {"kind": "lead", "generation": generation}, "previous": now,
                                        "new": mode, "generation": generation, "rationale": rationale or None})
            steering["override"] = {"mode": mode, "generation": generation, "record": record,
                                    "rev": ctx.session.revision + 1, "by": "lead"}
            self._close_requests(ctx, lambda r: r["generation"] != generation, "the Lead generation ended")
            ctx.summary = f"steering mode lowered {now} -> {mode} by the Lead ({record})"
        revision = ctx.session.committed_revision
        out = {"ok": True, "record": record, "previous": now, "mode": mode, "override_record": record,
               "revision": revision}
        if mode == "walk":
            out["lower_arguments"] = {"action": "lower", "prior_value": record}
        return out

    def request(self, *, token: str, kind: str, rationale: str, mode: str | None = None,
                action_ref: str | None = None) -> dict[str, Any]:
        """Record the Lead's request for a raise or a confirmation. It grants nothing: only the operator, at the
        endpoint, can raise or confirm (A1 §1.3). One raise request is open at a time (a new one replaces it), and a
        confirmation request replaces one for the same action."""
        if kind not in ("raise", "confirmation"):
            raise UsageError("a request is for a raise or a confirmation")
        if not rationale.strip():
            raise UsageError("a request carries its rationale")
        with self.k.lead_txn(token, "steering.request") as ctx:
            state = ctx.state
            self._require_configured()
            generation = int(state["lead"]["generation"])
            if kind == "raise":
                now = effective(state)["mode"]
                if mode not in ("walk", "run") or not is_raise(mode, now):
                    raise IllegalTransition(f"the effective mode is `{now or 'none'}`: request a raise to a higher "
                                            "mode (walk or run)", effective=now)
            steering = state.setdefault("steering", empty())
            self._close_requests(ctx, lambda r: r["generation"] != generation, "the Lead generation ended")
            if kind == "raise":
                self._close_requests(ctx, lambda r: r["kind"] == "raise", "replaced by a newer raise request")
            else:
                self._close_requests(ctx, lambda r: r["kind"] == "confirmation" and r.get("action_ref") == action_ref,
                                     "replaced by a newer confirmation request")
            if len(steering["requests"]) >= MAX_REQUESTS:
                raise IllegalTransition(f"{MAX_REQUESTS} requests are already open: they wait for the operator")
            state["counters"]["steering_request"] = state["counters"].get("steering_request", 0) + 1
            rid = format_id("SQ", state["counters"]["steering_request"])
            entry: dict[str, Any] = {"id": rid, "kind": kind, "rationale": rationale, "generation": generation,
                                     "at": utc_now(), "rev": ctx.session.revision + 1}
            if kind == "raise":
                entry["mode"] = mode
            else:
                entry["action_ref"] = action_ref
            steering["requests"].append(entry)
            what = f"a raise to {mode}" if kind == "raise" else f"confirmation of {action_ref}"
            ctx.summary = f"the Lead requested {what} ({rid}); it grants nothing until the operator acts"
        return {"ok": True, "request": rid, "revision": ctx.session.committed_revision,
                "next": (f"the operator decides, by running `aew lead mode raise {mode}` at their own terminal; "
                         "nothing is granted until then") if kind == "raise" else
                        "the operator decides at the operator endpoint; nothing is granted until then"}

    # ------------------------------------------------------------------ helpers

    def _require_configured(self) -> None:
        if self.policy_default() is None:
            raise SteeringNotConfigured(
                "steering is not configured: the adopted execution policy names no `steering.mode`, so the project "
                "keeps legacy/manual behaviour (decision 3)")

    def _close_requests(self, ctx: Any, which: Any, why: str) -> None:
        steering = ctx.state.get("steering") or {}
        keep, closed = [], []
        for r in steering.get("requests") or []:
            (closed if which(r) else keep).append(r)
        if closed:
            steering["requests"] = keep
            for r in closed:
                self._append(ctx, {"schema": RECORD_SCHEMA, "kind": "request_closed", "request": r, "closed": why,
                                   "at": utc_now(), "revision": ctx.session.revision + 1})

    def _record(self, ctx: Any, body: dict[str, Any], *, digests: dict[str, str] | None = None,
                state: dict[str, Any] | None = None) -> str:
        """Write one A1 §1.3 record and return its id, counted in ``state`` (default: the transaction's own; a
        migration commits a projected state instead)."""
        rid, line = record_line(ctx.state if state is None else state, body,
                                digests if digests is not None else self.k.policy_digests(), ctx.session.revision + 1)
        self._append(ctx, line)
        return rid

    def _append(self, ctx: Any, line: dict[str, Any]) -> None:
        """Append ``line`` to today's steering record file, in the transaction (the file is rewritten whole with the
        new line last; earlier lines are never changed)."""
        rel = records_rel()
        pending = getattr(ctx, "_steering_files", None)
        if pending is None:
            pending = {}
            ctx._steering_files = pending
        if rel not in pending:
            path = self.k.aew_root / rel
            pending[rel] = path.read_text(encoding="utf-8") if path.is_file() else ""
        pending[rel] += json.dumps(line, sort_keys=True, separators=(",", ":")) + "\n"
        ctx.session.write(rel, pending[rel], immutable=False)  # replaces this transaction's earlier write of it
        if rel not in ctx.refs:
            ctx.refs.append(rel)


class _OperatorTxn:
    """The parts of a transaction context the record helpers use, for the endpoint's own commit (not a Lead
    transaction: the operator holds no Lead credential)."""

    def __init__(self, session: Any, actor: dict[str, Any]) -> None:
        self.session, self.actor = session, actor
        self.refs: list[str] = []
        self.summary: str | None = None

    @property
    def state(self) -> dict[str, Any]:
        return self.session.state
