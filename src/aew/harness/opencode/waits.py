"""OpenCode's foreground step and shell-call lifetimes, read from its event stream, for a worker's message wait
(``aew.harness.wait_binding``). Qualified on Linux for each version in ``capabilities.TESTED_VERSIONS``; the adapter
owns the lock its updates and checks run under."""

from __future__ import annotations

from typing import Any

from aew.harness.opencode import capabilities
from aew.harness.wait_binding import Binding


def qualified(platform: str, version: str) -> bool:
    return platform == "linux" and version in capabilities.TESTED_VERSIONS


class Calls:
    def __init__(self) -> None:
        self.epoch = 0
        self.step: str | None = None
        self.calls: dict[str, int] = {}
        self.serial = 0
        self.lost_at: str | None = None

    def clear(self) -> None:
        self.epoch += 1
        self.step = None
        self.calls.clear()
        self.lost_at = None

    def stream_dropped(self, at: str) -> None:
        # Repeated drops with no newly observed step must keep the first loss available for diagnosis.
        lost_at = self.lost_at or at
        self.clear()
        self.lost_at = lost_at

    def event(self, kind: str, data: dict[str, Any], tool: str | None) -> None:
        step = data.get("assistantMessageID")
        call = data.get("id")
        if kind == "session.step.started":
            if step != self.step or not isinstance(step, str) or not step:
                self.clear()
                self.step = step if isinstance(step, str) and step else None
        elif kind in ("session.step.ended", "session.step.failed", "session.execution.succeeded",
                      "session.execution.failed", "session.execution.interrupted"):
            self.clear()  # even a mismatched end is a backstop: steps in a session are sequential
        elif kind == "session.tool.called" and tool in ("bash", "shell"):
            if self.step is not None and step == self.step and isinstance(call, str) and call:
                self.serial += 1
                self.calls[call] = self.serial
        elif kind in ("session.tool.success", "session.tool.failed") and isinstance(call, str):
            self.calls.pop(call, None)

    def snapshot(self) -> Binding | None:
        if self.step is None or not self.calls:
            return None
        return Binding(self.epoch, self.step, tuple(sorted(self.calls.items())))

    def valid(self, binding: Binding) -> bool:
        return (binding.epoch == self.epoch and binding.step == self.step and bool(binding.calls)
                and all(self.calls.get(call) == serial for call, serial in binding.calls))
