"""Configuration, loaded from .env and overridable by environment variables."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    gemini_api_key: str = ""

    # Primary and fallback chat/vision models. The free tier occasionally
    # returns 503 on the newest model, so the client walks this list.
    gemini_model: str = "gemini-3.5-flash"
    gemini_fallback_model: str = "gemini-3.5-flash-lite"
    gemini_preview_model: str = "gemini-3-flash-preview"
    gemini_embedding_model: str = "gemini-embedding-001"
    embed_dim: int = 768

    # Optional text-only fallback when every Gemini model is out of quota.
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"

    # Optional protection for a shared demo deployment. Empty means open,
    # which is what local use wants. On a public host, set DEMO_PASSWORD and
    # share the URL plus that password only with the reviewers.
    demo_password: str = ""
    rate_limit_per_hour: int = 0
    rate_limit_per_day: int = 0
    # How many trusted proxies stand in front of the app. 0 ignores
    # X-Forwarded-For entirely; N uses the Nth entry from the right.
    trusted_proxy_count: int = 0
    # Gemini 3 models think by default; the thoughts are billed as output and
    # can silently truncate short answers. 0 disables them.
    thinking_budget: int = 0
    # Optional overall deadline for one generation call: the Gemini models,
    # retries and backoff combined. 30s or less hands a text-only request to
    # Groq instead of hanging. Set 0 to disable.
    generation_deadline_s: float = 30.0

    data_dir: Path = ROOT / "data"
    index_dir: Path = ROOT / "data" / "index"

    @property
    def pdf_path(self) -> Path:
        return self.data_dir / "Machine_Learning_Essentials.pdf"

    @property
    def extracted_path(self) -> Path:
        return self.data_dir / "extracted.json"

    @property
    def figures_path(self) -> Path:
        return self.data_dir / "figures.json"


settings = Settings()
