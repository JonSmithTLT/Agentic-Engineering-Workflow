"""Process-tree ownership for harness runs (ADR-0009), independent of any harness-specific lease.

The run supervisor starts every harness process through a :class:`ProcessTree`:

* **Windows:** the processes are created suspended, assigned to a job object with
  ``JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`` and then resumed, so no descendant can start outside the job.
  ``kill()`` terminates the job; if the supervisor dies, the OS closes its only job handle and kills
  every process in the job. The job does not allow breakaway.
* **POSIX:** the processes share one new process group, and a small *sentinel* outside the group kills
  the whole group when the supervisor's pipe to it closes, including when the supervisor is killed. (No
  ``preexec_fn``: the supervisor is multi-threaded.) A descendant that calls ``setsid`` escapes the group
  (documented residual; authority is unaffected, because authority lives in the credential).
* **Linux, contained (M4-B):** a tree built with a :class:`~aew.harness.containment.Layout` starts every process
  inside that bubblewrap sandbox, in its own PID namespace. The recorded pid is bubblewrap's host pid, which leads
  the process group; killing it ends the namespace, including a descendant that called ``setsid``. A tree that
  requires a layout and has none refuses to spawn: there is no per-call way to start an uncontained process.
* **Linux, a network of its own (F28; STG-05 CS-3b):** the tree also owns the run's network
  (``containment.netns.RunNetwork``): a spawn that asks for it starts the harness under the in-sandbox shim, in the
  same sandbox, and ``kill()`` closes the provider relay and the egress proxy too. Ending the run ends all of them.

Also: detached spawning of the supervisor itself, liveness by pid, and process suspension (tests).
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal, TypedDict

IS_WINDOWS = sys.platform == "win32"
CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_SUSPENDED = 0x00000004
CREATE_BREAKAWAY_FROM_JOB = 0x01000000

_SessionStdKind = Literal["console", "redirected"] | None


class _SessionStdKwargs(TypedDict, total=False):
    stdin: int | None
    stdout: int | None
    stderr: int | None


if sys.platform == "win32":  # pragma: windows-only
    import ctypes
    import msvcrt
    from ctypes import wintypes

    class _ProcessEntry(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _ntdll = ctypes.WinDLL("ntdll")
    _k32.CreateJobObjectW.restype = wintypes.HANDLE
    _k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    _k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    _k32.SetInformationJobObject.restype = wintypes.BOOL
    _k32.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                               ctypes.c_void_p]
    _k32.QueryInformationJobObject.restype = wintypes.BOOL
    _k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    _k32.AssignProcessToJobObject.restype = wintypes.BOOL
    _k32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _k32.TerminateJobObject.restype = wintypes.BOOL
    _k32.OpenProcess.restype = wintypes.HANDLE
    _k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    _k32.GetExitCodeProcess.restype = wintypes.BOOL
    _k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _k32.TerminateProcess.restype = wintypes.BOOL
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]
    _k32.CloseHandle.restype = wintypes.BOOL
    _k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    _k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ProcessEntry)]
    _k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ProcessEntry)]
    _k32.GetProcessTimes.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.FILETIME),
                                     ctypes.POINTER(wintypes.FILETIME), ctypes.POINTER(wintypes.FILETIME),
                                     ctypes.POINTER(wintypes.FILETIME)]
    _k32.GetProcessTimes.restype = wintypes.BOOL
    _k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    _k32.WaitForSingleObject.restype = wintypes.DWORD
    _k32.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    _k32.GetConsoleMode.restype = wintypes.BOOL
    _ntdll.NtResumeProcess.argtypes = [wintypes.HANDLE]
    _ntdll.NtSuspendProcess.argtypes = [wintypes.HANDLE]

    _KILL_ON_JOB_CLOSE = 0x2000
    _EXTENDED_LIMIT_INFORMATION = 9
    _BASIC_ACCOUNTING_INFORMATION = 1
    _PROCESS_TERMINATE = 0x0001
    _PROCESS_SUSPEND_RESUME = 0x0800
    _PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    _SYNCHRONIZE = 0x00100000
    _WAIT_TIMEOUT = 0x102
    _STILL_ACTIVE = 259

    class _IoCounters(ctypes.Structure):
        _fields_ = [(n, ctypes.c_ulonglong) for n in ("r", "w", "o", "rb", "wb", "ob")]

    class _BasicLimit(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong), ("PerJobUserTimeLimit", ctypes.c_longlong),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class _ExtendedLimit(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", _BasicLimit), ("IoInfo", _IoCounters),
                    ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

    class _BasicAccounting(ctypes.Structure):
        _fields_ = [("TotalUserTime", ctypes.c_longlong), ("TotalKernelTime", ctypes.c_longlong),
                    ("ThisPeriodTotalUserTime", ctypes.c_longlong), ("ThisPeriodTotalKernelTime", ctypes.c_longlong),
                    ("TotalPageFaultCount", wintypes.DWORD), ("TotalProcesses", wintypes.DWORD),
                    ("ActiveProcesses", wintypes.DWORD), ("TotalTerminatedProcesses", wintypes.DWORD)]

    def _winerr(what: str) -> OSError:
        code = ctypes.get_last_error()
        return OSError(code, f"{what} failed (winerror {code})")

    def _created(pid: int) -> int | None:
        """The process's creation time, in 100 ns since 1601-01-01: absolute, so no clock change moves it."""
        h = _k32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            return None
        try:
            created = wintypes.FILETIME()
            others = [wintypes.FILETIME() for _ in range(3)]
            if not _k32.GetProcessTimes(h, ctypes.byref(created), *(ctypes.byref(o) for o in others)):
                return None
            return (created.dwHighDateTime << 32) | created.dwLowDateTime
        finally:
            _k32.CloseHandle(h)

    def _windows_std_kind(fd: int) -> _SessionStdKind:
        """Classify the OS handle behind a standard descriptor."""
        try:
            handle = msvcrt.get_osfhandle(fd)
        except OSError:
            return None
        if handle in (0, -1, -2):  # Null, invalid, or the CRT's unattached descriptor.
            return None
        mode = wintypes.DWORD()
        return "console" if _k32.GetConsoleMode(handle, ctypes.byref(mode)) else "redirected"


