"""The bounds of what the Lead passes to a consult: one question, and the paths it points the agent at. This module
imports no engine code: the Lead's MCP transport, which the `aew lead mcp` process builds without the engine, states
them in the `consult` tool's schema, and ``aew.engine.consult_ops`` refuses a call past them."""

from __future__ import annotations

QUESTION_MAX = 8000
PATHS_MAX, PATH_MAX = 50, 400
