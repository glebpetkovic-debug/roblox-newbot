"""Telegram-бот, который следит за статусами друзей в Roblox.

Меню:
  /start            - показать кнопки
  Добавить друга    - добавить игрока по нику или числовому ID
  Мои друзья        - список игроков и карточки
  Проверить сейчас  - проверить всех сразу
  Интервал          - изменить период проверки
  Уведомления       - избранные игры и тихие часы

Бот пишет только при смене статуса. У каждой карточки есть кнопки:
профиль и аватар, обновить, история за 24 часа, удалить и Mini App.
Когда друг в игре, у уведомления есть кнопка входа в его сервер.
"""

import hashlib
import hmac
import html
import io
import json
import logging
import os
import re
import sys
import threading
import time
import traceback
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv
from telebot import TeleBot
from telebot.apihelper import ApiTelegramException
from telebot.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

import activity
import config
import roblox_api
from database import (
    DEFAULT_INTERVAL,
    DatabaseError,
    PendingStateError,
    TrackerDB,
    resolve_db_path,
)
from webserver import start_web_server

load_dotenv()

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO,
    stream=sys.stdout,
    force=True,
)
log = logging.getLogger("tracker")


def startup_line(text):
    """Write one startup line to stdout at once, so hosting logs show it."""
    print(text, flush=True)


def read_bot_token():
    """Token from the one variable BOT_TOKEN. No other source, no old default."""
    raw = os.getenv("BOT_TOKEN")
    if raw is None:
        return "", "missing"
    value = raw.strip()
    if len(value) >= 2 and value[0] in "\"'" and value[-1] == value[0]:
        return value[1:-1].strip(), "quotes stripped"
    return value, "ok"


BOT_TOKEN, BOT_TOKEN_SOURCE = read_bot_token()
DB_PATH = resolve_db_path()
ENV_INTERVAL = int(os.getenv("DEFAULT_INTERVAL_SECONDS", str(DEFAULT_INTERVAL)))
# ROBLOX_COOKIE or ROBLOSECURITY; spaces, quotes and the field prefix go.
ROBLOX_COOKIE = config.load_roblox_cookie()

# Radar: do not repeat the same "same server" notice too often.
RADAR_COOLDOWN = int(os.getenv("RADAR_COOLDOWN_SECONDS", str(6 * 60 * 60)))
# Cookie monitor: one check every 60 minutes.
COOKIE_CHECK_SECONDS = int(os.getenv("COOKIE_CHECK_SECONDS", str(60 * 60)))

# Port for the Mini App server: PORT (hosting), then WEBAPP_PORT, then 8000.
WEBAPP_PORT = int(os.getenv("PORT") or os.getenv("WEBAPP_PORT") or "8000")
WEBAPP_HOST = os.getenv("WEBAPP_HOST", "0.0.0.0")
DEFAULT_WEBAPP_URL = "https://roblox-friends-tracker.onrender.com"
# The owner of the bot: only this Telegram id gets the Admin panel.
ADMIN_ID = int(os.getenv("ADMIN_ID", "6433692943") or 0)
# Place update watcher: compare every stored game snapshot every 45 minutes.
PLACE_CHECK_SECONDS = int(os.getenv("PLACE_CHECK_SECONDS", str(45 * 60)))
# Friend checks never run faster than this, even for an old chat setting.
FRIENDS_MIN_INTERVAL = int(os.getenv("FRIENDS_MIN_INTERVAL_SECONDS", str(5 * 60)))
# Clothes, gestures and animations change less often than a status.
AVATAR_CHECK_SECONDS = int(os.getenv("AVATAR_CHECK_SECONDS", str(15 * 60)))


def public_webapp_url():
    """Current Mini App address from the environment. Never cached."""
    return (
        os.getenv("WEBAPP_URL", "").strip()
        or os.getenv("RENDER_EXTERNAL_URL", "").strip()
        or DEFAULT_WEBAPP_URL
    )

MENU_ADD = "➕ Добавить друга"
MENU_LIST = "👥 Мои друзья"
MENU_CHECK = "🔄 Проверить сейчас"
MENU_INTERVAL = "⏱ Интервал"
MENU_NOTIFY = "🔔 Уведомления"
MENU_MINI = "📱 Открыть Mini App"
MENU_LABELS = (
    MENU_ADD,
    MENU_LIST,
    MENU_CHECK,
    MENU_INTERVAL,
    MENU_NOTIFY,
    MENU_MINI,
)

STATUS_LABELS = {
    "online": "в сети (на сайте)",
    "in_game": "в игре",
    "offline": "не в сети",
    "studio": "в Roblox Studio",
    "hidden": "статус скрыт",
    "unknown": "статус недоступен",
}

HISTORY_LIMIT = 10

bot = None
db = None
api = roblox_api.RobloxAPI(cookie=ROBLOX_COOKIE)


# ---------- formatting (pure, easy to test) ----------

def format_number(value):
    """12345 -> '12,345'. None becomes '0'."""
    if value is None:
        return "0"
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return "0"


def count_text(value):
    """Счётчик или «—», если Roblox не ответил."""
    return "—" if value is None else format_number(value)


def game_link(place_id, name):
    """Clickable game name for HTML messages."""
    title = html.escape(name or "игру")
    if not place_id:
        return title
    try:
        url = roblox_api.GAME_URL.format(int(place_id))
    except (TypeError, ValueError):
        return title
    return f'<a href="{url}">{title}</a>'


def row_to_snapshot(row):
    """Turn a database row into a snapshot dict."""
    if not row:
        return None
    return {
        "status": row.get("last_status") or "unknown",
        "game": row.get("last_game"),
        "place_id": row.get("last_place_id"),
        "game_instance_id": row.get("last_game_instance_id"),
        "playing": None,
    }


def status_key(snapshot):
    return (
        snapshot.get("status"),
        snapshot.get("game"),
        snapshot.get("place_id"),
    )


def describe_snapshot(snapshot):
    """Короткая фраза о статусе для списков и карточек."""
    snapshot = snapshot or {}
    status = snapshot.get("status")
    if status == "in_game":
        game = snapshot.get("game") or "игре"
        playing = snapshot.get("playing")
        if playing is None:
            return f"играет в {game}"
        return f"играет в {game} — {format_number(playing)} игроков"
    if status == "online":
        return "в сети (на сайте)"
    if status == "studio":
        return "в Roblox Studio"
    if status == "offline":
        return "не в сети"
    if status == "unknown":
        return "статус недоступен"
    return "статус скрыт"


def build_change_message(username, old, new, spent=None):
    """Текст уведомления или None, если ничего не изменилось."""
    if old is None or new is None:
        return None
    if status_key(old) == status_key(new):
        return None

    old_status = old.get("status")
    new_status = new.get("status")
    name = html.escape(username)
    game = new.get("game") or "игру"
    playing = new.get("playing")
    players = f" — {format_number(playing)} игроков" if playing is not None else ""
    spent_text = (
        f" Провёл в игре: {activity.duration_text(spent)}." if spent else ""
    )

    if new_status == "offline":
        return f"⚫ {name} вышел из сети.{spent_text}"
    if new_status == "in_game":
        link = game_link(new.get("place_id"), game)
        if old_status == "in_game":
            old_game = old.get("game") or "—"
            return f"🔀 {name} сменил игру: {old_game} ➡️ {link}{players}."
        return f"🎮 {name} зашёл в игру: {link}{players}."
    if new_status == "online":
        if old_status == "in_game" and old.get("game"):
            return (
                f"🟢 {name} закончил игру {old['game']} "
                f"и теперь в сети (на сайте).{spent_text}"
            )
        return f"🟢 {name} в сети (на сайте).{spent_text}"
    if new_status == "studio":
        return f"🛠 {name} в Roblox Studio."
    if new_status == "hidden":
        return f"👤 {name} скрыл статус (настройки приватности)."
    if new_status == "unknown":
        return f"👤 {name}: статус недоступен (Roblox требует авторизацию)."
    return None


def describe_event(event):
    """Одна строка истории."""
    status = (event or {}).get("status")
    if status == "in_game":
        return f"зашёл в игру {html.escape(event.get('game_name') or '—')}"
    if status == "offline":
        return "вышел из сети"
    if status == "online":
        return "в сети (на сайте)"
    if status == "studio":
        return "в Roblox Studio"
    if status == "hidden":
        return "скрыл статус"
    return "статус недоступен"


def build_history_text(username, events, now=None):
    """История за 24 часа: время, события и суммарное время в игре.

    events идут от старых к новым.
    """
    lines = [f"📊 История за 24 часа — {html.escape(username)}"]
    if not events:
        lines.append("Событий пока нет.")
    else:
        for event in list(reversed(events))[:HISTORY_LIMIT]:
            stamp = activity.format_time(event.get("timestamp"))
            lines.append(f"• {stamp} (МСК) — {describe_event(event)}")
    total = activity.play_seconds(events, now=now)
    if total:
        lines.append(f"🎮 Всего в игре за сутки: {activity.duration_text(total)}")
    else:
        lines.append("🎮 За сутки в игре не был")
    return "\n".join(lines)