_SENTINEL = (
    "import os, signal, sys\n"
    "pgid = int(sys.argv[1])\n"
    "sys.stdin.buffer.read()\n"           # returns at EOF: the supervisor exited or was killed
    "try:\n    os.killpg(pgid, signal.SIGKILL)\nexcept OSError:\n    pass\n"
)


class ProcessTree:
    """Every harness process of one run. ``kill()`` ends all of them, and closes the tree: it starts nothing after
    (M4-B review: a check registered before its run ended must not start after). The supervisor's death also ends them.

    ``layout`` contains every process the tree starts (Linux). ``require_layout`` makes a tree without one refuse
    to start anything (fail closed until the run's containment is decided). ``network`` is the run's network, which
    the tree closes when it is killed."""

    def __init__(self, layout: Any = None, *, require_layout: bool = False, network: Any = None) -> None:
        if layout is not None and sys.platform == "win32":  # pragma: windows-only
            raise ValueError("filesystem containment layouts are Linux-only")
        self.layout = layout
        self.require_layout = require_layout
        self.network = network
        self.pids: list[int] = []
        self.closed = False
        self._mu = threading.Lock()  # spawn and kill are atomic with respect to each other
        self._job: Any = None
        self._pgid: int | None = None
        self._sentinel: subprocess.Popen[bytes] | None = None
        if sys.platform == "win32":  # pragma: windows-only
            job = _k32.CreateJobObjectW(None, None)
            if not job:
                raise _winerr("CreateJobObject")
            info = _ExtendedLimit()
            info.BasicLimitInformation.LimitFlags = _KILL_ON_JOB_CLOSE
            if not _k32.SetInformationJobObject(job, _EXTENDED_LIMIT_INFORMATION, ctypes.byref(info),
                                                ctypes.sizeof(info)):
                raise _winerr("SetInformationJobObject")
            self._job = job

    def spawn(self, argv: list[str], *, network_shim: bool = False, **kwargs: Any) -> subprocess.Popen[Any]:
        """Start ``argv`` in the tree. ``network_shim``: under the run's network shim, which gives a harness that
        serves on its loopback (or calls its provider) the legs its network names; without a network of its own the
        harness starts as it is."""
        with self._mu:
            if self.closed:
                raise OSError("this process tree was killed and starts nothing more")
            if network_shim and self.network is not None:
                argv = self.network.shim_argv(list(argv))
            return self._spawn(argv, **kwargs)

    def _spawn(self, argv: list[str], **kwargs: Any) -> subprocess.Popen[Any]:
        if self.layout is not None:  # pragma: posix-only
            from aew.harness.containment import bwrap_argv

            argv = bwrap_argv(self.layout, list(argv), cwd=kwargs.get("cwd"),
                              path=(kwargs.get("env") or {}).get("PATH"))
        elif self.require_layout:
            from aew.errors import ContainmentUnavailable

            raise ContainmentUnavailable("this process tree requires filesystem containment and has no layout")
        if sys.platform == "win32":  # pragma: windows-only
            flags = kwargs.pop("creationflags", 0) | CREATE_SUSPENDED | CREATE_NO_WINDOW
            proc = subprocess.Popen(argv, creationflags=flags, **kwargs)
            handle = int(proc._handle)  # type: ignore[attr-defined]
            if not _k32.AssignProcessToJobObject(self._job, handle):
                err = _winerr("AssignProcessToJobObject")
                _k32.TerminateProcess(handle, 1)
                raise err
            _ntdll.NtResumeProcess(handle)
        else:  # pragma: posix-only
            if self._pgid is None:
                proc = subprocess.Popen(argv, start_new_session=True, **kwargs)
                self._pgid = proc.pid
                self._sentinel = subprocess.Popen([sys.executable, "-I", "-c", _SENTINEL, str(self._pgid)],
                                                  stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                                  stderr=subprocess.DEVNULL, start_new_session=True)
            else:
                proc = subprocess.Popen(argv, process_group=self._pgid, **kwargs)
        self.pids.append(proc.pid)
        return proc

    def _members(self) -> dict[int, str]:  # pragma: posix-only
        """Linux: each process in the tree's group and its state letter, read from ``/proc``. ``Z`` is a zombie: a
        process whose main thread has exited while another still runs also reads ``Z`` there, and is given ``R``,
        since it lists more tasks than its own (review of #608, M1)."""
        out: dict[int, str] = {}
        for name in os.listdir("/proc"):
            if name.isdigit():
                try:
                    fields = Path("/proc", name, "stat").read_bytes().decode("latin-1").rsplit(")", 1)[1].split()
                    if int(fields[2]) == self._pgid:
                        threads = fields[0] == "Z" and len(os.listdir(Path("/proc", name, "task"))) > 1
                        out[int(name)] = "R" if threads else fields[0]
                except (OSError, ValueError, IndexError):
                    continue
        return out

    def active(self) -> int:
        """Processes still running in the tree (Windows: the job's count; POSIX: 1 if the group has a member that
        runs). A zombie runs nothing, and one nobody has reaped yet keeps its group: Linux reads the members, so a
        group holding only zombies is not active (register E247). Another POSIX names no member, and answers 1 while
        the group exists.

        A limit of the reading: a member that ends and is reaped between a listing and its own read is not seen at
        all, so a chain of members that each fork and are reaped at once can hide a running one from both readings.
        ``close`` does not rest on this answer to end the tree: its sentinel kills the group whatever it was."""
        if sys.platform == "win32":  # pragma: windows-only
            if not self._job:  # closed: kill-on-close ended everything (a NULL handle would ask about our own job)
                return 0
            info = _BasicAccounting()
            if not _k32.QueryInformationJobObject(self._job, _BASIC_ACCOUNTING_INFORMATION, ctypes.byref(info),
                                                  ctypes.sizeof(info), None):
                return 0
            return int(info.ActiveProcesses)
        if self._pgid is None:
            return 0
        try:
            os.killpg(self._pgid, 0)
        except OSError:
            return 0
        if not sys.platform.startswith("linux"):
            return 1
        # Two readings, because one is not atomic: a member that forked and exited between the listing and its own
        # read would hide its child. With every member a zombie in both and none new in the second, none runs: a new
        # process in the group has a parent that ran after the first reading.
        first = self._members()
        if any(state != "Z" for state in first.values()):
            return 1
        second = self._members()
        return int(any(state != "Z" or pid not in first for pid, state in second.items()))

    def survivors(self, wait_s: float = 10.0) -> list[tuple[int, str | None]]:
        """What of the tree still runs once it was killed, each ``(pid, start_id)``, after waiting up to ``wait_s``,
        for the register of weaker contexts (G3 addendum 7, ruling 2). POSIX: its process group's members (a sandbox's
        bubblewrap among them, whose pid namespace ends with it); Windows: ``(0, None)`` while the job counts any,
        since it names none. A member that cannot be named is ``(0, None)`` too, which no check proves ended."""
        deadline = time.monotonic() + wait_s
        while self.active() and time.monotonic() < deadline:
            time.sleep(0.02)
        if not self.active():
            return []
        if sys.platform == "win32":  # pragma: windows-only
            return [(0, None)]
        out = [(pid, start_id(pid)) for pid in self._members()]
        return out or [(0, None)]

    def kill(self) -> None:
        with self._mu:
            self.closed = True
            try:
                self._kill()
            finally:
                if self.network is not None:  # the relay and the egress proxy end with the run's processes
                    self.network.close()

    def _kill(self) -> None:
        if sys.platform == "win32":  # pragma: windows-only
            if self._job:
                _k32.TerminateJobObject(self._job, 1)
            return
        if self._pgid is not None:
            try:
                os.killpg(self._pgid, signal.SIGKILL)
            except OSError:
                pass
        if self._sentinel is not None and self._sentinel.stdin:
            self._sentinel.stdin.close()  # the sentinel exits (its kill is now a no-op)

    def close(self, timeout_s: float = 10.0) -> int:
        """End every process still in the tree and wait until none runs. Returns how many were still running.

        For a tree whose owner is done with it (a check that returned): nothing it started may outlive it."""
        with self._mu:
            self.closed = True  # nothing starts in it after its owner is done with it
        left = self.active()
        if left:
            self.kill()
        deadline = time.monotonic() + timeout_s
        while self.active() and time.monotonic() < deadline:
            time.sleep(0.02)
        if sys.platform == "win32" and self._job:  # pragma: windows-only
            _k32.CloseHandle(self._job)  # KILL_ON_JOB_CLOSE: anything still there ends with the handle
            self._job = None
        elif self._sentinel is not None:
            if self._sentinel.stdin and not self._sentinel.stdin.closed:
                self._sentinel.stdin.close()
            self._sentinel.wait(timeout_s)
        if self.network is not None:
            self.network.close()
        return left


