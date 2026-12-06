"""Every process AEW starts on Windows opens no console window.

The scan is mechanical. Every call in ``src/``, ``g3/`` and ``eval/aew_eval/`` of a :mod:`subprocess` start
(``run``, ``call``, ``check_call``, ``check_output``, ``Popen``, ``getoutput``, ``getstatusoutput``, through
``import subprocess``, ``import subprocess as sp`` or ``from subprocess import run``) and of ``asyncio``'s
``create_subprocess_exec`` and ``create_subprocess_shell`` passes ``creationflags=``, or spreads a ``**name`` that its
function or its module binds to a value naming ``creationflags`` (``{"creationflags": ...} if IS_WINDOWS else
{...}``). Every other call is in :data:`CLASSIFIED`, by file, enclosing scope and callee, with how many such calls the
scope holds and why it needs no flag: nearly all of them never run on Windows. A new call without the flag fails until
it passes one or is classified, and a row whose calls have gone, or whose count no longer matches, fails too.

Only the keyword's presence is checked, not its value: ``operator_autostart`` passes ``CREATE_NEW_CONSOLE`` with a
hidden window on purpose. What the scan does not see: a start reached through a value (``getattr(subprocess, "run")``,
``functools.partial``, a start bound to an attribute or passed as an argument), a plain alias of a start
(``run = subprocess.run`` then ``run([...])``), a flags dict rebound in the same scope (``flags = {"creationflags":
...}`` then ``flags = {}`` then ``Popen(..., **flags)``, which passes because any binding in the scope counts),
``os`` starts (``os.system``, ``os.startfile``, ``os.spawn*``) and ``multiprocessing`` or
``concurrent.futures`` workers.
"""

from __future__ import annotations

import ast
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
ROOTS = ("src", "g3", "eval/aew_eval")
SUBPROCESS_STARTS = frozenset({"run", "call", "check_call", "check_output", "Popen", "getoutput", "getstatusoutput"})
ASYNCIO_STARTS = frozenset({"create_subprocess_exec", "create_subprocess_shell"})

NOT_ON_WINDOWS = "never runs on Windows"
BWRAP = f"{NOT_ON_WINDOWS}: it starts bubblewrap, which only Linux has"
# (file, scope, callee) -> (calls in that scope without the flag, why none needs it)
CLASSIFIED: dict[tuple[str, str, str], tuple[int, str]] = {
    ("src/aew/harness/containment/layout.py", "_walk_in_namespace", "run"): (1, BWRAP),
    ("src/aew/harness/containment/probe.py", "_self_test", "run"): (1, BWRAP),
    ("src/aew/harness/containment/probe.py", "mechanism", "run"): (1, BWRAP),
    ("src/aew/harness/containment/shim.py", "start_server", "Popen"): (
        1, f"{NOT_ON_WINDOWS}: the network shim runs inside the Linux sandbox only"),
    ("src/aew/harness/containment/shim.py", "main", "Popen"): (
        1, f"{NOT_ON_WINDOWS}: the network shim runs inside the Linux sandbox only"),
    ("src/aew/harness/opencode/lead.py", "ContainedLead._seed_logins", "run"): (1, BWRAP),
    ("eval/aew_eval/raw.py", "verify_layout", "run"): (1, BWRAP),
    ("src/aew/harness/dashboard_autostart.py", "open_browser", "Popen"): (
        1, f"{NOT_ON_WINDOWS}: Windows returns earlier through os.startfile; this is the xdg-open branch"),
    ("src/aew/harness/operator_autostart.py", "_start", "run"): (
        1, f"{NOT_ON_WINDOWS}: the POSIX branch; Windows returns earlier with its own hidden console"),
    ("src/aew/harness/procs.py", "ProcessTree._spawn", "Popen"): (
        3, f"{NOT_ON_WINDOWS}: the POSIX branch; the Windows branch adds CREATE_NO_WINDOW to the caller's flags"),
    ("src/aew/harness/procs.py", "run_session_tree", "call"): (
        1, f"{NOT_ON_WINDOWS}: a host that is neither Windows nor Linux; Windows returns earlier"),
    ("src/aew/harness/procs.py", "run_session_tree", "Popen"): (
        1, f"{NOT_ON_WINDOWS}: the Linux session reaper; Windows returns earlier"),
    ("src/aew/harness/procs.py", "spawn_detached", "Popen"): (
        1, f"{NOT_ON_WINDOWS}: the POSIX return; Windows returns earlier with CREATE_NO_WINDOW"),
    ("src/aew/kit/__main__.py", "main", "call"): (
        1, f"{NOT_ON_WINDOWS}: Windows returns earlier, before the kit launches anything"),
}


