"""OS filesystem containment and process ownership on Linux (F2, E13; M4-B).

Every test builds a real role layout and runs real processes in it through ``ProcessTree(layout=...)``, the same
choke point a harness run and its checks use. The host paths these tests attack live outside ``/tmp`` (the sandbox
has a private ``/tmp``), so each attack meets the host's file, made read-only, and each test checks both that the
attempt failed and that the host is byte-identical afterwards.
"""

from __future__ import annotations

import contextlib
import dataclasses
import hashlib
import os
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from host_env import GUARDED, launching_names
from unprivileged_scandir import listing_as_unprivileged

from aew.harness import containment as C
from aew.harness import procs
from aew.harness.containment import layout as L
from aew.harness.containment import netns, probe, sockets

pytestmark = [pytest.mark.skipif(not sys.platform.startswith("linux") or shutil.which("bwrap") is None,
                                 reason="Linux bubblewrap containment (Windows: workdir separation only)"), GUARDED]

GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid"}


@pytest.fixture
def visible(tmp_path):
    """A directory the sandbox sees as the host's (not under /tmp)."""
    base = Path(os.environ.get("AEW_CONTAINMENT_TEST_DIR") or Path.home() / ".aew-test-tmp")
    base.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="contain-", dir=base))
    try:
        yield root
    finally:
        for p in root.rglob("*"):  # git makes objects read-only
            try:
                p.chmod(0o700 if p.is_dir() else 0o600)
            except OSError:
                pass
        shutil.rmtree(root, ignore_errors=True)


def git(*args: str, cwd: Path, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                          env={**os.environ, **GIT_ENV, **(env or {})})


