"""F8 requirements revisions and the dependency of a Ticket on open questions."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from typing import Any

from aew.errors import ValidationFailed
from aew.util import sha256_text

REQUIREMENT_ID = re.compile(r"R-[1-9][0-9]*")


def baseline(objective: str, version: int, requirements: Sequence[dict[str, str]]) -> tuple[str, str]:
    """The canonical bytes and digest presented for approval. Order is preserved for review."""
    if not requirements:
        raise ValidationFailed("record at least one requirement")
    seen: set[str] = set()
    for requirement in requirements:
        if not isinstance(requirement, dict) or set(requirement) != {"id", "text", "source"}:
            raise ValidationFailed("each requirement needs an id, text, and source")
        identifier = requirement["id"]
        if not isinstance(identifier, str) or not REQUIREMENT_ID.fullmatch(identifier):
            raise ValidationFailed("requirement IDs use the form R-1", requirement=identifier)
        if identifier in seen:
            raise ValidationFailed(f"requirement {identifier} occurs more than once")
        for field in ("text", "source"):
            if not isinstance(requirement[field], str) or not requirement[field].strip():
                raise ValidationFailed(f"{identifier} needs a non-empty {field}")
        seen.add(identifier)
    revision = {"objective": objective, "version": version, "requirements": list(requirements)}
    text = json.dumps(revision, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    return text, sha256_text(text)


def trace_ids(ids: Sequence[str], available: Sequence[dict[str, str]]) -> list[str]:
    """An explicit trace must name distinct requirements in this objective's current baseline."""
    if not ids or len(ids) != len(set(ids)):
        raise ValidationFailed("name at least one requirement, without duplicates")
    unknown = sorted(set(ids) - {item["id"] for item in available})
    if unknown:
        raise ValidationFailed("the trace names requirements outside the current baseline", requirements=unknown)
    return list(ids)


def item_digests(identifiers: Sequence[str], available: Sequence[dict[str, str]]) -> dict[str, str]:
    """The part of a baseline the Ticket depends on, including approved text and provenance."""
    selected = set(identifiers)
    return {item["id"]: sha256_text(json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
            for item in available if item["id"] in selected}


def open_questions(requirement_ids: Sequence[str], questions: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Questions hold the requirements in the Ticket's trace, independently of any scheduling label."""
    referenced = set(requirement_ids)
    return [question for question in questions
            if question.get("answer") is None and referenced.intersection(question["requirements"])]
