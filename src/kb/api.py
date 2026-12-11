"""FastAPI app: serves the UI and a small JSON API."""

from __future__ import annotations

import hashlib
import logging
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .answer import Answerer
from .config import Settings, configure_logging, load_env
from .ingest import IngestError, load_corpus
from .llm import ProviderError, make_provider
from .retrieve import load_retriever
from .security import DailyCap, InvalidQuestion, RateLimiter, redact, validate_question

log = logging.getLogger("kb")
WEB = Path(__file__).parent / "web"

EXAMPLES = [
    "How long should lumber dry in the oven to measure its moisture content?",
    "Why do nails lose holding power when wood gets wet and dries again?",
    "How deep should moisture meter pins be driven?",
    "What temperature is used in a pre-dryer?",
    "What is the warranty period for this product?",
]

SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
}


def create_app(settings: Settings | None = None, answerer: Answerer | None = None) -> FastAPI:
    s = settings or Settings.from_env()
    app = FastAPI(title="Cited-Answer Knowledge Base (prototype)", docs_url=None, redoc_url=None, openapi_url=None)
    state: dict = {"answerer": answerer, "startup_error": None, "provider_error": None}
    limiter = RateLimiter(s.rate_limit_per_minute)
    cap = DailyCap(s.daily_request_cap, s.usage_path)
    corpus = load_corpus(s.corpus_path)
    docs = {d["id"]: d for d in corpus["documents"]}

    if state["answerer"] is None:
        try:
            retriever = load_retriever(s, auto_ingest=s.auto_ingest)
        except IngestError as exc:
            state["startup_error"] = str(exc)
            log.error("startup_index_unavailable msg=%s", redact(str(exc))[:200])
            retriever = None
        if retriever is not None:
            try:
                state["answerer"] = Answerer(retriever, make_provider(s), docs)
            except ProviderError as exc:
                state["provider_error"] = exc
                log.warning("provider_setup_failed code=%s detail=%s", exc.code, redact(exc.detail)[:200])

    @app.middleware("http")
    async def headers(request: Request, call_next):
        resp = await call_next(request)
        for k, v in SECURITY_HEADERS.items():
            resp.headers.setdefault(k, v)
        return resp

    @app.get("/api/health")
    def health():
        return {"ok": state["answerer"] is not None}

    @app.get("/api/collection")
    def collection():
        a: Answerer | None = state["answerer"]
        provider = a.provider if a else None
        return {
            "name": corpus["collection_name"],
            "description": corpus["collection_description"],
            "documents": [
                {
                    "title": d["title"],
                    "publisher": d["publisher"],
                    "source_url": d["source_url"],
                    "licence": d["licence"],
                    "retrieved": d["retrieved"],
                    "chapters": [x["label"] for x in d["sections"]],
                }
                for d in corpus["documents"]
            ],
            "chunks": len(a.retriever.index.chunks) if a else None,
            "examples": EXAMPLES,
            "max_question_chars": s.max_question_chars,
            "model": {"provider": provider.name, "name": provider.model, "test_mode": provider.is_test_double}
            if provider
            else None,
            "setup_problem": (state["provider_error"].message if state["provider_error"] else state["startup_error"]),
            "status": "prototype",
        }

    @app.post("/api/ask")
    async def ask(request: Request):
        client = request.client.host if request.client else "unknown"
        try:
            body = await request.json()
            question = validate_question(body.get("question") if isinstance(body, dict) else None, s.max_question_chars)
        except InvalidQuestion as exc:
            return JSONResponse({"status": "error", "reason": "invalid_input", "message": str(exc)}, status_code=400)
        except ValueError:
            return JSONResponse(
                {"status": "error", "reason": "invalid_input", "message": "The request could not be read."},
                status_code=400,
            )

        if state["startup_error"]:
            return JSONResponse(
                {
                    "status": "error",
                    "reason": "index_unavailable",
                    "message": "The document index is not built yet. Run `uv run python -m kb.cli ingest` (see README).",
                },
                status_code=503,
            )
        if state["provider_error"]:
            e = state["provider_error"]
            return JSONResponse({"status": "error", "reason": e.code, "message": e.message}, status_code=503)
        if not limiter.allow(client):
            return JSONResponse(
                {
                    "status": "error",
                    "reason": "rate_limited",
                    "message": "Too many questions too quickly. Please wait a minute and try again.",
                },
                status_code=429,
                headers={"Retry-After": "60"},
            )
        if not cap.try_consume():
            return JSONResponse(
                {
                    "status": "error",
                    "reason": "daily_cap",
                    "message": "The demo has reached its daily question limit. Please try again tomorrow.",
                },
                status_code=429,
            )

        t0 = time.perf_counter()
        try:
            result = state["answerer"].answer(question)
        except Exception as exc:  # never leak internals to the client
            log.error("ask_failed type=%s", type(exc).__name__)
            return JSONResponse(
                {
                    "status": "error",
                    "reason": "internal_error",
                    "message": "Something went wrong while answering. Please try again.",
                },
                status_code=500,
            )
        log.info(
            "ask status=%s reason=%s q_len=%d q_hash=%s ms=%d",
            result.status,
            result.reason,
            len(question),
            hashlib.sha256(question.encode()).hexdigest()[:10],
            (time.perf_counter() - t0) * 1000,
        )
        code = 503 if result.status == "error" else 200
        return JSONResponse(result.public(), status_code=code)

    @app.exception_handler(Exception)
    async def unhandled(_: Request, exc: Exception):
        log.error("unhandled type=%s msg=%s", type(exc).__name__, redact(str(exc))[:200])
        return JSONResponse(
            {"status": "error", "reason": "internal_error", "message": "Something went wrong."}, status_code=500
        )

    @app.get("/")
    def index():
        return FileResponse(WEB / "index.html")

    app.mount("/static", StaticFiles(directory=WEB), name="static")
    return app


def app_factory() -> FastAPI:  # uvicorn --factory kb.api:app_factory
    load_env()
    s = Settings.from_env()
    configure_logging(s.log_level)
    return create_app(s)
