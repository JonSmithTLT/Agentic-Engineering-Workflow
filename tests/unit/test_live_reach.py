"""The live reach check's verdict over a relay journal: only a full 2xx answer with the leg's login passes."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from aew.harness import runlog

TOOLS = Path(__file__).resolve().parents[2] / "tools"
sys.path.insert(0, str(TOOLS))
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
    ({"ended": "upstream_broken"}, "plan", "openai", "ended upstream_broken"),
])
def test_a_2xx_with_another_login_provider_or_a_broken_stream_fails(tmp_path: Path, fields: dict, login: str,
                                                                    provider: str, says: str) -> None:
    result = verdict(tmp_path, entry(**fields), login=login, provider=provider)
    assert result is not None and result["passed"] is False and says in result["why"]


def test_no_model_call_yet_is_no_verdict(tmp_path: Path) -> None:
    assert verdict(tmp_path, entry(operation="models_list")) is None
    assert journal.judge([], "openai", "key") is None
