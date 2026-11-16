"""Keyword alerts: remember keywords, re-check them periodically, and record new uploads.

Each alert re-runs the news + YouTube search on a schedule. The first successful check of a
source is only a *baseline* (everything found then counts as already seen), so the feed only
ever contains items that appeared after the alert was created.
"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from .relevance import is_best_match, score_match
from .websearch import web_search

MAX_ALERTS = 20
MAX_KEYWORD_CHARS = 100
CHECK_LIMIT = 30  # results fetched per source on every check
DEFAULT_INTERVAL_MINUTES = 30

SCHEMA = """
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    keyword TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'en',
    created_at TEXT NOT NULL,
    last_checked TEXT,
    last_error TEXT NOT NULL DEFAULT '',
    baseline_news INTEGER NOT NULL DEFAULT 0,
    baseline_videos INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS alert_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_id INTEGER NOT NULL REFERENCES alerts(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    item_key TEXT NOT NULL,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT '',
    published TEXT NOT NULL DEFAULT '',
    thumbnail TEXT NOT NULL DEFAULT '',
    duration TEXT NOT NULL DEFAULT '',
    found_at TEXT NOT NULL,
    seen INTEGER NOT NULL DEFAULT 0,
    baseline INTEGER NOT NULL DEFAULT 0,
    match TEXT NOT NULL DEFAULT '',
    score INTEGER NOT NULL DEFAULT 0,
    UNIQUE (alert_id, item_key)
);
CREATE INDEX IF NOT EXISTS idx_alert_items_feed ON alert_items (baseline, seen, found_at);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _item_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "alert_id": row["alert_id"],
        "keyword": row["keyword"],
        "kind": row["kind"],
        "url": row["url"],
        "title": row["title"],
        "source": row["source"],
        "published": row["published"],
        "thumbnail": row["thumbnail"],
        "duration": row["duration"],
        "found_at": row["found_at"],
        "seen": bool(row["seen"]),
        "baseline": bool(row["baseline"]),
        "match": row["match"],
        "score": int(row["score"]),
    }


class AlertError(ValueError):
    """A user-facing problem with an alert request (bad keyword, limit reached...)."""


