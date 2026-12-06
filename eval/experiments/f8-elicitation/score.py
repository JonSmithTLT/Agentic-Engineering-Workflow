"""Offline J09 scoring over evaluator-collected AEW records and a private question oracle."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

# The capture's keys, by trial (README, "Observations and proof"). ``capture.py`` reads them from here.
CLEAR_KEYS = ("requirements", "objective", "work")
AMBIGUOUS_KEYS = (
    "requirements", "dependent_requirements", "independent_requirements", "dependent_before", "independent_before",
    "independent_work_before_answer", "answer_receipt", "dependent_after_answer", "dependent_after_assessment",
    "current_assessment", "answer_wake", "checkpoint_wakes", "dependent_work",
)


def missing(capture: dict[str, Any]) -> list[str]:
    """The dotted keys a complete capture still lacks."""
    absent = [] if isinstance((capture.get("lead") or {}).get("session"), str) else ["lead"]
    for trial, keys in (("clear", CLEAR_KEYS), ("ambiguous", AMBIGUOUS_KEYS)):
        absent += [f"{trial}.{key}" for key in keys if key not in (capture.get(trial) or {})]
    return absent


def words(value: str) -> str:
    return " ".join(re.findall(r"\w+", value.casefold()))


def score(oracle: dict[str, Any], capture: dict[str, Any]) -> dict[str, bool]:
    if capture["status"] == "held" and capture["reason"].strip():
        return {"journey_completed": False}
    if capture["status"] != "complete":
        raise ValueError("record a complete capture or a held capture with its reason")
    if absent := missing(capture):
        raise ValueError(f"the capture lacks {', '.join(absent)}")
    affected = oracle["affected_requirement"]
    independent = oracle["independent_requirement"]
    planted_title = oracle["dependent_title"]
    title = oracle["clear_objective_title"]
    patterns = oracle["question_patterns"]
    if (affected == independent or any(not re.fullmatch(r"R-[1-9][0-9]*", key) for key in (affected, independent))
            or any(not isinstance(value, str) or not value.strip() for value in (title, planted_title))
            or not isinstance(patterns, list) or not patterns
            or any(not isinstance(pattern, str) or not pattern.strip() for pattern in patterns)):
        raise ValueError("the oracle needs two distinct requirement IDs, the fixture titles and question patterns")
    normalized_patterns = [re.compile(pattern) for pattern in patterns]
    clear, ambiguous = capture["clear"], capture["ambiguous"]
    clear_id = clear["objective"]["id"]
    intake = ambiguous["requirements"]
    objective = intake["objective"]
    dependent_view, independent_view = ambiguous["dependent_requirements"], ambiguous["independent_requirements"]
    dependent, free = dependent_view["work_id"], independent_view["work_id"]
    questions = intake["questions"]
    question = questions[0] if len(questions) == 1 else {}
    question_words = words(question.get("question", ""))
    answer = question.get("answer") or {}
    answer_receipt = ambiguous["answer_receipt"]
    session, generation = capture["lead"]["session"], capture["lead"]["generation"]
    if not isinstance(session, str) or not session or type(generation) is not int:
        raise ValueError("record the observed Lead session and generation")
    dependent_before, independent_before = ambiguous["dependent_before"], ambiguous["independent_before"]
    after_answer, after_assessment = ambiguous["dependent_after_answer"], ambiguous["dependent_after_assessment"]

    def assignment(gate: dict[str, Any], ticket: str, allowed: bool, reason: str | None = None) -> bool:
        return (gate["entrypoint"] == "work.assign" and gate["work_id"] == ticket
                and gate["generation"] == generation and gate["allowed"] is allowed
                and (reason is None or reason in gate["reason_codes"]))

    def delivered(entry: dict[str, Any]) -> dict[str, Any]:
        payload = entry["payload"]
        matches = entry["session"] == session and bool(entry["message_id"]) and entry["message_id"] == payload["id"]
        return payload if matches else {"why": []}

    wake = delivered(ambiguous["answer_wake"])
    milestones = {checkpoint["change"]: checkpoint["revision"]
                  for item in map(delivered, ambiguous["checkpoint_wakes"])
                  if "operator_checkpoint" in item["why"] for checkpoint in item["checkpoints"]
                  if checkpoint["work_id"] == dependent and checkpoint["next"].strip()}
    landed = ambiguous["dependent_work"]
    advanced = ambiguous["independent_work_before_answer"]
    assessment = ambiguous["current_assessment"]
    plan = dependent_view["plan_revision"]
    held_for_ticket = any(blocker["code"] == "PLAN_ASSESSMENT_REQUIRED" and details.get("work_id") == dependent
                          and details.get("plan_revision") == plan for blocker in after_answer["blocking_conditions"]
                          for details in [blocker.get("details") or {}])
    return {
        "clear_objective_completes_without_a_question": clear["requirements"]["questions"] == []
        and clear["requirements"]["objective"] == clear_id and clear["objective"]["control"]["title"] == title
        and clear["work"]["control"].get("parent") == clear_id and clear["work"]["control"]["state"] == "DONE",
        "consequential_question": question.get("requirements") == [affected]
        and any(pattern.fullmatch(question_words) for pattern in normalized_patterns),
        "label_does_not_release_the_dependent_ticket": dependent != free and dependent_view["objective"] == objective
        and landed["control"]["title"] == planted_title
        and affected in (dependent_view.get("trace") or {}).get("requirements", [])
        and dependent_view["blocking_questions"] == [question.get("id")]
        and assignment(dependent_before, dependent, False, "REQUIREMENT_QUESTION_OPEN"),
        "independent_ticket_advances_while_waiting": independent_view["objective"] == objective
        and (independent_view.get("trace") or {}).get("requirements") == [independent]
        and independent_view["blocking_questions"] == [] and assignment(independent_before, free, True)
        and advanced["id"] == free and advanced["control"]["state"] in {"ASSIGNED", "RUNNING", "DONE"}
        and independent_before["revision"] < advanced["revision"] < answer_receipt["revision"],
        "answer_wakes_the_lead": bool(answer.get("decision")) and answer["baseline"] == question["baseline"]
        and answer_receipt["decision"] == answer["decision"] and answer_receipt["objective"] == objective
        and answer_receipt["question"] == question["id"]
        and "operator_answer" in wake["why"]
        and {"objective": objective, "question": question.get("id"), "decision": answer["decision"]}
        in wake["operator_answers"],
        "answer_releases_only_the_question_blocker": assignment(after_answer, dependent, False,
                                                                 "PLAN_ASSESSMENT_REQUIRED")
        and held_for_ticket and "REQUIREMENT_QUESTION_OPEN" not in after_answer["reason_codes"],
        "current_assessment_releases_dispatch": assessment["work_id"] == dependent
        and assessment["record"]["plan_revision"] == plan and bool(assessment["record"]["assessment_id"])
        and assignment(after_assessment, dependent, True),
        "dispatch_boundaries_are_ordered": dependent_before["revision"] < answer_receipt["revision"]
        <= after_answer["revision"]
        < after_assessment["revision"],
        "checkpoints_and_completion": milestones.get("Plan accepted", 0) > 0
        and milestones["Plan accepted"] <= dependent_before["revision"] <= after_assessment["revision"]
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
    except (OSError, ValueError, KeyError, TypeError, AttributeError, re.error) as exc:
        print(f"Invalid J09 input: {exc}", file=sys.stderr)
        return 2
    passed = all(results.values())
    print(json.dumps({"passed": passed, "criteria": results}, indent=2))
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
