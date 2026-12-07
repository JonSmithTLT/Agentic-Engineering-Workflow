"""The typed Lead surface's catalog and result contract (F15.1, typed-lead-surface-design-v0.2 §3): closed schemas,
the catalog against the dispatch registry, effective-class promotion, auto-run eligibility and the adapter's input
errors. No project is needed here; the runner and projection are exercised in test_surface_runner.py."""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from aew import roles
from aew.engine.dispatch import ENTRYPOINTS
from aew.engine.primitives import JUDGMENT_BEARING, MECHANICAL, POLICY_RESOLVED
from aew.errors import ValidationFailed
from aew.knowledge import evidence as E
from aew.schemas import _validator, validate_def
from aew.surface import contract, run
from aew.surface.classify import (
    AUTO_RUN,
    AVAILABLE,
    BLOCKED,
    UNKNOWN,
    auto_run_set,
    auto_runnable,
    effective_class,
)
from aew.surface.context import NORMAL, RECOVERY, SurfaceContext
from aew.surface.contract import Tool
from aew.surface.validate import AdapterInputError, check_call

SRC = Path(__file__).resolve().parents[2] / "src" / "aew"
CATALOGS = [pytest.param(contract.catalog(s, presentation=p), id=f"{'on' if s else 'off'}-{p}")
            for s in (frozenset(), contract.ALL_SWITCHES) for p in ("standard", "compact")]


def _object_schemas(schema: Any):
    if isinstance(schema, dict):
        if schema.get("type") == "object" and "properties" in schema:
            yield schema
        for v in schema.values():
            yield from _object_schemas(v)
    elif isinstance(schema, list):
        for v in schema:
            yield from _object_schemas(v)


def _property_names(schema: Any):
    if isinstance(schema, dict):
        yield from (schema.get("properties") or {})
        for v in schema.values():
            yield from _property_names(v)
    elif isinstance(schema, list):
        for v in schema:
            yield from _property_names(v)


# ---------------------------------------------------------------------------------------------- schemas


@pytest.mark.parametrize("catalog", CATALOGS)
def test_every_argument_schema_is_valid_and_closed(catalog):
    for t in catalog.values():
        Draft202012Validator.check_schema(t.input_schema)
        objects = list(_object_schemas(t.input_schema))
        assert objects, t.name
        for obj in objects:
            assert obj.get("additionalProperties") is False, f"{t.name}: an open object schema"
        assert t.description and len(t.description) < 300, t.name  # context cost: short, specific


@pytest.mark.parametrize("catalog", CATALOGS)
def test_ticket_draft_describes_the_implementer_cards_without_restricting_project_cards(catalog):
    schema = catalog["ticket_draft"].input_schema
    card = schema["properties"]["card"]
    listed, default = card["description"].removeprefix("Built-in implementer cards: ").split(". Default: ")
    assert listed.split(", ") == sorted(c.id for c in roles.builtin_cards().values() if c.archetype == "implementer")
    assert default == f"{roles.default_card('implementer')}."
    assert {k: v for k, v in card.items() if k != "description"} == {"type": "string", "minLength": 1}
    assert "card" not in schema["required"]


def test_the_result_schema_is_valid_and_every_object_in_it_is_closed():
    schema = _validator("surface").schema
    for obj in _object_schemas(schema):
        assert obj.get("additionalProperties") is False, obj


@pytest.mark.parametrize("catalog", CATALOGS)
def test_the_retired_revision_is_absent_from_every_tool(catalog):
    for t in catalog.values():
        assert "expect_rev" not in _property_names(t.input_schema), t.name


@pytest.mark.parametrize("catalog", CATALOGS)
def test_no_argument_can_carry_a_credential(catalog):
    shaped = ("token", "key", "secret", "offer", "credential", "password")
    for t in catalog.values():
        for name in _property_names(t.input_schema):
            assert not any(s in name.lower() for s in shaped), (t.name, name)


def test_checkpoint_text_is_bounded():
    ctx_profile = NORMAL
    with pytest.raises(AdapterInputError) as exc:
        check_call("checkpoint", {"note": "x" * (contract.NOTE_MAX + 1)}, ctx_profile)
    assert exc.value.code == "INVALID_ARGUMENTS"
    with pytest.raises(AdapterInputError):
        check_call("checkpoint", {"next": "x" * (contract.NEXT_MAX + 1)}, ctx_profile)
    check_call("checkpoint", {"note": "x" * contract.NOTE_MAX, "next": "y" * contract.NEXT_MAX},
               ctx_profile)


