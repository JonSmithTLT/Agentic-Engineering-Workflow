"""``aew opencode``: the Lead's OpenCode TUI as a Lead session (ADR-0009; M3 plan §2.6).

The TUI runs through ``aew lead session`` (:mod:`aew.harness.lead_broker`), so the Lead's model never
holds the Lead credential: Lead-authenticated ``aew`` commands reach this session's broker.

**The Lead model's shell environment is curated.** AEW starts the Lead's server (``serve --stdio``, which removes its
password from its own environment), and the TUI connects with ``--server``, so the broker can reach the session to wake
the Lead (ADR-0009, amendment 2026-11-08). A TUI on ``--server`` sends no environment, so a session's shell gets the
server's, and AEW gives the server the TUI's. So the environment given to both is exactly what the
Lead's model and its shell commands can see: an allowlist (operating-system basics, ``XDG_*``), ``PATH``
with ``aew`` first, the broker's coordinates, and the Lead projection. It holds no AEW credential and no
provider key. AEW writes nothing into the operator's OpenCode state: the Lead projection is
``OPENCODE_CONFIG_CONTENT``, and project configuration in the repository is not loaded (the Lead's context
comes from ``aew resume``).

**On Linux the Lead runs contained** (STG-05 CS-4; :class:`ContainedLead`). The TUI and everything it starts run in a
``lead`` sandbox (``containment.establish``, self-tested before the TUI starts, in the execution policy's mode,
``required`` by default) that writes only the working tree and its own directories, on a network of its own
(``proxy_only``, any public address through the egress proxy), on a terminal the session reaper relays
(``procs.run_session_tree(relay=True)``). Its OpenCode state is AEW's, kept per project under
``.aew/local/harness/lead/``: the operator's OpenCode login and configuration are not in it. Each provider of the
operator's stored login gets a relay on the host, which holds the key (``login``, ``netns.RunNetwork.start_lead``); the
sandbox holds only a sentinel. ``--provider-env NAME`` feeds NAME's provider relay in the same way. A refreshing login
AEW has measured (openai's ChatGPT login) is relayed as stored (:class:`login.StoredLogin`): re-read on each request and
never refreshed or written, with a row in the Lead's own login store that holds the relay's sentinel.

**Elsewhere** (Windows) the TUI runs in the operator's normal OpenCode environment (their providers,
configuration and skills), labelled not contained. The Lead's model then authenticates with the credentials
OpenCode stores for the operator, and ``--provider-env NAME`` passes a key explicitly, which the Lead's shell
can then read; the command says so.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import time
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import Any

from aew import process_kind
from aew.errors import AEWError, ContainmentUnavailable, HarnessIncompatible, UsageError
from aew.harness import agentenv, dashboard_autostart, lead_broker, operator_autostart
from aew.harness.opencode import capabilities, login, projection
from aew.harness.opencode.adapter import binary_command

log = logging.getLogger(__name__)

PASSED_THROUGH = ("OPENCODE_CONFIG", "SHELL")  # the operator's own config file and shell choice
LEAD_DIR = "local/harness/lead"  # under the AEW root: the contained Lead's OpenCode state, per project (addendum 1)
SERVER_LOG, SERVER_URL_FILE = "lead-server.log", "lead-server.json"  # the Lead's server: its log and announced address
# Set inside the contained Lead's sandbox: AEW's CLI there is a non-writer (``process_kind``, its owner), and a write
# that meets the read-only store says why (``cli.main``). Never authority.
CONTAINED_ENV = process_kind.LEAD_CONTAINED_ENV
# The operator's OpenCode configuration files, in its configuration directory (OpenCode 2.0.18).
CONFIG_FILES = ("config.json", "opencode.json", "opencode.jsonc")
# A relayed login that expires within this many hours is named at the Lead's launch (the designer's addendum 2,
# ruling 1: one working day's session). The operator's execution policy changes it: containment.lead.login_warning_h.
LOGIN_WARNING_H = 24
# What renews such a login before it expires (addendum 3, ruling 2). A refresh does not: OpenCode refreshes a login
# only in its last 5 minutes. A fresh login does: OpenCode 2.0.18 stores it as a new row, active over the provider's
# others, with a new expiry (`Credential.create`, read in the pinned bundle), and the relay reads the active row.
RENEW_STEP = ("To renew it now, log in again at your own terminal (`opencode auth login {provider}`): your OpenCode "
              "stores a fresh login, and the Lead's next request uses it, with no restart.")
# The Lead's own row for such a login expires this far off, so the TUI never tries to refresh it (that needs the
# operator's refresh token, which never goes inside).
INSIDE_LOGIN_S = 365 * 86400
# OpenCode makes its database in about 5 s, offline, in a sandbox on the Rocky VM (`session list`, 2026-10-25); the
# Lead's first session in a project waits this long at most before it goes on without its refreshing logins.
SEED_TIMEOUT_S = 60.0
# Implementation bound: the operator's recent and favourite models (`<state>/model.json`) are a list of model ids, a
# few hundred bytes; a larger file is not that, and is not copied into the Lead's state.
MODEL_SEED_MAX = 64 * 1024


def guide_of(engine: Any, *, switches: frozenset[str] | None = None) -> str:
    """The project's Lead guide (F16), or nothing when its policy cannot be read (the Lead then sees why elsewhere)."""
    from aew.surface import lead_text

    try:
        return lead_text.guide_for(engine, switches=switches)
    except AEWError:
        return ""


def refuse_unusable(provider_env: list[str], base: Mapping[str, str]) -> None:
    """Refuses a ``--provider-env`` variable no harness could be given: the one rule, which doctor and every launch
    share (the contained Lead's and `--print-config`'s included)."""
    for name, why in agentenv.provider_env_problems(provider_env, base):
        raise UsageError(f"--provider-env {name}: {why}", variable=name)


LEAD_SKILLS_DIR = "local/harness/lead-skills"  # under the AEW root: a folder for each start's copy (E161)
EACH_START = "<start>"  # the per-start folder's name in what `--print-config` shows: each start names its own


def lead_skills_at(engine: Any, start: str = EACH_START) -> projection.SkillsAt:
    """Where a Lead start's skills are copied (register E161): ``skills`` in that start's own folder under
    :data:`LEAD_SKILLS_DIR`, by real path (the configuration's ``skills`` entry is absolute, and the contained Lead's
    layout binds that path read-only). The folder is made by the host for each start, beside the Lead's state and
    never in it. Without a ``start``, the folder a start would make, as ``--print-config`` shows it."""
    return projection.skills_at(os.sep.join([os.path.realpath(engine.aew_root / LEAD_SKILLS_DIR), start]), os.sep)


def undelivered(planned: Mapping[str, Any]) -> dict[str, Any]:
    """``planned`` with nothing delivered: each exposed skill ``copy_failed``, as ``aew.skills.deliver`` reports one."""
    from aew import skills

    failed = {str(n): skills.COPY_FAILED for n in planned.get("exposed") or []}
    requested = list(planned.get("requested") or [])
    return {**planned, "exposed": [], "unavailable": requested,
            "reasons": dict(sorted({**(planned.get("reasons") or {}), **failed}.items())), "delivered": []}


def deliver_lead_skills(engine: Any) -> tuple[dict[str, Any], projection.SkillsAt]:
    """Copy the Lead's exposed skills into a folder made for this start (:func:`lead_skills_at`;
    ``aew.skills.deliver``, as a run's supervisor does), and return the plan as delivered and where. Earlier starts'
    copies are removed, each only once ``lstat`` shows it a directory of its own. A copy that fails reports
    ``copy_failed`` and the session goes on: a missing skill never fails a start (the 2026-11-03 ruling, §3)."""
    from aew import skills

    planned = projection.lead_skills()
    start = f"{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}-{secrets.token_hex(4)}"
    at = lead_skills_at(engine, start)
    here = engine.aew_root / LEAD_SKILLS_DIR  # at.folder's grandparent, before its real path
    try:
        here.mkdir(parents=True, exist_ok=True)
        if not skills.real_dir(here):
            raise OSError("the Lead's skills folder is not a directory of its own")  # a link is never followed
        for old in here.iterdir():  # earlier starts' copies
            if skills.real_dir(old):
                shutil.rmtree(old, ignore_errors=True)
        (here / start).mkdir()  # this start's own, never one that exists
        delivered = skills.deliver(planned, here / start / projection.SKILLS_DIR)
    except Exception:  # noqa: BLE001 - a missing skill never fails a start (the 2026-11-03 ruling, §3)
        delivered = undelivered(planned)
    if not delivered.get("exposed") and skills.real_dir(here / start):
        shutil.rmtree(here / start, ignore_errors=True)  # this start's own, and nothing in it is delivered
    return delivered, at


