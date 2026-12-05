"""The operator's stored OpenCode login, read on the host for contained provider relays.

Workers use the deciding API-key row for Anthropic, Google, OpenAI or OpenCode. A different
deciding row supplies no API key, even if an older API-key row exists. A worker pinned to
a plan login resolves OAuth separately. Worker diagnostics omit the store path. A read-only WAL connection
can create SQLite sidecars, while the database content stays unchanged.

OpenCode 2.0.18 keeps each login as a row of the ``credential`` table in its SQLite database, ``<data>/opencode.db``
(``$XDG_DATA_HOME/opencode``, by default ``~/.local/share/opencode``; ``OPENCODE_DB`` names another), read in the pinned
bundle on 2026-10-25. A row's ``integration_id`` is the provider's id (the legacy import files each ``auth.json``
entry under its provider's key), and its ``value`` is JSON: ``{type: "key", key}`` for an API key, ``{type: "oauth",
methodID, refresh, access, expires, metadata}`` for a refreshing login.

AEW reads it and writes nothing (ADR-0009): SQLite's read-only mode with a busy timeout, never ``immutable``, since the
operator's own OpenCode may be writing it (WAL). What is read stays in this process's memory, for the relay; it is
never printed, logged or put in the sandbox. :func:`stored` returns the logins with what each holds, and the reason
when there are none to read.

The operator's own OpenCode wrote the store, and it may be newer than the 2.0.18 AEW pins (the designer's addendum 2 to
the CS-4 hand-off, ruling 1). A provider's row in a shape other than those two is ``unknown``: AEW never guesses at
it, and never falls back to an older row of that provider.
"""

from __future__ import annotations

import json
import os
import sqlite3
import stat
import time
from collections.abc import Mapping
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from aew.harness.containment import relay
from aew.harness.opencode import capabilities

DB = "opencode.db"
# Where an AEW-kept OpenCode state directory (the Lead's, per project; a worker run's) holds its store
STORE_REL = f"xdg-data/opencode/{DB}"
BUSY_TIMEOUT_S = 5.0  # the operator's OpenCode holds its write lock briefly; a launch waits this long at most
# Implementation bound: two SQLite busy waits total BUSY_TIMEOUT_S. Wall time also includes the pause and
# SQLite/filesystem work (5.36 s measured with a busy store).
RESOLVE_READ_ATTEMPTS = 2
RESOLVE_BUSY_TIMEOUT_S = BUSY_TIMEOUT_S / RESOLVE_READ_ATTEMPTS
RESOLVE_RETRY_PAUSE_S = 0.1
# A refreshing login the contained Lead relays as stored (the designer's addendum 1 to the CS-4 hand-off, option a).
# Implementation bound: a request that starts with less than this left on the access token may outlive it mid-answer
# (a 136 KB streamed answer took 7.8 s through a slow client in CS-3b's live lane), so the relay counts it expired.
EXPIRY_MARGIN_S = 60.0
# The cheapest use of the operator's own OpenCode that resolves, and so refreshes, a stored login: `opencode auth list`
# went to the provider's token endpoint with no model call (measured on the Rocky VM, 2026-10-25).
REFRESH_COMMAND = "opencode auth list"
# What the operator runs when a relayed login has expired: the expiry message and the launch's warning both give it.
REFRESH_STEP = (f"`{REFRESH_COMMAND}` at your own terminal: your OpenCode refreshes it there, and the Lead's next "
                "request then works, with no restart")
