"""Every shell command AEW hands the Lead runs as given and says what it does.

A Lead that is handed a bare `aew <words>` with nothing saying what it does looks it up with `--help` (the first
real-model UAT run: nine lookups, each beside a command the guide or a typed result had named). What the Lead is
handed, and what each `aew <words>` in it must be:

- **text**: the guide (its core and every section) and the Lead's system text, in every rendered variant. Each command
  is a complete runnable form: it parses with the real parser once its placeholders are filled (``printed_commands``).
  Two kinds of mention pass, each because the line says what the Lead does with it: a command the Lead may not run, on
  a line saying it is refused here (the broker's own lists, ``lead_broker.OPERATOR_ONLY``); and, in the system text's
  own lines only, a steering command the wake guide names bare, which ``contract.steer_commands`` writes whole for its
  run wherever a next step offers it.
- **payloads**: each argv the typed surface offers to be run (an action's or a decision's ``cli_fallback``, the
  projection's own ``cli_fallback`` by key, ``harness_status``'s ``launch_argv``, and the reads' ``plan_accept_argv``,
  ``hierarchy_argv``, ``staff_argv``, an approval subject's ``argv``) parses as offered, and carries beside it its
  purpose (``cli_purpose``, or the key's ``argv`` read as ``purpose``), which is the parser's own ``help=`` for its
  command (``aew.cli.purposes``), never a second copy.
- **the owner**: every command a Lead session may run has a purpose line, so a new command offered later has one.

Planted controls: a bare command (fails), a nonexistent subcommand (fails), a complete one (passes), a bare steering
command outside the system text's own lines (fails); an argv offered without its purpose, or with one that is not its
parser's (fails).

Limits: the projection's argv sources are read from its source (each argv literal whose first word is a command) and
from the owners it formats them from (``transitions``, ``harness.contract``); an argv built some other way is seen only
by the payload walk, here over a new project and a Ticket's first states, and in the exits walk over every state
(``tests/integration/test_every_state_has_an_exit.py``). An input's ``acknowledgement_argv`` is attached as the others
are (``purposes.beside``) and not driven here: no new project holds an input. A purpose line says what its parser
says: whether that line is clear is a reader's judgment, not this check's.
"""

from __future__ import annotations

import ast
import itertools
import re
import shlex
from pathlib import Path

import printed_commands as P
import pytest
from aewflow import create_planned_ticket
from test_lead_text_truth import IDS, VARIANTS, own_text, rendered

from aew.cli import purposes
from aew.engine import transitions as T
from aew.engine.api import Engine
from aew.engine.store import Transition
from aew.harness import contract as K
from aew.harness import lead_broker
from aew.knowledge.manifest import DEFAULT_CHECKS, DEFAULT_GATES
from aew.surface import lead_text
from aew.surface import projection as projection_module
from aew.surface.context import SurfaceContext

ROOT = Path(__file__).resolve().parents[2]
REFUSED_HERE = "refused here"
OPERATORS = frozenset(lead_broker.OPERATOR_ONLY)


# ---------------------------------------------------------------------------------------------- text

def _steering(span: str) -> bool:
    """A steering command the wake guide names bare: ``steer_commands`` writes it whole for a run, and that parses."""
    whole = K.steer_commands(f"`{span}`", "R-INV-0012-1")
    return whole != f"`{span}`" and not _why_not(whole.strip("`"), fenced=False)


def _why_not(command: str, *, fenced: bool) -> str | None:
    try:
        P.parse(command, fenced=fenced)
    except P.PrintedCommandError as exc:
        return str(exc)
    return None


def command_path(span: str) -> tuple[str, ...] | None:
    """The command a span names: its leading words that name a parser command with no subcommands of its own. None
    for a word the parser does not have, or a group named without its subcommand (`aew work`)."""
    found = purposes.path(span.split()[1:])
    return found if found and found not in BRANCHES else None