class AlertStore:
    """SQLite persistence. A fresh connection per call keeps it safe across server threads."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as conn:
            conn.executescript(SCHEMA)
            self._migrate(conn)

    @staticmethod
    def _migrate(conn: sqlite3.Connection) -> None:
        """Upgrade databases created before relevance scoring existed, scoring their old items."""
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(alert_items)")}
        if "match" not in columns:
            conn.execute("ALTER TABLE alert_items ADD COLUMN match TEXT NOT NULL DEFAULT ''")
        if "score" not in columns:
            conn.execute("ALTER TABLE alert_items ADD COLUMN score INTEGER NOT NULL DEFAULT 0")
        unscored = conn.execute(
            "SELECT i.id, i.title, i.source, a.keyword FROM alert_items i "
            "JOIN alerts a ON a.id = i.alert_id WHERE i.match = ''"
        ).fetchall()
        for row in unscored:
            result = score_match(row["keyword"], row["title"], row["source"])
            conn.execute(
                "UPDATE alert_items SET match = ?, score = ? WHERE id = ?",
                (result["match"], result["score"], row["id"]),
            )
        # Invariant: loosely related uploads never count as unread (no badge, no notification).
        # This also tidies items stored before relevance scoring existed.
        conn.execute("UPDATE alert_items SET seen = 1 WHERE seen = 0 AND baseline = 0 AND match NOT IN ('exact', 'all')")
        conn.commit()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    # —— alerts ——
    def create_alert(self, keyword: str, language: str = "en") -> dict[str, Any]:
        keyword = " ".join((keyword or "").split())
        if not keyword:
            raise AlertError("Keyword is required.")
        if len(keyword) > MAX_KEYWORD_CHARS:
            raise AlertError(f"Keyword must be at most {MAX_KEYWORD_CHARS} characters.")
        with closing(self._connect()) as conn:
            rows = conn.execute("SELECT keyword FROM alerts").fetchall()
            if len(rows) >= MAX_ALERTS:
                raise AlertError(f"You can have at most {MAX_ALERTS} alerts.")
            if any(row["keyword"].casefold() == keyword.casefold() for row in rows):
                raise AlertError("You already have an alert for this keyword.")
            cursor = conn.execute(
                "INSERT INTO alerts (keyword, language, created_at) VALUES (?, ?, ?)",
                (keyword, language, _now()),
            )
            conn.commit()
            alert_id = cursor.lastrowid
        return self.get_alert(alert_id)  # type: ignore[return-value]

    def get_alert(self, alert_id: int) -> dict[str, Any] | None:
        for alert in self.list_alerts():
            if alert["id"] == alert_id:
                return alert
        return None

    def list_alerts(self) -> list[dict[str, Any]]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT a.*,
                       COALESCE(SUM(i.baseline = 0 AND i.seen = 0), 0) AS new_count,
                       COALESCE(SUM(i.baseline = 0), 0) AS total
                FROM alerts a LEFT JOIN alert_items i ON i.alert_id = a.id
                GROUP BY a.id ORDER BY a.created_at, a.id
                """
            ).fetchall()
        return [
            {
                "id": row["id"],
                "keyword": row["keyword"],
                "language": row["language"],
                "created_at": row["created_at"],
                "last_checked": row["last_checked"] or "",
                "last_error": row["last_error"],
                "new_count": int(row["new_count"]),
                "total": int(row["total"]),
            }
            for row in rows
        ]

    def delete_alert(self, alert_id: int) -> bool:
        with closing(self._connect()) as conn:
            cursor = conn.execute("DELETE FROM alerts WHERE id = ?", (alert_id,))
            conn.commit()
            return cursor.rowcount > 0

    def due_alert_ids(self, interval_minutes: float) -> list[int]:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=interval_minutes)
        due = []
        for alert in self.list_alerts():
            if not alert["last_checked"] or datetime.fromisoformat(alert["last_checked"]) <= cutoff:
                due.append(alert["id"])
        return due

    # —— items ——
    def record_check(self, alert_id: int, search_result: dict[str, Any]) -> int:
        """Store one search result. Returns how many *new* feed items it produced."""
        errors = search_result.get("errors") or {}
        found_at = _now()
        new_items = 0
        with closing(self._connect()) as conn:
            alert = conn.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,)).fetchone()
            if alert is None:
                return 0
            baseline_flags = {"news": bool(alert["baseline_news"]), "videos": bool(alert["baseline_videos"])}
            for kind in ("news", "videos"):
                if kind in errors:
                    continue  # leave this source untouched; retry next time (keeps baseline honest)
                is_baseline = not baseline_flags[kind]
                for item in search_result.get(kind) or []:
                    key = item["url"] if kind == "videos" else f'{item.get("source", "")}|{item["title"]}'.casefold()
                    source = item.get("channel") or item.get("source") or ""
                    relevance = score_match(alert["keyword"], item["title"], source)
                    # Only close matches should interrupt the user (badge + notification). Loosely
                    # related uploads are still stored and listed below the divider, but pre-read.
                    notable = is_best_match(str(relevance["match"]))
                    cursor = conn.execute(
                        """
                        INSERT OR IGNORE INTO alert_items
                            (alert_id, kind, item_key, url, title, source, published, thumbnail, duration,
                             found_at, seen, baseline, match, score)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            alert_id,
                            "video" if kind == "videos" else "news",
                            key,
                            item["url"],
                            item["title"],
                            source,
                            item.get("published") or "",
                            item.get("thumbnail") or "",
                            item.get("duration") or "",
                            found_at,
                            1 if (is_baseline or not notable) else 0,
                            1 if is_baseline else 0,
                            relevance["match"],
                            relevance["score"],
                        ),
                    )
                    if cursor.rowcount and not is_baseline and notable:
                        new_items += 1
                if is_baseline:
                    conn.execute(
                        f"UPDATE alerts SET baseline_{kind} = 1 WHERE id = ?",
                        (alert_id,),
                    )
            error_text = " | ".join(f"{kind}: {message}" for kind, message in errors.items())
            conn.execute(
                "UPDATE alerts SET last_checked = ?, last_error = ? WHERE id = ?",
                (found_at, error_text, alert_id),
            )
            conn.commit()
        return new_items

    def list_items(
        self, alert_id: int | None = None, unseen_only: bool = False, limit: int = 100
    ) -> list[dict[str, Any]]:
        query = (
            "SELECT i.*, a.keyword FROM alert_items i JOIN alerts a ON a.id = i.alert_id WHERE i.baseline = 0"
        )
        params: list[Any] = []
        if alert_id is not None:
            query += " AND i.alert_id = ?"
            params.append(alert_id)
        if unseen_only:
            query += " AND i.seen = 0"
        query += " ORDER BY i.id DESC LIMIT ?"
        params.append(max(1, min(limit, 300)))
        with closing(self._connect()) as conn:
            rows = conn.execute(query, params).fetchall()
        return [_item_dict(row) for row in rows]

    def get_items_by_ids(self, item_ids: list[int]) -> list[dict[str, Any]]:
        """The given items, in the given order (used to export exactly what the feed is showing)."""
        ids = [int(value) for value in item_ids][:1000]
        if not ids:
            return []
        marks = ",".join("?" for _ in ids)
        with closing(self._connect()) as conn:
            rows = conn.execute(
                f"SELECT i.*, a.keyword FROM alert_items i JOIN alerts a ON a.id = i.alert_id WHERE i.id IN ({marks})",
                ids,
            ).fetchall()
        by_id = {row["id"]: _item_dict(row) for row in rows}
        return [by_id[item_id] for item_id in ids if item_id in by_id]

    def mark_seen(self, alert_id: int | None = None, item_ids: list[int] | None = None) -> int:
        with closing(self._connect()) as conn:
            if item_ids:
                marks = ",".join("?" for _ in item_ids)
                cursor = conn.execute(
                    f"UPDATE alert_items SET seen = 1 WHERE seen = 0 AND baseline = 0 AND id IN ({marks})",
                    item_ids,
                )
            elif alert_id is not None:
                cursor = conn.execute(
                    "UPDATE alert_items SET seen = 1 WHERE seen = 0 AND baseline = 0 AND alert_id = ?",
                    (alert_id,),
                )
            else:
                cursor = conn.execute("UPDATE alert_items SET seen = 1 WHERE seen = 0 AND baseline = 0")
            conn.commit()
            return cursor.rowcount


class AlertMonitor:
    """Re-checks due alerts in a background thread; also supports on-demand checks."""

    def __init__(
        self,
        store: AlertStore,
        interval_minutes: float = DEFAULT_INTERVAL_MINUTES,
        search: Callable[..., dict[str, Any]] = web_search,
        tick_seconds: float = 60,
    ) -> None:
        self.store = store
        self.interval_minutes = interval_minutes
        self._search = search
        self._tick_seconds = tick_seconds
        self._stop = threading.Event()
        self._running: set[int] = set()
        self._lock = threading.Lock()

    def start(self) -> None:
        threading.Thread(target=self._loop, name="alert-monitor", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                for alert_id in self.store.due_alert_ids(self.interval_minutes):
                    if self._stop.is_set():
                        return
                    self.check(alert_id)
            except Exception as exc:  # never let the scheduler thread die
                print(f"[alerts] scheduler error: {exc}")
            self._stop.wait(self._tick_seconds)

    def check(self, alert_id: int) -> int | None:
        """Run one alert now. Returns new item count, or None if it is already being checked."""
        with self._lock:
            if alert_id in self._running:
                return None
            self._running.add(alert_id)
        try:
            alert = self.store.get_alert(alert_id)
            if alert is None:
                return 0
            result = self._search(alert["keyword"], language=alert["language"], limit=CHECK_LIMIT, period="week")
            return self.store.record_check(alert_id, result)
        except Exception as exc:
            print(f"[alerts] check failed for alert {alert_id}: {exc}")
            return 0
        finally:
            with self._lock:
                self._running.discard(alert_id)

    def check_async(self, alert_id: int | None = None) -> None:
        """Start checking one alert (or all of them) without blocking the caller."""
        ids = [alert_id] if alert_id is not None else [alert["id"] for alert in self.store.list_alerts()]

        def run() -> None:
            for current in ids:
                self.check(current)

        threading.Thread(target=run, name="alert-check", daemon=True).start()

    def checking_ids(self) -> list[int]:
        with self._lock:
            return sorted(self._running)
