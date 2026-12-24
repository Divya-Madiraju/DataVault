"""SQLAlchemy engine and session factory with PostgreSQL and SQLite support."""

from collections.abc import Generator
from typing import Any

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def create_db_engine(settings: Settings | None = None) -> Engine:
    """Create a configured SQLAlchemy Engine from Settings."""
    cfg = settings or get_settings()
    kwargs: dict[str, Any] = {"pool_pre_ping": True}

    if cfg.is_sqlite:
        kwargs["connect_args"] = {"check_same_thread": False}
    else:
        kwargs["pool_size"] = cfg.db_pool_size
        kwargs["max_overflow"] = cfg.db_max_overflow
        kwargs["connect_args"] = {
            "options": f"-c statement_timeout={cfg.db_statement_timeout_ms}",
        }

    engine = create_engine(cfg.database_url, **kwargs)

    if cfg.is_sqlite:
        @event.listens_for(engine, "connect")
        def _enable_sqlite_fks(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def get_engine() -> Engine:
    """Return lazily initialized singleton engine."""
    global _engine
    if _engine is None:
        _engine = create_db_engine()
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return lazily initialized singleton sessionmaker."""
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(),
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
    return _session_factory


def reset_engine() -> None:
    """Dispose cached engine and reset session factory (useful in tests)."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None


def get_db() -> Generator[Session]:
    """FastAPI dependency yielding a scoped SQLAlchemy Session."""
    db = get_session_factory()()
    try:
        yield db
    finally:
        db.close()


def check_db_health(db: Session | None = None) -> bool:
    """Execute a lightweight connectivity probe against the database."""
    try:
        if db is not None:
            db.execute(text("SELECT 1"))
            return True
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
            return True
    except Exception:
        return False