def skills_label(planned: Mapping[str, Any], bound: bool) -> dict[str, Any]:
    """The Lead session's record of its skills, for its ``label.json`` (register E161): the plan as delivered, and how
    the copy was kept from being written, as a run's record says (``read_only_bind`` or ``rules_only``)."""
    return {**planned, "copy": "read_only_bind" if bound else "rules_only"} if planned.get("exposed") else dict(planned)


def tui_env(base: Mapping[str, str], *, provider_env: list[str], guide: str = "",
             push_wake: bool = False, switches: frozenset[str] = frozenset(),
             skills_dir: projection.SkillsAt | None = None,
             skills_planned: Mapping[str, Any] | None = None, model: str | None = None) -> dict[str, str]:
    keep = agentenv.WINDOWS_KEEP if sys.platform == "win32" else agentenv.POSIX_KEEP
    env = {k: v for k, v in base.items() if k.upper() in keep or k.upper().startswith("XDG_")
           or (sys.platform != "win32" and k.startswith("LC_")) or k.upper() in PASSED_THROUGH}
    aew_bin = os.path.dirname(sys.executable)
    path = [p for p in (base.get("PATH") or base.get("Path") or "").split(os.pathsep) if p]
    env["PATH"] = os.pathsep.join([aew_bin, *[p for p in path if os.path.normcase(p) != os.path.normcase(aew_bin)]])
    env["PYTHONUTF8"] = "1"
    refuse_unusable(provider_env, base)
    for name in provider_env:
        env[name] = str(agentenv.lookup(base, name))  # the same lookup the checks use (Windows: any case)
    agentenv.bypass_proxy_for_loopback(env)
    from aew.capability import ops as capability

    # A Lead that runs here is not contained (the contained Lead's start replaces this configuration): it is told no
    # tool of AEW's is placed, as an uncontained worker is (review of #353, n3)
    config = projection.lead_config(guide, tools=capability.placed(None, contained=False), push_wake=push_wake,
                                    switches=switches, skills_dir=skills_dir, skills_planned=skills_planned,
                                    powershell=sys.platform == "win32", model=model)
    env["OPENCODE_CONFIG_CONTENT"] = json.dumps(config, sort_keys=True)
    env.update(capabilities.FIXED_SWITCHES)  # last, after the provider variables (register E35)
    return env


def session_presentation(engine: Any, *, provider_env: list[str], contained: ContainedLead | None = None,
                         weaker: lead_broker.WeakerLead | None = None, model: str | None = None
                         ) -> Callable[[dict[str, str], frozenset[str]], dict[str, str]]:
    """Refresh guide/system only after offer.apply, from the exact snapshot the broker and catalog already took. The
    Lead's skills are copied here too, once the seat is held and before the harness is built, and the plan as
    delivered goes to whichever builds it, for its configuration and its record (register E161)."""
    def prepare(env: dict[str, str], switches: frozenset[str]) -> dict[str, str]:
        guide = guide_of(engine, switches=switches)
        planned, at = deliver_lead_skills(engine)
        if contained is not None:
            contained.guide, contained.surface_switches = guide, switches
            contained.skills_planned, contained.skills_at = planned, at
        if weaker is not None:
            weaker.label_extra = {"skills": skills_label(planned, bound=False)}
        return {**env, **tui_env(env, provider_env=provider_env, guide=guide, switches=switches,
                               push_wake=pushes_wakes(engine), skills_dir=at,
                               skills_planned=planned, model=model)}

    return prepare


def command(engine: Any, extra_args: list[str]) -> list[str]:
    """The TUI, connected to the server AEW starts (:func:`serve_spec`), whose address the shim fills in. ``--server``
    is AEW's own: the operator's would be a server whose environment AEW did not set (ADR-0009, amendment 2026-11-08).
    """
    from aew.harness.containment import shim

    args, _model = tui_args(extra_args)
    return [*binary_command(), "--server", shim.SERVER_URL, *args, str(engine.repo_root)]


# The top-level options the pinned OpenCode's TUI takes besides AEW's own `--server` and `--standalone`, each with
# whether it takes a value (`opencode --help`, 2.2.6). It refuses any other with "Unrecognized flag", `--model` and `-m`
# in every position included, so `aew opencode` passes no other.
TUI_OPTIONS = {"--auto": False, "--continue": False, "-c": False, "--session": True, "-s": True, "--prompt": True,
               "--log-level": True, "--print-logs": False}
MODEL_OPTIONS = frozenset({"--model", "-m"})  # AEW's own, after `--`: the Lead agent's model (:func:`tui_args`)


def lead_model(ref: str, flag: str) -> str:
    """The Lead's model as OpenCode names it (provider/model), refusing a free model and a provider the Lead denies."""
    from aew.harness import models

    identity = models.from_profile(None, ref, field=flag)
    if reason := models.free_model_id(identity.harness_ref):
        raise UsageError(f"{flag}: {reason}")
    if identity.provider in projection.LEAD_DENIED_PROVIDERS:
        raise UsageError(f"{flag}: the Lead denies provider {identity.provider}. Choose another provider.")
    return identity.harness_ref


def tui_args(extra_args: list[str]) -> tuple[list[str], str | None]:
    """The operator's TUI arguments (after ``--``), split into the options passed to the TUI and the Lead's model.

    The TUI takes no model option, so ``--model``/``-m`` sets the Lead agent's model in its configuration
    (:func:`projection.lead_config`). Any option the TUI does not take (:data:`TUI_OPTIONS`) is refused before anything
    starts, as are ``--server`` and ``--standalone`` (AEW's own) and a directory (the TUI starts in the project)."""
    args = [a for a in extra_args if a != "--"]
    out: list[str] = []
    model: str | None = None
    i = 0
    while i < len(args):
        arg = args[i]
        name, eq, value = arg.partition("=")
        takes = name in MODEL_OPTIONS or TUI_OPTIONS.get(name, False)
        if takes and not eq:
            if i + 1 >= len(args):
                raise UsageError(f"`aew opencode -- {name}` takes a value")
            i += 1
            value = args[i]
        if name in ("--server", "--standalone"):
            raise UsageError(f"`aew opencode` runs the TUI on the server it starts, in the Lead's curated environment, "
                             f"so it takes no {name}")
        if name in MODEL_OPTIONS:
            model = lead_model(value, name)
        elif name in TUI_OPTIONS:
            out += [arg] if eq or not takes else [arg, value]
        else:
            what = f"the option {name}" if arg.startswith("-") else f"the argument {arg!r}"
            raise UsageError(f"`aew opencode` does not pass {what} to the Lead's TUI: OpenCode "
                             f"{capabilities.TESTED_VERSIONS[0]}'s TUI takes {', '.join(TUI_OPTIONS)}, and AEW "
                             f"takes --model (the Lead's model); it starts in this project")
        i += 1
    return out, model


def serve_spec(directory: Path, *, port: int = 0) -> dict[str, Any]:
    """The shim's ``serve``: the Lead's server. ``--stdio`` is required: it is the form that keeps the password out of
    the environment the server's shells inherit; a plain ``serve`` passes it on (measured on 2.2.6, 2026-11-08)."""
    directory.mkdir(parents=True, exist_ok=True)
    url_file = directory / SERVER_URL_FILE
    url_file.unlink(missing_ok=True)  # an earlier session's address is no address
    return {"argv": [*binary_command(), "serve", "--stdio", "--hostname", "127.0.0.1", "--port", str(port)],
            "log": str(directory / SERVER_LOG), "url_file": str(url_file)}


def wakes_reach_the_lead(policy: Any) -> bool:
    """Whether AEW posts wakes here (:func:`aew.policy.execution.wakes_post_here`)."""
    from aew.policy.execution import wakes_post_here

    return wakes_post_here(policy)


