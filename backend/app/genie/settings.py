"""Separate settings avoid making existing Phase 1–6 tests require a Gemini key."""
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class GenieSettings(BaseSettings):
    GEMINI_API_KEY: SecretStr = SecretStr("")
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GENIE_MCP_URL: str = "http://127.0.0.1:8000/mcp"
    GENIE_MAX_STEPS: int = Field(default=8, ge=2, le=15)
    GENIE_TURN_TIMEOUT_SECONDS: int = Field(default=90, ge=15, le=120)
    GENIE_LEASE_SECONDS: int = Field(default=180, ge=150, le=600)
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8", extra="ignore"
    )

    @field_validator("GEMINI_MODEL")
    @classmethod
    def safe_model(cls, value):
        if not re.fullmatch(r"gemini-[a-zA-Z0-9.\-]+", value):
            raise ValueError("Use a Gemini model ID (without models/ prefix)")
        return value

    @field_validator("GENIE_MCP_URL")
    @classmethod
    def safe_url(cls, value):
        url = urlsplit(value)
        if (url.username or url.password or url.query or url.fragment or url.path != "/mcp"
                or not url.hostname):
            raise ValueError("GENIE_MCP_URL must be an exact /mcp endpoint")
        if url.scheme != "https" and not (url.scheme == "http" and url.hostname in {"127.0.0.1", "localhost", "::1"}):
            raise ValueError("MCP must use HTTPS except on loopback")
        return value

@lru_cache
def get_genie_settings():
    return GenieSettings()
