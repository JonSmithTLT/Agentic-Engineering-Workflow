"""tools/harness_qualify's Codex pack against the Codex stand-in (tests/helpers/fake_codex.py): every check runs and
reads what it should, each unsafe reading fails its check, the lockdown switches only names the binary knows, and the
record carries no key. Passing here shows the pack's logic only: the facts it pins come from a run against the real
binary (tests/fixtures/codex/README.md)."""

from __future__ import annotations

import base64
import json
import sys
import tomllib
from pathlib import Path
from typing import Any

import fake_codex
import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "harness_qualify"
if str(TOOL.parent) not in sys.path:
    sys.path.append(str(TOOL.parent))

import harness_qualify as HQ  # noqa: E402
from harness_qualify import codex as CX  # noqa: E402
from harness_qualify import core  # noqa: E402

from aew.harness.harness_capabilities import CODEX  # noqa: E402

BLOCKED = "blocked: run under the Codex stand-in test"


def qualify(tmp_path: Path, only: list[str] | None = None, *, network: str = BLOCKED, **behaviour: Any
            ) -> tuple[Any, ...]:
    """The pack against the stand-in. The plan-login checks run only on a blocked network; the stand-in reaches only
    loopback, so the test says the network is blocked unless it asks otherwise."""
    binary = fake_codex.write_launcher(tmp_path / "bin", **behaviour)
    fixtures = tmp_path / "fixtures"
    fixtures.mkdir(exist_ok=True)
    pack = HQ.pack_for("codex", fixtures)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(CX, "network_state", lambda: network)
        return (*HQ.run(pack, binary, out=tmp_path / "out", fixtures=fixtures, only=only), pack, fixtures)


def status(record: Any) -> dict[str, str]:
    return {c["id"]: c["status"] for c in record.checks if c["status"] != core.SKIPPED}


@pytest.fixture(scope="module")
def full_run(tmp_path_factory: pytest.TempPathFactory) -> tuple[Any, ...]:
    return qualify(tmp_path_factory.mktemp("codex"))


def test_every_codex_check_passes_against_a_stand_in_that_behaves_as_the_probe_read(full_run):
    record, diff, _fixtures, _adopt, pack, _where = full_run
    # a unix socket has no Windows form, so that check is skipped there, and says why
    platform_skips = {"attach.listen_unix"} if sys.platform == "win32" else set()
    assert set(status(record)) == {c.id for c in pack.checks()} - platform_skips
    assert set(status(record).values()) == {core.PASS}, [(c["id"], c["notes"]) for c in record.checks]
    measured = {f for c in pack.checks() if c.id not in platform_skips for f in c.measures}
    assert measured <= set(record.facts), sorted(measured - set(record.facts))
    facts = record.facts
    assert facts["tools.lockdown"]["beyond_allowed"] == []
    assert facts["tools.lockdown"]["request_user_input_offered"] is True
    # The legacy key is derived from the surfaced text, with no HTTP or tool observation.
    held_reply_surfaced = not facts["steer.next_step"]["cancels_in_flight"]
    assert held_reply_surfaced is True
    assert facts["steer.next_step"]["busy_turn_start"] == "steers"
    assert facts["usage.token_usage"]["input_includes_cached"] is True
    assert facts["provider.request"]["compressed"] is False
    assert facts["provider.request"]["websocket_attempts"] == 0
    assert facts["features.list"]["lockdown_unknown"] == ["agent_message_board", "unbounded_connection_retries"]
    assert facts["tools.lockdown"]["skills"] == {"listed": ["skill-creator"], "refused": [], "list_error": False}
    assert facts["tools.request_user_input_switch"]["removes_request_user_input"] is False
    assert facts["login.plan_destination"]["hosts"] == ["chatgpt.com:443"]
    assert facts["login.plan_destination"]["refresh_attempts"] == 0
    plan = facts["login.plan_synthetic"]
    assert plan["route_paths"] == ["POST /backend-api/codex/responses"]
    assert plan["bearer_is_sentinel"] is True and plan["refresh_attempts"] == 1 and plan["side_calls"] == []
    assert plan["side_paths"] == [] and facts["login.plan_destination"]["side_paths"] == []
    assert plan["side_switches_off"] == ["plugins", "remote_plugin", "apps"]


