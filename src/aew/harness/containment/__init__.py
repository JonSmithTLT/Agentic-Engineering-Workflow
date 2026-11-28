"""OS filesystem containment and process ownership for harness runs (F2, E13; ADR-0009 amendment, M4-B), and their
network (F28; STG-05 CS-3b).

On Linux every model-controlled process of a run, and every project check it runs, starts inside a bubblewrap
sandbox built from the run's role (:mod:`.layout`). The run's :class:`~aew.harness.procs.ProcessTree` applies it to
every spawn, so an adapter cannot start an uncontained process. Before the harness starts, the supervisor runs the
launch self-test (:mod:`.probe`) on that exact layout.

Policy (``containment`` in the execution policy): ``mode: required`` (the default on Linux) refuses a launch whose
sandbox cannot be established or fails its self-test; ``mode: allow_weaker`` launches it with the weaker label.
``network.mode`` (:mod:`.netns`) is the run's network: ``proxy_only`` by default, a namespace of its own whose only
routes out are its provider relay and its egress allowlist; ``isolated``; or ``shared``, the host's network, an explicit
weaker choice, labelled so.

On a platform with no containment, Windows included, an explicit ``mode: required`` refuses every launch
(``CONTAINMENT_UNAVAILABLE``, reason :data:`UNSUPPORTED_PLATFORM`), never runs weaker; an unset mode runs labelled
weaker, its ``weaker_because`` naming the platform (the designer's decision of 2026-10-25, register E100).

Every run records what it actually had (:func:`label`). ``os_readonly_roots`` is filesystem integrity: the host
root is readable apart from masked secrets. It never means "the sandbox hides the host". The label's ``network`` says
what the run's network was (F28 §3.1). Windows has no OS filesystem containment (``workdir_separation_only``); its
process ownership is a job object, and its network is ``not_provided``.
"""

from __future__ import annotations

import shutil
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from aew.errors import AEWError, ContainmentUnavailable
from aew.harness.containment.layout import (
    ISOLATED,
    PROXY_ONLY,
    SHARED,
    Layout,
    bwrap_argv,
    for_check,
    for_run,
    retire_private_git,
    tree_masks_line,
)
from aew.harness.containment.netns import NETWORK_MODES, NOT_PROVIDED
from aew.harness.containment.relay import PROVIDER_RELAY_STATES, RELAY_CONFIGURED, RELAY_NONE

__all__ = ["Layout", "bwrap_argv", "for_check", "for_run", "tree_masks_line", "retire_private_git", "establish",
           "label", "normalize", "network_facts", "weaker",
           "mode", "network", "supported", "REQUIRED", "ALLOW_WEAKER", "ALLOW_WEAKER_REMEDY", "NO_CONTAINMENT_REMEDY",
           "UNSUPPORTED_PLATFORM",
           "CONTAINED", "WORKDIR_ONLY", "PROXY_ONLY",
           "ISOLATED", "SHARED", "NOT_PROVIDED"]

REQUIRED, ALLOW_WEAKER = "required", "allow_weaker"
# The operator's choice to run labelled weaker, as every remedy that offers it words it (the probe's included); and
# what works where the policy requires containment and the platform has none, for :func:`establish`'s refusal and
# every other refusal on that condition, validation's and the custodian's (STG-05).
ALLOW_WEAKER_REMEDY = "set containment.mode: allow_weaker to run labelled workdir_separation_only"
NO_CONTAINMENT_REMEDY = f"run on Linux, or {ALLOW_WEAKER_REMEDY}"
# The reason code of a launch refused because the policy requires containment and the platform has none (E100)
UNSUPPORTED_PLATFORM = "unsupported_platform"
CONTAINED = "os_readonly_roots"          # OS-enforced: only the layout's writable roots can be written
WORKDIR_ONLY = "workdir_separation_only"  # separate directories, nothing enforced


def supported() -> bool:
    """Whether this platform can contain runs at all (Linux, through bubblewrap)."""
    return sys.platform.startswith("linux")


def network() -> str:
    """The network mode of a run that is not contained (network containment design v0.2, section 3.1): the host's
    own on Linux (``shared``); elsewhere AEW cannot say. A contained run's is its layout's (:func:`label`)."""
    return NOT_PROVIDED if sys.platform == "win32" else SHARED


