"""Small pure helpers for time, sessions and play-time statistics.

The bot and the Mini App server share these functions, so the numbers
in a Telegram message and on the web page always match.
"""

from datetime import datetime, timedelta, timezone

# Times in messages use Moscow time (UTC+3).
LOCAL_TZ = timezone(timedelta(hours=3))

# A session shorter than this is noise, not a real game.
MIN_SESSION_SECONDS = 0

# A session this long gets the 'Long session' mark. The time comes from
# status checks, so the mark is an estimate, not exact play time.
LONG_SESSION_SECONDS = 3 * 60 * 60


def parse_ts(value):
    """Turn a stored ISO timestamp into an aware datetime, or None."""
    if not value:
        return None
    text = str(value).strip().replace("Z", "+00:00")
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment


def seconds_since(value, now=None):
    """How many seconds passed since a stored timestamp."""
    moment = parse_ts(value)
    if moment is None:
        return None
    current = now or datetime.now(timezone.utc)
    return max(0, int((current - moment).total_seconds()))


def user_tz(offset=None):
    """Timezone of a chat: tz_offset hours from UTC, default Moscow."""
    try:
        offset = 3 if offset is None else int(offset)
    except (TypeError, ValueError):
        offset = 3
    offset = max(-12, min(14, offset))
    return timezone(timedelta(hours=offset))


def format_time(value, tz_offset=None):
    """'2026-12-25T11:30:00+00:00' -> '14:30' in the chat timezone."""
    moment = parse_ts(value)
    if moment is None:
        return "—"
    return moment.astimezone(user_tz(tz_offset)).strftime("%H:%M")


def format_clock(value):
    """'23:5' -> '23:05'. A bad value becomes None."""
    text = str(value or "").strip()
    if ":" not in text:
        return None
    hours, _, minutes = text.partition(":")
    if not (hours.isdigit() and minutes.isdigit()):
        return None
    hours, minutes = int(hours), int(minutes)
    if hours > 23 or minutes > 59:
        return None
    return f"{hours:02d}:{minutes:02d}"


def duration_text(seconds):
    """Seconds -> '1 ч 30 мин'. Short values become 'меньше минуты'."""
    seconds = int(seconds or 0)
    if seconds <= 0:
        return "0 мин"
    if seconds < 60:
        return "меньше минуты"
    minutes = seconds // 60
    hours, minutes = divmod(minutes, 60)
    parts = []
    if hours:
        parts.append(f"{hours} ч")
    if minutes:
        parts.append(f"{minutes} мин")
    return " ".join(parts)


