"""Execution policy (ADR-0010): which harness, provider, model and effort run an invocation.

Model routing is policy, not architecture (WC §18). The policy is resolved exactly once, when an
invocation is created, and the result is pinned on it: editing the policy never changes an in-flight
invocation, and every harness run of that invocation uses the same pin. There is no built-in provider
or model. An unconfigured policy pins nothing (``execution: null``), and harness launch refuses such
an invocation; scripted roles, which never launch a harness, are unaffected.

Resolution, most specific first: role card, then risk class, then archetype, then the default route.
The Lead may override one dispatch (``--profile``, or ``--model PROVIDER/MODEL`` and ``--effort``);
the pin then records ``selected_by: lead``.

A profile's model is written exactly as the harness lists it (``provider/model``), with or without a separate
``provider``. The pin always holds the provider and the model apart, as the harness adapter's model identity maps them
(``HarnessAdapter.model_identity``, ADR-0010 amendment 2026-10-11): this module never splits a model id itself.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from aew.errors import UsageError, ValidationFailed
from aew.schemas import schema, validate
from aew.util import load_yaml, sha256_bytes

if TYPE_CHECKING:
    from aew.harness.base import HarnessAdapter

REL_PATH = "policy/execution.yaml"  # conventional location; project.yaml policy.execution overrides it
DEFAULT_HARNESS = "opencode"
EFFORT_CHARS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-")

PACK_SLICES_OFF, PACK_SLICES_STRUCTURAL = "off", "structural"
# What a new project's policy holds (ADR-0015, amended 2026-11-11): maps on. An absent key still
# reads as off (``pack_slices``), so a project initialized before this default keeps its packs until the operator takes
# the switch offer (``aew.switch_offer``), which reads its target from here.
NEW_PROJECT_PACK_SLICES = PACK_SLICES_STRUCTURAL
# The worker's map reads (register F15.8; ``maps.reads``): ``structural`` offers a worker run the bridge's map
# operations (``bridge.MAP_OPERATIONS``) and the prompt line that names them; ``off``, as an absent key reads, leaves
# the run's prompt and operations byte-identical to a project without them. On for a new project (the operator,
# 2026-11-25, O1); a project initialized before keeps its setting, as maps' pack slices did (E62). The mapping series'
# PR B adds ``facts`` above ``structural``.
MAPS_READS_OFF, MAPS_READS_STRUCTURAL = "off", "structural"
MAPS_SYMBOLS_OFF, MAPS_SYMBOLS_CTAGS = "off", "ctags"
MAPS_SYMBOLS_PYTHON = "python-ast"
# The syntax profiles `aew init --map-symbols` sets: the stored one only, since init builds it.
INIT_MAPS_SYMBOLS = (MAPS_SYMBOLS_PYTHON,)
NEW_PROJECT_MAPS_READS = MAPS_READS_STRUCTURAL
MESSAGING_DISABLED, MESSAGING_ENABLED = "disabled", "enabled"
NEW_PROJECT_MESSAGING = MESSAGING_ENABLED
# Raw-history search (register F21's Arm B; ``recall.raw_history_search``): ``explicit`` registers `aew history search`
# for an operator terminal and the Lead, whose contained session reads it relayed to its broker (register E185; A-57
# KP-B1, KP-R32). On for a new project; an absent key reads ``off``, so a project initialized before keeps it off until
# the operator takes the switch offer's row (``aew.switch_offer``), which reads its target from here.
RAW_HISTORY_SEARCH_OFF, RAW_HISTORY_SEARCH_EXPLICIT = "off", "explicit"
NEW_PROJECT_RAW_HISTORY_SEARCH = RAW_HISTORY_SEARCH_EXPLICIT

TEMPLATE = """\
# AEW execution policy (ADR-0010): which harness, provider, model and effort run each invocation.
# It is resolved once at dispatch and pinned on the invocation, so editing this file never changes an
# in-flight invocation. There is no built-in provider or model: until `configured: true`, invocations
# are dispatched without a pinned execution and `aew harness launch` refuses them. The Lead can still
# pin one dispatch explicitly with `--profile NAME` or `--model PROVIDER/MODEL [--effort E]`.
#
# Secrets never go in this file. `provider_env` lists only the NAMES of environment variables that the
# harness server process needs (for example a provider API key); the agent's own shell never gets them.
#
# Routing, most specific first: cards (role card id), classes (risk class "0".."4"), archetypes
# (implementer, reviewer, verifier, investigator, researcher, planner), then default. `effort` is the
# harness's reasoning-effort variant. Write `model` exactly as the harness lists it (`provider/model`); `provider` may
# then be left out. A model id whose prefix names another provider than `provider` is refused, naming what to write.
# `aew doctor` shows each profile's model as the harness will be given it.
#
# Example (illustrative ids):
#   configured: true
#   harness: opencode
#   profiles:
#     standard: {model: anthropic/claude-sonnet-5, effort: high}
#     light: {provider: anthropic, model: claude-haiku-4-5, effort: low}
#   routing:
#     default: standard
#     archetypes: {reviewer: standard}
#     classes: {"0": light}
#     cards: {}
#   provider_env: [ANTHROPIC_API_KEY]
#
# Containment (Linux): every harness run and the checks it runs execute in a bubblewrap sandbox that can write
# only the run's own roots. `containment: {mode: required}` is the default and refuses a launch whose sandbox
# cannot be established; `mode: allow_weaker` launches it labelled workdir_separation_only. `writable` adds
# directories every run may write (for example a shared build cache); `hide` masks further secrets.
schema: aew/execution/v1
configured: false
harness: opencode
profiles: {}
routing:
  default: null
  archetypes: {}
  classes: {}
  cards: {}