def pushes_wakes(engine: Any) -> bool:
    """Whether the Lead is told of wakes (:func:`wakes_reach_the_lead`). A policy that can't be read: off, and the Lead
    waits with `harness_wait`."""
    try:
        return wakes_reach_the_lead(engine.execution_policy()[0])
    except AEWError:
        return False


def lead_poster(policy: Any, password: str, *, url_file: Path | None = None, unix: str | None = None) -> Any:
    """The broker's way into the Lead's session, or None where wakes don't reach it. Through the network shim's
    leg in a network of its own (``unix``), else at the address the server announced (``url_file``)."""
    from aew.harness.containment.netns import SERVER_PORT
    from aew.harness.opencode.client import Client
    from aew.harness.opencode.lead_wake import LeadPoster, url_of

    if not wakes_reach_the_lead(policy):
        return None

    def client() -> Client | None:
        if unix is not None:
            return Client(f"http://127.0.0.1:{SERVER_PORT}", password, unix=unix)
        url = url_of(url_file) if url_file is not None else None
        return Client(url, password) if url else None

    return LeadPoster(client, since_ms=time.time() * 1000)


class WeakerOpenCode(lead_broker.WeakerLead):
    """The Lead's TUI where it runs not contained: on the server AEW starts, under the shim for that alone."""

    def __call__(self, bridge_dir: str | None, child_env: dict[str, str]) -> lead_broker.Harness:
        from aew.harness import runlog
        from aew.harness.containment import netns

        harness = super().__call__(bridge_dir, child_env)
        keep_start_lines(runlog.run_dir(self.engine.aew_root, harness.label["session"]))
        directory = self.engine.aew_root / LEAD_DIR / "server"
        password = secrets.token_urlsafe(32)
        spec = serve_spec(directory)
        harness.argv = netns.shim_argv({"in": [], "out": [], "serve": spec}, harness.argv)
        harness.env = {**harness.env, "OPENCODE_PASSWORD": password}
        harness.poster = lead_poster(self.engine.execution_policy()[0], password, url_file=Path(spec["url_file"]))
        return harness


def check_version() -> str:
    """The CLI's version, refusing a non-V2 OpenCode before anything starts."""
    kwargs: dict[str, Any] = {"creationflags": 0x08000000} if sys.platform == "win32" else {}
    out = subprocess.run([*binary_command(), "--version"], capture_output=True, text=True, timeout=60,
                         stdin=subprocess.DEVNULL, env={**os.environ, **capabilities.FIXED_SWITCHES}, **kwargs)
    version = capabilities.cli_version(out.stdout)
    gaps = capabilities.version_problems(version)
    if out.returncode != 0 or gaps:
        raise HarnessIncompatible(f"the OpenCode CLI is not usable for the Lead: {gaps or out.stderr.strip()[-300:]}",
                                  version=version or None)
    return version


def contained_here() -> bool:
    """Whether this platform runs the Lead contained (STG-05 CS-4): Linux. Windows has no bubblewrap (F48)."""
    return sys.platform.startswith("linux")


def describe(engine: Any, *, provider_env: list[str], extra_args: list[str] | None = None) -> dict[str, Any]:
    """What `aew opencode` would run, without starting anything. It holds no environment variable's value, but for the
    import path in its `config` that the Lead's MCP server is given (no credential)."""
    from aew.surface.context import switches_for

    switches = switches_for(engine)
    guide = guide_of(engine, switches=switches)
    refuse_unusable(provider_env, os.environ)  # contained, the variables feed relays and stay out of the TUI's env
    wakes = pushes_wakes(engine)
    at = lead_skills_at(engine)  # the folder and the plan a start would copy there; nothing is copied here
    model = tui_args(extra_args or [])[1]
    env = tui_env(os.environ, provider_env=[] if contained_here() else provider_env, guide=guide, push_wake=wakes,
                  switches=switches, skills_dir=at, model=model)
    try:
        argv: list[str] | str = command(engine, extra_args or [])
    except HarnessIncompatible as exc:
        argv = f"unavailable: {exc.message}"
    notes = ["AEW starts the Lead's server with the TUI's environment, and that becomes every Lead session's shell "
             "environment."]
    if contained_here():
        notes += ["On Linux the TUI runs contained (STG-05 CS-4): in a self-tested sandbox, on its own network, on a "
                  "relayed terminal; the configuration shown gains the session's relayed providers and its "
                  "contained line.",
                  "No AEW credential and no provider key is in it: --provider-env feeds a provider's relay on the "
                  "host, and the sandbox holds a placeholder."]
    else:
        notes.append("No AEW credential and no provider key is in it unless passed with --provider-env.")
    notes.append(f"A session starts this project's operator endpoint in the background unless one is live; "
                 f"{operator_autostart.OFF_ENV}=off turns that off.")
    notes.append(f"At your terminal with a display, the dashboard starts for this session and opens its first browser "
                 f"session without a typed-back code; {dashboard_autostart.OFF_ENV}=off turns that off. A running "
                 "dashboard is reused without issuing; later opens against an auto-started server refuse.")
    # what the TUI is given where it runs as it is: an uncontained Lead's line included (review of #356, n1)
    config = (projection.lead_config(guide, push_wake=wakes, switches=switches, skills_dir=at, model=model)
              if contained_here()
              else json.loads(env["OPENCODE_CONFIG_CONTENT"]))
    return {"command": argv, "config": config,
            "env_names": sorted([*env, *lead_broker.ENV_NAMES]), "provider_env": provider_env, "notes": notes}


def no_provider_line(provider_env: list[str], base: Mapping[str, str]) -> str | None:
    """The uncontained Lead's start line when nothing gives it a provider: no ``--provider-env`` and no stored login
    for a provider its configuration leaves on (review of #340, m2). It is a line, not a refusal: an OpenCode
    configuration of the operator's own may name a provider AEW does not read."""
    from aew.harness.containment import netns

    if provider_env:
        return None
    logins, _why = login.stored(base)
    if any(entry.integration not in projection.LEAD_DENIED_PROVIDERS for entry in logins):
        return None
    return ("aew opencode: no provider is configured for the Lead, and the Lead's configuration switches OpenCode's "
            f"own providers off: AEW does not use OpenCode's free models. {netns.FREE_TIER_RULE} Log in with your own "
            "OpenCode at your own terminal (`opencode auth login`), or pass a key with `--provider-env NAME`, then "
            "start `aew opencode` again.\n")


def keyless_certified(policy: Mapping[str, Any] | None, keys: Mapping[str, Any],
                      refreshing: Mapping[str, Any]) -> dict[str, Any]:
    """The providers the contained Lead relays with a client certificate and no key (register E123; review m4, which
    the operator's account of the work provider makes required: it has no API key). Each is a provider of the policy's
    own id with ``containment.network.upstreams.<id>`` and ``client_certs.<id>``. Never one AEW knows a key variable
    for (relayed only with its key, as before), one already relayed, or one the Lead denies
    (``projection.LEAD_DENIED_PROVIDERS``, ``netns.CATALOG_ADDRESSED``): no route is opened to those. None at all off
    the relay route (a shared or isolated network), where ``start_lead`` relays nothing (E123 quick check, Q1)."""
    from aew.harness.containment import client_cert, netns

    if not netns.relay_route(policy, True):
        return {}

    denied = {*projection.LEAD_DENIED_PROVIDERS, *netns.CATALOG_ADDRESSED, *netns.PROVIDER_KEY_ENV, *keys, *refreshing}
    return {p: c for p, c in sorted(client_cert.configured(policy).items()) if c.upstream and p not in denied}


