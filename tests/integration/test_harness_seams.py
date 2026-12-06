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
        def read_model_list(self, contract, agent_env, *, until):  # the old check's only member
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
