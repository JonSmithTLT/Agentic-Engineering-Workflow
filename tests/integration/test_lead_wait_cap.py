"""The Lead's wait cap (A-58 CL-04.c, CL-Q16, as the designer tightened them to every route): every wait a Lead makes
returns by its cap, takes its route's step there, and is counted; a relayed read is bounded by the Lead's call in wall
time, and its broker records no receipt for a send after that call may have ended.

One fake-harness run holds on a file the test controls, so a wait on it runs to its cap."""

from __future__ import annotations

import contextlib
import json
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pytest
from aewflow import create_planned_ticket, own_scope, sample_project
from fake_harness import HarnessLab, credential_hits

from aew import errors
from aew.cli import main as cli_main
from aew.cli.work_commands import WAIT_NO_EVIDENCE_EXIT
from aew.engine.api import Engine
from aew.harness import bridge, lead_broker, lead_wait, runlog, tool_calls, wait_binding
from aew.harness import contract as K
from aew.surface import run as surface_run
from aew.surface.context import SurfaceContext

RUN = "R-INV-0001-1"


@pytest.fixture
def lab(tmp_path):
    lab = HarnessLab.create(sample_project(tmp_path), tmp_path)
    yield lab
    lab.cleanup()
    assert not credential_hits(tmp_path), "a credential string was left in a file"


@pytest.fixture
def held(lab, tmp_path):
    """One Ticket assigned and launched, its run holding until ``release`` exists."""
    release = tmp_path / "sync" / "release"
    started = tmp_path / "sync" / "started"
    lab.script(RUN, [{"do": "touch", "path": str(started)}, {"do": "wait_file", "path": str(release), "timeout": 300}])
    wid = create_planned_ticket(lab.project, tmp_path, title="Add op0", scope=own_scope(0))
    lab.lead("work", "assign", wid, "--launch")
    lab.project.lead("work", "transition", wid, "--to", "RUNNING")
    lab.until(started.exists, "wait.condition", what="the run started")
    yield release
    release.touch()
    lab.wait(RUN)


def capped_lines(root: Path) -> list[dict]:
    return [line for line in tool_calls.read(root) if tool_calls.WAIT_CAPPED in line]


# --------------------------------------------------------------------------- the route's step at the cap


def test_a_wait_at_the_cap_where_wakes_post_ends_the_turn_and_states_its_cap(lab, held):
    e = Engine.discover(lab.root)
    out = e.harness_wait(RUN, timeout=0, triggers=True, cap=lead_wait.Cap(60.0, True), lowered_from=600.0)
    assert out["timed_out"] is True
    assert out["cap"] == {"seconds": 60.0, "route": lead_wait.WAKE, "lowered_from": 600.0}
    assert out["next_action"] == K.wake_step([RUN], after_a_start=False)
    assert "end your turn" in out["next_action"] and "what you started" not in out["next_action"]


def test_a_wait_at_the_cap_where_no_wake_posts_waits_again_and_asks_no_operator_line(lab, held):
    e = Engine.discover(lab.root)
    out = e.harness_wait(RUN, timeout=0, triggers=True, cap=lead_wait.Cap(88.0, False))
    assert out["timed_out"] is True and out["cap"] == {"seconds": 88.0, "route": lead_wait.NO_WAKE}
    assert out["next_action"] == K.wait_step([RUN], again=True, tell=False)
    assert "Wait again" in out["next_action"] and "Tell the operator" not in out["next_action"]
    assert not out["next_action"].startswith("end your turn")


def test_a_lowered_wait_whose_run_ends_before_its_cap_still_says_it_was_lowered(lab, held):
    """A return before the cap states it only when the time asked for was lowered: then it says so; otherwise it
    reads as a wait at the operator's terminal does, with no cap."""
    e = Engine.discover(lab.root)
    ends = threading.Timer(0.5, held.touch)  # the run ends during the wait
    ends.start()
    try:
        out = e.harness_wait(RUN, timeout=60, triggers=True, cap=lead_wait.Cap(60.0, True), lowered_from=600.0)
    finally:
        ends.join()
    assert out["timed_out"] is False and out["status"] != "running"
    assert out["cap"] == {"seconds": 60.0, "route": lead_wait.WAKE, "lowered_from": 600.0}
    again = e.harness_wait(RUN, timeout=60, triggers=True, cap=lead_wait.Cap(60.0, True))
    assert again["timed_out"] is False and "cap" not in again


