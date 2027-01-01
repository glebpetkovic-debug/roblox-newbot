"""Flask server for the Telegram Mini App.

It serves the static files from webapp/ and JSON endpoints:

  GET  /                     the Mini App page
  GET  /health               200 for UptimeRobot
  GET  /api/friends          list of tracked players
  POST /api/friends          add a player to the list
  GET  /api/search           find a Roblox player by name or id
  GET  /api/friend/<id>      full card of one player
  GET  /api/stats            timeline, top games, heatmap and streaks
  GET  /api/radar            friends on the same server and in the same game
  GET  /api/settings         watch mode, quiet hours, timezone, digest
  POST /api/settings         change the settings
  POST /api/watch            add or remove a game from the watchlist
  GET  /api/backup           JSON backup (X-Backup-Token)
  POST /api/restore          JSON restore (X-Backup-Token)
  GET  /api/me               who the signed initData belongs to
  GET  /api/admin            owner only: all chats and their targets
  GET  /api/servers          public server list of a place
  GET  /api/games-search     Roblox games for a genre or a description
  POST /api/invite           join link and share text
  GET  /api/place-watch      places watched for game updates
  POST /api/place-watch      add or remove a place watcher
  POST /api/link             save the own Roblox id or name
  GET  /api/my-games         favorite, created and friend games
  GET  /api/updates          game update events for the Activity feed
  POST /api/audit            remember a click or an action of this chat
  POST /api/report           complaint book: save and forward to the owner
  GET  /bug                  the Mini App page with the complaint form

Auth: every /api/ call needs a valid Telegram initData (HMAC-SHA256 with
the bot token). The chat id comes only from that signed data. A loose
mode for local work exists only when ALLOW_INSECURE_DEV=1 is set.
The bot starts this server in a background thread.
"""

import base64
import hashlib
import hmac
import json
import logging
import mimetypes
import os
import sys
import threading
import time
from urllib.parse import parse_qsl

import requests

from flask import Flask, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

import activity
import database
import roblox_api

log = logging.getLogger("tracker.webapp")

WEBAPP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "webapp")

STATUS_LABELS = {
    "online": "Online",
    "in_game": "In game",
    "offline": "Offline",
    "studio": "Roblox Studio",
    "hidden": "Status hidden",
    "unknown": "Status unknown",
}

AVATAR_CACHE = {}
CACHE_SIZE = 500
# A thumbnail URL or a missing answer is not kept forever: Roblox links can
# expire and a short 429 must not stick a broken avatar for the whole run.
AVATAR_CACHE_TTL = 300
AVATAR_MISS_TTL = 20
# Proxied avatar bytes: one entry per (player, kind), small TTL.
AVATAR_IMAGE_CACHE = {}
AVATAR_IMAGE_TTL = 600
AVATAR_IMAGE_MAX = 200
AVATAR_IMAGE_LOCK = threading.Lock()

# Some systems do not know these extensions, and a browser refuses a
# stylesheet or a script that comes with the wrong type.
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("application/json", ".json")

API_PREFIX = "/api/"
# Telegram signs initData for 24 hours; older data is not trusted.
INIT_DATA_MAX_AGE = 24 * 60 * 60
# The owner of the bot: the only chat that may open the Admin tab.
ADMIN_ID = int(os.getenv("ADMIN_ID", "6433692943") or 0)


def _iso_timestamp(value):
    """Seconds since the epoch of an ISO stamp, or None when unreadable."""
    if not value:
        return None
    from datetime import datetime, timezone

    text = str(value).strip().replace("Z", "+00:00")
    try:
        stamp = datetime.fromisoformat(text)
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.timestamp()


def parse_link_place(text):
    """Place and instance ids from a Roblox link or from plain numbers."""
    raw = str(text or "").strip()
    place_id = None
    instance_id = None
    if raw:
        pairs = dict(parse_qsl(raw.split("?", 1)[1])) if "?" in raw else {}
        for key in ("placeId", "placeid"):
            if pairs.get(key, "").isdigit():
                place_id = int(pairs[key])
        for key in ("gameInstanceId", "gameinstanceid"):
            if pairs.get(key):
                instance_id = pairs[key]
        if place_id is None and raw.isdigit():
            place_id = int(raw)
    return place_id, instance_id


def status_label(status):
    return STATUS_LABELS.get(status or "", STATUS_LABELS["unknown"])


def check_init_data(init_data, bot_token, max_age=INIT_DATA_MAX_AGE):
    """Validate Telegram WebApp initData. Return the user dict or None.

    The hash is HMAC-SHA256 over the sorted fields, keyed with
    HMAC-SHA256("WebAppData", bot_token), as Telegram documents it.
    """
    if not init_data or not bot_token:
        return None
    try:
        pairs = dict(parse_qsl(str(init_data), keep_blank_values=True))
    except ValueError:
        return None
    received = pairs.pop("hash", None)
    if not received:
        return None
    check_string = "\n".join(f"{key}={pairs[key]}" for key in sorted(pairs))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected = hmac.new(
        secret, check_string.encode(), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected, received):
        return None
    try:
        auth_date = int(pairs.get("auth_date") or 0)
    except ValueError:
        return None
    if max_age and auth_date and time.time() - auth_date > max_age:
        return None
    try:
        user = json.loads(pairs.get("user") or "{}")
    except ValueError:
        return None
    if not isinstance(user, dict) or not user.get("id"):
        return None
    return user


def check_webapp_sig(user_id, sig, bot_token):
    """True for a Mini App link the bot itself signed.

    A Telegram WebView always sends initData, but a plain browser link
    does not. The bot adds ?user_id=..&sig=.. to such links.
    """
    if not user_id or not sig or not bot_token:
        return False
    try:
        chat_id = int(user_id)
    except (TypeError, ValueError):
        return False
    message = f"webapp:{chat_id}".encode()
    expected = hmac.new(bot_token.encode(), message, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, str(sig))


def share_text(username, game, web_join_url=None):
    """Text for 'Invite to party / Share server'."""
    name = username or "A friend"
    title = game or "a game"
    lines = [f"🎮 {name} is playing {title} on Roblox now."]
    if web_join_url:
        lines.append(f"Join: {web_join_url}")
    lines.append("Sent from Roblox Friends Tracker.")
    return "\n".join(lines)


def unwrap_items(value):
    """A list from a list or from {data/items/groups/results: [...]}."""
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        for key in ("data", "items", "groups", "results"):
            nested = value.get(key)
            if isinstance(nested, list):
                return nested
    return []


def _pack_cursor(page_cursor, offset):
    """Opaque cursor for the Server Finder: Roblox page plus our offset."""
    packed = json.dumps([page_cursor, int(offset)], separators=(",", ":"))
    return base64.urlsafe_b64encode(packed.encode()).decode().rstrip("=")


def server_slot_hint(playing, max_players):
    """'Full', 'Low slot' or None for a server with a known size."""
    try:
        playing = int(playing) if playing is not None else None
        max_players = int(max_players) if max_players else None
    except (TypeError, ValueError):
        return None
    if playing is None or not max_players:
        return None
    if playing >= max_players:
        return "Full"
    if max_players - playing <= 2:
        return "Low slot"
    return None


def friend_json(row, snapshot, avatar=None, session=None, squad_size=0):
    snapshot = snapshot or {}
    rid = int(row["roblox_id"])
    place_id = snapshot.get("place_id") or row.get("last_place_id")
    instance_id = snapshot.get("game_instance_id") or row.get("last_game_instance_id")
    playing = snapshot.get("playing")
    if playing is None:
        playing = row.get("last_playing")
    max_players = snapshot.get("max_players")
    if max_players is None:
        max_players = row.get("last_max_players")
    join_url = roblox_api.join_link(place_id, instance_id)
    web_join_url = roblox_api.web_join_link(place_id, instance_id)
    status = snapshot.get("status") or "unknown"
    session = session or {}
    session_seconds = int(session.get("seconds") or 0)
    squad_size = int(squad_size or 0)
    return {
        "roblox_id": rid,
        "userId": rid,
        "username": row.get("username"),
        "display_name": row.get("username"),
        "status": status,
        "status_label": status_label(status),
        "game": snapshot.get("game") or row.get("last_game"),
        "place_id": place_id,
        "game_instance_id": instance_id,
        "playing": playing,
        "max_players": max_players,
        "server_full": bool(
            playing is not None and max_players and playing >= max_players
        ),
        "slot_hint": server_slot_hint(playing, max_players),
        # The session time comes from status checks, so it is an estimate.
        "session_seconds": session_seconds,
        "session_duration": (
            activity.duration_en(session_seconds) if session_seconds else None
        ),
        "session_start": session.get("start"),
        "session_estimate": True,
        "long_session": bool(
            session.get("ongoing")
            and session_seconds >= activity.LONG_SESSION_SECONDS
        ),
        "squad_size": squad_size,
        "squad_label": f"SQUAD x{squad_size}" if squad_size >= 2 else None,
        "avatar": avatar,
        "profile_url": roblox_api.PROFILE_URL.format(rid),
        "game_url": (
            roblox_api.GAME_URL.format(int(place_id)) if place_id else None
        ),
        "join_url": join_url,
        "web_join_url": web_join_url,
        "share_text": share_text(
            row.get("username"),
            snapshot.get("game") or row.get("last_game"),
            web_join_url,
        ),
    }


def event_json(event, tz_offset=None):
    return {
        "status": event.get("status"),
        "status_label": status_label(event.get("status")),
        "game": event.get("game_name"),
        "place_id": event.get("place_id"),
        "at": activity.format_time(event.get("timestamp"), tz_offset),
        "timestamp": event.get("timestamp"),
    }


