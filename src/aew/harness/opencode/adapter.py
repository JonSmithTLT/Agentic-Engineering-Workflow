"""The OpenCode V2 adapter (ADR-0009; docs/archive/milestones/m3-opencode-v2-rebaseline.md).

One adapter serves one run, inside the run's supervisor:

1. **Private server.** ``opencode-cli serve --stdio`` inside the run's process tree, with private XDG
   state under ``<run>/harness/`` (sessions, database, shell output: all disposable), the run's
   projection as ``OPENCODE_CONFIG_CONTENT``, project configuration off, and a server environment built
   from an allowlist plus the provider variables the execution policy names.
2. **Health**, against that server: version, the capability probe of its own ``/openapi.json``
   (:mod:`.capabilities`), and the pinned ``provider/model#effort`` in its model catalog. The catalog
   loads asynchronously, so it is polled; a model or variant that never appears fails closed.
3. **Session** with the pinned model, the workspace (as a long path) and the complete permission set;
   its shell environment is then **replaced** by the curated agent environment (no AEW credential, no
   provider secret, no server password). The launch contract is the first prompt.
4. **Watching.** The turn is over only when the REST API says so: the session is not active, the last
   prompt AEW sent has been delivered, the newest message is an ``idle`` after it, AEW's prompts are no
   longer queued, and all of that holds on two consecutive polls. The event stream only wakes the poll
   and feeds telemetry; losing it changes nothing. A permission request or form is never expected (every
   rule is allow or deny): it is rejected or cancelled and recorded.
5. **Live usage** (F25 for M4-H, slice L2). The run's meter (:mod:`aew.harness.usage_live`) is created first and is
   the only writer of ``usage.live.json``: ``prompt_state: unsent`` is written before the server starts (a failed
   write refuses the launch), the meter polls the server every second with its own client and 2 s timeouts in every
   turn state, ``posting`` and ``posted`` bracket the first prompt, the end of a turn asks for a sample at once, and
   ``terminate`` takes a fresh final sample in at most 4 s all told. No adapter-thread call ever waits on the meter's
   network requests (a poll reads outside the meter's lock). At ``terminate`` polls are cancelled: one in flight
   stops at its next request, one that has not committed by then never commits, and the final sample never lowers
   the figure of one that did; no sample is written after ``terminate`` returns.
   A meter failure is counted and never ends or delays the run.

Nothing the adapter reports is evidence. Effective model and usage come from the session's assistant
messages (non-authoritative telemetry that the supervisor compares with the pin).
"""

from __future__ import annotations

import functools
import hashlib
import json
import os
import secrets
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Mapping
from contextlib import closing
from pathlib import Path
from typing import Any

from aew.errors import (
    AEWError,
    ContainmentUnavailable,
    HarnessError,
    HarnessIncompatible,
    HarnessLaunchFailed,
    ValidationFailed,
)
from aew.harness import agentenv, procs, progress, runlog, weaker_register
from aew.harness import usage as U
from aew.harness.base import (
    KEY_IN_SANDBOX,
    PROVIDER_ENV_UNUSABLE,
    RELAY_FAMILY_MATCHES,
    RELAY_FAMILY_MISMATCH,
    RELAY_FAMILY_REFUSED,
    RELAY_FAMILY_UNVERIFIED,
    HarnessAdapter,
)
from aew.harness.containment import netns
from aew.harness.contract import (
    AGENT_LOAD_TIMEOUT,
    AVAILABLE_TOOLS,
    CATALOG_TIMEOUT,
    PLUGINS_TIMEOUT,
    PROVIDER_AUTH_FAILED,
    UNAVAILABLE_TOOLS,
    LaunchContract,
    redact_key_shaped,
)
from aew.harness.harness_capabilities import PARTIAL as CAP_PARTIAL
from aew.harness.harness_capabilities import YES as CAP_YES
from aew.harness.harness_capabilities import Support
from aew.harness.opencode import capabilities, model_pricing, projection
from aew.harness.opencode.client import (
    EVENT_CONNECT_S,
    REQUEST_TIMEOUT_S,
    START_TIMEOUT_S,
    Client,
    EventStream,
    OpenCodeError,
    OpenCodeUnavailable,
    Server,
    location,
)
from aew.harness.opencode.meter import PollReader, model_key
from aew.harness.opencode.waits import Calls, qualified
from aew.harness.run_events import INPUT_DELIVERED, REF, STEP, STEP_ENDED, STEP_STARTED
from aew.harness.usage_live import Meter
from aew.harness.wait_binding import Binding
from aew.util import utc_now

BIN_ENV = "AEW_OPENCODE_BIN"
POLL_S = 1.0
PAGES = 100  # at most this many pages of 200 messages are read for a run's snapshot (more: `truncated`)
CATALOG_WAIT_S = float(os.environ.get("AEW_OPENCODE_CATALOG_S", "90"))
CATALOG_SETTLE_S = float(os.environ.get("AEW_OPENCODE_CATALOG_SETTLE_S", "20"))
# OpenCode 2.2.6 holds a location's requests until its plugins finish activating, 5 s at most each, then answers 503
# with this message (read from its bundle, 2026-11-07). With an OPENCODE_API_KEY set, the `opencode.provider.opencode`
# plugin fetches Zen's console configuration (https://opencode.ai/console/api/v2/config, the console sync a contained
# run refuses by design: netns.CONSOLE_SYNC_TARGET), and holds activation until that fetch fails. Measured on the Rocky
# VM, keyless runs of the 2.2.6 binary with AEW's relayed `opencode` projection and no model call: 503 at 5.1-5.8 s,
# then 200 at 7.8-8.5 s; the same without the `opencode.wellknown` plugin; no 503 with the key unset (the #364 review,
# from the server's log). The waits treat it as "not yet", within their own budget (CATALOG_WAIT_S); one that never
# ends is `plugins_timeout`.
PLUGINS_ACTIVATING = "Location plugins did not finish activating"


def plugins_activating(exc: OpenCodeError) -> bool:
    """Whether a server error is OpenCode's "this location's plugins are still activating" (a 503 from the plugin
    service), which a wait waits out, rather than a failure."""
    body = exc.body if isinstance(exc.body, dict) else {}
    return exc.status == 503 and (body.get("service") == "plugin" or PLUGINS_ACTIVATING in str(body.get("message")))


OPENAPI_TIMEOUT_S = 60.0  # the served schema is large
EXIT_CODES = {"succeeded": 0, "failed": 1, "interrupted": 2}
CREDENTIALS = "/api/credential"  # 2.0.22+: stored integration credentials, values included
PLAN_SEED_COMMAND_TIMEOUT_S = 10
PLAN_SEED_KILL_TIMEOUT_S = 2
PLAN_SEED_LOCK_TIMEOUT_S = 12
# The live usage meter (F25 for M4-H, slice L2; plan v4 §2.1): one poll a second, 2 s per request, and at most 4 s
# of the adapter's share of TERMINATE_S for the final sample, the thread's join included (§4.2). The final read gets
# the share less a margin for its two file writes; the join gets whatever is left of the share.
METER_POLL_S = 1.0
METER_REQUEST_S = 2.0
METER_FINAL_S = 4.0
METER_WRITE_MARGIN_S = 0.5
# A run's potential sessions (A3): its own session; OpenCode's title and compaction calls run inside it (A2's k).
RUN_S_POT = 1
LOGGED_EVENTS = frozenset({
    "session.created", "session.execution.started", "session.execution.succeeded", "session.execution.failed",
    "session.execution.interrupted", "session.step.started", "session.step.ended", "session.step.failed",
    "session.tool.called", "session.tool.failed", "session.inbox.enqueued", "session.inbox.delivered",
    "permission.asked", "permission.replied",
})
# A failed turn's error type (the pinned 2.0.18 ``Session.StructuredError``: ``type``, ``message``, ``status``) -> the
# run's ``reason_code``. Observed on 2.0.18 (2026-10-09, a local provider answering HTTP 401): a provider that rejects
# the credential fails the turn at once, with no retry, and ``{type: "provider.auth", status: 401}`` (with the
# provider's message) is on the failed step's assistant message (``finish: "error"``), on ``session.step.failed`` and
# on ``session.execution.failed``; the turn's idle message has ``outcome: "failed"``.
AUTH_ERROR = "provider.auth"
REASON_CODES = {AUTH_ERROR: PROVIDER_AUTH_FAILED}
# Statuses whose message may concern a credential (unauthorized, forbidden, proxy authentication required): their
# message is dropped whatever the type says, so a renamed or different classification fails closed (register V1).
CREDENTIAL_STATUSES = frozenset({401, 403, 407})


def _changed_now(contract: LaunchContract) -> Callable[[], list[str] | None] | None:
    """What the run's progress digest reads as changed now: the workspace's paths that differ from the commit it was
    made from, hashed without storing an object (no side effect on the worker's repository). None without a base."""
    base = contract.extra.get(progress.WORKSPACE_BASE)
    if not base or not contract.workspace:
        return None
    workspace = Path(contract.workspace)

    def read() -> list[str] | None:
        from aew.snapshot.fingerprint import changed_paths  # only a run with a base reads its workspace

        return changed_paths(workspace, str(base), stores=False,
                             cache_patterns=contract.extra.get("cache_patterns", ()),
                             include_ignored=contract.extra.get("include_ignored"))

    return read


# The architecture names OpenCode Desktop gives its CLI folders (``cli\\<version>-<name>``). ``x64`` is the one seen
# (2.2.6, register E235); another joins this when it is seen, never by guess.
DESKTOP_CLI_ARCHITECTURES = ("x64",)


def default_binary() -> Path | None:
    """The pinned CLI: OpenCode Desktop's version-specific copy on Windows, else ``opencode-cli`` on PATH.

    The Desktop keeps each CLI it downloaded under ``%APPDATA%\\ai.opencode.desktop\\cli``, in a folder named for its
    version: the version alone before 2.2.6, and from 2.2.6 the version, a hyphen and the build's architecture
    (``2.2.6-x64``; register E235). Exactly those names are read, the version alone first, then one per name in
    ``DESKTOP_CLI_ARCHITECTURES``: a folder of another version, a pre-release (``2.2.6-rc.1-x64``) or any other
    suffix is never taken for the pin. The Desktop's own copy under ``Programs\\ai.opencode.desktop\\resources``
    is not looked for: its folder names no version, so the pin could not choose it."""
    if sys.platform == "win32" and os.environ.get("APPDATA"):
        cli = Path(os.environ["APPDATA"], "ai.opencode.desktop", "cli")
        version = capabilities.TESTED_VERSIONS[0]
        for name in (version, *(f"{version}-{arch}" for arch in DESKTOP_CLI_ARCHITECTURES)):
            pinned = cli / name / "opencode-cli.exe"
            if pinned.exists():
                return pinned
    found = shutil.which("opencode-cli") or shutil.which("opencode")
    return Path(found) if found else None


def binary_command() -> list[str]:
    configured = os.environ.get(BIN_ENV)
    path = Path(configured) if configured else default_binary()
    if path is None or not path.exists():
        raise HarnessIncompatible(f"no OpenCode binary: {BIN_ENV} names the OpenCode CLI "
                                  f"(tested: {', '.join(capabilities.TESTED_VERSIONS)}); "
                                  f"{agentenv.env_fix(BIN_ENV, secret=False)}",
                                  looked_for=str(path) if path else None)
    return [sys.executable, str(path)] if path.suffix == ".py" else [str(path)]


