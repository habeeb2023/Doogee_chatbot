from __future__ import annotations

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from scraper.doogee_scraper.alerts import AlertError, AlertMonitor, AlertStore


def news(title: str, source: str = "TechRadar") -> dict:
    return {"title": title, "url": f"https://news.example/{title}", "source": source, "published": "2026-11-16"}


def video(video_id: str, title: str | None = None) -> dict:
    return {
        "title": title or f"Doogee V Max video {video_id}",
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "channel": "Some Channel",
        "published": "2d ago",
        "thumbnail": "t.jpg",
        "duration": "1:00",
    }


class FakeSearch:
    """Stands in for web_search; tests change `result` between checks."""

    def __init__(self) -> None:
        self.result: dict = {"news": [], "videos": [], "errors": {}}
        self.calls: list[tuple] = []

    def __call__(self, keyword, language="en", limit=8, period="any", **_):
        self.calls.append((keyword, language, limit, period))
        return self.result


class AlertTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = AlertStore(Path(self.tmp.name) / "alerts.sqlite")
        self.search = FakeSearch()
        self.monitor = AlertMonitor(self.store, interval_minutes=30, search=self.search)

    def test_create_validates_and_dedupes_keywords(self) -> None:
        self.store.create_alert("  Doogee   V Max ")
        self.assertEqual(self.store.list_alerts()[0]["keyword"], "Doogee V Max")
        with self.assertRaises(AlertError):
            self.store.create_alert("doogee v max")
        with self.assertRaises(AlertError):
            self.store.create_alert("   ")
        with self.assertRaises(AlertError):
            self.store.create_alert("x" * 101)

    def test_first_check_is_baseline_and_only_later_uploads_are_new(self) -> None:
        alert = self.store.create_alert("Doogee V Max")
        self.search.result = {"news": [news("Doogee V Max old story")], "videos": [video("aaa")], "errors": {}}
        self.assertEqual(self.monitor.check(alert["id"]), 0)
        self.assertEqual(self.store.list_items(), [])
        self.assertEqual(self.store.get_alert(alert["id"])["new_count"], 0)

        self.search.result = {
            "news": [news("Doogee V Max old story"), news("Doogee V Max fresh story")],
            "videos": [video("aaa"), video("bbb", "Doogee V Max fresh video")],
            "errors": {},
        }
        self.assertEqual(self.monitor.check(alert["id"]), 2)
        titles = {item["title"] for item in self.store.list_items()}
        self.assertEqual(titles, {"Doogee V Max fresh story", "Doogee V Max fresh video"})
        self.assertEqual(self.store.get_alert(alert["id"])["new_count"], 2)

        # Same results again: nothing new, nothing duplicated.
        self.assertEqual(self.monitor.check(alert["id"]), 0)
        self.assertEqual(len(self.store.list_items()), 2)

    def test_loosely_related_uploads_are_listed_but_stay_quiet(self) -> None:
        alert = self.store.create_alert("Doogee V Max")
        self.monitor.check(alert["id"])  # baseline (empty)
        self.search.result = {
            "news": [
                news("Doogee V Max review"),          # exact
                news("The Max V from Doogee"),        # all words
                news("Doogee S200 rugged phone"),     # partial
                news("Best laptops of 2026"),         # none
            ],
            "videos": [],
            "errors": {},
        }
        self.assertEqual(self.monitor.check(alert["id"]), 2)  # only the close matches count as new
        self.assertEqual(self.store.get_alert(alert["id"])["new_count"], 2)

        items = {item["title"]: item for item in self.store.list_items()}
        self.assertEqual(len(items), 4)  # everything is still listed...
        self.assertEqual(items["Doogee V Max review"]["match"], "exact")
        self.assertEqual(items["The Max V from Doogee"]["match"], "all")
        self.assertEqual(items["Doogee S200 rugged phone"]["match"], "partial")
        self.assertEqual(items["Best laptops of 2026"]["match"], "none")
        self.assertFalse(items["Doogee V Max review"]["seen"])
        self.assertTrue(items["Doogee S200 rugged phone"]["seen"])  # ...but loose ones never badge or notify
        self.assertEqual(len(self.store.list_items(unseen_only=True)), 2)
        self.assertGreater(items["Doogee V Max review"]["score"], items["The Max V from Doogee"]["score"])

    def test_failed_source_does_not_poison_its_baseline(self) -> None:
        alert = self.store.create_alert("Doogee")
        self.search.result = {"news": [news("Doogee N1")], "videos": [], "errors": {"videos": "timeout"}}
        self.monitor.check(alert["id"])
        self.assertIn("videos: timeout", self.store.get_alert(alert["id"])["last_error"])

        # Videos come back: they must be treated as baseline, not announced as new uploads.
        self.search.result = {"news": [news("Doogee N1")], "videos": [video("v1"), video("v2")], "errors": {}}
        self.assertEqual(self.monitor.check(alert["id"]), 0)
        self.assertEqual(self.store.get_alert(alert["id"])["last_error"], "")

        self.search.result = {"news": [news("Doogee N1")], "videos": [video("v1"), video("v2"), video("v3")], "errors": {}}
        self.assertEqual(self.monitor.check(alert["id"]), 1)

    def test_mark_seen_by_alert_ids_and_all(self) -> None:
        a = self.store.create_alert("one")
        b = self.store.create_alert("two")
        for alert in (a, b):
            self.search.result = {"news": [], "videos": [], "errors": {}}
            self.monitor.check(alert["id"])
        # Titles contain both keywords so they are close matches for each alert.
        self.search.result = {"news": [news("one two S1"), news("one two S2")], "videos": [], "errors": {}}
        self.monitor.check(a["id"])
        self.monitor.check(b["id"])  # same titles but a different alert: tracked separately
        self.assertEqual(len(self.store.list_items(unseen_only=True)), 4)

        first = self.store.list_items(alert_id=a["id"])[0]["id"]
        self.assertEqual(self.store.mark_seen(item_ids=[first]), 1)
        self.assertEqual(self.store.mark_seen(alert_id=a["id"]), 1)
        self.assertEqual(len(self.store.list_items(unseen_only=True)), 2)
        self.assertEqual(self.store.mark_seen(), 2)
        self.assertEqual(self.store.list_items(unseen_only=True), [])

    def test_due_alerts_and_delete(self) -> None:
        alert = self.store.create_alert("Doogee")
        self.assertEqual(self.store.due_alert_ids(30), [alert["id"]])  # never checked
        self.monitor.check(alert["id"])
        self.assertEqual(self.store.due_alert_ids(30), [])  # just checked
        self.assertEqual(self.store.due_alert_ids(0), [alert["id"]])  # interval elapsed
        self.assertTrue(self.store.delete_alert(alert["id"]))
        self.assertFalse(self.store.delete_alert(alert["id"]))
        self.assertEqual(self.store.list_alerts(), [])

    def test_checks_search_last_week_only(self) -> None:
        alert = self.store.create_alert("Doogee", language="de")
        self.monitor.check(alert["id"])
        keyword, language, _limit, period = self.search.calls[0]
        self.assertEqual((keyword, language, period), ("Doogee", "de", "week"))

    def test_get_items_by_ids_keeps_the_requested_order(self) -> None:
        alert = self.store.create_alert("Doogee")
        self.monitor.check(alert["id"])
        self.search.result = {"news": [news("Doogee one"), news("Doogee two"), news("Doogee three")], "videos": [], "errors": {}}
        self.monitor.check(alert["id"])
        ids = [item["id"] for item in self.store.list_items()]
        wanted = [ids[2], ids[0]]
        self.assertEqual([item["id"] for item in self.store.get_items_by_ids(wanted)], wanted)
        self.assertEqual(self.store.get_items_by_ids([]), [])
        self.assertEqual(self.store.get_items_by_ids([999999]), [])