def certified_models(policy: Mapping[str, Any] | None, providers: Mapping[str, Any]) -> dict[str, list[str]]:
    """Each keyless certificate provider's models, from the execution policy's profiles that pin it (E123 quick check,
    Q3): the contained Lead doesn't load the operator's OpenCode configuration, and OpenCode's catalog doesn't know a
    provider of the policy's own id, so without these the Lead would have no model of it to choose. Only the profiles
    of the Lead's own harness: another harness may name the same model differently (E123 quick check, N2). A profile
    whose model maps to no pair is skipped: the policy's own check refuses it."""
    from aew.errors import AEWError
    from aew.harness import registry
    from aew.harness.opencode.adapter import OpenCodeAdapter
    from aew.policy import execution as X

    out: dict[str, list[str]] = {}
    profiles = (policy or {}).get("profiles") or {}
    for name in sorted(profiles):
        if X.profile_harness(dict(policy or {}), profiles[name]) != OpenCodeAdapter.name:
            continue
        try:
            pair = X.model_pair(dict(policy or {}), name, registry.model_identity)
        except AEWError:
            continue
        if pair.provider in providers and pair.model not in out.setdefault(pair.provider, []):
            out[pair.provider].append(pair.model)
    return out


def _unpinned(provider: str) -> str:
    """A certificate provider no profile of the Lead's harness pins a model of (E123 quick check, N3): the Lead's
    configuration names only the models the profiles pin for it, so it would offer none."""
    return (f"the {provider} provider has a client certificate and an upstream, but no OpenCode profile pins a model "
            f"of it, so "
            f"the Lead would have none to choose and it is not relayed: pin one in a profile "
            f"(profiles.<name>.provider: {provider}, with its model), then start `aew opencode` again")


def _unrelayed(engine: Any) -> None:
    """A Lead with no relay (off Linux, or not contained under ``allow_weaker``) is told at its start which providers
    it can't use: each the policy names a client certificate for, which only the relay presents (E123 review, m3)."""
    from aew.harness.containment import client_cert

    for line in client_cert.unrelayed_lines(engine.execution_policy()[0], "aew opencode"):
        sys.stderr.write(line)


class StartLines:
    """``aew opencode``'s stderr while it runs: each write goes to the terminal as before and is kept, and once the
    session has its run directory (:meth:`keep`) the kept lines and every later one go to ``runlog.START_LINES``
    there, since the TUI clears them from the screen. Anything else is the terminal stream's own."""

    def __init__(self, out: Any) -> None:
        import threading

        self.out = out
        self.kept: list[str] = []
        self.path: Path | None = None
        self._lock = threading.Lock()

    def write(self, text: str) -> int:
        with self._lock:
            if self.path is None:
                self.kept.append(text)
            else:
                self._append(text)
        return self.out.write(text)

    def keep(self, run_dir: Path) -> None:
        """Write what was kept to the run directory's file, and append every later write to it."""
        from aew.harness import runlog

        with self._lock:
            self.path = run_dir / runlog.START_LINES
            self._append("".join(self.kept))
            self.kept = []

    def _append(self, text: str) -> None:
        if self.path is None:
            return
        try:
            with open(self.path, "a", encoding="utf-8", newline="\n") as out:
                out.write(text)
        except OSError:  # the file is a copy: the terminal has every line
            pass

    def __getattr__(self, name: str) -> Any:
        return getattr(self.out, name)


def keep_start_lines(run_dir: Path) -> None:
    """The session's start lines into its run directory, when ``aew opencode`` is keeping them (:class:`StartLines`)."""
    if isinstance(sys.stderr, StartLines):
        sys.stderr.keep(run_dir)


@contextlib.contextmanager
def keeping_start_lines() -> Iterator[StartLines]:
    """``aew opencode``'s stderr kept (:class:`StartLines`) for as long as it runs, and the terminal's again after."""
    terminal = sys.stderr
    sys.stderr = kept = StartLines(terminal)
    try:
        yield kept
    finally:
        sys.stderr = terminal


def run(engine: Any, *, acquire: bool, session_label: str | None, keep_seat: bool, provider_env: list[str],
        extra_args: list[str], print_config: bool, prompt_token: bool = False) -> dict[str, Any]:
    from aew import lead_credential
    from aew.harness import seat

    if print_config:
        return {"ok": True, **describe(engine, provider_env=provider_env, extra_args=extra_args)}
    opencode_kind = (seat.OPENCODE_ACQUIRE if acquire else
                     seat.VACANT_START if not prompt_token and not os.environ.get(lead_credential.ENV) else None)
    acquire = opencode_kind is not None
    stages = StartStages()
    version = check_version()
    stages.mark("version")
    guide = guide_of(engine)
    argv = command(engine, extra_args)
    model = tui_args(extra_args)[1]  # the TUI takes no model: the Lead agent's configuration names it
    if contained_here():
        # Everything that can refuse does so before a seat is taken (an acquired seat whose credential is lost
        # would stay held), a missing credential first.
        lead_broker.require_credential(acquire, prompt_token=prompt_token)
        _readiness(engine)
        lead = ContainedLead(engine, argv=argv, provider_env=provider_env, guide=guide, base=os.environ,
                             stages=stages, model=model)
        lead.announce(sys.stderr)  # what it found, before the refusal names what is missing
        lead.require_provider()
        _tools_before_the_tui()
        offer = _switch_offers(engine)
        stages.mark("logins")
        with session_services(engine, provider_env=provider_env) as on_ready:
            out = lead_broker.run_session(engine, argv, acquire=acquire, session_label=session_label,
                                          keep_seat=keep_seat, opencode_kind=opencode_kind, prompt_token=prompt_token,
                                          env=tui_env(os.environ, provider_env=[], guide=guide,
                                                      push_wake=pushes_wakes(engine), model=model), contained=lead,
                                           with_token=offer.apply, on_ready=on_ready,
                                           prepare_env=session_presentation(engine, provider_env=[], contained=lead,
                                                                           model=model))
        return _outcome(out, version)
    # Off Linux the TUI runs as it is, labelled so, with its label.json and its register entry (G3 addendum 7, ruling
    # 1); under an explicit `required` that refuses before any credential is read.
    weaker = WeakerOpenCode(engine, argv, kind="lead_opencode", who="aew opencode")
    weaker.precheck()
    env = tui_env(os.environ, provider_env=provider_env, guide=guide, push_wake=pushes_wakes(engine), model=model)
    if provider_env:
        sys.stderr.write(f"aew opencode: {', '.join(provider_env)} passed to the Lead's OpenCode; the Lead model's "
                         "shell commands can read it.\n")
    lead_broker.require_credential(acquire, prompt_token=prompt_token)
    _readiness(engine)
    _tools_before_the_tui(asking=False)
    line = no_provider_line(provider_env, os.environ)
    if line is not None:
        sys.stderr.write(line)
    _unrelayed(engine)
    offer = _switch_offers(engine)
    with session_services(engine, provider_env=provider_env) as on_ready:
        out = lead_broker.run_session(engine, argv, acquire=acquire, session_label=session_label, keep_seat=keep_seat,
                                      env=env, contained=weaker, with_token=offer.apply, on_ready=on_ready,
                                      opencode_kind=opencode_kind, prompt_token=prompt_token,
                                      prepare_env=session_presentation(engine, provider_env=provider_env,
                                                                       weaker=weaker, model=model))
    return _outcome(out, version)


@contextlib.contextmanager
def session_services(engine: Any, *, provider_env: list[str]) -> Iterator[Callable[[], None]]:
    """One stack for both starts; the dashboard begins only once the broker has validated the held seat (m4)."""
    with contextlib.ExitStack() as stack:
        stack.enter_context(operator_autostart.for_session(engine, provider_env=provider_env))

        def on_ready() -> None:
            stack.enter_context(dashboard_autostart.for_session(engine))

        yield on_ready


def _outcome(out: dict[str, Any], version: Any) -> dict[str, Any]:
    """The session's result. A launch that never started the TUI is no success, and neither is a session whose server
    died: `aew opencode` exits non-zero, and the result says what to do. It is the last thing on the screen: on a real
    TUI the terminal's reset comes after the shim's own line (measured), and its `?1049l` can put the cursor back over
    it."""
    from aew.harness.containment.shim import EXIT_SERVER_LOST, EXIT_SETUP

    if out.get("exit") == EXIT_SERVER_LOST:  # the shim's own codes, which a TUI that ran doesn't exit with
        held = str(out.get("seat") or "").startswith("held;")
        follow = "continue as `seat` says" if held else "start `aew opencode` again"
        return {**out, "ok": False, "opencode": version,
                "server_lost": f"the Lead's server ended, and nothing restarts it, so the session ended; {follow}, and "
                               f"read the server's log, {SERVER_LOG}, under `.aew/local/`"}
    if out.get("exit") != EXIT_SETUP:
        return {**out, "opencode": version}
    return {**out, "ok": False, "opencode": version,
            "not_started": "the Lead's TUI was not started; run `aew doctor`, and read the server's log, "
                           f"{SERVER_LOG}, under `.aew/local/`"}


