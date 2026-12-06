"""A role's declared independence is read and enforced: ``independence.requires_distinct_invocation_from`` on an
archetype and on a card names the archetypes whose runs on the same unit a run of it may not be, a card only adds to
its archetype's list, a name that is no archetype is refused at load, and the engine refuses a submission by a run that
is one of those runs (the unit's implementer, or the planner whose proposal the accepted plan was adopted from)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from aew import roles
from aew.engine.evidence_ops import EvidenceCommands
from aew.errors import ValidationFailed
from aew.knowledge import evidence as E


def test_every_builtin_role_names_only_archetypes_and_the_plan_assessor_names_the_planner():
    for name in roles.ARCHETYPES:
        assert set(roles.distinct_from(name, None)) <= set(roles.ARCHETYPES)
    for card in roles.builtin_cards().values():
        assert set(roles.distinct_from(card.archetype, card.meta)) <= set(roles.ARCHETYPES)
    assessor = roles.builtin_cards()[E.ASSESSOR_CARD]
    assert roles.distinct_from(assessor.archetype, assessor.meta) == ("implementer", "planner")
    assert roles.distinct_from("reviewer", roles.builtin_cards()["code_reviewer"].meta) == ("implementer",)
    assert roles.distinct_from("verifier", None) == ("implementer",)


def test_a_card_only_adds_to_its_archetypes_independence():
    card = {"independence": {"requires_distinct_invocation_from": ["planner", "implementer"]}}
    assert roles.distinct_from("reviewer", card) == ("implementer", "planner")
    assert roles.distinct_from("reviewer", {"independence": {}}) == ("implementer",)


def test_a_card_naming_no_archetype_is_refused_at_load():
    meta = {**roles.builtin_cards()[E.ASSESSOR_CARD].meta,
            "independence": {"requires_distinct_invocation_from": ["plannr"]}}
    with pytest.raises(ValidationFailed) as err:
        roles.validate_card(meta, source="roles/assessor.yaml")
    assert err.value.details["reason"] == "unknown_independence_role"
    assert "plannr" in err.value.message


def test_a_card_naming_its_own_archetype_is_refused_at_load():
    """Every run of such a card would count against itself and be refused, so it never loads."""
    meta = {**roles.builtin_cards()["code_reviewer"].meta,
            "independence": {"requires_distinct_invocation_from": ["reviewer"]}}
    with pytest.raises(ValidationFailed) as err:
        roles.validate_card(meta, source="roles/self.yaml")
    assert err.value.details["reason"] == "own_independence_role"


def _ops(author: dict):
    """The method under test needs only the accepted plan's author from its object."""
    return SimpleNamespace(_accepted_plan_author=lambda unit: author)


def _state(**unit):
    invocations = {"INV-0001": {"role": "implementer"}, "INV-0002": {"role": "reviewer"},
                   "INV-0003": {"role": "planner"}}
    return {"work": {"T-0001": {"invocations": list(invocations), **unit}}, "invocations": invocations}


def _assessor(inv_id: str) -> tuple[str, dict]:
    card = roles.builtin_cards()[E.ASSESSOR_CARD]
    return inv_id, {"role": card.archetype, "work_unit": "T-0001", "card": card.pin()}


def check(ops, state, inv_id, inv):
    EvidenceCommands._require_distinct_invocation(ops, state, inv_id, inv)  # type: ignore[arg-type]


def test_a_distinct_run_submits():
    check(_ops({"role": "planner", "invocation": "INV-0003"}), _state(implementer_invocation="INV-0001"),
          *_assessor("INV-0002"))


def test_the_planner_whose_proposal_was_adopted_never_assesses_the_plan():
    with pytest.raises(ValidationFailed) as err:
        check(_ops({"role": "planner", "invocation": "INV-0002"}), _state(), *_assessor("INV-0002"))
    assert err.value.details == {"reason": "not_distinct_invocation", "invocation": "INV-0002", "role": "planner",
                                 "named": ["implementer", "planner"]}
    assert "aew invoke cancel INV-0002" in err.value.message


def test_the_units_implementer_never_reviews_its_change():
    inv = {"role": "reviewer", "work_unit": "T-0001", "card": roles.builtin_cards()["code_reviewer"].pin()}
    with pytest.raises(ValidationFailed) as err:
        check(_ops({}), _state(implementer_invocation="INV-0002"), "INV-0002", inv)
    assert err.value.details["role"] == "implementer"


def test_a_lead_written_plan_has_no_author_run_to_be_distinct_from():
    check(_ops({"role": "lead", "generation": 1}), _state(), *_assessor("INV-0002"))
