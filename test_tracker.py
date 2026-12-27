"""Тесты Roblox-трекера. Сеть не используется: ответы Roblox подменяются.

Запуск: python3 -m unittest test_tracker -v
"""

import hashlib
import hmac
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

import activity
from bot import (
    build_change_message,
    build_history_text,
    build_profile_text,
    describe_snapshot,
    format_number,
    row_to_snapshot,
)
from database import TrackerDB, resolve_db_path
from roblox_api import RobloxAPI, RobloxAPIError
from webserver import create_app


class FakeResponse:
    def __init__(self, status_code=200, payload=None, headers=None):
        self.status_code = status_code
        self._payload = payload if payload is not None else {}
        self.headers = headers or {}

    def json(self):
        return self._payload


class FakeSession:
    """Answers requests by matching a part of the URL."""

    def __init__(self, rules):
        self.rules = list(rules)  # [(url_part, [FakeResponse, ...])]
        self.headers = {}
        self.calls = []

    def add(self, url_part, responses):
        """Add a rule. It goes first, so it wins over older rules."""
        self.rules.insert(0, (url_part, list(responses)))

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        for index, (part, responses) in enumerate(self.rules):
            if part in url and responses:
                response = responses.pop(0)
                if not responses:
                    self.rules.pop(index)
                return response
        raise AssertionError(f"No fake response for {method} {url}")


def make_api(session, retries=1, cookie=None):
    slept = []
    api = RobloxAPI(
        session=session, retries=retries, sleep=slept.append, cookie=cookie
    )
    return api, slept


PRESENCE_IN_GAME = {
    "userPresences": [
        {
            "userPresenceType": 2,
            "userId": 156,
            "placeId": 4483381587,
            "rootPlaceId": 4483381587,
            "gameId": 2753915549,
            "universeId": 2753915549,
            "lastLocation": "Blox Fruits",
        }
    ]
}

GAME_INFO = {
    "data": [
        {
            "id": 2753915549,
            "name": "Blox Fruits",
            "playing": 1234567,
            "visits": 40000000000,
        }
    ]
}

USER_DETAILS = {
    "id": 156,
    "name": "Roblox",
    "displayName": "Roblox",
    "created": "2006-02-27T21:06:40.3Z",
    "isBanned": False,
    "description": "Hi",
}

THUMBNAIL_DATA = {
    "data": [{"targetId": 156, "state": "Completed", "imageUrl": "https://img/156.png"}]
}


