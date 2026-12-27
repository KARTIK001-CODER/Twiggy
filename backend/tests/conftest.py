from collections.abc import Generator
from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_db
import app.models  # noqa: F401
from app.main import create_app

TEST_SCHEMA = "test_twiggy_phase1"


@pytest.fixture(scope="session")
def test_engine():
    settings = get_settings()
    db_url = settings.TEST_DATABASE_URL or settings.DATABASE_URL
    if not db_url:
        pytest.skip("TEST_DATABASE_URL or DATABASE_URL must be set to run PostgreSQL tests.")

    engine = create_engine(db_url, pool_pre_ping=True)

    @event.listens_for(engine, "checkout")
    def set_search_path(dbapi_connection, _connection_record, _connection_proxy):
        cursor = dbapi_connection.cursor()
        cursor.execute(f"SET search_path TO {TEST_SCHEMA}")
        cursor.close()

    with create_engine(db_url, isolation_level="AUTOCOMMIT").connect() as admin_conn:
        admin_conn.execute(text(f"DROP SCHEMA IF EXISTS {TEST_SCHEMA} CASCADE"))
        admin_conn.execute(text(f"CREATE SCHEMA {TEST_SCHEMA}"))

    Base.metadata.create_all(bind=engine)
    yield engine

    engine.dispose()
    with create_engine(db_url, isolation_level="AUTOCOMMIT").connect() as admin_conn:
        admin_conn.execute(text(f"DROP SCHEMA IF EXISTS {TEST_SCHEMA} CASCADE"))


@pytest.fixture()
def db_session(test_engine) -> Generator[Session, None, None]:
    SessionLocal = sessionmaker(bind=test_engine, autocommit=False, autoflush=False, expire_on_commit=False)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture()
def client(db_session: Session, test_engine, monkeypatch) -> Generator[TestClient, None, None]:
    import app.db.session as session_mod

    SessionLocal = sessionmaker(bind=test_engine, autocommit=False, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(session_mod, "get_session_factory", lambda: SessionLocal)

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    test_app = create_app()
    test_app.dependency_overrides[get_db] = override_get_db
    with TestClient(test_app) as test_client:
        yield test_client
    test_app.dependency_overrides.clear()
