"""The harness adapter contract as generic code meets it: a second adapter plugs in through the registry, declares its
own capability column, is asked for a model list only when it reads one, and is refused a projection it cannot print.
No generic path names a harness of its own accord."""

from __future__ import annotations

import pytest
from aewflow import create_planned_ticket
from fake_harness import FakeAdapter
from harness_conformance import FakeDriver

from aew.errors import UsageError
from aew.harness import harness_capabilities as H
from aew.harness import registry
from aew.harness.base import ListsModels, ReportsSteps, lists_models, meets, protocol_members
from aew.harness.opencode.adapter import OpenCodeAdapter


class SecondHarness(FakeAdapter):
    """A built-in adapter for a harness that today has only a recorded column."""

    name = H.CODEX_NAME
    harness_capabilities = {cap: H.Support(H.YES, "declared by its adapter") for cap in H.CAPABILITIES}


def test_a_registered_adapter_declares_its_own_column_and_its_recorded_one_goes(monkeypatch):
    assert H.declarations()[H.CODEX_NAME] is H.CODEX  # no Codex adapter yet: its recorded column stands
    monkeypatch.setitem(registry.BUILTIN, H.CODEX_NAME, f"{__name__}:SecondHarness")
    columns = H.declarations()
    assert columns[H.CODEX_NAME] is SecondHarness.harness_capabilities
    assert columns[H.OPENCODE] is OpenCodeAdapter.harness_capabilities
    assert H.problems(columns) == []


def test_an_adapter_that_declares_nothing_has_every_feature_as_an_unrecorded_gap(monkeypatch):
    monkeypatch.setitem(registry.BUILTIN, "fake", f"{FakeAdapter.__module__}:FakeAdapter")
    columns = H.declarations()
    assert columns["fake"] == {}
    assert any(p.startswith("fake: progress_digest needs read_progress") for p in H.problems(columns))


def test_lists_models_holds_only_for_an_adapter_with_every_model_list_member():
    assert protocol_members(ListsModels) == ("model_list_binary", "projected_config", "read_model_list")
    assert lists_models(OpenCodeAdapter)
    assert not lists_models(FakeAdapter)

    class Partial(FakeAdapter):
        def read_model_list(self, contract, agent_env, *, until):  # one of the three members
            return {}

    assert not lists_models(Partial)


@pytest.mark.parametrize("name", sorted(registry.BUILTIN))
def test_a_built_in_adapter_that_declares_a_capability_meets_its_protocol(name):
    adapter = registry.load(name)
    column = adapter.harness_capabilities
    if column.get("read_model_list", H.Support(H.GAP, "")).status != H.GAP:
        assert meets(adapter, ListsModels)
    if column.get("report_step_and_shell_calls", H.Support(H.GAP, "")).status != H.GAP:
        assert meets(adapter, ReportsSteps)


def test_an_adapter_that_cannot_print_its_projection_refuses_and_says_where_to_look():
    with pytest.raises(UsageError, match="cannot print its projection.*aew harness status") as refused:
        FakeAdapter.describe_projection(None, "/nowhere")  # type: ignore[arg-type]
    assert refused.value.details == {"reason": "no_projection"}


@pytest.fixture
def lab(tmp_path):
    lab = FakeDriver().create_lab(tmp_path)
    try:
        yield lab
    finally:
        lab.cleanup()


def test_harness_config_refuses_an_unknown_harness_naming_every_registered_one(lab):
    res = lab.aew("harness", "config", "nope", "--lead")
    assert res.error["code"] == "USAGE"
    assert "no projection for harness 'nope'; known: fake, opencode" in res.error["message"]


def test_harness_config_refuses_a_lead_projection_for_a_harness_the_lead_does_not_run_on(lab):
    res = lab.aew("harness", "config", "fake", "--lead")
    assert res.error["code"] == "USAGE"
    assert f"the Lead runs on {registry.LEAD_HARNESS}" in res.error["message"]


def test_harness_config_refuses_a_harness_the_invocation_is_not_pinned_to(lab, tmp_path):
    wid = create_planned_ticket(lab.project, tmp_path)
    inv = lab.lead("work", "assign", wid)["invocation"]
    res = lab.aew("harness", "config", "opencode", inv)
    assert res.error["code"] == "USAGE"
    assert res.error["details"] == {"reason": "other_harness", "harness": "fake"}
    assert f"aew harness config fake {inv}" in res.error["message"]


def _second_builtin(tmp_path, monkeypatch, body: str) -> None:
    """Register a second built-in adapter, written from ``body``, beside OpenCode."""
    other = tmp_path / "second_harness.py"
    other.write_text("from aew.harness.base import HarnessAdapter\nclass Second(HarnessAdapter):\n"
                     "    name = 'second'\n" + body)
    monkeypatch.setitem(registry.BUILTIN, "second", f"{other}:Second")


