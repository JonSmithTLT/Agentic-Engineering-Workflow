"""Dormant generation records and the steering paths used during the freeze."""

from __future__ import annotations

import ast
import inspect
import json
import re
import shutil
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime
from itertools import count
from pathlib import Path
from types import SimpleNamespace

import pytest
from aewflow import without_steering
from invariants import assert_control_invariants, steering_violations
from test_operator_endpoint import _adopt, _principal, _raise

from aew import errors, util
from aew.engine import approval, authority, lead_ops, steering
from aew.engine.api import Engine
from aew.harness import g3_adapter, operator_client
from aew.schemas import validate

ROOT = Path(__file__).resolve().parents[2]
CONTRACTS = ROOT / "docs/contracts/A-63"
RECORD_KEY = "generation_record"
VERSION_COUNTER = "steering_mode_version"
DOCTOR_ROWS = {"operator-endpoint", "steering:run-ready"}


def _contract(filename):
    return json.loads((CONTRACTS / filename).read_text(encoding="utf-8"))


def _target(generation, version):
    return {
        "lead_generation_ref": f"gen:{generation}",
        "current_mode": "CRAWL",
        "mode": "WALK",
        "mode_version": version,
        "reason_ref": "reason:operator",
        "mission_ref": None,
        "harness_ref": None,
        "lead_route_ref": None,
        "legality_ref": None,
    }


@pytest.fixture
def takeover(monkeypatch):
    monkeypatch.setattr(lead_ops.operator, "authorize", lambda prompt: {"authorized_by": "operator-tty"})


def test_a_new_lead_generation_gets_a_crawl_record_with_a_version(repo, takeover, monkeypatch):
    engine = Engine.initialize(repo)
    target_schema = _contract("o01-command-0.11.schema.json")["$defs"]["SET_STEERING_MODETarget"]
    version_pattern = target_schema["properties"]["mode_version"]["pattern"]
    new_lead = lead_ops.Lead._new_lead
    records = []
    counters = {}

    def record_generation(ops, state, *args, **kwargs):
        token = new_lead(ops, state, *args, **kwargs)
        # The real seat transaction supplies the generation and revision. Keep the test overlay in memory.
        probe = state | {"steering": state["steering"] | {"default": "run"},
                         "counters": state["counters"] | counters}
        before = dict(probe["counters"])
        steering.put_generation_start(probe)
        counters[VERSION_COUNTER] = probe["counters"][VERSION_COUNTER]
        assert probe["counters"] == before | counters
        assert not steering_violations(repo, probe)
        records.append(probe["steering"][RECORD_KEY])
        return token

    monkeypatch.setattr(lead_ops.Lead, "_new_lead", record_generation)

    def check_generation(seat, expected_generation):
        state = engine.store.current()
        assert seat["generation"] == state["lead"]["generation"] == expected_generation
        assert RECORD_KEY not in state["steering"]
        assert VERSION_COUNTER not in state["counters"]
        validate("control", state, source="committed generation")
        assert_control_invariants(str(repo))
        assert len(records) == expected_generation
        record = records[-1]
        version = record["mode_version"]
        assert record == {"generation": expected_generation, "mode": "crawl", "mode_version": version,
                          "by": "R-01", "rev": seat["revision"], "inherited": None}
        assert re.fullmatch(version_pattern, version) and not version.startswith("rev:")

    check_generation(engine.lead_acquire(session_label="first"), 1)
    successor = engine.lead_takeover(reason="test a new generation")
    check_generation(successor, 2)
    engine.lead_release(token=successor["token"])
    check_generation(engine.lead_acquire(session_label="next"), 3)
    assert len({record["mode_version"] for record in records}) == len(records)


