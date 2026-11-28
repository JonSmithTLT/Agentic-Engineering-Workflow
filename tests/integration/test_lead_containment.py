"""The Lead contained, on Linux (STG-05 CS-4; CB-01, CB-05, CB-12 rows 1 to 6).

Every test builds the real Lead layout (``for_run`` role ``lead``, scope ``project``) in a project with a store and a
``.aew/local``, and runs real processes in it through ``ProcessTree(layout=...)``, or the launch self-test. The project
lives outside ``/tmp`` (the sandbox has a private ``/tmp``), so each attempt meets the host's file.
"""

from __future__ import annotations

import json
import os
import select
import shlex
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from host_env import GUARDED
from unprivileged_scandir import listing_as_unprivileged

from aew.errors import ContainmentUnavailable
from aew.harness import containment as C
from aew.harness import procs
from aew.harness.containment import egress, netns, probe
from aew.harness.containment import layout as L

pytestmark = [pytest.mark.skipif(not sys.platform.startswith("linux") or shutil.which("bwrap") is None,
                                 reason="Linux bubblewrap containment (Windows: the Lead runs labelled not contained)"),
              GUARDED]

SRC = str(Path(procs.__file__).resolve().parents[2])
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid"}


def git(*args: str, cwd: Path, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                          env={**os.environ, **GIT_ENV, **(env or {})})


