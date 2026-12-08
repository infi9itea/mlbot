"""Groq fallback for text generation when Gemini's free quota is exhausted.

Groq exposes an OpenAI-compatible chat endpoint. It is used only for text
answers; embeddings and figure descriptions stay on Gemini. The key lives in
.env and is never logged or returned.
"""

from __future__ import annotations

import time

import httpx

from app.config import settings

BASE = "https://api.groq.com/openai/v1/chat/completions"
RETRY_STATUS = {429, 500, 502, 503, 504}


class GroqError(RuntimeError):
    pass


def generate(prompt: str, temperature: float = 0.1, max_tokens: int = 600) -> tuple[str, str]:
    """Return (answer, model name). Raises GroqError on failure."""

    if not settings.groq_api_key:
        raise GroqError("GROQ_API_KEY is not set")

    payload: dict = {
        "model": settings.groq_model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
        "max_tokens": max_tokens,
        # gpt-oss thinks by default. Low effort keeps the visible answer inside
        # a short completion budget, the same reason Gemini thinking is off.
        "reasoning_effort": "low",
    }
    headers = {
        "Authorization": f"Bearer {settings.groq_api_key}",
        "Content-Type": "application/json",
    }

    last_error: Exception | None = None
    for attempt in range(4):
        try:
            with httpx.Client(timeout=90.0) as client:
                response = client.post(BASE, headers=headers, json=payload)
        except httpx.HTTPError as exc:
            last_error = exc
            if attempt == 3:
                raise GroqError(f"Groq request failed: {exc}") from exc
            time.sleep(2.0 * (2**attempt))
            continue

        if response.status_code == 400 and "reasoning_effort" in response.text:
            payload.pop("reasoning_effort", None)
            continue
        if response.status_code in RETRY_STATUS:
            last_error = GroqError(f"HTTP {response.status_code}: {response.text[:300]}")
            if attempt == 3:
                raise last_error
            retry_after = response.headers.get("retry-after")
            delay = float(retry_after) if retry_after and retry_after.isdigit() else 2.0 * (2**attempt)
            time.sleep(min(delay, 20.0))
            continue
        if response.status_code != 200:
            raise GroqError(f"HTTP {response.status_code}: {response.text[:300]}")

        data = response.json()
        choices = data.get("choices") or []
        if not choices:
            raise GroqError(f"No choices in response: {str(data)[:300]}")
        text = (choices[0].get("message") or {}).get("content") or ""
        text = text.strip()
        if not text:
            finish = choices[0].get("finish_reason", "unknown")
            raise GroqError(f"Empty response (finish_reason={finish})")
        return text, f"groq:{data.get('model') or settings.groq_model}"

    raise GroqError(f"Groq failed: {last_error}")