@pytest.fixture
def owner_cases(project, takeover):
    engine = Engine.discover(project.root)
    first = engine.store.current()
    steering.put_generation_start(first)
    old_target = _target(first["lead"]["generation"], first["steering"][RECORD_KEY]["mode_version"])

    successor = engine.lead_takeover(reason="supersede the mode record")
    state = engine.store.current()
    state["steering"][RECORD_KEY] = first["steering"][RECORD_KEY]
    state["counters"][VERSION_COUNTER] = first["counters"][VERSION_COUNTER]
    stale_record = deepcopy(state)
    steering.put_generation_start(state)
    target = _target(state["lead"]["generation"], state["steering"][RECORD_KEY]["mode_version"])
    absent_record = deepcopy(state)
    del absent_record["steering"][RECORD_KEY]
    missing_binding = {key: value for key, value in target.items() if key != "mode_version"}
    project_ref = g3_adapter.raise_set(engine.steering_raise_preview("walk"))["intents"][0]["subject"]["project_ref"]
    engine.lead_handoff_offer(token=successor["token"], note="offer the current generation")
    pending = engine.store.current()
    assert pending["lead"]["status"] == "handoff_pending"
    pending["steering"][RECORD_KEY] = state["steering"][RECORD_KEY]
    lead = state["lead"]
    cases = {
        "previous_generation": (state, old_target, project_ref, "GENERATION_NOT_CURRENT"),
        "previous_version": (state, target | {"mode_version": old_target["mode_version"]}, project_ref, "MODE_STALE"),
        "wrong_current_mode": (state, target | {"current_mode": "RUN"}, project_ref, "MODE_STALE"),
        "missing_binding": (state, missing_binding, project_ref, "MODE_STALE"),
        "stale_record": (stale_record, target, project_ref, "MODE_STALE"),
        "missing_record": (absent_record, target, project_ref, "MODE_STALE"),
        "missing_steering": ({key: value for key, value in state.items() if key != "steering"},
                             target, project_ref, "MODE_STALE"),
        "active": (state, target, project_ref, None),
        "handoff_pending": (pending, target, project_ref, None),
        "unchanged": (state, target | {"mode": "CRAWL"}, project_ref, "MODE_UNCHANGED"),
        "vacant": (state | {"lead": lead | {"status": "vacant"}}, target, project_ref, "GENERATION_NOT_CURRENT"),
        "wrong_project": (state, target, "project:different", "PROJECT_MISMATCH"),
        "wrong_project_and_unreadable_lead": (state | {"lead": {}}, target, "project:different", "PROJECT_MISMATCH"),
        "non_object_steering": (state | {"steering": []}, target, project_ref, "UNKNOWN_OWNER_STATE"),
    }
    for name, malformed in {
        "non_object_lead": [],
        "missing_lead_generation": {"status": "active"},
        "bad_lead_generation_type": lead | {"generation": str(lead["generation"])},
        "negative_lead_generation": lead | {"generation": -1},
        "bool_lead_generation": lead | {"generation": True},
        "bad_lead_status": lead | {"status": "unknown"},
        "missing_lead_status": {"generation": lead["generation"]},
    }.items():
        cases[name] = state | {"lead": malformed}, target, project_ref, "LEAD_STATE_UNAVAILABLE"
    record = state["steering"][RECORD_KEY]
    for name, malformed in {
        "non_object_record": None,
        "missing_record_generation": {key: value for key, value in record.items() if key != "generation"},
        "negative_record_generation": record | {"generation": -1},
        "missing_record_mode": {key: value for key, value in record.items() if key != "mode"},
        "bad_record_mode": record | {"mode": "unknown"},
        "missing_record_version": {key: value for key, value in record.items() if key != "mode_version"},
        "bad_record_version": record | {"mode_version": 123},
        "empty_record_version": record | {"mode_version": ""},
    }.items():
        broken = state | {"steering": state["steering"] | {RECORD_KEY: malformed}}
        cases[name] = broken, target, project_ref, "UNKNOWN_OWNER_STATE"
    return cases


def test_the_owner_check_refuses_a_superseded_mode_version_as_mode_stale(owner_cases, project):
    # All valid targets bind the entire wire shape. The omitted version is a deliberate malformed binding.
    required = _contract("o01-command-0.11.schema.json")["$defs"]["SET_STEERING_MODETarget"]["required"]
    root = Engine.discover(project.root).store.root
    for case, (state, target, project_ref, reason) in owner_cases.items():
        assert set(required) - target.keys() <= {"mode_version"}, case
        assert steering.owner_check(state, target, project_ref=project_ref, root=root) == reason, case