def test_the_route_comes_from_the_one_owner_and_a_project_with_no_posting_broker_is_no_wake(lab, held, monkeypatch):
    """`_wake_posting` decides (CL-04.a): with no broker posting, as in a bare `aew lead session`, the cap is
    `MAX_WAIT_S` with "wait again"; where wakes post it is `lead.wake_route_wait_s`. The typed tool's MCP transport,
    whose call timeout AEW sets, keeps its own bound where no wake posts."""
    e = Engine.discover(lab.root)
    assert e.wakes_reach_lead() is False
    assert lead_wait.cap(e) == lead_wait.Cap(float(wait_binding.MAX_WAIT_S), False)
    assert lead_wait.cap(e, shell=False) is None
    monkeypatch.setattr(type(e), "wakes_reach_lead", lambda self: True)
    assert lead_wait.cap(e) == lead_wait.Cap(60.0, True) == lead_wait.cap(e, shell=False)


# --------------------------------------------------------------------------- the shell's `aew harness wait`


def lab_env(lab, monkeypatch) -> None:
    """The lab's environment in this process, so an in-process command and a child it starts see the lab's harness."""
    for name, value in lab.env.items():
        monkeypatch.setenv(name, value)


def cli_wait(lab, monkeypatch, *args: str) -> dict:
    lab_env(lab, monkeypatch)
    out: list[str] = []
    monkeypatch.setattr(cli_main, "emit", lambda result, as_json=False: out.append(json.dumps(result)))
    assert cli_main.main(["-C", str(lab.root), "harness", "wait", RUN, *args]) == 0
    return json.loads(out[-1])


def waited(monkeypatch) -> list[float]:
    """The time each wait was given; a wait runs at most 5 s here, so a missing bound fails fast."""
    given: list[float] = []
    real = Engine.harness_wait

    def harness_wait(self, runs, **kwargs):
        given.append(kwargs["timeout"])
        return real(self, runs, **{**kwargs, "timeout": min(kwargs["timeout"], 5.0)})

    monkeypatch.setattr(Engine, "harness_wait", harness_wait)
    return given


def test_an_unset_timeout_in_a_lead_session_is_the_cap_and_a_return_at_it_is_counted(lab, held, monkeypatch):
    monkeypatch.setattr(lead_wait, "cap", lambda engine, shell=True: lead_wait.Cap(0.3, True))
    monkeypatch.setenv(lead_broker.ENV_ENDPOINT, "unused")  # an uncontained Lead's shell: run here, not relayed
    given = waited(monkeypatch)
    out = cli_wait(lab, monkeypatch)
    assert given == [0.3]
    assert out["timed_out"] is True and out["cap"] == {"seconds": 0.3, "route": lead_wait.WAKE}
    assert out["next_action"] == K.wake_step([RUN], after_a_start=False)
    [line] = capped_lines(lab.aew_root)
    assert (line[tool_calls.WAIT_CAPPED], line["transport"]) == (lead_wait.WAKE, "shell")


def test_a_finite_timeout_above_the_cap_in_a_lead_session_is_lowered_and_says_so(lab, held, monkeypatch):
    monkeypatch.setattr(lead_wait, "cap", lambda engine, shell=True: lead_wait.Cap(0.3, False))
    monkeypatch.setenv(lead_broker.ENV_ENDPOINT, "unused")
    out = cli_wait(lab, monkeypatch, "--timeout", "600")
    assert out["cap"] == {"seconds": 0.3, "route": lead_wait.NO_WAKE, "lowered_from": 600.0}


@pytest.mark.parametrize("flags", [["--cap", "wake:60.0"], ["--cap", "wake:60.0", "--lowered-from", "600"],
                                   ["--lowered-from", "600"]])
