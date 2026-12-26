"""SQLite storage for tracked Roblox players.

One table keeps the friends of every Telegram chat, another keeps
the check interval of every chat.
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
"""

SNAPSHOT_SQL = (
    "INSERT INTO friends "
    "(user_id, roblox_id, username, last_status, last_game, last_place_id, updated_at) "
    "VALUES (?, ?, ?, ?, ?, ?, ?) "
    "ON CONFLICT (user_id, roblox_id) DO UPDATE SET "
    "last_status = excluded.last_status, "
    "last_game = excluded.last_game, "
    "last_place_id = excluded.last_place_id, "
    "updated_at = excluded.updated_at"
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
        return self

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