class MigrationTests(unittest.TestCase):
    def test_database_from_before_relevance_scoring_is_upgraded_and_backfilled(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "old.sqlite"
            with closing(sqlite3.connect(path)) as conn:  # the schema as it was before match/score existed
                conn.executescript(
                    """
                    CREATE TABLE alerts (id INTEGER PRIMARY KEY AUTOINCREMENT, keyword TEXT NOT NULL,
                        language TEXT NOT NULL DEFAULT 'en', created_at TEXT NOT NULL, last_checked TEXT,
                        last_error TEXT NOT NULL DEFAULT '', baseline_news INTEGER NOT NULL DEFAULT 0,
                        baseline_videos INTEGER NOT NULL DEFAULT 0);
                    CREATE TABLE alert_items (id INTEGER PRIMARY KEY AUTOINCREMENT,
                        alert_id INTEGER NOT NULL REFERENCES alerts(id) ON DELETE CASCADE,
                        kind TEXT NOT NULL, item_key TEXT NOT NULL, url TEXT NOT NULL, title TEXT NOT NULL,
                        source TEXT NOT NULL DEFAULT '', published TEXT NOT NULL DEFAULT '',
                        thumbnail TEXT NOT NULL DEFAULT '', duration TEXT NOT NULL DEFAULT '',
                        found_at TEXT NOT NULL, seen INTEGER NOT NULL DEFAULT 0, baseline INTEGER NOT NULL DEFAULT 0,
                        UNIQUE (alert_id, item_key));
                    INSERT INTO alerts (id, keyword, created_at) VALUES (1, 'Oukitel', '2026-11-16T10:00:00+00:00');
                    INSERT INTO alert_items (alert_id, kind, item_key, url, title, found_at, seen)
                        VALUES (1, 'news', 'a', 'https://a', 'Oukitel WP53 review', '2026-11-16T10:00:00+00:00', 0),
                               (1, 'news', 'b', 'https://b', 'Unrelated phone news', '2026-11-16T10:00:00+00:00', 0);
                    """
                )
                conn.commit()

            store = AlertStore(path)  # opening it must upgrade it in place
            items = {item["title"]: item for item in store.get_items_by_ids([1, 2])}
            self.assertEqual(items["Oukitel WP53 review"]["match"], "exact")
            self.assertEqual(items["Unrelated phone news"]["match"], "none")
            self.assertFalse(items["Oukitel WP53 review"]["seen"])  # a close match stays unread
            self.assertTrue(items["Unrelated phone news"]["seen"])  # a loose one no longer counts as unread
            self.assertEqual(store.get_alert(1)["new_count"], 1)
            AlertStore(path)  # opening it a second time is harmless


if __name__ == "__main__":
    unittest.main()