def test_owner_check_passes_the_control_root_without_requesting_log_events(owner_cases, project, monkeypatch):
    state, target, project_ref, reason = owner_cases["previous_version"]
    root = Engine.discover(project.root).store.root
    prior = approval.prior
    comparisons = []

    def compare(*args, **kwargs):
        comparisons.append((kwargs["root"], kwargs.get("event")))
        return prior(*args, **kwargs)

    monkeypatch.setattr(approval, "prior", compare)
    assert steering.owner_check(state, target, project_ref=project_ref, root=root) == reason
    assert comparisons == [(root, None)]


def test_every_owner_check_reason_is_a_set_steering_mode_reason_at_0_11(owner_cases, project):
    catalog = _contract("refusal-reasons-0.11.json")["SET_STEERING_MODE"]
    root = Engine.discover(project.root).store.root
    observed = {steering.owner_check(state, target, project_ref=ref, root=root)
                for state, target, ref, _ in owner_cases.values()} - {None}
    tree = ast.parse(inspect.getsource(steering.owner_check))
    literals = {node.value.value for node in ast.walk(tree) if isinstance(node, ast.Return)
                and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)}
    assert observed == literals <= set(catalog)
    assert "INHERITED_MODE_IN_FORCE" not in literals


def test_the_owner_checks_refs_match_the_g3_raise_target(project):
    engine = Engine.discover(project.root)
    bound = engine.steering_raise_preview("walk")
    state = engine.store.current()
    steering.put_generation_start(state)
    for project_id in (state["project_id"], "Mixed ._/-!\u00e9" * 15):
        wire = g3_adapter.raise_set(bound | {"project": project_id})["intents"][0]
        target = _target(state["lead"]["generation"], state["steering"][RECORD_KEY]["mode_version"])
        assert steering._GENERATION_REF_PREFIX == g3_adapter.GENERATION
        assert target["lead_generation_ref"] == wire["target"]["lead_generation_ref"]
        assert steering.owner_check(state | {"project_id": project_id}, target,
                                    project_ref=wire["subject"]["project_ref"], root=engine.store.root) is None


@contextmanager
def _with_record(engine, monkeypatch, counters):
    """Overlay a test-issued record at the read and transaction boundaries."""
    store = engine.store
    current = store.current
    session = store.session
    sample = current()
    original_counters = dict(sample["counters"])
    sample["counters"].update(counters)
    steering.put_generation_start(sample)
    record = sample.get("steering", {}).get(RECORD_KEY)
    if record is None:
        yield
        return
    counters[VERSION_COUNTER] = sample["counters"].get(VERSION_COUNTER, 0)
    changed = {key: value for key, value in sample["counters"].items()
               if key != VERSION_COUNTER and value != original_counters.get(key)}

    def read():
        state = current()
        state["steering"][RECORD_KEY] = deepcopy(record)
        state["counters"][VERSION_COUNTER] = counters[VERSION_COUNTER]
        return state

    @contextmanager
    def transact(**kwargs):
        with session(**kwargs) as tx:
            tx.state["steering"][RECORD_KEY] = deepcopy(record)
            tx.state["counters"].update(changed)
            commit = tx.commit

            def commit_projected(transition, *, state=None):
                after = tx.state if state is None else state
                # The closed control schema only sees the persisted projection.
                after["steering"].pop(RECORD_KEY, None)
                return commit(transition, state=state)

            with monkeypatch.context() as patch:
                patch.setattr(tx, "commit", commit_projected)
                yield tx

    with monkeypatch.context() as patch:
        patch.setattr(store, "current", read)
        patch.setattr(store, "session", transact)
        yield


def _refusal(call, expected, message):
    with pytest.raises(expected, match=message) as refused:
        call()
    return type(refused.value), str(refused.value), refused.value.code, refused.value.details


