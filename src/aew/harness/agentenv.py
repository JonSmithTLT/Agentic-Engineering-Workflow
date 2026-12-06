"""The environment of every model-controlled process (ADR-0009).

Built from an **allowlist**: operating-system basics, ``PATH`` (with the running ``aew`` first), the run's
bridge coordinates and private scratch directory, and what a contained run's sandbox needs set (its private git
index and object store, a private ``TMPDIR`` and caches; M4-B). It never contains an AEW credential, a provider
secret, the harness server's password, the Lead's environment, or anything else the Lead's shell happened to hold.
"""

from __future__ import annotations

import contextlib
import os
import sys
from collections.abc import Iterator, Mapping

from aew.harness import bridge

WINDOWS_KEEP = frozenset({
    "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP", "USERPROFILE", "HOMEDRIVE", "HOMEPATH",
    "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432",
    "COMMONPROGRAMFILES", "COMMONPROGRAMFILES(X86)", "COMMONPROGRAMW6432", "SYSTEMDRIVE", "PUBLIC",
    "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "PROCESSOR_IDENTIFIER", "OS", "USERNAME", "USERDOMAIN",
    "COMPUTERNAME",
})
POSIX_KEEP = frozenset({"HOME", "USER", "LOGNAME", "LANG", "LANGUAGE", "TERM", "SHELL", "TMPDIR", "TZ"})
SCRATCH = "AEW_SCRATCH"
AGENT_VARS = ("AEW_INVOCATION", "AEW_RUN", "AEW_WORK_UNIT", bridge.ENV_ENDPOINT, bridge.ENV_KEY, SCRATCH)
PROXY_VARS = frozenset({"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"})
# Bun (OpenCode 2.0.18) and Python's urllib match an IPv6 host in its bracketed URL form, so both spellings
# (PR #159 review, finding 1).
LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1", "[::1]")


# Set while this process hosts a Lead session's broker (`aew opencode`, `aew lead session`), whose steering loop and
# relayed Lead commands launch runs in this same process: a launch then reads the environment the session started with,
# which setting a variable in another terminal never changes (review of PR #214, F2).
_SESSION_HOST: list[str] = []


@contextlib.contextmanager
def session_host(label: str) -> Iterator[None]:
    """Mark this process, for the block, as the long-lived host whose environment every launch it makes reads."""
    _SESSION_HOST.append(label)
    try:
        yield
    finally:
        _SESSION_HOST.pop()


def lookup(env: Mapping[str, str], name: str) -> str | None:
    """``name``'s value in ``env`` with the platform's semantics for a variable name: case-insensitive on Windows (what
    ``os.environ`` and a child process do, while a copied ``dict(os.environ)`` holds upper-cased keys), exact elsewhere.
    Every provider-variable check and copy uses this one lookup, so the up-front launch check, ``aew doctor`` and the
    harness server's environment agree on a name's case (review of PR #214, F4)."""
    if sys.platform != "win32":
        return env.get(name)
    if name in env:
        return env[name]
    folded = name.upper()
    return next((v for k, v in env.items() if k.upper() == folded), None)


def env_fix(name: str, *, secret: bool = True) -> str:
    """How to give a launch the variable ``name``, naming whose environment matters. A launch reads the environment of
    the process that makes it: the terminal's `aew` command, or a running Lead session (with its steering loop), which
    keeps the environment it was started with.

    A secret (a provider key) is set for the shell session only, with the per-session forms that echo nothing and
    leave nothing in history (``lead_credential.forms``, their one owner; CS-4 addendum 12, review of #316, M2): never
    a value on a command line. ``secret=False`` is for a variable that holds no secret (``BIN_ENV``, a path)."""
    from aew import lead_credential

    if secret:
        where, how = (", for that shell session only, with a form that echoes nothing and leaves nothing in history "
                      "(below)", f"\n{lead_credential.secure_forms(name)}")
    else:
        where, how = f" (export {name}=...; in PowerShell, $env:{name} = '...')", ""
    if _SESSION_HOST:
        return (f"{_SESSION_HOST[-1]} started without {name}, and a running session keeps the environment it started "
                f"with, so setting {name} elsewhere does not reach it: set {name} in a terminal{where}, then "
                f"restart `aew opencode` (or `aew lead session`) from that terminal{how}")
    return (f"set {name} in the terminal you start AEW from{where}, then run the command again there. A Lead "
            f"session (`aew opencode`, `aew lead session`) that is already running keeps the environment it started "
            f"with, and launches made by the Lead or its steering loop read that one: restart it from the terminal "
            f"where {name} is set{how}")