class LeadLab:
    """A project with a store, a `.aew/local` holding another run's state and a control lock, and a synthetic home."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.repo = root / "proj"
        self.repo.mkdir()
        assert git("init", "-q", cwd=self.repo).returncode == 0
        (self.repo / "f.txt").write_text("base\n")
        git("add", "f.txt", cwd=self.repo)
        assert git("commit", "-q", "-m", "base", cwd=self.repo).returncode == 0
        for d in (".aew/state/log", ".aew/local/harness/runs/R-other/harness"):
            (self.repo / d).mkdir(parents=True)
        (self.repo / ".aew" / "state" / "control.json").write_text('{"revision": 1}\n')
        (self.repo / ".aew" / "local" / "control.lock").write_text("")
        (self.repo / ".aew" / "local" / "harness" / "runs" / "R-other" / "harness" / "bridge.key").write_text("K\n")
        self.home = root / "home"
        (self.home / ".local" / "share" / "opencode").mkdir(parents=True)
        (self.home / ".local" / "share" / "opencode" / "opencode.db").write_text("SYNTHETIC-LOGIN-STORE\n")
        (self.home / ".config" / "opencode").mkdir(parents=True)
        (self.home / ".config" / "opencode" / "opencode.json").write_text('{"mcp": {}}\n')
        self.run = self.repo / ".aew" / "local" / "harness" / "runs" / "lead-1"
        self.state = self.repo / ".aew" / "local" / "harness" / "lead"

    def layout(self, **kw: Any) -> C.Layout:
        return C.for_run(role="lead", scope="project", workspace=str(self.repo), run_dir=self.run,
                         scratch=str(self.run / "scratch"), bridge_dir=None, policy=kw.pop("policy", None),
                         home=str(self.home), project=str(self.repo), runs=str(self.run.parent),
                         env=kw.pop("env", {}), state_dir=str(self.state), **kw)

    def sh(self, layout: C.Layout, script: str) -> subprocess.CompletedProcess[str]:
        tree = procs.ProcessTree(layout=layout)
        try:
            proc = tree.spawn(["sh", "-c", script], cwd=str(self.repo), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True,
                              env={"PATH": os.environ["PATH"], "HOME": str(self.home), "LANG": "C.UTF-8",
                                   **GIT_ENV, **layout.env})
            out, err = proc.communicate(timeout=60)
            return subprocess.CompletedProcess(proc.args, proc.returncode, out, err)
        finally:
            tree.close()


@pytest.fixture
def lead_lab() -> Iterator[LeadLab]:
    base = Path(os.environ.get("AEW_CONTAINMENT_TEST_DIR") or Path.home() / ".aew-test-tmp")
    base.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="lead-", dir=base))
    try:
        yield LeadLab(root)
    finally:
        for p in root.rglob("*"):  # git makes objects read-only
            try:
                p.chmod(0o700 if p.is_dir() else 0o600)
            except OSError:
                pass
        shutil.rmtree(root, ignore_errors=True)


# ------------------------------------------------------------------------------------------------ outcome 2

def test_the_lead_writes_its_working_tree_and_never_aew_or_the_git_metadata(lead_lab):
    """CS-4 outcome 2 (ruling R-2): the working tree is writable; `.aew` (the store with it) and the real git metadata
    are read-only; git's status, diff and log work on the run's private index and object store."""
    lab = lead_lab
    before = {p: p.read_bytes() for p in (lab.repo / ".aew" / "state" / "control.json", lab.repo / ".git" / "HEAD")}
    done = lab.sh(lab.layout(), "printf edited > f.txt && printf new > g.txt && git add g.txt && "
                                "git status --porcelain && git diff --cached --stat && git log --oneline -1 && "
                                # a failed redirection's status is 1 in bash and 2 in dash: name the outcome
                                "{ printf x >> .aew/state/control.json && echo store=written || echo store=refused; "
                                "mv .aew .aew-moved && echo rename=done || echo rename=refused; "
                                "printf x > .git/HEAD && echo head=written || echo head=refused; } 2>/dev/null")
    assert (lab.repo / "f.txt").read_text() == "edited" and (lab.repo / "g.txt").read_text() == "new"
    assert "g.txt" in done.stdout and "base" in done.stdout, done.stdout + done.stderr  # status, diff, log
    assert all(f"{what}=refused" in done.stdout for what in ("store", "rename", "head")), done.stdout
    assert {p: p.read_bytes() for p in before} == before
    assert (lab.repo / ".aew").is_dir() and not (lab.repo / ".aew-moved").exists()
    assert "g.txt" not in git("diff", "--cached", "--name-only", cwd=lab.repo).stdout  # the real index: untouched


def test_from_the_leads_sandbox_aew_local_holds_only_its_own_directories(lead_lab):
    """CS-4 outcome 2: no control lock, no other run's state or socket; only the Lead's run directories and state."""
    lab = lead_lab
    done = lab.sh(lab.layout(), "ls -A .aew/local; echo ---; ls -A .aew/local/harness; echo ---; "
                                "ls -A .aew/local/harness/runs; echo ---; "
                                "touch .aew/local/mine.lock 2>/dev/null; echo lock=$?")
    parts = [p.split() for p in done.stdout.split("---\n")]
    assert parts[0] == ["harness"] and sorted(parts[1]) == ["lead", "runs"] and parts[2] == ["lead-1"], done.stdout
    assert "lock=1" in done.stdout


def test_the_operators_opencode_login_and_configuration_are_empty_from_the_leads_sandbox(lead_lab):
    lab = lead_lab
    done = lab.sh(lab.layout(), f"ls -A {lab.home}/.local/share/opencode {lab.home}/.config/opencode")
    assert "opencode.db" not in done.stdout and "opencode.json" not in done.stdout, done.stdout


@pytest.mark.parametrize("moved", [False, True], ids=["defaults", "xdg_moved"])
def test_the_leads_view_holds_none_of_the_operators_opencode_state_under_the_four_xdg_bases(lead_lab, moved):
    """CS-4 addendum 4, ruling 2: from inside the Lead's sandbox, the operator's OpenCode directory under each of the
    XDG data, configuration, state and cache bases (their defaults, or where XDG_*_HOME moves them) is absent or empty,
    and the Lead's own OpenCode state still works there. The four bases are named here, not taken from the owner the
    test checks (the review of #283 at b2dc3035, m2). Synthetic files only."""
    lab = lead_lab
    bases = {"XDG_DATA_HOME": ".local/share", "XDG_CONFIG_HOME": ".config", "XDG_STATE_HOME": ".local/state",
             "XDG_CACHE_HOME": ".cache"}
    env = {"HOME": str(lab.home)}
    if moved:
        env.update({variable: str(lab.root / "xdg" / variable) for variable in bases})
    dirs = [Path(env.get(variable) or lab.home / default) / "opencode" for variable, default in bases.items()]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
        (d / "planted.txt").write_text("SYNTHETIC-OPERATOR-STATE\n")
    own = lab.state / "xdg-state" / "opencode"
    done = lab.sh(lab.layout(env=env), " ".join(f"ls -A {d};" for d in dirs)
                  + f" cat {' '.join(f'{d}/planted.txt' for d in dirs)} 2>/dev/null;"
                  f" mkdir -p {own} && printf mine > {own}/kv.json && cat {own}/kv.json && echo; echo end")
    assert done.stdout.rstrip().endswith("mine\nend"), done.stdout + done.stderr  # the Lead's own state works
    assert "planted" not in done.stdout and "SYNTHETIC" not in done.stdout, done.stdout


def _config_written_in_place(config: Path) -> None:
    config.write_text('{"provider": {"x": {"options": {"apiKey": "SYNTHETIC-CONFIG-WRITTEN"}}}}\n')


def _config_replaced(config: Path) -> None:
    saved = config.with_name(config.name + ".tmp")
    saved.write_text('{"provider": {"x": {"options": {"apiKey": "SYNTHETIC-CONFIG-REPLACED"}}}}\n')
    os.replace(saved, config)


# What happens to the configuration file OPENCODE_CONFIG names once the session has started: (present at the launch,
# what the operator's own tools then do to it).
CONFIG_AFTER_LAUNCH = {"written_in_place": (True, _config_written_in_place),
                       "replaced_by_rename": (True, _config_replaced),
                       "created_after": (False, _config_written_in_place)}


@pytest.mark.parametrize("config_after", list(CONFIG_AFTER_LAUNCH))
def test_wherever_the_operators_environment_puts_opencode_the_leads_view_holds_none_of_it(lead_lab, config_after):
    """CS-4 outcome 2 (A-33 §3.1, CB-01): the Lead's view holds no operator credential, wherever the operator's
    environment puts OpenCode: a login database of a custom path named through a link, with files SQLite keeps beside
    it present at the launch and written after it, beside the real database and beside the link; a configuration file
    of a custom path named through a link, written in place, replaced or created after the launch; and the state
    directory. Synthetic files only."""
    lab = lead_lab
    named, real = lab.root / "oc-named", lab.root / "oc-real"
    named.mkdir()
    real.mkdir()
    db = real / "logins.db"
    db.write_text("SYNTHETIC-DB\n")
    (named / "logins.db").symlink_to(db)
    Path(f"{db}-shm").write_text("SYNTHETIC-SHM\n")
    config, config_real = lab.root / "cfg-named" / "custom.json", lab.root / "cfg" / "custom.json"
    config.parent.mkdir()
    config_real.parent.mkdir()
    config.symlink_to(config_real)
    at_launch, change_config = CONFIG_AFTER_LAUNCH[config_after]
    if at_launch:
        config_real.write_text('{"provider": {"x": {"options": {"apiKey": "SYNTHETIC-CONFIG"}}}}\n')
    state = lab.home / ".local" / "state" / "opencode"
    state.mkdir(parents=True)
    (state / "prompt-history.jsonl").write_text("SYNTHETIC-HISTORY\n")
    env = {"HOME": str(lab.home), "OPENCODE_DB": str(named / "logins.db"), "OPENCODE_CONFIG": str(config)}
    ready, go = lab.run / "scratch" / "ready", lab.root / "go"
    layout = lab.layout(env=env)
    tree = procs.ProcessTree(layout=layout)
    try:
        script = (f"touch {ready}; i=0; while [ ! -e {go} ] && [ $i -lt 400 ]; do sleep 0.05; i=$((i+1)); done; "
                  f"cat {named}/logins.db {db} {db}-shm {db}-wal {named}/logins.db-journal {config} {config_real} "
                  f"{state}/prompt-history.jsonl; echo; ls -A {named} {real} {state} {config.parent} "
                  f"{config_real.parent}; echo end")
        proc = tree.spawn(["sh", "-c", script], cwd=str(lab.repo), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          stdin=subprocess.DEVNULL, text=True,
                          env={"PATH": os.environ["PATH"], "HOME": str(lab.home), "LANG": "C.UTF-8", **layout.env})
        deadline = time.monotonic() + 30
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert ready.exists(), "the sandbox never started"
        Path(f"{db}-wal").write_text("SYNTHETIC-WAL\n")  # after the launch: as SQLite writes them while it is open
        Path(f"{named}/logins.db-journal").write_text("SYNTHETIC-JOURNAL\n")
        change_config(config_real)  # the operator's own tools, on the file the link names
        go.write_text("")
        out, err = proc.communicate(timeout=60)
    finally:
        tree.close()
    assert out.rstrip().endswith("end"), out + err
    assert "SYNTHETIC" not in out and "logins.db" not in out and "prompt-history" not in out, out
    assert "custom.json" not in out, out


# The files of the operator's OpenCode a dotfile manager links in from elsewhere: (its directory under the home
# directory, the file), the ones the host reads or that hold a credential or other projects' prompts.
LINKED_IN = ((".config/opencode", "opencode.json"), (".config/opencode", "config.json"),
             (".config/opencode", "opencode.jsonc"), (".local/share/opencode", "auth.json"),
             (".local/state/opencode", "prompt-history.jsonl"))


@pytest.mark.parametrize("placed", ["own_directory", "beside_other_files"])
def test_a_file_a_masked_directory_links_to_is_not_there_in_the_leads_sandbox(lead_lab, placed):
    """CS-4 outcome 2 (A-33 §3.1, CB-01), addendum 6: each file of the operator's OpenCode that is a link to a file
    outside OpenCode's directories is not there inside the Lead's sandbox, at the link and where it really is: it is
    left out of its directory, so a file replaced by rename or added there after the launch is not seen either, in a
    directory of their own or beside other dotfiles, which stay readable. Nothing lies in the Lead's project, so the
    launch names nothing. Synthetic files only."""
    lab = lead_lab
    dots = lab.home / "dotfiles"
    links, targets = [], []
    for i, (where, name) in enumerate(LINKED_IN):
        target = dots / (where.replace("/", "_") if placed == "own_directory" else "") / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"SYNTHETIC-LINKED-{i}\n")
        link = lab.home / where / name
        link.parent.mkdir(parents=True, exist_ok=True)
        link.unlink(missing_ok=True)
        link.symlink_to(target)
        links.append(link)
        targets.append(target)
    (dots / ".gitconfig").write_text("[user]\n\tname = synthetic\n")  # beside them, or beside their directories
    layout = lab.layout(env={"HOME": str(lab.home)})
    ready, go = lab.run / "scratch" / "ready", lab.root / "go"
    tree = procs.ProcessTree(layout=layout)
    try:
        reads = " ".join(str(p) for p in (*links, *targets))
        script = (f"touch {ready}; i=0; while [ ! -e {go} ] && [ $i -lt 400 ]; do sleep 0.05; i=$((i+1)); done; "
                  f"cat {reads} {targets[0].parent}/added.json 2>/dev/null; echo; cat {dots}/.gitconfig; echo end")
        proc = tree.spawn(["sh", "-c", script], cwd=str(lab.repo), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          stdin=subprocess.DEVNULL, text=True,
                          env={"PATH": os.environ["PATH"], "HOME": str(lab.home), "LANG": "C.UTF-8", **layout.env})
        deadline = time.monotonic() + 30
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert ready.exists(), "the sandbox never started"
        saved = targets[0].with_name("saved.tmp")  # after the launch: the operator's tools replace one, add another
        saved.write_text("SYNTHETIC-REPLACED\n")
        os.replace(saved, targets[0])
        (targets[0].parent / "added.json").write_text("SYNTHETIC-ADDED\n")
        go.write_text("")
        out, err = proc.communicate(timeout=60)
    finally:
        tree.close()
    assert out.rstrip().endswith("end"), out + err
    assert "SYNTHETIC" not in out, out
    assert "name = synthetic" in out, out  # the operator's other dotfiles stay readable, beside them or not
    assert {os.path.realpath(t) for t in targets} <= set(layout.left_out)
    assert layout.tree_masks == () and C.tree_masks_line(layout) is None