BRANCHES = frozenset(path[:n] for path in purposes.table() for n in range(1, len(path)))


def text_problems(text: str, *, steering: bool = False) -> list[str]:
    """Each `aew <words>` in ``text`` that is no command, or a command that neither runs as printed nor is a mention
    its line explains: refused here, or, where ``steering`` (the system text's own lines, which carry the wake guide), a
    bare steering command."""
    out = [f"fenced `{block}`: {why}" for block in P.FENCE.findall(text) if (why := _why_not(block, fenced=True))]
    for line in P.FENCE.sub("", text).splitlines():
        for span in P.SPAN.findall(line):
            if not (why := _why_not(span, fenced=False)):
                continue
            found = command_path(span)
            if found is None:
                out.append(f"`{span}` is no command: {why}")
            elif not ((frozenset(found) in OPERATORS and REFUSED_HERE in line) or (steering and _steering(span))):
                out.append(f"`{span}` neither runs as printed nor says why it is bare: {why}")
    return out


def lead_texts(switches: frozenset[str]) -> dict[str, str]:
    """The guide, core and sections, for ``switches``."""
    return {"guide": lead_text.document(DEFAULT_GATES, DEFAULT_CHECKS, switches=switches).full()}


@pytest.mark.parametrize(("switches", "push", "contained", "with_guide"), VARIANTS, ids=IDS)
def test_every_command_in_the_lead_text_runs_as_printed_or_its_line_says_why_it_is_bare(switches, push, contained,
                                                                                         with_guide):
    system, core = rendered(switches, push, contained, with_guide)
    texts = {"system": own_text(system, core), **(lead_texts(switches) if with_guide else {})}
    assert {name: text_problems(text, steering=name == "system") for name, text in texts.items()} == {
        name: [] for name in texts}
    assert sum(len(P.commands(text)) for text in texts.values()) > (40 if with_guide else 3)  # the finder sees them
    if with_guide:  # the operator's commands are named, runnable, on a line that says they are refused here
        assert [line for line in texts["guide"].splitlines()
                if REFUSED_HERE in line and "`aew authority accept " in line]


def test_a_bare_command_or_a_missing_subcommand_fails_and_a_complete_one_passes():
    assert text_problems("- Requeue it with `aew integrate requeue`.") == [
        "`aew integrate requeue` neither runs as printed nor says why it is bare: `aew integrate requeue`: the "
        "following arguments are required: work_id, --reason"]
    assert text_problems("- Requeue it with `aew integrate requeu T-0001`.")[0].startswith(
        "`aew integrate requeu T-0001` is no command")
    assert text_problems("- `aew work` lists nothing.")[0].startswith("`aew work` is no command")
    assert text_problems("- Requeue it with `aew integrate requeue <T> --reason <reason> --prior-value "
                         "<current queue state>`.") == []
    # A refused command passes only on a line that says so, and only if the broker's lists hold it as the operator's.
    assert text_problems("- `aew lead takeover` is the operator's: it is refused here.") == []
    assert text_problems("- Run `aew lead takeover`.") != []
    assert text_problems("- `aew integrate requeue` is refused here.") != []
    # A bare steering command passes in the system text's own lines, where the wake guide's next step writes it whole;
    # an unknown one does not, and neither does one in the guide.
    assert text_problems("steer it (`aew harness send`)", steering=True) == []
    assert text_problems("stop it (`aew harness stop`)", steering=True) != []
    assert text_problems("- or steer it, `aew harness send`.") != []


# ---------------------------------------------------------------------------------------------- payloads