# The sign-in method of the plan login the pinned OpenCode makes and uses, by provider id: OpenCode 2.2.6's "Sign in
# with ChatGPT" (token sharing; its ChatGPT provider plugin, packages/core/src/plugin/provider/chatgpt.ts at v2.2.6,
# the same at v2.4.5). That plugin serves only a login of this method; a 2.0.18 `chatgpt-browser` login's token is
# for the ChatGPT Codex backend, not for the upstream the relay now sends to (``netns.REFRESHING_UPSTREAMS``).
PLAN_METHODS = {"openai": "chatgpt-token-sharing"}
# Headers a refreshing login's requests carry from its stored metadata, which the relay sets so that the operator's
# values never go inside: header -> metadata key. OpenCode 2.0.18's ChatGPT login sends its account id (measured).
LOGIN_HEADERS = {"openai": {"chatgpt-account-id": "accountID"}}
RELAY_NO_REFRESH = "aew-relay-no-refresh"
# The files SQLite keeps beside a database (its write-ahead log, the log's index, the rollback journal): they hold rows
# not yet in the database, and appear and go while the database is open, after any launch.
SIDECARS = ("-wal", "-shm", "-journal")
# Where OpenCode keeps each kind of directory under the home directory when its XDG variable is unset.
XDG_DEFAULTS = {"data": (".local", "share"), "config": (".config",), "state": (".local", "state"),
                "cache": (".cache",)}


UNKNOWN = "unknown"  # a row in a shape AEW does not know: nothing of it is read out
# The ``credential`` table as OpenCode 2.0.18's migrations leave it (read in the 2.0.18 bundle; unchanged at 2.2.6,
# measured by tools/harness_qualify's `login.store`): each column's name and declared type, in order. The Lead's
# login seed writes only to a table exactly like it, and skips any other, so a newer OpenCode's schema is met by not
# writing, never by a row in a shape AEW guessed at (E118).
CREDENTIAL_SCHEMA = (("id", "text"), ("integration_id", "text"), ("label", "text"), ("value", "text"),
                     ("connector_id", "text"), ("method_id", "text"), ("active", "integer"),
                     ("time_created", "integer"), ("time_updated", "integer"))
CREDENTIAL_COLUMNS = ("id", "integration_id", "label", "value", "method_id", "active", "time_created", "time_updated")
# S608: the statement is built from the constant column names above; the values are bound parameters.
CREDENTIAL_INSERT = (f"INSERT INTO credential ({', '.join(CREDENTIAL_COLUMNS)}) "  # noqa: S608
                     f"VALUES ({', '.join('?' * len(CREDENTIAL_COLUMNS))})")
# Where 2.0.18 keeps each session's own permission rules (evaluated after the agent's): the ``permission`` column of
# its session table, ``session_v2`` (``session`` before the migration that renamed it), read in the 2.0.18 bundle;
# still ``session_v2`` at 2.2.6, and no other table holds the column (measured, `login.store`).
SESSION_TABLES = ("session_v2", "session")
SESSION_RULES_COLUMN = "permission"
STORE_OUTSIDE_STATE = "lead_store_outside_state"


class StoreSchemaChanged(sqlite3.DatabaseError):
    """A table of an OpenCode store is not the one AEW knows (the pinned version's)."""


def _columns(con: sqlite3.Connection, table: str) -> list[tuple[str, str]]:
    return [(row[1], str(row[2]).lower()) for row in con.execute(f"PRAGMA table_info({table})")]


def require_schema(con: sqlite3.Connection, table: str, schema: tuple[tuple[str, str], ...]) -> None:
    """Raise :class:`StoreSchemaChanged` unless ``table``'s columns are exactly ``schema``: the same names, declared
    types and order, none missing and none extra."""
    have = _columns(con, table)
    if have != list(schema):
        names, known = dict(have), dict(schema)
        diff = [*(f"no {n}" for n in known if n not in names), *(f"an extra {n}" for n in names if n not in known),
                *(f"{n} {names[n]}, not {known[n]}" for n in known if n in names and names[n] != known[n])]
        raise StoreSchemaChanged(f"the {table} table is not OpenCode {', '.join(capabilities.TESTED_VERSIONS)}'s: "
                                 f"{', '.join(diff) or 'its columns are in another order'}")


