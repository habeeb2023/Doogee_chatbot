from __future__ import annotations

import csv
import io
import tempfile
import unittest
from datetime import date
from pathlib import Path

from scraper.doogee_scraper.alerts import AlertMonitor, AlertStore
from scraper.doogee_scraper.exporting import (
    COLUMNS,
    alert_rows,
    rows_to_csv,
    safe_filename,
    sanitize_cell,
    search_rows,
)


def parse(data: bytes) -> list[dict[str, str]]:
    assert data.startswith(b"\xef\xbb\xbf"), "Excel needs the UTF-8 BOM"
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline="")))


class SanitizeTests(unittest.TestCase):
    def test_formula_prefixes_are_defused(self) -> None:
        for dangerous in ("=HYPERLINK(\"http://evil\")", "+1+1", "-2+3", "@SUM(A1)", "\tcmd"):
            self.assertTrue(sanitize_cell(dangerous).startswith("'"), dangerous)

    def test_normal_text_is_untouched_and_none_is_empty(self) -> None:
        self.assertEqual(sanitize_cell("Doogee V Max review"), "Doogee V Max review")
        self.assertEqual(sanitize_cell(None), "")
        self.assertEqual(sanitize_cell(5), "5")

    def test_control_characters_are_removed(self) -> None:
        self.assertEqual(sanitize_cell("a\x00b\x07c"), "abc")


class CsvTests(unittest.TestCase):
    def test_roundtrip_with_commas_quotes_newlines_and_unicode(self) -> None:
        rows = search_rows(
            "Doogee, \"V\" Max",
            [{"title": 'He said "wow", then\nleft', "source": "TechRadar", "url": "https://x.test/a", "published": "2026-11-16", "date": "2026-11-16"}],
            [{"title": "DOOGEE Tab G6 Max – 开箱", "channel": "HardReset_cn", "url": "https://y.test/v", "published": "5d ago", "date": "2026-11-11", "views": "50K views", "duration": "15:09"}],
            found_at="2026-11-16T10:00:00+00:00",
        )
        parsed = parse(rows_to_csv(rows))
        self.assertEqual(list(parsed[0].keys()), COLUMNS)
        self.assertEqual(parsed[0]["keyword"], 'Doogee, "V" Max')
        self.assertEqual(parsed[0]["title"], 'He said "wow", then\nleft')
        self.assertEqual(parsed[1]["title"], "DOOGEE Tab G6 Max – 开箱")
        self.assertEqual(parsed[1]["source"], "HardReset_cn")
        self.assertEqual((parsed[1]["type"], parsed[1]["views"], parsed[1]["duration"]), ("video", "50K views", "15:09"))
        self.assertTrue(all(row["origin"] == "search" for row in parsed))

    def test_uses_crlf_line_endings(self) -> None:
        data = rows_to_csv(search_rows("k", [{"title": "t", "url": "u"}], []))
        self.assertEqual(data.count(b"\r\n"), 2)  # header + one row

    def test_empty_export_still_has_a_header(self) -> None:
        self.assertEqual(parse(rows_to_csv([])), [])
        header = rows_to_csv([]).decode("utf-8-sig").strip()
        self.assertEqual(header.split(","), COLUMNS)

    def test_hostile_title_is_defused_in_the_file(self) -> None:
        rows = search_rows("k", [{"title": '=HYPERLINK("http://evil","click")', "url": "u"}], [])
        self.assertEqual(parse(rows_to_csv(rows))[0]["title"], '\'=HYPERLINK("http://evil","click")')


class FilenameTests(unittest.TestCase):
    def test_slug_and_date(self) -> None:
        self.assertEqual(safe_filename("doogee-search", "Doogee V Max!", date(2026, 11, 16)), "doogee-search-doogee-v-max-2026-11-16.csv")

    def test_non_ascii_or_empty_label_falls_back_to_prefix_and_date(self) -> None:
        self.assertEqual(safe_filename("doogee-alerts", "开箱", date(2026, 11, 16)), "doogee-alerts-2026-11-16.csv")
        self.assertEqual(safe_filename("doogee-alerts", "", date(2026, 11, 16)), "doogee-alerts-2026-11-16.csv")

    def test_path_characters_never_survive(self) -> None:
        name = safe_filename("p", '../../etc/passwd"; x', date(2026, 1, 1))
        self.assertNotIn("/", name)
        self.assertNotIn('"', name)
        self.assertNotIn("..", name)


class RelevanceColumnTests(unittest.TestCase):
    def test_search_export_carries_match_and_relevance(self) -> None:
        rows = search_rows(
            "doogee v max",
            [{"title": "Doogee V Max review", "url": "u", "match": "exact", "score": 93}],
            [{"title": "Other phone", "channel": "c", "url": "v", "match": "none", "score": 0}],
        )
        parsed = parse(rows_to_csv(rows))
        self.assertEqual((parsed[0]["match"], parsed[0]["relevance"]), ("exact", "93"))
        self.assertEqual((parsed[1]["match"], parsed[1]["relevance"]), ("none", "0"))


class AlertExportTests(unittest.TestCase):
    def test_export_by_ids_keeps_order_and_reports_status_and_match(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = AlertStore(Path(tmp) / "alerts.sqlite")
            results = {"news": [{"title": "Doogee old", "url": "https://n/old", "source": "A", "published": "2026-11-01"}], "videos": [], "errors": {}}
            monitor = AlertMonitor(store, search=lambda *a, **k: results)
            alert = store.create_alert("Doogee")
            monitor.check(alert["id"])  # baseline
            results = {
                "news": [
                    {"title": "Doogee old", "url": "https://n/old", "source": "A", "published": "2026-11-01"},
                    {"title": "Doogee fresh", "url": "https://n/fresh", "source": "B", "published": "2026-11-16"},
                    {"title": "Doogee fresher", "url": "https://n/fresher", "source": "C", "published": "2026-11-16"},
                    {"title": "Unrelated gadget", "url": "https://n/other", "source": "D", "published": "2026-11-16"},
                ],
                "videos": [],
                "errors": {},
            }
            monitor.check(alert["id"])
            fresh, fresher, unrelated = (
                store.list_items()[i]["id"] for i in (2, 1, 0)
            )  # list_items is newest first
            store.mark_seen(item_ids=[fresher])
            baseline_id = 1  # the first stored row is the baseline "Doogee old"

            # Export a user-chosen subset, in the user's order, including a baseline row.
            wanted = [unrelated, fresher, fresh, baseline_id]
            rows = parse(rows_to_csv(alert_rows(store.get_items_by_ids(wanted))))
            self.assertEqual(
                [(r["title"], r["status"], r["match"]) for r in rows],
                [
                    ("Unrelated gadget", "read", "none"),   # loose items are pre-read
                    ("Doogee fresher", "read", "exact"),
                    ("Doogee fresh", "new", "exact"),
                    ("Doogee old", "baseline", "exact"),
                ],
            )
            self.assertTrue(all(r["origin"] == "alert" and r["keyword"] == "Doogee" for r in rows))
            self.assertTrue(all(r["relevance"].isdigit() for r in rows))


if __name__ == "__main__":
    unittest.main()
