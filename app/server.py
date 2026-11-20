from __future__ import annotations

import argparse
import json
import mimetypes
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

import requests

from app.friendly_errors import error_payload
from app.singleton import replace_running_server, warn_if_shared
from scraper.doogee_scraper.prompts import (
    product_search_system_prompt,
    sanitize_customer_answer,
)
from scraper.doogee_scraper.i18n import LOCALIZED_LANGUAGES, chat_model_for_language, normalize_language, t, trim_history_for_language, user_answer_directive
from scraper.doogee_scraper.rag.answer import RagEngine
from scraper.doogee_scraper.rag.localize import localize_answer_if_needed
from scraper.doogee_scraper.retrieval.products import (
    ProductFinder,
    describe_filters,
    is_link_request,
    is_picture_request,
)
from scraper.doogee_scraper.retrieval.support import is_support_question
from scraper.doogee_scraper.llm.ollama import OllamaChatClient
from scraper.doogee_scraper.websearch import web_search
from scraper.doogee_scraper.alerts import AlertError, AlertMonitor, AlertStore
from scraper.doogee_scraper.exporting import alert_rows, review_rows, rows_to_csv, safe_filename, search_rows
from scraper.doogee_scraper.reviews import PLATFORMS as REVIEW_PLATFORMS, search_reviews
from scraper.doogee_scraper.appsettings import AppSettings
from scraper.doogee_scraper.insights import analyze as analyze_insights, build_overview
from scraper.doogee_scraper.reportpdf import build_report_pdf


ROOT_DIR = Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT_DIR / "app" / "static"
API_VERSION = "2026.06.03-lang-models-v4"


class AppConfig:
    db_path = ROOT_DIR / "data" / "doogee.sqlite"
    alerts_db_path = ROOT_DIR / "data" / "alerts.sqlite"
    alert_interval_minutes = 30
    ollama_url = "http://localhost:11434"
    embedding_model = "nomic-embed-text"
    chat_model = "llama3.2"
    retrieval_limit = 3
    max_context_chars = 600
    temperature = 0.2
    top_p = 0.9


