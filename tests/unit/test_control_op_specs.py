"""The revision contract is keyed by control operation, independent of stage primitives."""

from __future__ import annotations

import ast
import hashlib
import json
from contextlib import nullcontext
from importlib import import_module
from inspect import Parameter, signature
from pathlib import Path
from types import SimpleNamespace

import pytest

from aew.engine import primitives as P
from aew.schemas import schema

ENGINE = Path(P.__file__).resolve().parent
SOURCE = ENGINE.parent
UNCHECKED = {"anomaly.record", "steering.raise", "custody.register", "integrate.route",
             "harness.stop", "harness.send", "harness.interrupt"}
FORWARDERS = {("api.py", "lead_txn"), ("validation_ops.py", "txn")}
TRANSACTION_COMMITS = {("base.py", "lead_txn"), ("base.py", "custody_txn"), ("base.py", "operator_txn")}


def _strings(node, bindings, seen=frozenset()):
    """Resolve literal names and both arms of a conditional, or mark the expression unreadable."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return {node.value}
    if isinstance(node, ast.IfExp):
        return _strings(node.body, bindings, seen) | _strings(node.orelse, bindings, seen)
    if isinstance(node, ast.Name) and node.id in bindings and node.id not in seen:
        return _strings(bindings[node.id], bindings, seen | {node.id})
    return {None}


class EntryScan(ast.NodeVisitor):
    def __init__(self, file):
        self.file = file
        self.function = None
        self.bindings = {}
        self.entries = set()
        self.unreadable = set()
        self.forwarders = set()
        self.unchecked = set()
        self.calls = []

    def visit_FunctionDef(self, node):
        previous = self.function, self.bindings
        self.function, self.bindings = node.name, self.bindings.copy()
        self.generic_visit(node)
        self.function, self.bindings = previous

    def visit_Assign(self, node):
        for target in node.targets:
            if isinstance(target, ast.Name):
                self.bindings[target.id] = node.value
        self.generic_visit(node)

    def _record(self, expression, line, *, checked=True):
        values = _strings(expression, self.bindings)
        if None in values:
            self.unreadable.add((self.file, line, ast.unparse(expression) if expression else "<missing>"))
        for value in values - {None}:
            (self.entries if checked and value not in UNCHECKED else self.unchecked).add(value)

    def visit_Call(self, node):
        if isinstance(node.func, ast.Attribute):
            name = node.func.attr
            if name in {"lead_txn", "txn", "custody_txn", "operator_txn"}:
                location = self.file, self.function
                position = 1
                expr = node.args[position] if len(node.args) > position else next(
                    (kw.value for kw in node.keywords if kw.arg == "op"), None)
                if location in FORWARDERS and isinstance(expr, ast.Name) and expr.id == "op":
                    self.forwarders.add(location)
                else:
                    self._record(expr, node.lineno, checked=name != "custody_txn")
            if name == "commit":
                transition = node.args[0] if node.args else next(
                    (kw.value for kw in node.keywords if kw.arg == "transition"), None)
                if isinstance(transition, ast.Name):
                    transition = self.bindings.get(transition.id, transition)
                if (isinstance(transition, ast.Call) and isinstance(transition.func, ast.Name)
                        and transition.func.id == "Transition"):
                    expr = next((kw.value for kw in transition.keywords if kw.arg == "op"), None)
                    location = self.file, self.function
                    if location in TRANSACTION_COMMITS and expr and ast.unparse(expr) == "ctx.op or op":
                        pass  # the callers are enumerated separately, including custody
                    elif location == ("harness_ops.py", "_lead_request") and expr and (
                        ast.unparse(expr) == "f'harness.{kind}'"
                    ):
                        self.calls.append(node.lineno)
                    else:
                        self._record(expr, node.lineno)
                else:
                    self.unreadable.add((self.file, node.lineno, ast.unparse(node)))
            if name == "_record_lead" and self.function == "message_record_lead":
                self.entries.add(self.function.replace("_", ".", 1))
        self.generic_visit(node)


def _scan(path, source):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path.relative_to(source)))
    scan = EntryScan(path.name if path.parent == source / "engine" else path.relative_to(source).as_posix())
    scan.visit(tree)
    for line in scan.calls:
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
                 and isinstance(n.func, ast.Attribute) and n.func.attr == "_lead_request"]
        kinds = [_strings(call.args[2] if len(call.args) > 2 else None, {}) for call in calls]
        if not kinds or any(None in values for values in kinds):
            scan.unreadable.add((scan.file, line, "harness.{kind}"))
        else:
            scan.unchecked.update(f"harness.{kind}" for values in kinds for kind in values)
    return scan


def _enumerate_entries(source):
    entries = set()
    unchecked = set()
    forwarders = set()
    unreadable = set()
    for path in source.rglob("*.py"):
        scan = _scan(path, source)
        entries.update(scan.entries)
        unchecked.update(scan.unchecked)
        forwarders.update(scan.forwarders)
        unreadable.update(scan.unreadable)
    return entries, unchecked, forwarders, unreadable


def _static_entries():
    entries, unchecked, forwarders, unreadable = _enumerate_entries(SOURCE)
    assert not unreadable
    assert forwarders == FORWARDERS
    assert unchecked == UNCHECKED
    return entries


def test_control_op_specs_match_static_entry_sites():
    entries = _static_entries()
    assert entries == P.CONTROL_OP_SPECS.keys()
    assert len(entries) == 77


def test_the_request_index_accepts_exactly_the_create_ops_that_declare_request_ids():
    operations = schema("control")["properties"]["control_requests"]["properties"]["operations"]
    assert set(operations["propertyNames"]["enum"]) == {
        name for name, specs in P.CONTROL_OP_SPECS.items() if any(spec.request_id for spec in specs)
    }


def test_static_scan_reports_undeclared_and_unreadable_entries():
    scan = EntryScan("planted.py")
    scan.visit(ast.parse(
        'OP = "checkpoint"\n'
        'def planted(k, choice):\n'
        '    name = OP if choice else "unknown.write"\n'
        '    k.lead_txn(token, name)\n'
        '    k.lead_txn(token, compute_op())\n'
    ))
    assert scan.entries & P.CONTROL_OP_SPECS.keys() == {"checkpoint"}
    assert scan.entries - P.CONTROL_OP_SPECS.keys() == {"unknown.write"}
    assert scan.unreadable == {("planted.py", 5, "compute_op()")}


@pytest.mark.parametrize(("module", "body", "op"), [
    ("surface/planted_review.py", 'engine.lead_txn(token, "planted.facade")', "planted.facade"),
    ("engine/planted_review.py", 's.commit(Transition(op="planted.direct", actor=actor, summary="x"))',
     "planted.direct"),
])
def test_planted_control_entries_are_found_in_new_modules(tmp_path, module, body, op):
    path = tmp_path / module
    path.parent.mkdir()
    path.write_text(f"def planted():\n    {body}\n", encoding="utf-8")
    entries, unchecked, forwarders, unreadable = _enumerate_entries(tmp_path)
    assert not (unchecked or forwarders or unreadable)
    assert entries - P.CONTROL_OP_SPECS.keys() == {op}


def test_control_op_specs_keep_the_scoped_primitive_declarations():
    # E329 changes idempotency scopes to the binding each primitive uses. Keep all fields pinned in the snapshot.
    declared = {name: P.spec_for(name) for name in P.SPECS}
    # E157 adds one primitive, appended like the checkpoint. The pre-existing primitives must still match the snapshot.
    intake = {"requirements.propose": "objective_draft", "requirements.trace": "requirements_digest_and_plan",
              "requirements.ask": "requirements_digest_and_question_ids"}
    consult = {"consult.start": P.PrimitiveSpec(
                   "consult.start", P.JUDGMENT_BEARING, ("consult_question",), P.POLICY, (),
                   "control_state+workspace+credential", "active_attempt", "work.dispatch"),
               "consult.show": P.PrimitiveSpec(
                   "consult.show", P.MECHANICAL, (), ("gates",), (), "control_state+credential+harness_process",
                   "current_attempt_record", None)}
    previous = {name: spec for name, spec in declared.items() if name not in {"report.write", *intake, *consult}}
    digest = hashlib.sha256(json.dumps(previous, sort_keys=True).encode()).hexdigest()
    assert digest == "0801cc392ce0606707867dede8debc09f61e4ab20e338523a03985288726cdb7"
    assert declared["report.write"] == P.PrimitiveSpec(
        "report.write", P.MECHANICAL, (), (), (), "control_state", "append", None,
    )
    for name, spec in consult.items():  # the Lead's consult (A-58 CL-R03): two primitives, added together
        assert declared[name] == spec
    for name, binding in intake.items():
        assert declared[name] == P.PrimitiveSpec(
            name, P.JUDGMENT_BEARING, ("requirements_intake",), (), (), "control_state", binding, None,
        )
    assert declared == P.SPECS
    for name in (P.CONTROL_OP_SPECS.keys() - declared.keys()) | {"unknown.write"}:
        assert P.spec_for(name) == P.PrimitiveSpec(
            name, P.JUDGMENT_BEARING, ("undeclared",), (), (), "unknown", "unknown", None, False,
        )


# Exercise the operation handlers independently of the source scan. The recorder
# stops at the transaction boundary, before any handler can mutate state.
TRANSACTION_HANDLERS = {
    ("api", "ProjectAdmin"): "authority_accept authority_reject manifest_adopt",
    ("consult_ops", "Consults"): "consult_start consult_show",
    ("disposition_ops", "Dispositions"): "dispose",
    ("evidence_ops", "EvidenceCommands"): (
        "_invoke_request _invoke_ticket invoke_cancel _ingest_ticket_review _ingest_ticket_verification "
        "_classify_ticket_verification waive"
    ),
    ("gate_ops", "GateRepair"): "gate_replace",
    ("scope_ops", "ScopeCorrections"): "scope_add",
    ("harness_ops", "Harness"): "harness_launch",
    ("hierarchy_ops", "Hierarchy"): (
        "invoke_evidence_unit ingest_evidence_unit_report classify_parent_verification "
        "work_close work_cancel work_move work_promote work_depend"
    ),
    ("history_ops", "HistoryCommands"): "history_load history_audit",
    ("integration_ops", "Integration"): (
        "integrate_prepare integrate_defer integrate_requeue integrate_reorder "
        "integrate_publish _finish_publish integrate_reconcile"
    ),
    ("lead_ops", "Lead"): "lead_handoff_offer lead_handoff_cancel lead_release",
    ("migrate_ops", "Migration"): "_upgrade_v2",
    ("nonmutating_ops", "NonMutating"): (
        "work_acknowledge_input work_dispatch work_redispatch evidence_ingest work_accept "
        "invoke_evidence_unit ingest_evidence_unit_report plan_adopt plan_assess plan_reconfirm"
    ),
    ("reports", "Reports"): "write",
    ("requirement_ops", "RequirementIntake"): "propose trace ask answer approve",
    ("plan_assurance", "PlanAssurance"): "decide",
    ("resume_ops", "Resume"): "checkpoint",
    ("role_ops", "Roles"): "work_staff",
    ("stage_intents", "StageIntents"): "open stop close abandon continue_",
    ("steering", "Steering"): "lower request",
    ("validation_ops", "Validation"): "_pin _commit_txn _abandon _end_infra _release_unavailable breaker_reset",
    ("workspace_ops", "Assignment"): "work_assign",
    ("work_ops", "WorkCommands"): "work_create work_reclassify plan_propose plan_accept work_transition work_reconcile",
}

HANDLER_CASES = {
    "decide": [{"risk_class": 1}],
    # Each with the Lead's credential, and as the operator's own transaction with none (register E331).
    "authority_accept": [{"klass": "contracts", "decided_by": "lead", "token": "synthetic"},
                         {"klass": "contracts", "decided_by": "operator", "token": None,
                          "authorization": {"authorized_by": "operator-tty"}}],
    "authority_reject": [{"decided_by": "lead", "token": "synthetic"},
                         {"decided_by": "operator", "token": None, "authorization": {"authorized_by": "operator-tty"}}],
    "manifest_adopt": [{"authorization": {"authorized_by": "operator-tty"}, "token": "synthetic"},
                       {"authorization": {"authorized_by": "operator-tty"}, "token": None}],
    "dispose": [{"choice": "accept_risk", "follow_up": None}],
    "consult_start": [{"card": "investigator", "question": "Where is the lock taken?"}],
    "consult_show": [{"work_id": "C-1"}],
    "waive": [{"gate": "gate"}],
    "work_depend": [{"add": ["T-0002"]}],
    "work_create": [{"kind": "epic", "risk_class": 1}],
    "work_reclassify": [{"risk_class": 2}],
    "history_audit": [{"token": "synthetic"}],
    "open": [{"ingress": "test", "plan": [{}], "base_class": P.MECHANICAL, "effective_class": P.MECHANICAL}],
    "lower": [{"mode": "crawl"}],
    "request": [{"kind": "raise"}],
    "_ingest_ticket_verification": [{"scope": "ticket"}, {"scope": "integration"}],
    "ingest_evidence_unit_report": [{"kind": "review"}, {"kind": "verify"}],
}


class ReachedTransaction(BaseException):
    pass


def _call_handler(handler, supplied):
    args = []
    kwargs = {}
    for name, param in signature(handler).parameters.items():
        if name not in supplied and param.default is not Parameter.empty:
            continue
        value = supplied.get(name, "synthetic")
        if param.kind == Parameter.POSITIONAL_ONLY:
            args.append(value)
        else:
            kwargs[name] = value
    handler(*args, **kwargs)


def test_control_op_specs_match_runtime_transaction_entries(monkeypatch, tmp_path):
    from aew.engine import api, consult_ops, history_ops, migrate_ops, validation_ops
    from aew.engine.base import V2

    seen = set()

    def record(token, op, **kwargs):
        seen.add(op)
        raise ReachedTransaction

    state = {
        "schema": V2, "revision": 1,
        "cold": {"root": {"count": 0, "head_h": "root"}},
        "work": {"synthetic": {"queue_entry": "Q-1"},
                 "C-1": {"mode": "consult", "state": "RUNNING", "execution": {"record": {"id": "EV-1"}}}},
        "queue": {"entries": {"Q-1": {"work": "synthetic"}}, "lease": {"entry": "Q-1", "reconcile": True}},
    }
    session = SimpleNamespace(state=state, revision=1)
    store = SimpleNamespace(current=lambda: state, session=lambda: nullcontext(session))
    k = SimpleNamespace(lead_txn=record, operator_txn=record, store=store, aew_root=tmp_path,
                        archived_credential=None)
    monkeypatch.setattr(history_ops, "require_lead", lambda *a, **kw: None)
    monkeypatch.setattr(migrate_ops, "require_lead", lambda *a, **kw: None)
    for (module, owner), methods in TRANSACTION_HANDLERS.items():
        cls = getattr(import_module(f"aew.engine.{module}"), owner)
        obj = cls.__new__(cls)
        obj.k = k
        if cls is history_ops.HistoryCommands:
            obj.cold = SimpleNamespace(tail_bytes=lambda: b"", verify=lambda *a, **kw: SimpleNamespace(
                entries=0, records=0, problems=[], damaged=[]))
        if cls is migrate_ops.Migration:
            obj.archive = SimpleNamespace(legacy_units=lambda state: ["old"])
        if cls is consult_ops.Consults:  # the card and the record it shows are read before the transaction
            catalog = SimpleNamespace(get=lambda _: SimpleNamespace(id="investigator", archetype="investigator"))
            obj.roles = SimpleNamespace(role_catalog=lambda catalog=catalog: catalog)
            obj._shown = lambda work_id, evidence_id: {"id": evidence_id}
        for method in methods.split():
            for case in HANDLER_CASES.get(method, [{}]):
                values = {"who": validation_ops.Principal(validation_ops.LEAD, "synthetic"), **case}
                with pytest.raises(ReachedTransaction):
                    _call_handler(getattr(obj, method), values)

    _record_non_transaction_entries(k, seen, monkeypatch)
    assert seen == _static_entries()
    facade = api.Engine.__new__(api.Engine)
    facade._k = k
    with pytest.raises(ReachedTransaction):
        facade.lead_txn("synthetic", "unknown.write")
    assert seen - P.CONTROL_OP_SPECS.keys() == {"unknown.write"}


def _record_non_transaction_entries(k, seen, monkeypatch):
    from aew import switch_offer
    from aew.engine import coordination_ops, lead_ops, migrate_ops
    from aew.engine.base import V1

    def commit(transition, **kwargs):
        seen.add(transition.op)
        raise ReachedTransaction

    def record_message(*args, **kwargs):
        seen.add(writer.message_record_lead.__name__.replace("_", ".", 1))
        raise ReachedTransaction

    def nothing(*args, **kwargs):
        return None

    state = {
        "schema": V1, "revision": 1, "invocations": {}, "work": {}, "tokens": {},
        "lead": {"status": "vacant", "generation": 1, "session_label": None,
                 "handoff": {"carry_invocations": [], "record": "handoff"}},
    }
    session = SimpleNamespace(state=state, revision=1, commit=commit)
    k.store = SimpleNamespace(current=lambda: state, session=lambda: nullcontext(session), root=k.aew_root)
    k.check_manifest_pin = nothing
    k.new_decision = lambda *a, **kw: "decision"
    k.project_id = "synthetic"
    k.finalizers = SimpleNamespace(run=nothing)

    archive = SimpleNamespace(end_lead_credentials=nothing, archived_credential=nothing)
    queue = SimpleNamespace(sync=nothing)
    coordination = SimpleNamespace(seal_ending=nothing, register_on_migrate=nothing)
    lead = lead_ops.Lead(k, archive=archive, queue=queue, coordination=coordination)
    monkeypatch.setattr(lead, "_new_lead", lambda *args: "synthetic")
    monkeypatch.setattr(lead_ops, "verify_offer", lambda *args: "offer")
    monkeypatch.setattr(lead_ops.operator, "authorize", lambda *args: {"authorized_by": "operator-tty"})
    with pytest.raises(ReachedTransaction):
        lead.lead_acquire()
    state["lead"]["status"] = "active"
    with pytest.raises(ReachedTransaction):
        lead.lead_handoff_accept(offer="synthetic")
    with pytest.raises(ReachedTransaction):
        lead.lead_takeover(reason="synthetic")

    state["lead"]["start"] = {"generation": 1}
    monkeypatch.setattr(lead, "_check_resume", nothing)
    monkeypatch.setattr(lead_ops.seat, "read_leftovers", lambda *args: [])
    monkeypatch.setattr(switch_offer, "may_ask", lambda: True)
    with pytest.raises(ReachedTransaction):
        lead.lead_resume()

    steering = SimpleNamespace(register_on_migrate=nothing)
    migration = migrate_ops.Migration(k, hierarchy=None, archive=archive, coordination=coordination,
                                      steering=steering)
    monkeypatch.setattr(migration, "discard_unreachable", lambda: [])
    with pytest.raises(ReachedTransaction):
        migration.migrate(token="synthetic")

    writer = coordination_ops.Coordination(k, archive=archive)
    monkeypatch.setattr(coordination_ops, "require_lead", lambda *a, **kw: {"generation": 1})
    monkeypatch.setattr(writer, "_require_recordable", nothing)
    monkeypatch.setattr(writer, "_invocation", lambda *a: {"work_unit": "T-0001"})
    monkeypatch.setattr(coordination_ops, "read_thread",
                        lambda *a: SimpleNamespace(messages=[], facts=[], by_id=dict, invocation="INV-0001"))
    monkeypatch.setattr(writer, "_require_recipient", nothing)
    monkeypatch.setattr(writer, "_require_room", nothing)
    monkeypatch.setattr(writer, "_check_refs", nothing)
    monkeypatch.setattr(writer, "_record", nothing)
    monkeypatch.setattr(writer, "_write", record_message)
    with pytest.raises(ReachedTransaction):
        writer.message_record_lead(token="synthetic", to="INV-0001", body="synthetic")


def test_journal_labels_follow_the_spec_of_the_entered_operation():
    expected = {
        "integration_ops.py": {
            "_moved_head": {"integrate.stale", "integrate.rebuild"},
            "integrate_publish": {"integrate.superseded"},
            "_finish_publish": {"integrate.withdrawn", "integrate.stale"},
        },
        "evidence_ops.py": {"_ingest_ticket_verification": {"verify.ingest"}},
    }
    covers = {
        "integrate.stale": {"integrate.publishing", "integrate.publish"},
        "integrate.rebuild": {"integrate.publishing", "integrate.publish"},
        "integrate.superseded": {"integrate.publishing"},
        "integrate.withdrawn": {"integrate.publish"},
        "verify.ingest": {"verify.ingest.integration"},
    }
    actual = {}
    actual_covers = {}
    for path in ENGINE.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        functions = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)]
        for fn in functions:
            labels = {ast.literal_eval(node.value) for node in ast.walk(fn)
                      if isinstance(node, ast.Assign)
                      and any(ast.unparse(target) == "ctx.op" for target in node.targets)}
            if labels:
                actual.setdefault(path.name, {})[fn.name] = labels
                callers = [fn] if fn.name != "_moved_head" else [
                    other for other in functions
                    if any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                           and node.func.attr == fn.name for node in ast.walk(other))
                ]
                for caller in callers:
                    scan = EntryScan(path.name)
                    scan.visit(caller)
                    assert not scan.unreadable
                    for label in labels:
                        actual_covers.setdefault(label, set()).update(scan.entries - {label})
    assert actual == expected
    assert actual_covers == covers
    for entries in covers.values():
        assert entries <= P.CONTROL_OP_SPECS.keys()


def test_the_operators_family_is_exactly_the_ops_its_transaction_is_opened_with():
    """Review of #641, point 4: `authority.OPERATOR_OPS` owns the operator's closed family (register E331), and the
    engine opens `operator_txn` with those ops and no other, each a declared control op."""
    from aew.engine.authority import OPERATOR_OPS

    opened = set()
    for path in SOURCE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "operator_txn":
                op = node.args[1] if len(node.args) > 1 else None
                assert isinstance(op, ast.Constant), f"{path.name}:{node.lineno}: an operator_txn op is a literal"
                opened.add(op.value)
    assert opened == OPERATOR_OPS and OPERATOR_OPS <= P.CONTROL_OP_SPECS.keys()
