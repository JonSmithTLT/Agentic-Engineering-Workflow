"""Drive a session tree from a process with redirected standard handles."""

import os
import subprocess
import sys
from pathlib import Path
from typing import BinaryIO

import pytest

from aew.harness import procs

SRC = str(Path(procs.__file__).resolve().parents[2])
DRIVER = """
import os
import subprocess
import sys

from aew.harness import procs
"""
WRITE_STREAMS = r"""
if sys.platform == "win32":
    assert procs._windows_std_kind(0) == "redirected"  # The driver opened the null device for stdin.
os.write(2, b"driver stderr\n")
child = [sys.executable, "-I", "-c",
         "import os; os.write(1, b'harness stdout\\n'); os.write(2, b'harness stderr\\n')"]
print(procs.run_session_tree(child, env=dict(os.environ), cwd=os.getcwd()))
"""
MIXED_STREAMS = r"""
if sys.platform == "win32":
    # Only the windowless driver's own console. Leave stderr redirected to the test's file.
    with open("CONIN$", "rb", buffering=0) as cin, open("CONOUT$", "wb", buffering=0) as cout:
        os.dup2(cin.fileno(), 0)
        os.dup2(cout.fileno(), 1)
    assert [procs._windows_std_kind(i) for i in range(3)] == ["console", "console", "redirected"]
os.write(2, b"driver stderr\n")
child = [sys.executable, "-I", "-c", "import os; os.write(2, b'harness stderr\\n')"]
print(procs.run_session_tree(child, env=dict(os.environ), cwd=os.getcwd()), file=sys.stderr)
"""
CHECK_INHERITANCE = r'''
r, w = os.pipe()
os.set_inheritable(w, True)
try:
    if sys.platform == "win32":
        import msvcrt

        number = msvcrt.get_osfhandle(w)
    else:
        number = w
    child = [sys.executable, "-I", "-c", """
import os
import sys

number = int(sys.argv[1])
marker = b"unrelated handle marker"
try:
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        write = ctypes.WinDLL("kernel32", use_last_error=True).WriteFile
        write.argtypes = [wintypes.HANDLE, ctypes.c_char_p, wintypes.DWORD,
                          ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
        write.restype = wintypes.BOOL
        written = wintypes.DWORD()
        if not write(number, marker, len(marker), ctypes.byref(written), None):
            raise ctypes.WinError(ctypes.get_last_error())
    else:
        os.write(number, marker)
except OSError:
    pass
""", str(number)]
    if sys.argv[1] == "positive":
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        subprocess.Popen(child, close_fds=False, creationflags=flags).wait(timeout=10)
    else:
        print(procs.run_session_tree(child, env=dict(os.environ), cwd=os.getcwd()))
finally:
    os.close(w)
with os.fdopen(r, "rb") as reader:
    print(repr(reader.read()))
'''


def _driver(tmp_path: Path, code: str, *args: str, stdout: int | BinaryIO = subprocess.PIPE,
            stderr: int | BinaryIO = subprocess.PIPE) -> subprocess.CompletedProcess[bytes]:
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    return subprocess.run([sys.executable, "-B", "-c", DRIVER + code, *args],
                          env={**os.environ, "PYTHONPATH": SRC}, cwd=tmp_path, stdin=subprocess.DEVNULL,
                          stdout=stdout, stderr=stderr, creationflags=flags, check=True, timeout=30)


@pytest.mark.parametrize("capture", ["file", "pipe"])
def test_redirected_output_reaches_both_harness_streams(tmp_path: Path, capture: str):
    if capture == "file":
        stdout_file, stderr_file = tmp_path / "stdout.txt", tmp_path / "stderr.txt"
        with stdout_file.open("wb") as out, stderr_file.open("wb") as err:
            _driver(tmp_path, WRITE_STREAMS, stdout=out, stderr=err)
        stdout, stderr = stdout_file.read_bytes(), stderr_file.read_bytes()
    else:
        result = _driver(tmp_path, WRITE_STREAMS)
        stdout, stderr = result.stdout, result.stderr

    assert b"driver stderr" in stderr
    assert b"(0, 'clean')" in stdout
    assert b"harness stdout" in stdout
    assert b"harness stderr" in stderr


def test_redirected_stderr_reaches_the_file_with_console_input_and_output_on_windows(tmp_path: Path):
    path = tmp_path / "stderr.txt"
    with path.open("wb") as err:
        _driver(tmp_path, MIXED_STREAMS, stderr=err)
    assert path.read_bytes().splitlines() == [b"driver stderr", b"harness stderr", b"(0, 'clean')"]


def test_an_unrelated_inheritable_handle_stays_outside_the_session_tree(tmp_path: Path):
    positive = _driver(tmp_path, CHECK_INHERITANCE, "positive")
    assert positive.stdout.splitlines() == [b"b'unrelated handle marker'"]
    session = _driver(tmp_path, CHECK_INHERITANCE, "session")
    assert session.stdout.splitlines() == [b"(0, 'clean')", b"b''"]