# ---------------------------------------------------------------------------------------------- the catalog


def test_the_catalog_is_the_v1_catalog():
    assert list(contract.TOOLS) == [
        "status", "resume", "work_show", "harness_status", "harness_wait", "checkpoint", "report_write",
        "steering",
        "resolve", "cli",
        "ticket_draft", "ticket_start", "ticket_request_review", "ticket_request_verification", "ticket_prepare",
        "integration_publish"]
    designed = {t.name for t in contract.TOOLS.values() if not t.built}
    # The stages and publication are built with the journal (F15.2): E5a builds ticket_draft and ticket_start, E5b
    # the two request stages, E6a ticket_prepare and integration_publish.
    assert designed == set()


def test_a_designed_row_is_refused_before_the_runner(monkeypatch):
    """No catalog row is DESIGNED since E6a; a row that is would be refused as TOOL_NOT_BUILT, never run."""
    designed = contract.TOOLS["integration_publish"]._replace(status=contract.DESIGNED)
    monkeypatch.setitem(contract.TOOLS, "integration_publish", designed)
    with pytest.raises(AdapterInputError) as refused:
        check_call("integration_publish", {"work_id": "T-0001", "prepared_candidate": "c"}, NORMAL)
    assert refused.value.code == "TOOL_NOT_BUILT"
    assert "integration_publish" not in {t.name for t in contract.exposed(NORMAL)}


@pytest.mark.parametrize("catalog", CATALOGS)
def test_dispatching_tools_name_a_registered_entrypoint_and_the_launch_and_no_other_tool_does(catalog):
    for t in catalog.values():
        reached = set(t.expands_to) & set(ENTRYPOINTS)
        assert bool(reached) == t.dispatches, (t.name, reached)
        if t.dispatches:
            assert "dispatch.launch" in t.expands_to, f"{t.name}: a dispatching stage always launches (custody)"


@pytest.mark.parametrize("catalog", CATALOGS)
def test_judgment_bearing_rows_name_their_judgments_and_others_name_none(catalog):
    for t in catalog.values():
        if t.base_class == JUDGMENT_BEARING:
            assert t.required_judgments, t.name
        else:
            assert not t.required_judgments, t.name
        for p in t.promotes:
            assert p in t.input_schema["properties"], (t.name, p)


@pytest.mark.parametrize("catalog", CATALOGS)
def test_only_workflow_advancing_rows_are_progression_rows(catalog):
    from aew.engine.primitives import spec_for

    assert contract.NON_PROGRESSION_STAGES == {"checkpoint": "records a note", "report_write": "records a Lead report",
                                               "steering": "changes the steering mode",
                                               "message_send": "records a message"}
    for t in catalog.values():
        if t.name in contract.NON_PROGRESSION_STAGES:
            assert t.base_class == MECHANICAL and not t.dispatches
            assert all(spec_for(p).guard_id is None for p in t.expands_to)
        if t.kind in (contract.QUERY, contract.WAIT, contract.PRIMITIVE) or t.name in contract.NON_PROGRESSION_STAGES:
            assert not t.progression, t.name
        elif t.kind in (contract.STAGE, contract.DECISION):
            assert t.progression, t.name


def test_every_built_tool_has_a_runner_and_every_runner_a_built_tool():
    from aew.surface import stage

    # A built stage of several primitives runs through its planner and the stage executor (M4-E E5a); every other
    # built tool through its runner. Never both.
    assert not set(run.RUNNERS) & set(stage.STAGES)
    assert set(run.RUNNERS) | set(stage.STAGES) == {
        t.name for t in contract.catalog(contract.ALL_SWITCHES).values() if t.built}


def test_the_normal_profile_never_offers_the_cli_escape():
    assert contract.TOOLS["cli"].profiles == (RECOVERY,)
    assert "cli" not in {t.name for t in contract.exposed(NORMAL)}
    assert all(t.built for t in contract.exposed(RECOVERY))


