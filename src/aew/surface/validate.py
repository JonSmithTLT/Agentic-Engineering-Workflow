"""Adapter input validation (typed-lead-surface-design-v0.2 §3.3, §12.8).

A call whose tool is unknown, designed, not offered on the caller's profile, or whose arguments do not match the
tool's schema never reaches the runner: it commits nothing and is reported as an ``AdapterInputError``, never as a
``StageResult`` and never as an engine refusal. Both transports report it the same way.
"""

from __future__ import annotations

from functools import cache
from typing import Any

from jsonschema import Draft202012Validator

from aew.surface import contract
from aew.surface.contract import Tool
from aew.surface.errors import CODES, AdapterInputError

__all__ = ["CODES", "AdapterInputError", "check_call"]


@cache
def _validator(name: str, switches: frozenset[str] = frozenset()) -> Draft202012Validator:
    # The argument schemas are AEW's own: test_surface_contract checks them against the metaschema once.
    return Draft202012Validator(contract.catalog(switches)[name].input_schema)


def check_call(name: Any, arguments: Any, profile: str, switches: frozenset[str] = frozenset()) -> Tool:
    """The tool a well-formed call names, or ``AdapterInputError``."""
    t = contract.tool(name, switches) if isinstance(name, str) else None
    if t is None:
        raise AdapterInputError("UNKNOWN_TOOL", f"no tool {name!r}",
                                offered=[x.name for x in contract.exposed(profile, switches)])
    if not t.built:
        raise AdapterInputError("TOOL_NOT_BUILT", f"{t.name} is designed but not built yet",
                                offered=[x.name for x in contract.exposed(profile, switches)])
    if profile not in t.profiles:
        raise AdapterInputError("TOOL_NOT_EXPOSED", f"{t.name} is not offered on the {profile} surface profile",
                                offered=[x.name for x in contract.exposed(profile, switches)])
    if not isinstance(arguments, dict):
        raise AdapterInputError("INVALID_ARGUMENTS", f"{t.name}: the arguments must be a JSON object")
    errors = sorted(_validator(t.name, switches).iter_errors(arguments), key=lambda e: list(e.absolute_path))
    if errors:
        raise AdapterInputError(
            "INVALID_ARGUMENTS", f"{t.name}: the arguments do not match the tool's schema",
            violations=[f"{'/'.join(map(str, e.absolute_path)) or '<arguments>'}: {e.message}" for e in errors[:20]])
    if t.name == "steering":
        _check_steering(arguments)
    if t.name == "work_show":
        _check_work_show(arguments)
    if t.name == "resolve":
        _check_resolve(arguments)
    if t.name == "map":
        _check_map(arguments)
    return t


def map_arguments(read: str) -> tuple[str, ...]:
    """The arguments the `map` tool's ``read`` takes: its bridge row's, and for `show` the Ticket whose scope it reads
    (register F15.8, PR A2; ``contract.MAP_OPERATIONS`` owns the rows)."""
    row = tuple(contract.MAP_OPERATIONS[contract.MAP_PREFIX + read])
    return (*row, *contract.MAP_SHOW_EXTRA) if read == "show" else row


def _check_map(arguments: dict[str, Any]) -> None:
    """Each read takes only its own arguments, `search` needs its text, and `work_id` goes with `scope: ticket`, as
    the CLI's `--work` goes with `--scope ticket` (kept out of the advertised schema, as the other tools' are)."""
    read = arguments["read"]
    stray = sorted(arguments.keys() - {"read", *map_arguments(read)})
    violations = [f"{key}: not taken by read {read}" for key in stray]
    if read == "search" and "text" not in arguments:
        violations.append("text: required for read search")
    if read == "show" and ("work_id" in arguments) != (arguments.get("scope") == "ticket"):
        violations.append("work_id: required with scope ticket, and taken only with it")
    if violations:
        raise AdapterInputError("INVALID_ARGUMENTS", "map: show takes section, or scope ticket with work_id; search "
                                                     "takes text, with kind and limit", violations=violations)


