"""OpenCode's live usage reader: the run's meter (:mod:`aew.harness.usage_live`) polls an OpenCode server (the cost and
usage ledger design v0.2).

**One poll** reads the server's own REST API, through the pinned 2.0.18 operations only (``session.list``,
``session.active``, ``session.message.list`` with ``type=assistant`` and ``type=compaction``, ``server.info``), and
relies on no event payload:

1. Every session on the server, with no filter, paged to the end in ascending order. The server is private to the run
   or the evaluator. At most ``SESSION_PAGES`` pages and ``usage_live.MAX_SESSIONS`` tracked sessions; past either the
   source is ``truncated`` (unknown).
2. New messages of each session whose totals moved, that is active, or whose reading is held or behind, from a saved
   ascending cursor. A message counts once, when it becomes terminal; counting stops at the first message that is not.
   2.0.18 answers a cursor whose anchor message is gone with an empty page, for good, and a revert deletes messages
   (P1(a), (d)): when the totals moved but the cursor's page is empty and its anchor is gone, the reader reads the
   session again from the start and skips what it counted already, by the last counted message's creation time.
3. Each session's ``Session.Info`` totals are its reported totals, and each terminal message a counted call, which the
   meter turns into the figure.

The facts this rests on are probe P1's, pinned with citations in ``tests/fixtures/opencode/live-usage-2.0.18.json``.
In short: a call's tokens appear only when it ends (its message gets ``time.completed`` and its tokens in the same
transaction as the session's totals); title and compaction usage reach the totals through ``session.usage.recorded``
(title usage is on no message; compaction usage is on its message too, recorded a moment later); a session's totals
cover that session only, never its children; nothing lowers them, but a fork copies its source's finished messages
into a new session whose totals start at zero, so a fork's copies (created before the fork) are never counted.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from aew.harness import usage as U
from aew.harness import usage_live as L
from aew.harness.opencode.client import OpenCodeError, OpenCodeUnavailable
from aew.harness.opencode.observations import observation

SESSION_PAGE = 50              # the pinned session.list default page
SESSION_PAGES = 6              # at most 300 sessions listed per poll (R2 nit 1); a seventh page is `truncated`
MESSAGE_PAGE = 200             # the pinned session.message.list maximum
MESSAGE_PAGES = 1              # pages per message type per session per poll: the rest is read on the next poll


def _obj(value: Any) -> Mapping[str, Any]:
    """A response object, or an empty one: a malformed reply is read as carrying nothing, never as a crash."""
    return value if isinstance(value, Mapping) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def model_key(ref: Any) -> L.ModelKey:
    """A message's ``Model.Ref`` as ``(provider, model, effort)``; OpenCode's ``default`` variant is no effort (as the
    adapter's ``_effective`` reads it). A missing or over-long id is no model: its tokens are left to the totals."""
    if not isinstance(ref, Mapping):
        return L.NO_MODEL
    provider = U.identifier(ref.get("providerID"), U.MAX_PROVIDER)
    model = U.identifier(ref.get("id"), U.MAX_MODEL)
    if provider is None or model is None:
        return L.NO_MODEL
    variant = ref.get("variant")
    effort = None if variant in (None, "", "default") else U.identifier(variant, U.MAX_EFFORT)
    return provider, model, effort


def _time(message: Mapping[str, Any], field: str) -> float | None:
    t = message.get("time")
    return L.number(t.get(field)) if isinstance(t, Mapping) else None


def totals(info: Mapping[str, Any]) -> L.Totals:
    """A ``Session.Info``'s totals. A fork starts with zero totals and copies of its source's finished messages, which
    keep their creation time: only messages created at or after the fork's own creation are its usage (P1(d);
    OpenCode's own stats query excludes the copies the same way)."""
    fork = isinstance(info.get("fork"), Mapping)
    return L.Totals(tokens=info.get("tokens"), cost=L.number(info.get("cost")), model=model_key(info.get("model")),
                    fork_after=(_time(info, "created") or 0.0) if fork else None)


def _call(kind: str, m: Mapping[str, Any]) -> L.Call:
    """A terminal message as the meter's neutral call: an assistant message's retries and what the worker did in it,
    a compaction's status."""
    retry = m.get("retry")
    attempts = retry.get("attempt") if isinstance(retry, Mapping) else None
    retries = attempts if isinstance(attempts, int) and not isinstance(attempts, bool) and attempts > 0 else 0
    assistant = kind == "assistant"
    return L.Call(kind=kind, tokens=m.get("tokens"), model=model_key(m.get("model")), cost=L.number(m.get("cost")),
                  created_ms=_time(m, "created"), completed_ms=_time(m, "completed"), retries=retries,
                  completed=not assistant and m.get("status") == "completed",
                  observation=observation(m) if assistant else None)


class PollReader:
    """The meter's reader of one OpenCode server. ``client`` may be bound later: a run's meter exists before its server
    does (L2), and it is the meter's own client, never the adapter's."""

    def __init__(self, client: Any = None) -> None:
        self.client = client

    @property
    def harness(self) -> str:
        from aew.harness.opencode.adapter import OpenCodeAdapter  # the adapter imports this module

        return OpenCodeAdapter.name

    def ready(self) -> bool:
        return self.client is not None

    def read(self, meter: L.Meter, state: dict[str, Any]) -> set[str]:
        return _Pass(self.client, meter).run(state)

    def committed(self, state: Mapping[str, Any]) -> None:
        """Nothing to forget: the state's own cursors say where the next read starts."""


class _Pass:
    """One read of the server: its client, the meter it reads for (each request's timeout, the progress tracker) and
    the sessions found in flight. One per read, so a poll and ``final()`` read beside each other safely."""

    def __init__(self, client: Any, meter: L.Meter) -> None:
        self.client, self.meter = client, meter
        self.active: set[str] = set()

    def _get(self, path: str, params: dict[str, str] | None = None) -> Any:
        try:
            return self.client.get(path, params, timeout=self.meter.timeout())
        except (OpenCodeError, OpenCodeUnavailable) as exc:
            raise L.MeterError(f"{path}: {exc}") from None

    def run(self, state: dict[str, Any]) -> set[str]:
        """One read of the server into ``state`` (a private copy), outside the meter's lock."""
        if self.meter.server_version is None:
            version = _obj(self._get("/api/info")).get("version")
            self.meter.server_version = U.identifier(version, L.MAX_VERSION) or "unknown"
        listed = self._list_sessions(state)
        active_raw = _obj(self._get("/api/session/active")).get("data")
        self.active = {str(k) for k in active_raw} if isinstance(active_raw, dict) else set()
        for info in listed:
            sid = str(info["id"])
            s, new = L.tracked(state, sid)
            if s is None:
                continue
            moved = L.observe_totals(state, s, totals(info))
            if new or moved or sid in self.active or any(s["types"][t]["held"] or s["types"][t]["more"]
                                                         for t in L.TYPES):
                for kind in L.TYPES:
                    if not self._read_messages(state, s, sid, kind, moved):
                        break  # the session vanished between the list and its messages: it keeps its figure
        return self.active

    def _list_sessions(self, state: dict[str, Any]) -> list[dict[str, Any]]:
        """Every session, oldest first (2.0.18 orders and anchors the list on ``time.updated``: a session updated while
        the list is paged moves later, so it is met again, never skipped; duplicates are dropped by id)."""
        out: dict[str, dict[str, Any]] = {}
        params: dict[str, str] = {"order": "asc", "limit": str(SESSION_PAGE)}
        for page_no in range(SESSION_PAGES):
            page = _obj(self._get("/api/session", params))
            data = [s for s in _list(page.get("data")) if isinstance(s, dict)]
            for s in data:
                sid = U.identifier(s.get("id"), L.MAX_ID)
                if sid is None:
                    state["truncated"] = True  # a session the meter cannot name cannot be tracked
                    continue
                out[sid] = s
            nxt = _obj(page.get("cursor")).get("next")
            if len(data) < SESSION_PAGE or not isinstance(nxt, str) or not nxt:
                break
            if page_no == SESSION_PAGES - 1:  # a full last page: the end was not reached (R2 nit 1)
                state["truncated"] = True
                break
            params = {"cursor": nxt, "limit": str(SESSION_PAGE)}
        return list(out.values())

    def _read_messages(self, state: dict[str, Any], s: dict[str, Any], sid: str, kind: str, moved: bool) -> bool:
        st = s["types"][kind]
        pages = MESSAGE_PAGES
        while pages > 0:
            pages -= 1
            params = {"type": kind, "limit": str(MESSAGE_PAGE)}
            if st["cursor"]:
                params["cursor"] = st["cursor"]  # the pinned operation: a cursor is never combined with order
            else:
                params["order"] = "asc"
            page = self._session_get(sid, "/message", params)
            if page is None:
                return False  # the session vanished between the list and its messages: it keeps its figure
            items = [m for m in _list(_obj(page).get("data")) if isinstance(m, dict)]
            if not items and st["cursor"] and moved and not self._anchor_exists(sid, st["anchor"]):
                # 2.0.18 answers a cursor whose anchor is gone with an empty page, for good (SessionStore.messages:
                # `if(r.cursor&&!c)return[]`), and a revert deletes messages from its boundary on (P1(d)): read the
                # session again from the start, skipping what was passed already.
                if st["last_created"] is None:
                    state["truncated"] = True  # nothing to skip by: the source cannot be re-synced
                    return True
                st["cursor"] = st["anchor"] = None
                st["floor"] = st["last_created"]
                pages += 1  # the re-read replaces the empty page
                continue
            if not self._count_page(state, s, sid, kind, st, items):
                st["held"], st["more"] = True, False
                return True
            st["held"] = False
            nxt = _obj(_obj(page).get("cursor")).get("next")
            if items and isinstance(nxt, str) and nxt:
                anchor = U.identifier(items[-1].get("id"), L.MAX_ID)
                if len(nxt) > L.MAX_CURSOR or anchor is None:
                    state["truncated"] = True
                    return True
                st["cursor"], st["anchor"] = nxt, anchor  # every message of the page is passed: read after it
            st["more"] = len(items) >= MESSAGE_PAGE
            if not st["more"]:
                return True
        return True

    def _session_get(self, sid: str, rest: str, params: dict[str, str] | None = None) -> Any:
        """A session route; None when it answers 404 (the session or message is gone)."""
        try:
            return self.client.get(f"/api/session/{sid}{rest}", params, timeout=self.meter.timeout())
        except OpenCodeError as exc:
            if exc.status == 404:
                return None
            raise L.MeterError(f"{rest} of {sid}: {exc}") from None
        except OpenCodeUnavailable as exc:
            raise L.MeterError(f"{rest} of {sid}: {exc}") from None

    def _anchor_exists(self, sid: str, anchor: str | None) -> bool:
        """Whether the cursor's anchor message is still there (the pinned ``session.message.get``); an unknown anchor
        is treated as gone, which only costs a re-read."""
        return anchor is not None and self._session_get(sid, f"/message/{anchor}") is not None

    def _count_page(self, state: dict[str, Any], s: dict[str, Any], sid: str, kind: str, st: dict[str, Any],
                    items: list[dict[str, Any]]) -> bool:
        """Count the page's terminal messages in order after the last one passed. False when counting stopped at a
        message still in progress (the cursor and the last passed id stay before it).

        Messages are skipped as passed already when they come before the last passed id on the page, or, once a
        revert deleted that message (it should be on the page, being after the cursor's anchor, and is not), when
        they were created at or before it: 2.0.18 orders a session's messages by position, and a revert keeps only
        those before its boundary, so every survivor was passed. A message created in the same millisecond as the
        deleted one and never counted is skipped too; its usage stays in the figure through the totals."""
        last = st["last"]
        start = 0
        ids = [m.get("id") for m in items]
        if last is not None and last in ids:
            start = ids.index(last) + 1
        elif last is not None and st["anchor"] != last and st["last_created"] is not None:
            st["floor"] = st["last_created"]
        floor = st["floor"]
        for m in items[start:]:
            created = _time(m, "created")
            if floor is not None and (created or 0.0) <= float(floor):
                continue  # passed before a revert deleted the last passed message
            if not self._terminal(kind, m, sid):
                return False
            mid = U.identifier(m.get("id"), L.MAX_ID)
            if mid is None:
                state["truncated"] = True
                return False
            call = _call(kind, m)
            if not L.copied(s, call):
                L.count_call(state, st, call, self.meter.progress)
            st["last"], st["last_created"] = mid, created
        return True

    def _terminal(self, kind: str, m: Mapping[str, Any], sid: str) -> bool:
        if kind == "compaction":  # Session.Message.Compaction: running | completed | failed (P1(f))
            return m.get("status") in ("completed", "failed")
        # R3-m1: completed, or failed, or finished while its session is idle. On 2.0.18 `finish` and `error` are only
        # ever set together with `time.completed` (P1(a)), so `time.completed` alone decides there.
        return (_time(m, "completed") is not None or isinstance(m.get("error"), Mapping)
                or (m.get("finish") is not None and sid not in self.active))


def OpenCodeMeter(client: Any, *, root_session: str, version: str, s_pot: int, state_path: Path,  # noqa: N802
                  k_assumed: int = 2, pinned_model: Mapping[str, Any] | None = None,
                  request_timeout_s: float = 2.0) -> L.Meter:
    """The meter of an evaluator-owned OpenCode server (R, R+, the A arm's headless Lead): its source is the root
    session, and its token semantics are the OpenCode adapter's pinned table (m6). The evaluator owns ``client`` and
    places ``state_path`` in the arm host's run root. ``pinned_model`` is a ``Model.Ref``."""
    from aew.harness.opencode.adapter import OpenCodeAdapter  # the adapter imports this module

    return L.Meter(PollReader(client), source={"kind": "session", "id": root_session}, version=version,
                   semantics_table=OpenCodeAdapter.token_semantics, s_pot=s_pot, k_assumed=k_assumed,
                   state_path=state_path, request_timeout_s=request_timeout_s, main_session=root_session,
                   pinned_model=model_key(pinned_model) if pinned_model is not None else None)