def test_the_steer_pin_keeps_the_pack_fact_and_marks_unmeasured_observations():
    path = ROOT / "tests" / "fixtures" / "codex" / "facts-0.174.0.json"
    pin = json.loads(path.read_bytes())
    legacy = pin["facts"]["steer.next_step"]["cancels_in_flight"]
    assert pin["probe_observations"]["steer.next_step"] == {
        "held_call_aborted": None,
        "held_reply_surfaced": not legacy,
        "held_tool_call_executed": None,
    }


def test_a_codex_run_records_no_key_and_no_host_path(full_run, tmp_path):
    record, diff, fixtures, adopt, _pack, _where = full_run
    text = json.dumps(core.document(record, diff, fixtures, adopt), default=str)
    assert CX.SYNTHETIC_KEY not in text and CX.PLAN_SENTINEL not in text
    assert "Bearer" not in text
    facts = json.dumps(record.facts)
    assert str(Path.home()) not in facts
    assert str(_where.parent) not in facts  # the run's own folder, under pytest's tmp
    assert "cwd" not in record.facts["thread.start_reply"]["settled"]


def test_the_fixtures_a_codex_run_writes_are_its_pin_on_the_next_run(full_run, tmp_path):
    record, _diff, _fixtures, _adopt, pack, _where = full_run
    written = core.write_fixtures(pack, record.version, record.facts, tmp_path)
    assert written == [f"facts-{record.version}.json", f"schema-{record.version}.json"]
    version, pinned = pack.pinned(tmp_path)
    assert version == CX.PINNED == record.version
    diff = core.fact_diff(record.facts, pinned)
    assert diff.changed == [] and diff.new == []


@pytest.mark.parametrize(("behaviour", "check", "says"), [
    ({"ignore_lockdown": True}, "tools.lockdown", "offered beyond the lockdown: spawn_agent"),
    ({"inject_as_user": True}, "input.inject_developer", "reached the model as 'user'"),
    ({"never_compact": True}, "compaction.declared_window", "no compaction at the declared window"),
    ({"web_search_builtin": True}, "tools.lockdown", "offered beyond the lockdown: <web_search>"),
    ({"plan_wrong_bearer": True}, "login.plan_synthetic", "a bearer other than the sentinel was sent"),
    ({"plan_side_call": True}, "login.plan_synthetic", "side calls to chatgpt_base_url: GET /backend-api/wham/usage"),
    ({"plan_no_tunnel": True}, "login.plan_destination", "no destination was seen"),
    ({"plan_side_wrong_bearer": True}, "login.plan_synthetic", "a side call sent a bearer other than the sentinel"),
])
def test_each_unsafe_codex_reading_fails_its_check(tmp_path, behaviour, check, says):
    record, *_ = qualify(tmp_path, [check], **behaviour)
    row = next(c for c in record.checks if c["id"] == check)
    assert row["status"] == core.FAIL
    assert any(says in n for n in row["notes"]), row["notes"]


def test_a_default_base_prompt_that_mentions_a_summary_is_never_read_as_a_compaction(tmp_path):
    record, *_ = qualify(tmp_path, ["compaction.declared_window"], summary_in_base=True)
    assert status(record) == {"compaction.declared_window": core.PASS}
    assert record.facts["compaction.declared_window"]["compacts_past_a_larger_window"] is False


def test_a_known_side_call_passes_and_stays_in_the_fact(tmp_path):
    record, *_ = qualify(tmp_path, ["login.plan_synthetic"], plan_settings_read=True)
    assert status(record) == {"login.plan_synthetic": core.PASS}
    assert record.facts["login.plan_synthetic"]["side_paths"] == ["GET /backend-api/wham/settings/user"]
    assert record.facts["login.plan_synthetic"]["side_bearer_is_sentinel"] is True


