"""AEW layout and synthetic system-configuration mounts for Linux measurements."""

from __future__ import annotations

import json
import os
import shutil
import socket
import socketserver
import sys
import threading
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any

from probe_support import Refused, within

if TYPE_CHECKING:
    from probe import Lab

SYSTEM = Path("/etc/codex")
WINDOWS_SYSTEM = r"%ProgramData%\OpenAI\Codex"


def clean_system_mounts() -> list[str]:
    return ["--tmpfs", str(SYSTEM)] if os.path.lexists(SYSTEM) else []


def planted_system_mounts(plant: Path) -> tuple[list[str], str]:
    if SYSTEM.is_dir():
        return ["--ro-bind", str(plant), str(SYSTEM)], "read-only bind over /etc/codex"
    etc = Path("/etc")
    args = ["--tmpfs", str(etc)]
    for entry in sorted(etc.iterdir()):
        if entry.is_symlink():
            args.extend(("--symlink", os.readlink(entry), str(entry)))
        else:
            args.extend(("--ro-bind", str(entry), str(entry)))
    args.extend(("--ro-bind", str(plant), str(SYSTEM)))
    return args, "tmpfs /etc with individual read-only binds and preserved symlinks"


def pinned_source(lab: Lab) -> Path:
    if lab.aew_src is None:
        raise Refused("this case requires --aew-src")
    source = lab.aew_src.resolve()
    if not (source / "aew" / "__init__.py").is_file():
        raise Refused("--aew-src does not name the pinned src directory")
    if sys.path[0] != str(source):
        sys.path.insert(0, str(source))
    import aew

    if not aew.__file__ or not within(aew.__file__, source):
        raise Refused("aew resolved outside --aew-src")
    return Path(aew.__file__).resolve()


def require_layout(layout: Any, label: dict[str, Any]) -> None:
    from aew.harness.containment import ISOLATED, PROXY_ONLY, weaker

    if layout is None or layout.network not in {ISOLATED, PROXY_ONLY} or weaker(label):
        raise Refused("a required layout with a private network was not established")


def confinement_reading(sentinel: Path, expected: bytes, inside_visible: bool | None) -> dict[str, bool | None]:
    return {"outside_sentinel_visible": inside_visible,
            "outside_confined": sentinel.is_file() and sentinel.read_bytes() == expected}


def _forward(stack: ExitStack, path: Path, port: int) -> None:
    from aew.harness.containment.shim import splice

    class Forwarder(socketserver.BaseRequestHandler):
        def handle(self) -> None:
            with socket.create_connection(("127.0.0.1", port), timeout=5) as connector:
                connector.settimeout(None)
                splice(self.request, connector)

    server = socketserver.ThreadingUnixStreamServer(str(path), Forwarder)
    server.daemon_threads = True
    path.chmod(0o600)
    stack.callback(server.server_close)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    stack.callback(server.shutdown)


@contextmanager
def _tree(lab: Lab, layout: Any) -> Iterator[None]:
    """A Linux process group ends with its last process. Give each independent launch its own tree."""
    from aew.harness import procs

    tree = procs.ProcessTree(layout, require_layout=True)
    lab.tree = tree
    try:
        yield
    finally:
        tree.kill()
        lab.tree = None


