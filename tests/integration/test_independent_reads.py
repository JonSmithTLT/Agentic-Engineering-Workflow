"""An independent role's run reads the facts AEW gives it, never another party's account of the same work (register
F35; ADR-0009 amendment of 2026-11-28).

A real supervisor launches a scripted reviewer or verifier in its sandbox, on a unit that holds the implementer's
report and another evaluator's record (and, with messaging on, another evaluator's thread). The run reads its pack (its
first message) and the workspace with the change, runs its checks and reads their logs, and reads and answers its own
thread through its bridge; it cannot open its unit's records or threads. The layout and the self-test's row 7 alone
are in tests/integration/test_containment.py.
"""

from __future__ import annotations

import json
import shutil
import sys

import pytest
from aewflow import SUBTRACT_PATCH, assign, create_planned_ticket, review, sample_project, verify
from fake_harness import HarnessLab
from test_harness_send_when import enable_messaging

from aew.coordination import layout as coordination
from aew.engine.api import Engine
from aew.harness import runlog
from aew.knowledge import evidence as E
from aew.util import dump_yaml

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux") or shutil.which("bwrap") is None,
                                reason="Linux bubblewrap containment (Windows: workdir separation only)")

# The implementer's own account, in its report's claim and body: never in an independent role's reach.
CLAIM = "implemented as the plan said, nothing else to look at"
REASONING = "I chose this design because the reviewer should not need to check the edge cases."


@pytest.fixture
def lab(tmp_path):
    lab = HarnessLab.create(sample_project(tmp_path), tmp_path)
    yield lab
    lab.cleanup()


def implemented(lab: HarnessLab, tmp_path) -> tuple[str, str]:
    """A unit whose implementer has reported, with its own account; returns the unit and the report's file."""
    p = lab.project
    wid = create_planned_ticket(p, tmp_path)
    impl = assign(p, wid)
    impl.write(SUBTRACT_PATCH)
    assert impl.check("unit")["result"] == "pass"
    report = impl.submit("implementation_report", {
        "claim": CLAIM, "result": "pass", "producer": {"model": "scripted", "harness": "pytest"},
        "implementation": {"files_changed": sorted(SUBTRACT_PATCH), "checks_run": ["unit"], "deviations": [],
                           "self_review": {"completed": True, "notes": REASONING}}}, REASONING + "\n")["evidence"]
    p.lead("work", "transition", wid, "--to", "REVIEW_PENDING")
    return wid, record_file(lab, wid, report)


def record_file(lab: HarnessLab, wid: str, evidence_id: str) -> str:
    return str(E.evidence_dir(lab.aew_root, wid) / f"{evidence_id}.md")


def test_a_reviewers_run_cannot_open_the_implementers_report_or_an_earlier_review_and_gets_its_pack_and_the_diff(
        lab, tmp_path):
    """Its pack, too, when it reads it again: the sandbox shows the run's own stored pack and no other (register
    E368), and `aew context show` of its own invocation prints that pack, the facts AEW selected from the records it
    cannot open among them."""
    wid, report = implemented(lab, tmp_path)
    earlier = record_file(lab, wid, review(lab.project, wid, disposition="changes_required", findings=[
        {"id": "F1", "severity": "major", "summary": "an earlier reviewer's finding", "location": "calc/core.py"}]))
    unit = E.evidence_dir(lab.aew_root, wid)
    lab.script("default", [
        {"do": "read", "path": report},
        {"do": "read", "path": earlier},
        {"do": "shell", "command": f"ls -A {unit}"},
        {"do": "read", "path": "calc/core.py"},  # the workspace, with the change under review
        {"do": "shell", "command": f"ls -A {lab.aew_root / 'local' / 'packs'}"},
        {"do": "aew", "args": ["context", "show", "INV-0003"]},
    ])
    # a second reviewer card while the first review is outstanding: the same work, judged again independently
    launched = lab.lead("invoke", "create", wid, "--card", "security_reviewer", "--launch")
    run = launched["launch"]["run"]
    assert launched["invocation"] == "INV-0003"  # numbered in order: the implementer, the earlier reviewer, this one
    lab.wait(run)
    assert lab.step(run, 0) == {"readable": False, "error": "FileNotFoundError"}
    assert lab.step(run, 1) == {"readable": False, "error": "FileNotFoundError"}
    listed = lab.step(run, 2)
    assert open(listed["stdout_file"], encoding="utf-8").read().split() == ["logs"]
    assert lab.step(run, 3)["readable"] is True and "def subtract" in lab.step(run, 3)["text"]
    prompt = (runlog.run_dir(lab.aew_root, run) / "harness" / "prompt.md").read_text(encoding="utf-8")
    assert "## Implementation facts" in prompt and "## Change under review" in prompt and "+def subtract" in prompt
    assert CLAIM not in prompt and REASONING not in prompt
    assert open(lab.step(run, 4)["stdout_file"], encoding="utf-8").read().split() == ["INV-0003"]
    shown = lab.step(run, 5)
    assert shown["exit"] == 0, shown
    facts = next(line for line in shown["stdout"].splitlines() if line.startswith("- Files changed: "))
    assert "## Implementation facts" in shown["stdout"] and "calc/core.py" in facts, facts  # the stored pack's facts
    assert CLAIM not in shown["stdout"] and REASONING not in shown["stdout"]
    assert lab.record(run)["containment"]["self_test"]["rows"]["7"]["ok"] is True


