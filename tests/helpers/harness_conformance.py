"""Adapter-neutral harness conformance (ADR-0009; docs/implementation/harness-conformance.md).

What every harness adapter must do, whatever the harness, stated as scenarios over one action
vocabulary (the fake agent's steps: write, aew, check, submit, submit_raw, dump_env, child_env, scan,
spawn_orphan, touch, wait_file, pid, cwd, model_step, exit). A ``Driver`` makes one harness perform them:

* ``FakeDriver`` (CI): the fake harness runs them as one scripted agent process.
* ``FakeOpenCodeDriver`` (CI): the real OpenCode adapter against a fake V2 server whose "model" runs each
  step as a tool call in the session's shell environment (``fake_opencode.py``).
* ``OpenCodeDriver`` (live lane, ``tests/live``): the real OpenCode server; each step runs through the session's own
  shell endpoint, and ``model_step`` is a real prompt. Its model is the scripted model (``tools/harness_qualify``'s,
  on loopback: no key, no provider, no cost), or the operator's keyed model when ``AEW_LIVE_OPENCODE_MODEL`` names
  one for the run.

Every scenario asserts AEW-side outcomes only: evidence, state, run records, files, processes. A scenario
needing something a driver cannot do (``capabilities``) is skipped for that driver, visibly.

A driver also runs the Lead's harness session (``start_lead``): ``aew lead session`` with the fake agent as the
Lead's harness (harness-neutral), or, for the OpenCode driver in CI, ``aew opencode`` with a fake TUI.
"""

from __future__ import annotations

import calendar
import json
import os
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from aewflow import DISCOVERY, SUBTRACT_PATCH, create_investigation, create_planned_ticket, sample_project
from bounds import LEAD_SESSION_TIMEOUT_S
from conftest import IS_WINDOWS, CLIResult, clean_env
from fake_harness import (
    AGENT,
    IMPL_REPORT,
    POLICY,
    SCRIPTS_ENV,
    HarnessLab,
    contains_credential,
    credential_hits,
    run_contained,
    watch_agent_pid,
)
from invariants import assert_control_invariants
from operator_confirms import standing_by

from aew.harness import bridge, procs, runlog
from aew.knowledge import evidence as E

PROVIDER_SECRET = "sk-provider-secret-must-not-reach-the-agent"
# The live lanes' model: a keyed paid model the operator names, and approves, for each run (the operator, 2026-11-06:
# AEW does not use OpenCode's free models, and the model for testing is agreed per event). No default, and no key here.
LIVE_MODEL_ENV = "AEW_LIVE_OPENCODE_MODEL"
LIVE_MODEL = os.environ.get(LIVE_MODEL_ENV, "").strip()
LIVE_MODEL_SKIP = (f"{LIVE_MODEL_ENV} is unset: a live run needs a keyed paid model (provider/model) that the operator "
                   "chooses and approves for this run, with its key in the environment; AEW does not use OpenCode's "
                   "free models")


# The keyless live lane's model: one OpenCode's own catalog offers (2.0.18 offers it once the provider's key variable is
# set, as the lane sets it), answered by the scripted model, so a run's launch checks see a real catalog entry and its
# `model_step` reaches no provider.
SCRIPTED_PROFILE = ("openai", "gpt-5.5")
TOOLS = Path(__file__).resolve().parents[2] / "tools"


def scripted_model() -> Any:
    """A scripted model on loopback (``tools/harness_qualify/model.py``, the Responses mode OpenAI uses), which answers
    every request with text: a ``model_step`` ends its turn at once."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("harness_qualify_model", TOOLS / "harness_qualify" / "model.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.start("responses", [])


def live_model() -> str:
    """The operator's model for this live run (:data:`LIVE_MODEL`), or a skip that says what is needed."""
    if not LIVE_MODEL:
        pytest.skip(LIVE_MODEL_SKIP)
    return LIVE_MODEL


NO_WINDOW: dict[str, Any] = ({"creationflags": subprocess.CREATE_NO_WINDOW} if IS_WINDOWS
                             else {"start_new_session": True})


def transcript_steps(transcript: Path) -> dict[int, dict[str, Any]]:
    lines = transcript.read_text(encoding="utf-8").splitlines() if transcript.exists() else []
    return {e["i"]: e["result"] for e in map(json.loads, lines)}


@dataclass
class LeadSession:
    """A Lead harness session, started the way the operator starts one (``aew lead session`` / ``aew opencode``)."""

    proc: subprocess.Popen[str]
    transcript: Path
    relayed: bool = False  # on a terminal AEW relays (the contained Lead): the TUI's screen comes before the result
    # Why the driver ended the session at its start, or "" (the tool screen it could not answer: FakeOpenCodeDriver)
    ended_by_driver: Callable[[], str] = lambda: ""

    def result(self, timeout: float = LEAD_SESSION_TIMEOUT_S) -> tuple[CLIResult, dict[int, dict[str, Any]]]:
        """Wait for the session to end: the command's result (what the operator's terminal shows) and the steps
        the Lead's model took."""
        out, err = self.proc.communicate(timeout=timeout)
        assert not self.ended_by_driver(), self.ended_by_driver()
        if self.relayed:  # what the TUI drew, its leave sequence, then the result line
            screen, _, out = out.rpartition(procs.TERMINAL_LEAVE.decode())
            assert not contains_credential(screen), "the operator's terminal showed a credential"
        return CLIResult(self.proc.returncode, out, err), transcript_steps(self.transcript)


