"""The contained Lead's session end to end, on Linux (STG-05 CS-4, outcomes 1 to 3, 6 and 7).

`aew opencode` runs at a terminal (a pseudo-terminal this test holds as the operator's), with its broker on the host,
and a fake TUI (the `opencode` launcher of tests/helpers/lead_session.py) in the Lead's sandbox, on the relayed
terminal. The fake TUI either acts as the Lead's model would, through `aew` and the broker (the fake agent), or calls
each relayed provider the way its SDK would. The operator's home is synthetic: no real OpenCode login is ever read.
tests/integration/test_opencode_lead.py has the session's Windows path, which runs labelled not contained.
"""

from __future__ import annotations

import json
import re
import shutil
import sqlite3
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from fake_harness import contains_credential
from lead_session import KEYS, RECENT_MODELS, SECRET, Upstream, at_the_terminal, guide_of, make_lab, synthetic_home

from aew import skills
from aew.capability import ops as capability
from aew.harness import procs, wake_queue
from aew.harness.containment import netns, probe
from aew.harness.opencode import lead, projection
from aew.harness.opencode.capabilities import PROJECT_CONFIG_SWITCHES, TESTED_VERSIONS

# Every Lead's provider deny, written out: the designer's ruling of 2026-11-06 (both of OpenCode's own providers)
DENY = [{"action": "provider.use", "resource": "opencode", "effect": "deny"},
        {"action": "provider.use", "resource": "opencode-go", "effect": "deny"}]
LEAD_MODEL = "anthropic/lead-model"  # `aew opencode -- --model`: in the Lead's configuration, never the TUI's argv

pytestmark = [pytest.mark.skipif(not sys.platform.startswith("linux") or shutil.which("bwrap") is None,
                                 reason="the Lead is contained on Linux (bubblewrap); Windows runs it labelled not "
                                 "contained"), pytest.mark.autopsy]


# --------------------------------------------------------------------------------------- outcomes 1, 2, 6 and 7

