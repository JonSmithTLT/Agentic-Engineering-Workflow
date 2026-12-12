"""The live reach check's verdict over a relay journal: only a full 2xx answer with the leg's login passes."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from aew.harness import runlog

TOOLS = Path(__file__).resolve().parents[2] / "tools"
sys.path.insert(0, str(TOOLS))
from live_reach import __main__ as cli  # noqa: E402
from live_reach import journal  # noqa: E402

LEAD = "lead-20261205T120000Z-abcdef"


def entry(**fields: object) -> dict:
    return {"at": "2026-12-05T12:00:00Z", "route": "openai", "login": "oauth", "swap": "swapped",
            "operation": "model", "outcome": "forwarded", "status": 200, "ended": "complete", **fields}


def verdict(tmp_path: Path, *entries: dict, login: str = "plan", provider: str = "openai") -> dict | None:
    run = tmp_path / ".aew" / runlog.RUNS_REL / LEAD
    run.mkdir(parents=True, exist_ok=True)
    (run / runlog.RELAY_REQUESTS).write_text("".join(json.dumps(e) + "\n" for e in entries), encoding="utf-8")
    return journal.judge(journal.rows(tmp_path / ".aew", LEAD), provider, login)


def test_a_full_2xx_model_answer_with_the_legs_login_passes(tmp_path: Path) -> None:
    result = verdict(tmp_path, entry(operation="models_list"), entry())
    assert result is not None and result["passed"] is True and result["status"] == 200


def test_a_provider_refusal_fails_with_its_status_and_redacted_excerpt(tmp_path: Path) -> None:
    excerpt = '{"error":"rejected_by_access_enforcement"}' + "x" * 1000
    result = verdict(tmp_path, entry(status=401, ended="complete", excerpt=excerpt), entry())
    assert result is not None and result["passed"] is False and result["status"] == 401
    assert result["excerpt"].startswith('{"error":"rejected_by_access_enforcement"}')
    assert len(result["excerpt"]) == journal.EXCERPT_CHARS


def test_a_relay_refusal_never_passes(tmp_path: Path) -> None:
    result = verdict(tmp_path, entry(outcome="refused", status=None, reason="login_expired"))
    assert result is not None and result["passed"] is False and result["reason"] == "login_expired"


@pytest.mark.parametrize(("fields", "login", "provider", "says"), [
    ({"login": "key"}, "plan", "openai", "key login, not oauth"),
    ({}, "key", "openai", "oauth login, not key"),
    ({"route": "anthropic"}, "plan", "openai", "provider anthropic, not openai"),
    ({"ended": "client_gone"}, "plan", "openai", "2xx answer ended client_gone"),
])
def test_a_2xx_with_another_login_provider_or_a_broken_stream_fails(tmp_path: Path, fields: dict, login: str,
                                                                    provider: str, says: str) -> None:
    result = verdict(tmp_path, entry(**fields), login=login, provider=provider)
    assert result is not None and result["passed"] is False and says in result["why"]


def test_a_stream_broken_after_a_2xx_head_fails_as_an_unknown_outcome(tmp_path: Path) -> None:
    """The row the relay writes for it: outcome unknown, reason upstream_outcome_unknown, with the 2xx status."""
    result = verdict(tmp_path, entry(outcome="unknown", reason="upstream_outcome_unknown", ended="upstream_broken"))
    assert result is not None and result["passed"] is False and result["status"] == 200
    assert result["why"] == "the provider answered 200 but its stream ended upstream_broken; the outcome is unknown"


def test_an_unknown_outcome_with_no_status_says_the_relay_cannot_tell(tmp_path: Path) -> None:
    result = verdict(tmp_path, entry(outcome="unknown", status=None, reason="upstream_outcome_unknown", ended=None))
    assert result is not None and result["passed"] is False
    assert "cannot tell whether the provider answered (upstream_outcome_unknown)" in result["why"]


def test_no_model_call_yet_is_no_verdict(tmp_path: Path) -> None:
    assert verdict(tmp_path, entry(operation="models_list")) is None
    assert journal.judge([], "openai", "key") is None


def test_a_run_where_no_leg_ran_never_passes() -> None:
    not_run = {"passed": None, "why": "not run"}
    assert cli.overall({"worker-plan": not_run}) is False
    assert cli.overall({}) is False
    assert cli.overall({"lead-plan": {"passed": True}, "worker-plan": not_run}) is True
    assert cli.overall({"lead-key": {"passed": True}, "worker-key": {"passed": False}}) is False