class CheckTrees:
    """The process trees of a run's running checks (M4-B review). Ending the run and registering a check are atomic:
    ``end()`` kills (and so closes) every registered tree, and a tree registered after it is killed on arrival, so
    a check whose request was in flight when the run ended starts nothing."""

    def __init__(self) -> None:
        self._mu = threading.Lock()
        self._trees: set[ProcessTree] = set()
        self._drained = threading.Condition(self._mu)
        self.ended = False
        # What a check's tree still ran when it closed, each (pid, start_id): its run's entry in the register of weaker
        # contexts stays live until each is proven ended (G3 addendum 7, ruling 2)
        self.left: list[tuple[int, str | None]] = []

    def add(self, tree: ProcessTree) -> None:
        with self._mu:
            if self.ended:
                tree.kill()
            self._trees.add(tree)

    def discard(self, tree: ProcessTree) -> None:
        with self._mu:
            self._trees.discard(tree)
            self._drained.notify_all()

    def __len__(self) -> int:
        with self._mu:
            return len(self._trees)

    def end(self, *, wait_s: float = 10.0) -> int:
        """Refuse new checks, kill the running ones and wait (bounded) until each has returned. Returns how many were
        still registered when the wait ended."""
        with self._mu:
            self.ended = True
            trees = list(self._trees)
        for tree in trees:
            tree.kill()
        with self._mu:
            self._drained.wait_for(lambda: not self._trees, timeout=wait_s)
            return len(self._trees)


