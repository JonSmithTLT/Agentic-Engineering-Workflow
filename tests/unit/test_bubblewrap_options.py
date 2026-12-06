"""Every bubblewrap command AEW builds uses only the options bubblewrap 0.4.0 has: the version Rocky Linux 8 and RHEL 8
ship, and the oldest AEW supports. The options, with how many arguments each takes, are pinned in
tests/fixtures/bubblewrap/options-0.4.0.json, read from that release's own usage text.

Pure: each command is built and captured, never run, so this runs on every platform.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from host_env import GUARDED
from test_containment_layout import lead_layout, run_layout

from aew.harness import procs
from aew.harness.containment import layout as L
from aew.harness.containment import probe
from aew.maps import semantic

pytestmark = GUARDED

PINNED = json.loads((Path(__file__).resolve().parents[1] / "fixtures" / "bubblewrap" / "options-0.4.0.json")
                    .read_text(encoding="utf-8"))
OPTIONS: dict[str, int] = PINNED["options"]


def unknown_options(argv: list[str]) -> list[str]:
    """The options in bubblewrap's part of ``argv`` (up to ``--`` or the command) that 0.4.0 does not have, walked by
    each known option's argument count, so a path is never read as an option."""
    out, i = [], 1
    while i < len(argv):
        arg = argv[i]
        if arg == "--" or not arg.startswith("-"):
            break
        if arg not in OPTIONS:
            out.append(arg)
            i += 1
            continue
        i += 1 + OPTIONS[arg]
    return out


def test_the_pinned_list_is_0_4_0s_and_lacks_what_0_5_0_added():
    assert PINNED["source"]["tag"] == "v0.4.0" and "--cap-drop" in OPTIONS and OPTIONS["--setenv"] == 2
    for added in PINNED["source"]["added_in_v0.5.0"]:
        assert added not in OPTIONS
    assert unknown_options(["bwrap", "--clearenv", "--ro-bind", "/a", "/a", "--", "x"]) == ["--clearenv"]
    assert unknown_options(["bwrap", "--setenv", "A", "--not-a-flag", "--", "--clearenv"]) == []


@pytest.fixture
def fake_bwrap(monkeypatch):
    monkeypatch.setattr(L, "find_bwrap", lambda: "/usr/bin/bwrap")


def test_every_role_layouts_sandbox_command_uses_only_options_bubblewrap_0_4_0_has(tmp_path, fake_bwrap,
                                                                                   monkeypatch):
    monkeypatch.setattr(L, "SANDBOX_TMP", "/sandbox-tmp")  # so the home's masks under tmp_path are on the argv
    home = tmp_path / "home"
    for rel in (".ssh", ".aws"):
        (home / rel).mkdir(parents=True)
    for rel in (".netrc", ".bash_history"):
        (home / rel).write_text("x")
    layouts = [run_layout(tmp_path / role, role, home=str(home)) for role in ("implementer", "reviewer")]
    for mode in (L.SHARED, L.PROXY_ONLY, L.ISOLATED):
        net = tmp_path / f"net-{mode}"
        net.mkdir()
        layouts.append(lead_layout(tmp_path / f"lead-{mode}", network=mode,
                                   net_dir=None if mode == L.SHARED else str(net), home=str(home)))
    for layout in layouts:
        argv = L.bwrap_argv(layout, ["agent", "--clearenv"], cwd=layout.writable[0], path="/usr/bin:/bin")
        assert {"--tmpfs", "--ro-bind", "--remount-ro", "--cap-drop"} <= set(argv)  # the walk saw the masks
        assert unknown_options(argv) == [], (layout.role, layout.network)


def test_the_env_scans_namespace_command_uses_only_options_bubblewrap_0_4_0_has(monkeypatch, fake_bwrap):
    seen: list[list[str]] = []
    monkeypatch.setattr(L.sys, "platform", "linux")
    monkeypatch.setattr(L.subprocess, "run", lambda argv, **kw: seen.append(argv) or subprocess.CompletedProcess(
        argv, 1, "", "stopped here"))
    assert L._walk_in_namespace(["/x"], "/x", L.EnvRules())[0] is None
    [argv] = seen
    assert argv[0] == "/usr/bin/bwrap" and unknown_options(argv) == []


def test_the_self_tests_version_check_uses_only_options_bubblewrap_0_4_0_has(monkeypatch):
    seen: list[list[str]] = []
    monkeypatch.setattr(probe.subprocess, "run", lambda argv, **kw: seen.append(argv) or subprocess.CompletedProcess(
        argv, 0, "bubblewrap 0.4.0\n", ""))
    layout = L.Layout(role="reviewer", access="read", bwrap="/usr/bin/bwrap", writable=(), readonly=())
    probe.mechanism(layout)
    assert seen and all(unknown_options(argv) == [] for argv in seen)


def test_the_syntax_extractors_command_uses_only_options_bubblewrap_0_4_0_has_and_starts_with_a_bare_environment(
        tmp_path, monkeypatch):
    """The contained Ctags process: bubblewrap 0.4.0 has no ``--clearenv``, so bubblewrap itself is started with only
    ``LC_ALL``, and nothing of this process's environment reaches the extractor."""
    seen: list[tuple[list[str], dict[str, Any]]] = []

    class Stop(Exception):
        pass

    def spawn(self, argv, **kw):
        seen.append((argv, kw))
        raise Stop

    monkeypatch.setattr(procs.ProcessTree, "spawn", spawn)
    monkeypatch.setenv("AEW_TEST_SECRET", "not-for-the-extractor")
    with pytest.raises(Stop):
        semantic._run("/usr/bin/bwrap", tmp_path, ["a.c"], deadline=0.0)
    [(argv, kw)] = seen
    assert unknown_options(argv) == [] and argv[argv.index("/ctags"):][-1] == "a.c"
    assert kw["env"] == {"LC_ALL": "C"}
