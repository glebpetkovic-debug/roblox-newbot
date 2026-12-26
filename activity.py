"""Small pure helpers for time and play-time statistics.

The bot and the Mini App server share these functions, so the numbers
in a Telegram message and on the web page always match.
"""

from datetime import datetime, timedelta, timezone

# Times in messages use Moscow time (UTC+3).
LOCAL_TZ = timezone(timedelta(hours=3))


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