def session_json(item):
    return {
        "game": item.get("game"),
        "place_id": item.get("place_id"),
        "start": item.get("start"),
        "end": item.get("end"),
        "start_ts": item.get("start_ts"),
        "seconds": item.get("seconds"),
        "duration": activity.duration_en(item.get("seconds")),
        "ongoing": bool(item.get("ongoing")),
    }


def create_app(db, api, bot_token=None, init_data_check=True, allow_insecure=None):
    app = Flask(__name__, static_folder=WEBAPP_DIR, static_url_path="/static")
    # Avatar prices go to PostgreSQL (Neon) too, so a restart keeps them.
    if hasattr(api, "set_price_store"):
        try:
            api.set_price_store(db)
        except Exception as exc:
            log.warning("Price store is off: %s", database.safe_reason(exc))
    app.config["JSON_AS_ASCII"] = False
    # Russian text must stay readable in the JSON, not \uXXXX.
    try:
        app.json.ensure_ascii = False
    except AttributeError:  # Flask < 2.2
        pass

    @app.errorhandler(Exception)
    def on_unexpected(exc):
        """A JSON answer and a full traceback for every uncaught error."""
        if isinstance(exc, HTTPException) and (exc.code or 500) < 500:
            return exc
        database.log_traceback(
            f"Необработанная ошибка в {request.method} {request.path}", exc
        )
        return (
            jsonify(
                {
                    "error": "the server hit an error",
                    "detail": database.safe_reason(exc),
                }
            ),
            500,
        )

    token = (bot_token or os.getenv("BOT_TOKEN", "")).strip() or None
    admin_id = int(os.getenv("ADMIN_ID", str(ADMIN_ID)) or 0)
    if allow_insecure is None:
        allow_insecure = os.getenv("ALLOW_INSECURE_DEV", "").strip() == "1"
    # Strict by default. The dev mode needs an explicit flag.
    strict = (not allow_insecure) and init_data_check
    backup_token = os.getenv("BACKUP_TOKEN", "").strip()
    # Own game list: one Roblox call per account per 15 minutes.
    my_games_cache = {}
    my_games_ttl = 15 * 60
    # Live statuses behind the friend list: a very short cache keeps a
    # redraw from firing the same presence call, yet a change still shows.
    status_cache = {}
    status_ttl = 8
    # In-memory TTL cache with single-flight for frequent read endpoints.
    # It keeps repeated screens away from Neon PostgreSQL.
    read_cache = {}
    read_locks = {}
    read_guard = threading.Lock()

    def read_peek(key):
        now = time.time()
        with read_guard:
            item = read_cache.get(key)
            if not item:
                return None
            if item[0] <= now:
                read_cache.pop(key, None)
                return None
            return item[1]

    def read_store(key, value, ttl):
        if value is None or ttl <= 0:
            return value
        with read_guard:
            if len(read_cache) >= 200:
                now = time.time()
                for old_key in [k for k, v in read_cache.items() if v[0] <= now]:
                    read_cache.pop(old_key, None)
                if len(read_cache) >= 200:
                    read_cache.clear()
            read_cache[key] = (time.time() + ttl, value)
        return value

    def read_drop(*groups):
        if not groups:
            read_cache.clear()
            return
        with read_guard:
            for key in [k for k in read_cache if k and k[0] in groups]:
                read_cache.pop(key, None)

    def read_cached(key, ttl, loader):
        hit = read_peek(key)
        if hit is not None:
            return hit
        with read_guard:
            lock = read_locks.get(key)
            if lock is None:
                if len(read_locks) > 200:
                    read_locks.clear()
                lock = threading.Lock()
                read_locks[key] = lock
        with lock:
            hit = read_peek(key)
            if hit is not None:
                return hit
            value = loader()
            read_store(key, value, ttl)
            with read_guard:
                read_locks.pop(key, None)
            return value

    def build_version():
        """Deploy stamp for the Mini App: env first, then static files."""
        raw = os.getenv("APP_VERSION", "").strip()
        if raw:
            return raw[:60]
        stamp = 0.0
        for name in ("index.html", "app.js", "style.css"):
            try:
                stamp = max(
                    stamp, os.path.getmtime(os.path.join(WEBAPP_DIR, name))
                )
            except OSError:
                continue
        return str(int(stamp)) if stamp else "dev"

    app_version = build_version()
    try:
        friend_limit = max(1, int(os.getenv("ACCOUNT_FRIEND_LIMIT", "200")))
    except ValueError:
        friend_limit = 200
    try:
        watch_limit = max(1, int(os.getenv("ACCOUNT_WATCH_LIMIT", "50")))
    except ValueError:
        watch_limit = 50

    @app.after_request
    def add_headers(response):
        # The Mini App runs inside Telegram, on another origin.
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = (
            "Content-Type, X-Telegram-Init-Data, X-Backup-Token"
        )
        ctype = response.headers.get("Content-Type", "")
        if ctype.startswith(("text/", "application/javascript")) and "charset" not in ctype:
            response.headers["Content-Type"] = ctype + "; charset=utf-8"
        response.headers["X-App-Version"] = app_version
        if ctype.startswith("text/html"):
            # Only HTML must always be fresh. API answers are never stored.
            response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        elif request.path == "/health" or request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        elif request.path.startswith("/avatar/"):
            # The avatar proxy sets its own header: a real image may be cached,
            # a placeholder SVG must not be.
            response.headers.setdefault("Cache-Control", "no-store")
        elif request.path.startswith(("/static/", "/app.js", "/style.css")):
            response.headers["Cache-Control"] = "public, max-age=300"
        return response

    @app.errorhandler(404)
    @app.errorhandler(500)
    def handle_error(exc):
        code = getattr(exc, "code", 500) or 500
        if request.path.startswith(API_PREFIX):
            return jsonify({"error": f"Server error ({code})"}), code
        return exc

    def init_data_from_request():
        raw = request.args.get("initData")
        if not raw:
            raw = request.headers.get("X-Telegram-Init-Data")
        if not raw and request.method == "POST":
            body = request.get_json(silent=True) or {}
            raw = body.get("initData")
        return raw or ""

    def telegram_user():
        """User from a valid initData, or None."""
        if not init_data_check or not token:
            return None
        return check_init_data(init_data_from_request(), token)

    def link_user():
        """Chat id from a signed Mini App link, or None."""
        if not init_data_check or not token:
            return None
        raw = request.args.get("user_id")
        sig = request.args.get("sig")
        if not raw and request.method == "POST":
            body = request.get_json(silent=True) or {}
            raw = body.get("user_id")
            sig = body.get("sig")
        if raw and str(raw).strip().isdigit():
            if check_webapp_sig(int(str(raw).strip()), sig, token):
                return int(str(raw).strip())
        return None

    def resolve_user_id():
        """Chat id from the signed initData, or None.

        In the dev mode only, the user_id query parameter or the first
        known chat is used, so local work needs no Telegram.
        """
        user = telegram_user()
        if user:
            try:
                db.touch_user(
                    int(user["id"]),
                    user.get("username"),
                    user.get("first_name"),
                    user.get("last_name"),
                )
            except Exception:  # a name must never block a call
                log.warning("Could not remember the chat", exc_info=True)
            return int(user["id"])
        signed = link_user()
        if signed:
            return signed
        if strict:
            return None
        raw = request.args.get("user_id")
        if not raw and request.method == "POST":
            body = request.get_json(silent=True) or {}
            raw = body.get("user_id")
        if raw and str(raw).strip().isdigit():
            return int(raw)
        try:
            rows = db.all_friends()
        except Exception as exc:
            database.log_traceback("Не могу прочитать список чатов", exc)
            return None
        return rows[0]["user_id"] if rows else None

    def auth_error():
        """401 for a missing or bad initData, None when the call may pass."""
        if not strict:
            return None
        if not token:
            return (
                jsonify({"error": "BOT_TOKEN is not set on the server"}),
                503,
            )
        if telegram_user() is None and link_user() is None:
            return (
                jsonify({"error": "initData is missing or not valid"}),
                401,
            )
        return None

    def is_admin(user_id):
        return bool(admin_id) and bool(user_id) and int(user_id) == admin_id

    def admin_error():
        """403 for every chat except the owner."""
        user = telegram_user()
        if strict and not user:
            return auth_error()
        user_id = int(user["id"]) if user else resolve_user_id()
        if not is_admin(user_id):
            return jsonify({"error": "admin only"}), 403
        return None

    def backup_allowed():
        if not backup_token:
            return False
        given = request.headers.get("X-Backup-Token", "")
        return hmac.compare_digest(given, backup_token)

    def audit(action, meta=None):
        """Write one action of this chat into audit_events. Never blocks."""
        action = str(action or "").strip()[:80]
        if not action:
            return False
        try:
            user_id = resolve_user_id()
            if not user_id:
                return False
            user = telegram_user() or {}
            username = user.get("username")
            if meta is None:
                meta = {"path": request.path, "method": request.method}
            if not isinstance(meta, dict):
                meta = {"value": str(meta)}
            meta.setdefault("path", request.path)
            return db.log_event(user_id, username, action, meta)
        except Exception as exc:  # a click log must never break a call
            log.warning("Audit write failed: %s", database.safe_reason(exc))
            return False

    def notify_owner(lines):
        """Send a short text to the bot owner. Returns True when sent."""
        if not token or not admin_id:
            return False
        try:
            resp = requests.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={
                    "chat_id": admin_id,
                    "text": lines[:3900],
                    "disable_web_page_preview": True,
                },
                timeout=8,
            )
            return bool(resp.ok)
        except Exception as exc:
            log.warning("Owner notice failed: %s", database.safe_reason(exc))
            return False

    def thumb_lookup(ids, kind, size, refresh=False, diag=None):
        """api.get_thumbnails with a safe fallback for older test doubles."""
        try:
            return api.get_thumbnails(
                ids, kind=kind, size=size, refresh=refresh, diag=diag
            )
        except TypeError:
            try:
                return api.get_thumbnails(
                    ids, kind=kind, size=size, refresh=refresh
                )
            except TypeError:
                return api.get_thumbnails(ids, kind=kind, size=size)

    def avatars_for(ids):
        """{roblox_id: avatar url}. A failed Roblox call keeps the last link."""
        ids = [int(rid) for rid in ids]
        now = time.time()
        missing = []
        for rid in ids:
            item = AVATAR_CACHE.get(rid)
            if not item or item[0] <= now:
                missing.append(rid)
        if missing:
            try:
                urls = thumb_lookup(
                    missing,
                    "avatar-headshot",
                    roblox_api.THUMBNAIL_SIZE,
                )
            except Exception as exc:
                # 429 or a 5xx from Roblox must not break a whole screen.
                log.warning(
                    "Аватары не получены (%s штук): %s",
                    len(missing),
                    database.safe_reason(exc),
                )
                urls = {}
            if not isinstance(urls, dict):
                urls = {}
            for rid in missing:
                url = urls.get(rid)
                old = AVATAR_CACHE.get(rid)
                stale = old[1] if old and old[1] else None
                if url:
                    AVATAR_CACHE[rid] = (now + AVATAR_CACHE_TTL, url)
                else:
                    # Never wipe a working link with an empty one. A miss is
                    # retried soon, not kept forever.
                    AVATAR_CACHE[rid] = (now + AVATAR_MISS_TTL, stale)
            while len(AVATAR_CACHE) > CACHE_SIZE:
                AVATAR_CACHE.pop(next(iter(AVATAR_CACHE)))
        result = {}
        for rid in ids:
            item = AVATAR_CACHE.get(rid)
            result[rid] = item[1] if item else None
        return result

    def avatar_initials(name, rid):
        """One or two letters for the SVG placeholder."""
        text = "".join(
            ch if ch.isalnum() else " " for ch in str(name or "")
        ).strip()
        words = [word for word in text.split() if word]
        if len(words) >= 2:
            letters = (words[0][0] + words[1][0]).upper()
        elif words:
            letters = words[0][:2].upper()
        else:
            letters = "RF"
        return letters[:2] or "RF"

    def avatar_placeholder(name, rid):
        """Small SVG with the initials of a player. Never an icon of a broken file."""
        letters = avatar_initials(name, rid)
        hue = (int(rid) * 47 + len(letters) * 13) % 360
        hue2 = (hue + 40) % 360
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="160" height="160" '
            'viewBox="0 0 160 160">'
            '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
            f'<stop offset="0" stop-color="hsl({hue},52%,42%)"/>'
            f'<stop offset="1" stop-color="hsl({hue2},58%,26%)"/>'
            '</linearGradient></defs>'
            '<rect width="160" height="160" rx="28" fill="url(#g)"/>'
            '<text x="80" y="101" text-anchor="middle" '
            'font-family="Arial,Helvetica,sans-serif" font-size="62" '
            f'font-weight="700" fill="#ffffff">{letters}</text>'
            '</svg>'
        )
        return svg.encode("utf-8")

    def download_avatar_image(url):
        """(bytes, content_type) of a real image, or None for a broken answer."""
        if not url:
            return None
        session = getattr(api, "session", None) or requests
        timeout = min(4.0, float(getattr(api, "timeout", 4) or 4))
        try:
            resp = session.get(
                url,
                timeout=timeout,
                headers={"Accept": "image/png,image/jpeg,image/webp,image/*;q=0.8"},
            )
            if resp.status_code != 200:
                return None
            data = resp.content or b""
            if len(data) < 64:
                return None
            ctype = (resp.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
            if ctype and not ctype.startswith("image/"):
                return None
            # Reject an HTML error page that Roblox sends with some 200 codes.
            head = data[:12]
            if not (
                head.startswith(b"\x89PNG\r\n\x1a\n")
                or head.startswith(b"\xff\xd8\xff")
                or head.startswith(b"RIFF")
                or head.startswith(b"GIF8")
                or head[4:8] == b"ftyp"
            ):
                return None
            return data, ctype or "image/png"
        except Exception as exc:
            log.warning("Аватар не скачался: %s", database.safe_reason(exc))
            return None

    def avatar_image_bytes(rid, kind, refresh=False):
        """(bytes, content_type, state) of one avatar picture from Roblox.

        Empty, pending and blocked answers are never stored as an image.
        state is 'ok', 'blocked', 'pending', 'error' or 'missing'.
        """
        now = time.time()
        key = (int(rid), kind)
        if not refresh:
            with AVATAR_IMAGE_LOCK:
                item = AVATAR_IMAGE_CACHE.get(key)
                if item and item[0] > now:
                    return item[1], item[2], "ok"
        kinds = [kind, "avatar-headshot" if kind == "avatar" else "avatar"]
        reason = "Roblox не вернул превью"
        for index, current in enumerate(kinds):
            size = (
                roblox_api.AVATAR_SIZE
                if current == "avatar"
                else roblox_api.THUMBNAIL_SIZE
            )
            for attempt in range(2):
                diag = {}
                try:
                    urls = thumb_lookup(
                        [int(rid)],
                        current,
                        size,
                        refresh=bool(refresh or attempt > 0 or index > 0),
                        diag=diag,
                    )
                except Exception as exc:
                    reason = f"ошибка запроса: {database.safe_reason(exc)}"
                    urls = {}
                url = urls.get(int(rid)) if isinstance(urls, dict) else None
                if not url:
                    # Pending, blocked or empty: the next attempt asks for a
                    # fresh URL, never a cached empty answer.
                    detail = str(diag.get(int(rid)) or "пустой ответ")
                    reason = (
                        f"{detail} (kind={current}, size={size})"
                    )
                    continue
                got = download_avatar_image(url)
                if got:
                    data, ctype = got
                    with AVATAR_IMAGE_LOCK:
                        if len(AVATAR_IMAGE_CACHE) >= AVATAR_IMAGE_MAX:
                            dead = [
                                k for k, v in AVATAR_IMAGE_CACHE.items() if v[0] <= now
                            ]
                            for k in dead:
                                AVATAR_IMAGE_CACHE.pop(k, None)
                            if len(AVATAR_IMAGE_CACHE) >= AVATAR_IMAGE_MAX:
                                AVATAR_IMAGE_CACHE.pop(next(iter(AVATAR_IMAGE_CACHE)))
                        AVATAR_IMAGE_CACHE[key] = (
                            now + AVATAR_IMAGE_TTL,
                            data,
                            ctype,
                        )
                    return data, ctype, "ok"
                reason = f"CDN не отдал картинку (kind={current}, size={size})"
        low = reason.lower()
        if "blocked" in low:
            state = "blocked"
        elif "pending" in low:
            state = "pending"
        elif "ошибка" in low or "error" in low:
            state = "error"
        else:
            state = "missing"
        # One short line per userId: what Roblox answered, no cookie or token.
        log.warning("Аватар %s не отдан: %s", rid, reason)
        return None, None, state

    def live_friends(user_id):
        """Cached rows plus live snapshot; equal parallel calls share one."""
        return read_cached(
            ("friends", int(user_id)), 5, lambda: _live_friends_uncached(user_id)
        )

    def _live_friends_uncached(user_id):
        """Rows plus their live snapshot, as the Mini App needs them."""
        rows = db.get_friends(user_id)
        ids = [row["roblox_id"] for row in rows]
        statuses = {}
        if ids:
            key = tuple(sorted(int(rid) for rid in ids))
            cached = status_cache.get(key)
            if cached and time.time() - cached[0] < status_ttl:
                statuses = cached[1]
            else:
                try:
                    statuses = api.get_statuses(ids)
                    if len(status_cache) > 100:
                        status_cache.clear()
                    status_cache[key] = (time.time(), statuses)
                except roblox_api.RobloxAPIError as exc:
                    log.warning("Statuses failed: %s", exc)
        avatars = avatars_for(ids) if ids else {}
        events = db.get_events_since(ids, hours=24) if ids else {}
        friends = []
        for row in rows:
            snapshot = statuses.get(row["roblox_id"])
            if snapshot is None:
                snapshot = {
                    "status": row.get("last_status") or "unknown",
                    "game": row.get("last_game"),
                    "place_id": row.get("last_place_id"),
                    "game_instance_id": row.get("last_game_instance_id"),
                    "playing": row.get("last_playing"),
                    "max_players": row.get("last_max_players"),
                }
            elif snapshot.get("status") == "in_game" and snapshot.get("place_id"):
                db.remember_game(snapshot.get("place_id"), snapshot.get("game"))
            ongoing = None
            if snapshot.get("status") == "in_game":
                ongoing = activity.current_session(
                    events.get(int(row["roblox_id"]), [])
                )
            friends.append(
                friend_json(
                    row,
                    snapshot,
                    avatars.get(row["roblox_id"]),
                    session=ongoing,
                )
            )
        # A squad is 2+ friends on the same server. Those cards go first.
        groups = activity.shared_servers(friends)
        sizes = {}
        for group in groups["servers"]:
            for member in group["friends"]:
                sizes[int(member["roblox_id"])] = group["count"]
        for friend in friends:
            size = sizes.get(friend["roblox_id"], 0)
            friend["squad_size"] = size
            friend["squad_label"] = f"SQUAD x{size}" if size >= 2 else None
        friends.sort(
            key=lambda item: (
                -(item.get("squad_size") or 0),
                0 if item.get("status") == "in_game" else 1,
                (item.get("username") or "").lower(),
            )
        )
        return rows, friends

    def also_on_server(user_id, place_id, instance_id, roblox_id):
        """Other tracked friends of this chat on the same server."""
        if not user_id or not place_id or not instance_id:
            return []
        everyone = []
        for row in db.get_friends(user_id):
            if int(row["roblox_id"]) == int(roblox_id):
                continue
            if int(row.get("last_place_id") or 0) != int(place_id):
                continue
            if str(row.get("last_game_instance_id") or "") != str(instance_id):
                continue
            if (row.get("last_status") or "") != "in_game":
                continue
            everyone.append(
                {
                    "roblox_id": int(row["roblox_id"]),
                    "username": row["username"],
                }
            )
        return everyone

    def my_recent_games(user_id, limit=10):
        """Last games of the linked account: one row per place, newest first.

        The rows belong to the Roblox id of the passport, so a new linked
        account switches the list at once. No linked account means no rows.
        """
        settings = db.get_notify_settings(user_id)
        roblox_id = settings.get("roblox_user_id")
        if not roblox_id:
            return []
        items = []
        for row in db.get_user_games(user_id, roblox_id, limit=limit):
            try:
                place_id = int(row["place_id"])
            except (TypeError, ValueError):
                continue
            name = row.get("name") or db.game_name(place_id)
            items.append(
                {
                    "place_id": place_id,
                    "universe_id": row.get("universe_id"),
                    "name": name or f"place {place_id}",
                    "seen_at": row.get("seen_at"),
                }
            )
        return items

    def remember_my_game(user_id, place_id, name=None, universe_id=None):
        """Store one game of the linked account. Never blocks a screen."""
        if not user_id or not place_id:
            return
        roblox_id = db.get_notify_settings(user_id).get("roblox_user_id")
        if not roblox_id:
            return
        try:
            db.remember_user_game(user_id, roblox_id, place_id, name, universe_id)
        except Exception as exc:
            log.warning(
                "Не могу запомнить игру чата %s: %s",
                user_id,
                database.safe_reason(exc),
            )

    def place_watch_json(user_id):
        """Cached watched places with the update history and timing."""
        return read_cached(
            ("place_watch", int(user_id)), 10,
            lambda: _place_watch_json_uncached(user_id),
        )

    def _place_watch_json_uncached(user_id):
        """Watched places with the update history and its timing.

        The Mini App shows a live timer from the last known update stamp and
        an estimate of the next window when at least two updates exist.
        """
        rows = db.get_place_watchers(user_id)
        events = {}
        try:
            for event in db.get_place_events(user_id, limit=200):
                events.setdefault(int(event["place_id"]), []).append(event)
        except Exception as exc:
            log.warning("Place events failed: %s", database.safe_reason(exc))
        now = time.time()
        items = []
        for row in rows:
            place_id = int(row["place_id"])
            history = sorted(
                events.get(place_id, []),
                key=lambda item: item.get("created_at") or "",
            )
            stamps = []
            for event in history:
                ts = _iso_timestamp(event.get("created_at"))
                if ts is not None:
                    stamps.append(ts)
            gaps = [
                later - earlier
                for earlier, later in zip(stamps, stamps[1:])
                if later > earlier
            ]
            interval = None
            if len(stamps) >= 2 and gaps:
                gaps.sort()
                interval = int(gaps[len(gaps) // 2])
            last_ts = _iso_timestamp(row.get("last_updated"))
            if last_ts is None and stamps:
                last_ts = stamps[-1]
            items.append(
                {
                    "place_id": place_id,
                    "name": row.get("name") or f"place {place_id}",
                    "last_updated": row.get("last_updated"),
                    "since_seconds": (
                        max(0, int(now - last_ts)) if last_ts is not None else None
                    ),
                    "added_at": row.get("added_at"),
                    "updates": len(history),
                    "interval_seconds": interval,
                    "next_estimate_seconds": (
                        max(0, int(last_ts + interval - now))
                        if last_ts is not None and interval
                        else None
                    ),
                    "recent": [
                        {
                            "summary": event.get("summary"),
                            "created_at": event.get("created_at"),
                        }
                        for event in history[-3:]
                    ],
                    "url": roblox_api.GAME_URL.format(place_id),
                    "join_url": roblox_api.join_link(place_id),
                }
            )
        return {"user_id": user_id, "places": items}

    def settings_json(user_id):
        settings = db.get_notify_settings(user_id)
        tz = settings["tz_offset"]
        return {
            "user_id": user_id,
            "roblox_user_id": settings.get("roblox_user_id"),
            "roblox_name": settings.get("roblox_name"),
            "watch_mode": settings["watch_mode"],
            "quiet_enabled": bool(settings["quiet_enabled"]),
            "quiet_start": settings["quiet_start"],
            "quiet_end": settings["quiet_end"],
            "tz_offset": tz,
            "quiet_now": bool(settings["quiet_enabled"])
            and activity.in_quiet_hours(
                settings["quiet_start"], settings["quiet_end"], tz_offset=tz
            ),
            "digest_enabled": bool(settings["digest_enabled"]),
            "digest_hour": settings["digest_hour"],
            "avatar_alerts": bool(settings.get("avatar_alerts", True)),
            "watch_games": [
                {
                    "place_id": int(row["place_id"]),
                    "name": row.get("name") or f"place {row['place_id']}",
                }
                for row in db.get_watch_games(user_id)
            ],
        }

    @app.get("/")
    def index():
        return send_from_directory(WEBAPP_DIR, "index.html")

    @app.get("/health")
    def health():
        # Tell the truth: a dead storage must fail the hosting health check.
        db_ok = True
        try:
            db.ping()
        except Exception as exc:
            db_ok = False
            log.warning("health: база недоступна: %s", database.safe_reason(exc))
        payload = {
            "ok": db_ok,
            "service": "roblox-friends-tracker",
            "storage": getattr(db, "name", "sqlite"),
            "database": "ok" if db_ok else "unavailable",
        }
        return jsonify(payload), (200 if db_ok else 503)

    @app.get("/avatar/<int:roblox_id>")
    def avatar_proxy(roblox_id):
        """Serve one avatar image through this server with a cache."""
        kind = (request.args.get("kind") or "avatar-headshot").strip().lower()
        if kind in ("full", "avatar"):
            kind = "avatar"
        else:
            kind = "avatar-headshot"
        name = (request.args.get("name") or "").strip()[:40]
        # retry=1, refresh=1 and bypass=1 all skip the byte cache and ask
        # Roblox for a fresh thumbnail URL.
        refresh = any(
            (request.args.get(key) or "") == "1"
            for key in ("retry", "refresh", "bypass")
        )
        data, ctype, state = avatar_image_bytes(
            int(roblox_id), kind, refresh=refresh
        )
        if data:
            resp = app.response_class(data, mimetype=ctype)
            resp.headers["Cache-Control"] = f"public, max-age={AVATAR_IMAGE_TTL}"
            resp.headers["X-Avatar-State"] = "ok"
            resp.headers["Cross-Origin-Resource-Policy"] = "cross-origin"
            return resp
        svg = avatar_placeholder(name, roblox_id)
        resp = app.response_class(svg, mimetype="image/svg+xml")
        resp.headers["Cache-Control"] = "no-store"
        resp.headers["X-Avatar-State"] = state or "missing"
        resp.headers["Cross-Origin-Resource-Policy"] = "cross-origin"
        return resp

    @app.get("/favicon.ico")
    def favicon():
        return ("", 204)

    @app.get("/static/<path:filename>")
    def static_file(filename):
        return send_from_directory(WEBAPP_DIR, filename)

    @app.get("/app.js")
    def app_js():
        return send_from_directory(WEBAPP_DIR, "app.js")

    @app.get("/style.css")
    def style_css():
        return send_from_directory(WEBAPP_DIR, "style.css")

    @app.get("/api/friends")
    def api_friends():
        bad = auth_error()
        if bad:
            return bad
        user_id = resolve_user_id()
        if not user_id:
            return jsonify({"error": "user_id is missing"}), 400
        _, friends = live_friends(user_id)
        return jsonify({"user_id": user_id, "friends": friends})

    @app.get("/api/search")
    def api_search():
        """Find one Roblox player. No exact user is a normal answer."""
        bad = auth_error()
        if bad:
            return bad
        query = (request.args.get("q") or "").strip()
        if not query:
            return jsonify({"error": "q is empty"}), 400
        try:
            user, candidates = api.find_users(query, limit=10)
        except roblox_api.RobloxAPIError as exc:
            message = str(exc)
            code = 404 if message == "not found" else 502
            log.warning("Roblox search for %r failed: %s", query, message)
            return jsonify({"error": message, "candidates": []}), code
        except Exception as exc:
            log.warning("Roblox search for %r crashed: %s", query, exc)
            return jsonify({"error": "Roblox is not reachable now"}), 502
        return jsonify(
            {
                "query": query,
                "user": user,
                "candidates": candidates[:5],
            }
        )

    @app.post("/api/friends")
    def api_add_friend():
        """Add a Roblox player by exact name or id to this chat.

        Every failure names its stage (auth, parse, roblox, db) and prints
        one short line to stderr, so a 500 on the host has a visible cause.
        """
        stage = "auth"
        try:
            bad = auth_error()
            if bad:
                return bad
            user_id = resolve_user_id()
            if not user_id:
                return jsonify({"error": "user_id is missing", "stage": stage}), 400
            stage = "parse"
            body = request.get_json(silent=True)
            if not isinstance(body, dict):
                try:
                    body = json.loads(request.get_data(as_text=True) or "{}")
                except ValueError:
                    body = {}
            if not isinstance(body, dict):
                body = {}
            raw = (
                body.get("roblox_id")
                or body.get("roblox")
                or body.get("name")
                or body.get("query")
                or ""
            )
            if isinstance(raw, (dict, list, bool)) or not str(raw).strip():
                return (
                    jsonify(
                        {"error": "roblox_id or roblox is required", "stage": stage}
                    ),
                    400,
                )
            raw = str(raw).strip()
            if len(raw) > 64:
                return (
                    jsonify({"error": "roblox name is too long", "stage": stage}),
                    400,
                )
            stage = "roblox"
            try:
                user, _ = api.find_users(raw)
            except roblox_api.RobloxAPIError as exc:
                message = str(exc)
                code = 404 if message == "not found" else 502
                log.warning("Add friend: lookup of %r failed: %s", raw, message)
                return jsonify({"error": message, "stage": stage}), code
            except Exception as exc:
                log.warning("Add friend: lookup of %r crashed: %s", raw, exc)
                return (
                    jsonify(
                        {
                            "error": "Roblox is not reachable now",
                            "stage": stage,
                        }
                    ),
                    502,
                )
            if user is None:
                return (
                    jsonify({"error": "exact username not found", "stage": stage}),
                    404,
                )
            stage = "db"
            added = db.add_friend(user_id, user["id"], user["name"])
            read_drop("friends", "stats")
            log.info(
                "Add friend: chat %s -> %s (ID %s), added=%s",
                user_id,
                user["name"],
                user["id"],
                bool(added),
            )
            audit(
                "friend_add",
                {"roblox_id": user["id"], "username": user["name"], "added": bool(added)},
            )
            return jsonify({"ok": True, "added": bool(added), "user": user})
        except Exception as exc:
            # One short line with the type and the message, no secrets.
            reason = database.safe_reason(exc)
            print(
                f"FRIEND_SAVE_ERR {reason}",
                file=sys.stderr,
                flush=True,
            )
            database.log_traceback(f"Add friend failed at stage {stage}", exc)
            return (
                jsonify(
                    {
                        "error": "the server could not add the player",
                        "stage": stage,
                        "detail": reason,
                    }
                ),
                500,
            )

    @app.get("/api/radar")
    def api_radar():
        # The radar belongs to the owner panel only.
        bad = admin_error()
        if bad:
            return bad
        user_id = resolve_user_id()
        if not user_id:
            return jsonify({"error": "user_id is missing"}), 400
        _, friends = live_friends(user_id)
        groups = activity.shared_servers(friends)
        servers = []
        for group in groups["servers"]:
            item = dict(group)
            item["join_url"] = roblox_api.join_link(
                group["place_id"], group["game_instance_id"]
            )
            item["web_join_url"] = roblox_api.web_join_link(
                group["place_id"], group["game_instance_id"]
            )
            item["slot_hint"] = server_slot_hint(
                group.get("playing"), group.get("max_players")
            )
            item["share_text"] = share_text(
                ", ".join(friend["username"] for friend in group["friends"]),
                group["game"],
                item["web_join_url"],
            )
            servers.append(item)
        games = []
        for group in groups["games"]:
            item = dict(group)
            item["join_url"] = roblox_api.join_link(group["place_id"])
            item["web_join_url"] = roblox_api.web_join_link(group["place_id"])
            item["slot_hint"] = server_slot_hint(
                group.get("playing"), group.get("max_players")
            )
            games.append(item)
        return jsonify(
            {
                "user_id": user_id,
                "servers": servers,
                "games": games,
                "has_company": bool(servers),
            }
        )

    @app.get("/api/friend/<int:roblox_id>")
    def api_friend(roblox_id):
        bad = auth_error()
        if bad:
            return bad
        user_id = resolve_user_id()
        try:
            snapshot = api.get_status(roblox_id)
        except roblox_api.RobloxAPIError as exc:
            log.warning("Status failed for %s: %s", roblox_id, exc)
            snapshot = dict(roblox_api.STATUS_UNAVAILABLE)

        try:
            profile = api.get_profile(roblox_id, snapshot=snapshot)
        except roblox_api.RobloxAPIError as exc:
            log.warning("Profile failed for %s: %s", roblox_id, exc)
            return (
                jsonify({"error": f"Roblox profile is not available: {exc}"}),
                502,
            )

        events = db.get_history(roblox_id, hours=24, newest_first=False)
        events = events[-50:]
        play = activity.play_seconds(events)
        avatars = profile.get("avatars") or {}
        counts = profile.get("counts") or {}
        wearing = profile.get("wearing") or {}
        # Avatar Inspector: worn items with names, slots, prices and the total.
        outfit = None
        try:
            outfit = api.get_outfit(roblox_id)
        except Exception as exc:  # the outfit must not break the card
            log.warning("Outfit failed for %s: %s", roblox_id, exc)
        wearing_items = list((outfit or {}).get("items") or [])
        if not wearing_items:
            wearing_items = list(wearing.get("items") or [])
        skin_cost = int((outfit or {}).get("total") or 0)
        skin_priced = int((outfit or {}).get("priced") or 0)
        skin_unpriced = int((outfit or {}).get("unpriced") or 0)
        skin_unknown = int((outfit or {}).get("errored") or 0)
        skin_off_sale = int((outfit or {}).get("off_sale") or 0)
        if outfit:
            log.info(
                "Outfit %s: %s items, priced %s, off-sale %s, price errors %s",
                roblox_id,
                len(wearing_items),
                skin_priced,
                skin_off_sale,
                skin_unknown,
            )
        badges = profile.get("badges") or []
        badges_hint = None
        badges_hint_key = None
        if not badges:
            if not getattr(api, "cookie", None):
                badges_hint = roblox_api.BADGE_HINT
                badges_hint_key = "badges_cookie"
            else:
                badges_hint = roblox_api.BADGE_HINT_EN
                badges_hint_key = "badges_unavailable"

        place_id = snapshot.get("place_id")
        instance_id = snapshot.get("game_instance_id")
        if place_id and snapshot.get("status") == "in_game":
            db.remember_game(place_id, snapshot.get("game"))

        # Exact server occupancy, when Roblox lists the server.
        server = None
        if place_id and snapshot.get("status") == "in_game":
            try:
                server = api.get_public_server(place_id, instance_id)
            except Exception as exc:  # keep the card alive
                log.warning("Server info failed for %s: %s", roblox_id, exc)
        playing = snapshot.get("playing")
        max_players = snapshot.get("max_players")
        if server and server.get("playing") is not None:
            playing = server.get("playing")
            max_players = server.get("max_players") or max_players
        web_join_url = roblox_api.web_join_link(place_id, instance_id)
        ongoing = activity.current_session(events)
        session_seconds = int((ongoing or {}).get("seconds") or 0)
        also = also_on_server(user_id, place_id, instance_id, roblox_id)

        # Games of this friend, so the card can send them to the tools.
        friend_games = []
        try:
            key = int(roblox_id)
            cached_games = my_games_cache.get(key)
            if cached_games and time.time() - cached_games[0] < my_games_ttl:
                game_groups = cached_games[1]
            else:
                game_groups = api.get_user_games(key)
                my_games_cache[key] = (time.time(), game_groups)
            seen_places = set()
            if place_id:
                seen_places.add(int(place_id))
                friend_games.append(
                    {
                        "place_id": int(place_id),
                        "name": snapshot.get("game") or f"place {int(place_id)}",
                        "current": True,
                    }
                )
            for group in ("created", "favorites"):
                for item in unwrap_items(game_groups.get(group)):
                    try:
                        pid = int(item.get("place_id") or 0)
                    except (TypeError, ValueError):
                        continue
                    if not pid or pid in seen_places:
                        continue
                    seen_places.add(pid)
                    friend_games.append(
                        {
                            "place_id": pid,
                            "name": item.get("name") or f"place {pid}",
                            "current": False,
                        }
                    )
        except Exception as exc:  # the card must stay usable
            log.warning("Friend games failed for %s: %s", roblox_id, exc)
        friend_games = friend_games[:12]

        return jsonify(
            {
                "roblox_id": int(roblox_id),
                "username": profile.get("name"),
                "display_name": profile.get("display_name"),
                "created": (profile.get("created") or "")[:10] or None,
                "is_banned": bool(profile.get("is_banned")),
                "description": profile.get("description"),
                "status": snapshot.get("status") or "unknown",
                "status_label": status_label(snapshot.get("status")),
                "status_hint": (
                    roblox_api.COOKIE_HINT
                    if snapshot.get("auth_required")
                    else None
                ),
                "wearing": wearing_items,
                "skin_cost": skin_cost,
                "skin_items": len(wearing_items),
                "skin_priced": skin_priced,
                "skin_unknown": skin_unknown,
                "skin_off_sale": skin_off_sale,
                "outfit_unpriced": skin_unpriced,
                "outfit_total": skin_cost,
                "badges": badges,
                "badges_hint": badges_hint,
                "badges_hint_key": badges_hint_key,
                "game": snapshot.get("game"),
                "place_id": place_id,
                "game_instance_id": instance_id,
                "playing": playing,
                "max_players": max_players,
                "server_full": bool(
                    playing is not None and max_players and playing >= max_players
                ),
                "slot_hint": server_slot_hint(playing, max_players),
                "session_seconds": session_seconds,
                "session_duration": (
                    activity.duration_en(session_seconds) if session_seconds else None
                ),
                "session_start": (ongoing or {}).get("start"),
                "session_estimate": True,
                "long_session": bool(
                    ongoing
                    and session_seconds >= activity.LONG_SESSION_SECONDS
                ),
                "also_on_server": also,
                "games": friend_games,
                "games_hint": None if friend_games else roblox_api.BADGE_HINT,
                "games_hint_key": None if friend_games else "badges_cookie",
                "squad_size": (len(also) + 1) if also else 1,
                "squad_label": f"SQUAD x{len(also) + 1}" if also else None,
                "server": server,
                "game_url": (
                    roblox_api.GAME_URL.format(int(place_id)) if place_id else None
                ),
                "join_url": roblox_api.join_link(place_id, instance_id),
                "web_join_url": web_join_url,
                "share_text": share_text(
                    profile.get("name") or profile.get("display_name"),
                    snapshot.get("game"),
                    web_join_url,
                ),
                "profile_url": profile.get("profile_url"),
                "avatar_full": avatars.get("full"),
                "avatar_headshot": avatars.get("headshot"),
                "friends": counts.get("friends"),
                "followers": counts.get("followers"),
                "followings": counts.get("followings"),
                "play_seconds_24h": play,
                "play_text_24h": activity.duration_text(play),
                "play_text_24h_en": activity.duration_en(play),
                "streak_days": activity.streak_days(
                    activity.play_days(events)
                ),
                "sessions": [
                    session_json(item)
                    for item in sorted(
                        activity.sessions(events),
                        key=lambda row: row["start_ts"],
                        reverse=True,
                    )[:10]
                ],
                "history": [
                    event_json(event) for event in reversed(events[-10:])
                ],
            }
        )

    @app.get("/api/stats")
    def api_stats():
        bad = auth_error()
        if bad:
            return bad
        user_id = resolve_user_id()
        if not user_id:
            return jsonify({"error": "user_id is missing"}), 400

        cached_stats = read_peek(("stats", int(user_id)))
        if cached_stats is not None:
            return jsonify(cached_stats)
        settings = db.get_notify_settings(user_id)
        tz = settings["tz_offset"]
        rows = db.get_friends(user_id)
        ids = [row["roblox_id"] for row in rows]
        names = {int(row["roblox_id"]): row["username"] for row in rows}
        events = db.get_events_since(ids, hours=24) if ids else {}
        summary = activity.summarize_day(events, tz_offset=tz)
        long_events = db.get_events_since(ids, hours=24 * 14) if ids else {}
        try:
            avatars = avatars_for(ids) if ids else {}
        except Exception as exc:
            log.warning("Аватары для статистики не получены: %s", exc)
            avatars = {}
        history_events = sum(len(items or []) for items in events.values())
        if ids and history_events == 0:
            # With no events the Activity page can only show zeros.
            log.warning(
                "Активность: за 24 часа нет событий для чата %s "
                "(%s друзей). Проверьте, что фоновый поток checker пишет "
                "status_history и что ROBLOX_COOKIE задан.",
                user_id,
                len(ids),
            )

        games = [
            {
                "game": row["game"],
                "place_id": row.get("place_id"),
                "seconds": row["seconds"],
                "duration": activity.duration_en(row["seconds"]),
                "sessions": row["sessions"],
                "url": (
                    roblox_api.GAME_URL.format(int(row["place_id"]))
                    if row.get("place_id")
                    else None
                ),
                "web_join_url": (
                    roblox_api.web_join_link(row["place_id"])
                    if row.get("place_id")
                    else None
                ),
            }
            for row in summary["top_games"]
        ]

        timeline = []
        for rid, friend_events in events.items():
            for item in activity.sessions(friend_events, tz_offset=tz):
                timeline.append(
                    dict(
                        session_json(item),
                        username=names.get(int(rid)),
                        roblox_id=int(rid),
                    )
                )
        # Newest sessions always come first, also across days.
        timeline.sort(key=lambda item: item.get("start_ts") or "", reverse=True)
        timeline = timeline[:20]

        active = [
            {
                "roblox_id": rid,
                "username": names.get(rid),
                "avatar": avatars.get(rid),
                "seconds": data["seconds"],
                "duration": activity.duration_en(data["seconds"]),
            }
            for rid, data in sorted(
                summary["per_friend"].items(),
                key=lambda pair: pair[1]["seconds"],
                reverse=True,
            )
            if data["seconds"] > 0
        ]

        streaks = []
        for rid, friend_events in long_events.items():
            days = activity.play_days(friend_events, tz)
            streak = activity.streak_days(days, tz_offset=tz)
            if streak <= 0:
                continue
            streaks.append(
                {
                    "roblox_id": int(rid),
                    "username": names.get(int(rid)) or f"ID {rid}",
                    "avatar": avatars.get(int(rid)),
                    "days": streak,
                    "days_text": f"{streak} day" + ("" if streak == 1 else "s"),
                }
            )
        streaks.sort(key=lambda row: (-row["days"], row["username"] or ""))

        switches = []
        for rid, friend_events in events.items():
            info = activity.game_switches(friend_events, tz)
            if info["changes"] <= 0:
                continue
            switches.append(
                {
                    "roblox_id": int(rid),
                    "username": names.get(int(rid)) or f"ID {rid}",
                    "avatar": avatars.get(int(rid)),
                    "count": info["changes"],
                    "sessions": info["sessions"],
                    "games": info["games"],
                }
            )
        switches.sort(key=lambda row: (-row["count"], row["username"] or ""))

        # Squads come from the live status, so the page can show one
        # shared server in Activity too.
        squads = []
        try:
            _, live = live_friends(user_id)
            for group in activity.shared_servers(live)["servers"]:
                item = dict(group)
                item["web_join_url"] = roblox_api.web_join_link(
                    group["place_id"], group["game_instance_id"]
                )
                item["slot_hint"] = server_slot_hint(
                    group.get("playing"), group.get("max_players")
                )
                item["share_text"] = share_text(
                    ", ".join(friend["username"] for friend in group["friends"]),
                    group["game"],
                    item["web_join_url"],
                )
                squads.append(item)
        except Exception as exc:
            # Live status is a bonus here. History must still be shown.
            log.warning("Отряды не получены для чата %s: %s", user_id, exc)

        invite_game = games[0] if games else None
        invite_text = (
            share_text("Your squad", invite_game["game"], invite_game["web_join_url"])
            if invite_game
            else share_text("Your squad", None, None)
        )

        heat = activity.heatmap_days(long_events, tz)

        payload = {
            "user_id": user_id,
            "hours": 24,
            "tz_offset": tz,
            "total_seconds": summary["total_seconds"],
            "total_text": activity.duration_en(summary["total_seconds"]),
            "friends_total": len(rows),
            "friends_active": len(active),
            "sessions_count": len(summary["sessions"]),
            "history_events": history_events,
            "top_games": games,
            "timeline": timeline,
            "active_friends": active,
            "heatmap": {
                "hours": heat["hours"],
                "total": heat["total"],
                "peak_hour": heat["peak_hour"],
                "days": 14,
            },
            "streaks": streaks,
            "squads": squads,
            "switches": switches,
            "invite_text": invite_text,
        }
        return jsonify(read_store(("stats", int(user_id)), payload, 20))

    @app.get("/api/settings")
    def api_settings_get():
        bad = auth_error()
        if bad:
            return bad
        user_id = resolve_user_id()
        if not user_id:
            return jsonify({"error": "user_id is missing"}), 400
        return jsonify(settings_json(user_id))

    @app.post("/api/settings")
    def api_settings_post():
        bad = auth_error()
        if bad:
            return bad
        user_id = resolve_user_id()
        if not user_id:
            return jsonify({"error": "user_id is missing"}), 400
        body = request.get_json(silent=True) or {}

        mode = body.get("watch_mode")
        if mode in ("all", "watch"):
            db.set_watch_mode(user_id, mode)

        start = activity.format_clock(body.get("quiet_start"))
        end = activity.format_clock(body.get("quiet_end"))
        enabled = body.get("quiet_enabled")
        if enabled is not None or start or end:
            if (body.get("quiet_start") and not start) or (
                body.get("quiet_end") and not end
            ):
                return jsonify({"error": "Quiet hours need HH:MM"}), 400
            db.set_quiet_hours(user_id, enabled=enabled, start=start, end=end)

        if body.get("tz_offset") is not None:
            try:
                db.set_timezone(user_id, int(body.get("tz_offset")))
            except (TypeError, ValueError):
                return jsonify({"error": "tz_offset must be a number"}), 400

        if body.get("avatar_alerts") is not None:
            db.set_avatar_alerts(user_id, enabled=body.get("avatar_alerts"))

        if body.get("digest_enabled") is not None or body.get("digest_hour") is not None:
            try:
                hour = (
                    None
                    if body.get("digest_hour") is None
                    else int(body.get("digest_hour"))
                )
            except (TypeError, ValueError):
                return jsonify({"error": "digest_hour must be a number"}), 400
            db.set_digest(
                user_id,
                enabled=body.get("digest_enabled"),
                hour=hour,
            )

        return jsonify(settings_json(user_id))

    @app.post("/api/watch")
    def api_watch():
        bad = auth_error()
        if bad:
            return bad
        user_id = resolve_user_id()
        if not user_id:
            return jsonify({"error": "user_id is missing"}), 400
        body = request.get_json(silent=True) or {}
        raw = body.get("place_id")
        try:
            place_id = int(raw)
        except (TypeError, ValueError):
            return jsonify({"error": "place_id is missing"}), 400
        if body.get("remove"):
            db.remove_watch_game(user_id, place_id)
        else:
            name = body.get("name") or db.game_name(place_id)
            db.add_watch_game(user_id, place_id, name)
        read_drop("friends", "stats", "place_watch")
        audit("watch_game", {"place_id": place_id, "remove": bool(body.get("remove"))})
        return jsonify(settings_json(user_id))

    @app.get("/api/me")
    def api_me():
        bad = auth_error()
        if bad:
            return bad
        user_id = resolve_user_id()
        if not user_id:
            return jsonify({"error": "user_id is missing"}), 400
        user = telegram_user() or {}
        return jsonify(
            {
                "user_id": user_id,
                "is_admin": is_admin(user_id),
                "username": user.get("username"),
                "first_name": user.get("first_name"),
            }
        )

    @app.get("/api/admin")
    def api_admin():
        bad = admin_error()
        if bad:
            return bad
        users = db.admin_users()
        counts = db.count_targets()
        total_friends = sum(len(user["friends"]) for user in users)
        total_games = sum(len(user["watch_games"]) for user in users)
        # The feed of clicks. An optional chat id narrows it to one user.
        feed_user = None
        raw_user = (request.args.get("user") or "").strip()
        if raw_user.isdigit():
            feed_user = int(raw_user)
        try:
            events = db.get_audit_events(limit=80, user_id=feed_user)
        except Exception as exc:
            log.warning("Admin audit feed failed: %s", database.safe_reason(exc))
            events = []
        try:
            reports = db.get_reports(limit=20)
        except Exception as exc:
            log.warning("Admin reports failed: %s", database.safe_reason(exc))
            reports = []
        return jsonify(
            {
                "stats": {
                    "users": db.count_users(),
                    "friends": total_friends,
                    "tracked_targets": total_friends + total_games,
                    "watch_games": total_games,
                    "place_watchers": counts.get("place_watchers", 0),
                },
                "users": users,
                "events": events,
                "feed_user": feed_user,
                "reports": reports,
                "worker": db.get_worker_status(),
                "limits": {"friends": friend_limit, "watch": watch_limit},
            }
        )

    @app.post("/api/admin/audit/delete")
    def api_admin_audit_delete():
        """Delete audit rows only. Friends, games and reports stay."""
        bad = admin_error()
        if bad:
            return bad
        body = request.get_json(silent=True) or {}
        event_id = body.get("id")
        user_id = body.get("user_id")
        all_events = bool(body.get("all"))
        if event_id is None and user_id is None and not all_events:
            return jsonify({"error": "id, user_id or all is missing"}), 400
        try:
            if event_id is not None:
                deleted = db.delete_audit_events(event_id=int(event_id))
            elif user_id is not None:
                deleted = db.delete_audit_events(user_id=int(user_id))
            else:
                deleted = db.delete_audit_events(all_events=True)
        except Exception as exc:
            log.warning("Audit delete failed: %s", database.safe_reason(exc))
            return jsonify({"error": "the log was not deleted"}), 500
        audit(
            "audit_clear",
            {
                "id": event_id,
                "user_id": user_id,
                "all": all_events,
                "deleted": deleted,
            },
        )
        return jsonify({"ok": True, "deleted": deleted})

    @app.post("/api/audit")
    def api_audit():
        """A click or a screen of the Mini App, written into audit_events."""
        bad = auth_error()
        if bad:
            return bad
        body = request.get_json(silent=True) or {}
        action = str(body.get("action") or "").strip()
        if not action:
            return jsonify({"error": "action is missing"}), 400
        meta = body.get("meta")
        audit(action[:80], meta if isinstance(meta, dict) else {"value": str(meta or "")})
        return jsonify({"ok": True})

    @app.post("/api/report")
    def api_report():
        """Complaint book: save the text and forward it to the owner."""
        bad = auth_error()
        if bad:
            return bad
        user_id = resolve_user_id()
        if not user_id:
            return jsonify({"error": "user_id is missing"}), 400
        body = request.get_json(silent=True) or {}
        text = str(body.get("text") or "").strip()
        if not text:
            return jsonify({"error": "text is missing"}), 400
        if len(text) > 4000:
            return jsonify({"error": "text is too long"}), 400
        screen = str(body.get("screen") or "")[:200] or None
        page = str(body.get("page") or "")[:300] or None
        user = telegram_user() or {}
        username = user.get("username")
        try:
            report_id = db.add_report(user_id, username, text, screen, page)
        except Exception as exc:
            log.warning("Report save failed: %s", database.safe_reason(exc))
            return jsonify({"error": "the report was not saved"}), 500
        lines = [
            "📝 Жалоба из Mini App",
            f"chat: {user_id}",
            f"username: @{username}" if username else "username: —",
            f"screen: {screen or '—'}",
            f"page: {page or '—'}",
            "text:",
            text,
        ]
        sent = notify_owner("\n".join(lines))
        audit("report", {"report_id": report_id, "sent": sent, "screen": screen})
        return jsonify({"ok": True, "id": report_id, "forwarded": sent})

    @app.get("/bug")
    def bug_page():
        """The same Mini App page, opened on the complaint form."""
        return send_from_directory(WEBAPP_DIR, "index.html")

    @app.get("/api/servers")
    def api_servers():
        bad = auth_error()
        if bad:
            return bad
        try:
            place_id = int(request.args.get("place_id") or 0)
        except (TypeError, ValueError):
            place_id = 0
        if not place_id:
            return jsonify({"error": "place_id is missing"}), 400
        audit("servers_lookup", {"place_id": place_id, "sort": request.args.get("sort")})
        order = "Desc" if (request.args.get("sort") or "").lower().startswith("desc") else "Asc"
        try:
            limit = int(request.args.get("limit") or 12)
        except (TypeError, ValueError):
            limit = 12
        limit = max(1, min(50, limit))
        mode = (request.args.get("filter") or "free").strip().lower()
        if mode not in ("free", "empty", "almost"):
            mode = "free"
        # The cursor keeps the Roblox page and our offset inside that page,
        # so a 12-card slice never drops the rest of the page.
        page_cursor = None
        offset = 0
        raw_cursor = (request.args.get("cursor") or "").strip()
        if raw_cursor:
            try:
                packed = base64.urlsafe_b64decode(raw_cursor + "===").decode()
                saved = json.loads(packed)
                page_cursor = saved[0] or None
                offset = max(0, int(saved[1] or 0))
            except Exception:
                page_cursor, offset = None, 0
        try:
            place = api.get_place_details(place_id)
        except roblox_api.RobloxAPIError as exc:
            log.warning("Place details failed for %s: %s", place_id, exc)
            place = None
        except Exception as exc:
            log.warning("Place details failed for %s: %s", place_id, exc)
            place = None
        try:
            page, next_page, fetched_at = api.get_server_page(
                place_id, sort_order=order, cursor=page_cursor, mode=mode
            )
        except Exception as exc:
            log.warning("Server list failed for %s: %s", place_id, exc)
            page, next_page, fetched_at = [], None, None
        age_seconds = None
        if fetched_at:
            age_seconds = max(0, int(time.time() - float(fetched_at)))
        chunk = page[offset:offset + limit]
        next_offset = offset + len(chunk)
        next_cursor = None
        if next_offset < len(page):
            next_cursor = _pack_cursor(page_cursor, next_offset)
        elif next_page:
            next_cursor = _pack_cursor(next_page, 0)
        for server in chunk:
            server["slot_hint"] = server_slot_hint(
                server.get("playing"), server.get("max_players")
            )
        return jsonify(
            {
                "place_id": place_id,
                "sort": order.lower(),
                "filter": mode,
                "name": (place or {}).get("name"),
                "max_players": (place or {}).get("max_players"),
                "servers": chunk,
                "returned": len(chunk),
                "next_cursor": next_cursor,
                # fetched_at is the time of the Roblox answer, not of this
                # request. list_ok is False on a Roblox API error, so the
                # screen can tell "no servers" from "API failed".
                "fetched_at": int(fetched_at) if fetched_at else None,
                "age_seconds": age_seconds,
                "cache_seconds": roblox_api.SERVER_CACHE_SECONDS,
                "stale": bool(
                    age_seconds is not None
                    and age_seconds > roblox_api.SERVER_CACHE_SECONDS
                ),
                "list_ok": fetched_at is not None,
            }
        )

    @app.get("/api/games-search")
    def api_games_search():
        """Roblox games for a genre or a description in Russian or English."""
        bad = auth_error()
        if bad:
            return bad
        text = (request.args.get("q") or "").strip()
        if not text:
            return jsonify({"error": "q is missing"}), 400
        audit("games_search", {"q": text[:80]})
        try:
            limit = int(request.args.get("limit") or 12)
        except (TypeError, ValueError):
            limit = 12
        limit = max(1, min(30, limit))
        try:
            found = api.search_games(text, limit=limit)
        except Exception as exc:
            log.warning("Game search failed for %r: %s", text, database.safe_reason(exc))
            return jsonify({"error": "Roblox search is not available now"}), 502
        games = []
        for game in found.get("games") or []:
            item = dict(game)
            item["join_url"] = roblox_api.join_link(item.get("place_id"))
            item["web_join_url"] = roblox_api.web_join_link(item.get("place_id"))
            games.append(item)
        if not games:
            log.warning(
                "Game search empty for %r (mapped %r, list_ok %s, reason %s)",
                text[:60],
                (found.get("query") or "")[:60],
                found.get("ok"),
                found.get("reason") or "no rows",
            )
        return jsonify(
            {
                "query": found.get("query") or "",
                "input": text,
                "games": games,
                "returned": len(games),
                # False on a Roblox API error, so "nothing found" stays clear.
                "list_ok": bool(found.get("ok")),
                "fallback": bool(found.get("fallback")),
                "reason": found.get("reason") or "",
            }
        )

    @app.get("/api/version")
    def api_version():
        """Small build stamp for the soft deploy update check."""
        return jsonify({"version": app_version})

    @app.post("/api/invite")
    def api_invite():
        bad = auth_error()
        if bad:
            return bad
        body = request.get_json(silent=True) or {}
        place_id, instance_id = parse_link_place(
            body.get("link") or body.get("url") or ""
        )
        if place_id is None:
            place_id, instance_id = parse_link_place(body.get("place_id"))
        if instance_id is None and body.get("game_instance_id"):
            instance_id = str(body.get("game_instance_id")).strip()
        if not place_id:
            return jsonify({"error": "place_id is missing"}), 400
        name = body.get("name") or db.game_name(place_id)
        if not name:
            details = api.get_place_details(place_id) or {}
            name = details.get("name")
        web_url = roblox_api.web_join_link(place_id, instance_id)
        return jsonify(
            {
                "place_id": int(place_id),
                "game_instance_id": instance_id,
                "name": name,
                "join_url": roblox_api.join_link(place_id, instance_id),
                "web_join_url": web_url,
                "share_text": share_text(name or "Roblox", name, web_url),
            }
        )

    @app.get("/api/place-watch")
    def api_place_watch_get():
        bad = auth_error()
        if bad:
            return bad
        user_id = resolve_user_id()
        if not user_id:
            return jsonify({"error": "user_id is missing"}), 400
        return jsonify(place_watch_json(user_id))

    @app.post("/api/place-watch")
    def api_place_watch_post():
        bad = auth_error()
        if bad:
            return bad
        user_id = resolve_user_id()
        if not user_id:
            return jsonify({"error": "user_id is missing"}), 400
        body = request.get_json(silent=True) or {}
        place_id, _ = parse_link_place(body.get("place_id"))
        if not place_id:
            return jsonify({"error": "place_id is missing"}), 400
        if body.get("remove"):
            db.remove_place_watcher(user_id, place_id)
            read_drop("place_watch")
            audit("place_watch", {"place_id": place_id, "remove": True})
            return jsonify(place_watch_json(user_id))
        details = {}
        try:
            details = api.get_place_details(place_id) or {}
        except roblox_api.RobloxAPIError as exc:
            log.warning("Place details failed for %s: %s", place_id, exc)
        db.add_place_watcher(
            user_id, place_id, details.get("name"), details.get("updated")
        )
        if details.get("name"):
            db.remember_game(place_id, details.get("name"))
        # Base snapshot for the diff of the background check.
        snapshot = None
        try:
            snapshot = api.get_place_update_snapshot(place_id)
        except Exception as exc:
            log.warning("Place snapshot failed for %s: %s", place_id, exc)
        if not snapshot and details:
            snapshot = {
                "universe_id": details.get("universe_id"),
                "name": details.get("name"),
                "description": "",
                "updated": details.get("updated"),
                "badges": [],
            }
        if snapshot:
            db.save_place_snapshot(place_id, snapshot)
        read_drop("place_watch")
        audit("place_watch", {"place_id": place_id, "remove": False})
        return jsonify(place_watch_json(user_id))

    @app.get("/api/my-games")
    def api_my_games():
        """Favorite and created games of the linked account, plus friend games."""
        bad = auth_error()
        if bad:
            return bad
        user_id = resolve_user_id()
        if not user_id:
            return jsonify({"error": "user_id is missing"}), 400
        settings = db.get_notify_settings(user_id)
        roblox_id = settings.get("roblox_user_id")
        friends = []
        seen = set()
        for row in db.get_friends(user_id):
            place_id = row.get("last_place_id")
            if not place_id or (row.get("last_status") or "") != "in_game":
                continue
            try:
                place_id = int(place_id)
            except (TypeError, ValueError):
                continue
            if place_id in seen:
                continue
            seen.add(place_id)
            friends.append(
                {
                    "place_id": place_id,
                    "name": row.get("last_game") or f"place {place_id}",
                    "playing": row.get("last_playing"),
                }
            )
        payload = {
            "user_id": user_id,
            "roblox_user_id": roblox_id,
            "roblox_name": settings.get("roblox_name"),
            "favorites": [],
            "created": [],
            "recent": [],
            "recent_status": "no_cookie",
            "has_cookie": bool(getattr(api, "cookie", None)),
            "friends": friends,
            "mine": [],
            "cached": False,
        }
        try:
            payload["mine"] = my_recent_games(user_id)
        except Exception as exc:
            log.warning(
                "Не могу прочитать игры чата %s: %s",
                user_id,
                database.safe_reason(exc),
            )
        if not roblox_id:
            return jsonify(payload)
        cached = my_games_cache.get(int(roblox_id))
        if cached and time.time() - cached[0] < my_games_ttl:
            games = cached[1]
            payload["cached"] = True
        else:
            try:
                games = api.get_user_games(int(roblox_id))
            except Exception as exc:
                log.warning("User games failed for %s: %s", roblox_id, exc)
                games = {
                    "favorites": [],
                    "created": [],
                    "recent": [],
                    "recent_status": "error",
                }
            if isinstance(games, list):
                games = {"recent": games, "recent_status": "ok"}
            elif not isinstance(games, dict):
                games = {}
            my_games_cache[int(roblox_id)] = (time.time(), games)
        # The same place can be a favorite, a created game and a recent one.
        seen = set()
        for key in ("recent", "favorites", "created"):
            items = []
            for item in unwrap_items(games.get(key)):
                if not isinstance(item, dict):
                    continue
                try:
                    pid = int(item.get("place_id") or 0)
                except (TypeError, ValueError):
                    continue
                if not pid or pid in seen:
                    continue
                seen.add(pid)
                items.append(
                    {
                        "place_id": pid,
                        "universe_id": item.get("universe_id"),
                        "name": item.get("name") or f"place {pid}",
                        "playing": item.get("playing"),
                    }
                )
            payload[key] = items
        payload["recent_status"] = games.get("recent_status") or (
            "ok" if payload["recent"] else "no_cookie"
        )
        if payload["recent_status"] not in (
            "ok", "no_cookie", "auth_denied", "empty", "error"
        ):
            payload["recent_status"] = "error"
        # The account history comes from the recent games of that account.
        for item in payload["recent"][:10]:
            remember_my_game(
                user_id,
                item.get("place_id"),
                item.get("name"),
                item.get("universe_id"),
            )
        payload["mine"] = my_recent_games(user_id)
        return jsonify(payload)

    @app.post("/api/link")
    def api_link():
        """Save the own Roblox id or name of this chat."""
        bad = auth_error()
        if bad:
            return bad
        user_id = resolve_user_id()
        if not user_id:
            return jsonify({"error": "user_id is missing"}), 400
        body = request.get_json(silent=True) or {}
        raw = str(body.get("roblox") or body.get("roblox_id") or body.get("name") or "").strip()
        if body.get("remove") or not raw:
            db.set_roblox_link(user_id, None, None)
            try:
                db.clear_user_games(user_id)
            except Exception as exc:
                log.warning(
                    "Не могу очистить игры чата %s: %s",
                    user_id,
                    database.safe_reason(exc),
                )
            return jsonify(settings_json(user_id))
        try:
            user = api.resolve_user(raw)
        except roblox_api.RobloxAPIError as exc:
            return jsonify({"error": f"Roblox user not found: {exc}"}), 404
        except Exception as exc:
            log.warning("Roblox link failed: %s", exc)
            return jsonify({"error": "Roblox is not reachable now"}), 502
        db.set_roblox_link(
            user_id, user["id"], user.get("displayName") or user.get("name")
        )
        read_drop("friends", "stats", "place_watch")
        audit("link_account", {"roblox_id": user["id"], "username": user.get("name")})
        # Another account means another game history.
        try:
            db.clear_user_games(user_id)
        except Exception as exc:
            log.warning(
                "Не могу очистить игры чата %s: %s",
                user_id,
                database.safe_reason(exc),
            )
        return jsonify(settings_json(user_id))

    @app.get("/api/updates")
    def api_updates():
        """Game update events of this chat for the Activity feed."""
        bad = auth_error()
        if bad:
            return bad
        user_id = resolve_user_id()
        if not user_id:
            return jsonify({"error": "user_id is missing"}), 400
        items = []
        for row in db.get_place_events(user_id, limit=20):
            place_id = int(row["place_id"])
            items.append(
                {
                    "place_id": place_id,
                    "name": row.get("name") or f"place {place_id}",
                    "summary": row.get("summary"),
                    "details": row.get("details"),
                    "created_at": row.get("created_at"),
                    "join_url": roblox_api.join_link(place_id),
                    "web_join_url": roblox_api.web_join_link(place_id),
                }
            )
        return jsonify({"user_id": user_id, "events": items})

    @app.get("/api/backup")
    def api_backup():
        if not backup_allowed():
            return jsonify({"error": "backup is disabled or the token is wrong"}), 403
        data = db.export_state()
        resp = jsonify(data)
        resp.headers["Content-Disposition"] = (
            'attachment; filename="tracker-backup.json"'
        )
        return resp

    @app.post("/api/restore")
    def api_restore():
        if not backup_allowed():
            return jsonify({"error": "backup is disabled or the token is wrong"}), 403
        body = request.get_json(silent=True) or {}
        try:
            written = db.import_state(body)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({"ok": True, "written": written})

    return app


def server_port(default=8000):
    """Port from the environment: PORT (hosting), then WEBAPP_PORT."""
    for name in ("PORT", "WEBAPP_PORT"):
        raw = os.getenv(name, "").strip()
        if raw.isdigit():
            return int(raw)
    return default


def start_web_server(db, api, port=None, host=None, bot_token=None):
    """Start the Mini App server in a daemon thread."""
    port = port or server_port()
    host = host or os.getenv("WEBAPP_HOST", "0.0.0.0")
    token = (bot_token or os.getenv("BOT_TOKEN", "")).strip() or None
    app = create_app(db, api, bot_token=token)

    def run():
        try:
            app.run(host=host, port=port, debug=False, use_reloader=False, threaded=True)
        except Exception as exc:
            log.exception("Сервер Mini App остановился")
            print(
                "STARTUP FAILED: Mini App server on %s:%s stopped: %r. "
                "/health is down, so the hosting health check will fail."
                % (host, port, exc),
                flush=True,
            )

    thread = threading.Thread(target=run, name="mini-app", daemon=True)
    thread.start()
    print(
        "STARTUP: Mini App server on http://%s:%s, /health, polling runs on its own"
        % (host, port),
        flush=True,
    )
    log.info("Сервер Mini App: http://%s:%s (папка webapp/)", host, port)
    return thread
