"""Flask server for the Telegram Mini App.

It serves the static files from webapp/ and JSON endpoints:

  GET  /                     the Mini App page
  GET  /health               200 for UptimeRobot
  GET  /api/friends          list of tracked players
  GET  /api/friend/<id>      full card of one player
  GET  /api/stats            today's timeline and top games
  GET  /api/settings         watch mode and quiet hours
  POST /api/settings         change the watch mode or the quiet hours
  POST /api/watch            add or remove a game from the watchlist

Every /api/ call takes the chat id from the Telegram initData when it is
valid, then from the user_id query parameter, then from the first chat.
The bot starts this server in a background thread.
"""

import hashlib
import hmac
import json
import logging
import mimetypes
import os
import threading
import time
from urllib.parse import parse_qsl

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
mimetypes.add_type("application/json", ".json")

API_PREFIX = "/api/"
# Telegram signs initData for 24 hours; older data is not trusted.
INIT_DATA_MAX_AGE = 24 * 60 * 60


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
        pairs = dict(parse_qsl(init_data, keep_blank_values=True))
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


def friend_json(row, snapshot, avatar=None):
    snapshot = snapshot or {}
    rid = int(row["roblox_id"])
    place_id = snapshot.get("place_id") or row.get("last_place_id")
    instance_id = snapshot.get("game_instance_id") or row.get("last_game_instance_id")
    return {
        "roblox_id": rid,
        "username": row.get("username"),
        "display_name": row.get("username"),
        "status": snapshot.get("status") or "unknown",
        "status_label": status_label(snapshot.get("status")),
        "game": snapshot.get("game") or row.get("last_game"),
        "place_id": place_id,
        "game_instance_id": instance_id,
        "playing": snapshot.get("playing"),
        "avatar": avatar,
        "profile_url": roblox_api.PROFILE_URL.format(rid),
        "game_url": (
            roblox_api.GAME_URL.format(int(place_id)) if place_id else None
        ),
        "join_url": roblox_api.join_link(place_id, instance_id),
        "web_join_url": roblox_api.web_join_link(place_id, instance_id),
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


def session_json(item):
    return {
        "game": item.get("game"),
        "place_id": item.get("place_id"),
        "start": item.get("start"),
        "end": item.get("end"),
        "seconds": item.get("seconds"),
        "duration": activity.duration_en(item.get("seconds")),
        "ongoing": bool(item.get("ongoing")),
    }


def create_app(db, api, bot_token=None, init_data_check=True):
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
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = (
            "Content-Type, X-Telegram-Init-Data"
        )
        ctype = response.headers.get("Content-Type", "")
        if ctype.startswith(("text/", "application/javascript")) and "charset" not in ctype:
            response.headers["Content-Type"] = ctype + "; charset=utf-8"
        if ctype.startswith("text/html"):
            response.headers["Cache-Control"] = "no-store"
        elif request.path.startswith("/static/"):
            response.headers["Cache-Control"] = "public, max-age=300"
        return response

    @app.errorhandler(404)
    @app.errorhandler(500)
    def handle_error(exc):
        code = getattr(exc, "code", 500) or 500
        if request.path.startswith(API_PREFIX):
            return jsonify({"error": f"Ошибка сервера ({code})"}), code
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
        if not init_data_check or not bot_token:
            return None
        return check_init_data(init_data_from_request(), bot_token)

    def resolve_user_id(required=False):
        """Chat id: initData, then query, then the first known chat."""
        user = telegram_user()
        if user:
            return int(user["id"])
        raw = request.args.get("user_id")
        if not raw and request.method == "POST":
            body = request.get_json(silent=True) or {}
            raw = body.get("user_id")
        if raw and str(raw).strip().isdigit():
            return int(raw)
        rows = db.all_friends()
        return rows[0]["user_id"] if rows else None

    def signed_bad_request():
        """initData was sent but is not valid: say so, do not leak."""
        if init_data_from_request() and init_data_check and bot_token:
            if telegram_user() is None:
                return jsonify({"error": "initData не прошёл проверку"}), 401
        return None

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

    def settings_json(user_id):
        settings = db.get_notify_settings(user_id)
        return {
            "user_id": user_id,
            "watch_mode": settings["watch_mode"],
            "quiet_enabled": bool(settings["quiet_enabled"]),
            "quiet_start": settings["quiet_start"],
            "quiet_end": settings["quiet_end"],
            "quiet_now": bool(settings["quiet_enabled"])
            and activity.in_quiet_hours(settings["quiet_start"], settings["quiet_end"]),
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
        return jsonify({"ok": True, "service": "roblox-friends-tracker"})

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
        bad = signed_bad_request()
        if bad:
            return bad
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
        for row in rows:
            snapshot = statuses.get(row["roblox_id"]) or {}
            if snapshot.get("status") == "in_game" and snapshot.get("place_id"):
                db.remember_game(snapshot.get("place_id"), snapshot.get("game"))
        friends = [
            friend_json(
                row,
                statuses.get(row["roblox_id"])
                or {
                    "status": row.get("last_status") or "unknown",
                    "game": row.get("last_game"),
                    "place_id": row.get("last_place_id"),
                    "game_instance_id": row.get("last_game_instance_id"),
                },
                avatars.get(row["roblox_id"]),
            )
            for row in rows
        ]
        return jsonify({"user_id": user_id, "friends": friends})

    @app.get("/api/friend/<int:roblox_id>")
    def api_friend(roblox_id):
        bad = signed_bad_request()
        if bad:
            return bad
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

        place_id = snapshot.get("place_id")
        instance_id = snapshot.get("game_instance_id")
        if place_id and snapshot.get("status") == "in_game":
            db.remember_game(place_id, snapshot.get("game"))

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
                "place_id": place_id,
                "game_instance_id": instance_id,
                "playing": snapshot.get("playing"),
                "game_url": (
                    roblox_api.GAME_URL.format(int(place_id)) if place_id else None
                ),
                "join_url": roblox_api.join_link(place_id, instance_id),
                "web_join_url": roblox_api.web_join_link(place_id, instance_id),
                "profile_url": profile.get("profile_url"),
                "avatar_full": avatars.get("full"),
                "avatar_headshot": avatars.get("headshot"),
                "friends": counts.get("friends"),
                "followers": counts.get("followers"),
                "followings": counts.get("followings"),
                "play_seconds_24h": play,
                "play_text_24h": activity.duration_text(play),
                "play_text_24h_en": activity.duration_en(play),
                "sessions": [
                    session_json(item)
                    for item in activity.sessions(events)[-10:][::-1]
                ],
                "history": [event_json(event) for event in reversed(events[-10:])],
            }
        )

    @app.get("/api/stats")
    def api_stats():
        bad = signed_bad_request()
        if bad:
            return bad
        user_id = resolve_user_id()
        if not user_id:
            return jsonify({"error": "user_id не указан"}), 400

        rows = db.get_friends(user_id)
        ids = [row["roblox_id"] for row in rows]
        names = {int(row["roblox_id"]): row["username"] for row in rows}
        events = db.get_events_since(ids, hours=24) if ids else {}
        summary = activity.summarize_day(events)
        avatars = avatars_for(ids) if ids else {}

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
            }
            for row in summary["top_games"]
        ]

        timeline = []
        for rid, friend_events in events.items():
            for item in activity.sessions(friend_events):
                timeline.append(
                    dict(
                        session_json(item),
                        username=names.get(int(rid)),
                        roblox_id=int(rid),
                    )
                )
        timeline.sort(key=lambda item: item.get("start") or "", reverse=True)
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

        return jsonify(
            {
                "user_id": user_id,
                "hours": 24,
                "total_seconds": summary["total_seconds"],
                "total_text": activity.duration_en(summary["total_seconds"]),
                "friends_total": len(rows),
                "friends_active": len(active),
                "sessions_count": len(summary["sessions"]),
                "top_games": games,
                "timeline": timeline,
                "active_friends": active,
            }
        )

    @app.get("/api/settings")
    def api_settings_get():
        bad = signed_bad_request()
        if bad:
            return bad
        user_id = resolve_user_id()
        if not user_id:
            return jsonify({"error": "user_id не указан"}), 400
        return jsonify(settings_json(user_id))

    @app.post("/api/settings")
    def api_settings_post():
        bad = signed_bad_request()
        if bad:
            return bad
        user_id = resolve_user_id()
        if not user_id:
            return jsonify({"error": "user_id не указан"}), 400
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
                return jsonify({"error": "Время тихих часов: ЧЧ:ММ"}), 400
            db.set_quiet_hours(user_id, enabled=enabled, start=start, end=end)

        return jsonify(settings_json(user_id))

    @app.post("/api/watch")
    def api_watch():
        bad = signed_bad_request()
        if bad:
            return bad
        user_id = resolve_user_id()
        if not user_id:
            return jsonify({"error": "user_id не указан"}), 400
        body = request.get_json(silent=True) or {}
        raw = body.get("place_id")
        try:
            place_id = int(raw)
        except (TypeError, ValueError):
            return jsonify({"error": "place_id не указан"}), 400
        if body.get("remove"):
            db.remove_watch_game(user_id, place_id)
        else:
            name = body.get("name") or db.game_name(place_id)
            db.add_watch_game(user_id, place_id, name)
        return jsonify(settings_json(user_id))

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
        except Exception:
            log.exception("Сервер Mini App остановился")

    thread = threading.Thread(target=run, name="mini-app", daemon=True)
    thread.start()
    log.info("Сервер Mini App: http://%s:%s (папка webapp/)", host, port)
    return thread