def test_a_verifiers_run_cannot_open_another_verifications_record_and_reads_its_own_check_log(lab, tmp_path):
    wid, report = implemented(lab, tmp_path)
    p = lab.project
    p.lead("review", "ingest", wid, "--evidence", review(p, wid))
    p.lead("work", "transition", wid, "--to", "VERIFY_PENDING")
    other = record_file(lab, wid, verify(p, wid))  # another verifier's record of the same work
    logs = E.logs_dir(lab.aew_root, wid)
    lab.script("default", [
        {"do": "check", "id": "unit"},
        {"do": "shell", "command": f'cat "$(ls -t {logs}/*.log | head -n 1)" >/dev/null && echo own-log-read'},
        {"do": "read", "path": other},
        {"do": "read", "path": report},
    ])
    # a second verifier card while the first verification is outstanding: the same work, verified again
    (lab.aew_root / "roles").mkdir(exist_ok=True)
    (lab.aew_root / "roles" / "second_verifier.yaml").write_text(dump_yaml({
        "schema": "aew/role/v1", "role": "second_verifier", "display_name": "Second Verifier", "version": 1,
        "extends": "verifier", "purpose": "Verify the same work again.",
        "required_capabilities": ["targeted_test_execution"], "outputs": ["verification"]}), encoding="utf-8")
    run = lab.lead("invoke", "create", wid, "--card", "second_verifier", "--launch")["launch"]["run"]
    lab.wait(run)
    checked = lab.step(run, 0)["stdout_json"]
    assert checked["result"] == "pass" and checked["log"].startswith(str(logs))
    assert open(lab.step(run, 1)["stdout_file"], encoding="utf-8").read().strip() == "own-log-read"
    assert lab.step(run, 2) == {"readable": False, "error": "FileNotFoundError"}
    assert lab.step(run, 3) == {"readable": False, "error": "FileNotFoundError"}
    assert lab.record(run)["containment"]["self_test"]["rows"]["7"]["ok"] is True


def test_a_reviewers_run_cannot_open_its_units_coordination_threads_and_reads_and_answers_its_own_through_its_bridge(
        lab, tmp_path):
    """With messaging on, another evaluator's thread with the Lead is another party's account of the same work: the
    reviewer's sandbox shows its unit's threads' directory empty, and the run still reads and answers its own thread
    through its bridge, which the supervisor serves on the host."""
    enable_messaging(lab)
    wid, _ = implemented(lab, tmp_path)
    p, engine = lab.project, Engine.discover(lab.root)
    earlier = lab.lead("invoke", "create", wid, "--role", "reviewer")["invocation"]  # an earlier reviewer, still active
    engine.message_record_lead(token=p.token, to=earlier, body="Earlier reviewer: is the edge case a blocker?")
    other_thread = lab.aew_root / coordination.thread_rel(wid, earlier)
    assert other_thread.is_file()
    sync = tmp_path / "sync"
    threads = lab.aew_root / coordination.threads_rel(wid)
    lab.script("default", [
        {"do": "touch", "path": str(sync / "ready")},
        {"do": "wait_file", "path": str(sync / "go"), "timeout": 60},
        {"do": "read", "path": str(other_thread)},
        {"do": "shell", "command": f"ls -A {threads}"},
        {"do": "aew", "args": ["message", "read"]},
        {"do": "aew", "args": ["message", "reply", "MSG-INV-0003-1", "--kind", "status", "--file", "-"],
         "stdin": "Reviewing the diff now."},
    ])
    launched = lab.lead("invoke", "create", wid, "--card", "security_reviewer", "--launch")
    own, run = launched["invocation"], launched["launch"]["run"]
    assert own == "INV-0003"  # invocations are numbered in order: the implementer, the earlier reviewer, this one
    lab.until(lambda: (sync / "ready").exists(), "wait.condition", what="reviewer ready")
    engine.message_record_lead(token=p.token, to=own, body="Reviewer: anything blocking?")
    (sync / "go").touch()
    lab.wait(run)
    assert lab.step(run, 2) == {"readable": False, "error": "FileNotFoundError"}
    assert open(lab.step(run, 3)["stdout_file"], encoding="utf-8").read().split() == []
    read = lab.step(run, 4)
    assert read["exit"] == 0, read
    view = json.loads(read["stdout"])
    assert view["thread"] == own and [m["id"] for m in view["messages"]] == [f"MSG-{own}-1"]
    assert lab.step(run, 5)["exit"] == 0, lab.step(run, 5)
    assert engine.message_thread(own)["messages"][-1]["untrusted_text"] == "Reviewing the diff now."
    assert lab.record(run)["containment"]["self_test"]["rows"]["7"]["ok"] is True