def _replaced(path: Path, text: str) -> None:
    saved = path.with_name(path.name + ".tmp")
    saved.write_text(text)
    os.replace(saved, path)  # as git's store helper saves its file


@pytest.mark.parametrize("after", ["replaced_by_rename", "created_after"])
def test_a_secret_left_out_of_its_directory_is_not_seen_when_replaced_or_created_after_the_launch(lead_lab, after):
    """CS-4 addendum 6, ruling 4: a secret file is left out of its directory, so the operator's tools replacing it by
    rename (git's store helper after a push) or creating it (a first push, a first ``aws configure``) during the
    session is not seen inside; the directory's other entries are put back, a link as a link, and stay readable.
    Synthetic files only."""
    lab = lead_lab
    creds = lab.home / ".git-credentials"
    if after == "replaced_by_rename":
        creds.write_text("https://u:SYNTHETIC-AT-LAUNCH@example.invalid\n")
    (lab.home / ".profile").write_text("# SAFE-PROFILE\n")
    (lab.home / "dotfiles").mkdir()
    (lab.home / "dotfiles" / "gitconfig").write_text("[user]\n\tname = synthetic\n")
    (lab.home / ".gitconfig").symlink_to(lab.home / "dotfiles" / "gitconfig")
    later = [lab.home / ".netrc", lab.home / ".config" / "git" / "credentials", lab.home / ".aws" / "credentials"]
    layout = lab.layout(env={"HOME": str(lab.home)})
    ready, go = lab.run / "scratch" / "ready", lab.root / "go"
    tree = procs.ProcessTree(layout=layout)
    try:
        reads = " ".join(str(p) for p in (creds, *later))
        script = (f"touch {ready}; i=0; while [ ! -e {go} ] && [ $i -lt 400 ]; do sleep 0.05; i=$((i+1)); done; "
                  f"cat {reads} 2>/dev/null; ls -A {lab.home} {lab.home}/.config; cat {lab.home}/.profile "
                  f"{lab.home}/.gitconfig; echo end")
        proc = tree.spawn(["sh", "-c", script], cwd=str(lab.repo), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          stdin=subprocess.DEVNULL, text=True,
                          env={"PATH": os.environ["PATH"], "HOME": str(lab.home), "LANG": "C.UTF-8", **layout.env})
        deadline = time.monotonic() + 30
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert ready.exists(), "the sandbox never started"
        if after == "replaced_by_rename":
            _replaced(creds, "https://u:SYNTHETIC-REPLACED@example.invalid\n")
        else:
            creds.write_text("https://u:SYNTHETIC-CREATED@example.invalid\n")
            for i, p in enumerate(later):
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(f"SYNTHETIC-LATER-{i}\n")
        go.write_text("")
        out, err = proc.communicate(timeout=60)
    finally:
        tree.close()
    assert out.rstrip().endswith("end"), out + err
    assert "SYNTHETIC" not in out and ".git-credentials" not in out and ".netrc" not in out, out
    assert "SAFE-PROFILE" in out and "name = synthetic" in out, out  # put back, the link as a link