def own_store(db: Path, state: Path) -> None:
    """Refuse (``CONTAINMENT_UNAVAILABLE``, :data:`STORE_OUTSIDE_STATE`) unless the Lead's store, its directory and
    each file SQLite keeps beside it, where present, are a regular file (a directory for the directory) whose real path
    lies inside the Lead's state directory: AEW writes that store on the host, so it writes nothing else (E118)."""
    from aew.errors import ContainmentUnavailable

    root = Path(os.path.realpath(state))
    for path in (db.parent, db, *(db.with_name(db.name + s) for s in SIDECARS)):
        if not os.path.lexists(path):
            continue
        kind = stat.S_ISDIR if path == db.parent else stat.S_ISREG
        if not kind(os.lstat(path).st_mode) or not Path(os.path.realpath(path)).is_relative_to(root):
            raise ContainmentUnavailable(
                f"the contained Lead's OpenCode store must be a regular file inside its state directory ({state}), "
                f"and {path} is not: move it aside, then start `aew opencode` again", reason=STORE_OUTSIDE_STATE,
                path=str(path))


def clear_failure_step(db: Path, exc: BaseException) -> str:
    """What the operator does when the Lead's store could not be cleared: wait for a busy store, else move it aside."""
    if isinstance(exc, sqlite3.OperationalError) and any(w in str(exc).lower() for w in ("locked", "busy")):
        return f"start `aew opencode` again once nothing holds {db}"
    return (f"move {db} aside (OpenCode makes a new one, without the Lead's earlier sessions), then start "
            f"`aew opencode` again")


def clear_saved_permissions(db: Path, state: Path) -> int:
    """Remove every saved permission and every session's own permission rules from the contained Lead's own OpenCode
    store (never the operator's, which AEW only reads), and return how many rows changed: the contained Lead starts
    each session with none (E118). OpenCode 2.0.18 keeps the saved ones in the ``permission`` table, in either of its
    two schemas, so the whole table is cleared whatever its columns, and a session's rules in its session table's
    ``permission`` column (:data:`SESSION_TABLES`), set to null. No database, or no such table, means nothing is kept;
    a session table without that column is a schema AEW does not know (:class:`StoreSchemaChanged`). The store must be
    the Lead's own (:func:`own_store`). A failure raises (:class:`OSError`, :class:`sqlite3.Error`), for the caller to
    refuse the start."""
    own_store(db, state)
    if not db.is_file():
        return 0
    con = sqlite3.connect(db, timeout=BUSY_TIMEOUT_S)
    try:
        with con:
            tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            changed = con.execute("DELETE FROM permission").rowcount if "permission" in tables else 0
            for table in (t for t in SESSION_TABLES if t in tables):
                if SESSION_RULES_COLUMN not in dict(_columns(con, table)):
                    raise StoreSchemaChanged(f"the {table} table has no {SESSION_RULES_COLUMN} column")
                # S608: the table and column names are the constants above
                changed += con.execute(f"UPDATE {table} SET {SESSION_RULES_COLUMN} = NULL "  # noqa: S608
                                       f"WHERE {SESSION_RULES_COLUMN} IS NOT NULL").rowcount
            return changed
    finally:
        con.close()


AEW_ROW_PREFIX = "cred_aew_"  # the ids of the login rows AEW writes in the contained Lead's store, one per provider


_AEW_ROW_PATTERN = AEW_ROW_PREFIX.replace("_", r"\_") + "%"


def surviving_login_providers(db: Path, state: Path) -> set[str]:
    """Providers with a project login that the default Lead's startup cleanup preserves. Inspect names only."""
    own_store(db, state)
    if not db.is_file():
        return set()
    with closing(sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True, timeout=BUSY_TIMEOUT_S)) as con:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='credential'").fetchone():
            return set()
        require_schema(con, "credential", CREDENTIAL_SCHEMA)
        return {row[0] for row in con.execute(
            "SELECT DISTINCT integration_id FROM credential WHERE id NOT LIKE ? ESCAPE '\\'", (_AEW_ROW_PATTERN,))}