def test_the_contained_lead_acts_through_its_broker_from_its_sandbox_on_its_relayed_terminal(tmp_path):
    """The TUI runs in a self-tested `lead` sandbox (rows 1 to 6 on the label, with the network: `proxy_only`, any
    public address), on the relayed terminal, which gets its settings back at the end. Its environment is AEW's: no
    AEW credential, no provider key, no operator `XDG_*` or OpenCode configuration, AEW's XDG directories under
    `.aew/local/harness`, both proxy variables at the egress proxy, and the contained line in its system text. From
    there the Lead's model mutates AEW state through the broker, a credential-emitting command is refused, and a read
    works."""
    lab, tui = make_lab(tmp_path)
    try:
        home = synthetic_home(tmp_path, {"anthropic": KEYS["anthropic"]})  # a Lead needs a provider relayed
        (tui / "mode").write_text("agent")
        sync = tmp_path / "sync"
        (tui / "tui-script.json").write_text(json.dumps([
            {"do": "dump_env", "path": str(sync / "env")},
            {"do": "aew", "args": ["lead", "show"]},
            {"do": "lead", "args": ["checkpoint", "--next", "dispatch T-0001 with --launch"]},
            {"do": "aew", "args": ["lead", "handoff", "offer", ]},
            {"do": "aew", "args": ["resume", "--json"]},
            {"do": "read", "path": str(home / ".local/share/opencode/opencode.db")}]))
        operator = {"XDG_RUNTIME_DIR": str(tmp_path / "operator-runtime"), "XDG_CURRENT_DESKTOP": "operator-desktop",
                    "XDG_DATA_DIRS": str(tmp_path / "operator-data-dirs")}
        done = at_the_terminal(lab, home, "--", "--model", LEAD_MODEL, extra=operator)
        assert done["code"] == 0, done["stderr"][-3000:]
        out = done["result"]
        transcript = (tui / "tui.jsonl").read_text() if (tui / "tui.jsonl").exists() else ""
        assert out["exit"] == 0, (done["stdout"].split(procs.TERMINAL_LEAVE)[0][-3000:], transcript)
        assert (out["seat"], out["opencode"]) == ("held by your AEW_LEAD_TOKEN", TESTED_VERSIONS[0])
        label = out["containment"]
        assert label["filesystem"] == "os_readonly_roots" and sorted(label["self_test"]["rows"]) == list(probe.ROWS)
        assert all(r["ok"] for r in label["self_test"]["rows"].values())
        assert label["network"]["mode"] == "proxy_only" and label["network"]["egress_policy"] == "any_public"
        run_dir = lab.aew_root / "local" / "harness" / "runs" / label["session"]
        assert json.loads((run_dir / "label.json").read_text())["session"] == label["session"]
        # addendum 3: each start stage's seconds, so a slow start names its stage
        assert list(label["start_s"]) == ["version", "logins", "seat", "sandbox", "network"], label["start_s"]
        assert all(isinstance(s, float) and s >= 0 for s in label["start_s"].values())
        assert json.loads((run_dir / "label.json").read_text())["start_s"] == label["start_s"]
        assert done["restored"]
        assert json.loads((tui / "tui-argv.json").read_text()) == ["--server", "http://127.0.0.1:4100", str(lab.root)]
        assert json.loads((tui / "serve-argv.json").read_text())[:2] == ["serve", "--stdio"]

        env = json.loads((sync / "env").read_text())
        assert SECRET not in json.dumps(env) and not contains_credential(json.dumps(env))
        assert not {"AEW_LEAD_TOKEN", "AEW_INVOCATION_TOKEN", "OPENAI_API_KEY", "AEW_OPENCODE_BIN",
                    "OPENCODE_CONFIG"} & set(env)
        assert {"AEW_LEAD_BROKER", "AEW_LEAD_BROKER_KEY"} <= set(env) and env[lead.CONTAINED_ENV] == "1"
        harness = str(lab.aew_root / "local" / "harness")
        for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR"):
            assert env[name].startswith(harness), (name, env[name])
        assert {k for k in env if k.startswith("XDG_")} == {"XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME",
                                                            "XDG_CACHE_HOME", "XDG_RUNTIME_DIR"}  # none the operator's
        egress = f"http://127.0.0.1:{netns.EGRESS_PORT}"
        assert env["HTTPS_PROXY"] == env["HTTP_PROXY"] == egress and "127.0.0.1" in env["NO_PROXY"]
        assert [env[n] for n in PROJECT_CONFIG_SWITCHES] == ["1", "1"]  # both names (E35)
        config = json.loads(env["OPENCODE_CONFIG_CONTENT"])
        relays = {p: v["settings"]["baseURL"] for p, v in (config.get("providers") or {}).items()}
        # E180 came from a contained Lead: what its start hands over is this interpreter's server on this `aew`'s
        # import path. Spelled here, as the comparison below would pass a contained branch of `lead_config` that
        # went back to a bare command (review of #384, finding 3)
        server = config["mcp"]["servers"][projection.LEAD_MCP_SERVER]
        assert server["command"] == [sys.executable, *procs.ENGINE_PYTHON_FLAGS, "-m", "aew", "lead", "mcp"]
        assert server["environment"] == procs.engine_imports({})
        # The tools the host gives: `rg` on a machine that has it (the Rocky VM), and none on one that doesn't.
        # The Lead's skills (E161): the manifest's list, copied into this start's own folder and bound read-only
        assert label["skills"]["exposed"] == list(skills.lead()) and label["skills"]["copy"] == "read_only_bind"
        assert json.loads((run_dir / "label.json").read_text())["skills"] == label["skills"]
        [start] = (lab.aew_root / lead.LEAD_SKILLS_DIR).iterdir()
        at = lead.lead_skills_at(lab, start.name)
        assert config == projection.lead_config(guide_of(lab), contained=label, relays=relays,
                                                tools=capability.placed(label, contained=True), push_wake=True,
                                                skills_dir=at, skills_planned=label["skills"], model=LEAD_MODEL)
        assert config["experimental"]["policies"] == DENY  # OpenCode's own providers off (2026-11-06)
        assert wake_queue.HEADER in config["agents"][projection.LEAD_AGENT]["system"]  # no key names it: it is on
        assert "your OpenCode configuration is not loaded in the contained Lead; its MCP servers are left out: docs" \
            in done["stderr"]
        # addendum 1: the operator's TUI preferences without their plugins; their recent models, never their prompts
        assert json.loads(env["OPENCODE_CLI_CONFIG_CONTENT"]) == {"theme": {"name": "synthetic"}}
        assert "its TUI plugins are left out: synthetic-plugin" in done["stderr"]
        own_state = lab.aew_root / "local" / "harness" / "lead" / "xdg-state" / "opencode"
        assert json.loads((own_state / "model.json").read_text()) == RECENT_MODELS
        assert not (own_state / "prompt-history.jsonl").exists()

        steps = {e["i"]: e["result"] for e in map(json.loads, (tui / "tui.jsonl").read_text().splitlines())}
        assert steps[1]["exit"] == 0 and "revision" in steps[1]["stdout_json"], steps[1]  # a read, lock-free
        assert steps[2]["exit"] == 0, steps[2]  # a Lead mutation, carried out by the broker on the host
        assert ((steps[3].get("stderr_json") or {}).get("error") or {}).get("code") == "USAGE"
        assert steps[4]["stdout_json"]["lead_note"] == "dispatch T-0001 with --launch"
        assert steps[5] == {"readable": False, "error": "FileNotFoundError"}  # the login store is masked
    finally:
        lab.cleanup()


