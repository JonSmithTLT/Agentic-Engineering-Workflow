"""``aew doctor``: make absence and damage visible instead of silently degrading.

Each check reports PASS, WARN, FAIL or UNAVAILABLE with a concrete detail.
"""

from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from aew import SPEC_SET, __version__

MIN_PYTHON = (3, 11)
MIN_GIT: tuple[int, int] = (2, 31)
GIT_TIMEOUT_S = 10.0  # `git --version` answers at once; one that does not (a wrapper waiting on a prompt) is a FAIL


def _check(name: str, status: str, detail: str) -> dict[str, str]:
    return {"check": name, "status": status, "detail": detail}


# Windows stays outside the enforced vertical gate, and UNQUALIFIED, until its containment exists and passes its
# qualification; that state is never silently absent. The gate's verdicts and the docs
# begin the same way.
WINDOWS_UNQUALIFIED = "Windows: UNQUALIFIED (excluded from the enforced gate)"
WINDOWS_WHY = ("runs here have workdir separation only: no OS filesystem containment, no isolation between runs, and "
               "an uncontained Lead, so an agent's shell can read and write whatever your account can. Windows "
               "qualifies only once a Low-integrity containment backend for the Lead and the workers, with "
               "run-to-run isolation and a withheld set of secrets no run may read, passes its qualification "
               "self-tests. Until then, evaluate on scratch repositories here; real-repository work runs contained on "
               "Linux")


def platform_qualification(platform_name: str | None = None) -> dict[str, str] | None:
    """The Windows line: stated on Windows, absent elsewhere (Linux's containment is the ``containment`` check's)."""
    if (platform_name or sys.platform) != "win32":
        return None
    return _check("platform", "WARN", f"{WINDOWS_UNQUALIFIED}: {WINDOWS_WHY}")


def environment_checks() -> list[dict[str, str]]:
    """The host's checks, each run through one guard: a check that raises is reported as FAIL with what it raised,
    and the other checks still run."""
    checks: list[dict[str, str]] = []
    for name, check in (("platform", platform_qualification), ("python", _python), ("git", _git),
                        ("modules", _modules), ("yaml", _yaml), ("harness", _harness),
                        ("capability", _capabilities)):
        try:
            found = check()
        except Exception as exc:
            found = _check(name, "FAIL", f"the check itself failed ({type(exc).__name__}: {exc}); the other checks "
                           "still ran")
        checks += [] if found is None else found if isinstance(found, list) else [found]
    return checks


def _python() -> dict[str, str]:
    py = sys.version_info[:3]
    return _check("python", "PASS" if py[:2] >= MIN_PYTHON else "FAIL",
                  f"{platform.python_implementation()} {'.'.join(map(str, py))} (need >= "
                  f"{'.'.join(map(str, MIN_PYTHON))})")