provider_env: []
# Steering (crawl/walk/run): crawl is the standing mode from `aew init`, which pins this policy (a project made before
# this template: from the adopt that pins it, or its migration to v2). Under crawl the loop runs no step itself: it
# stops at each step it could take, and the Lead takes that step itself (walk too, outside its bookkeeping steps). Such
# a stop names the step as the Lead's: status shows it, but the notifier below does not, and the Lead is not woken for
# it. The notifier shows each stop that needs attention once. Unattended Run is the operator's to switch on, for one
# Lead generation, with `aew lead mode raise run` approved at the operator endpoint. It needs the notifier below, and
# a `deadline_s` on every profile routing can pick (first configuration writes one with its model, provisional until a
# measured run replaces it, with `deadline_scope: run`: it bounds only runs started under Run).
steering:
  mode: crawl
# The notifier the operator endpoint runs for each event while it serves: `aew notify desktop` shows it as a desktop
# notification (notify-send on Linux, a toast on Windows). With no desktop session it is unavailable, and Run refuses
# it; `aew notify desktop --check` says why. Any argv of your own may replace it: it gets the event as JSON on stdin.
notify:
  command: [aew, notify, desktop]
# Lead messages and replies are stored on the worker invocation's thread. An existing policy with this key absent
# stays off until the operator adopts it, and can keep it off explicitly with `disabled`.
coordination:
  messaging: """ + NEW_PROJECT_MESSAGING + """
# Raw-history search: `aew history search` finds archived records and the evidence they hold, credentials redacted, for
# the operator and the Lead (never inside an invocation). "off" (quoted) leaves the command unregistered.
recall:
  raw_history_search: """ + NEW_PROJECT_RAW_HISTORY_SEARCH + """
