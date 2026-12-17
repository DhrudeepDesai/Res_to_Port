"""Runtime configuration, read from environment variables (see .env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


@dataclass
class Config:
    # Upload limits
    max_upload_mb: int = _int("MAX_UPLOAD_MB", 5)
    max_pages: int = _int("MAX_PAGES", 10)

    # Where generated portfolio sites are written
    output_dir: Path = Path(os.getenv("OUTPUT_DIR", ROOT_DIR / "generated"))
    frontend_dir: Path = ROOT_DIR / "frontend"
    samples_dir: Path = ROOT_DIR / "samples"

    # Optional LLM parsing. Leave LLM_PROVIDER empty to use the built-in parser only.
    llm_provider: str = os.getenv("LLM_PROVIDER", "").strip().lower()  # "", "gemini", "openai", "anthropic"
    llm_model: str = os.getenv("LLM_MODEL", "").strip()
    llm_timeout: int = _int("LLM_TIMEOUT", 45)
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024
