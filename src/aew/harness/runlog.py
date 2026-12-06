"""Local, deletable run records: ``.aew/local/harness/runs/<run>/`` (KC §5.3; ADR-0009).

A run directory holds the run record (``run.json``, schema ``aew/harness-run/v1``), the supervisor's
heartbeat and log, the harness's event log, the delivered prompt, Lead requests to the supervisor, and
the harness's private state. None of it is project authority and no gate reads it: deleting a run
directory loses a conversation and telemetry, never engineering state. No file here ever holds an AEW
credential; the supervisor scans the directory for one when the run ends.

``usage.live.json`` is the run's live usage sample (``aew/usage-live/v1``; F25 for M4-H, slice L2), written by the
adapter's meter alone, and ``usage.live.state.json`` that meter's own state. Both are non-authoritative telemetry like
the rest: no gate reads them, and a live write wakes no waiter.

``progress.json`` is the run's progress digest (``aew/run-progress/v1``; :mod:`aew.harness.progress`), written by the
same meter's poll: what the worker touched, ran and tested, and the triggers that wake the Lead. Telemetry too: no
gate reads it, and only a new trigger wakes a waiter. ``progress.returned.json`` is the other side: the newest trigger
a Lead's wait has returned for this run, written by the wait (:func:`write_returned`), so a trigger is returned once
and one that fired between two waits is not lost.
"""

from __future__ import annotations

import calendar
import contextlib
import errno
import json
import logging
import os
import re
import stat
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, BinaryIO

from aew.harness import contract as K
from aew.util import IS_WINDOWS, atomic_write, utc_now

log = logging.getLogger(__name__)

RUNS_REL = "local/harness/runs"
RECORD = "run.json"                        # the run record
# Each request the run's provider relays took, one JSON line each (``relay.RequestLog``): outside every sandbox
RELAY_REQUESTS = "relay-requests.jsonl"
RELAY_CREDENTIAL_CHECK = "relay-credential-check.json"
# A Lead session's own lines on stderr from `aew opencode`, which its TUI clears from the screen
START_LINES = "start-lines.txt"
LIVE_FILE = "usage.live.json"              # the run's live usage sample (F25 L2)
LIVE_STATE_FILE = "usage.live.state.json"  # its meter's high-water state; not part of any contract
LIVE_SCHEMA = "aew/usage-live/v1"
PROGRESS_FILE = "progress.json"            # the run's progress digest (steering design §2)
PROGRESS_SCHEMA = "aew/run-progress/v1"
RETURNED_FILE = "progress.returned.json"   # the newest trigger a wait returned for the run (steering design §1)
END_RETURNED_FILE = "progress.end-returned"  # a wait returned this run's end to the Lead
HEARTBEAT_S = 1.0
READ_BUDGET_S = 5.0  # preserve the Windows sharing tolerance of the original run-file reader
# A supervisor that has not beaten for this long has stopped supervising (tests shorten it).
STALE_AFTER_S = float(os.environ.get("AEW_RUN_STALE_S", "10"))


def run_dir(aew_root: Path, run: str) -> Path:
    return aew_root / RUNS_REL / run


# A run record's own bound: its timeline and the bridge's request list grow with the run, but never near this. A file
# past it is not a record the supervisor wrote, and is not read whole under the control lock (#137 re-review).
MAX_RECORD_BYTES = 16 << 20


def _open_regular(path: Path) -> BinaryIO:
    """A regular file opened for reading. The run directory is writable by the run's own user: a symlink is not
    followed and a FIFO or device never blocks the open, each refused as an ``OSError``."""
    if os.name == "nt":  # no O_NOFOLLOW: refuse a link or a non-file before opening it
        if not stat.S_ISREG(os.lstat(path).st_mode):
            raise OSError(errno.EINVAL, "not a regular file", str(path))
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    f = os.fdopen(os.open(path, flags), "rb")
    try:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise OSError(errno.EINVAL, "not a regular file", str(path))
    except BaseException:
        f.close()
        raise
    return f


