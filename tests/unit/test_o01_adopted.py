"""Pins and freeze checks for the selected O-01 command wire."""

from __future__ import annotations

import ast
import hashlib
import json
import re
import tomllib
from pathlib import Path

import pytest

from aew.o01 import adopted

REPO = Path(__file__).resolve().parents[2]
SOURCE = REPO / "src"
CONTRACTS = REPO / "docs" / "contracts"
REGISTRY_08 = "A-39/action-registry-0.8.json"
REGISTRY_09 = "A-43/action-registry-0.9.json"
REGISTRY_011 = "action-registry-0.11.json"

CONTRACT_NAME = re.compile(
    r"docs/contracts/A-\d+/[\w.-]+"
    r"|(?:action-registry|refusal-reasons)-\d+\.\d+\.json"
    r"|o01-command-\d+\.\d+\.schema\.json"
    r"|openapi-o01-\d+\.\d+\.yaml"
)


def _manifest():
    return json.loads((CONTRACTS / "MANIFEST.json").read_bytes())["files"]


def test_the_vendored_o01_wire_is_byte_equal_to_a63():
    expected = {
        Path(entry["path"]).name: (f"docs/contracts/{entry['path']}", entry["sha256"])
        for entry in _manifest()
        if (entry["position"] == "A-63" and not entry["path"].endswith(".md")) or entry["path"] == REGISTRY_08
    }
    assert adopted.PINS == expected
    assert {path.name for path in adopted.HERE.iterdir()} == set(expected)
    for name, (contract_path, sha256) in expected.items():
        raw = (adopted.HERE / name).read_bytes()
        assert raw == (REPO / contract_path).read_bytes(), name
        assert hashlib.sha256(raw).hexdigest() == sha256, name
        adopted.load(name)


def test_the_0_11_registry_carries_the_0_9_and_0_8_registries_byte_equal():
    raw = (adopted.HERE / REGISTRY_011).read_bytes()
    earlier = json.loads((CONTRACTS / REGISTRY_08).read_bytes())
    selected = json.loads(raw)
    assert len(earlier) == 42
    assert len(selected) == 53
    assert selected[:len(earlier)] == earlier
    assert raw == (CONTRACTS / REGISTRY_09).read_bytes()
    assert list(adopted.registry().items()) == [(row["action"], row) for row in selected]


def test_every_owner_reason_of_every_action_maps_to_an_adopted_code_and_an_unmapped_one_fails_closed():
    codes = adopted.schema()["$defs"]["ReasonCode"]["enum"]
    refusals = adopted.refusals()
    assert refusals.keys() == adopted.registry().keys()
    for action, reasons in refusals.items():
        for reason, code in reasons.items():
            assert adopted.reason_code(action, reason) == code
            assert code in codes, (action, reason)
    action = next(iter(refusals))
    reason = next(iter(refusals[action]))
    with pytest.raises(adopted.UnmappedReason):
        adopted.reason_code(action, "UNKNOWN_REASON")
    with pytest.raises(adopted.UnmappedReason):
        adopted.reason_code("UNKNOWN_ACTION", reason)


def test_the_vendored_wire_ships_in_the_wheel():
    data = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    package = adopted.HERE.parent
    globs = data["tool"]["setuptools"]["package-data"]["aew.o01"]
    shipped = {path for glob in globs for path in package.glob(glob)}
    assert set(adopted.HERE.iterdir()) <= shipped


def _names_o01(name: str) -> bool:
    return name == "aew.o01" or name.startswith("aew.o01.")


def _o01_references(path: Path) -> list[int]:
    """Find imports, literal module names, and qualified dispatch access from outside the package."""
    package = path.parent.relative_to(SOURCE).parts if path.is_relative_to(SOURCE) else ()
    found = []
    for node in ast.walk(ast.parse(path.read_bytes(), filename=str(path))):
        match node:
            case ast.Import(names=aliases):
                names = [alias.name for alias in aliases]
            case ast.ImportFrom(module=module, names=aliases, level=level):
                if level > len(package):
                    continue
                base = ".".join(package[:len(package) - level + 1]) if level else ""
                prefix = ".".join(part for part in (base, module) if part)
                names = [prefix, *(f"{prefix}.{alias.name}" for alias in aliases)]
            case ast.Constant(value=str(value)):
                names = [value]
            case ast.Attribute(attr="DISPATCH", value=ast.Attribute(attr="owners", value=ast.Attribute(attr="o01"))):
                # Attribute access through a parent package can reach the dict without importing its module here.
                found.append(node.lineno)
                continue
            case _:
                continue
        if any(_names_o01(name) for name in names):
            found.append(node.lineno)
    return sorted(found)