def build_profile_text(profile, snapshot=None):
    """Карточка друга: имя, даты, счётчики, статус и ссылки."""
    profile = profile or {}
    snapshot = snapshot or profile.get("snapshot") or {}
    display = profile.get("display_name") or profile.get("name") or "Игрок"
    username = profile.get("name") or ""
    lines = [f"👤 {html.escape(display)} (@{html.escape(username)})"]
    lines.append(f"🆔 ID: {format_number(profile.get('id'))}")

    created = (profile.get("created") or "")[:10]
    if created:
        lines.append(f"📅 Аккаунт создан: {created}")
    banned = "да" if profile.get("is_banned") else "нет"
    lines.append(f"🚫 Бан: {banned}")

    description = (profile.get("description") or "").strip()
    if description:
        short = description[:200] + ("…" if len(description) > 200 else "")
        lines.append(f"📝 {html.escape(short)}")

    counts = profile.get("counts") or {}
    lines.append(
        "👥 Друзья: {friends} | Подписчики: {followers} | Подписки: {followings}".format(
            friends=count_text(counts.get("friends")),
            followers=count_text(counts.get("followers")),
            followings=count_text(counts.get("followings")),
        )
    )
    lines.append(f"📌 Сейчас: {describe_snapshot(snapshot)}")
    if snapshot.get("status") == "in_game" and snapshot.get("game"):
        lines.append(
            f"🎮 Игра: {game_link(snapshot.get('place_id'), snapshot.get('game'))}"
        )
    if snapshot.get("auth_required") or snapshot.get("status") in (None, "unknown"):
        lines.append(f"ℹ️ {roblox_api.COOKIE_HINT}")

    wearing = (profile.get("wearing") or {}).get("items") or []
    if wearing:
        names = [html.escape(item.get("name") or "") for item in wearing[:8]]
        lines.append("👕 Надето: " + ", ".join(names))

    badges = profile.get("badges") or []
    if badges:
        names = [html.escape(badge.get("name") or "") for badge in badges[:5]]
        lines.append("🏅 Значки: " + ", ".join(names))

    profile_url = profile.get("profile_url") or roblox_api.PROFILE_URL.format(
        int(profile.get("id") or 0)
    )
    lines.append(f'🔗 <a href="{profile_url}">Профиль Roblox</a>')
    return "\n".join(lines)


def build_avatar_message(username, new_items, removed_count=0):
    """Текст уведомления о смене скина."""
    lines = [
        f"👕 {html.escape(username)} сменил(а) аватар "
        "(одежда, жесты и анимации)!"
    ]
    if new_items:
        lines.append("Новое на аватаре:")
        for item in new_items[:8]:
            lines.append(f"• {html.escape(item.get('name') or 'предмет')}")
    if removed_count:
        lines.append(f"Снято предметов: {format_number(removed_count)}")
    if not new_items and not removed_count:
        lines.append("Набор вещей изменился.")
    return "\n".join(lines)


def session_sig(chat_id):
    """Signature of a Mini App link, so a valid bot link needs no initData."""
    if not chat_id or not BOT_TOKEN:
        return ""
    message = f"webapp:{int(chat_id)}".encode()
    return hmac.new(BOT_TOKEN.encode(), message, hashlib.sha256).hexdigest()


def mini_app_url(chat_id=None, roblox_id=None):
    """Ссылка на Mini App или None, если WEBAPP_URL не задан."""
    base = public_webapp_url()
    if not base:
        return None
    url = base.rstrip("/") + "/"
    params = []
    if chat_id:
        params.append(f"user_id={int(chat_id)}")
        sig = session_sig(chat_id)
        if sig:
            params.append(f"sig={sig}")
    if roblox_id:
        params.append(f"roblox_id={int(roblox_id)}")
    if params:
        url += "?" + "&".join(params)
    return url


# ---------- keyboards ----------

def main_menu(chat_id=None):
    keyboard = ReplyKeyboardMarkup(resize_keyboard=True)
    keyboard.row(KeyboardButton(MENU_ADD), KeyboardButton(MENU_LIST))
    keyboard.row(KeyboardButton(MENU_CHECK), KeyboardButton(MENU_INTERVAL))
    url = mini_app_url(chat_id)
    if url and url.startswith("https://"):
        # Reply keyboard button opens the Mini App directly.
        mini = KeyboardButton(MENU_MINI, web_app=WebAppInfo(url=url))
    else:
        mini = KeyboardButton(MENU_MINI)
    keyboard.row(KeyboardButton(MENU_NOTIFY), mini)
    return keyboard


def friend_keyboard(roblox_id, chat_id=None, snapshot=None):
    """Inline-кнопки под карточкой друга."""
    snapshot = snapshot or {}
    keyboard = InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        InlineKeyboardButton(
            "👤 Профиль и аватар", callback_data=f"profile:{int(roblox_id)}"
        ),
        InlineKeyboardButton(
            "🔄 Обновить", callback_data=f"refresh:{int(roblox_id)}"
        ),
    )
    keyboard.add(
        InlineKeyboardButton(
            "📊 История за 24ч", callback_data=f"history:{int(roblox_id)}"
        ),
        InlineKeyboardButton("🗑 Удалить", callback_data=f"remove:{int(roblox_id)}"),
    )
    place_id = snapshot.get("place_id")
    if snapshot.get("status") == "in_game" and place_id:
        join_url = roblox_api.web_join_link(place_id, snapshot.get("game_instance_id"))
        if join_url:
            keyboard.add(InlineKeyboardButton("🎮 Войти в его игру", url=join_url))
        keyboard.add(
            InlineKeyboardButton(
                "⭐ Следить за этой игрой", callback_data=f"watch:{int(place_id)}"
            )
        )
    url = mini_app_url(chat_id, roblox_id)
    if url:
        keyboard.add(
            InlineKeyboardButton("📱 Открыть Mini App", web_app=WebAppInfo(url=url))
        )
    return keyboard


def friends_keyboard(friends, chat_id=None):
    keyboard = InlineKeyboardMarkup(row_width=3)
    for friend in friends:
        rid = friend["roblox_id"]
        keyboard.add(
            InlineKeyboardButton(
                f"👤 {friend['username']}", callback_data=f"profile:{rid}"
            ),
            InlineKeyboardButton("📊", callback_data=f"history:{rid}"),
            InlineKeyboardButton("🗑", callback_data=f"remove:{rid}"),
        )
    keyboard.add(InlineKeyboardButton("🔄 Обновить", callback_data="refresh"))
    url = mini_app_url(chat_id)
    if url:
        keyboard.add(
            InlineKeyboardButton("📱 Открыть Mini App", web_app=WebAppInfo(url=url))
        )
    return keyboard


# ---------- notification settings ----------

def notify_text(user_id):
    """Text of the notification settings screen."""
    settings = db.get_notify_settings(user_id)
    lines = ["🔔 Уведомления"]
    if settings["watch_mode"] == "watch":
        lines.append("Режим: только избранные игры.")
    else:
        lines.append("Режим: все игры.")
    tz = settings.get("tz_offset", 3)
    if settings["quiet_enabled"]:
        quiet_now = activity.in_quiet_hours(
            settings["quiet_start"], settings["quiet_end"], tz_offset=tz
        )
        line = (
            f"Тихие часы: {settings['quiet_start']}–{settings['quiet_end']} "
            f"(UTC{tz:+d})"
        )
        lines.append(line + (", сейчас тихо." if quiet_now else "."))
        if quiet_now:
            lines.append("Уведомления копятся в истории, но в чат не приходят.")
    else:
        lines.append("Тихие часы: выключены.")
    lines.append(f"Часовой пояс: UTC{tz:+d}.")
    if settings.get("digest_enabled"):
        lines.append(
            f"Дайджест: каждый день около {settings.get('digest_hour', 20):02d}:00 "
            f"(UTC{tz:+d})."
        )
    else:
        lines.append("Дайджест: выключен (команда /digest работает всегда).")
    lines.append(
        "Одежда, жесты и анимации: "
        + ("включены." if settings.get("avatar_alerts", True) else "выключены.")
    )

    games = db.get_watch_games(user_id)
    lines.append("")
    if games:
        lines.append("Избранные игры:")
        for row in games[:20]:
            lines.append(
                "• " + html.escape(row.get("name") or f"place {row['place_id']}")
            )
    else:
        lines.append(
            "Избранных игр нет. Откройте карточку друга, который в игре, "
            "и нажмите «Следить за этой игрой»."
        )
    return "\n".join(lines)


def notify_keyboard(user_id):
    """Buttons of the notification settings screen."""
    settings = db.get_notify_settings(user_id)
    keyboard = InlineKeyboardMarkup(row_width=2)
    mode_label = (
        "🔀 Все игры" if settings["watch_mode"] == "watch" else "⭐ Только избранные"
    )
    keyboard.add(InlineKeyboardButton(mode_label, callback_data="notif:mode"))
    quiet_label = (
        "🔇 Выключить тихие часы"
        if settings["quiet_enabled"]
        else "🌙 Включить тихие часы"
    )
    keyboard.add(InlineKeyboardButton(quiet_label, callback_data="notif:quiet"))
    keyboard.add(
        InlineKeyboardButton("🕘 Время тихих часов", callback_data="notif:time")
    )
    keyboard.add(
        InlineKeyboardButton("🌍 Часовой пояс", callback_data="notif:tz"),
        InlineKeyboardButton(
            "📅 Дайджест: вкл" if db.get_notify_settings(user_id).get("digest_enabled") else "📅 Дайджест: выкл",
            callback_data="notif:digest",
        ),
    )
    avatar_on = settings.get("avatar_alerts", True)
    keyboard.add(
        InlineKeyboardButton(
            "👕 Одежда и жесты: вкл" if avatar_on else "👕 Одежда и жесты: выкл",
            callback_data="notif:avatar",
        )
    )
    for row in db.get_watch_games(user_id)[:10]:
        name = row.get("name") or f"place {row['place_id']}"
        keyboard.add(
            InlineKeyboardButton(
                ("✖ " + name)[:60], callback_data=f"unwatch:{int(row['place_id'])}"
            )
        )
    return keyboard