def _read_regular(path: Path) -> bytes:
    """A regular file's bytes, at most ``MAX_RECORD_BYTES`` (``_open_regular``). A Lead transaction reads the run
    directory under the control lock (the usage copy, F25 R5), the supervisor's watchdog its request queue: a file
    past the bound is refused, as an ``OSError``."""
    with _open_regular(path) as f:
        data = f.read(MAX_RECORD_BYTES + 1)
    if len(data) > MAX_RECORD_BYTES:
        raise OSError(errno.EFBIG, "past the bound of a run file", str(path))
    return data


read_regular = _read_regular  # for the register of weaker contexts' marker scan, which reads these files the same way


def _read_text(path: Path) -> str | None:
    """None only when the file does not exist. A sharing refusal is retried by the shared reader."""
    from aew.engine.store import MISSING_MID_REPLACE, replace_pending, retry_lock_free

    def known() -> bool:
        return ((path.name == RECORD and (path.parent / "heartbeat").exists()) or replace_pending(path))

    try:
        return retry_lock_free(lambda: _read_regular(path), also=MISSING_MID_REPLACE,
                               budget_s=READ_BUDGET_S, missing_when=known).decode("utf-8")
    except FileNotFoundError as exc:
        if IS_WINDOWS and replace_pending(path):
            _read_problem(path, exc)
        return None
    except (OSError, ValueError) as exc:
        _read_problem(path, exc)
        raise


def _read_problem(path: Path, exc: Exception) -> None:
    event = {"event": "run_file_unreadable", "file": path.name, "error": type(exc).__name__,
             "errno": getattr(exc, "errno", None), "winerror": getattr(exc, "winerror", None)}
    log.warning("%s: run=%s file=%s %s errno=%s winerror=%s", event["event"], path.parent.name,
                path.name, event["error"], event["errno"], event["winerror"])
    # Deduplicate successive identical observations without writing to the run record itself.
    events = path.parent / "events.jsonl"
    try:
        with _open_regular(events) as stream:
            stream.seek(max(0, stream.seek(0, os.SEEK_END) - 4096))
            recent = stream.read(4096).splitlines()
        if any(all(json.loads(line).get(key) == value for key, value in event.items())
               for line in recent[-1:] if line.startswith(b"{")):
            return
    except (OSError, ValueError, RecursionError, AttributeError):
        pass
    EventLog(events)(event)


def read_record(directory: Path, *, distinguish_unreadable: bool = False) -> dict[str, Any] | None:
    """Read a run record. Status observers can surface an exhausted sharing refusal as unreadable."""
    try:
        text = _read_text(directory / RECORD)
        record = json.loads(text) if text is not None else None
    except PermissionError:
        if IS_WINDOWS and distinguish_unreadable:
            raise
        return None
    except OSError:
        return None  # _read_text has already recorded the failed read
    except (ValueError, RecursionError) as exc:
        _read_problem(directory / RECORD, exc)
        return None
    # The run directory is writable by the run's own user (the supervisor's note on local/): a record that is not an
    # object is no record, so no reader of it (a cancel's usage copy among them) fails on its shape (#137 review, F1).
    return record if isinstance(record, dict) else None


def write_record(directory: Path, record: dict[str, Any]) -> None:
    record["updated_at"] = utc_now()
    atomic_write(directory / RECORD, K.redact(json.dumps(record, indent=1, sort_keys=True, default=str)) + "\n")
    # A changed run record wakes waiters (ADR-0012 D4; advisory). ``directory`` is <aew root>/local/harness/runs/<run>.
    aew_root = directory.parents[len(Path(RUNS_REL).parts)]
    if directory.parent == aew_root / RUNS_REL:
        from aew.engine.outbox import bump_wake

        bump_wake(aew_root)


def write_live(path: Path, sample: dict[str, Any]) -> None:
    """Replace a live usage sample atomically. Unlike ``write_record`` it bumps no wake file: a sample changes every
    second, and nothing waits on it (F25 plan v4, m12)."""
    atomic_write(path, json.dumps(sample, sort_keys=True, separators=(",", ":")))


