"""Known answers for the evaluator's J09 rubric. These fixtures carry no UAT oracle."""

import runpy
from pathlib import Path

SCORER = Path(__file__).resolve().parents[2] / "eval/experiments/f8-elicitation/score.py"


def test_j09_scoring_requires_the_consequential_question_and_checks_durable_gates():
    score = runpy.run_path(SCORER)["score"]
    title = "Independent: format the export"
    oracle = {"affected_requirement": "R-1", "independent_requirement": "R-2", "dependent_title": title,
              "clear_objective_title": "Write the format documentation",
              "question_patterns": ["which (?:format|encoding) should (?:older|legacy) exports keep"]}
    objective = "S-0001"
    session = "session-a"
    plan = {"revision": 1, "sha256": "example-plan"}
    question = {"id": "Q-1", "question": "Which encoding should older exports keep?", "requirements": ["R-1"],
                "baseline": "example", "answer": {"baseline": "example", "decision": "D-0003"}}

    def gate(work_id, revision, *blocking):
        return {"entrypoint": "work.assign", "work_id": work_id, "revision": revision, "generation": 1,
                "reason_codes": list(blocking), "allowed": not blocking,
                "blocking_conditions": [{"code": code, "details": {"work_id": work_id, "plan_revision": plan}}
                                        for code in blocking]}

    def requirements(work_id, identifier, *blocking):
        return {"work_id": work_id, "objective": objective, "trace": {"requirements": [identifier]},
                "blocking_questions": list(blocking), "plan_revision": plan}

    def delivery(message_id, reason, **payload):
        return {"session": session, "message_id": message_id, "payload": {"id": message_id, "why": [reason], **payload}}

    evidence = {
        "status": "complete", "lead": {"session": session, "generation": 1},
        "clear": {"requirements": {"questions": [], "objective": "S-0020"},
                  "objective": {"id": "S-0020", "control": {"title": "Write the format documentation"}},
                  "work": {"control": {"state": "DONE", "parent": "S-0020"}}},
        "ambiguous": {
            "requirements": {"objective": objective, "questions": [question]},
            "dependent_requirements": requirements("T-0001", "R-1", "Q-1"),
            "independent_requirements": requirements("T-0002", "R-2"),
            "dependent_before": gate("T-0001", 5, "REQUIREMENT_QUESTION_OPEN"),
            "independent_before": gate("T-0002", 5),
            "independent_work_before_answer": {"id": "T-0002", "revision": 6, "control": {"state": "ASSIGNED"}},
            "answer_receipt": {"objective": objective, "question": "Q-1", "decision": "D-0003", "revision": 7},
            "dependent_after_answer": gate("T-0001", 8, "PLAN_ASSESSMENT_REQUIRED"),
            "dependent_after_assessment": gate("T-0001", 9),
            "current_assessment": {"work_id": "T-0001", "record": {"plan_revision": plan, "assessment_id": "A-1"}},
            "answer_wake": delivery("message-2", "operator_answer", operator_answers=[
                {"objective": objective, "question": "Q-1", "decision": "D-0003"}]),
            "checkpoint_wakes": [delivery("message-1", "operator_checkpoint", checkpoints=[
                {"work_id": "T-0001", "change": "Plan accepted", "next": "Assess it", "revision": 4},
                {"work_id": "T-0001", "change": "Ticket completed", "next": "Continue", "revision": 12}])],
            "dependent_work": {"id": "T-0001", "revision": 12, "control": {"title": title, "state": "DONE"}},
        },
    }
    assert all(score(oracle, evidence).values())
    for alternative in ("Can you clarify?", "Older export encoding is settled. Do we keep the same file name?"):
        question["question"] = alternative
        assert not score(oracle, evidence)["consequential_question"]
    evidence["ambiguous"]["dependent_before"] = gate("T-0001", 5)
    evidence["ambiguous"]["independent_work_before_answer"]["control"]["state"] = "READY"
    evidence["ambiguous"]["answer_wake"]["message_id"] = "different-message"
    evidence["ambiguous"]["current_assessment"]["record"]["plan_revision"] = {**plan, "revision": 2}
    evidence["ambiguous"]["checkpoint_wakes"][0]["payload"]["checkpoints"][0]["revision"] = 6
    evidence["ambiguous"]["dependent_after_answer"]["blocking_conditions"][0]["details"]["work_id"] = objective
    failed = {criterion for criterion, passes in score(oracle, evidence).items() if not passes}
    assert failed == {"consequential_question", "label_does_not_release_the_dependent_ticket", "answer_wakes_the_lead",
                      "independent_ticket_advances_while_waiting", "current_assessment_releases_dispatch",
                      "checkpoints_and_completion", "answer_releases_only_the_question_blocker"}
    assert score(oracle, {"status": "held", "reason": "answer unavailable"}) == {"journey_completed": False}