def test_a_lead_copy_changed_after_delivery_is_never_bound_and_its_record_says_copy_failed(tmp_path):
    """E161, the copy checked again just before the contained Lead's layout binds it (``ContainedLead.__call__``;
    #565's quick check, m3): a copy whose file changed after delivery is not bound, the start goes on contained, and
    its ``label.json`` reports every skill of the list ``copy_failed``, as a copy that failed would."""
    lab, tui = make_lab(tmp_path)
    try:
        home = synthetic_home(tmp_path, {"anthropic": KEYS["anthropic"]})
        (tui / "mode").write_text("agent")
        (tui / "tui-script.json").write_text(json.dumps([]))
        done = at_the_terminal(lab, home, change_lead_copy=True)
        assert done["code"] == 0, done["stderr"][-3000:]
        label = done["result"]["containment"]
        assert label["filesystem"] == "os_readonly_roots"
        assert label["layout"]["skills_binds"] == []
        failed = {name: skills.COPY_FAILED for name in skills.lead()}
        assert (label["skills"]["exposed"], label["skills"]["reasons"]) == ([], failed)
        assert "copy" not in label["skills"]  # nothing bound, so nothing to say of how a copy was kept
        run_dir = lab.aew_root / "local" / "harness" / "runs" / label["session"]
        assert json.loads((run_dir / "label.json").read_text())["skills"] == label["skills"]
    finally:
        lab.cleanup()


def test_a_relayed_file_argument_is_read_where_the_client_runs(tmp_path):
    """The client reads a file argument and sends its text. A file it can read is taken; one it can't is refused by the
    client, and the broker stores nothing of it."""
    lab, tui = make_lab(tmp_path)
    try:
        home = synthetic_home(tmp_path, {"anthropic": KEYS["anthropic"]})
        unreadable = tmp_path / "not-for-the-client.txt"
        unreadable.write_text("text the client cannot read", encoding="utf-8")
        client_side = "/tmp/client-side.txt"  # noqa: S108 - a private /tmp
        assert not Path(client_side).exists()
        (tui / "mode").write_text("agent")
        (tui / "tui-script.json").write_text(json.dumps([
            {"do": "touch", "path": client_side, "text": "written where the client runs"},
            {"do": "lead", "args": ["checkpoint", "--next", "x", "--note-file", client_side]},
            {"do": "read", "path": str(unreadable)},
            {"do": "lead", "args": ["checkpoint", "--next", "y", "--note-file", str(unreadable)]},
            {"do": "lead", "args": ["checkpoint", "--next", "z", "--note-file=-"], "stdin": "piped from the shell"}]))
        done = at_the_terminal(lab, home)
        assert done["code"] == 0, done["stderr"][-3000:]
        steps = {e["i"]: e["result"] for e in map(json.loads, (tui / "tui.jsonl").read_text().splitlines())}
        assert steps[1]["exit"] == 0, steps[1]
        assert steps[2]["readable"] is False, steps[2]  # the check below needs a file the client cannot read
        assert steps[3]["exit"] != 0, steps[3]
        assert steps[3]["stderr_json"]["error"]["code"] == "USAGE" and "cannot read" in steps[3]["stderr"], steps[3]
        assert steps[4]["exit"] == 0, steps[4]
        stored = "\n".join(f.read_text(encoding="utf-8") for f in (lab.aew_root / "state" / "handoffs").glob("*.md"))
        assert "written where the client runs" in stored and "piped from the shell" in stored
        assert "text the client cannot read" not in stored
    finally:
        lab.cleanup()


