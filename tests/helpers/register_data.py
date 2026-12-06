"""The register's data, ``docs/implementation/future-work.yaml`` and ``decisions-due.yaml``, parsed once per test
process on first use and shared, read-only, by every module that reads it (``tests/unit/test_register.py``,
``tests/unit/test_docs_merge.py``). Each used to parse both files into a module global at import, so collecting
either module cost a parse, and a process that ran both kept two copies.

A consumer must not mutate what it is given: a test that changes the data takes a ``copy.deepcopy`` first, as every
one of them does."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import shared_setup
import yaml

ROOT = Path(__file__).resolve().parents[2]
LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)  # the same data as safe_load, faster


@shared_setup.once
def _parsed(rel: str) -> Any:
    return yaml.load((ROOT / rel).read_text(encoding="utf-8"), Loader=LOADER)  # noqa: S506  (a safe loader)


def data() -> dict[str, Any]:
    """The register, ``future-work.yaml``, as parsed."""
    return _parsed("docs/implementation/future-work.yaml")


def due() -> dict[str, Any]:
    """The decisions due, ``decisions-due.yaml``, as parsed."""
    return _parsed("docs/implementation/decisions-due.yaml")