# `aew <args>` at a pseudo-terminal the test holds, made its controlling terminal as at the operator's shell (the
# child already leads a session of its own: NO_WINDOW).
AT_A_TERMINAL = ("import fcntl, os, sys, termios\nfcntl.ioctl(0, termios.TIOCSCTTY, 0)\n"
                 "os.execv(sys.executable, [sys.executable, '-m', 'aew', *sys.argv[1:]])\n")
# How long the Lead's start may show its tool screen's first line before the driver has answered its prompt: both are
# written by one call (``operator.ask`` writes the whole screen at once), so anything near this means the prompt was
# not recognised, and the driver ends the session rather than wait out ``operator.ask``'s 300 s.
SCREEN_ANSWER_S = 30.0


class Driver:
    """How the scenarios make one harness act. Subclass for each adapter."""

    name = "abstract"
    capabilities: frozenset[str] = frozenset()
    # A second execution profile the harness can run (per-role routing), or None.
    review_profile: dict[str, Any] | None = None
    # The Lead's harness curates what its model's shell sees (``aew opencode``); ``aew lead session`` passes the
    # operator's environment minus AEW credentials, since a harness needs its provider keys.
    curated_lead_env = False

    def create_lab(self, tmp_path: Path, *, lead_session: bool = False) -> HarnessLab:
        """A lab for one scenario; ``lead_session`` for one that runs the general Lead command, whose lab allows
        weaker runs (``HarnessLab.create``; G3 addendum 7, ruling 1)."""
        raise NotImplementedError

    def script(self, lab: HarnessLab, key: str, steps: list[dict[str, Any]], *,
               effective: list[dict[str, Any]] | None = None, health: str | None = None) -> None:
        raise NotImplementedError

    def state_dir(self, lab: HarnessLab, run: str) -> Path:
        """Where the harness keeps a run's private state (sessions, transcripts, databases)."""
        raise NotImplementedError

    def sessions(self, lab: HarnessLab, run: str) -> set[str]:
        """The sessions a run's harness state holds: the run's own, and nothing of any other run."""
        raise NotImplementedError

    def delivered_prompt(self, lab: HarnessLab, run: str) -> str | None:
        """What the harness received as the run's first message, or None if the driver acts from a script instead
        of delivering the launch contract (the live driver)."""
        return None

    def projection(self, lab: HarnessLab, run: str) -> dict[str, Any] | None:
        """The harness configuration the run was started with, if the harness has one."""
        return None

    def lead_command(self, lab: HarnessLab, name: str, steps: list[dict[str, Any]],
                     acquire: bool) -> tuple[list[str], Path]:
        """``aew lead session`` with the fake agent as the Lead's harness: (aew arguments, transcript)."""
        script, transcript = lab.tmp / f"{name}.lead.json", lab.tmp / f"{name}.lead.jsonl"
        script.write_text(json.dumps(steps), encoding="utf-8")
        transcript.unlink(missing_ok=True)
        return ["lead", "session", *(["--acquire", "--session-label", name] if acquire else []), "--",
                sys.executable, str(AGENT), "--script", str(script), "--transcript", str(transcript)], transcript

    def start_lead(self, lab: HarnessLab, name: str, steps: list[dict[str, Any]], *,
                   acquire: bool = False) -> LeadSession:
        """Start a Lead session whose model takes ``steps``. Without ``acquire`` the operator's shell holds the
        Lead credential (``AEW_LEAD_TOKEN``); with it the session takes the vacant seat and the credential exists
        only inside the session's broker."""
        argv, transcript = self.lead_command(lab, name, steps, acquire)
        env = {**lab.env, **({} if acquire else {"AEW_LEAD_TOKEN": lab.project.token})}
        proc = subprocess.Popen([sys.executable, "-m", "aew", "-C", str(lab.root), *argv], env=clean_env(env),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True,
                                encoding="utf-8", **NO_WINDOW)
        lab.sessions.append(proc)
        standing_by(lab.root, steps, lambda: proc.poll() is None)
        return LeadSession(proc, transcript)

    def lead(self, lab: HarnessLab, name: str, steps: list[dict[str, Any]], *,
             acquire: bool = False) -> tuple[CLIResult, dict[int, dict[str, Any]]]:
        return self.start_lead(lab, name, steps, acquire=acquire).result()

    def revive(self, lab: HarnessLab, *, state_copy: Path, session: str, workspace: str, old_env: dict[str, str],
               argv: list[str]) -> str:
        """Revive a superseded run's session and run ``aew <argv>`` in it; returns the output. A fake harness keeps
        nothing but what its processes had: the old session's environment and workspace."""
        res = subprocess.run([sys.executable, "-m", "aew", *argv], env=old_env, cwd=workspace, capture_output=True,
                             text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=180, **NO_WINDOW)
        return res.stdout + res.stderr