def test_the_contained_lead_reads_a_guide_section_through_its_broker_and_its_lookups_are_counted(tmp_path):
    """E231, from a real contained session: the Lead's system text carries the guide's core only, and its shell, in the
    sandbox, reads a section with `aew guide <section>`, relayed to its broker on the host. An unknown section is
    refused with the names that exist. Each read and a `--help` lookup are counted against this session in the
    broker's telemetry, which `aew lead telemetry` reads."""
    from aew.engine import guide
    from aew.engine.api import Engine
    from aew.harness import tool_calls
    from aew.surface import lead_text

    lab, tui = make_lab(tmp_path)
    try:
        home = synthetic_home(tmp_path, {"anthropic": KEYS["anthropic"]})
        sync = tmp_path / "sync"
        (tui / "mode").write_text("agent")
        (tui / "tui-script.json").write_text(json.dumps([
            {"do": "dump_env", "path": str(sync / "env")},
            {"do": "aew", "args": ["guide", "steps"]},
            {"do": "aew", "args": ["guide", "nope"]},
            {"do": "aew", "args": ["work", "show", "--help"]}]))
        done = at_the_terminal(lab, home)
        assert done["code"] == 0, done["stderr"][-3000:]
        doc = lead_text.document_for(Engine.discover(lab.root))
        config = json.loads(json.loads((sync / "env").read_text())["OPENCODE_CONFIG_CONTENT"])
        system = config["agents"][projection.LEAD_AGENT]["system"]
        assert system.endswith(doc.core) and doc.sections["steps"].text() not in system
        steps = {e["i"]: e["result"] for e in map(json.loads, (tui / "tui.jsonl").read_text().splitlines())}
        assert steps[1]["exit"] == 0 and steps[1]["stdout"] == doc.sections["steps"].text(), steps[1]
        refused = steps[2]["stderr_json"]["error"]
        assert steps[2]["exit"] == 2 and refused["details"]["sections"] == doc.names() == [guide.CORE, *doc.sections]
        assert steps[3]["exit"] == 0 and "usage: aew work show" in steps[3]["stdout"], steps[3]
        [row] = [r for r in tool_calls.counters(tool_calls.read(lab.aew_root)).values() if r["guide_reads"]]
        assert (row["guide_sections"], row["help_commands"]) == ({"steps": 1, "(unknown)": 1}, {"work show": 1})
    finally:
        lab.cleanup()


# --------------------------------------------------------------------------------------------------- outcome 3

def test_every_provider_in_the_stored_login_has_its_own_relay_and_the_sandbox_holds_only_sentinels(tmp_path):
    """Each provider of the operator's stored login whose key OpenCode reads from a known variable gets its own relay
    on the host: from inside, a call to the baseURL its configuration names, with the variable its SDK reads, reaches
    that provider's upstream with the real key, while the sandbox holds only a sentinel. opencode's key is not served
    (its models carry their own catalog address; addendum 2, ruling 2): the start line says so, and the key is not
    inside at all. `--provider-env` feeds google's relay."""
    ups = {p: Upstream() for p in ("openai", "anthropic", "google")}
    try:
        lab, tui = make_lab(tmp_path, upstreams={p: u.url for p, u in ups.items()})
        try:
            home = synthetic_home(tmp_path, KEYS)
            (tui / "mode").write_text("providers")
            (tui / "variables.json").write_text(json.dumps(netns.PROVIDER_KEY_ENV))
            (tui / "look.json").write_text(json.dumps([str(home / ".local/share/opencode"),
                                                       str(home / ".config/opencode")]))
            fed = "synthetic-google-fed-0005"
            done = at_the_terminal(lab, home, "--provider-env", "GOOGLE_GENERATIVE_AI_API_KEY",
                                   extra={"GOOGLE_GENERATIVE_AI_API_KEY": fed})
            assert done["code"] == 0, done["stderr"][-3000:]
            inside = json.loads((tui / "inside.json").read_text())
            blob = json.dumps(inside["env"])
            for value in (*KEYS.values(), fed, SECRET):
                assert value not in blob
            relays = done["result"]["containment"]["network"]["provider_relays"]
            assert relays == {p: u.url for p, u in ups.items()}
            for provider, upstream in ups.items():
                sentinel = inside["env"][netns.PROVIDER_KEY_ENV[provider]]
                assert sentinel.startswith("aew-relay-")
                assert inside["calls"][provider][0] == 200, inside["calls"]
                want = fed if provider == "google" else KEYS[provider]
                assert upstream.seen == [("/v1/responses", f"Bearer {want}")], (provider, upstream.seen)
            assert "OPENCODE_API_KEY" not in inside["env"] and "opencode" not in inside["calls"]
            # empty under the mask, or absent where the home is under /tmp, private inside (the mask itself:
            # tests/integration/test_lead_containment.py, whose home is not)
            assert all(seen in ([], False) for seen in inside["visible"].values()), inside["visible"]
            # addendum 2, ruling 2 (and addendum 3's two halves): the stored opencode key fails closed, said at the
            # start, and the Lead's view holds no key: not its environment, nor anything it read, nor its own store
            assert "opencode (key): not served yet: OpenCode's catalog gives each opencode/* model an address of its " \
                   "own" in done["stderr"]
            assert KEYS["opencode"] not in json.dumps(inside)
            own = lab.aew_root / "local" / "harness" / "lead" / "xdg-data" / "opencode"
            assert not any(KEYS["opencode"].encode() in p.read_bytes() for p in own.glob("*") if p.is_file())
            assert "--provider-env GOOGLE_GENERATIVE_AI_API_KEY feeds the google relay on the host" in done["stderr"]
        finally:
            lab.cleanup()
    finally:
        for u in ups.values():
            u.close()


