"""Make one live model call through AEW's provider relay for each supported login, and record what the provider said.

A harness bump re-proves that the Lead and a worker reach a real model, with the pinned binary and the operator's own
credentials: the scripted checks of ``tools/harness_qualify`` and ``tools/lead_probe`` replace the provider with a
loopback model, so they cannot show it. Legs:

- ``lead`` launches the kit's Lead (``python -m aew.kit``), as the operator does, with ``--prompt`` and the Lead model,
  and with the given key (``--login key``) or the operator's stored plan login (``--login plan``);
- ``worker`` runs one supervised worker with the given key. A worker on a plan login is refused by design until a
  version is listed in ``PLAN_LOGIN_QUALIFIED_VERSIONS``, and the record says so.

Each leg passes on the first model call that the provider answered 2xx in full through the relay, and fails on the
first that it did not, with the relay journal's status and redacted excerpt. It runs on Linux; Windows is refused.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from harness_qualify.core import sha256_file  # noqa: E402
from lead_probe.__main__ import clean_commit, pinned_sha, verify_package  # noqa: E402

import aew  # noqa: E402
from aew.harness import contract as K  # noqa: E402
from aew.harness import models, runlog  # noqa: E402
from aew.harness.opencode.capabilities import PLAN_LOGIN_QUALIFIED_VERSIONS, TESTED_VERSIONS  # noqa: E402
from live_reach import journal  # noqa: E402

SCHEMA = "aew/live-reach/v1"
PROMPT = "Reply with the single word READY."
LEAD_TIMEOUT_S = 300
WORKER_TIMEOUT_S = 420
POLL_S = 0.5


def provider_of(ref: str) -> str:
    return models.from_profile(None, ref, field="--model").provider


def lead_runs(aew_root: Path) -> set[str]:
    parent = aew_root / runlog.RUNS_REL
    return {p.name for p in parent.glob("lead-*")} if parent.is_dir() else set()


def await_verdict(aew_root: Path, find_run: Callable[[], str | None], provider: str, login: str,
                  alive: Callable[[], bool], timeout: float) -> dict[str, Any]:
    """Poll the run's relay journal until a model call ended, the run ended, or ``timeout`` passed."""
    deadline = time.monotonic() + timeout
    run = None
    while time.monotonic() < deadline:
        run = run or find_run()
        if run is not None and (result := journal.judge(journal.rows(aew_root, run), provider, login)) is not None:
            return {"run": run, **result}
        if not alive():
            break
        time.sleep(POLL_S)
    if run is not None and (result := journal.judge(journal.rows(aew_root, run), provider, login)) is not None:
        return {"run": run, **result}
    why = "no model call ended before the time limit" if alive() else "the run ended with no model call"
    return {"run": run, "passed": False, "why": why}


def lead(binary: Path, out: Path, lead_model: str, worker_model: str, login: str, key_env: str) -> dict[str, Any]:
    import pty
    import select

    from aew.capability import consent
    from aew.kit import launch_argv, prepare

    provider_env = (key_env,) if login == "key" else ()
    dest = out / "kit"
    engine = prepare(dest, worker_model, lead_model, lead_provider_env=provider_env)
    before = lead_runs(engine.aew_root)
    argv = [*launch_argv(dest, provider_env, lead_model), "--prompt", PROMPT]
    env = {**os.environ, "AEW_OPENCODE_BIN": str(binary), "TERM": "xterm-256color"}
    env = {k: v for k, v in env.items() if not k.startswith("GIT_") and k != "AEW_LEAD_TOKEN"}
    attach = ("import fcntl, os, sys, termios\nfcntl.ioctl(0, termios.TIOCSCTTY, 0)\n"
              "os.execv(sys.argv[1], sys.argv[1:])\n")
    master, slave = pty.openpty()
    tail = bytearray()
    try:
        try:
            proc = subprocess.Popen([sys.executable, "-c", attach, *argv], env=env, cwd=dest, stdin=slave,
                                    stdout=slave, stderr=slave, start_new_session=True)
        finally:
            os.close(slave)
        prompt = consent.screen([]).splitlines()[-1].encode()
        answered = False

        def alive() -> bool:
            nonlocal answered
            while select.select([master], [], [], 0)[0]:
                try:
                    data = os.read(master, 65536)
                except OSError:
                    return proc.poll() is None
                if not data:
                    break
                tail.extend(data)
                del tail[:-16384]
                if not answered and bytes(tail).endswith(prompt):
                    os.write(master, f"{consent.NONE}\n".encode())
                    answered = True
            return proc.poll() is None

        def find_run() -> str | None:
            new = sorted(lead_runs(engine.aew_root) - before)
            return new[-1] if new else None

        try:
            result = await_verdict(engine.aew_root, find_run, provider_of(lead_model), login, alive, LEAD_TIMEOUT_S)
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait(timeout=10)
    finally:
        os.close(master)
    if not result["passed"]:
        # The terminal's last screen, for the operator: the Lead's own error is shown there. No credential is printed.
        (out / "lead-terminal.txt").write_bytes(bytes(tail))
    return {"model": lead_model, "login": login, **result}