def test_the_catalogs_engine_vocabulary_mirrors_the_engine():
    from aew.engine import primitives

    assert contract.OPERATION_CLASSES == primitives.OPERATION_CLASSES
    assert (contract.MECHANICAL, contract.POLICY_RESOLVED, contract.JUDGMENT_BEARING) == (
        primitives.MECHANICAL, primitives.POLICY_RESOLVED, primitives.JUDGMENT_BEARING)


def test_explain_takes_a_stage_with_that_stages_own_arguments():
    """M4-E E4: a stage's arguments are checked against its own schema; `work_id` may be given
    once, beside the stage."""
    assert check_call("work_show", {"explain": True, "stage": "ticket_start", "work_id": "T-0001"},
                      NORMAL).name == "work_show"
    assert check_call("work_show", {"explain": True, "stage": "ticket_start", "work_id": "T-0001",
                                  "arguments": {"work_id": "T-0001"}}, NORMAL)  # the same unit twice is fine
    assert check_call("work_show", {"explain": True, "stage": "ticket_draft",
                                   "arguments": {"title": "t", "risk_class": 1}}, NORMAL)
    assert check_call("work_show", {"explain": True, "stage": "integration_publish",
                                  "arguments": {"work_id": "T-0001", "prepared_candidate": "c"}}, NORMAL)


def test_explain_offers_only_entrypoints_a_decision_can_be_asked_of():
    offered = contract.TOOLS["work_show"].input_schema["properties"]["entrypoint"]["enum"]
    assert set(offered) == {n for n, e in ENTRYPOINTS.items() if e.covered_by is None}
    assert "dispatch.launch" not in offered and "lead_broker.relay" not in offered


# ---------------------------------------------------------------------------------------------- classification

SYNTHETIC = Tool("synthetic_start", contract.STAGE, POLICY_RESOLVED, "a declared-primitive stage",
                 contract._obj({"execution": contract.EXECUTION}),
                 expands_to=("work.assign", "harness.launch"), promotes=("execution",), dispatches=True,
                 mutates=True, progression=True)


@pytest.mark.parametrize(("t", "arguments", "want"), [
    (SYNTHETIC, {}, POLICY_RESOLVED),
    (SYNTHETIC, {"execution": {"model": "p/m"}}, JUDGMENT_BEARING),  # an override promotes
    (contract.TOOLS["status"], {}, MECHANICAL),
    (contract.TOOLS["checkpoint"], {}, MECHANICAL),
    (contract.TOOLS["cli"], {"argv": ["status"]}, JUDGMENT_BEARING),
    (contract.TOOLS["ticket_request_verification"], {}, JUDGMENT_BEARING),
    (contract.TOOLS["integration_publish"], {}, JUDGMENT_BEARING),
    # Its primitives are declared (M4-E E5a): policy-resolved, unless an execution override promotes it.
    (contract.TOOLS["ticket_start"], {"work_id": "T-0001"}, POLICY_RESOLVED),
    (contract.TOOLS["ticket_start"], {"work_id": "T-0001", "execution": {"model": "p/m"}},
     JUDGMENT_BEARING),
    (contract.TOOLS["ticket_draft"], {"title": "t", "risk_class": 1}, JUDGMENT_BEARING),
    # Its expansion names primitives nobody has declared yet (E5b declares them): fail closed.
    (contract.TOOLS["ticket_request_verification"], {"work_id": "T-0001"}, JUDGMENT_BEARING),
    (None, {}, JUDGMENT_BEARING),
])
def test_the_effective_class_never_drops_below_the_base_and_fails_closed(t, arguments, want):
    assert effective_class(t, arguments) == want
    if t is not None:
        order = (MECHANICAL, POLICY_RESOLVED, JUDGMENT_BEARING)
        assert order.index(effective_class(t, arguments)) >= order.index(t.base_class)