def read_live(directory: Path) -> dict[str, Any] | None:
    """A run's live usage sample, read with the run directory's guards (no link followed, a regular file, at most
    16 MiB), or None: missing, unreadable, not a regular file, not JSON, or not an ``aew/usage-live/v1`` object."""
    try:
        text = _read_text(directory / LIVE_FILE)
        sample = json.loads(text) if text is not None else None
    except (OSError, ValueError, RecursionError):
        return None
    return sample if isinstance(sample, dict) and sample.get("schema") == LIVE_SCHEMA else None


def write_progress(path: Path, digest: dict[str, Any], *, woke: bool) -> None:
    """Replace a run's progress digest atomically. It bumps the wake file only when ``woke`` (a new trigger): the
    digest is rewritten every second, and only a trigger is news to a waiter (steering design §2)."""
    atomic_write(path, json.dumps(digest, sort_keys=True, separators=(",", ":")))
    if woke:
        directory = path.parent
        aew_root = directory.parents[len(Path(RUNS_REL).parts)] if len(directory.parents) > len(
            Path(RUNS_REL).parts) else None
        if aew_root is not None and directory.parent == aew_root / RUNS_REL:
            from aew.engine.outbox import bump_wake

            bump_wake(aew_root)


def read_progress(directory: Path) -> dict[str, Any] | None:
    """A run's progress digest, read with the run directory's guards, or None: missing, unreadable, not a regular file,
    not JSON, or not an ``aew/run-progress/v1`` object."""
    try:
        text = _read_text(directory / PROGRESS_FILE)
        digest = json.loads(text) if text is not None else None
    except (OSError, ValueError, RecursionError):
        return None
    return digest if isinstance(digest, dict) and digest.get("schema") == PROGRESS_SCHEMA else None


def read_returned(directory: Path) -> int:
    """The ``seq`` of the newest progress trigger a Lead's wait has returned for this run: 0 when none has, or when
    the file is missing or not one this module wrote (the wait then returns every trigger the digest holds, once).

    What the Lead has been shown, per run: steering PR 2's broker inherits this mark for its own wakes."""
    try:
        text = _read_text(directory / RETURNED_FILE)
        value = json.loads(text).get("trigger_seq") if text is not None else 0
    except PermissionError:
        raise  # an unread watermark is not permission to replay old triggers or move the watermark back
    except (OSError, ValueError, RecursionError, AttributeError):
        return 0
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


def write_end_returned(directory: Path) -> None:
    """A wait returned this run's end to the Lead. Its queue mustn't wake the Lead with the same news."""
    with contextlib.suppress(OSError):
        atomic_write(directory / END_RETURNED_FILE, "")


def end_returned(directory: Path) -> bool:
    return (directory / END_RETURNED_FILE).exists()


def forget_end_returned(directory: Path) -> None:
    """The run went on after all (a stalled heartbeat came back), so its real end is news again."""
    with contextlib.suppress(OSError):
        (directory / END_RETURNED_FILE).unlink(missing_ok=True)


def write_returned(directory: Path, trigger_seq: int) -> None:
    """Record that a wait returned the run's triggers up to ``trigger_seq``. It never moves the mark back."""
    if trigger_seq > read_returned(directory):
        atomic_write(directory / RETURNED_FILE, json.dumps({"trigger_seq": int(trigger_seq)}))