def show_notify(chat_id, notice=None):
    text = notify_text(chat_id)
    if notice:
        text = f"{notice}\n\n{text}"
    bot.send_message(
        chat_id,
        text[:3900],
        parse_mode="HTML",
        disable_web_page_preview=True,
        reply_markup=notify_keyboard(chat_id),
    )


def ask_quiet_time(message):
    settings = db.get_notify_settings(message.chat.id)
    tz = settings.get("tz_offset", 3)
    bot.send_message(
        message.chat.id,
        "Отправьте время тихих часов в формате 23:00-08:00 "
        f"(ваш часовой пояс UTC{tz:+d}).\n"
        f"Сейчас: {settings['quiet_start']}–{settings['quiet_end']}.",
        reply_markup=main_menu(),
    )
    bot.register_next_step_handler(message, handle_quiet_input)


def ask_timezone(message):
    settings = db.get_notify_settings(message.chat.id)
    tz = settings.get("tz_offset", 3)
    bot.send_message(
        message.chat.id,
        "Отправьте смещение от UTC в часах, например +3 или -5.\n"
        f"Сейчас: UTC{tz:+d}.",
        reply_markup=main_menu(),
    )
    bot.register_next_step_handler(message, handle_timezone_input)


def handle_timezone_input(message):
    text = (message.text or "").strip()
    if text in MENU_LABELS:
        handle_text(message)
        return
    raw = text.upper().replace("UTC", "").replace("Z", "").strip()
    try:
        offset = int(raw)
    except ValueError:
        send_menu(message.chat.id, "Нужно целое число часов, например +3.")
        return
    if offset < -12 or offset > 14:
        send_menu(message.chat.id, "Смещение должно быть от -12 до +14.")
        return
    db.set_timezone(message.chat.id, offset)
    show_notify(message.chat.id, f"Часовой пояс: UTC{offset:+d}.")


def ask_digest_hour(message):
    settings = db.get_notify_settings(message.chat.id)
    bot.send_message(
        message.chat.id,
        "Отправьте час дайджеста от 0 до 23 (в вашем часовом поясе).\n"
        f"Сейчас: {settings.get('digest_hour', 20):02d}:00.",
        reply_markup=main_menu(),
    )
    bot.register_next_step_handler(message, handle_digest_hour_input)


def handle_digest_hour_input(message):
    text = (message.text or "").strip()
    if text in MENU_LABELS:
        handle_text(message)
        return
    try:
        hour = int(text)
    except ValueError:
        send_menu(message.chat.id, "Нужен час от 0 до 23, например 20.")
        return
    if hour < 0 or hour > 23:
        send_menu(message.chat.id, "Час должен быть от 0 до 23.")
        return
    db.set_digest(message.chat.id, enabled=True, hour=hour)
    show_notify(message.chat.id, f"Дайджест включён на {hour:02d}:00.")


def handle_quiet_input(message):
    text = (message.text or "").strip()
    if text in MENU_LABELS:
        handle_text(message)
        return
    parts = text.replace("—", "-").replace("–", "-").split("-")
    start = end = None
    if len(parts) == 2:
        start = activity.format_clock(parts[0])
        end = activity.format_clock(parts[1])
    if not start or not end:
        send_menu(message.chat.id, "Нужно два времени, например 23:00-08:00.")
        return
    if start == end:
        send_menu(message.chat.id, "Начало и конец не могут совпадать.")
        return
    db.set_quiet_hours(message.chat.id, enabled=True, start=start, end=end)
    show_notify(message.chat.id, f"Тихие часы: {start}–{end} (МСК).")


# ---------- checking ----------

def record_change(friend, old, new):
    """Save one event in the history and return the seconds of the last state."""
    spent = None
    if old and old.get("status") in ("online", "in_game", "studio"):
        last = db.get_last_event(friend["roblox_id"])
        if last:
            spent = activity.seconds_since(last.get("timestamp"))
    db.add_history(
        friend["roblox_id"],
        new.get("status") or "unknown",
        new.get("game"),
        new.get("place_id"),
    )
    return spent


def notify_allowed(settings, new, watch_ids):
    """Quiet hours and the watchlist decide if a notice may be sent."""
    settings = settings or {}
    if settings.get("quiet_enabled") and activity.in_quiet_hours(
        settings.get("quiet_start"),
        settings.get("quiet_end"),
        tz_offset=settings.get("tz_offset", 3),
    ):
        return False
    if settings.get("watch_mode") == "watch":
        place_id = (new or {}).get("place_id")
        try:
            return int(place_id) in (watch_ids or set())
        except (TypeError, ValueError):
            return False
    return True


def check_user(user_id, notify=True):
    """Проверить всех друзей чата. Вернуть список (ник, статус, текст)."""
    friends = db.get_friends(user_id)
    if not friends:
        return []

    ids = [friend["roblox_id"] for friend in friends]
    try:
        statuses = api.get_statuses(ids)
    except roblox_api.RobloxAPIError as exc:
        log.warning("Проверка чата %s не удалась: %s", user_id, exc)
        return []

    settings = db.get_notify_settings(user_id)
    watch_ids = (
        db.watch_place_ids(user_id) if settings.get("watch_mode") == "watch" else set()
    )
    place_ids = db.place_watch_ids(user_id)

    # Roblox hides presence from guests. Say once per hour why the
    # Activity page cannot grow, instead of writing nothing in silence.
    if statuses and all((item or {}).get("auth_required") for item in statuses.values()):
        last = _LAST_NO_DATA.get(user_id, 0)
        if time.time() - last > 3600:
            _LAST_NO_DATA[user_id] = time.time()
            log.warning(
                "Проверка чата %s: Roblox не отдаёт статусы (%s друзей). "
                "История и активность не растут. Задайте ROBLOX_COOKIE.",
                user_id,
                len(friends),
            )

    results = []
    now = time.time()
    for friend in friends:
        new = statuses.get(friend["roblox_id"])
        if new is None:
            continue
        old = row_to_snapshot(friend)
        changed = status_key(old) != status_key(new)
        text = None
        if changed:
            # One bad history row must not stop the other friends.
            try:
                spent = record_change(friend, old, new)
            except Exception as exc:
                spent = None
                log.error(
                    "HISTORY ERR: чат %s, игрок %s: %s",
                    user_id,
                    friend["roblox_id"],
                    exc,
                    exc_info=True,
                )
            if notify and old.get("status"):
                # A restart must not replay an old change. The database
                # row is then older than a usual check interval.
                if snapshot_is_fresh(friend):
                    text = build_change_message(friend["username"], old, new, spent)
                if text and not notify_allowed(settings, new, watch_ids):
                    text = None
                # One status change is one message, never two.
                key = status_key(new)
                if text and remembered_notice(user_id, friend["roblox_id"]) == key:
                    text = None
                if text:
                    remember_notice(user_id, friend["roblox_id"], key)
        else:
            # Same state as before: keep the dedupe mark up to date.
            remember_notice(user_id, friend["roblox_id"], status_key(new))
        if new.get("status") == "in_game" and new.get("place_id"):
            db.remember_game(new.get("place_id"), new.get("game"))
        try:
            db.save_snapshot(
                user_id, friend["roblox_id"], friend["username"], new
            )
        except Exception as exc:
            log.error(
                "SNAPSHOT ERR: чат %s, игрок %s: %s",
                user_id,
                friend["roblox_id"],
                exc,
                exc_info=True,
            )
            continue
        try:
            if settings.get("avatar_alerts", True):
                # Gestures and clothes are checked rarely, not on every poll.
                key = (int(user_id), int(friend["roblox_id"]))
                last_avatar = _LAST_AVATAR_CHECK.get(key, 0)
                if now - last_avatar >= AVATAR_CHECK_SECONDS:
                    if len(_LAST_AVATAR_CHECK) > 5000:
                        _LAST_AVATAR_CHECK.clear()
                    _LAST_AVATAR_CHECK[key] = now
                    check_avatar(user_id, friend, notify=notify)
        except Exception:
            log.exception("Не удалось проверить аватар %s", friend["roblox_id"])
        if text and bot:
            try:
                bot.send_message(
                    user_id,
                    text,
                    parse_mode="HTML",
                    disable_web_page_preview=True,
                    reply_markup=friend_keyboard(
                        friend["roblox_id"], user_id, snapshot=new
                    ),
                )
            except Exception as exc:  # Telegram может быть недоступен
                log.warning("Не могу отправить уведомление в %s: %s", user_id, exc)
        # A subscription to a place also reports a friend entering it.
        if (
            notify
            and bot
            and not text
            and changed
            and new.get("status") == "in_game"
            and new.get("place_id")
            and int(new["place_id"]) in place_ids
            and (
                old.get("status") != "in_game"
                or old.get("place_id") != new.get("place_id")
            )
            and notify_allowed(settings, new, watch_ids | place_ids)
        ):
            notify_place_entry(user_id, friend, new)
        results.append((friend["username"], new, text))
    if notify and bot:
        try:
            notify_company(user_id)
        except Exception:
            log.exception("Радар упал для чата %s", user_id)
    return results


def notify_place_entry(user_id, friend, snapshot):
    """Push for a friend who joined a place the chat watches for updates."""
    text = (
        f"🎯 {html.escape(friend['username'])} зашёл(ла) в отслеживаемую игру "
        f"{html.escape(snapshot.get('game') or 'игру')}."
    )
    keyboard = InlineKeyboardMarkup()
    url = roblox_api.web_join_link(
        snapshot.get("place_id"), snapshot.get("game_instance_id")
    )
    if url:
        keyboard.add(InlineKeyboardButton("🎮 Join Game", url=url))
    try:
        bot.send_message(
            user_id,
            text,
            parse_mode="HTML",
            disable_web_page_preview=True,
            reply_markup=keyboard,
        )
    except Exception as exc:
        log.warning("Уведомление о входе в плейс не ушло в %s: %s", user_id, exc)