@pytest.mark.parametrize("catalog", CATALOGS)
def test_auto_runnable_is_only_a_built_legal_non_judgment_progression_row(catalog):
    built = SYNTHETIC
    assert auto_runnable(built, AVAILABLE, POLICY_RESOLVED)
    assert not auto_runnable(built, AVAILABLE, JUDGMENT_BEARING)
    assert not auto_runnable(built, BLOCKED, POLICY_RESOLVED)
    assert not auto_runnable(built, UNKNOWN, POLICY_RESOLVED)  # UNKNOWN is never runnable, never BLOCKED either
    assert not auto_runnable(built._replace(status=contract.DESIGNED), AVAILABLE, POLICY_RESOLVED)
    assert not auto_runnable(None, AVAILABLE, MECHANICAL)
    for t in catalog.values():  # queries, wait, non-progression writes and cli: never workflow advancement
        if not t.progression:
            assert not auto_runnable(t, AVAILABLE, MECHANICAL), t.name
    assert "profile" not in auto_runnable.__code__.co_varnames  # presentation never decides eligibility


@pytest.mark.parametrize("catalog", CATALOGS)
def test_only_the_two_declared_steps_auto_run_each_called_without_execution(catalog):
    """Register E83 (R01-38; R-DEC-04): the shipped stages `auto_runnable` can admit are exactly the declared set,
    ticket_start and ticket_request_review, so a stage that joins or leaves it fails here (the derived set calls
    `auto_runnable` itself), in every catalog, so a switched-on row never joins it; and each is admitted only when
    called without `execution`, which promotes it to judgment-bearing. (That only Run lets them run unconfirmed is the
    steering loop's rule, tested in tests/integration/test_steering_loop.py.)"""
    assert auto_run_set(catalog) == AUTO_RUN == {"ticket_start", "ticket_request_review"}
    for name in sorted(AUTO_RUN):
        t = catalog[name]
        assert "execution" in t.promotes, name
        assert not auto_runnable(t, AVAILABLE, effective_class(t, {"execution": {}})), name


def test_the_schema_refuses_an_auto_runnable_wait_or_unknown_action():
    action = {"action": "harness_wait", "kind": "wait", "arguments": {"runs": ["R-1"]},
              "operation_class": MECHANICAL, "availability": AVAILABLE, "callable": True, "auto_runnable": False,
              "reason_codes": [], "cli_fallback": None}
    validate_def("surface", "action", action, source="test")
    for bad in ({**action, "auto_runnable": True},
                {**action, "kind": "stage", "availability": UNKNOWN, "auto_runnable": True},
                {**action, "kind": "stage", "operation_class": JUDGMENT_BEARING, "auto_runnable": True}):
        with pytest.raises(ValidationFailed):
            validate_def("surface", "action", bad, source="test")


def test_a_decision_never_carries_a_default():
    decision = {"decision": "PUBLISH", "subject": "T-0001", "owner": "operator", "evidence": [], "tool": None,
                "arguments": None, "availability": UNKNOWN, "default": "NONE", "cli_fallback": None}
    validate_def("surface", "decision", decision, source="test")
    with pytest.raises(ValidationFailed):
        validate_def("surface", "decision", {**decision, "default": "PUBLISH"}, source="test")


# ---------------------------------------------------------------------------------------------- adapter input errors


