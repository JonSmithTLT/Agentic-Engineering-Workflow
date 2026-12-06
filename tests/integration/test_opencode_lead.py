"""`aew opencode`: the Lead's OpenCode TUI as a Lead session (ADR-0009; M3 plan §2.6).

AEW starts the Lead's server with the environment it gives the TUI, and a session's shell gets the server's, so that is
exactly what the Lead's model and its shell commands can see (ADR-0009, amendment 2026-11-08). A fake TUI (the fake
agent behind an `opencode` launcher) records it and acts as the Lead's model would: through `aew`, reaching the Lead
broker. The session's own path here is the one where the Lead runs not contained (Windows); on Linux it runs contained
(tests/integration/test_lead_contained_session.py, STG-05 CS-4).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import pytest
from aewflow import sample_project
from conftest import run_aew
from fake_harness import AGENT, HarnessLab, contains_credential, credential_hits
from notifier import until
from racing_read import read_text_or_none

from aew import skills
from aew.harness import procs
from aew.harness.containment import shim
from aew.harness.opencode import lead, projection
from aew.harness.opencode.capabilities import PROJECT_CONFIG_SWITCHES, TESTED_VERSIONS

SECRET = "sk-provider-secret-must-not-reach-the-lead-model"
LAUNCHER = """import json, pathlib, sys
here = pathlib.Path(__file__).resolve().parent
if sys.argv[1:2] == ["--version"]:
    print("opencode v{version}")
    sys.exit(0)
if sys.argv[1:2] == ["serve"]:  # the Lead's server: it announces an address, and its lease is its stdin
    (here / "serve-argv.json").write_text(json.dumps(sys.argv[1:]))
    print(json.dumps({{"url": "http://127.0.0.1:4100"}}), flush=True)
    sys.stdin.buffer.read()
    sys.exit(0)
import os
for name in ("OPENCODE_PASSWORD", "OPENCODE_SERVER_PASSWORD"):  # the real server removes them (--stdio, measured)
    os.environ.pop(name, None)
(here / "tui-argv.json").write_text(json.dumps(sys.argv[1:]))
# the pinned release's top-level options only, as recorded from it (fake_opencode.tui_refusal)
sys.path.insert(0, {helpers!r})
import fake_opencode
refused = fake_opencode.tui_refusal(sys.argv[1:])
if refused:
    print("ERROR" + chr(10) + "  " + refused, file=sys.stderr)
    sys.exit(1)
