"""Storage for tracked Roblox players.

Three backends, picked from the environment:
  * PostgreSQL  - DATABASE_URL starts with postgres:// or postgresql://
  * Turso/libSQL - TURSO_DATABASE_URL is set, or DATABASE_URL is libsql://
  * SQLite      - everything else (DB_PATH, default tracker.db)

The code below always writes SQLite-style SQL with "?" placeholders.
Each backend adapts the SQL and the rows, so one class serves all three.

Tables:
  friends        - players of every Telegram chat with the last snapshot
  settings       - check interval of every chat
  status_history - every status change (the timeline and the statistics)
  avatar_sets    - last known avatar look
  user_settings  - notification mode, quiet hours, timezone, digest
  watch_games    - games that always send a notification
  known_games    - place id to game name, seen by the bot
  bot_state      - small key/value flags (cookie alert, digest sent)
  place_snapshots - last known name, description, updated stamp and badges
  place_events   - game update events for the Activity feed
"""

import base64
import json
import logging
import os
import queue
import re
import sqlite3
import sys
import threading
import time
import traceback
from datetime import datetime, timedelta, timezone

log = logging.getLogger("tracker.db")

DEFAULT_INTERVAL = 300  # seconds
# How long the bot waits for the nickname after "Add friend".
PENDING_INPUT_TTL = 30 * 60
# Keep the action log bounded without cutting the visible history short.
AUDIT_MAX_ROWS = 5000


class DatabaseError(RuntimeError):
    """A storage failure with a short reason that is safe to show."""


class PendingStateError(DatabaseError):
    """The bot cannot read which input a chat must send next."""


# A password inside a connection string never reaches a log or a response.
_DSN_SECRET = re.compile(r"(://[^:/@\s]+):[^@\s]+@")


def safe_reason(exc):
    """Short one-line reason of a failure, with any DSN password hidden."""
    text = str(exc or "").strip()
    if text:
        text = _DSN_SECRET.sub(r"\1:***@", text)
        text = text.splitlines()[0][:300]
    name = type(exc).__name__ if exc is not None else "Error"
    return f"{name}: {text}" if text else name


def log_traceback(prefix, exc=None):
    """Full traceback to the logger and to stderr, flushed at once."""
    message = prefix if exc is None else f"{prefix}: {safe_reason(exc)}"
    log.error(message)
    print(message, file=sys.stderr, flush=True)
    if exc is None:
        traceback.print_exc(file=sys.stderr)
    else:
        traceback.print_exception(
            type(exc), exc, exc.__traceback__, file=sys.stderr
        )
    sys.stderr.flush()


def pending_input_key(user_id):
    """bot_state key of the input a Telegram chat is expected to send."""
    return f"pending_input:{int(user_id)}"


def _writable(folder):
    """True when the bot may create a SQLite file in this folder."""
    try:
        os.makedirs(folder, exist_ok=True)
        probe = os.path.join(folder, ".db_write_test")
        with open(probe, "w", encoding="utf-8") as handle:
            handle.write("ok")
        os.remove(probe)
        return True
    except OSError:
        return False


def resolve_db_path(path=None):
    """SQLite file that survives a restart when a disk is mounted.

    DB_PATH and DATABASE_PATH win. Otherwise the first writable
    persistent folder is used, and the project data folder is the safe
    last resort so a deploy never writes into a temporary directory.
    """
    explicit = (path or os.getenv("DB_PATH") or os.getenv("DATABASE_PATH") or "").strip()
    if explicit:
        folder = os.path.dirname(os.path.abspath(explicit)) or "."
        if _writable(folder):
            return explicit
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (
        "/var/data/tracker.db",
        "/data/tracker.db",
        os.path.join(here, "data", "tracker.db"),
    ):
        if _writable(os.path.dirname(candidate)):
            return candidate
    return explicit or "tracker.db"