# What the contained Lead's TUI sets on the operator's terminal and its own exit resets, in its order (OpenCode 2.0.18,
# captured on the Rocky 8 VM; STG-05 CS-4): synchronized output first, which a kill in mid-frame leaves on and some
# terminals then stop drawing, then the SGR attributes, modifyOtherKeys, the mouse modes, bracketed paste, the alternate
# screen, palette notifications, the title, the cursor's colour, the pointer's shape, the cursor's style and the cursor.
# The terminal relay writes it on every ending, after the TUI's own (a second reset of a mode is harmless; termios
# cannot hold these).
TERMINAL_LEAVE = (b"\x1b[?2026l\x1b[0m\x1b[>4;0m\x1b[?1003l\x1b[?1002l\x1b[?1000l\x1b[?1006l\x1b[?2004l\x1b[?1049l"
                  b"\x1b[?2031l\x1b]0;\x07\x1b]12;default\x07\x1b]112\x07\x1b]22;\x1b\\\x1b[0 q\x1b[?25h")

# Linux: the parent of an interactive session's harness. It becomes a child subreaper, so every descendant of the
# harness that detaches (a double fork, `setsid`, `nohup ... &`) is re-parented to it instead of to init. When the
# harness exits, or the session's process dies (its control pipe closes), it kills every descendant it has, reaps them
# until it has none, and reports on its result pipe: "clean" (none left), "survivors" (some outlived a 10 s kill loop)
# or "unowned" (the subreaper could not be set). It stays in the session's process group and on its terminal.
#
# Its third argument is its mode, which only run_session_tree gives. "plain": the harness runs on the session's own
# terminal. "relay" (the contained Lead, STG-05 CS-4): the reaper owns a pseudo-terminal and the harness runs on it,
# in a session of its own, so the operator's terminal is never open in the harness. The reaper copies the terminal's
# settings and size to it, sets the operator's terminal raw, and moves bytes both ways as they come (nothing filtered:
# the clipboard, paste and the mouse pass), with each SIGWINCH passed on as the new size. On every ending (the harness's
# exit, the session's death, SIGHUP when the terminal closes, SIGTERM) it gives the terminal back first: it writes
# TERMINAL_LEAVE and restores the saved settings, then ends the harness's processes.
_SESSION_REAPER = r"""
import ctypes, os, signal, subprocess, sys, threading, time
ctl, res, mode = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
signal.signal(signal.SIGINT, lambda *_: None)   # Ctrl-C is the harness's; a handler is reset in the harness at exec
signal.signal(signal.SIGQUIT, lambda *_: None)
owned = ctypes.CDLL(None, use_errno=True).prctl(36, 1, 0, 0, 0) == 0   # PR_SET_CHILD_SUBREAPER
lock = threading.Lock()
LEAVE = __TERMINAL_LEAVE__
master = saved = pump = None
stop_at = [float("inf")]   # the relay's pump stops reading at this monotonic time

def write_all(fd, data):
    while data:
        data = data[os.write(fd, data):]

def winsize(*_):
    try:
        fcntl.ioctl(master, termios.TIOCSWINSZ, fcntl.ioctl(0, termios.TIOCGWINSZ, bytes(8)))
    except OSError:
        pass

def relay():
    inputs = [0, master]
    while master in inputs and time.monotonic() < stop_at[0]:
        if stop_at[0] < float("inf") and 0 in inputs:
            inputs.remove(0)   # ending: what the operator types now is for their shell
        for fd in select.select(inputs, [], [], 0.05)[0]:
            try:
                data = os.read(fd, 65536)
            except OSError:   # EIO: every holder of the slave has closed it, or the terminal hung up
                data = b""
            if not data:
                inputs.remove(fd)
                continue
            try:
                write_all(master if fd == 0 else 1, data)
            except OSError:
                if fd == master:
                    return   # the operator's terminal is gone

def give_back(drain):
    # On the harness's own exit its last bytes (its own reset) are drained first, for half a second at most.
    stop_at[0] = time.monotonic() + (0.5 if drain else 0)
    if pump is not None:
        pump.join(1.0)
    try:
        write_all(1, LEAVE)
    except OSError:
        pass
    try:
        termios.tcsetattr(0, termios.TCSADRAIN, saved)
    except (OSError, termios.error):
        pass

def descendants():
    kids = {}
    for d in os.listdir("/proc"):
        if d.isdigit():
            try:
                with open(f"/proc/{d}/stat", "rb") as f:
                    ppid = int(f.read().decode("latin-1").rsplit(")", 1)[1].split()[1])
            except (OSError, ValueError, IndexError):
                continue
            kids.setdefault(ppid, []).append(int(d))
    out, todo = [], [os.getpid()]
    while todo:
        for c in kids.get(todo.pop(), []):
            out.append(c)
            todo.append(c)
    return out

def finish(code, drain=False):
    with lock:  # once: the harness's exit and the session's death may race
        if saved is not None:
            give_back(drain)
        deadline, left = time.monotonic() + 10, True
        while time.monotonic() < deadline:
            for pid in descendants():
                try:
                    os.kill(pid, signal.SIGKILL)
                except OSError:
                    pass
            try:
                while os.waitpid(-1, os.WNOHANG)[0] > 0:
                    pass
            except ChildProcessError:  # no child at all: as a subreaper, no descendant is left anywhere
                left = False
                break
            time.sleep(0.02)
        try:  # survivors are named, for the register of weaker contexts (G3 addendum 7, ruling 2)
            os.write(res, b"unowned" if not owned else
                     (b"survivors " + " ".join(map(str, descendants())).encode()).strip() if left else b"clean")
        except OSError:
            pass   # EPIPE: the session's process is gone, and its traceback would land on the operator's terminal
        os._exit(code)

if mode == "relay":
    import fcntl, select, termios, tty
    terminal = termios.tcgetattr(0)
    master, slave = os.openpty()
    termios.tcsetattr(slave, termios.TCSANOW, terminal)
    winsize()
    harness = subprocess.Popen(sys.argv[4:], stdin=slave, stdout=slave, stderr=slave, start_new_session=True)
    os.close(slave)
    saved = terminal
    # After the harness has started (it would inherit SIG_IGN): with the session's process gone, the terminal may
    # have gone back to the shell, and this group's writes and tcsetattr must still reach it.
    signal.signal(signal.SIGTTOU, signal.SIG_IGN)
    signal.signal(signal.SIGWINCH, winsize)
    for sig in (signal.SIGHUP, signal.SIGTERM):
        signal.signal(sig, lambda s, _f: threading.Thread(target=finish, args=(128 + s,), daemon=True).start())
    try:
        tty.setraw(0, termios.TCSANOW)   # not TCSAFLUSH: what the operator typed ahead reaches the harness
        pump = threading.Thread(target=relay, daemon=True)
        pump.start()
    except BaseException:
        finish(70)
else:
    harness = subprocess.Popen(sys.argv[4:])
threading.Thread(target=lambda: (os.read(ctl, 1), finish(137)), daemon=True).start()
rc = harness.wait()
finish(rc if rc >= 0 else 128 - rc, drain=True)
""".replace("__TERMINAL_LEAVE__", repr(TERMINAL_LEAVE))


