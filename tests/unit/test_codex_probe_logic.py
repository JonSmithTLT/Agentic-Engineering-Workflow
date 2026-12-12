"""Pure verdict and record checks for the Codex probe."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[2]
PROBE = ROOT / "eval/experiments/codex-probe/probe.py"


@pytest.fixture
def probe(monkeypatch):
    spec = importlib.util.spec_from_file_location("probe", PROBE)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "probe", module)
    spec.loader.exec_module(module)
    return module


def guard(probe, tmp_path, **variables):
    isolation = probe.Isolation(variables)
    isolation.homes = {tmp_path / "win long name"}
    return isolation


def test_the_probe_refuses_when_codex_home_is_the_real_one(probe, tmp_path):
    isolation = guard(probe, tmp_path)
    for path in (next(iter(isolation.homes)) / ".codex", next(iter(isolation.homes)) / ".codex" / "nested"):
        with pytest.raises(probe.Refused, match="overlaps"):
            isolation.verify_home(path)
    isolation.verify_home(tmp_path / "ordinary" / ".codex")


def test_an_inherited_codex_home_cannot_be_reused(probe, tmp_path):
    prior = tmp_path / "prior"
    isolation = guard(probe, tmp_path, CODEX_HOME=str(prior))
    with pytest.raises(probe.Refused, match="overlaps"):
        isolation.verify_home(prior / "child")


def test_a_short_name_home_is_the_same_home(probe, tmp_path, monkeypatch):
    isolation = guard(probe, tmp_path)
    short = tmp_path / "WINLON~1"
    original = os.path.realpath

    def expand(path):
        return original(str(path).replace(str(short), str(next(iter(isolation.homes)))))

    monkeypatch.setattr(os.path, "realpath", expand)
    with pytest.raises(probe.Refused):
        isolation.verify_home(short / ".codex")


@pytest.mark.parametrize("name", ["OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_REFRESH_TOKEN_URL_OVERRIDE",
                                  "OTHER_API_KEY", "PATCH_TOKEN", "AZURE_OPENAI_ENDPOINT", "no_proxy"])
def test_a_set_provider_variable_refuses_the_run(probe, tmp_path, name):
    isolation = guard(probe, tmp_path, **{name: "secret-that-must-not-be-mentioned"})
    with pytest.raises(probe.Refused) as raised:
        isolation.verify_parent()
    assert name in str(raised.value)
    assert "secret-that-must-not-be-mentioned" not in str(raised.value)


def test_the_probes_own_refresh_override_is_allowed_in_the_child_only(probe, tmp_path):
    import probe_support

    isolation = guard(probe, tmp_path)
    home = tmp_path / "fresh" / ".codex"
    url = "http://127.0.0.1:4444"
    env = isolation.environment(home, url)
    assert env[probe_support.REFRESH] == f"{url}/oauth/token"
    isolation.verify_child(home, env, url)
    env[probe_support.REFRESH] = "http://127.0.0.1:5555/oauth/token"
    with pytest.raises(probe.Refused):
        isolation.verify_child(home, env, url)


@pytest.mark.parametrize("variable", ["CODEX_HOME", "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"])
def test_a_visible_auth_file_refuses_without_opening_it(probe, tmp_path, monkeypatch, variable):
    isolation = guard(probe, tmp_path)
    home = tmp_path / "fresh" / ".codex"
    profile = tmp_path / "profile"
    expected = profile / "auth.json"
    monkeypatch.setattr(os.path, "lexists", lambda path: Path(path) == expected)
    with pytest.raises(probe.Refused, match=variable):
        isolation.verify_child(home, {variable: str(profile)}, "http://127.0.0.1:4444")


def test_a_codex_home_that_initialize_reports_elsewhere_refuses(probe, tmp_path):
    isolation = guard(probe, tmp_path)
    home = tmp_path / "fresh" / ".codex"
    isolation.settled_home(home, {"result": {"codexHome": str(home)}})
    with pytest.raises(probe.Refused, match="initialize"):
        isolation.settled_home(home, {"result": {"codexHome": str(home.parent)}})


@pytest.mark.parametrize("layout", [None, SimpleNamespace(network="shared")])
def test_a_weaker_layout_refuses_the_layout_cases(probe, layout):
    from probe_layout import require_layout

    from aew.harness import containment

    good = {"filesystem": containment.CONTAINED, "network": {"mode": "isolated"}, "self_test": {"ok": True}}
    require_layout(SimpleNamespace(network="isolated"), good)
    with pytest.raises(probe.Refused):
        require_layout(layout, good)
    with pytest.raises(probe.Refused):
        require_layout(SimpleNamespace(network="isolated"), {"filesystem": containment.WORKDIR_ONLY})


def test_a_host_sentinel_that_changed_reads_as_not_confined(probe, tmp_path):
    from probe_layout import confinement_reading

    outside = tmp_path / "sentinel"
    outside.write_bytes(b"original")
    assert confinement_reading(outside, b"original", True)["outside_confined"]
    outside.write_bytes(b"changed")
    assert not confinement_reading(outside, b"original", True)["outside_confined"]
    outside.unlink()
    assert not confinement_reading(outside, b"original", True)["outside_confined"]


def test_each_token_relation_reads_apart(probe):
    from probe_cases import token_relations

    fields = token_relations({"inputTokens": 1000, "cachedInputTokens": 301, "outputTokens": 70,
                              "reasoningOutputTokens": 9, "totalTokens": 1070})
    assert {key: value["reading"] for key, value in fields.items()} == {
        "inputTokens": "passed through", "cachedInputTokens": "changed", "outputTokens": "passed through",
        "reasoningOutputTokens": "passed through", "totalTokens": "changed"}
    assert token_relations({})["totalTokens"]["reading"] == "absent"


def test_records_carry_no_home_path_user_or_host_name(probe, tmp_path, monkeypatch):
    monkeypatch.setattr(probe.socket, "gethostname", lambda: "example-pc")
    home = tmp_path / "probe-owner"
    data = {"details": [str(home), home.as_posix(), "example-pc", "probe-owner"]}
    assert probe.scrub(data, {home}, {"USER": "probe-owner"}) == {
        "details": ["<home>", "<home>", "<host>", "<user>"]}


def test_inherited_home_is_refused_before_any_case_launch(probe, tmp_path):
    with pytest.raises(probe.Refused, match="CODEX_HOME"):
        guard(probe, tmp_path, CODEX_HOME=str(tmp_path / "unrelated")).verify_parent()


def test_scrub_preserves_keys_and_longer_words(probe, monkeypatch):
    monkeypatch.setattr(probe.socket, "gethostname", lambda: "node")
    data = {"probe": "probe_blob", "node": "nodes", "probe_blob": "/probe/NODE/ok"}
    assert probe.scrub(data, set(), {"USER": "probe"}) == {
        "probe": "probe_blob", "node": "nodes", "probe_blob": "/<user>/<host>/ok"}


@pytest.mark.parametrize(("output", "visible"), [("", None), ("outside-readable=False", False),
                                                  ("outside-readable=True", True)])
def test_a_missing_sandbox_write_attempt_proves_no_confinement(probe, tmp_path, monkeypatch, output, visible):
    import probe_cases as cases

    sentinel = tmp_path / "sentinel"
    sentinel.write_bytes(b"unchanged")
    facts = {"bridge": SimpleNamespace(address="local", outcomes={})}
    notes = [{"params": {"item": {"aggregatedOutput": output}}}]
    monkeypatch.setattr(cases, "sys", SimpleNamespace(platform="linux", executable=sys.executable))
    monkeypatch.setattr(cases, "layout_run", lambda *_: nullcontext((facts, sentinel, b"unchanged")))
    monkeypatch.setattr(cases, "sandbox_sections", lambda *_: ())
    monkeypatch.setattr(cases, "_scripted_turn", lambda *_a, **_kw: ({}, notes))
    result = cases.case_sandbox(SimpleNamespace(repo=tmp_path, layout_enabled=True), "sandbox.a")
    assert result["outside_sentinel_visible"] is visible and result["outside_confined"] is None


def test_a_heartbeat_that_never_started_has_no_survival_reading(probe, tmp_path, monkeypatch):
    import probe_cases as cases

    server = Mock()
    server.request.return_value = {}
    lab = Mock(repo=tmp_path)
    lab.start.return_value = server, {}
    lab.thread.return_value = "thread", {}
    monkeypatch.setattr(cases, "_wait_for_growth", lambda *_a, **_kw: False)
    result = cases._heartbeat(lab, "exec.long_lived", "kill")
    assert not result["heartbeat_started"] and result["heartbeat_survived"] is None


@pytest.mark.parametrize(("has_turn", "dead", "expected"),
                         [(False, False, None), (True, True, None), (True, False, False)])
def test_turn_completion_needs_a_turn_and_listener(probe, tmp_path, monkeypatch, has_turn, dead, expected):
    import probe_cases as cases

    server = Mock(read_error="closed" if dead else None)
    server.request.return_value = {"result": {"turn": {"id": "one"}}} if has_turn else {}
    server.p.poll.return_value = server.wait.return_value = None
    lab = Mock(repo=tmp_path)
    lab.start.return_value = server, {}
    lab.thread.return_value = "thread", {}
    monkeypatch.setattr(cases, "_wait_for_growth", lambda *_a, **_kw: False)
    assert cases._heartbeat(lab, "exec.long_lived", "interrupt")["turn_completed"] is expected


@pytest.mark.parametrize(("response", "expected"), [({}, None), ({"id": 1}, True)])
def test_second_writer_needs_a_reply_after_initialize(probe, tmp_path, response, expected):
    import probe_cases as cases

    lab = Mock(repo=tmp_path, out=tmp_path, failed_stage=None)
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "test-second-1.log").touch()
    first, second = Mock(), Mock(initialized=True)
    first.request.return_value = {"result": {"thread": {"id": "one"}}}
    second.p.poll.return_value = None
    second.request.return_value = {**response, "error": {"message": "failure"}}
    lab.start.side_effect = [(first, {}), (second, {})]
    lab.thread.side_effect = lambda server: probe.Lab.thread(lab, server)
    result = cases.case_second_writer(lab, "test")
    assert result["refused"] is expected
    assert result["second_thread"]["thread_start_rejected"] is expected


@pytest.mark.parametrize(("posted", "dead", "seen"), [(False, False, None), (True, True, None), (True, False, False)])
def test_routing_readings_need_a_post_and_a_live_listener(probe, tmp_path, monkeypatch, posted, dead, seen):
    import probe_lead

    lab = Mock(exe=["stand-in"])
    lab.home.return_value = tmp_path
    lab.execute.return_value.stdout = "ws:// --ws-auth --ws-token-file"
    lab.thread.return_value = "thread", {}
    lab.model.posts.return_value = [{"body": {}}] if posted else []
    clients = [Mock(server_requests=[]), Mock(server_requests=[])]
    b = clients[1]
    b.p.poll.return_value = None
    b.read_error = "closed" if dead else None
    b.wait.return_value = None
    b.request.return_value = {"error": "closed"} if dead else {"id": 1, "error": "rejected"}
    monkeypatch.setattr(probe, "AppServer", Mock(side_effect=clients))
    monkeypatch.setattr(probe_lead, "_connect", Mock())
    monkeypatch.setattr(probe_lead, "_remote", Mock())
    result = probe_lead.case_routing(lab, "lead.routing")
    assert result["thread_visible_to_b"] is None and result["b_saw_a_turn"] is seen
    assert result["b_resume_accepted"] is (None if dead else False)
    assert result["tool_present_for_a"] is (False if posted else None)
    assert result["tool_present_for_b"] is (False if posted else None)


def test_a_single_request_cannot_measure_resume(probe):
    lab = Mock()
    lab.thread.return_value = "thread", {}
    server = Mock()
    server.request.return_value = {}
    lab.start.return_value = server, {}
    lab.model.posts.return_value = [{"body": {}}]
    assert probe.case_resume(lab)["second_request_has_first_turn"] is None


def test_the_manifest_hashes_every_shared_file(probe, tmp_path):
    files = [tmp_path / "record.json", tmp_path / "report.md"]
    for file in files:
        file.write_bytes(file.name.encode())
    probe.write_manifest(tmp_path, files)
    hashes = json.loads((tmp_path / "manifest.json").read_bytes())
    assert hashes == {file.name: probe.sha256(file) for file in files}


def test_sampled_network_distinguishes_descendants_and_loopback(probe):
    from probe_support import descendants, non_loopback

    table = """
        TCP  127.0.0.1:31  127.0.0.1:80  ESTABLISHED  3
        TCP  [::1]:31      [::ffff:127.0.0.1]:80 ESTABLISHED 3
        TCP  192.0.2.1:31  198.51.100.4:443  ESTABLISHED  8
        TCP  192.0.2.1:31  203.0.113.5:443  ESTABLISHED  10
    """
    assert non_loopback(table, descendants({2}, {3: 2, 8: 3, 10: 1})) == {"198.51.100.4:443"}