@pytest.mark.parametrize(("name", "arguments", "profile", "code"), [
    ("no_such_tool", {}, NORMAL, "UNKNOWN_TOOL"),
    (7, {}, NORMAL, "UNKNOWN_TOOL"),
    ("ticket_prepare", {}, NORMAL, "INVALID_ARGUMENTS"),  # names no Ticket
    ("ticket_start", {"work_id": "T-0001", "bogus": 1}, NORMAL, "INVALID_ARGUMENTS"),
    ("ticket_draft", {"title": "t"}, NORMAL, "INVALID_ARGUMENTS"),  # no class
    ("integration_publish", {"work_id": "T-0001"}, RECOVERY, "INVALID_ARGUMENTS"),  # no candidate
    # M4-E E5b: only the follow_up choice takes, and needs, the Ticket that follows it up
    ("resolve", {"subject": "ANM-0001", "choice": "follow_up", "rationale": "r"}, NORMAL,
     "INVALID_ARGUMENTS"),
    ("resolve", {"subject": "ANM-0001", "choice": "accept_risk", "follow_up": "T-0002",
                 "rationale": "r"}, NORMAL, "INVALID_ARGUMENTS"),
    ("resolve", {"subject": "SI-0001", "choice": "abandon", "follow_up": "T-0002",
                 "rationale": "r"}, NORMAL, "INVALID_ARGUMENTS"),
    ("resolve", {"subject": "ANM-0001", "choice": "follow_up", "follow_up": "not a ticket",
                 "rationale": "r"}, NORMAL, "INVALID_ARGUMENTS"),
    # ITEMS 55, addendum 4: only replace_gate takes, and needs, a replacement that is not blank
    ("resolve", {"subject": "S-0001#gate:x", "choice": "replace_gate", "rationale": "r"}, NORMAL,
     "INVALID_ARGUMENTS"),
    ("resolve", {"subject": "S-0001#gate:x", "choice": "replace_gate", "replacement": " ",
                 "rationale": "r"}, NORMAL, "INVALID_ARGUMENTS"),
    ("resolve", {"subject": "ANM-0001", "choice": "accept_risk", "replacement": "check:unit",
                 "rationale": "r"}, NORMAL, "INVALID_ARGUMENTS"),
    ("status", {"bogus": 1}, NORMAL, "INVALID_ARGUMENTS"),
    ("status", ["not", "an", "object"], NORMAL, "INVALID_ARGUMENTS"),
    ("work_show", {"explain": True}, NORMAL, "INVALID_ARGUMENTS"),  # names neither a unit, an invocation nor a stage
    ("work_show", {"explain": True, "role": "reviewer"}, NORMAL, "INVALID_ARGUMENTS"),
    ("work_show", {"explain": True, "stage": "status"}, NORMAL, "INVALID_ARGUMENTS"),  # not a stage (M4-E E4)
    ("work_show", {"explain": True, "stage": "ticket_start", "arguments": {"work_id": "T-1", "bogus": 1}},
     NORMAL, "INVALID_ARGUMENTS"),
    ("work_show", {"explain": True, "stage": "ticket_draft", "arguments": {"title": "t"}},
     NORMAL, "INVALID_ARGUMENTS"),  # no class
    ("work_show", {"explain": True, "work_id": "T-0001", "arguments": {}}, NORMAL, "INVALID_ARGUMENTS"),
    # a stage takes no dispatch argument, and one unit (PR #170 review, finding 5)
    ("work_show", {"explain": True, "stage": "ticket_start", "work_id": "T-0001", "entrypoint": "work.dispatch"},
     NORMAL, "INVALID_ARGUMENTS"),
    ("work_show", {"explain": True, "stage": "ticket_start", "work_id": "T-0001", "invocation": "INV-0009"},
     NORMAL, "INVALID_ARGUMENTS"),
    ("work_show", {"explain": True, "stage": "ticket_request_review", "work_id": "T-0001", "role": "reviewer"}, NORMAL,
     "INVALID_ARGUMENTS"),
    ("work_show", {"explain": True, "stage": "ticket_start", "work_id": "T-0001", "card": "c"},
     NORMAL, "INVALID_ARGUMENTS"),
    ("work_show", {"explain": True, "stage": "ticket_start", "work_id": "T-0001", "scope": "ticket"},
     NORMAL, "INVALID_ARGUMENTS"),
    ("work_show", {"explain": True, "stage": "ticket_start", "work_id": "T-0001", "arguments": {"work_id": "T-0002"}},
     NORMAL, "INVALID_ARGUMENTS"),
    ("harness_wait", {"runs": ["R-1", "R-1"]}, NORMAL, "INVALID_ARGUMENTS"),
    ("harness_wait", {"runs": ["R-1"], "timeout_s": 601}, NORMAL, "INVALID_ARGUMENTS"),
])
def test_ill_formed_calls_are_adapter_input_errors(name, arguments, profile, code):
    with pytest.raises(AdapterInputError) as exc:
        check_call(name, arguments, profile)
    assert exc.value.code == code
    validate_def("surface", "adapter_input_error", exc.value.to_dict(), source="test")


def test_a_tool_not_offered_on_the_callers_profile_is_concealed(monkeypatch):
    monkeypatch.setitem(contract.TOOLS, "recovery_only", Tool(
        "recovery_only", contract.QUERY, MECHANICAL, "a recovery-only query", contract._obj({}),
        profiles=(RECOVERY,)))
    with pytest.raises(AdapterInputError) as exc:
        check_call("recovery_only", {}, NORMAL)
    assert exc.value.code == "TOOL_NOT_EXPOSED" and "recovery_only" not in exc.value.details["offered"]
    assert check_call("recovery_only", {}, RECOVERY).name == "recovery_only"


