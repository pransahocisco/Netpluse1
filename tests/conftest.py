from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

import app.main as main
from app.auth import get_current_user
from app.db.database import Base, get_session
from app.db import models
from app.db.models import UserRow


@pytest.fixture
def temporary_sqlite_engine(tmp_path: Path) -> Iterator[Engine]:
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}",
        connect_args={"check_same_thread": False},
    )
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def sqlite_engine(temporary_sqlite_engine: Engine) -> Engine:
    Base.metadata.create_all(bind=temporary_sqlite_engine)
    return temporary_sqlite_engine


@pytest.fixture
def isolated_app(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[[Engine], FastAPI]]:
    apps: list[FastAPI] = []

    def create_isolated_app(engine: Engine) -> FastAPI:
        monkeypatch.setattr(main, "engine", engine)
        test_session = sessionmaker(bind=engine)
        app = main.create_app()

        def override_get_session() -> Iterator[Session]:
            session = test_session()
            try:
                yield session
                session.commit()
            except BaseException:
                session.rollback()
                raise
            finally:
                session.close()

        app.dependency_overrides[get_session] = override_get_session
        app.dependency_overrides[get_current_user] = lambda: UserRow(
            id=1, username="test-operator", hashed_password="unused", role="admin", is_active=True
        )
        apps.append(app)
        return app

    try:
        yield create_isolated_app
    finally:
        for app in apps:
            app.dependency_overrides.clear()
