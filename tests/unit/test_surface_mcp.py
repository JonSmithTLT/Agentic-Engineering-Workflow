"""The `aew-lead` MCP transport without a harness (F15.1 slice C; typed-lead-surface-design-v0.2 §4): the framing,
profile filtering and the context budget, adapter errors that never reach the broker, the fail-closed start, the
custody properties a static reading can prove, and the Lead projection against the pinned OpenCode schema."""

from __future__ import annotations

import ast
import copy
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml
from jsonschema import Draft202012Validator
from lead_text import lead_json

from aew.harness import contract as K
from aew.harness.opencode import capabilities, projection
from aew.surface import contract, mcp
from aew.surface.errors import AdapterInputError

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures" / "opencode"
SPEC = json.loads((FIXTURES / f"openapi-{capabilities.TESTED_VERSIONS[0]}.min.json").read_text(encoding="utf-8"))


def _result(ok: bool = True) -> dict[str, Any]:
    return {"ok": ok, "revision": 7, "tool": "status"}


class Spy:
    def __init__(self, reply: Any = None, raises: Exception | None = None) -> None:
        self.calls: list[tuple[str, Any, str]] = []
        self.reply, self.raises = reply or _result(), raises

    def __call__(self, name, arguments, profile):
        self.calls.append((name, arguments, profile))
        if self.raises:
            raise self.raises
        return self.reply


RESOLVE_BYTES_PIN = 896  # E126: add_scope and add_scope_signed; E160: assess_plan; and the description naming them


def rpc(server, method, params=None, rid=1):
    return server.handle({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})


# ---------------------------------------------------------------------------------------------- the protocol


def test_the_handshake_echoes_a_known_revision_or_answers_with_the_newest():
    server = mcp.Server(Spy())
    for asked in mcp.PROTOCOL_VERSIONS:
        assert rpc(server, "initialize", {"protocolVersion": asked})["result"]["protocolVersion"] == asked
    out = rpc(server, "initialize", {"protocolVersion": "1999-01-01"})["result"]
    assert out["protocolVersion"] == mcp.PROTOCOL_VERSIONS[0]
    assert out["serverInfo"]["name"] == "aew-lead" and out["capabilities"] == {"tools": {"listChanged": False}}
    assert server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None and server.initialized
    assert rpc(server, "ping")["result"] == {}
    assert rpc(server, "resources/list")["result"] == {"resources": []}
    assert rpc(server, "prompts/list")["result"] == {"prompts": []}
    assert rpc(server, "nope")["error"]["code"] == mcp.METHOD_NOT_FOUND


def test_the_normal_list_omits_the_cli_escape_and_designed_tools():
    normal = mcp.tools_list("normal")
    names = [t["name"] for t in normal["tools"]]
    # The exact list per slice (M4-E plan v3 §2.6): E2 adds `steering`, E3c `resolve`, E5a `ticket_draft` and
    # `ticket_start`, E5b the two request stages (and `resolve`'s dispositions), E6a `ticket_prepare` and
    # `integration_publish` (with its `verification_evidence`); the consult (A-58 CL-R03) adds `consult` and
    # `consult_show`.
    assert names == ["status", "resume", "work_show", "harness_status", "harness_wait", "checkpoint", "report_write",
                     "consult", "consult_show", "steering", "resolve", "ticket_draft", "ticket_start",
                     "ticket_request_review", "ticket_request_verification", "ticket_prepare", "integration_publish"]
    recovery = [t["name"] for t in mcp.tools_list("recovery")["tools"]]
    assert recovery == [*names[:11], "cli", *names[11:]]  # catalog order: the escape before the stages
    by_name = {t["name"]: t for t in normal["tools"]}
    assert by_name["status"]["annotations"]["readOnlyHint"] and by_name["harness_wait"]["annotations"]["idempotentHint"]
    assert not by_name["checkpoint"]["annotations"]["readOnlyHint"]
    assert not by_name["report_write"]["annotations"]["readOnlyHint"]
    assert not by_name["consult"]["annotations"]["readOnlyHint"]
    assert not by_name["consult_show"]["annotations"]["readOnlyHint"]  # the read takes the record in
    assert not by_name["steering"]["annotations"]["readOnlyHint"]
    assert not by_name["resolve"]["annotations"]["readOnlyHint"]
    assert mcp.advertised_bytes(by_name["resolve"]) <= RESOLVE_BYTES_PIN
    assert all("title" not in t["annotations"] for t in normal["tools"])  # trimmed (plan v3 §2.6)
    assert all("outputSchema" not in t for t in normal["tools"])  # the result is structured content, not advertised