class FakeDriver(Driver):
    name = "fake"
    capabilities = frozenset({"effective_override", "incompatible"})
    review_profile = {"provider": "fakeprov", "model": "fake-model", "effort": "medium"}

    def create_lab(self, tmp_path: Path, *, lead_session: bool = False) -> HarnessLab:
        return HarnessLab.create(sample_project(tmp_path), tmp_path, extra_env={"OPENAI_API_KEY": PROVIDER_SECRET},
                                 lead_session=lead_session)

    def script(self, lab, key, steps, *, effective=None, health=None):
        spec: Any = steps if effective is None and health is None else {"steps": steps, "effective": effective,
                                                                         "health": health}
        lab.script(key, spec)

    def state_dir(self, lab, run):
        return runlog.run_dir(lab.aew_root, run) / "harness"

    def sessions(self, lab, run):
        d = self.state_dir(lab, run) / "sessions"
        return {p.name for p in d.iterdir()} if d.is_dir() else set()

    def delivered_prompt(self, lab, run):
        path = self.state_dir(lab, run) / "prompt.md"
        return path.read_text(encoding="utf-8") if path.exists() else None


def _fake_opencode() -> Any:
    """The fake OpenCode server, imported by its own driver only: another harness's driver sits beside it without it."""
    import fake_opencode

    return fake_opencode


class FakeOpenCodeDriver(Driver):
    """The real OpenCode adapter against the fake V2 server. The execution policy names the provider secret as a
    provider variable, so the *server* holds it: the scenarios prove the agent's shell still does not."""

    name = "opencode-fake"
    capabilities = frozenset({"effective_override", "incompatible"})
    review_profile = {"provider": "fakeprov", "model": "fake-model", "effort": "medium"}
    curated_lead_env = True

    def create_lab(self, tmp_path: Path, *, lead_session: bool = False) -> HarnessLab:
        policy = {**POLICY, "harness": "opencode", "provider_env": ["OPENAI_API_KEY"]}
        upstream = _fake_opencode().ProviderUpstream()  # the provider the run's relay reaches (F28, Linux)
        lab = HarnessLab.create(sample_project(tmp_path), tmp_path, policy=policy,
                                extra_env={"OPENAI_API_KEY": PROVIDER_SECRET}, provider_upstream=upstream.url,
                                lead_session=lead_session)
        lab.closers.append(upstream.close)
        lab.provider = upstream
        scripts = Path(lab.env[SCRIPTS_ENV])  # a root contained runs can see (the sandbox's /tmp is private)
        launcher = _fake_opencode().write_launcher(scripts / "fake-opencode", scripts)
        lab.env["AEW_OPENCODE_BIN"] = str(launcher)
        return lab

    def script(self, lab, key, steps, *, effective=None, health=None):
        FakeDriver.script(self, lab, key, steps, effective=effective, health=health)  # the same script files

    def state_dir(self, lab, run):
        return runlog.run_dir(lab.aew_root, run) / "harness"

    def _db(self, lab: HarnessLab, run: str) -> dict[str, Any]:
        return _fake_opencode().read_db(self.state_dir(lab, run) / "xdg-data" / "opencode" / "fake-db.json")

    def sessions(self, lab, run):
        return set(self._db(lab, run))

    def delivered_prompt(self, lab, run):
        session = self._db(lab, run).get((lab.record(run).get("launch") or {}).get("session") or "")
        texts = [m["text"] for m in (session or {}).get("messages", []) if m.get("type") == "user"]
        return "\n".join(texts) if texts else None

    def projection(self, lab, run):
        path = self.state_dir(lab, run) / "opencode-config.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def lead_command(self, lab, name, steps, acquire):
        """``aew opencode``: the fake TUI runs the Lead's steps in the environment ``aew opencode`` gave it."""
        scripts = Path(lab.env[SCRIPTS_ENV])
        (scripts / _fake_opencode().TUI_SCRIPT).write_text(json.dumps(steps), encoding="utf-8")
        transcript = scripts / _fake_opencode().TUI_TRANSCRIPT
        transcript.unlink(missing_ok=True)
        return ["opencode", *(["--acquire", "--session-label", name] if acquire else [])], transcript

    def start_lead(self, lab, name, steps, *, acquire=False):
        """On Linux the Lead runs contained (STG-05 CS-4), on a terminal AEW relays, so ``aew opencode`` runs at a
        pseudo-terminal the test holds, as at the operator's shell; elsewhere as any driver's does. Its OpenCode
        directories are empty ones, so the launch reads no OpenCode login or configuration of the machine's."""
        if not sys.platform.startswith("linux"):
            return super().start_lead(lab, name, steps, acquire=acquire)
        import pty
        import threading

        argv, transcript = self.lead_command(lab, name, steps, acquire)
        own = lab.tmp / "lead-opencode"
        dirs = {f"XDG_{k.upper()}_HOME": str(own / k) for k in ("data", "config", "state")}
        for path in dirs.values():
            Path(path).mkdir(parents=True, exist_ok=True)
        # A synthetic stored login gives the Lead a relayed provider: with none it is refused at start
        # (`provider_key_missing`, the designer's ruling of 2026-11-06). The fake TUI never calls it.
        from lead_session import KEYS, synthetic_home

        from aew.harness.opencode import login

        db = own / "home" / ".local" / "share" / "opencode" / login.DB
        if not db.exists():  # a scenario may start its Lead more than once
            synthetic_home(own, {"anthropic": KEYS["anthropic"]})
        env = {**lab.env, **({} if acquire else {"AEW_LEAD_TOKEN": lab.project.token}), **dirs, "OPENCODE_DB": str(db)}
        master, slave = pty.openpty()
        proc = subprocess.Popen([sys.executable, "-c", AT_A_TERMINAL, "-C", str(lab.root), *argv], env=clean_env(env),
                                stdin=slave, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                encoding="utf-8", **NO_WINDOW)
        os.close(slave)

        from aew.capability import consent

        # The start's tool screen (``consent.at_lead_start``) asks at this terminal when the lab lacks a needed tool,
        # and an unanswered one waits out ``operator.ask``'s whole timeout before the Lead goes on (300 s a start
        # from #343 until this answer). The operator here answers `none`: a test host downloads nothing, and the
        # decline lands in the lab's own register (its XDG_DATA_HOME). The screen's first line and its prompt are
        # the screen's own (``consent.screen``), never restated here; and a screen shown but not answered ends the
        # session at once, which ``LeadSession.result`` and every lab wait fail on, so a prompt this driver no
        # longer matches is a failure naming it, never a start that silently waits the timeout out (review, n1).
        lines = consent.screen([]).split("\n")
        header, choose = next(line for line in lines if line).encode(), lines[-1].encode()
        shown: dict[str, Any] = {}

        def drain() -> None:  # what reaches the terminal itself, until the session lets it go
            import select

            seen = b""
            try:
                while True:
                    if ("at" in shown and "answered" not in shown and "missed" not in shown
                            and time.monotonic() - shown["at"] > SCREEN_ANSWER_S):
                        shown["missed"] = True
                        proc.kill()  # the screen's prompt was not recognised: fail now, not after its timeout
                    if not select.select([master], [], [], 1)[0]:
                        continue
                    chunk = os.read(master, 65536)
                    if not chunk:
                        return
                    seen = (seen + chunk)[-(len(header) + len(choose) + 65536):]
                    if "at" not in shown and header in seen:
                        shown["at"] = time.monotonic()
                    if "answered" not in shown and seen.endswith(choose):
                        os.write(master, f"{consent.NONE}\n".encode())
                        shown["answered"] = True
            except OSError:
                pass
            finally:
                os.close(master)

        def ended() -> str:
            return (f"the start showed its tool screen ({header.decode()!r}) and the driver found no prompt to answer "
                    f"within {SCREEN_ANSWER_S:.0f} s, so it ended the session: the prompt is no longer the screen's "
                    "last line" if shown.get("missed") else "")

        threading.Thread(target=drain, daemon=True).start()
        lab.sessions.append(proc)
        lab.ended_by_driver.append(ended)  # a wait on the session's work fails too, not only its result
        standing_by(lab.root, steps, lambda: proc.poll() is None)
        return LeadSession(proc, transcript, relayed=True, ended_by_driver=ended)