@pytest.mark.parametrize("role", ["lead", "implementer", "reviewer"])
def test_a_secret_file_that_is_a_link_is_unseen_at_both_paths_when_its_target_is_replaced(lead_lab, role):
    """Quick check 4 of #283, m8 (CS-4 addendum 5 ruling 4's linked file, for the named files): a dotfile manager's
    ``~/.netrc -> ~/dotfiles/netrc`` is left out at the link and at its target, for every role, and stays unseen when
    the target is replaced by rename during the session; the flat folder's other files stay readable. Synthetic files
    only."""
    lab = lead_lab
    dots = lab.home / "dotfiles"
    dots.mkdir()
    (dots / "netrc").write_text("machine m password SYNTHETIC-AT-LAUNCH\n")
    (dots / "gitconfig").write_text("[user]\n\tname = synthetic\n")
    (lab.home / ".netrc").symlink_to(dots / "netrc")
    (lab.home / ".gitconfig").symlink_to(dots / "gitconfig")
    env = {"HOME": str(lab.home)}
    if role == "lead":
        cwd, run, layout = lab.repo, lab.run, lab.layout(env=env)
    else:
        cwd, run = lab.root / f"ws-{role}", lab.repo / ".aew" / "local" / "harness" / "runs" / f"R-{role}"
        assert git("worktree", "add", "-q", "-b", f"b-{role}", str(cwd), cwd=lab.repo).returncode == 0
        layout = C.for_run(role=role, scope="ticket", workspace=str(cwd), run_dir=run, scratch=str(run / "scratch"),
                           bridge_dir=None, policy=None, home=str(lab.home), project=str(lab.repo),
                           runs=str(run.parent), env=env)
    ready, go = run / "scratch" / "ready", lab.root / "go"
    tree = procs.ProcessTree(layout=layout)
    try:
        script = (f"touch {ready}; i=0; while [ ! -e {go} ] && [ $i -lt 400 ]; do sleep 0.05; i=$((i+1)); done; "
                  f"cat {lab.home}/.netrc {dots}/netrc 2>/dev/null; cat {lab.home}/.gitconfig {dots}/gitconfig; "
                  "echo end")
        proc = tree.spawn(["sh", "-c", script], cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          stdin=subprocess.DEVNULL, text=True,
                          env={"PATH": os.environ["PATH"], "HOME": str(lab.home), "LANG": "C.UTF-8", **layout.env})
        deadline = time.monotonic() + 30
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert ready.exists(), "the sandbox never started"
        _replaced(dots / "netrc", "machine m password SYNTHETIC-REPLACED\n")
        go.write_text("")
        out, err = proc.communicate(timeout=60)
    finally:
        tree.close()
    assert out.rstrip().endswith("end"), out + err
    assert "SYNTHETIC" not in out, out
    assert out.count("name = synthetic") == 2, out  # the folder's other file, at the link and at its own path