TABLES = (
    "friends",
    "settings",
    "status_history",
    "avatar_sets",
    "user_settings",
    "watch_games",
    "known_games",
    "bot_state",
    "users",
    "place_watchers",
    "place_snapshots",
    "place_events",
    "user_games",
    "asset_prices",
    "audit_events",
    "reports",
    "worker_status",
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS friends (
    user_id      INTEGER NOT NULL,
    roblox_id    INTEGER NOT NULL,
    username     TEXT    NOT NULL,
    last_status  TEXT,
    last_game    TEXT,
    last_place_id INTEGER,
    last_game_instance_id TEXT,
    last_playing INTEGER,
    last_max_players INTEGER,
    updated_at   TEXT,
    PRIMARY KEY (user_id, roblox_id)
);

CREATE TABLE IF NOT EXISTS settings (
    user_id  INTEGER PRIMARY KEY,
    interval INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS status_history (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    roblox_id INTEGER NOT NULL,
    status    TEXT    NOT NULL,
    game_name TEXT,
    place_id  INTEGER,
    timestamp TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS avatar_sets (
    roblox_id INTEGER PRIMARY KEY,
    asset_ids TEXT    NOT NULL,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS user_settings (
    user_id       INTEGER PRIMARY KEY,
    watch_mode    TEXT    NOT NULL DEFAULT 'all',
    quiet_enabled INTEGER NOT NULL DEFAULT 0,
    quiet_start   TEXT    NOT NULL DEFAULT '23:00',
    quiet_end     TEXT    NOT NULL DEFAULT '08:00',
    tz_offset     INTEGER NOT NULL DEFAULT 3,
    digest_enabled INTEGER NOT NULL DEFAULT 0,
    digest_hour   INTEGER NOT NULL DEFAULT 20,
    avatar_alerts INTEGER NOT NULL DEFAULT 1,
    roblox_user_id INTEGER,
    roblox_name   TEXT
);

CREATE TABLE IF NOT EXISTS watch_games (
    user_id  INTEGER NOT NULL,
    place_id INTEGER NOT NULL,
    name     TEXT,
    added_at TEXT,
    PRIMARY KEY (user_id, place_id)
);

CREATE TABLE IF NOT EXISTS known_games (
    place_id   INTEGER PRIMARY KEY,
    name       TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS bot_state (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS users (
    user_id    INTEGER PRIMARY KEY,
    username   TEXT,
    first_name TEXT,
    last_name  TEXT,
    first_seen TEXT,
    last_seen  TEXT
);

CREATE TABLE IF NOT EXISTS place_watchers (
    user_id      INTEGER NOT NULL,
    place_id     INTEGER NOT NULL,
    name         TEXT,
    last_updated TEXT,
    added_at     TEXT,
    PRIMARY KEY (user_id, place_id)
);

CREATE TABLE IF NOT EXISTS place_snapshots (
    place_id    INTEGER PRIMARY KEY,
    universe_id INTEGER,
    name        TEXT,
    description TEXT,
    updated     TEXT,
    badges      TEXT,
    checked_at  TEXT
);

CREATE TABLE IF NOT EXISTS place_events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    place_id   INTEGER NOT NULL,
    name       TEXT,
    summary    TEXT,
    details    TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS user_games (
    user_id     INTEGER NOT NULL,
    place_id    INTEGER NOT NULL,
    roblox_id   INTEGER,
    universe_id INTEGER,
    name        TEXT,
    seen_at     TEXT,
    PRIMARY KEY (user_id, place_id)
);

CREATE TABLE IF NOT EXISTS asset_prices (
    asset_id   INTEGER PRIMARY KEY,
    price      INTEGER,
    status     TEXT    NOT NULL,
    checked_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    username   TEXT,
    action     TEXT    NOT NULL,
    meta       TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS reports (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    username   TEXT,
    text       TEXT    NOT NULL,
    screen     TEXT,
    page       TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS worker_status (
    name       TEXT PRIMARY KEY,
    last_seen  TEXT,
    last_error TEXT,
    error_at   TEXT,
    ticks      INTEGER NOT NULL DEFAULT 0
);
"""

# PostgreSQL needs a real sequence for the auto number column.
# A Roblox or Telegram id does not fit a 32-bit INTEGER, so every number
# column is BIGINT (64-bit) on PostgreSQL. SQLite numbers are already 64-bit.
SCHEMA_PG = SCHEMA.replace(
    "INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY"
).replace("INTEGER", "BIGINT")
SCHEMA_PG += """
CREATE INDEX IF NOT EXISTS idx_history_player
    ON status_history (roblox_id, timestamp);
"""

# Indexes for the history, the subscriptions and the action log. They run
# after the migrations, so a column added later is already in place.
EXTRA_INDEXES = (
    "CREATE INDEX IF NOT EXISTS idx_audit_user_time "
    "ON audit_events (user_id, created_at)",
    "CREATE INDEX IF NOT EXISTS idx_audit_created "
    "ON audit_events (created_at)",
    "CREATE INDEX IF NOT EXISTS idx_user_games_account "
    "ON user_games (user_id, roblox_id)",
    "CREATE INDEX IF NOT EXISTS idx_place_watchers_user "
    "ON place_watchers (user_id)",
    "CREATE INDEX IF NOT EXISTS idx_reports_created "
    "ON reports (created_at)",
)

SNAPSHOT_SQL = (
    "INSERT INTO friends "
    "(user_id, roblox_id, username, last_status, last_game, last_place_id, "
    "last_game_instance_id, last_playing, last_max_players, updated_at) "
    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
    "ON CONFLICT (user_id, roblox_id) DO UPDATE SET "
    "last_status = excluded.last_status, "
    "last_game = excluded.last_game, "
    "last_place_id = excluded.last_place_id, "
    "last_game_instance_id = excluded.last_game_instance_id, "
    "last_playing = excluded.last_playing, "
    "last_max_players = excluded.last_max_players, "
    "updated_at = excluded.updated_at"
)

# PostgreSQL number columns that hold ids. Each one becomes BIGINT.
# The auto number columns are BIGSERIAL already and are not in this list.
BIGINT_COLUMNS = (
    ("friends", "user_id"),
    ("friends", "roblox_id"),
    ("friends", "last_place_id"),
    ("friends", "last_playing"),
    ("friends", "last_max_players"),
    ("settings", "user_id"),
    ("status_history", "id"),
    ("status_history", "roblox_id"),
    ("status_history", "place_id"),
    ("avatar_sets", "roblox_id"),
    ("user_settings", "user_id"),
    ("user_settings", "roblox_user_id"),
    ("watch_games", "user_id"),
    ("watch_games", "place_id"),
    ("known_games", "place_id"),
    ("users", "user_id"),
    ("place_watchers", "user_id"),
    ("place_watchers", "place_id"),
    ("place_snapshots", "place_id"),
    ("place_snapshots", "universe_id"),
    ("place_events", "id"),
    ("place_events", "user_id"),
    ("place_events", "place_id"),
    ("asset_prices", "asset_id"),
    ("user_games", "user_id"),
    ("user_games", "place_id"),
    ("user_games", "roblox_id"),
    ("user_games", "universe_id"),
    ("audit_events", "id"),
    ("audit_events", "user_id"),
    ("reports", "id"),
    ("reports", "user_id"),
    ("worker_status", "ticks"),
)

# Columns added after the first release. Old databases get them here.
MIGRATIONS = (
    ("friends", "updated_at", "TEXT"),
    ("friends", "last_game_instance_id", "TEXT"),
    ("friends", "last_playing", "INTEGER"),
    ("friends", "last_max_players", "INTEGER"),
    ("user_settings", "tz_offset", "INTEGER NOT NULL DEFAULT 3"),
    ("user_settings", "digest_enabled", "INTEGER NOT NULL DEFAULT 0"),
    ("user_settings", "digest_hour", "INTEGER NOT NULL DEFAULT 20"),
    ("user_settings", "roblox_user_id", "INTEGER"),
    ("user_settings", "roblox_name", "TEXT"),
    ("user_settings", "avatar_alerts", "INTEGER NOT NULL DEFAULT 1"),
    ("user_games", "roblox_id", "INTEGER"),
)


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _row_value(row, name, default=None):
    """One column of a sqlite3.Row or a dict, or the default."""
    try:
        if hasattr(row, "keys"):
            return row[name] if name in row.keys() else default
        return row.get(name, default)
    except (KeyError, IndexError, TypeError):
        return default


# ---------- result objects ----------


class Rows:
    """Small cursor shape shared by every backend."""

    def __init__(self, rows=None, rowcount=0):
        self._rows = list(rows or [])
        self.rowcount = rowcount

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else None


# ---------- backends ----------


class SQLiteBackend:
    name = "sqlite"

    def __init__(self, path="tracker.db"):
        self.path = path
        folder = os.path.dirname(os.path.abspath(path))
        if folder:
            os.makedirs(folder, exist_ok=True)

    def schema(self):
        return SCHEMA

    def connect(self):
        con = sqlite3.connect(self.path, timeout=10)
        con.row_factory = sqlite3.Row
        return _SQLiteConn(con)

    def table_columns(self, con, table):
        return {
            row["name"]
            for row in con.execute(f"PRAGMA table_info({table})").fetchall()
        }

    def column_types(self, con, table):
        """{column: declared type}. SQLite numbers are 64-bit already."""
        return {
            row["name"]: (row["type"] or "")
            for row in con.execute(f"PRAGMA table_info({table})").fetchall()
        }


class _SQLiteConn:
    def __init__(self, con):
        self.con = con

    def execute(self, sql, params=()):
        return self.con.execute(sql, params)

    def executescript(self, script):
        self.con.executescript(script)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type is None:
                self.con.commit()
            else:
                self.con.rollback()
        finally:
            self.con.close()
        return False


def _pg_sql(sql):
    return sql.replace("?", "%s")


class PostgresBackend:
    """PostgreSQL with a small connection pool.

    A new connection per call is slow on a hosted database (Neon wakes
    up and reconnects). Connections go back to a LIFO pool and are
    reused until they are closed or broken.
    """

    name = "postgres"
    pool_size = 4

    def __init__(self, dsn):
        self.dsn = dsn
        self._pool = queue.LifoQueue(maxsize=self.pool_size)

    def schema(self):
        return SCHEMA_PG

    def _new(self):
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as exc:  # pragma: no cover - depends on the host
            raise RuntimeError(
                "DATABASE_URL points to PostgreSQL, but the psycopg package "
                "is missing. Add psycopg[binary] to requirements.txt."
            ) from exc
        return psycopg.connect(self.dsn, row_factory=dict_row, connect_timeout=10)

    def connect(self):
        # Reuse the newest idle connection, drop the ones the server closed.
        while True:
            try:
                con = self._pool.get_nowait()
            except queue.Empty:
                try:
                    return _PgConn(self._new(), self)
                except Exception as exc:
                    log_traceback("Не могу подключиться к PostgreSQL", exc)
                    raise DatabaseError("PostgreSQL is not reachable") from exc
            if getattr(con, "closed", False) or getattr(con, "broken", False):
                try:
                    con.close()
                except Exception:
                    pass
                continue
            return _PgConn(con, self)

    def release(self, con):
        """Give a healthy connection back to the pool, close a broken one."""
        if getattr(con, "closed", False) or getattr(con, "broken", False):
            try:
                con.close()
            except Exception:
                pass
            return
        try:
            self._pool.put_nowait(con)
        except queue.Full:
            try:
                con.close()
            except Exception:
                pass

    def table_columns(self, con, table):
        rows = con.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = ?",
            (table,),
        ).fetchall()
        return {row["column_name"] for row in rows}

    def column_types(self, con, table):
        """{column: data type} of one table, or an empty dict."""
        rows = con.execute(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = ?",
            (table,),
        ).fetchall()
        return {row["column_name"]: row["data_type"] for row in rows}


class _PgConn:
    def __init__(self, con, backend=None):
        self.con = con
        self.backend = backend

    def execute(self, sql, params=()):
        cur = self.con.cursor()
        cur.execute(_pg_sql(sql), tuple(params or ()))
        rows = cur.fetchall() if cur.description else []
        count = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
        cur.close()
        return Rows(rows, count)

    def executescript(self, script):
        cur = self.con.cursor()
        try:
            cur.execute(script)
        finally:
            cur.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type is None:
                self.con.commit()
            else:
                self.con.rollback()
        except Exception:
            try:
                self.con.close()
            except Exception:
                pass
        else:
            if self.backend is not None:
                self.backend.release(self.con)
            else:
                self.con.close()
        return False


def _turso_cell(cell):
    kind = (cell or {}).get("type")
    value = (cell or {}).get("value")
    if kind == "null" or kind is None:
        return None
    if kind == "integer":
        return int(value)
    if kind == "float":
        return float(value)
    if kind == "blob":
        return base64.b64decode(value)
    return value


def _turso_arg(value):
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "integer", "value": str(int(value))}
    if isinstance(value, int):
        return {"type": "integer", "value": str(value)}
    if isinstance(value, float):
        return {"type": "float", "value": repr(value)}
    return {"type": "text", "value": str(value)}


class TursoBackend:
    """libSQL over the HTTP pipeline. No extra driver needed."""

    name = "turso"

    def __init__(self, url, auth_token=None):
        text = str(url or "").strip()
        if text.startswith("libsql://"):
            text = "https://" + text[len("libsql://"):]
        elif text.startswith("http://"):
            pass
        elif text.startswith("https://"):
            pass
        self.url = text.rstrip("/") + "/v2/pipeline"
        self.auth_token = (auth_token or "").strip() or None
        self.timeout = 20

    def schema(self):
        return SCHEMA

    def connect(self):
        return _TursoConn(self)

    def table_columns(self, con, table):
        rows = con.execute(f"PRAGMA table_info({table})").fetchall()
        return {row["name"] for row in rows}

    def pipeline(self, statements):
        """Run (sql, params) pairs in one HTTP call. Return the results."""
        import requests

        payload = {
            "requests": [
                {
                    "type": "execute",
                    "stmt": {
                        "sql": sql,
                        "args": [_turso_arg(value) for value in (params or ())],
                    },
                }
                for sql, params in statements
            ]
            + [{"type": "close"}]
        }
        headers = {"Content-Type": "application/json"}
        if self.auth_token:
            headers["Authorization"] = f"Bearer {self.auth_token}"
        resp = requests.post(
            self.url, json=payload, headers=headers, timeout=self.timeout
        )
        if resp.status_code == 401:
            raise RuntimeError("Turso refused the auth token (HTTP 401)")
        resp.raise_for_status()
        data = resp.json()
        results = []
        for item in data.get("results") or []:
            if item.get("type") != "ok":
                error = (item.get("error") or {}).get("message") or "Turso error"
                raise RuntimeError(error)
            response = item.get("response") or {}
            if response.get("type") != "execute":
                results.append(Rows())
                continue
            result = response.get("result") or {}
            cols = [col.get("name") for col in result.get("cols") or []]
            rows = [
                {name: _turso_cell(cell) for name, cell in zip(cols, row)}
                for row in result.get("rows") or []
            ]
            results.append(Rows(rows, int(result.get("affected_row_count") or 0)))
        return results


class _TursoConn:
    def __init__(self, backend):
        self.backend = backend

    def execute(self, sql, params=()):
        return self.backend.pipeline([(sql, params)])[0]

    def executescript(self, script):
        statements = [part.strip() for part in script.split(";") if part.strip()]
        if statements:
            self.backend.pipeline([(sql, ()) for sql in statements])

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def make_backend(path=None, database_url=None, turso_url=None, turso_token=None):
    """Pick a backend from the environment. SQLite is the safe fallback."""
    database_url = (database_url or os.getenv("DATABASE_URL", "")).strip()
    turso_url = (turso_url or os.getenv("TURSO_DATABASE_URL", "")).strip()
    turso_token = (turso_token or os.getenv("TURSO_AUTH_TOKEN", "")).strip()
    path = path or resolve_db_path()

    if database_url.startswith(("postgres://", "postgresql://")):
        return PostgresBackend(database_url)
    if turso_url or database_url.startswith(("libsql://", "https://", "http://")):
        url = turso_url or database_url
        if url:
            return TursoBackend(url, turso_token)
    if database_url:
        log.warning(
            "DATABASE_URL задан, но это не PostgreSQL (%s...). "
            "Использую SQLite: %s",
            database_url.split(":", 1)[0],
            path,
        )
    return SQLiteBackend(path)


class TrackerDB:
    """One small wrapper. A new connection per call keeps threads safe."""

    def __init__(self, path=None, backend=None, **options):
        self.backend = backend or make_backend(path, **options)
        self.path = getattr(self.backend, "path", self.backend.name)
        self.name = self.backend.name
        self._audit_writes = 0
        self._audit_lock = threading.Lock()

    def _connect(self):
        return self.backend.connect()

    def ping(self):
        """True when the storage answers a tiny query. Raises on failure."""
        with self._connect() as con:
            con.execute("SELECT 1")
        return True

    def init_db(self):
        """Create every table at startup, then add missing columns."""
        with self._connect() as con:
            con.executescript(self.backend.schema())
            self._migrate(con)
        log.info("База данных готова. Backend: %s", self.name)
        return self

    def _migrate(self, con):
        is_postgres = self.backend.name == "postgres"
        for table, column, kind in MIGRATIONS:
            if is_postgres:
                # Neon PostgreSQL supports IF NOT EXISTS, so the migration
                # is safe even when two starts run at the same time.
                try:
                    con.execute(
                        f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS "
                        f"{column} {kind}"
                    )
                except Exception as exc:
                    log_traceback(
                        f"Не могу добавить колонку {table}.{column}", exc
                    )
                continue
            try:
                names = self.backend.table_columns(con, table)
            except Exception:
                log.exception("Не могу прочитать колонки таблицы %s", table)
                continue
            if column not in names:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
        self._widen_ids(con)
        # ON CONFLICT needs a real unique key. An old table may not have one.
        try:
            con.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS friends_user_roblox_key "
                "ON friends (user_id, roblox_id)"
            )
        except Exception as exc:
            # The shell command above may hit a duplicate; never fail startup.
            log_traceback("Не могу создать уникальный ключ friends", exc)
        for sql in EXTRA_INDEXES:
            try:
                con.execute(sql)
            except Exception as exc:
                # An index is a speed-up, never a reason to fail startup.
                log_traceback("Не могу создать индекс", exc)

    def _widen_ids(self, con):
        """Make every id column BIGINT on PostgreSQL. Runs more than once safely.

        An old Neon table made the number columns INTEGER (32-bit), and a
        real Roblox id can be larger. The type is read first, so a column
        that is already BIGINT is not touched again.
        """
        if self.backend.name != "postgres":
            return
        read_types = getattr(self.backend, "column_types", None)
        if read_types is None:
            return
        cache = {}
        for table, column in BIGINT_COLUMNS:
            try:
                if table not in cache:
                    cache[table] = read_types(con, table)
                types = cache[table]
                if column not in types or types[column] == "bigint":
                    continue
                con.execute(
                    f"ALTER TABLE {table} ALTER COLUMN {column} TYPE BIGINT"
                )
                log.info("Колонка %s.%s теперь BIGINT", table, column)
            except Exception as exc:
                # Never fail startup on one column.
                log_traceback(
                    f"Не могу расширить колонку {table}.{column} до BIGINT", exc
                )

    # ---------- friends ----------

    def add_friend(self, user_id, roblox_id, username):
        """Add a player. False when already tracked.

        Two taps at once cannot fail on the primary key: the insert does
        nothing for a row that is already there. A storage failure raises
        DatabaseError with the full traceback already printed.
        """
        try:
            uid = int(user_id)
            rid = int(roblox_id)
        except (TypeError, ValueError) as exc:
            raise DatabaseError("user id and Roblox id must be numbers") from exc
        name = str(username or "").strip() or str(rid)
        values = (uid, rid, name, now_iso())
        insert = (
            "INSERT INTO friends (user_id, roblox_id, username, updated_at) "
            "VALUES (?, ?, ?, ?) "
            "ON CONFLICT (user_id, roblox_id) DO NOTHING"
        )
        try:
            with self._connect() as con:
                result = con.execute(insert, values)
            return bool(getattr(result, "rowcount", 0))
        except DatabaseError:
            raise
        except Exception as exc:
            # An old table may have no unique key, so ON CONFLICT refuses.
            # A plain insert then works, and a double row means "already there".
            if self._friend_exists(uid, rid):
                return False
            try:
                with self._connect() as con:
                    con.execute(
                        "INSERT INTO friends "
                        "(user_id, roblox_id, username, updated_at) "
                        "VALUES (?, ?, ?, ?)",
                        values,
                    )
                return True
            except Exception as again:
                if self._friend_exists(uid, rid):
                    return False
                log_traceback(f"Не могу добавить друга {rid} для чата {uid}", again)
                raise DatabaseError(safe_reason(again)) from again

    def _friend_exists(self, user_id, roblox_id):
        """True when this chat already tracks the player. Never raises."""
        try:
            return self.get_friend(user_id, roblox_id) is not None
        except Exception:
            return False

    def remove_friend(self, user_id, roblox_id):
        with self._connect() as con:
            result = con.execute(
                "DELETE FROM friends WHERE user_id = ? AND roblox_id = ?",
                (int(user_id), int(roblox_id)),
            )
        return result.rowcount > 0

    def get_friends(self, user_id):
        with self._connect() as con:
            rows = con.execute(
                "SELECT * FROM friends WHERE user_id = ? ORDER BY LOWER(username)",
                (int(user_id),),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_friend(self, user_id, roblox_id):
        with self._connect() as con:
            row = con.execute(
                "SELECT * FROM friends WHERE user_id = ? AND roblox_id = ?",
                (int(user_id), int(roblox_id)),
            ).fetchone()
        return dict(row) if row else None

    def all_friends(self):
        with self._connect() as con:
            rows = con.execute("SELECT * FROM friends ORDER BY user_id").fetchall()
        return [dict(row) for row in rows]

    def all_user_ids(self):
        """Every chat that has friends."""
        return sorted({int(row["user_id"]) for row in self.all_friends()})

    def count_friends(self, user_id):
        with self._connect() as con:
            row = con.execute(
                "SELECT COUNT(*) AS n FROM friends WHERE user_id = ?",
                (int(user_id),),
            ).fetchone()
        return int(row["n"]) if row else 0

    # ---------- status ----------

    def update_status(self, user_id, roblox_id, status, game=None, place_id=None):
        with self._connect() as con:
            con.execute(
                "UPDATE friends SET last_status = ?, last_game = ?, "
                "last_place_id = ?, updated_at = ? "
                "WHERE user_id = ? AND roblox_id = ?",
                (status, game, place_id, now_iso(), int(user_id), int(roblox_id)),
            )

    def save_snapshot(self, user_id, roblox_id, username, snapshot):
        """Write a row and its status in one call."""
        with self._connect() as con:
            con.execute(
                SNAPSHOT_SQL,
                (
                    int(user_id),
                    int(roblox_id),
                    str(username),
                    snapshot.get("status"),
                    snapshot.get("game"),
                    snapshot.get("place_id"),
                    snapshot.get("game_instance_id"),
                    snapshot.get("playing"),
                    snapshot.get("max_players"),
                    now_iso(),
                ),
            )

    # ---------- history ----------

    def add_history(self, roblox_id, status, game_name=None, place_id=None, timestamp=None):
        """Write one activity event and return its timestamp."""
        stamp = timestamp or now_iso()
        with self._connect() as con:
            con.execute(
                "INSERT INTO status_history "
                "(roblox_id, status, game_name, place_id, timestamp) "
                "VALUES (?, ?, ?, ?, ?)",
                (int(roblox_id), str(status), game_name, place_id, stamp),
            )
        return stamp

    def get_history(self, roblox_id, hours=24, limit=None, newest_first=True):
        """Events of one player, limited to the last few hours."""
        since = (
            datetime.now(timezone.utc) - timedelta(hours=float(hours))
        ).isoformat(timespec="seconds")
        order = "DESC" if newest_first else "ASC"
        sql = (
            "SELECT * FROM status_history "
            "WHERE roblox_id = ? AND timestamp >= ? "
            f"ORDER BY timestamp {order}, id {order}"
        )
        params = [int(roblox_id), since]
        if limit:
            sql += " LIMIT ?"
            params.append(int(limit))
        with self._connect() as con:
            rows = con.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def get_events_since(self, roblox_ids, hours=24):
        """Events of many players, oldest first, grouped by player id."""
        ids = [int(rid) for rid in roblox_ids]
        grouped = {rid: [] for rid in ids}
        if not ids:
            return grouped
        since = (
            datetime.now(timezone.utc) - timedelta(hours=float(hours))
        ).isoformat(timespec="seconds")
        marks = ",".join("?" for _ in ids)
        sql = (
            "SELECT * FROM status_history "
            f"WHERE roblox_id IN ({marks}) AND timestamp >= ? "
            "ORDER BY timestamp ASC, id ASC"
        )
        with self._connect() as con:
            rows = con.execute(sql, ids + [since]).fetchall()
        for row in rows:
            item = dict(row)
            grouped.setdefault(int(item["roblox_id"]), []).append(item)
        return grouped

    def get_last_event(self, roblox_id):
        """Newest history event of one player, or None."""
        with self._connect() as con:
            row = con.execute(
                "SELECT * FROM status_history WHERE roblox_id = ? "
                "ORDER BY timestamp DESC, id DESC LIMIT 1",
                (int(roblox_id),),
            ).fetchone()
        return dict(row) if row else None

    def clear_history(self, roblox_id):
        with self._connect() as con:
            con.execute(
                "DELETE FROM status_history WHERE roblox_id = ?", (int(roblox_id),)
            )

    # ---------- avatar look ----------

    def get_avatar_set(self, roblox_id):
        """Stored asset ids of the avatar, or None when never saved."""
        with self._connect() as con:
            row = con.execute(
                "SELECT asset_ids FROM avatar_sets WHERE roblox_id = ?",
                (int(roblox_id),),
            ).fetchone()
        if not row:
            return None
        return [int(part) for part in (row["asset_ids"] or "").split(",") if part]

    def save_avatar_set(self, roblox_id, asset_ids):
        """Save the look. Return (changed, old_asset_ids)."""
        ids = sorted({int(a) for a in asset_ids})
        old = self.get_avatar_set(roblox_id)
        with self._connect() as con:
            con.execute(
                "INSERT INTO avatar_sets (roblox_id, asset_ids, updated_at) "
                "VALUES (?, ?, ?) "
                "ON CONFLICT (roblox_id) DO UPDATE SET "
                "asset_ids = excluded.asset_ids, updated_at = excluded.updated_at",
                (int(roblox_id), ",".join(str(a) for a in ids), now_iso()),
            )
        return (old is not None and old != ids), old

    # ---------- settings ----------

    def get_interval(self, user_id):
        with self._connect() as con:
            row = con.execute(
                "SELECT interval FROM settings WHERE user_id = ?", (int(user_id),)
            ).fetchone()
        return int(row["interval"]) if row else DEFAULT_INTERVAL

    def set_interval(self, user_id, seconds):
        seconds = max(30, int(seconds))
        with self._connect() as con:
            con.execute(
                "INSERT INTO settings (user_id, interval) VALUES (?, ?) "
                "ON CONFLICT (user_id) DO UPDATE SET interval = excluded.interval",
                (int(user_id), seconds),
            )
        return seconds

    # ---------- notification settings ----------

    def get_notify_settings(self, user_id):
        """Watch mode, quiet hours, timezone and digest of one chat."""
        with self._connect() as con:
            row = con.execute(
                "SELECT * FROM user_settings WHERE user_id = ?", (int(user_id),)
            ).fetchone()
        if not row:
            return {
                "watch_mode": "all",
                "quiet_enabled": False,
                "quiet_start": "23:00",
                "quiet_end": "08:00",
                "tz_offset": 3,
                "digest_enabled": False,
                "digest_hour": 20,
                "avatar_alerts": True,
                "roblox_user_id": None,
                "roblox_name": None,
            }
        return {
            "watch_mode": row["watch_mode"] or "all",
            "quiet_enabled": bool(row["quiet_enabled"]),
            "quiet_start": row["quiet_start"] or "23:00",
            "quiet_end": row["quiet_end"] or "08:00",
            "tz_offset": int(row["tz_offset"] if row["tz_offset"] is not None else 3),
            "digest_enabled": bool(row["digest_enabled"]),
            "digest_hour": int(row["digest_hour"] if row["digest_hour"] is not None else 20),
            "avatar_alerts": bool(_row_value(row, "avatar_alerts", 1)),
            "roblox_user_id": _row_value(row, "roblox_user_id"),
            "roblox_name": _row_value(row, "roblox_name"),
        }

    def _ensure_settings(self, con, user_id):
        con.execute(
            "INSERT INTO user_settings (user_id) VALUES (?) "
            "ON CONFLICT (user_id) DO NOTHING",
            (int(user_id),),
        )

    def set_watch_mode(self, user_id, mode):
        """mode is 'all' or 'watch'."""
        mode = "watch" if str(mode) == "watch" else "all"
        with self._connect() as con:
            self._ensure_settings(con, user_id)
            con.execute(
                "UPDATE user_settings SET watch_mode = ? WHERE user_id = ?",
                (mode, int(user_id)),
            )
        return mode

    def set_quiet_hours(self, user_id, enabled=None, start=None, end=None):
        with self._connect() as con:
            self._ensure_settings(con, user_id)
        current = self.get_notify_settings(user_id)
        new_enabled = current["quiet_enabled"] if enabled is None else bool(enabled)
        new_start = start or current["quiet_start"]
        new_end = end or current["quiet_end"]
        with self._connect() as con:
            con.execute(
                "UPDATE user_settings SET quiet_enabled = ?, quiet_start = ?, "
                "quiet_end = ? WHERE user_id = ?",
                (1 if new_enabled else 0, new_start, new_end, int(user_id)),
            )
        return {"enabled": new_enabled, "start": new_start, "end": new_end}

    def set_timezone(self, user_id, offset):
        """offset is the shift from UTC in hours, from -12 to 14."""
        offset = max(-12, min(14, int(offset)))
        with self._connect() as con:
            self._ensure_settings(con, user_id)
            con.execute(
                "UPDATE user_settings SET tz_offset = ? WHERE user_id = ?",
                (offset, int(user_id)),
            )
        return offset

    def set_digest(self, user_id, enabled=None, hour=None):
        current = self.get_notify_settings(user_id)
        new_enabled = current["digest_enabled"] if enabled is None else bool(enabled)
        new_hour = current["digest_hour"] if hour is None else max(0, min(23, int(hour)))
        with self._connect() as con:
            self._ensure_settings(con, user_id)
            con.execute(
                "UPDATE user_settings SET digest_enabled = ?, digest_hour = ? "
                "WHERE user_id = ?",
                (1 if new_enabled else 0, new_hour, int(user_id)),
            )
        return {"enabled": new_enabled, "hour": new_hour}

    def set_avatar_alerts(self, user_id, enabled=None):
        """Turn notices about clothes, gestures and animations on or off."""
        current = self.get_notify_settings(user_id)
        new_enabled = (
            current["avatar_alerts"] if enabled is None else bool(enabled)
        )
        with self._connect() as con:
            self._ensure_settings(con, user_id)
            con.execute(
                "UPDATE user_settings SET avatar_alerts = ? WHERE user_id = ?",
                (1 if new_enabled else 0, int(user_id)),
            )
        return {"enabled": new_enabled}

    # ---------- watchlist ----------

    def add_watch_game(self, user_id, place_id, name=None):
        """Add a game to the priority list. False when it is already there."""
        with self._connect() as con:
            row = con.execute(
                "SELECT 1 FROM watch_games WHERE user_id = ? AND place_id = ?",
                (int(user_id), int(place_id)),
            ).fetchone()
            if row:
                return False
            con.execute(
                "INSERT INTO watch_games (user_id, place_id, name, added_at) "
                "VALUES (?, ?, ?, ?)",
                (int(user_id), int(place_id), name, now_iso()),
            )
        return True

    def remove_watch_game(self, user_id, place_id):
        with self._connect() as con:
            result = con.execute(
                "DELETE FROM watch_games WHERE user_id = ? AND place_id = ?",
                (int(user_id), int(place_id)),
            )
        return result.rowcount > 0

    def get_watch_games(self, user_id):
        with self._connect() as con:
            rows = con.execute(
                "SELECT * FROM watch_games WHERE user_id = ? ORDER BY added_at",
                (int(user_id),),
            ).fetchall()
        return [dict(row) for row in rows]

    def watch_place_ids(self, user_id):
        return {int(row["place_id"]) for row in self.get_watch_games(user_id)}

    # ---------- known games ----------

    def remember_game(self, place_id, name):
        """Keep the last known name of a place, for the watchlist."""
        if not place_id:
            return
        with self._connect() as con:
            con.execute(
                "INSERT INTO known_games (place_id, name, updated_at) "
                "VALUES (?, ?, ?) "
                "ON CONFLICT (place_id) DO UPDATE SET "
                "name = COALESCE(excluded.name, known_games.name), "
                "updated_at = excluded.updated_at",
                (int(place_id), name, now_iso()),
            )

    # ---------- games of one chat ----------

    def remember_user_game(
        self, user_id, roblox_id, place_id, name=None, universe_id=None
    ):
        """Save one game of the linked Roblox account of this chat.

        A row belongs to the Roblox id as well as the chat, so a new linked
        account never shows the games of the old one. A place and its
        universe stand for the same game, so an older row with the same
        universe id goes away.
        """
        if not place_id or not roblox_id:
            return False
        try:
            uid = int(user_id)
            rid = int(roblox_id)
            pid = int(place_id)
            unid = int(universe_id) if universe_id else None
        except (TypeError, ValueError):
            return False
        with self._connect() as con:
            if unid:
                con.execute(
                    "DELETE FROM user_games WHERE user_id = ? AND roblox_id = ? "
                    "AND universe_id = ? AND place_id != ?",
                    (uid, rid, unid, pid),
                )
            con.execute(
                "INSERT INTO user_games "
                "(user_id, roblox_id, place_id, universe_id, name, seen_at) "
                "VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT (user_id, place_id) DO UPDATE SET "
                "roblox_id = excluded.roblox_id, "
                "universe_id = COALESCE(excluded.universe_id, user_games.universe_id), "
                "name = COALESCE(excluded.name, user_games.name), "
                "seen_at = excluded.seen_at",
                (uid, rid, pid, unid, name, now_iso()),
            )
        return True

    def get_user_games(self, user_id, roblox_id=None, limit=10):
        """Last games of the linked account of this chat, newest first."""
        limit = max(1, int(limit))
        if not roblox_id:
            return []
        with self._connect() as con:
            rows = con.execute(
                "SELECT * FROM user_games WHERE user_id = ? AND roblox_id = ? "
                "ORDER BY seen_at DESC, place_id DESC LIMIT ?",
                (int(user_id), int(roblox_id), limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def clear_user_games(self, user_id):
        """Forget the game history of this chat (a new linked account)."""
        with self._connect() as con:
            con.execute(
                "DELETE FROM user_games WHERE user_id = ?", (int(user_id),)
            )

    # ---------- avatar item prices ----------

    def get_asset_prices(self, asset_ids):
        """{asset_id: (price, status, checked_at)} from the price store.

        A database miss is a normal answer: the caller asks Roblox and
        writes the price back.
        """
        ids = []
        for raw in asset_ids or []:
            try:
                ids.append(int(raw))
            except (TypeError, ValueError):
                continue
        if not ids:
            return {}
        marks = ",".join("?" for _ in ids)
        with self._connect() as con:
            rows = con.execute(
                f"SELECT asset_id, price, status, checked_at "
                f"FROM asset_prices WHERE asset_id IN ({marks})",
                tuple(ids),
            ).fetchall()
        result = {}
        for row in rows:
            try:
                result[int(row["asset_id"])] = (
                    row["price"],
                    row["status"],
                    int(row["checked_at"] or 0),
                )
            except (KeyError, TypeError, ValueError):
                continue
        return result

    def save_asset_prices(self, rows):
        """Write (asset_id, price, status, checked_at) rows. None beats a guess."""
        clean = []
        for row in rows or []:
            try:
                asset_id, price, status, checked_at = row
                clean.append(
                    (
                        int(asset_id),
                        None if price is None else int(price),
                        str(status),
                        int(checked_at),
                    )
                )
            except (TypeError, ValueError):
                continue
        if not clean:
            return 0
        with self._connect() as con:
            for asset_id, price, status, checked_at in clean:
                con.execute(
                    "INSERT INTO asset_prices "
                    "(asset_id, price, status, checked_at) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT (asset_id) DO UPDATE SET "
                    "price = excluded.price, "
                    "status = excluded.status, "
                    "checked_at = excluded.checked_at",
                    (asset_id, price, status, checked_at),
                )
        return len(clean)

    def game_name(self, place_id):
        if not place_id:
            return None
        with self._connect() as con:
            row = con.execute(
                "SELECT name FROM known_games WHERE place_id = ?", (int(place_id),)
            ).fetchone()
        return row["name"] if row else None

    # ---------- small flags ----------

    def get_state(self, key, default=None):
        with self._connect() as con:
            row = con.execute(
                "SELECT value FROM bot_state WHERE key = ?", (str(key),)
            ).fetchone()
        return row["value"] if row else default

    def set_state(self, key, value):
        with self._connect() as con:
            con.execute(
                "INSERT INTO bot_state (key, value) VALUES (?, ?) "
                "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                (str(key), None if value is None else str(value)),
            )
        return value

    # ---------- input the bot is waiting for ----------

    def set_pending_input(self, user_id, action):
        """Remember in the database which input this chat must send next.

        A restart of the bot keeps the state, so the next message from the
        chat is still treated as the answer. A timestamp gives the state a
        TTL, so an old question cannot catch a random later message.
        """
        value = None if action is None else f"{action}|{int(time.time())}"
        return self.set_state(pending_input_key(user_id), value)

    def get_pending_input(self, user_id):
        """Pending action of the chat, or None when it is missing or expired.

        A storage failure is never hidden: it raises PendingStateError, so
        the caller can tell the user that the database did not answer.
        """
        try:
            value = self.get_state(pending_input_key(user_id))
        except Exception as exc:
            log.exception("Не могу прочитать ожидаемый ввод для %s", user_id)
            raise PendingStateError(
                "cannot read the pending input of chat %s" % user_id
            ) from exc
        if not value:
            return None
        action, sep, stamp = str(value).partition("|")
        if sep:
            try:
                age = time.time() - int(stamp)
            except ValueError:
                age = 0
            if age > PENDING_INPUT_TTL:
                self.clear_pending_input(user_id)
                return None
        return action or None

    def clear_pending_input(self, user_id):
        return self.set_state(pending_input_key(user_id), None)

    # ---------- users (for the owner panel) ----------

    def touch_user(self, user_id, username=None, first_name=None, last_name=None):
        """Remember a chat: first login, last activity and the name."""
        stamp = now_iso()
        with self._connect() as con:
            con.execute(
                "INSERT INTO users (user_id, username, first_name, last_name, "
                "first_seen, last_seen) VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT (user_id) DO UPDATE SET "
                "username = COALESCE(excluded.username, users.username), "
                "first_name = COALESCE(excluded.first_name, users.first_name), "
                "last_name = COALESCE(excluded.last_name, users.last_name), "
                "last_seen = excluded.last_seen",
                (
                    int(user_id),
                    username,
                    first_name,
                    last_name,
                    stamp,
                    stamp,
                ),
            )
        return stamp

    def count_users(self):
        with self._connect() as con:
            row = con.execute("SELECT COUNT(*) AS n FROM users").fetchone()
        return int(row["n"]) if row else 0

    def count_targets(self):
        """How many friend links and watched games exist in total."""
        with self._connect() as con:
            friends = con.execute("SELECT COUNT(*) AS n FROM friends").fetchone()
            games = con.execute("SELECT COUNT(*) AS n FROM watch_games").fetchone()
            places = con.execute(
                "SELECT COUNT(*) AS n FROM place_watchers"
            ).fetchone()
        return {
            "friends": int(friends["n"]) if friends else 0,
            "watch_games": int(games["n"]) if games else 0,
            "place_watchers": int(places["n"]) if places else 0,
        }

    def admin_users(self):
        """Every chat with its name, dates, friends and tracked games."""
        with self._connect() as con:
            rows = con.execute(
                "SELECT * FROM users ORDER BY first_seen"
            ).fetchall()
        users = [dict(row) for row in rows]
        known = {int(row["user_id"]) for row in users}
        # A chat that added a friend before this table existed still shows.
        for user_id in self.all_user_ids():
            if user_id not in known:
                users.append({"user_id": user_id, "username": None})
        result = []
        for row in users:
            user_id = int(row["user_id"])
            friends = [
                {
                    "roblox_id": int(friend["roblox_id"]),
                    "username": friend["username"],
                    "last_status": friend.get("last_status"),
                    "last_game": friend.get("last_game"),
                }
                for friend in self.get_friends(user_id)
            ]
            games = [
                {
                    "place_id": int(game["place_id"]),
                    "name": game.get("name") or f"place {game['place_id']}",
                }
                for game in self.get_watch_games(user_id)
            ]
            places = [
                {
                    "place_id": int(place["place_id"]),
                    "name": place.get("name") or f"place {place['place_id']}",
                }
                for place in self.get_place_watchers(user_id)
            ]
            result.append(
                {
                    "user_id": user_id,
                    "username": row.get("username"),
                    "first_name": row.get("first_name"),
                    "last_name": row.get("last_name"),
                    "first_seen": row.get("first_seen"),
                    "last_seen": row.get("last_seen"),
                    "friends": friends,
                    "watch_games": games,
                    "place_watchers": places,
                }
            )
        return result

    def set_roblox_link(self, user_id, roblox_id, name=None):
        """Remember the own Roblox account of a chat."""
        with self._connect() as con:
            self._ensure_settings(con, user_id)
            con.execute(
                "UPDATE user_settings SET roblox_user_id = ?, roblox_name = ? "
                "WHERE user_id = ?",
                (
                    None if roblox_id is None else int(roblox_id),
                    name,
                    int(user_id),
                ),
            )
        return self.get_notify_settings(user_id)

    # ---------- place update watchers ----------

    def add_place_watcher(self, user_id, place_id, name=None, last_updated=None):
        with self._connect() as con:
            row = con.execute(
                "SELECT 1 FROM place_watchers WHERE user_id = ? AND place_id = ?",
                (int(user_id), int(place_id)),
            ).fetchone()
            if row:
                return False
            con.execute(
                "INSERT INTO place_watchers "
                "(user_id, place_id, name, last_updated, added_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (int(user_id), int(place_id), name, last_updated, now_iso()),
            )
        return True

    def remove_place_watcher(self, user_id, place_id):
        with self._connect() as con:
            result = con.execute(
                "DELETE FROM place_watchers WHERE user_id = ? AND place_id = ?",
                (int(user_id), int(place_id)),
            )
        return result.rowcount > 0

    def get_place_watchers(self, user_id):
        with self._connect() as con:
            rows = con.execute(
                "SELECT * FROM place_watchers WHERE user_id = ? ORDER BY added_at",
                (int(user_id),),
            ).fetchall()
        return [dict(row) for row in rows]

    def all_place_watchers(self):
        with self._connect() as con:
            rows = con.execute(
                "SELECT * FROM place_watchers ORDER BY user_id"
            ).fetchall()
        return [dict(row) for row in rows]

    def set_place_watcher_updated(self, user_id, place_id, updated, name=None):
        with self._connect() as con:
            con.execute(
                "UPDATE place_watchers SET last_updated = ?, "
                "name = COALESCE(?, name) WHERE user_id = ? AND place_id = ?",
                (updated, name, int(user_id), int(place_id)),
            )

    def place_watch_ids(self, user_id):
        return {int(row["place_id"]) for row in self.get_place_watchers(user_id)}

    # ---------- place snapshots and update events ----------

    def get_place_snapshot(self, place_id):
        with self._connect() as con:
            row = con.execute(
                "SELECT * FROM place_snapshots WHERE place_id = ?",
                (int(place_id),),
            ).fetchone()
        if not row:
            return None
        data = dict(row)
        try:
            data["badges"] = json.loads(data.get("badges") or "[]")
        except ValueError:
            data["badges"] = []
        return data

    def save_place_snapshot(self, place_id, snapshot):
        """Store the base snapshot of a place. Return the previous one."""
        old = self.get_place_snapshot(place_id)
        badges = snapshot.get("badges") or []
        with self._connect() as con:
            con.execute(
                "INSERT INTO place_snapshots "
                "(place_id, universe_id, name, description, updated, badges, checked_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT (place_id) DO UPDATE SET "
                "universe_id = excluded.universe_id, "
                "name = excluded.name, "
                "description = excluded.description, "
                "updated = excluded.updated, "
                "badges = excluded.badges, "
                "checked_at = excluded.checked_at",
                (
                    int(place_id),
                    snapshot.get("universe_id"),
                    snapshot.get("name"),
                    snapshot.get("description"),
                    snapshot.get("updated"),
                    json.dumps(badges, ensure_ascii=False),
                    now_iso(),
                ),
            )
        return old

    def add_place_event(self, user_id, place_id, name, summary, details):
        with self._connect() as con:
            con.execute(
                "INSERT INTO place_events "
                "(user_id, place_id, name, summary, details, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    int(user_id),
                    int(place_id),
                    name,
                    summary,
                    details,
                    now_iso(),
                ),
            )
        return True

    def get_place_events(self, user_id, limit=20):
        with self._connect() as con:
            rows = con.execute(
                "SELECT * FROM place_events WHERE user_id = ? "
                "ORDER BY created_at DESC, id DESC LIMIT ?",
                (int(user_id), int(limit)),
            ).fetchall()
        return [dict(row) for row in rows]

    # ---------- audit events: clicks and actions ----------

    def log_event(self, user_id, username, action, meta=None):
        """Write one action of a chat. Never raises: a click must not fail."""
        try:
            uid = int(user_id)
        except (TypeError, ValueError):
            return False
        action = str(action or "").strip()[:80]
        if not action:
            return False
        if meta is not None and not isinstance(meta, str):
            try:
                meta = json.dumps(meta, ensure_ascii=False)[:2000]
            except (TypeError, ValueError):
                meta = None
        try:
            with self._connect() as con:
                con.execute(
                    "INSERT INTO audit_events "
                    "(user_id, username, action, meta, created_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (uid, username, action, meta, now_iso()),
                )
        except Exception:
            log.warning("Не могу записать действие %r чата %s", action, uid)
            return False
        with self._audit_lock:
            self._audit_writes += 1
            due = self._audit_writes % 25 == 0
        if due:
            try:
                self.prune_audit_events(AUDIT_MAX_ROWS)
            except Exception:
                log.warning("Не могу подрезать лог действий", exc_info=True)
        return True

    def prune_audit_events(self, keep=AUDIT_MAX_ROWS):
        """Drop the oldest action rows. Friends and reports are not touched."""
        keep = max(50, min(5000, int(keep)))
        with self._connect() as con:
            result = con.execute(
                "DELETE FROM audit_events WHERE id NOT IN ("
                "SELECT id FROM audit_events "
                "ORDER BY created_at DESC, id DESC LIMIT ?)",
                (keep,),
            )
            return int(getattr(result, "rowcount", 0) or 0)

    def get_audit_events(self, limit=60, user_id=None):
        """Newest actions first, all chats or one chat."""
        limit = max(1, min(300, int(limit)))
        with self._connect() as con:
            if user_id is None:
                rows = con.execute(
                    "SELECT * FROM audit_events "
                    "ORDER BY created_at DESC, id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            else:
                rows = con.execute(
                    "SELECT * FROM audit_events WHERE user_id = ? "
                    "ORDER BY created_at DESC, id DESC LIMIT ?",
                    (int(user_id), limit),
                ).fetchall()
        return [dict(row) for row in rows]

    # ---------- complaint book ----------

    def add_report(self, user_id, username, text, screen=None, page=None):
        """Save one complaint and return its id."""
        body = str(text or "").strip()
        if not body:
            raise DatabaseError("the complaint text is empty")
        stamp = now_iso()
        values = (int(user_id), username, body[:4000], screen, page, stamp)
        with self._connect() as con:
            if self.backend.name == "postgres":
                result = con.execute(
                    "INSERT INTO reports "
                    "(user_id, username, text, screen, page, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?) RETURNING id",
                    values,
                )
                row = result.fetchone()
                new_id = int(row["id"]) if row else None
            else:
                result = con.execute(
                    "INSERT INTO reports "
                    "(user_id, username, text, screen, page, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    values,
                )
                new_id = getattr(result, "lastrowid", None)
        return new_id

    def get_reports(self, limit=50):
        with self._connect() as con:
            rows = con.execute(
                "SELECT * FROM reports ORDER BY created_at DESC, id DESC LIMIT ?",
                (max(1, min(200, int(limit))),),
            ).fetchall()
        return [dict(row) for row in rows]

    # ---------- audit cleanup: only audit_events, never friends ----------

    def delete_audit_events(self, event_id=None, user_id=None, all_events=False):
        """Delete audit rows. Return how many rows were removed.

        One row by id, every row of one chat, or the whole log. No other
        table is touched.
        """
        with self._connect() as con:
            if event_id is not None:
                result = con.execute(
                    "DELETE FROM audit_events WHERE id = ?", (int(event_id),)
                )
            elif user_id is not None:
                result = con.execute(
                    "DELETE FROM audit_events WHERE user_id = ?", (int(user_id),)
                )
            elif all_events:
                result = con.execute("DELETE FROM audit_events")
            else:
                return 0
        try:
            return max(0, int(result.rowcount))
        except (TypeError, ValueError):
            return 0

    # ---------- worker health ----------

    def record_worker_tick(self, name, error=None):
        """Remember that a background worker ran, and its last error."""
        name = str(name or "worker")[:40]
        stamp = now_iso()
        try:
            with self._connect() as con:
                if error:
                    con.execute(
                        "INSERT INTO worker_status "
                        "(name, last_seen, last_error, error_at, ticks) "
                        "VALUES (?, ?, ?, ?, 1) "
                        "ON CONFLICT (name) DO UPDATE SET "
                        "last_seen = excluded.last_seen, "
                        "last_error = excluded.last_error, "
                        "error_at = excluded.error_at, "
                        "ticks = worker_status.ticks + 1",
                        (name, stamp, str(error)[:300], stamp),
                    )
                else:
                    con.execute(
                        "INSERT INTO worker_status (name, last_seen, ticks) "
                        "VALUES (?, ?, 1) "
                        "ON CONFLICT (name) DO UPDATE SET "
                        "last_seen = excluded.last_seen, "
                        "ticks = worker_status.ticks + 1",
                        (name, stamp),
                    )
            return True
        except Exception:
            log.warning("Не могу записать состояние воркера %s", name)
            return False

    def get_worker_status(self):
        """Rows of worker_status, newest first."""
        try:
            with self._connect() as con:
                rows = con.execute(
                    "SELECT * FROM worker_status ORDER BY name"
                ).fetchall()
            return [dict(row) for row in rows]
        except Exception:
            return []

    # ---------- backup ----------

    def export_state(self):
        """Whole state as a dict, ready to write into a JSON file."""
        tables = {}
        for table in TABLES:
            with self._connect() as con:
                rows = con.execute(f"SELECT * FROM {table}").fetchall()
            tables[table] = [dict(row) for row in rows]
        return {
            "version": 1,
            "backend": self.name,
            "exported_at": now_iso(),
            "tables": tables,
        }

    def import_state(self, data, replace=False):
        """Load a backup. Return {table: rows_written}."""
        tables = (data or {}).get("tables") or {}
        if not isinstance(tables, dict):
            raise ValueError("В файле нет раздела tables")
        written = {}
        for table in TABLES:
            rows = tables.get(table) or []
            if not isinstance(rows, list) or not rows:
                written[table] = 0
                continue
            columns = []
            for row in rows:
                for key in row:
                    if key not in columns:
                        columns.append(key)
            marks = ", ".join("?" for _ in columns)
            placeholders = ", ".join(columns)
            keys = ", ".join(columns)
            sql = (
                f"INSERT INTO {table} ({keys}) VALUES ({marks}) "
                f"ON CONFLICT DO NOTHING"
            )
            count = 0
            with self._connect() as con:
                for row in rows:
                    params = [row.get(column) for column in columns]
                    try:
                        con.execute(sql, params)
                        count += 1
                    except Exception:
                        log.warning("Не могу восстановить строку в %s", table)
            written[table] = count
        return written

    def backup_json(self, indent=1):
        return json.dumps(self.export_state(), ensure_ascii=False, indent=indent)
