"""Select explicit standard descriptors only for a redirected session."""

import sys

import pytest

from aew.harness import procs
from aew.harness.procs import _session_std_kwargs


def test_console_handles_keep_the_default_launch():
    assert _session_std_kwargs("console", "console", "console") == {}


def test_redirected_stderr_passes_all_three_standard_descriptors():
    assert _session_std_kwargs("console", "console", "redirected") == {"stdin": 0, "stdout": 1, "stderr": 2}


def test_redirected_stdin_passes_all_three_standard_descriptors():
    assert _session_std_kwargs("redirected", "console", "console") == {"stdin": 0, "stdout": 1, "stderr": 2}


def test_a_missing_handle_is_left_to_popen_when_another_is_redirected():
    assert _session_std_kwargs(None, "console", "redirected") == {"stdin": None, "stdout": 1, "stderr": 2}


def test_absent_handles_keep_the_default_launch():
    assert _session_std_kwargs(None, None, None) == {}


def test_null_invalid_and_unattached_handles_are_missing(monkeypatch: pytest.MonkeyPatch):
    if sys.platform != "win32":
        assert not hasattr(procs, "_windows_std_kind")
        return
    for value in (0, -1, -2):
        monkeypatch.setattr(procs.msvcrt, "get_osfhandle", lambda fd, handle=value: handle)
        assert procs._windows_std_kind(0) is None, value