def iso_ago(**kwargs):
    return (datetime.now(timezone.utc) - timedelta(**kwargs)).isoformat(timespec="seconds")


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.folder.name, "tracker.db")
        self.db = TrackerDB(self.path).init_db()

    def tearDown(self):
        self.folder.cleanup()

    def test_init_creates_file_and_tables(self):
        self.assertTrue(os.path.exists(self.path))
        tables = self.db._connect().execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
        names = {row["name"] for row in tables}
        self.assertIn("friends", names)
        self.assertIn("settings", names)
        self.assertIn("status_history", names)

    def test_add_friend(self):
        self.assertTrue(self.db.add_friend(10, 156, "Roblox"))
        self.assertFalse(self.db.add_friend(10, 156, "Roblox"))  # duplicate
        friends = self.db.get_friends(10)
        self.assertEqual(len(friends), 1)
        self.assertEqual(friends[0]["roblox_id"], 156)
        self.assertEqual(friends[0]["username"], "Roblox")

    def test_friends_are_per_chat(self):
        self.db.add_friend(10, 156, "Roblox")
        self.db.add_friend(20, 156, "Roblox")
        self.assertEqual(self.db.count_friends(10), 1)
        self.assertEqual(self.db.count_friends(20), 1)
        self.assertEqual(len(self.db.all_friends()), 2)

    def test_remove_friend(self):
        self.db.add_friend(10, 156, "Roblox")
        self.assertTrue(self.db.remove_friend(10, 156))
        self.assertFalse(self.db.remove_friend(10, 156))
        self.assertEqual(self.db.get_friends(10), [])

    def test_interval_default_and_save(self):
        self.assertEqual(self.db.get_interval(10), 300)
        self.assertEqual(self.db.set_interval(10, 600), 600)
        self.assertEqual(self.db.get_interval(10), 600)

    def test_save_snapshot_keeps_last_status(self):
        self.db.add_friend(10, 156, "Roblox")
        self.db.save_snapshot(
            10,
            156,
            "Roblox",
            {"status": "in_game", "game": "Blox Fruits", "place_id": 4483381587},
        )
        row = self.db.get_friend(10, 156)
        self.assertEqual(row["last_status"], "in_game")
        self.assertEqual(row["last_game"], "Blox Fruits")
        self.assertEqual(row["last_place_id"], 4483381587)
        self.assertTrue(row["updated_at"])

    def test_history_round_trip(self):
        self.db.add_history(156, "in_game", "Blox Fruits", 4483381587)
        self.db.add_history(156, "offline")
        events = self.db.get_history(156, hours=24, newest_first=False)
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["status"], "in_game")
        self.assertEqual(events[0]["game_name"], "Blox Fruits")
        self.assertEqual(events[0]["place_id"], 4483381587)
        self.assertEqual(events[1]["status"], "offline")
        self.assertTrue(events[0]["timestamp"])

    def test_history_keeps_only_last_24_hours(self):
        self.db.add_history(156, "online", timestamp=iso_ago(hours=30))
        self.db.add_history(156, "offline")
        events = self.db.get_history(156, hours=24, newest_first=False)
        self.assertEqual([event["status"] for event in events], ["offline"])

    def test_last_event(self):
        self.assertIsNone(self.db.get_last_event(156))
        self.db.add_history(156, "in_game", "Blox Fruits")
        self.db.add_history(156, "online")
        self.assertEqual(self.db.get_last_event(156)["status"], "online")

    def test_avatar_set_saves_and_detects_change(self):
        self.assertIsNone(self.db.get_avatar_set(156))
        changed, old = self.db.save_avatar_set(156, [3, 1, 2])
        self.assertFalse(changed)
        self.assertIsNone(old)
        self.assertEqual(self.db.get_avatar_set(156), [1, 2, 3])
        self.assertFalse(self.db.save_avatar_set(156, [3, 2, 1])[0])
        changed, old = self.db.save_avatar_set(156, [1, 2, 4])
        self.assertTrue(changed)
        self.assertEqual(old, [1, 2, 3])

    def test_history_limit(self):
        for status in ("online", "in_game", "offline"):
            self.db.add_history(156, status)
        newest = self.db.get_history(156, limit=1)
        self.assertEqual(len(newest), 1)
        self.assertEqual(newest[0]["status"], "offline")


class ActivityTests(unittest.TestCase):
    def test_duration_text(self):
        self.assertEqual(activity.duration_text(0), "0 мин")
        self.assertEqual(activity.duration_text(30), "меньше минуты")
        self.assertEqual(activity.duration_text(90 * 60), "1 ч 30 мин")
        self.assertEqual(activity.duration_text(45 * 60), "45 мин")

    def test_format_time_uses_moscow_time(self):
        self.assertEqual(activity.format_time("2026-12-25T11:30:00+00:00"), "14:30")
        self.assertEqual(activity.format_time(None), "—")

    def test_play_seconds_counts_closed_session(self):
        events = [
            {"status": "online", "timestamp": iso_ago(hours=3)},
            {"status": "in_game", "timestamp": iso_ago(hours=2)},
            {"status": "offline", "timestamp": iso_ago(hours=1)},
        ]
        total = activity.play_seconds(events)
        self.assertAlmostEqual(total, 3600, delta=5)

    def test_play_seconds_counts_open_session(self):
        events = [
            {"status": "in_game", "timestamp": iso_ago(minutes=30)},
        ]
        total = activity.play_seconds(events)
        self.assertAlmostEqual(total, 1800, delta=5)

    def test_seconds_since(self):
        self.assertAlmostEqual(
            activity.seconds_since(iso_ago(minutes=10)), 600, delta=5
        )
        self.assertIsNone(activity.seconds_since(None))


