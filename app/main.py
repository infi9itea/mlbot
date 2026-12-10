"""FastAPI surface: POST /ask, plus a tiny demo page and a health check."""

from __future__ import annotations

import base64
import json
import secrets
import time
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, field_validator

from app.config import ROOT, settings
from app.gemini import GeminiError
from app.limits import RateLimiter
from app.rag.answer import answer

app = FastAPI(
    title="Machine Learning Essentials QA",
    description="Answers questions about the 48-page book, with page-level sources.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Response-Time-Ms", "X-Model", "X-Retrieval-Mode"],
)

limiter = RateLimiter()


def _client_ip(request: Request) -> str:
    direct = request.client.host if request.client else "unknown"
    trusted = max(settings.trusted_proxy_count, 0)
    if trusted == 0:
        return direct
    forwarded = request.headers.get("x-forwarded-for", "")
    if not forwarded:
        return direct
    parts = [part.strip() for part in forwarded.split(",") if part.strip()]
    if len(parts) < trusted:
        return direct
    return parts[-trusted]


def _basic_password_ok(header: str, password: str) -> bool:
    if not header.lower().startswith("basic "):
        return False
    try:
        decoded = base64.b64decode(header.split(" ", 1)[1]).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return False
    _, _, supplied = decoded.partition(":")
    return secrets.compare_digest(supplied, password)


@app.middleware("http")
async def protect_shared_demo(request: Request, call_next):
    # Health checks must stay open for the host, and CORS preflights carry no
    # credentials by design.
    if request.url.path == "/health" or request.method == "OPTIONS":
        return await call_next(request)

    if settings.demo_password and not _basic_password_ok(
        request.headers.get("authorization", ""), settings.demo_password
    ):
        return JSONResponse(
            {"detail": "Authentication required"},
            status_code=401,
            headers={"WWW-Authenticate": 'Basic realm="mlbot"'},
        )

    if request.url.path == "/ask" and request.method == "POST":
        allowed, retry_after = limiter.allow(
            _client_ip(request),
            settings.rate_limit_per_hour,
            settings.rate_limit_per_day,
        )
        if not allowed:
            return JSONResponse(
                {"detail": "Rate limit reached. Try again later."},
                status_code=429,
                headers={"Retry-After": str(retry_after)},
            )

    return await call_next(request)


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=800, examples=["What is overfitting?"])

    @field_validator("question")
    @classmethod
    def question_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("question must not be blank")
        return value


class Source(BaseModel):
    section: str
    page: int = Field(ge=1, le=48)
    type: Literal["text", "table", "figure", "formula"]
    label: str


class AskResponse(BaseModel):
    answer: str
    sources: list[Source]


@app.get("/health")
def health() -> dict:
    meta_path = settings.index_dir / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else None
    return {"status": "ok" if meta else "index-missing", "index": meta}


@lru_cache(maxsize=1)
def _extracted_catalog() -> tuple[dict[str, dict], dict[str, dict], dict[str, Path]]:
    if not settings.extracted_path.exists():
        return {}, {}, {}
    data = json.loads(settings.extracted_path.read_text(encoding="utf-8"))
    tables = {t["label"].lower(): t for t in data.get("tables", []) if t.get("label")}
    figures = {f["label"].lower(): f for f in data.get("figures", []) if f.get("label")}
    figure_files: dict[str, Path] = {}
    figures_dir = (settings.data_dir / "figures").resolve()
    for fig in figures.values():
        rel = fig.get("image", "")
        if not rel:
            continue
        candidate = (ROOT / rel).resolve()
        if candidate.is_relative_to(figures_dir) and candidate.exists():
            figure_files[candidate.name] = candidate
    return tables, figures, figure_files


@app.post("/ask", response_model=AskResponse)
async def ask(request: AskRequest, response: Response) -> AskResponse:
    started = time.perf_counter()
    try:
        result = await run_in_threadpool(answer, request.question)
    except GeminiError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except OSError as exc:
        # e.g. data/index/ is missing or unreadable. The service is not ready;
        # that is a 503, not a 500 with a stack trace.
        raise HTTPException(
            status_code=503, detail=f"Index unavailable: {exc}"
        ) from exc
    elapsed_ms = int(round((time.perf_counter() - started) * 1000))
    response.headers["X-Response-Time-Ms"] = str(elapsed_ms)
    response.headers["X-Model"] = result.model or (
        "python" if result.used_calculator else "threshold"
    )
    response.headers["X-Retrieval-Mode"] = result.retrieval_mode
    return AskResponse(**result.as_response())


@app.get("/preview/table/{label}", include_in_schema=False)
def preview_table(label: str) -> dict:
    tables, _, _ = _extracted_catalog()
    table = tables.get(label.strip().lower())
    if not table:
        raise HTTPException(status_code=404, detail=f"Unknown table: {label}")
    return {
        "label": table["label"],
        "section": table["section"],
        "page": table["page"],
        "caption": table["caption"],
        "header": table["header"],
        "rows": table["rows"],
    }


@app.get("/preview/figure/{label}", include_in_schema=False)
def preview_figure(label: str) -> dict:
    _, figures, figure_files = _extracted_catalog()
    figure = figures.get(label.strip().lower())
    if not figure:
        raise HTTPException(status_code=404, detail=f"Unknown figure: {label}")
    filename = Path(figure.get("image", "")).name
    image_url = f"/figures/{quote(filename)}" if filename in figure_files else ""
    return {
        "label": figure["label"],
        "section": figure["section"],
        "page": figure["page"],
        "caption": figure["caption"],
        "image_url": image_url,
    }


@app.get("/figures/{filename}", include_in_schema=False)
def figure_image(filename: str) -> FileResponse:
    _, _, figure_files = _extracted_catalog()
    path = figure_files.get(filename)
    if not path:
        raise HTTPException(status_code=404, detail="Figure image not found")
    return FileResponse(path, media_type="image/png")


@app.get("/", include_in_schema=False)
def demo() -> FileResponse:
    return FileResponse(ROOT / "web" / "index.html")