def test_an_argv_without_its_purpose_or_with_another_fails_and_one_with_its_parsers_passes():
    argv = ["integrate", "requeue", "T-0001", "--reason", "<reason>", "--prior-value", "DEFERRED"]
    owned = purposes.purpose(argv)
    assert owned == "return a DEFERRED or AWAITING_DISPOSITION entry to the queue in its place"
    assert P.offered_problems({"cli_fallback": argv, "cli_purpose": owned}) == []
    assert P.offered_problems({"actions": [{"cli_fallback": argv}]}) == [
        ".actions[0].cli_fallback: `aew integrate requeue T-0001 --reason '<reason>' --prior-value DEFERRED` carries "
        f"None, not its parser's purpose {owned!r}"]
    assert P.offered_problems({"cli_fallback": {"integrate.requeue": argv}, "cli_purpose": {"integrate.requeue": "x"}})
    assert P.offered_problems({"launch_argv": ["harness", "launch"], "launch_purpose": purposes.purpose(["harness",
                                                                                                         "launch"])})
    assert P.offered_problems({"cli_fallback": ["integrate", "requeu", "T-0001"], "cli_purpose": None})


def test_every_command_a_lead_session_may_run_has_a_purpose_line_in_its_parser():
    """The owner holds: a command a Lead session may run, or reads through its broker, says what it does, so any argv
    a payload offers it in has its line."""
    reachable = lead_broker.LEAD_REACHABLE | frozenset(lead_broker.RELAYED_READS)
    missing = sorted(" ".join(path) for path, line in purposes.table().items()
                     if frozenset(path) in reachable and path not in BRANCHES and not line.strip())
    assert missing == []
    assert len([p for p in purposes.table() if frozenset(p) in reachable]) > 30  # the walk sees the parser


def test_a_purpose_is_read_from_the_parser_for_the_command_an_argv_runs():
    assert purposes.path(["aew", "work", "dispose", "F-1", "--choice", "x"]) == ("work", "dispose")
    assert purposes.path(["nosuch", "x"]) == () and purposes.purpose(["nosuch"]) is None
    assert purposes.purpose(["work"]) == "Epic/Story/Ticket records and Lead transitions"  # a group's own line


# The projection's argv sources: every argv literal in its source whose first word is a command, and the owners it
# formats commands from.
PROJECTION = ROOT / "src/aew/surface/projection.py"
TOP = frozenset(path[0] for path in purposes.table())


def projection_literals() -> list[tuple[int, tuple[str, ...]]]:
    """Each list or tuple literal in the projection's source that opens with a command's words."""
    out = []
    for node in ast.walk(ast.parse(PROJECTION.read_text(encoding="utf-8"))):
        if isinstance(node, ast.List | ast.Tuple):
            words = tuple(itertools.takewhile(lambda w: isinstance(w, str), (
                e.value if isinstance(e, ast.Constant) else None for e in node.elts)))
            if len(words) >= 2 and words[0] in TOP:
                out.append((node.lineno, words))
    return out


def owned_forms() -> list[str]:
    """The commands the projection formats from their owners: every Lead move the transition table has, a dispatch
    of each role, and a launch."""
    moves = [T.command(frm, dst) for frm, dst in T.RULES]
    dispatches = [T.dispatch_command("<T>", role) for role in ("implementer", "reviewer", "verifier")]
    return [m for m in moves if m] + dispatches + [K.launch_command("<invocation>", "<run from aew harness status>")]


def test_every_command_the_projection_offers_has_its_parsers_purpose():
    literals = projection_literals()
    assert len(literals) > 15, literals  # the walk sees the source
    lines = {words[:2] for _, words in literals}
    assert ("integrate", "requeue") in lines and ("work", "dispose") in lines and ("harness", "wait") in lines
    missing = [f"projection.py:{n}: {' '.join(words)}" for n, words in literals if not purposes.purpose(words)]
    missing += [form for form in owned_forms() if not purposes.purpose(shlex.split(form))]
    assert missing == []