class RobloxApiTests(unittest.TestCase):
    def test_resolve_by_username(self):
        session = FakeSession(
            [
                (
                    "usernames/users",
                    [FakeResponse(200, {"data": [{"id": 156, "name": "Roblox", "displayName": "Roblox"}]})],
                )
            ]
        )
        api, _ = make_api(session)
        user = api.resolve_user("Roblox")
        self.assertEqual(user["id"], 156)
        self.assertEqual(user["name"], "Roblox")

    def test_resolve_by_user_id(self):
        session = FakeSession(
            [("/v1/users/1", [FakeResponse(200, {"id": 1, "name": "Roblox", "displayName": "Roblox"})])]
        )
        api, _ = make_api(session)
        user = api.resolve_user("1")
        self.assertEqual(user["id"], 1)

    def test_resolve_missing_user_raises(self):
        session = FakeSession(
            [
                ("usernames/users", [FakeResponse(200, {"data": []})]),
                ("users/search", [FakeResponse(200, {"data": []})]),
            ]
        )
        api, _ = make_api(session)
        with self.assertRaises(RobloxAPIError) as ctx:
            api.resolve_user("nobody_here")
        self.assertEqual(str(ctx.exception), "not found")

    def test_search_fallback_finds_name(self):
        session = FakeSession(
            [
                ("usernames/users", [FakeResponse(200, {"data": []})]),
                (
                    "users/search",
                    [FakeResponse(200, {"data": [{"id": 99, "name": "Builderman", "displayName": "Builder"}]})],
                ),
            ]
        )
        api, _ = make_api(session)
        self.assertEqual(api.resolve_user("builderman")["id"], 99)

    def test_rate_limit_is_retried(self):
        session = FakeSession(
            [
                (
                    "usernames/users",
                    [
                        FakeResponse(429, {}, {"Retry-After": "0"}),
                        FakeResponse(200, {"data": [{"id": 5, "name": "Cool", "displayName": "Cool"}]}),
                    ],
                )
            ]
        )
        api, slept = make_api(session, retries=2)
        self.assertEqual(api.resolve_user("Cool")["id"], 5)
        self.assertEqual(len(slept), 1)

    def test_rate_limit_gives_up(self):
        session = FakeSession(
            [("usernames/users", [FakeResponse(429, {}), FakeResponse(429, {})])]
        )
        api, _ = make_api(session, retries=2)
        with self.assertRaises(RobloxAPIError) as ctx:
            api.resolve_user("Cool")
        self.assertIn("rate limited", str(ctx.exception))

    def test_server_error_is_retried(self):
        session = FakeSession(
            [
                (
                    "usernames/users",
                    [
                        FakeResponse(503, {}),
                        FakeResponse(200, {"data": [{"id": 7, "name": "Fast", "displayName": "Fast"}]}),
                    ],
                )
            ]
        )
        api, _ = make_api(session, retries=2)
        self.assertEqual(api.resolve_user("Fast")["id"], 7)

    def test_status_in_game_uses_game_name_and_players(self):
        session = FakeSession(
            [
                ("presence/users", [FakeResponse(200, PRESENCE_IN_GAME)]),
                ("/v1/games", [FakeResponse(200, GAME_INFO)]),
            ]
        )
        api, _ = make_api(session)
        snapshot = api.get_status(156)
        self.assertEqual(snapshot["status"], "in_game")
        self.assertEqual(snapshot["game"], "Blox Fruits")
        self.assertEqual(snapshot["playing"], 1234567)
        self.assertEqual(snapshot["place_id"], 4483381587)

    def test_status_offline(self):
        session = FakeSession(
            [("presence/users", [FakeResponse(200, {"userPresences": [{"userPresenceType": 0, "userId": 156}]})])]
        )
        api, _ = make_api(session)
        snapshot = api.get_status(156)
        self.assertEqual(snapshot["status"], "offline")
        self.assertIsNone(snapshot["game"])

    def test_hidden_presence_is_not_an_error(self):
        session = FakeSession([("presence/users", [FakeResponse(200, {"userPresences": []})])])
        api, _ = make_api(session)
        snapshot = api.get_status(156)
        self.assertEqual(snapshot["status"], "hidden")

    def test_missing_auth_gives_unknown_status(self):
        session = FakeSession(
            [("presence/users", [FakeResponse(401, {"errors": [{"code": 9002}]})])]
        )
        api, _ = make_api(session)
        snapshot = api.get_status(156)
        self.assertEqual(snapshot["status"], "unknown")
        self.assertNotIn("Cookie", session.calls[0][2].get("headers") or {})

    def test_cookie_is_sent_to_presence(self):
        session = FakeSession(
            [("presence/users", [FakeResponse(200, {"userPresences": [{"userPresenceType": 1, "userId": 156}]})])]
        )
        api, _ = make_api(session, cookie="SECRET123")
        snapshot = api.get_status(156)
        self.assertEqual(snapshot["status"], "online")
        sent = session.calls[0][2]["headers"]
        self.assertEqual(sent["Cookie"], ".ROBLOSECURITY=SECRET123")

    def test_csrf_retry_after_403(self):
        session = FakeSession(
            [
                (
                    "presence/users",
                    [
                        FakeResponse(403, {}, {"x-csrf-token": "TOKEN403"}),
                        FakeResponse(200, {"userPresences": [{"userPresenceType": 1, "userId": 156}]}),
                    ],
                )
            ]
        )
        api, _ = make_api(session, cookie="SECRET123")
        self.assertEqual(api.get_status(156)["status"], "online")
        self.assertEqual(session.calls[-1][2]["headers"]["X-CSRF-TOKEN"], "TOKEN403")

    def test_csrf_retry_after_401(self):
        session = FakeSession(
            [
                (
                    "presence/users",
                    [
                        FakeResponse(401, {"errors": [{"code": 9002}]}),
                        FakeResponse(200, {"userPresences": [{"userPresenceType": 0, "userId": 156}]}),
                    ],
                ),
                ("roblox.com/home", [FakeResponse(200, {}, {"x-csrf-token": "TOKEN"})]),
            ]
        )
        api, _ = make_api(session, cookie="SECRET123")
        snapshot = api.get_status(156)
        self.assertEqual(snapshot["status"], "offline")
        retry_headers = session.calls[-1][2]["headers"]
        self.assertEqual(retry_headers["X-CSRF-TOKEN"], "TOKEN")

    def test_game_lookup_failure_keeps_last_location(self):
        session = FakeSession(
            [
                ("presence/users", [FakeResponse(200, PRESENCE_IN_GAME)]),
                ("/v1/games", [FakeResponse(500, {})]),
            ]
        )
        api, _ = make_api(session, retries=1)
        snapshot = api.get_status(156)
        self.assertEqual(snapshot["game"], "Blox Fruits")
        self.assertIsNone(snapshot["playing"])

    def test_get_statuses_batches_presence_call(self):
        session = FakeSession(
            [
                (
                    "presence/users",
                    [
                        FakeResponse(
                            200,
                            {
                                "userPresences": [
                                    {"userPresenceType": 1, "userId": 1},
                                    {"userPresenceType": 0, "userId": 2},
                                ]
                            },
                        )
                    ],
                )
            ]
        )
        api, _ = make_api(session)
        statuses = api.get_statuses([1, 2])
        self.assertEqual(statuses[1]["status"], "online")
        self.assertEqual(statuses[2]["status"], "offline")
        presence_calls = [c for c in session.calls if "presence/users" in c[1]]
        self.assertEqual(len(presence_calls), 1)

    def test_wearing_ids_and_names(self):
        session = FakeSession(
            [
                (
                    "currently-wearing",
                    [FakeResponse(200, {"assetIds": [22, 11]})],
                ),
                (
                    "v2/avatar/users/156/avatar",
                    [
                        FakeResponse(
                            200,
                            {
                                "assets": [
                                    {"id": 11, "name": "Шляпа"},
                                    {"id": 22, "name": "Куртка"},
                                ]
                            },
                        )
                    ],
                ),
            ]
        )
        api, _ = make_api(session)
        self.assertEqual(api.get_wearing_ids(156), [11, 22])
        wearing = api.get_currently_wearing(156)
        self.assertEqual(wearing["asset_ids"], [11, 22])
        self.assertEqual(
            wearing["items"],
            [{"id": 11, "name": "Шляпа"}, {"id": 22, "name": "Куртка"}],
        )

    def test_wearing_failure_gives_none(self):
        session = FakeSession([("currently-wearing", [FakeResponse(404, {})])])
        api, _ = make_api(session)
        self.assertIsNone(api.get_wearing_ids(156))

    def test_badges(self):
        session = FakeSession(
            [
                (
                    "badges",
                    [
                        FakeResponse(
                            200,
                            {
                                "data": [
                                    {
                                        "name": "Welcome",
                                        "iconImageUrl": "https://img/badge.png",
                                        "awardedDate": "2026-12-01T10:00:00Z",
                                    }
                                ]
                            },
                        )
                    ],
                )
            ]
        )
        api, _ = make_api(session)
        badges = api.get_badges(156)
        self.assertEqual(badges[0]["name"], "Welcome")
        self.assertEqual(badges[0]["awarded"], "2026-12-01")

    def test_badges_failure_is_empty(self):
        session = FakeSession([("badges", [FakeResponse(500, {}), FakeResponse(404, {})])])
        api, _ = make_api(session, retries=2)
        self.assertEqual(api.get_badges(156), [])

    def test_user_details(self):
        session = FakeSession([("/v1/users/156", [FakeResponse(200, USER_DETAILS)])])
        api, _ = make_api(session)
        details = api.get_user_details(156)
        self.assertEqual(details["display_name"], "Roblox")
        self.assertEqual(details["created"], "2006-02-27T21:06:40.3Z")
        self.assertFalse(details["is_banned"])

    def test_counts(self):
        session = FakeSession(
            [
                ("friends/count", [FakeResponse(200, {"count": 1234})]),
                ("followers/count", [FakeResponse(200, {"count": 5678})]),
                ("followings/count", [FakeResponse(200, {"count": 90})]),
            ]
        )
        api, _ = make_api(session)
        counts = api.get_counts(156)
        self.assertEqual(counts, {"friends": 1234, "followers": 5678, "followings": 90})

    def test_counts_failure_is_none(self):
        session = FakeSession(
            [
                ("friends/count", [FakeResponse(404, {})]),
                ("followers/count", [FakeResponse(500, {}), FakeResponse(404, {})]),
                ("followings/count", [FakeResponse(404, {})]),
            ]
        )
        api, _ = make_api(session)
        counts = api.get_counts(156)
        self.assertIsNone(counts["friends"])
        self.assertIsNone(counts["followers"])
        self.assertIsNone(counts["followings"])

    def test_avatars_full_and_headshot(self):
        session = FakeSession(
            [
                ("avatar-headshot", [FakeResponse(200, {"data": [{"targetId": 156, "imageUrl": "https://img/head.png"}]})]),
                ("users/avatar", [FakeResponse(200, THUMBNAIL_DATA)]),
            ]
        )
        api, _ = make_api(session)
        avatars = api.get_avatars(156)
        self.assertEqual(avatars["full"], "https://img/156.png")
        self.assertEqual(avatars["headshot"], "https://img/head.png")
        sent = session.calls[0][2]["params"]
        self.assertEqual(sent["size"], "420x420")
        self.assertEqual(sent["format"], "Png")
        self.assertEqual(sent["isCircular"], "false")

    def test_profile_combines_everything(self):
        session = FakeSession(
            [
                ("/v1/users/156", [FakeResponse(200, USER_DETAILS)]),
                ("friends/count", [FakeResponse(200, {"count": 1})]),
                ("followers/count", [FakeResponse(200, {"count": 2})]),
                ("followings/count", [FakeResponse(200, {"count": 3})]),
                ("avatar-headshot", [FakeResponse(200, {"data": [{"targetId": 156, "imageUrl": "https://img/head.png"}]})]),
                ("users/avatar", [FakeResponse(200, THUMBNAIL_DATA)]),
                ("currently-wearing", [FakeResponse(200, {"assetIds": [1]})]),
                (
                    "v2/avatar/users/156/avatar",
                    [FakeResponse(404, {})],
                ),
                ("assets/1/details", [FakeResponse(200, {"Name": "Шляпа"})]),
                ("badges", [FakeResponse(200, {"data": []})]),
            ]
        )
        api, _ = make_api(session)
        profile = api.get_profile(
            156,
            snapshot={"status": "online", "game": None, "place_id": None, "playing": None},
        )
        self.assertEqual(profile["name"], "Roblox")
        self.assertEqual(profile["counts"]["followers"], 2)
        self.assertEqual(profile["avatars"]["full"], "https://img/156.png")
        self.assertEqual(profile["profile_url"], "https://www.roblox.com/users/156/profile")
        self.assertEqual(profile["snapshot"]["status"], "online")
        self.assertEqual(profile["wearing"]["items"][0]["name"], "Шляпа")
        self.assertEqual(profile["badges"], [])