def clear_aew_logins(db: Path, state: Path) -> int:
    """Remove every login row AEW wrote in the contained Lead's own OpenCode store (``cred_aew_<provider>``), and
    return how many went. Each holds an earlier session's relay sentinel, which no relay of this session knows: left
    active, OpenCode would send it in place of the session's own credential. Run at every contained start, whatever
    the session's logins, before the session writes its own. A provider left with no active row, because AEW's row had
    set its others inactive, gets its newest row (by ``time_updated``) active again. AEW never recorded which of them
    was active before, so with several rows of one provider the newest need not be the one OpenCode had. No database,
    or no ``credential`` table, means there is nothing to remove; a ``credential`` table of another shape is one AEW
    does not know (:class:`StoreSchemaChanged`). The store must be the Lead's own (:func:`own_store`). A failure raises
    (:class:`OSError`, :class:`sqlite3.Error`), for the caller to refuse the start."""
    own_store(db, state)
    if not db.is_file():
        return 0
    con = sqlite3.connect(db, timeout=BUSY_TIMEOUT_S)
    try:
        with con:
            tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            if "credential" not in tables:
                return 0
            require_schema(con, "credential", CREDENTIAL_SCHEMA)
            providers = [row[0] for row in con.execute(
                "SELECT DISTINCT integration_id FROM credential WHERE id LIKE ? ESCAPE '\\'", (_AEW_ROW_PATTERN,))]
            removed = con.execute("DELETE FROM credential WHERE id LIKE ? ESCAPE '\\'", (_AEW_ROW_PATTERN,)).rowcount
            for provider in providers:
                if con.execute("SELECT 1 FROM credential WHERE integration_id = ? AND active = 1",
                               (provider,)).fetchone() is None:
                    con.execute("UPDATE credential SET active = 1 WHERE rowid = (SELECT rowid FROM credential "
                                "WHERE integration_id = ? ORDER BY time_updated DESC, rowid DESC LIMIT 1)",
                                (provider,))
            return removed
    finally:
        con.close()


@dataclass(frozen=True)
class Login:
    """One provider's login: ``kind`` is ``key``, ``oauth`` or :data:`UNKNOWN`. ``secret`` (the key, or the OAuth
    access token) and ``metadata`` are never in ``repr``."""

    integration: str
    kind: str
    method: str | None = None
    secret: str = field(default="", repr=False)
    expires: int | None = None  # oauth: when the access token expires, in milliseconds since the epoch
    metadata: Mapping[str, Any] = field(default_factory=dict, repr=False)


def operator_dir(env: Mapping[str, str], kind: str) -> Path:
    """The operator's OpenCode directory of ``kind`` (``data``, ``config``, ``state`` or ``cache``), from their
    environment: ``$XDG_<KIND>_HOME/opencode``, or its default under the home directory (:data:`XDG_DEFAULTS`)."""
    home = Path(env.get("HOME") or os.path.expanduser("~"))
    return Path(env.get(f"XDG_{kind.upper()}_HOME") or home.joinpath(*XDG_DEFAULTS[kind])) / "opencode"


def db_path(env: Mapping[str, str]) -> Path:
    """Where the operator's OpenCode keeps its database, from the operator's environment."""
    named = env.get("OPENCODE_DB")
    if named:
        return Path(named) if os.path.isabs(named) else operator_dir(env, "data") / named
    return operator_dir(env, "data") / DB


def store_files(env: Mapping[str, str], *, real: bool = False) -> list[Path]:
    """The login database and the files SQLite keeps beside it (:data:`SIDECARS`), where the environment puts it or,
    with ``real``, where it really is."""
    db = Path(os.path.realpath(db_path(env))) if real else db_path(env)
    return [db, *(db.with_name(db.name + suffix) for suffix in SIDECARS)]