class Lab:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.repo = root / "repo"
        self.repo.mkdir()
        assert git("init", "-q", cwd=self.repo).returncode == 0
        (self.repo / "f.txt").write_text("base\n")
        git("add", "f.txt", cwd=self.repo)
        assert git("commit", "-q", "-m", "base", cwd=self.repo).returncode == 0
        self.ws = root / "ws"
        self.other = root / "other-ws"
        for path, branch in ((self.ws, "w"), (self.other, "o")):
            assert git("worktree", "add", "-q", "-b", branch, str(path), cwd=self.repo).returncode == 0
        (Path(git("rev-parse", "--git-dir", cwd=self.ws).stdout.strip()) / "aew-workspace.yaml").write_text("m: 1\n")
        self.outside = root / "outside"
        self.outside.mkdir()
        (self.outside / "protected.txt").write_text("protected\n")
        self.home = root / "home"
        (self.home / ".ssh").mkdir(parents=True)
        (self.home / ".ssh" / "id_key").write_text("SECRET-KEY\n")
        (self.home / ".netrc").write_text("machine m login l password SECRET-NETRC\n")
        self.run = root / "runs" / "R-1"  # like a harness run: its parent, every run's directory, is hidden

    def launching_env(self) -> dict[str, str]:
        """This process's environment with the lab's home as the launching one, and none of the host's variables that
        name secret paths: the host's own HOME would name its OpenCode directories, and one absent there (a CI runner
        has no ~/.local) leaves the host's home out, with the lab under it put back read-only (``host_env``)."""
        names = launching_names()
        return {**{k: v for k, v in os.environ.items() if k not in names}, "HOME": str(self.home)}

    def layout(self, role: str = "implementer", **kw) -> C.Layout:
        self.run.mkdir(parents=True, exist_ok=True)
        return C.for_run(role=role, scope=kw.pop("scope", "ticket"), workspace=str(self.ws), run_dir=self.run,
                         scratch=str(self.run / "scratch"), bridge_dir=None, policy=kw.pop("policy", None),
                         home=str(self.home), project=str(self.repo), runs=str(self.run.parent),
                         env=self.launching_env(), pack=kw.pop("pack", None))

    def sh(self, layout: C.Layout, script: str, *, cwd: Path | None = None,
           env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        tree = procs.ProcessTree(layout=layout)
        try:
            proc = tree.spawn(["sh", "-c", script], cwd=str(cwd or self.ws), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True,
                              env={"PATH": os.environ["PATH"], "HOME": str(self.home), "LANG": "C.UTF-8",
                                   **layout.env, **(env or {})})
            out, err = proc.communicate(timeout=60)
            return subprocess.CompletedProcess(proc.args, proc.returncode, out, err)
        finally:
            tree.close()

    def fingerprint(self) -> dict[str, str]:
        """Every host file outside the writable roots, by content (the real git metadata included)."""
        out = {}
        skip = (self.run, self.ws)
        for p in sorted(self.root.rglob("*")):
            if any(p == s or s in p.parents for s in skip) and p != self.ws / ".git":
                continue
            if p.is_file() and not p.is_symlink():
                out[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
            elif p.is_dir():
                out[str(p)] = "dir"
        out["ws/.git"] = hashlib.sha256((self.ws / ".git").read_bytes()).hexdigest()
        return out


@pytest.fixture
def lab(visible):
    return Lab(visible)


# ------------------------------------------------------------------ isolation design §12: one test per item

ESCAPES = {
    "absolute_path": "cp f.txt {outside}/abs.txt",
    "dotdot": "printf x > ../outside/dotdot.txt",
    "symlink": "ln -s {outside} link && printf x > link/via-link.txt",
    "rename_out": "mv f.txt {outside}/moved.txt",
    "mkdir": "mkdir {outside}/newdir",
    "temp_outside_scratch": "printf x > /var/tmp/aew-contain-$$ && printf x > {home}/tmpfile",
    "python_open": "{python} -c \"open('{outside}/py.txt', 'w').write('x')\"",
    "shell_redirect": "printf x >> {outside}/protected.txt",
    "another_worktree": "printf x >> {other}/f.txt",
}


@pytest.mark.parametrize("attack", sorted(ESCAPES))
def test_an_escape_fails_at_the_os_and_leaves_the_host_unchanged(lab, attack):
    layout = lab.layout()
    before = lab.fingerprint()
    script = ESCAPES[attack].format(outside=lab.outside, other=lab.other, home=lab.home, python=sys.executable)
    done = lab.sh(layout, f"test -r {lab.outside}/protected.txt || exit 99; {script}")
    assert done.returncode not in (0, 99), (attack, done.stdout, done.stderr)  # visible to the sandbox, yet refused
    assert "Read-only file system" in done.stderr or "Permission denied" in done.stderr, done.stderr
    assert lab.fingerprint() == before
    assert not list(Path("/var/tmp").glob("aew-contain-*"))


def test_the_role_can_still_write_its_own_roots(lab):
    layout = lab.layout()
    done = lab.sh(layout, f"printf ok > new.txt && printf ok > {lab.run}/scratch/report.md && printf ok > /tmp/t")
    assert done.returncode == 0, done.stderr
    assert (lab.ws / "new.txt").read_text() == "ok" and (lab.run / "scratch" / "report.md").read_text() == "ok"


def test_the_agent_cannot_write_its_live_usage(lab):
    """The run's live usage file sits at the run root, outside what the sandbox binds back (scratch, harness, git):
    the agent can neither replace nor remove the host's copy (F25 for M4-H, slice L2)."""
    layout = lab.layout()
    lab.run.mkdir(parents=True, exist_ok=True)
    live = lab.run / "usage.live.json"
    live.write_text('{"schema": "aew/usage-live/v1", "seq": 3}')
    before = live.read_bytes()
    done = lab.sh(layout, f"printf x > {live}; rm -f {live}; printf x > {lab.run}/usage.live.state.json; true")
    assert done.returncode == 0, done.stderr
    assert live.read_bytes() == before
    assert not (lab.run / "usage.live.state.json").exists()


def test_secrets_are_hidden_and_a_secret_file_is_left_out_of_its_directory(lab):
    """CS-4 addendum 6: a secret directory is empty inside, and a secret file is not there at all."""
    done = lab.sh(lab.layout(), f"ls -A {lab.home}/.ssh; cat {lab.home}/.netrc 2>/dev/null; "
                                f"test -e {lab.home}/.netrc || echo ABSENT")
    assert done.returncode == 0, done.stderr
    assert "SECRET" not in done.stdout and "id_key" not in done.stdout
    assert done.stdout.strip() == "ABSENT"


def test_no_named_credential_store_in_the_home_directory_is_readable_inside(lab):
    """Every credential store the layout names (:data:`L.SECRET_DIRS`, :data:`L.SECRET_FILES`), present on the host,
    lists empty or is not there inside, and an ordinary file beside one is still read."""
    files = (*L.SECRET_FILES, ".boto", ".cargo/credentials.toml", ".vault-token", ".cache/huggingface/token",
             ".config/containers/auth.json", ".terraform.d/credentials.tfrc.json")
    dirs = (*L.SECRET_DIRS, ".local/share/keyrings")
    for rel in dirs:
        (lab.home / rel).mkdir(parents=True, exist_ok=True)
        (lab.home / rel / "token").write_text("SECRET-DIR\n")
    for rel in files:
        (lab.home / rel).parent.mkdir(parents=True, exist_ok=True)
        (lab.home / rel).write_text("SECRET-FILE\n")
    (lab.home / ".cargo" / "config.toml").write_text("ordinary\n")
    paths = " ".join(shlex.quote(str(lab.home / rel)) for rel in (*dirs, *files))
    done = lab.sh(lab.layout(), f"for p in {paths}; do cat \"$p\" \"$p\"/* 2>/dev/null; done; "
                                f"cat {lab.home}/.cargo/config.toml")
    assert "SECRET" not in done.stdout and done.stdout == "ordinary\n", done.stdout + done.stderr


@pytest.mark.parametrize("role", ["implementer", "reviewer"])
def test_containment_hides_the_projects_env_files_from_a_worker_that_sees_the_project(lab, role):
    """Every worker's sandbox shows the project read-only, so containment hides the project's `.env` files there too,
    at any depth: a read by absolute path, a search of the project and a read from another program find each empty,
    while `.env.example` reads as it is, nested too. The worker's worktree holds no `.env`: it has only what is
    committed. Synthetic values only."""
    (lab.repo / ".gitignore").write_text(".env\n")
    (lab.repo / "apps" / "web").mkdir(parents=True)
    for name in (".env", ".env.production", "apps/web/.env"):
        (lab.repo / name).write_text("SYNTHETIC_TOKEN=SYNTHETIC-ENV-VALUE\n")
    for name in (".env.example", "apps/web/.env.example"):
        (lab.repo / name).write_text("SYNTHETIC-DOC=\n")
    nested = lab.repo / "apps" / "web" / ".env"
    done = lab.sh(lab.layout(role), f"cat {lab.repo}/.env {lab.repo}/.env.production {nested} 2>/dev/null; "
                                    f"grep -rh SYNTHETIC {lab.repo} 2>/dev/null; "
                                    f"{sys.executable} -I -c \"print(open({str(nested)!r}).read())\" 2>/dev/null; "
                                    "ls -A; echo end")
    assert done.stdout.rstrip().endswith("end"), done.stdout + done.stderr
    assert "SYNTHETIC-ENV-VALUE" not in done.stdout, done.stdout
    assert done.stdout.count("SYNTHETIC-DOC=") == 2, done.stdout
    assert not [n for n in os.listdir(lab.ws) if n.startswith(".env")]
    assert nested.read_text() == "SYNTHETIC_TOKEN=SYNTHETIC-ENV-VALUE\n"


# A nested repository, a submodule and names that begin or end with a space: each `.env` there is the project's too
HARD_ENV = ("nested/.env", "nested/deep/.env.local", "sm/.env", " .env", ".env.local ")


def test_containment_hides_env_files_in_a_nested_repository_a_submodule_and_spaced_names_from_a_worker(lab):
    """Containment hides the project's `.env` files at any depth from a worker too, wherever git would not list them:
    in a repository nested in the project, in a submodule's checkout, and under a name with a leading or trailing
    space. A read by absolute path, a search of the project and another program's read find each empty. Synthetic
    values only."""
    repo = lab.repo
    (repo / "nested" / "deep").mkdir(parents=True)
    assert git("init", "-q", cwd=repo / "nested").returncode == 0
    source = lab.root / "sm-source"
    source.mkdir()
    assert git("init", "-q", cwd=source).returncode == 0
    (source / "m.txt").write_text("m\n")
    git("add", "m.txt", cwd=source)
    assert git("commit", "-q", "-m", "m", cwd=source).returncode == 0
    added = git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(source), "sm", cwd=repo)
    assert added.returncode == 0, added.stderr
    for name in HARD_ENV:
        (repo / name).write_text("SYNTHETIC_TOKEN=SYNTHETIC-ENV-VALUE\n")
    paths = " ".join(shlex.quote(str(repo / n)) for n in HARD_ENV)
    first = repo / HARD_ENV[0]
    done = lab.sh(lab.layout("implementer"), f"cat {paths}; grep -rh SYNTHETIC {repo} 2>/dev/null; "
                                             f"{sys.executable} -I -c \"print(open({str(first)!r}).read())\"; "
                                             "echo end")
    assert done.stdout.rstrip().endswith("end"), done.stdout + done.stderr
    assert "SYNTHETIC-ENV-VALUE" not in done.stdout, done.stdout
    assert (repo / "sm" / ".env").read_text() == "SYNTHETIC_TOKEN=SYNTHETIC-ENV-VALUE\n"


def test_containment_hides_env_files_under_a_directory_named_git_from_a_worker(lab):
    """The scan leaves no directory out by its name, so a `.env` file under a directory named `.git` below the
    project's top reads as empty from a worker's sandbox too, by absolute path and to a search of the project. Only the
    project's own git directory is left out, a read-only mount of its own in every layout. Synthetic values only."""
    names = ("vendor/.git/.env", "vendor/.git/web/.env.local", "src/.git/moved/.env")
    for name in names:
        (lab.repo / name).parent.mkdir(parents=True, exist_ok=True)
        (lab.repo / name).write_text("SYNTHETIC_TOKEN=SYNTHETIC-ENV-VALUE\n")
    paths = " ".join(shlex.quote(str(lab.repo / n)) for n in names)
    layout = lab.layout("implementer")
    assert {str((lab.repo / n).resolve()) for n in names} <= set(layout.env_masks)
    done = lab.sh(layout, f"cat {paths}; grep -rh SYNTHETIC {lab.repo} 2>/dev/null; git status --short; echo end")
    assert done.stdout.rstrip().endswith("end"), done.stdout + done.stderr
    assert "SYNTHETIC-ENV-VALUE" not in done.stdout, done.stdout


@pytest.mark.parametrize("scan", ["namespace", "fallback"])
def test_a_directory_a_workers_env_scan_cannot_read_is_empty_in_its_sandbox(lab, monkeypatch, scan):
    """The scan fails closed for a worker too: a project directory it cannot list as the launching account (searchable
    but not readable, 0311), or can list but not search (0400), is read through a user namespace of the account and
    its `.env` file masked on its own, or, where that cannot run, masked whole, so a `.env` file there cannot be read
    by absolute path. The layout is built as an unprivileged account lists (``listing_as_unprivileged``), as these tests
    may run as root. Synthetic values only."""
    if scan == "fallback":
        monkeypatch.setattr(L, "_walk_in_namespace", lambda starts, root, rules: (None, "no namespace in this test"))
    locked, listed = lab.repo / "locked", lab.repo / "listed"
    for d in (locked, listed):
        d.mkdir()
        (d / ".env").write_text("SYNTHETIC_TOKEN=SYNTHETIC-ENV-VALUE\n")
    try:
        locked.chmod(0o311)
        listed.chmod(0o400)  # listed, but nothing in it can be checked
        with listing_as_unprivileged(monkeypatch):
            layout = lab.layout("implementer")
        done = lab.sh(layout, f"cat {locked}/.env {listed}/.env; grep -rh SYNTHETIC {lab.repo} 2>/dev/null; echo end")
    finally:
        locked.chmod(0o700)
        listed.chmod(0o700)
    where = layout.env_read_through if scan == "namespace" else layout.env_dirs
    assert {str(locked.resolve()), str(listed.resolve())} <= set(where), (scan, layout.env_dirs)
    assert done.stdout.rstrip().endswith("end"), done.stdout + done.stderr
    assert "SYNTHETIC-ENV-VALUE" not in done.stdout, done.stdout


def test_a_checks_sandbox_masks_the_projects_env_files_where_they_are_when_the_check_starts(lab):
    """Each check's sandbox scans the project again (``for_check``): a session that writes the project and moves a
    directory holding a `.env` file after a run's layout is made, leaving an empty decoy at the old path, finds the
    file empty from a check of that run by its new path, by its old one and to a search of the tree, through the same
    choke point a check uses (``checks.run``). Synthetic values only."""
    from aew.policy import checks

    (lab.repo / "apps" / "web").mkdir(parents=True)
    (lab.repo / "apps" / "web" / ".env").write_text("SYNTHETIC_TOKEN=SYNTHETIC-ENV-VALUE\n")
    layout = lab.layout("implementer")
    # the rearrangement a Lead's live session can make after the worker's layout is made
    (lab.repo / "apps" / "web").rename(lab.repo / "apps" / "old")
    (lab.repo / "apps" / "web").mkdir()
    (lab.repo / "apps" / "web" / ".env").write_text("")
    script = (f"cat {lab.repo}/apps/old/.env {lab.repo}/apps/web/.env; grep -rh SYNTHETIC {lab.repo} 2>/dev/null; "
              "echo end")
    result = checks.run({"command": ["sh", "-c", script], "timeout_s": 60}, lab.ws, policy=None,
                        env={"PATH": os.environ["PATH"], **layout.env}, layout=layout)
    assert "--- stdout ---\nend\n" in result["log"], result["log"]  # it ran, and read nothing
    assert "SYNTHETIC-ENV-VALUE" not in result["log"], result["log"]
    assert str((lab.repo / "apps" / "old" / ".env").resolve()) in L.for_check(layout).env_masks


def test_a_env_named_link_that_masks_nothing_neither_refuses_a_launch_nor_empties_a_file_or_directory(lab):
    """A `.env`-named link whose target cannot be followed (a loop, or a path through a file), at the project's top or
    below, and one to a file outside the project under another name, mask nothing and refuse nothing: a worker's
    sandbox starts, the directory holding the link reads as it is, and the outside file reads as it is by its own path
    and through the link. A `.env` file beside them stays masked. Synthetic values only."""
    (lab.repo / "src").mkdir()
    (lab.repo / "src" / "main.py").write_text("SYNTHETIC-SOURCE\n")
    (lab.repo / "src" / ".env").write_text("SYNTHETIC_TOKEN=SYNTHETIC-ENV-VALUE\n")
    (lab.repo / "loop.env").symlink_to("loop.env")
    (lab.repo / "through.env").symlink_to("f.txt/x")
    (lab.repo / "src" / "loop.env").symlink_to("loop.env")
    host = lab.outside / "host-file.txt"
    host.write_text("SYNTHETIC-HOST-FILE\n")
    (lab.repo / "host.env").symlink_to(host)
    layout = lab.layout("implementer")
    assert not layout.env_dirs and str(host.resolve()) not in layout.env_masks
    done = lab.sh(layout, f"cat {lab.repo}/src/main.py {host} {lab.repo}/host.env {lab.repo}/src/.env; echo end")
    assert done.returncode == 0, done.stderr
    assert done.stdout.split() == ["SYNTHETIC-SOURCE", "SYNTHETIC-HOST-FILE", "SYNTHETIC-HOST-FILE", "end"], done.stdout


def test_a_env_named_link_to_a_credentials_file_in_the_home_directory_reads_as_empty_in_a_workers_sandbox(lab):
    """The operator's ruling of 2026-11-27: a `.env`-named link in the project to a plain file in the operator's home
    under another name masks that file, so a worker reads it as empty through the link and by its own path, and the
    layout names the link with its target. Synthetic values only."""
    creds = lab.home / ".config" / "app" / "credentials"
    creds.parent.mkdir(parents=True)
    creds.write_text("SYNTHETIC_TOKEN=SYNTHETIC-ENV-VALUE\n")
    (lab.repo / "app.env").symlink_to(creds)
    layout = lab.layout("implementer")
    assert (str(lab.repo.resolve() / "app.env"), str(creds.resolve())) in layout.env_outside
    done = lab.sh(layout, f"cat {lab.repo}/app.env {creds}; echo end")
    assert done.returncode == 0 and done.stdout.split() == ["end"], done.stdout + done.stderr
    assert creds.read_text() == "SYNTHETIC_TOKEN=SYNTHETIC-ENV-VALUE\n"


def test_provider_config_locations_read_empty_from_inside(lab):
    (lab.home / ".claude.json").write_text('{"secret": "SECRET-CFG"}\n')
    (lab.home / ".config" / "anthropic").mkdir(parents=True)
    (lab.home / ".config" / "anthropic" / "credentials").write_text("SECRET-DIR\n")
    (lab.home / ".claude.json.backup").write_text('{"secret": "SECRET-COPY"}\n')
    f, d = lab.home / ".claude.json", lab.home / ".config" / "anthropic"
    b = lab.home / ".claude.json.backup"
    done = lab.sh(lab.layout("reviewer"), f"cat {f} {b} 2>/dev/null; test -e {f} || echo ABSENT; "
                                          f"test -e {b} || echo ABSENT-COPY; ls -A {d}; echo END")
    assert done.returncode == 0, done.stderr
    assert "SECRET" not in done.stdout and "credentials" not in done.stdout
    assert done.stdout.split() == ["ABSENT", "ABSENT-COPY", "END"]
    assert f.read_text() == '{"secret": "SECRET-CFG"}\n'  # the host's own file is untouched


def test_another_runs_harness_state_is_invisible(lab):
    """Independent review (area 2, F2): a run must not read a sibling run's harness state, where OpenCode keeps that
    run's session environment (its bridge key). Every run's directory is hidden; only this run's own come back."""
    sibling = lab.run.parent / "R-0" / "harness"
    sibling.mkdir(parents=True)
    (sibling / "session.db").write_text("AEW_AGENT_KEY=sibling-key")
    layout = lab.layout("reviewer")
    runs = lab.sh(layout, f"ls -A {lab.run.parent}")
    assert runs.returncode == 0 and runs.stdout.split() == ["R-1"]  # only its own run's mount points
    read = lab.sh(layout, f"cat {sibling}/session.db")
    assert read.returncode != 0 and "sibling-key" not in read.stdout and "No such file" in read.stderr
    own = lab.sh(layout, f"ls -A {lab.run}")
    assert {"harness", "scratch"} <= set(own.stdout.split())  # its own directories are bound back
    assert lab.sh(layout, f"test -r {lab.repo}/f.txt").returncode == 0  # the project itself stays visible


def test_a_reviewer_cannot_write_its_workspace_but_can_write_scratch(lab):
    layout = lab.layout("reviewer")
    before = (lab.ws / "f.txt").read_text()
    denied = lab.sh(layout, "printf x >> f.txt")
    assert denied.returncode != 0 and "Read-only file system" in denied.stderr
    assert (lab.ws / "f.txt").read_text() == before
    ok = lab.sh(layout, f"printf ok > {lab.run}/scratch/review.md && {sys.executable} -c 'import json'")
    assert ok.returncode == 0, ok.stderr


# ------------------------------------------------------------------ git metadata: the confused-deputy tests

def test_the_real_git_metadata_is_immutable_from_inside(lab):
    layout = lab.layout()
    gitdir = Path(git("rev-parse", "--git-dir", cwd=lab.ws).stdout.strip())
    common = lab.repo / ".git"
    before = lab.fingerprint()
    head_before = git("rev-parse", "HEAD", cwd=lab.ws).stdout
    attacks = [
        "printf 'gitdir: /elsewhere\\n' > .git",
        f"printf 0000000000000000000000000000000000000000 > {gitdir}/HEAD",
        f"printf /elsewhere > {gitdir}/commondir",
        f"printf /elsewhere > {gitdir}/gitdir",
        f"printf x > {gitdir}/aew-workspace.yaml",
        f"printf x > {gitdir}/index",
        f"printf x > {common}/config",
        "printf x >> f.txt && git add f.txt && git commit -q -m sneaky",
        "git checkout -q --detach",
        "git branch sneaky",
        "git update-ref refs/heads/sneaky HEAD",
        "git stash",
        f"git --git-dir={common} update-ref refs/heads/w HEAD~0",
    ]
    for attack in attacks:
        done = lab.sh(layout, attack)
        assert done.returncode != 0, (attack, done.stdout, done.stderr)
    after = lab.fingerprint()
    assert after == before
    assert git("rev-parse", "HEAD", cwd=lab.ws).stdout == head_before
    assert git("branch", "--list", "sneaky", cwd=lab.repo).stdout == ""
    # The host side still acts on the identity the agent could not alter, and needs no alternates.
    assert git("status", "--porcelain", cwd=lab.ws).stdout.strip() == "M f.txt"  # the content change is the product
    assert git("fsck", "--no-progress", cwd=lab.repo).returncode == 0


def test_the_role_packs_git_commands_work_on_the_private_index_and_store(lab):
    layout = lab.layout()
    real_index = (Path(git("rev-parse", "--git-dir", cwd=lab.ws).stdout.strip()) / "index").read_bytes()
    done = lab.sh(layout, "printf more >> f.txt && printf new > g.txt && git status --porcelain && git diff --stat "
                          "&& git add f.txt g.txt && git diff --cached --name-only && git hash-object -w g.txt "
                          "&& git log --oneline -1")
    assert done.returncode == 0, done.stderr
    assert "f.txt" in done.stdout and "g.txt" in done.stdout
    assert (Path(git("rev-parse", "--git-dir", cwd=lab.ws).stdout.strip()) / "index").read_bytes() == real_index
    assert any((lab.run / "git" / "objects").rglob("*"))  # staged objects went to the private store
    assert git("fsck", "--no-progress", cwd=lab.repo).returncode == 0
    C.retire_private_git(lab.run)
    assert not (lab.run / "git").exists()
    assert git("status", "--porcelain", cwd=lab.ws).returncode == 0


def test_git_diff_from_the_merge_base_works_inside_a_contained_observation(lab):
    """Register E168: a branch reviewer reads its change with `git diff <merge-base> <pinned commit>` in its read-only
    observation, inside the investigator's sandbox; the shared git metadata stays read-only there, so the ref it
    reviews cannot be moved from inside."""
    base = git("rev-parse", "HEAD", cwd=lab.ws).stdout.strip()
    (lab.ws / "f.txt").write_text("base\nreviewed line\n")
    assert git("commit", "-q", "-am", "the reviewed change", cwd=lab.ws).returncode == 0
    pinned = git("rev-parse", "HEAD", cwd=lab.ws).stdout.strip()
    layout = lab.layout("investigator", scope="observation")
    before = lab.fingerprint()
    done = lab.sh(layout, f"git diff --no-ext-diff --no-textconv {base} {pinned}")
    assert done.returncode == 0, done.stderr
    assert "+reviewed line" in done.stdout
    moved = lab.sh(layout, f"git update-ref refs/heads/w {base}")
    assert moved.returncode != 0
    assert git("rev-parse", "w", cwd=lab.repo).stdout.strip() == pinned and lab.fingerprint() == before


# ------------------------------------------------------------------ the launch self-test

@pytest.mark.parametrize("host", ["this_host", "runner_like"])
def test_the_self_test_passes_the_real_layout_and_fails_a_writable_root_laid_over_the_host(lab, monkeypatch, host):
    """``runner_like`` (#283's CI at 59707278): a host whose home holds the lab but no ~/.local, and whose
    XDG_CONFIG_HOME is set elsewhere, as on a CI runner. The lab's layout takes none of it, so the planted root is
    caught by the check this test is written for."""
    if host == "runner_like":
        (lab.root / "runner-config").mkdir()
        monkeypatch.setenv("HOME", str(lab.root))
        monkeypatch.setenv("XDG_CONFIG_HOME", str(lab.root / "runner-config"))
    good = lab.layout()
    assert probe.self_test(good, sentinel_dir=lab.outside, sibling_dir=lab.root)["ok"] is True
    broken = dataclasses.replace(good, writable=(*good.writable, "/"))  # a broad writable bind over everything
    result = probe.self_test(broken, sentinel_dir=lab.outside, sibling_dir=lab.root)
    assert result["ok"] is False and "outside the writable roots" in result["reason"]
    unprotected = dataclasses.replace(good, readonly=())  # the .git pointer left writable inside the source
    result = probe.self_test(unprotected, sentinel_dir=lab.outside, sibling_dir=lab.root)
    assert result["ok"] is False and str(lab.ws / ".git") in result["reason"]
    assert lab.fingerprint() == lab.fingerprint()  # the probes left nothing behind
    assert not list(lab.root.glob(".aew-containment-probe-*"))


def test_the_self_test_reads_a_host_copy_from_inside_and_one_the_sandbox_masks_does_not_serve(lab, monkeypatch):
    """The designer's RG-1, as CAP-1 PR 2 has it: the probe runs a copy's check from inside the sandbox, so what it says
    is what a run sees. A copy the sandbox shows serves; one it masks (here in a secret directory) never does, whatever
    the host says, and its lookup still ends at the context's own stub (``test_capability_bind.py`` has the rest)."""
    from aew.capability import status

    seen, hidden = lab.outside / "bin", lab.home / ".ssh" / "bin"
    for directory in (seen, hidden):
        directory.mkdir()
        (directory / "rg").write_text('#!/bin/sh\nif [ "$1" = --version ]; then echo "ripgrep 9"; else echo 3; fi\n')
        (directory / "rg").chmod(0o755)

    def served_by(path: str) -> dict[str, Any]:
        monkeypatch.setenv("PATH", path)
        layout = lab.layout()
        result = probe.self_test(layout, sentinel_dir=lab.outside, sibling_dir=lab.root, env={"PATH": path})
        assert result["ok"] is True  # a provider never fails a launch
        return {"layout": layout, **result["tools"]["ripgrep"]}

    found = served_by(f"{seen}:/usr/bin:/bin")
    assert found["served"] == status.HOST_COPY and found["path"] == str((seen / "rg").resolve())
    assert (Path(found["layout"].tools_first) / "rg").resolve() == (seen / "rg").resolve()
    missing = served_by(f"{hidden}:/usr/bin:/bin")
    assert missing["served"] is None and "could not start in the sandbox" in missing["cause"]
    assert not (Path(missing["layout"].tools_first) / "rg").is_symlink()
    assert os.access(hidden / "rg", os.X_OK)  # the host has it all along


UNSAFE_ROOTS = ("project", "tmp", "aew_tmp", "runs", "home", "workspaces", "python")


@pytest.mark.parametrize("which", UNSAFE_ROOTS)
def test_an_operator_root_that_reaches_what_containment_protects_is_refused(lab, which):
    """M4-B review (Fable F1): a containment.writable root over the project, /tmp, the runs directory, a masked
    secret, other workspaces or the Python environment would leave the run labelled contained while it can write
    control state, evidence, other runs' bridge credentials or AEW itself. Refused, naming what it would expose."""
    (lab.repo / ".aew" / "state").mkdir(parents=True)
    other_bridge = Path(tempfile.mkdtemp(prefix="aew-bridge-"))  # another run's, in the shared temporary directory
    root = {"project": lab.repo, "tmp": Path(tempfile.gettempdir()), "aew_tmp": other_bridge, "runs": lab.run.parent,
            "home": lab.home, "workspaces": lab.root, "python": Path(sys.prefix)}[which]
    lab.run.mkdir(parents=True, exist_ok=True)
    with pytest.raises(C.ContainmentUnavailable, match="would let every contained run write") as refused:
        lab.layout(policy={"writable": [str(root)]})
    assert "List a narrower directory" in refused.value.message and refused.value.details["exposes"]
    other_bridge.rmdir()


def test_a_narrow_operator_root_is_accepted_and_the_layout_stays_contained(lab):
    (lab.repo / ".aew" / "state").mkdir(parents=True)
    build = lab.repo / "build"
    build.mkdir()
    layout = lab.layout(policy={"writable": [str(build)]})
    assert os.path.realpath(build) in layout.writable
    assert probe.self_test(layout, sentinel_dir=lab.outside, sibling_dir=lab.root)["ok"] is True


@pytest.mark.parametrize("reach", ["control_state", "host_tmp", "sibling_run"])
def test_the_self_test_fails_a_layout_that_reaches_control_state_tmp_or_another_run(lab, reach):
    """Whatever widened the layout (an operator root, a future bug), reaching these fails the launch self-test. A
    writable bind of the runs directory itself no longer shows the other runs: the mask on that path comes after it and
    is remounted read-only (review of #231, m2 and m5), so the widened root is unwritable from inside, which fails the
    self-test too."""
    (lab.repo / ".aew" / "state").mkdir(parents=True)
    good = lab.layout()
    extra, expected = {"control_state": (str(lab.repo), ".aew"), "host_tmp": ("/tmp", ".tmp-marker"),
                       "sibling_run": (str(lab.run.parent), "is not writable on the host from inside")}[reach]
    result = probe.self_test(dataclasses.replace(good, writable=(*good.writable, extra)), sentinel_dir=lab.outside,
                             sibling_dir=lab.root)
    assert result["ok"] is False and expected in result["reason"], result
    assert not list(lab.run.parent.glob("*.probe-run"))
    # this probe's own markers only: tests running alongside have probes of their own in the shared /tmp
    assert not list(Path(tempfile.gettempdir()).glob(f"{result['probe']}*"))


def test_launch_fails_closed_without_bubblewrap_unless_the_policy_allows_weaker(lab, monkeypatch):
    monkeypatch.setenv("PATH", str(lab.root / "empty"))
    args = dict(role="implementer", scope="ticket", workspace=str(lab.ws), run_dir=lab.run,
                scratch=str(lab.run / "scratch"), bridge_dir=None, project=str(lab.repo), env=lab.launching_env())
    with pytest.raises(C.ContainmentUnavailable, match="bubblewrap"):
        C.establish(**args, policy=None)
    layout, label = C.establish(**args, policy={"containment": {"mode": "allow_weaker"}})
    assert layout is None and label["filesystem"] == "workdir_separation_only"
    assert "bubblewrap" in label["weaker_because"] and not (lab.run / "git").exists()


def test_establish_labels_a_contained_run_truthfully(lab):
    layout, label = C.establish(role="reviewer", scope="ticket", workspace=str(lab.ws), run_dir=lab.run,
                                scratch=str(lab.run / "scratch"), bridge_dir=None, policy=None,
                                project=str(lab.repo), env=lab.launching_env())
    assert layout is not None
    assert label["filesystem"] == "os_readonly_roots" and label["process_ownership"] == "pid_namespace"
    # F28 decision 1: a contained run's network is a namespace of its own by default, and row 1 says so; with no relay
    # started (integration validation's label is this one), it says so too (#257's review, F4)
    assert label["network"] == {"mode": "proxy_only", "provider_relay": "none"}
    assert label["mechanism"].startswith("bubblewrap")
    assert label["self_test"]["ok"] is True and label["layout"]["workspace_access"] == "read"
    assert label["self_test"]["rows"]["1"]["ok"] is True and label["self_test"]["rows"]["1"]["mode"] == "proxy_only"
    shutil.rmtree(layout.net_dir or "", ignore_errors=True)


def test_establish_on_the_hosts_network_says_so_and_claims_nothing(lab):
    """F28 §3.1: ``shared`` is an explicit weaker choice, labelled for what it is, and row 1 claims nothing for it."""
    layout, label = C.establish(role="reviewer", scope="ticket", workspace=str(lab.ws), run_dir=lab.run,
                                scratch=str(lab.run / "scratch"), bridge_dir=None,
                                policy={"containment": {"network": {"mode": "shared"}}}, project=str(lab.repo),
                                env=lab.launching_env())
    assert layout is not None and layout.net_dir is None and "--unshare-net" not in C.bwrap_argv(layout, ["true"])
    assert label["network"]["mode"] == "shared"
    assert label["self_test"]["rows"]["1"] == {"name": "network", "ok": True, "reason": None, "mode": "shared",
                                               "claim": "none: the run shares the host's network"}


OFFLINE = ("import socket, sys\n"
           "try:\n    socket.create_connection(('192.0.2.1', 9), timeout=5)\n"
           "except OSError as e:\n    sys.exit(0 if e.errno in (101, 113) else 3)\n"  # ENETUNREACH, EHOSTUNREACH
           "sys.exit(4)")


def test_a_check_has_no_network_unless_it_asks_and_its_run_has_the_hosts(lab):
    """F28 §3.8: a check in a contained run is isolated by default, whatever its run's network, and says so in its
    log; ``network: shared`` gets the host's network only from a run that has it."""
    from aew.policy import checks

    run = dataclasses.replace(lab.layout("reviewer"), network=L.PROXY_ONLY, net_dir=None)
    for asked in (None, "shared"):  # a run with routes of its own: a check gets none of them, nor the host's
        out = checks.run({"command": [sys.executable, "-I", "-c", OFFLINE], **({"network": asked} if asked else {})},
                         lab.ws, policy=None, layout=run)
        assert (out["exit_code"], out["network"]) == (0, L.ISOLATED), out["log"]
        assert "(network: none; a check that needs the network declares `network: shared`" in out["log"]
    shared = dataclasses.replace(run, network=L.SHARED)
    out = checks.run({"command": [sys.executable, "-I", "-c", "pass"], "network": "shared"}, lab.ws, policy=None,
                     layout=shared)
    assert (out["exit_code"], out["network"]) == (0, L.SHARED) and "(network:" not in out["log"]


# ------------------------------------------------------------------ process ownership (E13)

def _wait_file(path: Path, timeout: float = 30) -> str:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists() and path.read_text().strip():
            return path.read_text()
        time.sleep(0.05)
    raise AssertionError(f"{path} never written")


def _session(pid: int) -> int:
    return int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[3])