class MessageTests(unittest.TestCase):
    def test_format_number(self):
        self.assertEqual(format_number(1234567), "1,234,567")
        self.assertEqual(format_number(999), "999")
        self.assertEqual(format_number(None), "0")

    def test_describe_snapshot(self):
        self.assertEqual(describe_snapshot({"status": "offline"}), "не в сети")
        self.assertEqual(describe_snapshot({"status": "online"}), "в сети (на сайте)")
        self.assertEqual(
            describe_snapshot({"status": "in_game", "game": "Blox Fruits", "playing": 4321}),
            "играет в Blox Fruits — 4,321 игроков",
        )
        self.assertEqual(describe_snapshot({"status": "hidden"}), "статус скрыт")
        self.assertEqual(describe_snapshot({"status": "unknown"}), "статус недоступен")

    def test_no_message_when_status_is_same(self):
        old = {"status": "in_game", "game": "Blox Fruits", "place_id": 1}
        new = {"status": "in_game", "game": "Blox Fruits", "place_id": 1, "playing": 10}
        self.assertIsNone(build_change_message("Roblox", old, new))

    def test_first_check_is_silent(self):
        new = {"status": "online", "game": None, "place_id": None}
        self.assertIsNone(build_change_message("Roblox", None, new))

    def test_offline_message(self):
        old = {"status": "online", "game": None, "place_id": None}
        new = {"status": "offline", "game": None, "place_id": None}
        self.assertEqual(
            build_change_message("Roblox", old, new), "⚫ Roblox вышел из сети."
        )

    def test_offline_message_with_play_time(self):
        old = {"status": "in_game", "game": "Blox Fruits", "place_id": 1}
        new = {"status": "offline", "game": None, "place_id": None}
        self.assertEqual(
            build_change_message("Roblox", old, new, spent=5400),
            "⚫ Roblox вышел из сети. Провёл в игре: 1 ч 30 мин.",
        )

    def test_start_game_message_has_link_and_comma(self):
        old = {"status": "online", "game": None, "place_id": None}
        new = {
            "status": "in_game",
            "game": "Blox Fruits",
            "place_id": 4483381587,
            "playing": 1234567,
        }
        self.assertEqual(
            build_change_message("Roblox", old, new),
            '🎮 Roblox зашёл в игру: '
            '<a href="https://www.roblox.com/games/4483381587">Blox Fruits</a>'
            " — 1,234,567 игроков.",
        )

    def test_game_change_message(self):
        old = {"status": "in_game", "game": "Blox Fruits", "place_id": 1}
        new = {"status": "in_game", "game": "Adopt Me!", "place_id": 2, "playing": 9800}
        self.assertEqual(
            build_change_message("Roblox", old, new),
            "🔀 Roblox сменил игру: Blox Fruits ➡️ "
            '<a href="https://www.roblox.com/games/2">Adopt Me!</a>'
            " — 9,800 игроков.",
        )

    def test_back_to_online_message(self):
        old = {"status": "in_game", "game": "Blox Fruits", "place_id": 1}
        new = {"status": "online", "game": None, "place_id": None}
        self.assertIn(
            "закончил игру Blox Fruits и теперь в сети (на сайте)",
            build_change_message("Roblox", old, new),
        )

    def test_studio_hidden_unknown_messages(self):
        online = {"status": "online"}
        self.assertEqual(
            build_change_message("Roblox", online, {"status": "studio"}),
            "🛠 Roblox в Roblox Studio.",
        )
        self.assertEqual(
            build_change_message("Roblox", online, {"status": "hidden"}),
            "👤 Roblox скрыл статус (настройки приватности).",
        )
        self.assertEqual(
            build_change_message("Roblox", online, {"status": "unknown"}),
            "👤 Roblox: статус недоступен (Roblox требует авторизацию).",
        )

    def test_row_to_snapshot(self):
        row = {"last_status": "in_game", "last_game": "Blox Fruits", "last_place_id": 5}
        snapshot = row_to_snapshot(row)
        self.assertEqual(snapshot["status"], "in_game")
        self.assertEqual(snapshot["game"], "Blox Fruits")
        self.assertEqual(snapshot["place_id"], 5)

    def test_history_text(self):
        events = [
            {"status": "in_game", "game_name": "Blox Fruits", "timestamp": iso_ago(hours=2)},
            {"status": "offline", "game_name": None, "timestamp": iso_ago(hours=1)},
        ]
        text = build_history_text("Roblox", events)
        self.assertIn("История за 24 часа — Roblox", text)
        self.assertIn("зашёл в игру Blox Fruits", text)
        self.assertIn("вышел из сети", text)
        self.assertIn("Всего в игре за сутки: 1 ч", text)

    def test_avatar_change_message(self):
        from bot import build_avatar_message

        text = build_avatar_message("Roblox", [{"id": 1, "name": "Куртка"}], 2)
        self.assertIn("Roblox сменил(а) аватар", text)
        self.assertIn("• Куртка", text)
        self.assertIn("Снято предметов: 2", text)
        self.assertIn("Набор вещей изменился.", build_avatar_message("Roblox", [], 0))

    def test_profile_text_shows_cookie_hint_and_items(self):
        profile = {
            "id": 1,
            "name": "Roblox",
            "display_name": "Roblox",
            "counts": {},
            "wearing": {"items": [{"id": 1, "name": "Куртка"}]},
            "badges": [{"name": "Welcome", "awarded": "2026-12-01"}],
            "description": "Привет",
        }
        text = build_profile_text(
            profile, {"status": "unknown", "auth_required": True}
        )
        self.assertIn("нужен ROBLOX_COOKIE", text)
        self.assertIn("Надето: Куртка", text)
        self.assertIn("Значки: Welcome", text)
        self.assertIn("Привет", text)

    def test_history_text_empty(self):
        text = build_history_text("Roblox", [])
        self.assertIn("Событий пока нет.", text)
        self.assertIn("За сутки в игре не был", text)

    def test_profile_text(self):
        profile = {
            "id": 156,
            "name": "Roblox",
            "display_name": "Roblox",
            "created": "2006-02-27T21:06:40.3Z",
            "is_banned": False,
            "counts": {"friends": 1234, "followers": 5678, "followings": 90},
            "profile_url": "https://www.roblox.com/users/156/profile",
        }
        snapshot = {"status": "in_game", "game": "Blox Fruits", "place_id": 42, "playing": 7}
        text = build_profile_text(profile, snapshot)
        self.assertIn("👤 Roblox (@Roblox)", text)
        self.assertIn("🆔 ID: 156", text)
        self.assertIn("📅 Аккаунт создан: 2006-02-27", text)
        self.assertIn("🚫 Бан: нет", text)
        self.assertIn("Друзья: 1,234 | Подписчики: 5,678 | Подписки: 90", text)
        self.assertIn('href="https://www.roblox.com/games/42"', text)