def operator_masks(env: Mapping[str, str]) -> dict[Path, tuple[str, ...]]:
    """``{directory: the variable that puts it there, none where it is OpenCode's default}``: the operator's OpenCode
    data, configuration, state and cache directories, as the operator's environment puts them, which a contained run
    masks whole (``containment.layout``; STG-05 CS-4, outcome 2, and addendum 4, ruling 2). The files it keeps
    elsewhere are :func:`operator_files`."""
    out: dict[Path, tuple[str, ...]] = {}
    for kind in XDG_DEFAULTS:  # two variables may put two kinds in one directory: each is named
        variable = f"XDG_{kind.upper()}_HOME"
        out[operator_dir(env, kind)] = (*out.get(operator_dir(env, kind), ()), *((variable,) if env.get(variable)
                                                                                 else ()))
    return out


def operator_files(env: Mapping[str, str]) -> dict[Path, tuple[str, ...]]:
    """``{file: the variable that puts it there}``: the files of the operator's OpenCode that may lie outside
    :func:`operator_masks`' directories, which a contained run leaves out of their directories (``containment.layout``;
    STG-05 CS-4, addendum 6): the login database with its sidecars (:func:`store_files`), and the configuration file
    ``OPENCODE_CONFIG`` names, each where the variable puts it and where it really is. A file may be absent: its name is
    left out all the same, so one made during the session is not seen."""
    out: dict[Path, tuple[str, ...]] = {}
    data = "XDG_DATA_HOME" if env.get("XDG_DATA_HOME") else None
    db = ("OPENCODE_DB",) if env.get("OPENCODE_DB") else (data,) if data else ()
    for path in (*store_files(env), *store_files(env, real=True)):
        out.setdefault(path, db)
    if env.get("OPENCODE_CONFIG"):
        named = Path(os.path.abspath(env["OPENCODE_CONFIG"]))
        for path in (named, Path(os.path.realpath(named))):
            out.setdefault(path, ("OPENCODE_CONFIG",))
    return out


def _read(integration: str, method: str | None, value: Any, *, api_key_only: bool = False) -> Login:
    """A row as a :class:`Login`; :data:`UNKNOWN` unless its value is one of OpenCode 2.0.18's two shapes."""
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        parsed = None
    meta = parsed.get("metadata") if isinstance(parsed, dict) else None
    meta = {} if meta is None else meta  # absent, or JSON null: none
    if not isinstance(parsed, dict) or not isinstance(meta, dict):
        return Login(integration, UNKNOWN, method)
    if parsed.get("type") == "key" and isinstance(parsed.get("key"), str):
        return Login(integration, "key", method, parsed["key"], metadata=meta)
    expires = parsed.get("expires")
    if (parsed.get("type") == "oauth" and isinstance(parsed.get("access"), str)
            and isinstance(expires, (int, float)) and not isinstance(expires, bool)
            and abs(expires) < 2**53):
        if api_key_only:
            return Login(integration, "oauth", method)
        return Login(integration, "oauth", str(parsed.get("methodID") or method or ""), parsed["access"], int(expires),
                     meta)
    return Login(integration, UNKNOWN, method)


def stored(env: Mapping[str, str]) -> tuple[list[Login], str | None]:
    """``(logins, why none)``: each provider's login, the active row where a provider has several (else its newest),
    sorted by provider; that row decides, :data:`UNKNOWN` when AEW does not know its shape. ``why`` says, in the
    operator's terms and without any value, why nothing could be read."""
    path = db_path(env)
    if not path.is_file():
        return [], "the OpenCode login database is missing"
    try:
        con = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=BUSY_TIMEOUT_S)
        try:
            rows = con.execute("SELECT integration_id, method_id, active, value, time_updated FROM credential "
                               "ORDER BY integration_id, active IS NOT 1, time_updated DESC, rowid DESC").fetchall()
        finally:
            con.close()
    except sqlite3.Error as exc:
        return [], f"the OpenCode login database could not be read ({type(exc).__name__})"
    out: dict[str, Login] = {}
    for integration, method, _active, value, _updated in rows:
        if integration and integration not in out:
            out[integration] = _read(str(integration), method, value)
    return [out[k] for k in sorted(out)], None