def _check_resolve(arguments: dict[str, Any]) -> None:
    """Kept out of the schema to keep the advertised bytes (plan v3 §2.6), input errors all the same: the rationale is
    never blank, only the `follow_up` choice takes, and needs, the `follow_up` Ticket (M4-E E5b), and only the
    `replace_gate` choice takes, and needs, a `replacement` that is not blank (ITEMS 55, addendum 4)."""
    if not arguments["rationale"].strip():
        raise AdapterInputError("INVALID_ARGUMENTS", "resolve: the rationale says why, and is never blank",
                                violations=["rationale: blank"])
    if (arguments["choice"] == "follow_up") != ("follow_up" in arguments):
        raise AdapterInputError(
            "INVALID_ARGUMENTS", "resolve: the follow_up choice names the Ticket that follows it up, and only it",
            violations=["follow_up: required for choice follow_up" if arguments["choice"] == "follow_up"
                        else f"follow_up: not taken by choice {arguments['choice']}"])
    gate, given = arguments["choice"] in contract.GATE_CHOICES, "replacement" in arguments  # addendum 4 (ITEMS 55)
    if gate != given or (gate and not arguments["replacement"].strip()):
        why = (f"replacement: not taken by choice {arguments['choice']}" if given and not gate else
               "replacement: blank" if given else "replacement: required for choice replace_gate")
        raise AdapterInputError("INVALID_ARGUMENTS", "resolve: the replace_gate choice names the gate that replaces "
                                                     "the stuck one, and only it", violations=[why])
    choice = arguments["choice"]
    if choice in contract.REQUIREMENTS_CHOICES:
        _, fields = contract.REQUIREMENTS_CHOICES[choice]
        if set(arguments.get("intake") or {}) != fields:
            raise AdapterInputError("INVALID_ARGUMENTS",
                                    f"resolve: {choice} needs intake fields {', '.join(sorted(fields))}")
        if choice != "propose_requirements" and "approval_digest" not in arguments:
            raise AdapterInputError("INVALID_ARGUMENTS", f"resolve: {choice} needs the current requirements digest",
                                    violations=["approval_digest: required for this intake choice"])
    elif "intake" in arguments:
        raise AdapterInputError("INVALID_ARGUMENTS", "resolve: intake is only accepted for requirements choices")
    if (choice == "continue" or choice in contract.DISPOSITION_CHOICES + contract.GATE_CHOICES) and (
            "approval_digest" not in arguments):
        raise AdapterInputError("INVALID_ARGUMENTS", "resolve: bind the subject shown before deciding",
                                violations=[f"approval_digest: required for choice {choice}"])


def _check_steering(arguments: dict[str, Any]) -> None:
    """The arguments each `steering` action needs and allows (plan v3 §2.6; frozen decision 8): a mismatch is an input
    error, never a partial request."""
    required, allowed = contract.STEERING_ARGUMENTS[arguments["action"]]
    given = set(arguments) - {"action"}
    missing = [a for a in required if a not in arguments]
    extra = sorted(given - set(allowed))
    if missing or extra:
        raise AdapterInputError(
            "INVALID_ARGUMENTS", f"steering: action {arguments['action']} takes {', '.join(allowed)}",
            violations=[*(f"{a}: required for {arguments['action']}" for a in missing),
                        *(f"{a}: not taken by {arguments['action']}" for a in extra)])


def _check_work_show(arguments: dict[str, Any]) -> None:
    if arguments.get("explain"):
        _check_explain(arguments)
        return
    extra = sorted(arguments.keys() - {"work_id", "explain"})
    if "work_id" not in arguments or extra:
        raise AdapterInputError("INVALID_ARGUMENTS", "work_show: inspect a work_id, or set explain to true",
                                violations=[*([] if "work_id" in arguments else ["work_id: required"]),
                                            *(f"{key}: requires explain" for key in extra)])


def _check_explain(arguments: dict[str, Any]) -> None:
    """`work_show` with `explain` names a unit, invocation or stage; `arguments` match the stage's schema, and a
    stage takes none of the dispatch's arguments nor a second, different unit (M4-E E4; kept
    out of the advertised schema, plan v3 §2.6). A mismatch is an input error."""
    if not {"work_id", "invocation", "stage"} & set(arguments):
        raise AdapterInputError("INVALID_ARGUMENTS", "work_show: name a work_id, an invocation or a stage",
                                violations=["<arguments>: one of work_id, invocation or stage is required"])
    if "stage" not in arguments:
        if "arguments" in arguments:
            raise AdapterInputError("INVALID_ARGUMENTS", "work_show: arguments are a stage's, and need its stage",
                                    violations=["arguments: given without stage"])
        return
    dispatch_only = sorted(set(arguments) & {"entrypoint", "role", "card", "scope", "invocation"})
    if dispatch_only:  # they ask about a dispatch; a stage's steps ask nothing of them (PR #170 review, finding 5)
        raise AdapterInputError("INVALID_ARGUMENTS", f"work_show: a stage takes no {', '.join(dispatch_only)}",
                                violations=[f"{a}: not taken with stage" for a in dispatch_only])
    inner = (arguments.get("arguments") or {}).get("work_id")
    if "work_id" in arguments and inner is not None and inner != arguments["work_id"]:
        raise AdapterInputError("INVALID_ARGUMENTS", "work_show: work_id and arguments.work_id name different units",
                                violations=["arguments/work_id: differs from work_id"])
    t = contract.tool(arguments["stage"])
    if t is None or t.kind not in (contract.STAGE, contract.DECISION) or not t.progression:
        raise AdapterInputError("INVALID_ARGUMENTS", f"work_show: {arguments['stage']!r} is not a stage",
                                violations=["stage: not a stage of the catalog"],
                                stages=[x.name for x in contract.TOOLS.values() if x.progression])
    given = dict(arguments.get("arguments") or {})
    if "work_id" in arguments:
        given.setdefault("work_id", arguments["work_id"])
    errors = sorted(_validator(t.name).iter_errors(given), key=lambda e: list(e.absolute_path))
    if errors:
        raise AdapterInputError(
            "INVALID_ARGUMENTS", f"work_show: the arguments do not match {t.name}'s schema",
            violations=[f"arguments/{'/'.join(map(str, e.absolute_path)) or '<arguments>'}: {e.message}"
                        for e in errors[:20]])