class StubAPI:
    """Small stand-in for RobloxAPI in the web server tests."""

    def __init__(self, status="in_game"):
        self.status = status

    def get_statuses(self, ids):
        return {
            int(rid): {
                "status": self.status,
                "game": "Blox Fruits",
                "place_id": 4483381587,
                "playing": 1234567,
            }
            for rid in ids
        }

    def get_status(self, rid):
        return self.get_statuses([rid])[int(rid)]

    def get_thumbnails(self, ids, kind="avatar", size="150x150"):
        return {int(rid): f"https://img/{rid}-{kind}.png" for rid in ids}

    def get_avatars(self, rid):
        return {"full": "https://img/full.png", "headshot": "https://img/head.png"}

    def get_wearing_ids(self, rid):
        return [1, 2]

    def get_asset_names(self, ids):
        return [{"id": int(a), "name": f"Item {a}"} for a in ids]

    def get_profile(self, rid, snapshot=None):
        return {
            "id": int(rid),
            "name": "Roblox",
            "display_name": "Roblox",
            "created": "2006-02-27T21:06:40.3Z",
            "is_banned": False,
            "description": "Hi",
            "counts": {"friends": 1234, "followers": 5678, "followings": 90},
            "avatars": {
                "full": "https://img/full.png",
                "headshot": "https://img/head.png",
            },
            "profile_url": "https://www.roblox.com/users/156/profile",
            "wearing": {"asset_ids": [1, 2], "items": self.get_asset_names([1, 2])},
            "badges": [{"name": "Welcome", "icon": "https://img/badge.png", "awarded": "2026-12-01"}],
            "snapshot": snapshot or self.get_status(rid),
        }


class WebAppTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.db = TrackerDB(os.path.join(self.folder.name, "tracker.db")).init_db()
        self.db.add_friend(42, 156, "Roblox")
        self.client = create_app(
            self.db, StubAPI(), allow_insecure=True
        ).test_client()

    def tearDown(self):
        self.folder.cleanup()

    def test_index_page_is_served(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Roblox Friends Tracker", resp.get_data(as_text=True))

    def test_friends_endpoint(self):
        resp = self.client.get("/api/friends?user_id=42")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["user_id"], 42)
        self.assertEqual(len(data["friends"]), 1)
        friend = data["friends"][0]
        self.assertEqual(friend["username"], "Roblox")
        self.assertEqual(friend["status"], "in_game")
        self.assertEqual(friend["status_label"], "In game")
        self.assertEqual(friend["avatar"], "https://img/156-avatar-headshot.png")
        self.assertIn("roblox.com/games/4483381587", friend["game_url"])

    def test_friends_endpoint_needs_user_id(self):
        resp = self.client.get("/api/friends")
        # No chat given: the server falls back to the first known chat.
        self.assertEqual(resp.status_code, 200)

    def test_friend_endpoint(self):
        self.db.add_history(156, "in_game", "Blox Fruits", 4483381587)
        resp = self.client.get("/api/friend/156")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["display_name"], "Roblox")
        self.assertEqual(data["friends"], 1234)
        self.assertEqual(data["avatar_full"], "https://img/full.png")
        self.assertEqual(data["status_label"], "In game")
        self.assertEqual(data["created"], "2006-02-27")
        self.assertEqual(len(data["history"]), 1)
        self.assertEqual(data["history"][0]["status_label"], "In game")
        self.assertTrue(data["play_text_24h"])
        self.assertEqual(data["avatar_headshot"], "https://img/head.png")
        self.assertEqual(data["wearing"][0]["name"], "Item 1")
        self.assertEqual(data["badges"][0]["name"], "Welcome")
        self.assertIsNone(data["badges_hint"])
        self.assertIsNone(data["status_hint"])

    def test_radar_endpoint(self):
        self.db.add_friend(42, 157, "Builder")
        resp = self.client.get("/api/radar?user_id=42")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["games"][0]["count"], 2)
        self.assertIn("servers", data)

    def test_stats_have_heatmap_and_streaks(self):
        resp = self.client.get("/api/stats?user_id=42")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(len(data["heatmap"]["hours"]), 24)
        self.assertIn("streaks", data)


class StrictAuthTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.db = TrackerDB(os.path.join(self.folder.name, "tracker.db")).init_db()
        self.db.add_friend(42, 156, "Roblox")
        self.client = create_app(
            self.db, StubAPI(), bot_token="123:abc", allow_insecure=False
        ).test_client()

    def tearDown(self):
        self.folder.cleanup()

    def test_api_rejects_missing_init_data(self):
        resp = self.client.get("/api/friends?user_id=42")
        self.assertEqual(resp.status_code, 401)

    def test_health_and_index_stay_open(self):
        self.assertEqual(self.client.get("/health").status_code, 200)
        self.assertEqual(self.client.get("/").status_code, 200)

    def _sig(self, chat_id):
        message = f"webapp:{int(chat_id)}".encode()
        return hmac.new(b"123:abc", message, hashlib.sha256).hexdigest()

    def test_signed_bot_link_is_enough(self):
        resp = self.client.get(f"/api/friends?user_id=42&sig={self._sig(42)}")
        self.assertEqual(resp.status_code, 200)

    def test_wrong_signature_is_rejected(self):
        resp = self.client.get("/api/friends?user_id=42&sig=" + "0" * 64)
        self.assertEqual(resp.status_code, 401)

    def test_sqlite_path_keeps_an_explicit_value(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "custom.db")
            self.assertEqual(resolve_db_path(path), path)


