"""Thin client for the public Roblox APIs.

Endpoints used:
  users.roblox.com    - find a player by name or by id
  presence.roblox.com - online / in game status
  games.roblox.com    - game name and player count

All calls retry on 429 and 5xx with a small back-off. A hidden
presence is not an error: it becomes the status "hidden".
"""

import logging
import time

import requests

log = logging.getLogger(__name__)

USERS_URL = "https://users.roblox.com"
PRESENCE_URL = "https://presence.roblox.com"
GAMES_URL = "https://games.roblox.com"
FRIENDS_URL = "https://friends.roblox.com"
THUMBNAILS_URL = "https://thumbnails.roblox.com"
AVATAR_URL = "https://avatar.roblox.com"
BADGES_URL = "https://badges.roblox.com"
ECONOMY_URL = "https://economy.roblox.com"
CSRF_URL = "https://auth.roblox.com/v2/logout"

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


class RobloxAPIError(Exception):
    """A request failed for a reason the caller may show to a user."""


class RobloxAPI:
    def __init__(self, session=None, timeout=10, retries=3, sleep=time.sleep, cookie=None):
        self.timeout = timeout
        self.retries = max(1, int(retries))
        self.sleep = sleep
        # Roblox wants a login cookie for the presence endpoint.
        self.cookie = (cookie or "").strip() or None
        self._csrf_token = None
        self._asset_cache = {}
        self.session = session or requests.Session()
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

    # ---------- transport ----------

    def _request(self, method, url, **kwargs):
        last_error = "unknown error"
        for attempt in range(self.retries):
            try:
                resp = self.session.request(
                    method, url, timeout=self.timeout, **kwargs
                )
            except requests.RequestException as exc:
                last_error = f"network error: {exc}"
                log.warning("Request failed: %s", last_error)
                self.sleep(min(2 ** attempt, 5))
                continue

            token = resp.headers.get("x-csrf-token") or resp.headers.get(
                "X-CSRF-Token"
            )
            if token:
                self._csrf_token = token

            if resp.status_code == 429:
                retry_after = resp.headers.get("Retry-After")
                delay = float(retry_after) if retry_after else min(2 ** attempt, 10)
                last_error = "rate limited by Roblox"
                log.warning("Rate limited, retry in %.1fs", delay)
                self.sleep(min(delay, 15))
                continue

            if resp.status_code == 404:
                raise RobloxAPIError("not found")

            if resp.status_code >= 500:
                last_error = f"Roblox server error {resp.status_code}"
                log.warning(last_error)
                self.sleep(min(2 ** attempt, 5))
                continue

            if resp.status_code == 401:
                raise RobloxAPIError(AUTH_ERROR)

            if resp.status_code >= 400:
                raise RobloxAPIError(f"Roblox replied with HTTP {resp.status_code}")

            try:
                return resp.json()
            except ValueError:
                raise RobloxAPIError("Roblox sent a response that is not JSON")

        raise RobloxAPIError(last_error)

    # ---------- users ----------

    def get_user_by_id(self, roblox_id):
        data = self._request("GET", f"{USERS_URL}/v1/users/{int(roblox_id)}")
        if not isinstance(data, dict) or "id" not in data:
            raise RobloxAPIError("not found")
        return {"id": int(data["id"]), "name": data.get("name", ""), "displayName": data.get("displayName", "")}

    def get_user_by_name(self, username):
        payload = {"usernames": [username], "excludeBannedUsers": True}
        data = self._request("POST", f"{USERS_URL}/v1/usernames/users", json=payload)
        users = data.get("data") or []
        if users:
            user = users[0]
            return {"id": int(user["id"]), "name": user.get("name", username), "displayName": user.get("displayName", "")}

        # The exact name lookup found nothing. Search is a softer fallback.
        found = self._search_user(username)
        if found:
            return found
        raise RobloxAPIError("not found")

    def _search_user(self, username):
        try:
            data = self._request(
                "GET",
                f"{USERS_URL}/v1/users/search",
                params={"keyword": username, "limit": 10},
            )
        except RobloxAPIError:
            return None
        users = data.get("data") or []
        if not users:
            return None
        want = username.lower()
        for user in users:
            if str(user.get("name", "")).lower() == want:
                return {"id": int(user["id"]), "name": user["name"], "displayName": user.get("displayName", "")}
        user = users[0]
        return {"id": int(user["id"]), "name": user.get("name", username), "displayName": user.get("displayName", "")}

    def resolve_user(self, identifier):
        """Accept a username or a numeric user id. Return {id, name, displayName}."""
        text = str(identifier).strip().lstrip("@")
        if not text:
            raise RobloxAPIError("empty name")
        if text.isdigit():
            return self.get_user_by_id(int(text))
        return self.get_user_by_name(text)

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
            try:
                result[int(item.get("userId"))] = item
            except (TypeError, ValueError):
                continue
        return result

    # ---------- games ----------

    def get_game(self, universe_id):
        """Return {name, playing, max_players} or None when unavailable."""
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
        return {
            "name": game.get("name"),
            "playing": game.get("playing"),
            "max_players": _as_int(game.get("maxPlayers")),
        }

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
            return bool((data or {}).get("id"))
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

    def get_friend_count(self, roblox_id):
        """Number of friends of one player, or None."""
        try:
            data = self._request(
                "GET",
                f"{FRIENDS_URL}/v1/users/{int(roblox_id)}/friends/count",
            )
        except RobloxAPIError as exc:
            log.warning("Friend count failed for %s: %s", roblox_id, exc)
            return None
        count = (data or {}).get("count")
        return _as_int(count)

    def get_asset_prices(self, asset_ids):
        """{asset_id: price in Robux or None} for the avatar inspector."""
        prices = {}
        for raw in asset_ids:
            try:
                aid = int(raw)
            except (TypeError, ValueError):
                continue
            try:
                data = self._request(
                    "GET", f"{ECONOMY_URL}/v1/assets/{aid}/details"
                )
            except RobloxAPIError as exc:
                log.warning("Asset price failed for %s: %s", aid, exc)
                prices[aid] = None
                continue
            prices[aid] = _as_int((data or {}).get("PriceInRobux"))
        return prices

    def get_thumbnails(self, roblox_ids, kind="avatar", size=AVATAR_SIZE):
        """Return {roblox_id: image_url} for 'avatar' or 'avatar-headshot'."""
        ids = [int(i) for i in roblox_ids]
        if not ids:
            return {}
        try:
            data = self._request(
                "GET",
                f"{THUMBNAILS_URL}/v1/users/{kind}",
                params={
                    "userIds": ",".join(str(i) for i in ids),
                    "size": size,
                    "format": "Png",
                    "isCircular": "false",
                },
            )
        except RobloxAPIError as exc:
            log.warning("Thumbnail lookup failed: %s", exc)
            return {}
        urls = {}
        for item in data.get("data") or []:
            try:
                urls[int(item["targetId"])] = item.get("imageUrl")
            except (KeyError, TypeError, ValueError):
                continue
        return urls

    def get_avatars(self, roblox_id):
        """Full body image and headshot of one player."""
        rid = int(roblox_id)
        full = self.get_thumbnails([rid], kind="avatar", size=AVATAR_SIZE)
        head = self.get_thumbnails([rid], kind="avatar-headshot", size=AVATAR_SIZE)
        return {"full": full.get(rid), "headshot": head.get(rid)}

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
            if aid not in self._asset_cache:
                name = None
                try:
                    data = self._request(
                        "GET", f"{ECONOMY_URL}/v2/assets/{aid}/details"
                    )
                    name = (data or {}).get("Name") or (data or {}).get("name")
                except RobloxAPIError as exc:
                    log.warning("Asset %s details failed: %s", aid, exc)
                self._asset_cache[aid] = name
            items.append(
                {"id": aid, "name": self._asset_cache[aid] or f"предмет {aid}"}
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
            self._asset_cache[aid] = name
            items.append({"id": aid, "name": name})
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
        return badges[:limit]

    def get_profile(self, roblox_id, snapshot=None):
        """Everything a profile card shows, in one dict."""
        rid = int(roblox_id)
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
        return profile

    # ---------- snapshots ----------

    def snapshot_from_presence(self, presence, game_cache=None):
        """Turn one presence record into a snapshot for the database."""
        if not presence or presence.get("userPresenceType") is None:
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
