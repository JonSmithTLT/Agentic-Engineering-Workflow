"""Isolated launch environments, network observations, and public records."""

from __future__ import annotations

import ast
import ctypes
import hashlib
import ipaddress
import json
import os
import re
import socket
import subprocess
import sys
import threading
from collections.abc import Mapping
from ctypes import wintypes
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
REFRESH = "CODEX_REFRESH_TOKEN_URL_OVERRIDE"
PROXIES = {"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"}
WINDOWS = {
    "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "SYSTEMDRIVE", "NUMBER_OF_PROCESSORS",
    "PROCESSOR_ARCHITECTURE", "PROCESSOR_IDENTIFIER", "OS", "PROGRAMFILES", "PROGRAMFILES(X86)",
    "PROGRAMW6432", "COMMONPROGRAMFILES", "COMMONPROGRAMFILES(X86)", "COMMONPROGRAMW6432",
}
PORTABLE = {"PATH", "LANG", "LANGUAGE", "TERM", "SHELL", "TZ"}
HOME_VARS = ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA")
NETWORK_MODE_WIN = "configuration only; netstat connections are sampled"


class Refused(RuntimeError):
    """The probe cannot establish its launch conditions."""


def private_directory(path: Path) -> None:
    """Create a case home for its owner and the OS account."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if sys.platform != "win32":
        path.mkdir(mode=0o700, exist_ok=True)
        return
    if path.is_dir():
        return

    class SecurityAttributes(ctypes.Structure):
        _fields_ = [("length", wintypes.DWORD), ("descriptor", ctypes.c_void_p), ("inherit", wintypes.BOOL)]

    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    convert = advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW
    convert.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p)
    descriptor = ctypes.c_void_p()
    if not convert("D:P(A;OICI;FA;;;OW)(A;OICI;FA;;;SY)", 1, ctypes.byref(descriptor), None):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        attrs = SecurityAttributes(ctypes.sizeof(SecurityAttributes), descriptor, False)
        kernel.CreateDirectoryW.argtypes = (wintypes.LPCWSTR, ctypes.POINTER(SecurityAttributes))
        if not kernel.CreateDirectoryW(str(path), ctypes.byref(attrs)):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        kernel.LocalFree.argtypes = (ctypes.c_void_p,)
        kernel.LocalFree.restype = ctypes.c_void_p
        kernel.LocalFree(descriptor)


def qualification_values() -> tuple[str, str]:
    """Read the pack's literal constants without importing its product dependencies."""
    path = ROOT / "tools" / "harness_qualify" / "codex.py"
    constants = {}
    for node in ast.parse(path.read_bytes()).body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in {"KEY_VAR", "SYNTHETIC_KEY"}:
                    constants[target.id] = ast.literal_eval(node.value)
    return constants["KEY_VAR"], constants["SYNTHETIC_KEY"]


def realpath(path: str | Path) -> Path:
    return Path(os.path.normcase(os.path.realpath(path)))


def within(path: str | Path, root: str | Path) -> bool:
    return realpath(path).is_relative_to(realpath(root))


def provider_name(name: str) -> bool:
    name = name.upper()
    return (name.startswith(("OPENAI_", "AZURE_OPENAI")) or name.endswith(("_API_KEY", "_TOKEN"))
            or name in {REFRESH, "NO_PROXY"})