# Project maps (ADR-0015): each worker's pack carries a bounded, fenced slice of the repository's structural map, made
# from its Git objects, as navigation and never authority, and the Lead's resume view shows the map's freshness. "off"
# (quoted: YAML reads a bare off as a boolean) leaves packs and the resume view as in a project without maps. `reads`
# offers each worker run `aew map show` and `aew map search` through its run's bridge, answered at the run's own base;
# "off" leaves the worker's prompt and operations as in a project without them.
maps:
  pack_slices: """ + NEW_PROJECT_PACK_SLICES + """
  reads: """ + NEW_PROJECT_MAPS_READS + "\n"


def policy_path(aew_root: Path, manifest: dict[str, Any]) -> Path:
    rel = (manifest.get("policy") or {}).get("execution") or REL_PATH
    return aew_root / rel


def load(aew_root: Path, manifest: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    """The execution policy and the sha256 of its file, or ``(None, None)`` when the file is absent.

    A project initialized before M3 has no file: it behaves exactly like an unconfigured policy.
    A present but invalid file fails closed (no dispatch can pin from a policy AEW cannot read).
    """
    path = policy_path(aew_root, manifest)
    if not path.exists():
        return None, None
    raw = path.read_bytes()
    return parse(raw, source=str(path)), sha256_bytes(raw)


def parse(raw: bytes, *, source: str) -> dict[str, Any]:
    """An execution policy from its file's bytes: parsed, schema-validated and semantically checked. Callers that pin
    the file hash these same bytes, so what is checked is what is used."""
    data = load_yaml(raw.decode("utf-8"), source=source)
    refuse_yaml_boolean(data, source=source)
    validate("execution", data, source=source)
    check_semantics(data, source=source)
    return data


NO_SUCH_PROFILE, NO_DEFAULT_ROUTE = "NO_SUCH_PROFILE", "NO_DEFAULT_ROUTE"
PLAN_PROVIDER, PLAN_OVERRIDE, PLAN_QUALIFICATION = "PLAN_PROVIDER", "PLAN_OVERRIDE", "PLAN_QUALIFICATION"
ROUTE_TABLES = ("archetypes", "classes", "cards")
API_KEY, PLAN_LOGIN = "api_key", "plan_login"


def profile_credential(policy: dict[str, Any], profile: dict[str, Any], provider: str) -> str:
    return profile.get("credential") or (policy.get("credentials") or {}).get(provider, API_KEY)


def semantic_problems(policy: dict[str, Any], *, adoption: bool = False
                      ) -> list[tuple[tuple[str, ...], str, str | None]]:
    """The policy's semantic problems, as structure: ``(location, code, target)`` with the location as keys from the
    document's root, the code (``NO_SUCH_PROFILE``, ``NO_DEFAULT_ROUTE``) and the route's target profile name (None for
    a missing default). For a schema-valid policy. ``check_semantics`` words them; the configuration projection
    (register F46.1, proposal §7 rule 1) shows them without the values."""
    profiles = policy["profiles"]
    routing = policy["routing"]
    targets = [(("routing", "default"), routing.get("default"))] if routing.get("default") else []
    for table in ROUTE_TABLES:
        targets += [(("routing", table, key), name) for key, name in (routing.get(table) or {}).items()]
    out: list[tuple[tuple[str, ...], str, str | None]] = [
        (where, NO_SUCH_PROFILE, name) for where, name in targets if name not in profiles]
    if policy["configured"] and not routing.get("default"):
        out.append((("routing", "default"), NO_DEFAULT_ROUTE, None))
    out.extend(_plan_login_problems(policy, adoption=adoption))
    return out


def check_semantics(policy: dict[str, Any], *, source: str, adoption: bool = False) -> None:
    problems = []
    for where, code, detail in semantic_problems(policy, adoption=adoption):
        if code == NO_SUCH_PROFILE:
            detail = f"no profile {detail!r}"
        elif code == NO_DEFAULT_ROUTE:
            detail = "a configured policy needs a default route"
        problems.append(f"{'.'.join(where)}: {detail}")
    if problems:
        raise ValidationFailed(f"{source}: execution policy is inconsistent", violations=problems)


def _builtin_adapter(harness: str) -> type[HarnessAdapter]:
    """The built-in adapter of ``harness``, never one ``AEW_HARNESS_ADAPTERS`` names (an adapter cannot declare its
    own qualification); a harness with none is the base adapter, which declares nothing qualified."""
    from aew.harness import registry
    from aew.harness.base import HarnessAdapter

    if harness not in registry.BUILTIN:
        return HarnessAdapter
    return registry.load_builtin(harness)


def _plan_login_problems(policy: dict[str, Any], *, adoption: bool) -> list[tuple[tuple[str, ...], str, str]]:
    providers: list[tuple[tuple[str, ...], str, str]] = [
        (("credentials", provider), provider, str(policy.get("harness") or DEFAULT_HARNESS))
        for provider, value in (policy.get("credentials") or {}).items() if value == PLAN_LOGIN
    ]
    policy_harness = str(policy.get("harness") or DEFAULT_HARNESS)
    for name, profile in policy["profiles"].items():
        inferred, sep, _ = profile["model"].partition("/")
        provider = profile.get("provider") or (inferred if sep else "")
        harness = profile_harness(policy, profile)
        if profile.get("credential") == PLAN_LOGIN:
            providers.append((("profiles", name, "credential"), provider, harness))
        elif profile_credential(policy, profile, provider) == PLAN_LOGIN and harness != policy_harness:
            # It inherits the plan from `credentials:`, on a harness other than the policy's.
            providers.append((("profiles", name, "harness"), provider, harness))
    if not providers:
        return []

    from aew.harness.containment import netns, routes

    problems = []
    for where, provider, harness in sorted(providers):
        served = routes.plan_providers(harness)
        if provider not in served:
            measured = (f"AEW serves the plan logins whose requests it has measured on {harness}: "
                        f"{', '.join(sorted(served))}" if served else f"AEW serves no plan login on {harness}")
            problems.append((where, PLAN_PROVIDER, f"{measured}; use `credential: api_key` for {provider}"))
        elif netns.stored_key_override(provider, policy):
            problems.append((where, PLAN_OVERRIDE,
                             f"plan_login for {provider} cannot be used with a containment.network.upstreams override"))
        elif adoption and not (adapter := _builtin_adapter(harness)).plan_login_qualified():
            versions = ", ".join(adapter.tested_versions())
            pinned = (f"pinned {adapter.title()} {versions}" if adapter.name else
                      f"harness {harness}, which has no built-in adapter and is never qualified")
            problems.append((where, PLAN_QUALIFICATION, f"plan_login for {provider} is awaiting qualification for "
                             f"{pinned}; use `credential: api_key` for {provider} until then"))
    return problems


PRESENTATION_STANDARD, PRESENTATION_COMPACT = "standard", "compact"
PUSH_WAKE_OFF, PUSH_WAKE_ON = "off", "on"


# The execution policy's string-valued switches, by path, with their values (the first is what an absent key reads;
# what a new project holds is the template's, ``new_project_switches``). YAML 1.1 reads
# an unquoted ``off`` (and ``no``, ``false``, ``on``, ``yes``, ``true``) as a boolean, which a schema enum refuses
# without saying why; ``refuse_yaml_boolean`` names the cause and the quoted fix (the convention of PR #143's
# ``maps.pack_slices``, the lead developer's decision). A new string switch adds its row here.
STRING_SWITCHES: dict[tuple[str, str], tuple[str, ...]] = {
    ("maps", "pack_slices"): (PACK_SLICES_OFF, PACK_SLICES_STRUCTURAL),  # register F22.1 (plan §5.1)
    ("maps", "reads"): (MAPS_READS_OFF, MAPS_READS_STRUCTURAL),  # register F15.8 (the mapping series' PR A)
    ("maps", "symbols"): (MAPS_SYMBOLS_OFF, MAPS_SYMBOLS_CTAGS, MAPS_SYMBOLS_PYTHON),
    ("recall", "raw_history_search"): (RAW_HISTORY_SEARCH_OFF, RAW_HISTORY_SEARCH_EXPLICIT),  # F21, Arm B; E185
    ("coordination", "messaging"): (MESSAGING_DISABLED, MESSAGING_ENABLED),  # register F9, F9-A (plan v4 D-15)
    ("surface", "presentation"): (PRESENTATION_STANDARD, PRESENTATION_COMPACT),  # register F9, F9-A (plan v4 D-33)
    ("lead", "push_wake"): (PUSH_WAKE_ON, PUSH_WAKE_OFF),  # steering PR 2; on by default from PR 3
}


def new_project_switches() -> dict[tuple[str, str], str]:
    """Each string switch the template sets, with the value a new project holds. The table's first value is what an
    absent key reads; a project initialized before the template set a switch holds that until the operator changes
    it (the configuration view and the board show both)."""
    template = load_yaml(TEMPLATE)
    out = {}
    for block, key in STRING_SWITCHES:
        value = (template.get(block) or {}).get(key) if isinstance(template, dict) else None
        if isinstance(value, str):
            out[(block, key)] = value
    return out


def refuse_yaml_boolean(policy: Any, *, source: str) -> None:
    """Refuse a string switch that YAML read as a boolean, before the schema, at parse and at adoption: a
    ``VALIDATION_FAILED`` with ``reason: yaml_boolean``, the ``field`` and a message naming the cause and the fix (the
    quoted value). A refused policy is not adopted, and the switch keeps its adopted value."""
    if not isinstance(policy, dict):
        return
    for (block, key), allowed in STRING_SWITCHES.items():
        section = policy.get(block)
        value = section.get(key) if isinstance(section, dict) else None
        if isinstance(value, bool):
            field = f"{block}.{key}"
            # An unquoted off reads as false: the fix names what was typed first, whichever value is the default.
            named = sorted(allowed, key=lambda a: a != "off") if value is False else list(allowed)
            raise ValidationFailed(
                f"{source}: {field} was read as the YAML boolean {str(value).lower()}: YAML reads an unquoted off (or "
                f"no, false, on, yes, true) as a boolean. Quote the value: {key}: \"{named[0]}\" (or "
                f"{', '.join(named[1:])})", reason="yaml_boolean", field=field, allowed=list(allowed))


def messaging(policy: dict[str, Any] | None) -> str:
    """The coordination switch (``coordination.messaging``, F9-A plan D-15): ``disabled`` unless the policy says
    ``enabled``. Absent policy and absent key are ``disabled``. Callers pass the adopted policy only (D-15: the switch
    is read from adopted bytes, ``aew.engine.coordination_ops.messaging_switch``)."""
    value = ((policy or {}).get("coordination") or {}).get("messaging")
    return MESSAGING_ENABLED if value == MESSAGING_ENABLED else MESSAGING_DISABLED


def push_wake(policy: dict[str, Any] | None) -> str:
    """Whether the Lead broker posts wakes into the Lead's session (``lead.push_wake``, steering design §1): ``on``
    unless the policy says ``off``. Off, the Lead waits with `harness_wait`, and no wake is posted. Absent policy and
    absent key are the schema's default, as for :func:`quiet_wake_s`."""
    spec = schema("execution")["properties"]["lead"]["properties"]["push_wake"]
    value = ((policy or {}).get("lead") or {}).get("push_wake")
    return str(value) if value in spec["enum"] else str(spec["default"])