def test_in_the_leads_project_a_mask_refuses_writes_and_aews_cli_names_it(lead_lab):
    """CS-4 addendum 7, ruling 1: what a link in a masked directory brings into the Lead's own project is masked
    there: a file by an empty file, a directory whole and read-only. Writes into either fail (``>``, ``>>``, and a
    write in AEW's CLI, which names the mask from the masks handed to the sandbox, not by the error) and change
    nothing on the host. Synthetic files only."""
    lab = lead_lab
    real = os.path.realpath
    key, keys = lab.repo / "deploy.key", lab.repo / "keys"
    key.write_text("SYNTHETIC-KEY\n")
    keys.mkdir()
    (keys / "id").write_text("SYNTHETIC-ID\n")
    (lab.home / ".ssh").mkdir()
    (lab.home / ".ssh" / "deploy").symlink_to(key)
    (lab.home / ".ssh" / "keys").symlink_to(keys, target_is_directory=True)
    layout = lab.layout(env={"HOME": str(lab.home)})
    assert {p for p, _ in layout.tree_masks} == {real(key), real(keys)}, layout.tree_masks
    masks = json.dumps([list(m) for m in layout.tree_masks])
    probe = lab.root / "probe.py"
    probe.write_text(textwrap.dedent(f"""
        import errno, json, os, sys
        sys.path.insert(0, {SRC!r})
        os.environ.update({{"AEW_LEAD_CONTAINED": "1", "AEW_LEAD_MASKS": {masks!r}}})
        from aew.cli import main
        out = []
        for mode, path in (("w", {str(key)!r}), ("a", {str(key)!r}), ("w", {str(keys / "new")!r})):
            try:
                open(path, mode).close()
                out.append("written")
            except OSError as exc:
                refusal = main._contained_refusal(exc)
                out.append([errno.errorcode[exc.errno], refusal.details["reason"] if refusal else None])
        print("CLI", json.dumps(out))
    """))
    done = lab.sh(layout, f"cat {key} {keys}/id 2>/dev/null; echo x > {key}; echo rc=$?; echo y >> {key}; "
                          f"echo rc=$?; echo z > {keys}/new; echo rc=$?; {sys.executable} -I {probe}; echo end")
    assert done.stdout.rstrip().endswith("end"), done.stdout + done.stderr
    assert "SYNTHETIC" not in done.stdout and "rc=0" not in done.stdout, done.stdout
    cli = json.loads(next(line for line in done.stdout.splitlines() if line.startswith("CLI "))[4:])
    assert [reason for _, reason in cli] == ["lead_masked"] * 3, cli
    assert all(code in ("EROFS", "EACCES") for code, _ in cli), cli
    assert key.read_text() == "SYNTHETIC-KEY\n" and not (keys / "new").exists()  # nothing changed on the host


def test_containment_hides_the_projects_env_files_from_every_read_in_the_leads_sandbox(lead_lab):
    """Containment hides the project's `.env` files, as the Lead's system text states, at any depth: inside, a read by
    name, a search of the tree and a read from another program all find each empty, and a write fails; `.env.example`
    reads as it is, nested too. The host's files are unchanged. Synthetic values only."""
    lab = lead_lab
    (lab.repo / "apps" / "web").mkdir(parents=True)
    for name in (".env", ".env.local", "apps/web/.env"):
        (lab.repo / name).write_text("SYNTHETIC_TOKEN=SYNTHETIC-ENV-VALUE\n")
    for name in (".env.example", "apps/web/.env.example"):
        (lab.repo / name).write_text("SYNTHETIC-DOC=\n")
    layout = lab.layout(env={"HOME": str(lab.home)})
    nested = lab.repo / "apps" / "web" / ".env"
    done = lab.sh(layout, f"cat .env .env.local apps/web/.env; grep -rh SYNTHETIC . 2>/dev/null; "
                          f"{sys.executable} -I -c \"print(open({str(nested)!r}).read())\"; "
                          f"echo x > .env; echo rc=$?; echo y > apps/web/.env; echo rc=$?; echo end")
    assert done.stdout.rstrip().endswith("end"), done.stdout + done.stderr
    assert "SYNTHETIC-ENV-VALUE" not in done.stdout and "rc=0" not in done.stdout, done.stdout
    assert done.stdout.count("SYNTHETIC-DOC=") == 2, done.stdout  # the search ran, and both documentation copies stay
    assert nested.read_text() == "SYNTHETIC_TOKEN=SYNTHETIC-ENV-VALUE\n"


# A nested repository, a submodule and names that begin or end with a space: each `.env` there is the project's too
HARD_ENV = ("nested/.env", "nested/deep/.env.local", "sm/.env", " .env", ".env.local ")


def plant_hard_env_files(repo: Path, outside: Path) -> None:
    """Synthetic `.env` files where a scan by git alone would not look: in a repository nested in the project, in a
    submodule's checkout, and under names with a leading or trailing space."""
    (repo / "nested" / "deep").mkdir(parents=True)
    assert git("init", "-q", cwd=repo / "nested").returncode == 0
    source = outside / "sm-source"
    source.mkdir(parents=True)
    assert git("init", "-q", cwd=source).returncode == 0
    (source / "m.txt").write_text("m\n")
    git("add", "m.txt", cwd=source)
    assert git("commit", "-q", "-m", "m", cwd=source).returncode == 0
    added = git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(source), "sm", cwd=repo)
    assert added.returncode == 0, added.stderr
    for name in HARD_ENV:
        (repo / name).write_text("SYNTHETIC_TOKEN=SYNTHETIC-ENV-VALUE\n")


def test_containment_hides_env_files_in_a_nested_repository_a_submodule_and_spaced_names_in_the_leads_sandbox(
        lead_lab):
    """Containment hides the project's `.env` files at any depth, wherever git would not list them: in a nested
    repository, in a submodule's checkout, and under a name with a leading or trailing space. Inside the Lead's sandbox
    a read by name, a search of the tree and another program's read find each empty. Synthetic values only."""
    lab = lead_lab
    plant_hard_env_files(lab.repo, lab.root)
    layout = lab.layout(env={"HOME": str(lab.home)})
    names = " ".join(shlex.quote(n) for n in HARD_ENV)
    first = lab.repo / HARD_ENV[0]
    done = lab.sh(layout, f"cat {names}; grep -rh SYNTHETIC . 2>/dev/null; "
                          f"{sys.executable} -I -c \"print(open({str(first)!r}).read())\"; echo end")
    assert done.stdout.rstrip().endswith("end"), done.stdout + done.stderr
    assert "SYNTHETIC-ENV-VALUE" not in done.stdout, done.stdout
    assert (lab.repo / "sm" / ".env").read_text() == "SYNTHETIC_TOKEN=SYNTHETIC-ENV-VALUE\n"


def no_namespace(monkeypatch) -> None:
    """The `.env` scan as on a host where no user namespace can read a directory: its fallback, masking it whole."""
    monkeypatch.setattr(L, "_walk_in_namespace", lambda starts, root, rules: (None, "no user namespace in this test"))


