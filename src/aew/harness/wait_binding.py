"""Foreground-call lifetime for a worker wait (F9-A amendment 1 A3).

The adapter owns the lock: update and snapshot/valid checks run under that same lock. No process ancestry, model
text, digest or run-directory file can establish this binding. Stream loss invalidates every prior snapshot. Each
adapter reads its harness's own lifetimes (OpenCode's: ``aew.harness.opencode.waits``) and says where it is qualified
(``HarnessAdapter.offers_message_wait``).
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Any

# Qualified Linux 2.2.6: 119.98 s default, conservatively measured maximum 88 s (messaging.shell_timeout).
# Windows runtime remains NOT RUN; this constant does not enable an unsupported adapter's binding.
MAX_WAIT_S = 88
CALL_GRACE_S = 2.0


def preamble_wait_supported(profile: dict[str, Any]) -> bool:
    """Only the measured host/harness is offered a wait; adapter runtime version is independently checked at use."""
    from aew.errors import HarnessIncompatible
    from aew.harness import registry

    try:
        adapter = registry.load(str(profile.get("harness") or ""))
    except HarnessIncompatible:
        return False
    return adapter.offers_message_wait(sys.platform)


@dataclass(frozen=True)
class Binding:
    epoch: int
    step: str
    calls: tuple[tuple[str, int], ...]