def _session_std_kwargs(stdin: _SessionStdKind, stdout: _SessionStdKind,
                        stderr: _SessionStdKind) -> _SessionStdKwargs:
    """Pass the standard descriptors explicitly when the caller redirected any of them."""
    if "redirected" not in (stdin, stdout, stderr):
        return {}
    return {
        "stdin": 0 if stdin is not None else None,
        "stdout": 1 if stdout is not None else None,
        "stderr": 2 if stderr is not None else None,
    }


def run_session_tree(argv: list[str], *, env: dict[str, str], cwd: str, relay: bool = False,
                     survivors: list[tuple[int, str | None]] | None = None) -> tuple[int, str]:
    """Run an interactive session's harness (the Lead's TUI, ADR-0009) on the caller's terminal or console, and own
    every process it starts: none outlives the harness, or this process. Returns ``(exit code, ownership)``, where
    ownership is ``"clean"`` when nothing it started is still running, ``"survivors"`` when something could not be
    ended, and ``"unowned"`` where this platform gives no such guarantee (POSIX other than Linux). ``survivors``, when
    given, receives each survivor's ``(pid, start_id)`` on Linux (Windows' job counts them and names none); a survivor
    the reaper could not name is ``(0, None)``, which no check proves ended.

    * **Windows:** a kill-on-close job object; the harness is created suspended, assigned and resumed, and keeps the
      caller's console (it gets a hidden one only when the caller has none, so no window ever appears).
      Standard handles redirected to files or pipes reach the harness. With console handles alone, the harness
      uses the console as usual.
    * **Linux:** :data:`_SESSION_REAPER` (above) parents the harness as a child subreaper, so a descendant that
      detaches is still found and ended. Processes started through another service (cron, ``at``, a user systemd
      unit) are not descendants and are outside any process ownership (ADR-0009 residual).
    * **relay** (Linux; the contained Lead, STG-05 CS-4): the harness runs on the reaper's pseudo-terminal, not on
      the caller's terminal, which standard input must be (``OSError`` otherwise). The reaper gives the terminal back
      on every ending; if the reaper itself is killed, this process does, from the settings it saved first.
    """
    if relay and not sys.platform.startswith("linux"):
        raise ValueError("the terminal relay is Linux's (the contained Lead)")
    if sys.platform == "win32":  # pragma: windows-only
        job = _k32.CreateJobObjectW(None, None)
        if not job:
            raise _winerr("CreateJobObject")
        try:
            info = _ExtendedLimit()
            info.BasicLimitInformation.LimitFlags = _KILL_ON_JOB_CLOSE
            if not _k32.SetInformationJobObject(job, _EXTENDED_LIMIT_INFORMATION, ctypes.byref(info),
                                                ctypes.sizeof(info)):
                raise _winerr("SetInformationJobObject")
            console = bool(ctypes.windll.kernel32.GetConsoleWindow())
            std = _session_std_kwargs(_windows_std_kind(0), _windows_std_kind(1), _windows_std_kind(2))
            proc = subprocess.Popen(argv, env=env, cwd=cwd,
                                    creationflags=CREATE_SUSPENDED | (0 if console else CREATE_NO_WINDOW), **std)
            if not _k32.AssignProcessToJobObject(job, int(proc._handle)):  # type: ignore[attr-defined]
                err = _winerr("AssignProcessToJobObject")
                proc.kill()
                raise err
            _ntdll.NtResumeProcess(int(proc._handle))  # type: ignore[attr-defined]
            try:
                code = proc.wait()
            finally:
                _k32.TerminateJobObject(job, 1)
            acct = _BasicAccounting()
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if not _k32.QueryInformationJobObject(job, _BASIC_ACCOUNTING_INFORMATION, ctypes.byref(acct),
                                                      ctypes.sizeof(acct), None) or not acct.ActiveProcesses:
                    break
                time.sleep(0.02)
            if acct.ActiveProcesses and survivors is not None:
                survivors.append((0, None))  # the job counts them and names none
            return code, "survivors" if acct.ActiveProcesses else "clean"
        finally:
            _k32.CloseHandle(job)  # kill-on-close: anything still in the job ends with its last handle
    if not sys.platform.startswith("linux"):  # pragma: no cover (Linux and Windows are the supported hosts)
        return subprocess.call(argv, env=env, cwd=cwd), "unowned"
    import termios  # pragma: posix-only

    if relay and not os.isatty(0):
        raise OSError("the terminal relay needs a terminal on standard input")
    saved = termios.tcgetattr(0) if relay else None
    ctl_r, ctl_w = os.pipe()
    res_r, res_w = os.pipe()
    try:
        # `-I`: started in the project with the session's environment, it imports the standard library only (no cwd,
        # no PYTHON* variable, no user site), while the harness it starts still gets that environment unchanged.
        reaper = subprocess.Popen([sys.executable, "-I", "-c", _SESSION_REAPER, str(ctl_r), str(res_w),
                                   "relay" if relay else "plain", *argv], env=env, cwd=cwd, pass_fds=(ctl_r, res_w))
    except BaseException:
        for fd in (ctl_r, ctl_w, res_r, res_w):
            os.close(fd)
        raise
    os.close(ctl_r)
    os.close(res_w)
    try:
        code = reaper.wait()
    finally:
        os.close(ctl_w)  # if this process is interrupted, the reaper ends the session's processes itself
        reaper.wait()
        with os.fdopen(res_r, "rb") as res:
            reported = res.read().decode("ascii", "replace")
        if saved is not None and not reported:  # the reaper was killed before it gave the terminal back
            try:
                os.write(1, TERMINAL_LEAVE)
                termios.tcsetattr(0, termios.TCSADRAIN, saved)
            except (OSError, termios.error):
                pass
    word, *named = (reported or "survivors").split()
    if survivors is not None:
        survivors.extend((int(pid), start_id(int(pid))) for pid in named if pid.isdigit())
        if word == "survivors" and not named:  # the reaper died before it could say which: none is known ended
            survivors.append((0, None))
    return code, word