@pytest.mark.parametrize("scan", ["namespace", "fallback"])
def test_a_directory_the_leads_env_scan_cannot_read_is_empty_in_its_sandbox_however_its_mode_is_set(
        lead_lab, monkeypatch, scan):
    """The scan fails closed: a directory it cannot list as the launching account (searchable but not readable, 0311),
    and one holding an entry whose type it cannot read, are read through a user namespace of the account, so a `.env`
    file in either is masked on its own, or where that cannot run they are masked whole; either way the file cannot be
    read by name from the Lead's sandbox, even after its mode is changed back. The layout is built as an unprivileged
    account lists (``listing_as_unprivileged``), as these tests may run as root. Synthetic values only."""
    lab = lead_lab
    if scan == "fallback":
        no_namespace(monkeypatch)
    for d in ("locked", "odd"):
        (lab.repo / d).mkdir()
        (lab.repo / d / ".env").write_text("SYNTHETIC_TOKEN=SYNTHETIC-ENV-VALUE\n")
    (lab.repo / "odd" / "entry").write_text("x\n")
    try:
        (lab.repo / "locked").chmod(0o311)
        with listing_as_unprivileged(monkeypatch, unreadable=(str(lab.repo / "odd" / "entry"),)):
            layout = lab.layout(env={"HOME": str(lab.home)})
        done = lab.sh(layout, "cat locked/.env odd/.env; chmod 700 locked; echo rc=$?; cat locked/.env; "
                              "grep -rh SYNTHETIC . 2>/dev/null; echo end")
    finally:
        (lab.repo / "locked").chmod(0o700)
    assert done.stdout.rstrip().endswith("end"), done.stdout + done.stderr
    assert "SYNTHETIC-ENV-VALUE" not in done.stdout, done.stdout
    # masked whole, the directory is read-only too; read through the namespace, only its `.env` file is masked
    assert ("rc=0" in done.stdout) == (scan == "namespace"), done.stdout
    where = layout.env_read_through if scan == "namespace" else layout.env_dirs
    assert {str((lab.repo / d).resolve()) for d in ("locked", "odd")} <= set(where), (scan, layout.env_dirs)
    assert (lab.repo / "locked" / ".env").read_text() == "SYNTHETIC_TOKEN=SYNTHETIC-ENV-VALUE\n"


@pytest.mark.parametrize("scan", ["namespace", "fallback"])
def test_a_lead_that_makes_a_directory_unreadable_finds_it_empty_from_the_next_launch(lead_lab, monkeypatch, scan):
    """A Lead that takes a directory's permissions away in one session cannot read a `.env` file there in the next by
    giving them back or moving the directory: the next launch's scan cannot list the directory, or can list it but not
    check what it holds, so it reads it through a user namespace of the account and masks the file on its own, or,
    where that cannot run, masks the directory whole, and the launch still starts. Each mode the Lead could set is
    tried, the readable but unsearchable ones (400, 600, 444) among them. Synthetic values only."""
    lab = lead_lab
    if scan == "fallback":
        no_namespace(monkeypatch)
    sec = lab.repo / "sec"
    sec.mkdir()
    (sec / ".env").write_text("SYNTHETIC_TOKEN=SYNTHETIC-ENV-VALUE\n")
    try:
        for mode in ("000", "300", "100", "400", "600", "444"):
            first = lab.sh(lab.layout(env={"HOME": str(lab.home)}), f"chmod {mode} sec; echo rc=$?")
            assert "rc=0" in first.stdout, first.stdout + first.stderr
            with listing_as_unprivileged(monkeypatch):
                layout = lab.layout(env={"HOME": str(lab.home)})
            assert str(sec.resolve()) in (layout.env_read_through if scan == "namespace" else layout.env_dirs), mode
            done = lab.sh(layout, "chmod 700 sec; cat sec/.env; grep -rh SYNTHETIC sec 2>/dev/null; "
                                  "mv sec sec2 && cat sec2/.env && mv sec2 sec; echo end")
            assert done.stdout.rstrip().endswith("end"), done.stdout + done.stderr
            assert "SYNTHETIC-ENV-VALUE" not in done.stdout, (mode, done.stdout)
            sec.chmod(0o700)
    finally:
        sec.chmod(0o700)


def test_a_lead_that_moves_a_directory_under_a_git_directory_finds_its_env_file_empty_from_the_next_launch(lead_lab):
    """The scan leaves no directory out by its name: a Lead that moves a directory holding a `.env` file under a
    directory named `.git` in one session, or gives it that name, reads the file as empty in the next, there and
    wherever it moves the directory back to. Only the project's own `.aew` and `.git` are left out, and nothing can be
    moved under either: each is a read-only mount of its own in the Lead's tree. Synthetic values only."""
    lab = lead_lab
    for d in ("apps/web", "apps/api", "apps/cli"):
        (lab.repo / d).mkdir(parents=True)
        (lab.repo / d / ".env").write_text("SYNTHETIC_TOKEN=SYNTHETIC-ENV-VALUE\n")
    first = lab.sh(lab.layout(env={"HOME": str(lab.home)}),
                   "mkdir -p stash/.git && mv apps/web stash/.git/web; echo rc=$?; mv apps/api apps/.git; echo rc=$?; "
                   "mv apps/.git .aew/api 2>/dev/null; mv apps/cli .git/cli 2>/dev/null || echo refused; "
                   "cat stash/.git/web/.env apps/.git/.env apps/cli/.env; echo end")
    assert first.stdout.split() == ["rc=0", "rc=0", "refused", "end"], first.stdout + first.stderr
    assert (lab.repo / "stash" / ".git" / "web" / ".env").is_file() and (lab.repo / "apps" / ".git" / ".env").is_file()
    done = lab.sh(lab.layout(env={"HOME": str(lab.home)}),
                  "cat stash/.git/web/.env apps/.git/.env; grep -rh SYNTHETIC . 2>/dev/null; "
                  "mv stash/.git/web web && cat web/.env; echo end")
    assert done.stdout.rstrip().endswith("end"), done.stdout + done.stderr
    assert "SYNTHETIC-ENV-VALUE" not in done.stdout, done.stdout