class DoogeeChatHandler(BaseHTTPRequestHandler):
    config = AppConfig()
    alert_store: AlertStore | None = None
    alert_monitor: AlertMonitor | None = None
    app_settings: AppSettings | None = None

    def do_GET(self) -> None:
        path = unquote(self.path.split("?", 1)[0])
        if path == "/api/websearch":
            self._handle_web_search()
            return
        if path == "/api/reviews":
            self._handle_reviews()
            return
        if path == "/api/settings":
            self._handle_settings_get()
            return
        if path in {"/api/alerts", "/api/alerts/items"}:
            self._handle_alerts_get(path)
            return
        if path == "/api/health":
            self._send_json(
                {
                    "status": "ok",
                    "api_version": API_VERSION,
                    "picture_routing": True,
                }
            )
            return
        if path == "/":
            path = "/index.html"
        file_path = (STATIC_DIR / path.lstrip("/")).resolve()
        if not str(file_path).startswith(str(STATIC_DIR.resolve())) or not file_path.exists():
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return
        content_type = mimetypes.guess_type(file_path)[0] or "application/octet-stream"
        data = file_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        if self.path.startswith("/api/alerts"):
            self._handle_alerts_post()
            return
        if self.path == "/api/shutdown":
            # Used by a newer copy of the app to replace this one; only ever from this computer.
            if self.client_address[0] not in {"127.0.0.1", "::1"}:
                self.send_error(HTTPStatus.FORBIDDEN, "Local requests only")
                return
            self._send_json({"stopping": True})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        if self.path == "/api/export/search":
            self._handle_search_export()
            return
        if self.path == "/api/export/reviews":
            self._handle_reviews_export()
            return
        if self.path == "/api/settings":
            self._handle_settings_post()
            return
        if self.path == "/api/insights/analyze":
            self._handle_insights_analyze()
            return
        if self.path == "/api/insights/report":
            self._handle_insights_report()
            return
        if self.path != "/api/ask":
            self.send_error(HTTPStatus.NOT_FOUND, "Endpoint not found")
            return

        try:
            payload = self._read_json()
            question = str(payload.get("question", "")).strip()
            if not question:
                self._send_json({"error": "Question is required."}, status=HTTPStatus.BAD_REQUEST)
                return

            started = time.perf_counter()
            request_settings = read_request_settings(payload, self.config)
            language = normalize_language(payload.get("language"), question)
            history = trim_history_for_language(
                normalize_history(payload.get("history") or []),
                language,
                question,
            )
            context_products = payload.get("context_products") or []
            support_question = is_support_question(question)
            if support_question:
                context_products = []

            if is_picture_request(question):
                picture_answer = answer_picture_question(
                    db_path=self.config.db_path,
                    question=question,
                    context_products=context_products,
                    history=history,
                    language=language,
                )
                elapsed_ms = round((time.perf_counter() - started) * 1000)
                picture_answer = finalize_response(
                    picture_answer,
                    handler=picture_answer.get("handler") or "picture",
                    question=question,
                    elapsed_ms=elapsed_ms,
                    settings=request_settings,
                    config=self.config,
                )
                self._send_json(picture_answer)
                return

            product_answer = answer_product_question(
                db_path=self.config.db_path,
                question=question,
                context_products=context_products,
                history=history,
                language=language,
            )
            if product_answer is not None and not is_picture_request(question) and not support_question:
                elapsed_ms = round((time.perf_counter() - started) * 1000)
                if product_answer.get("handler") != "product_link" and not is_picture_request(question):
                    product_answer = maybe_summarize_product_answer(
                        product_answer,
                        question=question,
                        history=history,
                        config=self.config,
                        settings=request_settings,
                        language=language,
                    )
                apply_image_policy(product_answer, question)
                product_answer = finalize_response(
                    product_answer,
                    handler=product_answer.get("handler") or "product_search",
                    question=question,
                    elapsed_ms=elapsed_ms,
                    settings=request_settings,
                    config=self.config,
                )
                self._send_json(product_answer)
                return

            if is_picture_request(question):
                picture_answer = answer_picture_question(
                    db_path=self.config.db_path,
                    question=question,
                    context_products=context_products,
                    history=history,
                    language=language,
                )
                elapsed_ms = round((time.perf_counter() - started) * 1000)
                picture_answer = finalize_response(
                    picture_answer,
                    handler=picture_answer.get("handler") or "picture",
                    question=question,
                    elapsed_ms=elapsed_ms,
                    settings=request_settings,
                    config=self.config,
                )
                self._send_json(picture_answer)
                return

            engine = RagEngine(
                db_path=self.config.db_path,
                ollama_url=self.config.ollama_url,
                embedding_model=self.config.embedding_model,
                chat_model=request_settings["chat_model"],
                temperature=request_settings["temperature"],
                top_p=request_settings["top_p"],
            )
            try:
                answer = engine.answer(
                    question,
                    limit=request_settings["retrieval_limit"],
                    tags=payload.get("tags") or None,
                    source_type=payload.get("source_type") or infer_source_type(question),
                    max_context_chars=request_settings["max_context_chars"],
                    history=history,
                    context_products=context_products,
                    language=language,
                )
            finally:
                engine.close()
            elapsed_ms = round((time.perf_counter() - started) * 1000)
            response_payload = to_response(answer, elapsed_ms, question)
            apply_image_policy(response_payload, question)
            response_payload = finalize_response(
                response_payload,
                handler="support" if support_question else "rag",
                question=question,
                elapsed_ms=elapsed_ms,
                settings=request_settings,
                config=self.config,
            )
            self._send_json(response_payload)
        except Exception as exc:
            self._send_json(
                error_payload(
                    exc,
                    ollama_url=self.config.ollama_url,
                    model=locals().get("request_settings", {}).get("chat_model"),
                    inline_fix=False,
                ),
                status=HTTPStatus.INTERNAL_SERVER_ERROR,
            )

    def _handle_web_search(self) -> None:
        params = parse_qs(urlsplit(self.path).query)
        query = (params.get("q") or [""])[0].strip()
        if not query:
            self._send_json({"error": "Search keywords are required."}, status=HTTPStatus.BAD_REQUEST)
            return
        language = normalize_language((params.get("lang") or [None])[0], query)
        try:
            period = (params.get("period") or ["any"])[0]
            if period not in {"any", "day", "week", "month", "year", "custom"}:
                period = "any"
            self._send_json(
                web_search(
                    query,
                    language=language,
                    limit=clamp_int((params.get("limit") or [8])[0], 1, 50, 8),
                    period=period,
                    date_from=(params.get("from") or [None])[0],
                    date_to=(params.get("to") or [None])[0],
                )
            )
        except Exception as exc:
            self._send_failure(exc, "Web search failed.", HTTPStatus.INTERNAL_SERVER_ERROR)

    def _handle_reviews(self) -> None:
        params = parse_qs(urlsplit(self.path).query)
        query = (params.get("q") or [""])[0].strip()
        if not query:
            self._send_json({"error": "Search keywords are required."}, status=HTTPStatus.BAD_REQUEST)
            return
        language = normalize_language((params.get("lang") or [None])[0], query)
        period = (params.get("period") or ["any"])[0]
        if period not in {"any", "day", "week", "month", "year", "custom"}:
            period = "any"
        platforms = [key for key in (params.get("platforms") or [""])[0].split(",") if key in REVIEW_PLATFORMS]
        try:
            self._send_json(
                search_reviews(
                    query,
                    language=language,
                    limit=clamp_int((params.get("limit") or [10])[0], 1, 30, 10),
                    period=period,
                    date_from=(params.get("from") or [None])[0],
                    date_to=(params.get("to") or [None])[0],
                    platforms=platforms or None,
                    keys=self.app_settings.keys() if self.app_settings else None,
                    yelp_location=self.app_settings.yelp_location() if self.app_settings else "United States",
                )
            )
        except Exception as exc:
            self._send_failure(exc, "Review search failed.", HTTPStatus.INTERNAL_SERVER_ERROR)

    def _send_failure(self, exc: Exception, prefix: str, status: HTTPStatus) -> None:
        payload = error_payload(exc, self.config.ollama_url)
        payload["error"] = f"{prefix} {payload['error']}"
        self._send_json(payload, status=status)

    def _ollama_models(self) -> tuple[list[str], str]:
        """Installed Ollama models (embedding models left out) and an error text if Ollama is unreachable."""
        try:
            with requests.Session() as session:
                session.trust_env = False
                response = session.get(f"{self.config.ollama_url.rstrip('/')}/api/tags", timeout=4)
            response.raise_for_status()
            names = [m.get("name", "") for m in response.json().get("models", [])]
            return sorted(n for n in names if n and "embed" not in n.lower()), ""
        except Exception as exc:
            return [], error_payload(exc, self.config.ollama_url)["error"]

    def _settings_payload(self) -> dict[str, Any]:
        settings = self.app_settings
        payload = settings.public() if settings else {"features": {}, "models": {}, "keys": {}, "yelp_location": ""}
        models, error = self._ollama_models()
        payload["available_models"] = models
        payload["ollama_error"] = error
        payload["default_model"] = self.config.chat_model
        return payload

    def _handle_settings_get(self) -> None:
        self._send_json(self._settings_payload())

    def _handle_settings_post(self) -> None:
        if self.app_settings is None:
            self._send_json({"error": "Settings are not available."}, status=HTTPStatus.SERVICE_UNAVAILABLE)
            return
        try:
            self.app_settings.update(self._read_json())
            self._send_json(self._settings_payload())
        except Exception as exc:
            self._send_failure(exc, "Could not save settings.", HTTPStatus.BAD_REQUEST)

    def _handle_insights_analyze(self) -> None:
        try:
            payload = self._read_json()
            scope = str(payload.get("scope") or "report")
            if scope not in {"search", "reviews", "alerts", "report"}:
                scope = "report"
            language = normalize_language(payload.get("language"), "")
            query = " ".join(str(payload.get("query") or "").split())[:200]

            def dict_list(value: Any) -> list[dict[str, Any]]:
                return [entry for entry in value if isinstance(entry, dict)] if isinstance(value, list) else []

            search = payload.get("search") if isinstance(payload.get("search"), dict) else None
            if search:
                search = {"news": dict_list(search.get("news")), "videos": dict_list(search.get("videos"))}
            overview = build_overview(query, search, dict_list(payload.get("reviews")), dict_list(payload.get("alerts")))

            chosen = self.app_settings.model_for(scope) if self.app_settings else ""
            model = chosen or self.config.chat_model
            client = OllamaChatClient(self.config.ollama_url, model, timeout_seconds=240, temperature=0.3, num_ctx=8192, json_mode=True)
            started = time.perf_counter()
            result = analyze_insights(scope, language, overview, client.chat)
            result["model"] = model
            result["elapsed_ms"] = int((time.perf_counter() - started) * 1000)
            self._send_json({"analysis": result, "overview": overview})
        except Exception as exc:
            self._send_failure(exc, "Analysis failed.", HTTPStatus.BAD_REQUEST)

    def _handle_insights_report(self) -> None:
        try:
            pdf = build_report_pdf(self._read_json())
        except Exception as exc:
            self._send_failure(exc, "Could not build the PDF.", HTTPStatus.BAD_REQUEST)
            return
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/pdf")
        self.send_header("Content-Disposition", 'attachment; filename="doogee-insights-report.pdf"')
        self.send_header("Content-Length", str(len(pdf)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(pdf)

    def _handle_reviews_export(self) -> None:
        try:
            payload = self._read_json()
            query = " ".join(str(payload.get("query") or "").split())[:200]
            raw = payload.get("reviews")
            reviews = [entry for entry in raw if isinstance(entry, dict)] if isinstance(raw, list) else []
            self._send_csv(rows_to_csv(review_rows(query, reviews)), safe_filename("doogee-reviews", query))
        except Exception as exc:
            self._send_failure(exc, "Export failed.", HTTPStatus.BAD_REQUEST)

    def _handle_search_export(self) -> None:
        try:
            payload = self._read_json()
            query = " ".join(str(payload.get("query") or "").split())[:200]

            def dict_list(value: Any) -> list[dict[str, Any]]:
                return [entry for entry in value if isinstance(entry, dict)] if isinstance(value, list) else []

            data = rows_to_csv(search_rows(query, dict_list(payload.get("news")), dict_list(payload.get("videos"))))
            self._send_csv(data, safe_filename("doogee-search", query))
        except Exception as exc:
            self._send_failure(exc, "Export failed.", HTTPStatus.BAD_REQUEST)

    def _send_csv(self, data: bytes, filename: str) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _handle_alerts_get(self, path: str) -> None:
        store, monitor = self.alert_store, self.alert_monitor
        if store is None or monitor is None:
            self._send_json({"error": "Alerts are not available."}, status=HTTPStatus.SERVICE_UNAVAILABLE)
            return
        params = parse_qs(urlsplit(self.path).query)
        if path == "/api/alerts":
            alerts = store.list_alerts()
            self._send_json(
                {
                    "alerts": alerts,
                    "new_total": sum(alert["new_count"] for alert in alerts),
                    "interval_minutes": monitor.interval_minutes,
                    "checking": monitor.checking_ids(),
                }
            )
            return
        raw_alert = (params.get("alert_id") or [""])[0]
        self._send_json(
            {
                "items": store.list_items(
                    alert_id=int(raw_alert) if raw_alert.isdigit() else None,
                    unseen_only=(params.get("unseen") or ["0"])[0] == "1",
                    limit=clamp_int((params.get("limit") or [100])[0], 1, 300, 100),
                )
            }
        )

    def _handle_alerts_post(self) -> None:
        store, monitor = self.alert_store, self.alert_monitor
        if store is None or monitor is None:
            self._send_json({"error": "Alerts are not available."}, status=HTTPStatus.SERVICE_UNAVAILABLE)
            return
        try:
            payload = self._read_json()
            action = urlsplit(self.path).path
            if action == "/api/alerts":
                alert = store.create_alert(
                    str(payload.get("keyword") or ""),
                    language=normalize_language(payload.get("language"), str(payload.get("keyword") or "")),
                )
                monitor.check_async(alert["id"])  # first run records the baseline
                self._send_json({"alert": alert}, status=HTTPStatus.CREATED)
            elif action == "/api/alerts/delete":
                deleted = store.delete_alert(clamp_int(payload.get("id"), 1, 2**31, 0))
                self._send_json({"deleted": deleted})
            elif action == "/api/alerts/check":
                raw_id = payload.get("id")
                monitor.check_async(clamp_int(raw_id, 1, 2**31, 0) if raw_id is not None else None)
                self._send_json({"started": True})
            elif action == "/api/alerts/export":
                # Export exactly the items the feed is showing (after the user's filters), in order.
                raw_ids = payload.get("item_ids")
                item_ids = [int(value) for value in raw_ids if str(value).isdigit()] if isinstance(raw_ids, list) else []
                items = store.get_items_by_ids(item_ids)
                labels = {item["keyword"] for item in items}
                label = next(iter(labels)) if len(labels) == 1 else ""
                self._send_csv(rows_to_csv(alert_rows(items)), safe_filename("doogee-alerts", label))
            elif action == "/api/alerts/seen":
                raw_ids = payload.get("item_ids")
                item_ids = [int(value) for value in raw_ids if str(value).isdigit()] if isinstance(raw_ids, list) else None
                raw_alert = payload.get("alert_id")
                marked = store.mark_seen(
                    alert_id=clamp_int(raw_alert, 1, 2**31, 0) if raw_alert is not None else None,
                    item_ids=item_ids,
                )
                self._send_json({"marked": marked})
            else:
                self.send_error(HTTPStatus.NOT_FOUND, "Endpoint not found")
        except AlertError as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
        except Exception as exc:
            self._send_failure(exc, "Alert request failed.", HTTPStatus.INTERNAL_SERVER_ERROR)

    def log_message(self, format: str, *args: Any) -> None:
        print(f"[web] {self.address_string()} - {format % args}")

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        data = self.rfile.read(length).decode("utf-8")
        return json.loads(data or "{}")

    def _send_json(self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def to_response(answer, elapsed_ms: int, question: str) -> dict[str, Any]:
    show_images = is_picture_request(question)
    sources = [
        {
            "title": source.title,
            "type": source.source_type,
            "url": source.source_url,
            "score": round(source.score, 4),
            "tags": source.tags[:10],
            "images": source.images[:5] if show_images else [],
        }
        for source in answer.sources
    ]
    products = [
        {
            "source_id": source.source_id,
            "handle": source.source_id,
            "title": source.title,
            "url": source.source_url,
            "image": source.images[0] if source.images else "",
            "tags": source.tags[:6],
            "score": round(source.score, 4),
        }
        for source in answer.sources
        if source.source_type == "product"
    ][:3]
    return {
        "question": answer.question,
        "answer": answer.answer,
        "sources": sources,
        "images": answer.images[:8] if show_images else [],
        "show_images": show_images,
        "products": products,
        "elapsed_ms": elapsed_ms,
    }


def finalize_response(
    payload: dict[str, Any],
    handler: str,
    question: str,
    elapsed_ms: int,
    settings: dict[str, Any],
    config: AppConfig | None = None,
) -> dict[str, Any]:
    language = settings.get("language", "en")
    if config is not None and handler not in {"picture_miss"}:
        payload["answer"] = localize_answer_if_needed(
            str(payload.get("answer", "")),
            language,
            question,
            ollama_url=config.ollama_url,
            chat_model=settings["chat_model"],
            temperature=settings["temperature"],
            top_p=settings["top_p"],
        )
    payload["answer"] = sanitize_customer_answer(
        payload.get("answer", ""),
        strip_product_urls=not customer_wants_urls(question),
    )
    payload["question"] = question
    payload["elapsed_ms"] = elapsed_ms
    payload["settings"] = settings
    payload["handler"] = handler
    payload["language"] = settings.get("language", "en")
    payload["api_version"] = API_VERSION
    if handler == "picture":
        payload["show_images"] = bool(payload.get("images"))
    elif handler == "picture_miss":
        payload["show_images"] = False
    return payload


def customer_wants_urls(question: str) -> bool:
    value = question.lower()
    return any(
        term in value
        for term in (
            "url",
            "link",
            "direct link",
            "http",
            "链接",
            "网址",
            "produktseite",
            "shopseite",
            "shop-seite",
            "lien",
            "page produit",
        )
    )


def apply_image_policy(payload: dict[str, Any], question: str) -> None:
    show_images = is_picture_request(question)
    payload["show_images"] = show_images
    if show_images:
        return
    payload["images"] = []


def read_request_settings(payload: dict[str, Any], config: AppConfig) -> dict[str, Any]:
    settings = payload.get("settings") if isinstance(payload.get("settings"), dict) else {}
    question = str(payload.get("question") or "")
    language = normalize_language(payload.get("language"), question)
    chosen_model = DoogeeChatHandler.app_settings.model_for("chat") if DoogeeChatHandler.app_settings else ""
    return {
        "chat_model": chosen_model or chat_model_for_language(language),
        "temperature": clamp_float(settings.get("temperature"), 0.0, 1.2, config.temperature),
        "top_p": clamp_float(settings.get("top_p"), 0.1, 1.0, config.top_p),
        "retrieval_limit": clamp_int(settings.get("retrieval_limit"), 2, 8, config.retrieval_limit),
        "max_context_chars": clamp_int(settings.get("max_context_chars"), 300, 1600, config.max_context_chars),
        "language": language,
    }


def clamp_float(value: Any, minimum: float, maximum: float, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, number))


def clamp_int(value: Any, minimum: int, maximum: int, default: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, number))


def answer_picture_question(
    db_path: Path,
    question: str,
    context_products: list[dict[str, Any]],
    history: list[dict[str, str]] | None = None,
    language: str | None = None,
) -> dict[str, Any]:
    finder = ProductFinder(db_path)
    try:
        return finder.answer(
            question,
            context_products=context_products,
            history=history,
            language=language,
        ) or finder._picture_not_found_answer(normalize_language(language, question))
    finally:
        finder.close()


def answer_product_question(
    db_path: Path,
    question: str,
    context_products: list[dict[str, Any]],
    history: list[dict[str, str]] | None = None,
    language: str | None = None,
) -> dict[str, Any] | None:
    finder = ProductFinder(db_path)
    try:
        return finder.answer(
            question,
            context_products=context_products,
            history=history,
            language=language,
        )
    finally:
        finder.close()


def normalize_history(raw_history: list[dict[str, Any]]) -> list[dict[str, str]]:
    history: list[dict[str, str]] = []
    for turn in raw_history:
        role = turn.get("role")
        content = str(turn.get("content") or "").strip()
        if role in {"user", "assistant"} and content:
            history.append({"role": role, "content": content})
    return history[-8:]


def maybe_summarize_product_answer(
    product_answer: dict[str, Any],
    question: str,
    history: list[dict[str, str]],
    config: AppConfig,
    settings: dict[str, Any],
    language: str | None = None,
) -> dict[str, Any]:
    needs_llm_summary = product_answer.pop("needs_llm_summary", False)
    lang = normalize_language(language, question)
    handler = str(product_answer.get("handler") or "")
    localize_via_llm = lang in LOCALIZED_LANGUAGES and handler not in {"product_link", "picture", "picture_miss"}

    if not needs_llm_summary and not localize_via_llm:
        product_answer.pop("filters", None)
        return product_answer

    filters = product_answer.pop("filters", {})
    partial_matches = product_answer.pop("partial_matches", False)
    filters_desc = describe_filters_dict(filters) if filters else ""
    user_context = "\n".join(
        f"User: {turn['content']}" for turn in history if turn.get("role") == "user"
    )
    partial_note = ""
    if partial_matches:
        partial_note = t("partial_match_note", lang)

    if needs_llm_summary and filters_desc:
        prompt = f"""Conversation so far:
{user_context or "No prior messages."}

Current question:
{question}

Combined requirements:
{filters_desc}
{partial_note}
Official DOOGEE store matches:
{product_answer.get("answer", "No matches found.")}

Write a clear recommendation that respects every combined requirement above.

{user_answer_directive(lang)}"""
    else:
        prompt = f"""Conversation so far:
{user_context or "No prior messages."}

Current question:
{question}

Official DOOGEE store data:
{product_answer.get("answer", "No matches found.")}

Write a clear, customer-friendly answer based on the data above.

{user_answer_directive(lang)}"""
    client = OllamaChatClient(
        config.ollama_url,
        settings["chat_model"],
        temperature=settings["temperature"],
        top_p=settings["top_p"],
    )
    try:
        product_answer["answer"] = sanitize_customer_answer(
            client.chat_messages(
                [
                    {"role": "system", "content": product_search_system_prompt(lang)},
                    {"role": "user", "content": prompt},
                ]
            ),
            strip_product_urls=True,
        )
    except Exception:
        pass

    return product_answer


def describe_filters_dict(filters: dict[str, Any]) -> str:
    from scraper.doogee_scraper.retrieval.products import ProductFilters

    return describe_filters(
        ProductFilters(
            min_battery_mah=filters.get("min_battery_mah"),
            max_price=filters.get("max_price"),
            min_storage_gb=filters.get("min_storage_gb"),
            needs_night_vision=bool(filters.get("needs_night_vision")),
            released_since=filters.get("released_since"),
        )
    )


def infer_source_type(question: str) -> str | None:
    if is_support_question(question):
        return "page"
    value = question.lower()
    product_terms = (
        "phone",
        "tablet",
        "watch",
        "headphone",
        "speaker",
        "product",
        "battery",
        "android",
        "5g",
        "price",
        "recommend",
        "compare",
        "image",
        "picture",
        "photo",
        "available",
        "buy",
        "rugged",
        "手机",
        "平板",
        "手表",
        "耳机",
        "电池",
        "价格",
        "推荐",
        "图片",
        "照片",
        "三防",
        "户外",
        "handy",
        "telefon",
        "tablet",
        "uhr",
        "kopfhörer",
        "kopfhorer",
        "akku",
        "preis",
        "empfehl",
        "empfehlen",
        "vergleich",
        "bild",
        "foto",
        "kaufen",
        "bestellen",
        "robust",
        "outdoor",
        "téléphone",
        "telephone",
        "portable",
        "tablette",
        "montre",
        "écouteurs",
        "ecouteurs",
        "batterie",
        "prix",
        "recommand",
        "comparer",
        "image",
        "photo",
        "acheter",
        "commander",
        "robuste",
    )
    support_terms = (
        "warranty",
        "shipping",
        "refund",
        "privacy",
        "terms",
        "保修",
        "发货",
        "退款",
        "隐私",
        "条款",
        "garantie",
        "versand",
        "rückerstattung",
        "rueckerstattung",
        "datenschutz",
        "agb",
        "livraison",
        "remboursement",
        "retour",
        "confidentialité",
        "confidentialite",
        "conditions",
    )
    if any(term in value for term in support_terms):
        return "page"
    if any(term in value for term in product_terms):
        return "product"
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local Doogee chatbot web app.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", default=str(AppConfig.db_path))
    parser.add_argument("--ollama-url", default=AppConfig.ollama_url)
    parser.add_argument("--embedding-model", default=AppConfig.embedding_model)
    parser.add_argument("--chat-model", default=AppConfig.chat_model)
    parser.add_argument("--alerts-db", default=str(AppConfig.alerts_db_path))
    parser.add_argument("--settings-file", default=str(ROOT_DIR / "data" / "settings.json"))
    parser.add_argument(
        "--alert-interval",
        type=float,
        default=AppConfig.alert_interval_minutes,
        help="Minutes between keyword alert checks (default: 30).",
    )
    args = parser.parse_args()
    replace_running_server(args.host, args.port)  # stop any older copy still holding the port

    DoogeeChatHandler.app_settings = AppSettings(Path(args.settings_file))
    alert_store = AlertStore(Path(args.alerts_db))
    alert_monitor = AlertMonitor(alert_store, interval_minutes=max(1.0, args.alert_interval))
    DoogeeChatHandler.alert_store = alert_store
    DoogeeChatHandler.alert_monitor = alert_monitor
    alert_monitor.start()

    DoogeeChatHandler.config.db_path = Path(args.db)
    DoogeeChatHandler.config.ollama_url = args.ollama_url
    DoogeeChatHandler.config.embedding_model = args.embedding_model
    DoogeeChatHandler.config.chat_model = args.chat_model

    server = ThreadingHTTPServer((args.host, args.port), DoogeeChatHandler)
    print("=" * 60)
    print(f"DOOGEE Chatbot  API {API_VERSION}")
    print(f"Running at http://{args.host}:{args.port}")
    print("Health check: /api/health")
    print("Picture requests return images — NOT product lists.")
    print("=" * 60)
    warn_if_shared(args.port)
    print(f"Using chat model: {args.chat_model}")
    print(f"Keyword alerts: checking every {alert_monitor.interval_minutes:g} min ({args.alerts_db})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
    finally:
        server.server_close()
        alert_monitor.stop()


if __name__ == "__main__":
    main()