def test_a_call_returns_the_stage_result_as_structured_content_with_is_error_from_ok():
    spy = Spy()
    out = rpc(mcp.Server(spy), "tools/call", {"name": "status", "arguments": {}})["result"]
    assert out["structuredContent"] == _result() and out["isError"] is False
    # The text stops being JSON, on purpose (E121): it opens with lines for a person, and the Lead's JSON is the line
    # after its marker (tests/unit/test_surface_readable.py).
    text = out["content"][0]["text"]
    assert text.startswith("status: done") and lead_json(text) == _result()
    assert spy.calls == [("status", {}, "normal")]
    refused = rpc(mcp.Server(Spy(_result(ok=False))), "tools/call", {"name": "status"})["result"]
    assert refused["isError"] is True and refused["structuredContent"]["ok"] is False  # not discarded


@pytest.mark.parametrize(("profile", "params", "code"), [
    ("normal", {"name": "nope", "arguments": {}}, "UNKNOWN_TOOL"),
    # Every catalog row is built since E6a: a designed row's refusal is tested in test_surface_contract.
    ("normal", {"name": "ticket_prepare", "arguments": {}}, "INVALID_ARGUMENTS"),
    ("normal", {"name": "cli", "arguments": {"argv": ["status"]}}, "TOOL_NOT_EXPOSED"),
    ("normal", {"name": "checkpoint", "arguments": {"expect_rev": 1}}, "INVALID_ARGUMENTS"),
    ("recovery", {"name": "status", "arguments": "not an object"}, "INVALID_ARGUMENTS"),
])
def test_ill_formed_calls_are_input_errors_that_never_reach_the_broker(profile, params, code):
    spy = Spy()
    out = rpc(mcp.Server(spy, profile=profile), "tools/call", params)
    assert out["error"]["code"] == mcp.INVALID_PARAMS
    assert out["error"]["data"]["adapter_input_error"]["code"] == code
    assert spy.calls == []


def test_an_unreachable_broker_is_a_transport_error_and_nothing_is_claimed_about_aew():
    spy = Spy(raises=AdapterInputError("BROKER_UNREACHABLE", "the Lead broker could not be reached: closed"))
    out = rpc(mcp.Server(spy), "tools/call", {"name": "status", "arguments": {}})
    assert out["error"]["code"] == mcp.BROKER_UNREACHABLE and "result" not in out
    assert out["error"]["data"]["adapter_input_error"]["code"] == "BROKER_UNREACHABLE"


def test_malformed_input_is_a_protocol_error_and_the_session_survives(capsys):
    server = mcp.Server(Spy(raises=RuntimeError("defect")))
    assert server.handle_line("{not json")[0]["error"]["code"] == mcp.PARSE_ERROR
    assert server.handle_line("[]")[0]["error"]["code"] == mcp.INVALID_REQUEST
    assert server.handle({"id": 1, "method": "ping"})["error"]["code"] == mcp.INVALID_REQUEST
    assert server.handle({"jsonrpc": "2.0", "id": 3, "result": {}}) is None  # a response: ignored
    batch = server.handle_line(json.dumps([{"jsonrpc": "2.0", "id": 1, "method": "ping"},
                                           {"jsonrpc": "2.0", "method": "notifications/initialized"},
                                           {"jsonrpc": "2.0", "id": 2, "method": "ping"}]))
    assert len(batch) == 1 and [r["id"] for r in batch[0]] == [1, 2]  # one array per batch (PR #95 re-review)
    assert server.handle_line(json.dumps([{"jsonrpc": "2.0", "method": "notifications/initialized"}])) == []
    defect = rpc(server, "tools/call", {"name": "status", "arguments": {}})
    assert defect["error"]["code"] == mcp.INTERNAL_ERROR and rpc(server, "ping")["result"] == {}


