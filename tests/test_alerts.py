from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scraper.doogee_scraper.alerts import AlertError, AlertMonitor, AlertStore


def news(title: str, source: str = "TechRadar") -> dict:
    return {"title": title, "url": f"https://news.example/{title}", "source": source, "published": "2026-11-16"}


def video(video_id: str, title: str = "A video") -> dict:
    return {
        "title": title,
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
        self.search.result = {"news": [news("Old story")], "videos": [video("aaa")], "errors": {}}
        self.assertEqual(self.monitor.check(alert["id"]), 0)
        self.assertEqual(self.store.list_items(), [])
        self.assertEqual(self.store.get_alert(alert["id"])["new_count"], 0)

        self.search.result = {
            "news": [news("Old story"), news("Fresh story")],
            "videos": [video("aaa"), video("bbb", "Fresh video")],
            "errors": {},
        }
        self.assertEqual(self.monitor.check(alert["id"]), 2)
        titles = {item["title"] for item in self.store.list_items()}
        self.assertEqual(titles, {"Fresh story", "Fresh video"})
        self.assertEqual(self.store.get_alert(alert["id"])["new_count"], 2)

        # Same results again: nothing new, nothing duplicated.
        self.assertEqual(self.monitor.check(alert["id"]), 0)
        self.assertEqual(len(self.store.list_items()), 2)

    def test_failed_source_does_not_poison_its_baseline(self) -> None:
        alert = self.store.create_alert("Doogee")
        self.search.result = {"news": [news("N1")], "videos": [], "errors": {"videos": "timeout"}}
        self.monitor.check(alert["id"])
        self.assertIn("videos: timeout", self.store.get_alert(alert["id"])["last_error"])

        # Videos come back: they must be treated as baseline, not announced as new uploads.
        self.search.result = {"news": [news("N1")], "videos": [video("v1"), video("v2")], "errors": {}}
        self.assertEqual(self.monitor.check(alert["id"]), 0)
        self.assertEqual(self.store.get_alert(alert["id"])["last_error"], "")

        self.search.result = {"news": [news("N1")], "videos": [video("v1"), video("v2"), video("v3")], "errors": {}}
        self.assertEqual(self.monitor.check(alert["id"]), 1)

    def test_mark_seen_by_alert_ids_and_all(self) -> None:
        a = self.store.create_alert("one")
        b = self.store.create_alert("two")
        for alert in (a, b):
            self.search.result = {"news": [], "videos": [], "errors": {}}
            self.monitor.check(alert["id"])
        self.search.result = {"news": [news("S1"), news("S2")], "videos": [], "errors": {}}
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


if __name__ == "__main__":
    unittest.main()
