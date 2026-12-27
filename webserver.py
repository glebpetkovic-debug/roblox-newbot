"""Flask server for the Telegram Mini App.

It serves the static files from webapp/ and JSON endpoints:

  GET  /                     the Mini App page
  GET  /health               200 for UptimeRobot
  GET  /api/friends          list of tracked players
  GET  /api/friend/<id>      full card of one player
  GET  /api/stats            timeline, top games, heatmap and streaks
  GET  /api/radar            friends on the same server and in the same game
  GET  /api/settings         watch mode, quiet hours, timezone, digest
  POST /api/settings         change the settings
  POST /api/watch            add or remove a game from the watchlist
  GET  /api/backup           JSON backup (X-Backup-Token)
  POST /api/restore          JSON restore (X-Backup-Token)

Auth: every /api/ call needs a valid Telegram initData (HMAC-SHA256 with
the bot token). The chat id comes only from that signed data. A loose
mode for local work exists only when ALLOW_INSECURE_DEV=1 is set.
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
    "online": "Online",
    "in_game": "In game",
    "offline": "Offline",
    "studio": "Roblox Studio",
    "hidden": "Status hidden",
    "unknown": "Status unknown",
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


def share_text(username, game, web_join_url=None):
    """Text for 'Invite to party / Share server'."""
    name = username or "A friend"
    title = game or "a game"
    lines = [f"🎮 {name} is playing {title} on Roblox now."]
    if web_join_url:
        lines.append(f"Join: {web_join_url}")
    lines.append("Sent from Roblox Friends Tracker.")
    return "\n".join(lines)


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
    app.config["JSON_AS_ASCII"] = False
    # Russian text must stay readable in the JSON, not \uXXXX.
    try:
        app.json.ensure_ascii = False
    except AttributeError:  # Flask < 2.2
        pass

    token = (bot_token or os.getenv("BOT_TOKEN", "")).strip() or None
    if allow_insecure is None:
        allow_insecure = os.getenv("ALLOW_INSECURE_DEV", "").strip() == "1"
    # Strict by default. The dev mode needs an explicit flag.
    strict = (not allow_insecure) and init_data_check
    backup_token = os.getenv("BACKUP_TOKEN", "").strip()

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

    def resolve_user_id():
        """Chat id from the signed initData, or None.

        In the dev mode only, the user_id query parameter or the first
        known chat is used, so local work needs no Telegram.
        """
        user = telegram_user()
        if user:
            return int(user["id"])
        if strict:
            return None
        raw = request.args.get("user_id")
        if not raw and request.method == "POST":
            body = request.get_json(silent=True) or {}
            raw = body.get("user_id")
        if raw and str(raw).strip().isdigit():
            return int(raw)
        rows = db.all_friends()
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
        if telegram_user() is None:
            return (
                jsonify({"error": "initData is missing or not valid"}),
                401,
            )
        return None

    def backup_allowed():
        if not backup_token:
            return False
        given = request.headers.get("X-Backup-Token", "")
        return hmac.compare_digest(given, backup_token)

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

    def live_friends(user_id):
        """Rows plus their live snapshot, as the Mini App needs them."""
        rows = db.get_friends(user_id)
        ids = [row["roblox_id"] for row in rows]
        statuses = {}
        if ids:
            try:
                statuses = api.get_statuses(ids)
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

    def settings_json(user_id):
        settings = db.get_notify_settings(user_id)
        tz = settings["tz_offset"]
        return {
            "user_id": user_id,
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
        return jsonify(
            {
                "ok": True,
                "service": "roblox-friends-tracker",
                "storage": getattr(db, "name", "sqlite"),
            }
        )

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

    @app.get("/api/radar")
    def api_radar():
        bad = auth_error()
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
        badges = profile.get("badges") or []
        badges_hint = None
        if not badges:
            badges_hint = (
                roblox_api.BADGE_HINT
                if not getattr(api, "cookie", None)
                else "Roblox badges are not available now."
            )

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

        settings = db.get_notify_settings(user_id)
        tz = settings["tz_offset"]
        rows = db.get_friends(user_id)
        ids = [row["roblox_id"] for row in rows]
        names = {int(row["roblox_id"]): row["username"] for row in rows}
        events = db.get_events_since(ids, hours=24) if ids else {}
        summary = activity.summarize_day(events, tz_offset=tz)
        long_events = db.get_events_since(ids, hours=24 * 14) if ids else {}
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
        _, live = live_friends(user_id)
        squads = []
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

        invite_game = games[0] if games else None
        invite_text = (
            share_text("Your squad", invite_game["game"], invite_game["web_join_url"])
            if invite_game
            else share_text("Your squad", None, None)
        )

        heat = activity.heatmap_days(long_events, tz)

        return jsonify(
            {
                "user_id": user_id,
                "hours": 24,
                "tz_offset": tz,
                "total_seconds": summary["total_seconds"],
                "total_text": activity.duration_en(summary["total_seconds"]),
                "friends_total": len(rows),
                "friends_active": len(active),
                "sessions_count": len(summary["sessions"]),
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
        )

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
        return jsonify(settings_json(user_id))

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
        except Exception:
            log.exception("Сервер Mini App остановился")

    thread = threading.Thread(target=run, name="mini-app", daemon=True)
    thread.start()
    log.info("Сервер Mini App: http://%s:%s (папка webapp/)", host, port)
    return thread