def chatgpt(access: str, expires_s: float) -> dict[str, Any]:
    """A synthetic ChatGPT login's stored value, of the pinned sign-in. Its ``accountID`` exercises the relay's login
    headers (``login.LOGIN_HEADERS``), which a real token-sharing login (``{clientID, scopes}``) leaves unused."""
    return {"type": "oauth", "methodID": "chatgpt-token-sharing", "refresh": "synthetic-refresh-0005", "access": access,
            "expires": int(expires_s * 1000), "metadata": {"accountID": "synthetic-account-0007"}}


def test_the_chatgpt_login_is_relayed_as_stored_and_an_expired_one_says_what_refreshes_it(tmp_path):
    """Addendum 1, option (a): the operator's ChatGPT login (synthetic, and expired) gets a relay; the TUI uses its
    own login row, whose access token is the relay's sentinel. The first request is answered 401 with what to do
    (`opencode auth list` at the operator's terminal, then the next request works). The operator's own OpenCode then
    refreshes the login (the test writes the operator's row, as it would), and the next request, in the same session,
    reaches the upstream with the new access token and the stored account id; so does the one after the next
    refresh, read again. AEW wrote nothing of the operator's, and nothing of the operator's login is inside."""
    up = Upstream(path="/v1")
    try:
        lab, tui = make_lab(tmp_path)
        try:
            home = synthetic_home(tmp_path, oauth={"openai": chatgpt("synthetic-access-expired", time.time() - 10)})
            operator = home / ".local" / "share" / "opencode" / "opencode.db"
            fresh = [json.dumps(chatgpt(f"synthetic-access-fresh-{n}", time.time() + 3600)) for n in (1, 2)]
            for name, text in (("mode", "providers"), ("variables.json", "{}"), ("look.json", "[]"),
                               ("oauth.json", '["openai"]'), ("rounds.json", "3")):
                (tui / name).write_text(text)

            def refresh() -> None:  # the operator's own OpenCode, before the second and the third request
                for n, value in enumerate(fresh, start=1):
                    deadline = time.monotonic() + 90
                    while not (tui / f"round-{n}").exists() and time.monotonic() < deadline:
                        time.sleep(0.05)
                    con = sqlite3.connect(operator)
                    con.execute("UPDATE credential SET value = ?", (value,))
                    con.commit()
                    con.close()
                    (tui / f"go-{n}").write_text("x")

            refresher = threading.Thread(target=refresh, daemon=True)
            refresher.start()
            done = at_the_terminal(lab, home, refreshing_upstream=up.url)
            refresher.join(10)
            assert done["code"] == 0, done["stderr"][-3000:]
            assert "openai (oauth): relayed as stored, expired now" in done["stderr"]
            # addendum 2, ruling 1: the launch names it, and goes on
            assert "aew opencode: your stored openai login has expired. Run `opencode auth list` at your own " \
                   "terminal" in done["stderr"]
            assert done["result"]["containment"]["network"]["provider_relays"] == {"openai": up.url}
            assert "lead_logins" in done["result"]["containment"]["start_s"]  # its rows are a stage of their own
            inside = json.loads((tui / "inside.json").read_text())
            status, body = inside["calls"]["openai"]
            assert status == 401, inside["calls"]
            assert body.startswith("AEW: your stored openai login has expired") and "`opencode auth list`" in body
            assert "the Lead's next request then works, with no restart" in body
            assert [r["openai"][0] for r in inside["later"]] == [200, 200], inside["later"]
            assert up.seen == [("/v1/responses", f"Bearer synthetic-access-fresh-{n}") for n in (1, 2)]
            assert up.accounts == ["synthetic-account-0007"] * 2
            [row] = inside["logins"]
            assert row["integration"] == "openai" and row["access"].startswith("aew-relay-"), row
            assert row["metadata"] == {"accountID": "aew-relay-placeholder"}
            blob = json.dumps(inside)
            assert not any(s in blob for s in ("synthetic-access-", "synthetic-account-", "synthetic-refresh-"))
            con = sqlite3.connect(operator)
            assert [v for (v,) in con.execute("SELECT value FROM credential")] == fresh[1:]  # only the refreshes wrote
            con.close()
        finally:
            lab.cleanup()
    finally:
        up.close()