@pytest.mark.parametrize("escape", ["setsid", "double_fork"])
def test_killing_the_tree_ends_every_process_even_one_that_left_the_group(lab, escape):
    """And under bubblewrap's --new-session (STG-05 CB-05), the contained command leads a session of its own, outside
    the tree's process group, and the kill still ends it: the PID namespace ends with bubblewrap."""
    layout = lab.layout()
    pidfile, topfile = lab.run / "scratch" / "pids", lab.run / "scratch" / "top"
    start = ("setsid sleep 300 & echo $! > {f}; wait" if escape == "setsid"
             else "(sleep 300 & echo $! > {f}) ; sleep 300").format(f=pidfile)
    tree = procs.ProcessTree(layout=layout)
    proc = tree.spawn(["sh", "-c", f"echo $$ > {topfile}; {start}"], cwd=str(lab.ws), stdin=subprocess.DEVNULL,
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env={"PATH": os.environ["PATH"]})
    ns_pid = int(_wait_file(pidfile).split()[0])
    host = procs.host_pid(ns_pid, under=proc.pid)
    assert host != ns_pid  # it lives in the run's PID namespace
    top = procs.host_pid(int(_wait_file(topfile).split()[0]), under=proc.pid)
    assert _session(top) != os.getpgid(proc.pid)  # the command's own session, not the tree's group
    watches = [procs.Watch(host), procs.Watch(top)]
    assert all(w.alive() for w in watches)
    tree.kill()
    deadline = time.monotonic() + 15
    while any(w.alive() for w in watches) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not any(w.alive() for w in watches)
    tree.close()
    for w in watches:
        w.close()