def unknown_remedy(provider: str) -> str:
    """Why a stored login in a shape AEW does not know is not used, and what serves its provider instead."""
    from aew.harness.containment import netns

    variable = netns.PROVIDER_KEY_ENV.get(provider)
    return (f"in a shape AEW does not know (AEW reads OpenCode {', '.join(capabilities.TESTED_VERSIONS)}'s, and never "
            "guesses at another), so the contained Lead does not use it"
            + (f"; to serve {provider} with an API key instead, start `aew opencode --provider-env {variable}`"
               if variable and provider not in netns.CATALOG_ADDRESSED else ""))


def plan_method_issue(entry: Login) -> str | None:
    """Why ``entry``, a refreshing login, cannot be relayed (its sign-in method is not :data:`PLAN_METHODS`'s, so its
    token is not one the relay's upstream takes), with what to do; ``None`` when it can be."""
    wanted = PLAN_METHODS.get(entry.integration)
    if wanted is None or entry.method == wanted:
        return None
    return (f"is from an earlier OpenCode's sign-in ({entry.method or 'no method'}), which OpenCode "
            f"{', '.join(capabilities.TESTED_VERSIONS)} no longer uses and whose token the provider refuses. Log in "
            f"again with ChatGPT at your own terminal (`opencode auth login {entry.integration}`)")


class StoredLogin:
    """Resolve one provider's deciding login on each request, read-only and without refreshing it."""

    def __init__(self, integration: str, base: Mapping[str, str]) -> None:
        self.integration, self.base = integration, dict(base)

    def _deciding_row(self) -> tuple[str | None, Any] | None:
        path = db_path(self.base)
        for attempt in range(RESOLVE_READ_ATTEMPTS):
            try:
                if not stat.S_ISREG(path.stat().st_mode):
                    break
                with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True,
                                             timeout=RESOLVE_BUSY_TIMEOUT_S)) as con:
                    return con.execute(
                        "SELECT method_id, value FROM credential WHERE rowid = ("
                        "SELECT rowid FROM credential WHERE integration_id = ? "
                        "ORDER BY active IS NOT 1, time_updated DESC, rowid DESC LIMIT 1)",
                        (self.integration,),
                    ).fetchone()
            except FileNotFoundError:
                return None
            except sqlite3.Error as exc:
                code = getattr(exc, "sqlite_errorcode", 0) & 0xff  # SQLite's low byte is the primary result code
                if code not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                    break
                if attempt + 1 == RESOLVE_READ_ATTEMPTS:
                    raise relay.Unavailable(
                        f"AEW: your stored {self.integration} login is in a busy or locked store. "
                        "Try again once the store is available.", cause="unreadable", retryable=True) from None
                time.sleep(RESOLVE_RETRY_PAUSE_S)
            except (OSError, ValueError):
                break
        raise relay.Unavailable(
            f"AEW: your stored {self.integration} login could not be read. If your own OpenCode cannot use the "
            f"store, move it aside so OpenCode can recreate it. Log in again with your own OpenCode "
            f"(`opencode auth login {self.integration}`).", cause="unreadable")

    def deciding_login(self) -> Login | None:
        row = self._deciding_row()
        return _read(self.integration, *row) if row is not None else None

    def __call__(self) -> tuple[str, dict[str, str]]:
        entry = self.deciding_login()
        label = f"AEW: your stored {self.integration} login"
        if entry is None:
            raise relay.Unavailable(f"{label} is missing. Log in with your own OpenCode (`opencode auth login`); "
                                    "the Lead's next request then works, with no restart.", cause="missing")
        if entry.kind == UNKNOWN or not entry.secret:
            raise relay.Unavailable(f"{label} is now {unknown_remedy(self.integration)}.", cause="unknown_shape")
        if entry.kind != "oauth":
            raise relay.Unavailable(f"{label} is now an API key, which this Lead session's relay was not set up for. "
                                    "Restart `aew opencode` to use it.", cause="kind_changed")
        if (issue := plan_method_issue(entry)) is not None:
            raise relay.Unavailable(f"{label} {issue}; the Lead's next request then works, with no restart.",
                                    cause="method_changed")
        if entry.expires is None or entry.expires <= (time.time() + EXPIRY_MARGIN_S) * 1000:
            raise relay.Unavailable(f"{label} has expired, and the contained Lead never refreshes it "
                                    f"(that would write your OpenCode's own login). Run {REFRESH_STEP}.",
                                    cause="expired")
        return self._grant(entry)

    def _grant(self, entry: Login) -> tuple[str, dict[str, str]]:
        meta = entry.metadata
        return entry.secret, {h: str(meta[k]) for h, k in LOGIN_HEADERS.get(self.integration, {}).items()
                              if meta.get(k)}

    def worker_grant(self) -> tuple[str, dict[str, str]]:
        """Resolve a plan worker's next request with the same read and cause as the Lead."""
        try:
            return self()
        except relay.Unavailable as exc:
            message = (f"AEW: the operator's {self.integration} plan login cannot be used ({exc.cause}). "
                       + ("Try again once the store is available." if exc.retryable else
                          "The operator renews it; this run cannot continue."))
            raise relay.Unavailable(message, cause=exc.cause, retryable=exc.retryable) from None