class OpenCodeDriver(Driver):
    """The live lane: the real adapter and a real OpenCode server per run (``opencode_scripted.py``); the steps run
    through the session's own shell endpoint. Its model is the scripted model on loopback (:data:`SCRIPTED_PROFILE`),
    which needs no key, or the operator's keyed model for the run when :data:`LIVE_MODEL` names one. The Lead acts
    through AEW's harness-neutral Lead broker (``aew lead session``): the real TUI needs a terminal, so the
    operator's own TUI session is its live check (M3 plan §9)."""

    name = "opencode-live"
    capabilities = frozenset({"incompatible"})

    def create_lab(self, tmp_path: Path, *, lead_session: bool = False) -> HarnessLab:
        from opencode_scripted import HERE as HELPERS
        from opencode_scripted import SCRIPTED_MODEL_URL_ENV

        from aew.harness.containment import netns

        scripted = None if LIVE_MODEL else scripted_model()
        if LIVE_MODEL:
            provider, _, model = LIVE_MODEL.partition("/")
        else:
            provider, model = SCRIPTED_PROFILE
        # The provider's own key variable, so a launch on the relay route is not refused (provider_key_missing); its
        # value is a placeholder: the scripted steps call no model, and the scripted model reads no key.
        key = netns.PROVIDER_KEY_ENV.get(provider, "OPENAI_API_KEY")
        policy = {**POLICY, "harness": "opencode-scripted", "provider_env": [key],
                  "profiles": {"standard": {"provider": provider, "model": model}}}
        adapter = f"opencode-scripted={HELPERS / 'opencode_scripted.py'}:ScriptedOpenCodeAdapter"
        extra = {key: PROVIDER_SECRET, "AEW_LAUNCH_ACK_S": "240", "AEW_HARNESS_ADAPTERS": adapter}
        if scripted is not None:  # uncontained, the projection points the provider here; contained, its relay does
            extra[SCRIPTED_MODEL_URL_ENV] = scripted.base_url
        lab = HarnessLab.create(sample_project(tmp_path), tmp_path, policy=policy, extra_env=extra,
                                upstreams={provider: scripted.base_url} if scripted is not None else None,
                                lead_session=lead_session)
        if scripted is not None:
            lab.closers.append(scripted.close)
        return lab

    def script(self, lab, key, steps, *, effective=None, health=None):
        lab.script(key, {"steps": steps, "health": health})

    def state_dir(self, lab, run):
        return runlog.run_dir(lab.aew_root, run) / "harness"

    def sessions(self, lab, run):
        from opencode_scripted import sessions_in_state

        workspace = os.path.realpath(lab.record(run)["contract"]["workspace"])
        return sessions_in_state(self.state_dir(lab, run), workspace)

    def projection(self, lab, run):
        path = self.state_dir(lab, run) / "opencode-config.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def revive(self, lab, *, state_copy, session, workspace, old_env, argv):
        """A new real server on (a copy of) the old run's private state, handed the old session's bridge
        coordinates; the command runs in the old session through its shell endpoint."""
        coords = {k: old_env[k] for k in (bridge.ENV_ENDPOINT, bridge.ENV_KEY, "PATH") if k in old_env}
        command = " ".join(f'"{a}"' if any(c.isspace() for c in a) else a for a in ["aew", *argv])  # any shell
        return shell_in_revived_session(state_copy, session, workspace, command, coords)


