"""Probe known positive and negative app-server observations using the loopback fake."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path

import fake_codex_probe
import pytest

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "eval/experiments/codex-probe/probe.py"


@pytest.fixture
def probe(monkeypatch):
    spec = importlib.util.spec_from_file_location("probe", SOURCE)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "probe", module)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "provenance", lambda lab: {"commit": "0" * 40, "clean": True,
                                                          "containment_blob": "0" * 40})
    return module


def run(probe, tmp_path, case, *, expected_status=0, layout=False, also=(), **options):
    binary = fake_codex_probe.write_launcher(tmp_path / "bin", **options)
    out = tmp_path / "out"
    from probe_support import provider_name

    parent = {key: value for key, value in os.environ.items() if not provider_name(key) and key != "CODEX_HOME"}
    isolation = probe.Isolation(parent)
    status = probe.run(binary, out, [case, *also], isolation, "scripted test", ROOT / "src", layout=layout)
    case_path = out / "cases" / f"{case}.json"
    reading = json.loads(case_path.read_bytes())
    assert status == expected_status, reading
    return reading, out


@pytest.mark.parametrize("changed", [False, True])
def test_capture_hash_compares_two_homes_and_records_the_wire(probe, tmp_path, changed):
    result, _ = run(probe, tmp_path, "relay.capture", changing_identity=changed, upgrade=changed,
                    content_encoding=changed, extra_operation=changed)
    assert result["x_codex_equal_across_homes"] == {"x-codex-installation-id": not changed}
    first = result["homes"][0]
    assert first["first_tool_types"]
    post = next(item for item in first["operations"] if item["method"] == "POST")
    assert post["upgrade"] == ("websocket" if changed else None)
    assert post["content_encoding"] == ("gzip" if changed else None)
    assert "authorization" in post["header_names"]
    assert any(item["method"] == "GET" for item in first["operations"]) is changed


@pytest.mark.parametrize("retry_count", [0, 2])
def test_the_retry_record_counts_attempts_and_times_failure(probe, tmp_path, retry_count):
    out, _ = run(probe, tmp_path, "lockdown.retries", retry_count=retry_count)
    assert all(v["accepted"] for v in out["switches"].values())
    assert out["turn"]["completed"] == "failed"
    assert out["attempts"] == retry_count + 1
    assert out["elapsed_s"] > 0


def test_strict_config_records_a_rejected_retry_switch(probe, tmp_path):
    out, _ = run(probe, tmp_path, "lockdown.retries", reject_switch="enable_request_compression", expected_status=1)
    assert out["status"] == "NOT MEASURED"
    assert not out["switches"]["enable_request_compression"]["accepted"]
    assert out["switches"]["unbounded_connection_retries"]["accepted"]
    assert out["attempts"] == 0


@pytest.mark.parametrize("refused", [False, True])
def test_second_writer_refusal_requires_a_second_launch(probe, tmp_path, refused):
    result, _ = run(probe, tmp_path, "second_writer", second_writer_refuses=refused, expected_status=int(refused))
    assert result["refused"] is (None if refused else False)
    assert result["exit_code"] == (19 if refused else None)
    assert result["message"] == ("second writer refused" if refused else "")


@pytest.mark.parametrize("deferred", [False, True])
def test_the_first_request_distinguishes_direct_and_deferred_mcp(probe, tmp_path, deferred):
    result, _ = run(probe, tmp_path, "lead.mcp", mcp_deferred=deferred)
    assert result["direct_function"] is not deferred
    assert result["mcp_tools"]["mcp__probe__probe_status"]["defer"] is deferred


@pytest.mark.parametrize("routing,expected", [(None, ["A"]), ("requester", ["B"]), ("both", ["A", "B"])])
def test_routing_keeps_client_identity_and_b_observes_a_turn(probe, tmp_path, routing, expected):
    result, _ = run(probe, tmp_path, "lead.routing", routing=routing)
    assert result["thread_visible_to_b"]
    assert result["b_resume_kept_dynamic_tools"]
    assert result["b_saw_a_turn"]
    assert result["tool_call_delivered_to_a"] == (["A", "B"] if routing == "both" else ["A"])
    assert result["tool_call_delivered_to_b"] == expected


def test_resume_can_drop_a_dynamic_tool_and_hide_a_turn_from_b(probe, tmp_path):
    result, _ = run(probe, tmp_path, "lead.routing", drop_dynamic_on_resume=True, private_notifications=True)
    assert result["b_resume_accepted"] and not result["b_resume_kept_dynamic_tools"]
    assert result["tool_call_delivered_to_b"] == [] and not result["b_saw_a_turn"]


@pytest.mark.parametrize("changed", [False, True])
def test_provider_total_does_not_stand_in_for_the_other_token_fields(probe, tmp_path, changed):
    result, _ = run(probe, tmp_path, "tokens.disjoint", token_recompute=changed)
    total = result["fields"]["totalTokens"]
    assert total["reported"] == (1070 if changed else 1234)
    assert total["reading"] == ("changed" if changed else "passed through")
    assert result["fields"]["reasoningOutputTokens"]["reported"] == 9


@pytest.mark.parametrize("survives", [False, True])
def test_heartbeat_survival_is_read_from_the_workspace_after_each_stop(probe, tmp_path, survives):
    reading, _ = run(probe, tmp_path, "exec.long_lived", heartbeat_survives=survives)
    assert [reading[action]["heartbeat_started"] for action in ("interrupt", "eof", "kill")] == [True] * 3
    assert [reading[action]["heartbeat_survived"] for action in ("interrupt", "eof", "kill")] == [survives] * 3


@pytest.mark.parametrize("survives", [True, False])
def test_a_killed_turn_records_the_home_and_resumes(probe, tmp_path, survives):
    result, _ = run(probe, tmp_path, "kill.mid_turn", heartbeat_survives=survives)
    assert result["held_call_started"] and result["heartbeat_survived"] is survives
    assert any(path.startswith("sessions/") for path in result["home_entries"])
    assert result["resume"]["result"]["thread"]["id"]


@pytest.mark.parametrize("behaviour,expected", [({}, (False, True, True)),
                                                ({"steer_abort": True}, (True, False, False)),
                                                ({"steer_drop_reply": True}, (False, False, True)),
                                                ({"steer_drop_tool": True}, (False, True, False))])
def test_steer_measures_the_call_the_reply_and_the_tool_independently(probe, tmp_path, behaviour, expected):
    result, out = run(probe, tmp_path, "steer", **behaviour)
    assert result["steer"] == "ok" and result["held"]
    assert tuple(result[field] for field in ("held_call_aborted", "held_reply_surfaced",
                                             "held_tool_call_executed")) == expected
    if expected == (False, False, True):
        assert "held tool executed while the held reply text was dropped" in (out / "report.md").read_text()


def test_a_closed_client_request_reaches_the_script_even_through_the_loopback_proxy(probe, tmp_path):
    outcome, _ = run(probe, tmp_path, "steer", steer_abort=True, use_probe_proxy=True)
    assert outcome["held_call_aborted"] is True
    assert outcome["held_reply_surfaced"] is False
    assert outcome["held_tool_call_executed"] is False
    assert (outcome["network"]["loopback_proxy_requests"] > 0) is (sys.platform == "win32")


@pytest.mark.parametrize("keeps_key", [False, True])
def test_a_shell_item_reports_the_default_environment_without_key_values(probe, tmp_path, keeps_key):
    result, _ = run(probe, tmp_path, "exec.environment", shell_keeps_keys=keeps_key)
    assert result["exec_received"] == {"PATH": True, "key_named_variable": keeps_key}


@pytest.mark.parametrize("offered", [True, False])
def test_file_change_records_the_fields_from_both_notifications(probe, tmp_path, offered):
    result, _ = run(probe, tmp_path, "exec.file_change", omit_apply_patch=not offered)
    assert result["file_written"] is (True if offered else None)
    assert [item["method"] for item in result["items"]] == (["item/started", "item/completed"] if offered else [])
    assert all(item["fields"] == ["changes", "id", "status", "type"] for item in result["items"])


def test_a_different_initialize_home_refuses_and_writes_a_record(probe, tmp_path):
    result, _ = run(probe, tmp_path, "tokens.disjoint", expected_status=3, wrong_home=True)
    assert result["status"] == "REFUSED" and result["isolation"]["refused"]
    assert result["isolation"]["reason"] == "initialize did not confirm the case CODEX_HOME"


def test_both_documented_kill_cases_start_their_own_heartbeat(probe, tmp_path):
    first, out = run(probe, tmp_path, "exec.long_lived", also=("kill.mid_turn",))
    second = json.loads((out / "cases/kill.mid_turn.json").read_bytes())
    assert first["kill"]["heartbeat_started"] and second["heartbeat_started"]
    assert second["heartbeat_survived"] is False


@pytest.mark.parametrize(("options", "stage"), [({"exit_at_launch": True}, "initialize"),
                                               ({"no_thread": True}, "thread/start")])
def test_failed_launch_cannot_report_measurements(probe, tmp_path, options, stage):
    first, out = run(probe, tmp_path, "tokens.disjoint", also=("lead.mcp",), expected_status=1, **options)
    second = json.loads((out / "cases/lead.mcp.json").read_bytes())
    assert first["fields"] is None and second["direct_function"] is None
    assert all(entry["status"] == "NOT MEASURED" and stage in entry["error"] for entry in (first, second))
    assert (out / "report.md").read_text(encoding="utf-8").count("NOT MEASURED") == 2


def test_each_case_writes_its_own_record_with_the_probe_blob(probe, tmp_path):
    result, out = run(probe, tmp_path, "tokens.disjoint")
    assert result["probe_blob"] == probe.git_blob(SOURCE)
    assert result["aew"]["commit"] and "os_release" in result
    assert json.loads((out / "record.json").read_bytes())["cases"]["tokens.disjoint"] == result
    manifest = json.loads((out / "manifest.json").read_bytes())
    assert set(manifest) == {"cases/tokens.disjoint.json", "record.json", "report.md"}
    assert all(probe.sha256(out / path) == digest for path, digest in manifest.items())
    assert not any(part in manifest for part in ("logs", "requests"))


@pytest.mark.skipif(sys.platform == "win32", reason="the required AEW layout runs on Linux")
def test_the_required_linux_layout_keeps_a_host_sentinel_and_reaches_the_bridge(probe, tmp_path, monkeypatch):
    from probe_layout import layout_run

    def place_binary(lab, case):
        target = lab.repo / "placed-codex.py"
        target.write_bytes(Path(lab.codex).read_bytes())
        lab.codex = str(target)
        lab.exe = [sys.executable, "-I", lab.codex]
        return layout_run(lab, case)

    import probe_cases

    monkeypatch.setattr(probe_cases, "layout_run", place_binary)
    result, _ = run(probe, tmp_path, "sandbox.a", layout=True)
    assert result["inside_write"] and result["outside_confined"] and result["bridge_reached"]


def test_stop_tree_ends_a_heartbeat_that_outlives_a_tool_call(probe, tmp_path, monkeypatch):
    if sys.platform == "linux":
        from contextlib import contextmanager

        from aew.harness import procs

        @contextmanager
        def tree_only(lab, _case):
            lab.tree = procs.ProcessTree()
            try:
                yield
            finally:
                lab.tree.kill()
                lab.tree = None

        import probe_cases

        # Containment is exercised independently, so the stop proof exercises the real tree on both hosts.
        monkeypatch.setattr(probe_cases, "layout_run", tree_only)
    result, _ = run(probe, tmp_path, "exec.stop_tree", layout=sys.platform == "linux", heartbeat_survives=True)
    assert result["heartbeat_started"] and result["heartbeat_survived"] is False


def test_layer_flags_and_the_platform_specific_system_config_are_reported(probe, tmp_path):
    result, _ = run(probe, tmp_path, "config.layers")
    assert result["flags_in_help"] == {"--ignore-user-config": False, "--ignore-rules": False}
    assert result["ignored"]["status"] == "NOT RUN"
    if sys.platform == "win32":
        assert result["system"]["status"] == "NOT RUN"
        assert result["baseline"]["first_request"]["markers"]["probe-project-doc"]
    else:
        assert "mount" in result["system"]