def server_env(base: dict[str, str], state_dir: Path, *, provider_env: list[str], config: dict[str, Any],
               password: str, provider: str | None = None) -> dict[str, str]:
    """The server's environment: operating-system basics, the provider variables the execution policy names,
    and private OpenCode state. Nothing else from the Lead's environment reaches OpenCode.

    A provider variable that cannot be passed (unset, an AEW variable, OpenCode's own configuration (an ``OPENCODE_*``
    name other than a built-in provider's key), or one holding an AEW credential) refuses the start, naming it: it is
    never dropped silently, which started a run with no key and blamed the provider (``agentenv.provider_env_problems``;
    the launch refuses the same before anything is committed)."""
    keep = agentenv.WINDOWS_KEEP if sys.platform == "win32" else agentenv.POSIX_KEEP
    # SHELL: OpenCode picks the agent's shell from it (else PowerShell on Windows), as for the operator's own use.
    env = {k: v for k, v in base.items() if k.upper() in keep or k.upper() in ("PATH", "SHELL")
           or (sys.platform != "win32" and k.startswith("LC_"))}
    provider_env = netns.worker_provider_names(provider, provider_env)
    problems = agentenv.provider_env_problems(provider_env, base)
    if problems:
        raise HarnessIncompatible("the execution policy's provider_env cannot be passed to the harness server: "
                                  + "; ".join(why for _, why in problems), reason=PROVIDER_ENV_UNUSABLE,
                                  variables=[name for name, _ in problems])
    for name in provider_env:
        env[name] = str(agentenv.lookup(base, name))  # the same lookup the checks use (Windows: any case)
    agentenv.bypass_proxy_for_loopback(env)
    for kind in ("config", "data", "state", "cache"):
        directory = state_dir / f"xdg-{kind}"
        directory.mkdir(parents=True, exist_ok=True)
        env[f"XDG_{kind.upper()}_HOME"] = str(directory)
    tmp = state_dir / "tmp"
    tmp.mkdir(exist_ok=True)
    env.update({"TEMP": str(tmp), "TMP": str(tmp), "TMPDIR": str(tmp),
                "OPENCODE_CONFIG_CONTENT": json.dumps(config, sort_keys=True), "OPENCODE_PASSWORD": password})
    env.update(capabilities.FIXED_SWITCHES)  # last, after the provider variables (register E35)
    return env


def new_message_id() -> str:
    return "msg_" + secrets.token_hex(12)


def declared_only(model: dict[str, Any]) -> bool:
    """Whether a catalog entry is one the server made from AEW's own configuration rather than one it offers: 2.0.18
    lists any model its configuration names, made up from the provider's defaults (measured on the Rocky VM,
    2026-10-24). Such an entry has no family and no release time, and its name is its id; an offered one has its
    catalog's. So the pinned model, which ``projection.relayed`` names to point it at the relay, is still refused at
    launch when the catalog does not offer it, as it was before the relay."""
    return not model.get("family") and not (model.get("time") or {}).get("released") and model.get("name") == model.get(
        "id")


# The relay-route check of the pinned model's family (``relay_family``): its results and the reason it refuses with are
# the harness's closed launch report (``aew.harness.base``), which the supervisor puts on the run's label and passes on
# in its acknowledgement (register E143).


def _served_at(address: Any) -> tuple[str, str, int, str] | None:
    """A catalog address as the relay's upstream is compared: scheme, host, port and base path; None if not one."""
    if not isinstance(address, str):
        return None
    try:
        up = netns.relay.Upstream(address)  # the relay's own reading of an upstream URL
    except ValidationFailed:
        return None
    return up.scheme, up.host, up.port, up.path  # urlsplit's hostname is lower case already


def relay_family(pinned: dict[str, Any], catalog: list[dict[str, Any]], upstream: str) -> dict[str, Any]:
    """Whether the run's provider relay's one upstream serves the pinned model's family (F28 §3.5; the designer's
    terms of 2026-11-06). A model of another family (an Anthropic model behind an OpenAI-style upstream) would have
    its requests sent to an endpoint that does not serve them, failing only at its first model call.

    The model's family is its catalog ``package`` (the SDK its requests are made with), which OpenCode 2.0.18 keeps on
    the relay route (measured 2026-11-06). Its address is not kept, since AEW's projection (``projection.relayed``)
    replaces it with the relay's. The families the upstream serves are read from the same catalog: the packages of the
    provider's other models whose own address is the upstream (each ``opencode/*`` model carries one, and AEW
    overrides only the pinned model's).

    - ``matches``: the model's package is among them;
    - ``mismatch``: it is not, and other models of the provider carry the package, none of them served from the
      upstream: the launch is refused;
    - ``unverified``: there is nothing to decide by, and the launch goes ahead with that recorded: the model states no
      package; no model of the catalog is served from the upstream (a catalog that spells the upstream another way,
      as 2.0.18's embedded snapshot gives Zen as ``opencode.ai/zen/v1`` where the live catalog and
      ``netns.UPSTREAMS`` have ``/inference/openai/v1``, is never refused on a spelling); or no other model carries
      the package, so the pinned model, whose own address is hidden, may be the one that serves it there (the live
      catalog's one ``mistral`` model at the upstream, 2026-11-06). Other carriers only decide between ``mismatch``
      and ``unverified``: they never pass a model. A carrier counts only when it states a readable address of its own
      (not the relay's, which the projection gave the pinned model): one with none says nothing of where it is served.

    Limits:

    - The package stands in for the endpoint. A model whose package other models carry at the upstream but which is
      itself served elsewhere (``openai-compatible`` serves many endpoints) reads ``matches``, and fails at its first
      call as before this check.
    - A package served from two addresses, the pinned model at the upstream and every other carrier elsewhere, is
      refused although the model is served where the relay sends. So is a carrier spelt otherwise in a catalog that
      mixes spellings (a ``zen/v1`` carrier among live addresses); each catalog measured has one spelling.
    - A package of one model really served elsewhere reads ``unverified`` and fails at its first call.
    - Only a provider whose catalog models carry their own address (``netns.CATALOG_ADDRESSED``) can be refused: for
      any other, every model shows the relay's address after the projection, and the check reads ``unverified``."""
    provider, package, pin = pinned.get("providerID"), pinned.get("package"), pinned.get("id")
    want = _served_at(upstream)
    others = [m for m in catalog if m.get("providerID") == provider and m.get("id") != pin and not declared_only(m)]
    served = sorted({str(m.get("package")) for m in others
                     if m.get("package") and want is not None
                     and _served_at((m.get("settings") or {}).get("baseURL")) == want})
    out: dict[str, Any] = {"package": package, "upstream_packages": served}
    if not package or not served:
        return {"check": RELAY_FAMILY_UNVERIFIED, **out}
    if package in served:
        return {"check": RELAY_FAMILY_MATCHES, **out}
    hidden = _served_at((pinned.get("settings") or {}).get("baseURL"))  # the relay's, as the projection set it
    addressed = [m for m in others if _served_at((m.get("settings") or {}).get("baseURL")) not in (None, hidden)]
    carried = any(m.get("package") == package for m in addressed)
    return {"check": RELAY_FAMILY_MISMATCH if carried else RELAY_FAMILY_UNVERIFIED, **out}


# OpenCode Zen's routes (a model's catalog ``package``): a route is declared in the token-semantics table only once it
# is measured (register E200).
ZEN_RESPONSES = "@opencode/ai/providers/openai/responses"


def catalog_routes(catalog: list[dict[str, Any]], table: U.SemanticsTable) -> dict[tuple[str, str], str]:
    """``{(provider, model): route}`` for the catalog's models of each provider ``table`` declares per route
    (``U.resolve_semantics``). A model's route is its catalog ``package``, the SDK its requests are made with, which
    OpenCode 2.2.6 keeps for the model AEW's relay projection re-addresses (measured on the Rocky VM, 2026-11-07, for
    Zen's Responses, Anthropic and OpenAI-compatible models). A model with no package has no route, so it reads
    ``unknown``."""
    routed = {p for by_provider in table.values() for p, entry in by_provider.items() if isinstance(entry, Mapping)}
    return {(str(m["providerID"]), str(m["id"])): str(m["package"]) for m in catalog
            if m.get("providerID") in routed and isinstance(m.get("id"), str) and isinstance(m.get("package"), str)}