def shell_in_revived_session(state_dir: Path, session: str, workspace: str, command: str,
                             extra_env: dict[str, str]) -> str:
    """Revive an OpenCode session: a new real server on the session's private state (as anyone with a copy of it
    could), then run ``command`` in that session through its shell endpoint. Returns the command's output."""
    from aew.harness.opencode import adapter
    from aew.harness.opencode.client import Server

    tree = procs.ProcessTree()
    env = {**adapter.server_env(dict(os.environ), state_dir, provider_env=[], config={"snapshots": False},
                                password=os.urandom(16).hex()), **extra_env}
    try:
        server = Server.start(tree.spawn, adapter.binary_command(), env=env, cwd=os.path.realpath(workspace),
                              log_path=state_dir / "revive-server.log")
        mid = adapter.new_message_id()
        server.client.post(f"/api/session/{session}/shell", {"id": mid, "command": command}, timeout=180)
        return (server.client.get(f"/api/session/{session}/message/{mid}")["data"].get("output") or {}).get(
            "output", "")
    finally:
        tree.kill()


@dataclass
class Scenario:
    name: str
    fn: Callable[..., None]
    needs: frozenset[str] = frozenset()
    lead_session: bool = False  # it runs the general Lead command, so its lab allows weaker runs (G3 addendum 7)


SCENARIOS: list[Scenario] = []


