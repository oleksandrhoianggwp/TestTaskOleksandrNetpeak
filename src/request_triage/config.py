"""Environment-backed runtime configuration."""

import os
from dataclasses import dataclass

from dotenv import load_dotenv


DEFAULT_MODEL = "gemini-3.5-flash-lite"


class ConfigurationError(ValueError):
    """Raised when required runtime configuration is missing or invalid."""


@dataclass(frozen=True)
class Settings:
    api_key: str
    model: str = DEFAULT_MODEL
    max_attempts: int = 3


def load_settings() -> Settings:
    load_dotenv()
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise ConfigurationError(
            "GEMINI_API_KEY is not set. Copy .env.example to .env and add the key."
        )

    model = os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    return Settings(api_key=api_key, model=model)

