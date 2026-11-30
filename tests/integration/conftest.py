from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel

import spot64.persistence.database as db_module
from spot64.api.app import app
from spot64.learning.plugins import host_registry


@contextmanager
def restore_host_registry() -> Iterator[None]:
    """Clear a host registry that a failed app shutdown left behind.

    Without this, every later app startup in the same worker fails. A registry
    that was there before, for example from a wider fixture, stays.
    """
    previous = host_registry._registry
    try:
        yield
    finally:
        if previous is None:
            host_registry.clear_host_registry()


@pytest.fixture(autouse=True)
def _no_leaked_host_registry() -> Iterator[None]:
    with restore_host_registry():
        yield


@pytest.fixture(name="db_session")
def session_fixture(tmp_path: Path) -> Iterator[Session]:
    previous_engine = db_module.engine
    # Scheduler and request/test sessions need independent SQLite connections.
    test_engine = db_module.create_database_engine(f"sqlite:///{tmp_path / 'integration.db'}")
    db_module.engine = test_engine
    try:
        SQLModel.metadata.create_all(test_engine)
        with Session(test_engine) as session:
            yield session
    finally:
        db_module.engine = previous_engine
        test_engine.dispose()


@pytest.fixture(name="client")
def client_fixture(db_session: Session) -> Iterator[TestClient]:
    def get_session_override() -> Session:
        return db_session

    app.dependency_overrides[db_module.get_session] = get_session_override
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