class OpenCodeAdapter(HarnessAdapter):
    SYSTEM_RULES = True  # the agent's system text (``projection.system_text``) sends them
    name = "opencode"
    TITLE = "OpenCode"
    # OpenCode reads a built-in provider's key by an ``OPENCODE_`` name too (``agentenv.provider_env_problem``).
    ENV_PREFIXES = ("OPENCODE_",)
    # Use the local HTTP socket-operation timeout as the heartbeat bound. The whole call can take longer.
    STEERING_BOUND_S = REQUEST_TIMEOUT_S
    coordination_live = True
    # Its logged step and inbox events, as generic readers name them (``aew.harness.run_events``).
    NEUTRAL_EVENTS: Mapping[str, tuple[str, Mapping[str, str]]] = {
        "opencode.session.step.started": (STEP_STARTED, {"assistantMessageID": STEP}),
        "opencode.session.step.ended": (STEP_ENDED, {"assistantMessageID": STEP}),
        "opencode.session.inbox.delivered": (INPUT_DELIVERED, {"inboxID": REF}),
    }
    # F28 §3.4-3.5: it calls its provider itself, through the relay in a network of its own, and in connected mode it
    # fetches its model catalog, which a pinned model newer than its embedded one needs (F28 §1, E).
    PROVIDER_RELAY = True
    EGRESS = ("models.opencode.ai:443",)
    # How each provider's reported counters overlap, per qualified OpenCode version (F25, cost and usage ledger v0.2
    # R4 rule 1), pinned by tests/unit/test_usage_conformance.py against the fixtures
    # tests/fixtures/opencode/usage-<version>-openai.json.
    # A provider not named here is `unknown` and is never priced: no other provider is inferred (register F25).
    #
    # 2.0.18 / openai -> disjoint, qualified from source (sst/opencode tag v2.0.18, commit
    # cd9a14a6b688d4021bee381dfd39d2cef9c0f862):
    # - packages/core/src/session/usage.ts:11-19 stores input = nonCachedInputTokens, output = visibleOutputTokens,
    #   reasoning = reasoningTokens, cache.read = cacheReadInputTokens, cache.write = cacheWriteInputTokens;
    # - packages/ai/src/schema/events.ts:20-85: the Usage breakdown fields are non-overlapping, and
    #   visibleOutputTokens = max(0, outputTokens - reasoningTokens);
    # - packages/ai/src/protocols/open-responses.ts:843-859 (openai's default Responses route): nonCached =
    #   input_tokens - (cached_tokens + cache_write_tokens); outputTokens = output_tokens; reasoningTokens =
    #   output_tokens_details.reasoning_tokens.
    # So the stored input excludes cache read and write, and the stored output excludes reasoning.
    #
    # 2.2.6 / openai -> disjoint, measured (tools/harness_qualify `usage.openai`, 2026-11-07, Windows and Linux): each
    # case's stored tokens, from a raw Responses usage through the real server, are the disjoint ones
    # (tests/fixtures/opencode/usage-2.2.6-openai.json). Its source citations are still the v2.0.18 tag's, carried,
    # until they are re-read at v2.2.6 (register E200).
    #
    # 2.2.6 / opencode (Zen), per route: its models reach several protocols, so it is declared per route, never for
    # the provider (U.resolve_semantics); a route not named is `unknown` until it is measured.
    # - ZEN_RESPONSES -> disjoint, measured by a live turn through AEW's relay (E17 part 2, 2026-11-07): the meter's
    #   stored tokens equal Zen's raw usage split into disjoint parts, input less cache reads and cache writes, output
    #   less reasoning (tests/fixtures/opencode/usage-2.2.6-opencode-responses.json).
    #
    # 2.4.5 / openai -> disjoint, measured (tools/harness_qualify `usage.openai`, the bump, 2026-12-05, Linux): every
    # case's stored tokens are the same as 2.2.6's (tests/fixtures/opencode/usage-2.4.5-openai.json). Zen is not
    # declared for 2.4.5: its routes are `unknown` until a live turn through the relay measures them, as 2.2.6's
    # Responses route was.
    token_semantics: U.SemanticsTable = {"2.0.18": {"openai": U.DISJOINT},
                                         "2.2.6": {"openai": U.DISJOINT, "opencode": {ZEN_RESPONSES: U.DISJOINT}},
                                         "2.4.5": {"openai": U.DISJOINT}}

    # The harness capabilities this adapter provides (steering design §7; aew.harness.harness_capabilities).
    harness_capabilities: Mapping[str, Support] = {
        "wake_idle_session": Support(CAP_YES, "`session.prompt`"),
        "queue_until_turn_end": Support(CAP_YES, "`session.prompt` with `delivery: queue`"),
        "steer_running_turn": Support(CAP_YES, "`session.prompt` with `delivery: steer`"),
        "interrupt_turn": Support(CAP_YES, "`session.interrupt`"),
        "read_progress": Support(CAP_YES, "polled: tool parts of `session.message.list` (the meter's poll)"),
        "read_usage": Support(CAP_YES, "polled: the meter (`session.list`, `session.message.list`)"),
        "attach_to_operator_session": Support(CAP_YES, "AEW starts the Lead's server (`serve --stdio`) and the TUI "
                                                       "connects with `--server`; the broker posts and reads only. On "
                                                       "Windows the launch is the same and no wake is posted: the Lead "
                                                       "waits with `harness_wait`", "E210"),
        "mark_non_operator_input": Support(CAP_PARTIAL, "text only: the wake's fixed header, which the model reads "
                                                        "as text; `session.prompt` metadata is not shown to it, and "
                                                        "there is no role of its own"),
        "read_model_list": Support(CAP_YES, "`GET /api/model` on a server started as a launch starts it, with no "
                                            "session"),
        "report_step_and_shell_calls": Support(CAP_PARTIAL, "call/step/reconnect binding on qualified Linux "
                                               f"{capabilities.TESTED_VERSIONS[0]}; "
                                               "Windows runtime NOT RUN and worker wait refused there; deterministic "
                                               "fake/process coverage on both hosts is not runtime qualification",
                                               "E175"),
    }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.server: Server | None = None
        self.client: Client | None = None
        self.events: EventStream | None = None
        self.session: str | None = None
        self.sent: list[str] = []
        self._coordination_prompts: set[str] = set()
        self._staged_coordination: list[str] = []
        self._waking_coordination: set[str] = set()
        self._coordination_input_lock = threading.Lock()
        self._coordination_launch_id: str | None = None
        self.turn = "starting"          # running | held (after a Lead interrupt) | ended
        self.exit_code: int | None = None
        self.detail: str | None = None
        self.reason_code: str | None = None
        self._failed: dict[str, Any] | None = None  # the error of the last `session.execution.failed`, as recorded
        self.health: dict[str, Any] = {}
        self.snapshot: dict[str, Any] | None = None
        self.step_models: list[dict[str, Any]] = []
        self.permission_rejected: list[dict[str, Any]] = []
        self.forms_cancelled: list[str] = []
        self.foreign_sessions: list[str] = []
        self.tool_names: dict[str, str] = {}  # tool call id -> tool name (V2 names a tool only when its input starts)
        self.poll_errors = 0
        self._idle_seen: str | None = None
        self._lead_interrupted = False
        self._lock = threading.RLock()
        self._wait_calls = Calls()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._monitor: threading.Thread | None = None
        self.meter: Meter | None = None
        self.meter_reader = PollReader()  # bound to the meter's own client once the server answers
        self.meter_errors = 0
        self._relayed = False  # the pinned model is named in the server's configuration, for the provider relay
        self._plugin_waits = 0  # the location listings answered "plugins still activating" (PLUGINS_ACTIVATING)
        self._routes: dict[tuple[str, str], str] = {}  # catalog_routes of the server's catalog, for the usage record
        self._relay: str | None = None  # the provider relay's upstream, on the relay route
        self._meter_wake = threading.Event()
        self._meter_stop = threading.Event()
        self._meter_thread: threading.Thread | None = None

    # ------------------------------------------------------------------ launch

    def extra_requirements(self) -> tuple[capabilities.Op, ...]:
        """Further operations a subclass needs (tests: an impossible one proves the probe fails closed)."""
        return ()

    def _relaunch_command(self) -> str:
        """The complete command for recovering this invocation's run."""
        contract = getattr(self, "contract", None)
        if contract is None:
            return "`aew harness status` and its `launch_argv`"
        return f"`aew harness launch {contract.invocation} --prior-value {contract.run}`"

    @classmethod
    def offers_message_wait(cls, platform: str) -> bool:
        """On a platform where some tested version's lifetimes are qualified (:func:`waits.qualified`); the started
        binary's own version is checked again at use (``reports_steps``)."""
        return any(qualified(platform, version) for version in capabilities.TESTED_VERSIONS)

    @classmethod
    def binary_path(cls) -> str | None:
        try:
            return binary_command()[-1]
        except HarnessIncompatible:
            return None

    @classmethod
    def host_check(cls) -> tuple[str, str]:
        try:
            command = binary_command()
        except AEWError as exc:
            return "WARN", f"harness launches are refused here: {exc.message}"
        path = command[-1]
        # Never started here. A script run through Python needs only to be a file; a binary run directly must also
        # be executable by this account.
        if not Path(path).is_file():
            return "WARN", f"harness launches will fail here: {path} is not a file"
        if len(command) == 1 and not os.access(path, os.X_OK):
            return "WARN", f"harness launches will fail here: {path} is not executable by this account"
        return "PASS", (f"OpenCode CLI at {path} (tested versions: {', '.join(cls.tested_versions())}; its version is "
                        "checked at each launch)")

    @classmethod
    def tested_versions(cls) -> tuple[str, ...]:
        return tuple(capabilities.TESTED_VERSIONS)

    @classmethod
    def plan_login_qualified(cls) -> bool:
        return set(cls.tested_versions()).issubset(capabilities.PLAN_LOGIN_QUALIFIED_VERSIONS)

    @classmethod
    def tool_output_cut(cls) -> tuple[int, str] | None:
        """``packages/core/src/tool-output.ts``: MAX_BYTES is 50 KiB as UTF-8 on v2.2.6 (and v2.0.18); truncate keeps
        only whole lines up to it."""
        return 50 * 1024, "https://github.com/anomalyco/opencode/blob/v2.2.6/packages/core/src/tool-output.ts#L14"

    @classmethod
    def operator_state(cls, env: Mapping[str, str]) -> list[tuple[str, str, str]]:
        """Every place AEW's host side reads the operator's OpenCode from (``login.operator_masks`` and
        ``operator_files``, their one owner): the Lead's view holds no operator credential."""
        from aew.harness.opencode import login

        out = [(str(path), " and ".join(variables) or "the operator's OpenCode", "OpenCode's own directory")
               for path, variables in login.operator_masks(env).items()]
        out += [(str(path), " and ".join(variables) or "the operator's OpenCode",
                 "OpenCode's configuration file" if variables == ("OPENCODE_CONFIG",) else "OpenCode's login database")
                for path, variables in login.operator_files(env).items()]
        return out

    @classmethod
    def describe_projection(cls, contract: LaunchContract, state_dir: str) -> dict[str, Any]:
        """``aew harness config opencode <invocation>``: the run's configuration, session body, exposed skills, prompt
        size and the names of its server's private environment (never a value)."""
        config = projection.invocation_config(contract, private_dirs=projection.private_output_dirs(
            state_dir, os.sep, scratch=os.path.realpath(contract.scratch)),
            skills_dir=projection.skills_at(state_dir, os.sep))
        directory = os.path.realpath(contract.workspace)
        return {"config": config, "session": projection.session_body(contract, directory, config["permissions"]),
                "skills": projection.skills(contract),
                "prompt": {"bytes": len(contract.prompt.encode("utf-8")), "pack_sha256": contract.pack_sha256},
                "server_env": {"provider_variables": contract.extra.get("provider_env") or [],
                               "private": ["XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME",
                                           "OPENCODE_CONFIG_CONTENT", *capabilities.FIXED_SWITCHES,
                                           "OPENCODE_PASSWORD (random, per run)"]},
                "agent_env": ["operating-system basics", "PATH (aew first)", "PYTHONUTF8", "AEW_INVOCATION", "AEW_RUN",
                              "AEW_WORK_UNIT", "AEW_AGENT_ENDPOINT", "AEW_AGENT_KEY"]}

    @staticmethod
    def projected_config(contract: LaunchContract, state: str | None = None,
                         network: dict[str, Any] | None = None) -> dict[str, Any]:
        """The run's projected configuration before its provider relay (``projection.relayed``, which needs the run's
        network): the one owner for a launch and for the key ``aew doctor`` caches the harness's model list under
        (``aew.harness.model_list.cache_key``; register E153). ``state`` is the run's harness state directory (default:
        the contract's run directory's ``harness``); ``network`` its network's label, or None on the host's."""
        state = state if state is not None else os.path.realpath(os.path.join(contract.run_dir, "harness"))
        scratch = os.path.realpath(contract.scratch) if contract.scratch else ""
        return projection.invocation_config(
            contract, private_dirs=projection.private_output_dirs(state, os.sep, scratch=scratch),
            skills_dir=projection.skills_at(state, os.sep),
            network=network,  # the agent is told what it reaches
            unavailable_tools=list(contract.extra.get(UNAVAILABLE_TOOLS) or []),  # and what it goes without
            available_tools=contract.extra.get(AVAILABLE_TOOLS))  # and what it has, by name

    @staticmethod
    def model_list_binary() -> str | None:
        """The harness binary a launch from here starts (``binary_command``), for the model list's cache key; raises
        where there is none, as a launch does."""
        return binary_command()[-1]

    def _start_server(self, contract: LaunchContract, agent_env: dict[str, str], *,
                      timeout: float = START_TIMEOUT_S, metered: bool = True) -> dict[str, Any]:
        """The run's server, started as a launch starts it: its projected configuration (relayed when the run has a
        provider relay), written to the state directory, its environment, its network and its process tree. Returns
        the configuration. One owner for :meth:`launch` and :meth:`read_model_list` (register E153)."""
        self.contract = contract
        self.state_dir = self.run_dir / "harness"
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.directory = os.path.realpath(contract.workspace)  # 8.3 short paths break OpenCode's project detection
        network = self.tree.network  # a network of the run's own (F28; STG-05 CS-3b), or None
        self.skills = projection.skills(contract)  # as the supervisor copied them (aew.skills.deliver)
        config = self.projected_config(contract, os.path.realpath(self.state_dir),
                                       network.describe() if network is not None else None)
        base = network.provider_base() if network is not None else None
        self._relayed = base is not None
        if base is not None:
            assert network is not None and network.relay is not None  # a provider base is only a relay's
            self._relay = network.relay.upstream.url
            config = projection.relayed(config, contract.execution_profile, base)
        (self.state_dir / "opencode-config.json").write_text(json.dumps(config, indent=1, sort_keys=True),
                                                             encoding="utf-8")
        command = binary_command()
        if metered:
            self._start_meter(contract)  # before any server exists: no server, and so no prompt, without a live file
        names = list(contract.extra.get("provider_env") or [])
        plan_provider = (str(contract.execution_profile["provider"])
                         if contract.execution_profile.get("credential") == "plan_login" else None)
        if plan_provider is not None:
            names = [name for name in names if name != netns.PROVIDER_KEY_ENV.get(plan_provider)]
        if network is not None and network.stored_key_variable is not None:
            names = [name for name in names if name != network.stored_key_variable]
        env = server_env(dict(os.environ), self.state_dir, provider_env=names,
                         provider=contract.execution_profile.get("provider"),
                         config=config, password=secrets.token_urlsafe(32))
        if agent_env.get(weaker_register.MARKER):  # a weaker run's server, and all it starts, carry its marker too
            env[weaker_register.MARKER] = agent_env[weaker_register.MARKER]
        if network is not None:  # the provider's variables are sentinels inside; the relay holds the values
            env = network.harness_env(env)
            serialized = json.dumps(config)
            leaked = network.leaks(*env.values(), serialized)
            network.record_credential_check(self.run_dir, env, serialized, gate_matches=leaked)
            if leaked:  # F28 §3.6, row 6: never started with a provider secret in its reach
                raise HarnessIncompatible(f"the value of {', '.join(leaked)} would reach the run's sandbox in the "
                                          "harness's environment or configuration, so the harness was not started; "
                                          "keep the provider's key out of every other variable and setting",
                                          reason=KEY_IN_SANDBOX, variables=leaked)
        spawn = self.tree.spawn if network is None else functools.partial(self.tree.spawn, network_shim=True)
        if plan_provider is not None:
            if network is None or plan_provider not in network.login_sentinels:
                raise HarnessIncompatible("the plan login needs the provider relay on Linux", reason="plan_login_route")
            self._seed_plan_login(command, env, plan_provider, network.login_sentinels[plan_provider])
        self.server = Server.start(spawn, command, env=env, cwd=self.directory, log_path=self.state_dir / "server.log",
                                   timeout=timeout, **({"port": netns.SERVER_PORT, "unix": network.server_socket}
                                                       if network is not None else {}))
        del env
        self.client = self.server.client
        return config

    def _seed_plan_login(self, command: list[str], env: dict[str, str], provider: str, sentinel: str) -> None:
        from aew.engine.lock import FileLock
        from aew.errors import LockTimeout
        from aew.harness.opencode import login

        # Neither offline command gets the relay shim. SQLite backs up the empty store before the sentinel is inserted.
        def offline(*args: str) -> str:
            # Each short-lived command owns its group. The server needs a fresh tree for its own lifetime.
            offline_tree = procs.ProcessTree(layout=self.tree.layout, require_layout=True)
            try:
                child = offline_tree.spawn([*command, *args], cwd=self.directory, env=env, stdin=subprocess.DEVNULL,
                                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
                try:
                    output, _ = child.communicate(timeout=PLAN_SEED_COMMAND_TIMEOUT_S)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.communicate(timeout=PLAN_SEED_KILL_TIMEOUT_S)
                    raise
                if child.returncode:
                    raise subprocess.CalledProcessError(child.returncode, args)
                return output.strip()
            finally:
                offline_tree.close()

        db = self.state_dir / login.STORE_REL
        try:
            version = capabilities.cli_version(offline("--version"))
            if version not in capabilities.TESTED_VERSIONS or version not in capabilities.PLAN_LOGIN_QUALIFIED_VERSIONS:
                raise HarnessIncompatible("this OpenCode binary is not qualified for a worker plan login",
                                          reason="plan_login_version")
            cache = self.run_dir.parent.parent / "plan-login-seeds"
            cache.mkdir(exist_ok=True)
            seed = cache / f"opencode-{version}.db"
            login.own_store(seed, self.run_dir.parent.parent)
            login.own_store(db, self.state_dir)
            with FileLock(seed.with_suffix(".lock"), timeout=PLAN_SEED_LOCK_TIMEOUT_S):
                if seed.is_file():
                    db.parent.mkdir(parents=True, exist_ok=True)
                    if db.exists():
                        raise FileExistsError
                    shutil.copyfile(seed, db)
                else:
                    offline("session", "list")
                if not db.is_file():
                    raise FileNotFoundError
                login.own_store(db, self.state_dir)
                with closing(sqlite3.connect(db, timeout=login.BUSY_TIMEOUT_S)) as con:
                    login.require_schema(con, "credential", login.CREDENTIAL_SCHEMA)
                    if con.execute("SELECT 1 FROM credential LIMIT 1").fetchone():
                        raise sqlite3.DatabaseError("the seed has a credential")
                    if not seed.exists():
                        temp = seed.with_suffix(".tmp")
                        try:
                            with closing(sqlite3.connect(temp)) as empty:
                                con.backup(empty)
                            temp.replace(seed)
                        finally:
                            temp.unlink(missing_ok=True)
                    now = int(time.time() * 1000)
                    method = login.PLAN_METHODS[provider]
                    value = {"type": "oauth", "methodID": method, "access": sentinel,
                             "refresh": login.RELAY_NO_REFRESH, "expires": now + 365 * 86400 * 1000,
                             "metadata": {}}
                    with con:
                        con.execute(login.CREDENTIAL_INSERT, (f"cred_aew_{provider}", provider, "AEW relay",
                                    json.dumps(value), method, 1, now, now))
        except (OSError, sqlite3.Error, subprocess.SubprocessError, LockTimeout, ContainmentUnavailable):
            raise HarnessIncompatible("OpenCode could not prepare the private plan login seed",
                                      reason="plan_login_seed") from None

    def launch(self, contract: LaunchContract, agent_env: dict[str, str]) -> dict[str, Any]:
        config = self._start_server(contract, agent_env)
        assert self.server is not None and self.client is not None
        rules = config["permissions"]
        self._bind_meter()
        self.emit({"event": "opencode.server", "pid": self.server.proc.pid, "start_s": round(self.server.started_s, 3)})
        self.health = self._health(contract, config)
        if self.meter is not None and self.health.get("version"):
            self.meter.version = str(self.health["version"])  # semantics follow the version that runs, as collect()'s
        body = projection.session_body(contract, self.directory, rules)
        self.session = str(self.client.post("/api/session", body)["data"]["id"])
        if self.meter is not None:
            self.meter.main_session = self.session
        self.client.put(f"/api/session/{self.session}/environment", {"variables": dict(agent_env)})
        self.events = EventStream(self.client, self._on_event, self.server.alive, on_drop=self._stream_dropped,
                                  on_reconnect=self._stream_reconnected)
        self.events.start()
        self._monitor = threading.Thread(target=self._watch, name="aew-opencode-monitor", daemon=True)
        self._monitor.start()
        self._set_prompt_state("posting", required=True)  # immediately before the prompt's POST (M6, R2-m3)
        self.deliver_contract(contract)
        self._set_prompt_state("posted")
        return {"harness": self.name, "version": self.health.get("version"), "session": self.session,
                "state_dir": str(self.state_dir), "server_pid": self.server.proc.pid, "health": self.health,
                "model": projection.model_ref(contract.execution_profile), "skills": self.skills,
                "projection_sha256": hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest(),
                "context": {"prompt_bytes": len(contract.prompt.encode("utf-8")),
                            "system_bytes": len(config["agents"][projection.AGENT]["system"].encode("utf-8"))}}

    @classmethod
    def launch_bound_s(cls) -> float:
        """``launch``'s steps in series, each at its own timeout: the server's address; ``/api/info``; the schema; the
        catalog and the agent projection, each waited for up to ``CATALOG_WAIT_S`` with a request in flight at the end;
        the stored-credential check, the session, its environment and the first prompt; the event stream's connect."""
        request = REQUEST_TIMEOUT_S
        return (START_TIMEOUT_S + request + OPENAPI_TIMEOUT_S + 2 * (CATALOG_WAIT_S + request) + 4 * request
                  + EVENT_CONNECT_S + 2 * (PLAN_SEED_COMMAND_TIMEOUT_S + PLAN_SEED_KILL_TIMEOUT_S)
                  + PLAN_SEED_LOCK_TIMEOUT_S)

    # ------------------------------------------------------------------ live usage (F25 L2)

    def _start_meter(self, contract: LaunchContract) -> None:
        """The run's meter, and its ``seq 0, unsent`` sample, before the server starts. A failed write refuses the
        launch: a server, and so a prompt, never exists without a live file (plan v4 R3-m3)."""
        self.meter = Meter(self.meter_reader, source={"kind": "run", "id": self.run_dir.name},
                           version=capabilities.TESTED_VERSIONS[0], semantics_table=self.token_semantics,
                           s_pot=RUN_S_POT, state_path=self.run_dir / runlog.LIVE_STATE_FILE,
                           live_path=self.run_dir / runlog.LIVE_FILE, request_timeout_s=METER_REQUEST_S,
                           pinned_model=model_key(projection.model_ref(contract.execution_profile)),
                           progress=progress.Tracker(run=self.run_dir.name, workspace=contract.workspace,
                                                     scope_paths=contract.extra.get(progress.SCOPE_PATHS),
                                                      clock=time.time, changed=_changed_now(contract),
                                                      messaging=(contract.extra.get("coordination") or {}).get(
                                                          "messaging") == "enabled",
                                                      consult=contract.extra.get(progress.CONSULT) is True),
                           progress_path=self.run_dir / runlog.PROGRESS_FILE)
        try:
            self.meter.set_prompt_state("unsent")
        except OSError as exc:
            raise HarnessLaunchFailed(f"the run's live usage file could not be written ({type(exc).__name__}: "
                                      f"{exc}); no server was started") from None

    def meter_client(self) -> Client:
        """The meter's own client: never the adapter's, so a slow 30 s request of ``_poll`` cannot delay a sample."""
        assert self.server is not None
        return Client(self.server.url, self.server.password, unix=self.server.unix)

    def _bind_meter(self) -> None:
        """Once the server answers, the meter polls it every second in every turn state, until ``terminate``."""
        if self.meter is None or self.server is None:
            return
        self.meter_reader.client = self.meter_client()
        self._meter_thread = threading.Thread(target=self._meter_loop, name="aew-opencode-meter", daemon=True)
        self._meter_thread.start()

    def _meter_loop(self) -> None:
        while not self._meter_stop.is_set():
            self._meter_tick()
            self._meter_wake.wait(METER_POLL_S)
            self._meter_wake.clear()

    def _meter_tick(self) -> None:
        """One meter poll. Its failures are the meter's own (``meter.errors``), never the run's."""
        if self.meter is None or self._meter_stop.is_set():
            return
        try:
            self.meter.poll()
        except Exception as exc:  # noqa: BLE001 - a meter failure never ends or delays the run
            self.meter_errors += 1
            self.emit({"event": "opencode.meter_error", "error": f"{type(exc).__name__}: {str(exc)[:200]}"})

    def _set_prompt_state(self, prompt_state: str, *, required: bool = False) -> None:
        """``posting`` must be on file before the prompt is posted, or a delivered prompt could read as never launched:
        a failed write refuses the launch. ``posted`` only narrows ``posting``, so its failure is counted."""
        if self.meter is None:
            return
        try:
            self.meter.set_prompt_state(prompt_state)
        except OSError as exc:
            if required:
                raise HarnessLaunchFailed(f"the run's live usage file could not record the prompt as {prompt_state} "
                                          f"({type(exc).__name__}: {exc}); the prompt was not sent") from None
            self.meter_errors += 1

    def _final_sample(self) -> None:
        """Take a fresh final sample and stop the meter's thread, in at most ``METER_FINAL_S`` all told. A poll in
        flight is cancelled at its next request and never waited for (PR #197 review, M1): the final read runs beside
        it, and a poll that has not committed when polls are cancelled never commits, so nothing is written after this
        returns; one that committed first is carried into the final sample, never lowered (PR #197 review, N1)."""
        t0 = time.monotonic()
        self._meter_stop.set()
        self._meter_wake.set()
        if self.meter is not None:
            self.meter.cancel_polls()
            try:
                self.meter.final(budget_s=METER_FINAL_S - METER_WRITE_MARGIN_S)
            except Exception as exc:  # noqa: BLE001 - the server is closed and the run ends whatever the meter met
                self.meter_errors += 1
                self.emit({"event": "opencode.meter_error", "error": f"final: {type(exc).__name__}: {str(exc)[:200]}"})
        if self._meter_thread is not None:  # a daemon thread: one still in a request ends on its own, never committing
            self._meter_thread.join(max(0.0, METER_FINAL_S - (time.monotonic() - t0)))

    def deliver_contract(self, contract: LaunchContract) -> None:
        """The first prompt: the launch contract (subclasses in tests act without a model instead)."""
        try:
            self._coordination_launch_id = self._prompt(contract.prompt)
        except OpenCodeUnavailable:
            assert self.server is not None
            try:  # a server that was healthy and then died while taking the contract crashed: it did not fail to start
                self.server.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                raise
            self._server_gone()

    def _probe_version(self, *, messaging: bool = False) -> tuple[Any, Any]:
        """The server's version and served schema, refused where they lack what AEW needs."""
        assert self.client is not None
        version = (self.client.get("/api/info") or {}).get("version")
        spec = self.client.get("/openapi.json", timeout=OPENAPI_TIMEOUT_S)
        gaps = capabilities.version_problems(version) + capabilities.problems(
            spec, self.extra_requirements(), messaging=messaging)
        if gaps:
            raise HarnessIncompatible(f"OpenCode {version} lacks what AEW needs: " + "; ".join(gaps),
                                      version=version, problems=gaps)
        return version, spec

    def _health(self, contract: LaunchContract, config: dict[str, Any]) -> dict[str, Any]:
        t0 = time.monotonic()
        version, spec = self._probe_version(
            messaging=(contract.extra.get("coordination") or {}).get("messaging") == "enabled")
        probe_s = time.monotonic() - t0
        model = self._await_model(contract.execution_profile)
        loaded = self._await_projection(config)
        stored = self._stored_credentials(spec)
        return {"version": version, "tested": version in capabilities.TESTED_VERSIONS, "stored_credentials": stored,
                "openapi_sha256": hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest(),
                "probe_s": round(probe_s, 3), **model, **loaded,
                "plugin_waits": self._plugin_waits}  # both waits' count, the model's and the agent's (#364 n1)

    def _stored_credentials(self, spec: Any) -> int:
        """E17: the agent can read the server's credential endpoint. An API-key worker's store must be empty.
        A plan worker must see exactly its synthetic row, so that route also requires the endpoint."""
        assert self.client is not None
        from aew.harness.opencode import login

        network = self.tree.network
        expected = network.login_sentinels if network is not None else {}
        paths = spec.get("paths") if isinstance(spec, dict) else None
        route = paths.get(CREDENTIALS) if isinstance(paths, dict) else None
        try:
            found = self.client.get(CREDENTIALS) if isinstance(route, dict) and "get" in route else None
        except OpenCodeError:
            if not expected:
                raise
            found = None  # the endpoint can carry credential values; its failure body stays out of the refusal
        items = found.get("data") if isinstance(found, dict) else found
        if expected:
            provider, sentinel = next(iter(expected.items()))
            if len(expected) == 1 and isinstance(items, list) and len(items) == 1 and isinstance(items[0], dict):
                item = items[0]
                value = item.get("value")
                if (item.get("id") == f"cred_aew_{provider}" and isinstance(value, dict)
                        and value.get("access") == sentinel and value.get("refresh") == login.RELAY_NO_REFRESH):
                    return 1
            raise HarnessIncompatible("OpenCode could not verify the run's one synthetic plan login",
                                      reason="plan_login_seed_check")
        count = len(items) if isinstance(items, (list, dict)) else int(bool(items))
        if count:
            raise HarnessIncompatible(f"the run's OpenCode server holds {count} stored credential(s), which its agent "
                                      "could read; a run's server state must start empty", stored_credentials=count)
        return 0

    def _location_list(self, path: str) -> list[dict[str, Any]] | None:
        """``path``'s listing for the run's location, or None while the location's plugins are still activating
        (:func:`plugins_activating`); any other error is raised."""
        assert self.client is not None
        try:
            return (self.client.get(path, location(self.directory)) or {}).get("data") or []
        except OpenCodeError as exc:
            if not plugins_activating(exc):
                raise
            self._plugin_waits += 1
            return None

    def _plugins_never_activated(self, path: str, waited_s: float) -> HarnessIncompatible:
        return HarnessIncompatible(
            f"OpenCode's plugins for the run's location did not finish activating within {waited_s:.0f}s (GET {path} "
            f"kept answering 503: {PLUGINS_ACTIVATING!r}); a plugin may be waiting on a fetch the run's network "
            f"refuses; relaunch with {self._relaunch_command()}", plugin_waits=self._plugin_waits,
            # A wait that ran out, like the catalog's: timing-dependent, never a lasting incompatibility.
            launch_cause=PLUGINS_TIMEOUT)

    def _await_model(self, profile: dict[str, Any]) -> dict[str, Any]:
        """The pinned model and variant, from a catalog that fills in asynchronously. Never a fallback."""
        assert self.client is not None
        ref = projection.model_ref(profile)
        t0 = time.monotonic()
        first_seen: float | None = None
        catalog: list[dict[str, Any]] = []
        declared = False
        while True:
            listed = self._location_list("/api/model")
            if listed is None:  # the location's plugins are still activating: not yet
                if time.monotonic() - t0 > CATALOG_WAIT_S:
                    raise self._plugins_never_activated("/api/model", time.monotonic() - t0)
                time.sleep(0.25)
                continue
            catalog = listed
            match = next((m for m in catalog if m.get("providerID") == ref["providerID"] and m.get("id") == ref["id"]),
                         None)
            now = time.monotonic()
            # Listed only because the relay projection names it: not offered, so wait for the catalog as if absent.
            declared = match is not None and self._relayed and declared_only(match)
            if declared:
                match = None
            if match is not None:
                if ref["providerID"] == "opencode":
                    problem = model_pricing.paid_base_problem(match)
                    if problem:
                        raise HarnessIncompatible(problem, model=ref)
                variants = [v.get("id") for v in match.get("variants") or []]
                # Each refusal of the pin, here and the catalog's below, names the way on: a new invocation where the
                # pin must change, a relaunch where the cause is outside it (ADR-0010; CS-4 addendum 11; #304 m1).
                if "variant" in ref and ref["variant"] not in variants:
                    raise HarnessIncompatible(
                        f"model {ref['providerID']}/{ref['id']} has no variant {ref['variant']!r} (the pinned effort); "
                        f"it offers {variants or 'none'}; dispatch a new invocation with --profile or --model, or with "
                        "another --effort (a relaunch reuses this one's pin, ADR-0010); once OpenCode offers the "
                        f"variant, relaunch with {self._relaunch_command()}", model=ref)
                if match.get("enabled") is False:
                    raise HarnessIncompatible(f"model {ref['providerID']}/{ref['id']} is disabled in this OpenCode; "
                                              f"enable it in OpenCode and relaunch with {self._relaunch_command()}, "
                                              "or dispatch a new invocation with --profile or --model", model=ref)
                found = {"catalog_wait_s": round(now - t0, 3), "catalog_size": len(catalog), "variants": variants}
                self._routes = catalog_routes(catalog, self.token_semantics)
                if self.meter is not None:
                    self.meter.routes = self._routes
                if self._relay is not None:
                    found["relay_family"] = self._require_relay_family(match, catalog, ref)
                return found
            if catalog and first_seen is None:
                first_seen = now
            if now - t0 > CATALOG_WAIT_S or (first_seen is not None and now - first_seen > CATALOG_SETTLE_S):
                providers = sorted({str(m.get("providerID")) for m in catalog})
                raise HarnessIncompatible(
                    f"model {ref['providerID']}/{ref['id']} is not offered by this OpenCode "
                    f"({len(catalog)} models from {providers or 'no provider'} after {now - t0:.0f}s"
                    + ("; it is listed only because AEW names it in the server's configuration, to send it through "
                       "the run's provider relay (F28 §3.5)" if declared else "")
                    + "); check the execution policy and the provider variables it names; if the pinned model is what "
                      "is wrong, dispatch a new invocation with --profile or --model (a relaunch reuses this one's "
                      f"pin, ADR-0010); otherwise fix the variable and relaunch with {self._relaunch_command()}",
                    model=ref,
                    # Timing-dependent (the catalog fills in asynchronously): never read as a lasting incompatibility
                    # (M4-E E8a; PR #185 review, F1).
                    launch_cause=CATALOG_TIMEOUT)
            time.sleep(0.25)

    def read_model_list(self, contract: LaunchContract, agent_env: dict[str, str], *,
                        until: float) -> dict[str, Any]:
        """The harness's model list as a launch of ``contract`` would read it (``aew doctor``; register E153): its
        server started by :meth:`launch`'s own start (the binary, the projected configuration for the contract's
        provider and model, its environment, network and process tree), the catalog read as :meth:`_await_model`
        reads it, and nothing more: no session and no model call. ``agent_env`` carries what a launch's server gets of
        it: the weaker-context marker. The read ends once the contract's pinned model is listed, or once the catalog
        has settled without it (``CATALOG_SETTLE_S``, as a launch waits), and by ``until`` (a monotonic time: the
        launch's own start deadline) in any case. Returns ``{"version", "models": [{"providerID", "id", "variants",
        "enabled"}], "complete", "empty"}``: ``complete`` only when the pin is listed or a catalog that offers
        something has settled; ``empty`` when the wait ran out with nothing offered, which a launch refuses as
        timing-dependent (``CATALOG_TIMEOUT``), never as a lasting answer (review of #367, F1). A model the server lists
        only because the relay projection names it is not one it offers (:func:`declared_only`), and is left out. The
        caller's process tree ends the server."""
        remaining = until - time.monotonic()
        if remaining <= 0:
            raise HarnessLaunchFailed("no time was left to start the OpenCode server")
        self._start_server(contract, agent_env, timeout=min(START_TIMEOUT_S, remaining), metered=False)
        assert self.client is not None and self.server is not None
        wanted = projection.model_ref(contract.execution_profile)
        try:
            version, spec = self._probe_version()
            if contract.execution_profile.get("credential") == "plan_login":
                self._stored_credentials(spec)
            t0 = time.monotonic()
            first_seen: float | None = None
            while True:
                catalog = (self.client.get("/api/model", location(self.directory)) or {}).get("data") or []
                offered = [m for m in catalog if not (self._relayed and declared_only(m))]
                now = time.monotonic()
                listed = {(str(m.get("providerID")), str(m.get("id"))) for m in offered}
                done = (wanted["providerID"], wanted["id"]) in listed
                if catalog and first_seen is None:
                    first_seen = now
                settled = (now - t0 > CATALOG_WAIT_S
                           or (first_seen is not None and now - first_seen > CATALOG_SETTLE_S))
                if done or settled or now >= until:
                    return {"version": version, "complete": done or (settled and bool(offered)),
                            "empty": settled and not done and not offered,
                            "models": [{"providerID": str(m.get("providerID")), "id": str(m.get("id")),
                                        "variants": [str(v.get("id")) for v in m.get("variants") or []],
                                        "enabled": m.get("enabled") is not False,
                                        **({"price_problem": model_pricing.paid_base_problem(m)}
                                           if m.get("providerID") == "opencode" else {})} for m in offered]}
                time.sleep(min(0.25, max(0.0, until - now)))
        finally:
            self.server.close(wait_s=3.0)

    def _require_relay_family(self, match: dict[str, Any], catalog: list[dict[str, Any]],
                              ref: dict[str, Any]) -> dict[str, Any]:
        """The relay-route check of the pinned model's family (``relay_family``): a mismatch is refused now, naming
        both families and both ways on, rather than at the model's first call; otherwise its result is kept in the
        launch record."""
        assert self._relay is not None
        upstream = self._relay
        found = relay_family(match, catalog, upstream)
        if found["check"] == RELAY_FAMILY_MISMATCH:
            raise HarnessIncompatible(
                f"model {ref['providerID']}/{ref['id']} is a {found['package']} model, but the run's provider relay "
                f"sends only to {upstream}, which this OpenCode's catalog serves "
                f"{', '.join(found['upstream_packages'])} models from, so its requests would go to an endpoint that "
                "does not serve them; dispatch a new invocation with --profile or --model naming a model of a family "
                f"it serves ({', '.join(found['upstream_packages'])}), or the operator sets "
                f"containment.network.upstreams.{ref['providerID']} to an address that serves {found['package']} "
                f"models and relaunches with {self._relaunch_command()}", model=ref, package=found["package"],
                upstream=upstream, upstream_packages=found["upstream_packages"], reason=RELAY_FAMILY_REFUSED)
        return found

    def _await_projection(self, config: dict[str, Any]) -> dict[str, Any]:
        """The server must have loaded AEW's agent exactly as projected: its system text, the pinned model and
        effort, the step limit, and AEW's rules as the last (winning) part of its permissions, followed by nothing
        but denials (``projection.rules_hold``). Agents load asynchronously, like the catalog."""
        assert self.client is not None
        want = config["agents"][projection.AGENT]
        pinned = (want["model"]["providerID"], want["model"]["model"], want["model"].get("variant") or "default")
        t0 = time.monotonic()
        first_seen: float | None = None
        while True:
            listed = self._location_list("/api/agent")
            if listed is None:  # the location's plugins are still activating: not yet
                if time.monotonic() - t0 > CATALOG_WAIT_S:
                    raise self._plugins_never_activated("/api/agent", time.monotonic() - t0)
                time.sleep(0.25)
                continue
            agents = listed
            mine = next((a for a in agents if a.get("id") == projection.AGENT), None)
            now = time.monotonic()
            if mine is not None:
                model = mine.get("model") or {}
                rules = list(mine.get("permissions") or [])
                checks = (("system text", mine.get("system") == want["system"]),
                          ("model", (model.get("providerID"), model.get("id"), model.get("variant") or "default")
                           == pinned),
                          ("step limit", mine.get("steps") == want.get("steps")),
                          ("permissions", (why := projection.rules_hold(rules, want["permissions"])) is None))
                differs = [name for name, same in checks if not same]
                if differs:
                    raise HarnessIncompatible(f"OpenCode loaded AEW's agent with a different {', '.join(differs)}: the "
                                              "projection was not applied as written", differs=differs,
                                              **({"permissions": why} if why else {}))
                return {"projection_loaded_s": round(now - t0, 3), "agent_rules": len(rules)}
            if agents and first_seen is None:
                first_seen = now
            if now - t0 > CATALOG_WAIT_S or (first_seen is not None and now - first_seen > CATALOG_SETTLE_S):
                raise HarnessIncompatible("OpenCode did not load AEW's agent: its configuration "
                                          "(OPENCODE_CONFIG_CONTENT) was not applied",
                                          agents=sorted(str(a.get("id")) for a in agents),
                                          # A wait that ran out, like the catalog's: a slow server and one that ignored
                                          # the configuration look the same here (M4-E E8a; PR #185 review, F3).
                                          launch_cause=AGENT_LOAD_TIMEOUT)
            time.sleep(0.25)

    # ------------------------------------------------------------------ prompts

    def _prompt(self, text: str, delivery: str | None = None) -> str:
        assert self.client is not None and self.session is not None
        mid = new_message_id()
        with self._lock:  # recorded first, so a poll never mistakes the previous turn's idle for this one's
            if self.turn == "ended":  # nothing watches an ended run: reviving it would leave it hanging (audit I3)
                raise HarnessError("this run's harness turn has ended, so the message was not delivered; "
                                   f"relaunch the run to continue it ({self._relaunch_command()})")
            self.sent.extend(m for m in self._staged_coordination if m not in self.sent)
            self.sent.append(mid)
            self.turn = "running"
            self._idle_seen = None
        body: dict[str, Any] = {"id": mid, "text": text}
        if delivery:
            body["delivery"] = delivery
        try:
            self.client.post(f"/api/session/{self.session}/prompt", body)
        except (OpenCodeError, OpenCodeUnavailable):
            with self._lock:
                self.sent.remove(mid)
            raise
        self.emit({"event": "opencode.prompt", "message": mid, "delivery": delivery or "steer",
                   "bytes": len(text.encode("utf-8"))})
        self._wake.set()
        return mid

    def coordination_launch_prompt(self) -> str | None:
        return self._coordination_launch_id

    def coordination_post(self, prompt_id: str, text: str, metadata: dict[str, str], *, retry: bool,
                          delivery: str = "steer", wake: bool = False) -> str:
        with self._coordination_input_lock:
            return self._coordination_post(prompt_id, text, metadata, retry=retry, delivery=delivery, wake=wake)

    def _coordination_post(self, prompt_id: str, text: str, metadata: dict[str, str], *, retry: bool,
                           delivery: str, wake: bool) -> str:
        assert self.client is not None and self.session is not None
        with self._lock:
            if self.turn == "ended":
                return "session_lost"
            staged = not wake and (self.turn == "held" or self._lead_interrupted
                                   or (retry and self.turn != "running"))
            waking = wake and (self.turn == "held" or self._lead_interrupted)
            self._coordination_prompts.add(prompt_id)
            if waking:
                self._waking_coordination.add(prompt_id)
            if not (staged or waking or prompt_id in self.sent):
                self.sent.append(prompt_id)
                self._idle_seen = None
        try:
            receipt = self.client.post(
                f"/api/session/{self.session}/prompt",
                {"id": prompt_id, "text": text, "delivery": delivery, "metadata": metadata, "resume": not staged},
                timeout=2,
            )
        except OpenCodeUnavailable:
            return "uncertain"
        except OpenCodeError as exc:
            if exc.status >= 500:
                return "uncertain"
            if exc.status == 409:
                return "id_conflict"
            if exc.status == 404 and self._session_missing(exc):
                return "session_lost"
            return "rejected"
        item = receipt.get("data") if isinstance(receipt, dict) else None
        payload = item.get("payload") if isinstance(item, dict) else None
        if not isinstance(item, dict) or not isinstance(payload, dict) or (
                payload.get("text") != text or item.get("id") != prompt_id or item.get("delivery") != delivery):
            return "delivery_mismatch"
        if staged:
            with self._lock:
                if prompt_id not in self._staged_coordination:
                    self._staged_coordination.append(prompt_id)
        else:
            self._observe_coordination_wake(prompt_id)
        self.emit({"event": "opencode.prompt", "message": prompt_id, "delivery": delivery,
                   "resume": not staged, "staged": staged, "bytes": len(text.encode("utf-8"))})
        self._wake.set()
        return "offered"

    def coordination_admission(self, prompt_id: str, text: str | None = None, *, timeout: float = 2.0) -> str:
        assert self.client is not None and self.session is not None
        try:
            receipt = self.client.get(f"/api/session/{self.session}/message/{prompt_id}", timeout=timeout)
        except OpenCodeUnavailable:
            return "unknown"
        except OpenCodeError as exc:
            if exc.status == 404:
                return "session_lost" if self._session_missing(exc) else "pending"
            return "unknown"
        item = receipt.get("data") if isinstance(receipt, dict) else None
        if not isinstance(item, dict) or item.get("id") != prompt_id:
            return "delivery_mismatch"
        if text is not None and item.get("text") != text:
            return "delivery_mismatch"
        self._observe_coordination_wake(prompt_id)
        return "admitted"

    def _observe_coordination_wake(self, prompt_id: str) -> None:
        """Only an accepted waking input can put a held adapter back on its ordinary watch path."""
        with self._lock:
            if prompt_id not in self._waking_coordination:
                return
            self._waking_coordination.remove(prompt_id)
            if self.turn == "ended":
                return
            self.sent.extend(m for m in self._staged_coordination if m not in self.sent)
            if prompt_id not in self.sent:
                self.sent.append(prompt_id)
            self.turn = "running"
            self._lead_interrupted = False
            self._idle_seen = None

    def coordination_abandon(self, prompt_id: str) -> None:
        with self._lock:
            self._coordination_prompts.discard(prompt_id)
            self._waking_coordination.discard(prompt_id)
            if prompt_id in self.sent:
                self.sent.remove(prompt_id)
            if prompt_id in self._staged_coordination:
                self._staged_coordination.remove(prompt_id)
            self._idle_seen = None

    def coordination_halt(self, timeout: float) -> bool:
        assert self.client is not None
        deadline = time.monotonic() + timeout
        if not self._coordination_input_lock.acquire(timeout=timeout):
            return False
        try:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            self.client.post(f"/api/session/{self.session}/interrupt", params={"resume": "false"}, timeout=remaining)
            remaining = deadline - time.monotonic()
            if remaining > 0:
                active = (self.client.get("/api/session/active", timeout=remaining) or {}).get("data") or {}
                return self.session not in active
        except (OpenCodeUnavailable, OpenCodeError):
            pass
        finally:
            self._coordination_input_lock.release()
        return False

    def send(self, text: str, delivery: str) -> None:
        # `steer`: at the next step boundary, inside the same turn; `queue`: only when the turn would end, after its
        # last step (the F9-A MS0 probe, P1 and P2). Either way never lost.
        if delivery not in ("steer", "queue"):
            raise HarnessError(f"unknown delivery {delivery!r}: steer or queue")
        self._prompt(text, delivery=delivery)

    def interrupt(self) -> None:
        assert self.client is not None
        with self._coordination_input_lock:
            with self._lock:
                self._lead_interrupted = True
            self.client.post(f"/api/session/{self.session}/interrupt", params={"resume": "false"})
        self._wake.set()

    # ------------------------------------------------------------------ watching

    @property
    def reports_steps(self) -> bool:
        # Only the measured platform/version may serve a bound worker wait. Windows remains NOT RUN / GAP.
        return qualified(sys.platform, str(self.health.get("version")))

    def open_step(self) -> str | None:
        with self._lock:
            return self._wait_calls.step

    def open_shell_calls(self) -> list[str]:
        with self._lock:
            return sorted(self._wait_calls.calls)

    def wait_binding(self) -> Binding | None:
        with self._lock:
            return self._wait_calls.snapshot()

    def wait_binding_valid(self, binding: Binding) -> bool:
        with self._lock:
            return not self._stop.is_set() and self._wait_calls.valid(binding)

    def while_wait_bound(self, binding: Binding, action: Callable[[], None]) -> bool:
        """Final bridge send and the stream's lifetime updates share the adapter lock."""
        with self._lock:
            if not self.wait_binding_valid(binding):
                return False
            action()
            return True

    def wait_binding_at_deadline(self) -> tuple[Binding | None, str, str | None]:
        with self._lock:
            binding = self.wait_binding()
            lost_at = self._wait_calls.lost_at
            reason = ("stream_drop" if lost_at is not None else
                      "no_step" if self._wait_calls.step is None else "no_open_calls")
            return binding, reason, lost_at

    def _stream_dropped(self) -> None:
        with self._lock:
            at = utc_now()
            had_calls = bool(self._wait_calls.calls)
            self._wait_calls.stream_dropped(at)
            self.emit({"event": "opencode.stream.dropped", "at": at, "had_open_shell_calls": had_calls,
                       "last_error": self.events.last_error if self.events is not None else None})

    def _stream_reconnected(self) -> None:
        self.emit({"event": "opencode.stream.reconnected"})

    def _on_event(self, frame: dict[str, Any]) -> None:
        kind = str(frame.get("type") or "")
        raw = frame.get("data")
        data: dict[str, Any] = raw if isinstance(raw, dict) else {}
        sid = data.get("sessionID")
        if kind == "session.created" and sid and sid != self.session and self.session is not None:
            self.foreign_sessions.append(str(sid))  # no subagents exist: any other session is recorded
            self.emit({"event": "opencode.foreign_session", "session": sid})
        if sid not in (None, self.session):
            return
        if kind == "session.step.started" and isinstance(data.get("model"), dict):
            self.step_models.append(data["model"])
        if kind == "session.tool.input.started" and data.get("id") and sid == self.session and self.session is not None:
            self.tool_names[str(data["id"])] = str(data.get("name"))
        if sid == self.session and self.session is not None:
            with self._lock:
                self._wait_calls.event(kind, data, self.tool_names.get(str(data.get("id"))))
        if kind in LOGGED_EVENTS:
            summary: dict[str, Any] = {"event": f"opencode.{kind}"}
            for key in ("finish", "reason", "action", "inboxID", "assistantMessageID"):
                if key in data:
                    summary[key] = data[key]
            if isinstance(data.get("model"), dict):
                summary["model"] = data["model"]
            if kind in ("session.tool.called", "session.tool.failed"):  # the name only: never the tool's input
                summary["tool"] = self.tool_names.get(str(data.get("id")))
            if isinstance(data.get("tokens"), dict):
                summary["tokens"] = data["tokens"]
            if isinstance(data.get("error"), dict):
                summary["error"] = error_view(data["error"])
            self.emit(summary)
        if kind == "session.execution.started":
            self._failed = None  # a new execution: an earlier one's failure is not this turn's
        elif kind == "session.execution.failed" and isinstance(data.get("error"), dict):
            self._failed = error_view(data["error"])
        if kind.startswith("session.execution.") or kind.startswith("permission.") or kind.startswith("form."):
            self._wake.set()

    def _watch(self) -> None:
        while not self._stop.is_set():
            self._wake.wait(POLL_S)
            self._wake.clear()
            if self._stop.is_set():
                return
            try:
                self._poll()
            except OpenCodeUnavailable:
                self.poll_errors += 1
                if self.server is not None and not self.server.alive():
                    self._server_gone()
            except OpenCodeError as exc:
                self.poll_errors += 1
                if exc.status == 404 and not self._session_exists():
                    self._end(1, f"the OpenCode session {self.session} disappeared")
            except Exception as exc:  # noqa: BLE001 - never leave a run unwatched
                self._end(70, f"adapter error: {type(exc).__name__}: {exc}")
            if self.turn == "ended":
                return

    def _session_exists(self) -> bool:
        assert self.client is not None
        try:
            self.client.get(f"/api/session/{self.session}")
        except OpenCodeError as exc:
            return exc.status != 404
        except OpenCodeUnavailable:
            return True  # unknown: the server check decides
        return True

    def _session_missing(self, error: OpenCodeError) -> bool:
        tag = error.body.get("_tag") if isinstance(error.body, dict) else None
        if tag == "SessionNotFoundError":
            return True
        if tag == "MessageNotFoundError":
            return False
        return not self._session_exists()

    def _server_gone(self) -> None:
        assert self.server is not None
        code = self.server.proc.returncode
        self._end(code if code not in (None, 0) else 70, f"the OpenCode server exited ({code}) during the run")

    def _poll(self) -> None:
        assert self.client is not None and self.server is not None
        if not self.server.alive():
            return self._server_gone()
        self._reject_requests()
        with self._lock:
            if self.turn != "running" or not self.sent:
                return
            last = self.sent[-1]
            may_be_parked = self._lead_interrupted and last in self._coordination_prompts
        active = (self.client.get("/api/session/active") or {}).get("data") or {}
        if self.session in active:
            self._idle_seen = None
            return
        try:
            delivered = self.client.get(f"/api/session/{self.session}/message/{last}")["data"]
        except OpenCodeError as exc:
            if exc.status == 404:  # still queued: not delivered yet
                if self._session_missing(exc):
                    self._end(1, f"the OpenCode session {self.session} disappeared")
                    return
                if not may_be_parked:
                    self._idle_seen = None
                    return
                delivered = None
            else:
                raise
        newest = (self.client.get(f"/api/session/{self.session}/message", {"order": "desc", "limit": "1"})
                  or {}).get("data") or []
        idle = newest[0] if newest else {}
        if idle.get("type") != "idle" or (delivered is not None and _created(idle) < _created(delivered)):
            self._idle_seen = None
            return
        inbox = (self.client.get(f"/api/session/{self.session}/inbox") or {}).get("data") or []
        queued = {item.get("id") for item in inbox}
        with self._lock:
            interrupted = self._lead_interrupted and idle.get("outcome") == "interrupted"
            # resume=false leaves pending coordination in the inbox. It belongs to the next wake, so it cannot keep
            # this interrupted turn running while the very prompt it waits on is parked.
            parked = ([mid for mid in self.sent if mid in queued and mid in self._coordination_prompts]
                      if interrupted else [])
            if (not self.sent or self.sent[-1] != last or (delivered is None and last not in parked)
                    or any(mid in queued and mid not in parked for mid in self.sent)):
                self._idle_seen = None
                return
            if self._idle_seen != idle.get("id"):
                self._idle_seen = idle.get("id")  # confirm on the next poll: a queue boundary can reopen the turn
                self._wake.set()
                return
        self._turn_over(str(idle.get("outcome")), last, _created(delivered or {}), parked=parked)

    def _turn_over(self, outcome: str, last: str, since: float = 0.0, *, parked: list[str] | None = None) -> None:
        """Close the turn whose last prompt was ``last`` (delivered at ``since``), unless a newer prompt arrived since
        the poll decided."""
        self._meter_wake.set()  # F25 L2: a turn's end is sampled at once, by the meter's own thread
        self._take_snapshot()
        with self._lock:  # the decision and the state change are one step for `_prompt` (independent audit I3)
            if self.turn != "running" or not self.sent or self.sent[-1] != last:
                self._idle_seen = None  # a Lead message arrived meanwhile: the run goes on
                return
            if outcome == "interrupted" and self._lead_interrupted:
                self._lead_interrupted = False
                if parked:
                    parked = [mid for mid in parked if mid in self.sent]
                    self.sent = [mid for mid in self.sent if mid not in parked]
                    self._staged_coordination = list(dict.fromkeys(parked + self._staged_coordination))
                self.turn = "held"  # the Lead interrupted: the session waits for `send`, a stop or the deadline
                self.emit({"event": "opencode.held", "outcome": outcome})
                return
            # The messages of this turn (created since its last prompt was delivered) say why it failed; the event
            # stream is the fallback, never the only source. An earlier turn's error is never this one's, and only a
            # failed turn has a reason code (PR #165 review, finding 4).
            mine = [m for m in (self.snapshot or {}).get("assistant", []) if float(m.get("created") or 0) >= since]
            error = (next((m["error"] for m in reversed(mine) if m.get("error")), None)
                     or (self._failed if outcome == "failed" else None))
            reason_code = (REASON_CODES.get(str(error.get("type"))) if isinstance(error, dict) and outcome == "failed"
                           else None)
            detail = f"the agent's turn ended: {outcome}" + (f" ({describe_error(error)})"
                                                              if isinstance(error, dict) else "")
            self._end(EXIT_CODES.get(outcome, 1), detail, reason_code)

    def _end(self, code: int, detail: str, reason_code: str | None = None) -> None:
        with self._lock:
            if self.turn == "ended":
                return
            self.turn, self.exit_code, self.detail, self.reason_code = "ended", code, detail, reason_code
            self._wait_calls.clear()
        self.emit({"event": "opencode.ended", "exit_code": code, "detail": detail,
                   **({"reason_code": reason_code} if reason_code else {})})

    def _reject_requests(self) -> None:
        """AEW's rules are allow or deny only, so a permission request or a form means something unexpected:
        it is rejected (the turn ends) and recorded, never left to block the session forever."""
        assert self.client is not None
        for request in (self.client.get(f"/api/session/{self.session}/permission") or {}).get("data") or []:
            self.permission_rejected.append({"action": request.get("action"),
                                             "resources": list(request.get("resources") or [])[:5]})
            self.emit({"event": "opencode.permission_rejected", "action": request.get("action")})
            try:
                self.client.post(f"/api/session/{self.session}/permission/{request['id']}/reply",
                                 {"decision": "reject", "message": "AEW runs allow or deny only; nothing asks."})
            except OpenCodeError:
                pass
        for form in (self.client.get(f"/api/session/{self.session}/form") or {}).get("data") or []:
            fid = str(form.get("id"))
            if fid in self.forms_cancelled:
                continue
            self.forms_cancelled.append(fid)
            self.emit({"event": "opencode.form_cancelled", "form": fid})
            try:
                self.client.delete(f"/api/session/{self.session}/form/{fid}")
            except OpenCodeError:
                pass

    # ------------------------------------------------------------------ observation

    def inspect(self) -> dict[str, Any]:
        with self._lock:
            return {"alive": self.turn != "ended", "exit_code": self.exit_code, "session": self.session,
                    "turn": self.turn, "detail": self.detail, "reason_code": self.reason_code}

    def _take_snapshot(self) -> None:
        """Assistant messages' model, usage and errors (never their text), while the server is still up."""
        if self.client is None or self.session is None:
            return
        assistant: list[dict[str, Any]] = []
        params: dict[str, str] = {"order": "asc", "limit": "200"}
        truncated = True  # unless the last page is reached: the bounded loop may stop with a next cursor left (F25 R1)
        loads: dict[str, Any] | None = {"loaded": {}, "other": 0}
        for _ in range(PAGES):
            page = self.client.get(f"/api/session/{self.session}/message", params) or {}
            for m in page.get("data") or []:
                if m.get("type") == "assistant":
                    assistant.append({"model": m.get("model"), "agent": m.get("agent"), "tokens": m.get("tokens"),
                                      "cost": m.get("cost"), "finish": m.get("finish"), "created": _created(m),
                                      "tools": [str(c.get("name")) for c in m.get("content") or []
                                                if isinstance(c, dict) and c.get("type") == "tool"],
                                      "error": error_view(m["error"]) if isinstance(m.get("error"), dict)
                                      else None})
                    loads = self._count_loads(loads, m)
            nxt = (page.get("cursor") or {}).get("next")
            if not nxt:
                truncated = False
                break
            params = {"cursor": str(nxt), "limit": "200"}
        info = (self.client.get(f"/api/session/{self.session}") or {}).get("data") or {}
        self.snapshot = {"assistant": assistant, "session": {k: info.get(k) for k in ("outcome", "tokens", "cost")},
                         "truncated": truncated, "skill_loads": loads}
        # Every other session in the run's private state (a subagent's, or anyone's): recorded even if the event
        # stream missed its creation. Listed unfiltered: the server is the run's alone (F25 plan v4, m1).
        for other in (self.client.get("/api/session") or {}).get("data") or []:
            sid = other.get("id")
            if sid and sid != self.session and sid not in self.foreign_sessions:
                self.foreign_sessions.append(str(sid))

    def _count_loads(self, loads: dict[str, Any] | None, message: dict[str, Any]) -> dict[str, Any] | None:
        """``loads`` with one assistant message's ``skill`` calls added (:func:`skill_loads`), or None, for good, once
        any reading fails. It runs on the poll path and at teardown, where an error would end the run or lose its
        snapshot, so nothing here can raise: telemetry never hurts a run (the 2026-11-04 ruling, §5)."""
        if loads is None:
            return None
        try:
            exposed = frozenset((getattr(self, "skills", None) or {}).get("exposed") or ())
            ids, other = skill_loads(message.get("content"), exposed)
            for sid in ids:
                loads["loaded"][sid] = loads["loaded"].get(sid, 0) + 1
            loads["other"] += other
            return loads
        except Exception:  # noqa: BLE001 - unknown, never a failed run (ruling of 2026-11-04, §5)
            return None

    def terminate(self) -> None:
        self._stop.set()
        self._wake.set()
        self._final_sample()  # fresh, whatever self.snapshot holds (m7), before the lease ends
        if self.server is not None and self.server.alive() and self.snapshot is None:
            try:
                self._take_snapshot()
            except (OpenCodeError, OpenCodeUnavailable):
                pass
        if self.events is not None:
            self.events.close()
        if self.server is not None:
            self.server.close(wait_s=3.0)  # the lease; the supervisor's process tree ends whatever remains

    def collect(self) -> dict[str, Any]:
        out: dict[str, Any] = {"sessions": [self.session] if self.session else [], "turn": self.turn,
                               "prompts": len(self.sent), "permission_rejected": self.permission_rejected,
                               "forms_cancelled": self.forms_cancelled, "foreign_sessions": self.foreign_sessions,
                               "events_dropped": self.events.drops if self.events else None,
                               "poll_errors": self.poll_errors, "skills": getattr(self, "skills", None),
                               "meter_errors": self.meter_errors + (self.meter.errors if self.meter else 0)}
        snap = self.snapshot
        if snap is not None:
            out["effective"] = _effective([m["model"] for m in snap["assistant"]])
            out["usage"] = snap["session"]
            out["steps"] = len(snap["assistant"])
            tools: dict[str, int] = {}
            for m in snap["assistant"]:
                for name in m.get("tools") or []:
                    tools[name] = tools.get(name, 0) + 1
            out["tools_called"] = tools  # what the agent actually used (never its inputs or outputs)
            # The one exception to that (the 2026-11-04 ruling, §5): which exposed skills it loaded, and how many other
            # `skill` calls it made, never their ids. Telemetry only: nothing reads it as a gate, evidence or state.
            # Unknown stays unknown: absent with no snapshot, a truncated one, or any failure reading it.
            loads = snap.get("skill_loads")
            if isinstance(loads, dict) and not snap.get("truncated"):
                try:
                    found = (dict(sorted(loads["loaded"].items())), int(loads["other"]))
                except Exception:  # noqa: BLE001 - a lost result would lose the run's record (supervisor `_end`)
                    found = None
                if found is not None:
                    out["loaded"], out["skill_other"] = found
            first = next((m["tokens"] for m in snap["assistant"] if isinstance(m.get("tokens"), dict)), None)
            if first:  # what the model received on its first step: contract + OpenCode's own overhead
                cached = (first.get("cache") or {}).get("read") or 0
                out["first_step_input_tokens"] = (first.get("input") or 0) + cached
        elif self.step_models:
            out["effective"] = _effective(self.step_models)
        out["usage_record"] = self._usage_record(out.get("effective") or [])
        return out

    def _usage_record(self, effective: list[dict[str, Any]]) -> dict[str, Any]:
        """The normalized ``aew/run-usage/v1`` record (F25 R2): the session's totals, its model calls, and the token
        semantics declared for the providers that ran, under the OpenCode version that ran them."""
        snap = self.snapshot
        source = f"harness:{self.name}"
        if snap is None:  # no snapshot (the server was gone): the usage is unknown, never zero
            return U.normalize(None, None, effective, U.UNKNOWN, source=source,
                               foreign_sessions=len(self.foreign_sessions))
        contract = getattr(self, "contract", None)
        profile = (contract.execution_profile or {}) if contract is not None else {}
        providers = ([(e.get("provider"), e.get("model")) for e in effective]
                     or [(profile.get("provider"), profile.get("model"))])
        semantics = U.resolve_semantics(self.token_semantics, self.health.get("version"), providers, self._routes)
        return U.normalize(snap["session"], snap["assistant"], effective, semantics, source=source,
                           truncated=bool(snap.get("truncated")), foreign_sessions=len(self.foreign_sessions))


def skill_loads(content: Any, exposed: frozenset[str]) -> tuple[list[str], int]:
    """One assistant message's ``skill`` calls: ``(ids loaded, other calls)``. A load is a content part with ``type``
    ``tool``, ``name`` ``skill``, ``state.status`` ``completed`` and ``state.input`` a mapping whose ``id`` is a string
    the run exposed. Anything else named ``skill`` (a denied or unknown id, a failed or pending call, a streaming part
    whose input is still a string) is only counted: its id is the model's text and is never kept. Every ``skill`` part
    is one or the other, so their sum is ``tools_called["skill"]``."""
    loaded: list[str] = []
    other = 0
    for part in content or []:
        if not isinstance(part, dict) or part.get("type") != "tool" or str(part.get("name")) != "skill":
            continue
        state = part.get("state")
        status = state.get("status") if isinstance(state, dict) else None
        given = state.get("input") if isinstance(state, dict) else None
        sid = given.get("id") if isinstance(given, dict) else None
        if status == "completed" and isinstance(sid, str) and sid in exposed:
            loaded.append(sid)
        else:
            other += 1
    return loaded, other


def error_view(error: dict[str, Any]) -> dict[str, Any]:
    """What AEW keeps of a provider error in its own records (the event log, the run record, the snapshot): its type
    and status, and its message unless it may concern a credential. A provider's authentication message can quote part
    of the key (OpenAI's names it, masked), and AEW records no key or part of one (register V1): only the variable's
    name appears, in the next action. This fails closed: the message goes for an auth-like type or a credential status,
    and key-shaped text is redacted from every message kept. (The harness's own private state, under the run's
    ``harness/`` directory, keeps whatever the harness itself stores.)"""
    out: dict[str, Any] = {"type": error.get("type")}
    if error.get("status") is not None:
        out["status"] = error.get("status")
    if not credential_related(error) and error.get("message") is not None:
        out["message"] = redact_key_shaped(str(error.get("message")))
    return out


def credential_related(error: dict[str, Any]) -> bool:
    status = error.get("status")
    return "auth" in str(error.get("type") or "").lower() or (isinstance(status, int) and status in CREDENTIAL_STATUSES)


def describe_error(error: dict[str, Any]) -> str:
    status = f", {error['status']}" if error.get("status") is not None else ""
    message = f": {error['message']}" if error.get("message") else ""
    return f"{error.get('type')}{status}{message}"


def _created(message: dict[str, Any]) -> float:
    return float((message.get("time") or {}).get("created") or 0)


def _effective(models: list[Any]) -> list[dict[str, Any]]:
    """Distinct ``{provider, model, effort}`` in first-use order.

    OpenCode's ``default`` variant is an observation: no effort variant ran (``effort: None``). A missing or empty
    variant is not an observation, so the entry is marked ``effort_unreported`` and never counts as a match for a
    requested effort (independent audit I4)."""
    out: list[dict[str, Any]] = []
    for m in models:
        if not isinstance(m, dict):
            continue
        variant = m.get("variant")
        entry: dict[str, Any] = {"provider": m.get("providerID"), "model": m.get("id"),
                                 "effort": None if variant in (None, "", "default") else variant}
        if variant in (None, ""):
            entry["effort_unreported"] = True
        if entry not in out:
            out.append(entry)
    return out
