"""Expose the Lead's typed actions through a shared catalog and runner.

``contract`` declares the tools and arguments. ``run`` validates and executes
a call and returns a ``StageResult`` with the current action projection from
``projection``. ``stage`` coordinates actions with more than one engine step.
The Lead tool server and ``aew lead tool`` translate between their transports
and this shared result. ``readable`` formats the result for the terminal and
for the Lead.

The engine makes legality and workflow decisions. A transport forwards the
arguments and result of the same typed operation.
"""

from __future__ import annotations

SURFACE = "aew/surface/v1"
SERVER_NAME = "aew-lead"  # the Lead's MCP server; `aew-run` and `aew-knowledge` are separate namespaces
