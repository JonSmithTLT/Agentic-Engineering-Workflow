"""Test the installed kit's seed, pin, launch arguments, and receipt."""

from __future__ import annotations

import fnmatch
import json
import os
import shlex
import socket
import subprocess
import sys
import tomllib
from datetime import UTC, datetime
from importlib.resources import files
from pathlib import Path
from types import SimpleNamespace

import pytest

from aew import util
from aew.engine.conflicts import overlapping_scopes
from aew.errors import UsageError
from aew.harness import runlog
from aew.harness.containment import netns
from aew.harness.opencode import lead
from aew.kit import CHECK_COMMAND, DATES_SCOPE, MONEY_SCOPE, OPENING_REQUEST, git, launch_argv, prepare
from aew.kit import __main__ as kit_main
from aew.kit import receipt as receipt_module
from aew.kit.receipt import FIELDS, SCHEMA, write_receipt
from aew.policy.checks import PYTEST_CACHES
from aew.policy.execution import pack_slices

MODEL = "openai/worker-model"
LEAD_MODEL = "openai/lead-model"
FIX_A = {
    "ledger/money.py": "def format_amount(cents):\n    return f\"{'-' if cents < 0 else ''}${abs(cents) / 100:.2f}\"\n",
    "tests/unit/test_money.py": "from ledger.money import format_amount\n\ndef test_refund():\n"
                               "    assert format_amount(-125) == '-$1.25'\n",
}
FIX_B = {
    "ledger/dates.py": "def format_date(day):\n    return f\"{day.month:02d}/{day.day:02d}/{day.year}\"\n",
    "tests/unit/test_dates.py": "from datetime import date\nfrom ledger.dates import format_date\n"
                               "\ndef test_date():\n    assert format_date(date(2026, 3, 17)) == '03/17/2026'\n",
}