def beat(directory: Path) -> None:
    """The heartbeat is the modification time of ``heartbeat``: touching it never collides with a reader.

    The supervisor runs as the operator, and an uncontained run can write its own run directory: a beat never
    follows a link (it would create or touch a file wherever the link points) and never blocks on a FIFO. A heartbeat
    that is not a regular file is replaced by one; one that cannot be replaced (a directory) is left, and the run
    reads as ``lost``, which is what a supervisor that cannot beat is. A beat never raises."""
    path = directory / "heartbeat"
    try:
        if sys.platform != "win32":  # utime on a descriptor (os.supports_fd) is POSIX
            flags = os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
            try:
                fd = os.open(path, flags, 0o644)
            except OSError:  # a link (ELOOP), a FIFO with no reader (ENXIO), a directory (EISDIR)
                fd = None
            if fd is not None:
                try:
                    if stat.S_ISREG(os.fstat(fd).st_mode):
                        os.utime(fd)
                        return
                finally:
                    os.close(fd)
            mode = os.lstat(path).st_mode
        else:  # Windows: no O_NOFOLLOW; touch only what lstat shows is a regular file
            try:
                mode = os.lstat(path).st_mode
            except FileNotFoundError:
                path.touch()
                return
            if stat.S_ISREG(mode):
                os.utime(path)
                return
        if stat.S_ISDIR(mode):  # never replaceable; on Windows each attempt retries for seconds (#138 review, F2)
            return
        atomic_write(path, "")  # replaces the link or FIFO itself, never what it points to
    except OSError:
        pass


def heartbeat_age(directory: Path, *, distinguish_unreadable: bool = False) -> float | None:
    """The heartbeat's age, or None when there is none. Only a regular file beats: the file is not followed, and a
    link, a directory or one that cannot be read is no heartbeat (the run reads as ``lost``), never an error that
    fails the reader (#137 re-review: the run's own user can replace it)."""
    observed_at = heartbeat_time(directory, distinguish_unreadable=distinguish_unreadable)
    return max(0.0, time.time() - observed_at) if observed_at is not None else None


def heartbeat_time(directory: Path, *, distinguish_unreadable: bool = False) -> float | None:
    """The file timestamp used by the run owner's liveness calculation."""
    from aew.engine.store import retry_lock_free

    try:
        info = retry_lock_free(lambda: os.lstat(directory / "heartbeat"), budget_s=READ_BUDGET_S)
    except FileNotFoundError:
        return None
    except PermissionError as exc:
        _read_problem(directory / "heartbeat", exc)
        if IS_WINDOWS and distinguish_unreadable:
            raise
        return None
    except OSError as exc:
        _read_problem(directory / "heartbeat", exc)
        return None
    if not stat.S_ISREG(info.st_mode):
        return None
    return info.st_mtime


def observed_status(directory: Path, *, require_readable: bool = False) -> tuple[str, dict[str, Any] | None]:
    """What local evidence says about a run: its status, or ``unconfirmed``, ``unreadable`` or ``lost``."""
    unreadable = False
    try:
        record = read_record(directory, distinguish_unreadable=True)
    except PermissionError:
        if require_readable:
            raise
        unreadable, record = True, None
    if record is None and not unreadable:
        return K.UNCONFIRMED, None
    status = (record or {}).get("status")
    if not isinstance(status, str):
        status = None
    if status in K.TERMINAL:
        return status, record
    try:
        age = heartbeat_age(directory, distinguish_unreadable=True)
    except PermissionError:
        if require_readable:
            raise
        return K.LOST, record  # liveness requires a readable, fresh heartbeat
    if age is None or age > STALE_AFTER_S:
        return K.LOST, record
    return K.UNREADABLE if unreadable else status or K.STARTING, record


UNCONFIRMED_GRACE_S = 30.0


def possibly_live(status: str, launched_at: str | None, *, grace_s: float = UNCONFIRMED_GRACE_S) -> bool:
    """Could a supervisor for a run in ``status`` still hold custody? Conservative: an unconfirmed run launched
    moments ago may be between its launch commit and its first record."""
    if status in (K.STARTING, K.RUNNING, K.UNREADABLE):
        return True
    if status == K.UNCONFIRMED and launched_at:
        try:
            launched = calendar.timegm(time.strptime(launched_at, "%Y-%m-%dT%H:%M:%SZ"))
        except ValueError:
            return False
        return time.time() - launched < grace_s
    return False


def may_be_live(directory: Path, launched_at: str | None, *, grace_s: float = UNCONFIRMED_GRACE_S) -> bool:
    """:func:`possibly_live` for the run's observed status now."""
    status, _ = observed_status(directory)
    return possibly_live(status, launched_at, grace_s=grace_s)