def test_the_plan_login_checks_never_run_on_a_network_that_is_not_blocked(tmp_path):
    record, *_ = qualify(tmp_path, ["login.plan_destination", "login.plan_synthetic"], network="not blocked: test")
    rows = {c["id"]: c for c in record.checks if c["id"].startswith("login.")}
    assert {r["status"] for r in rows.values()} == {core.SKIPPED}
    assert all(CX.UNBLOCKED in r["notes"] for r in rows.values())
    assert not any(k.startswith("login.") for k in record.facts)


def test_the_request_user_input_switch_is_a_reading_either_way(tmp_path):
    record, *_ = qualify(tmp_path, ["tools.request_user_input_switch"], rui_switch_works=True)
    assert status(record) == {"tools.request_user_input_switch": core.PASS}
    assert record.facts["tools.request_user_input_switch"]["removes_request_user_input"] is True


def test_the_lockdown_switches_off_only_the_feature_names_the_binary_lists():
    text = CX.config_toml("http://127.0.0.1:1/v1", lockdown=("apps", "goals"))
    assert tomllib.loads(text)["web_search"] == "disabled"  # a top-level mode, not a feature
    assert "web_search" not in tomllib.loads(CX.config_toml(None, lockdown=None))
    assert "apps = false" in text and "goals = false" in text
    assert "multi_agent = false" not in text
    assert "[agents]\nenabled = false" in text
    assert "[features]" in CX.config_toml(None, lockdown=None) and "[agents]" not in CX.config_toml(None, lockdown=None)
    listing = "apps          stable   false\nGoals is not a name\n\nmulti_agent   removed  false\n"
    assert CX.features_from(listing) == ["apps", "multi_agent"]


def test_codex_releases_are_stable_tags_with_a_sha256_on_the_linux_package():
    asset = {"name": CX.ASSET, "browser_download_url": "https://example.invalid/c.tar.gz", "digest": "sha256:ab",
             "size": 3}
    feed = [{"tag_name": "rust-v0.175.0-alpha.1", "prerelease": True, "assets": [asset]},
            {"tag_name": "rust-v0.174.0", "assets": [asset]},
            {"tag_name": "rust-v0.173.0", "assets": [{**asset, "digest": None}]}]
    got = CX.parse_releases(json.dumps(feed))
    assert [(r.version, r.digest, r.algorithm) for r in got] == [("0.174.0", "ab", "sha256")]


def test_the_codex_pack_keys_its_checks_by_the_capabilities_codex_declares():
    pack = HQ.pack_for("codex")
    named = {cap for c in pack.checks() for cap in c.capabilities}
    assert named <= set(CODEX), sorted(named - set(CODEX))
    assert set(pack.declared()) == set(CODEX)


def test_the_synthetic_plan_login_is_no_credential_and_carries_only_the_plan_type():
    auth = CX.synthetic_auth()
    tokens = auth["tokens"]
    assert auth["auth_mode"] == "chatgpt" and tokens["refresh_token"] == "" and tokens["account_id"] is None
    assert tokens["access_token"] == CX.PLAN_SENTINEL and tokens["access_token"].count(".") == 0  # not a JWT
    head, claims, _sig = tokens["id_token"].split(".")
    payload = json.loads(base64.urlsafe_b64decode(claims + "=" * (-len(claims) % 4)))
    assert payload == {"https://api.openai.com/auth": {"chatgpt_plan_type": CX.PLAN_TYPE}}


def test_the_pinned_codex_facts_are_the_pinned_version_and_keep_no_key_or_host_path():
    pack = HQ.pack_for("codex")
    version, pinned = pack.pinned(HQ.FIXTURES["codex"])
    assert version == CX.PINNED and pinned, "no pinned Codex facts"
    measured = {f for c in pack.checks() for f in c.measures}
    assert measured == set(pinned), sorted(measured ^ set(pinned))
    text = "".join(p.read_text(encoding="utf-8") for p in HQ.FIXTURES["codex"].glob("*.json"))
    assert CX.SYNTHETIC_KEY not in text and CX.PLAN_SENTINEL not in text and "Bearer" not in text
    assert "/home/" not in text and "/tmp/" not in text
