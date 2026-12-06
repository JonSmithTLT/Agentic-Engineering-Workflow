"""Execution policy: schema, consistency, routing precedence and Lead overrides (ADR-0010)."""

from __future__ import annotations

import pytest

from aew.errors import UsageError, ValidationFailed
from aew.knowledge.manifest import default_manifest
from aew.policy import execution as X
from aew.schemas import validate
from aew.util import dump_yaml, load_yaml

SHA = "0" * 64


def configured(**routing):
    return {
        "schema": "aew/execution/v1", "configured": True, "harness": "opencode",
        "profiles": {"standard": {"provider": "p", "model": "m-std", "effort": "high"},
                     "light": {"provider": "p", "model": "m-light", "effort": "low", "max_steps": 40},
                     "careful": {"provider": "q", "model": "m-care", "harness": "other", "deadline_s": 900}},
        "routing": {"default": "standard", "archetypes": {}, "classes": {}, "cards": {}, **routing},
        "provider_env": ["P_API_KEY"],
    }


def resolve(policy, *, archetype="implementer", card_id="implementer", risk_class=1, request=None):
    return X.resolve(policy, SHA, archetype=archetype, card_id=card_id, risk_class=risk_class, request=request)


def test_template_is_valid_and_unconfigured():
    policy = load_yaml(X.TEMPLATE)
    validate("execution", policy, source="template")
    X.check_semantics(policy, source="template")
    assert policy["configured"] is False and policy["profiles"] == {}
    assert resolve(policy) is None  # no built-in provider or model


def test_no_policy_file_behaves_as_unconfigured(tmp_path):
    manifest = default_manifest("p", "p", "main", "../ws")
    assert X.load(tmp_path, manifest) == (None, None)
    assert resolve(None) is None


def test_manifest_can_relocate_the_policy(tmp_path):
    manifest = default_manifest("p", "p", "main", "../ws")
    manifest["policy"]["execution"] = "policy/elsewhere.yaml"
    (tmp_path / "policy").mkdir()
    (tmp_path / "policy/elsewhere.yaml").write_text(dump_yaml(configured()), encoding="utf-8")
    policy, sha = X.load(tmp_path, manifest)
    assert policy["configured"] and len(sha) == 64


def test_routing_precedence_card_then_class_then_archetype_then_default():
    policy = configured(archetypes={"reviewer": "careful", "implementer": "careful"},
                        classes={"0": "light", "3": "careful"}, cards={"calc_engineer": "light"})
    assert resolve(policy, card_id="calc_engineer", risk_class=3)["rule"] == "card:calc_engineer"
    assert resolve(policy, card_id="calc_engineer", risk_class=3)["profile"] == "light"
    assert resolve(policy, card_id="implementer", risk_class=0)["rule"] == "class:0"
    assert resolve(policy, archetype="reviewer", card_id="reviewer", risk_class=2)["rule"] == "archetype:reviewer"
    assert resolve(policy, archetype="verifier", card_id="verifier", risk_class=2)["rule"] == "default"


def test_pin_carries_profile_fields_policy_hash_and_harness_precedence():
    pin = resolve(configured(archetypes={"implementer": "careful"}))
    assert pin == {"profile": "careful", "harness": "other", "provider": "q", "model": "m-care", "effort": None,
                   "max_steps": None, "deadline_s": 900, "selected_by": "policy", "rule": "archetype:implementer",
                   "policy_sha256": SHA, "credential": "api_key"}
    assert resolve(configured())["harness"] == "opencode"  # the policy-level harness when the profile has none


def test_lead_overrides_are_recorded_as_lead_selections():
    policy = configured()
    by_profile = resolve(policy, request={"profile": "light"})
    assert (by_profile["profile"], by_profile["selected_by"], by_profile["rule"]) == ("light", "lead", "lead:profile")
    by_model = resolve(policy, request={"model": "prov/some-model:v2", "effort": "max"})
    assert (by_model["provider"], by_model["model"], by_model["effort"]) == ("prov", "some-model:v2", "max")
    assert by_model["profile"] is None and by_model["selected_by"] == "lead"
    effort_only = resolve(policy, request={"effort": "low"})
    assert (effort_only["profile"], effort_only["effort"]) == ("standard", "low")
    assert (effort_only["selected_by"], effort_only["rule"]) == ("lead", "default+lead:effort")
    same_effort = resolve(policy, request={"effort": "high"})  # no change: still the policy's selection
    assert same_effort["selected_by"] == "policy"