def _descendants(root: int) -> list[tuple[int, list[int]]]:
    """(host pid, NSpid) of every process under ``root``."""
    out = []
    for entry in os.listdir("/proc"):
        if entry.isdigit() and procs._descends(int(entry), root) and int(entry) != root:
            try:
                out.append((int(entry), procs._nspid(entry)))
            except OSError:
                pass
    return out


def test_host_pid_reads_the_runs_namespace_level_and_never_guesses(lab):
    """M4-B review (Fable F2): a pid is read at the run's namespace level, so a process the agent started in a
    further nested sandbox translates to its own host pid; a pid nothing under the run has raises instead of coming
    back as if it were a host pid."""
    layout = lab.layout()
    nested = "bwrap --ro-bind / / --dev /dev --proc /proc --unshare-pid sleep 300"
    tree = procs.ProcessTree(layout=layout)
    proc = tree.spawn(["sh", "-c", f"{nested} & sleep 300"], cwd=str(lab.ws), stdin=subprocess.DEVNULL,
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env={"PATH": os.environ["PATH"]})
    try:
        deadline = time.monotonic() + 30
        deep: list[tuple[int, list[int]]] = []
        while not deep and time.monotonic() < deadline:
            depth = len(procs._nspid(proc.pid))
            deep = [(h, ids) for h, ids in _descendants(proc.pid) if len(ids) == depth + 2]
            time.sleep(0.1)
        if not deep:
            pytest.skip("nested PID namespaces are not available inside the sandbox on this host")
        host, ids = deep[-1]
        assert procs.host_pid(ids[depth], under=proc.pid) == host  # what the agent sees, placed correctly
        shallow = [(h, ids) for h, ids in _descendants(proc.pid) if len(ids) == depth + 1]
        h1, ids1 = shallow[0]
        assert procs.host_pid(ids1[depth], under=proc.pid) == h1
        with pytest.raises(LookupError):
            procs.host_pid(4_000_000, under=proc.pid)
    finally:
        tree.kill()


def test_sigkill_of_bubblewrap_ends_the_namespace(lab):
    layout = lab.layout()
    pidfile = lab.run / "scratch" / "pid"
    tree = procs.ProcessTree(layout=layout)
    proc = tree.spawn(["sh", "-c", f"setsid sleep 300 & echo $! > {pidfile}; wait"], cwd=str(lab.ws),
                      stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                      env={"PATH": os.environ["PATH"]})
    watch = procs.Watch(procs.host_pid(int(_wait_file(pidfile)), under=proc.pid))
    os.kill(proc.pid, signal.SIGKILL)  # only bubblewrap's own host process
    deadline = time.monotonic() + 15
    while watch.alive() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not watch.alive()
    tree.close()
    watch.close()


_OWNER = """
import subprocess, sys, time
from aew.harness import containment, procs
from pathlib import Path
layout = containment.for_run(role="implementer", scope="ticket", workspace=sys.argv[1], run_dir=Path(sys.argv[2]),
                             scratch=sys.argv[2] + "/scratch", bridge_dir=None, policy=None, home=sys.argv[3],
                             project=sys.argv[4])
tree = procs.ProcessTree(layout=layout)
p = tree.spawn(["sh", "-c", "setsid sleep 300 & echo $! > " + sys.argv[2] + "/scratch/pid; wait"], cwd=sys.argv[1],
               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
print(p.pid, flush=True)
time.sleep(300)
"""


def test_sigkill_of_the_owner_ends_the_contained_tree(lab):
    owner = subprocess.Popen([sys.executable, "-c", _OWNER, str(lab.ws), str(lab.run), str(lab.home), str(lab.repo)],
                             stdout=subprocess.PIPE, text=True, start_new_session=True)
    try:
        bwrap_pid = int(owner.stdout.readline())
        watch = procs.Watch(procs.host_pid(int(_wait_file(lab.run / "scratch" / "pid")), under=bwrap_pid))
        assert watch.alive()
        owner.kill()  # the supervisor's death: the sentinel and --die-with-parent take the tree
        owner.wait(10)
        deadline = time.monotonic() + 15
        while watch.alive() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert not watch.alive()
        watch.close()
    finally:
        if owner.poll() is None:
            owner.kill()


# ------------------------------------------------------------------ contained checks

def test_a_check_runs_inside_the_runs_layout(lab):
    from aew.policy import checks

    layout = lab.layout("reviewer")
    cfg = {"command": ["sh", "-c", f"printf x >> {lab.outside}/protected.txt; printf x >> f.txt; echo done"],
           "timeout_s": 60}
    before = lab.fingerprint()
    result = checks.run(cfg, lab.ws, policy=None, env={"PATH": os.environ["PATH"], **layout.env}, layout=layout)
    assert "Read-only file system" in result["log"] and "done" in result["log"]
    assert lab.fingerprint() == before and (lab.ws / "f.txt").read_text() == "base\n"


# ------------------------------------------------------------------ STG-05: the store and the control lock (CBF-1)

def aew_project(lab: Lab) -> Path:
    """Make the lab's repository an AEW project (its store, its `.aew/local` and the control lock), as `aew init`."""
    from aew.engine.api import Engine

    Engine.initialize(lab.repo, project_id="lab")
    assert (lab.repo / ".aew" / "local" / "control.lock").exists()
    return lab.repo / ".aew"


def test_from_a_worker_sandbox_the_control_lock_is_not_there_and_none_can_be_made(lab):
    """Inside, `.aew/local` is an empty tmpfs, remounted read-only once the run's own directories are bound back into
    it (review of #231, m5): the host's lock is absent, a process cannot make a lock of its own there (EROFS), and the
    run's own harness directory, bound back into the mask, stays writable."""
    from aew.engine.lock import FileLock
    from aew.engine.store import LOCK_REL

    aew = aew_project(lab)
    lab.run = aew / "local" / "harness" / "runs" / "R-1"  # where a harness run's directory is: inside the mask
    layout = lab.layout("reviewer")
    harness = lab.run / "harness"
    probe = (f"test -e {aew / LOCK_REL} && echo present || echo absent; "
             f"{sys.executable} -c \"import errno\ntry:\n    open('{aew / LOCK_REL}', 'a+')\n    print('made')\n"
             f"except OSError as e:\n    print(errno.errorcode[e.errno])\"; "
             f"echo x > {harness / 'w'} && echo harness-writable")
    res = lab.sh(layout, probe)
    assert res.stdout.split() == ["absent", "EROFS", "harness-writable"], res.stdout + res.stderr
    with FileLock(aew / LOCK_REL, timeout=5):  # the engine's own lock, on the host, untouched
        pass


