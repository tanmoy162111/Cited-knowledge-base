"""Settings read from environment variables. A .env file is loaded only by entry points via load_env()."""

from __future__ import annotations

import logging
import os
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


DOTENV_PATH = ROOT / ".env"


def load_env(path: Path | None = None) -> None:
    """Load KEY=VALUE lines from a .env file into os.environ without overriding existing values."""
    path = path if path is not None else DOTENV_PATH
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def configure_logging(level: str = "INFO") -> None:
    """Attach one stderr handler to the "kb" logger only; never touches the root logger."""
    resolved = logging.getLevelNamesMapping().get(str(level).strip().upper(), logging.INFO)
    log = logging.getLogger("kb")
    log.setLevel(resolved)
    if any(h.name == "kb-default" for h in log.handlers):
        return
    handler = logging.StreamHandler(sys.stderr)
    handler.name = "kb-default"
    handler.setFormatter(logging.Formatter("%(asctime)s level=%(levelname)s logger=%(name)s %(message)s"))
    log.addHandler(handler)


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    return default


def _float_or_none(name: str) -> float | None:
    raw = os.environ.get(name, "").strip()
    try:
        return float(raw) if raw else None
    except ValueError:
        return None


@dataclass(frozen=True)
class Settings:
    corpus_path: Path
    index_dir: Path
    usage_path: Path
    llm_provider: str
    ollama_host: str
    ollama_model: str
    anthropic_api_key: str
    anthropic_model: str
    anthropic_in_price: float | None
    anthropic_out_price: float | None
    llm_timeout_s: float
    max_question_chars: int
    rate_limit_per_minute: int
    daily_request_cap: int
    top_k: int
    auto_ingest: bool  # may the app/CLI rebuild a missing or stale index (D-09; set 0 in production)
    log_level: str  # logging level name for the kb logger

    @staticmethod
    def from_env() -> Settings:
        e = os.environ.get
        return Settings(
            corpus_path=Path(e("CORPUS_PATH", ROOT / "data" / "corpus.json")),
            index_dir=Path(e("INDEX_DIR", ROOT / "data" / "index")),
            usage_path=Path(e("USAGE_PATH", ROOT / "data" / "usage.json")),
            llm_provider=e("LLM_PROVIDER", "ollama").lower(),
            ollama_host=e("OLLAMA_HOST", "http://localhost:11434"),
            ollama_model=e("OLLAMA_MODEL", "qwen2.5:3b"),
            anthropic_api_key=e("ANTHROPIC_API_KEY", ""),
            anthropic_model=e("ANTHROPIC_MODEL", "claude-haiku-5-5"),
            anthropic_in_price=_float_or_none("ANTHROPIC_INPUT_USD_PER_MTOK"),
            anthropic_out_price=_float_or_none("ANTHROPIC_OUTPUT_USD_PER_MTOK"),
            llm_timeout_s=float(e("LLM_TIMEOUT_S", "120")),
            max_question_chars=int(e("MAX_QUESTION_CHARS", "500")),
            rate_limit_per_minute=int(e("RATE_LIMIT_PER_MINUTE", "10")),
            daily_request_cap=int(e("DAILY_REQUEST_CAP", "200")),
            top_k=int(e("TOP_K", "5")),
            auto_ingest=_bool("AUTO_INGEST", True),
            log_level=(e("LOG_LEVEL", "INFO").strip().upper() or "INFO"),
        )