def process_chain(limit: int = 6) -> list[str]:
    """This process and its ancestors, nearest first, as ``name (pid)``: shown on an operator authorization prompt so
    that a request from an unexpected process (an agent's shell inside a harness) is recognisable. Best effort."""
    parents: dict[int, tuple[int, str]] = {}
    if sys.platform == "win32":  # pragma: windows-only
        snap = _k32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
        if snap and snap != wintypes.HANDLE(-1).value:
            try:
                entry = _ProcessEntry()
                entry.dwSize = ctypes.sizeof(_ProcessEntry)
                ok = _k32.Process32FirstW(snap, ctypes.byref(entry))
                while ok:
                    parents[entry.th32ProcessID] = (entry.th32ParentProcessID, entry.szExeFile)
                    ok = _k32.Process32NextW(snap, ctypes.byref(entry))
            finally:
                _k32.CloseHandle(snap)
    elif sys.platform.startswith("linux"):  # pragma: posix-only
        def describe(pid: int) -> tuple[int, str] | None:
            try:
                stat = Path(f"/proc/{pid}/stat").read_bytes().decode("latin-1")
                cmd = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace")
            except OSError:
                return None
            return int(stat.rsplit(")", 1)[1].split()[1]), (cmd.strip() or stat[stat.find("(") + 1:stat.rfind(")")])

        pid: int | None = os.getpid()
        while pid and pid not in parents and len(parents) < limit:
            found = describe(pid)
            if found is None:
                break
            parents[pid] = found
            pid = found[0]
    return _render_process_chain(parents, os.getpid(), limit, created=_created if sys.platform == "win32" else None)


def _render_process_chain(parents: dict[int, tuple[int, str]], pid: int, limit: int, *,
                          created: Callable[[int], int | None] | None = None) -> list[str]:
    chain: list[str] = []
    child_created = created(pid) if created is not None else None
    while pid in parents and len(chain) < limit:
        ppid, name = parents[pid]
        chain.append(f"{name[:80]} ({pid})")
        if ppid in (0, pid) or len(chain) == limit:
            break
        if ppid not in parents:
            if created is not None:
                chain.append(f"(parent pid {ppid} gone)")
            break
        if created is not None:
            parent_created = created(ppid)
            if child_created is None or parent_created is None or parent_created >= child_created:
                chain.append(f"(unverified parent, pid {ppid})")
                break  # an unverified or reused parent PID cannot establish ancestry
            child_created = parent_created
        pid = ppid
    return chain


def harden_current_process() -> None:
    """Make the credential-holding supervisor harder to inspect from same-user processes.

    Linux: non-dumpable, so /proc/<pid>/mem and /proc/<pid>/environ are not readable by other processes
    of the same user without CAP_SYS_PTRACE. Windows offers no equivalent within one user and integrity
    level (documented residual, ADR-0009).
    """
    if sys.platform.startswith("linux"):  # pragma: posix-only
        try:
            import ctypes as c
            c.CDLL(None, use_errno=True).prctl(4, 0)  # PR_SET_DUMPABLE = 0
        except Exception:  # noqa: S110 (hardening is best effort; ADR-0009 documents the residual)
            pass


# How the engine starts a Python process that receives a credential (a run's supervisor, a custody worker): no
# working directory or script directory (`-P`) and no user site (`-s`) on its import path...
ENGINE_PYTHON_FLAGS = ("-P", "-s")


