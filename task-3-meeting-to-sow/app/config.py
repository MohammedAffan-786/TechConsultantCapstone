from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[2]
load_dotenv(ROOT_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "").strip()
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
    claude_primary_model: str = os.getenv("CLAUDE_PRIMARY_MODEL", "claude-sonnet-4-20250514")
    claude_fast_model: str = os.getenv("CLAUDE_FAST_MODEL", "claude-3-5-haiku-20241022")
    gemini_compare_model: str = os.getenv("GEMINI_COMPARE_MODEL", "gemini-2.5-flash")
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "llama3.2")
    knowledge_brain_url: str = os.getenv("KNOWLEDGE_BRAIN_URL", "http://localhost:8001")
    port: int = int(os.getenv("TASK3_PORT", "8003"))
    hourly_rate_usd: float = float(os.getenv("CONSULTANT_HOURLY_RATE", "100.0"))
    data_path: Path = Path(
        os.getenv(
            "TASK3_DATA_PATH",
            str(Path(__file__).resolve().parents[1] / "data" / "projects.json"),
        )
    )


settings = Settings()
