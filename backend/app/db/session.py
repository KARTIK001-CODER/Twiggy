from collections.abc import Generator
from typing import Optional

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def build_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy 2.0 engine configured for PostgreSQL / Neon."""
    if not database_url:
        raise RuntimeError(
            "DATABASE_URL is not configured. Set it in backend/.env or environment variables."
        )
    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_recycle=300,
        pool_size=5,
        max_overflow=10,
    )


_engine: Optional[Engine] = None
_session_factory: Optional[sessionmaker[Session]] = None


def get_engine() -> Engine:
    """Lazily initialize and return the singleton SQLAlchemy engine."""
    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = build_engine(settings.DATABASE_URL)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Lazily initialize and return the SQLAlchemy sessionmaker."""
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(),
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that provides a scoped database session and ensures cleanup."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def check_db_connection(db: Optional[Session] = None) -> tuple[bool, Optional[str]]:
    """Verify PostgreSQL connectivity via SELECT 1."""
    try:
        if db is not None:
            db.execute(text("SELECT 1"))
            return True, None
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, None
    except Exception as exc:
        return False, str(exc)


def reset_engine() -> None:
    """Dispose the cached engine and reset session factory (useful for tests/shutdown)."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None