sys.argv = ["fake_agent", "--script", str(here / "tui-script.json"), "--transcript", str(here / "tui.jsonl")]
sys.path.insert(0, {helpers!r})
import fake_agent
sys.exit(fake_agent.main())
"""

# Every Lead's provider deny, written out (the designer's ruling of 2026-11-06)
DENY = [{"action": "provider.use", "resource": "opencode", "effect": "deny"},
        {"action": "provider.use", "resource": "opencode-go", "effect": "deny"}]


@pytest.fixture
def lab(tmp_path):
    lab = HarnessLab.create(sample_project(tmp_path), tmp_path, extra_env={"OPENAI_API_KEY": SECRET})
    tui = tmp_path / "tui"
    tui.mkdir()
    launcher = LAUNCHER.format(helpers=str(AGENT.parent), version=TESTED_VERSIONS[0])
    (tui / "opencode.py").write_text(launcher, encoding="utf-8")
    lab.env["AEW_OPENCODE_BIN"] = str(tui / "opencode.py")
    yield lab
    lab.cleanup()
    assert not credential_hits(tmp_path), "a credential string was left in a file"


def run_tui(lab: HarnessLab, steps: list[dict[str, Any]], *args: str):
    tui = Path(lab.env["AEW_OPENCODE_BIN"]).parent
    (tui / "tui-script.json").write_text(json.dumps(steps), encoding="utf-8")
    res = run_aew("-C", str(lab.root), "opencode", *args, env={**lab.env, "AEW_LEAD_TOKEN": lab.project.token},
                  timeout=600)
    lines = (tui / "tui.jsonl").read_text(encoding="utf-8").splitlines() if (tui / "tui.jsonl").exists() else []
    steps_out = {e["i"]: e["result"] for e in map(json.loads, lines)}
    argv = json.loads((tui / "tui-argv.json").read_text()) if (tui / "tui-argv.json").exists() else None
    return res, steps_out, argv


def code(step: dict[str, Any]) -> str | None:
    return ((step.get("stderr_json") or {}).get("error") or {}).get("code")


def guide_of(lab) -> str:
    """The project's Lead guide, as `aew opencode` puts it in the Lead's system text (F16)."""
    from aew.engine.api import Engine
    from aew.surface import lead_text

    return lead_text.guide_for(Engine.discover(lab.root))


# Where the Lead runs not contained (Windows). On Linux it runs contained, on a relayed terminal, and the same
# guarantees are tests/integration/test_lead_contained_session.py's (STG-05 CS-4).
UNCONTAINED_PATH = pytest.mark.skipif(lead.contained_here(), reason="the Lead runs contained on Linux: "
                                      "tests/integration/test_lead_contained_session.py covers this path there")


@UNCONTAINED_PATH
def test_the_lead_tui_gets_a_curated_environment_and_acts_through_the_broker(lab, tmp_path):
    sync = tmp_path / "sync"
    sync.mkdir(exist_ok=True)
    lab.env["OPENCODE_DB"] = str(tmp_path / "no-login.db")  # synthetic: no stored login, never the operator's
    res, steps, argv = run_tui(lab, [
        {"do": "dump_env", "path": str(sync / "env")},
        {"do": "child_env", "path": str(sync / "child"), "shell_path": str(sync / "shell")},
        {"do": "lead", "args": ["checkpoint", "--next", "dispatch T-0001 with --launch"]},
        {"do": "aew", "args": ["lead", "handoff", "offer", ]},
        {"do": "aew", "args": ["resume", "--json"]}])
    assert res.returncode == 0, res.stderr
    out = res.json
    assert (out["exit"], out["seat"], out["opencode"]) == (0, "held by your AEW_LEAD_TOKEN", TESTED_VERSIONS[0])
    assert out["containment"]["filesystem"] == "workdir_separation_only"  # labelled not contained (STG-05 CS-4)
    assert argv == ["--server", "http://127.0.0.1:4100", str(lab.root)]  # the address the server announced
    served = json.loads((Path(lab.env["AEW_OPENCODE_BIN"]).parent / "serve-argv.json").read_text())
    assert served[:2] == ["serve", "--stdio"]  # the form that keeps the password out of the shell's environment
    env = json.loads((sync / "env").read_text())
    for blob in (json.dumps(env), (sync / "child").read_text(), (sync / "shell").read_text()):
        assert SECRET not in blob and not contains_credential(blob)
    assert not {"AEW_LEAD_TOKEN", "AEW_INVOCATION_TOKEN", "OPENAI_API_KEY", "AEW_HARNESS_ADAPTERS",
                "AEW_OPENCODE_BIN"} & set(env)
    assert {"AEW_LEAD_BROKER", "AEW_LEAD_BROKER_KEY"} <= set(env)
    # The Lead's skills (E161): the manifest's list, copied beside the operator's own skills, kept by rules only
    planned = out["containment"]["skills"]
    assert planned["exposed"] == list(skills.lead()) and planned["copy"] == "rules_only"
    [start] = (lab.aew_root / lead.LEAD_SKILLS_DIR).iterdir()  # this start's own folder, beside the Lead's state
    at = lead.lead_skills_at(lab, start.name)
    assert sorted(p.name for p in Path(at.folder).iterdir()) == planned["exposed"]
    assert json.loads(env["OPENCODE_CONFIG_CONTENT"]) == projection.lead_config(  # with the guide (F16)
        guide_of(lab), tools={"placed": False, "tools": []},  # and no tool of AEW's placed: it is not contained
        skills_dir=at, skills_planned=planned, powershell=sys.platform == "win32")  # its shell's form (E367)
    # OpenCode's own providers off in the Lead that is not contained too (the designer's ruling of 2026-11-06)
    assert json.loads(env["OPENCODE_CONFIG_CONTENT"])["experimental"]["policies"] == DENY
    assert [env[n] for n in PROJECT_CONFIG_SWITCHES] == ["1", "1"]  # both names (E35)
    assert steps[2]["exit"] == 0, steps[2]  # a Lead mutation, carried out by the broker
    assert code(steps[3]) == "USAGE"        # a credential-emitting command is refused in the session
    assert steps[4]["stdout_json"]["lead_note"] == "dispatch T-0001 with --launch"
    # No provider passed and none stored: one start line says why the Lead has no model (review of #340, m2).
    said = " ".join(res.stderr.split())
    assert "aew opencode: no provider is configured for the Lead" in said
    assert "(`opencode auth login`)" in said and "`--provider-env NAME`" in said


@UNCONTAINED_PATH
def test_a_provider_key_reaches_the_lead_only_when_passed_explicitly(lab, tmp_path):
    sync = tmp_path / "sync"
    sync.mkdir(exist_ok=True)
    lab.env["OPENCODE_DB"] = str(tmp_path / "no-login.db")  # synthetic: no stored login, never the operator's
    res, _, _ = run_tui(lab, [{"do": "dump_env", "path": str(sync / "env")}], "--provider-env", "OPENAI_API_KEY")
    assert res.returncode == 0, res.stderr
    assert "no provider is configured" not in res.stderr  # a provider was passed (review of #340, m2)
    assert json.loads((sync / "env").read_text())["OPENAI_API_KEY"] == SECRET
    assert "OPENAI_API_KEY passed to the Lead's OpenCode; the Lead model's shell commands can read it" in res.stderr


def test_print_config_starts_nothing_and_shows_no_values(lab):
    res = run_aew("-C", str(lab.root), "opencode", "--print-config",
                  env={**lab.env, "AEW_LEAD_TOKEN": lab.project.token})
    assert res.returncode == 0, res.stderr
    shown = res.json
    # where the Lead runs as it is, what its TUI gets: the line that no tool of AEW's is placed (review of #356, n1)
    placed = None if lead.contained_here() else {"placed": False, "tools": []}
    # the folder a start would copy the Lead's skills to, and the plan it would copy; nothing is copied (E161)
    at = lead.lead_skills_at(lab)
    assert shown["config"] == projection.lead_config(guide_of(lab), tools=placed,
                                                     push_wake=lead.wakes_reach_the_lead({}), skills_dir=at,
                                                     powershell=placed is not None and sys.platform == "win32")
    assert shown["config"]["skills"] == [at.folder] and not Path(at.folder).exists()
    assert shown["config"]["experimental"]["policies"] == DENY  # --print-config shows the provider deny
    assert shown["command"][-3:] == ["--server", shim.SERVER_URL, str(lab.root)]
    system = shown["config"]["agents"][projection.LEAD_AGENT]["system"]
    # the Lead's text up to its wait lines, which a woken Lead does not get (E367)
    assert system.startswith(projection.LEAD_SYSTEM.split(projection.lead_wait_text()[0])[0].rstrip())
    assert "# How work gets done in AEW: the Lead's guide" in system
    assert "OPENAI_API_KEY" not in shown["env_names"] and "AEW_LEAD_BROKER" in shown["env_names"]
    assert SECRET not in res.stdout and lab.project.token not in res.stdout
    assert not (Path(lab.env["AEW_OPENCODE_BIN"]).parent / "tui-argv.json").exists()


@UNCONTAINED_PATH
def test_the_uncontained_lead_runs_with_its_model_configured_and_no_model_argv(lab, tmp_path):
    sync = tmp_path / "sync"
    sync.mkdir(exist_ok=True)
    model = "openai/lead-model"
    res, _, argv = run_tui(lab, [{"do": "dump_env", "path": str(sync / "env")}], "--provider-env", "OPENAI_API_KEY",
                           "--", "--model", model)
    assert res.returncode == 0, res.stderr
    assert argv == ["--server", "http://127.0.0.1:4100", str(lab.root)]  # the fake TUI refuses what 2.2.6 refuses
    config = json.loads(json.loads((sync / "env").read_text())["OPENCODE_CONFIG_CONTENT"])
    assert config["agents"][projection.LEAD_AGENT]["model"] == config["model"] == model


def test_the_lead_model_is_in_its_configuration_and_never_in_the_tui_argv(lab):
    """The pinned TUI refuses a model option (tests/fixtures/opencode/tui-argv-2.2.6.json), so `-- --model` names the
    Lead agent's model in its configuration: as `--print-config` shows it, and as the start's presentation, taken
    after the seat is held, sets it again."""
    model = "openai/lead-model"
    res = run_aew("-C", str(lab.root), "opencode", "--print-config", "--", "--model", model,
                  env={**lab.env, "AEW_LEAD_TOKEN": lab.project.token})
    assert res.returncode == 0, res.stderr
    shown = res.json
    assert shown["config"]["agents"][projection.LEAD_AGENT]["model"] == model
    assert model not in shown["command"] and shown["command"][-3:] == ["--server", shim.SERVER_URL, str(lab.root)]
    from aew.engine.api import Engine

    engine = Engine.discover(lab.root)
    prepared = lead.session_presentation(engine, provider_env=[], model=model)(dict(lab.env), frozenset())
    config = json.loads(prepared["OPENCODE_CONFIG_CONTENT"])
    assert config["agents"][projection.LEAD_AGENT]["model"] == config["model"] == model


@pytest.mark.parametrize("args", [["--", "--server", "http://127.0.0.1:4096"], ["--", "--standalone"],
                                  ["--provider-env", "AEW_LEAD_TOKEN"]],
                         ids=["another-server", "own-server", "aew-variable"])
def test_refused_tui_arguments(lab, args):
    res = run_aew("-C", str(lab.root), "opencode", *args, env={**lab.env, "AEW_LEAD_TOKEN": lab.project.token})
    assert res.returncode != 0 and res.error["code"] == "USAGE", res.stderr
    assert not (Path(lab.env["AEW_OPENCODE_BIN"]).parent / "tui-argv.json").exists()


def test_a_v1_opencode_is_refused_before_anything_starts(lab, tmp_path):
    v1 = tmp_path / "v1.py"
    v1.write_text("import sys\nprint('1.18.32')\n", encoding="utf-8")
    res = run_aew("-C", str(lab.root), "opencode", env={**lab.env, "AEW_OPENCODE_BIN": str(v1),
                                                         "AEW_LEAD_TOKEN": lab.project.token})
    assert res.error["code"] == "HARNESS_INCOMPATIBLE", res.stderr


def test_the_lead_commands_are_what_the_tui_is_given():
    commands = projection.lead_config()["commands"]
    assert sorted(commands) == ["aew-handoff", "aew-next", "aew-resume", "aew-status", "aew-ticket", "aew-usage"]
    assert all(c["agent"] == projection.LEAD_AGENT for c in commands.values())


# G3 H1: a failure here keeps an autopsy (stacks, processes, helper children, files; tests/helpers/autopsy.py).
pytestmark = pytest.mark.autopsy


@UNCONTAINED_PATH
def test_aew_opencode_starts_the_operator_endpoint_and_it_ends_with_the_session(lab, tmp_path):
    """Through the command itself. Its console stays hidden: nothing here asks for a code."""
    lab.env["OPENCODE_DB"] = str(tmp_path / "no-login.db")  # synthetic: no stored login, never the operator's
    lab.env["AEW_OPERATOR_AUTOSTART"] = "on"
    res, _, _ = run_tui(lab, [])
    assert res.returncode == 0, res.stderr
    assert "starting the operator endpoint" in res.stderr and "AEW_OPERATOR_AUTOSTART=off" in res.stderr
    log = lab.root / ".aew" / "local" / "operator" / "endpoint.log"
    pid = until(lambda: re.search(r'"pid": (\d+)', read_text_or_none(log) or ""), "wait.condition", "its start")
    until(lambda: not procs.pid_alive(int(pid.group(1))), "wait.condition", "the endpoint to stop with the session")


def test_print_config_says_a_session_starts_the_endpoint_and_how_to_turn_that_off(lab):
    res = run_aew("-C", str(lab.root), "opencode", "--print-config",
                  env={**lab.env, "AEW_LEAD_TOKEN": lab.project.token})
    assert res.returncode == 0, res.stderr
    assert any("AEW_OPERATOR_AUTOSTART=off" in note for note in res.json["notes"])