def place_update_text(name, place_id, changes):
    """HTML message for one game update."""
    lines = [
        f"🆕 Игра обновилась: {html.escape(name or 'place')}",
        f"ID плейса: {format_number(place_id)}",
    ]
    renamed = changes.get("name")
    if renamed:
        lines.append(
            "Название: "
            + html.escape(renamed.get("old") or "")
            + " → "
            + html.escape(renamed.get("new") or "")
        )
    description = "\n".join(changes.get("description") or [])[:800]
    if description:
        lines.append("\nЧто нового в описании:\n" + html.escape(description))
    badges = changes.get("badges") or []
    if badges:
        lines.append(
            "\nНовые значки: "
            + ", ".join(html.escape(str(badge)) for badge in badges[:10])
            + (f" и ещё {format_number(len(badges) - 10)}" if len(badges) > 10 else "")
        )
    if changes.get("updated"):
        lines.append(f"\nОбновлено: {html.escape(str(changes['updated']))}")
    return "\n".join(lines)


def place_update_summary(changes):
    """Short one-line summary for the Activity feed."""
    parts = []
    if changes.get("name"):
        parts.append("новое название")
    if changes.get("description"):
        parts.append("правки в описании")
    if changes.get("badges"):
        parts.append(f"новых значков: {format_number(len(changes['badges']))}")
    if not parts and changes.get("updated"):
        parts.append("файл игры обновлён")
    return ", ".join(parts) or "игра обновилась"


def place_update_details(place_id, changes):
    """Plain text details, kept for the Activity feed expansion."""
    lines = []
    renamed = changes.get("name")
    if renamed:
        lines.append(
            f"Название: {renamed.get('old') or ''} → {renamed.get('new') or ''}"
        )
    description = "\n".join(changes.get("description") or [])[:800]
    if description:
        lines.append("Описание:\n" + description)
    badges = changes.get("badges") or []
    if badges:
        lines.append("Новые значки: " + ", ".join(str(badge) for badge in badges[:10]))
    if changes.get("updated"):
        lines.append(f"Обновлено: {changes['updated']}")
    lines.append(f"Плейс: {place_id}")
    return "\n".join(lines)


def place_update_once(place_id):
    """(snapshot, changes) for one place. changes is None when nothing moved."""
    try:
        new = api.get_place_update_snapshot(place_id)
    except Exception as exc:
        log.warning("Плейс %s не проверился: %s", place_id, exc)
        return None
    if not new:
        return None
    old = db.get_place_snapshot(place_id)
    if old is None:
        db.save_place_snapshot(place_id, new)
        return new, None
    changes = roblox_api.diff_place_snapshot(old, new)
    if not any(changes.values()):
        return new, None
    db.save_place_snapshot(place_id, new)
    return new, changes


def check_place_updates():
    """Compare every watched place with its snapshot. Notify the chats."""
    rows = db.all_place_watchers()
    results = {}
    done = set()
    sent = 0
    for row in rows:
        place_id = int(row["place_id"])
        user_id = int(row["user_id"])
        if place_id not in results:
            results[place_id] = place_update_once(place_id)
            # A small pause keeps Roblox from rate limiting the loop.
            time.sleep(0.3)
        result = results[place_id]
        if not result:
            continue
        new, changes = result
        db.set_place_watcher_updated(
            user_id, place_id, new.get("updated"), new.get("name")
        )
        if not changes or (place_id, user_id) in done:
            continue
        done.add((place_id, user_id))
        db.add_place_event(
            user_id,
            place_id,
            new.get("name"),
            place_update_summary(changes),
            place_update_details(place_id, changes),
        )
        if not bot:
            continue
        keyboard = InlineKeyboardMarkup()
        url = roblox_api.web_join_link(place_id)
        if url:
            keyboard.add(InlineKeyboardButton("🎮 Join Game", url=url))
        try:
            bot.send_message(
                user_id,
                place_update_text(new.get("name"), place_id, changes),
                parse_mode="HTML",
                disable_web_page_preview=True,
                reply_markup=keyboard,
            )
            sent += 1
        except Exception as exc:
            log.warning("Обновление плейса не ушло в %s: %s", user_id, exc)
    return sent


def _cooldown_wait():
    """Seconds the Roblox client asks to wait after a rate limit."""
    remaining = getattr(api, "cooldown_remaining", None)
    if remaining is None:
        return 0.0
    try:
        return max(0.0, min(float(remaining()), 60.0))
    except Exception:
        return 0.0


def _adaptive_wait(stop_event, base, failures):
    """Base pause plus exponential backoff and the Roblox cooldown."""
    extra = min(base * (2 ** min(failures, 4)), 900) if failures else 0
    wait = max(1, base) + extra + _cooldown_wait()
    return stop_event.wait(wait)


def place_watch_loop(stop_event, tick=PLACE_CHECK_SECONDS):
    """Background check of watched games. The first run waits one tick."""
    failures = 0
    if stop_event.wait(tick):
        return
    while not stop_event.is_set():
        try:
            check_place_updates()
            db.record_worker_tick("places")
            failures = failures + 1 if _cooldown_wait() > 0.5 else 0
        except Exception as exc:
            log.exception("Проверка обновлений игр упала")
            db.record_worker_tick("places", database.safe_reason(exc))
            failures += 1
        if _adaptive_wait(stop_event, tick, failures):
            break


def check_avatar(user_id, friend, notify=True, allow=True):
    """Save the current look. Send a notice with a photo when it changed.

    A chat that turned look alerts off keeps no new look and gets no push.
    """
    if not allow:
        return None
    roblox_id = friend["roblox_id"]
    ids = api.get_wearing_ids(roblox_id)
    if ids is None:
        return None
    changed, old = db.save_avatar_set(roblox_id, ids)
    if not changed or not old:
        return None

    added = [asset for asset in ids if asset not in old]
    removed = [asset for asset in old if asset not in ids]
    items = api.get_asset_names(added) if added else []
    text = build_avatar_message(friend["username"], items, len(removed))
    if notify and bot:
        avatar = (api.get_avatars(roblox_id) or {}).get("full")
        keyboard = friend_keyboard(roblox_id, user_id)
        try:
            if avatar:
                bot.send_photo(
                    user_id,
                    avatar,
                    caption=text[:1024],
                    parse_mode="HTML",
                    reply_markup=keyboard,
                )
            else:
                bot.send_message(
                    user_id,
                    text,
                    parse_mode="HTML",
                    disable_web_page_preview=True,
                    reply_markup=keyboard,
                )
        except Exception as exc:
            log.warning("Не могу отправить смену аватара в %s: %s", user_id, exc)
    return text


# ---------- company radar ----------

def friend_rows(user_id):
    """Friends as snapshot dicts, ready for activity.shared_servers."""
    rows = []
    for friend in db.get_friends(user_id):
        rows.append(
            {
                "roblox_id": friend["roblox_id"],
                "username": friend["username"],
                "status": friend.get("last_status") or "unknown",
                "game": friend.get("last_game"),
                "place_id": friend.get("last_place_id"),
                "game_instance_id": friend.get("last_game_instance_id"),
                "playing": friend.get("last_playing"),
                "max_players": friend.get("last_max_players"),
            }
        )
    return rows


def notify_company(user_id):
    """Tell the chat when two or more friends are on the same server.

    One message per server, not more often than RADAR_COOLDOWN.
    """
    settings = db.get_notify_settings(user_id)
    if settings.get("quiet_enabled") and activity.in_quiet_hours(
        settings.get("quiet_start"),
        settings.get("quiet_end"),
        tz_offset=settings.get("tz_offset", 3),
    ):
        return 0
    groups = activity.shared_servers(friend_rows(user_id))
    now = time.time()
    sent = 0
    for group in groups["servers"]:
        key = "radar:{}:{}:{}".format(
            int(user_id), group.get("place_id"), group.get("game_instance_id") or ""
        )
        try:
            last = float(db.get_state(key) or 0)
        except (TypeError, ValueError):
            last = 0
        if now - last < RADAR_COOLDOWN:
            continue
        names = ", ".join(
            html.escape(friend["username"]) for friend in group["friends"]
        )
        text = f"🛰 {names} играют вместе в {html.escape(group.get('game') or 'игре')}."
        if group.get("playing") is not None:
            tail = f" Игроков: {format_number(group['playing'])}"
            if group.get("max_players"):
                tail += f" из {format_number(group['max_players'])}"
            text += tail + "."
        url = roblox_api.web_join_link(
            group.get("place_id"), group.get("game_instance_id")
        )
        keyboard = InlineKeyboardMarkup()
        if url:
            keyboard.add(InlineKeyboardButton("🎮 Join Game", url=url))
        try:
            bot.send_message(
                user_id,
                text,
                parse_mode="HTML",
                disable_web_page_preview=True,
                reply_markup=keyboard,
            )
        except Exception as exc:
            log.warning("Радар не отправился в %s: %s", user_id, exc)
            continue
        db.set_state(key, now)
        sent += 1
    return sent