def worker(binary: Path, out: Path, worker_model: str, key_env: str) -> dict[str, Any]:
    from aewflow import create_planned_ticket, sample_project
    from fake_harness import POLICY, HarnessLab

    identity = models.from_profile(None, worker_model, field="--worker-model")
    old = dict(os.environ)
    os.environ["AEW_OPENCODE_BIN"] = str(binary)
    lab = None
    try:
        fixture = out / "fixture"
        project = sample_project(fixture)
        policy = {**POLICY, "harness": "opencode", "provider_env": [key_env],
                  "profiles": {"standard": {"provider": identity.provider, "model": identity.model,
                                            "effort": "medium"}}}
        lab = HarnessLab.create(project, fixture, policy=policy, extra_env={key_env: os.environ[key_env]})
        lab.env.pop("AEW_HARNESS_ADAPTERS", None)
        wid = create_planned_ticket(lab.project, fixture)
        inv = lab.lead("work", "assign", wid)["invocation"]
        lab.lead("work", "transition", wid, "--to", "RUNNING")
        run = lab.lead("harness", "launch", inv)["run"]
        record_path = runlog.run_dir(lab.aew_root, run)

        def alive() -> bool:
            saved = runlog.read_record(record_path)
            return saved is None or saved.get("status") not in K.TERMINAL

        result = await_verdict(lab.aew_root, lambda: run, identity.provider, "key", alive, WORKER_TIMEOUT_S)
    finally:
        try:
            if lab is not None:
                lab.cleanup()
        finally:
            os.environ.clear()
            os.environ.update(old)
    return {"model": worker_model, "login": "key", **result}


def overall(legs: dict[str, dict[str, Any]]) -> bool:
    """True when at least one leg passed and none failed: a selection where no leg ran (a plan login with only the
    worker leg) proves nothing, so it never passes."""
    outcomes = [leg["passed"] for leg in legs.values()]
    return True in outcomes and False not in outcomes


def run(binary: Path, out: Path, args: argparse.Namespace) -> dict[str, Any]:
    verify_package(Path(aew.__file__))
    sha = sha256_file(binary)
    if sha != pinned_sha():
        raise ValueError("OpenCode binary does not match the Linux x64 pin in opencode/capabilities.py")
    if args.login == "key" and not os.environ.get(args.key_env):
        raise ValueError(f"{args.key_env} is not set: export the API key for the key legs")
    out.mkdir(mode=0o700)
    result: dict[str, Any] = {"schema": SCHEMA, "aew_commit": clean_commit(),
                              "opencode": {"version": TESTED_VERSIONS[0], "sha256": sha}, "legs": {}}
    document = out / "record.json"

    def save() -> None:
        pending = document.with_suffix(".tmp")
        pending.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
        pending.replace(document)

    for leg in args.leg:
        name = f"{leg}-{args.login}"
        if leg == "worker" and args.login == "plan":
            qualified = TESTED_VERSIONS[0] in PLAN_LOGIN_QUALIFIED_VERSIONS
            result["legs"][name] = {"passed": None, "why": "not run: " + (
                "a worker plan login is qualified at this version and needs its own leg" if qualified else
                "AEW refuses a worker plan login at this version (PLAN_LOGIN_QUALIFIED_VERSIONS)")}
            continue
        print(f"Starting {name} leg", flush=True)
        path = out / name
        path.mkdir(mode=0o700)
        if leg == "lead":
            result["legs"][name] = lead(binary, path, args.lead_model, args.worker_model, args.login, args.key_env)
        else:
            result["legs"][name] = worker(binary, path, args.worker_model, args.key_env)
        save()
    result["passed"] = overall(result["legs"])
    save()
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--binary", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path, help="a fresh output directory")
    parser.add_argument("--lead-model", required=True, help="provider/model for the Lead")
    parser.add_argument("--worker-model", required=True, help="provider/model for the worker (and the kit)")
    parser.add_argument("--login", required=True, choices=sorted(journal.LOGIN_KINDS))
    parser.add_argument("--key-env", default="OPENAI_API_KEY", help="the variable holding the API key (key legs)")
    parser.add_argument("--leg", action="append", choices=("lead", "worker"))
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    args.leg = list(dict.fromkeys(args.leg or ("lead", "worker")))
    try:
        if sys.platform == "win32":
            raise ValueError("Windows is not supported by this check: run it on the Linux VM")
        sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tests/helpers")]
        result = run(args.binary.resolve(strict=True), args.out.resolve(), args)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(f"live reach: {exc}", file=sys.stderr)
        return 2
    for name, leg in result["legs"].items():
        state = {True: "PASS", False: "FAIL", None: "NOT RUN"}[leg["passed"]]
        detail = f" (status {leg['status']})" if leg.get("status") else ""
        print(f"{name}: {state}{detail}: {leg['why']}")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
