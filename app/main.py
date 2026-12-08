"""FastAPI surface: POST /ask, plus a tiny demo page and a health check."""

from __future__ import annotations

import json
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.config import ROOT, settings
from app.gemini import GeminiError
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


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=800, examples=["What is overfitting?"])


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
    return AskResponse(**result.as_response())


@app.get("/", include_in_schema=False)
def demo() -> FileResponse:
    return FileResponse(ROOT / "web" / "index.html")