def build_digest(user_id):
    """Daily summary: time, top games and a leaderboard."""
    settings = db.get_notify_settings(user_id)
    rows = db.get_friends(user_id)
    if not rows:
        return None
    ids = [row["roblox_id"] for row in rows]
    names = {int(row["roblox_id"]): row["username"] for row in rows}
    events = db.get_events_since(ids, hours=24)
    data = activity.digest_lines(
        events, names, tz_offset=settings.get("tz_offset", 3)
    )
    lines = [
        "📅 Дайджест за сутки",
        f"🎮 Всего в игре: {data['total_text']}",
        f"🕹 Сессий: {format_number(data['sessions'])}",
    ]
    if data["top_games"]:
        lines.append("Топ игр:")
        for row in data["top_games"]:
            lines.append(f"• {html.escape(row['game'] or '—')} — {row['text']}")
    if data["leaderboard"]:
        lines.append("Лидеры:")
        for index, row in enumerate(data["leaderboard"], 1):
            lines.append(
                f"{index}. {html.escape(row['username'])} — {row['text']}"
            )
    if not data["total_seconds"]:
        lines.append("За сутки никто не играл.")
    return "\n".join(lines)


def send_digest(chat_id):
    text = build_digest(chat_id) or "Список пуст. Добавьте друга в бота."
    bot.send_message(
        chat_id,
        text[:3900],
        parse_mode="HTML",
        disable_web_page_preview=True,
    )


def digest_loop(stop_event, tick=60):
    """Send the daily digest once per local day, at the chosen hour."""
    sent = {}
    log.info("Ежедневный дайджест запущен")
    while not stop_event.is_set():
        try:
            now = datetime.now(timezone.utc)
            for user_id in db.all_user_ids():
                settings = db.get_notify_settings(user_id)
                if not settings.get("digest_enabled"):
                    continue
                local = now.astimezone(
                    activity.user_tz(settings.get("tz_offset", 3))
                )
                if local.hour != settings.get("digest_hour", 20):
                    continue
                key = local.date().isoformat()
                if sent.get(user_id) == key:
                    continue
                sent[user_id] = key
                send_digest(user_id)
        except Exception:
            log.exception("Дайджест упал")
        stop_event.wait(tick)


def cookie_alert_text():
    return (
        "🍪 ROBLOX_COOKIE больше не работает.\n"
        "Обновите .ROBLOSECURITY в Render → Environment и перезапустите сервис.\n"
        "Пока cookie не обновлён, статусы будут «недоступны»."
    )


def cookie_loop(stop_event, tick=COOKIE_CHECK_SECONDS):
    """One alert when the cookie stops working, one log line when it is back."""
    if not ROBLOX_COOKIE:
        log.info("Монитор cookie выключен: ROBLOX_COOKIE пуст")
        return
    log.info("Монитор cookie запущен")
    while not stop_event.is_set():
        try:
            valid = api.check_cookie()
            state = db.get_state("cookie_alert")
            if valid is False and state != "sent":
                text = cookie_alert_text()
                for user_id in db.all_user_ids():
                    try:
                        bot.send_message(user_id, text)
                    except Exception as exc:
                        log.warning("Алерт cookie не ушёл в %s: %s", user_id, exc)
                db.set_state("cookie_alert", "sent")
                log.warning("ROBLOX_COOKIE отклонён Roblox")
            elif valid is True and state == "sent":
                db.set_state("cookie_alert", "")
                log.info("ROBLOX_COOKIE снова работает")
        except Exception:
            log.exception("Проверка cookie упала")
        if _adaptive_wait(stop_event, tick, 0):
            break


# ---------- backup ----------

def send_backup(message):
    """Send the whole database as a JSON file."""
    try:
        text = db.backup_json()
    except Exception as exc:
        log.exception("Бэкап не собрался")
        send_menu(
            message.chat.id, f"Не удалось собрать бэкап: {html.escape(str(exc))}."
        )
        return
    stream = io.BytesIO(text.encode("utf-8"))
    name = "tracker-backup-{}.json".format(
        datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    )
    stream.name = name
    bot.send_document(
        message.chat.id,
        stream,
        visible_file_name=name,
        caption="Бэкап базы. Сохраните файл в надёжном месте.",
    )


def ask_restore(message):
    bot.send_message(
        message.chat.id,
        "Отправьте JSON-файл бэкапа (его выдаёт команда /backup).",
        reply_markup=main_menu(),
    )


def restore_backup(message):
    """Load a JSON backup. Existing rows stay as they are."""
    document = getattr(message, "document", None)
    if not document:
        if (message.text or "").strip() in MENU_LABELS:
            handle_text(message)
            return
        send_menu(message.chat.id, "Нужен файл .json.")
        return
    name = (document.file_name or "").lower()
    if not name.endswith(".json"):
        send_menu(message.chat.id, "Нужен файл .json.")
        return
    try:
        info = bot.get_file(document.file_id)
        raw = bot.download_file(info.file_path)
        data = json.loads(raw.decode("utf-8"))
        written = db.import_state(data)
    except Exception as exc:
        log.exception("Бэкап не восстановился")
        send_menu(
            message.chat.id,
            f"Не удалось восстановить базу: {html.escape(str(exc))}.",
        )
        return
    total = sum(written.values())
    send_menu(
        message.chat.id,
        f"Бэкап загружен: строк {format_number(total)}. "
        "Записи, которые уже были, не изменились.",
    )


# {user_id: time} of the last 'Roblox gives no status' warning.
_LAST_NO_DATA = {}
# {(user_id, roblox_id): time} of the last look (clothes, gestures) check.
_LAST_AVATAR_CHECK = {}
# {(user_id, roblox_id): last status key we told the chat about}.
# One transition goes out once, even if two checks overlap.
_LAST_NOTICE = {}
# A saved row older than this is a restart, not a live change. The bot
# then records the new state without a push, so a restart sends no spam.
SNAPSHOT_FRESH_SECONDS = 15 * 60


def snapshot_is_fresh(friend, max_age=SNAPSHOT_FRESH_SECONDS):
    """True when the stored status of this friend is recent."""
    stamp = (friend or {}).get("updated_at")
    if not stamp:
        return False
    try:
        moment = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        return time.time() - moment.timestamp() <= max_age
    except (TypeError, ValueError):
        return False


def remembered_notice(user_id, roblox_id):
    return _LAST_NOTICE.get((int(user_id), int(roblox_id)))


def remember_notice(user_id, roblox_id, status):
    if len(_LAST_NOTICE) > 5000:
        _LAST_NOTICE.clear()
    _LAST_NOTICE[(int(user_id), int(roblox_id))] = status


def checker_loop(stop_event, tick=30):
    """Фоновый поток: проверяет каждый чат, когда вышел его интервал."""
    last_run = {}
    failures = 0
    log.info("Фоновая проверка запущена")
    while not stop_event.is_set():
        try:
            per_user = {}
            for friend in db.all_friends():
                per_user.setdefault(friend["user_id"], 0)
            now = time.time()
            for user_id in per_user:
                if _cooldown_wait() > 0.5:
                    break
                interval = max(FRIENDS_MIN_INTERVAL, db.get_interval(user_id))
                if now - last_run.get(user_id, 0) >= interval:
                    last_run[user_id] = now
                    checked = check_user(user_id, notify=True)
                    log.info(
                        "Проверка чата %s: статусов получено %s из %s",
                        user_id,
                        len(checked or []),
                        per_user.get(user_id, 0),
                    )
            db.record_worker_tick("friends")
            failures = failures + 1 if _cooldown_wait() > 0.5 else 0
        except Exception as exc:
            log.exception("Фоновая проверка упала")
            db.record_worker_tick("friends", database.safe_reason(exc))
            failures += 1
        if _adaptive_wait(stop_event, tick, failures):
            break
    log.info("Фоновая проверка остановлена")


# ---------- handlers ----------

def send_menu(chat_id, text):
    bot.send_message(
        chat_id,
        text,
        parse_mode="HTML",
        disable_web_page_preview=True,
        reply_markup=main_menu(chat_id),
    )


def handle_bug(message):
    """Complaint book in the bot: /bug <text>."""
    raw = (message.text or "").partition(" ")[2].strip()
    chat_id = message.chat.id
    if not raw:
        bot.send_message(
            chat_id,
            "Книга жалоб: напишите так — /bug короткий текст проблемы.",
        )
        return
    username = getattr(message.from_user, "username", None)
    try:
        report_id = db.add_report(chat_id, username, raw[:4000], "bot:/bug", None)
    except Exception as exc:
        log.warning("Жалоба не сохранена: %s", exc)
        bot.send_message(chat_id, "Не удалось сохранить жалобу. Попробуйте позже.")
        return
    if ADMIN_ID:
        try:
            bot.send_message(
                ADMIN_ID,
                f"📝 Жалоба из бота (id {report_id})\n"
                f"chat: {chat_id}\n"
                f"username: @{username or '—'}\n"
                f"text:\n{html.escape(raw[:3000])}",
                parse_mode="HTML",
                disable_web_page_preview=True,
            )
        except Exception as exc:
            log.warning("Жалоба не переслана владельцу: %s", exc)
    bot.send_message(chat_id, "Жалоба сохранена. Спасибо!")