def _refusals(engine, token, *, raise_error, raise_message, lower_error, lower_message, prior, lower_mode="crawl"):
    state = engine.store.current()
    digests = engine.policy_digests()
    return (
        _refusal(lambda: engine.steering_raise(_principal(), mode="walk", generation=state["lead"]["generation"],
                                              legality_digest=digests["legality_digest"]), raise_error, raise_message),
        _refusal(lambda: engine.steering_lower(token=token, mode=lower_mode, prior_value=prior),
                 lower_error, lower_message),
    )


def test_lead_mode_raise_and_lower_refusals_and_the_g3_raise_target_are_unchanged_by_b1a(project, monkeypatch):
    engine = Engine.discover(project.root)

    def preview():
        bound = engine.steering_raise_preview("walk")
        command_set = g3_adapter.raise_set(bound, token=lambda n: "0" * (2 * n))
        assert g3_adapter.moved(command_set, bound) is None
        moved = g3_adapter.moved(command_set, bound | {"generation": bound["generation"] + 1})
        assert moved == "the Lead generation"
        return bound, command_set, moved

    def compare(probe):
        bare = probe()
        with _with_record(engine, monkeypatch, {}):
            assert probe() == bare

    compare(preview)
    raised = _raise(engine, "walk")["record"]
    compare(lambda: _refusals(engine, project.token, raise_error=errors.IllegalTransition, raise_message="not a raise",
                              lower_error=errors.IllegalTransition, lower_message="not lower", prior=raised,
                              lower_mode="walk"))
    engine.lead_release(token=project.token)
    compare(lambda: _refusals(engine, project.token, raise_error=errors.IllegalTransition, raise_message="no Lead",
                              lower_error=errors.StaleAuthority, lower_message="revoked", prior="none"))
    project.token = engine.lead_acquire()["token"]
    without_steering(project)
    engine = _adopt(project)
    compare(lambda: _refusals(engine, project.token, raise_error=errors.SteeringNotConfigured,
                              raise_message="not configured", lower_error=errors.SteeringNotConfigured,
                              lower_message="not configured", prior="none"))


@pytest.mark.parametrize(("override", "expected_mode"), [
    (None, "crawl"),
    ({"mode": "walk", "generation": 2, "record": "SM-0002", "rev": 3, "by": "operator"}, "walk"),
    ({"mode": "walk", "generation": 2, "record": "SM-0003", "rev": 4, "by": "lead"}, "walk"),
    ({"mode": "walk", "generation": 1, "record": "SM-0002", "rev": 3, "by": "operator"}, "crawl"),
])
def test_effective_mode_is_unchanged_by_the_generation_record(override, expected_mode, monkeypatch):
    monkeypatch.setattr(steering, "loop_state", lambda root, generation: None)
    kernel = SimpleNamespace(aew_root=Path("."), execution_policy=lambda: ({"steering": {"mode": "crawl"}}, None))
    view = steering.Steering(kernel).view
    state = {"lead": {"generation": 2, "status": "active"}, "revision": 4, "counters": {},
             "steering": steering.empty() | {"default": "crawl", "override": override,
                                             "standing": {"mode": "crawl", "record": "SM-0001", "rev": 0}}}
    baseline = steering.effective(state), view(state)
    assert baseline[0]["mode"] == expected_mode
    steering.put_generation_start(state)
    assert (steering.effective(state), view(state)) == baseline


class _ReplayClock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 1, 1, tzinfo=tz)