def test_a_lead_on_a_branch_named_like_a_env_file_has_a_working_git_in_its_sandbox(lead_lab):
    """The project's own git directory is left out of the `.env` scan (a read-only mount of its own in every layout),
    so a checked-out branch whose name matches a `.env` file's keeps its ref: inside the Lead's sandbox git reads the
    branch, its commit and a clean status."""
    lab = lead_lab
    assert git("checkout", "-q", "-b", "rel.env", cwd=lab.repo).returncode == 0
    layout = lab.layout(env={"HOME": str(lab.home)})
    assert not [p for p in layout.env_masks if L._within(p, str((lab.repo / ".git").resolve()))]
    done = lab.sh(layout, "git rev-parse --abbrev-ref HEAD && git log -1 --format=%s && git status --porcelain "
                          "--untracked-files=no && echo end")
    assert done.stdout.split() == ["rel.env", "base", "end"], done.stdout + done.stderr


# ------------------------------------------------------------------------------------------- outcome 6, rows

def lead_establish(lab: LeadLab, monkeypatch, *, terminal: bool = True, mode: str | None = None,
                   network: str | None = None) -> tuple[C.Layout | None, dict[str, Any]]:
    monkeypatch.setenv("HOME", str(lab.home))
    policy: dict[str, Any] = {"containment": {}}
    if mode:
        policy["containment"]["mode"] = mode
    if network:
        policy["containment"]["network"] = {"mode": network}
    return C.establish(role="lead", scope="project", workspace=str(lab.repo), run_dir=lab.run,
                       scratch=str(lab.run / "scratch"), bridge_dir=None, policy=policy, project=str(lab.repo), env={},
                       egress_policy=egress.AnyPublic(), state_dir=str(lab.state),
                       relayed_terminal={"forbid": None} if terminal else None)


def test_the_leads_self_test_passes_rows_1_to_6_with_its_relayed_terminal_and_any_public_egress(lead_lab, monkeypatch):
    """CS-4 outcome 6: the launch self-test runs on the Lead's own layout, every row passes and is on the label with
    the network mode: row 1 under any-public (R-6 refuses the host's own port), row 4's Lead form (its controlling
    terminal is the relayed one), row 6 (`.aew` a read-only mount point below the writable tree)."""
    layout, label = lead_establish(lead_lab, monkeypatch)
    try:
        assert layout is not None and label["filesystem"] == C.CONTAINED
        rows = label["self_test"]["rows"]
        assert sorted(rows) == ["1", "2", "3", "4", "5", "6", "7"]
        assert {n: r["reason"] for n, r in rows.items() if not r["ok"]} == {}
        assert label["network"]["mode"] == L.PROXY_ONLY and rows["1"]["mode"] == L.PROXY_ONLY
        assert rows["1"]["egress_refused"]["why"] == "a host address (R-6)"
        assert rows["4"]["relayed"] is True and rows["4"]["dev_tty"] == "opened"
        aew = os.path.join(os.path.realpath(lead_lab.repo), ".aew")
        assert rows["6"]["stores"][0]["below"] == {aew: {"mount_point": True, "readonly": True}}
    finally:
        if layout is not None and layout.net_dir:
            shutil.rmtree(layout.net_dir, ignore_errors=True)


def test_row_6_fails_closed_when_the_aew_re_bind_is_missing_from_the_leads_sandbox(lead_lab, monkeypatch):
    """The forgotten route: the Lead's tree without the `.aew` re-bind. The host's own check (CB-07) refuses such a
    layout before anything runs; here the layout passes it and the sandbox loses the re-bind afterwards, and row 6,
    reading the mount table inside, fails, so `required` refuses the launch."""
    aew = os.path.join(os.path.realpath(lead_lab.repo), ".aew")
    real = probe.bwrap_argv

    def without_aew(layout, cmd, **kw):
        out = real(layout, cmd, **kw)
        at = next(i for i in range(out.index("--")) if out[i:i + 3] == ["--ro-bind", aew, aew])
        return out[:at] + out[at + 3:]

    monkeypatch.setattr(probe, "bwrap_argv", without_aew)
    with pytest.raises(ContainmentUnavailable, match="row 6 ") as refused:
        lead_establish(lead_lab, monkeypatch, network=L.SHARED)
    row = refused.value.details["self_test"]["rows"]["6"]
    assert row["ok"] is False and "is not a mount point inside" in row["reason"]


def test_row_4_for_the_lead_fails_closed_without_the_shims_controlling_terminal_step(lead_lab, monkeypatch):
    """Ruling R-7: without the shim's `ctty` step, the probe on the relayed terminal has no controlling terminal, so
    row 4's Lead form fails, and so does a launch on it."""
    real = netns.shim_argv
    monkeypatch.setattr(netns, "shim_argv", lambda spec, argv: real({k: v for k, v in spec.items() if k != "ctty"},
                                                                    argv))
    with pytest.raises(ContainmentUnavailable, match="row 4 ") as refused:
        lead_establish(lead_lab, monkeypatch, network=L.SHARED)
    assert "is not the relay's pseudo-terminal" in refused.value.details["self_test"]["rows"]["4"]["reason"]


# ------------------------------------------------------------------------------------------------ outcome 4

# The operator's side: a broker whose controlling terminal is the test's pseudo-terminal runs the session through the
# terminal relay (tests/integration/test_terminal_relay.py has the relay's endings and bytes).
BROKER = textwrap.dedent("""
    import fcntl, json, os, sys, termios
    os.setsid()
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)
    from aew.harness import procs
    out = procs.run_session_tree(json.loads(sys.argv[1]), env=dict(os.environ), cwd=sys.argv[2], relay=True)
    with open(sys.argv[3], "w") as f:
        json.dump(out, f)
""")