def handle_admin(message):
    """Owner-only summary: all chats and the targets they track."""
    if not ADMIN_ID or int(message.from_user.id) != int(ADMIN_ID):
        return
    users = db.admin_users()
    counts = db.count_targets()
    lines = [
        "🛠 <b>Админ-панель</b>",
        f"Пользователей в боте: {format_number(db.count_users())}",
        f"Всего отслеживаемых целей: {format_number(counts['friends'] + counts['watch_games'])}",
        f"Друзей: {format_number(counts['friends'])} · избранных игр: {format_number(counts['watch_games'])}",
        "",
    ]
    for user in users:
        name = user.get("first_name") or ""
        if user.get("username"):
            name = (name + " @" + user["username"]).strip()
        head = f"👤 {html.escape(name or 'без имени')} · ID {format_number(user['user_id'])}"
        lines.append(head)
        lines.append(
            f"   Вход: {html.escape(str(user.get('first_seen') or '—'))} · "
            f"Активность: {html.escape(str(user.get('last_seen') or '—'))}"
        )
        friends = user.get("friends") or []
        if friends:
            lines.append("   Друзья:")
            for friend in friends:
                lines.append(
                    f"   • {html.escape(friend['username'])} (ID {format_number(friend['roblox_id'])})"
                )
        else:
            lines.append("   Друзья: нет")
        games = user.get("watch_games") or []
        places = user.get("place_watchers") or []
        if games or places:
            names = [f"{html.escape(g['name'])} ({format_number(g['place_id'])})" for g in games + places]
            lines.append("   Игры: " + ", ".join(names))
    text = "\n".join(lines)
    if len(text) > 3900:
        text = text[:3900] + "\n..."
    send_menu(message.chat.id, text)


def handle_start(message):
    try:
        user = message.from_user
        db.touch_user(
            message.chat.id,
            getattr(user, "username", None),
            getattr(user, "first_name", None),
            getattr(user, "last_name", None),
        )
    except Exception:
        log.warning("Не могу запомнить пользователя", exc_info=True)
    db.get_interval(message.chat.id)
    send_menu(
        message.chat.id,
        "🤖 <b>Roblox Friends Tracker</b> готов к работе.\n"
        "Слежу за статусами друзей и пишу, когда что-то меняется.",
    )


def handle_help(message):
    send_menu(message.chat.id, "Пользуйтесь кнопками ниже.")


PENDING_ADD_FRIEND = "add_friend"


def clean_identifier(text):
    """Nick from user input: no outer spaces and no leading @."""
    return (text or "").strip().lstrip("@")


def ask_add_friend(message):
    db.set_pending_input(message.chat.id, PENDING_ADD_FRIEND)
    bot.send_message(
        message.chat.id,
        "Отправьте ник или числовой ID игрока Roblox.\n"
        "Например: Roblox, 1 или 1 234 567.",
        reply_markup=main_menu(),
    )
    bot.register_next_step_handler(message, handle_add_input)


def handle_add_input(message):
    text = (message.text or "").strip()
    if text in MENU_LABELS or text.startswith("/"):
        db.clear_pending_input(message.chat.id)
        handle_text(message)
        return
    if not text:
        send_menu(
            message.chat.id,
            "Пустое сообщение. Отправьте ник ещё раз или нажмите кнопку меню.",
        )
        return
    # A pasted invite or share text is not a nickname.
    lowered = text.lower()
    if "\n" in text or "\r" in text or "sent from roblox friends tracker" in lowered or "roblox.com/" in lowered:
        send_menu(
            message.chat.id,
            "Это похоже на текст приглашения, а не на ник.\n"
            "Отправьте чистый ник или числовой ID игрока Roblox.\n"
            "Например: Roblox, 1 или 1 234 567.",
        )
        bot.register_next_step_handler(message, handle_add_input)
        return

    query = clean_identifier(text)
    clean = query.replace(",", "").replace(" ", "")
    try:
        user = api.resolve_user(clean)
    except roblox_api.RobloxNotFound as exc:
        lines = [
            f"Игрок «{html.escape(query)}» не найден по точному нику.",
            "Отправьте точный username из профиля Roblox (без пробелов), "
            "не display name.",
        ]
        candidates = (exc.candidates or [])[:3]
        if candidates:
            lines.append("Похожие игроки:")
            for candidate in candidates:
                lines.append(
                    f"• {html.escape(candidate['name'])} "
                    f"(ID {format_number(candidate['id'])})"
                )
            lines.append("Нажмите «Добавить друга» и отправьте точный ник.")
        log.info("Поиск «%s»: точного игрока нет, кандидатов %s", query, len(candidates))
        send_menu(message.chat.id, "\n".join(lines))
        return
    except roblox_api.RobloxAPIError as exc:
        reason = str(exc)
        lowered_reason = reason.lower()
        if reason == "not found":
            out = f"Игрок «{html.escape(query)}» не найден в Roblox."
        elif "rate limited" in lowered_reason:
            out = "Roblox сейчас ограничивает запросы. Подождите минуту и повторите."
        elif "timeout" in lowered_reason or "timed out" in lowered_reason or "network error" in lowered_reason:
            out = (
                "Roblox не ответил вовремя (таймаут). "
                "Проверьте соединение и отправьте ник ещё раз."
            )
        else:
            out = f"Ошибка Roblox API: {html.escape(reason)}. Попробуйте позже."
        log.warning("Поиск игрока «%s» не удался: %s", query, reason)
        send_menu(message.chat.id, out)
        return
    except Exception as exc:
        log.exception("Не удалось найти игрока")
        send_menu(
            message.chat.id,
            f"Не могу получить данные Roblox ({html.escape(str(exc) or 'ошибка')}). "
            "Отправьте ник ещё раз или нажмите кнопку меню.",
        )
        return

    try:
        added = db.add_friend(message.chat.id, user["id"], user["name"])
    except DatabaseError as exc:
        log.error("Не могу сохранить друга %s: %s", user["id"], exc)
        send_menu(
            message.chat.id,
            "Не могу сохранить друга: база данных не ответила. "
            "Повторите через минуту.",
        )
        return
    db.clear_pending_input(message.chat.id)
    if not added:
        send_menu(
            message.chat.id,
            f"{html.escape(user['name'])} (ID {format_number(user['id'])}) "
            "уже в вашем списке.",
        )
        return

    # Первый статус сохраняем без уведомления.
    try:
        snapshot = api.get_status(user["id"])
        db.save_snapshot(message.chat.id, user["id"], user["name"], snapshot)
        db.add_history(
            user["id"], snapshot.get("status") or "unknown",
            snapshot.get("game"), snapshot.get("place_id"),
        )
        line = f"Сейчас: {describe_snapshot(snapshot)}."
    except roblox_api.RobloxAPIError as exc:
        log.warning("Первый статус для %s не получен: %s", user["id"], exc)
        line = (
            "Статус пока не получен: Roblox не ответил "
            f"({html.escape(str(exc) or 'ошибка')}). "
            "Бот повторит запрос при следующей проверке."
        )

    send_menu(
        message.chat.id,
        f"Добавлен {html.escape(user['name'])} "
        f"(ID {format_number(user['id'])}).\n{line}",
    )


def show_friends(chat_id, notice=None):
    friends = db.get_friends(chat_id)
    if not friends:
        send_menu(chat_id, "Список пуст. Нажмите «Добавить друга».")
        return

    lines = [notice] if notice else []
    lines.append(f"Ваши друзья ({format_number(len(friends))}):")
    for friend in friends:
        snapshot = row_to_snapshot(friend)
        lines.append(
            f"• {html.escape(friend['username'])} "
            f"(ID {format_number(friend['roblox_id'])}) — "
            f"{describe_snapshot(snapshot)}"
        )
    text = "\n".join(lines)
    if len(text) > 3900:
        text = text[:3900] + "\n..."
    bot.send_message(
        chat_id,
        text,
        parse_mode="HTML",
        disable_web_page_preview=True,
        reply_markup=friends_keyboard(friends, chat_id),
    )


def send_friend_card(chat_id, roblox_id):
    """Карточка друга с аватаром и кнопками."""
    try:
        profile = api.get_profile(roblox_id)
    except roblox_api.RobloxAPIError as exc:
        log.warning("Профиль %s не получен: %s", roblox_id, exc)
        bot.send_message(
            chat_id,
            f"Не удалось получить профиль Roblox: {html.escape(str(exc))}.",
            reply_markup=main_menu(),
        )
        return

    text = build_profile_text(profile, profile.get("snapshot"))
    keyboard = friend_keyboard(roblox_id, chat_id, snapshot=profile.get("snapshot"))
    avatar = (profile.get("avatars") or {}).get("full")
    if avatar:
        try:
            bot.send_photo(
                chat_id,
                avatar,
                caption=text[:1024],
                parse_mode="HTML",
                reply_markup=keyboard,
            )
            return
        except Exception as exc:
            log.warning("Аватар не отправился: %s", exc)
    bot.send_message(
        chat_id,
        text,
        parse_mode="HTML",
        disable_web_page_preview=True,
        reply_markup=keyboard,
    )


def show_history(chat_id, roblox_id):
    friend = db.get_friend(chat_id, roblox_id)
    if not friend:
        bot.send_message(chat_id, "Этого игрока нет в вашем списке.")
        return
    events = db.get_history(roblox_id, hours=24, newest_first=False)
    text = build_history_text(friend["username"], events)
    bot.send_message(
        chat_id,
        text[:3900],
        parse_mode="HTML",
        disable_web_page_preview=True,
        reply_markup=friend_keyboard(
            roblox_id, chat_id, snapshot=row_to_snapshot(friend)
        ),
    )


def manual_check(message):
    chat_id = message.chat.id
    if db.count_friends(chat_id) == 0:
        send_menu(chat_id, "Список пуст. Нажмите «Добавить друга».")
        return

    results = check_user(chat_id, notify=False)
    if not results:
        send_menu(chat_id, "Roblox не ответил. Повторите проверку через минуту.")
        return

    if all(snapshot.get("status") == "unknown" for _, snapshot, _ in results):
        send_menu(
            chat_id,
            "Roblox не принял запрос статуса.\n"
            "Укажите ROBLOX_COOKIE в .env (значение .ROBLOSECURITY) "
            "и перезапустите бота.",
        )
        return

    lines = ["Результат проверки:"]
    for username, snapshot, change in results:
        lines.append(f"• {html.escape(username)} — {describe_snapshot(snapshot)}")
        if change:
            lines.append(f"  {change}")
    send_menu(chat_id, "\n".join(lines)[:3900])


