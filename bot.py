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

import html
import logging
import os
import threading
import time

from dotenv import load_dotenv
from telebot import TeleBot
from telebot.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

import activity
import roblox_api
from database import DEFAULT_INTERVAL, TrackerDB
from webserver import start_web_server

load_dotenv()

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("tracker")

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
DB_PATH = os.getenv("DB_PATH", "tracker.db")
ENV_INTERVAL = int(os.getenv("DEFAULT_INTERVAL_SECONDS", str(DEFAULT_INTERVAL)))
ROBLOX_COOKIE = os.getenv("ROBLOX_COOKIE", "").strip()

# Port for the Mini App server: PORT (hosting), then WEBAPP_PORT, then 8000.
WEBAPP_PORT = int(os.getenv("PORT") or os.getenv("WEBAPP_PORT") or "8000")
WEBAPP_HOST = os.getenv("WEBAPP_HOST", "0.0.0.0")


def public_webapp_url():
    """Current Mini App address from the environment. Never cached."""
    return (
        os.getenv("WEBAPP_URL", "").strip()
        or os.getenv("RENDER_EXTERNAL_URL", "").strip()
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
    lines = [f"👕 {html.escape(username)} сменил(а) аватар!"]
    if new_items:
        lines.append("Новое на аватаре:")
        for item in new_items[:8]:
            lines.append(f"• {html.escape(item.get('name') or 'предмет')}")
    if removed_count:
        lines.append(f"Снято предметов: {format_number(removed_count)}")
    if not new_items and not removed_count:
        lines.append("Набор вещей изменился.")
    return "\n".join(lines)


def mini_app_url(chat_id=None, roblox_id=None):
    """Ссылка на Mini App или None, если WEBAPP_URL не задан."""
    base = public_webapp_url()
    if not base:
        return None
    url = base.rstrip("/") + "/"
    params = []
    if chat_id:
        params.append(f"user_id={int(chat_id)}")
    if roblox_id:
        params.append(f"roblox_id={int(roblox_id)}")
    if params:
        url += "?" + "&".join(params)
    return url


# ---------- keyboards ----------

def main_menu():
    keyboard = ReplyKeyboardMarkup(resize_keyboard=True)
    keyboard.row(KeyboardButton(MENU_ADD), KeyboardButton(MENU_LIST))
    keyboard.row(KeyboardButton(MENU_CHECK), KeyboardButton(MENU_INTERVAL))
    keyboard.row(KeyboardButton(MENU_NOTIFY), KeyboardButton(MENU_MINI))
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
    if settings["quiet_enabled"]:
        quiet_now = activity.in_quiet_hours(
            settings["quiet_start"], settings["quiet_end"]
        )
        line = (
            f"Тихие часы: {settings['quiet_start']}–{settings['quiet_end']} (МСК)"
        )
        lines.append(line + (", сейчас тихо." if quiet_now else "."))
        if quiet_now:
            lines.append("Уведомления копятся в истории, но в чат не приходят.")
    else:
        lines.append("Тихие часы: выключены.")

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
    bot.send_message(
        message.chat.id,
        "Отправьте время тихих часов в формате 23:00-08:00 (по Москве).\n"
        f"Сейчас: {settings['quiet_start']}–{settings['quiet_end']}.",
        reply_markup=main_menu(),
    )
    bot.register_next_step_handler(message, handle_quiet_input)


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
        settings.get("quiet_start"), settings.get("quiet_end")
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

    results = []
    for friend in friends:
        new = statuses.get(friend["roblox_id"])
        if new is None:
            continue
        old = row_to_snapshot(friend)
        changed = status_key(old) != status_key(new)
        text = None
        if changed:
            spent = record_change(friend, old, new)
            if notify and old.get("status"):
                text = build_change_message(friend["username"], old, new, spent)
                if text and not notify_allowed(settings, new, watch_ids):
                    text = None
        if new.get("status") == "in_game" and new.get("place_id"):
            db.remember_game(new.get("place_id"), new.get("game"))
        db.save_snapshot(
            user_id, friend["roblox_id"], friend["username"], new
        )
        try:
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
        results.append((friend["username"], new, text))
    return results


def check_avatar(user_id, friend, notify=True):
    """Save the current look. Send a notice with a photo when it changed."""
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


def checker_loop(stop_event, tick=20):
    """Фоновый поток: проверяет каждый чат, когда вышел его интервал."""
    last_run = {}
    log.info("Фоновая проверка запущена")
    while not stop_event.is_set():
        try:
            per_user = {}
            for friend in db.all_friends():
                per_user.setdefault(friend["user_id"], 0)
            now = time.time()
            for user_id in per_user:
                interval = max(30, db.get_interval(user_id))
                if now - last_run.get(user_id, 0) >= interval:
                    last_run[user_id] = now
                    check_user(user_id, notify=True)
        except Exception:
            log.exception("Фоновая проверка упала")
        stop_event.wait(tick)
    log.info("Фоновая проверка остановлена")


# ---------- handlers ----------

def send_menu(chat_id, text):
    bot.send_message(
        chat_id,
        text,
        parse_mode="HTML",
        disable_web_page_preview=True,
        reply_markup=main_menu(),
    )


def handle_start(message):
    db.get_interval(message.chat.id)
    send_menu(
        message.chat.id,
        "🤖 <b>Roblox Friends Tracker</b> готов к работе.\n"
        "Слежу за статусами друзей и пишу, когда что-то меняется.",
    )


def handle_help(message):
    send_menu(message.chat.id, "Пользуйтесь кнопками ниже.")


def ask_add_friend(message):
    bot.send_message(
        message.chat.id,
        "Отправьте ник или числовой ID игрока Roblox.\n"
        "Например: Roblox, 1 или 1 234 567.",
        reply_markup=main_menu(),
    )
    bot.register_next_step_handler(message, handle_add_input)


def handle_add_input(message):
    text = (message.text or "").strip()
    if text in MENU_LABELS:
        handle_text(message)
        return
    if not text:
        send_menu(message.chat.id, "Пустое сообщение. Нажмите «Добавить друга» ещё раз.")
        return

    clean = text.replace(",", "").replace(" ", "")
    try:
        user = api.resolve_user(clean)
    except roblox_api.RobloxAPIError as exc:
        reason = str(exc)
        if reason == "not found":
            out = f"Игрок «{html.escape(text)}» не найден в Roblox."
        elif "rate limited" in reason:
            out = "Roblox сейчас ограничивает запросы. Подождите минуту и повторите."
        else:
            out = f"Ошибка Roblox API: {html.escape(reason)}. Попробуйте позже."
        send_menu(message.chat.id, out)
        return
    except Exception as exc:
        log.exception("Не удалось найти игрока")
        send_menu(message.chat.id, f"Не могу получить данные Roblox ({exc}).")
        return

    added = db.add_friend(message.chat.id, user["id"], user["name"])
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
        line = "Статус появится после следующей проверки."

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

def start_checker():
    stop_event = threading.Event()
    thread = threading.Thread(
        target=checker_loop,
        args=(stop_event,),
        name="roblox-checker",
        daemon=True,
    )
    thread.start()
    return stop_event


def main():
    global bot, db, api

    if not BOT_TOKEN:
        raise SystemExit(
            "BOT_TOKEN не задан. Скопируйте .env.example в .env и добавьте токен."
        )

    db = TrackerDB(DB_PATH).init_db()
    api = roblox_api.RobloxAPI(cookie=ROBLOX_COOKIE)
    bot = TeleBot(BOT_TOKEN)

    if not ROBLOX_COOKIE:
        log.warning(
            "ROBLOX_COOKIE пуст. Roblox требует cookie для статусов, "
            "поэтому проверки будут отвечать «статус недоступен»."
        )

    bot.register_message_handler(handle_start, commands=["start"])
    bot.register_message_handler(handle_help, commands=["help"])
    bot.register_message_handler(handle_text, content_types=["text"])
    bot.register_callback_query_handler(handle_callback, func=lambda call: True)

    log.info("Бот запущен. База: %s", DB_PATH)
    start_web_server(
        db, api, port=WEBAPP_PORT, host=WEBAPP_HOST, bot_token=BOT_TOKEN
    )

    if public_webapp_url():
        log.info("Mini App URL: %s", mini_app_url())
    else:
        log.warning(
            "WEBAPP_URL не задан. Mini App работает локально на порту %s, "
            "но кнопка в Telegram не появится. Добавьте WEBAPP_URL=https://..."
            " в .env и перезапустите бота.",
            WEBAPP_PORT,
        )

    start_checker()
    bot.infinity_polling(allowed_updates=["message", "callback_query"], timeout=30)


if __name__ == "__main__":
    main()