def wakes_post_here(policy: dict[str, Any] | None) -> bool:
    """Whether AEW posts wakes for this policy on this platform: ``lead.push_wake`` is on, and it isn't Windows.
    Windows is a declared gap (register E210's note of 2026-11-08): its launch was run for real, a wake never has
    been, so the Lead there waits with `harness_wait`, whatever the policy says."""
    return push_wake(policy) == PUSH_WAKE_ON and sys.platform != "win32"


def quiet_wake_s(policy: dict[str, Any] | None) -> int:
    """The Lead's quiet backstop (``lead.quiet_wake_s``, steering design §1): a live run with no wake for this many
    seconds wakes the Lead with why ``quiet``. Absent policy and absent key are the schema's default; the schema owns
    the default and the bounds, and an adopted policy has been validated against them."""
    spec = schema("execution")["properties"]["lead"]["properties"]["quiet_wake_s"]
    value = ((policy or {}).get("lead") or {}).get("quiet_wake_s")
    if isinstance(value, int) and not isinstance(value, bool) and spec["minimum"] <= value <= spec["maximum"]:
        return value
    return int(spec["default"])


def wake_route_wait_s(policy: dict[str, Any] | None) -> int:
    """The cap on a Lead's wait where wakes post (``lead.wake_route_wait_s``, A-58 CL-04.c): the wait returns by then
    and tells the Lead to end its turn. Absent policy and absent key are the schema's default; the schema owns the
    default and the bounds, as for :func:`quiet_wake_s`."""
    spec = schema("execution")["properties"]["lead"]["properties"]["wake_route_wait_s"]
    value = ((policy or {}).get("lead") or {}).get("wake_route_wait_s")
    if isinstance(value, int) and not isinstance(value, bool) and spec["minimum"] <= value <= spec["maximum"]:
        return value
    return int(spec["default"])