def _carries_flags(value: ast.AST) -> bool:
    """Whether an expression names ``creationflags``: a dict key, a ``dict(creationflags=...)`` keyword."""
    return any((isinstance(n, ast.Constant) and n.value == "creationflags")
               or (isinstance(n, ast.keyword) and n.arg == "creationflags") for n in ast.walk(value))


class _Scanner(ast.NodeVisitor):
    def __init__(self) -> None:
        self.modules: dict[str, str] = {}  # local name -> "subprocess" or "asyncio"
        self.direct: dict[str, str] = {}  # local name -> the subprocess start it is
        self.scopes: list[str] = []
        self.flagged: list[set[str]] = [set()]  # per scope: names bound to a value that names creationflags
        self.found: Counter[tuple[str, str]] = Counter()

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            if alias.name in ("subprocess", "asyncio"):
                self.modules[alias.asname or alias.name] = alias.name

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.module == "subprocess":
            for alias in node.names:
                if alias.name in SUBPROCESS_STARTS:
                    self.direct[alias.asname or alias.name] = alias.name

    def _scope(self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> None:
        self.scopes.append(node.name)
        if not isinstance(node, ast.ClassDef):
            self.flagged.append(_flag_names(ast.walk(node)))
        self.generic_visit(node)
        if not isinstance(node, ast.ClassDef):
            self.flagged.pop()
        self.scopes.pop()

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = _scope

    def visit_Module(self, node: ast.Module) -> None:
        self.flagged = [_flag_names(node.body)]
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        callee = self._start(node.func)
        if callee is not None and not self._passes(node):
            self.found[(".".join(self.scopes) or "<module>", callee)] += 1
        self.generic_visit(node)

    def _start(self, func: ast.expr) -> str | None:
        if isinstance(func, ast.Name):
            return self.direct.get(func.id)
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            module = self.modules.get(func.value.id)
            if (module == "subprocess" and func.attr in SUBPROCESS_STARTS
                    or module == "asyncio" and func.attr in ASYNCIO_STARTS):
                return func.attr
        return None

    def _passes(self, node: ast.Call) -> bool:
        for kw in node.keywords:
            if kw.arg == "creationflags":
                return True
            spread = kw.value.id if kw.arg is None and isinstance(kw.value, ast.Name) else None
            if spread is not None and any(spread in names for names in self.flagged):
                return True
        return False


def _flag_names(nodes: Iterable[ast.AST]) -> set[str]:
    """The names a plain or annotated assignment among ``nodes`` binds to a value that names ``creationflags``."""
    out: set[str] = set()
    for node in nodes:
        if isinstance(node, ast.Assign) and _carries_flags(node.value):
            out |= {t.id for t in node.targets if isinstance(t, ast.Name)}
        elif (isinstance(node, ast.AnnAssign) and node.value is not None and isinstance(node.target, ast.Name)
              and _carries_flags(node.value)):
            out.add(node.target.id)
    return out


def scan(source: str) -> Counter[tuple[str, str]]:
    """``(scope, callee)`` of every process start in ``source`` that passes no ``creationflags``, counted."""
    scanner = _Scanner()
    scanner.visit(ast.parse(source))
    return scanner.found


def problems(sources: dict[str, str], table: dict[tuple[str, str, str], tuple[int, str]]) -> list[str]:
    found: Counter[tuple[str, str, str]] = Counter()
    for path, source in sources.items():
        for (scope, callee), n in scan(source).items():
            found[(path, scope, callee)] += n
    out = [f"{p}::{s}: {c}() starts a process with no creationflags (CREATE_NO_WINDOW), {n} call(s); pass it, or "
           f"classify the site in CLASSIFIED with why it needs none" for (p, s, c), n in sorted(found.items())
           if (p, s, c) not in table]
    out += [f"{p}::{s}: CLASSIFIED says {want} {c}() call(s) with no flag, the code has {found[(p, s, c)]}"
            for (p, s, c), (want, _why) in sorted(table.items()) if found[(p, s, c)] != want]
    return out


def sources() -> dict[str, str]:
    return {p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf-8") for root in ROOTS
            for p in sorted((ROOT / root).rglob("*.py"))}


def test_every_process_start_opens_no_console_window_or_is_classified_with_why():
    assert problems(sources(), CLASSIFIED) == []


def test_every_classified_site_says_why():
    assert [k for k, (n, why) in CLASSIFIED.items() if n < 1 or not why.strip()] == []


# ------------------------------------------------------------------------------------------------ planted controls

GOOD = """import subprocess
NO_WINDOW = 0
def go():
    subprocess.run(['git', 'status'], creationflags=NO_WINDOW)
"""
SPREAD = """import subprocess, sys
def go():
    flags = {"creationflags": 0x08000000} if sys.platform == "win32" else {"start_new_session": True}
    subprocess.Popen(['x'], **flags)
"""
BARE = """import subprocess
def go():
    subprocess.run(['git', 'status'])
"""
ALIASED = """import subprocess as sp
class Box:
    def go(self):
        sp.check_output(['x'])
"""
FROM_IMPORT = """from subprocess import Popen as P
def go():
    P(['x'])
"""
ASYNC = """import asyncio
async def go():
    await asyncio.create_subprocess_exec('x')
"""
PASS_THROUGH = """import subprocess
def go(**kwargs):
    subprocess.Popen(['x'], **kwargs)
"""
MODULE_SPREAD = """import subprocess
FLAGS = {"creationflags": 0x08000000}
def go():
    subprocess.Popen(['x'], **FLAGS)
"""
OTHER_FUNCTION = """import subprocess
def make():
    flags = {"creationflags": 0x08000000}
    return flags
def go():
    flags = {}
    subprocess.Popen(['x'], **flags)
"""
NOT_A_START = """import subprocess
def run(x):
    return x
def go():
    run(['x'])
    subprocess.DEVNULL
"""


@pytest.mark.parametrize(("source", "table", "says"), [
    (GOOD, {}, []),
    (SPREAD, {}, []),
    (NOT_A_START, {}, []),
    (BARE, {}, ["m.py::go: run() starts a process with no creationflags"]),
    (ALIASED, {}, ["m.py::Box.go: check_output() starts a process with no creationflags"]),
    (FROM_IMPORT, {}, ["m.py::go: Popen() starts a process with no creationflags"]),
    (ASYNC, {}, ["m.py::go: create_subprocess_exec() starts a process with no creationflags"]),
    (PASS_THROUGH, {}, ["m.py::go: Popen() starts a process with no creationflags"]),
    (MODULE_SPREAD, {}, []),
    (OTHER_FUNCTION, {}, ["m.py::go: Popen() starts a process with no creationflags"]),
    (BARE, {("m.py", "go", "run"): (1, "planted")}, []),
    (BARE, {("m.py", "go", "run"): (2, "planted")}, ["m.py::go: CLASSIFIED says 2 run() call(s) with no flag, the "
                                                     "code has 1"]),
    (GOOD, {("m.py", "go", "run"): (1, "planted")}, ["m.py::go: CLASSIFIED says 1 run() call(s) with no flag, the "
                                                     "code has 0"]),
], ids=["flag", "spread", "not_a_start", "bare", "aliased", "from_import", "asyncio", "pass_through", "module_spread",
        "other_function", "classified", "miscounted", "stale"])
def test_the_scan_fails_a_start_with_no_flag_and_each_unclassified_or_stale_row(source, table, says):
    got = problems({"m.py": source}, table)
    assert len(got) == len(says)
    assert all(g.startswith(s) for g, s in zip(got, says, strict=True)), got