def ask_interval(message):
    current = db.get_interval(message.chat.id)
    bot.send_message(
        message.chat.id,
        f"Текущий интервал: {format_number(current // 60)} мин.\n"
        "Отправьте новый интервал в минутах (от 1 до 1440).",
        reply_markup=main_menu(),
    )
    bot.register_next_step_handler(message, handle_interval_input)


def handle_interval_input(message):
    text = (message.text or "").strip()
    if text in MENU_LABELS:
        handle_text(message)
        return
    try:
        minutes = int(text.replace(",", "").replace(" ", ""))
    except ValueError:
        send_menu(message.chat.id, "Нужно целое число минут, например 10.")
        return
    if minutes < 1 or minutes > 1440:
        send_menu(message.chat.id, "Интервал должен быть от 1 до 1440 минут.")
        return
    seconds = db.set_interval(message.chat.id, minutes * 60)
    send_menu(
        message.chat.id,
        f"Интервал сохранён: {format_number(seconds // 60)} мин.",
    )


def show_mini_app(message):
    url = mini_app_url(message.chat.id)
    if not url:
        bot.send_message(
            message.chat.id,
            "Mini App пока не настроен.\n\n"
            "1. Откройте .env.\n"
            "2. Добавьте строку WEBAPP_URL=https://ваш-домен\n"
            "3. Перезапустите бота.\n\n"
            "Telegram открывает Mini App только по HTTPS-ссылке. "
            "Порт сервера задаётся в WEBAPP_PORT (по умолчанию 3000).\n\n"
            f"Локально страница доступна по адресу "
            f"http://127.0.0.1:{WEBAPP_PORT}/",
            reply_markup=main_menu(),
        )
        return

    keyboard = InlineKeyboardMarkup()
    keyboard.add(
        InlineKeyboardButton("📱 Открыть Mini App", web_app=WebAppInfo(url=url))
    )
    bot.send_message(
        message.chat.id,
        "Mini App: ваши друзья, аватары и история в одном окне.",
        reply_markup=keyboard,
    )


def handle_text(message):
    text = (message.text or "").strip()
    # The ask state lives in the database, so it survives a restart and
    # still catches the answer when the in-memory step handler is gone.
    try:
        pending = db.get_pending_input(message.chat.id)
    except PendingStateError:
        log.error("Состояние ожидаемого ввода недоступно для %s", message.chat.id)
        send_menu(
            message.chat.id,
            "База данных не ответила: не могу прочитать состояние бота. "
            "Повторите через минуту.",
        )
        return
    if (
        pending == PENDING_ADD_FRIEND
        and text
        and text not in MENU_LABELS
        and not text.startswith("/")
    ):
        handle_add_input(message)
        return
    if text in MENU_LABELS:
        db.clear_pending_input(message.chat.id)
    if text == "/start":
        handle_start(message)
    elif text == "/help":
        handle_help(message)
    elif text == MENU_ADD:
        ask_add_friend(message)
    elif text == MENU_LIST:
        show_friends(message.chat.id)
    elif text == MENU_CHECK:
        manual_check(message)
    elif text == MENU_INTERVAL:
        ask_interval(message)
    elif text == MENU_NOTIFY:
        show_notify(message.chat.id)
    elif text == MENU_MINI:
        show_mini_app(message)
    elif text == "/digest":
        send_digest(message.chat.id)
    elif text == "/backup":
        send_backup(message)
    elif text == "/restore":
        ask_restore(message)
    elif text.split("@")[0] == "/admin":
        handle_admin(message)
    else:
        send_menu(message.chat.id, "Пользуйтесь кнопками ниже.")


def handle_callback(call):
    chat_id = call.message.chat.id
    action, _, value = (call.data or "").partition(":")
    try:
        roblox_id = int(value) if value else None
    except ValueError:
        roblox_id = None

    if action == "remove" and roblox_id:
        removed = db.remove_friend(chat_id, roblox_id)
        bot.answer_callback_query(
            call.id,
            "Удалён из списка." if removed else "Этого игрока нет в списке.",
        )
        show_friends(chat_id)
    elif action == "profile" and roblox_id:
        bot.answer_callback_query(call.id, "Загружаю профиль...")
        send_friend_card(chat_id, roblox_id)
    elif action == "history" and roblox_id:
        bot.answer_callback_query(call.id, "Загружаю историю...")
        show_history(chat_id, roblox_id)
    elif action == "refresh":
        bot.answer_callback_query(call.id, "Проверяю...")
        check_user(chat_id, notify=False)
        if roblox_id:
            send_friend_card(chat_id, roblox_id)
        else:
            show_friends(chat_id, notice="Данные обновлены.")
    elif action == "notif":
        if value == "mode":
            current = db.get_notify_settings(chat_id)["watch_mode"]
            mode = db.set_watch_mode(
                chat_id, "all" if current == "watch" else "watch"
            )
            bot.answer_callback_query(
                call.id,
                "Только избранные игры." if mode == "watch" else "Все игры.",
            )
            show_notify(chat_id)
        elif value == "quiet":
            current = db.get_notify_settings(chat_id)["quiet_enabled"]
            state = db.set_quiet_hours(chat_id, enabled=not current)
            bot.answer_callback_query(
                call.id,
                "Тихие часы включены." if state["enabled"] else "Тихие часы выключены.",
            )
            show_notify(chat_id)
        elif value == "time":
            bot.answer_callback_query(call.id, "Укажите время.")
            ask_quiet_time(call.message)
        elif value == "tz":
            bot.answer_callback_query(call.id, "Укажите часовой пояс.")
            ask_timezone(call.message)
        elif value == "avatar":
            current = db.get_notify_settings(chat_id).get("avatar_alerts", True)
            state = db.set_avatar_alerts(chat_id, enabled=not current)
            bot.answer_callback_query(
                call.id,
                "Уведомления об одежде и жестах включены."
                if state["enabled"]
                else "Уведомления об одежде и жестах выключены.",
            )
            show_notify(chat_id)
        elif value == "digest":
            current = db.get_notify_settings(chat_id)["digest_enabled"]
            state = db.set_digest(chat_id, enabled=not current)
            bot.answer_callback_query(
                call.id,
                "Дайджест включён." if state["enabled"] else "Дайджест выключен.",
            )
            show_notify(chat_id)
        else:
            bot.answer_callback_query(call.id, "Неизвестная настройка.")
    elif action == "watch" and roblox_id:
        name = db.game_name(roblox_id)
        added = db.add_watch_game(chat_id, roblox_id, name)
        bot.answer_callback_query(
            call.id,
            "Игра добавлена в избранные." if added else "Эта игра уже в списке.",
        )
        show_notify(chat_id)
    elif action == "unwatch" and roblox_id:
        removed = db.remove_watch_game(chat_id, roblox_id)
        bot.answer_callback_query(
            call.id, "Убрал из избранных." if removed else "Этой игры нет в списке."
        )
        show_notify(chat_id)
    else:
        bot.answer_callback_query(call.id, "Неизвестная команда.")


# ---------- startup ----------

def start_worker(target, name):
    stop_event = threading.Event()

    def runner():
        startup_line("STARTUP: worker %s starts (pid=%s)" % (name, os.getpid()))
        try:
            target(stop_event)
            startup_line("STARTUP: worker %s finished" % name)
        except BaseException:
            startup_line("STARTUP FAILED: worker %s crashed" % name)
            traceback.print_exc(file=sys.stdout)
            sys.stdout.flush()

    thread = threading.Thread(
        target=runner,
        name=name,
        daemon=True,
    )
    thread.start()
    return stop_event


def start_checker():
    return start_worker(checker_loop, "roblox-checker")


_POLLING_LOCK = threading.Lock()
_POLLING_STARTED = False


def process_label():
    """PID and command of this process, for a clear 409 log line."""
    command = " ".join(os.path.basename(part) for part in (sys.argv or []))
    return f"pid={os.getpid()} cmd={command or 'python bot.py'}"


def log_update(update):
    """One light line per incoming update, so the log shows traffic."""
    call = getattr(update, "callback_query", None)
    if call is not None:
        chat = getattr(getattr(call, "message", None), "chat", None)
        log.info(
            "UPDATE: type=callback_query data=%r chat_id=%s user_id=%s",
            (call.data or "")[:40],
            getattr(chat, "id", None),
            getattr(getattr(call, "from_user", None), "id", None),
        )
        return
    message = getattr(update, "message", None)
    if message is not None:
        text = message.text or ""
        log.info(
            "UPDATE: type=message chat_id=%s user_id=%s content=%s chars=%s text=%r",
            getattr(getattr(message, "chat", None), "id", None),
            getattr(getattr(message, "from_user", None), "id", None),
            getattr(message, "content_type", None),
            len(text),
            text[:60],
        )
        return
    log.info("UPDATE: type=other update_id=%s", getattr(update, "update_id", None))


def install_send_logging(bot_instance):
    """Log every failed reply and retry once without HTML if Telegram cannot parse it."""
    original = bot_instance.send_message

    def send_message(chat_id, text, **kwargs):
        try:
            return original(chat_id, text, **kwargs)
        except ApiTelegramException as exc:
            log.error(
                "REPLY FAILED: send_message chat_id=%s code=%s %s",
                chat_id,
                getattr(exc, "error_code", "?"),
                getattr(exc, "description", exc),
            )
            description = (getattr(exc, "description", "") or "").lower()
            if getattr(exc, "error_code", None) == 400 and "parse" in description:
                plain = html.unescape(re.sub(r"<[^>]+>", "", str(text)))
                retry_kwargs = dict(kwargs)
                retry_kwargs.pop("parse_mode", None)
                try:
                    log.info(
                        "REPLY RETRY: chat_id=%s without HTML parse mode", chat_id
                    )
                    return original(chat_id, plain, **retry_kwargs)
                except ApiTelegramException as retry_exc:
                    log.error(
                        "REPLY FAILED: send_message again chat_id=%s code=%s %s",
                        chat_id,
                        getattr(retry_exc, "error_code", "?"),
                        getattr(retry_exc, "description", retry_exc),
                    )
            raise

    bot_instance.send_message = send_message


