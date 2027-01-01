"""Thin client for the public Roblox APIs.

Endpoints used:
  users.roblox.com    - find a player by name or by id
  presence.roblox.com - online / in game status
  games.roblox.com    - game name and player count

All calls retry on 429 and 5xx with a small back-off. A hidden
presence is not an error: it becomes the status "hidden".
"""

import json
import logging
import re
import sys
import threading
import time
import uuid

import requests
from requests.adapters import HTTPAdapter

import config

log = logging.getLogger(__name__)

USERS_URL = "https://users.roblox.com"
PRESENCE_URL = "https://presence.roblox.com"
GAMES_URL = "https://games.roblox.com"
FRIENDS_URL = "https://friends.roblox.com"
THUMBNAILS_URL = "https://thumbnails.roblox.com"
AVATAR_URL = "https://avatar.roblox.com"
BADGES_URL = "https://badges.roblox.com"
ECONOMY_URL = "https://economy.roblox.com"
CATALOG_URL = "https://catalog.roblox.com"
CSRF_URL = "https://auth.roblox.com/v2/logout"
# Omni-search: one call for games, users and groups. Only Game rows are kept.
SEARCH_URL = "https://apis.roblox.com/search-api/omni-search"
# Older catalog search. It is the fallback when omni-search gives nothing.
LEGACY_SEARCH_URL = "https://games.roblox.com/v1/games/list"

# A free-text genre in Russian or English becomes a Roblox search query:
# ((words to look for), the search query). The first group wins.
GENRE_QUERIES = (
    (("побег из тюрьмы", "prison"), "prison"),
    (("блокс фрут", "blox fruits"), "blox fruits"),
    (("адопт", "adopt me"), "adopt me"),
    (
        (
            "хоррор", "хороп", "хорр", "ужас", "страшил", "horror",
            "scary", "doors", "двер", "mimic", "маньяк",
        ),
        "horror scary doors mimic",
    ),
    (
        (
            "качалка", "тренаж", "зал", "gym", "workout", "lifting",
            "strength", "muscle",
        ),
        "muscle legends gym lifting simulator",
    ),
    (("симулятор", "симул", "simulator", "sim"), "simulator"),
    (("паркур", "parkour", "паркоур", "parkor"), "obby parkour tower of hell"),
    (
        ("обби", "полоса препятств", "obbi", "obby", "tower of hell"),
        "obby parkour tower of hell",
    ),
    (("стрелял", "тир", "shooter", "fps", "gun", "шутер"), "shooter"),
    (("выжив", "survival", "survive"), "survival"),
    (("гонк", "racing", "race", "drive", "driving", "езда"), "racing drive"),
    (("ролев", "рп", "roleplay"), "roleplay"),
    (("башн", "tower"), "tower"),
    (("побег", "escape"), "escape"),
    (("тайкун", "tycoon", "бизнес"), "tycoon"),
    (("кликер", "clicker"), "clicker"),
    (("питомц", "pet", "пэт"), "pets"),
    (("ферм", "farm"), "farm"),
    (("зомб", "zombie"), "zombie"),
    (("аниме", "anime"), "anime"),
    (("драк", "битв", "fighting", "battle"), "battle"),
    (("майнкрафт", "minecraft"), "minecraft"),
    (("город", "city"), "city"),
)


# A word typed on the wrong keyboard layout, e.g. "rjhhjh" -> "хоррор".
_LAYOUT_EN_RU = str.maketrans(
    "qwertyuiop[]asdfghjkl;'zxcvbnm,./",
    "йцукенгшщзхъфывапролджэячсмитьбю.",
)
_LAYOUT_RU_EN = str.maketrans(
    "йцукенгшщзхъфывапролджэячсмитьбю.",
    "qwertyuiop[]asdfghjkl;'zxcvbnm,./",
)

# Local catalog: shown when every Roblox source is empty or fails, so the
# search never returns an empty screen. ((words to look for), [(place, name)]).
FALLBACK_CATALOG = (
    (
        ("хоррор", "хороп", "ужас", "страшил", "horror", "scary", "doors", "двер", "mimic"),
        (
            (6516141723, "Doors"),
            (4623386862, "Piggy"),
            (142823291, "Murder Mystery 2"),
        ),
    ),
    (
        ("качалка", "тренаж", "зал", "gym", "workout", "lifting", "muscle"),
        (
            (3623096087, "Muscle Legends"),
            (920587237, "Adopt Me!"),
        ),
    ),
    (
        ("паркур", "обби", "obby", "parkour", "tower of hell"),
        (
            (1962086868, "Tower of Hell"),
            (6516141723, "Doors"),
        ),
    ),
    (
        ("гонк", "racing", "race", "drive", "driving", "езда"),
        (
            (606849621, "Jailbreak"),
            (1224212277, "Mad City"),
        ),
    ),
    (
        ("стрелял", "shooter", "fps", "gun", "шутер"),
        (
            (292439477, "Phantom Forces"),
            (286090429, "Arsenal"),
        ),
    ),
    (
        ("симулятор", "simulator", "sim"),
        (
            (2753915549, "Blox Fruits"),
            (920587237, "Adopt Me!"),
        ),
    ),
    (
        ("побег", "prison", "тюрьм"),
        (
            (155615604, "Prison Life"),
            (606849621, "Jailbreak"),
        ),
    ),
)

# Well-known games, the last resort for a query with no genre.
POPULAR_FALLBACK = (
    (920587237, "Adopt Me!"),
    (4924922222, "Brookhaven RP"),
    (2753915549, "Blox Fruits"),
    (1962086868, "Tower of Hell"),
    (6516141723, "Doors"),
    (142823291, "Murder Mystery 2"),
    (606849621, "Jailbreak"),
    (370731277, "MeepCity"),
    (286090429, "Arsenal"),
    (3623096087, "Muscle Legends"),
)


def _edit_distance(left, right, limit=2):
    """Small Levenshtein distance, cut at limit to stay cheap."""
    if left == right:
        return 0
    if abs(len(left) - len(right)) > limit:
        return limit + 1
    previous = list(range(len(right) + 1))
    for i, ch in enumerate(left, 1):
        current = [i]
        for j, other in enumerate(right, 1):
            cost = 0 if ch == other else 1
            current.append(
                min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + cost)
            )
        if min(current) > limit:
            return limit + 1
        previous = current
    return previous[-1]


def _word_hit(raw, tokens, word):
    """True for a substring or a near spelling, e.g. "хороп" -> "хоррор"."""
    if not word:
        return False
    if word in raw:
        return True
    # Short words need an exact hit, or bob would match obby.
    if len(word) < 4:
        return False
    allowed = 1 if len(word) <= 5 else 2
    for token in tokens:
        if abs(len(token) - len(word)) > allowed:
            continue
        if _edit_distance(token, word, allowed) <= allowed:
            return True
    return False


def map_game_query(text):
    """A Roblox search query for a free-text genre in Russian or English.

    Spacing, case, ё/е, a near spelling ("хороп") and a wrong keyboard
    layout ("rjhhjh") all reach the same genre.
    """
    raw = " ".join(str(text or "").lower().replace("ё", "е").split())
    if not raw:
        return ""
    swapped = raw.translate(_LAYOUT_EN_RU)
    swapped_back = raw.translate(_LAYOUT_RU_EN)
    for candidate in (raw, swapped, swapped_back):
        tokens = re.findall(r"[\w\-]+", candidate)
        for words, query in GENRE_QUERIES:
            for word in words:
                if _word_hit(candidate, tokens, word.replace("ё", "е")):
                    return query
    # Latin gibberish on the Russian layout becomes readable words.
    if swapped != raw and re.search(r"[а-я]", swapped):
        return swapped[:80]
    return raw[:80]

def _rank_games(games, query, raw):
    """Order games by how well they match the name, description and genre.

    A rare word in the description outranks a popular game that only shares
    a common word with the query. Player count breaks ties.
    """
    items = [game for game in (games or []) if isinstance(game, dict)]
    if not items:
        return []
    words = {
        word
        for word in re.findall(r"[\w\-]+", ((raw or "") + " " + (query or "")).lower())
        if len(word) > 1
    }
    if not words:
        return items

    def score(game):
        name = str(game.get("name") or "").lower()
        text = " ".join(
            str(game.get(key) or "")
            for key in ("name", "description", "genre", "tags")
        ).lower()
        in_text = sum(1 for word in words if word in text)
        in_name = sum(1 for word in words if word in name)
        exact = 1 if name.strip() in (raw or "").strip().lower() else 0
        return (in_name, exact, in_text, _as_int(game.get("playing")) or 0)

    return sorted(items, key=score, reverse=True)


PROFILE_URL = "https://www.roblox.com/users/{}/profile"
GAME_URL = "https://www.roblox.com/games/{}"
# Deep links: the first one opens the Roblox app on the exact server.
JOIN_SCHEME = "roblox://experiences/start?placeId={place_id}"
JOIN_SCHEME_SERVER = (
    "roblox://experiences/start?placeId={place_id}&gameInstanceId={instance_id}"
)
# The https form works in any browser and opens the app too.
WEB_JOIN_URL = "https://www.roblox.com/games/start?placeId={place_id}"
WEB_JOIN_URL_SERVER = (
    "https://www.roblox.com/games/start?placeId={place_id}&gameInstanceId={instance_id}"
)