class EndToEndFlowTests(unittest.TestCase):
    """Add a player, change the status, and check the notice."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.db = TrackerDB(os.path.join(self.folder.name, "tracker.db")).init_db()
        self.session = FakeSession(
            [
                ("presence/users", [FakeResponse(200, {"userPresences": [{"userPresenceType": 1, "userId": 156}]})]),
                ("usernames/users", [FakeResponse(200, {"data": [{"id": 156, "name": "Roblox"}]})]),
            ]
        )
        self.api, _ = make_api(self.session)

    def tearDown(self):
        self.folder.cleanup()

    def test_add_then_detect_change(self):
        user = self.api.resolve_user("Roblox")
        self.db.add_friend(42, user["id"], user["name"])
        first = self.api.get_status(156)
        self.db.save_snapshot(42, 156, "Roblox", first)
        self.db.add_history(156, first["status"])
        self.assertIsNone(
            build_change_message(
                "Roblox", row_to_snapshot(self.db.get_friend(42, 156)), first
            )
        )

        # The player starts a game: presence and games API change.
        self.session.add("presence/users", [FakeResponse(200, PRESENCE_IN_GAME)])
        self.session.add("/v1/games", [FakeResponse(200, GAME_INFO)])
        second = self.api.get_status(156)
        old = row_to_snapshot(self.db.get_friend(42, 156))
        notice = build_change_message("Roblox", old, second, spent=120)
        self.assertIsNotNone(notice)
        self.assertIn("зашёл в игру", notice)
        self.assertIn("1,234,567 игроков", notice)

        self.db.add_history(156, second["status"], second["game"], second["place_id"])
        self.db.save_snapshot(42, 156, "Roblox", second)
        self.assertEqual(self.db.get_friend(42, 156)["last_status"], "in_game")
        self.assertEqual(len(self.db.get_history(156)), 2)

        # Same status again: no new notice.
        self.assertIsNone(
            build_change_message(
                "Roblox", row_to_snapshot(self.db.get_friend(42, 156)), second
            )
        )

    def test_remove_after_add(self):
        self.db.add_friend(42, 156, "Roblox")
        self.assertTrue(self.db.remove_friend(42, 156))
        self.assertEqual(self.db.get_friends(42), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