def test_explicit_model_works_without_a_configured_policy():
    pin = resolve(None, request={"model": "prov/m"})
    assert pin["harness"] == X.DEFAULT_HARNESS and pin["selected_by"] == "lead" and pin["policy_sha256"] == SHA


def test_worker_plan_login_requires_qualification_and_respects_profile_override(monkeypatch):
    from aew.engine.base import check_policy_bytes
    from aew.engine.configuration import parse_structured
    from aew.harness.opencode import capabilities

    policy = configured()
    policy["credentials"] = {"openai": "plan_login"}
    policy["profiles"]["standard"]["provider"] = "openai"
    policy["profiles"]["light"].update(provider="openai", credential="api_key")
    with pytest.raises(ValidationFailed) as failure:
        check_policy_bytes("execution", dump_yaml(policy).encode(), source="test")
    assert "awaiting qualification" in failure.value.details["violations"][0]
    monkeypatch.setattr(capabilities, "PLAN_LOGIN_QUALIFIED_VERSIONS", capabilities.TESTED_VERSIONS)
    raw = dump_yaml(policy).encode()
    parsed = check_policy_bytes("execution", raw, source="test")
    assert resolve(parsed)["credential"] == "plan_login"
    assert resolve(parsed, request={"profile": "light"})["credential"] == "api_key"
    assert resolve(parsed, request={"model": "openai/test-model"})["credential"] == "api_key"
    monkeypatch.setattr(capabilities, "TESTED_VERSIONS", ("2.3.0",))
    assert resolve(X.parse(raw, source="in force"))["credential"] == "plan_login"
    assert parse_structured(raw, adoption=False)[1] == []
    assert [item["code"] for item in parse_structured(raw)[1]] == [X.PLAN_QUALIFICATION]
    with pytest.raises(ValidationFailed, match="inconsistent"):
        check_policy_bytes("execution", raw, source="new adoption")