@pytest.mark.parametrize("shell", ["uncontained_lead", "operator"])
def test_the_brokers_own_flags_are_refused_outside_its_relayed_child(lab, held, monkeypatch, capsys, flags, shell):
    """An uncontained Lead's shell and the operator's terminal (store writers) may not type them: on a no-wake route
    a forged wake cap would tell the Lead to end its turn. A contained Lead's shell relays the wait, whose broker
    refuses them (``test_a_relayed_wait_refuses_the_brokers_own_flags_from_its_client``)."""
    lab_env(lab, monkeypatch)
    monkeypatch.delenv("AEW_LEAD_CONTAINED", raising=False)
    if shell == "uncontained_lead":
        monkeypatch.setenv(lead_broker.ENV_ENDPOINT, "unused")
    else:
        monkeypatch.delenv(lead_broker.ENV_ENDPOINT, raising=False)
    given = waited(monkeypatch)
    refused = cli_main.main(["-C", str(lab.root), "harness", "wait", RUN, *flags])
    assert refused == errors.UsageError("x").exit_code and given == []
    assert json.loads(capsys.readouterr().err)["error"]["details"]["reason"] == "relayed_option"
    assert capped_lines(lab.aew_root) == []


def relayed_child(monkeypatch) -> None:
    """This process as the broker's relayed child: the contained Lead's marker, no broker coordinates."""
    monkeypatch.delenv(lead_broker.ENV_ENDPOINT, raising=False)
    monkeypatch.setenv("AEW_LEAD_CONTAINED", "1")


def test_the_relayed_child_never_waits_past_the_cap_it_is_handed(lab, held, monkeypatch, capsys):
    """In the relayed child: a cap past the shell wait's maximum is refused, a timeout past the cap is cut to it, and
    ``--lowered-from`` comes only with ``--cap``."""
    lab_env(lab, monkeypatch)
    relayed_child(monkeypatch)
    refused = cli_main.main(["-C", str(lab.root), "harness", "wait", RUN, "--cap", "no_wake:9999", "--timeout", "9999"])
    assert refused == errors.UsageError("x").exit_code
    assert json.loads(capsys.readouterr().err)["error"]["details"]["reason"] == "wait_timeout"
    alone = cli_main.main(["-C", str(lab.root), "harness", "wait", RUN, "--lowered-from", "600"])
    assert alone == errors.UsageError("x").exit_code
    assert json.loads(capsys.readouterr().err)["error"]["details"]["reason"] == "relayed_option"
    given = waited(monkeypatch)
    out = cli_wait(lab, monkeypatch, "--cap", "no_wake:0.3", "--timeout", "9999")
    assert given == [0.3]
    assert out["timed_out"] is True and out["cap"] == {"seconds": 0.3, "route": lead_wait.NO_WAKE}


def test_the_relayed_child_never_waits_past_its_routes_own_cap(lab, held, monkeypatch):
    """A relayed cap longer than the route's own (a no-wake 88 s on a wake route) is cut to the route's cap, with its
    step: the flag can only shorten a wait."""
    lab_env(lab, monkeypatch)
    relayed_child(monkeypatch)
    monkeypatch.setattr(lead_wait, "cap", lambda engine, shell=True: lead_wait.Cap(0.3, True))
    given = waited(monkeypatch)
    out = cli_wait(lab, monkeypatch, "--cap", f"{lead_wait.NO_WAKE}:{wait_binding.MAX_WAIT_S}",
                   "--timeout", str(wait_binding.MAX_WAIT_S))
    assert given == [0.3]
    assert out["timed_out"] is True and out["cap"] == {"seconds": 0.3, "route": lead_wait.WAKE}
    assert out["next_action"] == K.wake_step([RUN], after_a_start=False)


@pytest.mark.parametrize("flag", [["--cap", "wake:1.0"], ["--lowered-from", "5"]])
def test_a_relayed_wait_refuses_the_brokers_own_flags_from_its_client(lab, monkeypatch, flag):
    lab_env(lab, monkeypatch)
    with pytest.raises(errors.PermissionDenied) as refused:
        lead_broker.run_read(Engine.discover(lab.root), ["harness", "wait", RUN, *flag], str(lab.root),
                             started=time.time())
    assert refused.value.details["reason"] == "relayed_option"


@pytest.mark.parametrize("cap", [[], ["--cap", "no_wake:0.3"]])
@pytest.mark.parametrize("value", ["nan", "inf"])
def test_a_non_finite_timeout_is_refused(lab, monkeypatch, capsys, value, cap):
    lab_env(lab, monkeypatch)
    if cap:
        relayed_child(monkeypatch)  # the --cap branch never resolves: the guard before it refuses
    refused = cli_main.main(["-C", str(lab.root), "harness", "wait", RUN, *cap, "--timeout", value])
    assert refused == errors.UsageError("x").exit_code
    assert json.loads(capsys.readouterr().err)["error"]["details"]["reason"] == "wait_timeout"