def _as_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def join_link(place_id, game_instance_id=None):
    """roblox:// link for the app, or None without a place id."""
    place_id = _as_int(place_id)
    if not place_id:
        return None
    instance_id = str(game_instance_id).strip() if game_instance_id else ""
    if instance_id:
        return JOIN_SCHEME_SERVER.format(place_id=place_id, instance_id=instance_id)
    return JOIN_SCHEME.format(place_id=place_id)


def web_join_link(place_id, game_instance_id=None):
    """https:// join link for buttons and browsers, or None."""
    place_id = _as_int(place_id)
    if not place_id:
        return None
    instance_id = str(game_instance_id).strip() if game_instance_id else ""
    if instance_id:
        return WEB_JOIN_URL_SERVER.format(place_id=place_id, instance_id=instance_id)
    return WEB_JOIN_URL.format(place_id=place_id)

# Avatar size for the profile card and the Mini App.
AVATAR_SIZE = "420x420"
THUMBNAIL_SIZE = "150x150"

PRESENCE_TYPES = {0: "offline", 1: "online", 2: "in_game", 3: "studio"}

# Price states of the avatar inspector.
PRICE_OK = "ok"
PRICE_FREE = "free"
PRICE_OFF_SALE = "off_sale"
PRICE_HIDDEN = "hidden"
# The request failed (for example a 429). The item is not known to be hidden.
PRICE_UNKNOWN = "unknown"

# A looked-up price stays in the local cache for this many seconds.
PRICE_CACHE_SECONDS = 900
# A public server page stays in the local cache for this many seconds, so the
# player counts have a real age for the "can change before you join" warning.
SERVER_CACHE_SECONDS = 15
# Short TTL caches: the Mini App opens much faster and hits 429 less often.
PROFILE_CACHE_SECONDS = 60
USER_CACHE_SECONDS = 300
GAMES_CACHE_SECONDS = 120
MEDIA_CACHE_SECONDS = 300
CACHE_MAX_ITEMS = 1000
# How many Roblox calls may run at once, and the hard wall for a game search.
REQUEST_SLOTS = 6
SEARCH_DEADLINE_SECONDS = 4.5

# Asset type ids of the economy API, as a fallback for a slot name.
ASSET_SLOTS = {
    8: "Hat",
    41: "Hair",
    42: "Face",
    43: "Neck",
    44: "Shoulder",
    45: "Front",
    46: "Back",
    47: "Waist",
    17: "Head",
    18: "Face",
    11: "Shirt",
    12: "Pants",
    2: "T-shirt",
    64: "T-shirt",
    65: "Pants",
    66: "Shirt",
    67: "Face Accessory",
    68: "Hair Accessory",
    69: "Neck Accessory",
    70: "Shoulder Accessory",
    71: "Front Accessory",
    72: "Back Accessory",
    73: "Waist Accessory",
    61: "Emote",
    24: "Animation",
    48: "Climb",
    49: "Death",
    50: "Fall",
    51: "Idle",
    52: "Jump",
    53: "Run",
    54: "Swim",
}


def _price_from_catalog(item):
    """(price, status) from one catalog items/details record."""
    item = item or {}
    status = str(item.get("priceStatus") or "").strip().lower()
    price = _as_int(item.get("price"))
    if price is None:
        price = _as_int(item.get("lowestPrice"))
    if status == "free" or price == 0:
        return 0, PRICE_FREE
    # Roblox says "Off Sale" for a normal item and "Closed" for some UGC.
    if status in ("off sale", "offsale", "closed", "no longer available"):
        return None, PRICE_OFF_SALE
    if price:
        return price, PRICE_OK
    return None, PRICE_HIDDEN


def diff_place_snapshot(old, new):
    """What changed between two place snapshots, as a small dict."""
    old = old or {}
    new = new or {}
    changes = {"name": None, "description": [], "badges": [], "updated": None}

    old_name = str(old.get("name") or "").strip()
    new_name = str(new.get("name") or "").strip()
    if old_name and new_name and old_name != new_name:
        changes["name"] = {"old": old_name, "new": new_name}

    old_desc = str(old.get("description") or "").strip()
    new_desc = str(new.get("description") or "").strip()
    if new_desc and new_desc != old_desc:
        known = {line.strip() for line in old_desc.splitlines() if line.strip()}
        for line in new_desc.splitlines():
            text = line.strip()
            if text and text not in known:
                changes["description"].append(text[:800])
        if not changes["description"]:
            added = new_desc[len(old_desc):].strip() if new_desc.startswith(old_desc) else new_desc
            if added:
                changes["description"].append(added[:800])

    known_badges = {
        str(badge.get("id") or badge.get("name"))
        for badge in old.get("badges") or []
    }
    for badge in new.get("badges") or []:
        key = str(badge.get("id") or badge.get("name"))
        if key not in known_badges and badge.get("name"):
            changes["badges"].append(str(badge.get("name"))[:120])

    old_updated = str(old.get("updated") or "").strip()
    new_updated = str(new.get("updated") or "").strip()
    if new_updated and new_updated != old_updated:
        changes["updated"] = new_updated
    return changes

STATUS_HIDDEN = {
    "status": "hidden", "game": None, "place_id": None, "playing": None,
    "max_players": None, "game_instance_id": None, "universe_id": None,
    "auth_required": False,
}
STATUS_UNAVAILABLE = {
    "status": "unknown", "game": None, "place_id": None, "playing": None,
    "max_players": None, "game_instance_id": None, "universe_id": None,
    "auth_required": False,
}
# Roblox refuses presence without a login cookie. The card explains why.
STATUS_NEEDS_COOKIE = dict(STATUS_UNAVAILABLE, auth_required=True)
STATUS_UNKNOWN = STATUS_HIDDEN
AUTH_ERROR = "authentication required"
COOKIE_HINT = "Статус скрыт — нужен ROBLOX_COOKIE в .env"
BADGE_HINT = "Значки Roblox не отдаются без входа — добавьте ROBLOX_COOKIE в .env"
BADGE_HINT_EN = "Roblox badges are not available now."
# The "Continue playing" row of the Roblox home page, for a logged-in user.
DISCOVERY_URL = "https://apis.roblox.com/discovery-api/omni-recommendation"
CONTINUE_TOPIC_ID = 100000003


class RobloxAPIError(Exception):
    """A request failed for a reason the caller may show to a user."""


class RobloxNotFound(RobloxAPIError):
    """Roblox has no user with this exact name. Similar names may help."""

    def __init__(self, query, candidates=None):
        super().__init__("not found")
        self.query = query
        self.candidates = list(candidates or [])


def _user_brief(item):
    """One user from a Roblox answer, or None for a broken item."""
    try:
        return {
            "id": int(item["id"]),
            "name": item.get("name") or "",
            "displayName": item.get("displayName") or "",
        }
    except (KeyError, TypeError, ValueError):
        return None