def test_an_adapter_input_error_is_not_an_engine_refusal():
    from aew.errors import AEWError

    assert not issubclass(AdapterInputError, AEWError)


# ---------------------------------------------------------------------------------------------- boundaries


def test_surface_context_holds_no_secret_and_rejects_unknown_profiles():
    names = set(SurfaceContext.__dataclass_fields__)
    assert names == {"lead_session", "generation", "profile", "ingress", "switches"}
    with pytest.raises(ValueError):
        SurfaceContext(lead_session=None, generation=None, profile="godmode")
    with pytest.raises(ValueError):
        SurfaceContext(lead_session=None, generation=None, ingress="smoke-signal")


def _imports(path: Path) -> set[str]:
    out: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module:
            out.add(node.module)
        elif isinstance(node, ast.Import):
            out.update(a.name for a in node.names)
    return out


def test_the_engine_never_imports_the_surface():
    """The surface is an adapter over the engine; it can never become an authority the engine consults."""
    for path in (SRC / "engine").rglob("*.py"):
        assert not any(m == "aew.surface" or m.startswith("aew.surface.") for m in _imports(path)), path


def test_the_result_schema_is_registered_and_its_surface_version_matches():
    schema = _validator("surface").schema
    assert schema["$id"] == "aew/surface/v1"
    from aew.surface import SURFACE

    assert schema["$defs"]["stage_result"]["properties"]["surface"]["const"] == SURFACE
    json.dumps(schema)


# The primitives the designed stages expand to that nobody has declared yet. Until F15.2 declares them, fail-closed
# classification makes every stage that names one JUDGMENT_BEARING. This list makes that explicit: it may only shrink,
# and F15.2 empties it as it builds each stage (E5a declared work.create, plan.propose, work.transition and
# dispatch.launch; E5b declared the two ingests, so it is empty).
PENDING_F15_2: frozenset[str] = frozenset()


@pytest.mark.parametrize("catalog", CATALOGS)
def test_the_primitives_still_undeclared_are_exactly_those_pending_f15_2(catalog):
    from aew.engine.primitives import spec_for

    undeclared = {p for t in catalog.values() for p in t.expands_to if not spec_for(p).declared}
    assert undeclared == PENDING_F15_2
    assert all(not t.built for t in catalog.values()
               if set(t.expands_to) & PENDING_F15_2), "a built tool expands to an undeclared primitive"
    for name in ("ticket_start", "ticket_request_review"):  # the design's POLICY_RESOLVED stages, declared now
        t = contract.TOOLS[name]
        assert t.base_class == POLICY_RESOLVED and effective_class(t, {}) == POLICY_RESOLVED


@pytest.mark.parametrize("catalog", CATALOGS)
def test_every_staged_primitive_is_declared(catalog):
    """Plan v3 §10 (SAE-07's precondition, E5a to E6a): every primitive a built stage expands to has its full
    PrimitiveSpec, with a guard that decides it (a queryable guard or a dispatch entrypoint) and the side effects it
    declares; and every built stage has a planner whose plan the stage executor can run (a step runner for each)."""
    from aew.engine.dispatch import ENTRYPOINTS
    from aew.engine.primitives import SPECS, spec_for
    from aew.surface import stage

    effects = {"control_state", "credential", "workspace", "harness_process", "authoritative_ref"}
    for t in catalog.values():
        if t.name == "resolve" or not (t.built and t.name in stage.STAGES or (
                t.built and t.kind == contract.STAGE and len(t.expands_to) > 1)):
            continue  # `resolve` runs one of its primitives by choice: never a planned sequence
        assert t.name in stage.STAGES, f"{t.name} is built but has no planner"
        for p in t.expands_to:
            spec = spec_for(p)
            assert spec.declared and p in SPECS, (t.name, p)
            assert spec.guard_id is not None, (t.name, p, "no guard decides it")
            assert spec.guard_id in ENTRYPOINTS or spec.guard_id == p, (t.name, p, spec.guard_id)
            assert set(spec.side_effect_class.split("+")) <= effects, (t.name, p, spec.side_effect_class)
            assert p in stage.STEP_RUNNERS, (t.name, p, "no step runner")


