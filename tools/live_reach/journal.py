"""Read a run's provider-relay journal for the first model call that the real provider answered, or refused."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from aew.harness import relay_status

# A leg's login as the relay journal names it.
LOGIN_KINDS = {"key": "key", "plan": "oauth"}
EXCERPT_CHARS = 400


def judge(rows: list[tuple[str, dict[str, Any], dict[str, Any]]], provider: str, login: str) -> dict[str, Any] | None:
    """The leg's result from its relay journal rows, in append order, or None while no model call has ended.

    A pass is a model call to ``provider`` that the relay forwarded, that the provider answered 2xx, and whose stream
    ended complete, made with the leg's login kind. The first other model call fails the leg with what the journal
    recorded: one the relay refused, one the provider answered with another status, one whose outcome the relay could
    not tell (a stream broken after its head), and one that used another login or provider. The record keeps its
    status, reason and redacted excerpt, never a credential."""
    kind = LOGIN_KINDS[login]
    for route, row, raw in rows:
        if row["operation"] != "model":
            continue
        seen = {"provider": route, "login": row["login"], "outcome": row["outcome"], "status": row["status"],
                "reason": row["reason"], "ended": raw.get("ended") if isinstance(raw.get("ended"), str) else None}
        if route != provider:
            return {"passed": False, "why": f"the model call went to provider {route}, not {provider}", **seen}
        if row["login"] != kind:
            return {"passed": False, "why": f"the relay used a {row['login']} login, not {kind}", **seen}
        status = row["status"]
        if row["outcome"] == "unknown":
            why = (f"the provider answered {status} but its stream ended {seen['ended']}; the outcome is unknown"
                   if status is not None else
                   f"the relay cannot tell whether the provider answered ({row['reason']})")
            return {"passed": False, "why": why, **seen}
        if row["outcome"] == "forwarded" and status is not None and 200 <= status < 300:
            if seen["ended"] == "complete":
                return {"passed": True, "why": "the provider answered the model call in full", **seen}
            return {"passed": False, "why": f"the provider's 2xx answer ended {seen['ended']}", **seen}
        excerpt = raw.get("excerpt")
        return {"passed": False, "why": "the model call did not reach a 2xx answer", **seen,
                "excerpt": excerpt[:EXCERPT_CHARS] if isinstance(excerpt, str) else None}
    return None


def rows(aew_root: Path, run: str) -> list[tuple[str, dict[str, Any], dict[str, Any]]]:
    """The complete journal rows of one run, through the reader that project status uses."""
    found: list[tuple[str, dict[str, Any], dict[str, Any]]] = []

    def observe(route: str, row: dict[str, Any], raw: dict[str, Any]) -> None:
        if row["run"] == run:
            found.append((route, row, raw))

    relay_status.visit(aew_root, observe)
    return found
