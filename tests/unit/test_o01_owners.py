"""The owner dispatch table is dormant and determines the served set."""

import pytest

from aew.o01 import owners


def test_the_dispatch_table_is_empty_and_the_served_set_is_its_keys(monkeypatch: pytest.MonkeyPatch):
    assert owners.DISPATCH == {}
    assert owners.served() == frozenset(owners.DISPATCH)

    class ExampleHandler:
        owner = "EXAMPLE"

    monkeypatch.setitem(owners.DISPATCH, "EXAMPLE_ACTION", ExampleHandler())
    assert owners.served() == frozenset({"EXAMPLE_ACTION"})