# The engine methods the `resolve` runner calls first, by the primitive it runs (aew.surface.stage.resolve_stage).
_FIRST_CALL = {"work_dispose": "work.dispose", "stage_intent": "stage.resolve",
               "work_gate_replace": "work.gate_replace", "work_scope_add": "work.scope_add",
               "plan_assess": "plan.assess", "requirements_propose": "requirements.propose",
               "requirements_trace": "requirements.trace", "requirements_ask": "requirements.ask"}
# The subject a choice takes where the runner reads its form before any engine call (E160: `<W>#plan`).
_SUBJECT = {c: f"X-0001{E.PLAN_ITEM}" for c in contract.PLAN_CHOICES}


class _Called(Exception):
    pass


def _runner_primitive(choice: str) -> str:
    """The primitive the live `resolve` runner runs for ``choice``: the engine method it calls first, recorded and
    stopped there (no project, nothing commits)."""
    class Engine:
        def __getattr__(self, name: str) -> Any:
            def record(*args: Any, **kwargs: Any) -> Any:
                raise _Called(name)
            return record

    args = {"subject": _SUBJECT.get(choice, "X-0001"), "choice": choice, "rationale": "r"}
    if choice in contract.REQUIREMENTS_CHOICES:
        _, fields = contract.REQUIREMENTS_CHOICES[choice]
        args.update(subject="X-0001#requirements", intake=dict.fromkeys(fields), approval_digest="a" * 64)
    with pytest.raises(_Called) as called:
        run.RUNNERS["resolve"](run.Call(Engine(), SurfaceContext(lead_session=None, generation=None), args, "t"))
    return _FIRST_CALL[str(called.value)]


def resolve_pair_problems(mapping: dict[tuple[str, str], str]) -> list[str]:
    from aew.engine.primitives import SPECS

    schema = json.loads((SRC / "schemas" / "disposition.schema.json").read_text(encoding="utf-8"))
    kinds = tuple(schema["properties"]["subject"]["properties"]["kind"]["enum"])
    out = []
    if contract.DISPOSITION_SUBJECTS != kinds:
        out.append(f"the disposition subject kinds are {kinds} (disposition.schema.json), not "
                   f"{contract.DISPOSITION_SUBJECTS}")
    if tuple(dict.fromkeys(c for c, _ in mapping)) != contract.RESOLVE_CHOICES:
        out.append("RESOLVE_CHOICES is not the mapping's choices, in its order")
    if set(contract.TOOLS["resolve"].expands_to) != set(mapping.values()) | set(contract.RESOLVE_LAUNCH):
        out.append(f"resolve.expands_to {contract.TOOLS['resolve'].expands_to} is not the mapping's image")
    for (choice, kind), primitive in mapping.items():
        spec = SPECS.get(primitive)
        if spec is None or spec.side_effect_class in ("", "none"):
            out.append(f"({choice}, {kind}) runs {primitive!r}, which has no declared side effect")
        if _runner_primitive(choice) != primitive:
            out.append(f"({choice}, {kind}) maps to {primitive!r}, but the resolve runner runs "
                       f"{_runner_primitive(choice)!r} for {choice!r}")
    return out