def presentation(policy: dict[str, Any] | None) -> str:
    """The typed surface's presentation (``surface.presentation``, F9-A plan D-33): ``standard`` unless ``compact``."""
    value = ((policy or {}).get("surface") or {}).get("presentation")
    return PRESENTATION_COMPACT if value == PRESENTATION_COMPACT else PRESENTATION_STANDARD


def pack_slices(policy: dict[str, Any] | None) -> str:
    """The project-map switch (``maps.pack_slices``, register F22.1 plan §5.1). A new project's policy holds
    :data:`NEW_PROJECT_PACK_SLICES`; an absent policy, an absent key and an unreadable policy all mean ``off``, so a
    project initialized before that default changes no pack until the operator takes the switch offer."""
    return str(((policy or {}).get("maps") or {}).get("pack_slices") or PACK_SLICES_OFF)


def maps_reads(policy: dict[str, Any] | None) -> str:
    """The worker map-reads switch (``maps.reads``, register F15.8). A new project's policy holds
    :data:`NEW_PROJECT_MAPS_READS`; an absent policy, an absent key and any other value mean ``off``. A run reads it
    once, at launch, into its own snapshot (``contract.run_maps_reads``), never from today's policy."""
    value = ((policy or {}).get("maps") or {}).get("reads")
    return MAPS_READS_STRUCTURAL if value == MAPS_READS_STRUCTURAL else MAPS_READS_OFF