def provider_env_problems(names: list[str], env: Mapping[str, str]) -> list[tuple[str, str]]:
    """``(name, why)`` for each provider variable (``provider_env``, ``--provider-env``) that a harness could not be
    given from ``env``: an AEW variable, a harness's own variable (``OPENCODE_*``, a provider key apart), one that is
    unset or empty, or one that holds an AEW credential. The caller passes required names only. A built-in worker
    does not require another built-in provider's key (M4 user acceptance test). The launch refuses up front instead
    (``require_launchable``), the harness server's environment refuses again (``server_env``), and ``aew doctor``
    reports the same text. No value is ever echoed."""
    out: list[tuple[str, str]] = []
    for name in names:
        code = provider_env_problem(name, env)
        if code == AEW_VARIABLE:
            out.append((name, f"{name} is an AEW variable, and AEW variables never reach a harness: remove it from "
                              "provider_env"))
        elif code == HARNESS_VARIABLE:
            out.append((name, f"{name} is OpenCode's own configuration, which AEW controls for every OpenCode it "
                              "starts, so it is never a provider variable: remove it from provider_env (a provider's "
                              "key is passed by its own variable, such as OPENCODE_API_KEY)"))
        elif code == UNSET:
            out.append((name, f"{name} is not set in this environment: {env_fix(name)}"))
        elif code == HOLDS_AEW_CREDENTIAL:
            out.append((name, f"{name} holds an AEW credential, which never reaches a harness: put the provider's "
                              f"key in {name} instead"))
    return out


# Why a provider variable could not be given to a harness, as a code (register F46.1, proposal §3.3 m5: the
# configuration projection reports the code, never the prose with its terminal-specific fix). `provider_env_problems`
# words the same codes.
AEW_VARIABLE, UNSET, HOLDS_AEW_CREDENTIAL = "aew_variable", "unset", "holds_aew_credential"
HARNESS_VARIABLE = "harness_variable"
PROVIDER_ENV_PROBLEMS = (UNSET, AEW_VARIABLE, HARNESS_VARIABLE, HOLDS_AEW_CREDENTIAL)


def harness_prefixes() -> tuple[str, ...]:
    """Every built-in adapter's own variable prefixes (``HarnessAdapter.ENV_PREFIXES``). A harness's own variables
    configure the harness, which AEW configures itself (its projection, its state, its project-config switches): none
    is ever a provider variable, apart from a built-in provider's key (``netns.PROVIDER_KEY_ENV``, its owner). Raises
    ``HarnessIncompatible`` only when a built-in adapter cannot be loaded, a broken install
    (``registry.builtin_adapters``)."""
    from aew.harness import registry  # registry -> base -> containment -> this module

    return tuple(dict.fromkeys(p for _, adapter in registry.builtin_adapters() for p in adapter.ENV_PREFIXES))


def provider_env_problem(name: str, env: Mapping[str, str]) -> str | None:
    """The code of what keeps the provider variable ``name`` from a harness launched from ``env``, or None when it can
    be given. Never reads more than the variable's presence and whether it holds an AEW credential."""
    from aew.harness.containment.netns import PROVIDER_KEY_ENV
    from aew.harness.contract import CREDENTIAL_RE

    value = lookup(env, name)
    folded = name.upper()
    if folded.startswith("AEW_"):
        return AEW_VARIABLE
    if folded.startswith(harness_prefixes()) and folded not in {key.upper() for key in PROVIDER_KEY_ENV.values()}:
        return HARNESS_VARIABLE
    if not value:
        return UNSET
    if CREDENTIAL_RE.search(value):
        return HOLDS_AEW_CREDENTIAL
    return None


def bypass_proxy_for_loopback(env: dict[str, str]) -> None:
    """A proxy variable the operator passes to a harness (``provider_env``, ``--provider-env``) is for its provider
    traffic; its loopback traffic (the run's own server, a loopback-hosted provider, the Lead TUI's link to its server)
    must never go through the proxy. So when one is set, the loopback hosts join ``NO_PROXY``, keeping any entries the
    operator passed. Without a proxy variable the environment is unchanged, and so is an operator's ``NO_PROXY=*``:
    it already bypasses everything, and urllib honours ``*`` only as the whole value (PR #159 review, finding 2)."""
    if not any(k.upper() in PROXY_VARS and v for k, v in env.items()):
        return
    names = [k for k in env if k.upper() == "NO_PROXY"]
    current = [h.strip() for name in names for h in env[name].split(",") if h.strip()]
    if "*" in current:
        return
    value = ",".join(dict.fromkeys([*current, *LOOPBACK_HOSTS]))
    for name in names:
        del env[name]
    # Windows names are case-insensitive, so one entry; POSIX tools read either spelling (curl only the lower one).
    for name in ("NO_PROXY",) if sys.platform == "win32" else ("NO_PROXY", "no_proxy"):
        env[name] = value


def build(base: Mapping[str, str], *, endpoint: str, key_hex: str, invocation: str, run: str,
          work_unit: str, scratch: str = "", contained: Mapping[str, str] | None = None) -> dict[str, str]:
    keep = WINDOWS_KEEP if sys.platform == "win32" else POSIX_KEEP
    env = {k: v for k, v in base.items()
           if k.upper() in keep or (sys.platform != "win32" and k.startswith("LC_"))}
    aew_bin = os.path.dirname(sys.executable)
    path = [p for p in (base.get("PATH") or base.get("Path") or "").split(os.pathsep) if p]
    env["PATH"] = os.pathsep.join([aew_bin, *[p for p in path if os.path.normcase(p) != os.path.normcase(aew_bin)]])
    env["PYTHONUTF8"] = "1"
    env.update({"AEW_INVOCATION": invocation, "AEW_RUN": run, "AEW_WORK_UNIT": work_unit,
                bridge.ENV_ENDPOINT: endpoint, bridge.ENV_KEY: key_hex})
    if scratch:
        env[SCRATCH] = scratch
    env.update(contained or {})
    return env