def test_stdout_carries_the_protocol_only():
    import io

    stdin = io.BytesIO(b'{"jsonrpc":"2.0","id":1,"method":"ping"}\n\n{"jsonrpc":"2.0","method":"notifications/x"}\n')
    stdout = io.BytesIO()
    assert mcp.Server(Spy()).serve(stdin, stdout) == 0
    lines = stdout.getvalue().decode("utf-8").splitlines()
    assert [json.loads(line) for line in lines] == [{"jsonrpc": "2.0", "id": 1, "result": {}}]


def test_ingress_is_read_while_a_tool_waits_and_every_call_is_answered():
    """A `harness_wait` in flight never queues the next request on the same connection (PR #95 review): a status
    and a ping sent after it are answered while it still blocks, and at end of input it is still answered."""
    import os
    import threading

    release = threading.Event()

    def forward(name, arguments, profile):
        if name == "harness_wait":
            release.wait(30)
        return {"ok": True, "revision": 7, "tool": name}

    read_end, write_end = os.pipe()
    out_read, out_write = os.pipe()
    stdin, stdout, replies = os.fdopen(read_end, "rb"), os.fdopen(out_write, "wb"), os.fdopen(out_read, "rb")
    feed = os.fdopen(write_end, "wb")
    server = threading.Thread(target=lambda: (mcp.Server(forward).serve(stdin, stdout), stdout.close()))
    server.start()
    for rid, method, params in [(1, "tools/call", {"name": "harness_wait", "arguments": {"runs": ["R-1"]}}),
                                (2, "tools/call", {"name": "status", "arguments": {}}), (3, "ping", {})]:
        feed.write((json.dumps({"jsonrpc": "2.0", "id": rid, "method": method, "params": params}) + "\n").encode())
        feed.flush()
    early = {json.loads(replies.readline())["id"] for _ in range(2)}
    assert early == {2, 3} and not release.is_set()  # answered while the wait still blocks
    feed.close()  # end of input with the wait in flight
    release.set()
    last = json.loads(replies.readline())
    assert last["id"] == 1 and last["result"]["structuredContent"]["tool"] == "harness_wait"
    server.join(10)
    assert not server.is_alive() and replies.read() == b""


# ---------------------------------------------------------------------------------------------- custody


def test_it_serves_only_inside_a_live_lead_session():
    base = {"PATH": "/usr/bin"}
    assert "live Lead session" in mcp.environment_problem(base)
    session = {**base, "AEW_LEAD_BROKER": "pipe", "AEW_LEAD_BROKER_KEY": "00" * 32}
    assert mcp.environment_problem(session) is None
    for name in ("AEW_LEAD_TOKEN", "AEW_INVOCATION_TOKEN", "AEW_AGENT_KEY"):
        assert name in mcp.environment_problem({**session, name: "x"})
    assert "credential-shaped" in mcp.environment_problem({**session, "OTHER": "aew1.tk_" + "a" * 16 + "." + "b" * 24})


def test_its_refusal_list_covers_every_credential_variable_but_the_brokers_own_coordinates():
    assert set(K.CREDENTIAL_ENV) - {"AEW_LEAD_BROKER", "AEW_LEAD_BROKER_KEY"} <= set(mcp.FORBIDDEN_ENV)
    assert set(mcp.FORBIDDEN_ENV) <= set(K.CREDENTIAL_ENV)


def _imports(path: Path) -> set[str]:
    out: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module:
            out.add(node.module)
        elif isinstance(node, ast.Import):
            out.update(a.name for a in node.names)
    return out


