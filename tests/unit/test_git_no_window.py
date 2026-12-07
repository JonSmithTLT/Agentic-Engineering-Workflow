"""On Windows AEW never opens a console window: every git process `aew.workspace.git` starts passes its ``NO_WINDOW``
creation flag (``subprocess.CREATE_NO_WINDOW`` there, 0 elsewhere)."""

from __future__ import annotations

import ast
from pathlib import Path

from aew.workspace import git

STARTS = {"run", "Popen", "call", "check_call", "check_output"}


def test_a_git_process_aew_starts_never_opens_a_console_window():
    tree = ast.parse(Path(git.__file__).read_text(encoding="utf-8"))
    starts = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
              and node.func.attr in STARTS and isinstance(node.func.value, ast.Name)
              and node.func.value.id == "subprocess"]
    assert starts  # the module starts git itself: an empty list would prove nothing
    missing = [node.lineno for node in starts
               if not any(k.arg == "creationflags" and isinstance(k.value, ast.Name) and k.value.id == "NO_WINDOW"
                          for k in node.keywords)]
    assert missing == [], f"git started without creationflags=NO_WINDOW at line(s) {missing}"
