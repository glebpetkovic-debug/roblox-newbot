"""Flask server for the Telegram Mini App.

It serves the static files from webapp/ and two JSON endpoints:

  GET /api/friends?user_id=...     list of tracked players
  GET /api/friend/<roblox_id>      full card of one player

The bot starts this server in a background thread.
"""

import logging
import mimetypes
import os
import threading

from flask import Flask, jsonify, request, send_from_directory

import activity
import roblox_api

log = logging.getLogger("tracker.webapp")

WEBAPP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "webapp")

STATUS_LABELS = {
    "online": "В сети",
    "in_game": "В игре",
    "offline": "Офлайн",
    "studio": "Roblox Studio",
    "hidden": "Статус скрыт",
    "unknown": "Статус недоступен",
}

AVATAR_CACHE = {}
CACHE_SIZE = 500

# Some systems do not know these extensions, and a browser refuses a
# stylesheet or a script that comes with the wrong type.
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("image/svg+xml", ".svg")

API_PREFIX = "/api/"


def status_label(status):
    return STATUS_LABELS.get(status or "", STATUS_LABELS["unknown"])


def friend_json(row, snapshot, avatar=None):
    snapshot = snapshot or {}
    rid = int(row["roblox_id"])
    return {
        "roblox_id": rid,
        "username": row.get("username"),
        "display_name": row.get("username"),
        "status": snapshot.get("status") or "unknown",
        "status_label": status_label(snapshot.get("status")),
        "game": snapshot.get("game"),
        "place_id": snapshot.get("place_id"),
        "playing": snapshot.get("playing"),
        "avatar": avatar,
        "profile_url": roblox_api.PROFILE_URL.format(rid),
        "game_url": (
            roblox_api.GAME_URL.format(int(snapshot["place_id"]))
            if snapshot.get("place_id")
            else None
        ),
    }


def event_json(event):
    return {
        "status": event.get("status"),
        "status_label": status_label(event.get("status")),
        "game": event.get("game_name"),
        "place_id": event.get("place_id"),
        "at": activity.format_time(event.get("timestamp")),
        "timestamp": event.get("timestamp"),
    }


def create_app(db, api):
    app = Flask(__name__, static_folder=WEBAPP_DIR, static_url_path="/static")
    app.config["JSON_AS_ASCII"] = False
    # Russian text must stay readable in the JSON, not \uXXXX.
    try:
        app.json.ensure_ascii = False
    except AttributeError:  # Flask < 2.2
        pass

    @app.after_request
    def add_headers(response):
        # The Mini App runs inside Telegram, on another origin.
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "GET, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type"
        ctype = response.headers.get("Content-Type", "")
        if ctype.startswith(("text/", "application/javascript")) and "charset" not in ctype:
            response.headers["Content-Type"] = ctype + "; charset=utf-8"
        if ctype.startswith("text/html"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(404)
    @app.errorhandler(500)
    def handle_error(exc):
        code = getattr(exc, "code", 500) or 500
        if request.path.startswith(API_PREFIX):
            return jsonify({"error": f"Ошибка сервера ({code})"}), code
        return exc

    def resolve_user_id():
        raw = request.args.get("user_id")
        if raw and str(raw).strip().isdigit():
            return int(raw)
        rows = db.all_friends()
        return rows[0]["user_id"] if rows else None

    def avatars_for(ids):
        missing = [rid for rid in ids if rid not in AVATAR_CACHE]
        if missing:
            urls = api.get_thumbnails(
                missing, kind="avatar-headshot", size=roblox_api.THUMBNAIL_SIZE
            )
            for rid in missing:
                AVATAR_CACHE[rid] = urls.get(rid)
            while len(AVATAR_CACHE) > CACHE_SIZE:
                AVATAR_CACHE.pop(next(iter(AVATAR_CACHE)))
        return {rid: AVATAR_CACHE.get(rid) for rid in ids}

    @app.get("/")
    def index():
        return send_from_directory(WEBAPP_DIR, "index.html")

    @app.get("/health")
    def health():
        return jsonify({"ok": True, "service": "roblox-friends-tracker"})

    @app.get("/api/friends")
    def api_friends():
        user_id = resolve_user_id()
        if not user_id:
            return jsonify({"error": "user_id не указан"}), 400

        rows = db.get_friends(user_id)
        ids = [row["roblox_id"] for row in rows]
        statuses = {}
        if ids:
            try:
                statuses = api.get_statuses(ids)
            except roblox_api.RobloxAPIError as exc:
                log.warning("Statuses failed: %s", exc)
        avatars = avatars_for(ids)
        friends = [
            friend_json(
                row,
                statuses.get(row["roblox_id"])
                or {
                    "status": row.get("last_status") or "unknown",
                    "game": row.get("last_game"),
                    "place_id": row.get("last_place_id"),
                },
                avatars.get(row["roblox_id"]),
            )
            for row in rows
        ]
        return jsonify({"user_id": user_id, "friends": friends})

    @app.get("/api/friend/<int:roblox_id>")
    def api_friend(roblox_id):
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
                jsonify({"error": f"Не удалось получить профиль Roblox: {exc}"}),
                502,
            )

        events = db.get_history(roblox_id, hours=24, newest_first=False)
        events = events[-50:]
        play = activity.play_seconds(events)
        avatars = profile.get("avatars") or {}
        counts = profile.get("counts") or {}
        wearing = profile.get("wearing") or {}
        badges = profile.get("badges") or []
        badges_hint = None
        if not badges:
            badges_hint = (
                roblox_api.BADGE_HINT
                if not getattr(api, "cookie", None)
                else "Значки Roblox сейчас недоступны."
            )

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
                "wearing": wearing.get("items") or [],
                "badges": badges,
                "badges_hint": badges_hint,
                "game": snapshot.get("game"),
                "place_id": snapshot.get("place_id"),
                "playing": snapshot.get("playing"),
                "game_url": (
                    roblox_api.GAME_URL.format(int(snapshot["place_id"]))
                    if snapshot.get("place_id")
                    else None
                ),
                "profile_url": profile.get("profile_url"),
                "avatar_full": avatars.get("full"),
                "avatar_headshot": avatars.get("headshot"),
                "friends": counts.get("friends"),
                "followers": counts.get("followers"),
                "followings": counts.get("followings"),
                "play_seconds_24h": play,
                "play_text_24h": activity.duration_text(play),
                "history": [event_json(event) for event in reversed(events[-10:])],
            }
        )

    return app


def server_port(default=8000):
    """Port from the environment: PORT (hosting), then WEBAPP_PORT."""
    for name in ("PORT", "WEBAPP_PORT"):
        raw = os.getenv(name, "").strip()
        if raw.isdigit():
            return int(raw)
    return default


def start_web_server(db, api, port=None, host=None):
    """Start the Mini App server in a daemon thread."""
    port = port or server_port()
    host = host or os.getenv("WEBAPP_HOST", "0.0.0.0")
    app = create_app(db, api)

    def run():
        try:
            app.run(host=host, port=port, debug=False, use_reloader=False, threaded=True)
        except Exception:
            log.exception("Сервер Mini App остановился")

    thread = threading.Thread(target=run, name="mini-app", daemon=True)
    thread.start()
    log.info("Сервер Mini App: http://%s:%s (папка webapp/)", host, port)
    return thread
