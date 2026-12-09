"""FastAPI surface: POST /ask, plus a tiny demo page and a health check."""

from __future__ import annotations

import base64
import json
import secrets
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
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
)

limiter = RateLimiter()


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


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


@app.post("/ask", response_model=AskResponse)
async def ask(request: AskRequest) -> AskResponse:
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
    return AskResponse(**result.as_response())


@app.get("/", include_in_schema=False)
def demo() -> FileResponse:
    return FileResponse(ROOT / "web" / "index.html")
