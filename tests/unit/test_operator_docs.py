"""The operator docs give the offline wheel recipe and the provider relay record's meaning."""

from pathlib import Path

from aew.harness.contract import PLAN_LOGIN_REMEDY

REPO = Path(__file__).resolve().parents[2]


def test_the_offline_wheelhouse_targets_the_platform_and_interpreter_of_the_install():
    readme = (REPO / "g3/README.md").read_text(encoding="utf-8")
    assert "pip download --only-binary=:all: --platform manylinux2014_x86_64 --python-version 3.11" in readme
    assert "--implementation cp --require-hashes -r g3/requirements-offline.txt" in readme
    assert "On glibc 2.28, older pip can otherwise select a newer manylinux wheel" in readme


def test_the_opencode_guide_explains_what_a_relay_client_gone_entry_can_mean():
    text = (REPO / "docs/guides/opencode.md").read_text(encoding="utf-8")
    [paragraph] = [p for p in text.split("\n\n") if "`relay-requests.jsonl`" in p
                   and "`client_gone`" in p]
    paragraph = " ".join(paragraph.split())
    assert "`client_gone`" in paragraph and "close-delimited response" in paragraph
    assert "before it reads upstream bytes already ready" in paragraph
    assert "does not establish that a turn was cancelled" in paragraph


def test_the_plan_login_docs_give_the_operator_the_same_recovery_step():
    remedy = PLAN_LOGIN_REMEDY.format(provider="openai")
    assert "choose the ChatGPT plan login" in remedy and "opencode auth login openai" in remedy
    guide = (REPO / "docs/guides/opencode.md").read_text(encoding="utf-8")
    adr = (REPO / "docs/implementation/adr/0009-harness-boundary-and-opencode-v2.md").read_text(encoding="utf-8")
    assert remedy in guide and remedy in adr
    assert "opencode auth list" not in adr
