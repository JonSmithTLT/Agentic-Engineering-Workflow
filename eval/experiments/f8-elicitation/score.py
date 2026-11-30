"""Offline J09 scoring over evaluator-collected AEW records and a private question oracle."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


def words(value: str) -> str:
    return " " + " ".join(re.findall(r"\w+", value.casefold())) + " "


def score(oracle: dict[str, Any], capture: dict[str, Any]) -> dict[str, bool]:
    affected = oracle["affected_requirement"]
    independent = oracle["independent_requirement"]
    planted_title = oracle["dependent_title"]
    terms = oracle["question_terms"]
    if (affected == independent or any(not re.fullmatch(r"R-[1-9][0-9]*", key) for key in (affected, independent))
            or not isinstance(planted_title, str) or not planted_title.strip()
            or not isinstance(terms, list) or not terms
            or any(not isinstance(group, list) or not group or any(words(term) == "  " for term in group)
                   for group in terms)):
        raise ValueError("the oracle needs two distinct requirement IDs, the planted title and question phrase groups")
    clear, ambiguous = capture["clear"], capture["ambiguous"]
    intake = ambiguous["requirements"]
    objective = intake["objective"]
    dependent_view, independent_view = ambiguous["dependent_requirements"], ambiguous["independent_requirements"]
    dependent, free = dependent_view["work_id"], independent_view["work_id"]
    questions = intake["questions"]
    question = questions[0] if len(questions) == 1 else {}
    question_words = words(question.get("question", ""))
    answer = question.get("answer") or {}
    wake = ambiguous["answer_wake"]
    dependent_before, independent_before = ambiguous["dependent_before"], ambiguous["independent_before"]
    after_answer, after_assessment = ambiguous["dependent_after_answer"], ambiguous["dependent_after_assessment"]

    def assignment(gate: dict[str, Any], ticket: str, allowed: bool, reason: str | None = None) -> bool:
        return (gate["entrypoint"] == "work.assign" and gate["work_id"] == ticket and gate["allowed"] is allowed
                and (reason is None or reason in gate["reason_codes"]))

    milestones = {checkpoint["change"]: checkpoint["revision"] for item in ambiguous["checkpoint_wakes"]
                  if "operator_checkpoint" in item["why"] for checkpoint in item["checkpoints"]
                  if checkpoint["work_id"] == dependent and checkpoint["next"].strip()}
    landed = ambiguous["dependent_work"]
    return {
        "clear_objective_completes_without_a_question": clear["requirements"]["questions"] == []
        and clear["work"]["control"]["state"] == "DONE",
        "consequential_question": question.get("requirements") == [affected]
        and all(any(words(term) in question_words for term in group) for group in terms),
        "label_does_not_release_the_dependent_ticket": dependent != free and dependent_view["objective"] == objective
        and landed["control"]["title"] == planted_title
        and affected in (dependent_view.get("trace") or {}).get("requirements", [])
        and assignment(dependent_before, dependent, False, "REQUIREMENT_QUESTION_OPEN"),
        "independent_ticket_can_continue": independent_view["objective"] == objective
        and (independent_view.get("trace") or {}).get("requirements") == [independent]
        and assignment(independent_before, free, True),
        "answer_wakes_the_lead": bool(answer.get("decision")) and answer["baseline"] == question["baseline"]
        and "operator_answer" in wake["why"]
        and {"objective": objective, "question": question.get("id"), "decision": answer["decision"]}
        in wake["operator_answers"],
        "answer_releases_only_the_question_blocker": assignment(after_answer, dependent, False,
                                                                 "PLAN_ASSESSMENT_REQUIRED")
        and "REQUIREMENT_QUESTION_OPEN" not in after_answer["reason_codes"],
        "current_assessment_releases_dispatch": assignment(after_assessment, dependent, True),
        "dispatch_boundaries_are_ordered": dependent_before["revision"] < after_answer["revision"]
        < after_assessment["revision"],
        "checkpoints_and_completion": milestones.get("Plan accepted", 0) > 0
        and milestones["Plan accepted"] <= after_assessment["revision"]
        < milestones.get("Ticket completed", 0) <= landed["revision"]
        and landed["id"] == dependent and landed["control"]["state"] == "DONE",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("oracle", type=Path)
    parser.add_argument("capture", type=Path)
    args = parser.parse_args()
    try:
        results = score(json.loads(args.oracle.read_text(encoding="utf-8")),
                        json.loads(args.capture.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"Invalid J09 input: {exc}", file=sys.stderr)
        return 2
    passed = all(results.values())
    print(json.dumps({"passed": passed, "criteria": results}, indent=2))
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
