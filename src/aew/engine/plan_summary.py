"""The summaries AEW posts into the Lead's chat about a Ticket's plan (A-60 PLA-09): of each plan acceptance, and of an
assessment that leaves a plan the Lead accepted alone waiting on the operator.

AEW writes them, never the Lead: :func:`render` takes only what the acceptance's own transaction read from committed
records (the unit and its record, the plan revision and its SHA-256, the policy's plan lint, and the assessments that
count for this revision and for the accepted plan it replaces), and returns the text and its SHA-256.
``plan accept`` renders it once, inside its commit. The text is the decision record's body (:func:`body`), and its
SHA-256 is on the commit's ``work.binding`` event (``summary_sha256``). The wake reads
the text from the decision record and posts it only while it matches the event's SHA-256 (:func:`from_body`), so a
retried post or a resumed session shows the same bytes, and nothing re-renders it.

:func:`render_wait` is the other. A worker's submission seals the assessment and commits no control state, so no
commit can carry it: the Lead broker's wake renders it from committed state and the sealed assessment, both fixed
once sealed, so every render of one wait gives the same bytes, and posts each wait once.

Every value that someone other than AEW wrote (a title, a scope glob, a check name, a finding as the assessor wrote
it) is put on one line by the one-line rule the surface shares (``contract.one_line``: control and format characters
removed, line breaks spaced, and a long value cut with a visible ellipsis), so no value can add a line of its own.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from aew.util import sha256_text

HEADER = "AEW plan summary"
WAIT_HEADER = "AEW plan assessment"
# The operator's stop: they tell the Lead in chat. AEW records and holds nothing on it.
STOP = "tell the Lead in chat to stop"
RUNNING = "an attempt already running continues: accepting this plan stops none"
REPLANNED = "the attempt under the superseded plan is cancelled, and the next one starts under this plan"
NO_ASSESSMENT = "none recorded for this revision (an assessment is bound to an accepted plan, so it follows acceptance)"
DIGEST_LINE = "summary sha256: "
ROWS = 4  # a value AEW quotes takes at most this many of the surface's rows
FINDINGS_SHOWN = 5  # an assessment's findings listed in a summary; the rest are counted (the record has them all)


def one_line(value: Any) -> str:
    """``value`` as one line, by the shared one-line rule (``contract.one_line``), at most :data:`ROWS` rows long."""
    from aew.harness.contract import one_line as shared  # local: read only when a summary is rendered

    return shared(value, ROWS)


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


def _findings(assessment: Mapping[str, Any]) -> str:
    """An assessment's findings as the assessor wrote them, each on its own item, after the record's id: the first
    :data:`FINDINGS_SHOWN`, then how many more the record holds."""
    found = (assessment.get("assessment") or {}).get("findings") or []
    listed = _listed([_finding(f) for f in found[:FINDINGS_SHOWN]], "none")
    more = len(found) - FINDINGS_SHOWN
    return f"({one_line(assessment.get('id'))}): " + listed + (f", and {more} more in the record" if more > 0 else "")


def risk_line(assessment: Mapping[str, Any]) -> str:
    risk = (assessment.get("assessment") or {}).get("risk_class") or {}
    g3 = risk.get("requires_g3")
    return (f"minimum class {one_line(risk.get('minimum'))}, requires_g3: "
            f"{'missing' if g3 is None else str(g3).lower()}; reason: {one_line(risk.get('reason') or 'none given')}")


def _sealed(text: str) -> dict[str, str]:
    return {"text": text, "sha256": sha256_text(text)}


def render(*, work_id: str, unit: Mapping[str, Any], unit_meta: Mapping[str, Any], plan: Mapping[str, Any],
           plan_meta: Mapping[str, Any], effective_class: int, lint: Sequence[Mapping[str, Any]] | None,
           assessment: Mapping[str, Any] | None, replanned: bool, evidence_problems: int = 0,
           superseded: Mapping[str, Any] | None = None) -> dict[str, str]:
    """The summary of accepting ``plan`` (its ``revision`` and ``sha256``) on ``work_id``, and its SHA-256.

    ``unit`` is the unit as control state holds it (its ``kind``, ``title``, Lead-set ``risk_class``), ``unit_meta``
    its record's effective meta (scope and acceptance), ``plan_meta`` the plan record's meta (affected paths and
    declared assurance). ``lint`` is plan lint's findings for a Ticket, None for a parent. ``assessment`` is the sealed
    plan assessment that counts for this revision, or None. ``replanned``: the unit was REPLAN_REQUIRED, so its old
    attempt is cancelled by this acceptance. ``superseded``: the assessment that counted for the accepted plan this
    revision replaces, if any, from whichever state the unit accepts it. ``evidence_problems``: how many of the unit's
    evidence records failed their integrity check, so the findings shown may be incomplete."""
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
    lines.append(f"- assessor findings: {NO_ASSESSMENT}" if assessment is None
                 else f"- assessor findings {_findings(assessment)}")
    if superseded is not None:
        revision = (superseded.get("plan_revision") or {}).get("revision")
        lines.append(f"- the superseded revision {one_line(revision)}'s assessment: {risk_line(superseded)}; findings "
                     f"{_findings(superseded)}")
    if evidence_problems:
        lines.append(f"- evidence integrity: {int(evidence_problems)} record(s) failed their check and are not shown")
    lines.append(f"- running work: {REPLANNED if replanned else RUNNING}")
    lines.append(f"- to stop: {STOP}")
    return _sealed("\n".join(lines))


def render_wait(*, work_id: str, unit: Mapping[str, Any], assessment: Mapping[str, Any],
                ask_operator: str) -> dict[str, str]:
    """The checkpoint for an assessment that leaves ``unit``'s plan, which the Lead accepted alone, waiting on the
    operator (``plan_assurance.waits_for_operator``): what was assessed, the risk and the findings as the assessor
    wrote them, and the operator's command that clears the wait (``ask_operator``). Its SHA-256 beside it."""
    plan = unit.get("plan") or {}
    lines = [
        f"{WAIT_HEADER}: {one_line(work_id)} ({one_line(unit.get('kind'))}) \"{one_line(unit.get('title'))}\" "
        "waits on the operator",
        f"- plan: revision {int(plan['accepted'])}, sha256 {one_line(plan['sha256'])}, accepted by the Lead alone",
        f"- assessment: {risk_line(assessment)}",
        f"- assessor findings {_findings(assessment)}",
        f"- waits on: the operator's `{one_line(ask_operator)}` at their own terminal; until then no worker is "
        "dispatched on this plan",
        f"- to stop: {STOP}",
    ]
    return _sealed("\n".join(lines))


def body(summary: Mapping[str, str]) -> str:
    """The decision record's body for a summary: its text, then its SHA-256 on a line of its own."""
    return f"{summary['text']}\n\n{DIGEST_LINE}{summary['sha256']}\n"


def from_body(record_body: str, sha256: Any) -> str | None:
    """The summary text a decision record's body holds (:func:`body`) when it still matches ``sha256``, the digest
    another record (the acceptance's event) carries; else None. Two records, so a body changed after its commit is
    caught; nothing a Lead wrote enters either."""
    text = record_body.strip("\n").rsplit(f"\n\n{DIGEST_LINE}", 1)[0]
    return text if isinstance(sha256, str) and sha256_text(text) == sha256 else None