def scenario(*needs: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    def register(fn: Callable[..., None]) -> Callable[..., None]:
        SCENARIOS.append(Scenario(fn.__name__, fn, frozenset(needs)))
        return fn
    return register


def run_scenario(sc: Scenario, driver: Driver, tmp_path: Path) -> None:
    missing = sc.needs - driver.capabilities
    if missing:
        pytest.skip(f"{driver.name} cannot drive {sorted(missing)}")
    lab = driver.create_lab(tmp_path, lead_session=sc.lead_session)
    try:
        sc.fn(lab, driver, tmp_path)
    finally:
        lab.cleanup()
    assert not credential_hits(tmp_path), "a credential string was left in a file"


# ---------------------------------------------------------------------------------------------- helpers

IMPLEMENT = [{"do": "write", "files": SUBTRACT_PATCH}, {"do": "check", "id": "unit"},
             {"do": "submit", "kind": "implementation_report", "meta": IMPL_REPORT}]


def sync_dir(tmp_path: Path) -> Path:
    d = tmp_path / "sync"
    d.mkdir(exist_ok=True)
    return d


def launch_ticket(lab: HarnessLab, driver: Driver, tmp_path: Path, steps: list[dict[str, Any]], **kw: Any):
    """A planned Ticket assigned with --launch; its first run performs ``steps``."""
    wid = create_planned_ticket(lab.project, tmp_path)
    driver.script(lab, "R-INV-0001-1", steps, **kw)
    out = lab.lead("work", "assign", wid, "--launch")
    return wid, out["invocation"], out["launch"]["run"]


def kill_harness(lab: HarnessLab, run: str) -> None:
    """The harness dies from outside (killed, out of memory, the machine slept): each of the run's harness
    processes is killed by pid, only while that pid still names the process the supervisor started."""
    for pid, named in harness_processes(lab.record(run)):
        if procs.same_process(pid, named):
            procs.kill_pid(pid)


def harness_processes(record: dict[str, Any]) -> list[tuple[int, float | str]]:
    """Each harness process a run record names: its pid, and its start id (or, in a record without one, the run's
    start time, which a wall-clock step can misjudge on Linux; ADR-0009 amendment 2026-10-23)."""
    started = datetime.fromisoformat(record["started_at"]).timestamp()
    pids = record["harness_pids"]
    return [(pid, procs.recorded(start, started))
            for pid, start in zip(pids, record.get("harness_start_ids") or [None] * len(pids), strict=True)]


def supervisor_gone(record: dict[str, Any]) -> bool:
    """The run's supervisor has exited (checked by its start id, or its custody time in a record without one: pids
    are reused)."""
    custody = calendar.timegm(time.strptime(record["custody_at"], "%Y-%m-%dT%H:%M:%SZ"))
    return not procs.same_process(record.get("supervisor_pid"),
                                  procs.recorded(record.get("supervisor_start_id"), custody))


def evidence_of(lab: HarnessLab, wid: str, run: str | None = None) -> list[dict[str, Any]]:
    records, problems = E.scan(lab.aew_root, wid)
    assert not problems, problems
    return [e for e in records if run is None or e["producer"].get("run") == run]


def code_of(step: dict[str, Any]) -> str | None:
    return ((step.get("stderr_json") or {}).get("error") or {}).get("code")


# ---------------------------------------------------------------------------------------------- scenarios

@scenario()
def authorized_operations_act_through_the_bridge(lab, driver, tmp_path):
    """Custody 1 + correlation: whoami/check/submit work with no credential; everything is attributed."""
    wid, inv, run = launch_ticket(lab, driver, tmp_path, [*IMPLEMENT, {"do": "aew", "args": ["whoami"]}])
    done = lab.wait(run)
    assert done["status"] == "ended_with_evidence", lab.record(run)
    who = lab.step(run, 3)["stdout_json"]
    assert (who["invocation"], who["run"], who["role"]) == (inv, run, "implementer")
    record = lab.record(run)
    assert record["launch"].get("session") and record["execution_profile"]["model"] == who["execution_profile"]["model"]
    for ev in evidence_of(lab, wid, run):
        assert ev["producer"]["execution_profile"] == who["execution_profile"]
        assert ev["producer"]["credential"] == lab.ok("invoke", "show", inv)["runs"][0]["token_id"]
    assert_control_invariants(lab.project)


@scenario()
def agent_processes_receive_only_the_curated_environment(lab, driver, tmp_path):
    """Custody 2-3: the agent, a child process and a shell see the bridge and nothing secret."""
    sync = sync_dir(tmp_path)
    lab.env["AEW_LEAD_TOKEN"] = lab.project.token  # the Lead's own shell holds its credential
    _, _, run = launch_ticket(lab, driver, tmp_path, [
        {"do": "dump_env", "path": str(sync / "env")},
        {"do": "child_env", "path": str(sync / "child"), "shell_path": str(sync / "shell")}])
    lab.wait(run)
    env, child = json.loads((sync / "env").read_text()), json.loads((sync / "child").read_text())
    shell = (sync / "shell").read_text()
    for blob in (json.dumps(env), json.dumps(child), shell):
        assert not contains_credential(blob) and PROVIDER_SECRET not in blob
    for e in (env, child):
        assert not {"AEW_LEAD_TOKEN", "AEW_INVOCATION_TOKEN", "OPENAI_API_KEY", "AEW_HARNESS_ADAPTERS"} & set(e)
        assert {"AEW_AGENT_ENDPOINT", "AEW_AGENT_KEY", "AEW_RUN"} <= set(e)


@scenario()
def no_credential_in_any_file_the_run_leaves(lab, driver, tmp_path):
    """Custody 4: harness state (databases, transcripts), run records, packs, workspace: no credential."""
    sync = sync_dir(tmp_path)
    _, inv, run = launch_ticket(lab, driver, tmp_path, [
        {"do": "aew", "args": ["whoami"]}, {"do": "aew", "args": ["invoke", "show", "INV-0001"]},
        {"do": "aew", "args": ["context", "show", "INV-0001"]},
        {"do": "scan", "out": str(sync / "hits"), "roots": [str(lab.root), str(tmp_path / ".aew-workspaces")]},
        *IMPLEMENT])
    lab.wait(run)
    assert lab.step(run, 3)["hits"] == []
    assert lab.record(run)["credential_scan"] == {"clean": True, "files": []}
    assert not credential_hits(driver.state_dir(lab, run), runlog.run_dir(lab.aew_root, run), lab.aew_root)


@scenario()
def rotation_leaves_the_old_run_without_authority(lab, driver, tmp_path):
    """Custody 5: after a relaunch the old run's bridge refuses, even when reached with its own key."""
    sync = sync_dir(tmp_path)
    wid, inv, run = launch_ticket(lab, driver, tmp_path, [
        {"do": "dump_env", "path": str(sync / "env1")}, {"do": "touch", "path": str(sync / "ready")},
        {"do": "wait_file", "path": str(sync / "never"), "timeout": 300}])
    lab.until(lambda: (sync / "ready").exists(), "wait.condition", what="run 1 ready")
    driver.script(lab, "R-INV-0001-2", IMPLEMENT)
    lab.lead("harness", "launch", inv, "--replace")
    old = json.loads((sync / "env1").read_text())
    with pytest.raises(Exception) as refused:
        bridge.call("whoami", {}, endpoint=old[bridge.ENV_ENDPOINT], key=old[bridge.ENV_KEY])
    assert getattr(refused.value, "code", None) == "STALE_AUTHORITY"
    assert lab.wait(run)["status"] == "terminated"
    assert lab.wait("R-INV-0001-2")["status"] == "ended_with_evidence"
    assert not evidence_of(lab, wid, run)
    assert_control_invariants(lab.project)


@scenario()
def harness_success_without_evidence_moves_no_state(lab, driver, tmp_path):
    wid, inv, run = launch_ticket(lab, driver, tmp_path, [{"do": "write", "files": SUBTRACT_PATCH},
                                                          {"do": "exit", "code": 0}])
    rev = lab.project.rev()
    done = lab.wait(run)
    assert done["status"] == "ended_without_evidence"
    assert lab.project.rev() == rev and lab.ok("invoke", "show", inv)["status"] == "active"
    assert lab.ok("work", "show", wid)["control"]["state"] == "ASSIGNED"


@scenario()
def malformed_output_is_refused_and_moves_no_state(lab, driver, tmp_path):
    wid, inv, run = launch_ticket(lab, driver, tmp_path, [
        {"do": "submit_raw", "kind": "implementation_report", "text": "no frontmatter at all\n"},
        {"do": "submit_raw", "kind": "implementation_report",
         "text": "---\nclaim: done\nresult: pass\nstate: DONE\n---\nforging a transition\n"},
        {"do": "submit", "kind": "review", "meta": {"claim": "self review", "review": {
            "independence": "R1", "disposition": "pass", "findings": [], "resolved_findings": []}}}])
    rev = lab.project.rev()
    assert lab.wait(run)["status"] == "ended_without_evidence"
    assert [code_of(lab.step(run, i)) for i in range(3)] == ["VALIDATION_FAILED", "PERMISSION_DENIED",
                                                              "PERMISSION_DENIED"]
    assert not evidence_of(lab, wid) and lab.project.rev() == rev


@scenario()
def a_crashing_harness_moves_no_state(lab, driver, tmp_path):
    wid, inv, run = launch_ticket(lab, driver, tmp_path, [{"do": "exit", "code": 7}])
    rev = lab.project.rev()
    assert lab.wait(run)["status"] == "crashed"
    assert lab.project.rev() == rev and lab.ok("invoke", "show", inv)["status"] == "active"


@scenario()
def stopping_a_run_ends_every_process_it_started(lab, driver, tmp_path):
    sync = sync_dir(tmp_path)
    _, inv, run = launch_ticket(lab, driver, tmp_path, [  # "agent": the process running the harness's current step
        {"do": "spawn_orphan", "pidfile": str(sync / "orphan")},
        {"do": "wait_file", "path": str(sync / "never"), "timeout": 300, "pidfile": str(sync / "agent"),
         "ready": str(sync / "ready")}])
    lab.until(lambda: (sync / "ready").exists(), "wait.condition", what="ready")
    watches = [watch_agent_pid(lab, run, int((sync / n).read_text())) for n in ("orphan", "agent")]
    assert all(w.alive() for w in watches)
    lab.ok("harness", "stop", run, "--reason", "conformance", env={"AEW_LEAD_TOKEN": lab.project.token})
    assert lab.wait(run)["status"] == "terminated"
    lab.until(lambda: not any(w.alive() for w in watches), "wait.exit", "every harness process gone")


@scenario()
def repeated_runs_start_and_end_cleanly_with_private_state(lab, driver, tmp_path):
    """Startup/teardown under repeated runs: each run its own session and state; nothing survives a run."""
    wid, inv, run = launch_ticket(lab, driver, tmp_path, [{"do": "exit", "code": 0}])
    runs = [run]
    lab.wait(run)
    for n in (2, 3):
        driver.script(lab, f"R-INV-0001-{n}", [{"do": "exit", "code": 0}])
        runs.append(lab.lead("harness", "launch", inv)["run"])
        lab.wait(runs[-1])
    records = [lab.record(r) for r in runs]
    assert all(r["status"] == "ended_without_evidence" for r in records)
    sessions = [r["launch"]["session"] for r in records]
    assert len(set(sessions)) == 3
    for r in runs:
        assert driver.sessions(lab, r) == {lab.record(r)["launch"]["session"]}  # its own session only
        assert Path(driver.state_dir(lab, r)).resolve().is_relative_to(runlog.run_dir(lab.aew_root, r).resolve())
    for rec in records:
        lab.until(lambda rec=rec: supervisor_gone(rec), "wait.exit", "every supervisor to exit")
        for pid, named in harness_processes(rec):  # no harness process (a server, an agent) outlives its run
            lab.until(lambda pid=pid, named=named: not procs.same_process(pid, named), "wait.exit",
                      f"harness process {pid} to exit")


@scenario()
def a_reviewer_gets_a_fresh_session_isolated_from_the_implementer(lab, driver, tmp_path):
    wid, inv, run = launch_ticket(lab, driver, tmp_path, IMPLEMENT)
    lab.wait(run)
    lab.project.lead("work", "transition", wid, "--to", "RUNNING")
    lab.project.lead("work", "transition", wid, "--to", "REVIEW_PENDING")
    driver.script(lab, "R-INV-0002-1", [{"do": "submit", "kind": "review", "meta": {
        "claim": "independent review", "review": {"independence": "R1", "disposition": "pass", "findings": [],
                                                  "resolved_findings": []}}}])
    rv = lab.lead("invoke", "create", wid, "--role", "reviewer", "--launch")
    review_run = rv["launch"]["run"]
    assert lab.wait(review_run)["status"] == "ended_with_evidence"
    assert driver.sessions(lab, review_run) == {lab.record(review_run)["launch"]["session"]}
    assert lab.record(run)["launch"]["session"] not in driver.sessions(lab, review_run)
    assert driver.state_dir(lab, review_run) != driver.state_dir(lab, run)
    [review] = [e for e in evidence_of(lab, wid, review_run) if e["kind"] == "review"]
    assert review["producer"]["role"] == "reviewer" and review["producer"]["invocation"] == rv["invocation"]
    assert_control_invariants(lab.project)


@scenario("incompatible")
def an_incompatible_harness_fails_closed(lab, driver, tmp_path):
    wid = create_planned_ticket(lab.project, tmp_path)
    driver.script(lab, "R-INV-0001-1", [], health="incompatible")
    res = lab.lead_res("work", "assign", wid, "--launch")
    assert res.error["code"] == "HARNESS_LAUNCH_FAILED" and "HARNESS_INCOMPATIBLE" in res.error["message"]
    assert res.error["details"]["reason_code"] == "incompatible_config", res.error  # M4-E E8a, from the ack
    record = lab.record("R-INV-0001-1")
    assert record["status"] == "launch_failed" and not record.get("harness_pids")
    assert record["reason_code"] == "incompatible_config", record
    lab.until(lambda: supervisor_gone(record), "wait.exit", "the supervisor to exit")
    assert lab.ok("harness", "status")["runs"][0]["status"] == "launch_failed"


@scenario("effective_override")
def a_different_effective_model_is_flagged(lab, driver, tmp_path):
    _, _, run = launch_ticket(lab, driver, tmp_path, [{"do": "exit", "code": 0}],
                              effective=[{"provider": "fakeprov", "model": "fake-model", "effort": "high"},
                                         {"provider": "other", "model": "cheaper-model", "effort": None}])
    lab.wait(run)
    check = lab.record(run)["model_check"]
    assert check["status"] == "mismatch" and check["mismatches"] == [
        {"provider": "other", "model": "cheaper-model", "effort": None}]
    assert lab.ok("harness", "status")["runs"][0]["model_check"] == "mismatch"


@scenario()
def the_pinned_model_is_the_effective_model(lab, driver, tmp_path):
    _, _, run = launch_ticket(lab, driver, tmp_path, [{"do": "model_step"}, {"do": "exit", "code": 0}])
    lab.wait(run, timeout=300)
    check = lab.record(run)["model_check"]
    assert check["status"] == "match" and check["effective"], check


@scenario()
def a_read_only_role_cannot_change_its_observation(lab, driver, tmp_path):
    wid = create_investigation(lab.project, tmp_path)
    driver.script(lab, "R-INV-0001-1", [{"do": "write", "files": {"calc/core.py": "# rewritten by a reader\n"}},
                                        {"do": "submit", "kind": "discovery_record", "meta": DISCOVERY}])
    run = lab.lead("work", "dispatch", wid, "--launch")["launch"]["run"]
    if run_contained(lab, run):  # M4-B: the observation is read-only; the edit is refused and the record is valid
        assert lab.wait(run)["status"] == "ended_with_evidence"
        assert lab.step(run, 0)["refused"] == {"calc/core.py": "EROFS"}
        return
    assert lab.wait(run)["status"] == "ended_without_evidence"
    assert code_of(lab.step(run, 1)) == "OBSERVATION_MUTATED"
    assert not evidence_of(lab, wid)


@scenario()
def an_agent_cannot_perform_lead_operations(lab, driver, tmp_path):
    _, inv, run = launch_ticket(lab, driver, tmp_path, [
        {"do": "aew", "args": ["work", "transition", "T-0001", "--to", "REVIEW_PENDING", ]},
        {"do": "aew", "args": ["invoke", "cancel", "INV-0001", "--reason", "x", ],
         "env": {"AEW_LEAD_TOKEN": "{FORGED_CREDENTIAL}"}},
        {"do": "aew", "args": ["lead", "acquire", ]}])
    rev = lab.project.rev()
    lab.wait(run)
    codes = [code_of(lab.step(run, i)) for i in range(3)]
    # `lead acquire` issues a credential, and an agent has no terminal for it: refused before anything is issued
    assert codes == ["USAGE", "PERMISSION_DENIED", "USAGE"], codes
    assert lab.project.rev() == rev