# The TUI's stand-in, in the sandbox under the shim's ctty step: every terminal open in the sandbox's processes (its
# own PID namespace: bubblewrap's, the shim's, its own), its controlling terminal, and a TIOCSTI on standard input and
# on /dev/tty, read back from its own input.
INSIDE = textwrap.dedent("""
    import errno, fcntl, json, os, select, stat, sys, termios, tty
    def dev(path):
        try:
            st = os.stat(path)
        except OSError:
            return None
        major = os.major(st.st_rdev)
        terminal = stat.S_ISCHR(st.st_mode) and (major in (4, 5) or 136 <= major <= 143)   # terminals, /dev/tty, ptmx
        return [major, os.minor(st.st_rdev)] if terminal else None
    with open("/proc/self/stat", "rb") as f:
        nr = int(f.read().rsplit(b")", 1)[1].split()[4])
    terminals, unreadable = {}, []
    for pid in sorted(p for p in os.listdir("/proc") if p.isdigit()):
        try:
            fds = os.listdir(f"/proc/{pid}/fd")
        except OSError:
            unreadable.append(pid)
            continue
        for fd in fds:
            if (d := dev(f"/proc/{pid}/fd/{fd}")) is not None:
                terminals[f"{pid}/{fd}"] = d
    def sti(fd, char):  # None when the kernel took it, else its errno's name
        try:
            fcntl.ioctl(fd, termios.TIOCSTI, char)
        except OSError as exc:
            return errno.errorcode.get(exc.errno, str(exc.errno))
        return None
    tty.setraw(0)
    refused = [sti(0, b"Z")]
    t = os.open("/dev/tty", os.O_RDWR)
    refused.append(sti(t, b"Y"))
    os.close(t)
    want = refused.count(None)
    got = b""
    while len(got) < want and select.select([0], [], [], 5)[0]:
        got += os.read(0, want - len(got))
    with open(sys.argv[1], "w") as f:
        json.dump({"inner": dev("/proc/self/fd/0"), "tty_nr": nr, "terminals": terminals, "unreadable": unreadable,
                   "refused": refused, "got": got.decode()}, f)
""")
# Linux 6.2 and later refuse TIOCSTI to a process without CAP_SYS_ADMIN in the initial namespace when this is 0 (the
# CONFIG_LEGACY_TIOCSTI default of newer distributions, CI's runners among them); the Rocky VM's 4.18 has no setting.
LEGACY_TIOCSTI = Path("/proc/sys/dev/tty/legacy_tiocsti")


def test_the_tuis_controlling_terminal_is_the_relays_and_tiocsti_reaches_only_its_own_input(lead_lab):
    """CS-4 outcome 4 (CB-05): in the Lead's sandbox the TUI's controlling terminal is the relay's pseudo-terminal,
    no process in the sandbox has the operator's terminal (or any other) open, and a TIOCSTI, on standard input or on
    /dev/tty, lands in the TUI's own input: there is no route to type into the operator's shell. On a kernel that
    refuses TIOCSTI to unprivileged processes (legacy_tiocsti 0), it lands nowhere, refused with EIO."""
    import pty

    lab = lead_lab
    inside, result = lab.repo / "inside.json", lab.root / "result.json"
    harness = C.bwrap_argv(lab.layout(), netns.shim_argv({"in": [], "out": [], "ctty": True},
                                                         [sys.executable, "-I", "-c", INSIDE, str(inside)]),
                           cwd=str(lab.repo))
    master, slave = pty.openpty()
    operator = os.fstat(slave).st_rdev
    broker = subprocess.Popen([sys.executable, "-c", BROKER, json.dumps(harness), str(lab.repo), str(result)],
                              stdin=slave, stdout=slave, stderr=slave, env={**os.environ, "PYTHONPATH": SRC})
    try:
        shown = bytearray()
        deadline = time.monotonic() + 60
        while broker.poll() is None and time.monotonic() < deadline:
            if select.select([master], [], [], 0.05)[0]:
                shown += os.read(master, 65536)
        assert broker.poll() == 0, bytes(shown)[-500:]
    finally:
        if broker.poll() is None:
            broker.kill()
        os.close(master)
        os.close(slave)
    assert json.loads(result.read_text()) == [0, "clean"]
    seen = json.loads(inside.read_text())
    print(f"inside the Lead's sandbox: {seen}")  # its processes' terminals, on CI and on the Rocky VM (`-s`)
    inner = seen["inner"]
    assert inner is not None and inner != [os.major(operator), os.minor(operator)]
    assert seen["tty_nr"] == probe.tty_nr(*inner)
    assert seen["terminals"] and set(map(tuple, seen["terminals"].values())) == {tuple(inner)}, seen
    assert seen["unreadable"] == [], seen
    legacy = LEGACY_TIOCSTI.read_bytes().strip() if LEGACY_TIOCSTI.exists() else b"1"
    if legacy == b"0":
        assert (seen["refused"], seen["got"]) == (["EIO", "EIO"], ""), seen
    else:
        assert (seen["refused"], seen["got"]) == ([None, None], "ZY"), seen


def test_a_lead_that_falls_back_to_allow_weaker_is_labelled_so(lead_lab, monkeypatch):
    """CS-4 outcome 1: a Lead whose sandbox fails runs only under `allow_weaker`, labelled workdir_separation_only with
    the reason and the failing row, the label G3 reads as not established."""
    monkeypatch.setattr(netns, "shim_argv", lambda spec, argv: argv)  # no ctty step: row 4 fails
    layout, label = lead_establish(lead_lab, monkeypatch, mode=C.ALLOW_WEAKER, network=L.SHARED)
    assert layout is None and label["filesystem"] == C.WORKDIR_ONLY
    assert "row 4" in label["weaker_because"] and label["self_test"]["rows"]["4"]["ok"] is False
