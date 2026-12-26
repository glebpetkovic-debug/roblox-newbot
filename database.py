"""SQLite storage for tracked Roblox players.

Tables:
  friends        - players of every Telegram chat with the last snapshot
  settings       - check interval of every chat
  status_history - every status change (the timeline and the statistics)
  avatar_sets    - last known avatar look
  user_settings  - notification mode and quiet hours of a chat
  watch_games    - games that always send a notification
  known_games    - place id to game name, seen by the bot
"""

import os
import sqlite3
from datetime import datetime, timedelta, timezone

DEFAULT_INTERVAL = 300  # seconds

SCHEMA = """
CREATE TABLE IF NOT EXISTS friends (
    user_id      INTEGER NOT NULL,
    roblox_id    INTEGER NOT NULL,
    username     TEXT    NOT NULL,
    last_status  TEXT,
    last_game    TEXT,
    last_place_id INTEGER,
    last_game_instance_id TEXT,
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

CREATE INDEX IF NOT EXISTS idx_history_player
    ON status_history (roblox_id, timestamp);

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
    quiet_end     TEXT    NOT NULL DEFAULT '08:00'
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
"""

SNAPSHOT_SQL = (
    "INSERT INTO friends "
    "(user_id, roblox_id, username, last_status, last_game, last_place_id, "
    "last_game_instance_id, updated_at) "
    "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
    "ON CONFLICT (user_id, roblox_id) DO UPDATE SET "
    "last_status = excluded.last_status, "
    "last_game = excluded.last_game, "
    "last_place_id = excluded.last_place_id, "
    "last_game_instance_id = excluded.last_game_instance_id, "
    "updated_at = excluded.updated_at"
)

# Columns added after the first release. Old databases get them here.
MIGRATIONS = (
    ("friends", "last_game_instance_id", "TEXT"),
)


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class TrackerDB:
    """Small wrapper around sqlite3. A connection per call keeps threads safe."""

    def __init__(self, path="tracker.db"):
        self.path = path
        folder = os.path.dirname(os.path.abspath(path))
        if folder:
            os.makedirs(folder, exist_ok=True)

    def _connect(self):
        con = sqlite3.connect(self.path, timeout=10)
        con.row_factory = sqlite3.Row
        return con

    def init_db(self):
        with self._connect() as con:
            con.executescript(SCHEMA)
            self._migrate(con)
        return self

    def _migrate(self, con):
        for table, column, kind in MIGRATIONS:
            names = {
                row["name"]
                for row in con.execute(f"PRAGMA table_info({table})").fetchall()
            }
            if column not in names:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")

    # ---------- friends ----------

    def add_friend(self, user_id, roblox_id, username):
        """Add a player. Return False when the player is already tracked."""
        with self._connect() as con:
            row = con.execute(
                "SELECT 1 FROM friends WHERE user_id = ? AND roblox_id = ?",
                (int(user_id), int(roblox_id)),
            ).fetchone()
            if row:
                return False
            con.execute(
                "INSERT INTO friends (user_id, roblox_id, username, updated_at) "
                "VALUES (?, ?, ?, ?)",
                (int(user_id), int(roblox_id), str(username), now_iso()),
            )
        return True

    def remove_friend(self, user_id, roblox_id):
        with self._connect() as con:
            cur = con.execute(
                "DELETE FROM friends WHERE user_id = ? AND roblox_id = ?",
                (int(user_id), int(roblox_id)),
            )
        return cur.rowcount > 0

    def get_friends(self, user_id):
        with self._connect() as con:
            rows = con.execute(
                "SELECT * FROM friends WHERE user_id = ? ORDER BY username COLLATE NOCASE",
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

    def count_friends(self, user_id):
        with self._connect() as con:
            return con.execute(
                "SELECT COUNT(*) FROM friends WHERE user_id = ?", (int(user_id),)
            ).fetchone()[0]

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
        """Watch mode and quiet hours of one chat."""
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
            }
        return {
            "watch_mode": row["watch_mode"] or "all",
            "quiet_enabled": bool(row["quiet_enabled"]),
            "quiet_start": row["quiet_start"] or "23:00",
            "quiet_end": row["quiet_end"] or "08:00",
        }

    def _ensure_settings(self, con, user_id):
        con.execute(
            "INSERT OR IGNORE INTO user_settings (user_id) VALUES (?)",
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
            new_enabled = (
                current["quiet_enabled"] if enabled is None else bool(enabled)
            )
            new_start = start or current["quiet_start"]
            new_end = end or current["quiet_end"]
            con.execute(
                "UPDATE user_settings SET quiet_enabled = ?, quiet_start = ?, "
                "quiet_end = ? WHERE user_id = ?",
                (1 if new_enabled else 0, new_start, new_end, int(user_id)),
            )
        return {"enabled": new_enabled, "start": new_start, "end": new_end}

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
            cur = con.execute(
                "DELETE FROM watch_games WHERE user_id = ? AND place_id = ?",
                (int(user_id), int(place_id)),
            )
        return cur.rowcount > 0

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

    def game_name(self, place_id):
        if not place_id:
            return None
        with self._connect() as con:
            row = con.execute(
                "SELECT name FROM known_games WHERE place_id = ?", (int(place_id),)
            ).fetchone()
        return row["name"] if row else None