def duration_en(seconds):
    """Seconds -> '1h 30m'. The Mini App uses English labels."""
    seconds = int(seconds or 0)
    if seconds <= 0:
        return "0m"
    minutes = max(1, seconds // 60)
    hours, minutes = divmod(minutes, 60)
    if hours and minutes:
        return f"{hours}h {minutes}m"
    if hours:
        return f"{hours}h"
    return f"{minutes}m"


def play_seconds(events, now=None):
    """Total time in a game inside the events.

    Events must be oldest first and hold 'status' and 'timestamp'.
    A game that is still open counts up to now.
    """
    current = now or datetime.now(timezone.utc)
    total = 0
    started = None
    for event in events:
        moment = parse_ts(event.get("timestamp"))
        if moment is None:
            continue
        status = event.get("status")
        if status == "in_game":
            if started is None:
                started = moment
        elif started is not None:
            total += max(0, int((moment - started).total_seconds()))
            started = None
    if started is not None:
        total += max(0, int((current - started).total_seconds()))
    return total


def _close(session, moment, ongoing=False, tz_offset=None):
    seconds = max(0, int((moment - session["start"]).total_seconds()))
    return {
        "game": session.get("game"),
        "place_id": session.get("place_id"),
        "start_ts": session["start"].isoformat(timespec="seconds"),
        "end_ts": moment.isoformat(timespec="seconds"),
        "start": format_time(session["start"].isoformat(), tz_offset),
        "end": format_time(moment.isoformat(), tz_offset),
        "seconds": seconds,
        "ongoing": ongoing,
    }


def sessions(events, now=None, min_seconds=MIN_SESSION_SECONDS, tz_offset=None):
    """Split the history into game sessions.

    A new 'in_game' event inside a session starts a new one, so a change
    of game gives two sessions. The last session may still be open.
    """
    current = now or datetime.now(timezone.utc)
    result = []
    started = None
    for event in events or []:
        moment = parse_ts(event.get("timestamp"))
        if moment is None:
            continue
        if event.get("status") == "in_game":
            if started is None:
                started = {
                    "game": event.get("game_name"),
                    "place_id": event.get("place_id"),
                    "start": moment,
                }
            else:
                closed = _close(started, moment, tz_offset=tz_offset)
                if closed["seconds"] >= min_seconds:
                    result.append(closed)
                started = {
                    "game": event.get("game_name"),
                    "place_id": event.get("place_id"),
                    "start": moment,
                }
        elif started is not None:
            closed = _close(started, moment, tz_offset=tz_offset)
            if closed["seconds"] >= min_seconds:
                result.append(closed)
            started = None
    if started is not None:
        closed = _close(started, current, ongoing=True, tz_offset=tz_offset)
        if closed["seconds"] >= min_seconds:
            result.append(closed)
    return result


def current_session(events, now=None, tz_offset=None):
    """The session that is still open, or None."""
    current = now or datetime.now(timezone.utc)
    for item in reversed(sessions(events, now=current, tz_offset=tz_offset)):
        if item.get("ongoing"):
            return item
    return None


def game_switches(events, tz_offset=None):
    """Sessions and game changes of one player in the given events."""
    items = sessions(events, tz_offset=tz_offset)
    games = [item.get("game") or "Unknown game" for item in items]
    changes = sum(1 for a, b in zip(games, games[1:]) if a != b)
    return {
        "sessions": len(items),
        "changes": changes,
        "games": list(dict.fromkeys(games)),
    }


def summarize_day(days_events, now=None, limit=5, tz_offset=None):
    """Totals and top games for a {roblox_id: events} mapping.

    Returns {'total_seconds', 'sessions', 'top_games', 'per_friend'}.
    """
    current = now or datetime.now(timezone.utc)
    all_sessions = []
    per_friend = {}
    totals = {}
    for roblox_id, events in (days_events or {}).items():
        friend_sessions = sessions(events, now=current, tz_offset=tz_offset)
        per_friend[int(roblox_id)] = {
            "seconds": sum(item["seconds"] for item in friend_sessions),
            "sessions": len(friend_sessions),
        }
        for item in friend_sessions:
            all_sessions.append(item)
            key = item.get("game") or "Неизвестная игра"
            row = totals.setdefault(
                key,
                {
                    "game": key,
                    "place_id": item.get("place_id"),
                    "seconds": 0,
                    "sessions": 0,
                },
            )
            row["seconds"] += item["seconds"]
            row["sessions"] += 1
            if not row.get("place_id") and item.get("place_id"):
                row["place_id"] = item["place_id"]
    all_sessions.sort(key=lambda item: item["start_ts"], reverse=True)
    top = sorted(totals.values(), key=lambda row: row["seconds"], reverse=True)
    return {
        "total_seconds": sum(item["seconds"] for item in all_sessions),
        "sessions": all_sessions,
        "top_games": top[:limit],
        "per_friend": per_friend,
    }


def in_quiet_hours(start, end, now=None, tz_offset=None):
    """True when the chat clock is inside the quiet window.

    A window like 23:00-08:00 crosses midnight. Equal start and end
    means 'always quiet' only when the window is enabled by the caller.
    """
    start = format_clock(start)
    end = format_clock(end)
    if not start or not end:
        return False
    current = (now or datetime.now(timezone.utc)).astimezone(user_tz(tz_offset))
    minutes = current.hour * 60 + current.minute

    def to_minutes(text):
        hours, _, mins = text.partition(":")
        return int(hours) * 60 + int(mins)

    start_min = to_minutes(start)
    end_min = to_minutes(end)
    if start_min == end_min:
        return False
    if start_min < end_min:
        return start_min <= minutes < end_min
    return minutes >= start_min or minutes < end_min


def heatmap(events, tz_offset=None):
    """Count status changes by hour of the day. 24 buckets, index 0 = 00:00."""
    buckets = [0] * 24
    for event in events or []:
        moment = parse_ts(event.get("timestamp"))
        if moment is None:
            continue
        if event.get("status") not in ("in_game", "online", "studio"):
            continue
        buckets[moment.astimezone(user_tz(tz_offset)).hour] += 1
    return buckets


def heatmap_days(events_by_id, tz_offset=None):
    """One heatmap for many friends: {hours: [...], total: n, peak_hour}."""
    buckets = [0] * 24
    for events in (events_by_id or {}).values():
        local = heatmap(events, tz_offset)
        buckets = [a + b for a, b in zip(buckets, local)]
    peak = max(range(24), key=lambda hour: buckets[hour]) if any(buckets) else None
    return {"hours": buckets, "total": sum(buckets), "peak_hour": peak}


def local_day(value, tz_offset=None):
    """Date of a timestamp in the chat timezone, or None."""
    moment = parse_ts(value)
    if moment is None:
        return None
    return moment.astimezone(user_tz(tz_offset)).date()


def play_days(events, tz_offset=None):
    """Sorted set of local days that have a game event."""
    days = set()
    for event in events or []:
        if event.get("status") != "in_game":
            continue
        day = local_day(event.get("timestamp"), tz_offset)
        if day:
            days.add(day)
    return days


def streak_days(days, now=None, tz_offset=None):
    """Days in a row with play time, counted back from today or yesterday."""
    if not days:
        return 0
    today = (now or datetime.now(timezone.utc)).astimezone(
        user_tz(tz_offset)
    ).date()
    start = today if today in days else today - timedelta(days=1)
    if start not in days:
        return 0
    count = 0
    day = start
    while day in days:
        count += 1
        day -= timedelta(days=1)
    return count


def shared_servers(friends):
    """Groups of 2+ friends that sit on the same server, and on the same game.

    Every friend is a dict with roblox_id, username, status, game, place_id,
    game_instance_id, playing and max_players.
    """
    servers = {}
    games = {}
    names = {}
    for friend in friends or []:
        if friend.get("status") != "in_game":
            continue
        rid = int(friend.get("roblox_id") or 0)
        if not rid:
            continue
        names[rid] = friend.get("username") or f"ID {rid}"
        place_id = friend.get("place_id")
        instance_id = (friend.get("game_instance_id") or "").strip()
        if place_id and instance_id:
            key = (int(place_id), instance_id)
            servers.setdefault(key, []).append(friend)
        if place_id:
            games.setdefault(int(place_id), []).append(friend)

    def group(rows):
        place_id = rows[0].get("place_id")
        instance_id = (rows[0].get("game_instance_id") or "").strip() or None
        playing = max(
            [int(row["playing"]) for row in rows if row.get("playing") is not None],
            default=None,
        )
        max_players = next(
            (int(row["max_players"]) for row in rows if row.get("max_players")),
            None,
        )
        return {
            "game": rows[0].get("game"),
            "place_id": int(place_id) if place_id else None,
            "game_instance_id": instance_id,
            "friends": [
                {"roblox_id": int(row["roblox_id"]), "username": row.get("username")}
                for row in rows
            ],
            "count": len(rows),
            "playing": playing,
            "max_players": max_players,
            "full": bool(playing is not None and max_players and playing >= max_players),
        }

    same_server = [group(rows) for rows in servers.values() if len(rows) >= 2]
    same_game = [group(rows) for rows in games.values() if len(rows) >= 2]
    same_server.sort(key=lambda item: item["count"], reverse=True)
    same_game.sort(key=lambda item: item["count"], reverse=True)
    return {"servers": same_server, "games": same_game}


def digest_lines(events_by_id, names, now=None, tz_offset=None, top=3):
    """Short daily digest: total time, top games and a leaderboard."""
    summary = summarize_day(events_by_id, now=now, limit=top, tz_offset=tz_offset)
    leaderboard = sorted(
        (
            (int(rid), data["seconds"])
            for rid, data in summary["per_friend"].items()
            if data["seconds"] > 0
        ),
        key=lambda pair: pair[1],
        reverse=True,
    )[:5]
    return {
        "total_seconds": summary["total_seconds"],
        "total_text": duration_text(summary["total_seconds"]),
        "top_games": [
            {
                "game": row["game"],
                "seconds": row["seconds"],
                "text": duration_text(row["seconds"]),
            }
            for row in summary["top_games"]
        ],
        "leaderboard": [
            {
                "roblox_id": rid,
                "username": names.get(rid) or f"ID {rid}",
                "seconds": seconds,
                "text": duration_text(seconds),
            }
            for rid, seconds in leaderboard
        ],
        "sessions": len(summary["sessions"]),
    }