def test_the_projections_builders_carry_each_offered_commands_purpose():
    """An action's and a decision's command each carry their purpose; one with no command carries none."""
    argv = ["work", "transition", "T-0001", "--to", "REVIEW_PENDING", "--prior-value", "RUNNING"]
    action = projection_module._action("ticket_request_review", {"work_id": "T-0001"}, kind="stage",
                                       availability="AVAILABLE", reason_codes=[], cli_fallback=argv)
    assert action["cli_purpose"] == purposes.purpose(argv)
    assert action["cli_purpose"].startswith("move a work unit to another state")
    decision = projection_module._decision("RECONCILE", "T-0001", tool=None, arguments=None,
                                           cli_fallback=["integrate", "reconcile", "T-0001"])
    assert P.offered_problems({"actions": [action], "decisions_required": [decision]}) == []
    bare = projection_module._decision("PLAN", "T-0001", tool=None, arguments=None, cli_fallback=None)
    assert "cli_purpose" not in bare


def test_a_projects_status_and_a_tickets_reads_offer_each_command_with_its_purpose(project, tmp_path):
    engine = Engine.discover(project.root)
    ctx = SurfaceContext.outside_session()
    wid = create_planned_ticket(project, tmp_path)
    plan = tmp_path / "plan-2.md"
    plan.write_text("1. Revise.\n", encoding="utf-8")
    project.lead("plan", "propose", "--assurance", "none", wid, "--file", str(plan), "--affected", "calc/core.py",
                 "--reason", "revise")
    found = {"project": projection_module.project(engine, ctx), wid: projection_module.project(engine, ctx, wid),
             "status": engine.status(wid), "roles": engine.work_roles(wid)}
    assert P.offered_problems(found) == []
    assert [x for x in found[wid]["actions"] + found[wid]["decisions_required"] if x.get("cli_fallback")], found[wid]
    # The reads' own argvs are there, each with its purpose: a proposed plan's acceptance, the hierarchy moves, an
    # approval subject's command, the staffing.
    status = found["status"]
    assert status["plan_accept_purpose"] == {2: purposes.purpose(status["plan_accept_argv"][2])}
    assert set(status["hierarchy_purpose"]) == set(status["hierarchy_argv"]) == {"work.move", "work.promote"}
    assert [s["purpose"] for s in status["approval_subjects"].values() if "argv" in s]
    assert found["roles"]["staff_purpose"] == purposes.purpose(["work", "staff"])


# ---------------------------------------------------------------------------------------------- harness_status

def test_harness_status_offers_each_relaunchable_run_its_relaunch_with_its_purpose(project, tmp_path, monkeypatch,
                                                                                   request):
    from fake_harness import HarnessLab

    lab = HarnessLab.create(project, tmp_path)
    request.addfinalizer(lab.cleanup)
    for key, value in lab.env.items():
        monkeypatch.setenv(key, value)
    engine = Engine.discover(project.root)
    ticket = create_planned_ticket(project, tmp_path)
    inv = engine.work_assign(token=project.token, work_id=ticket)["invocation"]
    monkeypatch.setattr(type(engine._harness), "_spawn_run", lambda _self, _inv, run, _token: {"run": run})
    first = engine.harness_launch(token=project.token, invocation=inv, prior_value="none")
    with engine.store.session() as session:  # past the launch grace, with no supervisor record: unconfirmed
        session.state["invocations"][inv]["runs"][-1]["launched_at"] = "2000-01-01T00:00:00Z"
        session.commit(Transition(op="test.expire_launch_grace", actor={"kind": "test"}, summary="age the run"))
    relaunch = ["harness", "launch", inv, "--prior-value", first["run"]]
    every = engine.harness_status()
    [row] = [r for r in every["runs"] if r["invocation"] == inv]
    assert K.relaunchable(row["status"]) and row["launch_argv"] == relaunch
    assert row["launch_purpose"] == purposes.purpose(relaunch) and "launch_argv" not in every
    named = engine.harness_status(inv)
    assert named["launch_argv"] == relaunch and "launch_argv" not in named["runs"][-1]  # named: the answer's, once
    assert P.offered_problems({"every": every, "named": named}) == []
    assert re.search(r"rotates its credential", named["launch_purpose"])