def polling_loop():
    """Poll Telegram. One cycle per process. A 409 is not fatal: back off."""
    global _POLLING_STARTED
    with _POLLING_LOCK:
        if _POLLING_STARTED:
            log.error(
                "Polling уже идёт в этом процессе (%s). Второй цикл не запускаю.",
                process_label(),
            )
            return
        _POLLING_STARTED = True

    startup_line(
        "STARTUP: polling starts (token env var = BOT_TOKEN, %s)" % process_label()
    )

    # A bad token must stop the process with a clear message, not loop silently.
    try:
        me = bot.get_me()
        startup_line(
            "STARTUP: token accepted, bot @%s id=%s" % (me.username, me.id)
        )
    except ApiTelegramException as exc:
        if getattr(exc, "error_code", None) in (401, 404):
            startup_line(
                "STARTUP FAILED: Telegram rejected BOT_TOKEN (%s %s). "
                "Set a valid BOT_TOKEN from @BotFather."
                % (exc.error_code, exc.description)
            )
            traceback.print_exc(file=sys.stdout)
            sys.stdout.flush()
            raise SystemExit(1)
        log.warning("get_me не удался: %s", exc)
    except Exception as exc:
        log.warning("get_me не удался: %s", exc)

    # A webhook blocks getUpdates with 409. Drop it, but keep the updates.
    try:
        bot.delete_webhook(drop_pending_updates=False)
        log.info("Webhook удалён. Polling стартует в %s.", process_label())
    except Exception as exc:
        log.warning("delete_webhook не удался: %s", exc)

    delay = 10
    offset = None
    received = 0
    last_seen = time.time()
    while True:
        try:
            updates = bot.get_updates(
                offset=offset,
                timeout=30,
                allowed_updates=["message", "callback_query"],
            )
            for update in updates or []:
                offset = update.update_id + 1
                received += 1
                last_seen = time.time()
                log_update(update)
                # One bad update must not stop the loop or the replies.
                try:
                    bot.process_new_updates([update])
                except Exception:
                    log.exception(
                        "UPDATE FAILED: update_id=%s (%s)",
                        getattr(update, "update_id", None),
                        process_label(),
                    )
            if time.time() - last_seen > 300:
                log.info(
                    "Polling alive: no new updates for 5 min, updates received so far = %s (%s)",
                    received,
                    process_label(),
                )
                last_seen = time.time()
            delay = 10
        except (requests.exceptions.RequestException, ConnectionError) as exc:
            log.warning(
                "Сеть: %r. Повтор через 3 с (%s).", exc, process_label()
            )
            time.sleep(3)
            continue
        except ApiTelegramException as exc:
            code = getattr(exc, "error_code", None)
            if code in (401, 404):
                startup_line(
                    "STARTUP FAILED: Telegram rejected BOT_TOKEN (%s %s). "
                    "Set a valid BOT_TOKEN from @BotFather."
                    % (code, getattr(exc, "description", exc))
                )
                traceback.print_exc(file=sys.stdout)
                sys.stdout.flush()
                raise SystemExit(1)
            if code == 409:
                log.warning(
                    "Telegram 409 Conflict (%s): этот бот уже опрашивается другим "
                    "процессом. Повтор через %s с. /health продолжает работать.",
                    process_label(),
                    delay,
                )
                # Another copy may have set the webhook again.
                try:
                    bot.delete_webhook(drop_pending_updates=False)
                except Exception as hook_exc:
                    log.warning("Повторный delete_webhook не удался: %s", hook_exc)
            else:
                log.warning("Telegram вернул ошибку %s: %s", code, exc)
            time.sleep(delay)
            delay = min(delay * 2, 300)
        except Exception:
            log.exception("Polling упал (%s). Повтор через %s с.", process_label(), delay)
            time.sleep(delay)
            delay = min(delay * 2, 300)


def init_runtime():
    """Read the environment, connect the database and build the bot client.

    It starts no server and no worker, so both start modes share it:
    `python bot.py` and `gunicorn wsgi:app`.
    """
    global bot, db, api

    startup_line("STARTUP: runtime init, %s" % process_label())
    if not BOT_TOKEN:
        startup_line(
            "STARTUP FAILED: env var BOT_TOKEN is empty. "
            "Set BOT_TOKEN in Render -> Environment (or in .env locally)."
        )
        raise SystemExit(
            "BOT_TOKEN is empty: set the BOT_TOKEN environment variable."
        )

    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]{20,}", BOT_TOKEN):
        startup_line(
            "STARTUP FAILED: BOT_TOKEN has a wrong format. Expected <digits>:<secret> "
            "from @BotFather. Length = %s, source = %s. No other variable is read."
            % (len(BOT_TOKEN), BOT_TOKEN_SOURCE)
        )
        raise SystemExit(1)

    database_url = os.getenv("DATABASE_URL", "").strip()
    if database_url.startswith(("postgres://", "postgresql://")):
        # DATABASE_URL is set: PostgreSQL only. No silent SQLite fallback.
        log.info("DATABASE_URL задан. Работаю только через PostgreSQL.")
        db = TrackerDB(DB_PATH, database_url=database_url).init_db()
    else:
        db = TrackerDB(DB_PATH).init_db()
    log.info("Хранилище: %s", getattr(db, "name", "sqlite"))
    log.info("Путь к базе: %s", DB_PATH)
    if getattr(db, "name", "sqlite") == "sqlite":
        log.warning(
            "Постоянной базы нет: DATABASE_URL не задан, данные лежат в SQLite "
            "(%s). На хостинге без диска они исчезнут при перезапуске. "
            "Добавьте DATABASE_URL (PostgreSQL).",
            DB_PATH,
        )
    try:
        friends = db.all_friends()
        chats = {int(row["user_id"]) for row in friends}
        log.info(
            "Сохранённые цели: %s игроков у %s чатов.",
            len(friends),
            len(chats),
        )
    except Exception:
        log.warning("Не могу посчитать сохранённые цели", exc_info=True)

    api = roblox_api.RobloxAPI(cookie=ROBLOX_COOKIE)
    bot = TeleBot(BOT_TOKEN)
    install_send_logging(bot)

    if not ROBLOX_COOKIE:
        log.warning(
            "ROBLOX_COOKIE пуст. Roblox требует cookie для статусов, "
            "поэтому проверки будут отвечать «статус недоступен»."
        )

    bot.register_message_handler(handle_start, commands=["start"])
    bot.register_message_handler(handle_admin, commands=["admin"])
    bot.register_message_handler(handle_bug, commands=["bug"])
    bot.register_message_handler(handle_help, commands=["help"])
    bot.register_message_handler(handle_text, content_types=["text"])
    bot.register_message_handler(restore_backup, content_types=["document"])
    bot.register_callback_query_handler(handle_callback, func=lambda call: True)
    return db, api


_WORKERS_LOCK = threading.Lock()
_WORKERS_STARTED = False


def start_background_workers():
    """The checker and the small background loops. Start once per process."""
    global _WORKERS_STARTED
    with _WORKERS_LOCK:
        if _WORKERS_STARTED:
            log.error(
                "Фоновые воркеры уже запущены в этом процессе (%s). Второй набор не стартую.",
                process_label(),
            )
            return False
        _WORKERS_STARTED = True
    start_checker()
    start_worker(digest_loop, "digest")
    start_worker(cookie_loop, "roblox-cookie")
    start_worker(place_watch_loop, "place-watch")
    return True


def main():
    init_runtime()
    startup_line(
        "STARTUP: token env var = BOT_TOKEN only, set = %s, length = %s, source = %s, bot id = %s"
        % (bool(BOT_TOKEN), len(BOT_TOKEN), BOT_TOKEN_SOURCE, BOT_TOKEN.split(":")[0])
    )
    startup_line(
        "STARTUP: storage = %s, port = %s, host = %s"
        % (getattr(db, "name", "sqlite"), WEBAPP_PORT, WEBAPP_HOST)
    )
    log.info("Бот запущен. База: %s", DB_PATH)
    start_web_server(
        db, api, port=WEBAPP_PORT, host=WEBAPP_HOST, bot_token=BOT_TOKEN
    )
    startup_line("STARTUP: /health served by the Mini App server (PORT)")

    if public_webapp_url():
        log.info("Mini App URL: %s", mini_app_url())
    else:
        log.warning(
            "WEBAPP_URL не задан. Mini App работает локально на порту %s, "
            "но кнопка в Telegram не появится. Добавьте WEBAPP_URL=https://..."
            " в .env и перезапустите бота.",
            WEBAPP_PORT,
        )

    start_background_workers()
    polling_loop()


def run_or_report():
    """Run main(). A crash prints the full traceback to stdout and exits 1."""
    try:
        main()
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
        if exc.code and code != 1:
            startup_line("STARTUP FAILED: %s" % (exc.code,))
        raise
    except Exception:
        startup_line("STARTUP CRASHED")
        traceback.print_exc(file=sys.stdout)
        sys.stdout.flush()
        raise SystemExit(1)


if __name__ == "__main__":
    run_or_report()