def test_the_generation_record_changes_nothing_the_operator_or_lead_uses(project, takeover, monkeypatch):
    engine = Engine.discover(project.root)
    engine.lead_release(token=project.token)
    snapshot = shutil.copytree(engine.store.root, project.root.parent / "before-steering-trace")
    monkeypatch.setattr(operator_client, "status", lambda root: {"running": False})
    monkeypatch.setattr(util, "datetime", _ReplayClock)
    monkeypatch.setattr(steering, "datetime", _ReplayClock)

    def exercise():
        token_ids = count(1)
        monkeypatch.setattr(authority, "secrets", SimpleNamespace(
            token_hex=lambda n: f"{next(token_ids):0{2 * n}x}",
            token_urlsafe=lambda n: "a" * (n + 11),
        ))
        engine = Engine.discover(project.root)
        observations = []
        counters = {}

        def observe():
            doctor = [row for row in engine.doctor_checks() if row["check"] in DOCTOR_ROWS]
            assert {row["check"] for row in doctor} == DOCTOR_ROWS
            observations.extend((engine.status(), doctor))

        token = engine.lead_acquire(session_label="first")["token"]
        with _with_record(engine, monkeypatch, counters):
            observe()
            raised = _raise(engine, "walk")["record"]
            observations.append(_refusal(lambda: _raise(engine, "walk"), errors.IllegalTransition, "not a raise"))
            observe()
        current = engine.lead_takeover(reason="test the steering lapse", session_label="second")["token"]
        with _with_record(engine, monkeypatch, counters):
            observe()
            observations.append(_refusal(lambda: engine.steering_lower(token=token, mode="crawl", prior_value=raised),
                                         errors.StaleAuthority, "revoked"))
            observations.append(_refusal(lambda: engine.steering_lower(token=current, mode="crawl", prior_value=raised),
                                         errors.IllegalTransition, "not lower"))
            raised_again = _raise(engine, "walk")["record"]
            lowered = engine.steering_lower(token=current, mode="crawl", prior_value=raised_again)["record"]
            observe()
        records = {path.name: path.read_bytes() for path in (engine.store.root / "records/steering").glob("*.jsonl")}
        return observations, (raised, raised_again, lowered), records, engine.store.control_path.read_bytes()

    present = exercise()
    engine.store.root.rename(project.root.parent / "after-steering-trace")
    snapshot.rename(engine.store.root)
    monkeypatch.setattr(steering, "put_generation_start", lambda state: None)
    assert exercise() == present


def test_unconfigured_takeover_keeps_steering_absent(project, takeover):
    without_steering(project)
    engine = _adopt(project)
    engine.lead_takeover(reason="unconfigured takeover")
    state = engine.store.current()
    steering.put_generation_start(state)
    assert "steering" not in state
    assert VERSION_COUNTER not in state["counters"]
    assert "steering" not in engine.status()


def test_nothing_reads_the_generation_record_yet():
    src = ROOT / "src/aew"
    owner = src / "engine/steering.py"
    names = {RECORD_KEY, "owner_check", "generation_start", "put_generation_start"}
    for path in src.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert not any(alias.name == "aew.o01" or alias.name.startswith("aew.o01.") for alias in node.names)
            if isinstance(node, ast.ImportFrom):
                module = node.module or ""
                assert module != "aew.o01" and not module.startswith("aew.o01.")
                if module == "aew" or (node.level and not module):
                    assert all(alias.name != "o01" for alias in node.names)
                if path != owner:
                    assert not names.intersection(alias.name for alias in node.names), path
            if path != owner and isinstance(node, (ast.Name, ast.Attribute, ast.Constant)):
                spelling = getattr(node, "id", getattr(node, "attr", getattr(node, "value", None)))
                assert not isinstance(spelling, str) or spelling not in names, path
    assert not [path for path in src.rglob("*.json") if f'"{RECORD_KEY}"' in path.read_text(encoding="utf-8")]


@pytest.mark.parametrize(("bad_field", "value", "message"), [
    ("generation", 2, "steering generation record 2 is ahead of the Lead"),
    ("mode", "walk", "steering generation record does not start in crawl"),
    ("inherited", {"mode": "walk"}, "steering generation record starts with inherited mode"),
])
def test_the_invariant_catches_a_bad_generation_record(project, bad_field, value, message):
    state = Engine.discover(project.root).store.current()
    validate("control", state, source="committed generation")
    steering.put_generation_start(state)
    assert not steering_violations(project.root, state)
    state["steering"][RECORD_KEY][bad_field] = value
    assert steering_violations(project.root, state) == [message]