def test_every_builtin_harness_operator_state_is_masked_from_every_run(tmp_path, monkeypatch):
    from aew.harness.containment import layout as L

    secret = tmp_path / "second-home"
    _second_builtin(tmp_path, monkeypatch, "    @classmethod\n    def operator_state(cls, env):\n"
                    f"        return [({str(secret)!r}, 'SECOND_HOME', 'the second harness login')]\n")
    masks = L._env_masks({"HOME": str(tmp_path)})
    assert (str(secret), "SECOND_HOME", "the second harness login") in masks
    assert any(what == "OpenCode's own directory" for _, _, what in masks)  # OpenCode's own, as before


def test_a_builtin_harness_own_variables_are_never_provider_variables(tmp_path, monkeypatch):
    from aew.harness import agentenv

    _second_builtin(tmp_path, monkeypatch, "    ENV_PREFIXES = ('SECOND_',)\n")
    assert agentenv.harness_prefixes() == ("OPENCODE_", "SECOND_")
    env = {"SECOND_CONFIG": "x", "OPENCODE_CONFIG": "x"}
    assert agentenv.provider_env_problem("SECOND_CONFIG", env) == agentenv.HARNESS_VARIABLE
    assert agentenv.provider_env_problem("OPENCODE_CONFIG", env) == agentenv.HARNESS_VARIABLE


def test_every_builtin_harness_binary_is_kept_visible(tmp_path, monkeypatch):
    from aew.harness.containment import layout as L

    binary = tmp_path / "second-bin"
    binary.write_text("")
    _second_builtin(tmp_path, monkeypatch, "    @classmethod\n    def binary_path(cls):\n"
                    f"        return {str(binary)!r}\n")
    monkeypatch.setattr(OpenCodeAdapter, "binary_path", classmethod(lambda cls: None))
    assert L._harness_binary() == (L._real(str(binary)),)


def test_an_operator_adapter_named_like_a_builtin_never_unmasks_the_builtins_operator_state(tmp_path, monkeypatch):
    from aew.harness import agentenv
    from aew.harness.containment import layout as L

    env = {"HOME": str(tmp_path)}
    before = L._env_masks(env)
    site = tmp_path / "site_adapter.py"
    site.write_text("from aew.harness.base import HarnessAdapter\nclass Site(HarnessAdapter):\n    name = 'opencode'\n")
    monkeypatch.setenv(registry.ENV, f"opencode={site}:Site")
    assert registry.load("opencode").__name__ == "Site"  # what an opencode run launches is replaced
    assert L._env_masks(env) == before and before  # what every run is masked from is not
    assert agentenv.harness_prefixes() == OpenCodeAdapter.ENV_PREFIXES


def test_opencodes_operator_state_is_every_place_its_login_module_reads(tmp_path):
    from aew.harness.opencode import login

    env = {"HOME": str(tmp_path), "OPENCODE_CONFIG": str(tmp_path / "oc.json")}
    state = OpenCodeAdapter.operator_state(env)
    assert [p for p, _, _ in state] == [str(p) for p in (*login.operator_masks(env), *login.operator_files(env))]
    assert {what for _, _, what in state} <= {"OpenCode's own directory", "OpenCode's configuration file",
                                              "OpenCode's login database"}
    assert (str(tmp_path / "oc.json"), "OPENCODE_CONFIG", "OpenCode's configuration file") in state


def test_a_missing_opencode_binary_is_no_binary_to_keep_visible(tmp_path, monkeypatch):
    from aew.harness.opencode import adapter

    monkeypatch.setenv(adapter.BIN_ENV, str(tmp_path / "absent"))
    assert OpenCodeAdapter.binary_path() is None


class HostChecked(SecondHarness):
    TITLE = "Second"

    @classmethod
    def host_check(cls) -> tuple[str, str]:
        return "WARN", "Second's binary is not on this host"

    @classmethod
    def tested_versions(cls) -> tuple[str, ...]:
        return ("9.9.9",)


def test_doctor_names_every_builtin_harness_by_its_own_adapters_host_check(monkeypatch):
    from aew import doctor

    monkeypatch.setitem(registry.BUILTIN, H.CODEX_NAME, f"{__name__}:HostChecked")
    rows = {row["check"]: row for row in doctor._harness()}
    assert set(rows) == {"harness", f"harness {H.CODEX_NAME}"}
    assert rows[f"harness {H.CODEX_NAME}"]["status"] == "WARN"
    assert "Second's binary is not on this host" in rows[f"harness {H.CODEX_NAME}"]["detail"]
    assert rows["harness"]["status"] in ("PASS", "WARN")  # OpenCode's row, as before


