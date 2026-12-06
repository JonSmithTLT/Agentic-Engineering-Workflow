"""The register's data, ``future-work.yaml`` and ``decisions-due.yaml``, parsed once per test process on first use
and shared, read-only, by every module that reads it (``tests/unit/test_register.py``,
``tests/unit/test_docs_merge.py``). Each used to parse both files into a module global at import, so collecting
either module cost a parse, and a process that ran both kept two copies.

The caller names the file, by the path ``tools/register.py`` owns (``register.YAML``, ``register.DUE_YAML``): a
helper that named a ``docs/`` file itself would be a reader outside the fast lane, which a docs-only change skips.

A consumer must not mutate what it is given: a test that changes the data takes a ``copy.deepcopy`` first, as every
one of them does."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import shared_setup
import yaml

LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)  # the same data as safe_load, faster


@shared_setup.once
def parsed(path: Path) -> Any:
    """The YAML file at ``path``, as parsed: the same object for every caller in this process."""
    return yaml.load(path.read_text(encoding="utf-8"), Loader=LOADER)  # noqa: S506  (a safe loader)