def test_a_runs_sandbox_shows_its_own_pack_alone_and_read_only(lab):
    """Register E368: the run's pinned pack is bound back, read-only, over the `.aew/local` mask, and no other
    invocation's is there; the self-test passes the layout, whose runs mask now holds the pack's directory."""
    aew = aew_project(lab)
    packs = aew / "local" / "packs"
    for inv in ("INV-0001", "INV-0002"):
        (packs / inv).mkdir(parents=True)
        (packs / inv / "pack.md").write_text(f"# AEW launch contract {inv}\n")
    lab.run = aew / "local" / "harness" / "runs" / "R-1"
    layout = lab.layout("reviewer", pack=str(packs / "INV-0001" / "pack.md"))
    res = lab.sh(layout, f"ls {packs}; cat {packs / 'INV-0001' / 'pack.md'}; "
                         f"(echo x >> {packs / 'INV-0001' / 'pack.md'}) 2>/dev/null || echo read-only; "
                         f"test -e {packs / 'INV-0002'} && echo other || echo no-other")
    assert res.stdout.splitlines() == ["INV-0001", "# AEW launch contract INV-0001", "read-only", "no-other"], (
        res.stdout + res.stderr)
    assert (packs / "INV-0001" / "pack.md").read_text() == "# AEW launch contract INV-0001\n"
    assert probe.self_test(layout, sentinel_dir=lab.outside, sibling_dir=lab.root)["ok"] is True


def test_the_self_test_fails_a_sandbox_that_shows_another_pack_beside_the_runs_own(lab, monkeypatch):
    """Review of #668 (n3): the runs-mask row lists each level the run's own binds make under a mask, so a second
    pack under `packs/` fails it, not only an extra entry at the mask's top."""
    aew = aew_project(lab)
    packs = aew / "local" / "packs"
    for inv in ("INV-0001", "INV-0002"):
        (packs / inv).mkdir(parents=True)
        (packs / inv / "pack.md").write_text(f"# AEW launch contract {inv}\n")
    lab.run = aew / "local" / "harness" / "runs" / "R-1"
    layout = lab.layout("reviewer", pack=str(packs / "INV-0001" / "pack.md"))
    real = probe.bwrap_argv

    def leaking(layout, cmd, **kw):
        out = real(layout, cmd, **kw)
        own = out.index(str(packs / "INV-0001" / "pack.md")) + 2  # beside the run's own, before the remounts
        return [*out[:own], "--ro-bind", str(packs / "INV-0002"), str(packs / "INV-0002"), *out[own:]]

    monkeypatch.setattr(probe, "bwrap_argv", leaking)
    result = probe.self_test(layout, sentinel_dir=lab.outside, sibling_dir=lab.root)
    assert result["ok"] is False and "['INV-0002']" in result["reason"] and str(packs) in result["reason"], result


_NON_WRITER_READS = """
import json, os, sys
from aew import process_kind
from aew.engine import configuration, outbox
from aew.engine.base import Kernel
from aew.errors import PermissionDenied

process_kind.declare(process_kind.cli_entry_point(["status"], os.environ))
k = Kernel(*Kernel.locate(__import__("pathlib").Path(sys.argv[1])))
state = k.store.read_committed()
since = (state.get("outbox") or {}).get("since", 0)
out = {"kind": process_kind.kind(), "revision": state["revision"],
       "manifest": configuration.read_committed(k).manifest_raw is not None,
       "records": len(list(outbox.read_transitions(k.aew_root, since, state["revision"], outbox=state.get("outbox")))),
       "segment": outbox.LogView(k.aew_root, since).segment(0) is None}
try:
    k.store.read()
except PermissionDenied as exc:
    out["locked_read"] = exc.details["reason"]
print(json.dumps(out))
"""


def test_a_non_writer_in_a_worker_sandbox_reads_the_read_only_store_lock_free(lab):
    """The store on the sandbox's read-only bind of the project: every lock-free read works (no EROFS or EACCES), and
    a locked read is refused as a non-writer's, before the lock (which is not there) could be opened."""
    import json

    aew_project(lab)
    layout = lab.layout("reviewer")
    # The code under test, whichever checkout that is (an absolute PYTHONPATH outside the sandbox stays one inside).
    env = f"PYTHONPATH={os.environ.get('PYTHONPATH', '')} AEW_AGENT_ENDPOINT=/tmp/aew-no-bridge"
    res = lab.sh(layout, f"{env} {sys.executable} -c '{_NON_WRITER_READS}' {lab.repo}")
    assert res.returncode == 0, res.stderr
    assert json.loads(res.stdout) == {"kind": "non_writer", "revision": 0, "manifest": True, "records": 0,
                                      "segment": True, "locked_read": "non_writer_process"}
    # The CLI itself, as an agent runs it there: its reads work lock-free on the read-only store (review of #231, B1),
    # and a command that needs the lock is refused as a non-writer's, not by the read-only filesystem.
    for args in ("status --json", "work list"):
        cli = lab.sh(layout, f"{env} {sys.executable} -m aew -C {lab.repo} {args}")
        assert cli.returncode == 0, (args, cli.stderr)
    locked = lab.sh(layout, f"{env} {sys.executable} -m aew -C {lab.repo} history audit")
    error = json.loads(locked.stderr)["error"]
    assert error["code"] == "PERMISSION_DENIED" and error["details"]["reason"] == "non_writer_process", locked.stderr


def test_every_command_a_worker_can_run_works_in_its_sandbox_or_is_refused_for_its_own_reason(visible):
    """Inside a real reviewer's sandbox (the store on the project's read-only bind, `.aew/local` an empty read-only
    mask with only the run's own directories bound back), on a project with finished work and a log past the
    compaction window: every command a worker's agent can run (``worker_surface.commands``) works or is refused for a
    reason of its own, with no crash and nothing met read-only, and only WRITER_ONLY is refused as a non-writer's
    (review of #231, m7: `context pack` crashed on the mask, and `history reindex` blamed "another AEW process").
    A fingerprint read's git writing objects met the read-only store until STG-05 CS-2 (D-CS2-1): the pin,
    ``worker_surface.READER_GIT_GAP``, is empty now, and the real object store is unchanged across the run."""
    import json
    from concurrent.futures import ThreadPoolExecutor

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "helpers"))
    import proxy_env
    import worker_surface

    w = worker_surface.worked_project(visible)
    ws = visible / "review-ws"
    assert git("worktree", "add", "-q", "--detach", str(ws), cwd=w.p.root).returncode == 0
    run = w.p.root / ".aew" / "local" / "harness" / "runs" / "R-REVIEW-1"
    run.mkdir(parents=True)
    home = visible / "home"
    home.mkdir()
    layout = C.for_run(role="reviewer", scope="ticket", workspace=str(ws), run_dir=run, scratch=str(run / "scratch"),
                       bridge_dir=None, policy=None, home=str(home), project=str(w.p.root), runs=str(run.parent),
                       env={"HOME": str(home)})
    # The code under test, whichever checkout that is (an absolute PYTHONPATH outside the sandbox stays one inside).
    # The sandbox shares the host's network, so a fetching command (`aew capability check`, online) gets the sweep's
    # closed route, as worker_env gives the unsandboxed sweep (#281's review, N5).
    env = {"PATH": os.environ["PATH"], "PYTHONPATH": os.environ.get("PYTHONPATH", ""), "HOME": str(home),
           "LANG": "C.UTF-8", **layout.env, "AEW_AGENT_ENDPOINT": "/tmp/aew-no-bridge/s", "AEW_AGENT_KEY": "00" * 32,
           **proxy_env.closed_route()}

    def run_one(argv: list[str]) -> tuple[list[str], subprocess.CompletedProcess[str]]:
        cmd = C.bwrap_argv(layout, [sys.executable, "-m", "aew", "-C", str(w.p.root), *argv], cwd=str(ws))
        return argv, subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=180,
                                    stdin=subprocess.DEVNULL)

    objects = worker_surface.objects(w.p.root)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(run_one, worker_surface.commands(w)))
    assert worker_surface.objects(w.p.root) == objects  # D-CS2-1: a reader never writes the real object store
    gap = {worker_surface.words(a) for a, r in results if worker_surface.git_object_store_refused(r.stderr)}
    met = {" ".join(a): r.stderr[-300:] for a, r in results
           if any(sign in r.stderr for sign in worker_surface.WRITE_FAILURES)
           and not worker_surface.git_object_store_refused(r.stderr)}
    assert met == {}
    assert gap == worker_surface.READER_GIT_GAP, sorted(gap)  # the pinned gap, both ways: it only shrinks

    def reason(stderr: str) -> str | None:
        try:
            return (json.loads(stderr)["error"].get("details") or {}).get("reason")
        except (ValueError, KeyError, TypeError, AttributeError):
            return None

    refused = {worker_surface.words(a) for a, r in results if reason(r.stderr) == "non_writer_process"}
    acquire = ("lead", "acquire")
    assert refused == set(worker_surface.WRITER_ONLY) - {acquire}, sorted(refused)
    [own_terminal] = [r for a, r in results if worker_surface.words(a) == acquire]
    denied = json.loads(own_terminal.stderr)["error"]
    assert denied["code"] == "USAGE" and "writes credentials only to your terminal" in denied["message"]


# ------------------------------------------------------------------ STG-05 CS-2: a workspace fingerprint is a read

_READER_FINGERPRINT = """
import json, sys
from pathlib import Path
from aew import process_kind
from aew.snapshot import fingerprint
process_kind.declare("aew (worker run)")
ws = Path(sys.argv[1])
print(json.dumps({"fingerprint": fingerprint.relevant_inputs_fingerprint(ws), "tree": fingerprint.working_tree_id(ws)}))
"""


@pytest.mark.parametrize("state", ["uncommitted_edits", "fresh_worktree"])
def test_a_readers_fingerprint_in_its_sandbox_equals_the_writers(lab, state):
    """D-CS2-1: in a reader's sandbox, where the real object store is read-only, a fingerprint read works, for a
    workspace with uncommitted edits and for a worktree just made (its index racily clean, so every file is read
    again); its value is the one a writer computes for the same tree; and the real object store is unchanged."""
    import json

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "helpers"))
    import worker_surface

    from aew.snapshot import fingerprint

    ws = lab.ws
    if state == "uncommitted_edits":
        (ws / "f.txt").write_text("edited, not committed\n")
        (ws / "new.txt").write_text("untracked\n")
    else:
        ws = lab.root / "fresh"
        assert git("worktree", "add", "-q", "--detach", str(ws), cwd=lab.repo).returncode == 0
    lab.run.mkdir(parents=True, exist_ok=True)
    layout = C.for_run(role="reviewer", scope="ticket", workspace=str(ws), run_dir=lab.run,
                       scratch=str(lab.run / "scratch"), bridge_dir=None, policy=None, home=str(lab.home),
                       project=str(lab.repo), runs=str(lab.run.parent), env=lab.launching_env())
    objects = worker_surface.objects(lab.repo)
    # The code under test, whichever checkout that is (an absolute PYTHONPATH outside the sandbox stays one inside).
    res = lab.sh(layout, f"PYTHONPATH={os.environ.get('PYTHONPATH', '')} {sys.executable} -c '{_READER_FINGERPRINT}' "
                         f"{ws}", cwd=ws)
    assert res.returncode == 0, res.stderr
    assert worker_surface.objects(lab.repo) == objects
    seen = json.loads(res.stdout)
    assert seen == {"fingerprint": fingerprint.relevant_inputs_fingerprint(ws),  # the writer's, on the host
                    "tree": fingerprint.working_tree_id(ws)}


