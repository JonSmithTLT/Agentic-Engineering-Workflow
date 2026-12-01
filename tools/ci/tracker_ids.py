#!/usr/bin/env python3
"""Tracker ids in the docstrings and comments of ``src/``, held to a per-file allowance that only shrinks.

A docstring or comment says what the code does; a reason that lives elsewhere links only to an adopted, in-repo design
document by its stable id. A tracker id is none of those: it names a register row, a plan or stage label, a review's
finding or a pull request, which this check counts. The ids it leaves alone are the stable ids of adopted documents:
``ADR-NNNN`` (``docs/implementation/adr/``), a contract position ``A-NN`` that is published under ``docs/contracts/``,
and the section and requirement ids inside those documents (``CS-07``, ``CAPR-01``, ``CB-03``, ``INV-02``, ``O-01``,
``D-01``), which :data:`TRACKER_RE` does not match. Not counted, though the rule excludes them too: review labels in
the ``R2-m3`` form, "plan vN" labels, dates, and single-letter register rows other than ``E`` and ``F`` (``D``, ``Q``,
``R``, ``S``, ``U`` and ``V`` collide with contract and product names). Those are left to review.

    python tools/ci/tracker_ids.py check [--base REF]   # exit 1 on a count that differs from its allowance, or with
                                                        # --base on an allowance that rose against REF's
    python tools/ci/tracker_ids.py write                # lower the allowance to the counts; refuses a rise
    python tools/ci/tracker_ids.py report               # the total and the counts per package

The allowance (``tests/tracker-id-allowance.json``) records each file's count when the check was introduced. A file's
count must equal its allowance: a rise fails, and a fall fails until the same change lowers the allowance (``write``),
so the allowance ratchets down. ``check --base`` (the ``static`` job, on a pull request) also fails when the allowance
itself rose against the base, so a rise cannot be written in by hand. The fast lane's
``tests/unit/test_tracker_ids.py`` runs the count check.
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import io
import json
import re
import subprocess
import sys
import tokenize
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
ALLOWANCE = Path("tests") / "tracker-id-allowance.json"
SCHEMA = "aew/tracker-id-allowance/v1"
SCANNED = Path("src")


def _register() -> Any:
    """``tools/register.py``, the owner of the register's id and finding-label shapes."""
    name = "register_for_tracker_ids"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / "register.py")
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


# One regex, a named group per kind. ``finding`` is the register's own reading of a review's finding labels after the
# pull request or review that raised them (``tools/register.py``'s ``FINDINGS_RE``: "#296 F1 to F4", "review F3").
# ``row`` is a register row: an E or F row with any sub-number or letter suffix (``E12``, ``F15.9``, ``E3c``) or a
# plan of one (``F9-A``), a build stage (``STG-NN``), a system (``SYS-NN``) or a hold group (``HOLD-NN``). ``stage``
# is a plan's milestone or stage label (``M4``, ``M4-E``, ``MS3``). ``pr`` is a pull-request or issue number
# (``#123``). ``position`` is a contract position, a tracker id unless the contract is published (:func:`is_tracker`).
TRACKER_RE = re.compile(
    r"(?P<finding>" + _register().FINDINGS_RE.pattern + r")"
    r"|(?P<row>(?<![\w.-])(?:[EF][0-9]+(?:\.[0-9]+)*[a-z]?(?:-[A-Z](?![\w-]))?|STG-[0-9]{2}|SYS-[0-9]{2}|HOLD-[0-9]{2})(?![\w-]))"
    r"|(?P<stage>(?<![\w.-])(?:M[0-9]+(?:-[A-Z](?![\w]))?|MS[0-9]+[a-z]?)(?![\w-]))"
    r"|(?P<pr>(?<![\w&/#])#[0-9]+(?![\w]))"
    r"|(?P<position>(?<![\w.-])A-[0-9]{2}(?![\w-]))")
# Tool directives in a comment name lint rules, not trackers (a ``noqa`` with its rule codes, a ``type: ignore``):
# removed before the comment is read.
DIRECTIVE_RE = re.compile(r"\b(?:noqa|ruff|pyright|fmt|pragma|nosec)\b(?::?\s*[A-Z]+[0-9]+(?:\s*,\s*[A-Z]+[0-9]+)*)?"
                          r"|\btype:\s*ignore(?:\[[^\]]*\])?")


def published_positions(root: Path = ROOT) -> frozenset[str]:
    """The contract positions published in the repository: each a directory ``docs/contracts/A-NN``."""
    contracts = root / "docs" / "contracts"
    return frozenset(p.name for p in contracts.iterdir() if p.is_dir()) if contracts.is_dir() else frozenset()


def is_tracker(match: re.Match[str], published: frozenset[str]) -> bool:
    return match.lastgroup != "position" or match.group(0) not in published


def tracker_ids(text: str, published: frozenset[str]) -> list[str]:
    """The tracker ids in one docstring or comment, in order."""
    text = DIRECTIVE_RE.sub("", text)
    return [m.group(0) for m in TRACKER_RE.finditer(text) if is_tracker(m, published)]