def test_adopting_another_file_does_not_requalify_an_unchanged_plan_policy(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from aew.engine.api import ProjectAdmin
    from aew.harness.opencode import capabilities
    from aew.util import sha256_bytes

    policy = configured()
    policy["profiles"]["standard"]["provider"] = "openai"
    policy["credentials"] = {"openai": "plan_login"}
    execution = tmp_path / X.REL_PATH
    execution.parent.mkdir(parents=True)
    execution.write_bytes(dump_yaml(policy).encode())
    extra_rel = "policy/extra.yaml"
    extra = tmp_path / extra_rel
    extra.write_bytes(b"setting: first\n")
    manifest = {"policy": {"execution": X.REL_PATH, "extra": extra_rel}}
    admin = SimpleNamespace(k=SimpleNamespace(aew_root=tmp_path))
    monkeypatch.setattr(capabilities, "PLAN_LOGIN_QUALIFIED_VERSIONS", capabilities.TESTED_VERSIONS)
    pins = ProjectAdmin._read_policy_pins(admin, manifest, {})

    monkeypatch.setattr(capabilities, "TESTED_VERSIONS", ("9.9.9",))
    extra.write_bytes(b"setting: second\n")
    updated = ProjectAdmin._read_policy_pins(admin, manifest, pins)
    assert updated == {X.REL_PATH: pins[X.REL_PATH], extra_rel: sha256_bytes(extra.read_bytes())}

    execution.write_bytes(execution.read_bytes() + b"# edited execution policy\n")
    with pytest.raises(ValidationFailed) as failure:
        ProjectAdmin._read_policy_pins(admin, manifest, updated)
    assert "awaiting qualification" in failure.value.details["violations"][0]


def test_manifest_adopt_keeps_the_existing_execution_pin_after_a_version_bump(project, monkeypatch):
    from aew.engine.api import Engine
    from aew.engine.base import POLICY_PINS
    from aew.harness.opencode import capabilities

    engine = Engine.discover(project.root)
    policy = configured()
    policy["profiles"]["standard"]["provider"] = "openai"
    policy["credentials"] = {"openai": "plan_login"}
    execution = engine.aew_root / X.REL_PATH
    execution.write_bytes(dump_yaml(policy).encode())
    monkeypatch.setattr(capabilities, "PLAN_LOGIN_QUALIFIED_VERSIONS", capabilities.TESTED_VERSIONS)
    project.adopt_policy()
    adopted = engine.store.current()[POLICY_PINS]

    monkeypatch.setattr(capabilities, "TESTED_VERSIONS", ("9.9.9",))
    other_rel = next(rel for rel, digest in adopted.items() if rel != X.REL_PATH and digest is not None)
    other = engine.aew_root / other_rel
    other.write_bytes(other.read_bytes() + b"\n# unrelated policy edit\n")
    assert project.adopt_policy()["adopted"] == [other_rel]
    updated = engine.store.current()[POLICY_PINS]
    assert updated[X.REL_PATH] == adopted[X.REL_PATH]
    assert updated[other_rel] != adopted[other_rel]


@pytest.mark.parametrize(("model", "containment", "reason"), [
    ("anthropic/test", {}, "whose requests it has measured on opencode: openai"),
    ("openai/test", {"network": {"upstreams": {"openai": "http://127.0.0.1:9"}}}, "upstreams override"),
])
def test_plan_adoption_validates_the_provider_and_override_for_a_model_prefix(monkeypatch, model, containment, reason):
    from aew.harness.opencode import capabilities

    monkeypatch.setattr(capabilities, "PLAN_LOGIN_QUALIFIED_VERSIONS", capabilities.TESTED_VERSIONS)
    policy = configured()
    policy["containment"] = containment
    policy["profiles"]["standard"] = {"model": model, "credential": "plan_login"}
    with pytest.raises(ValidationFailed) as failure:
        X.parse(dump_yaml(policy).encode(), source="test")
    assert reason in failure.value.details["violations"][0]


@pytest.mark.parametrize("request_, why", [
    ({"profile": "light", "model": "p/m"}, "alternatives"),
    ({"model": "no-provider"}, "PROVIDER/MODEL"),
    ({"model": "/m"}, "PROVIDER/MODEL"),
    ({"model": "p/m with space"}, "PROVIDER/MODEL"),
    ({"profile": "missing"}, "no execution profile"),
    ({"effort": "high; rm -rf"}, "not a valid effort"),
    ({"temperature": "0"}, "unknown execution selection"),
])
def test_bad_lead_selections_are_refused(request_, why):
    with pytest.raises(UsageError, match=why):
        resolve(configured(), request=request_)


def test_effort_alone_needs_a_selected_model():
    with pytest.raises(UsageError, match="unconfigured"):
        resolve(load_yaml(X.TEMPLATE), request={"effort": "high"})


@pytest.mark.parametrize("routing, why", [
    ({"default": "nope"}, "routing.default: no profile 'nope'"),
    ({"archetypes": {"reviewer": "nope"}}, "routing.archetypes.reviewer"),
    ({"classes": {"2": "nope"}}, "routing.classes.2"),
    ({"cards": {"x": "nope"}}, "routing.cards.x"),
    ({"default": None}, "needs a default route"),
])
def test_inconsistent_policies_fail_closed(routing, why):
    with pytest.raises(ValidationFailed) as exc:
        X.check_semantics(configured(**routing), source="t")
    assert any(why in v for v in exc.value.details["violations"])


@pytest.mark.parametrize("mutate", [
    lambda p: p["profiles"]["standard"].update(api_key="sk-secret"),  # secrets never live in the policy
    lambda p: p.update(provider_env=["P_API_KEY=sk-secret"]),          # names only, never values
    lambda p: p["profiles"]["standard"].update(temperature=0.2),       # no sampling knobs (not sent by V2)
    lambda p: p["routing"]["classes"].update({"7": "standard"}),
    lambda p: p["profiles"]["standard"].update(provider="a/b"),
    lambda p: p.update(extra=True),
])
def test_schema_rejects_secrets_and_unknown_fields(mutate):
    policy = configured()
    mutate(policy)
    with pytest.raises(ValidationFailed):
        validate("execution", policy, source="t")


def test_a_plan_login_on_a_harness_with_no_plan_route_is_refused_naming_it_and_the_way_on():
    own = {"harness": "opencode", "profiles": {"p": {"model": "openai/m", "credential": "plan_login",
                                                     "harness": "codex"}}}
    inherited = {"harness": "opencode", "credentials": {"openai": "plan_login"},
                 "profiles": {"p": {"model": "openai/m", "harness": "codex"}}}
    for policy, where in ((own, ("profiles", "p", "credential")), (inherited, ("profiles", "p", "harness"))):
        problems = [p for p in X._plan_login_problems(policy, adoption=False) if p[0] == where]
        assert [code for _, code, _ in problems] == [X.PLAN_PROVIDER], policy
        assert "no plan login on codex" in problems[0][2] and "credential: api_key" in problems[0][2]