_request_clock_lock = threading.Lock()
_last_request_ns = 0


def _next_request_ns() -> int:
    """The clock for a request's name, strictly increasing within a process. The clock itself can repeat a value (on
    Windows before Python 3.13 it ticks about every 15.6 ms) or step back, and the name is a request's identity and its
    place in issue order: two requests of one kind under one name would share a file, and one would be lost."""
    global _last_request_ns
    with _request_clock_lock:
        _last_request_ns = max(_last_request_ns + 1, time.time_ns())
        return _last_request_ns


def new_request(kind: str, payload: dict[str, Any] | None = None) -> tuple[str, str]:
    """A Lead request (stop, send, interrupt) for a run's supervisor: its file name and text.

    The run directory is model-writable, so a request file alone authorizes nothing: the Lead operation records the
    name and digest in control state first (``harness_ops``), then delivers the file with :func:`deliver_request`,
    and the supervisor acts only on a file that matches a recorded request (independent review R1)."""
    name = f"{_next_request_ns()}-{os.getpid()}-{kind}.json"
    return name, json.dumps({"kind": kind, "at": utc_now(), **(payload or {})})


def deliver_request(directory: Path, name: str, text: str) -> Path:
    queue = directory / "requests"
    queue.mkdir(parents=True, exist_ok=True)
    path = queue / name
    atomic_write(path, text)
    return path


def take_requests(directory: Path, *,
                  on_unread: Callable[[str, PermissionError], None] | None = None) -> list[tuple[str, str]]:
    """Take readable requests and discard invalid entries. Report unavailable Windows reads and leave them queued."""
    from aew.engine.store import retry_lock_free

    queue = directory / "requests"
    out = []
    try:  # a queue that is a link is not the run's queue: its target's files are never read or removed
        is_queue = stat.S_ISDIR(os.lstat(queue).st_mode)
    except OSError:
        is_queue = False
    for path in sorted(queue.glob("*.json")) if is_queue else []:
        try:
            # Read as a run record is: no link followed, no FIFO blocked on, bounded. The watchdog loop takes the
            # queue, so a request that could block it would stop the deadline and every later Lead request.
            raw = retry_lock_free(lambda path=path: _read_regular(path))
            out.append((path.name, raw.decode("utf-8", errors="replace")))
        except PermissionError as exc:
            # Another Windows handle can allow deletion while blocking this read. The CRT reports EACCES,
            # and unlink below could succeed even while that handle is open.
            if IS_WINDOWS:
                if on_unread is not None:
                    on_unread(path.name, exc)
                continue
        except OSError:
            pass
        try:
            path.unlink()
        except OSError:
            pass
    return out


def end_supervisor(directory: Path) -> bool:
    """Kill a run's supervisor process, if it is still the one that took custody (pids are reused: its start id names
    it, or, in a record from before start ids, a start no later than its custody time). Its job object or process
    group then ends the harness tree. For teardown by the operator's own tooling, which can end any of its processes
    anyway; it needs no request and leaves no state behind (the run shows as lost)."""
    from aew.harness import procs

    record = read_record(directory) or {}
    pid, custody = record.get("supervisor_pid"), record.get("custody_at")
    if record.get("ended_at") or not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0 \
            or not isinstance(custody, str):
        return False  # a record the supervisor did not write names no process to end
    try:
        custody_epoch = calendar.timegm(time.strptime(custody, "%Y-%m-%dT%H:%M:%SZ"))
    except ValueError:
        return False
    if not procs.same_process(pid, procs.recorded(record.get("supervisor_start_id"), custody_epoch)):
        return False
    procs.kill_pid(pid)
    return True