def test_the_mcp_process_has_no_path_to_authority():
    """No engine, no runner, no token: statically, and in a fresh interpreter that builds the CLI's parser and then
    imports the transport, as the `aew lead mcp` process does."""
    source = ROOT / "src" / "aew" / "surface" / "mcp.py"
    imported = _imports(source)
    assert not any(m.startswith("aew.engine") or m in ("aew.surface.run", "aew.surface.projection",
                                                       "aew.surface.classify", "subprocess") for m in imported)
    text = source.read_text(encoding="utf-8")
    assert "Engine" not in text.replace("Engine remains", "") and "_lead_token" not in text
    tree = ast.parse(text)
    forbidden = next(n for n in ast.walk(tree) if isinstance(n, ast.Assign)
                     and any(isinstance(t, ast.Name) and t.id == "FORBIDDEN_ENV" for t in n.targets))
    uses = [n for n in ast.walk(tree) if isinstance(n, ast.Constant) and n.value == "AEW_LEAD_TOKEN"]
    # the one use in code: the list of variables whose presence refuses the start
    assert len(uses) == 1 and uses[0] in list(ast.walk(forbidden))
    handler = ast.get_source_segment((ROOT / "src/aew/cli/commands.py").read_text(encoding="utf-8"), next(
        n for n in ast.walk(ast.parse((ROOT / "src/aew/cli/commands.py").read_text(encoding="utf-8")))
        if isinstance(n, ast.FunctionDef) and n.name == "_lead_mcp"))
    assert handler and "_engine" not in handler and "_lead_token" not in handler and "token" not in handler
    # The process's own path (review of the priority PR, m3): `aew lead mcp` runs through `aew.cli.main`, which builds
    # the whole parser before its handler imports the transport, so the probe does both, in that order.
    probe = subprocess.run([sys.executable, "-c", "import sys\nfrom aew.cli.main import build_parser\nbuild_parser()\n"
                            "import aew.surface.mcp\n"
                            "print(sorted(m for m in sys.modules if m.startswith('aew.engine')))"],
                           capture_output=True, text=True, timeout=60, check=True,
                           creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
    assert probe.stdout.strip() == "[]"


# ---------------------------------------------------------------------------------------------- the Lead projection


def _schema_validator(name: str) -> Draft202012Validator:
    return Draft202012Validator({"$ref": f"#/components/schemas/{name}", "components": SPEC["components"]})


def test_the_lead_projection_matches_the_pinned_opencode_configuration_schema():
    config = projection.lead_config("guide text")
    errors = sorted(_schema_validator("Config.InfoEncoded").iter_errors(config), key=lambda e: list(e.path))
    assert not errors, [f"{list(e.path)}: {e.message}" for e in errors[:5]]
    server = config["mcp"]["servers"]["aew-lead"]
    # E180: this interpreter and this process's `aew`, never whichever `aew` comes first on the session's PATH
    from aew import __file__ as aew_init
    from aew.harness import procs

    assert server == {"type": "local", "command": [sys.executable, *procs.ENGINE_PYTHON_FLAGS, "-m", "aew", "lead",
                                                   "mcp"], "environment": procs.engine_imports({}), "codemode": False,
                      "pool": False, "timeout": {"execution": projection.LEAD_MCP_EXECUTION_MS}}
    # Over the curated session environment, only the import path of this `aew`: no credential, nothing else
    assert server["environment"] == {"PYTHONPATH": str(Path(aew_init).resolve().parent.parent), "PYTHONSAFEPATH": "1"}
    rules = config["agents"]["aew-lead"]["permissions"]
    assert {"action": "aew-lead_*", "effect": "allow", "resource": "*"} in rules


def test_the_probe_fails_closed_on_a_release_that_respells_mcp_configuration():
    assert capabilities.problems(SPEC) == []
    for schema, field in (("Config.InfoEncoded", "mcp"), ("Mcp.LocalConfigEncoded", "codemode"),
                          ("Mcp.LocalConfigEncoded", "command"), ("Mcp.LocalConfigEncoded", "environment"),
                          ("Mcp.LocalConfigEncoded", "timeout")):
        doctored = copy.deepcopy(SPEC)
        del doctored["components"]["schemas"][schema]["properties"][field]
        assert capabilities.problems(doctored), (schema, field)
    doctored = copy.deepcopy(SPEC)
    doctored["components"]["schemas"]["Config.InfoEncoded"]["properties"]["mcp"]["properties"].pop("servers")
    assert capabilities.problems(doctored)


def test_the_catalogs_listed_tools_are_its_built_rows_only():
    assert {t.name for t in contract.exposed("recovery")} == {t.name for t in contract.TOOLS.values() if t.built}


def test_a_tool_call_without_an_id_is_dropped_unrun(capsys):
    """MCP requests carry an id: a `tools/call` without one would commit with no reply, so it never reaches the
    broker (PR #95 re-review)."""
    spy = Spy()
    server = mcp.Server(spy)
    assert server.handle({"jsonrpc": "2.0", "method": "tools/call",
                          "params": {"name": "checkpoint", "arguments": {}}}) is None
    assert server.handle({"jsonrpc": "2.0", "method": "ping"}) is None
    assert spy.calls == []
    assert "dropped tools/call sent without an id" in capsys.readouterr().err


def test_waits_never_hold_every_worker():
    """However many waits are in flight, a status is answered at once: waits have a lane of their own (PR #95
    re-review: eight waits held all eight workers, and a status queued behind them)."""
    import os
    import threading

    release = threading.Event()
    waiting = threading.Semaphore(0)

    def forward(name, arguments, profile):
        if name == "harness_wait":
            waiting.release()
            release.wait(30)
        return {"ok": True, "revision": 7, "tool": name}

    read_end, write_end = os.pipe()
    out_read, out_write = os.pipe()
    stdin, stdout, replies = os.fdopen(read_end, "rb"), os.fdopen(out_write, "wb"), os.fdopen(out_read, "rb")
    feed = os.fdopen(write_end, "wb")
    server = threading.Thread(target=lambda: (mcp.Server(forward).serve(stdin, stdout), stdout.close()))
    server.start()
    waits = mcp.MAX_WAITS + 2
    try:
        for rid in range(1, waits + 1):
            feed.write((json.dumps({"jsonrpc": "2.0", "id": rid, "method": "tools/call",
                                    "params": {"name": "harness_wait", "arguments": {"runs": ["R-1"]}}}) + "\n")
                       .encode())
        feed.flush()
        for _ in range(mcp.MAX_WAITS):
            assert waiting.acquire(timeout=10)  # every wait worker is blocked
        feed.write((json.dumps({"jsonrpc": "2.0", "id": 100, "method": "tools/call",
                                "params": {"name": "status", "arguments": {}}}) + "\n").encode())
        feed.flush()
        first = json.loads(replies.readline())
        assert first["id"] == 100 and not release.is_set()  # answered while all the waits still block
    finally:
        feed.close()
        release.set()
    rest = {json.loads(replies.readline())["id"] for _ in range(waits)}
    assert rest == set(range(1, waits + 1))
    server.join(10)
    assert not server.is_alive()


def test_a_call_with_malformed_params_is_answered_and_the_server_reads_on():
    """Routing a call to its lane reads its tool name on the reader thread: params that are not an object get the
    protocol error and the next request is still answered (PR #95 re-review: they ended the server)."""
    import io

    lines = [{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": [1]},
             {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": "x"},
             [{"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": ["harness_wait"]}],
             {"jsonrpc": "2.0", "id": 4, "method": "ping"}]
    stdin = io.BytesIO("".join(json.dumps(m) + "\n" for m in lines).encode())
    stdout = io.BytesIO()
    assert mcp.Server(Spy()).serve(stdin, stdout) == 0
    out = [json.loads(line) for line in stdout.getvalue().decode().splitlines()]
    flat = [r for o in out for r in (o if isinstance(o, list) else [o])]
    assert {r["id"]: r.get("error", {}).get("code") for r in flat} == {1: mcp.INVALID_PARAMS, 2: mcp.INVALID_PARAMS,
                                                                      3: mcp.INVALID_PARAMS, 4: None}


# ---------------------------------------------------------------------------------------------- A1-0: the G3 spike
# The A1 slice plan (reviewed CLEAR) §3.4 and §7 `test_a1_rows_measured`: every advertised row A1 changes, built as a
# catalog entry with no behaviour (none of these is in `contract.TOOLS`, and none has a runner), swapped into the
# catalog and measured against the live compact MCP listing. The figures answer §8's G3 question. Each landing
# slice re-measures the row it actually registers. E231 owns the overall byte ceiling.

def _proposed(section: str, *names: str) -> list[dict[str, Any]]:
    """The surface map's proposed homes of these names (A1-0's `proposed_tools` and `proposed_choices`), in the map's
    order: the steps and pairs the candidates take, never restated here. They are named, not found by where they land:
    the map's `lands` now names register rows, and the plan's sub-slices A1a-1 and A1a-2 are no longer keys there
    (register E233, the lands guard)."""
    reg = yaml.safe_load((ROOT / "docs" / "implementation" / "surface-map.yaml").read_text(encoding="utf-8"))
    return [p for p in reg[section] if p["name"] in names]


def _a1_rows() -> dict[str, dict[str, Any]]:
    """Each A1 change to the advertised surface, by the sub-slice that makes it, as edits of today's catalog rows."""
    t = contract.TOOLS
    [rework_home] = _proposed("proposed_tools", "ticket_rework")  # the plan's A1a-1
    choices = _proposed("proposed_choices", "accept_plan", "reconcile")  # the plan's A1a-2
    assert len(choices) == 2, "the A1a-2 choices are in the map until their homes are built"
    status, resolve, resume, review = t["status"], t["resolve"], t["resume"], t["ticket_request_review"]
    runs = {"type": "string", "pattern": "^(all|INV-[0-9]+)$",
            "description": "'all', or an invocation id: its runs in detail"}
    rework_props = {**review.input_schema["properties"], "rationale": contract.TEXT}
    rework = review._replace(
        name=rework_home["name"], base_class=contract.JUDGMENT_BEARING, expands_to=tuple(rework_home["expands_to"]),
        description="Rework a REVIEW_FAILED Ticket: move it back to RUNNING and launch a new implementer attempt.",
        input_schema=contract._obj(rework_props, (*review.input_schema["required"], "rationale")),
        required_judgments=("rework",))
    props = resolve.input_schema["properties"]
    resolve_props = {
        **props,
        "subject": {**props["subject"], "description": "SI-n, <evidence>#<id>, ANM-n, PLAN:<T>@<n> or UNIT:<T>"},
        "choice": {"enum": [*props["choice"]["enum"], *(c["name"] for c in choices)]},
        "operator_answer": {**contract.TEXT, "description": "accept_plan: the operator's answer, quoted"},
        "to": {"type": "string", "minLength": 1, "description": "reconcile: one of the offered phases"}}
    return {
        # A1a-1: `harness_status` folded into `status`, which gains `runs` (§3.4's fold).
        "A1a-1 fold": {"drop": ("harness_status",)},
        "A1a-1 status.runs": {"replace": (status._replace(input_schema=contract._obj(
            {**status.input_schema["properties"], "runs": runs})),)},
        # A1a-1 once G3 is answered: the mutating rework stage, shaped like `ticket_request_review` (§3.4, F1).
        "ticket_rework": {"add_after": {review.name: rework}},
        # A1a-2: `accept_plan` and `reconcile`, the subject prefixes, the per-choice arguments and the reworded
        # description (§3.3, D1).
        "A1a-2": {"replace": (resolve._replace(
            description="Settle what resume or a stop lists: continue or abandon a stage; dispose of a finding or "
                        "anomaly; record a plan the operator accepted; reconcile an interrupted unit.",
            input_schema=contract._obj(resolve_props, tuple(resolve.input_schema["required"])),
            expands_to=(*resolve.expands_to, *(p for c in choices for p in c["pairs"].values()))),)},
        # A1b: the typed `resume` arms an acknowledgment, so it mutates and its readOnlyHint turns false (§3.2).
        "A1b resume readOnlyHint": {"replace": (resume._replace(mutates=True),)},
    }


def _apply(tools: dict[str, contract.Tool], change: dict[str, Any]) -> dict[str, contract.Tool]:
    replaced = {r.name: r for r in change.get("replace", ())}
    out: dict[str, contract.Tool] = {}
    for name, row in tools.items():
        if name not in change.get("drop", ()):
            out[name] = replaced.get(name, row)
        added = change.get("add_after", {}).get(name)
        if added is not None:
            out[added.name] = added
    return out


def _measured(tools: dict[str, contract.Tool]) -> tuple[int, int]:
    """The normal surface's bytes and tool count with ``tools`` as the catalog, by the cap's own measure."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(contract, "TOOLS", contract._catalog(*tools.values()))  # validated as a real catalog is
        listing = mcp.tools_list("normal")
    return mcp.advertised_bytes(listing), len(listing["tools"])


def _entry_bytes(row: contract.Tool) -> int:
    return mcp.advertised_bytes(mcp.tool_entry(row))


# The spike's figures (§8's G3 question), from this test's own measure. A change to a candidate or to today's
# catalog moves them here first.
A1_SPIKE = {"A1a-1 fold": -319, "A1a-1 status.runs": 119, "ticket_rework": 864, "A1a-2": 341,
            "A1b resume readOnlyHint": 1}


def test_a1_rows_measured():
    today = dict(contract.TOOLS)
    base, count = _measured(today)
    # The swap is what is measured: with today's catalog swapped in, the measure is the cap test's, on the live list.
    assert (base, count) == (mcp.advertised_bytes(mcp.tools_list("normal")), len(mcp.tools_list("normal")["tools"]))
    deltas, composed = {}, today
    for name, change in _a1_rows().items():
        one = _apply(today, change)
        deltas[name] = _measured(one)[0] - base
        # Differential: the delta is exactly the changed rows' own entries (a dropped or added row takes its
        # separating comma with it), so the measure saw the swapped catalog and nothing else moved.
        expected = sum(_entry_bytes(one[n]) - _entry_bytes(r) for n, r in today.items() if n in one and one[n] != r)
        expected += sum(_entry_bytes(r) + 1 for n, r in one.items() if n not in today)
        expected -= sum(_entry_bytes(r) + 1 for n, r in today.items() if n not in one)
        assert deltas[name] == expected != 0, (name, deltas[name], expected)
        composed = _apply(composed, change)
    # Every row A1 changes is attributed to exactly one change above: the rows that differ between today's catalog
    # and A1's composed one are exactly the rows the changes name.
    named = [r if isinstance(r, str) else r.name for c in _a1_rows().values()
             for r in (*c.get("drop", ()), *c.get("replace", ()), *c.get("add_after", {}).values())]
    differ = {n for n in set(today) | set(composed) if today.get(n) != composed.get(n)}
    assert sorted(named) == sorted(differ) and len(named) == len(set(named))
    total, tools = _measured(composed)
    assert total == base + sum(deltas.values()) and tools == count  # the fold and `ticket_rework` net to 15 tools
    print(f"A1-0 spike: today {base} B; {deltas}; A1 composed {total} B "
          f"({total - base:+d} B against today), {tools} tools")
    assert deltas == A1_SPIKE


def test_a_malformed_line_never_ends_the_lead_mcp_server():
    import io

    ping = b'{"jsonrpc":"2.0","id":1,"method":"ping"}\n'
    nested = b"[" * 5000 + b"]" * 5000 + b"\n"
    bad_encoding = b'{"jsonrpc":"2.0","id":1,"method":"ping","data":"\xff"}\n'
    stdout = io.BytesIO()

    assert mcp.Server(Spy()).serve(io.BytesIO(nested + bad_encoding + ping), stdout) == 0
    deep_error, encoding_error, reply = map(json.loads, stdout.getvalue().splitlines())
    assert deep_error["id"] is None and deep_error["error"]["code"] == mcp.PARSE_ERROR
    assert encoding_error["id"] is None and encoding_error["error"]["code"] == mcp.PARSE_ERROR
    assert reply == {"jsonrpc": "2.0", "id": 1, "result": {}}


def _deep(depth: int) -> bytes:
    return b"[" * depth + b"]" * depth + b"\n"


def test_a_line_nested_past_the_bound_is_one_parse_error_whatever_the_interpreters_limit(monkeypatch):
    # json's own refusal comes at a depth that varies with the interpreter (about 1,000 on 3.11, 10,000 on Linux 3.13):
    # a decoder that would parse every depth stands in for the most permissive one, and no deep line ever reaches it.
    import io

    decoded: list[str] = []
    loads = json.loads

    def permissive(line: str, *args: Any, **kwargs: Any) -> Any:
        decoded.append(line)
        return loads(line, *args, **kwargs)

    monkeypatch.setattr(mcp.json, "loads", permissive)
    ping = b'{"jsonrpc":"2.0","id":1,"method":"ping"}\n'
    lines = [_deep(mcp.MAX_DEPTH + 1), _deep(5000), _deep(9000), b'{"a":' * 200 + b"1" + b"}" * 200 + b"\n"]
    stdout = io.BytesIO()

    assert mcp.Server(Spy()).serve(io.BytesIO(b"".join(lines) + ping), stdout) == 0
    *errors, reply = [loads(out) for out in stdout.getvalue().splitlines()]
    assert len(errors) == len(lines)
    assert all(e["id"] is None and e["error"]["code"] == mcp.PARSE_ERROR for e in errors)
    assert reply == {"jsonrpc": "2.0", "id": 1, "result": {}}
    assert ping.decode() in decoded and not any(line.decode() in decoded for line in lines)


def test_a_line_nested_at_the_bound_still_parses():
    at_bound = _deep(mcp.MAX_DEPTH).decode()
    value = mcp._parse(at_bound)
    depth = 0
    while isinstance(value, list):
        value, depth = value[0] if value else None, depth + 1
    assert depth == mcp.MAX_DEPTH
    # As a batch it is answered as one: one array, and no parse error.
    [replies] = mcp.Server(Spy()).handle_line(at_bound)
    assert isinstance(replies, list) and replies[0]["error"]["code"] == mcp.INVALID_REQUEST


def test_brackets_inside_a_string_never_count_toward_the_bound():
    text = '[{\\"' * 1000  # escaped quotes too: the string never ends early
    line = json.dumps({"jsonrpc": "2.0", "id": 3, "method": "ping", "params": {"note": text}})
    assert mcp.Server(Spy()).handle_line(line) == [{"jsonrpc": "2.0", "id": 3, "result": {}}]


@pytest.mark.serial  # how long this takes is what it asserts: alone, not on a loaded runner
def test_a_malformed_line_is_answered_in_time_linear_in_its_length():
    # An unterminated string of escaped quotes, then more brackets than the bound: the depth scan must pass over it
    # once, not once per quote (PR #556 review, F1). A quadratic scan takes minutes here; a linear one milliseconds.
    import io
    import time

    line = b'"' + b'\\"' * 100_000 + b"[" * (mcp.MAX_DEPTH + 1) + b"\n"
    ping = b'{"jsonrpc":"2.0","id":1,"method":"ping"}\n'
    stdout = io.BytesIO()
    started = time.monotonic()

    assert mcp.Server(Spy()).serve(io.BytesIO(line + ping), stdout) == 0
    assert time.monotonic() - started < 5
    error, reply = map(json.loads, stdout.getvalue().splitlines())
    assert error["id"] is None and error["error"]["code"] == mcp.PARSE_ERROR
    assert reply == {"jsonrpc": "2.0", "id": 1, "result": {}}
