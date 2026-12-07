"""Open the kit with a scripted Lead and synthetic login. All provider routes are inert."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import bounds
import pytest
from conftest import Project, clean_env
from fake_harness import HarnessLab
from host_env import clean_launching_env
from vertical import workers
from vertical.chat import Mailbox
from vertical.ledger import Ledger
from vertical.scripted_operator import (
    OFFLINE_KEY,
    Operator,
    lead_spec,
    new_world,
    world_around_init,
    world_fixtures,
)

from aew.engine.api import Engine
from aew.harness.containment import netns
from aew.kit import MONEY_SCOPE, OPENING_REQUEST, launch_argv, prepare
from aew.kit.receipt import SCHEMA, write_receipt
from aew.knowledge import evidence as E


def offline_policy(doc):
    providers = {*netns.PROVIDER_KEY_ENV, "fakeprov"}
    doc["containment"]["network"] = {"upstreams": {p: f"https://{p}.invalid/v1" for p in providers}}


def scrub_provider_environment(monkeypatch):
    for key in set(netns.PROVIDER_KEY_ENV.values()) | {"OPENCODE_DB", "OPENCODE_CONFIG", "OPENCODE_CONFIG_DIR"}:
        monkeypatch.delenv(key, raising=False)


def push_wake_off(doc):
    doc.setdefault("lead", {})["push_wake"] = "off"


@pytest.fixture
def offline_kit(tmp_path, monkeypatch, request):
    """The kit opened offline. Parametrized indirectly with ``"off"``, its Lead broker posts no wakes."""
    home = tmp_path / "home"
    home.mkdir()
    clean_launching_env(monkeypatch, home)
    for kind in ("cache", "config", "data", "state"):
        monkeypatch.setenv(f"XDG_{kind.upper()}_HOME", str(home / kind))
    # Plant a synthetic value so dropping the scrub cannot pass on a machine with no provider keys.
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-must-not-reach-child")
    scrub_provider_environment(monkeypatch)

    # The world's host-state base is the synthetic home's own (the XDG assertion below holds it there).
    world = new_world(tmp_path, host_data=home / "data")
    try:  # the world's provider listener closes however the kit's setup ends; its inert routes never use it
        dest = tmp_path / "kit"
        lab = HarnessLab(Project(dest / "repo"), tmp_path, world.env)
        ledger = Ledger("E117")
        fixtures = {**world_fixtures(lab), "containment.network.upstreams": offline_policy}
        if getattr(request, "param", None) == "off":
            fixtures["lead.push_wake: off"] = push_wake_off
        known = {"fakeprov": OFFLINE_KEY}
        env = clean_env(lab.env)
        assert env["AEW_OPENCODE_BIN"] == world.env["AEW_OPENCODE_BIN"]
        assert not set(netns.PROVIDER_KEY_ENV.values()) & env.keys()
        assert env[OFFLINE_KEY] == "synthetic-offline-provider-key"
        assert Path(env["OPENCODE_DB"]).is_relative_to(tmp_path)
        assert all(Path(env[name]).is_relative_to(home) for name in env if name == "HOME" or name.startswith("XDG_")
                   and name.endswith("_HOME"))
        # On Windows the fake executable is the isolation boundary. Linux additionally relays only inert upstreams.
        with world_around_init(ledger, fixtures, known):
            engine = prepare(dest, "fakeprov/worker", "fakeprov/lead")
        policy = engine.execution_policy()[0]
        assert policy["harness"] == "fake"
        for provider in {*netns.PROVIDER_KEY_ENV, "fakeprov"}:
            assert netns.upstream(provider, policy).url == f"https://{provider}.invalid/v1"

        try:
            yield dest, engine, lab, ledger
        finally:
            lab.cleanup()
    finally:
        for close in world.closers:
            close()


def test_dry_run_has_only_inert_provider_routes(offline_kit):
    dest, engine, lab, _ = offline_kit
    assert engine.repo_root == dest / "repo"
    assert lab.env[OFFLINE_KEY]


def open_with_request(tmp_path, offline_kit):
    """The kit's Lead session, opened by the scripted operator with the kit's opening request."""
    dest, engine, lab, ledger = offline_kit
    chat = Mailbox(tmp_path / "sync/chat", "operator")
    op = Operator(lab, ledger, tmp_path, chat)
    op.allowed_heads.add(engine.authoritative_commit())
    draft = {**workers.DRAFT, "scope": list(MONEY_SCOPE),
             "plan": {**workers.DRAFT["plan"], "affected": list(MONEY_SCOPE)}}
    spec = {**lead_spec(lab), "draft": draft}
    argv = launch_argv(dest, (), "fakeprov/lead")
    session = op.open_session("start", argv[5:], spec)
    lab.closers.extend(op.closers)
    assert op.first_words(session) is not None, session.output()[-1500:]
    op.say("ask", OPENING_REQUEST)
    return op, session, chat


@pytest.mark.parametrize("offline_kit", ["off"], indirect=True)
def test_the_kit_reaches_its_first_ticket_with_a_fake_lead(tmp_path, offline_kit):
    """With no wake posted into the Lead's chat, AEW's summary of a plan cannot reach the operator there, so the
    Ticket's plan stays the operator's (fail closed): the scripted Lead creates one Ticket and asks to approve its plan.
    It is not approved."""
    dest, engine, lab, ledger = offline_kit
    op, session, chat = open_with_request(tmp_path, offline_kit)
    message = chat.receive(90, gone=session.ended)
    assert (message.get("type"), message.get("label")) == ("ask", "plan"), message
    assert engine.work_show("T-0001")["id"] == "T-0001"
    assert op.end_session(session) == 0
    receipt = json.loads(write_receipt(dest).read_text(encoding="utf-8"))
    assert receipt["schema"] == SCHEMA
    assert receipt["kind"] == "dry_run"
    assert receipt["readability"] == "not asked"
    assert receipt["scope"]["created_tickets"] == ["T-0001"]
    label = "workdir_separation_only" if sys.platform == "win32" else "os_readonly_roots"
    assert receipt["systems"]["SYS-02"]["lead"] == [label]
    assert receipt["systems"]["SYS-06"]["typed_stage_intents"]
    assert receipt["systems"]["SYS-08"]["stage_intents"]


@pytest.mark.skipif(sys.platform == "win32", reason="A Ticket's plan stays the operator's on Windows "
                    "(`summary_reaches_lead` says no there, whatever the wake policy)")
def test_the_lead_accepts_the_kits_first_plan_and_has_it_assessed(tmp_path, offline_kit):
    """Wakes on, the kit's first Ticket plan is the Lead's: it accepts it with no operator step, the start waits on the
    kit's plan assessment, and the Lead dispatches the assessor the projection offers. The assessment is recorded,
    bound to the accepted revision."""
    dest, engine, lab, _ = offline_kit
    op, session, chat = open_with_request(tmp_path, offline_kit)
    aew = dest / "repo" / ".aew"

    def assessed():
        plan = Engine.discover(dest / "repo").store.read()["work"].get("T-0001", {}).get("plan")
        records, problems = E.scan(aew, "T-0001") if plan else ([], [])
        return plan if plan and not problems and E.counting_assessment(records, plan) else None

    plan = bounds.until(assessed, "wait.run_end", "the kit's first plan accepted and assessed",
                        describe=lambda: session.output()[-1500:])
    assert plan["lead_alone"] is True and "operator_confirmation" not in plan
    assert op.end_session(session) == 0