def test_an_unset_timeout_at_the_operators_terminal_is_still_600_seconds(lab, monkeypatch):
    for name in (lead_broker.ENV_ENDPOINT, "AEW_LEAD_CONTAINED"):
        monkeypatch.delenv(name, raising=False)
    asked: dict = {}

    def harness_wait(self, runs, **kwargs):
        asked.update(kwargs)
        return {"timed_out": True, "run": runs}

    monkeypatch.setattr(Engine, "harness_wait", harness_wait)
    cli_wait(lab, monkeypatch)
    assert asked["timeout"] == lead_wait.OPERATOR_WAIT_S == 600.0 and asked["cap"] is None


# --------------------------------------------------------------------------- the typed tool


@pytest.mark.parametrize("ingress", ["cli", "mcp"])
def test_the_typed_wait_in_a_lead_session_returns_at_the_cap_where_wakes_post_on_every_transport(
        lab, held, monkeypatch, ingress):
    monkeypatch.setattr(lead_wait, "cap", lambda engine, shell=True: lead_wait.Cap(0.3, True))
    e = Engine.discover(lab.root)
    ctx = SurfaceContext(lead_session={"holds": True, "generation": 1, "session_id": "LS-t"}, generation=1,
                         ingress=ingress)
    result = surface_run.run_tool(e, ctx, "harness_wait", {"runs": [RUN], "timeout_s": 600}, token=None,
                                  serial=contextlib.nullcontext, cancelled=lambda: None)
    out = result["result"]
    assert out["timed_out"] is True and out["cap"] == {"seconds": 0.3, "route": "wake", "lowered_from": 600.0}
    [line] = capped_lines(lab.aew_root)
    assert (line["transport"], line["session"]) == (ingress, "LS-t")


def typed_context(ingress: str) -> SurfaceContext:
    return SurfaceContext(lead_session={"holds": True, "generation": 1, "session_id": "LS-t"}, generation=1,
                          ingress=ingress)


def test_on_a_no_wake_route_the_typed_cli_transport_is_capped_and_mcp_keeps_its_own_bound(lab, held, monkeypatch):
    """The real cap: the CLI transport, carried by a shell call, returns at ``MAX_WAIT_S`` (here, what is left of it
    since its client started); the MCP transport, whose call timeout the Lead's projection sets, waits the time it
    asked for and states no cap."""
    e = Engine.discover(lab.root)
    assert e.wakes_reach_lead() is False
    caps: list = []
    real = Engine.harness_wait

    def harness_wait(self, runs, **kwargs):
        caps.append(kwargs.get("cap"))
        return real(self, runs, **kwargs)

    monkeypatch.setattr(Engine, "harness_wait", harness_wait)

    def checks() -> Callable[[], str | None]:
        """The broker's per-observation hook: a wait given more than several seconds (an observation is at least every
        2 s) is stopped at its sixth check."""
        seen = [0]

        def cancelled() -> str | None:
            seen[0] += 1
            return "the wait outlived the time it was given" if seen[0] > 5 else None
        return cancelled

    cli = surface_run.run_tool(e, typed_context("cli"), "harness_wait", {"runs": [RUN]}, token=None,
                               serial=contextlib.nullcontext, cancelled=checks(),
                               started=time.time() - wait_binding.MAX_WAIT_S + 0.3, told=[])
    assert cli["result"]["timed_out"] is True
    assert cli["result"]["cap"] == {"seconds": float(wait_binding.MAX_WAIT_S), "route": lead_wait.NO_WAKE}
    caps.clear()
    short = surface_run.run_tool(e, typed_context("mcp"), "harness_wait", {"runs": [RUN], "timeout_s": 1},
                                 token=None, serial=contextlib.nullcontext, cancelled=checks())
    assert short["result"]["timed_out"] is True and "cap" not in short["result"]
    # Asked for more than the shell's cap: still no cap, so the wait runs on until the hook stops it.
    long = surface_run.run_tool(e, typed_context("mcp"), "harness_wait", {"runs": [RUN], "timeout_s": 600},
                                token=None, serial=contextlib.nullcontext, cancelled=checks())
    assert long["stopped"]["boundary"] == "stale_authority", long
    assert caps and set(caps) == {None}
    [line] = capped_lines(lab.aew_root)
    assert line["transport"] == "cli"