def maps_symbols(policy: dict[str, Any] | None) -> bool:
    """Select the experimental syntax profile for a project that enables map reads."""
    return symbol_profile(policy) != MAPS_SYMBOLS_OFF


def symbol_profile(policy: dict[str, Any] | None) -> str:
    """The syntax profile a policy selects: ``ctags`` or ``python-ast`` when map reads are ``structural``, else
    ``off``."""
    value = ((policy or {}).get("maps") or {}).get("symbols")
    if maps_reads(policy) == MAPS_READS_STRUCTURAL and value in (MAPS_SYMBOLS_CTAGS, MAPS_SYMBOLS_PYTHON):
        return str(value)
    return MAPS_SYMBOLS_OFF


def raw_history_search(policy: dict[str, Any] | None) -> str:
    """The raw-history search switch (``recall.raw_history_search``, register F21, E185). A new project's policy holds
    :data:`NEW_PROJECT_RAW_HISTORY_SEARCH`; an absent policy, an absent key and any other value mean ``off``. Whether
    the command exists is read from the adopted bytes only (``aew.engine.recall.search_enabled``)."""
    value = ((policy or {}).get("recall") or {}).get("raw_history_search")
    return RAW_HISTORY_SEARCH_EXPLICIT if value == RAW_HISTORY_SEARCH_EXPLICIT else RAW_HISTORY_SEARCH_OFF


def route(policy: dict[str, Any], *, archetype: str, card_id: str | None, risk_class: int | None) -> tuple[str, str]:
    """(profile name, the rule that selected it) for a configured policy."""
    routing = policy["routing"]
    if card_id and card_id in (routing.get("cards") or {}):
        return routing["cards"][card_id], f"card:{card_id}"
    if risk_class is not None and str(risk_class) in (routing.get("classes") or {}):
        return routing["classes"][str(risk_class)], f"class:{risk_class}"
    if archetype in (routing.get("archetypes") or {}):
        return routing["archetypes"][archetype], f"archetype:{archetype}"
    return routing["default"], "default"


# The harness adapter's model identity: ``(harness, provider or None, model as typed, field)`` to an object with
# ``provider`` and ``model`` (``aew.harness.models.ModelIdentity``), refusing an id that maps to no pair. The engine
# passes the adapter's own (``aew.harness.registry.model_identity``); without one, the rule every adapter inherits.
ModelIdentityFn = Callable[[str, "str | None", str, str], Any]


def _shared_identity(harness: str, provider: str | None, model: str, field: str) -> Any:
    from aew.harness.models import from_profile  # a leaf module: the rule every adapter inherits

    return from_profile(provider, model, field=field)


def profile_harness(policy: dict[str, Any] | None, profile: dict[str, Any]) -> str:
    return str(profile.get("harness") or (policy or {}).get("harness") or DEFAULT_HARNESS)