def seed_files(repo, values):
    for name, text in values.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def run(repo, *args):
    env = {k: v for k, v in os.environ.items() if k != "PYTEST_ADDOPTS"}
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    return subprocess.run([sys.executable, "-B", *args], cwd=repo, env=env, text=True, capture_output=True, timeout=60,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def pytest_check(repo, path):
    result = run(repo, "-m", "pytest", "-q", path)
    assert result.returncode in (0, 1), result.stdout + result.stderr
    return result.returncode


def lint(repo):
    result = run(repo, "tools/lint.py")
    assert result.returncode == 1 and not result.stderr
    assert result.stdout.splitlines() == ["ledger/dates.py:5: unfinished marker"]
    return result.stdout


def test_seed_probes_scope_and_width(tmp_path):
    seed = json.loads(files("aew.kit").joinpath("seed.json").read_bytes())
    seed_files(tmp_path, seed)
    assert pytest_check(tmp_path, "tests/unit") == pytest_check(tmp_path, "tests/neighbour") == 0
    seeded_lint = lint(tmp_path)
    seed_files(tmp_path, FIX_B)
    assert pytest_check(tmp_path, "tests/unit") == pytest_check(tmp_path, "tests/neighbour") == 0
    seed_files(tmp_path, {name: seed[name] for name in FIX_B})
    seed_files(tmp_path, FIX_A)
    assert lint(tmp_path) == seeded_lint
    seed_files(tmp_path, FIX_B)
    assert pytest_check(tmp_path, "tests/unit") == 0
    assert pytest_check(tmp_path, "tests/neighbour") == 1


def test_pytest_config_makes_the_ledger_importable_without_python_prepending_cwd(tmp_path):
    seed = json.loads(files("aew.kit").joinpath("seed.json").read_bytes())
    seed_files(tmp_path, seed)
    result = run(tmp_path, "-P", "-m", "pytest", "-q", "tests/unit/test_money.py")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "1 passed" in result.stdout


def test_request_names_two_disjoint_reference_scopes():
    assert not overlapping_scopes(MONEY_SCOPE, DATES_SCOPE)
    for path in (*MONEY_SCOPE, *DATES_SCOPE):
        assert path in OPENING_REQUEST
    assert set(MONEY_SCOPE) == set(FIX_A)
    assert set(DATES_SCOPE) == set(FIX_B)


def test_prepare_pins_the_model_check_and_slices_and_owns_seed_identity(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_AUTHOR_NAME", "synthetic must not reach commit")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "aew-test@invalid")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "synthetic must not reach commit")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "aew-probe@invalid")
    engine = prepare(tmp_path, MODEL, LEAD_MODEL)
    policy, _ = engine.execution_policy()
    assert pack_slices(policy) == "structural"
    text = (tmp_path / "repo" / ".aew" / "policy" / "execution.yaml").read_text(encoding="utf-8")
    assert "# Project maps (ADR-0015)" in text  # the template's own file, comments kept
    [profile] = policy["profiles"].values()
    assert profile["model"] == MODEL
    assert engine.policy("gates")["mutating_concurrency"] == 2
    # The Lead accepts the kit's Ticket plans, so their independent assessment gates dependent dispatch (from Class 1).
    assert engine.policy("gates")["require_plan_assessment"] is True
    unit = engine.policy("checks")["checks"]["unit"]
    assert unit["command"] == CHECK_COMMAND.split()
    assert unit["command"] == ["{python}", "-m", "pytest", "-q", "tests/unit"]
    assert "python -m pytest -q tests/unit" in (tmp_path / "repo" / "README.md").read_text(encoding="utf-8")
    assert unit["caches"] == list(PYTEST_CACHES)
    identity = git(tmp_path / "repo", "log", "-1", "--format=%an <%ae>%n%cn <%ce>")
    assert identity.splitlines() == ["AEW Kit <kit@example.invalid>"] * 2
    assert git(tmp_path / "repo", "rev-list", "--count", "HEAD") == "1"


@pytest.mark.parametrize(("model", "lead", "message"), [
    (None, LEAD_MODEL, "--model is required"),
    (MODEL, None, "--lead-model is required"),
    ("openai/model-free", LEAD_MODEL, "a -free id"),
    (MODEL, "openai/model-free", "a -free id"),
])
def test_prepare_refuses_absent_or_free_model_ids(tmp_path, model, lead, message):
    with pytest.raises(UsageError, match=message):
        prepare(tmp_path, model, lead)
    assert not (tmp_path / "repo").exists()


def test_prepare_requires_a_selected_first_map(tmp_path, monkeypatch):
    monkeypatch.setattr("aew.kit.first_map", lambda engine: {"selected": False, "reason": "no_commit"})
    with pytest.raises(UsageError, match="no_commit"):
        prepare(tmp_path, MODEL, LEAD_MODEL)
    assert not (tmp_path / "kit.json").exists()
    with pytest.raises(UsageError, match="Choose a new destination"):
        prepare(tmp_path, MODEL, LEAD_MODEL)


def test_launch_argv_uses_this_python_and_only_named_provider_variables(tmp_path):
    prefix = [sys.executable, "-m", "aew", "-C", str(tmp_path / "repo"), "opencode", "--acquire"]
    model = ["--", "--model", LEAD_MODEL]
    assert launch_argv(tmp_path, (), LEAD_MODEL) == prefix + model
    assert launch_argv(tmp_path, ("ONE", "TWO"), LEAD_MODEL) == prefix + [
        "--provider-env", "ONE", "--provider-env", "TWO"] + model


def test_the_kits_lead_model_is_configured_and_never_passed_to_the_tui(tmp_path):
    # `aew opencode` takes the --model after `--` for the Lead agent's configuration: the pinned TUI refuses one
    argv = launch_argv(tmp_path, ("ONE",), LEAD_MODEL)
    assert lead.tui_args(argv[argv.index("--"):]) == ([], LEAD_MODEL)


def test_seed_is_a_packaged_resource():
    assert files("aew.kit").joinpath("seed.json").is_file()
    root = Path(__file__).resolve().parents[2]
    metadata = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    patterns = metadata["tool"]["setuptools"]["package-data"]["aew.kit"]
    assert any(fnmatch.fnmatchcase("seed.json", pattern) for pattern in patterns)


def test_written_receipt_has_reader_fields_and_no_host_paths(tmp_path, monkeypatch):
    engine = prepare(tmp_path, MODEL, LEAD_MODEL)
    run = "R-INV-0001-1"
    directory = runlog.run_dir(engine.aew_root, run)
    directory.mkdir(parents=True)
    runlog.write_record(directory, {"run": run, "launch": {"harness": "fake", "version": "2.2.6"}})
    upstreams = {provider: f"https://{provider}.invalid" for provider in netns.PROVIDER_KEY_ENV}
    policy = {"harness": "fake", "containment": {"network": {"upstreams": upstreams}}}
    monkeypatch.setattr("aew.kit.receipt.Engine.discover", lambda repo: engine)
    monkeypatch.setattr(engine, "execution_policy", lambda: (policy, None))
    path = write_receipt(tmp_path)
    body = path.read_text(encoding="utf-8")
    receipt = json.loads(body)
    assert receipt["schema"] == SCHEMA
    assert set(receipt) == {"schema", "kind", "header", "systems", *FIELDS}
    assert receipt["kind"] == "dry_run"
    assert receipt["readability"] == "not asked"
    assert str(tmp_path) not in body and tmp_path.as_posix() not in body
    assert Path.home().name not in body and socket.gethostname() not in body
    assert json.loads(write_receipt(tmp_path, readable="no").read_text(encoding="utf-8"))["readability"] == "no"


@pytest.mark.parametrize("provider", ["opencode", "opencode-go"])
def test_prepare_refuses_a_provider_denied_to_the_lead(tmp_path, provider):
    with pytest.raises(UsageError, match="Lead denies provider"):
        prepare(tmp_path, MODEL, f"{provider}/model")
    assert not (tmp_path / "repo").exists()


def test_real_lead_receipt_without_worker_launches(tmp_path):
    engine = prepare(tmp_path, MODEL, LEAD_MODEL)
    directory = runlog.run_dir(engine.aew_root, "lead-test")
    directory.mkdir(parents=True)
    (directory / "label.json").write_text('{"filesystem":"os_readonly_roots"}', encoding="utf-8")
    receipt = json.loads(write_receipt(tmp_path).read_text(encoding="utf-8"))
    assert receipt["kind"] == "real"
    assert receipt["header"]["workers_launched"] == "no worker launched"
    assert receipt["header"]["lead_requested_models"] == {
        "models": "not recorded: no successful Lead request records a requested model",
        "successful_requests_without_recordable_model": 0, "partial": False,
    }
    assert receipt["systems"]["SYS-09"] == "not seen"
    assert receipt["no_wake"]["live_reach"].startswith("not recorded:")
    # No Lead call log: its stops are not recorded, never an empty list that reads as none
    gates = receipt["dead_end_gates"]
    assert gates["recorded_stops"] == gates["recorded_stop_counts"] == "not recorded: the Lead's call log holds no line"


def test_receipt_names_requested_lead_models_with_missing_rows_and_partial_history(tmp_path):
    from aew.harness.containment.relay import RequestLog

    engine = prepare(tmp_path, MODEL, LEAD_MODEL)
    ok = {"at": "2026-01-01T00:00:00Z", "route": "openai", "login": "key", "swap": "swapped",
          "operation": "model", "outcome": "forwarded", "status": 200}
    for run, entries in (
        ("lead-20260101T000000Z-abcdef", [
            {**ok, "model": "model-a"}, {**ok, "model": "alias/model-b"}, {**ok, "model": "model-a"},
            {**ok, "model": "refused-model", "outcome": "refused", "status": None},
            {**ok, "model": "failed-model", "status": 401},
            {**ok, "model": "not-a-model-list-entry", "operation": "models_list"},
            {**ok, "model": "/synthetic/private/path"}, {**ok, "model": None}, ok, {},
        ]),
        ("R-INV-0001-1", [{**ok, "model": "worker-model"}]),
    ):
        directory = runlog.run_dir(engine.aew_root, run)
        directory.mkdir(parents=True)
        write = RequestLog(directory / runlog.RELAY_REQUESTS)
        for entry in entries:
            write(entry)
    header = json.loads(write_receipt(tmp_path).read_text(encoding="utf-8"))["header"]
    assert header["lead_model"] == LEAD_MODEL
    assert header["lead_requested_models"] == {
        "models": ["alias/model-b", "model-a"], "successful_requests_without_recordable_model": 3, "partial": True,
    }


def test_receipt_dead_end_gates_count_the_typed_and_shell_stops_the_call_log_recorded(tmp_path, monkeypatch):
    """The receipt's dead ends include every stop the Lead's call log holds, typed and shell, by code and reason, with
    the Ticket of a typed stop's stage intent; the stage-intent view stays as it was. The log is local telemetry, so a
    value of the wrong shape (a planted path or note) is published as unknown, never as written."""
    from aew.harness import tool_calls

    engine = prepare(tmp_path, MODEL, LEAD_MODEL)
    planted = "/home/someone/private note"
    log = tool_calls.path(engine.aew_root)
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("".join(json.dumps(line) + "\n" for line in (
        {"tool": "status", "ok": True, "session": "LS-a"},
        {"tool": "resolve", "ok": False, "error_code": "VALIDATION_FAILED", "reason": "names_no_scope_module",
         "stage_intent": "SI-0007", "session": "LS-a"},
        {"tool": "resolve", "ok": False, "error_code": "USAGE", "reason": None, "stage_intent": None},
        {"cli_command": "checkpoint", "ingress": "cli", "exit": 0, "error_code": None, "reason": None},
        {"cli_command": "work create", "ingress": "cli", "exit": 4, "error_code": "PERMISSION_DENIED",
         "reason": "lead_session"},
        {"cli_command": "integrate run", "ingress": "cli", "exit": 1, "error_code": None, "reason": None},
        {"tool": planted, "ok": False, "error_code": planted, "reason": planted, "stage_intent": planted},
        {"lookup": "help", "command": "work create"},
    )), encoding="utf-8")
    monkeypatch.setattr("aew.kit.receipt.Engine.stage_intent", lambda self, intent: {
        "subject": {"kind": "unit", "id": "T-0003"}} if intent == "SI-0007" else {})
    body = write_receipt(tmp_path).read_text(encoding="utf-8")
    gates = json.loads(body)["dead_end_gates"]
    assert gates["recorded_gate_refusals"] == []
    assert gates["recorded_stops"] == [
        {"via": "typed", "what": "resolve", "code": "VALIDATION_FAILED", "reason": "names_no_scope_module",
         "ticket": "T-0003"},
        {"via": "typed", "what": "resolve", "code": "USAGE", "reason": None, "ticket": None},
        {"via": "cli", "what": "work create", "code": "PERMISSION_DENIED", "reason": "lead_session", "exit": 4},
        {"via": "cli", "what": "integrate run", "code": None, "reason": None, "exit": 1},
        {"via": "typed", "what": None, "code": None, "reason": None, "ticket": None}]
    assert gates["recorded_stop_counts"] == {
        "typed VALIDATION_FAILED/names_no_scope_module": 1, "typed USAGE": 1,
        "cli PERMISSION_DENIED/lead_session": 1, "cli exit 1": 1, "typed (unknown code)": 1}
    assert planted not in body and "private note" not in body

    def unreadable(_root):
        raise PermissionError("locked")

    monkeypatch.setattr(receipt_module.tool_calls, "read", unreadable)  # a log it cannot read never fails the receipt
    gates = json.loads(write_receipt(tmp_path).read_text(encoding="utf-8"))["dead_end_gates"]
    assert gates["recorded_stops"] == "not recorded: the Lead's call log could not be read"


def test_receipt_reads_persisted_capability_declines(tmp_path, monkeypatch):
    prepare(tmp_path, MODEL, LEAD_MODEL)
    prepared = json.loads((tmp_path / "kit.json").read_text(encoding="utf-8"))["prepared_at"]
    monkeypatch.setattr(receipt_module.capability_store, "read", lambda: {"declined": {
        "recent-tool:linux": {"at": prepared}, "earlier-tool:linux": {"at": "2000-01-01T00:00:00Z"},
    }})
    receipt = json.loads(write_receipt(tmp_path).read_text(encoding="utf-8"))
    assert receipt["systems"]["SYS-09"]["tool_declines_since_prepare"] == ["recent-tool"]


def test_receipt_filters_planted_ticket_paths_after_scope_comparison(tmp_path, monkeypatch):
    engine = prepare(tmp_path, MODEL, LEAD_MODEL)
    monkeypatch.setattr("aew.kit.receipt.Engine.discover", lambda repo: engine)
    monkeypatch.setattr("aew.kit.receipt.socket.gethostname", lambda: "synthetic-host")
    event = {"kind": "work.state", "unit": "ticket", "to": "CANCELLED", "id": "T-0001"}
    monkeypatch.setattr("aew.kit.receipt._records", lambda _engine: [{"op": "work.transition", "events": [event]}])
    changed = ["ledger/has space.py", "outside.py", "/private/absolute.py", "../parent.py", "synthetic-host/file.py"]
    # The receipt reads the effective scope work show derives, never the record's own paths (register E126).
    monkeypatch.setattr(engine, "work_show", lambda _: {
        "record": "---\nscope:\n  paths: []\n---\n", "effective_scope": ["ledger/has space.py"],
        "control": {"integration": {"changed_paths": changed}},
    })
    text = write_receipt(tmp_path).read_text(encoding="utf-8")
    scope = json.loads(text)["scope"]
    assert scope["cancelled_tickets"] == ["T-0001"]
    assert scope["tickets"]["T-0001"] == {
        "scope": {"paths": [], "withheld": 1},
        "changed": {"paths": ["outside.py"], "withheld": 4},
        "outside": {"paths": ["outside.py"], "withheld": 3},
    }
    assert all(path not in text for path in ("/private/absolute.py", "../parent.py", "synthetic-host"))


def _receipt_overlap(tmp_path, first, second):
    runs = [
        {"run": f"R-INV-000{i}-1", "contract": {"role": "implementer", "work_unit": f"T-000{i}"},
         "started_at": start, "ended_at": end}
        for i, (start, end) in enumerate((first, second), 1)
    ]
    systems = receipt_module._system_facts(tmp_path, runs, [], [], None, {}, {}, [])
    return systems["SYS-39"]["overlapping_mutating_runs"]


def test_sys39_counts_runs_overlapping_inside_one_second(tmp_path, monkeypatch):
    clock = iter(datetime(2026, 11, 11, 16, 20, 30, us, tzinfo=UTC) for us in (100, 300, 200, 400))
    monkeypatch.setattr(util, "datetime", SimpleNamespace(now=lambda _: next(clock)))
    first = (util.utc_now_precise(), util.utc_now_precise())
    second = (util.utc_now_precise(), util.utc_now_precise())
    assert _receipt_overlap(tmp_path, first, second) == [["R-INV-0001-1", "R-INV-0002-1"]]


def test_sys39_does_not_count_back_to_back_runs(tmp_path):
    first = ("2026-11-11T16:20:30.100000Z", "2026-11-11T16:20:30.200000Z")
    second = ("2026-11-11T16:20:30.200000Z", "2026-11-11T16:20:30.300000Z")
    assert _receipt_overlap(tmp_path, first, second) == []


def test_sys39_reads_legacy_whole_second_run_records(tmp_path):
    first = ("2026-11-11T16:20:29Z", "2026-11-11T16:20:31Z")
    second = ("2026-11-11T16:20:30.100000Z", "2026-11-11T16:20:30.300000Z")
    assert _receipt_overlap(tmp_path, first, second) == [["R-INV-0001-1", "R-INV-0002-1"]]


def test_sys39_non_overlapping_mutating_runs_do_not_count(tmp_path):
    runs = [
        {"run": f"R-INV-000{i}-1", "contract": {"role": "implementer", "work_unit": f"T-000{i}"},
         "started_at": f"2026-11-11T0{i}:00:00Z", "ended_at": f"2026-11-11T0{i}:30:00Z"}
        for i in (1, 2)
    ]
    systems = receipt_module._system_facts(tmp_path, runs, [], [], None, {}, {}, [])
    assert systems["SYS-39"]["overlapping_mutating_runs"] == []


def test_receipt_reports_the_skills_each_run_loaded_and_says_where_none_was_recorded(tmp_path):
    """A synthetic run record per case: the OpenCode adapter's ``loaded`` and ``skill_other`` (an empty ``loaded`` is
    recorded: none was loaded); an OpenCode run with no whole session read, and a run of another harness, which no
    adapter records, are each "not recorded", with the reason."""
    plan = {"skills": {"requested": ["python-style"], "offered": ["python-style"], "exposed": ["python-style"],
                       "delivered": ["python-style"]}}

    def run(n: int, harness: str, result: dict) -> dict:
        return {"run": f"R-INV-000{n}-1", "harness": harness, "result": result,
                "contract": {"role": "implementer", "work_unit": f"T-000{n}", "extra": plan}}

    runs = [run(1, "opencode", {"loaded": {"python-style": 2}, "skill_other": 1}),
            run(2, "opencode", {"loaded": {}, "skill_other": 0}),
            run(3, "opencode", {"steps": 4}),
            run(4, "fake", {"loaded": None})]
    loaded = receipt_module._system_facts(tmp_path, runs, [], [], None, {}, {}, [])["SYS-22"]["loaded"]
    assert loaded["R-INV-0001-1"] == {"harness": "opencode", "skills": {"python-style": 2}, "other_calls": 1,
                                      "withheld": 0}
    assert loaded["R-INV-0002-1"] == {"harness": "opencode", "skills": {}, "other_calls": 0, "withheld": 0}
    assert loaded["R-INV-0003-1"].startswith("not recorded: the OpenCode adapter")
    assert loaded["R-INV-0004-1"] == ("not recorded: the fake harness adapter records no skill loads "
                                      "(only OpenCode's does)")


def test_windows_main_prints_install_check_first(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "argv", ["kit", "start", str(tmp_path), "--model", MODEL, "--lead-model", LEAD_MODEL])
    monkeypatch.setattr(kit_main, "prepare", lambda *args, **kwargs: None)
    monkeypatch.setattr(kit_main.subprocess, "call", lambda argv: pytest.fail("Windows must not start the Lead"))
    assert kit_main.main() == 0
    output = capsys.readouterr().out
    assert output.startswith("Windows: UNQUALIFIED")
    assert OPENING_REQUEST not in output


@pytest.mark.parametrize(("flag", "typed", "expected"), [("yes", "", "yes"), (None, "n", "no"), (None, "y", "yes")])
def test_main_records_readability(tmp_path, monkeypatch, flag, typed, expected):
    argv = ["kit", "receipt", str(tmp_path)] + (["--readable", flag] if flag else [])
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: typed)
    answers = []
    monkeypatch.setattr(kit_main, "write_receipt", lambda dest, *, readable: answers.append(readable) or dest)
    assert kit_main.main() == 0
    assert answers == [expected]


def _start_on_linux(tmp_path, monkeypatch, *, terminal: bool) -> list[str]:
    events: list[str] = []
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(sys, "argv", ["kit", "start", str(tmp_path), "--model", MODEL, "--lead-model", LEAD_MODEL])
    monkeypatch.setattr(kit_main, "prepare", lambda *args, **kwargs: None)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: terminal)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: terminal)
    monkeypatch.setattr("builtins.input", lambda prompt: events.append(f"input: {prompt}") or "")
    monkeypatch.setattr(kit_main.subprocess, "call", lambda argv: events.append(f"call: {argv}") or 0)
    return events