# --------------------------------------------------------------------------- the relayed read's wall-time bound


def test_a_typed_cli_send_after_its_shell_call_may_have_ended_records_no_receipt_and_leaves_the_wake(lab, held,
                                                                                                    monkeypatch):
    """The typed tool's CLI transport (``aew lead tool``): with the broker's serialization held past the receipt
    deadline, its answer is still sent, but its wait recorded nothing on return and its broker records nothing after
    the send: no end receipt, no returned mark."""
    held.touch()
    lab.wait(RUN)
    lab_env(lab, monkeypatch)
    e = Engine.discover(lab.root)
    directory = runlog.run_dir(lab.aew_root, RUN)
    paths = [directory / name for name in (runlog.RETURNED_FILE, runlog.END_RETURNED_FILE)]
    before = [p.read_bytes() if p.exists() else None for p in paths]
    b = lead_broker.LeadBroker(e, lab.project.token)
    b.server.start()
    started = time.time() - (wait_binding.FOREGROUND_CALL_S - wait_binding.CALL_GRACE_S) + 1.0  # 1 s of it left
    answers: list = []
    try:
        with b.server.serialized():  # the call, and so its send, waits here past the deadline
            caller = threading.Thread(target=lambda: answers.append(bridge.call(
                "lead.tool", {"name": "harness_wait", "arguments": json.dumps({"runs": [RUN]}), "ingress": "cli",
                              "profile": "normal", "started": started},
                endpoint=b.server.address, key=b.server.key_hex)))
            caller.start()
            time.sleep(3.0)
        caller.join(60)
        assert answers and answers[0]["stage_result"]["ok"] is True, answers
        assert answers[0]["stage_result"]["result"]["status"] != "running"
        assert b.server.drain(10)
        assert [p.read_bytes() if p.exists() else None for p in paths] == before
    finally:
        b.close()


def test_a_typed_cli_send_within_its_shell_call_records_the_end_it_returned(lab, held, monkeypatch):
    """The converse: a send in time records what the wait returned, after the send, as the engine would have."""
    held.touch()
    lab.wait(RUN)
    lab_env(lab, monkeypatch)
    e = Engine.discover(lab.root)
    b = lead_broker.LeadBroker(e, lab.project.token)
    b.server.start()
    try:
        answer = bridge.call("lead.tool", {"name": "harness_wait", "arguments": json.dumps({"runs": [RUN]}),
                                           "ingress": "cli", "profile": "normal", "started": time.time()},
                             endpoint=b.server.address, key=b.server.key_hex)
        assert answer["stage_result"]["result"]["status"] != "running"
        assert b.server.drain(10)
        assert (runlog.run_dir(lab.aew_root, RUN) / runlog.END_RETURNED_FILE).exists()
    finally:
        b.close()


def test_a_relayed_wait_at_its_cap_is_counted_once_by_its_broker(lab, held, monkeypatch):
    monkeypatch.setattr(lead_wait, "cap", lambda engine, shell=True: lead_wait.Cap(0.3, True))
    lab_env(lab, monkeypatch)
    e = Engine.discover(lab.root)
    b = lead_broker.LeadBroker(e, lab.project.token)
    b.server.start()
    try:
        answer = bridge.call("lead.read", {"argv": ["harness", "wait", RUN], "cwd": str(lab.root),
                                           "started": time.time()}, endpoint=b.server.address, key=b.server.key_hex)
        assert answer["exit"] == 0, answer
        assert b.server.drain(10)
        out = json.loads(answer["stdout"])
        assert out["timed_out"] is True and out["cap"] == {"seconds": 0.3, "route": lead_wait.WAKE}
        [line] = capped_lines(lab.aew_root)
        assert (line[tool_calls.WAIT_CAPPED], line["transport"], line["session"], line["generation"]) == (
            lead_wait.WAKE, "relayed", b.session_id, b.generation)
    finally:
        b.close()