class Isolation:
    def __init__(self, parent: Mapping[str, str], *, windows: bool | None = None) -> None:
        self.parent = dict(parent)
        self.windows = sys.platform == "win32" if windows is None else windows
        self.homes = {realpath(os.path.expanduser("~"))}
        if self.windows and self.parent.get("USERPROFILE"):
            self.homes.add(realpath(self.parent["USERPROFILE"]))
        self.key_var, self.key = qualification_values()
        self.prior_home = self.parent.get("CODEX_HOME")
        self.real_login_present = any(os.path.lexists(p / ".codex" / "auth.json") for p in self.homes)
        self.fact: dict[str, Any] = {"refused": False}
        if self.windows:
            self.fact["real_login_present"] = self.real_login_present

    def verify_parent(self, *, linux_child: bool = False) -> None:
        if any(name.upper() == "CODEX_HOME" for name in self.parent):
            raise Refused("remove inherited CODEX_HOME before starting the probe")
        names = sorted(name for name in self.parent if provider_name(name))
        if names:
            raise Refused("provider or redirect variable set in parent: " + ", ".join(names))
        if linux_child and self.real_login_present:
            raise Refused("real Codex authentication is visible under <home>/.codex")

    def verify_home(self, home: Path) -> None:
        blocked: list[str | Path] = [p / ".codex" for p in self.homes]
        if self.prior_home:
            blocked.append(self.prior_home)
        if any(within(home, parent) for parent in blocked):
            raise Refused("case CODEX_HOME overlaps a parent Codex home")

    def safe_os(self) -> dict[str, str]:
        keep = PORTABLE | WINDOWS if self.windows else PORTABLE
        return {key: value for key, value in self.parent.items()
                if key.upper() in keep or (not self.windows and key.startswith("LC_"))}

    def environment(self, home: Path, refusal_url: str, *, fake_key: bool = True) -> dict[str, str]:
        self.verify_home(home)
        self.verify_parent()
        private = home.parent / ".environment"
        for directory in (private, *(private / name.lower() for name in HOME_VARS), private / "tmp"):
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        env = self.safe_os()
        env.update({"CODEX_HOME": str(home), "PYTHONUTF8": "1", "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_TERMINAL_PROMPT": "0", "TMPDIR": str(private / "tmp")})
        env["HOME"] = str(private / "home")
        env[REFRESH] = f"{refusal_url}/oauth/token"
        if fake_key:
            env[self.key_var] = self.key
        if self.windows:
            env.update({name: str(private / name.lower()) for name in HOME_VARS})
            env.update({name: str(private / "tmp") for name in ("TEMP", "TMP")})
            drive, tail = os.path.splitdrive(env["USERPROFILE"])
            env.update({"HOMEDRIVE": drive, "HOMEPATH": tail, "PROGRAMDATA": str(private / "programdata"),
                        "PUBLIC": str(private / "public")})
            env.update({name: refusal_url for name in PROXIES})
        self.verify_child(home, env, refusal_url)
        return env

    def verify_child(self, home: Path, env: Mapping[str, str], refusal_url: str) -> None:
        self.verify_home(home)
        approved = {self.key_var: self.key, REFRESH: f"{refusal_url}/oauth/token"}
        if self.windows:
            approved.update({name: refusal_url for name in PROXIES})
        for name, value in env.items():
            if (provider_name(name) or name.upper() in PROXIES or name == self.key_var) and approved.get(name) != value:
                raise Refused(f"unexpected provider or redirect variable in child: {name}")
        for name in (*HOME_VARS, "CODEX_HOME"):
            if value := env.get(name):
                paths = (Path(value) / "auth.json", Path(value) / ".codex" / "auth.json")
                if any(os.path.lexists(p) for p in paths):
                    raise Refused(f"Codex authentication is visible from {name}")

    def settled_home(self, home: Path, response: Mapping[str, Any]) -> None:
        settled = (response.get("result") or {}).get("codexHome")
        if not isinstance(settled, str) or not settled or realpath(settled) != realpath(home):
            raise Refused("initialize did not confirm the case CODEX_HOME")


def scrub(value: Any, homes: set[Path], parent: Mapping[str, str]) -> Any:
    entries = [(str(p), "<home>") for p in homes]
    entries.extend((str(p).replace("\\", "/"), "<home>") for p in homes)
    entries.extend((str(p).replace("\\", "\\\\"), "<home>") for p in homes)
    names = {parent.get(name) for name in ("USER", "USERNAME", "LOGNAME")}
    names.update(p.name for p in homes)
    entries.extend((name, "<user>") for name in names if name)
    hostnames = {socket.gethostname(), parent.get("COMPUTERNAME"), parent.get("HOSTNAME")}
    entries.extend((name, "<host>") for name in hostnames if name)
    replacements = {name.casefold(): replacement for name, replacement in entries if name}
    words = "|".join(re.escape(name) for name in sorted(replacements, key=len, reverse=True))
    pattern = re.compile(r"(?<!\w)(?:" + words + r")(?!\w)", re.I)

    def clean(item: Any) -> Any:
        if isinstance(item, str):
            return pattern.sub(lambda match: replacements[match[0].casefold()], item)
        if isinstance(item, dict):
            return {k: clean(v) for k, v in item.items()}
        if isinstance(item, (list, tuple)):
            return [clean(v) for v in item]
        return item

    return clean(value)


