"""The narrow harness adapter contract (ADR-0009).

One adapter instance serves one run, inside that run's supervisor. It starts the harness processes
through the supervisor's :class:`~aew.harness.procs.ProcessTree`, gives the harness the launch
contract's prompt, and reports what happened. It never holds an AEW credential, never commits AEW
state, and nothing it reports is evidence: the agent acts on AEW only through the custody bridge.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Protocol

from aew.errors import HarnessIncompatible, UsageError
from aew.harness import models
from aew.harness.containment.netns import PROVIDER_KEY_MISSING
from aew.harness.contract import LaunchContract
from aew.harness.harness_capabilities import Support
from aew.harness.procs import ProcessTree

# What an adapter's launch reports beside its status, closed, so a supervisor and a launcher pass on nothing else
# (register E143). The relay-route check of the pinned model's family: its three results, and the two a launch that
# started can carry on its label and its acknowledgement (a mismatch refuses the launch).
RELAY_FAMILY_MATCHES, RELAY_FAMILY_UNVERIFIED, RELAY_FAMILY_MISMATCH = "matches", "unverified", "mismatch"
RELAY_FAMILY_SHOWN = frozenset({RELAY_FAMILY_MATCHES, RELAY_FAMILY_UNVERIFIED})
# The reasons an adapter's launch refusal (``HarnessIncompatible``) names in its details that a failure acknowledgement
# carries as its ``refusal``: lowercase, and apart from the launch-failure codes, which say where a launch failed
# rather than why the adapter refused it.
RELAY_FAMILY_REFUSED = "relay_family_mismatch"
KEY_IN_SANDBOX = "provider_secret_in_sandbox"
PROVIDER_ENV_UNUSABLE = "provider_env"
# The supervisor's own refusal of a worker launch whose provider would get no key is one too (E189): its record
# carries it as its `refusal`, as an adapter's does.
LAUNCH_REFUSALS = frozenset({RELAY_FAMILY_REFUSED, KEY_IN_SANDBOX, PROVIDER_ENV_UNUSABLE, PROVIDER_KEY_MISSING})


def relay_family_of(launch: Mapping[str, Any] | None) -> str | None:
    """The relay-route check a started launch reports (its adapter's ``health.relay_family.check``), if it is one a
    started launch can carry; else None."""
    found = ((((launch or {}).get("health") or {}).get("relay_family")) or {}) if isinstance(launch, Mapping) else {}
    check = found.get("check") if isinstance(found, Mapping) else None
    return check if isinstance(check, str) and check in RELAY_FAMILY_SHOWN else None


def refusal_of(details: Mapping[str, Any] | None) -> str | None:
    """The launch refusal reason in an error's or an acknowledgement's details (an adapter's, or the supervisor's
    missing-key refusal), if it is one of ``LAUNCH_REFUSALS``; else None."""
    reason = (details or {}).get("reason") if isinstance(details, Mapping) else None
    return reason if isinstance(reason, str) and reason in LAUNCH_REFUSALS else None


class HarnessAdapter(ABC):
    """``launch`` / ``inspect`` / ``send`` / ``interrupt`` / ``terminate`` / ``collect`` for one run."""

    name = ""
    coordination_live = False
    # How the harness's reported token counters overlap, per qualified harness version and provider:
    # ``{version: {provider: semantics}}``, values from ``aew.harness.usage.TOKEN_SEMANTICS``, each pinned by a harness
    # conformance test (F25, cost and usage ledger v0.2 R4 rule 1); a gateway provider's entry is ``{route: semantics}``
    # (``aew.harness.usage.resolve_semantics``). A version, provider or route it does not name resolves to
    # ``unknown``, which is never priced.
    token_semantics: Mapping[str, Mapping[str, str | Mapping[str, str]]] = {}
    # The longest a successful ``launch`` can take, for an adapter that does not compute it (``launch_bound_s``).
    LAUNCH_BOUND_S = 240.0
    # How long the supervisor keeps beating during send or interrupt. A longer call lets the heartbeat go stale.
    STEERING_BOUND_S = 0.0
    # F28 (STG-05 CS-3b): whether the harness calls a model provider itself, so that its run, in a network of its own,
    # gets the provider relay; and the host:port destinations it needs beyond its provider (OpenCode's model catalog),
    # which join the execution policy's egress allowlist (F28 §3.4).
    PROVIDER_RELAY = False
    EGRESS: tuple[str, ...] = ()
    # Register E368: whether the harness sends a run's rules (``contract.run_rules``) in a system text of its own,
    # which a compaction keeps. An adapter that does not gets them in the run's first message (``contract.preamble``),
    # so every run is told them, whatever its harness.
    SYSTEM_RULES = False
    # How this adapter's own logged events map onto the neutral step and delivery events generic readers use
    # (``aew.harness.run_events``): its event name -> (the neutral name, {its field: the neutral field}). An adapter
    # that logs the neutral names itself declares nothing. Only built-in adapters' maps are read (the engine does not
    # read the Lead's environment), so an adapter added through ``AEW_HARNESS_ADAPTERS`` logs the neutral names itself.
    NEUTRAL_EVENTS: Mapping[str, tuple[str, Mapping[str, str]]] = {}
    # The steering capabilities this adapter provides (``aew.harness.harness_capabilities``): each capability's
    # support, and for a gap the register row that holds it. Every registered adapter's column is listed by
    # ``harness_capabilities.declarations``; an adapter that declares nothing has every capability as a gap.
    harness_capabilities: Mapping[str, Support] = {}

    def __init__(self, tree: ProcessTree, run_dir: Path, emit: Callable[[dict[str, Any]], None]) -> None:
        self.tree = tree
        self.run_dir = run_dir
        self.emit = emit  # append a telemetry event to the run's local event log

    @property
    def reports_steps(self) -> bool:
        """Worker waits fail closed unless this run has qualified foreground call/step lifetime reporting."""
        return False

    @abstractmethod
    def launch(self, contract: LaunchContract, agent_env: dict[str, str]) -> dict[str, Any]:
        """Start the harness and deliver the contract's prompt. Returns health/version/session facts.

        Raises ``HarnessIncompatible`` when the harness lacks a required capability, model or variant
        (checked against the harness actually started for this run), or ``HarnessLaunchFailed``.
        ``agent_env`` is the complete environment for every model-controlled process: it carries no AEW
        credential, no provider secret and no harness server password.
        """

    @classmethod
    def model_identity(cls, provider: str | None, model: str, *, field: str = "model") -> models.ModelIdentity:
        """A profile's model as this harness names it: the raw id, AEW's provider/model pair and the harness reference
        (ADR-0010 amendment 2026-10-11). Every place that resolves a profile's model asks the adapter, so the rule has
        one owner. The default is the ``provider/model`` rule (:mod:`aew.harness.models`); an adapter whose harness
        names models differently overrides it."""
        return models.from_profile(provider, model, field=field)

    @classmethod
    def launch_bound_s(cls) -> float:
        """The longest a successful ``launch`` can take: its steps' own timeouts in series, from the settings this
        process runs with. The supervisor's start deadline is derived from it, so it never cuts off a start that is
        still within the adapter's own bounds (ADR-0009 amendment 2026-10-09)."""
        return cls.LAUNCH_BOUND_S

    @classmethod
    def offers_message_wait(cls, platform: str) -> bool:
        """Whether a worker on this harness and ``platform`` is offered ``aew message wait`` in its first message: only
        where the adapter's step and call lifetime reporting is qualified (``reports_steps``, checked again at use)."""
        return False

    # Prefixes of the harness's own configuration variables, which AEW sets itself: a provider variable never carries
    # one (``agentenv.harness_prefixes``, every built-in adapter's).
    ENV_PREFIXES: tuple[str, ...] = ()

    @classmethod
    def binary_path(cls) -> str | None:
        """The harness binary a run of this adapter starts, or None where none is found (the launch then refuses on its
        own). Every contained layout keeps it visible (``layout.for_run``)."""
        return None

    TITLE = ""  # the harness's name as an operator reads it ("OpenCode"); the default is its adapter name

    @classmethod
    def title(cls) -> str:
        return cls.TITLE or cls.name

    @classmethod
    def tested_versions(cls) -> tuple[str, ...]:
        """The harness versions this adapter's pin was qualified at. The default is none."""
        return ()

    @classmethod
    def host_check(cls) -> tuple[str, str]:
        """The doctor's row for this harness on this host, as ``(status, detail)``: where a launch from this
        environment finds its binary, without starting it. The default reads :meth:`binary_path`."""
        path = cls.binary_path()
        if path is None:
            return "WARN", f"{cls.title()} launches are refused here: its adapter declares or finds no binary"
        return "PASS", f"{cls.title()} at {path}"

    @classmethod
    def plan_login_qualified(cls) -> bool:
        """Whether a plan login has been qualified on every version this adapter's pin allows. The default is no."""
        return False

    @classmethod
    def tool_output_cut(cls) -> tuple[int, str] | None:
        """Where this harness cuts a tool call's output before its model reads it: ``(bytes, source)``, measured as
        UTF-8, with where that was read. None where it is not measured. Only built-in adapters are read
        (``registry.builtin_adapters``): a bound sized for the cut (``policy.checks.failure_output``) holds for the
        built-in harnesses that declare one, and an adapter registered through the environment is never consulted."""
        return None

    @classmethod
    def operator_state(cls, env: Mapping[str, str]) -> list[tuple[str, str, str]]:
        """Where the operator's own state for this harness is (its logins and configuration), as ``(path, what names
        it, what it is)`` read from ``env``: masked from every contained run, whatever that run's harness
        (``layout._env_masks``). The default is none."""
        return []

    @classmethod
    def describe_projection(cls, contract: LaunchContract, state_dir: str) -> dict[str, Any]:
        """The exact configuration a run of ``contract`` would receive, for ``aew harness config`` (read-only; it
        prints no secret). ``state_dir`` is the run's real harness state directory. An adapter that cannot print its
        projection refuses."""
        raise UsageError(f"harness {cls.name or cls.__name__} cannot print its projection: a launched run's own "
                         "record (`aew harness status`) shows what it was started with", reason="no_projection")

    @abstractmethod
    def inspect(self) -> dict[str, Any]:
        """``{"alive": bool, "exit_code": int | None, "session": str | None, ...}`` without side effects. Once the
        harness has ended, ``reason_code`` (from ``aew.harness.contract``, for example ``provider_auth_failed``) says
        why, when the adapter can tell; the supervisor records it on the run."""

    @abstractmethod
    def terminate(self) -> None:
        """Stop the harness and every process it started (idempotent)."""

    def send(self, text: str, delivery: str) -> None:
        """Deliver a Lead message to the running agent (coordination-compatible; M3 exposes it to the Lead).
        ``delivery`` is ``steer`` (at the agent's next step boundary, without interrupting it) or ``queue`` (after its
        current turn): ``aew.harness.delivery.WHEN_DELIVERY`` maps the Lead's ``--when`` onto it (register E55)."""
        raise HarnessIncompatible(f"harness {self.name} does not support delivering messages to a running agent")

    def coordination_post(self, prompt_id: str, text: str, metadata: dict[str, str], *, retry: bool,
                          delivery: str = "steer", wake: bool = False) -> str:
        """Offer coordination to this session, returning the outcome of the POST, never admission."""
        return "unsupported"

    def coordination_admission(self, prompt_id: str, text: str | None = None, *, timeout: float = 2.0) -> str:
        return "unsupported"

    def coordination_abandon(self, prompt_id: str) -> None:
        """Stop watching a prompt that did not receive a matching offer receipt."""
        return None

    def coordination_halt(self, timeout: float) -> bool:
        """Stop the current turn before reconciling any last known admissions."""
        return False

    def coordination_launch_prompt(self) -> str | None:
        """A launch prompt's admission can be observed after startup, where the adapter has that facility."""
        return None

    def interrupt(self) -> None:
        """Stop the agent's current turn, keeping the session."""
        raise HarnessIncompatible(f"harness {self.name} does not support interrupting a turn")

    def collect(self) -> dict[str, Any]:
        """Non-authoritative facts after the run: usage, sessions, context sizes, and ``effective``: every
        ``{"provider", "model", "effort"}`` the harness actually ran (``effort`` None when not reported).
        The supervisor compares ``effective`` with the pinned execution profile and flags any mismatch.

        ``usage_record``, when the adapter reports usage, is the run's normalized ``aew/run-usage/v1`` record built by
        ``aew.harness.usage.normalize`` from the adapter's raw snapshot, with the ``token_semantics`` the adapter
        declares (above) for the providers that ran; the supervisor adds the wall time and keeps it beside the raw
        ``usage`` (F25 R2). An adapter that cannot read usage omits it: the run's usage then counts as absent."""
        return {}


class ListsModels(Protocol):
    """An adapter class that reads its harness's model list for ``aew doctor`` (``aew.harness.model_list``), the
    ``read_model_list`` capability. Generic code checks for it with :func:`lists_models`, so an adapter without it is
    never asked."""

    @staticmethod
    def model_list_binary() -> str | None:
        """The harness binary a launch from here starts, for the model list's cache key."""
        ...

    @staticmethod
    def projected_config(contract: LaunchContract) -> dict[str, Any]:
        """The run's projected configuration, hashed into the model list's cache key."""
        ...

    def read_model_list(self, contract: LaunchContract, agent_env: dict[str, str], *, until: float) -> dict[str, Any]:
        """The harness's model list as a launch of ``contract`` would read it, by the monotonic deadline ``until``."""
        ...


class ReportsSteps(Protocol):
    """An adapter instance whose ``reports_steps`` is true: it binds a worker's message wait to the call or step
    that asked for it (``aew.harness.worker_messages``, the ``report_step_and_shell_calls`` capability). A binding is
    the adapter's own value, read back only by the adapter."""

    def wait_binding(self) -> Any:
        """The current binding, or None when no call or step is open."""
        ...

    def wait_binding_valid(self, binding: Any) -> bool:
        """Whether ``binding`` still holds."""
        ...

    def while_wait_bound(self, binding: Any, action: Callable[[], None]) -> bool:
        """Run ``action`` only while ``binding`` holds, under the adapter's lock; False when it no longer held."""
        ...

    def wait_binding_at_deadline(self) -> tuple[Any, str, str | None]:
        """At the wait's deadline: the binding, why it ended, and when it was lost (None when it was not)."""
        ...


def protocol_members(protocol: type) -> tuple[str, ...]:
    """The methods a protocol above names, read from the protocol itself."""
    return tuple(sorted(name for name, value in vars(protocol).items()
                        if not name.startswith("_") and callable(getattr(value, "__func__", value))))


def meets(adapter_cls: type[HarnessAdapter], protocol: type) -> bool:
    """Whether an adapter class has every method ``protocol`` names (a class-level check: ``isinstance`` on a runtime
    protocol needs an instance, and these are asked before any launch)."""
    return all(callable(getattr(adapter_cls, name, None)) for name in protocol_members(protocol))


def lists_models(adapter_cls: type[HarnessAdapter]) -> bool:
    """Whether an adapter class reads its harness's model list (:class:`ListsModels`)."""
    return meets(adapter_cls, ListsModels)