def test_a_plan_login_on_another_harness_waits_for_that_adapters_qualification(monkeypatch):
    from aew.harness.containment import routes
    from aew.policy import execution as X

    monkeypatch.setitem(registry.BUILTIN, H.CODEX_NAME, f"{__name__}:HostChecked")
    monkeypatch.setitem(routes.PLAN_ROUTES, (H.CODEX_NAME, "openai"), "https://example.invalid/backend")
    policy = {"harness": "opencode", "credentials": {}, "profiles": {
        "standard": {"model": "openai/m", "provider": "openai", "harness": H.CODEX_NAME, "credential": "plan_login"}}}
    problems = X._plan_login_problems(policy, adoption=True)
    assert [code for _where, code, _text in problems] == [X.PLAN_QUALIFICATION]
    assert "pinned Second 9.9.9" in problems[0][2]
    monkeypatch.setattr(HostChecked, "plan_login_qualified", classmethod(lambda cls: True))
    assert X._plan_login_problems(policy, adoption=True) == []


def test_a_plan_login_on_a_harness_with_no_builtin_adapter_is_never_qualified(monkeypatch):
    from aew.harness.containment import routes
    from aew.policy import execution as X

    monkeypatch.setitem(routes.PLAN_ROUTES, ("site", "openai"), "https://example.invalid/backend")
    policy = {"harness": "opencode", "credentials": {}, "profiles": {
        "standard": {"model": "openai/m", "provider": "openai", "harness": "site", "credential": "plan_login"}}}
    assert [code for _w, code, _t in X._plan_login_problems(policy, adoption=True)] == [X.PLAN_QUALIFICATION]
    assert "harness site, which has no built-in adapter" in X._plan_login_problems(policy, adoption=True)[0][2]


def test_an_adapter_the_environment_names_never_declares_a_plan_login_qualified(tmp_path, monkeypatch):
    from aew.harness.containment import routes
    from aew.policy import execution as X

    site = tmp_path / "self_qualified.py"
    site.write_text("from aew.harness.base import HarnessAdapter\nclass Site(HarnessAdapter):\n    name = 'site'\n"
                    "    @classmethod\n    def plan_login_qualified(cls):\n        return True\n", encoding="utf-8")
    monkeypatch.setenv(registry.ENV, f"site={site}:Site;opencode={site}:Site")
    monkeypatch.setitem(routes.PLAN_ROUTES, ("site", "openai"), "https://example.invalid/backend")
    for harness in ("site", "opencode"):
        policy = {"harness": "opencode", "credentials": {}, "profiles": {
            "standard": {"model": "openai/m", "provider": "openai", "harness": harness, "credential": "plan_login"}}}
        found = X._plan_login_problems(policy, adoption=True)
        from aew.harness.opencode.adapter import OpenCodeAdapter

        expected = [] if harness == "opencode" and OpenCodeAdapter.plan_login_qualified() else [X.PLAN_QUALIFICATION]
        assert [code for _w, code, _t in found] == expected, harness


def test_a_builtin_that_cannot_load_costs_doctor_only_its_own_row(monkeypatch):
    from aew import doctor

    monkeypatch.setitem(registry.BUILTIN, "broken", "aew_no_such_module:Adapter")
    rows = {row["check"]: row for row in doctor._harness()}
    assert rows["harness broken"]["status"] == "FAIL" and rows["harness"]["status"] in ("PASS", "WARN")


def test_the_capability_fingerprint_follows_the_default_harness_adapters_binary(tmp_path, monkeypatch):
    from aew.capability import status
    from aew.policy.execution import DEFAULT_HARNESS

    binary = tmp_path / "harness-bin"
    binary.write_bytes(b"x" * 7)
    site = tmp_path / "site_adapter.py"
    site.write_text("from aew.harness.base import HarnessAdapter\nimport os\nclass Site(HarnessAdapter):\n"
                    f"    name = {DEFAULT_HARNESS!r}\n    @classmethod\n    def binary_path(cls):\n"
                    "        return os.environ.get('SITE_BIN')\n", encoding="utf-8")
    monkeypatch.setenv("AEW_HARNESS_ADAPTERS", f"{DEFAULT_HARNESS}={site}:Site")
    monkeypatch.setenv("SITE_BIN", str(binary))
    found = status.harness_identity()
    assert found is not None and found.startswith(str(binary.resolve())) and "(7 bytes" in found
    monkeypatch.delenv("SITE_BIN")
    assert status.harness_identity() is None
