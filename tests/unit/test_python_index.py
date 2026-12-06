"""The stored Python index's own rules, checked without a project."""

import ast
import inspect

from aew.maps import python_index, semantic


def test_the_index_takes_its_blob_and_row_caps_from_the_syntax_profile_never_its_own():
    """One owner per cap: a file the syntax profile skips as too large is the file the index skips, at the same size."""
    tree = ast.parse(inspect.getsource(python_index))
    assigned = {target.id for node in tree.body if isinstance(node, ast.Assign) for target in node.targets
                if isinstance(target, ast.Name)}
    assert not assigned & {"MAX_BLOB_BYTES", "MAX_ROWS", "LFS_PREFIX"}
    assert (python_index.MAX_BLOB_BYTES, python_index.MAX_ROWS, python_index.LFS_PREFIX) == (
        semantic.MAX_BLOB_BYTES, semantic.MAX_ROWS, semantic.LFS_PREFIX)
