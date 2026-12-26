"""Small pure helpers for time, sessions and play-time statistics.

The bot and the Mini App server share these functions, so the numbers
in a Telegram message and on the web page always match.
"""

from datetime import datetime, timedelta, timezone

# Times in messages use Moscow time (UTC+3).
LOCAL_TZ = timezone(timedelta(hours=3))

# A session shorter than this is noise, not a real game.
MIN_SESSION_SECONDS = 0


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


def format_time(value):
    """'2026-12-25T11:30:00+00:00' -> '14:30' (Moscow time)."""
    moment = parse_ts(value)
    if moment is None:
        return "—"
    return moment.astimezone(LOCAL_TZ).strftime("%H:%M")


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


def _close(session, moment, ongoing=False):
    seconds = max(0, int((moment - session["start"]).total_seconds()))
    return {
        "game": session.get("game"),
        "place_id": session.get("place_id"),
        "start_ts": session["start"].isoformat(timespec="seconds"),
        "end_ts": moment.isoformat(timespec="seconds"),
        "start": format_time(session["start"].isoformat()),
        "end": format_time(moment.isoformat()),
        "seconds": seconds,
        "ongoing": ongoing,
    }


def sessions(events, now=None, min_seconds=MIN_SESSION_SECONDS):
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
                closed = _close(started, moment)
                if closed["seconds"] >= min_seconds:
                    result.append(closed)
                started = {
                    "game": event.get("game_name"),
                    "place_id": event.get("place_id"),
                    "start": moment,
                }
        elif started is not None:
            closed = _close(started, moment)
            if closed["seconds"] >= min_seconds:
                result.append(closed)
            started = None
    if started is not None:
        closed = _close(started, current, ongoing=True)
        if closed["seconds"] >= min_seconds:
            result.append(closed)
    return result


def summarize_day(days_events, now=None, limit=5):
    """Totals and top games for a {roblox_id: events} mapping.

    Returns {'total_seconds', 'sessions', 'top_games', 'per_friend'}.
    """
    current = now or datetime.now(timezone.utc)
    all_sessions = []
    per_friend = {}
    totals = {}
    for roblox_id, events in (days_events or {}).items():
        friend_sessions = sessions(events, now=current)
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


def in_quiet_hours(start, end, now=None):
    """True when the Moscow clock is inside the quiet window.

    A window like 23:00-08:00 crosses midnight. Equal start and end
    means 'always quiet' only when the window is enabled by the caller.
    """
    start = format_clock(start)
    end = format_clock(end)
    if not start or not end:
        return False
    current = (now or datetime.now(timezone.utc)).astimezone(LOCAL_TZ)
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