def test_a_relayed_send_after_the_lead_call_may_have_ended_records_no_receipt_and_leaves_the_wake(lab, held,
                                                                                                monkeypatch):
    """With the broker's serialization held past the receipt deadline (the client's start plus the foreground call's
    lifetime, less a grace), the relayed wait's answer is still sent, but nothing is recorded as told: no end receipt,
    no returned mark. The run's end is still news, and its wake stays armed."""
    held.touch()
    lab.wait(RUN)
    lab_env(lab, monkeypatch)
    e = Engine.discover(lab.root)
    directory = runlog.run_dir(lab.aew_root, RUN)
    paths = [directory / name for name in (runlog.RETURNED_FILE, runlog.END_RETURNED_FILE)]
    before = [p.read_bytes() if p.exists() else None for p in paths]
    b = lead_broker.LeadBroker(e, lab.project.token)
    b.server.start()
    started = time.time() - (wait_binding.FOREGROUND_CALL_S - wait_binding.CALL_GRACE_S) + 1.0  # 1 s of it left
    answers: list = []
    try:
        with b.server.serialized():  # the send waits here past the deadline
            caller = threading.Thread(target=lambda: answers.append(bridge.call(
                "lead.read", {"argv": ["harness", "wait", RUN], "cwd": str(lab.root), "started": started},
                endpoint=b.server.address, key=b.server.key_hex)))
            caller.start()
            time.sleep(3.0)
        caller.join(60)
        assert answers and answers[0]["exit"] in (0, WAIT_NO_EVIDENCE_EXIT), answers
        assert json.loads(answers[0]["stdout"])["status"] != "running"
        assert b.server.drain(10)
        assert [p.read_bytes() if p.exists() else None for p in paths] == before
    finally:
        b.close()


def test_a_relayed_wait_is_given_only_what_is_left_of_the_cap_since_its_client_started(lab, held, monkeypatch):
    monkeypatch.setattr(lead_wait, "cap", lambda engine, shell=True: lead_wait.Cap(60.0, True))
    lab_env(lab, monkeypatch)
    e = Engine.discover(lab.root)
    seen: list[list[str]] = []
    real = lead_broker.subprocess.Popen

    def popen(argv, **kwargs):
        seen.append(list(argv))
        return real(argv, **kwargs)

    monkeypatch.setattr(lead_broker.subprocess, "Popen", popen)
    answer = lead_broker.run_read(e, ["harness", "wait", RUN, "--timeout", "600"], str(lab.root),
                                  started=time.time() - 59.5)
    assert answer["exit"] == 0, answer
    child = seen[-1]
    given = float(child[len(child) - 1 - child[::-1].index("--timeout") + 1])
    assert 0 < given <= 0.5 and child[child.index("--cap") + 1] == "wake:60.0"
    assert child[child.index("--lowered-from") + 1] == "600.0"
    out = json.loads(answer["stdout"])
    assert out["timed_out"] is True and out["cap"]["lowered_from"] == 600.0 and out["cap"]["route"] == "wake"
    assert out["next_action"] == K.wake_step([RUN], after_a_start=False)


@pytest.mark.parametrize("argv", [["status"], ["resume"], ["harness", "status"]])
def test_a_relayed_read_with_a_receipt_is_bounded_by_the_receipt_deadline_not_the_cap(lab, monkeypatch, argv):
    """A read that is no wait, and records a receipt after the send, runs until that receipt could no longer be
    recorded: a small wait cap does not cut it short."""
    monkeypatch.setattr(lead_wait, "cap", lambda engine, shell=True: lead_wait.Cap(1.0, True))
    lab_env(lab, monkeypatch)
    e = Engine.discover(lab.root)
    monkeypatch.setattr(type(e), "messaging_enabled", lambda self: True)
    bounds: list[float] = []
    real = lead_broker.subprocess.Popen

    class Bounded(real):  # type: ignore[misc, valid-type]
        def communicate(self, input=None, timeout=None):
            bounds.append(timeout)
            return super().communicate(input, timeout)

    monkeypatch.setattr(lead_broker.subprocess, "Popen", Bounded)
    lead_broker.run_read(e, argv, str(lab.root), on_result=lambda result, ns: None, started=time.time() - 30)
    deadline = wait_binding.FOREGROUND_CALL_S - wait_binding.CALL_GRACE_S - 30
    assert bounds and deadline - 1 <= bounds[-1] <= deadline < lead_broker.RELAYED_TIMEOUT_S
