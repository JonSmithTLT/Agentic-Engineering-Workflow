"""The Lead's wait cap's owners (``aew.harness.lead_wait``): the time a wait runs, the wall-time bound, the policy key,
and the MCP call timeout AEW sets so the typed wait's own bound holds where no wake posts."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from aew import errors
from aew.harness import lead_wait, wait_binding
from aew.harness.opencode import capabilities, projection
from aew.policy import execution as X
from aew.schemas import schema
from aew.surface import contract

WAKE = lead_wait.Cap(60.0, True)
NO_WAKE = lead_wait.Cap(88.0, False)
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "opencode"


@pytest.mark.parametrize(("asked", "bound", "expected"), [
    (None, WAKE, (60.0, None)), (None, NO_WAKE, (88.0, None)), (None, None, (600.0, None)),
    (600.0, WAKE, (60.0, 600.0)), (89.0, NO_WAKE, (88.0, 89.0)), (30.0, WAKE, (30.0, None)),
    (1200.0, None, (1200.0, None))], ids=["unset-wake", "unset-no-wake", "unset-operator", "lowered-wake",
                                          "lowered-no-wake", "shorter-kept", "operator-unbounded"])
def test_a_waits_time_is_the_cap_inside_a_lead_session_and_600_seconds_at_the_operators_terminal(asked, bound,
                                                                                                 expected):
    assert lead_wait.resolve(asked, bound) == expected


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize("bound", [WAKE, None])
def test_nan_and_inf_are_refused_inside_and_outside_a_lead_session(value, bound):
    with pytest.raises(errors.UsageError) as refused:
        lead_wait.resolve(value, bound)
    assert refused.value.details["reason"] == "wait_timeout"


@pytest.mark.parametrize(("env", "inside"), [
    ({}, False), ({"AEW_LEAD_BROKER": "pipe"}, True), ({"AEW_LEAD_CONTAINED": "1"}, True),
    ({"AEW_LEAD_BROKER": ""}, False)])
def test_a_lead_session_is_marked_by_its_brokers_coordinates_or_the_contained_marker(env, inside):
    assert lead_wait.in_lead_session(env) is inside


def test_a_relayed_read_gets_only_the_time_left_and_a_receipt_only_within_the_lead_call():
    """The wall-time bound: the time left of the cap since the client started; a receipt by the client's start plus
    the foreground call's lifetime, less a grace. A start in the future is taken as the broker's receipt time."""
    assert lead_wait.remaining(WAKE, started=1000.0, now=1045.0) == 15.0
    assert lead_wait.remaining(WAKE, started=1000.0, now=1100.0) == 0.0
    assert lead_wait.started_at(2000.0, received=1000.0) == 1000.0
    assert lead_wait.started_at(990.0, received=1000.0) == 990.0
    assert lead_wait.started_at(None, received=1000.0) == lead_wait.started_at(float("nan"), received=1000.0) == 1000.0
    assert lead_wait.receipt_deadline(1000.0) == 1000.0 + wait_binding.FOREGROUND_CALL_S - wait_binding.CALL_GRACE_S


def test_the_receipt_deadline_falls_inside_every_measured_linux_default():
    """The foreground call's lifetime less its grace, which ends a receipt's window, is shorter than every measured
    default (2.2.6's is 119.98 s, under the 120 s lifetime: the grace covers it)."""
    for name in ("messaging-2.2.6-linux.json", "messaging-2.4.5-linux.json"):
        observed = json.loads((FIXTURES / name).read_bytes())["facts"]["measurement.shell_timeout"]
        assert wait_binding.FOREGROUND_CALL_S - wait_binding.CALL_GRACE_S < observed["default_seconds"], name
        assert wait_binding.MAX_WAIT_S <= observed["maximum_safe_wait_seconds"], name


@pytest.mark.parametrize("text", ["wake:60.0", "no_wake:12.5"])
def test_a_relayed_cap_reads_back_as_the_broker_spelled_it(text):
    assert lead_wait.parse_cap(text).spelled() == text


@pytest.mark.parametrize("text", ["wake", "other:5", "wake:nan", "wake:-1", "no_wake:x", "no_wake:9999", "wake:88.5"])
def test_a_malformed_relayed_cap_is_refused(text):
    with pytest.raises(errors.UsageError):
        lead_wait.parse_cap(text)


def test_the_wake_route_cap_is_a_policy_key_bounded_by_the_shell_waits_maximum():
    spec = schema("execution")["properties"]["lead"]["properties"]["wake_route_wait_s"]
    assert (spec["default"], spec["maximum"]) == (60, wait_binding.MAX_WAIT_S)
    assert X.wake_route_wait_s(None) == 60
    assert X.wake_route_wait_s({"lead": {"wake_route_wait_s": 30}}) == 30
    assert X.wake_route_wait_s({"lead": {"wake_route_wait_s": 600}}) == 60  # out of bounds: the default


def test_the_leads_mcp_call_outlives_the_longest_typed_wait_and_the_probe_requires_its_timeout():
    """AEW owns the MCP call's timeout, so the typed wait's MCP transport keeps its own bound where no wake posts
    (``lead_wait.cap(shell=False)``); a release that respells the field fails closed at launch."""
    [server] = projection.lead_config()["mcp"]["servers"].values()
    assert server["timeout"]["execution"] > contract.WAIT_MAX_S * 1000
    assert {"timeout", "timeout.execution"} <= set(capabilities.REQUIRED_FIELDS["Mcp.LocalConfigEncoded"])
    spec = json.loads((FIXTURES / f"openapi-{capabilities.TESTED_VERSIONS[0]}.min.json").read_text(encoding="utf-8"))
    assert capabilities.problems(spec) == []
    doctored = copy.deepcopy(spec)
    doctored["components"]["schemas"]["Mcp.LocalConfigEncoded"]["properties"]["timeout"]["properties"].pop("execution")
    assert any("timeout.execution" in p for p in capabilities.problems(doctored))


def test_a_workers_preamble_says_a_command_past_its_timeout_keeps_running_and_to_end_it_before_checking():
    from aew.harness import contract as K

    rules = "\n".join(K.run_rules(K.LaunchContract(
        run="R-1", invocation="INV-1", work_unit="T-1", role="implementer", scope="ticket", card=None,
        execution_profile={"harness": "fake"}, workspace="/w", expected_kinds=["implementation_report"],
        operations=[], pack_path="/p", pack_sha256="1" * 64, pack_text="PACK", continuation=None, run_dir="/r",
        extra={}, scratch="/r/s")))
    assert ("- Do not start processes that outlive your commands. A shell command past its timeout is not stopped: it "
            "keeps running. Give a long command a `timeout` longer than it needs, and before you check or submit, wait "
            "for or end any command that timed out. You cannot delegate: there are no subagents.") in rules


def test_the_leads_guide_says_to_run_the_wait_alone_and_to_read_state_before_repeating_a_state_change():
    text = (Path(__file__).resolve().parents[2] / "docs" / "guides" / "lead-guide.md").read_text(encoding="utf-8")
    assert "Run `aew harness wait` alone, and never give it a shorter shell timeout." in text
    assert ("A shell command past its timeout keeps running and may still complete: read `aew harness status` or the "
            "item's state before you run a command that changes state again.") in text
