"""Register E170 (SYS-45): `aew record body <id>` prints a record's body as its author wrote it, for current work and
finished work alike, where `aew history show` answers only for finished work and gives the body as an escaped string
inside JSON.

Through the real CLI. The body is an agent's text: what could steer the reader's terminal is shown, never sent.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from aew.engine.api import Engine
from aew.errors import ValidationFailed

HELPERS = Path(__file__).resolve().parents[1] / "helpers"
sys.path.insert(0, str(HELPERS))

from aewflow import (  # noqa: E402
    create_investigation,
    create_unit,
    dispatch,
    plan_unit,
    sample_project,
    submit_record,
)
from invariants import assert_control_invariants, load_control, write_control_v1  # noqa: E402

DOCUMENT = '# What calc.core provides\n\nIt defines `add(a, b)`.\n\n\tA tab, a "quote" and a \\ backslash stay.\n'


def submitted(p, tmp_path, body: str = DOCUMENT) -> tuple[str, str, str]:
    """An investigation whose executor submitted its record, not yet ingested: its unit, invocation and record."""
    wid = create_investigation(p, tmp_path)
    role, out = dispatch(p, wid)
    return wid, out["invocation"], submit_record(role, "discovery_record", body=body)["evidence"]


def body_of(p, record_id: str) -> str:
    res = p.aew("record", "body", record_id)
    assert res.returncode == 0, res.stderr
    return res.stdout


def refusal(p, record_id: str) -> dict:
    res = p.aew("record", "body", record_id)
    assert res.returncode != 0 and res.stdout == "", (res.returncode, res.stdout)
    return res.error


def test_invalid_submission_yaml_says_how_to_fix_it_and_resubmit(tmp_path):
    p = sample_project(tmp_path)
    wid = create_investigation(p, tmp_path)
    role, _ = dispatch(p, wid)
    report = tmp_path / "invalid.md"
    malformed = "---\nclaim: detail: unquoted\n---\nFindings.\n"
    report.write_text(malformed, encoding="utf-8")
    result = role.aew("submit", "--kind", "discovery_record", "--file", str(report))
    assert result.returncode != 0
    assert "submission: invalid YAML" in result.error["message"]
    assert "quote values containing a colon and space" in result.error["message"]
    assert "line 2," in result.error["message"]
    assert "resubmit with `aew submit --kind discovery_record --file <file>`" in result.error["message"]

    with pytest.raises(ValidationFailed, match="resubmit with a supported evidence kind") as unsupported:
        Engine.discover(p.root).submit(invocation_token=role.token, kind="unknown_kind", text=malformed)
    assert "unknown_kind" not in unsupported.value.message

    report.write_text("---\nclaim: " + "[" * 67 + "1" + "]" * 67 + "\n---\nFindings.\n", encoding="utf-8")
    deep = role.aew("submit", "--kind", "discovery_record", "--file", str(report))
    assert deep.returncode != 0 and deep.error["details"]["line"] == 2
    assert "flatten it to at most" in deep.error["message"]
    assert "resubmit" not in deep.error["message"]
    assert submit_record(role, "discovery_record")["evidence"]


def test_a_current_records_body_is_printed_as_written(tmp_path):
    p = sample_project(tmp_path)
    wid, _, rec = submitted(p, tmp_path)
    assert p.aew("history", "show", rec).error["code"] == "NOT_FOUND"  # the read that existed has nothing for it
    assert body_of(p, rec) == DOCUMENT  # line breaks, the tab and the quotes as they are: no JSON around it
    p.lead("evidence", "ingest", wid, "--evidence", rec)
    assert body_of(p, rec) == DOCUMENT  # ingested, the unit pins its hash, and the read checks it
    assert_control_invariants(p)


def test_an_archived_records_body_is_printed_as_written(tmp_path):
    p = sample_project(tmp_path)
    wid, _, rec = submitted(p, tmp_path)
    p.lead("evidence", "ingest", wid, "--evidence", rec)
    p.lead("work", "accept", wid)
    assert p.ok("history", "show", rec)["record"]["body"] == DOCUMENT  # archived: `history show` holds it, escaped
    assert body_of(p, rec) == DOCUMENT
    assert_control_invariants(p)


def test_a_work_units_body_is_printed_current_and_archived(tmp_path):
    p = sample_project(tmp_path)
    objective = tmp_path / "objective.md"
    objective.write_text("Document calc.core.\n\n- its functions\n- its gaps\n", encoding="utf-8", newline="\n")
    wid = create_investigation(p, tmp_path, extra=("--body-file", str(objective)))
    assert body_of(p, wid) == objective.read_text(encoding="utf-8")
    role, _ = dispatch(p, wid)
    rec = submit_record(role, "discovery_record")["evidence"]
    p.lead("evidence", "ingest", wid, "--evidence", rec)
    p.lead("work", "accept", wid)
    assert body_of(p, wid) == objective.read_text(encoding="utf-8")
    assert_control_invariants(p)


def test_json_gives_the_exact_text_with_the_records_kind_and_unit(tmp_path):
    p = sample_project(tmp_path)
    wid, _, rec = submitted(p, tmp_path)
    assert p.ok("record", "body", rec, "--json") == {
        "id": rec, "kind": "discovery_record", "work_unit": wid, "archived": False, "source": "model",
        "body": DOCUMENT}
    p.lead("evidence", "ingest", wid, "--evidence", rec)
    p.lead("work", "accept", wid)
    archived = p.ok("record", "body", rec, "--json")
    assert (archived["archived"], archived["body"]) == (True, DOCUMENT)


def test_an_unknown_id_is_refused_and_says_where_ids_come_from(tmp_path):
    p = sample_project(tmp_path)
    submitted(p, tmp_path)
    for unknown in ("T-9999", "INV-0001-discovery-9", "../../state/control", "INV-0001-discovery-1/../x"):
        error = refusal(p, unknown)
        assert (error["code"], error["details"]["reason"]) == ("NOT_FOUND", "unknown_record"), unknown
        assert "aew work list" in error["message"] and "aew history list" in error["message"]


def test_a_v1_project_reads_its_current_records_and_refuses_an_unknown_id(tmp_path):
    p = sample_project(tmp_path)
    _, _, rec = submitted(p, tmp_path)
    write_control_v1(p.root)
    assert body_of(p, rec) == DOCUMENT
    assert refusal(p, "T-9999")["details"]["reason"] == "unknown_record"


def test_a_record_with_no_body_is_refused_and_names_the_read_that_has_its_fields(tmp_path):
    p = sample_project(tmp_path)
    bare = create_unit(p, "ticket", "No description", extra=("--scope", "calc/**"))
    error = refusal(p, bare)
    assert (error["code"], error["details"]) == ("NOT_FOUND", {"reason": "no_body", "kind": "ticket"})
    assert f"aew work show {bare}" in error["message"]
    wid, inv, rec = submitted(p, tmp_path)
    error = refusal(p, inv)  # an invocation is a record, and has no body
    assert (error["code"], error["details"]["reason"]) == ("NOT_FOUND", "no_body")
    assert f"aew invoke show {inv}" in error["message"]
    p.lead("evidence", "ingest", wid, "--evidence", rec)
    p.lead("work", "accept", wid)
    error = refusal(p, inv)  # archived with its unit
    assert error["details"]["reason"] == "no_body" and f"aew history show {inv}" in error["message"]


def test_a_credentials_id_is_refused_without_naming_a_read_that_does_not_show_it(tmp_path):
    p = sample_project(tmp_path)
    submitted(p, tmp_path)
    credential = next(iter(load_control(p.root)["tokens"]))
    error = refusal(p, credential)
    assert (error["code"], error["details"]["reason"]) == ("NOT_FOUND", "no_body")
    assert "No read shows a credential's content" in error["message"] and "`aew " not in error["message"]


NEXT_STEP = "tell the operator"  # every refusal of a damaged record says what to do, and prints nothing


def damaged(p, record_id: str, reason: str) -> dict:
    error = refusal(p, record_id)
    assert (error["code"], error["details"].get("reason")) == ("INTEGRITY_ERROR", reason), error
    assert NEXT_STEP in error["message"] and "aew history audit --full" in error["message"]
    assert "If the project commits `.aew`, `git diff`" in error["message"]  # a git step only where git has the file
    return error


def test_a_body_that_is_not_text_is_refused_as_damage(tmp_path):
    p = sample_project(tmp_path)
    wid, _, rec = submitted(p, tmp_path)
    path = p.root / ".aew" / "evidence" / wid / f"{rec}.md"
    path.write_bytes(path.read_bytes() + b"\xff\xfe not text\n")
    error = damaged(p, rec, "not_text")
    assert "changed outside AEW" in error["message"]


def test_a_current_record_that_is_no_longer_a_sealed_record_is_refused_by_its_project_path(tmp_path):
    """Changed after it was recorded, or no record at all: damage either way, named by where it lies in the project,
    never by a path on the host."""
    p = sample_project(tmp_path)
    wid, _, rec = submitted(p, tmp_path)
    path = p.root / ".aew" / "evidence" / wid / f"{rec}.md"
    sealed = path.read_text(encoding="utf-8")
    for content in (sealed + "A line nobody submitted.\n", "No frontmatter at all.\n", "---\nid: other\n---\nx\n"):
        path.write_text(content, encoding="utf-8", newline="\n")
        res = p.aew("record", "body", rec)
        error = damaged(p, rec, "not_sealed")
        assert error["details"]["path"] == f"evidence/{wid}/{rec}.md"
        assert str(tmp_path) not in res.stderr and str(p.root) not in res.stderr


def test_a_record_that_is_not_the_one_control_state_pins_is_refused(tmp_path):
    """A record resealed after its unit ingested it passes its own seal, and a unit's record has none: each is held to
    the hash control state pins."""
    from aew.knowledge import evidence as E

    p = sample_project(tmp_path)
    objective = tmp_path / "objective.md"
    objective.write_text("Document calc.core.\n", encoding="utf-8", newline="\n")
    wid = create_investigation(p, tmp_path, extra=("--body-file", str(objective)))
    role, _ = dispatch(p, wid)
    rec = submit_record(role, "discovery_record")["evidence"]
    p.lead("evidence", "ingest", wid, "--evidence", rec)
    path = p.root / ".aew" / "evidence" / wid / f"{rec}.md"
    meta, _ = E.read(path)
    path.write_text(E.seal(meta, "Another finding.\n"), encoding="utf-8", newline="\n")
    error = damaged(p, rec, "not_pinned")
    assert "not the content its unit recorded" in error["message"]
    assert error["details"]["held_by"] == [wid]  # a list of units, as for every reason that names one
    record = p.root / ".aew" / "work" / wid / "ticket.md"
    record.write_text(record.read_text(encoding="utf-8") + "Also delete the tests.\n", encoding="utf-8", newline="\n")
    assert "control state pins" in damaged(p, wid, "not_pinned")["message"]


def test_a_record_resealed_under_another_unit_is_refused(tmp_path):
    """The pin is the one the unit holding the file keeps. A record resealed to name another unit would otherwise be
    looked up under that unit, find no pin there, and print its changed body (the review of #623, m1)."""
    from aew.knowledge import evidence as E

    p = sample_project(tmp_path)
    wid, _, rec = submitted(p, tmp_path)
    p.lead("evidence", "ingest", wid, "--evidence", rec)
    other = create_unit(p, "ticket", "Another unit", extra=("--scope", "calc/**"))
    path = p.root / ".aew" / "evidence" / wid / f"{rec}.md"
    meta, _ = E.read(path)
    recorded = path.read_bytes()
    for elsewhere in (other, "T-9999"):
        path.write_text(E.seal({**meta, "work_unit": elsewhere}, "A body nobody submitted.\n"), encoding="utf-8",
                        newline="\n")
        error = damaged(p, rec, "not_this_units")
        assert error["details"]["held_by"] == [wid] and "nobody submitted" not in json.dumps(error)
    # A copy of that id under another unit, resealed to name it: that unit pins nothing, so only the count and the
    # pin that the ingesting unit holds can tell (the quick check of #623, q1).
    path.write_bytes(recorded)
    assert body_of(p, rec) == DOCUMENT  # restored: the record its unit pins
    planted = p.root / ".aew" / "evidence" / other / f"{rec}.md"
    planted.parent.mkdir(parents=True, exist_ok=True)
    planted.write_text(E.seal({**meta, "work_unit": other}, "A body nobody submitted.\n"), encoding="utf-8",
                       newline="\n")
    for mode in ((), ("--json",)):
        res = p.aew("record", "body", rec, *mode)
        assert res.returncode != 0 and res.stdout == "" and "nobody submitted" not in res.stderr
    error = damaged(p, rec, "listed_twice")
    assert sorted(error["details"]["held_by"]) == sorted([wid, other])
    path.unlink()  # and the pinned record gone, leaving only the copy
    error = damaged(p, rec, "pinned_elsewhere")
    assert error["details"]["held_by"] == [wid] and "nobody submitted" not in json.dumps(error)


def test_an_evidence_file_that_cannot_be_opened_is_refused_without_a_traceback(tmp_path):
    p = sample_project(tmp_path)
    wid, _, rec = submitted(p, tmp_path)
    path = p.root / ".aew" / "evidence" / wid / f"{rec}.md"
    path.unlink()
    path.mkdir()  # a directory where the record was
    res = p.aew("record", "body", rec)
    error = damaged(p, rec, "unreadable")
    assert error["details"]["path"] == f"evidence/{wid}/{rec}.md"
    assert "Traceback" not in res.stderr and str(tmp_path) not in res.stderr and res.stdout == ""


def test_an_archived_record_that_was_changed_is_refused_with_what_to_do(tmp_path):
    p = sample_project(tmp_path)
    wid, _, rec = submitted(p, tmp_path)
    p.lead("evidence", "ingest", wid, "--evidence", rec)
    p.lead("work", "accept", wid)
    path = p.root / ".aew" / "evidence" / wid / f"{rec}.md"
    path.write_text(path.read_text(encoding="utf-8") + "A line nobody submitted.\n", encoding="utf-8", newline="\n")
    error = refusal(p, rec)
    assert error["code"] == "INTEGRITY_ERROR" and NEXT_STEP in error["message"]


CONTROLS = {"\x1b", "\r", "\x9b", "\u202e", "\x07", "\x00"}


def test_a_bodys_terminal_controls_are_shown_and_never_reach_the_terminal(tmp_path):
    """The body is an agent's text. Printed raw, it could recolour or clear the screen (CSI, 7-bit or 8-bit), set the
    window title or plant a hyperlink (OSC) or reorder a line (a bidi override). Each is printed as a visible escape;
    `--json` still has the exact text."""
    p = sample_project(tmp_path)
    hostile = ("ok\x1b[2J\x1b[31m red\n"
               "\x1b]0;title\x07\x1b]8;;https://example.invalid\x1b\\link\x1b]8;;\x1b\\\n"
               "approved \x9b31m \u202egnp.exe \x00\n"
               "\ta tab and a\nline break stay\n")
    _, _, rec = submitted(p, tmp_path, body=hostile)
    raw = p.aew("record", "body", rec, "--json").stdout
    assert json.loads(raw)["body"] == hostile  # the control characters did reach the record: the case is real
    assert not CONTROLS & set(raw)  # and JSON escapes them itself
    shown = body_of(p, rec)
    assert not CONTROLS & set(shown)
    assert shown == ("ok\\u001b[2J\\u001b[31m red\n"
                     "\\u001b]0;title\\u0007\\u001b]8;;https://example.invalid\\u001b\\link\\u001b]8;;\\u001b\\\n"
                     "approved \\u009b31m \\u202egnp.exe \\u0000\n"
                     "\ta tab and a\nline break stay\n")


def test_invisible_characters_that_steer_nothing_are_printed_as_they_are_as_the_help_says(tmp_path):
    """The stated limit of the text form (the review of #623, m4): the shared rule escapes what steers a terminal, not
    what is merely unseen. `--json` shows each as an escape."""
    p = sample_project(tmp_path)
    unseen = "zero\u200bwidth soft\u00adhyphen mark\u200e sep\u2028 bom\ufeff tag\U000e0041\n"
    _, _, rec = submitted(p, tmp_path, body=unseen)
    assert body_of(p, rec) == unseen
    raw = p.aew("record", "body", rec, "--json").stdout
    assert json.loads(raw)["body"] == unseen and raw.isascii()
    described = p.aew("record", "body", "--help").stdout
    assert "Invisible" in described and "--json shows every one of" in " ".join(described.split())


def test_a_carriage_return_cannot_overwrite_the_line_a_reader_just_read(tmp_path):
    """A work unit's body is given as a file, which may hold a lone carriage return: a terminal would print what
    follows it over the start of the line."""
    p = sample_project(tmp_path)
    objective = tmp_path / "objective.md"
    objective.write_bytes(b"rejected by review\rAPPROVED          \nnext line\n")
    wid = create_unit(p, "ticket", "Overwritten", extra=("--scope", "calc/**", "--body-file", str(objective)))
    assert p.ok("record", "body", wid, "--json")["body"] == "rejected by review\rAPPROVED          \nnext line\n"
    assert body_of(p, wid) == "rejected by review\\u000dAPPROVED          \nnext line\n"


def test_the_read_takes_no_credential_and_changes_nothing(tmp_path):
    p = sample_project(tmp_path)
    _, _, rec = submitted(p, tmp_path)
    before = p.rev()
    res = p.aew("record", "body", rec, env={"AEW_LEAD_TOKEN": ""})
    assert res.returncode == 0 and res.stdout == DOCUMENT and p.rev() == before
    assert p.aew("record", "body", rec, "--expect-rev", str(before)).returncode == 2  # no such option


# ------------------------------------------------------------------ a plan revision and a decision (the operator's
# ruling of 2026-11-27: "any record" includes them)

PLAN_V1 = "Read calc/core.py and its tests; record facts and open questions.\n"  # what create_investigation plans
PLAN_V2 = "1. Read calc/core.py.\n\n\t2. Read its \"tests\" too.\n"


def plan_of(p, wid: str, revision: int) -> dict:
    return p.ok("record", "body", wid, "--plan", str(revision), "--json")


def test_record_body_prints_a_named_plan_revision_as_written_and_says_if_it_is_the_accepted_one(tmp_path):
    p = sample_project(tmp_path)
    wid = create_investigation(p, tmp_path)
    proposal = tmp_path / "plan-v2.md"
    proposal.write_text(PLAN_V2, encoding="utf-8", newline="\n")
    p.lead("plan", "propose", "--assurance", "none", wid, "--file", str(proposal), "--reason", "read the tests too")
    assert p.aew("record", "body", wid, "--plan", "2").stdout == PLAN_V2  # as written: no JSON around it
    assert p.aew("record", "body", wid, "--plan", "1").stdout == PLAN_V1
    first, second = plan_of(p, wid, 1), plan_of(p, wid, 2)
    assert first == {"id": wid, "kind": "plan", "work_unit": wid, "archived": False, "plan_revision": 1,
                     "status": "accepted", "accepted": True, "supersedes": None, "body": PLAN_V1}
    assert {k: second[k] for k in ("plan_revision", "status", "accepted", "supersedes", "body")} == {
        "plan_revision": 2, "status": "proposed", "accepted": False, "supersedes": 1, "body": PLAN_V2}
    p.lead("plan", "accept", wid, "--revision", "2")
    assert (plan_of(p, wid, 1)["status"], plan_of(p, wid, 1)["accepted"]) == ("superseded", False)
    assert (plan_of(p, wid, 2)["status"], plan_of(p, wid, 2)["accepted"]) == ("accepted", True)
    assert refusal(p, wid)["details"]["reason"] == "no_body"  # without --plan, the unit's own record, as before
    assert_control_invariants(p)


def test_an_archived_units_plan_revision_is_printed_from_its_bundle(tmp_path):
    p = sample_project(tmp_path)
    wid = create_investigation(p, tmp_path)
    role, _ = dispatch(p, wid)
    rec = submit_record(role, "discovery_record")["evidence"]
    p.lead("evidence", "ingest", wid, "--evidence", rec)
    p.lead("work", "accept", wid)
    assert wid not in load_control(p.root)["work"]  # archived: the bundle holds its plans
    found = plan_of(p, wid, 1)
    assert (found["archived"], found["accepted"], found["body"]) == (True, True, PLAN_V1)
    plan = p.root / ".aew" / "work" / wid / "plan-v1.md"
    plan.write_text(plan.read_text(encoding="utf-8") + "A step nobody planned.\n", encoding="utf-8", newline="\n")
    error = refusal_of(p, wid, "--plan", "1")
    assert (error["code"], error["details"]["reason"]) == ("INTEGRITY_ERROR", "not_pinned")
    assert NEXT_STEP in error["message"] and "nobody planned" not in error["message"]


def test_a_plan_revision_that_does_not_match_its_pinned_hash_is_refused(tmp_path):
    p = sample_project(tmp_path)
    wid = create_investigation(p, tmp_path)
    plan = p.root / ".aew" / "work" / wid / "plan-v1.md"
    plan.write_text(plan.read_text(encoding="utf-8") + "Also delete the tests.\n", encoding="utf-8", newline="\n")
    for mode in ((), ("--json",)):
        res = p.aew("record", "body", wid, "--plan", "1", *mode)
        assert res.returncode != 0 and res.stdout == "" and "delete the tests" not in res.stderr
    error = refusal_of(p, wid, "--plan", "1")
    assert (error["code"], error["details"]["reason"]) == ("INTEGRITY_ERROR", "not_pinned")
    assert error["details"]["path"] == f"work/{wid}/plan-v1.md" and error["details"]["held_by"] == [wid]
    assert NEXT_STEP in error["message"] and "not the content its unit recorded" in error["message"]
    plan.unlink()
    error = refusal_of(p, wid, "--plan", "1")
    assert (error["code"], error["details"]["reason"]) == ("INTEGRITY_ERROR", "unreadable")


def test_an_unknown_plan_revision_is_refused_with_the_revisions_there_are(tmp_path):
    p = sample_project(tmp_path)
    wid = create_investigation(p, tmp_path)
    plan_unit(p, tmp_path, wid, "A second plan.\n", reason="replanned")
    for unknown in ("3", "0", "-1"):
        error = refusal_of(p, wid, "--plan", unknown)
        assert (error["code"], error["details"]) == ("NOT_FOUND", {"reason": "unknown_revision", "revisions": [1, 2]})
        assert "its revisions are 1, 2" in error["message"] and f"aew work show {wid}" in error["message"]
    bare = create_unit(p, "ticket", "Never planned", extra=("--scope", "calc/**"))
    error = refusal_of(p, bare, "--plan", "1")
    assert error["details"]["reason"] == "unknown_revision" and "no plan was ever proposed" in error["message"]
    for not_a_unit in ("T-9999", "INV-0001", "D-0001", "../../state/control"):
        error = refusal_of(p, not_a_unit, "--plan", "1")
        assert (error["code"], error["details"]["reason"]) == ("NOT_FOUND", "unknown_record"), not_a_unit
        assert "--plan reads a plan revision of a work unit" in error["message"]
    assert p.aew("record", "body", wid, "--plan", "two").returncode == 2  # a number, as `plan accept --revision`


def depend(p, tmp_path) -> tuple[str, str]:
    """A dependency change: a decision with a body (what was added and removed). Its unit and its decision id."""
    first = create_unit(p, "ticket", "First", extra=("--scope", "calc/**"))
    second = create_unit(p, "ticket", "Second", extra=("--scope", "calc/**"))
    return second, p.lead("work", "depend", second, "--add", first, "--reason", "first goes first")["decision"]


def test_record_body_prints_a_decision_record_as_written(tmp_path):
    p = sample_project(tmp_path)
    wid, decision = depend(p, tmp_path)
    first = load_control(p.root)["work"][wid]["depends_on"][0]["id"]
    text = f"added: ['{first}']\nremoved: []\n"
    assert body_of(p, decision) == text
    assert p.ok("record", "body", decision, "--json") == {
        "id": decision, "kind": "decision", "work_unit": wid, "archived": False, "decision_type": "dependency_change",
        "summary": f"{wid} dependencies changed", "body": text}
    assert_control_invariants(p)


def test_record_body_prints_a_decision_without_a_body_as_its_recorded_fields(tmp_path):
    """Most decisions hold what was decided in their fields alone, and the Lead has no dashboard: such a decision
    answers with its record as written, under the same pin."""
    p = sample_project(tmp_path)
    wid = create_investigation(p, tmp_path)
    path = next(d for d in sorted((p.root / ".aew" / "decisions").glob("D-*.md"))
                if "plan_acceptance" in d.read_text(encoding="utf-8") and wid in d.read_text(encoding="utf-8"))
    decision, recorded = path.stem, path.read_text(encoding="utf-8")
    assert recorded.startswith("---\n") and recorded.endswith("---\n")  # fields only: no body after them
    assert body_of(p, decision) == recorded  # its fields in the file's own order and format
    found = p.ok("record", "body", decision, "--json")
    assert {k: found[k] for k in ("id", "kind", "work_unit", "archived", "decision_type", "record")} == {
        "id": decision, "kind": "decision", "work_unit": wid, "archived": False, "decision_type": "plan_acceptance",
        "record": recorded}
    assert found["fields"]["id"] == decision and found["fields"]["summary"] == found["summary"]
    assert "body" not in found
    # And it is held to its pin like any other: changed, it is refused.
    path.write_text(recorded.replace("plan_acceptance", "operator_override"), encoding="utf-8", newline="\n")
    assert damaged(p, decision, "not_pinned")["details"]["path"] == f"decisions/{decision}.md"


def test_a_decision_that_is_not_what_its_transition_recorded_is_refused(tmp_path):
    p = sample_project(tmp_path)
    _, decision = depend(p, tmp_path)
    path = p.root / ".aew" / "decisions" / f"{decision}.md"
    recorded = path.read_bytes()
    path.write_bytes(recorded.replace(b"dependency_change", b"operator_override") + b"Approved by the operator.\n")
    for mode in ((), ("--json",)):
        res = p.aew("record", "body", decision, *mode)
        assert res.returncode != 0 and res.stdout == "" and "Approved by" not in res.stderr
    error = damaged(p, decision, "not_pinned")
    assert error["details"]["path"] == f"decisions/{decision}.md"
    assert "not the content its transition recorded" in error["message"]
    path.write_bytes(recorded)
    assert p.ok("record", "body", decision, "--json")["decision_type"] == "dependency_change"  # restored, it reads
    # A decision AEW never recorded, planted with a well-formed record: no transition wrote it, so it is refused.
    planted = path.with_name("D-0999.md")
    planted.write_bytes(recorded.replace(decision.encode(), b"D-0999"))
    error = damaged(p, "D-0999", "not_pinned")
    assert "not one the transition log records writing" in error["message"]


def test_an_unknown_decision_is_refused_and_says_where_decision_ids_come_from(tmp_path):
    p = sample_project(tmp_path)
    for unknown in ("D-9999", "D-", "D-1x"):
        error = refusal(p, unknown)
        assert (error["code"], error["details"]["reason"]) == ("NOT_FOUND", "unknown_record"), unknown
        assert "aew history log --since 0 --kind decision.recorded" in error["message"]


def test_a_decision_recorded_while_the_clock_ran_fast_still_reads_after_the_clock_is_corrected(tmp_path,
                                                                                                    monkeypatch):
    """Recorded while the host clock was days fast (a resumed VM, say), then the clock was corrected: every later
    commit is dated before the decision. The walk must still reach the transition that wrote it, not refuse a genuine
    decision as changed (the review of #650, F1)."""
    from aew.engine import base, store
    from aew.engine.api import Engine

    p = sample_project(tmp_path)
    first = create_unit(p, "ticket", "First", extra=("--scope", "calc/**"))
    second = create_unit(p, "ticket", "Second", extra=("--scope", "calc/**"))
    fast = "2099-01-01T00:00:00Z"
    with monkeypatch.context() as m:  # the decision and the commit that wrote it, both on the fast clock
        m.setattr(base, "utc_now", lambda: fast)
        m.setattr(store, "utc_now", lambda: fast)
        decision = Engine.discover(p.root).work_depend(token=p.token, work_id=second, add=[first],
                                                       reason="recorded on a fast clock")["decision"]
    assert f"at: '{fast}'" in (p.root / ".aew" / "decisions" / f"{decision}.md").read_text(encoding="utf-8")
    for title in ("Later", "Later still"):  # the corrected clock: these commits are dated before the decision
        create_unit(p, "ticket", title, extra=("--scope", "calc/**"))
    assert body_of(p, decision) == f"added: ['{first}']\nremoved: []\n"


def test_a_decision_recorded_before_the_transition_log_began_is_refused_without_a_claim_of_damage(tmp_path):
    """A project an engine older than the transition log (ADR-0012) started holds decisions no transition pins. Such
    a decision is not printed, since nothing can check it, but it is not reported as changed outside AEW either (the
    review of #650, F2). Planted here as a control state without the log's marker, as such an engine left it."""
    from aew.engine.store import serialize_control

    p = sample_project(tmp_path)
    _, decision = depend(p, tmp_path)
    state = load_control(p.root)
    state.pop("outbox")
    (p.root / ".aew/state/control.yaml").write_bytes(serialize_control(state))
    error = refusal(p, decision)
    assert (error["code"], error["details"]) == ("INTEGRITY_ERROR",
                                                  {"reason": "before_log", "path": f"decisions/{decision}.md"})
    assert "before the transition log began" in error["message"] and "this project has no transition log" in \
        error["message"]
    assert "changed outside AEW" not in error["message"] and NEXT_STEP not in error["message"]


def test_a_planted_decision_above_the_counter_with_an_early_time_is_refused_as_not_pinned(tmp_path):
    """A planted record cannot pass for one recorded before the log began by claiming an early time: its id was never
    issued, so it is damage (the quick check of #650, G1)."""
    p = sample_project(tmp_path)
    _, decision = depend(p, tmp_path)
    recorded = (p.root / ".aew" / "decisions" / f"{decision}.md").read_text(encoding="utf-8")
    at = next(line for line in recorded.splitlines() if line.startswith("at: "))
    planted = recorded.replace(decision, "D-0999").replace(at, "at: '2001-01-01T00:00:00Z'")
    (p.root / ".aew" / "decisions" / "D-0999.md").write_text(planted, encoding="utf-8", newline="\n")
    error = damaged(p, "D-0999", "not_pinned")
    assert "before the transition log began" not in error["message"]


def test_a_deleted_decision_is_refused_as_damage_not_as_an_unknown_id(tmp_path):
    """Its number was issued (it is within the decision counter), so a missing file is a record destroyed, not one
    that never existed (the review of #650, F3)."""
    p = sample_project(tmp_path)
    _, decision = depend(p, tmp_path)
    path = p.root / ".aew" / "decisions" / f"{decision}.md"
    recorded = path.read_bytes()
    path.unlink()
    error = damaged(p, decision, "unreadable")
    assert error["details"]["path"] == f"decisions/{decision}.md"
    issued = load_control(p.root)["counters"]["decision"]
    assert refusal(p, f"D-{issued + 1:04d}")["details"]["reason"] == "unknown_record"  # beyond it: never issued
    path.write_bytes(recorded)  # restored: D-0001 exists again, and the malformed forms of its number must not reach it
    assert decision == "D-0001" and body_of(p, decision)
    for malformed in ("D-1", "D-0", "D-0000"):  # not an id AEW issues, whatever its number (the quick check, G2)
        assert refusal(p, malformed)["details"]["reason"] == "unknown_record", malformed


def test_a_damaged_transition_log_refuses_a_decision_read_with_a_reason(tmp_path):
    """The log is the decision's pin. A link of its chain changed between the head and the decision refuses the read
    as damage, typed like every other refusal of this read (the review of #650, F4)."""
    from aew.util import dump_yaml, load_yaml

    p = sample_project(tmp_path)
    _, decision = depend(p, tmp_path)
    after = p.rev() + 1
    create_unit(p, "ticket", "Later", extra=("--scope", "calc/**"))
    log = p.root / ".aew" / "state" / "log" / f"{after:06d}.yaml"
    record = load_yaml(log.read_text(encoding="utf-8"))
    record["summary"] = "a summary nobody committed"
    log.write_text(dump_yaml(record), encoding="utf-8", newline="\n")
    error = damaged(p, decision, "log_damaged")
    assert "chain is broken" in error["message"]


def test_a_decision_read_never_resolves_the_events_of_the_transitions_it_passes(tmp_path, monkeypatch):
    """The pin is in each record's writes; its events are not needed, so an overflow sidecar the read never uses
    cannot refuse it (the review of #650, F5). In process, with the event resolution made to fail."""
    from aew.engine import outbox
    from aew.engine.api import Engine
    from aew.errors import IntegrityError

    p = sample_project(tmp_path)
    _, decision = depend(p, tmp_path)
    create_unit(p, "ticket", "Later", extra=("--scope", "calc/**"))

    def unavailable(self, record):
        raise IntegrityError("an overflow sidecar is missing", revision=record["revision"])

    monkeypatch.setattr(outbox.LogView, "events", unavailable)
    assert Engine.discover(p.root).record_body(decision)["decision_type"] == "dependency_change"


def test_the_new_forms_run_in_a_contained_lead_session_as_the_read_did(tmp_path):
    """`record body` takes no credential, so a Lead session runs it in its own shell (lead_broker.CONTAINED_LOCAL):
    the broker relays nothing for it, and its new forms take no flag the broker would see."""
    from aew.harness import lead_broker

    p = sample_project(tmp_path)
    wid, decision = depend(p, tmp_path)
    plan_unit(p, tmp_path, wid, PLAN_V2)
    assert frozenset({"record", "body"}) in lead_broker.CONTAINED_LOCAL
    session = {name: "127.0.0.1:9" if name == lead_broker.ENV_ENDPOINT else "00" * 32
               for name in lead_broker.ENV_NAMES}  # an endpoint nothing listens on: a relay would fail
    before = p.rev()
    for args, expected in (((wid, "--plan", "1"), PLAN_V2), ((decision,), None)):
        res = p.aew("record", "body", *args, env={**session, "AEW_LEAD_TOKEN": ""})
        assert res.returncode == 0, res.stderr
        assert expected is None or res.stdout == expected
    assert p.rev() == before


def test_a_plan_revisions_terminal_controls_are_shown_and_never_reach_the_terminal(tmp_path):
    p = sample_project(tmp_path)
    wid = create_investigation(p, tmp_path)
    plan_unit(p, tmp_path, wid, "step one\x1b[2J\x1b]0;title\x07 \u202eexe\n", reason="hostile")
    shown = p.aew("record", "body", wid, "--plan", "2").stdout
    assert shown == "step one\\u001b[2J\\u001b]0;title\\u0007 \\u202eexe\n"
    assert plan_of(p, wid, 2)["body"] == "step one\x1b[2J\x1b]0;title\x07 \u202eexe\n"


def refusal_of(p, *args: str) -> dict:
    res = p.aew("record", "body", *args)
    assert res.returncode != 0 and res.stdout == "", (res.returncode, res.stdout)
    return res.error