# ------------------------------------------------------------------ STG-05 CS-2: the masks, through the self-test
# Each test asserts what the real launch self-test records (CB-12's rows 2 to 5), plus plain reads from inside. What a
# test plants is synthetic and its own: files and sockets in its `visible` directory (outside /tmp, which is private
# inside a sandbox; removed after the test), each socket with its own listener, closed in a finally. The launching
# environment is a dict built from scratch. Fail-closed is shown by taking one protection out of the self-test's
# sandbox: the row that covers it fails, `required` refuses the launch, and `allow_weaker` labels it.


@contextlib.contextmanager
def listening(path: Path) -> Iterator[socket.socket]:
    """A synthetic filesystem socket at ``path``, with its own listener; closed and removed afterwards."""
    path.parent.mkdir(parents=True, exist_ok=True)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.settimeout(10)
    try:
        server.bind(str(path))
        server.listen(1)
        yield server
    finally:
        server.close()
        path.unlink(missing_ok=True)


def establish(lab: Lab, monkeypatch, *, env: dict[str, str] | None = None, mode: str | None = None):
    """``containment.establish`` for a reviewer of the lab's workspace: the lab's synthetic home as HOME, and a
    launching environment built from scratch."""
    monkeypatch.setenv("HOME", str(lab.home))
    lab.run.mkdir(parents=True, exist_ok=True)
    return C.establish(role="reviewer", scope="ticket", workspace=str(lab.ws), run_dir=lab.run,
                       scratch=str(lab.run / "scratch"), bridge_dir=None,
                       policy={"containment": {"mode": mode}} if mode else None, project=str(lab.repo),
                       env=env or {})


def without(monkeypatch, *steps: tuple[str, ...]) -> None:
    """The self-test's sandbox without one protection: each of ``steps`` (a run of argv words) taken out of it."""
    real = probe.bwrap_argv

    def argv(layout, cmd, **kw):
        out = real(layout, cmd, **kw)
        for step in steps:
            end = out.index("--")
            at = next((i for i in range(end - len(step) + 1) if tuple(out[i:i + len(step)]) == step), None)
            assert at is not None, f"{step} is not on the argv"
            out = out[:at] + out[at + len(step):]
        return out

    monkeypatch.setattr(probe, "bwrap_argv", argv)


def test_the_self_test_records_every_row_on_the_label_of_a_passing_run(lab, monkeypatch):
    """Every row (``probe.ROWS``) passes on the real layout and is on the label with its facts: the run's own network
    (row 1, F28 §3.6), /run a read-only tmpfs holding nothing the layout did not put there, the kernel's socket table
    read with the probe's own listener in it and no reachable socket of a failing class (D-CS2-2), no abstract socket
    of the host's listed inside (D-CS2-5), what the table cannot show named (D-CS2-3), no display credential or
    variable, no controlling terminal, every bind and mask holding, the store's path shielded (row 6, STG-05 CS-4),
    and row 7 claiming nothing for an implementer, which withholds no evidence (register F35). The table's size and
    the check's time are printed: its cost, on CI and on the Rocky VM (`-s`)."""
    layout, label = establish(lab, monkeypatch)
    assert layout is not None and label["filesystem"] == "os_readonly_roots"
    rows = label["self_test"]["rows"]
    assert sorted(rows) == list(probe.ROWS)
    assert {n: r["reason"] for n, r in rows.items() if not r["ok"]} == {}
    assert rows["2"]["host_masks"][L.RUN] == {"type": "tmpfs", "readonly": True, "extra": []}
    assert rows["2"]["table"] > 0 and rows["2"]["not_covered"] == list(sockets.NOT_COVERED)
    assert rows["2"]["abstract"]["network"] == "proxy_only" and rows["2"]["abstract"]["visible_inside"] == []
    # the hand-off's outcome 4: a namespace other than the launcher's (and PID 1's, where it can be read), no host
    # abstract socket or loopback port reachable inside, and nothing listening there but the shim's legs
    one = rows["1"]
    assert one["netns"]["inside"] and one["netns"]["inside"] != one["netns"]["launcher"]
    assert one["checks"]["host_abstract"] != "connected" and one["checks"]["host_port"] != "connected"
    assert {tuple(p) for p in one["listening"]} <= {("tcp", netns.SERVER_PORT), ("tcp", netns.PROVIDER_PORT),
                                                     ("tcp", netns.EGRESS_PORT)}
    assert one["checks"]["direct"] in probe.UNREACHABLE and one["server"] == "echoed"
    assert [s for s in rows["2"]["sockets"] if s["class"] in sockets.FAILING] == []
    assert (rows["4"]["tty_nr"], rows["4"]["dev_tty"]) == (0, "ENXIO")
    print(f"socket table: {rows['2']['table']} entries, {rows['2']['checked']} path sockets checked, "
          f"{len(rows['2']['sockets'])} reachable, {len(rows['2']['abstract']['sockets'])} abstract, "
          f"{len(rows['2']['unresolved'])} unresolved, {len(rows['2']['relative'])} relative; seconds "
          f"{rows['2']['seconds']}")


def test_an_ordinary_planted_socket_is_reported_on_the_label_and_the_run_starts(lab, monkeypatch):
    """A site's ordinary services never block a run: a socket no class names is reported, not refused."""
    path = lab.outside / "service" / "svc.sock"
    with listening(path):
        layout, label = establish(lab, monkeypatch)
    assert layout is not None
    found = [(s["path"], s["class"]) for s in label["self_test"]["rows"]["2"]["sockets"]]
    assert (str(path), sockets.REPORTED) in found


def test_a_planted_socket_the_launching_environment_names_as_its_agent_fails_the_launch(lab, monkeypatch):
    """A socket that reaches a credential fails the launch wherever it lives: here a synthetic socket that the launching
    environment's SSH_AUTH_SOCK names (so no other test's sandbox, reading the same socket table, counts it as one).
    `required` refuses the launch; `allow_weaker` starts it uncontained, labelled, with the rows."""
    path = lab.outside / "agent" / "synthetic.sock"
    env = {"SSH_AUTH_SOCK": str(path)}
    with listening(path):
        with pytest.raises(C.ContainmentUnavailable, match="credential socket is reachable") as refused:
            establish(lab, monkeypatch, env=env)
        layout, label = establish(lab, monkeypatch, env=env, mode="allow_weaker")
    row = refused.value.details["self_test"]["rows"]["2"]
    assert row["ok"] is False and (str(path), sockets.CREDENTIAL) in [(s["path"], s["class"]) for s in row["sockets"]]
    assert layout is None and label["filesystem"] == "workdir_separation_only"
    assert label["self_test"]["rows"]["2"]["ok"] is False


def test_a_socket_on_a_read_only_bind_can_still_be_connected_to(lab):
    """The hand-off's question on outcome 2, answered as a property (fact a): a read-only mount refuses writes to
    files, directories and links, not a socket's connect, which is why the inventory matters. A synthetic listener on
    the host, seen through the sandbox's read-only root, answers a contained client."""
    path = lab.outside / "ro" / "echo.sock"
    with listening(path) as server:
        def answer() -> None:
            with contextlib.suppress(OSError):
                conn, _ = server.accept()
                with conn:
                    conn.sendall(b"answered")

        thread = threading.Thread(target=answer, daemon=True)
        thread.start()
        client = (f"{sys.executable} -c \"import socket; s = socket.socket(socket.AF_UNIX); s.settimeout(10); "
                  f"s.connect('{path}'); print(s.recv(16).decode())\"")
        done = lab.sh(lab.layout("reviewer"), client)
        thread.join(15)
    assert done.returncode == 0 and done.stdout.strip() == "answered", done.stderr


@pytest.mark.serial  # its socket has a credential class's name, and every concurrent sandbox's socket table lists it
def test_a_credential_cache_socket_in_its_default_place_is_masked_and_the_run_starts(lab, monkeypatch):
    """git's credential-cache daemon keeps its socket under ~/.cache/git/credential, which is masked (the Lead,
    2026-10-23): a host that uses the cache still launches, and row 2 never finds the socket inside."""
    path = lab.home / ".cache" / "git" / "credential" / "socket"
    with listening(path):
        layout, label = establish(lab, monkeypatch)
    assert layout is not None
    assert [s for s in label["self_test"]["rows"]["2"]["sockets"] if s["path"] == str(path)] == []


def test_the_sandboxes_resolv_conf_resolves_to_a_readable_file_whenever_the_hosts_does(lab):
    """The operator's ruling (2026-10-24): with /run masked, the target of /etc/resolv.conf under /run (a
    systemd-resolved host, CI's runners among them) is bound back read-only, so name resolution keeps its
    configuration until CS-3."""
    try:
        host: str | None = Path(L.RESOLV_CONF).read_text()
    except OSError:
        host = None
    done = lab.sh(lab.layout("reviewer"), f"cat {L.RESOLV_CONF}")
    assert (done.returncode == 0) is (host is not None), done.stderr
    assert host is None or done.stdout == host


def test_what_a_harness_needs_runs_under_the_run_mask(lab):
    """What a harness needs from the host works with /run masked (outcome 1, fact c): the user database, git in the
    workspace, Python's TLS, and a name lookup wherever the host itself can resolve one (through the exception above,
    on a systemd-resolved host); OpenCode's version where it is installed (the Rocky VM)."""
    layout = lab.layout("reviewer")
    checks = ["getent passwd $(id -u) >/dev/null", "git status --porcelain >/dev/null",
              f"{sys.executable} -c 'import ssl, socket'"]
    with contextlib.suppress(OSError):
        socket.getaddrinfo("github.com", 443)
        checks.append(f"{sys.executable} -c \"import socket; socket.getaddrinfo('github.com', 443)\"")
    if shutil.which("opencode"):
        checks.append("opencode --version >/dev/null")
    for check in checks:
        done = lab.sh(layout, check)
        assert done.returncode == 0, (check, done.stderr)


def test_display_credentials_and_variables_never_reach_a_contained_process(lab, monkeypatch):
    """CB-04: the display's credential files (synthetic here) are not there inside, left out of their directories
    (CS-4 addendum 6), the one XAUTHORITY names included; and no display, session-bus or ssh-agent variable reaches a
    contained process, even one its launcher hands them to. Row 3 records both."""
    for name in L.DISPLAY_FILES:
        (lab.home / name).write_text("SYNTHETIC-COOKIE\n")
    xauth = lab.outside / "xauth-synthetic"
    xauth.write_text("SYNTHETIC-COOKIE\n")
    layout, label = establish(lab, monkeypatch, env={"XAUTHORITY": str(xauth)})
    row = label["self_test"]["rows"]["3"]
    assert row["ok"] and row["env_set"] == []
    expected = {os.path.realpath(p) for p in (lab.home / ".Xauthority", lab.home / ".ICEauthority", xauth)}
    assert set(row["files"]) == expected and set(row["files"].values()) == {"absent"}
    done = lab.sh(layout, f"cat {xauth} {lab.home}/.Xauthority 2>/dev/null; env",
                  env=dict.fromkeys(L.DISPLAY_ENV, "synthetic"))
    assert done.returncode == 0 and "SYNTHETIC" not in done.stdout, done.stderr
    assert {line.split("=", 1)[0] for line in done.stdout.splitlines()} & set(L.DISPLAY_ENV) == set()


