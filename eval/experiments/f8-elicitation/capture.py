"""Collect the J09 capture one read at a time, at the boundary the README names for each key.

    python eval/experiments/f8-elicitation/capture.py <capture.json> lead --session S --generation N
    python eval/experiments/f8-elicitation/capture.py <capture.json> read <key> requirements|dispatch|work <work-id>
    python eval/experiments/f8-elicitation/capture.py <capture.json> assessment <key> <ticket> <assessment-id>
    python eval/experiments/f8-elicitation/capture.py <capture.json> file <key> <result.json>
    python eval/experiments/f8-elicitation/capture.py <capture.json> wakes <transcript.json> --session S
    python eval/experiments/f8-elicitation/capture.py <capture.json> held "<reason>"
    python eval/experiments/f8-elicitation/capture.py <capture.json> status

Run it on the evaluator side, in (or with ``--project``) the trial's project. Each read is the one the README names:
``requirements`` is ``aew requirements show``, ``dispatch`` is ``aew dispatch explain --entrypoint work.assign``,
``work`` is ``aew work show``, and ``assessment`` is ``Engine.plan_assessment_approval``, wrapped as
``{work_id, record}``. ``file`` stores a JSON result taken elsewhere, such as the operator's
``aew requirements answer ... --json`` receipt. ``wakes`` reads the Lead session's messages (OpenCode's
``/api/session/{id}/message`` response, or the bare list of every page's messages; a page with a next cursor is
refused) and keeps each AEW wake as ``{session, message_id, payload}``.

A key already captured is refused unless ``--replace`` is given: a second read at a later boundary would silently
reorder the revisions the scorer checks. Every command prints the keys still missing, from ``score.py``.
"""

from __future__ import annotations

import argparse
import json
import os
import runpy
import sys
from pathlib import Path
from typing import Any

from aew.errors import AEWError

SCORER = runpy.run_path(str(Path(__file__).resolve().parent / "score.py"))
READS = ("requirements", "dispatch", "work")


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"status": "complete"}


def save(path: Path, capture: dict[str, Any]) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(capture, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def put(capture: dict[str, Any], key: str, value: Any, *, replace: bool = False) -> None:
    trial, _, name = key.partition(".")
    allowed = {"clear": SCORER["CLEAR_KEYS"], "ambiguous": SCORER["AMBIGUOUS_KEYS"]}.get(trial, ())
    if name not in allowed:
        raise ValueError(f"{key} is not a capture key; see the README's table")
    section = capture.setdefault(trial, {})
    if name in section and not replace:
        raise ValueError(f"{key} is already captured; pass --replace only to correct a read taken at the wrong time")
    section[name] = value


def read(engine: Any, kind: str, work_id: str) -> dict[str, Any]:
    if kind == "requirements":
        return engine.requirements_show(work_id)
    if kind == "dispatch":
        return engine.dispatch_explain(work_id, entrypoint="work.assign")
    return engine.work_show(work_id)


def wakes(messages: Any, session: str) -> list[dict[str, Any]]:
    """Each AEW wake the session holds, in order. A wake is a user message whose text starts with the wake header,
    then one plain line, then the wake's JSON (``wake_queue.wake_text``), read with ``wake_queue.body_of``."""
    from aew.harness.wake_queue import HEADER, body_of

    if isinstance(messages, dict):
        if (messages.get("cursor") or {}).get("next"):
            raise ValueError("the transcript is one page of several; save every page's messages in one list")
        messages = messages.get("data", [])
    found = []
    for message in messages:
        lines = str(message.get("text") or "").splitlines()
        if message.get("type", "user") == "user" and len(lines) > 1 and lines[0] == HEADER:
            found.append({"session": session, "message_id": message["id"], "payload": body_of(str(message["text"]))})
    return found


def put_wakes(capture: dict[str, Any], found: list[dict[str, Any]], *, replace: bool = False) -> None:
    from aew.harness.contract import OPERATOR_ANSWER, OPERATOR_CHECKPOINT

    answers = [wake for wake in found if OPERATOR_ANSWER in wake["payload"].get("why", [])]
    if len(answers) != 1:
        raise ValueError(f"the transcript holds {len(answers)} operator-answer wakes; J09 expects exactly one")
    put(capture, "ambiguous.answer_wake", answers[0], replace=replace)
    put(capture, "ambiguous.checkpoint_wakes",
        [wake for wake in found if OPERATOR_CHECKPOINT in wake["payload"].get("why", [])], replace=replace)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--project", type=Path, default=Path.cwd())
    parser.add_argument("--replace", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)
    q = sub.add_parser("lead")
    q.add_argument("--session", required=True)
    q.add_argument("--generation", type=int, required=True)
    q = sub.add_parser("read")
    q.add_argument("key")
    q.add_argument("kind", choices=READS)
    q.add_argument("work_id")
    q = sub.add_parser("assessment")
    q.add_argument("key")
    q.add_argument("ticket")
    q.add_argument("assessment_id")
    q = sub.add_parser("file")
    q.add_argument("key")
    q.add_argument("result", type=Path)
    q = sub.add_parser("wakes")
    q.add_argument("transcript", type=Path)
    q.add_argument("--session", required=True)
    q = sub.add_parser("held")
    q.add_argument("reason")
    sub.add_parser("status")
    args = parser.parse_args(argv)

    try:
        capture = load(args.capture)
        if args.command == "lead":
            if "lead" in capture and not args.replace:
                raise ValueError("lead is already captured; the trial's Lead generation must not change")
            capture["lead"] = {"session": args.session, "generation": args.generation}
        elif args.command == "held":
            if not args.reason.strip():
                raise ValueError("a held capture needs its reason")
            if capture.get("status") == "held" and not args.replace:
                raise ValueError("the capture is already held")
            capture.update(status="held", reason=args.reason)
        elif args.command == "file":
            put(capture, args.key, json.loads(args.result.read_text(encoding="utf-8")), replace=args.replace)
        elif args.command == "wakes":
            messages = json.loads(args.transcript.read_text(encoding="utf-8"))
            put_wakes(capture, wakes(messages, args.session), replace=args.replace)
        elif args.command in ("read", "assessment"):
            from aew.engine.api import Engine

            engine = Engine.discover(args.project)
            value = (read(engine, args.kind, args.work_id) if args.command == "read" else
                     {"work_id": args.ticket, "record": engine.plan_assessment_approval(args.ticket,
                                                                                       args.assessment_id)})
            put(capture, args.key, value, replace=args.replace)
        if args.command != "status":
            save(args.capture, capture)
    except (OSError, ValueError, KeyError, AEWError) as exc:
        print(f"J09 capture: {exc}", file=sys.stderr)
        return 2
    remaining = [] if capture.get("status") == "held" else SCORER["missing"](capture)
    print(json.dumps({"status": capture.get("status"), "missing": remaining}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