def mode(policy: dict[str, Any] | None) -> str:
    """The policy's containment mode. On Linux, ``required`` unless the operator chose ``allow_weaker``. On every
    other platform, Windows included, an explicit ``required`` is honoured, and every launch under it is refused
    (:func:`establish`, :func:`unsupported_message`); an unset mode runs labelled weaker, its ``weaker_because``
    naming the platform (:func:`uncontained_reason`). The designer's decision of 2026-10-25 (register E100), which
    ended Windows' exception: an explicit ``required`` there used to run weaker (ADR-0009, amendment of 2026-11-25)."""
    explicit = ((policy or {}).get("containment") or {}).get("mode")
    if supported():
        return str(explicit or REQUIRED)
    return REQUIRED if explicit == REQUIRED else ALLOW_WEAKER


def label(*, contained: bool, mechanism: str | None = None, self_test: dict[str, Any] | None = None,
          layout: Layout | None = None, reason: str | None = None,
          net: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """What a run actually had, as recorded on its run record and shown by ``harness status``. ``net`` is what the
    run's network holds beyond its mode (``netns.RunNetwork.describe``)."""
    if contained:
        ownership = "pid_namespace"
    else:
        ownership = "job_object" if sys.platform == "win32" else "process_group"
    net_label: dict[str, Any] = {"mode": layout.network if contained and layout is not None else network(),
                                 "provider_relay": RELAY_NONE}  # a run whose network started a relay says so in ``net``
    net_label.update(net or {})
    out: dict[str, Any] = {"filesystem": CONTAINED if contained else WORKDIR_ONLY,
                           "process_ownership": ownership, "network": net_label, "mechanism": mechanism}
    if self_test is not None:
        out["self_test"] = self_test
    if layout is not None:
        out["layout"] = layout.describe()
    if reason:
        out["weaker_because"] = reason
    if not contained:
        from aew.capability import status

        out["register_tools"] = status.NOT_BOUND
    return out


def uncontained_reason() -> str:
    """Why a launch that never builds a sandbox runs weaker, for its label's ``weaker_because``: the platform has none,
    or, on Linux, the policy allows it (the general Lead command, G3 addendum 7)."""
    if supported():
        return f"the execution policy allows weaker runs (containment.mode: {ALLOW_WEAKER})"
    return _no_platform()


def _no_platform() -> str:
    return f"this platform ({sys.platform}) has no filesystem containment (Linux with bubblewrap only)"


def unsupported_message() -> str:
    """The refusal of a launch under an explicit ``required`` on a platform with no containment: what was refused,
    why, and what works instead."""
    return (f"the launch is refused: the execution policy requires containment (containment.mode: required), and "
            f"{_no_platform()}; {NO_CONTAINMENT_REMEDY}")


def weaker(value: Any) -> bool:
    """Whether a label is weaker than full containment (G3 addendum 7, ruling 2's "What is weaker"): anything but
    ``os_readonly_roots`` with a ``proxy_only`` or ``isolated`` network and a passing self-test. An absent or malformed
    label is weaker: it is never read as contained (DV-7). A weaker context enters the register of weaker contexts
    (:mod:`aew.harness.weaker_register`)."""
    if not isinstance(value, Mapping):
        return True
    net = value.get("network")
    net_mode = net.get("mode") if isinstance(net, Mapping) else net
    test = value.get("self_test")
    return not (value.get("filesystem") == CONTAINED and net_mode in (PROXY_ONLY, ISOLATED)
                and isinstance(test, Mapping) and test.get("ok") is True)


def normalize(value: Any) -> dict[str, Any]:
    """A run record's ``containment``, whatever its age: records before M4-B hold the string
    ``workdir_separation_only`` (or nothing), which meant exactly that; records before CS-3b hold the network's mode as
    a string."""
    if isinstance(value, dict) and value.get("filesystem"):
        if isinstance(value.get("network"), str):
            return {**value, "network": {"mode": value["network"], "provider_relay": RELAY_NONE}}
        return value
    return {"filesystem": WORKDIR_ONLY, "process_ownership": "job_object" if sys.platform == "win32"
            else "process_group", "network": {"mode": network(), "provider_relay": RELAY_NONE}, "mechanism": None}


def network_facts(value: Any) -> dict[str, str | None]:
    """The recorded network facts of a run's ``containment`` label of any age: its ``mode``, its ``provider_relay``,
    and the ``relay_family`` check of a configured relay (register E143). Read through :func:`normalize`, the reading
    ``harness status`` uses, so the site's E148 route and ``harness status`` agree on every label a producer writes,
    of any age: a label before CS-3b has no relay, and a missing label (before M4-B) is the uncontained run's, with
    this platform's :func:`network`. The one difference: ``harness status`` shows the label as stored, so a value
    outside its closed vocabulary (no producer writes one) shows raw there and is None here, never passed on (#649's
    review, F2; #656's review, m1)."""
    from aew.harness.base import RELAY_FAMILY_SHOWN  # base imports this package

    net = normalize(value).get("network")
    net = net if isinstance(net, Mapping) else {}
    mode, relay, family = net.get("mode"), net.get("provider_relay"), net.get("relay_family")
    known = (*NETWORK_MODES, NOT_PROVIDED)
    return {"mode": mode if isinstance(mode, str) and mode in known else None,
            "provider_relay": relay if isinstance(relay, str) and relay in PROVIDER_RELAY_STATES else None,
            "relay_family": family if relay == RELAY_CONFIGURED and isinstance(family, str)
            and family in RELAY_FAMILY_SHOWN else None}


def establish(*, role: str, scope: str, workspace: str, run_dir: Path, scratch: str, bridge_dir: str | None,
              policy: dict[str, Any] | None, project: str | None = None, env: Mapping[str, str] | None = None,
              bridge: str | None = None, egress_policy: Any = None, state_dir: str | None = None,
              relayed_terminal: Mapping[str, Any] | None = None,
              skills_dir: str | None = None, pack: str | None = None, work_unit: str | None = None,
              aew_root: str | None = None) -> tuple[Layout | None, dict[str, Any]]:
    """The run's layout, self-tested, and its label. ``(None, weaker label)`` when containment is unavailable and
    the policy allows that; raises ``ContainmentUnavailable`` when the policy requires it. ``env`` is the launching
    environment, for the credential paths and sockets it names (default: this process's). The layout's network is the
    policy's (:func:`.netns.mode`), with a fresh network directory when it is a namespace of its own (removed again
    when the launch is refused, and otherwise the caller's to remove); ``bridge`` (the run's bridge socket) and
    ``egress_policy`` (its egress allowlist, or None) are what the self-test's row 1 checks. The Lead's session
    (STG-05 CS-4) passes its own OpenCode ``state_dir`` (``layout.for_run``) and its ``relayed_terminal``
    (``probe.self_test``: row 4's Lead form). A run's ``skills_dir`` is its copy of its skills, and ``pack`` its own
    pinned pack, each bound read-only, and its ``work_unit`` the unit, in ``aew_root``, whose evidence and threads an
    independent role's run does not see (``layout.for_run``; row 7)."""
    from aew.capability import ops as capability
    from aew.harness.containment import netns, probe

    wanted = mode(policy)
    if not supported():
        if wanted == REQUIRED:
            raise ContainmentUnavailable(unsupported_message(), reason=UNSUPPORTED_PLATFORM, platform=sys.platform)
        return None, label(contained=False, reason=uncontained_reason())
    settings = (policy or {}).get("containment") or {}
    net_mode = netns.mode(policy)
    net_dir = netns.private_dir() if net_mode in (PROXY_ONLY, ISOLATED) else None
    try:
        if project is None:  # the store check (STG-05 CB-07) and the control lock's mask (CBF-1) need it
            raise ContainmentUnavailable("a contained run needs its project root, to keep its writable binds off "
                                         "AEW's store and the control lock out of its sandbox; none was given")
        # Next to the workspace: visible to the sandbox (read-only) and outside every writable root. (The run's own
        # directory is hidden behind the runs mask, where a write would fail for the wrong reason.) Made before the
        # layout, so a workspace's parent that a secret is left out of puts it back (quick check 4 of #283, m12).
        sentinel = probe.new_sentinel(Path(workspace).parent)
        try:
            layout = for_run(role=role, scope=scope, workspace=workspace, run_dir=run_dir, scratch=scratch,
                             bridge_dir=bridge_dir, policy=settings, project=project, runs=run_dir.parent, env=env,
                             network=net_mode, net_dir=net_dir, state_dir=state_dir, skills_dir=skills_dir,
                             pack=pack, work_unit=work_unit, aew_root=aew_root)
            # The bridge's directory holds the run's own socket, and the network directory the run's own relay and
            # egress proxy, which the inventory lists as its own.
            test = probe.self_test(layout, sentinel_dir=Path(workspace).parent, sibling_dir=Path(workspace).parent,
                                   own=tuple(d for d in (bridge_dir, layout.net_dir) if d), env=env,
                                   egress_policy=egress_policy if net_mode == PROXY_ONLY else None, bridge=bridge,
                                   relayed_terminal=relayed_terminal, spec_dir=run_dir / "harness", sentinel=sentinel)
        finally:
            sentinel.unlink(missing_ok=True)
        capability.record_contained(test.get("tools"))  # the status follows the check inside (CAPR-03, CAPR-13)
        if not test["ok"]:
            raise ContainmentUnavailable(f"containment self-test failed: {test['reason']}", self_test=recorded(test))
        # Only for a run that goes on, as its line says: a refused launch neither prints it nor marks it seen (quick
        # check of #330, m-a)
        flags = capability.flag_missing(test.get("tools"))  # never quietly without a pinned tool (the operator)
    except ContainmentUnavailable as exc:
        retire_private_git(run_dir)
        if net_dir:
            shutil.rmtree(net_dir, ignore_errors=True)
        if wanted == REQUIRED:
            raise
        return None, label(contained=False, reason=exc.message, self_test=exc.details.get("self_test"))
    except BaseException:
        if net_dir:
            shutil.rmtree(net_dir, ignore_errors=True)
        raise
    out = label(contained=True, mechanism=probe.mechanism(layout), self_test=recorded(test), layout=layout)
    # What this run got without AEW's pinned copy, on its record and in `harness status`: logged on every run, never
    # removed, as a missing skill is (the operator, 2026-11-05)
    out["missing_tools"] = capability.run_record(flags)
    return layout, out


def recorded(test: dict[str, Any]) -> dict[str, Any]:
    """What a run's label keeps of its launch self-test, pass or fail: the verdict, the probe's pid, each of CB-12's
    rows with its facts (a self-test that could not run has no rows), and what each of the register's tools served."""
    return {k: test[k] for k in ("ok", "reason", "probe_pid", "rows", "tools") if k in test}


def doctor(policy: dict[str, Any] | None, note_unsupported: str) -> tuple[str, str]:
    """``(status, detail)`` for ``aew doctor``'s ``containment`` line (:func:`doctor_checks`)."""
    status, detail, _ = _doctor(policy, note_unsupported)
    return status, detail


def doctor_checks(policy: dict[str, Any] | None, note_unsupported: str,
                  project: str | Path | None = None) -> list[tuple[str, str, str]]:
    """``aew doctor``'s containment line, ``(check, status, detail)``, and, in a project on Linux, its ``trusted-code``
    line (:func:`trusted_code_doctor`). The containment line's sandbox's self-test also runs the register's health
    checks, in the shape a run gets, and records them, so the capability lines ``aew capability list`` and doctor show
    come from inside (CAPR-03, CAPR-13; ``aew.doctor.run`` reads them after this)."""
    from aew.capability import ops as capability

    status, detail, test = _doctor(policy, note_unsupported)
    capability.record_contained(test.get("tools"))
    out = [("containment", status, detail)]
    if project is not None and supported():
        out.append(("trusted-code", *trusted_code_doctor(policy, project)))
    return out


def trusted_code_doctor(policy: dict[str, Any] | None, project: str | Path) -> tuple[str, str]:
    """``(status, detail)``: whether AEW's own code lies outside what the project's Lead writes and every writable root
    the policy adds (``layout.lead_trusted_code_exposed``, from the binds ``layout.for_run`` uses). Where it does not,
    every launch whose layout reaches it is refused under ``required`` and runs labelled weaker under
    ``allow_weaker``."""
    from aew.harness.containment import layout as L

    found = L.lead_trusted_code_exposed(project, (policy or {}).get("containment"))
    if not found:
        return "PASS", ("AEW's own code lies outside the project and every writable root the policy adds, so no "
                        "contained run can change what its supervisors and relays import")
    first = found[0]
    where = f"{first['what']} ({first['path']}) lies in {first['bind']}, which a contained run writes"
    remedy = L.trusted_code_remedy(first["what"])
    if mode(policy) == REQUIRED:
        return "FAIL", f"{where}: launches whose sandbox writes it are refused (containment.mode: required); {remedy}"
    return "WARN", f"{where}: launches whose sandbox writes it run labelled weaker; {remedy}"


def tool_checks(tools: tuple[Any, ...]) -> dict[str, Any] | None:
    """Every one of ``tools``' health checks, in a throwaway sandbox of the shape a run gets, with no network: what
    ``aew capability check`` records (CAPR-13). None where no sandbox can be made here, so nothing was read inside."""
    import tempfile

    from aew.harness.containment import probe

    if not supported():
        return None
    with tempfile.TemporaryDirectory(prefix="aew-capability-check-") as tmp:
        root = Path(tmp)
        (root / "ws").mkdir()
        try:
            from aew.workspace import git

            git.git("init", "-q", cwd=root / "ws")
            layout = for_run(role="reviewer", scope="ticket", workspace=str(root / "ws"), run_dir=root / "run",
                             scratch=str(root / "run" / "scratch"), bridge_dir=None, policy={}, project=root,
                             network=ISOLATED, tools=tools)
            test = probe.self_test(layout, sentinel_dir=root, sibling_dir=root)
        except AEWError:  # ContainmentUnavailable, or the throwaway repository could not be made
            return None
    return test.get("tools")


def _doctor(policy: dict[str, Any] | None, note_unsupported: str) -> tuple[str, str, dict[str, Any]]:
    """The ``containment`` line and the self-test behind it (``{}`` where none ran): a live sandbox, built and
    self-tested in a throwaway directory, with the policy's network."""
    import tempfile

    from aew.harness.containment import netns, probe, sockets

    wanted = mode(policy)
    if not supported():
        if wanted == REQUIRED:
            return "FAIL", (f"containment.mode: required, and this platform ({sys.platform}) has no filesystem "
                            "containment: harness launches are refused"), {}
        return "WARN", note_unsupported, {}
    net_mode = netns.mode(policy)
    with tempfile.TemporaryDirectory(prefix="aew-doctor-") as tmp:
        root = Path(tmp)
        (root / "ws").mkdir()
        net_dir = netns.private_dir() if net_mode in (PROXY_ONLY, ISOLATED) else None
        try:
            # A real (empty) repository: the probe then checks the shape a run gets, git metadata protection included.
            from aew.workspace import git

            git.git("init", "-q", cwd=root / "ws")
            layout = for_run(role="reviewer", scope="ticket", workspace=str(root / "ws"), run_dir=root / "run",
                             scratch=str(root / "run" / "scratch"), bridge_dir=None,
                             policy=(policy or {}).get("containment") or {}, project=root, network=net_mode,
                             net_dir=net_dir)
            test = probe.self_test(layout, sentinel_dir=root, sibling_dir=root, own=(net_dir,) if net_dir else (),
                                   egress_policy=netns.egress_policy(policy) if net_mode == PROXY_ONLY else None)
            problem = None if test["ok"] else test["reason"]
        except AEWError as exc:  # ContainmentUnavailable, or the throwaway repository could not be made
            layout, problem, test = None, exc.message, {}
        finally:
            if net_dir:
                shutil.rmtree(net_dir, ignore_errors=True)
    if problem is None and layout is not None:
        if layout.private_network:
            return "PASS", (f"{CONTAINED} through {probe.mechanism(layout)}: runs can write only their own roots "
                            f"(filesystem integrity; the host stays readable), and their network is {net_mode}: a "
                            "namespace of their own, without the host's loopback ports or abstract sockets"
                            + ("; their only routes out are the provider relay and the egress allowlist"
                               if net_mode == PROXY_ONLY else "; with no route out")), test
        detail = (f"{CONTAINED} through {probe.mechanism(layout)}: runs can write only their own roots "
                  "(filesystem integrity; the host stays readable), and their network is the host's "
                  "(containment.network.mode: shared)")
        # The designer's D-CS2-5: on the host's network, an abstract socket of a failing class is a fact, shown here
        # as a WARN
        shared = sorted({s["class"] for s in test["rows"]["2"]["abstract"]["sockets"] if s["class"] in sockets.FAILING})
        if shared:
            return "WARN", detail + "; " + "; ".join(f"abstract {c} socket on the shared network; the default "
                                                     "network mode (proxy_only) closes it" for c in shared), test
        return "PASS", detail, test
    if wanted == REQUIRED:
        return "FAIL", f"containment unavailable, so harness launches are refused: {problem}", test
    return "WARN", f"containment unavailable; policy allows weaker runs ({WORKDIR_ONLY}): {problem}", test
