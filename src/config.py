"""Central configuration and database engine factory for DataForge."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from src.logging_utils import get_logger

logger = get_logger("dataforge.config")

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

RAW_DIR = BASE_DIR / "data" / "raw"
STAGING_DIR = BASE_DIR / "data" / "staging"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
WAREHOUSE_DIR = BASE_DIR / "data" / "warehouse"
ANALYTICS_OUTPUT_DIR = WAREHOUSE_DIR / "analytics"

for _dir in (RAW_DIR, STAGING_DIR, PROCESSED_DIR, WAREHOUSE_DIR, ANALYTICS_OUTPUT_DIR):
    _dir.mkdir(parents=True, exist_ok=True)

# Backwards-compatible aliases
input_path = RAW_DIR
output_path = PROCESSED_DIR

_DEFAULT_SQLITE_PATH = WAREHOUSE_DIR / "dataforge.db"
_ENGINE_CACHE: dict[str, Engine] = {}


def _build_postgres_url() -> Optional[str]:
    user = os.getenv("DB_USER")
    password = os.getenv("DB_PASSWORD")
    host = os.getenv("DB_HOST")
    port = os.getenv("DB_PORT", "5432")
    dbname = os.getenv("DB_NAME")
    if all([user, password, host, dbname]):
        return f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{dbname}"
    return None


def _build_sqlite_url() -> str:
    sqlite_path = Path(os.getenv("SQLITE_PATH", str(_DEFAULT_SQLITE_PATH)))
    if not sqlite_path.is_absolute():
        sqlite_path = BASE_DIR / sqlite_path
    sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{sqlite_path.as_posix()}"


def _test_postgres(pg_url: str, timeout_seconds: int = 2) -> bool:
    try:
        test_eng = create_engine(pg_url, connect_args={"connect_timeout": timeout_seconds})
        with test_eng.connect() as conn:
            conn.execute(text("SELECT 1"))
        test_eng.dispose()
        return True
    except Exception as exc:
        logger.warning("PostgreSQL unreachable (%s); falling back to SQLite.", type(exc).__name__)
        return False


def get_engine(backend: Optional[str] = None, force_new: bool = False) -> Engine:
    """Create or return a cached SQLAlchemy engine for Postgres or SQLite."""
    database_url = os.getenv("DATABASE_URL")
    if database_url and backend is None:
        cache_key = f"url:{database_url}"
        if force_new or cache_key not in _ENGINE_CACHE:
            _ENGINE_CACHE[cache_key] = create_engine(database_url, future=True)
        return _ENGINE_CACHE[cache_key]

    mode = (backend or os.getenv("DB_BACKEND", "auto")).strip().lower()
    if mode not in {"auto", "postgres", "sqlite"}:
        raise ValueError(f"Unsupported DB_BACKEND '{mode}'. Expected 'auto', 'postgres', or 'sqlite'.")

    if mode == "postgres":
        pg_url = _build_postgres_url()
        if not pg_url:
            raise ValueError("DB_BACKEND='postgres' requires DB_USER, DB_PASSWORD, DB_HOST, and DB_NAME.")
        cache_key = f"postgres:{pg_url}"
        if force_new or cache_key not in _ENGINE_CACHE:
            _ENGINE_CACHE[cache_key] = create_engine(pg_url, future=True)
        return _ENGINE_CACHE[cache_key]

    if mode == "sqlite":
        sqlite_url = _build_sqlite_url()
        cache_key = f"sqlite:{sqlite_url}"
        if force_new or cache_key not in _ENGINE_CACHE:
            _ENGINE_CACHE[cache_key] = create_engine(sqlite_url, future=True)
        return _ENGINE_CACHE[cache_key]

    # Auto mode: prefer Postgres when configured and reachable, otherwise SQLite
    pg_url = _build_postgres_url()
    if pg_url and _test_postgres(pg_url):
        cache_key = f"postgres:{pg_url}"
        if force_new or cache_key not in _ENGINE_CACHE:
            _ENGINE_CACHE[cache_key] = create_engine(pg_url, future=True)
        return _ENGINE_CACHE[cache_key]

    sqlite_url = _build_sqlite_url()
    cache_key = f"sqlite:{sqlite_url}"
    if force_new or cache_key not in _ENGINE_CACHE:
        _ENGINE_CACHE[cache_key] = create_engine(sqlite_url, future=True)
    return _ENGINE_CACHE[cache_key]


class _LazyEngineProxy:
    """Lazy proxy preserving backwards compatibility for `from src.config import engine`."""

    def __getattr__(self, item: str):
        return getattr(get_engine(), item)


engine = _LazyEngineProxy()