def model_pair(policy: dict[str, Any], name: str, identity: ModelIdentityFn | None = None) -> Any:
    """Profile ``name``'s model identity (the provider and the model apart, as its harness's adapter maps them).
    Raises ``VALIDATION_FAILED`` naming ``profiles.<name>.model``, the value and the fix when it maps to no pair."""
    profile = policy["profiles"][name]
    return (identity or _shared_identity)(profile_harness(policy, profile), profile.get("provider"),
                                          str(profile["model"]), f"profiles.{name}.model")


def _pin(policy: dict[str, Any], name: str, *, selected_by: str, rule: str, sha: str | None,
         identity: ModelIdentityFn | None) -> dict[str, Any]:
    profile = policy["profiles"][name]
    pair = model_pair(policy, name, identity)
    # `deadline_scope`, only when the profile sets it: which runs its deadline bounds is the supervisor's to apply
    # (`supervisor.applied_deadline`), since a legality module never reads the steering mode (CWR §11)
    scope = {"deadline_scope": profile["deadline_scope"]} if profile.get("deadline_scope") else {}
    return {"profile": name, "harness": profile_harness(policy, profile),
            "provider": pair.provider, "model": pair.model, "effort": profile.get("effort"),
            "credential": profile_credential(policy, profile, pair.provider),
            "max_steps": profile.get("max_steps"), "deadline_s": profile.get("deadline_s"), **scope,
            "selected_by": selected_by, "rule": rule, "policy_sha256": sha}


def _check_effort(effort: str) -> None:
    if not effort or set(effort) - EFFORT_CHARS:
        raise UsageError(f"--effort {effort!r} is not a valid effort name (letters, digits, '.', '_', '-')")


def resolve(policy: dict[str, Any] | None, sha: str | None, *, archetype: str, card_id: str | None,
            risk_class: int | None, request: dict[str, Any] | None = None,
            identity: ModelIdentityFn | None = None) -> dict[str, Any] | None:
    """The execution pin for a new invocation, or None when nothing selects one (unconfigured policy). ``identity``
    is the harness adapter's model identity (:data:`ModelIdentityFn`)."""
    request = {k: v for k, v in (request or {}).items() if v is not None}
    unknown = set(request) - {"profile", "model", "effort"}
    if unknown:
        raise UsageError(f"unknown execution selection {sorted(unknown)}")
    if "profile" in request and "model" in request:
        raise UsageError("--profile and --model are alternatives; pass one")
    if "effort" in request:
        _check_effort(request["effort"])
    if "model" in request:
        harness = str((policy or {}).get("harness") or DEFAULT_HARNESS)
        try:
            pair = (identity or _shared_identity)(harness, None, str(request["model"]), "--model")
        except ValidationFailed as exc:
            raise UsageError(f"--model is PROVIDER/MODEL, exactly as the harness lists it ({exc.message})",
                             **exc.details) from None
        return {"profile": None, "harness": harness, "provider": pair.provider,
                "credential": API_KEY,
                "model": pair.model, "effort": request.get("effort"), "max_steps": None, "deadline_s": None,
                "selected_by": "lead", "rule": "lead:model", "policy_sha256": sha}
    if "profile" in request:
        name = request["profile"]
        if policy is None or name not in policy["profiles"]:
            raise UsageError(f"no execution profile {name!r} in {REL_PATH}",
                             profiles=sorted((policy or {}).get("profiles") or {}))
        pin = _pin(policy, name, selected_by="lead", rule="lead:profile", sha=sha, identity=identity)
    else:
        if policy is None or not policy["configured"]:
            if "effort" in request:
                raise UsageError("--effort adjusts a selected model, but the execution policy is unconfigured; "
                                 "also pass --profile or --model")
            return None
        name, rule = route(policy, archetype=archetype, card_id=card_id, risk_class=risk_class)
        pin = _pin(policy, name, selected_by="policy", rule=rule, sha=sha, identity=identity)
    if "effort" in request and request["effort"] != pin["effort"]:
        pin.update(effort=request["effort"], selected_by="lead", rule=f"{pin['rule']}+lead:effort")
    return pin