def _readiness(engine: Any) -> None:
    """What a launch from this terminal would meet, each FAIL and WARN readiness row with its fix, as the Lead starts
    (register E125): after the credential check, so a missing credential still refuses before any start line."""
    from aew import doctor

    sys.stderr.write(doctor.readiness_lines(engine, "aew opencode"))


def _tools_before_the_tui(*, asking: bool = True) -> None:
    """The tools AEW brings, before the TUI opens: asked for only as the operator chooses, and a needed one missing
    named in one line (:func:`aew.capability.consent.at_lead_start`). It comes after the start's checks of its
    credential, its terminal, its provider variables and its provider (the contained Lead: ``require_provider``) or its
    policy and its credential (elsewhere), and before the seat is taken and the sandbox is built, either of which can
    still refuse the start (a held seat, a failed self-test). Only the contained Lead gets AEW's tools bound
    (``bind``); elsewhere (``asking=False``) the TUI runs as it is, with OpenCode's own lookup (``status.NOT_BOUND``),
    so nothing is asked there."""
    from aew.capability import consent

    consent.at_lead_start(sys.stderr, asking=asking)


def _switch_offers(engine: Any) -> Any:
    """AEW's moved defaults, asked last before the seat for the same reason as the tools: a held seat can still refuse
    the start, and the operator shouldn't answer and then be refused for something else. What it takes is applied once
    the credential is in hand. A policy switch doesn't depend on AEW's tools being bound, so both start paths ask."""
    from aew import switch_offer

    return switch_offer.at_lead_start(engine, sys.stderr)


# ---------------------------------------------------------------------------------------- the contained Lead (Linux)

def _jsonc(text: str) -> Any:
    """JSON with comments and trailing commas, as OpenCode reads its configuration (strings are left whole)."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
        elif text.startswith("//", i):
            i = text.find("\n", i) if "\n" in text[i:] else n
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end < 0 else end + 2
        else:
            out.append(c)
            i += 1
    return json.loads(re.sub(r",(\s*[}\]])", r"\1", "".join(out)))


def operator_preferences(base: Mapping[str, str]) -> tuple[dict[str, Any] | None, list[str], str | None]:
    """``(preferences, plugins, unread)``: the operator's TUI preferences (OpenCode 2.0.18's ``cli.json`` in its
    configuration directory: theme, keybinds and the like, no credential) without its ``plugins``, which stay out of
    the contained Lead (A-38's CAPR-05; the designer's addendum 1, item 2); the plugins' names; and the file, when it
    could not be read. ``None`` when there is no such file."""
    path = login.operator_dir(base, "config") / "cli.json"
    if not path.is_file():
        return None, [], None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, [], f"{path} ({type(exc).__name__})"
    if not isinstance(data, dict):
        return None, [], f"{path} (not a JSON object)"
    plugins = data.pop("plugins", None)
    items = plugins if isinstance(plugins, list) else list(plugins) if isinstance(plugins, dict) else []
    names = [str(p.get("name", "?") if isinstance(p, dict) else p) for p in items]
    return data, names, None


def operator_mcp_servers(base: Mapping[str, str]) -> tuple[list[str], list[str]]:
    """``(names, unread)``: the MCP servers the operator's own OpenCode configuration names, which the contained Lead
    does not load, and the configuration files that could not be read. Names only."""
    directory = login.operator_dir(base, "config")
    paths = [directory / name for name in CONFIG_FILES] + ([Path(base["OPENCODE_CONFIG"])]
                                                           if base.get("OPENCODE_CONFIG") else [])
    names: list[str] = []
    unread: list[str] = []
    for path in paths:
        if not path.is_file():
            continue
        try:
            data = _jsonc(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            unread.append(str(path))
            continue
        mcp = data.get("mcp") if isinstance(data, dict) else None
        servers = mcp.get("servers") if isinstance(mcp, dict) and isinstance(mcp.get("servers"), dict) else mcp
        if isinstance(servers, dict):
            names += [str(k) for k in servers if str(k) not in names]
    return names, unread


def _launching_terminal() -> list[int]:
    """The operator's terminal, standard input's device: what row 4 must not find open in the Lead's sandbox."""
    if sys.platform == "win32":
        raise UsageError("the Lead is contained on Linux only (STG-05 CS-4); on Windows it runs labelled not contained")
    rdev = os.fstat(0).st_rdev
    return [os.major(rdev), os.minor(rdev)]


def login_warning_h(policy: Mapping[str, Any] | None) -> int:
    """The execution policy's ``containment.lead.login_warning_h``, else :data:`LOGIN_WARNING_H`."""
    found = (((policy or {}).get("containment") or {}).get("lead") or {}).get("login_warning_h")
    return found if isinstance(found, int) and not isinstance(found, bool) and found >= 0 else LOGIN_WARNING_H


def _not_served(provider: str) -> str:
    """Why a provider whose models carry their own catalogue address gets no relay (the designer's addendum 2, ruling
    2): its key, stored or in the environment, never goes inside, and the Lead's configuration switches the provider
    off (``projection.LEAD_DENIED_PROVIDERS``; the designer's ruling of 2026-11-06), since AEW does not use OpenCode's
    free models."""
    return (f"not served yet: OpenCode's catalog gives each {provider}/* model an address of its own, so no relay can "
            f"carry its key, and the key stays out of the Lead; the Lead's configuration switches {provider} off")


def _left(entry: login.Login) -> str:
    """How long a refreshing login's access token has left, for the start line."""
    if entry.expires is None:
        return "its expiry unknown"
    hours = (entry.expires / 1000 - time.time()) / 3600
    if hours <= 0:
        return "expired now"
    return f"{max(1, round(hours * 60))} min left" if hours < 1 else f"{hours:.0f} h left"


class StartStages:
    """How long each stage of the contained Lead's start took, in seconds, on its label and in the debug log (the
    designer's addendum 3: five starts of 15 to 31 s on the Rocky VM went unexplained, so a recurrence in the
    operator's trial names its stage): ``version`` (the OpenCode CLI's), ``logins`` (the stored logins, the policy
    and the start lines), ``seat`` (the seat and the broker), ``sandbox`` (built and self-tested), ``network`` (the
    relays and the egress proxy), ``lead_logins`` (the Lead's own login rows; its database the first time)."""

    def __init__(self) -> None:
        self.last = time.monotonic()
        self.seconds: dict[str, float] = {}

    def mark(self, stage: str) -> None:
        now = time.monotonic()
        self.seconds[stage] = round(now - self.last, 3)
        self.last = now
        log.debug("aew opencode: start stage %s took %.3f s", stage, self.seconds[stage])


def establish_layout(engine: Any, policy: dict[str, Any] | None, run_dir: Path, *,
                     terminal: list[int] | None, bridge_dir: str | None = None,
                     bridge: str | None = None, skills_dir: str | None = None) -> tuple[Any, dict[str, Any]]:
    """Build and self-test the contained Lead's layout, including the relayed-terminal check. ``skills_dir`` is the
    copy of the Lead's skills, bound read-only and protected, as a run's (register E161)."""
    from aew.harness import containment
    from aew.harness.containment import egress

    project = str(engine.repo_root)
    return containment.establish(
        role="lead", scope="project", workspace=project, run_dir=run_dir, scratch=str(run_dir / "scratch"),
        bridge_dir=bridge_dir, policy=policy, project=project, bridge=bridge, egress_policy=egress.AnyPublic(),
        state_dir=str(engine.aew_root / LEAD_DIR), relayed_terminal={"forbid": terminal}, skills_dir=skills_dir)


