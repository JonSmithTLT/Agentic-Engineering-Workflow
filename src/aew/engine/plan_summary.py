"""The summary of a plan acceptance that AEW posts into the Lead's chat (A-60 PLA-09).

AEW writes it, never the Lead: :func:`render` takes only what the acceptance's own transaction read from committed
records (the unit and its record, the plan revision and its SHA-256, the policy's plan lint, and the assessment that
counts for the revision), and returns the text and its SHA-256. ``plan accept`` renders it once, inside its commit,
and records both with the acceptance: in the decision record's body, on the unit's accepted plan
(``summary_sha256``), and on the commit's ``work.binding`` event. The wake posts the recorded text, so a retried post
or a resumed session shows the same bytes, and nothing re-renders it.

Every value that someone other than AEW wrote (a title, a scope glob, a check name, a finding as the assessor wrote
it) is put on one line, with its control characters replaced, so no value can add a line of its own to the summary.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from aew.util import sha256_text

HEADER = "AEW plan summary"
# The operator's stop: they tell the Lead in chat. AEW records and holds nothing on it.
STOP = "tell the Lead in chat to stop"
RUNNING = "an attempt already running continues: accepting this plan stops none"
REPLANNED = "the attempt under the superseded plan is cancelled, and the next one starts under this plan"
NO_ASSESSMENT = "none recorded for this revision (an assessment is bound to an accepted plan, so it follows acceptance)"
_CONTROL = re.compile(r"[\x00-\x1f\x7f\u0085  ]")


def one_line(value: Any) -> str:
    """``value`` as text on one line: control characters, line breaks included, become spaces, and runs of whitespace
    one space."""
    return " ".join(_CONTROL.sub(" ", str(value)).split())


def _listed(values: Sequence[Any], empty: str = "none") -> str:
    return ", ".join(one_line(v) for v in values) if values else empty


def _assurance(declared: Mapping[str, Sequence[str]] | None) -> str:
    if not declared or not any(declared.values()):
        return "none"
    return "; ".join(f"{one_line(kind)} {_listed(cards)}" for kind, cards in sorted(declared.items()) if cards)


def _finding(finding: Mapping[str, Any]) -> str:
    tags = [one_line(finding.get("severity")), "required" if finding.get("required") else "not required"]
    where = f" at {one_line(finding['location'])}" if finding.get("location") else ""
    return f"{one_line(finding.get('id'))} ({', '.join(tags)}){where}: {one_line(finding.get('summary'))}"


def render(*, work_id: str, unit: Mapping[str, Any], unit_meta: Mapping[str, Any], plan: Mapping[str, Any],
           plan_meta: Mapping[str, Any], effective_class: int, lint: Sequence[Mapping[str, Any]] | None,
           assessment: Mapping[str, Any] | None, replanned: bool, evidence_problems: int = 0) -> dict[str, str]:
    """The summary of accepting ``plan`` (its ``revision`` and ``sha256``) on ``work_id``, and its SHA-256.

    ``unit`` is the unit as control state holds it (its ``kind``, ``title``, Lead-set ``risk_class``), ``unit_meta``
    its record's effective meta (scope and acceptance), ``plan_meta`` the plan record's meta (affected paths and
    declared assurance). ``lint`` is plan lint's findings for a Ticket, None for a parent. ``assessment`` is the sealed
    plan assessment that counts for this revision, or None. ``replanned``: the unit was REPLAN_REQUIRED, so its old
    attempt is cancelled by this acceptance. ``evidence_problems``: how many of the unit's evidence records failed
    their integrity check, so the findings shown may be incomplete."""
    scope = list((unit_meta.get("scope") or {}).get("paths") or [])
    checks = list((unit_meta.get("acceptance") or {}).get("checks") or [])
    lead_class = int(unit.get("risk_class") or 0)
    klass = f"{lead_class} (the Lead's classification)"
    if effective_class != lead_class:
        klass += f"; {effective_class} in effect, from its parents' minimum"
    lines = [
        f"{HEADER}: {one_line(work_id)} ({one_line(unit.get('kind'))}) \"{one_line(unit.get('title'))}\"",
        f"- plan: revision {int(plan['revision'])}, sha256 {one_line(plan['sha256'])}",
        f"- scope: {_listed(scope, 'none declared')}",
        f"- affected paths: {_listed(list(plan_meta.get('affected_paths') or []))}",
        f"- class: {klass}",
        f"- assurance: {_assurance(plan_meta.get('assurance'))}",
        f"- acceptance checks: {_listed(checks, 'none declared')}",
    ]
    if lint is None:
        lines.append("- plan lint: not run (it reads a Ticket's scope and acceptance)")
    else:
        lines.append("- plan lint: " + (_listed([f"{f.get('code')} ({f.get('severity')}): {f.get('message')}"
                                                 for f in lint], "clean")))
    if assessment is None:
        lines.append(f"- assessor findings: {NO_ASSESSMENT}")
    else:
        found = (assessment.get("assessment") or {}).get("findings") or []
        lines.append(f"- assessor findings ({one_line(assessment.get('id'))}): "
                     + _listed([_finding(f) for f in found], "none"))
    if evidence_problems:
        lines.append(f"- evidence integrity: {int(evidence_problems)} record(s) failed their check and are not shown")
    lines.append(f"- running work: {REPLANNED if replanned else RUNNING}")
    lines.append(f"- to stop: {STOP}")
    text = "\n".join(lines)
    return {"text": text, "sha256": sha256_text(text)}


def verified(summary: Mapping[str, Any] | None) -> str | None:
    """A recorded summary's text when its SHA-256 still matches it, else None: a wake never posts bytes its record
    does not vouch for."""
    if not isinstance(summary, Mapping) or not isinstance(summary.get("text"), str):
        return None
    return summary["text"] if sha256_text(summary["text"]) == summary.get("sha256") else None
