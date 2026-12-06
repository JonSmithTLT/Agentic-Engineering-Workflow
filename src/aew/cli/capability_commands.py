"""`aew capability`: the capability register's commands.

* `list` reads every capability's status on this host. `check` checks each payload against its pin and runs the
  health checks, downloading a missing payload only for a provider it names; it changes no record or setting.
  `fetch` downloads the tools the operator chooses, at the one consent screen or by name through
  `aew.capability.consent`. None needs authorization; `check` and `fetch` are still never a Lead session's
  commands (:func:`refuse_lead_session`), and never an agent's own `aew`'s.
* `import`, `add`, `remove` and `host-copies` change what every contained context gets, so they are the operator's:
  each sends one request to the project's operator endpoint (`aew operator serve --dev`), whose console shows the
  exact change and a code the operator types here. The endpoint applies the change it showed. They are on no agent's
  surface: the Lead broker refuses them (``lead_broker.OPERATOR_REGISTER``), no typed tool runs them, and the worker
  bridge offers no such operation.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any

from aew.cli.commands import _add_json, _engine
from aew.errors import OperatorAuthorizationRequired, UsageError


def register(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser("capability", help="the capability register: the tools AEW brings to every contained run, "
                                          "their status on this host, and the operator's changes to them")
    csub = p.add_subparsers(dest="capability_cmd", required=True)
    q = csub.add_parser("list", help="every capability's status on this host, its provider, its cause and its fix")
    _add_json(q)
    q.set_defaults(handler=_list)
    q = csub.add_parser("check", help="check every payload against its pin and run the health checks; a payload this "
                                      "host lacks is downloaded only for a provider named here")
    q.add_argument("selector", nargs="?", help="one provider (ripgrep) or capability (EXACT_CODE_SEARCH); default: "
                                               "all, downloading nothing")
    q.add_argument("--offline", action="store_true", help="download nothing, even for the provider named")
    _add_json(q)
    q.set_defaults(handler=_check)
    q = csub.add_parser("fetch", help="download the tools you choose: with none named, a screen lists what this host "
                                      "is missing and asks (at a terminal); each is checked against its pin")
    q.add_argument("tools", nargs="*", help="the tools to download (ripgrep); naming them is your choice, so no "
                                            "screen asks")
    _add_json(q)
    q.set_defaults(handler=_fetch)
    q = csub.add_parser("import", help="import pinned payloads from the operator's offline bundle (approved at the "
                                       "operator endpoint)")
    q.add_argument("bundle", help="a release archive, or a directory of them")
    _add_json(q)
    q.set_defaults(handler=lambda a: _change(a, "import", {"path": os.path.abspath(a.bundle)}))
    q = csub.add_parser("add", help="add an operator record, or override AEW's shipped record of the same name "
                                    "(validated, then approved at the operator endpoint)")
    q.add_argument("record_file", help="a YAML file of records (schema aew/capability-records/v1)")
    q.add_argument("--bundle", help="take the payload from this offline bundle instead of fetching it")
    _add_json(q)
    q.set_defaults(handler=_add)
    q = csub.add_parser("remove", help="remove an operator record; a shipped record it overrode serves again "
                                       "(approved at the operator endpoint)")
    q.add_argument("name", help="the provider's name")
    _add_json(q)
    q.set_defaults(handler=lambda a: _change(a, "remove", {"name": a.name}))
    q = csub.add_parser("host-copies", help="whether a copy the host has may serve where AEW's copy is absent or "
                                            "refused, named as unpinned (approved at the operator endpoint)")
    q.add_argument("setting", choices=["on", "off"])
    _add_json(q)
    q.set_defaults(handler=lambda a: _change(a, "host_copies", {"on": a.setting == "on"}))


def lead_session_refusal(command: str) -> str:
    """Why `aew capability <command>` never runs in a Lead session, and what to do instead: one text, for the
    command's own check and for the Lead broker's (``custody_ops.LEAD_KEPT_OUT`` holds the ones it keeps out)."""
    from aew.engine.custody_ops import REGISTER_READ, operator_terminal_refusal

    return operator_terminal_refusal(f"capability {command}", REGISTER_READ)


def refuse_lead_session(command: str, environ: dict[str, str] | None = None) -> None:
    """A register command is never a Lead session's. Keyed on the session's environment, so it is a
    keep-out, not authorization: the four changes take the operator endpoint's code besides."""
    from aew.engine.custody_ops import refuse_in_lead_session

    refuse_in_lead_session(lead_session_refusal(command), environ)


def _list(a: argparse.Namespace) -> Any:
    from aew.capability import ops

    view = ops.listing()
    return ops.public(view) if a.json else ops.render(view)


def _check(a: argparse.Namespace) -> Any:
    from aew.capability import consent, ops

    refuse_lead_session("check")
    out = ops.check(a.selector, offline=a.offline)
    a.exit_status = lambda _result: ops.exit_status(out["failed"])
    if a.json:
        return out
    said = [f"{name}: {line}" for name, lines in out["checked"].items() for line in lines]
    return "\n".join([*said, *consent.failed_lines(out["failed"]), ops.render(out)])


def _fetch(a: argparse.Namespace) -> Any:
    from aew.capability import consent, ops

    refuse_lead_session("fetch")
    ops.refuse_an_agents_own("fetch")
    out = consent.at_fetch(list(a.tools))
    a.exit_status = lambda _result: ops.exit_status(out["failed"])
    if a.json:
        return {**out, **ops.public(ops.listing())}
    return "\n".join([consent.render(out), ops.render(ops.listing())])


def _add(a: argparse.Namespace) -> Any:
    from aew.capability import ops

    path = Path(a.record_file)
    try:
        with open(path, "rb") as fh:
            raw = fh.read(ops.MAX_RECORD_TEXT + 1)  # one past the limit is enough to refuse it
    except OSError as exc:
        raise UsageError(f"cannot read the record file {a.record_file}: {exc}", path=a.record_file) from None
    ops.check_record_size(raw, str(path))  # before anything is sent: the endpoint's request is bounded
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise UsageError(f"cannot read the record file {a.record_file}: {exc}", path=a.record_file) from None
    return _change(a, "add", {"text": text, "source": str(path),
                              "bundle": os.path.abspath(a.bundle) if a.bundle else None})


def _change(a: argparse.Namespace, kind: str, args: dict[str, Any]) -> Any:
    """Send one register change to the project's operator endpoint, and read the code the operator types here."""
    from aew import operator
    from aew.capability import ops
    from aew.harness import operator_client

    command = kind.replace("_", "-")
    refuse_lead_session(command)
    engine = _engine(a)  # the endpoint is the project's (`aew operator serve --dev`); the register is the host's
    if not operator.has_terminal():
        # Refused before the endpoint is contacted, as `aew lead mode raise`: a requester that cannot type the code
        # back never puts a challenge on the operator's console.
        raise OperatorAuthorizationRequired(
            f"`aew capability {command}` reads the confirmation code from your terminal, and this process has none (a "
            "harness tool call, a pipe or a scheduled job); run it yourself in a terminal, with the project's operator "
            "endpoint running in another (`aew operator serve --dev`)", detail="no terminal")
    out = operator_client.request_capability_change(engine.aew_root, kind, args)
    if a.json:
        return {**out, **ops.public(ops.listing())}
    return "\n".join([*out.get("change", []), f"applied; recorded at {out.get('recorded')}",
                      ops.render(ops.listing())])