@dataclass(frozen=True)
class WorkerKey:
    secret: str = field(repr=False)
    generation: tuple[int, int | None]


REFRESHING_LOGIN = "refreshing_login"


def worker_keys(env: Mapping[str, str], providers: set[str]) -> tuple[dict[str, WorkerKey], dict[str, str]]:
    """Read the deciding API-key rows for the requested providers in one bounded operation.

    Select only the deciding row for each provider with ordinary SQLite SQL. Discard any row
    that is not an API-key row. To support Rocky 8 without SQLite JSON1, the host reads and
    parses the whole deciding value in Python. If it is OAuth, the text is discarded after
    classification. Its contents never reach a return value, record, log, error or sandbox.
    Diagnostics never include the path.
    """
    if not providers:
        return {}, {}
    path = db_path(env)
    if not path.is_absolute():
        return {}, dict.fromkeys(providers, "the stored OpenCode login database needs an absolute location")
    if not path.is_file():
        return {}, dict.fromkeys(providers, "the stored OpenCode login database is missing")
    try:
        con = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=BUSY_TIMEOUT_S)
        try:
            bindings = ", ".join("?" for _ in providers)
            rows = con.execute(
                "SELECT c.integration_id, c.rowid, c.time_updated, c.value FROM credential c "  # noqa: S608
                f"WHERE c.integration_id IN ({bindings}) AND c.rowid = ("
                "SELECT d.rowid FROM credential d WHERE d.integration_id = c.integration_id "
                "ORDER BY d.active IS NOT 1, d.time_updated DESC, d.rowid DESC LIMIT 1)",
                tuple(sorted(providers)),
            ).fetchall()
        finally:
            con.close()
    except sqlite3.Error as exc:
        locked = getattr(exc, "sqlite_errorcode", None) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)
        status = "locked" if locked else "unreadable"
        return {}, dict.fromkeys(providers, f"the stored OpenCode login database is {status}")
    found: dict[str, WorkerKey] = {}
    unavailable = dict.fromkeys(providers, "the stored OpenCode API-key row is missing")
    for provider, rowid, updated, value in rows:
        entry = _read(provider, None, value, api_key_only=True)
        if entry.kind == "key" and entry.secret:
            found[provider] = WorkerKey(entry.secret, (rowid, updated if type(updated) is int else None))
            del unavailable[provider]
        else:
            unavailable[provider] = (REFRESHING_LOGIN if entry.kind == "oauth"
                                     else "the stored OpenCode login has no supported API-key row")
    return found, unavailable