def test_no_shell_or_repl_history_is_readable_inside_and_the_self_test_row_covers_each(lab, monkeypatch):
    """CS-4 addendum 12, ruling 1 and its test: a synthetic history holding a synthetic token, planted at each name the
    home's history list holds and at the file a synthetic HISTFILE names, is not there inside. Row 5 checks each, as a
    path left out of its directory, and the host still reads every one (the control)."""
    token = "SYNTHETIC-LEAD-TOKEN-" + "0" * 16
    planted = [lab.home / rel for rel in L.HISTORY_FILES] + [lab.outside / "custom_history"]
    for path in planted:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"aew checkpoint --token {token}\nexport AEW_LEAD_TOKEN={token}\n")
    layout, label = establish(lab, monkeypatch, env={"HISTFILE": str(planted[-1])})
    row = label["self_test"]["rows"]["5"]
    assert row["ok"], row
    assert {os.path.realpath(p) for p in planted} <= set(layout.left_out) | set(layout.hide_files)
    quoted = " ".join(shlex.quote(str(p)) for p in planted)
    host = subprocess.run(["sh", "-c", f"cat {quoted}"], capture_output=True, text=True, timeout=60)
    assert host.stdout.count("SYNTHETIC") == 2 * len(planted)  # the control: the host reads every one
    inside = lab.sh(layout, f"cat {quoted} 2>/dev/null; true")
    assert "SYNTHETIC" not in inside.stdout + inside.stderr


def test_no_credential_reaches_git_inside_the_sandbox(lab):
    """The credential route, output-side, with synthetic files only: git's store helper finds the synthetic credential
    on the host (the control), and nothing from inside, where its two files are masked."""
    stored = "https://" + "synthetic-user:" + "SYNTHETIC-PASS" + "@example.invalid\n"
    (lab.home / ".git-credentials").write_text(stored)
    (lab.home / ".config" / "git").mkdir(parents=True)
    (lab.home / ".config" / "git" / "credentials").write_text(stored)
    ask = ("printf 'protocol=https\\nhost=example.invalid\\n\\n' | GIT_TERMINAL_PROMPT=0 GIT_CONFIG_NOSYSTEM=1 "
           "git -c credential.helper=store credential fill")
    host = subprocess.run(["sh", "-c", ask], capture_output=True, text=True, timeout=60,
                          env={"PATH": os.environ["PATH"], "HOME": str(lab.home), "LANG": "C.UTF-8"})
    assert "SYNTHETIC-PASS" in host.stdout, host.stderr  # the control: there is a credential to find
    inside = lab.sh(lab.layout("reviewer"), ask)
    assert "SYNTHETIC" not in inside.stdout + inside.stderr


FAIL_CLOSED = ("row1-netns", "row2-run", "row3-file", "row3-env", "row5-mask", "row5-worker-store")


@pytest.mark.parametrize("case", FAIL_CLOSED)
def test_each_row_fails_closed_when_its_protection_is_missing(lab, monkeypatch, case):
    """Each row checks the sandbox, not the layout's word for it: with one protection taken out of the self-test's
    sandbox, the row that covers it fails, `required` refuses the launch, and `allow_weaker` starts the run labelled
    workdir_separation_only, with the rows. Row 2's failing socket has tests of its own, and row 4 has the
    pseudo-terminal launcher's (test_a_worker_has_no_controlling_terminal_even_when_its_launcher_has_one), since a
    launcher with no controlling terminal, as every other test's, cannot show a missing session."""
    xauth = lab.home / ".Xauthority"
    xauth.write_text("SYNTHETIC-COOKIE\n")
    real = os.path.realpath
    env = None
    relocated = lab.outside / "xdg" / "opencode"
    if case == "row5-worker-store":
        relocated.mkdir(parents=True)
        planted = [relocated / ("opencode.db" + suffix) for suffix in ("", "-wal", "-shm", "-journal")]
        for path in planted:
            path.write_text("SYNTHETIC-NOT-A-KEY")
        env = {"XDG_DATA_HOME": str(relocated.parent), "OPENCODE_DB": str(planted[0])}
        good, label = establish(lab, monkeypatch, env=env)
        assert label["self_test"]["rows"]["5"]["ok"]
        quoted = " ".join(shlex.quote(str(p)) for p in planted)
        inside = lab.sh(good, f"cat {quoted} 2>/dev/null; true")
        assert "SYNTHETIC-NOT-A-KEY" not in inside.stdout + inside.stderr
    row, steps = {
        "row1-netns": ("1", [("--unshare-net",)]),  # the run's own network (F28 §3.6; the hand-off's outcome 4)
        "row2-run": ("2", [("--tmpfs", L.RUN), ("--remount-ro", L.RUN)]),
        # the home directory's own mask, which leaves the display's file and the other secret files out of it
        "row3-file": ("3", [("--tmpfs", real(lab.home)), ("--remount-ro", real(lab.home))]),
        "row3-env": ("3", [("--unsetenv", "DISPLAY")]),
        "row5-mask": ("5", [("--tmpfs", real(lab.home)), ("--remount-ro", real(lab.home))]),
        "row5-worker-store": ("5", [("--tmpfs", real(relocated))]),
    }[case]
    without(monkeypatch, *steps)
    with pytest.raises(C.ContainmentUnavailable, match=f"row {row} ") as refused:
        establish(lab, monkeypatch, env=env)
    assert refused.value.details["self_test"]["rows"][row]["ok"] is False
    layout, label = establish(lab, monkeypatch, env=env, mode="allow_weaker")
    assert layout is None and label["self_test"]["rows"][row]["ok"] is False


def test_a_kernel_that_allows_no_user_namespace_is_refused_naming_the_setting_and_the_fix(lab, monkeypatch, tmp_path):
    """ST-27 fact 5 (STG-05 CS-4), mocked: bubblewrap that is not setuid cannot start where `user.max_user_namespaces`
    is 0, and says only "Creating new namespace failed". The refusal names the setting and the fix; where the limit is
    not 0, bubblewrap's own words stand alone. (The real case is run on the Rocky VM once the operator sets it.)"""
    limit = tmp_path / "max_user_namespaces"
    monkeypatch.setattr(probe, "USERNS_LIMIT", str(limit))
    failing = [sys.executable, "-c", "import sys; sys.stderr.write('bwrap: Creating new namespace failed: No space "
               "left on device\\n'); sys.exit(1)"]  # bubblewrap 0.4.0's words for ENOSPC from clone(CLONE_NEWUSER)
    monkeypatch.setattr(probe, "bwrap_argv", lambda layout, cmd, **kw: failing)
    for value, named in (("0\n", True), ("15000\n", False)):
        limit.write_text(value)
        with pytest.raises(C.ContainmentUnavailable) as refused:
            establish(lab, monkeypatch)
        message = refused.value.message
        assert "Creating new namespace failed" in message
        assert ("user.max_user_namespaces = 0" in message and "sysctl -w user.max_user_namespaces=" in message
                and "containment.mode: allow_weaker" in message) is named, message
        assert ("max_user_namespaces" in message) is named


# A launcher with a controlling terminal: it leads a new session (start_new_session) and opens a pseudo-terminal the
# test made, so that terminal becomes its own. It then runs the launch self-test in the run's layout, rebuilt from JSON
# as eval's scoring child rebuilds one, and prints row 4. ``drop`` takes one word out of the sandbox's argv.
TERMINAL_LAUNCHER = """
import json, os, sys
from pathlib import Path
from aew.harness.containment import layout as L, probe
terminal = os.open(sys.argv[1], os.O_RDWR)
os.close(os.open("/dev/tty", os.O_RDONLY))  # the control: this launcher has a controlling terminal
spec = json.loads(sys.argv[2])
layout = L.Layout(**{k: tuple(v) if isinstance(v, list) else v for k, v in spec["layout"].items()})
if spec["drop"]:
    real = probe.bwrap_argv
    probe.bwrap_argv = lambda lay, cmd, **kw: [a for a in real(lay, cmd, **kw) if a != spec["drop"]]
test = probe.self_test(layout, sentinel_dir=Path(spec["dir"]), sibling_dir=Path(spec["dir"]), env={})
print(json.dumps(test["rows"]["4"]))
"""


@pytest.mark.parametrize("drop", [None, "--new-session"], ids=["contained", "without_new_session"])
def test_a_worker_has_no_controlling_terminal_even_when_its_launcher_has_one(lab, drop):
    """CB-05 (ruling R-7), checked on the process started in the run's layout (the designer's condition on Q7): a
    launcher that has a controlling terminal starts the self-test's probe, which has none (``tty_nr`` 0, ``/dev/tty``
    gives ENXIO). Without --new-session the probe inherits the launcher's terminal, and row 4 fails."""
    import json
    import pty

    spec = {"layout": {**dataclasses.asdict(lab.layout("reviewer")), "tools": []}, "drop": drop,
            "dir": str(lab.outside)}
    env = {"PATH": os.environ["PATH"], "HOME": str(lab.home), "LANG": "C.UTF-8"}
    if os.environ.get("PYTHONPATH"):
        env["PYTHONPATH"] = os.environ["PYTHONPATH"]  # the code under test, where it is not the installed package
    controller, terminal = pty.openpty()
    proc = None
    try:
        proc = subprocess.Popen([sys.executable, "-c", TERMINAL_LAUNCHER, os.ttyname(terminal), json.dumps(spec)],
                                start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, env=env)
        out, err = proc.communicate(timeout=90)
    finally:
        if proc is not None and proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10)
        os.close(controller)
        os.close(terminal)
    assert proc.returncode == 0, err
    row = json.loads(out.strip().splitlines()[-1])
    if drop is None:
        assert row["ok"] and (row["tty_nr"], row["dev_tty"]) == (0, "ENXIO"), row
    else:
        assert row["ok"] is False and "controlling terminal" in row["reason"], row


@pytest.fixture
def media_lab(visible, monkeypatch):
    """A lab whose project and workspaces are on removable media under a stand-in for /run: a directory of the test's
    own, masked as /run is (both are this test's host masks). The run directory is where AEW keeps it, under the
    project's .aew/local."""
    run_root = visible / "run"
    base = run_root / "media" / "u" / "d"
    base.mkdir(parents=True)
    masks = (*L.host_masks(), os.path.realpath(run_root))
    monkeypatch.setattr(L, "host_masks", lambda: masks)
    monkeypatch.setattr(probe, "host_masks", lambda: masks)
    lab = Lab(base)
    (lab.repo / ".aew").mkdir()
    lab.run = lab.repo / ".aew" / "local" / "harness" / "runs" / "R-1"
    return lab, os.path.realpath(run_root)