def test_an_api_key_session_after_a_chatgpt_login_session_sends_its_own_key_and_no_earlier_row_is_active(tmp_path):
    """The operator's sequence, in one project: a session on the ChatGPT login (its relay's sentinel goes into the
    Lead's own login store, as AEW's row), then a session fed an API key (`--provider-env OPENAI_API_KEY`), which has
    no login of its own to seed. The fake TUI prefers an active stored login over the variable, as OpenCode does. The
    second session's Lead has no active login row left from the first, so its request carries its own sentinel, which
    its relay swaps for the key: the upstream sees the key, never a placeholder. Each session's relay recorded its
    requests, by route, login kind, swap outcome and upstream status, and never a credential."""
    from aew.harness import runlog

    login_up, key_up = Upstream(path="/v1"), Upstream(path="/v1")
    try:
        lab, tui = make_lab(tmp_path)
        try:
            home = synthetic_home(tmp_path, oauth={"openai": chatgpt("synthetic-access-first", time.time() + 3600)})
            for name, text in (("mode", "providers"), ("variables.json", "{}"), ("look.json", "[]"),
                               ("oauth.json", '["openai"]')):
                (tui / name).write_text(text)
            first = at_the_terminal(lab, home, refreshing_upstream=login_up.url)
            assert first["code"] == 0, first["stderr"][-3000:]
            [row] = json.loads((tui / "inside.json").read_text())["logins"]
            assert row["access"].startswith("aew-relay-")  # the first session's own row, with its sentinel
            assert login_up.seen == [("/v1/responses", "Bearer synthetic-access-first")]

            (tui / "variables.json").write_text('{"openai": "OPENAI_API_KEY"}')
            second = at_the_terminal(lab, home, "--provider-env", "OPENAI_API_KEY", key_upstream=key_up.url)
            assert second["code"] == 0, second["stderr"][-3000:]
            assert "openai (oauth): fed by --provider-env instead" in second["stderr"]
            inside = json.loads((tui / "inside.json").read_text())
            assert inside["logins"] == []  # no active login row: the first session's is gone
            assert inside["calls"]["openai"][0] == 200, inside["calls"]
            assert key_up.seen == [("/v1/responses", f"Bearer {SECRET}")]  # the key, by its own sentinel
            assert len(login_up.seen) == 1  # nothing more went the login's way

            runs = lab.aew_root / runlog.RUNS_REL
            records = [[json.loads(line) for line in (d / runlog.RELAY_REQUESTS).read_text().splitlines()]
                       for d in sorted(runs.glob("lead-*"), key=lambda d: d.stat().st_mtime)]
            assert [[(e["route"], e["login"], e["swap"], e["outcome"], e["status"]) for e in r] for r in records] == [
                [("openai", "oauth", "swapped", "forwarded", 200)],
                [("openai", "key", "swapped", "forwarded", 200)]]
            views = lab.ok("credentials", "--json")["credentials"]
            assert {v["source"] for v in views} == {"saved_oauth", "environment:OPENAI_API_KEY"}
            for view in views:
                assert view["last_launch"]["env_matches"] == 0 and view["last_launch"]["config_match"] is False
                [dest] = view["destinations"].values()
                assert dest["confirmed_sends"] == 1
            blob = json.dumps(records) + json.dumps(views)
            assert SECRET not in blob and "synthetic-access-" not in blob and "aew-relay-" not in blob
        finally:
            lab.cleanup()
    finally:
        login_up.close()
        key_up.close()