def test_nothing_outside_aew_o01_imports_it_yet():
    package = adopted.HERE.parent
    paths = [
        path
        for root in (SOURCE / "aew", REPO / "g3", REPO / "tools")
        for path in root.rglob("*.py")
        if not path.is_relative_to(package)
    ]
    assert {path.relative_to(REPO): lines for path in paths if (lines := _o01_references(path))} == {}


def test_the_o01_reference_check_finds_the_planted_imports_and_dispatch_mutation(tmp_path: Path):
    probe = tmp_path / "probe.py"
    probe.write_bytes(
        b"import aew.o01.adopted\n"
        b"from aew.o01 import owners\n"
        b"from aew import o01\n"
        b'importlib.import_module("aew.o01.adopted")\n'
        b"aew.o01.owners.DISPATCH.clear()\n"
    )
    assert _o01_references(probe) == [1, 2, 3, 4, 5]


def _withdrawn_names(path: Path, published_paths: set[str], published_names: set[str]) -> set[str]:
    try:
        content = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return set()
    return {
        name for name in CONTRACT_NAME.findall(content)
        if name.rstrip(".") not in (published_paths if name.startswith("docs/contracts/") else published_names)
    }


def test_nothing_under_src_or_tests_names_a_withdrawn_contract_copy():
    paths = {f"docs/contracts/{entry['path']}" for entry in _manifest()}
    names = {Path(path).name for path in paths}
    assert {
        path.relative_to(REPO): withdrawn
        for root in (SOURCE, REPO / "tests")
        for path in root.rglob("*")
        if "__pycache__" not in path.parts and path.is_file()
        if (withdrawn := _withdrawn_names(path, paths, names))
    } == {}


def test_the_withdrawn_copy_check_finds_a_planted_name_and_path(tmp_path: Path):
    paths = {f"docs/contracts/{entry['path']}" for entry in _manifest()}
    names = {Path(path).name for path in paths}
    withdrawn_name = "o01-command-0.10" + ".schema.json"
    withdrawn_path = "docs/contracts/" + "A-62/" + withdrawn_name
    probe = tmp_path / "probe.txt"
    probe.write_bytes(f"{withdrawn_name}\n{withdrawn_path}\n".encode())
    assert _withdrawn_names(probe, paths, names) == {withdrawn_name, withdrawn_path}


def test_admitted_is_the_0_8_registrys_42_actions():
    rows = json.loads((CONTRACTS / REGISTRY_08).read_bytes())
    assert len(adopted.admitted()) == 42
    assert adopted.admitted() == {row["action"] for row in rows}


def test_wire_version_is_read_from_the_vendored_schema(monkeypatch: pytest.MonkeyPatch):
    assert adopted.wire_version() == "o01-command-0.11-candidate"
    replacement = {"$defs": {"CommandSet": {"properties": {"wire_version": {"const": "test-version"}}}}}
    monkeypatch.setattr(adopted, "schema", lambda: replacement)
    assert adopted.wire_version() == "test-version"


def test_o01_errors_validates_against_a_named_schema_definition():
    codes = adopted.schema()["$defs"]["ReasonCode"]["enum"]
    assert adopted.o01_errors("ReasonCode", codes[0]) == []
    assert adopted.o01_errors("ReasonCode", "UNKNOWN_CODE")


def test_an_edited_vendored_file_is_refused_at_load(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    path = adopted.HERE / REGISTRY_011
    raw = bytearray(path.read_bytes())
    raw[1] ^= 1
    (tmp_path / path.name).write_bytes(raw)
    monkeypatch.setattr(adopted, "HERE", tmp_path)
    adopted.load.cache_clear()
    try:
        with pytest.raises(adopted.AdoptedFileChanged):
            adopted.load(path.name)
    finally:
        adopted.load.cache_clear()