def write_json(path: Path, value: Any) -> None:
    path.write_bytes((json.dumps(value, indent=2, default=str) + "\n").encode())


def sha256(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def git_blob(path: Path) -> str:
    data = path.read_bytes()
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data, usedforsecurity=False).hexdigest()


def write_manifest(root: Path, files: list[Path]) -> None:
    write_json(root / "manifest.json", {p.relative_to(root).as_posix(): sha256(p) for p in sorted(files)})


def loopback_namespace() -> bool:
    path = Path("/proc/net/dev")
    return path.is_file() and {line.split(":", 1)[0].strip() for line in
                               path.read_text(encoding="ascii").splitlines()[2:]} == {"lo"}


class _ProcessEntry(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                ("parent_pid", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD),
                ("image", wintypes.WCHAR * 260)]


def windows_parents() -> dict[int, int]:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snapshot = kernel.CreateToolhelp32Snapshot(2, 0)
    if snapshot == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    kernel.Process32FirstW.argtypes = kernel.Process32NextW.argtypes = (
        wintypes.HANDLE, ctypes.POINTER(_ProcessEntry))
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    entry = _ProcessEntry(size=ctypes.sizeof(_ProcessEntry))
    parents = {}
    try:
        active = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while active:
            parents[entry.pid] = entry.parent_pid
            active = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snapshot)
    return parents


def descendants(roots: set[int], parents: Mapping[int, int]) -> set[int]:
    found = set(roots)
    while children := {child for child, parent in parents.items() if parent in found and child not in found}:
        found.update(children)
    return found


def non_loopback(text: str, pids: set[int]) -> set[str]:
    found = set()
    for line in text.splitlines():
        row = line.split()
        if len(row) != 5 or row[0] != "TCP" or not row[-1].isdigit() or int(row[-1]) not in pids:
            continue
        address, _, _port = row[2].rpartition(":")
        try:
            ip = ipaddress.ip_address(address.strip("[]").split("%", 1)[0])
        except ValueError:
            continue
        mapped = getattr(ip, "ipv4_mapped", None) or ip
        if not mapped.is_loopback and not mapped.is_unspecified:
            found.add(row[2])
    return found


class NetworkSampler:
    def __init__(self, process: subprocess.Popen[Any], env: dict[str, str]) -> None:
        self.seen: set[str] = set()
        self.samples = 0
        self.error: str | None = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._read, args=(process, env), daemon=True)
        self._thread.start()

    def _read(self, process: subprocess.Popen[Any], env: dict[str, str]) -> None:
        pid = process.pid
        netstat = Path(env["SYSTEMROOT"]) / "System32" / "netstat.exe"
        tracked = {pid}
        while not self._stop.is_set():
            try:
                parents = windows_parents()
                tracked = descendants((tracked & parents.keys()) | {pid}, parents)
                result = subprocess.run([str(netstat), "-ano"], capture_output=True, text=True, errors="replace",
                                        timeout=2, env=env, creationflags=NO_WINDOW, check=True)
                self.seen.update(non_loopback(result.stdout, tracked))
                self.samples += 1
                if process.poll() is not None and tracked == {pid}:
                    return
            except (OSError, subprocess.SubprocessError) as exc:
                self.error = type(exc).__name__
                return
            self._stop.wait(0.2)

    def close(self) -> dict[str, Any]:
        self._stop.set()
        self._thread.join()
        return {"samples": self.samples, "sampled_non_loopback": sorted(self.seen), "sample_error": self.error}
