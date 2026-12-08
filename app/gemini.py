"""Minimal Gemini client: text, vision, embeddings, retries and model fallback.

The free tier is flaky: the newest model can return 503 under load and a
per-minute quota returns 429. Both are transient, so every call is retried with
exponential backoff and then repeated on the fallback model.
"""

from __future__ import annotations

import base64
import json
import time
from pathlib import Path

import httpx

from app.config import settings

BASE = "https://generativelanguage.googleapis.com/v1beta"
RETRY_STATUS = {429, 500, 502, 503, 504}


class GeminiError(RuntimeError):
    pass


def _headers() -> dict[str, str]:
    if not settings.gemini_api_key:
        raise GeminiError(
            "GEMINI_API_KEY is not set. Copy .env.example to .env and add your key."
        )
    return {"x-goog-api-key": settings.gemini_api_key}


def _post(path: str, payload: dict, timeout: float = 90.0) -> dict:
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(f"{BASE}/{path}", headers=_headers(), json=payload)
    if resp.status_code != 200:
        raise GeminiError(f"HTTP {resp.status_code}: {resp.text[:400]}")
    return resp.json()


def _with_retries(fn, attempts: int = 4):
    last: Exception | None = None
    for i in range(attempts):
        try:
            return fn()
        except (GeminiError, httpx.HTTPError) as exc:
            last = exc
            message = str(exc)
            if "per day limit" in message or "per day" in message:
                raise
            transient = isinstance(exc, httpx.HTTPError) or any(
                token in message for token in ("HTTP 429", "HTTP 500", "HTTP 502", "HTTP 503", "HTTP 504")
            )
            if not transient or i == attempts - 1:
                raise
            time.sleep(2.0 * (2**i))
    raise last  # pragma: no cover


def _candidates() -> list[str]:
    models = [settings.gemini_model, settings.gemini_fallback_model, settings.gemini_preview_model]
    seen: list[str] = []
    for model in models:
        if model and model not in seen:
            seen.append(model)
    return seen


def generate(prompt: str, image: str | Path | None = None, temperature: float = 0.2,
             max_tokens: int = 1200, json_mode: bool = False) -> str:
    return generate_with_model(prompt, image, temperature, max_tokens, json_mode)[0]


def generate_with_model(prompt: str, image: str | Path | None = None, temperature: float = 0.2,
                        max_tokens: int = 1200, json_mode: bool = False) -> tuple[str, str]:
    """One prompt in, text and the model that produced it out."""

    parts: list[dict] = [{"text": prompt}]
    if image is not None:
        data = Path(image).read_bytes()
        suffix = Path(image).suffix.lower().lstrip(".") or "png"
        mime = "image/jpeg" if suffix in {"jpg", "jpeg"} else f"image/{suffix}"
        parts.append(
            {
                "inline_data": {
                    "mime_type": mime,
                    "data": base64.b64encode(data).decode("ascii"),
                }
            }
        )

    generation_config: dict = {
        "temperature": temperature,
        "maxOutputTokens": max_tokens,
    }
    if json_mode:
        generation_config["responseMimeType"] = "application/json"

    payload = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": generation_config,
    }

    errors: list[str] = []
    for model in _candidates():
        # Gemini 3 models think by default; the lite fallback rejects the
        # thinking config, so try with it and retry once without on a 400.
        for thinking in (True, False):
            payload["generationConfig"] = dict(generation_config)
            if thinking and settings.thinking_budget >= 0 and "lite" not in model:
                payload["generationConfig"]["thinkingConfig"] = {
                    "thinkingBudget": settings.thinking_budget
                }
            try:
                data = _with_retries(lambda m=model: _post(f"models/{m}:generateContent", payload))
                return _text_from_response(data), model
            except (GeminiError, httpx.HTTPError) as exc:
                errors.append(f"{model}{' (thinking)' if thinking else ''}: {exc}")
                if "HTTP 400" in str(exc) and thinking:
                    continue
                break

    # Free-tier Gemini quotas are per model and per day. A text-only request
    # can still be answered by Groq; vision and embeddings stay on Gemini.
    if image is None and settings.groq_api_key:
        try:
            from app.groq import generate as groq_generate

            text, model = groq_generate(prompt, temperature, max_tokens)
            return text, model
        except Exception as exc:  # GroqError or a transport error
            errors.append(f"groq: {exc}")

    raise GeminiError("All generation models failed:\n" + "\n".join(errors))


def _text_from_response(data: dict) -> str:
    candidates = data.get("candidates") or []
    if not candidates:
        raise GeminiError(f"No candidates in response: {json.dumps(data)[:300]}")
    parts = candidates[0].get("content", {}).get("parts", [])
    text = "".join(part.get("text", "") for part in parts).strip()
    if not text:
        finish = candidates[0].get("finishReason", "unknown")
        raise GeminiError(f"Empty response (finishReason={finish})")
    return text


def embed_texts(texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
    """Embed up to 32 texts in one batch (the API's per-request limit here).

    The free tier counts each text against a per-minute quota, so the caller is
    responsible for pacing. build_index embeds in small batches with a sleep.
    """

    if not texts:
        return []
    payload = {
        "requests": [
            {
                "model": f"models/{settings.gemini_embedding_model}",
                "content": {"parts": [{"text": text}]},
                "taskType": task_type,
                "outputDimensionality": settings.embed_dim,
            }
            for text in texts
        ]
    }
    data = _with_retries(
        lambda p=payload: _post(
            f"models/{settings.gemini_embedding_model}:batchEmbedContents", p
        )
    )
    embeddings = data.get("embeddings") or []
    if len(embeddings) != len(texts):
        raise GeminiError(f"Expected {len(texts)} embeddings, got {len(embeddings)}")
    return [item["values"] for item in embeddings]