def engine_imports(env: dict[str, str]) -> dict[str, str]:
    """...and ``env`` with its import path pinned to the engine's own location: an inherited ``PYTHONPATH`` (one that
    names a project's source, absolute or relative) is replaced, never searched. Only that process's: what it hands
    its own children is built separately (``agentenv``, ``server_env``, the checks' allow-list)."""
    import aew

    return {**env, "PYTHONPATH": str(Path(aew.__file__).resolve().parent.parent), "PYTHONSAFEPATH": "1"}


def spawn_detached(argv: list[str], *, env: dict[str, str], cwd: str | Path | None = None,
                   stdin: Any = None, stdout: Any = None, stderr: Any = None) -> subprocess.Popen[Any]:
    """Start the run supervisor so that it outlives the launching CLI, without any visible console."""
    kwargs: dict[str, Any] = {"env": env, "cwd": cwd, "stdin": stdin, "stdout": stdout, "stderr": stderr}
    if sys.platform == "win32":  # pragma: windows-only
        base = CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
        try:  # leave any job the launching terminal runs in, where the job allows it
            return subprocess.Popen(argv, creationflags=base | CREATE_BREAKAWAY_FROM_JOB, **kwargs)
        except OSError:
            return subprocess.Popen(argv, creationflags=base, **kwargs)
    return subprocess.Popen(argv, start_new_session=True, **kwargs)


def pid_alive(pid: int | None) -> bool:
    if not pid:
        return False
    if sys.platform == "win32":  # pragma: windows-only
        h = _k32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            return False
        try:
            code = wintypes.DWORD()
            return bool(_k32.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == _STILL_ACTIVE
        finally:
            _k32.CloseHandle(h)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:  # a zombie child of ours is not alive
        done, _ = os.waitpid(pid, os.WNOHANG)
        return done == 0
    except ChildProcessError:
        return True


def _start_ticks(pid: int) -> int:
    """Linux: when the process started, in clock ticks since boot (``/proc/<pid>/stat`` field 22). Fixed for the
    process's life: the boot clock is never stepped. Read as bytes, decoded as latin-1: the comm before it is arbitrary
    bytes, which a codec that can fail would turn into no start id (review of #250, M1)."""
    return int(Path(f"/proc/{pid}/stat").read_bytes().decode("latin-1").rsplit(")", 1)[1].split()[19])


def started_at(pid: int | None) -> float | None:
    """When the process with this pid started (epoch seconds), or None if unknown: for display, and for records
    written before :func:`start_id`. On Linux it moves with every step of the wall clock (``btime`` is the wall clock
    minus the time since boot), so it names no process: :func:`start_id` does."""
    if not pid:
        return None
    if sys.platform == "win32":  # pragma: windows-only
        created = _created(pid)
        return None if created is None else created / 1e7 - 11644473600.0
    try:
        ticks = _start_ticks(pid)
        boot = next(float(line.split()[1]) for line in Path("/proc/stat").read_text().splitlines()
                    if line.startswith("btime "))
        return boot + ticks / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError, StopIteration):
        return None


def start_id(pid: int | None) -> str | None:
    """The process's start identity, or None if unknown: ``linux:<boot id>:<start ticks since boot>``, or
    ``win:<creation time in 100 ns since 1601>``. A pid is only a process's identity together with it: pids are
    reused. It never changes while the process lives, whatever the wall clock does, and a reused pid, or a pid after a
    reboot, has another. Records store it beside the pid; it is only ever compared for equality (:func:`same_process`;
    ADR-0009 amendment 2026-10-23)."""
    if not pid:
        return None
    if sys.platform == "win32":  # pragma: windows-only
        created = _created(pid)
        return None if created is None else f"win:{created}"
    try:
        boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        return linux_start_id(boot, _start_ticks(pid)) if boot else None
    except (OSError, ValueError, IndexError):
        return None


def linux_start_id(boot: str, ticks: int) -> str:
    """:func:`start_id`'s Linux form from its parts, for a reader of ``/proc`` that has them already (the register of
    weaker contexts' scan, G3 addendum 7)."""
    return f"linux:{boot}:{ticks}"


def boot_of(start: str | None) -> str | None:
    """The boot a Linux :func:`start_id` was taken in, or None (Windows', or not a start id): a process recorded in
    another boot has ended (G3 addendum 7, ruling 2: an unowned context stays live until the next boot)."""
    parts = (start or "").split(":")
    return parts[1] if len(parts) == 3 and parts[0] == "linux" and parts[1] else None


def _status_lines(pid: int | str) -> list[str]:
    """``/proc/<pid>/status``, line by line. Its ``Name:`` line holds the comm, arbitrary bytes in which the kernel
    escapes only a newline and a backslash. So it is read as bytes and decoded as latin-1, which never fails, and split
    on newlines alone: a comm may hold any other line break ``str.splitlines`` knows, and text mode would turn its
    ``\\r`` into a newline, either way adding a line of its own (review of #250, M1 and M2)."""
    return Path("/proc", str(pid), "status").read_bytes().decode("latin-1").split("\n")


def _nspid(pid: int | str) -> list[int]:
    fields = dict(line.split(":", 1) for line in _status_lines(pid) if ":" in line)
    return [int(x) for x in fields.get("NSpid", "").split()]