def test_the_opening_request_is_kept_in_a_file_and_the_lead_waits_for_enter_on_a_terminal(tmp_path, monkeypatch,
                                                                                           capsys):
    """The TUI clears the terminal as it opens: the request is in a file the kit names, beside the command that starts
    the Lead again, and the Lead starts only once the operator has read them."""
    events = _start_on_linux(tmp_path, monkeypatch, terminal=True)
    assert kit_main.main() == 0
    argv = launch_argv(tmp_path, (), LEAD_MODEL)
    assert events == ["input: Press Enter to start the Lead. ", f"call: {argv}"]
    request = tmp_path.resolve() / "opening-request.txt"
    assert request.read_bytes() == (OPENING_REQUEST + "\n").encode()
    output = capsys.readouterr().out
    assert output.startswith(OPENING_REQUEST + "\n")
    assert str(request) in output and f"To start the Lead again: {shlex.join(argv)}" in output
    assert runlog.START_LINES in output and str(tmp_path.resolve() / "repo" / ".aew" / runlog.RUNS_REL) in output


def test_off_a_terminal_the_kit_starts_the_lead_without_waiting(tmp_path, monkeypatch, capsys):
    events = _start_on_linux(tmp_path, monkeypatch, terminal=False)
    assert kit_main.main() == 0
    assert events == [f"call: {launch_argv(tmp_path, (), LEAD_MODEL)}"]
    assert (tmp_path / "opening-request.txt").is_file()


