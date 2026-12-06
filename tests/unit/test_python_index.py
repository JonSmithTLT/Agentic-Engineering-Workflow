"""The stored Python index's own rules and its callers' checks, without a project."""

import ast
import inspect
from types import SimpleNamespace

import pytest
from conftest import git, make_git_repo

from aew.errors import StaleAuthority
from aew.maps import python_index, semantic, service


def test_the_index_takes_its_blob_and_row_caps_from_the_syntax_profile_never_its_own():
    """One owner per cap: a file the syntax profile skips as too large is the file the index skips, at the same size."""
    tree = ast.parse(inspect.getsource(python_index))
    assigned = {target.id for node in tree.body if isinstance(node, ast.Assign) for target in node.targets
                if isinstance(target, ast.Name)}
    assert not assigned & {"MAX_BLOB_BYTES", "MAX_ROWS", "LFS_PREFIX"}
    assert (python_index.MAX_BLOB_BYTES, python_index.MAX_ROWS, python_index.LFS_PREFIX) == (
        semantic.MAX_BLOB_BYTES, semantic.MAX_ROWS, semantic.LFS_PREFIX)


SEATED = {"kind": "lead", "token_id": "LT-a", "generation": 3}


def committed(seat=None, tokens=None):
    state = {"lead": {"status": "active", "token_id": "LT-a", "generation": 3, **(seat or {})},
             "tokens": {"LT-a": {"revoked_at": None}, "LT-b": {"revoked_at": None}, **(tokens or {})}}
    return SimpleNamespace(store=SimpleNamespace(read_committed=lambda: state))


@pytest.mark.parametrize("seat, tokens", [
    ({"token_id": "LT-b"}, None),  # another Lead holds the seat
    (None, {"LT-a": {"revoked_at": "2026-12-06T00:00:00Z"}}),  # this Lead's credential was revoked
    ({"generation": 4}, None),  # a later generation: this Lead's is older
    ({"status": "vacant"}, None),  # nobody holds the seat
], ids=["another_token", "revoked", "older_generation", "vacant"])
def test_a_dispatch_publishes_the_index_only_while_its_lead_holds_the_seat(seat, tokens):
    service.lead_still_seated(committed(), SEATED)  # the seat as the dispatch authenticated it
    with pytest.raises(StaleAuthority):
        service.lead_still_seated(committed(seat, tokens), SEATED)


@pytest.mark.parametrize("seconds", [0.0, -1.0])
def test_a_stored_snapshot_is_reused_with_no_time_left_and_records_no_failure(tmp_path, seconds):
    repo = make_git_repo(tmp_path / "repo", {"a.py": "def a(): pass\n"})
    head = git("rev-parse", "HEAD", cwd=repo)
    engine = SimpleNamespace(aew_root=tmp_path / ".aew", repo_root=repo, authoritative_commit=lambda: head)
    assert service.refresh_symbol_index(engine)["status"] == "built"
    again = service.refresh_symbol_index(engine, seconds=seconds)
    assert (again["status"], again["commit"]) == ("reused", head)
    assert not (engine.aew_root / service.INDEX_FAILED_REL).exists()
