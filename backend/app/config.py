"""Application settings, read from the .env file in the project root."""
import logging
import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PLACEHOLDER_KEYS = {"", "your_gemini_api_key_here", "your_langsmith_api_key_here"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    gemini_fallback_model: str = "gemini-3.5-flash-lite"      # used when the main model is busy; leave empty to turn off
    langsmith_tracing: bool = False
    langsmith_api_key: str = ""
    langsmith_project: str = "hospital-capacity"
    langsmith_endpoint: str = "https://api.smith.langchain.com"
    database_url: str = "sqlite:///./database/hospital.db"
    frontend_url: str = "http://localhost:5173"
    app_env: str = "development"
    log_level: str = "INFO"
    currency: str = "INR"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    chroma_dir: Path = PROJECT_ROOT / "chroma_db"
    raw_data_dir: Path = PROJECT_ROOT / "data" / "raw"
    processed_data_dir: Path = PROJECT_ROOT / "data" / "processed"
    policies_dir: Path = PROJECT_ROOT / "policies"
    reports_dir: Path = PROJECT_ROOT / "reports"
    checkpoint_db: Path = PROJECT_ROOT / "database" / "workflow_checkpoints.db"

    @property
    def llm_configured(self) -> bool:
        return self.gemini_api_key.strip() not in PLACEHOLDER_KEYS

    @property
    def tracing_enabled(self) -> bool:
        return self.langsmith_tracing and self.langsmith_api_key.strip() not in PLACEHOLDER_KEYS

    @property
    def resolved_database_url(self) -> str:
        """Relative SQLite paths are resolved from the project root, whatever folder you start in."""
        prefix = "sqlite:///./"
        if self.database_url.startswith(prefix):
            return f"sqlite:///{(PROJECT_ROOT / self.database_url[len(prefix):]).as_posix()}"
        return self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()


def setup_tracing() -> None:
    """Turn LangSmith on or off. LangChain and LangGraph read these environment variables themselves."""
    s = get_settings()
    on = "true" if s.tracing_enabled else "false"
    for name in ("LANGSMITH_TRACING", "LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2"):   # older names win if they are left set
        os.environ[name] = on
    if s.tracing_enabled:
        os.environ.update(LANGSMITH_API_KEY=s.langsmith_api_key.strip(), LANGSMITH_PROJECT=s.langsmith_project, LANGSMITH_ENDPOINT=s.langsmith_endpoint)
    from langsmith.utils import get_env_var
    get_env_var.cache_clear()       # LangSmith remembers the first values it reads
    log = logging.getLogger("app")
    if s.tracing_enabled:
        log.info("LangSmith tracing is on. Questions, tool results and prompts are sent to project '%s'.", s.langsmith_project)
    elif s.langsmith_tracing:
        log.warning("LANGSMITH_TRACING is true but LANGSMITH_API_KEY is not set, so tracing stays off.")


def setup_logging() -> None:
    logging.basicConfig(level=get_settings().log_level.upper(), format="%(asctime)s %(levelname)-7s %(name)s | %(message)s")
    # These libraries log every HTTP request, which is noise here.
    for noisy in ("httpx", "httpx2", "httpcore", "chromadb", "sentence_transformers", "google_genai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