def test_aew_opencodes_start_lines_reach_the_terminal_and_the_lead_sessions_run_directory(tmp_path, monkeypatch,
                                                                                          capsys):
    """What `aew opencode` writes to stderr before its run directory exists, and after, is kept there in
    START_LINES (the weaker route's harness keeps it), every line still reaching the terminal; stderr is the
    terminal's again once the session has ended."""
    root = tmp_path / ".aew"
    session = "lead-20260101T000000Z-abcdef"
    run_dir = runlog.run_dir(root, session)

    def built(self, bridge_dir, child_env):
        run_dir.mkdir(parents=True)
        return SimpleNamespace(label={"session": session}, argv=["opencode"], env={})

    monkeypatch.setattr(lead.lead_broker.WeakerLead, "__call__", built)
    monkeypatch.setattr(lead, "lead_poster", lambda *args, **kwargs: None)
    monkeypatch.setattr(lead, "serve_spec", lambda directory: {"url_file": str(directory / "url")})  # no OpenCode
    weaker = lead.WeakerOpenCode.__new__(lead.WeakerOpenCode)
    weaker.engine = SimpleNamespace(aew_root=root, execution_policy=lambda: ({}, None))

    def started(engine, **kwargs):
        sys.stderr.write("aew opencode: a line before the run directory.\n")
        weaker(None, {})
        sys.stderr.write("aew opencode: a line after it.\n")
        return {"ok": True}

    from aew.cli import commands

    terminal = sys.stderr
    monkeypatch.setattr(lead, "run", started)
    monkeypatch.setattr(commands, "_engine", lambda args: weaker.engine)
    args = SimpleNamespace(acquire=True, session_label=None, keep_seat=False, provider_env=[], opencode_args=[],
                           print_config=False, prompt_token=False)
    assert commands._opencode(args) == {"ok": True}
    lines = "aew opencode: a line before the run directory.\naew opencode: a line after it.\n"
    assert (run_dir / runlog.START_LINES).read_bytes() == lines.encode()
    assert capsys.readouterr().err == lines
    assert sys.stderr is terminal