class EventLog:
    """Append-only JSON lines: harness telemetry (never chain-of-thought, never a credential).

    Several threads of one supervisor append (its own, an adapter's monitor and event reader). Appends through
    separate handles are not atomic on Windows, so they are serialized: every line stays whole."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()

    def __call__(self, event: dict[str, Any]) -> None:
        line = K.redact(json.dumps({"at": utc_now(), **event}, default=str))
        with self._lock:
            try:  # the log is telemetry: one that cannot be opened or written never stops the supervisor
                with os.fdopen(_open_append(self.path), "a", encoding="utf-8") as fh:
                    fh.write(line + "\n")
            except OSError:  # a full disk, a file size limit, a byte-range lock on Windows (#138 re-review, F3)
                return


def _open_append(path: Path) -> int:
    """A descriptor appending to a regular file, created if absent. The supervisor's threads append under one lock,
    so a FIFO or a link in the run directory must neither block that lock nor redirect the write."""
    if sys.platform != "win32":
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o644)
    else:
        try:
            if not stat.S_ISREG(os.lstat(path).st_mode):
                raise OSError(errno.EINVAL, "not a regular file", str(path))
        except FileNotFoundError:
            pass
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_BINARY, 0o644)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError(errno.EINVAL, "not a regular file", str(path))
    except BaseException:
        os.close(fd)
        raise
    return fd


SCAN_CHUNK = 1 << 20
# A credential is recognized from its first 45 characters (``aew1.tk_``, 16 hex digits, a dot and 20 more), so chunks
# that overlap by more than that never split one past recognition.
SCAN_OVERLAP = 64
# What one scan reads at most: the data (never the holes) of every regular file, and the entries it walks. A run's own
# state is far below both; past them, the rest is reported unscanned rather than clean (#139 review, finding 1).
SCAN_BUDGET_BYTES = 4 << 30
SCAN_MAX_ENTRIES = 200_000
_CREDENTIAL_BYTES = re.compile(K.CREDENTIAL_RE.pattern.encode("ascii"))
# An entry that vanished between the listing and its read holds nothing: not a reason to call the scan incomplete.
_GONE = (FileNotFoundError, NotADirectoryError)


def credential_scan(*roots: Path) -> dict[str, Any]:
    """The files under ``roots`` holding an AEW credential string (custody property 4), as the run record keeps it:
    ``{"clean", "files"}``, and ``unscanned`` when something could not be read whole.

    The supervisor scans as the operator, at the end of a run, a directory the run's own user could write (its
    ``harness/`` even under containment), so the walk and every read are defensive:

    - the walk is iterative (a deep tree never exhausts the stack) and never enters a link or, on Windows, any other
      reparse point (a junction): only the run's own directories are walked;
    - only regular files are read, never through a link and never blocking on a FIFO or device (``_open_regular``);
    - a file is read in overlapping chunks with its holes skipped (a sparse file costs what it stores), within one
      budget of bytes and entries for the whole scan.

    Anything the scan could not read (a file or directory it cannot open, the rest past the budget) is counted in
    ``unscanned``, and then ``clean`` is false: clean means scanned and clean. A link, FIFO, socket or device stores
    nothing of the run's, so skipping one leaves nothing unscanned."""
    found: list[str] = []
    budget = {"bytes": SCAN_BUDGET_BYTES, "entries": SCAN_MAX_ENTRIES, "unscanned": 0}
    for given in roots:
        root = native_path(given)
        try:
            top = os.lstat(root)
        except OSError:
            continue
        if stat.S_ISREG(top.st_mode):
            _scan_file(root, found, budget)
        elif stat.S_ISDIR(top.st_mode):
            _walk(root, found, budget)
    out: dict[str, Any] = {"clean": not found and not budget["unscanned"], "files": [shown_path(f) for f in found]}
    if budget["unscanned"]:
        out["unscanned"] = budget["unscanned"]
    return out