class LeadProviders:
    """The provider routes of a contained Lead. Doctor checks the default start (no explicit provider variables)."""

    def __init__(self, policy: dict[str, Any] | None, provider_env: list[str], base: Mapping[str, str]) -> None:
        from aew.harness.containment import client_cert, netns

        self.provider_env = [str(n) for n in provider_env]
        by_variable = {v: p for p, v in netns.PROVIDER_KEY_ENV.items() if p not in netns.CATALOG_ADDRESSED}
        self.keys: dict[str, str] = {}
        self.fed: dict[str, str] = {}  # --provider-env variable -> the provider whose relay it feeds
        for name in self.provider_env:
            if name.upper() in netns.PROXY_NAMES:
                continue  # the relays' own route to their upstreams, as a worker's
            provider = by_variable.get(name)
            if provider is None:
                raise UsageError(f"--provider-env {name}: the contained Lead passes a provider variable to that "
                                 "provider's relay on the host, and no provider it relays reads this one (it relays "
                                 f"{', '.join(sorted(by_variable))})", variable=name)
            self.fed[name] = provider
            self.keys[provider] = str(agentenv.lookup(base, name))
        self.logins, self.no_logins = login.stored(base)
        self.lines: list[str] = []
        self.refreshing: dict[str, login.Login] = {}  # provider -> its refreshing login, relayed as stored
        self.refreshing_overrides: dict[str, str] = {}
        for entry in self.logins:
            provider = entry.integration
            if (entry.kind == "oauth" and provider in netns.REFRESHING_UPSTREAMS
                    and netns.stored_key_override(provider, policy)):
                variable = netns.PROVIDER_KEY_ENV[provider]
                field = f"containment.network.upstreams.{provider}"
                why = f"stored login not relayed because {field} is set"
                if provider in self.keys:
                    why += f", using the key supplied by `--provider-env {variable}` instead"
                else:
                    why += (f". Remove the override to use the stored login, or export {variable} and start "
                            f"`aew opencode --provider-env {variable}` to use an API key")
                    self.refreshing_overrides[provider] = why
                self.lines.append(f"{provider} ({entry.kind}): {why}")
            elif entry.integration in self.keys:
                self.lines.append(f"{entry.integration} ({entry.kind}): fed by --provider-env instead")
            elif entry.kind == login.UNKNOWN:
                self.lines.append(f"{entry.integration}: not relayed; its stored login is "
                                  f"{login.unknown_remedy(entry.integration)}")
            elif entry.integration in netns.CATALOG_ADDRESSED:
                self.lines.append(f"{entry.integration} ({entry.kind}): {_not_served(entry.integration)}")
            elif entry.kind == "oauth" and (issue := login.plan_method_issue(entry)) is not None:
                self.lines.append(f"{entry.integration} ({entry.kind}): not relayed; your stored login {issue}")
            elif entry.kind != "key" and entry.integration in netns.REFRESHING_UPSTREAMS:
                self.refreshing[entry.integration] = entry
                self.lines.append(f"{entry.integration} ({entry.kind}): relayed as stored, {_left(entry)}; AEW never "
                                  f"refreshes it: when it expires, `{login.REFRESH_COMMAND}` at your own terminal "
                                  "refreshes it, and the Lead's next request works")
            elif entry.kind != "key":
                self.lines.append(f"{entry.integration} ({entry.kind}): not relayed; of the refreshing logins, AEW "
                                  "serves those whose requests it has measured: "
                                  f"{', '.join(sorted(netns.REFRESHING_UPSTREAMS))}")
            elif entry.integration not in netns.PROVIDER_KEY_ENV:
                self.lines.append(f"{entry.integration} ({entry.kind}): not relayed; AEW does not know which "
                                  "variable OpenCode reads its key from")
            else:
                self.keys[entry.integration] = entry.secret
                self.lines.append(f"{entry.integration} ({entry.kind}): relayed")
        # Only where start_lead relays: under a shared or isolated network it relays nothing, and the Lead is told so
        # instead (E123 quick check, Q1).
        # One no profile pins a model of is not relayed: the Lead would have nothing of it to choose (E123 quick check,
        # N3). It is named at the start instead, with what to pin.
        keyless = keyless_certified(policy, self.keys, self.refreshing)
        self.unrelayed = [] if netns.relay_route(policy, True) else client_cert.unrelayed_lines(policy, "aew opencode")
        self.models = certified_models(policy, keyless)
        self.certified = {p: c for p, c in keyless.items() if self.models.get(p)}
        self.unpinned = {p: c for p, c in keyless.items() if p not in self.certified}
        # the provider variables AEW knows that are set in the operator's environment and not fed: names only
        unfed = sorted({v: p for p, v in netns.PROVIDER_KEY_ENV.items()
                        if v not in self.fed and agentenv.lookup(base, v)}.items())
        self.unfed = [v for v, p in unfed if v in by_variable]
        self.unserved = [(v, p) for v, p in unfed if v not in by_variable]


