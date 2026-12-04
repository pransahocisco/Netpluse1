from collections.abc import Generator
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

import app.main as main
from app.db import database
from app.db.models import AlertRow, DeviceRow
from app.main import create_app


def test_session_dependency_commits_and_closes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = MagicMock()
    monkeypatch.setattr(database, "SessionLocal", lambda: session)
    dependency: Generator[Session, None, None] = database.get_session()

    assert next(dependency) is session
    with pytest.raises(StopIteration):
        next(dependency)

    session.commit.assert_called_once_with()
    session.rollback.assert_not_called()
    session.close.assert_called_once_with()


def test_session_dependency_rolls_back_and_closes_on_exception(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = MagicMock()
    monkeypatch.setattr(database, "SessionLocal", lambda: session)
    dependency = database.get_session()
    next(dependency)

    with pytest.raises(RuntimeError, match="request failed"):
        dependency.throw(RuntimeError("request failed"))

    session.commit.assert_not_called()
    session.rollback.assert_called_once_with()
    session.close.assert_called_once_with()


def test_database_rows_match_api_fields() -> None:
    assert list(DeviceRow.__table__.columns.keys()) == [
        "device_id",
        "name",
        "device_type",
        "ip_address",
        "status",
    ]
    assert list(AlertRow.__table__.columns.keys()) == [
        "id",
        "device_id",
        "message",
        "timestamp",
    ]


def test_app_startup_creates_database_tables(
    temporary_sqlite_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main, "engine", temporary_sqlite_engine)
    with temporary_sqlite_engine.connect() as connection:
        assert inspect(connection).get_table_names() == []

    with TestClient(create_app()):
        with temporary_sqlite_engine.connect() as connection:
            table_names = set(inspect(connection).get_table_names())

    assert table_names == {"devices", "alerts"}