# --------------------------------------------------------------------------------------------- outcomes 1 and 6

def test_a_lead_whose_containment_fails_is_refused_under_required_and_runs_labelled_under_allow_weaker(tmp_path):
    """Required (the default): nothing runs, and the refusal says what failed and what fixes it. Allow-weaker: the TUI
    runs as it does elsewhere, labelled workdir_separation_only with the reason, and the start line says so."""
    missing = str(tmp_path / "no-such-root")
    lab, tui = make_lab(tmp_path, writable_extra=[missing])
    try:
        home = synthetic_home(tmp_path, {"anthropic": KEYS["anthropic"]})
        (tui / "mode").write_text("agent")
        (tui / "tui-script.json").write_text(json.dumps([]))
        refused = at_the_terminal(lab, home)
        # Each on its own, with what was written, so a failure names its writer (E128: three CI failures showed only
        # a TypeError from subscripting a refusal that did not parse)
        assert refused["code"] != 0, (refused["code"], refused["stderr"])
        assert refused["error"] is not None, (refused["code"], refused["stderr"])
        assert refused["after"] == "", (refused["after"], refused["stderr"])  # the refusal is the last thing written
        # and only the start's own lines come before it: no stray brace or JSON line (#362 review, m3)
        assert all(line.startswith("aew opencode: ") for line in refused["before"].splitlines()), refused["stderr"]
        assert refused["error"]["code"] == "CONTAINMENT_UNAVAILABLE", refused["stderr"]
        assert "not an existing directory" in refused["error"]["message"] and refused["restored"]
        assert not (tui / "tui-argv.json").exists()
    finally:
        lab.cleanup()
    weaker_root = tmp_path / "weaker"
    weaker_root.mkdir()
    lab, tui = make_lab(weaker_root, mode="allow_weaker", writable_extra=[missing])
    try:
        home = synthetic_home(weaker_root, {"anthropic": KEYS["anthropic"]})
        (tui / "mode").write_text("agent")
        (tui / "tui-script.json").write_text(json.dumps([]))
        done = at_the_terminal(lab, home)
        assert done["code"] == 0, done["stderr"][-3000:]
        label = done["result"]["containment"]
        assert label["filesystem"] == "workdir_separation_only"
        assert "not an existing directory" in label["weaker_because"]
        assert "the Lead runs NOT contained" in done["stderr"]
        assert (tui / "tui-argv.json").exists()
    finally:
        lab.cleanup()


def test_a_contained_session_starts_the_operator_endpoint_outside_its_sandbox_and_it_ends_with_the_session(tmp_path):
    """Through the command itself: `conftest` turns the start off for every other session test."""
    lab, tui = make_lab(tmp_path)
    try:
        home = synthetic_home(tmp_path, {"anthropic": KEYS["anthropic"]})
        (tui / "mode").write_text("agent")
        (tui / "tui-script.json").write_text("[]")
        done = at_the_terminal(lab, home, extra={"AEW_OPERATOR_AUTOSTART": "on"})
        assert done["code"] == 0, done["stderr"][-3000:]
        assert "starting the operator endpoint" in done["stderr"]
        log = lab.aew_root / "local" / "operator" / "endpoint.log"
        deadline = time.monotonic() + 60
        pid = None
        while pid is None and time.monotonic() < deadline:
            pid = re.search(r'"pid": (\d+)', log.read_text(errors="replace")) if log.exists() else None
            time.sleep(0.05)
        assert pid, log.read_text(errors="replace") if log.exists() else "no log"
        while procs.pid_alive(int(pid.group(1))) and time.monotonic() < deadline:
            time.sleep(0.05)
        assert not procs.pid_alive(int(pid.group(1))), "the endpoint outlived its session"
    finally:
        lab.cleanup()
