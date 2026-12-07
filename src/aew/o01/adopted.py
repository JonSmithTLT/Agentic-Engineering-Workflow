"""The selected O-01 0.11 machine files, vendored byte for byte from A-63.

The published manifest supplies each SHA-256 pin. A file that differs from its pin is refused at load.
The earlier action registry supplies the initial admitted action set.
"""

from __future__ import annotations

import hashlib
import json
from functools import cache
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator, FormatChecker

HERE = Path(__file__).resolve().parent / "adopted"
# File name to (published contract path, SHA-256 of the published bytes).
PINS: dict[str, tuple[str, str]] = {
    "action-registry-0.8.json": (
        "docs/contracts/A-39/action-registry-0.8.json",
        "d1da2da9afa2e932a3bc8322c0e2d294a137c27efad435c12259ddd8626113a9",
    ),
    "action-registry-0.11.json": (
        "docs/contracts/A-63/action-registry-0.11.json",
        "15411e8319fc5aa338c9ce758d1cd903c5e8129cd4fe14f15659c33b5071ecb6",
    ),
    "refusal-reasons-0.11.json": (
        "docs/contracts/A-63/refusal-reasons-0.11.json",
        "9da9b7064fbf5abc608cd26abba251bac39c9d00409c7bb7d734e6b1610a2887",
    ),
    "o01-command-0.11.schema.json": (
        "docs/contracts/A-63/o01-command-0.11.schema.json",
        "10cece383d5c7ffe8f6c1d89305b1643b3f2986a9b0795d3dee843b272b7de90",
    ),
    "openapi-o01-0.11.yaml": (
        "docs/contracts/A-63/openapi-o01-0.11.yaml",
        "cf4fc4465e00d61a8490b6f181881f998ebb845a25ccbee626f4ca6084a31b14",
    ),
}


class AdoptedFileChanged(RuntimeError):
    """A vendored file no longer matches its published pin."""


class UnmappedReason(LookupError):
    """The published refusal map has no code for this action and reason."""


@cache
def load(name: str) -> Any:
    """Check a vendored file's pin before parsing it."""
    _, expected = PINS[name]
    raw = (HERE / name).read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise AdoptedFileChanged(f"{name} does not match its published pin {expected}")
    if name.endswith(".yaml"):
        return yaml.safe_load(raw)
    return json.loads(raw)


def registry() -> dict[str, dict[str, Any]]:
    """Index the selected wire's action rows in registry order."""
    return {row["action"]: row for row in load("action-registry-0.11.json")}


def refusals() -> dict[str, dict[str, str]]:
    """Read the refusal codes keyed by action and owner reason."""
    return load("refusal-reasons-0.11.json")


def schema() -> dict[str, Any]:
    """Read the selected command schema."""
    return load("o01-command-0.11.schema.json")


@cache
def _validator(ref: str) -> Draft202012Validator:
    return Draft202012Validator(
        {"$defs": schema()["$defs"], "$ref": f"#/$defs/{ref}"},
        format_checker=FormatChecker(),
    )


def o01_errors(ref: str, body: Any) -> list[str]:
    """Report schema errors for an O-01 body against the named definition."""
    return [
        f"{'/'.join(map(str, error.absolute_path))}: {error.message[:200]}"
        for error in _validator(ref).iter_errors(body)
    ]


def wire_version() -> str:
    """Read the wire version required by the command set definition."""
    return schema()["$defs"]["CommandSet"]["properties"]["wire_version"]["const"]


def admitted() -> frozenset[str]:
    """Read the initial admitted action names from the earlier registry."""
    return frozenset(row["action"] for row in load("action-registry-0.8.json"))


def reason_code(action: str, reason: str) -> str:
    """Resolve an owner reason to its published code for this action."""
    reason_map = refusals()
    try:
        return reason_map[action][reason]
    except KeyError as error:
        raise UnmappedReason(f"No refusal code for action {action!r} and reason {reason!r}") from error