def _git() -> dict[str, str]:
    git = shutil.which("git")
    if git is None:
        return _check("git", "FAIL", "git executable not found on PATH")
    # No console window on Windows (CREATE_NO_WINDOW; 0, which every platform accepts, where there is none).
    try:
        out = subprocess.run([git, "--version"], capture_output=True, text=True, timeout=GIT_TIMEOUT_S,
                             stdin=subprocess.DEVNULL,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()
    except subprocess.TimeoutExpired:
        return _check("git", "FAIL", f"{git} --version did not answer within {GIT_TIMEOUT_S:g}s; AEW runs git for "
                      "every workspace and commit, so a git that hangs here hangs them too")
    match = re.search(r"(\d+)\.(\d+)", out)
    version: tuple[int, int] = (int(match.group(1)), int(match.group(2))) if match else (0, 0)
    return _check("git", "PASS" if version >= MIN_GIT else "FAIL", f"{out} (need >= {'.'.join(map(str, MIN_GIT))})")


def _modules() -> list[dict[str, str]]:
    out = []
    for module in ("yaml", "jsonschema"):
        try:
            __import__(module)
            out.append(_check(f"module:{module}", "PASS", "importable"))
        except ImportError as exc:
            out.append(_check(f"module:{module}", "FAIL", str(exc)))
    return out


def _yaml() -> dict[str, str]:
    from aew.util import yaml_backend  # libyaml is what keeps every read and write of the control state fast

    if yaml_backend() == "libyaml":
        return _check("yaml", "PASS", "libyaml: PyYAML's C parser and emitter read and write the control state")
    return _check("yaml", "WARN", "pure-python: this PyYAML has no libyaml, so every command reads and writes the "
                  "control state several times slower on a large project; install a PyYAML built with libyaml")


def _harness() -> dict[str, str]:
    """The harness binary, a host prerequisite doctor names: where a launch
    from this environment finds it, without starting it. WARN when there is none, or when what is there is not a file
    this account can execute (a script run through Python needs only to be a file): AEW runs, and harness launches
    are refused or fail until it is there."""
    from aew.errors import AEWError
    from aew.harness.opencode import capabilities
    from aew.harness.opencode.adapter import binary_command

    try:
        command = binary_command()
    except AEWError as exc:
        return _check("harness", "WARN", f"harness launches are refused here: {exc.message}")
    path = command[-1]
    if not Path(path).is_file():
        return _check("harness", "WARN", f"harness launches will fail here: {path} is not a file")
    if len(command) == 1 and not os.access(path, os.X_OK):
        return _check("harness", "WARN", f"harness launches will fail here: {path} is not executable by this account")
    return _check("harness", "PASS", f"OpenCode CLI at {path} (tested versions: "
                  f"{', '.join(capabilities.TESTED_VERSIONS)}; its version is checked at each launch)")


def _capabilities() -> list[dict[str, str]]:
    """One line per capability of the register, read from the status ``aew capability list`` shows.
    These are host checks, so show them outside a project too. WARN, never FAIL, where one is not usable: no provider is
    required for AEW to run."""
    from aew.capability import ops

    return [_check(name, status, detail) for name, status, detail in ops.doctor_checks()]


def g3_check(engine: Any = None, *, platform: str | None = None) -> dict[str, str] | None:
    """The `g3` line, on Linux only: PASS when G3 counts, else WARN with the
    standing's reason and fix, never FAIL, since G3 is optional. In a project it judges the project's policy, as a
    launch reads it; outside one, conditions 1 and 3, and says condition 2 is per project. The probe that consumes
    nothing says whether the service answers."""
    from aew import g3client
    from aew.g3standing import standing

    if not (platform or sys.platform).startswith("linux"):
        return None
    policy = engine.execution_policy()[0] if engine is not None else None
    found = standing(policy, project=engine is not None)
    if not found.counts:
        return _check("g3", "WARN", found.line())
    silent = g3client.probe()
    if silent is not None:
        return _check("g3", "WARN", f"{found.line()}; but the G3 service does not answer: {silent}")
    return _check("g3", "PASS", f"{found.line()}; the G3 service answers")


def run(cwd: str | None = None, *, refresh: bool = False, run_checks: bool = False) -> dict[str, Any]:
    """Every check. Beyond the structural ones, two that run something: the
    harness's model list, read by default as a launch reads it and cached (``refresh`` reads it again); and the
    project's checks, run once on a disposable copy only with ``run_checks``, else a WARN that they were not."""
    project_checks: list[dict[str, str]] = []
    engine = None
    try:
        from aew.engine.api import Engine
        from aew.harness import doctor_relay
        from aew.harness.containment.netns import doctor_key_snapshot

        engine = Engine.discover(Path(cwd) if cwd else Path.cwd())
        with doctor_key_snapshot():
            project_checks = engine.doctor_checks()
            project_checks += _guarded("model-list", lambda: _model_list(engine, refresh))
        project_checks += _guarded("provider-relay", lambda: doctor_relay.lead_rows(engine))
        project_checks += _guarded("check-changes", lambda: _check_changes(engine, run_checks))
        project_checks += _guarded("switch-offer", lambda: _switch_offers(engine))
    except ImportError:
        project_checks = []
    except Exception as exc:  # doctor must report, never crash
        code = getattr(exc, "code", type(exc).__name__)
        status = "UNAVAILABLE" if code == "PROJECT_NOT_FOUND" else "FAIL"
        project_checks = [_check("project", status, f"{code}: {exc}")]
    # After the project's: its containment line's sandbox records the capability checks these lines read
    checks = environment_checks()
    try:
        g3 = g3_check(engine)
    except Exception as exc:  # doctor must report, never crash; G3 is optional, so never a FAIL
        g3 = _check("g3", "WARN", f"the check itself failed ({type(exc).__name__}: {exc})")
    checks += [g3] if g3 else []
    all_checks = checks + project_checks
    failed = sum(1 for c in all_checks if c["status"] == "FAIL")
    return {
        "ok": failed == 0,
        "aew_version": __version__,
        "spec_set": SPEC_SET,
        "checks": all_checks,
        "failures": failed,
    }


def _guarded(name: str, check: Any) -> list[dict[str, str]]:
    """A check that runs something, guarded as :func:`environment_checks` guards each: one that raises is a FAIL
    naming what it raised, and the others still run."""
    try:
        return list(check())
    except Exception as exc:  # doctor reports, never crashes
        return [_check(name, "FAIL", f"the check itself failed ({type(exc).__name__}: {exc}); the other checks "
                       "still ran")]


def _model_list(engine: Any, refresh: bool) -> list[dict[str, str]]:
    from aew.harness import model_list

    return model_list.doctor_rows(engine, refresh=refresh)


def _check_changes(engine: Any, run_checks: bool) -> list[dict[str, str]]:
    from aew.harness import check_changes

    return check_changes.doctor_rows(engine, run=run_checks)


def _switch_offers(engine: Any) -> list[dict[str, str]]:
    from aew import switch_offer

    return [_check(name, status, detail) for name, status, detail in switch_offer.doctor_rows(engine)]


def readiness_findings(engine: Any) -> list[str]:
    """The readiness rows (:func:`aew.engine.readiness.readiness_checks`) a start shows: each FAIL and WARN, as one
    entry with its cause and fix; empty when every row passes. It never refuses and never raises: a policy it cannot
    read is the start's own to report."""
    from aew.engine import readiness

    try:
        execution, _ = engine.execution_policy()
        return readiness.readiness_findings(execution, readiness.START)
    except Exception:  # a start's own checks report an unreadable policy; these entries only add to them
        return []


def readiness_lines(engine: Any, who: str) -> str:
    """:func:`readiness_findings` as lines after ``who``, for a start that prints to the terminal (``aew opencode``)."""
    return "".join(f"{who}: {finding}\n" for finding in readiness_findings(engine))


def render(report: dict[str, Any]) -> str:
    width = max(len(c["check"]) for c in report["checks"])
    lines = [f"aew {report['aew_version']} (spec set {report['spec_set']})"]
    for c in report["checks"]:
        lines.append(f"{c['check']:<{width}}  {c['status']:<11}  {c['detail']}")
    lines.append(f"doctor: {report['failures']} failure(s)")
    return "\n".join(lines)
