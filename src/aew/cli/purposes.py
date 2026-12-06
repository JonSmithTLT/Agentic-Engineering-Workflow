"""What each ``aew`` command does, in one line: the ``help=`` its parser registers it with, and nothing else.

A payload that hands a reader an argv to run (the action projection's ``cli_fallback``, ``harness_status``'s
``launch_argv``, and the reads' ``plan_accept_argv``, ``hierarchy_argv``, ``staff_argv``, an approval subject's and an
input's argv: ``beside``) carries this line beside it, so the reader knows what the command does without a ``--help``
lookup.
The parser is the one owner of the line: a command's purpose is never written a second time.
"""

from __future__ import annotations

import argparse
import functools
from collections.abc import Mapping, Sequence
from typing import Any


@functools.cache
def table() -> dict[tuple[str, ...], str]:
    """Every command path the parser has, with its ``help=`` ("" where it registers none). Built with every switch on,
    so a command present only in some projects (`history search`, `aew message`) is named too."""
    from aew.cli.main import build_parser

    out: dict[tuple[str, ...], str] = {}
    todo: list[tuple[tuple[str, ...], argparse.ArgumentParser]] = [
        ((), build_parser(recall_search=True, coordination_reads=True, worker_messaging=True))]
    while todo:
        path, parser = todo.pop()
        for action in parser._actions:
            if isinstance(action, argparse._SubParsersAction):
                helps = {choice.dest: choice.help or "" for choice in action._choices_actions}
                for name, sub in action.choices.items():
                    out[(*path, name)] = str(helps.get(name) or "")
                    todo.append(((*path, name), sub))
    return out


def path(argv: Sequence[str]) -> tuple[str, ...]:
    """The command path ``argv`` runs (``aew`` first or not): its longest leading words that name a command; ``()``
    when its first word names none."""
    words = list(argv[1:] if argv and argv[0] == "aew" else argv)
    known = table()
    found: tuple[str, ...] = ()
    for n in range(1, len(words) + 1):
        if tuple(words[:n]) not in known:
            break
        found = tuple(words[:n])
    return found


def purpose(argv: Sequence[str]) -> str | None:
    """The one-line purpose of the command ``argv`` runs, or None where it names no command or its command has none."""
    found = path(argv)
    return table().get(found) or None if found else None


def beside(key: str, offered: Sequence[str] | Mapping[Any, Sequence[str]]) -> dict[str, Any]:
    """An offered argv under ``key`` (one argv, or argvs by key), with its purpose beside it under the key's
    ``argv`` read as ``purpose`` (``staff_argv`` -> ``staff_purpose``; ``argv`` -> ``purpose``): one line, or lines by
    the same keys. A command with no line has no entry."""
    said: Any
    if isinstance(offered, Mapping):
        said = {name: line for name, argv in offered.items() if (line := purpose(argv))}
    else:
        said = purpose(offered)
    return {key: offered, **({key.replace("argv", "purpose"): said} if said else {})}