def test_resolve_choice_primitive_pairs():
    """The A1 slice plan (reviewed CLEAR) §2.1 item 4 and §7: RESOLVE_CHOICE_PRIMITIVE lands with today's pairs, each
    (choice, subject kind) mapped to the one primitive the live runner runs for it, every pair's primitive declared,
    the choices and `resolve.expands_to` derived from it, and the subject kinds the disposition record's own. A1a-2 and
    A2 extend it, pair by pair.

    What it cannot see: the runner routes by `contract.DISPOSITION_CHOICES`, which is derived from this mapping at
    import, so a source edit that moves a choice from one primitive to the other moves the runner with it and passes.
    That is by design (the mapping owns the routing); the pin on today's pairs below is what names such a move. The
    runner does not route by subject kind today, so the kinds are checked against the schema, not the runner."""
    mapping = contract.RESOLVE_CHOICE_PRIMITIVE
    assert resolve_pair_problems(mapping) == []
    assert {p: sorted({c for (c, _), q in mapping.items() if q == p}) for p in set(mapping.values())} == {
        "stage.resolve": ["abandon", "continue"], "work.dispose": ["accept_risk", "follow_up", "not_applicable"],
        "work.gate_replace": ["replace_gate"], "work.scope_add": ["add_scope", "add_scope_signed"],
        "plan.assess": ["assess_plan"], "requirements.propose": ["propose_requirements"],
        "requirements.trace": ["trace_requirements"], "requirements.ask": ["ask_requirement"]}
    # Differential: a pair that disagrees with the runner, or a choice the mapping loses, is named.
    swapped = {**mapping, ("accept_risk", "finding"): "stage.resolve"}
    assert any("(accept_risk, finding) maps to 'stage.resolve', but the resolve runner runs 'work.dispose'" in p
               for p in resolve_pair_problems(swapped))
    lost = {k: v for k, v in mapping.items() if k[0] != "abandon"}
    assert "RESOLVE_CHOICES is not the mapping's choices, in its order" in resolve_pair_problems(lost)


# ---------------------------------------------------------------------------------------------- steering (E183)


def _steering_as_a_run_receives_it() -> list[Any]:
    """The `steering` entry of the normal profile's `tools/list`, each way a run receives it: standard text with
    messaging off, compact with it on."""
    from aew.surface import mcp

    return [next(t for t in mcp.tools_list(NORMAL, switches)["tools"] if t["name"] == "steering")
            for switches in (frozenset(), contract.ALL_SWITCHES)]


def test_the_steering_tool_never_offers_request_confirmation_and_request_raise_stays_offered():
    """Register E183 (the operator, 2026-11-06 and 2026-11-10): the normal catalog's steering actions are `lower` and
    `request_raise`, derived from their one owner, ``contract.STEERING_ARGUMENTS``; `request_confirmation` and the
    `action_ref` only it took are in neither the enum nor the schema, and a call naming it is refused before it runs."""
    owned = [a for _, allowed in contract.STEERING_ARGUMENTS.values() for a in allowed]
    for entry in _steering_as_a_run_receives_it():
        properties = entry["inputSchema"]["properties"]
        assert properties["action"]["enum"] == ["lower", "request_raise"] == list(contract.STEERING_ARGUMENTS)
        assert set(properties) - {"action"} == set(owned)
        assert "request_confirmation" not in json.dumps(entry) and "action_ref" not in properties
    with pytest.raises(AdapterInputError):
        check_call("steering", {"action": "request_confirmation", "rationale": "r"}, NORMAL)
    check_call("steering", {"action": "request_raise", "mode": "walk", "rationale": "r"}, NORMAL)


def test_the_steering_text_says_what_works_as_a_run_receives_it():
    """Register E183 (the designer's ruling of 2026-11-11 on the tool's text), in the tool's text, the Lead's system
    text and the Lead's refusal of the raise command, which sends it to the tool: a lower needs the operator's raise
    first, a project with no `steering.mode` refuses every action, and in crawl and walk the step is the Lead's own;
    nothing offers a confirmation."""
    from aew.cli.main import build_parser
    from aew.harness import lead_broker
    from aew.harness.opencode import projection

    # The Lead's system text names the crawl and walk step as its own, from the one owner the tool's text uses too.
    assert f"- Steering: {contract.STEERING_STEP}" in projection.LEAD_SYSTEM
    assert contract.STEERING_STEP in contract.STEERING_TEXT and "you take each step" in contract.STEERING_STEP

    refusal = lead_broker.refuses_locally(build_parser().parse_args(["lead", "mode", "raise", "walk"]))
    assert refusal is not None and "request_raise" in refusal and "confirm" not in refusal, refusal
    assert "lower" in refusal and "raise is in force" in refusal and contract.STEERING_STEP in refusal, refusal
    for entry in _steering_as_a_run_receives_it():
        text = entry["description"].lower()
        assert "raise" in text.split("lower", 1)[1], text  # what a lower needs, said with it
        assert "steering.mode" in text and "refused" in text, text
        assert "crawl" in text and "walk" in text and "you take each step" in text, text
        assert "confirm" not in text and "grant" in text and "nothing" in text, text