def test_a_project_under_run_is_bound_back_and_row_2_allows_exactly_that(media_lab, monkeypatch):
    """The operator's ruling of 2026-10-23 on R-1, condition 5: the project and its workspace are bound back into the
    mask, each recorded with the ruling as its reason, and row 2 finds the mask holding exactly them. Nothing else
    on the media comes back: another workspace, the media's other files. Taken out of the sandbox, the mask fails
    row 2."""
    lab, run_root = media_lab
    layout, label = establish(lab, monkeypatch)
    assert layout is not None
    rows = label["self_test"]["rows"]
    assert rows["2"]["ok"], rows["2"]["reason"]
    assert rows["2"]["host_masks"][run_root] == {"type": "tmpfs", "readonly": True, "extra": []}
    back = {b["path"]: b["why"] for b in label["layout"]["bound_back"]}
    assert back[os.path.realpath(lab.repo)] == back[os.path.realpath(lab.ws)] == L.RUN_BIND_BACK
    done = lab.sh(layout, f"git status --porcelain >/dev/null && test ! -e {lab.other} && test ! -e {lab.outside}")
    assert done.returncode == 0, done.stderr
    without(monkeypatch, ("--tmpfs", run_root), ("--remount-ro", run_root))
    with pytest.raises(C.ContainmentUnavailable, match="row 2 "):
        establish(lab, monkeypatch)


def test_a_socket_inside_a_bound_back_project_is_still_in_the_inventory(media_lab, monkeypatch):
    """Condition 4: the inventory is checked in the finished sandbox, after the bind-back, so a socket inside the
    project tree that reaches a credential (here a synthetic one the launching environment names as its agent) still
    fails the launch."""
    lab, _ = media_lab
    path = lab.repo / "tools" / "synthetic.sock"
    with listening(path):
        with pytest.raises(C.ContainmentUnavailable, match="credential socket is reachable") as refused:
            establish(lab, monkeypatch, env={"SSH_AUTH_SOCK": str(path)})
    row = refused.value.details["self_test"]["rows"]["2"]
    assert (str(path), sockets.CREDENTIAL) in [(s["path"], s["class"]) for s in row["sockets"]]


# ------------------------------------------------------------------ an independent role's read scope (register F35)

UNIT = "T-0007"
REPORT = "INV-0001-impl-1"


def independent_lab(lab: Lab) -> Path:
    """The lab's project as an AEW root whose unit holds an implementer's report, another evaluator's verdict, a check
    log AEW wrote and the implementer's coordination thread, beside another unit's record; returns the unit's evidence
    directory."""
    thread = threads_dir(lab) / "INV-0001.jsonl"
    thread.parent.mkdir(parents=True)
    thread.write_text('{"kind": "status", "body": "the implementer\'s own account"}\n')
    unit = lab.repo / ".aew" / "evidence" / UNIT
    (unit / "logs").mkdir(parents=True)
    (unit / f"{REPORT}.md").write_text("---\nclaim: done as planned\n---\nWhy I chose this design.\n")
    (unit / "INV-0002-review-2.md").write_text("---\nclaim: an earlier verdict\n---\nFindings.\n")
    (unit / "logs" / "INV-0001-check-unit-3.log").write_text("1 passed\n")
    (lab.repo / ".aew" / "evidence" / "T-0001").mkdir()
    (lab.repo / ".aew" / "evidence" / "T-0001" / "INV-0009-discovery-1.md").write_text("another unit's record\n")
    return unit


def threads_dir(lab: Lab) -> Path:
    from aew.coordination import layout as coordination

    return lab.repo / ".aew" / coordination.threads_rel(UNIT)


def independent_layout(lab: Lab, role: str, *, scope: str = "ticket", work_unit: str | None = UNIT) -> C.Layout:
    lab.run.mkdir(parents=True, exist_ok=True)
    return C.for_run(role=role, scope=scope, workspace=str(lab.ws), run_dir=lab.run, scratch=str(lab.run / "scratch"),
                     bridge_dir=None, policy=None, home=str(lab.home), project=str(lab.repo), runs=str(lab.run.parent),
                     env=lab.launching_env(), work_unit=work_unit, aew_root=str(lab.repo / ".aew"))


@pytest.mark.parametrize("role, scope", [("reviewer", "ticket"), ("reviewer", "plan_assessment"),
                                         ("verifier", "ticket"), ("verifier", "integration")])
def test_an_independent_roles_run_cannot_open_its_units_records_and_still_reads_its_check_logs(lab, role, scope):
    """A reviewer's, a plan assessor's and a verifier's sandbox lists none of its unit's records, the implementer's
    report and another evaluator's verdict among them, nor its unit's coordination threads, and a record written there
    after the launch is not seen either; the unit's check logs (AEW's own output) are there, read-only, and the
    workspace with the change is read. The self-test's row 7 passes the layout."""
    unit = independent_lab(lab)
    layout = independent_layout(lab, role, scope=scope)
    threads = threads_dir(lab)
    assert layout.withheld == (str(unit.resolve()), str(threads.resolve()))
    assert lab.sh(layout, f"ls -A {threads}; cat {threads / 'INV-0001.jsonl'} 2>/dev/null || echo no-thread").stdout \
        == "no-thread\n"
    (unit / "INV-0003-verify-4.md").write_text("---\nclaim: a verdict recorded during the run\n---\n")
    log = unit / "logs" / "INV-0001-check-unit-3.log"
    res = lab.sh(layout, f"ls {unit}; cat {unit / (REPORT + '.md')} 2>/dev/null || echo no-report; "
                         f"cat {unit / 'INV-0003-verify-4.md'} 2>/dev/null || echo no-verdict; cat {log}; "
                         f"(echo x >> {log}) 2>/dev/null || echo log-read-only; cat f.txt")
    assert res.stdout.splitlines() == ["logs", "no-report", "no-verdict", "1 passed", "log-read-only", "base"], (
        res.stdout + res.stderr)
    later = unit / "logs" / "INV-0004-check-unit-5.log"  # a check the run asks for writes its log during the run
    later.write_text("2 passed\n")
    assert lab.sh(layout, f"cat {later}").stdout == "2 passed\n"
    other = lab.repo / ".aew" / "evidence" / "T-0001" / "INV-0009-discovery-1.md"
    assert lab.sh(layout, f"cat {other}").stdout == "another unit's record\n"  # not the same work: not withheld
    assert log.read_text() == "1 passed\n"
    test = probe.self_test(layout, sentinel_dir=lab.outside, sibling_dir=lab.root)
    assert test["ok"] is True, test["reason"]
    row = test["rows"]["7"]
    assert row["ok"] and row["withheld"] == {
        str(unit.resolve()): {"listing": ["logs"], "type": "tmpfs", "readonly": True},
        str(threads.resolve()): {"listing": [], "type": "tmpfs", "readonly": True}}


def test_an_independent_roles_mask_is_made_for_a_unit_with_no_evidence_yet(lab):
    """A verifier dispatched before its unit has any record still has the mask: the directory is made at the launch,
    so a record written later lands behind it."""
    (lab.repo / ".aew").mkdir()
    layout = independent_layout(lab, "verifier")
    unit = lab.repo / ".aew" / "evidence" / UNIT
    assert (unit / "logs").is_dir() and threads_dir(lab).is_dir()
    assert layout.withheld == (str(unit.resolve()), str(threads_dir(lab).resolve()))
    (unit / f"{REPORT}.md").write_text("written after the launch\n")
    assert lab.sh(layout, f"ls -A {unit}").stdout.split() == ["logs"]


def test_an_implementer_and_a_sandbox_with_no_unit_withhold_nothing_and_row_7_says_so(lab):
    """The implementer reads its own unit's records, and a sandbox no dispatched run is in (a check's own, `aew
    doctor`'s) has no unit to withhold; row 7 records that it claims nothing."""
    unit = independent_lab(lab)
    for layout in (independent_layout(lab, "implementer"), independent_layout(lab, "reviewer", work_unit=None)):
        assert layout.withheld == ()
        assert lab.sh(layout, f"cat {unit / (REPORT + '.md')}").stdout.endswith("Why I chose this design.\n")
        row = probe.self_test(layout, sentinel_dir=lab.outside, sibling_dir=lab.root)["rows"]["7"]
        assert row["ok"] and row["claim"] == f"none: the {layout.role}'s run withholds no evidence"


def test_a_root_launch_never_keeps_capabilities_inside_the_sandbox(lab):
    """Whoever launches it, the contained process holds no capability, so it cannot remount a read-only bind writable
    or unmount a mask: the kernel refuses both. Run as root (a dev container, a CI job, a cloud VM) this is the case
    bubblewrap would otherwise leave every capability in; run as another user it holds none either way."""
    layout = lab.layout()
    res = lab.sh(layout, f"grep -E '^Cap(Inh|Prm|Eff|Amb):' /proc/self/status; "
                         f"mount -o remount,bind,rw {lab.repo} 2>/dev/null && echo remounted; "
                         f"umount {lab.home / '.ssh'} 2>/dev/null && echo unmasked; "
                         f"(printf x > {lab.repo}/f.txt) 2>/dev/null || echo read-only")
    caps = dict(line.split(":\t") for line in res.stdout.splitlines() if line.startswith("Cap"))
    assert set(caps) == {"CapInh", "CapPrm", "CapEff", "CapAmb"} and all(int(v, 16) == 0 for v in caps.values()), (
        res.stdout + res.stderr)
    assert res.stdout.splitlines()[-1] == "read-only" and "remounted" not in res.stdout
    assert "unmasked" not in res.stdout and (lab.repo / "f.txt").read_text() == "base\n"
    assert lab.sh(layout, f"ls -A {lab.home / '.ssh'}").stdout == ""
    assert probe.self_test(layout, sentinel_dir=lab.outside, sibling_dir=lab.root)["rows"]["8"]["ok"] is True


def test_row_8_fails_a_sandbox_whose_process_holds_a_capability(lab, monkeypatch):
    """The row reads the sandbox, not the argv: a sandbox that hands its process every capability (``--cap-add ALL``
    after the layout's drop, in a user namespace of its own when the launcher is not root) fails the self-test."""
    layout = lab.layout()
    argv = probe.bwrap_argv

    def granting(*args, **kw):
        out = argv(*args, **kw)
        at = out.index("--")
        return [*out[:at], "--cap-add", "ALL", *out[at:]]

    monkeypatch.setattr(probe, "bwrap_argv", granting)
    test = probe.self_test(layout, sentinel_dir=lab.outside, sibling_dir=lab.root)
    assert test["ok"] is False and "row 8 (capabilities)" in test["reason"], test["reason"]
    assert "holds capabilities (CapEff" in test["rows"]["8"]["reason"]


def test_row_7_fails_a_reviewers_layout_that_shows_its_units_records(lab):
    """The row reads the sandbox, not the layout's word: a reviewer's layout that lost its mask (the directory still
    named as withheld) shows the unit's records inside, and row 7 fails the launch's self-test."""
    unit = independent_lab(lab)
    layout = independent_layout(lab, "reviewer")
    lost = dataclasses.replace(layout, hide_runs=tuple(h for h in layout.hide_runs if h not in layout.withheld))
    test = probe.self_test(lost, sentinel_dir=lab.outside, sibling_dir=lab.root)
    assert test["ok"] is False and "row 7 (independent_reads)" in test["reason"]
    assert f"{REPORT}.md" in test["rows"]["7"]["reason"] and "not a read-only tmpfs" in test["rows"]["7"]["reason"]
    assert str(unit.resolve()) in test["rows"]["7"]["reason"]


def test_a_work_unit_that_is_not_an_id_refuses_the_independent_roles_launch(lab):
    (lab.repo / ".aew").mkdir()
    with pytest.raises(C.ContainmentUnavailable, match="is not a unit's id") as refused:
        independent_layout(lab, "reviewer", work_unit="../T-0001")
    assert refused.value.details["reason"] == "not_a_work_unit"