class RobloxAPI:
    def __init__(self, session=None, timeout=4, retries=3, sleep=time.sleep, cookie=None):
        # Hard wall for every Roblox call: 3-5 seconds keeps Render threads free.
        try:
            self.timeout = max(3.0, min(5.0, float(timeout)))
        except (TypeError, ValueError):
            self.timeout = 4.0
        # Adaptive cooldown after 429, 5xx or a network error. Every caller
        # shares it, so a busy loop slows down instead of hammering Roblox.
        self._cooldown_until = 0.0
        self._cooldown_lock = threading.Lock()
        self.retries = max(1, int(retries))
        self.sleep = sleep
        # Roblox wants a login cookie for the presence endpoint. One value
        # can carry the field name, quotes or spaces; strip them all.
        self.cookie = config.clean_cookie(cookie) or None
        self._csrf_token = None
        self.last_status = None
        self._cookie_logged = False
        self._asset_cache = {}
        self._price_status = {}
        # {asset_id: (price, status, timestamp)} - avoids repeat price calls.
        self._price_cache = {}
        self._price_now = time.time
        # Optional database (TrackerDB) for prices that outlive a restart.
        self.price_store = None
        # {(kind, ...): (expires_at, value)} for the frequent read calls.
        self._ttl_cache = {}
        self._ttl_lock = threading.Lock()
        # One request at a time per slot. A slow Roblox answer must not open
        # a hundred sockets.
        self._sem = threading.BoundedSemaphore(REQUEST_SLOTS)
        # Single flight: equal parallel searches share one set of calls.
        self._flight = {}
        self._flight_lock = threading.Lock()
        if session is not None:
            self.session = session
        else:
            self.session = requests.Session()
            # Keep-alive pool: a repeated call reuses the open connection.
            adapter = HTTPAdapter(pool_connections=10, pool_maxsize=REQUEST_SLOTS)
            self.session.mount("https://", adapter)
            self.session.mount("http://", adapter)
        self.session.headers.update(
            {
                "User-Agent": "RobloxTrackerBot/1.0",
                "Accept": "application/json",
            }
        )
        # Roblox hides badges and presence from guests. Send the login cookie
        # on every call when it is set.
        if self.cookie:
            self.session.headers["Cookie"] = f".ROBLOSECURITY={self.cookie}"

    # ---------- cache ----------

    def _cache_get(self, key):
        """Cached value, or None when it is missing or expired."""
        with self._ttl_lock:
            item = self._ttl_cache.get(key)
            if not item:
                return None
            expires, value = item
            if expires < time.time():
                self._ttl_cache.pop(key, None)
                return None
            return value

    def _cache_put(self, key, value, ttl):
        """Store a value for ttl seconds. None is never cached."""
        if value is None or ttl <= 0:
            return value
        with self._ttl_lock:
            if len(self._ttl_cache) >= CACHE_MAX_ITEMS:
                now = time.time()
                self._ttl_cache = {
                    k: v for k, v in self._ttl_cache.items() if v[0] >= now
                }
                if len(self._ttl_cache) >= CACHE_MAX_ITEMS:
                    self._ttl_cache.clear()
            self._ttl_cache[key] = (time.time() + ttl, value)
        return value

    # ---------- transport ----------

    def set_price_store(self, store):
        """Use a database for asset prices, so a restart keeps them."""
        self.price_store = store

    def cooldown_remaining(self):
        """Seconds until the next Roblox call may go out. Zero normally."""
        with self._cooldown_lock:
            return max(0.0, self._cooldown_until - time.time())

    def _set_cooldown(self, seconds):
        """Wait at least seconds before the next call to Roblox."""
        try:
            seconds = float(seconds)
        except (TypeError, ValueError):
            return
        if seconds <= 0:
            return
        with self._cooldown_lock:
            until = time.time() + min(seconds, 30.0)
            if until > self._cooldown_until:
                self._cooldown_until = until

    def _flight_lock_for(self, key):
        """The lock of one in-flight key, so twins wait instead of repeat."""
        with self._flight_lock:
            lock = self._flight.get(key)
            if lock is None:
                if len(self._flight) > 200:
                    self._flight.clear()
                lock = threading.Lock()
                self._flight[key] = lock
            return lock

    def _request(self, method, url, **kwargs):
        timeout = kwargs.pop("timeout", None) or self.timeout
        last_error = "unknown error"
        csrf_retried = False
        attempt = 0
        budget = self.retries
        while attempt < budget:
            attempt += 1
            wait = self.cooldown_remaining()
            if wait > 0.05:
                self.sleep(min(wait, 30.0))
            try:
                with self._sem:
                    resp = self.session.request(
                        method, url, timeout=timeout, **kwargs
                    )
            except requests.RequestException as exc:
                last_error = f"network error: {exc}"
                log.warning("Request failed: %s", last_error)
                pause = min(2 ** (attempt - 1), 5)
                self._set_cooldown(pause * 2)
                self.sleep(pause)
                continue

            self.last_status = resp.status_code
            token = resp.headers.get("x-csrf-token") or resp.headers.get(
                "X-CSRF-Token"
            )
            if token:
                self._csrf_token = token

            # Log the status of every answer. The path has no query string, so
            # no cookie or token can reach the log.
            path = url.split("?", 1)[0]
            if resp.status_code >= 400:
                log.warning(
                    "Roblox %s %s -> HTTP %s", method, path, resp.status_code
                )
            else:
                log.info(
                    "Roblox %s %s -> HTTP %s", method, path, resp.status_code
                )

            # A POST (catalog details, presence) may answer 403 with the
            # matching X-CSRF-Token. Send the same Cookie and User-Agent
            # again with that token, once.
            if (
                resp.status_code == 403
                and token
                and not csrf_retried
                and method.upper() in ("POST", "PUT", "PATCH", "DELETE")
            ):
                csrf_retried = True
                self._csrf_token = token
                retry_headers = dict(kwargs.get("headers") or {})
                retry_headers["X-CSRF-TOKEN"] = token
                # Same cookie and same user agent as the first try.
                if self.cookie:
                    retry_headers.setdefault(
                        "Cookie", f".ROBLOSECURITY={self.cookie}"
                    )
                agent = getattr(self.session, "headers", None) or {}
                if agent.get("User-Agent"):
                    retry_headers.setdefault("User-Agent", agent["User-Agent"])
                kwargs["headers"] = retry_headers
                # The token retry does not use the normal attempt budget.
                budget += 1
                log.info("Roblox 403 with a CSRF token, retrying %s %s", method, path)
                continue

            if resp.status_code == 429:
                retry_after = resp.headers.get("Retry-After")
                delay = float(retry_after) if retry_after else min(2 ** (attempt - 1), 10)
                last_error = "rate limited by Roblox"
                self._set_cooldown(min(delay, 15) * 2)
                log.warning("Rate limited, retry in %.1fs", delay)
                self.sleep(min(delay, 15))
                continue

            if resp.status_code == 404:
                raise RobloxAPIError("not found (HTTP 404)")

            if resp.status_code >= 500:
                last_error = f"Roblox server error {resp.status_code}"
                log.warning(last_error)
                pause = min(2 ** (attempt - 1), 5)
                self._set_cooldown(pause * 2)
                self.sleep(pause)
                continue

            if resp.status_code == 401:
                raise RobloxAPIError(AUTH_ERROR)

            if resp.status_code >= 400:
                raise RobloxAPIError(f"Roblox replied with HTTP {resp.status_code}")

            try:
                data = resp.json()
            except ValueError:
                raise RobloxAPIError(
                    f"Roblox sent a response that is not JSON (HTTP {resp.status_code})"
                )
            # Roblox sometimes sends null, a bare list or a JSON string.
            # Every caller reads fields from a dict, so an empty answer is {}.
            if isinstance(data, str):
                try:
                    data = json.loads(data)
                except ValueError:
                    return {}
            return data if isinstance(data, dict) else {}

        raise RobloxAPIError(last_error)

    # ---------- users ----------

    def get_user_by_id(self, roblox_id):
        data = self._request("GET", f"{USERS_URL}/v1/users/{int(roblox_id)}")
        if not isinstance(data, dict) or "id" not in data:
            raise RobloxAPIError("not found")
        return {"id": int(data["id"]), "name": data.get("name", ""), "displayName": data.get("displayName", "")}

    def search_users(self, username, limit=10):
        """Roblox search candidates. A real Roblox failure is raised, not hidden."""
        text = str(username or "").strip().lstrip("@")
        if not text:
            return []
        data = self._request(
            "GET",
            f"{USERS_URL}/v1/users/search",
            params={"keyword": text, "limit": int(limit)},
        )
        items = data.get("data") if isinstance(data, dict) else None
        users = []
        for item in items or []:
            user = _user_brief(item)
            if user is not None:
                users.append(user)
        return users

    def find_users(self, identifier, limit=10):
        """Find one player: (exact user or None, similar users).

        A 429, 403, timeout or any other Roblox failure is raised as
        RobloxAPIError. "Nobody found" is a normal answer with None.
        """
        text = str(identifier or "").strip().lstrip("@")
        if not text:
            raise RobloxAPIError("empty name")
        if text.isdigit():
            return self.get_user_by_id(int(text)), []

        payload = {"usernames": [text], "excludeBannedUsers": True}
        data = self._request("POST", f"{USERS_URL}/v1/usernames/users", json=payload)
        items = data.get("data") if isinstance(data, dict) else None
        for item in items or []:
            user = _user_brief(item)
            if user is not None:
                return user, []

        # No exact username. Search gives similar players, never a blind pick.
        candidates = self.search_users(text, limit=limit)
        want = text.lower()
        for user in candidates:
            if user["name"].lower() == want:
                return user, candidates
        return None, candidates

    def get_user_by_name(self, username):
        user, candidates = self.find_users(username)
        if user is not None:
            return user
        raise RobloxNotFound(username, candidates)

    def resolve_user(self, identifier):
        """Accept a username or a numeric user id. Return {id, name, displayName}."""
        text = str(identifier).strip().lstrip("@")
        if not text:
            raise RobloxAPIError("empty name")
        key = ("user", text.lower())
        cached = self._cache_get(key)
        if cached is not None:
            return dict(cached)
        if text.isdigit():
            user = self.get_user_by_id(int(text))
        else:
            user = self.get_user_by_name(text)
        self._cache_put(key, dict(user), USER_CACHE_SECONDS)
        return user

    # ---------- presence ----------

    def _fetch_csrf_token(self):
        """Ask Roblox for a fresh X-CSRF-TOKEN. None when that fails."""
        if self._csrf_token:
            return self._csrf_token
        headers = {}
        if self.cookie:
            headers["Cookie"] = f".ROBLOSECURITY={self.cookie}"
        for method, url in (
            ("POST", CSRF_URL),
            ("GET", "https://www.roblox.com/home"),
        ):
            try:
                resp = self.session.request(
                    method, url, timeout=self.timeout, headers=headers or None
                )
            except Exception as exc:
                log.warning("CSRF request failed: %s", exc)
                continue
            token = resp.headers.get("x-csrf-token") or resp.headers.get(
                "X-CSRF-Token"
            )
            if token:
                self._csrf_token = token
                return token
        return None

    def get_presences(self, roblox_ids):
        """Return {roblox_id: presence dict}. A missing id means no data."""
        ids = [int(i) for i in roblox_ids]
        if not ids:
            return {}
        url = f"{PRESENCE_URL}/v1/presence/users"
        headers = {}
        if self.cookie:
            headers["Cookie"] = f".ROBLOSECURITY={self.cookie}"

        try:
            data = self._request("POST", url, json={"userIds": ids}, headers=headers or None)
        except RobloxAPIError as exc:
            message = str(exc)
            if not self.cookie or (message != AUTH_ERROR and "403" not in message):
                raise
            # A logged-in cookie still needs the matching CSRF token.
            token = self._csrf_token or self._fetch_csrf_token()
            if not token:
                raise
            headers["X-CSRF-TOKEN"] = token
            data = self._request("POST", url, json={"userIds": ids}, headers=headers)
            self._csrf_token = None  # a fresh token per check is safer

        result = {}
        for item in data.get("userPresences") or []:
            if not isinstance(item, dict):
                continue
            try:
                result[int(item.get("userId"))] = item
            except (TypeError, ValueError):
                continue
        return result

    # ---------- games ----------

    def get_game(self, universe_id):
        """Return {name, playing, max_players} or None when unavailable."""
        key = ("game", int(universe_id))
        cached = self._cache_get(key)
        if cached is not None:
            return dict(cached)
        try:
            data = self._request(
                "GET",
                f"{GAMES_URL}/v1/games",
                params={"universeIds": int(universe_id)},
            )
        except RobloxAPIError as exc:
            log.warning("Game lookup failed for %s: %s", universe_id, exc)
            return None
        games = data.get("data") or []
        if not games:
            return None
        game = games[0]
        info = {
            "name": game.get("name"),
            "playing": game.get("playing"),
            "max_players": _as_int(game.get("maxPlayers")),
        }
        self._cache_put(key, dict(info), GAMES_CACHE_SECONDS)
        return info

    def get_public_server(self, place_id, instance_id=None, pages=2):
        """Exact server of a place: {playing, max_players, id} or None.

        Without an instance id the first public page is used, which still
        gives a good idea of how full the servers are.
        """
        place_id = _as_int(place_id)
        if not place_id:
            return None
        instance_id = (str(instance_id).strip() if instance_id else "")
        wanted = instance_id.lower()
        fallback = None
        cursor = None
        for _ in range(max(1, int(pages))):
            params = {"sortOrder": "Asc", "limit": 100}
            if cursor:
                params["cursor"] = cursor
            try:
                data = self._request(
                    "GET",
                    f"{GAMES_URL}/v1/games/{place_id}/servers/Public",
                    params=params,
                )
            except RobloxAPIError as exc:
                log.warning("Server list failed for %s: %s", place_id, exc)
                return fallback
            for server in (data or {}).get("data") or []:
                info = {
                    "id": server.get("id"),
                    "playing": _as_int(server.get("playing")),
                    "max_players": _as_int(server.get("maxPlayers")),
                }
                if fallback is None:
                    fallback = info
                if wanted and str(server.get("id") or "").lower() == wanted:
                    return info
            cursor = (data or {}).get("nextPageCursor")
            if not cursor:
                break
        return fallback

    def get_universe_id(self, place_id):
        """Universe id of a place, or None."""
        place_id = _as_int(place_id)
        if not place_id:
            return None
        try:
            data = self._request(
                "GET",
                f"https://apis.roblox.com/universes/v1/places/{place_id}/universe",
            )
        except RobloxAPIError as exc:
            log.warning("Universe lookup failed for %s: %s", place_id, exc)
            return None
        return _as_int((data or {}).get("universeId"))

    def get_place_update_snapshot(self, place_id):
        """Universe id, name, description, updated stamp and badges of a place."""
        place_id = _as_int(place_id)
        if not place_id:
            return None
        universe_id = self.get_universe_id(place_id)
        if not universe_id:
            return None
        game = {}
        try:
            data = self._request(
                "GET",
                f"{GAMES_URL}/v1/games",
                params={"universeIds": universe_id},
            )
            games = (data or {}).get("data") or []
            game = games[0] if games else {}
        except RobloxAPIError as exc:
            log.warning("Place snapshot failed for %s: %s", place_id, exc)
        badges = []
        try:
            data = self._request(
                "GET",
                f"{BADGES_URL}/v1/universes/{universe_id}/badges",
                params={"limit": 50, "sortOrder": "Desc"},
            )
            for item in (data or {}).get("data") or []:
                badges.append(
                    {
                        "id": _as_int(item.get("id")),
                        "name": item.get("name"),
                    }
                )
        except RobloxAPIError as exc:
            log.warning("Badges failed for universe %s: %s", universe_id, exc)
        return {
            "place_id": place_id,
            "universe_id": universe_id,
            "name": game.get("name"),
            "description": game.get("description") or "",
            "updated": game.get("updated"),
            "badges": [badge for badge in badges if badge.get("name")],
        }

    def get_cookie_user_id(self):
        """Roblox id of the account behind the server cookie, or None."""
        if not self.cookie:
            return None
        key = "cookie_user_id"
        cached = self._cache_get(key)
        if cached is not None:
            return cached or None
        rid = None
        try:
            data = self._request(
                "GET",
                f"{USERS_URL}/v1/users/authenticated",
                headers={"Cookie": f".ROBLOSECURITY={self.cookie}"},
            )
            rid = _as_int((data or {}).get("id")) or None
        except RobloxAPIError as exc:
            log.info("Cookie account is unknown: %s", exc)
        self._cache_put(key, rid or 0, 600)
        return rid

    def get_recent_games(self, roblox_id, limit=10):
        """Recently played games of the linked account.

        Roblox shows the "Continue playing" row only to a logged-in account,
        so the cookie from the environment is required. The row belongs to
        the cookie account, so another linked id gets an honest empty list,
        never the games of a stranger. The answer is
        {'games': [...], 'status': 'ok'|'no_cookie'|'auth_denied'|'account_mismatch'|'empty'|'error'}.
        """
        rid = _as_int(roblox_id)
        out = {"games": [], "status": "error"}
        if not rid:
            return out
        if not self.cookie:
            log.info("Recent games of %s: no ROBLOX_COOKIE, using public data only", rid)
            out["status"] = "no_cookie"
            return out
        cookie_id = self.get_cookie_user_id()
        if cookie_id and int(cookie_id) != int(rid):
            log.info(
                "Recent games of %s: server cookie belongs to another account",
                rid,
            )
            out["status"] = "account_mismatch"
            return out
        try:
            data = self._request(
                "POST",
                DISCOVERY_URL,
                json={"pageType": "Home", "sessionId": uuid.uuid4().hex},
                headers={"Cookie": f".ROBLOSECURITY={self.cookie}"},
            )
        except RobloxAPIError as exc:
            message = str(exc)
            out["status"] = (
                "auth_denied"
                if ("401" in message or "403" in message or message == AUTH_ERROR)
                else "error"
            )
            log.warning("Recent games of %s failed: %s", rid, exc)
            return out
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except ValueError:
                data = {}
        universe_ids = []
        seen = set()
        for sort in (data or {}).get("sorts") or []:
            if not isinstance(sort, dict):
                continue
            topic = str(sort.get("topic") or "").lower()
            is_continue = sort.get("topicId") == CONTINUE_TOPIC_ID or (
                "continue" in topic or "продолж" in topic
            )
            if not is_continue:
                continue
            for item in sort.get("recommendationList") or []:
                if not isinstance(item, dict) or item.get("contentType") != "Game":
                    continue
                universe_id = _as_int(item.get("contentId"))
                if not universe_id or universe_id in seen:
                    continue
                seen.add(universe_id)
                universe_ids.append(universe_id)
        if not universe_ids:
            log.info("Recent games of %s: Roblox sent no continue row", rid)
            out["status"] = "empty"
            return out
        try:
            info = self._request(
                "GET",
                f"{GAMES_URL}/v1/games",
                params={"universeIds": ",".join(str(i) for i in universe_ids[:limit])},
            )
        except RobloxAPIError as exc:
            log.warning("Recent game names failed for %s: %s", rid, exc)
            out["status"] = "error"
            return out
        by_universe = {}
        for game in (info or {}).get("data") or []:
            by_universe[_as_int(game.get("id"))] = game
        for universe_id in universe_ids:
            game = by_universe.get(universe_id) or {}
            place_id = _as_int(game.get("rootPlaceId"))
            if not place_id:
                continue
            out["games"].append(
                {
                    "place_id": place_id,
                    "name": game.get("name") or f"place {place_id}",
                    "playing": _as_int(game.get("playing")),
                }
            )
            if len(out["games"]) >= limit:
                break
        out["status"] = "ok" if out["games"] else "empty"
        return out

    def get_user_games(self, roblox_id):
        """Favorite, created and recent games of a player."""
        rid = _as_int(roblox_id)
        result = {"favorites": [], "created": [], "recent": [], "recent_status": "no_cookie"}
        if not rid:
            return result
        key = ("user_games", rid)
        cached = self._cache_get(key)
        if cached is not None:
            return json.loads(json.dumps(cached))
        with self._flight_lock_for(key):
            cached = self._cache_get(key)
            if cached is not None:
                return json.loads(json.dumps(cached))
            sources = (
                ("favorites", f"{GAMES_URL}/v2/users/{rid}/favorite/games"),
                ("created", f"{GAMES_URL}/v2/users/{rid}/games"),
            )
            for group, url in sources:
                try:
                    data = self._request("GET", url, params={"limit": 25})
                except RobloxAPIError as exc:
                    log.warning("User games (%s) failed for %s: %s", group, rid, exc)
                    continue
                for game in (data or {}).get("data") or []:
                    place_id = _as_int(game.get("rootPlaceId") or game.get("placeId"))
                    if not place_id:
                        continue
                    result[group].append(
                        {
                            "place_id": place_id,
                            "name": game.get("name") or f"place {place_id}",
                            "playing": _as_int(game.get("playing")),
                        }
                    )
            recent = self.get_recent_games(rid)
            result["recent"] = recent["games"]
            result["recent_status"] = recent["status"]
            self._cache_put(key, json.loads(json.dumps(result)), GAMES_CACHE_SECONDS)
            return result

    def get_place_details(self, place_id):
        """Name, player count and the 'updated' stamp of a place."""
        universe_id = self.get_universe_id(place_id)
        if not universe_id:
            return None
        try:
            data = self._request(
                "GET",
                f"{GAMES_URL}/v1/games",
                params={"universeIds": universe_id},
            )
        except RobloxAPIError as exc:
            log.warning("Place details failed for %s: %s", place_id, exc)
            return None
        games = (data or {}).get("data") or []
        if not games:
            return None
        game = games[0]
        return {
            "place_id": int(place_id),
            "universe_id": universe_id,
            "name": game.get("name"),
            "playing": _as_int(game.get("playing")),
            "max_players": _as_int(game.get("maxPlayers")),
            "visits": _as_int(game.get("visits")),
            "updated": game.get("updated"),
            "created": game.get("created"),
            "url": GAME_URL.format(int(place_id)),
            "web_join_url": web_join_link(place_id),
        }

    def search_games(self, text, limit=12):
        """Cached, single-flight search that never returns an empty screen.

        One hard wall of SEARCH_DEADLINE_SECONDS covers every source. When
        all Roblox sources fail or time out, the local catalog answers.
        """
        limit = max(1, min(50, int(limit)))
        raw = " ".join(str(text or "").lower().replace("ё", "е").split())
        query = map_game_query(text)
        if not query:
            return {"games": [], "query": "", "ok": True, "reason": "empty query"}
        cache_key = ("game_search", raw, limit)
        cached = self._cache_get(cache_key)
        if cached is not None:
            return json.loads(json.dumps(cached))
        # Two equal searches share one set of Roblox calls.
        with self._flight_lock_for(cache_key):
            cached = self._cache_get(cache_key)
            if cached is not None:
                return json.loads(json.dumps(cached))
            box = {}

            def work():
                try:
                    box["value"] = self._search_games_direct(text, limit)
                except Exception as exc:  # a source failure is not a crash
                    box["error"] = exc

            worker = threading.Thread(target=work, daemon=True)
            worker.start()
            worker.join(SEARCH_DEADLINE_SECONDS)
            if "value" in box:
                result = box["value"]
            else:
                reason = "timeout" if "error" not in box else "source error"
                print(
                    "GAME_SEARCH_SLOW input=%r mapped=%r reason=%s"
                    % (raw[:60], query, reason),
                    file=sys.stderr,
                    flush=True,
                )
                result = {
                    "games": [],
                    "query": query,
                    "ok": False,
                    "reason": reason,
                }
            result = self._with_local_fallback(result, query, raw)
            if not result.get("games"):
                print(
                    "GAME_SEARCH_EMPTY input=%r mapped=%r ok=%s reason=%s"
                    % (
                        raw[:60],
                        query,
                        result.get("ok"),
                        result.get("reason") or "no rows",
                    ),
                    file=sys.stderr,
                    flush=True,
                )
            self._cache_put(cache_key, json.loads(json.dumps(result)), GAMES_CACHE_SECONDS)
            return result

    def _with_local_fallback(self, result, query, raw):
        """Fill a failed search from the trusted local catalog.

        A search that reached Roblox and found nothing stays empty: a rare
        word or a typo must not turn into a row of popular games.
        """
        result = dict(result or {})
        if result.get("games"):
            return result
        if result.get("ok"):
            result.setdefault("fallback", False)
            result.setdefault("reason", "no matches")
            return result
        words = [w for w in re.split(r"[^\w\-]+", (raw or "") + " " + (query or "")) if w]
        picked = None
        for genre_words, items in FALLBACK_CATALOG:
            for word in genre_words:
                if word in raw or any(_edit_distance(w, word, 2) <= 2 for w in words if len(w) > 3):
                    picked = items
                    break
            if picked:
                break
        if not picked:
            picked = POPULAR_FALLBACK
        games = []
        for place_id, name in list(picked)[:12]:
            games.append(
                {
                    "place_id": place_id,
                    "universe_id": None,
                    "name": name,
                    "playing": None,
                }
            )
        result["games"] = games
        result["fallback"] = True
        result["ok"] = True
        result["reason"] = result.get("reason") or "local catalog"
        return result

    def _search_games_direct(self, text, limit=12):
        """Roblox games for a genre or a description in Russian or English.

        Returns {'games': [{'place_id', 'universe_id', 'name', 'playing'}],
        'query': mapped query, 'ok': bool}. ok is False when Roblox failed,
        so the caller can tell an API error from "nothing found".
        """
        limit = max(1, min(50, int(limit)))
        raw = " ".join(str(text or "").lower().split())
        query = map_game_query(text)
        if not query:
            return {"games": [], "query": "", "ok": True}
        key = ("game_search", raw, limit)
        cached = self._cache_get(key)
        if cached is not None:
            return json.loads(json.dumps(cached))
        # The mapped genre first, then the words of the user, so a typo
        # that misses every genre still reaches the Roblox search.
        queries = []
        for candidate in (query, raw[:80]):
            if candidate and candidate not in queries:
                queries.append(candidate)
        universe_ids = []
        names = {}
        counts = {}
        direct = []
        seen_places = set()
        seen_universes = set()
        source_ok = False
        for candidate in queries:
            params = {
                "searchQuery": candidate,
                "pageToken": "",
                "sessionId": uuid.uuid4().hex,
                "pageType": "all",
            }
            try:
                data = self._request("GET", SEARCH_URL, params=params)
                source_ok = True
            except RobloxAPIError as exc:
                log.warning("Game search failed for %r: %s", candidate, exc)
                print(
                    "GAME_SEARCH_SOURCE_FAIL source=omni query=%r reason=%s"
                    % (candidate[:40], exc),
                    file=sys.stderr,
                    flush=True,
                )
                data = {}
            for item in (data or {}).get("searchResults") or []:
                if not isinstance(item, dict):
                    continue
                if str(item.get("contentType") or "").lower() != "game":
                    continue
                universe_id = _as_int(item.get("contentId") or item.get("universeId"))
                if not universe_id or universe_id in counts:
                    continue
                counts[universe_id] = _as_int(item.get("playerCount"))
                names[universe_id] = item.get("name")
                universe_ids.append(universe_id)
                if len(universe_ids) >= 50:
                    break
            if universe_ids:
                break
        # Second source: the older catalog search. It gives place ids directly.
        if not universe_ids:
            for candidate in queries:
                try:
                    data = self._request(
                        "GET",
                        LEGACY_SEARCH_URL,
                        params={
                            "model.keyword": candidate,
                            "model.maxRows": max(20, limit),
                            "model.sortOrder": "Relevance",
                        },
                    )
                    source_ok = True
                except RobloxAPIError as exc:
                    log.warning("Catalog game search failed for %r: %s", candidate, exc)
                    print(
                        "GAME_SEARCH_SOURCE_FAIL source=catalog query=%r reason=%s"
                        % (candidate[:40], exc),
                        file=sys.stderr,
                        flush=True,
                    )
                    data = {}
                for row in (data or {}).get("games") or []:
                    if not isinstance(row, dict):
                        continue
                    game = row.get("game") if isinstance(row.get("game"), dict) else row
                    place_id = _as_int(game.get("placeId") or game.get("place_id"))
                    item_universe = _as_int(game.get("universeId"))
                    if not place_id or place_id in seen_places:
                        continue
                    if item_universe and item_universe in seen_universes:
                        continue
                    seen_places.add(place_id)
                    if item_universe:
                        seen_universes.add(item_universe)
                    direct.append(
                        {
                            "place_id": place_id,
                            "universe_id": item_universe,
                            "name": game.get("name") or f"place {place_id}",
                            "playing": _as_int(
                                game.get("playerCount") or game.get("playing")
                            ),
                        }
                    )
                    if len(direct) >= limit:
                        break
                if direct:
                    break
        if not universe_ids:
            result = {
                "games": _rank_games(direct, query, raw)[:limit],
                "query": query,
                "ok": source_ok,
            }
            self._cache_put(key, json.loads(json.dumps(result)), GAMES_CACHE_SECONDS)
            return result
        by_universe = {}
        try:
            info = self._request(
                "GET",
                f"{GAMES_URL}/v1/games",
                params={
                    "universeIds": ",".join(str(i) for i in universe_ids[:50])
                },
            )
            for game in (info or {}).get("data") or []:
                by_universe[_as_int(game.get("id"))] = game
        except RobloxAPIError as exc:
            # The search rows already have names; the place id may miss.
            log.warning("Game search details failed for %r: %s", query, exc)
        games = []
        for universe_id in universe_ids:
            game = by_universe.get(universe_id) or {}
            place_id = _as_int(game.get("rootPlaceId"))
            if not place_id or place_id in seen_places:
                continue
            seen_places.add(place_id)
            seen_universes.add(universe_id)
            games.append(
                {
                        "place_id": place_id,
                        "universe_id": universe_id,
                        "name": game.get("name") or names.get(universe_id) or f"place {place_id}",
                        "description": game.get("description") or "",
                        "genre": game.get("genre") or "",
                        "playing": (
                            _as_int(game.get("playing"))
                            if game.get("playing") is not None
                            else counts.get(universe_id)
                        ),
                    }
                )
            if len(games) >= limit:
                break
        for item in direct:
            if len(games) >= limit:
                break
            item_universe = _as_int(item.get("universe_id"))
            if item["place_id"] in seen_places:
                continue
            if item_universe and item_universe in seen_universes:
                continue
            games.append(item)
        games = _rank_games(games, query, raw)[:limit]
        result = {"games": games, "query": query, "ok": source_ok or bool(games)}
        self._cache_put(key, json.loads(json.dumps(result)), GAMES_CACHE_SECONDS)
        return result

    def get_game_servers(self, place_id, sort_order="Asc", pages=1, limit=100):
        """Public server list of a place: emptiest (Asc) or fullest (Desc).

        Each item: id, playing, max_players, ping, fps, join links.
        """
        place_id = _as_int(place_id)
        if not place_id:
            return []
        order = "Desc" if str(sort_order).lower().startswith("desc") else "Asc"
        servers = []
        cursor = None
        for _ in range(max(1, int(pages))):
            params = {"sortOrder": order, "limit": int(limit)}
            if cursor:
                params["cursor"] = cursor
            try:
                data = self._request(
                    "GET",
                    f"{GAMES_URL}/v1/games/{place_id}/servers/Public",
                    params=params,
                )
            except RobloxAPIError as exc:
                log.warning("Server list failed for %s: %s", place_id, exc)
                break
            for server in (data or {}).get("data") or []:
                instance_id = server.get("id")
                servers.append(
                    {
                        "id": instance_id,
                        "playing": _as_int(server.get("playing")),
                        "max_players": _as_int(server.get("maxPlayers")),
                        "ping": _as_int(server.get("ping")),
                        "fps": server.get("fps"),
                        "join_url": join_link(place_id, instance_id),
                        "web_join_url": web_join_link(place_id, instance_id),
                    }
                )
            cursor = (data or {}).get("nextPageCursor")
            if not cursor:
                break
        servers.sort(
            key=lambda item: (
                item["playing"] if item["playing"] is not None else 0
            ),
            reverse=order == "Desc",
        )
        return servers

    def get_server_page(self, place_id, sort_order="Asc", cursor=None, limit=100, mode="free"):
        """Single-flight wrapper: equal parallel page calls share one answer."""
        place_id = _as_int(place_id)
        if not place_id:
            return [], None, None
        order = "Desc" if str(sort_order).lower().startswith("desc") else "Asc"
        mode = str(mode or "free").lower()
        if mode not in ("free", "empty", "almost"):
            mode = "free"
        key = (
            "server_page",
            place_id,
            order,
            str(cursor or ""),
            max(1, min(100, int(limit))),
            mode,
        )
        with self._flight_lock_for(key):
            return self._get_server_page_direct(
                place_id, sort_order, cursor, limit, mode
            )

    def _get_server_page_direct(
        self, place_id, sort_order="Asc", cursor=None, limit=100, mode="free"
    ):
        """One page of public servers: ([servers], next_page_cursor, fetched_at).

        The caller walks the pages itself, so it never asks for the whole
        list of a big game at once. A page stays in the local cache for
        SERVER_CACHE_SECONDS; fetched_at is the time of the Roblox answer, so
        the caller can show how old the player counts are. On a Roblox error
        fetched_at is None and the list is empty, which is not the same as a
        game with no public servers.
        """
        place_id = _as_int(place_id)
        if not place_id:
            return [], None, None
        order = "Desc" if str(sort_order).lower().startswith("desc") else "Asc"
        mode = str(mode or "free").lower()
        if mode not in ("free", "empty", "almost"):
            mode = "free"
        params = {"sortOrder": order, "limit": max(1, min(100, int(limit)))}
        # A search for free servers asks Roblox to skip full ones, and then
        # keeps only servers with a real free place (not just one slot).
        find_empty = order == "Asc"
        if find_empty:
            params["excludeFullGames"] = "true"
        if cursor:
            params["cursor"] = str(cursor)
        key = (
            "server_page", place_id, order, str(cursor or ""),
            params["limit"], mode,
        )
        cached = self._cache_get(key)
        if isinstance(cached, dict):
            return (
                [dict(item) for item in cached.get("servers") or []],
                cached.get("next"),
                cached.get("fetched_at"),
            )
        try:
            data = self._request(
                "GET",
                f"{GAMES_URL}/v1/games/{place_id}/servers/Public",
                params=params,
            )
        except RobloxAPIError as exc:
            log.warning(
                "Server page failed for %s (status is in the log above): %s",
                place_id,
                exc,
            )
            return [], None, None
        servers = []
        skipped = 0
        full_skipped = 0
        for server in (data or {}).get("data") or []:
            instance_id = str((server or {}).get("id") or "").strip()
            if not instance_id:
                # Without a job id the join link would send the player to a
                # random server, so such a row is not shown.
                skipped += 1
                continue
            playing = _as_int(server.get("playing"))
            max_players = _as_int(server.get("maxPlayers"))
            if find_empty:
                # playing < maxPlayers - 1: at least two free places.
                if (
                    playing is None
                    or not max_players
                    or playing >= max_players - 1
                ):
                    full_skipped += 1
                    continue
                if mode == "empty" and playing != 0:
                    full_skipped += 1
                    continue
                if mode == "almost" and playing > max(2, max_players // 5):
                    full_skipped += 1
                    continue
            servers.append(
                {
                    "id": instance_id,
                    "playing": playing,
                    "max_players": max_players,
                    "free_slots": (
                        max_players - playing
                        if max_players is not None and playing is not None
                        else None
                    ),
                    "ping": _as_int(server.get("ping")),
                    "fps": server.get("fps"),
                    "join_url": join_link(place_id, instance_id),
                    "web_join_url": web_join_link(place_id, instance_id),
                }
            )
        if skipped:
            log.warning(
                "Server page for %s: %s rows have no job id and are hidden",
                place_id,
                skipped,
            )
        if full_skipped:
            log.info(
                "Server page for %s: %s servers have no free place and are hidden",
                place_id,
                full_skipped,
            )
        servers.sort(
            key=lambda item: item["playing"] if item["playing"] is not None else 0,
            reverse=order == "Desc",
        )
        fetched_at = time.time()
        next_cursor = (data or {}).get("nextPageCursor") or None
        self._cache_put(
            key,
            {
                "servers": [dict(item) for item in servers],
                "next": next_cursor,
                "fetched_at": fetched_at,
            },
            SERVER_CACHE_SECONDS,
        )
        return servers, next_cursor, fetched_at

    def check_cookie(self):
        """True when the cookie is valid, False when Roblox rejects it.

        None means the answer is unknown (network problem, no cookie).
        """
        if not self.cookie:
            return False
        try:
            resp = self.session.get(
                f"{USERS_URL}/v1/users/authenticated",
                timeout=self.timeout,
                headers={"Cookie": f".ROBLOSECURITY={self.cookie}"},
            )
        except requests.RequestException as exc:
            log.warning("Cookie check failed: %s", exc)
            return None
        if resp.status_code == 200:
            try:
                data = resp.json()
            except ValueError:
                return None
            if not isinstance(data, dict):
                return None
            return bool(data.get("id"))
        if resp.status_code in (401, 403):
            return False
        return None

    # ---------- profile ----------

    def get_user_details(self, roblox_id):
        """Display name, creation date and ban flag of one player."""
        data = self._request("GET", f"{USERS_URL}/v1/users/{int(roblox_id)}")
        if not isinstance(data, dict) or "id" not in data:
            raise RobloxAPIError("not found")
        return {
            "id": int(data["id"]),
            "name": data.get("name", ""),
            "display_name": data.get("displayName") or data.get("name", ""),
            "created": data.get("created"),
            "is_banned": bool(data.get("isBanned")),
            "description": data.get("description") or "",
        }

    def get_counts(self, roblox_id):
        """Friends, followers and followings. A failed call gives None."""
        counts = {"friends": None, "followers": None, "followings": None}
        paths = {
            "friends": "friends/count",
            "followers": "followers/count",
            "followings": "followings/count",
        }
        for key, path in paths.items():
            url = f"{FRIENDS_URL}/v1/users/{int(roblox_id)}/{path}"
            try:
                data = self._request("GET", url)
                counts[key] = int((data or {}).get("count") or 0)
            except RobloxAPIError as exc:
                log.warning("Count %s failed for %s: %s", key, roblox_id, exc)
        return counts

    def _price_from_economy(self, asset_id):
        """(price, status) from the single-asset economy details.

        Both economy versions are tried, so classic body parts and classic
        clothing get a price too. A request error is not a hidden item: it
        becomes PRICE_UNKNOWN, so the caller can retry later instead of
        caching a wrong answer.
        """
        aid = int(asset_id)
        for url in (
            f"{ECONOMY_URL}/v1/assets/{aid}/details",
            f"{ECONOMY_URL}/v2/assets/{aid}/details",
        ):
            try:
                data = self._request("GET", url)
            except RobloxAPIError as exc:
                self._log_cookie_check()
                log.warning("Asset price failed for %s (%s): %s", aid, url, exc)
                continue
            data = data or {}
            if not data:
                log.warning("Asset price for %s is empty (%s)", aid, url)
                continue
            price = _as_int(data.get("PriceInRobux"))
            if price is None:
                price = _as_int(data.get("Price"))
            if price == 0:
                return 0, PRICE_FREE
            if price:
                return price, PRICE_OK
            if data.get("IsForSale") is False:
                return None, PRICE_OFF_SALE
        return None, PRICE_UNKNOWN

    def _cached_price(self, asset_id):
        """(price, status) from the price cache, or None when it is stale."""
        entry = self._price_cache.get(int(asset_id))
        if not entry:
            return None
        price, status, stamp = entry
        if self._price_now() - stamp > PRICE_CACHE_SECONDS:
            return None
        return price, status

    def _remember_price(self, asset_id, price, status):
        """Keep a price for PRICE_CACHE_SECONDS and publish its status."""
        aid = int(asset_id)
        self._price_cache[aid] = (price, status, self._price_now())
        self._price_status[aid] = status

    def _log_cookie_check(self):
        """One diagnostic line about the cookie. Never the cookie value."""
        if self._cookie_logged:
            return
        self._cookie_logged = True
        status = self.last_status if self.last_status is not None else "-"
        print(
            "COOKIE_CHECK loaded=%s len=%s status=%s"
            % (bool(self.cookie), len(self.cookie or ""), status),
            file=sys.stderr,
            flush=True,
        )

    def get_asset_prices(self, asset_ids):
        """{asset_id: price in Robux or None}, with a batch catalog call.

        Fresh prices come from self._price_cache, so a repeated lookup of the
        same item does not call Roblox again. The status of every item stays in
        self._price_status: ok, free, off_sale, hidden or unknown. "unknown"
        means the request failed (a 429 for example); it is not hidden and it
        is not cached.
        """
        prices = {}
        ids = []
        for raw in asset_ids:
            try:
                ids.append(int(raw))
            except (TypeError, ValueError):
                continue
        ids = sorted(set(ids))

        pending = []
        for aid in ids:
            cached = self._cached_price(aid)
            if cached is None:
                pending.append(aid)
                continue
            prices[aid], self._price_status[aid] = cached

        # The database keeps prices across a restart. Only fresh rows count.
        if self.price_store is not None and pending:
            try:
                stored = self.price_store.get_asset_prices(pending)
            except Exception as exc:
                log.warning("Price store read failed: %s", exc)
                stored = {}
            cutoff = self._price_now() - PRICE_CACHE_SECONDS
            for aid, entry in (stored or {}).items():
                if aid not in pending:
                    continue
                try:
                    price, status, checked_at = entry
                    checked_at = int(checked_at or 0)
                except (TypeError, ValueError):
                    continue
                if status not in (PRICE_OK, PRICE_FREE, PRICE_OFF_SALE):
                    continue
                if checked_at < cutoff:
                    continue
                prices[aid] = price
                self._remember_price(aid, price, status)
            pending = [aid for aid in pending if aid not in prices]

        batch_failed = 0
        resolved = []
        for start in range(0, len(pending), 100):
            chunk = pending[start:start + 100]
            try:
                data = self._request(
                    "POST",
                    f"{CATALOG_URL}/v1/catalog/items/details",
                    json={
                        "items": [
                            {"itemType": "Asset", "id": aid} for aid in chunk
                        ]
                    },
                )
            except RobloxAPIError as exc:
                # Do not retry each item right after a failed batch: that can
                # make a 429 worse. Mark the chunk unknown instead of hidden.
                log.warning(
                    "Catalog price batch failed for %s assets: %s",
                    len(chunk),
                    exc,
                )
                self._log_cookie_check()
                batch_failed += len(chunk)
                for aid in chunk:
                    prices.setdefault(aid, None)
                    self._price_status[aid] = PRICE_UNKNOWN
                continue
            self._log_cookie_check()
            entries = (data or {}).get("data") or []
            if not entries:
                log.warning(
                    "Catalog price answer is empty for %s assets", len(chunk)
                )
            for entry in entries:
                aid = _as_int((entry or {}).get("id"))
                if not aid:
                    continue
                price, status = _price_from_catalog(entry)
                prices[aid] = price
                self._remember_price(aid, price, status)
                if status != PRICE_UNKNOWN:
                    resolved.append((aid, price, status))

        # A second, cheaper call covers items the catalog did not return.
        for aid in pending:
            if aid in prices:
                continue
            price, status = self._price_from_economy(aid)
            prices[aid] = price
            if status == PRICE_UNKNOWN:
                self._price_status[aid] = status
            else:
                self._remember_price(aid, price, status)
                resolved.append((aid, price, status))

        for aid in ids:
            prices.setdefault(aid, None)
            # A missing answer is an API problem, not proof of a hidden item.
            self._price_status.setdefault(aid, PRICE_UNKNOWN)
        if ids:
            known = sum(
                1
                for aid in ids
                if self._price_status.get(aid) in (PRICE_OK, PRICE_FREE)
            )
            if not known:
                log.warning(
                    "Roblox returned no price for %s worn items (batch errors: %s)",
                    len(ids),
                    batch_failed,
                )
            failed = [aid for aid in ids if self._price_status.get(aid) == PRICE_UNKNOWN]
            if failed:
                log.warning(
                    "Price request failed for %s of %s items: %s",
                    len(failed),
                    len(ids),
                    failed[:20],
                )
        # Free, off-sale and priced items go to the database, so the next
        # process start does not ask Roblox again. An unknown price is never
        # stored: it is an API error, not a fact about the item.
        if self.price_store is not None and resolved:
            now = int(self._price_now())
            try:
                self.price_store.save_asset_prices(
                    [
                        (aid, price, status, now)
                        for aid, price, status in resolved
                    ]
                )
            except Exception as exc:
                log.warning("Price store write failed: %s", exc)
        # Keep the cache bounded: old entries are useless after their TTL.
        if len(self._price_cache) > CACHE_MAX_ITEMS:
            cutoff = self._price_now() - PRICE_CACHE_SECONDS
            for stale_key in [
                key for key, value in self._price_cache.items() if value[2] < cutoff
            ]:
                self._price_cache.pop(stale_key, None)
        return prices

    def _asset_meta(self, asset_id):
        """{'name': ..., 'slot': ...} of one asset, cached."""
        aid = int(asset_id)
        cached = self._asset_cache.get(aid)
        if isinstance(cached, dict) and cached.get("name"):
            return cached
        meta = {"name": None, "slot": None}
        try:
            data = self._request(
                "GET", f"{ECONOMY_URL}/v2/assets/{aid}/details"
            )
        except RobloxAPIError as exc:
            log.warning("Asset %s details failed: %s", aid, exc)
            data = None
        data = data or {}
        meta["name"] = data.get("Name") or data.get("name")
        type_id = _as_int(data.get("AssetTypeId"))
        if type_id:
            meta["slot"] = ASSET_SLOTS.get(type_id)
        if meta["name"]:
            self._asset_cache[aid] = meta
        return meta

    def get_outfit(self, roblox_id):
        """Worn items with name, slot, price and price status.

        Returns {'items': [...], 'total': int, 'count': int} or None.
        """
        wearing = self.get_currently_wearing(roblox_id)
        if wearing is None:
            return None
        items = []
        ids = []
        for item in wearing.get("items") or []:
            try:
                aid = int(item.get("id"))
            except (TypeError, ValueError):
                continue
            ids.append(aid)
            items.append(
                {
                    "id": aid,
                    "name": item.get("name"),
                    "slot": item.get("slot"),
                }
            )
        prices = self.get_asset_prices(ids) if ids else {}
        total = 0
        priced = 0
        unpriced = 0
        errored = 0
        off_sale = 0
        for item in items:
            aid = item["id"]
            price = prices.get(aid)
            status = self._price_status.get(aid, PRICE_HIDDEN)
            if not item.get("name") or not item.get("slot"):
                meta = self._asset_meta(aid)
                item["name"] = item.get("name") or meta.get("name")
                item["slot"] = item.get("slot") or meta.get("slot")
            if not item.get("name"):
                item["name"] = f"item {aid}"
            item["price"] = price
            item["price_status"] = status
            if price:
                total += int(price)
                priced += 1
            elif status == PRICE_FREE:
                priced += 1
            else:
                # Hidden, off-sale or unknown: the total skips it.
                unpriced += 1
                if status == PRICE_UNKNOWN:
                    errored += 1
                elif status == PRICE_OFF_SALE:
                    off_sale += 1
        return {
            "items": items,
            "total": total,
            "count": len(items),
            "priced": priced,
            "unpriced": unpriced,
            "errored": errored,
            "off_sale": off_sale,
        }

    def get_thumbnails(self, roblox_ids, kind="avatar", size=AVATAR_SIZE, refresh=False, diag=None):
        """Return {roblox_id: image_url} for 'avatar' or 'avatar-headshot'.

        refresh=True skips the cached URL, so a 404 or a broken image can get
        a fresh link from Roblox. diag, when given, is filled with one short
        reason per userId: the Roblox state or why no URL came back.
        """
        ids = [int(i) for i in roblox_ids]
        if not ids:
            return {}
        if diag is not None:
            try:
                diag.clear()
            except AttributeError:
                pass
        urls = {}
        missing = []
        for rid in ids:
            cached = None if refresh else self._cache_get(("thumb", kind, size, rid))
            if cached:
                urls[rid] = cached
                if diag is not None:
                    diag[rid] = "Completed (cache)"
            else:
                missing.append(rid)
        if not missing:
            return urls
        ids = missing
        # Roblox often answers Pending on the first look. Ask once more and
        # never store a pending, blocked or empty answer in the cache.
        bad_states = {"pending", "blocked", "error"}
        last_state = {rid: "нет ответа" for rid in ids}
        for attempt in range(2):
            batch = [rid for rid in ids if rid not in urls]
            if not batch:
                break
            if attempt:
                self.sleep(0.5)
            try:
                data = self._request(
                    "GET",
                    f"{THUMBNAILS_URL}/v1/users/{kind}",
                    params={
                        "userIds": ",".join(str(i) for i in batch),
                        "size": size,
                        "format": "Png",
                        "isCircular": "false",
                    },
                )
            except RobloxAPIError as exc:
                log.warning("Thumbnail lookup failed: %s", exc)
                for rid in batch:
                    last_state[rid] = f"ошибка запроса: {exc}"
                break
            seen = set()
            for item in data.get("data") or []:
                if not isinstance(item, dict):
                    continue
                try:
                    target = int(item["targetId"])
                    image = item.get("imageUrl") or ""
                except (KeyError, TypeError, ValueError):
                    continue
                if target not in batch:
                    continue
                seen.add(target)
                state = str(item.get("state") or "").strip().lower()
                if not image or state in bad_states:
                    last_state[target] = (
                        f"state={state or 'empty'}, imageUrl="
                        f"{'пустой' if not image else 'есть'}"
                    )
                    continue
                urls[target] = image
                self._cache_put(
                    ("thumb", kind, size, target), image, MEDIA_CACHE_SECONDS
                )
                if diag is not None:
                    diag[target] = "Completed"
            for rid in batch:
                if rid not in seen and rid not in urls:
                    last_state[rid] = "Roblox не вернул строку для userId"
            if all(rid in urls for rid in ids):
                break
        if diag is not None:
            for rid in ids:
                if rid not in urls:
                    diag[rid] = last_state.get(rid) or "нет ответа"
        return urls

    def get_avatars(self, roblox_id):
        """Full body image and headshot of one player."""
        rid = int(roblox_id)
        key = ("avatars", rid)
        cached = self._cache_get(key)
        if cached is not None:
            return dict(cached)
        full = self.get_thumbnails([rid], kind="avatar", size=AVATAR_SIZE)
        head = self.get_thumbnails([rid], kind="avatar-headshot", size=AVATAR_SIZE)
        avatars = {"full": full.get(rid), "headshot": head.get(rid)}
        if avatars["full"] or avatars["headshot"]:
            self._cache_put(key, dict(avatars), MEDIA_CACHE_SECONDS)
        return avatars

    # ---------- avatar look ----------

    def get_wearing_ids(self, roblox_id):
        """Asset ids that the player wears now. None when Roblox fails."""
        try:
            data = self._request(
                "GET", f"{AVATAR_URL}/v1/users/{int(roblox_id)}/currently-wearing"
            )
        except RobloxAPIError as exc:
            log.warning("Wearing lookup failed for %s: %s", roblox_id, exc)
            return None
        ids = []
        for raw in (data or {}).get("assetIds") or []:
            try:
                ids.append(int(raw))
            except (TypeError, ValueError):
                continue
        return sorted(set(ids))

    def get_asset_names(self, asset_ids):
        """[{'id': 1, 'name': 'Hat'}] for the given asset ids."""
        items = []
        for raw in asset_ids:
            try:
                aid = int(raw)
            except (TypeError, ValueError):
                continue
            meta = self._asset_meta(aid)
            items.append(
                {"id": aid, "name": meta.get("name") or f"предмет {aid}"}
            )
        return items

    def get_avatar_assets(self, roblox_id):
        """Look with names from one call. None when Roblox fails."""
        try:
            data = self._request(
                "GET", f"{AVATAR_URL}/v2/avatar/users/{int(roblox_id)}/avatar"
            )
        except RobloxAPIError as exc:
            log.warning("Full avatar lookup failed for %s: %s", roblox_id, exc)
            return None
        items = []
        for asset in (data or {}).get("assets") or []:
            try:
                aid = int(asset["id"])
            except (KeyError, TypeError, ValueError):
                continue
            name = asset.get("name") or f"предмет {aid}"
            slot = ((asset.get("assetType") or {}).get("name")) or None
            if slot is None:
                type_id = _as_int((asset.get("assetType") or {}).get("id"))
                if type_id:
                    slot = ASSET_SLOTS.get(type_id)
            self._asset_cache[aid] = {"name": name, "slot": slot}
            entry = {"id": aid, "name": name}
            if slot:
                entry["slot"] = slot
            items.append(entry)
        if not items:
            return None
        return {"asset_ids": sorted({item["id"] for item in items}), "items": items}

    def get_currently_wearing(self, roblox_id):
        """{'asset_ids': [...], 'items': [{'id', 'name'}]} or None."""
        full = self.get_avatar_assets(roblox_id)
        if full:
            return full
        ids = self.get_wearing_ids(roblox_id)
        if ids is None:
            return None
        return {"asset_ids": ids, "items": self.get_asset_names(ids)}

    # ---------- badges ----------

    def get_badges(self, roblox_id, limit=6):
        """Latest badges of a player. A failure gives an empty list."""
        key = ("badges", int(roblox_id), int(limit))
        cached = self._cache_get(key)
        if cached is not None:
            return list(cached)
        try:
            data = self._request(
                "GET",
                f"{BADGES_URL}/v1/users/{int(roblox_id)}/badges",
                params={"limit": int(limit), "sortOrder": "Desc"},
            )
        except RobloxAPIError as exc:
            log.warning("Badges failed for %s: %s", roblox_id, exc)
            return []
        badges = []
        for item in (data or {}).get("data") or []:
            badges.append(
                {
                    "name": item.get("name"),
                    "icon": item.get("iconImageUrl"),
                    "awarded": (item.get("awardedDate") or "")[:10] or None,
                }
            )
        badges = badges[:limit]
        self._cache_put(key, list(badges), MEDIA_CACHE_SECONDS)
        return badges

    def get_profile(self, roblox_id, snapshot=None):
        """Everything a profile card shows, in one dict."""
        rid = int(roblox_id)
        key = ("profile", rid)
        if snapshot is None:
            cached = self._cache_get(key)
            if cached is not None:
                return json.loads(json.dumps(cached))
        # Equal parallel card requests share one set of Roblox calls.
        with self._flight_lock_for(("profile", rid, bool(snapshot))):
            if snapshot is None:
                cached = self._cache_get(key)
                if cached is not None:
                    return json.loads(json.dumps(cached))
            profile = self.get_user_details(rid)
            profile["counts"] = self.get_counts(rid)
            profile["avatars"] = self.get_avatars(rid)
            profile["wearing"] = self.get_currently_wearing(rid)
            profile["badges"] = self.get_badges(rid)
            profile["profile_url"] = PROFILE_URL.format(rid)
            if snapshot is None:
                try:
                    snapshot = self.get_status(rid)
                except RobloxAPIError as exc:
                    log.warning("Status failed for %s: %s", rid, exc)
                    snapshot = dict(STATUS_UNAVAILABLE)
            profile["snapshot"] = snapshot
            if snapshot is not None and not profile.get("snapshot", {}).get("auth_required"):
                # Store a detached copy: callers may change their own result.
                try:
                    self._cache_put(key, json.loads(json.dumps(profile)), PROFILE_CACHE_SECONDS)
                except (TypeError, ValueError):
                    pass
            return profile

    # ---------- snapshots ----------

    def snapshot_from_presence(self, presence, game_cache=None):
        """Turn one presence record into a snapshot for the database."""
        if not isinstance(presence, dict) or presence.get("userPresenceType") is None:
            return dict(STATUS_HIDDEN)

        presence_type = int(presence.get("userPresenceType", 0))
        status = PRESENCE_TYPES.get(presence_type, "offline")
        place_id = _as_int(presence.get("placeId") or presence.get("rootPlaceId"))
        instance_id = presence.get("gameInstanceId") or None

        if status in ("offline", "online"):
            return {
                "status": status,
                "game": None,
                "place_id": None,
                "playing": None,
                "max_players": None,
                "game_instance_id": None,
                "universe_id": None,
            }

        universe_id = _as_int(presence.get("universeId") or presence.get("gameId"))
        game_name = presence.get("lastLocation")
        playing = None
        max_players = None
        if universe_id:
            cache = game_cache if game_cache is not None else {}
            key = int(universe_id)
            if key not in cache:
                cache[key] = self.get_game(key)
            info = cache[key]
            if info:
                game_name = info.get("name") or game_name
                playing = info.get("playing")
                max_players = info.get("max_players")
        return {
            "status": status,
            "game": game_name,
            "place_id": place_id,
            "playing": playing,
            "max_players": max_players,
            "game_instance_id": str(instance_id).strip() if instance_id else None,
            "universe_id": universe_id,
            "server_full": bool(
                playing is not None and max_players and playing >= max_players
            ),
        }

    def get_statuses(self, roblox_ids):
        """Return {roblox_id: snapshot} for many players with one presence call."""
        roblox_ids = [int(rid) for rid in roblox_ids]
        try:
            presences = self.get_presences(roblox_ids)
        except RobloxAPIError as exc:
            if str(exc) != AUTH_ERROR:
                raise
            # No login cookie: report an unknown status and keep the bot alive.
            log.warning(
                "Roblox presence needs a login cookie. Set ROBLOX_COOKIE in .env."
            )
            return {int(rid): dict(STATUS_NEEDS_COOKIE) for rid in roblox_ids}
        cache = {}
        return {
            int(rid): self.snapshot_from_presence(
                presences.get(int(rid)), game_cache=cache
            )
            for rid in roblox_ids
        }

    def get_status(self, roblox_id):
        return self.get_statuses([roblox_id])[int(roblox_id)]
