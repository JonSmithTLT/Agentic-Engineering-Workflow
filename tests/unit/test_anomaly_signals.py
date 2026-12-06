"""A worker-side signal file (a refusal met outside a Lead transaction, or the supervisor's hard deadline) is read by
the next Lead commit, which drops a file it cannot parse and removes every file it read. So a reader must never find a
signal file that is not yet whole."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

from aew.engine import disposition_ops as D


class _WatchedFile:
    """A file being written whose every write first records what a concurrent reader of the spool would see."""

    def __init__(self, fh: Any, look: Any) -> None:
        self._fh, self._look = fh, look

    def write(self, data: Any) -> int:
        self._look()
        return self._fh.write(data)

    def __enter__(self) -> _WatchedFile:
        self._fh.__enter__()
        return self

    def __exit__(self, *exc: Any) -> Any:
        return self._fh.__exit__(*exc)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._fh, name)


def test_a_signal_file_is_never_visible_to_a_reader_before_it_is_whole(tmp_path, monkeypatch):
    spool = tmp_path / D.SPOOL_REL
    real_open = io.open
    seen: list[str] = []
    looks: list[int] = []

    def look() -> None:
        looks.append(1)
        for path in sorted(spool.glob("*.json")) if spool.is_dir() else []:
            with real_open(path, encoding="utf-8") as fh:
                seen.append(fh.read())

    def watching_open(file: Any, *args: Any, **kwargs: Any) -> Any:
        fh = real_open(file, *args, **kwargs)
        return _WatchedFile(fh, look) if isinstance(file, int) or Path(file).parent == spool else fh

    monkeypatch.setattr(io, "open", watching_open)
    D.signal_source(tmp_path, D.HARD_DEADLINE, "INV-0001")
    monkeypatch.undo()
    assert looks  # a reader looked while the signal was being written
    [written] = spool.glob("*.json")
    assert json.loads(written.read_text(encoding="utf-8")) == {"source": D.HARD_DEADLINE, "invocation": "INV-0001"}
    for text in seen:  # whatever a reader found while the file was written was a whole signal
        assert json.loads(text) == {"source": D.HARD_DEADLINE, "invocation": "INV-0001"}