def prose(source: str) -> Iterator[str]:
    """Every docstring (module, class, function) and every comment of a Python source. A file that does not parse
    yields nothing: its count is then zero, which the allowance check reports as a fall."""
    try:
        tree = ast.parse(source)
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except (SyntaxError, tokenize.TokenError):
        return
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            doc = ast.get_docstring(node, clean=False)
            if doc:
                yield doc
    yield from (tok.string for tok in tokens if tok.type == tokenize.COMMENT)


def counts(root: Path = ROOT) -> dict[str, int]:
    """The tracker ids in each Python file under ``src/`` that has any, by POSIX path relative to ``root``."""
    published = published_positions(root)
    found = {}
    for path in sorted((root / SCANNED).rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        n = sum(len(tracker_ids(text, published)) for text in prose(path.read_text(encoding="utf-8")))
        if n:
            found[path.relative_to(root).as_posix()] = n
    return found


def parse(text: str | None) -> dict[str, int]:
    if text is None:
        return {}
    data = json.loads(text)
    if data.get("schema") != SCHEMA:
        raise ValueError(f"the allowance's schema is not {SCHEMA}")
    files = data.get("files")
    if not isinstance(files, dict) or not all(isinstance(v, int) and v > 0 for v in files.values()):
        raise ValueError("the allowance's files must map each path to a count above zero")
    return files


def dumps(files: Mapping[str, int]) -> str:
    """One file to a line, sorted, so two changes that lower different files merge."""
    return json.dumps({"schema": SCHEMA, "files": dict(sorted(files.items()))}, indent=2) + "\n"


def load(root: Path = ROOT) -> dict[str, int]:
    path = root / ALLOWANCE
    return parse(path.read_text(encoding="utf-8") if path.is_file() else None)


def differences(found: Mapping[str, int], allowed: Mapping[str, int]) -> list[str]:
    """A count that is not its allowance, one line each: a rise, or a fall the allowance was not lowered for."""
    problems = []
    for path in sorted(found.keys() | allowed.keys()):
        have, may = found.get(path, 0), allowed.get(path, 0)
        if have > may:
            problems.append(f"{path}: {have} tracker id(s), its allowance is {may}: say what the code does, and link "
                            "a reason only to an adopted in-repo design document by its stable id")
        elif have < may:
            problems.append(f"{path}: {have} tracker id(s), below its allowance of {may}: lower it in this change "
                            "(`python tools/ci/tracker_ids.py write`)")
    return problems


def risen(head: Mapping[str, int], base: Mapping[str, int]) -> list[str]:
    """Allowance entries above the base's, one line each: the allowance only shrinks."""
    return [f"{path}: the allowance rose from {base.get(path, 0)} to {n}" for path, n in sorted(head.items())
            if n > base.get(path, 0)]


def base_allowance(root: Path, ref: str) -> dict[str, int] | None:
    """The allowance at ``ref``, or None when that commit has none (the change that introduces it)."""
    shown = subprocess.run(["git", "show", f"{ref}:{ALLOWANCE.as_posix()}"], cwd=root, capture_output=True, text=True,
                           encoding="utf-8", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if shown.returncode != 0:
        verify = subprocess.run(["git", "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}"], cwd=root,
                                capture_output=True, text=True,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if verify.returncode != 0:
            raise ValueError(f"{ref} is not a commit here")
        return None
    return parse(shown.stdout)


def by_package(found: Mapping[str, int]) -> dict[str, int]:
    """The counts summed per second-level package of ``src/aew`` (``aew`` for the modules directly under it)."""
    out: dict[str, int] = {}
    for path, n in found.items():
        parts = path.split("/")
        key = "aew." + parts[2] if len(parts) > 3 else "aew"
        out[key] = out.get(key, 0) + n
    return dict(sorted(out.items()))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python tools/ci/tracker_ids.py", description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("command", choices=("check", "write", "report"))
    ap.add_argument("--base", help="check: also fail on an allowance entry above this commit's")
    args = ap.parse_args(argv)
    try:
        return _run(args)
    except ValueError as exc:  # an unreadable allowance or base: exit 2 ("cannot decide"), never 1 ("a count moved")
        print(f"cannot check the tracker ids: {exc}", file=sys.stderr)
        return 2


def _run(args: argparse.Namespace) -> int:
    found, allowed = counts(ROOT), load(ROOT)
    if args.command == "report":
        print(json.dumps({"total": sum(found.values()), "files": len(found), "by_package": by_package(found)},
                         indent=2))
        return 0
    if args.command == "write":
        rises = [p for p, n in found.items() if n > allowed.get(p, 0)]
        if rises and (ROOT / ALLOWANCE).is_file():
            print("the allowance only shrinks; these rose:\n  " + "\n  ".join(differences(
                {p: found[p] for p in rises}, {p: allowed.get(p, 0) for p in rises})), file=sys.stderr)
            return 1
        (ROOT / ALLOWANCE).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / ALLOWANCE).write_bytes(dumps(found).encode("utf-8"))
        print(f"wrote {ALLOWANCE.as_posix()}: {sum(found.values())} tracker id(s) in {len(found)} file(s)")
        return 0
    problems = differences(found, allowed)
    base = base_allowance(ROOT, args.base) if args.base else None
    if base is not None:
        problems += risen(allowed, base)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    print(f"{sum(found.values())} tracker id(s) in {len(found)} file(s), each at its allowance")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
