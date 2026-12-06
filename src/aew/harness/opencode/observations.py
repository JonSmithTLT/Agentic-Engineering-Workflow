"""OpenCode's assistant messages as the progress digest's neutral records (:class:`aew.harness.progress.Observation`).

**What OpenCode carries** (the steering PR 1 probe of OpenCode 2.0.18; the tool parts are pinned in
``tests/fixtures/opencode/openapi-2.0.18.min.json``):

- ``write`` and ``edit`` tool parts name their file in ``state.input.path``, and ``edit`` also in
  ``state.metadata.files[].file``. 2.0.18 offers no patch tool to a run. Both are ``file`` steps.
- A ``shell`` tool part, a ``command`` step, holds its command in ``state.input.command`` and its exit code in
  ``state.metadata.exit``. A failing command is a ``completed`` part with a non-zero exit, not an ``error`` part. A
  backgrounded or running shell is a ``running`` part with no exit.
- ``state.input.path`` is the path as the model sent it, relative or absolute (the Linux check); ``edit``'s
  ``metadata.files[].file`` is workspace-relative. The tracker makes both workspace-relative.
- Every tool part has ``time.completed`` (epoch ms) once it ends.
- An assistant message's words are its ``text`` parts.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from aew.harness.progress import COMMAND, FILE, OTHER, Observation, ToolStep

KINDS: Mapping[str, str] = {"write": FILE, "edit": FILE, "shell": COMMAND}


def observation(message: Mapping[str, Any]) -> Observation:
    """One assistant message: its words (its ``text`` parts, the blank ones left out) and its tool parts in order. A
    message with no content list is an empty observation."""
    content = message.get("content")
    if not isinstance(content, list):
        return Observation()
    texts = [p["text"] for p in content
             if isinstance(p, Mapping) and p.get("type") == "text" and isinstance(p.get("text"), str)]
    said = "\n".join(t for t in texts if t.strip())
    steps = tuple(step for part in content if isinstance(part, Mapping) and part.get("type") == "tool"
                  for step in [_step(part)] if step is not None)
    return Observation(text=said or None, steps=steps)


def _step(part: Mapping[str, Any]) -> ToolStep | None:
    pid = part.get("id")
    st = part.get("state")
    if not isinstance(pid, str) or not isinstance(st, Mapping):
        return None
    status = st.get("status")
    kind = KINDS.get(str(part.get("name")), OTHER)
    inp = st.get("input")
    meta = st.get("metadata")
    paths: list[str] = []
    command = exit_code = None
    if kind == FILE:
        if isinstance(inp, Mapping) and isinstance(inp.get("path"), str):
            paths.append(inp["path"])
        files = meta.get("files") if isinstance(meta, Mapping) else None
        if isinstance(files, list):
            paths += [f["file"] for f in files if isinstance(f, Mapping) and isinstance(f.get("file"), str)]
    elif kind == COMMAND:
        command = inp.get("command") if isinstance(inp, Mapping) else None
        exit_code = meta.get("exit") if isinstance(meta, Mapping) else None
    return ToolStep(id=pid, kind=kind, status=status if isinstance(status, str) else "",
                    paths=tuple(paths), command=command if isinstance(command, str) else None,
                    exit=exit_code if isinstance(exit_code, int) and not isinstance(exit_code, bool) else None,
                    output=_output(st) if kind == COMMAND else None, completed_s=_completed_s(part))


def _output(st: Mapping[str, Any]) -> str | None:
    content = st.get("content")
    if not isinstance(content, list):
        return None
    texts = [str(c["text"]) for c in content if isinstance(c, Mapping) and isinstance(c.get("text"), str)]
    return "\n".join(texts) if texts else None


def _completed_s(part: Mapping[str, Any]) -> float | None:
    t = part.get("time")
    v = t.get("completed") if isinstance(t, Mapping) else None
    return round(float(v) / 1000.0, 3) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