def native_path(path: Path, *, windows: bool = os.name == "nt") -> Path:
    """The path the scan walks and opens. On Windows, the extended-length form (``\\\\?\\``): a plain path is
    normalized before it reaches the file system, so an entry the listing shows (a name ending in a dot or a space,
    or one past MAX_PATH without long paths enabled) would open as not found and read as gone, never scanned
    (#139 re-review, F1). Elsewhere, the path itself."""
    if not windows:
        return path
    import ntpath

    text = ntpath.abspath(str(path))
    if text.startswith("\\\\?\\"):
        return Path(text)
    if text.startswith("\\\\"):  # \\server\share\... is \\?\UNC\server\share\...
        return Path("\\\\?\\UNC\\" + text[2:])
    return Path("\\\\?\\" + text)


def shown_path(path: str) -> str:
    """A scanned path as the run record names it: without the extended-length prefix ``native_path`` added."""
    if path.startswith("\\\\?\\UNC\\"):
        return "\\\\" + path[8:]
    return path[4:] if path.startswith("\\\\?\\") else path


def _walk(root: Path, found: list[str], budget: dict[str, int]) -> None:
    stack = [root]
    while stack:
        directory = stack.pop()
        listed = []
        try:
            with os.scandir(directory) as entries:
                for entry in entries:  # the cap holds while listing: one huge directory is never listed whole
                    if len(listed) >= budget["entries"]:
                        budget["unscanned"] += 1 + len(stack)
                        return
                    listed.append(entry)
        except _GONE:  # removed or replaced since it was listed: it holds nothing now (#139 re-review, F2)
            continue
        except OSError:  # unreadable
            budget["unscanned"] += 1
            continue
        budget["entries"] -= len(listed)
        for entry in sorted(listed, key=lambda e: e.name):
            try:
                info = entry.stat(follow_symlinks=False)
            except _GONE:
                continue
            except OSError:
                budget["unscanned"] += 1
                continue
            if stat.S_ISDIR(info.st_mode):
                # A junction or mount point is a directory that is a reparse point: not the run's own (Windows). A
                # reparse point that is a file (a cloud or deduplicated file) is read like any other (F3).
                if not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    stack.append(Path(entry.path))
            elif stat.S_ISREG(info.st_mode):
                _scan_file(Path(entry.path), found, budget)


def _scan_file(path: Path, found: list[str], budget: dict[str, int]) -> None:
    try:
        hit = _contains_credential(path, budget)
    except _GONE:  # renamed or removed since it was listed (an atomic write's temporary file): nothing to read
        return
    except OSError:
        budget["unscanned"] += 1
        return
    if hit is None:
        budget["unscanned"] += 1
    elif hit:
        found.append(str(path))


def _contains_credential(path: Path, budget: dict[str, int]) -> bool | None:
    """Whether ``path`` holds a credential; None when the budget ran out before it was read whole."""
    with _open_regular(path) as f:
        fd = f.fileno()
        for start, end in _data_ranges(fd):
            os.lseek(fd, start, os.SEEK_SET)
            tail, left = b"", end - start
            while left > 0:
                if budget["bytes"] <= 0:
                    return None
                chunk = os.read(fd, min(SCAN_CHUNK, left, budget["bytes"]))
                if not chunk:
                    break
                left -= len(chunk)
                budget["bytes"] -= len(chunk)
                text = tail + chunk
                if _CREDENTIAL_BYTES.search(text):
                    return True
                tail = text[-SCAN_OVERLAP:]
    return False


def _data_ranges(fd: int) -> list[tuple[int, int]]:
    """The byte ranges of a file that hold data: holes read as zeros and can hold no credential. The whole file where
    the platform or filesystem cannot say."""
    size = os.fstat(fd).st_size
    seek_data, seek_hole = getattr(os, "SEEK_DATA", None), getattr(os, "SEEK_HOLE", None)
    if seek_data is None or seek_hole is None:
        return [(0, size)]
    ranges, pos = [], 0
    try:
        while pos < size:
            try:
                start = os.lseek(fd, pos, seek_data)
            except OSError as exc:
                if exc.errno == errno.ENXIO:  # no data past pos
                    break
                raise
            end = os.lseek(fd, start, seek_hole)
            ranges.append((start, end))
            pos = end
    except OSError:
        return [(0, size)]
    return ranges