def host_pid(ns_pid: int, *, under: int | None = None) -> int:
    """The host pid of the process a run knows as ``ns_pid`` (Linux, ``NSpid`` in ``/proc/<pid>/status``: the host
    pid first, the innermost namespace's last).

    With ``under`` (the run's bubblewrap host pid), only that process's descendants count, and ``ns_pid`` is read at
    the run's own namespace level, one below ``under``'s: the pid an agent reports, even for a process it started in
    a further nested namespace. A descendant in ``under``'s own namespace is its own host pid. Raises
    ``LookupError`` when nothing matches or more than one process does: a pid that cannot be placed must never be
    taken for a host pid (M4-B review). Without ``under``, the innermost namespace pid is matched, and a pid no
    namespace knows is returned as is."""
    if not sys.platform.startswith("linux"):
        return ns_pid
    depth = None
    if under is not None:
        try:
            depth = len(_nspid(under))
        except OSError as exc:
            raise LookupError(f"the run's process {under} is gone: namespace pid {ns_pid} cannot be placed") from exc
    matches = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            ids = _nspid(entry)
        except OSError:
            continue
        if depth is None:
            hit = len(ids) >= 2 and ids[-1] == ns_pid
        elif len(ids) > depth:
            hit = ids[depth] == ns_pid
        else:
            hit = len(ids) == depth and ids[-1] == ns_pid
        if hit and (under is None or _descends(int(entry), under)):
            matches.append(ids[0])
    if len(matches) > 1:
        raise LookupError(f"namespace pid {ns_pid} matches host pids {sorted(matches)}")
    if not matches:
        if under is not None:
            raise LookupError(f"no process under {under} is pid {ns_pid} in the run's namespace")
        return ns_pid
    return matches[0]


def _descends(pid: int, ancestor: int) -> bool:
    seen = 0
    while pid > 1 and seen < 4096:
        if pid == ancestor:
            return True
        try:
            status = _status_lines(pid)
        except OSError:
            return False
        pid = next((int(line.split()[1]) for line in status if line.startswith("PPid:")), 0)
        seen += 1
    return pid == ancestor


def same_process(pid: int | None, started_by: float | str) -> bool:
    """The live process ``pid`` is the one a record names, not a later one reusing the pid.

    ``started_by`` is the :func:`start_id` the record holds, compared exactly: one from another platform, another boot
    or another process, or a malformed one, never matches. A record from before start ids holds an epoch time the
    process had started by instead, compared with :func:`started_at` within 2 s; on Linux a wall-clock step of more
    than that misjudges a live process as gone (the residual of ADR-0009 amendment 2026-10-23)."""
    if isinstance(started_by, str):
        return started_by == start_id(pid) and pid_alive(pid)
    start = started_at(pid)
    return start is not None and start <= started_by + 2.0 and pid_alive(pid)


def recorded(start: Any, started: Any) -> float | str:
    """What a record names its process by, for :func:`same_process`: its ``start`` id, or, in a record from before
    start ids (``start`` absent), its epoch time ``started``. A ``start`` that is not a string names no process (fail
    closed), and a record with neither names one started at the epoch: none."""
    if start is not None:
        return start if isinstance(start, str) else ""
    return float(started or 0)


class Watch:
    """Observe one process by a handle opened while it was known to exist (tests). It is immune to pid reuse only
    where the OS gives such a handle:
    - Windows: a process handle (a process that cannot be opened reads as gone);
    - Linux 5.3 and later: a pidfd.
    Elsewhere (no ``os.pidfd_open``, a kernel without the call, such as RL8's 4.18, or a refused call) it checks the pid
    alone, which a reused pid fools."""

    def __init__(self, pid: int) -> None:
        self.pid = pid
        self._handle: Any = None
        self._fd: int | None = None
        if sys.platform == "win32":  # pragma: windows-only
            self._handle = _k32.OpenProcess(_SYNCHRONIZE | _PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        elif hasattr(os, "pidfd_open"):
            try:
                self._fd = os.pidfd_open(pid)
            except OSError:
                self._fd = None

    def alive(self) -> bool:
        if sys.platform == "win32":  # pragma: windows-only
            return bool(self._handle) and _k32.WaitForSingleObject(self._handle, 0) == _WAIT_TIMEOUT
        if self._fd is not None:
            import select
            return not select.select([self._fd], [], [], 0)[0]
        return pid_alive(self.pid)

    def close(self) -> None:
        if sys.platform == "win32" and self._handle:  # pragma: windows-only
            _k32.CloseHandle(self._handle)
            self._handle = None
        elif self._fd is not None:
            os.close(self._fd)
            self._fd = None


def kill_pid(pid: int | None) -> None:
    if not pid:
        return
    if sys.platform == "win32":  # pragma: windows-only
        h = _k32.OpenProcess(_PROCESS_TERMINATE, False, pid)
        if h:
            _k32.TerminateProcess(h, 1)
            _k32.CloseHandle(h)
        return
    try:
        os.kill(pid, signal.SIGKILL)
    except OSError:
        pass


def suspend(pid: int) -> None:
    """Freeze a process (tests: an 'old run wakes up later')."""
    if sys.platform == "win32":  # pragma: windows-only
        h = _k32.OpenProcess(_PROCESS_SUSPEND_RESUME, False, pid)
        if not h:
            raise _winerr("OpenProcess")
        _ntdll.NtSuspendProcess(h)
        _k32.CloseHandle(h)
    else:  # pragma: posix-only
        os.kill(pid, signal.SIGSTOP)


def resume(pid: int) -> None:
    if sys.platform == "win32":  # pragma: windows-only
        h = _k32.OpenProcess(_PROCESS_SUSPEND_RESUME, False, pid)
        if not h:
            raise _winerr("OpenProcess")
        _ntdll.NtResumeProcess(h)
        _k32.CloseHandle(h)
    else:  # pragma: posix-only
        os.kill(pid, signal.SIGCONT)
