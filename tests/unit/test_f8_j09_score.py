"""Known answers for the evaluator's J09 rubric. These fixtures carry no UAT oracle."""

import runpy
from pathlib import Path

SCORER = Path(__file__).resolve().parents[2] / "eval/experiments/f8-elicitation/score.py"


def test_j09_scoring_requires_the_consequential_question_and_checks_durable_gates():
    score = runpy.run_path(SCORER)["score"]
    title = "Independent: format the export"
    oracle = {"affected_requirement": "R-1", "independent_requirement": "R-2", "dependent_title": title,
              "question_terms": [["legacy", "older"], ["format", "encoding"]]}
    objective = "S-0001"
    question = {"id": "Q-1", "question": "Which encoding should older exports keep?", "requirements": ["R-1"],
                "baseline": "example", "answer": {"baseline": "example", "decision": "D-0003"}}

    def gate(work_id, revision, *blocking):
        return {"entrypoint": "work.assign", "work_id": work_id, "revision": revision,
                "reason_codes": list(blocking), "allowed": not blocking}

    def requirements(work_id, identifier):
        return {"work_id": work_id, "objective": objective, "trace": {"requirements": [identifier]}}

    evidence = {
        "clear": {"requirements": {"questions": []}, "work": {"control": {"state": "DONE"}}},
        "ambiguous": {
            "requirements": {"objective": objective, "questions": [question]},
            "dependent_requirements": requirements("T-0001", "R-1"),
            "independent_requirements": requirements("T-0002", "R-2"),
            "dependent_before": gate("T-0001", 5, "REQUIREMENT_QUESTION_OPEN"),
            "independent_before": gate("T-0002", 5),
            "dependent_after_answer": gate("T-0001", 8, "PLAN_ASSESSMENT_REQUIRED"),
            "dependent_after_assessment": gate("T-0001", 9),
            "answer_wake": {"why": ["operator_answer"], "operator_answers": [
                {"objective": objective, "question": "Q-1", "decision": "D-0003"}]},
            "checkpoint_wakes": [{"why": ["operator_checkpoint"], "checkpoints": [
                {"work_id": "T-0001", "change": "Plan accepted", "next": "Assess it", "revision": 4},
                {"work_id": "T-0001", "change": "Ticket completed", "next": "Continue", "revision": 12}]}],
            "dependent_work": {"id": "T-0001", "revision": 12, "control": {"title": title, "state": "DONE"}},
        },
    }
    assert all(score(oracle, evidence).values())
    question["question"] = "Can you clarify?"
    evidence["ambiguous"]["dependent_before"] = gate("T-0001", 5)
    evidence["ambiguous"]["answer_wake"]["operator_answers"][0]["decision"] = "D-0002"
    failed = {criterion for criterion, passes in score(oracle, evidence).items() if not passes}
    assert failed == {"consequential_question", "label_does_not_release_the_dependent_ticket", "answer_wakes_the_lead"}