def test_the_contained_lead_keeps_its_start_lines_in_its_own_run_directory(tmp_path, monkeypatch, capsys):
    """The contained route, the kit's on Linux: once the seat stage makes the session's run directory, the lines kept
    so far are written there, before anything else of the sandbox is built."""
    run_dir = runlog.run_dir(tmp_path / ".aew", "lead-20260101T000000Z-abcdef")

    class Built(Exception):
        pass

    def made(engine):
        run_dir.mkdir(parents=True)
        return run_dir

    def next_step():
        raise Built

    monkeypatch.setattr(lead.lead_broker, "lead_run_dir", made)
    monkeypatch.setattr(lead.lead_broker, "session_ownership", next_step)
    contained = lead.ContainedLead.__new__(lead.ContainedLead)
    contained.engine, contained.stages = SimpleNamespace(aew_root=tmp_path / ".aew"), lead.StartStages()
    with lead.keeping_start_lines():
        sys.stderr.write("aew opencode: contained Lead.\n")
        with pytest.raises(Built):
            contained(None, {})
    assert (run_dir / runlog.START_LINES).read_bytes() == b"aew opencode: contained Lead.\n"


def test_stderr_is_the_terminals_again_when_aew_opencode_is_refused(monkeypatch, capsys):
    """A start refused part way (no credential, a held seat, a failed self-test) leaves stderr as it found it."""
    from aew.cli import commands
    from aew.errors import UsageError

    def refused(engine, **kwargs):
        sys.stderr.write("aew opencode: a start line.\n")
        raise UsageError("synthetic refusal")

    terminal = sys.stderr
    monkeypatch.setattr(lead, "run", refused)
    monkeypatch.setattr(commands, "_engine", lambda args: None)
    args = SimpleNamespace(acquire=True, session_label=None, keep_seat=False, provider_env=[], opencode_args=[],
                           print_config=False, prompt_token=False)
    with pytest.raises(UsageError):
        commands._opencode(args)
    assert sys.stderr is terminal and capsys.readouterr().err == "aew opencode: a start line.\n"


def test_main_refuses_to_run_in_an_agent_session(monkeypatch, capsys):
    monkeypatch.setenv("AEW_AGENT_ENDPOINT", "fixture")
    assert kit_main.main() == 1
    assert capsys.readouterr().err == (
        "Run the seeded kit from the operator's own terminal, outside an AEW agent session.\n"
    )


def test_main_refuses_when_lead_session_check_reports_a_problem(monkeypatch, capsys):
    monkeypatch.delenv("AEW_AGENT_ENDPOINT", raising=False)
    monkeypatch.setattr(kit_main, "lead_session_problem", lambda: "fixture Lead session problem")
    assert kit_main.main() == 1
    assert capsys.readouterr().err == (
        "Run the seeded kit from the operator's own terminal, outside an AEW agent session.\n"
    )