@contextmanager
def layout_run(lab: Lab, case: str) -> Iterator[tuple[dict[str, Any], Path, bytes]]:
    if sys.platform != "linux":
        raise Refused("the AEW layout is Linux-only")
    source_file = pinned_source(lab)
    from aew.errors import ContainmentUnavailable
    from aew.harness import agentenv, bridge, containment
    from aew.harness.containment import netns

    work = lab.work / case
    project, scratch, run = work / "project", work / "scratch", work / "runs" / "run"
    for path in (project, scratch, run):
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    sentinel = project / "host-sentinel"
    expected = b"unchanged on the host\n"
    sentinel.write_bytes(expected)
    copy = lab.repo / "probe-src"
    shutil.copytree(source_file.parent, copy / "aew", ignore=shutil.ignore_patterns("__pycache__"),
                    dirs_exist_ok=True)
    home = run / "harness" / ".probe-codex"
    home.mkdir(mode=0o700, parents=True)
    home_env = lab.env(home)
    previous = lab.repo, lab.wrap, lab.tree, lab.shell_set, lab.provider_url, lab.refusal_url, lab.exe
    with ExitStack() as stack:
        custody = bridge.BridgeServer(lambda op, _: {"role": "implementer", "invocation": "probe", "op": op},
                                      {"whoami": bridge.OPERATIONS["whoami"]})
        custody.start()
        stack.callback(custody.close)
        env = agentenv.build(home_env, endpoint=custody.address, key_hex=custody.key_hex,
                             invocation="probe", run="probe", work_unit="probe", scratch=str(scratch))
        # Establish masks for the launching process. The child's synthetic HOME is writable harness state.
        hide = [str(SYSTEM)] if os.path.lexists(SYSTEM) else []
        policy = {"containment": {"mode": "required", "network": {"mode": "isolated"}, "hide": hide}}
        try:
            try:
                layout, label = containment.establish(role="implementer", scope="ticket", workspace=str(lab.repo),
                                                      run_dir=run, scratch=str(scratch), policy=policy,
                                                      project=str(project), bridge_dir=custody.private_dir,
                                                      bridge=custody.address, env=lab.isolation.parent)
            except ContainmentUnavailable as exc:
                raise Refused(f"required AEW layout unavailable: {exc}") from exc
            require_layout(layout, label)
            network = netns.RunNetwork(layout)
            stack.callback(network.close)
            assert layout.net_dir is not None
            outlegs = []
            for name, inside, outside in (("model", netns.PROVIDER_PORT, lab.model._server.server_port),
                                          ("refuse", netns.PROVIDER_PORT + 1, lab.refuser.server.server_port)):
                pipe = Path(layout.net_dir) / f"{name}.sock"
                _forward(stack, pipe, outside)
                outlegs.append(netns.relay_leg(inside, str(pipe)))
            lab.wrap = netns.shim_argv({"in": [], "out": outlegs}, [])
            lab.shell_set = {name: env[name] for name in (bridge.ENV_ENDPOINT, bridge.ENV_KEY)}
            lab.shell_set["PYTHONPATH"] = str(copy)
            lab.provider_url = f"http://127.0.0.1:{netns.PROVIDER_PORT}/v1"
            lab.refusal_url = f"http://127.0.0.1:{netns.PROVIDER_PORT + 1}"
            lab.case_home = home
            checks = [
                *[str(p / ".codex" / "auth.json") for p in lab.isolation.homes],
                str(home / "auth.json"),
            ]
            preflight = (
                "import os, sys; "
                "interfaces = {line.split(':', 1)[0].strip() for line in open('/proc/net/dev').readlines()[2:]}; "
                "sys.exit(int(interfaces != {'lo'} or not os.path.isfile(sys.argv[1]) "
                "or any(os.path.lexists(p) for p in sys.argv[2:])))"
            )
            with _tree(lab, layout):
                health = lab.execute(home, [sys.executable, "-B", "-I", "-c", preflight, lab.codex, *checks])
            if health.returncode:
                raise Refused("the layout preflight could not confirm the binary, login mask, and loopback network")
            with _tree(lab, layout):
                bwrap = lab.execute(home, [layout.bwrap, "--version"])
            rules = Path("/proc/sys/user/max_user_namespaces")
            facts = {"layout": label, "aew_file": str(source_file), "aew_source_placement": "workspace copy",
                     "codex_path": lab.codex, "kernel": os.uname().release, "bwrap": bwrap.stdout.strip(),
                     "max_user_namespaces": rules.read_text(encoding="ascii").strip() if rules.is_file() else None,
                     "network_mode": layout.network}
            lab.network.update(facts)
            with _tree(lab, layout):
                yield {"bridge": custody, "layout": label}, sentinel, expected
        finally:
            lab.repo, lab.wrap, lab.tree, lab.shell_set, lab.provider_url, lab.refusal_url, lab.exe = previous
            lab.case_home = None
            sentinel.unlink(missing_ok=True)


def sandbox_sections(case: str, bridge_address: str, workspace: Path) -> tuple[str, ...]:
    if case == "sandbox.c":
        return ()
    lines = ["", "[sandbox_workspace_write]", f"network_access = {str(case == 'sandbox.a').lower()}",
             f"writable_roots = [{json.dumps(str(workspace))}]"]
    if case == "sandbox.b":
        # The permissions profile ships the per-socket grant on the pinned version.
        return ("", "[permissions.probe]", 'extends = ":workspace"', "", "[permissions.probe.network]",
                "enabled = true", "allow_upstream_proxy = false", "domains = {}",
                "", "[permissions.probe.network.unix_sockets]", f"{json.dumps(bridge_address)} = \"allow\"")
    return tuple(lines)
