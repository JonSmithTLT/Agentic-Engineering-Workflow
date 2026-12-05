"""Load and apply the packaged JSON Schemas for AEW records.

The schema registry maps record kinds to files installed with the package,
resolves their references and caches compiled validators. The engine and
other producers use these validators to check stored records and interface
payloads. Configuration readers can obtain the underlying schema to render
field-level validation results.

Schema validation checks record shape. Cross-record rules and workflow
decisions live with the package that uses each record.
"""

from __future__ import annotations

import json
from functools import cache
from importlib import resources
from typing import Any, cast

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from aew.errors import ValidationFailed

SCHEMAS = {
    "control": "control.schema.json",
    "project": "project.schema.json",
    "work-unit": "work-unit.schema.json",
    "plan": "plan.schema.json",
    "decision": "decision.schema.json",
    "evidence": "evidence.schema.json",
    "report": "report.schema.json",
    "selection": "selection.schema.json",
    "guardrails": "guardrails.schema.json",
    "checks": "checks.schema.json",
    "gates": "gates.schema.json",
    "execution": "execution.schema.json",
    "role": "role.schema.json",
    "role-archetype": "role-archetype.schema.json",
    "history": "history.schema.json",
    "transition": "transition.schema.json",
    "transition-events": "transition-events.schema.json",
    "transition-segment": "transition-segment.schema.json",
    "surface": "surface.schema.json",  # the typed Lead surface's result contract
    "codebase-map": "codebase-map.schema.json",  # project maps
    "map-registry": "map-registry.schema.json",
    "run-usage": "run-usage.schema.json",  # a harness run's usage
    "usage-live": "usage-live.schema.json",  # one source's live usage sample
    "pricing": "pricing.schema.json",  # the price table, the manifest's optional policy.pricing
    "stage-intent": "stage-intent.schema.json",  # the StageIntent journal
    "disposition": "disposition.schema.json",  # a disposition of a finding, claim or anomaly
    "gate-correction": "gate-correction.schema.json",  # a parent's mandatory gate replaced on the record
    "scope-correction": "scope-correction.schema.json",  # a test path added to a Ticket's scope
    "ticket-field-registry": "ticket-field-registry.schema.json",  # Ticket field groups
    "coordination-message": "coordination-message.schema.json",  # a Lead-worker message
    "coordination-marker": "coordination-marker.schema.json",  # "a thread exists"
    "coordination-seal": "coordination-seal.schema.json",  # a sealed thread's pin
    "notify-event": "notify-event.schema.json",  # the notifier's stdin
    "spool-event": "spool-event.schema.json",  # an event spool line, per writer kind
    "capability-records": "capability-records.schema.json",  # the capability register's provider records
}


def _load(name: str) -> dict[str, Any]:
    return json.loads(resources.files(__name__).joinpath(SCHEMAS[name]).read_text(encoding="utf-8"))


@cache
def schema(name: str) -> dict[str, Any]:
    """A schema's parsed content (read-only by convention), e.g. for the policy field classes."""
    return _load(name)


@cache
def _registry() -> Registry:
    """Schemas other schemas refer to by ``$id`` (the control state's ``last_transition`` is a transition record)."""
    return Registry().with_resources(
        (schema["$id"], Resource.from_contents(schema)) for schema in (_load(n) for n in SCHEMAS)
        if "$id" in schema)


@cache
def _validator(name: str) -> Draft202012Validator:
    # AEW ships these schemas, so a test checks them against the metaschema once (test_schemas_records) instead of
    # every process paying ``check_schema`` (about 45 ms a schema) on each CLI call.
    return Draft202012Validator(_load(name), registry=_registry())


def iter_errors(name: str, instance: Any) -> list[Any]:
    """Every violation of schema ``name`` by ``instance``, as the validator's structured errors (``absolute_path``,
    ``validator``, ``validator_value``, ``schema_path``), for a caller that renders them without quoting the instance:
    the configuration projection. Its messages quote the instance; never forward
    them."""
    return list(_validator(name).iter_errors(instance))


def validate(name: str, instance: Any, *, source: str) -> None:
    """Raise ValidationFailed listing every schema violation with its location."""
    _raise(_validator(name), instance, f"{source}: does not match schema {name}")


@cache
def _property_validator(name: str, prop: str) -> Draft202012Validator:
    schema = cast(dict[str, Any], _validator(name).schema)
    return Draft202012Validator({**schema["properties"][prop], "$defs": schema.get("$defs", {})},
                                registry=_registry())


def validate_property(name: str, prop: str, instance: Any, *, source: str) -> None:
    """Validate one top-level property of a schema on its own: a submitted section, before the engine uses it
    (a malformed but parseable section must be refused, never crash the code that reads it)."""
    _raise(_property_validator(name, prop), instance, f"{source}: `{prop}` does not match schema {name}", prop)


@cache
def _def_validator(name: str, definition: str) -> Draft202012Validator:
    schema = cast(dict[str, Any], _validator(name).schema)
    return Draft202012Validator({"$ref": f"#/$defs/{definition}", "$defs": schema["$defs"]}, registry=_registry())


def validate_def(name: str, definition: str, instance: Any, *, source: str) -> None:
    """Validate against one ``$defs`` entry of a schema (a history entry or root, apart from its file)."""
    _raise(_def_validator(name, definition), instance, f"{source}: does not match {name}#{definition}")


def _raise(validator: Draft202012Validator, instance: Any, message: str, prefix: str | None = None) -> None:
    errors = sorted(validator.iter_errors(instance), key=lambda e: list(e.absolute_path))
    if errors:
        lines = [f"{'/'.join(map(str, [p for p in (prefix,) if p] + list(e.absolute_path))) or '<root>'}: {e.message}"
                 for e in errors[:20]]
        raise ValidationFailed(message, violations=lines)