class ContainedLead(LeadProviders):
    """The contained Lead's session (STG-05 CS-4), made before the seat is taken: the operator's terminal, the
    providers to relay (their keys in this process's memory only), and what the session leaves out. Called by the
    broker once it serves (``lead_broker.run_session``'s ``contained``), it builds the sandbox and returns what runs.

    Raises ``UsageError`` before anything starts: without a terminal (the TUI runs on a relayed one), or for a
    ``--provider-env`` variable that cannot be passed or that no relayed provider reads."""

    def __init__(self, engine: Any, *, argv: list[str], provider_env: list[str], guide: str,
                 base: Mapping[str, str], stages: StartStages | None = None, model: str | None = None) -> None:
        self.stages = stages or StartStages()

        if not os.isatty(0):
            raise UsageError("the contained Lead's TUI runs on a terminal AEW relays (STG-05 CS-4): run `aew opencode` "
                             "at a terminal")
        refuse_unusable(provider_env, base)
        self.terminal = _launching_terminal()
        self.engine, self.argv, self.guide, self.base = engine, list(argv), guide, base
        self.model = model  # the Lead agent's model, from `aew opencode -- --model` (:func:`tui_args`)
        self.surface_switches: frozenset[str] = frozenset()  # set by the broker's post-offer presentation callback
        self.skills_planned: dict[str, Any] = {}  # the Lead's skills as copied, set by the same callback (E161)
        self.skills_at: projection.SkillsAt | None = None  # and where this start copied them
        policy = engine.execution_policy()[0]
        self.warning_h = login_warning_h(policy)
        super().__init__(policy, provider_env, base)
        self.mcp, self.unread = operator_mcp_servers(base)
        self.preferences, self.plugins, self.unread_preferences = operator_preferences(base)

    def announce(self, out: Any) -> None:
        """The session's start lines: names only, never a value."""
        logins = "; ".join(self.lines) or (f"none ({self.no_logins})" if self.no_logins else "none")
        out.write(f"aew opencode: contained Lead (STG-05 CS-4). Your OpenCode logins: {logins}.\n")
        for name, provider in self.fed.items():
            out.write(f"aew opencode: --provider-env {name} feeds the {provider} relay on the host; the Lead's shell "
                      "sees only a placeholder.\n")
        for provider, found in self.certified.items():
            out.write(f"aew opencode: {provider} is relayed on the host with the client certificate named in "
                      f"{found.field('cert')}, and no key.\n")
        for provider in getattr(self, "unpinned", {}):
            out.write(f"aew opencode: {_unpinned(provider)}.\n")
        for line in self.unrelayed:
            out.write(line)
        if self.unfed:
            out.write(f"aew opencode: {', '.join(self.unfed)} {'is' if len(self.unfed) == 1 else 'are'} set in your "
                      "environment and not given to the Lead; `aew opencode --provider-env NAME` feeds one to its "
                      "provider's relay on the host.\n")
        for name, provider in self.unserved:
            out.write(f"aew opencode: {name} is set in your environment: {_not_served(provider)}.\n")
        for entry in self.refreshing.values():  # addendum 2, ruling 1: it warns, and blocks nothing
            hours = (entry.expires / 1000 - time.time()) / 3600 if entry.expires is not None else 0.0
            if hours <= 0:
                out.write(f"aew opencode: your stored {entry.integration} login has expired. "
                          f"Run {login.REFRESH_STEP}.\n")
            elif hours <= self.warning_h:
                out.write(f"aew opencode: your stored {entry.integration} login expires in "
                          f"{_left(entry).removesuffix(' left')} (named when {self.warning_h} h or less is left: "
                          f"containment.lead.login_warning_h). {RENEW_STEP.format(provider=entry.integration)}\n")
        if self.mcp:
            out.write(f"aew opencode: your OpenCode configuration is not loaded in the contained Lead; its MCP servers "
                      f"are left out: {', '.join(self.mcp)}.\n")
        if self.unread:
            out.write(f"aew opencode: could not read {', '.join(self.unread)} for its MCP servers' names.\n")
        if self.preferences is not None:
            out.write("aew opencode: your TUI preferences come from your own OpenCode at each start; one you change in "
                      "the Lead lasts this session only"
                      + (f"; its TUI plugins are left out: {', '.join(self.plugins)}" if self.plugins else "") + ".\n")
        if self.unread_preferences:
            out.write(f"aew opencode: could not read your TUI preferences, {self.unread_preferences}: the Lead uses "
                      "OpenCode's defaults.\n")

    def require_provider(self) -> None:
        """Refuse the session before its sandbox, and before a seat is taken, when no provider is relayed to the Lead
        (no key and no refreshing login): its configuration switches OpenCode's own providers off
        (``projection.LEAD_DENIED_PROVIDERS``), so it would have no model at all (the designer's ruling of
        2026-11-06). The closed reason is a worker's (``netns.PROVIDER_KEY_MISSING``). A certificate provider counts
        only with a model a profile pins for it; a Lead whose only one has none is refused with what to pin (E123 quick
        check, N3)."""
        from aew.harness.containment import client_cert, netns

        models = getattr(self, "models", {})
        if self.keys or self.refreshing or any(models.get(p) for p in self.certified):
            return
        unpinned = sorted({*getattr(self, "unpinned", {}), *self.certified})
        if unpinned:
            raise HarnessIncompatible(
                f"no provider the contained Lead could use: {'; '.join(_unpinned(p) for p in unpinned)}",
                provider=unpinned[0], reason=client_cert.NO_MODEL)
        overrides = getattr(self, "refreshing_overrides", {})
        if overrides:
            raise HarnessIncompatible(
                f"no provider is relayed to the contained Lead: {'; '.join(overrides.values())}",
                provider=next(iter(overrides)), reason=netns.PROVIDER_KEY_MISSING)
        needs_relay = (" A provider with a client certificate is relayed only under containment.network.mode: "
                       "proxy_only (the default)." if getattr(self, "unrelayed", None) else "")
        variables = sorted(v for p, v in netns.PROVIDER_KEY_ENV.items() if p not in netns.CATALOG_ADDRESSED)
        raise HarnessIncompatible(
            "no provider is relayed to the contained Lead, so it would have no model: AEW does not use OpenCode's free "
            f"models, and the Lead's configuration switches them off. {netns.FREE_TIER_RULE} Log in with your own "
            "OpenCode at your own terminal, outside AEW (`opencode auth login`), or feed a key with "
            f"`--provider-env NAME` (one of {', '.join(variables)}); then start `aew opencode` again{needs_relay}",
            reason=netns.PROVIDER_KEY_MISSING)

    def __call__(self, bridge_dir: str | None, child_env: dict[str, str]) -> lead_broker.Harness:
        from aew import skills
        from aew.harness import containment, runlog, weaker_register
        from aew.harness.containment import client_cert, netns, relay

        engine = self.engine
        self.stages.mark("seat")
        run_dir = lead_broker.lead_run_dir(engine)
        keep_start_lines(run_dir)
        state = engine.aew_root / LEAD_DIR
        # The session's marker: its label's file, in its harness's environment (the register of weaker contexts'
        # scan, G3 addendum 7, ruling 2), and its entry there when its label is weaker.
        where = {"kind": "lead_opencode", "ownership": lead_broker.session_ownership(), "project": engine.repo_root,
                 "aew_root": engine.aew_root, "directory": run_dir, "marker": run_dir / "label.json"}
        policy, policy_sha256 = engine.execution_policy()
        project = str(engine.repo_root)
        at = self.skills_at or lead_skills_at(engine)
        planned = self.skills_planned
        if planned.get("exposed") and not skills.verify(planned, Path(at.folder)):
            planned = undelivered(planned)  # checked again just before it is bound: what is bound is what was copied
        layout, label = establish_layout(engine, policy, run_dir, terminal=self.terminal,
                                         bridge_dir=bridge_dir, bridge=child_env.get(lead_broker.ENV_ENDPOINT),
                                         skills_dir=at.folder if planned.get("exposed") else None)
        self.stages.mark("sandbox")
        label["session"] = run_dir.name
        label["skills"] = skills_label(planned, bound=bool(planned.get("exposed")) and layout is not None
                                       and at.folder in layout.skills_binds)
        label["start_s"] = self.stages.seconds  # the stages to come are added in place, before the label is recorded
        if layout is None:  # allowed weaker by the policy: the TUI runs as it does elsewhere, labelled so
            # No relay runs, so a Lead whose only provider takes the certificate would have none: refused, as a
            # worker is after `establish` (E123 quick check, N1).
            if self.certified and not (self.keys or self.refreshing):
                provider = sorted(self.certified)[0]
                raise ContainmentUnavailable(str(client_cert.no_relay(provider, policy, on_relay_route=False,
                                                                      lead=True)),
                                             provider=provider, reason=client_cert.NO_RELAY)
            sys.stderr.write(f"aew opencode: the Lead runs NOT contained ({label['filesystem']}): "
                             f"{label.get('weaker_because')}\n")
            if not self.unrelayed:  # its start lines said them already under a shared or isolated network
                _unrelayed(engine)
            self._record(run_dir, label)
            entry = weaker_register.enter(label=label, **where)
            env = entry.mark({**child_env, **{n: str(agentenv.lookup(self.base, n)) for n in self.provider_env},
                              **capabilities.FIXED_SWITCHES})
            password = secrets.token_urlsafe(32)
            spec = serve_spec(state / "server")
            return lead_broker.Harness(argv=netns.shim_argv({"in": [], "out": [], "serve": spec}, self.argv),
                                       env={**env, "OPENCODE_PASSWORD": password}, relay=False, label=label,
                                       close=lambda: None, entry=entry,
                                       poster=lead_poster(policy, password, url_file=Path(spec["url_file"])))
        line = containment.tree_masks_line(layout)
        if line:
            sys.stderr.write(f"aew opencode: {line}.\n")
        network: netns.RunNetwork | None = None
        try:
            store = state / login.STORE_REL
            try:  # every contained session starts with no saved permission, or does not start (E118)
                login.clear_saved_permissions(store, state)
            except (OSError, sqlite3.Error) as exc:
                raise ContainmentUnavailable(
                    f"the contained Lead starts with no saved permissions, and its store's could not be cleared "
                    f"({type(exc).__name__}: {exc}); {login.clear_failure_step(store, exc)}",
                    reason="saved_permissions", path=str(store)) from None
            try:  # and with no login row an earlier session wrote, whatever its own logins, or does not start
                login.clear_aew_logins(store, state)
            except (OSError, sqlite3.Error) as exc:
                raise ContainmentUnavailable(
                    f"the contained Lead starts with none of the login rows earlier sessions gave it, and its store's "
                    f"could not be removed ({type(exc).__name__}: {exc}); {login.clear_failure_step(store, exc)}",
                    reason="stale_logins", path=str(store)) from None
            if layout.private_network:
                network = netns.RunNetwork.start_lead(
                    layout, keys=self.keys, provider_env=self.provider_env, policy=policy, env=self.base,
                    refreshing={p: login.StoredLogin(p, self.base) for p in self.refreshing},
                    keyless=list(self.certified), record=relay.RequestLog(run_dir / runlog.RELAY_REQUESTS),
                    policy_sha256=policy_sha256)
                label["network"].update(network.describe())
                self.stages.mark("network")
            from aew.capability import ops as capability

            # The tools its sandbox's self-test settled, by the names the Lead calls them, as a worker is told
            config = projection.lead_config(self.guide, contained=label,
                                            relays=network.lead_bases() if network else None,
                                            models={p: m for p, m in self.models.items()
                                                    if network is not None and p in network.relays},
                                            tools=capability.placed(label, contained=True),
                                             push_wake=pushes_wakes(engine), switches=self.surface_switches,
                                            skills_dir=at, skills_planned=planned, model=self.model)
            inside = self._inside(child_env, layout, run_dir, state, config, network)
            password = secrets.token_urlsafe(32)
            launch_env = {**inside, "OPENCODE_PASSWORD": password, weaker_register.MARKER: str(where["marker"])}
            leaked = []
            if network is not None:
                serialized = json.dumps(config)
                leaked = network.leaks(*launch_env.values(), json.dumps(launch_env), serialized)
                network.record_credential_check(run_dir, launch_env, serialized, gate_matches=leaked)
            if leaked:  # F28 §3.6, row 6: names only
                raise ContainmentUnavailable(f"a provider key would be inside the Lead's sandbox: {', '.join(leaked)}",
                                             reason="credential_inside")
            if network is not None and network.login_sentinels:
                try:
                    self._seed_logins(layout, inside, project, state, network.login_sentinels)
                except (OSError, subprocess.SubprocessError, sqlite3.Error) as exc:  # the Lead goes on without them
                    sys.stderr.write(f"aew opencode: {', '.join(sorted(network.login_sentinels))} could not be given "
                                     f"to the contained Lead ({type(exc).__name__}): the Lead cannot use "
                                     f"{'it' if len(network.login_sentinels) == 1 else 'them'} this session.\n")
                self.stages.mark("lead_logins")
            own_network = network if network is not None and network.dir else None
            spec = own_network.spec() if own_network else {"in": [], "out": []}
            # The server in the sandbox with the TUI, in the same environment, which is what every Lead shell gets: the
            # TUI sends a --server none of its own (ADR-0009, amendment 2026-11-08). In a network of its own the broker
            # reaches it by the shim's server leg, as a worker's supervisor does.
            served = serve_spec(run_dir / "harness" / "xdg-runtime", port=netns.SERVER_PORT if own_network else 0)
            poster = lead_poster(policy, password, url_file=Path(served["url_file"]),
                                 unix=own_network.server_socket if own_network else None)
            argv = containment.bwrap_argv(layout, netns.shim_argv({**spec, "ctty": True, "serve": served}, self.argv),
                                          cwd=project, path=inside.get("PATH"))
            self._record(run_dir, label)
            # A sandbox on the host's network (containment.network.mode: shared) is weaker, and enters the register
            entry = weaker_register.enter_if_weaker(label, **where)
        except BaseException:
            self._retire(run_dir, layout, network)
            raise
        return lead_broker.Harness(argv=argv, env=launch_env, relay=True, label=label,
                                   close=lambda: self._retire(run_dir, layout, network), entry=entry, poster=poster)

    def _inside(self, child_env: Mapping[str, str], layout: Any, run_dir: Path, state: Path,
                config: dict[str, Any], network: Any) -> dict[str, str]:
        """The TUI's environment in the sandbox: the curated one without the operator's ``XDG_*`` or OpenCode
        configuration file, AEW's own XDG directories (configuration and runtime per session, so a preference
        changed inside lasts that session; data, state and cache per project, the state seeded once with the
        operator's recent models), the layout's (its private git), the contained projection, the operator's TUI
        preferences without their plugins, and the network's sentinels and proxies."""
        env = {k: v for k, v in child_env.items()
               if not k.upper().startswith("XDG_") and k.upper() != "OPENCODE_CONFIG"}
        env.update(layout.env)
        dirs = {"CONFIG": run_dir / "harness" / "xdg-config", "RUNTIME": run_dir / "harness" / "xdg-runtime",
                "DATA": state / "xdg-data", "STATE": state / "xdg-state", "CACHE": state / "xdg-cache"}
        created = not dirs["STATE"].exists()
        for kind, directory in dirs.items():
            directory.mkdir(parents=True, exist_ok=True)
            env[f"XDG_{kind}_HOME" if kind != "RUNTIME" else "XDG_RUNTIME_DIR"] = str(directory)
        os.chmod(dirs["RUNTIME"], 0o700)
        if created:
            self._seed_models(dirs["STATE"])
        env.update({"OPENCODE_CONFIG_CONTENT": json.dumps(config, sort_keys=True), CONTAINED_ENV: "1"})
        if layout.tree_masks:  # so a write that meets one is explained as a mask (addendum 7)
            env[process_kind.LEAD_MASKS_ENV] = json.dumps([list(m) for m in layout.tree_masks])
        if self.preferences is not None:  # merged over the session's own cli.json by OpenCode (addendum 1, item 2)
            env["OPENCODE_CLI_CONFIG_CONTENT"] = json.dumps(self.preferences, sort_keys=True)
        env = network.harness_env(env) if network is not None else env
        return {**env, **capabilities.FIXED_SWITCHES}  # last, after the sentinels (register E35)

    def _seed_models(self, state_home: Path) -> None:
        """The Lead's recent and favourite models, once, as its state is created: a copy of the operator's
        ``model.json`` (model ids: no credential and no prompt), when it is a small JSON object. Never the prompt
        history, which carries other projects' prompts (the designer's addendum 1, item 3)."""
        source = login.operator_dir(self.base, "state") / "model.json"
        try:
            if not source.is_file() or source.stat().st_size > MODEL_SEED_MAX:
                return
            data = json.loads(source.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(data, dict):
            target = state_home / "opencode" / "model.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(data), encoding="utf-8")

    def _seed_logins(self, layout: Any, inside: Mapping[str, str], project: str, state: Path,
                     sentinels: Mapping[str, str]) -> None:
        """The Lead's own login store gets a row for each refreshing login its relays serve: its access token the
        relay's sentinel, its expiry :data:`INSIDE_LOGIN_S` off and its metadata placeholders, so the TUI's own code
        uses the login as it would the operator's (the account header included, which the relay replaces) and never
        tries to refresh it. AEW's rows only (``cred_aew_<provider>``), written each session, since the sentinels
        are new each time; an AEW row whose login is gone goes. The first time, OpenCode makes the database itself,
        in the sandbox with no route out (``session list``), so its schema is always its own."""
        from aew.harness import containment

        db = state / login.STORE_REL
        login.own_store(db, state)
        if not db.is_file():
            subprocess.run(containment.bwrap_argv(layout, [*binary_command(), "session", "list"], cwd=project,
                                                  path=inside.get("PATH")),
                           env=dict(inside), capture_output=True, timeout=SEED_TIMEOUT_S, stdin=subprocess.DEVNULL,
                           check=False)
        if not db.is_file():
            raise FileNotFoundError(f"OpenCode made no database at {db}")
        login.own_store(db, state)  # as OpenCode left it
        now = int(time.time() * 1000)
        con = sqlite3.connect(db, timeout=login.BUSY_TIMEOUT_S)
        try:
            with con:
                login.require_schema(con, "credential", login.CREDENTIAL_SCHEMA)  # else skipped, as any failure
                con.execute("DELETE FROM credential WHERE id LIKE 'cred_aew_%'")
                for provider, token in sorted(sentinels.items()):
                    entry = self.refreshing[provider]
                    meta = {k: "aew-relay-placeholder" for k in login.LOGIN_HEADERS.get(provider, {}).values()
                            if entry.metadata.get(k)}
                    value = {"type": "oauth", "methodID": entry.method, "refresh": login.RELAY_NO_REFRESH,
                             "access": token, "expires": now + INSIDE_LOGIN_S * 1000, "metadata": meta}
                    con.execute("UPDATE credential SET active = 0 WHERE integration_id = ?", (provider,))
                    row = (f"cred_aew_{provider}", provider, "AEW relay", json.dumps(value), entry.method, 1, now, now)
                    con.execute(login.CREDENTIAL_INSERT, row)
        finally:
            con.close()

    @staticmethod
    def _record(run_dir: Path, label: dict[str, Any]) -> None:
        """The session's label, beside its run directory's state, for what reads it (G3, #269): the one writer both
        Lead routes use (:func:`lead_broker.record_label`)."""
        lead_broker.record_label(run_dir, label)

    @staticmethod
    def _retire(run_dir: Path, layout: Any, network: Any) -> None:
        from aew.harness import containment

        if network is not None:
            network.close()
        elif layout is not None and layout.net_dir:
            shutil.rmtree(layout.net_dir, ignore_errors=True)
        containment.retire_private_git(run_dir)
