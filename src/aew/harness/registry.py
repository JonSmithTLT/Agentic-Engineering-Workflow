"""Harness adapter registry: built-in adapters plus operator-configured ones (``AEW_HARNESS_ADAPTERS``).

``AEW_HARNESS_ADAPTERS="name=package.module:Class;other=C:/path/adapter.py:Class"`` registers extra
adapters (the fake harness in tests, or a site adapter). It is read from the launching Lead's environment
and never passed to the agent.
"""

from __future__ import annotations

import importlib
import importlib.util
import os
import sys

from aew.errors import HarnessIncompatible
from aew.harness.base import HarnessAdapter
from aew.harness.models import ModelIdentity

ENV = "AEW_HARNESS_ADAPTERS"
BUILTIN = {"opencode": "aew.harness.opencode.adapter:OpenCodeAdapter"}
# The harness the Lead runs on (``aew opencode``): read by the Lead projection's refusal and the Lead's network (the
# route its plan logins are relayed on). The Lead's command, its projection (``engine.api``) and its launcher still
# name ``aew.harness.opencode.lead`` directly.
LEAD_HARNESS = "opencode"


def specs() -> dict[str, str]:
    out = dict(BUILTIN)
    for item in filter(None, (os.environ.get(ENV) or "").split(";")):
        name, _, target = item.partition("=")
        if name.strip() and target.strip():
            out[name.strip()] = target.strip()
    return out


def load(name: str) -> type[HarnessAdapter]:
    target = specs().get(name)
    if target is None:
        raise HarnessIncompatible(f"no harness adapter named {name!r}", known=sorted(specs()))
    return _load(name, target)


def builtin_adapters() -> list[tuple[str, type[HarnessAdapter]]]:
    """Every built-in adapter, by name, loaded from the target AEW ships (:data:`BUILTIN`), never from ``ENV``. An
    ``ENV`` entry of a built-in's name replaces the adapter a run of that name launches; it never replaces what the
    built-in declares to every run (its operator-state masks, its own variables, its event map, its capabilities),
    because the operator's state for that harness is still on the host. An adapter only ``ENV`` names declares none of
    these: it is the operator's or a test's, and is read only for its own runs. Raises ``HarnessIncompatible`` when a
    built-in cannot be loaded, so nothing a built-in declares is ever silently left out."""
    return [(name, _load(name, BUILTIN[name])) for name in sorted(BUILTIN)]


def load_builtin(name: str) -> type[HarnessAdapter]:
    """One built-in adapter, from the target AEW ships, never from ``ENV`` (as :func:`builtin_adapters` reads them)."""
    return _load(name, BUILTIN[name])


def _load(name: str, target: str) -> type[HarnessAdapter]:
    where, _, cls_name = target.rpartition(":")
    try:
        if where.endswith(".py"):
            spec = importlib.util.spec_from_file_location(f"aew_harness_{name}", where)
            if spec is None or spec.loader is None:
                raise ImportError(where)
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
        else:
            module = importlib.import_module(where)
        cls = getattr(module, cls_name)
    except (ImportError, AttributeError, OSError) as exc:
        raise HarnessIncompatible(f"harness adapter {name!r} is not available: {exc}", target=target) from None
    if not (isinstance(cls, type) and issubclass(cls, HarnessAdapter)):
        raise HarnessIncompatible(f"{target} is not a HarnessAdapter")
    return cls


def model_identity(harness: str, provider: str | None, model: str, field: str) -> ModelIdentity:
    """The named harness adapter's model identity (``HarnessAdapter.model_identity``), the one rule for resolving a
    profile's model (``aew.policy.execution.ModelIdentityFn``). An adapter that cannot be loaded here gets the rule
    every adapter inherits: its launch is refused on its own, and the pin it would carry is still the same pair."""
    try:
        cls = load(harness)
    except HarnessIncompatible:
        cls = HarnessAdapter
    return cls.model_identity(provider, model, field=field)
