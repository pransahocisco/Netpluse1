from collections.abc import Callable, Generator
from datetime import datetime
import json
import subprocess
import sys
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

import app.main as main
from app.db import database
from app.db.models import AlertRow, DeviceRow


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


def test_test_session_override_rolls_back_on_exception(
    sqlite_engine: Engine, isolated_app: Callable[[Engine], FastAPI]
) -> None:
    app = isolated_app(sqlite_engine)
    dependency = app.dependency_overrides[database.get_session]()
    session = next(dependency)
    device_id = uuid4()
    session.add(
        DeviceRow(
            device_id=device_id,
            name="test",
            device_type="router",
            ip_address="192.0.2.1",
            status="online",
        )
    )
    session.flush()

    with pytest.raises(RuntimeError, match="test failure"):
        dependency.throw(RuntimeError("test failure"))

    with Session(sqlite_engine) as verification_session:
        assert verification_session.get(DeviceRow, device_id) is None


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
    temporary_sqlite_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
    isolated_app: Callable[[Engine], FastAPI],
) -> None:
    configure_logging = MagicMock(wraps=main.configure_logging)
    monkeypatch.setattr(main, "configure_logging", configure_logging)
    with temporary_sqlite_engine.connect() as connection:
        assert inspect(connection).get_table_names() == []

    with TestClient(isolated_app(temporary_sqlite_engine)):
        with temporary_sqlite_engine.connect() as connection:
            table_names = set(inspect(connection).get_table_names())

    assert table_names == {"devices", "alerts", "users"}
    configure_logging.assert_called_once_with()


def test_logging_configuration_is_idempotent_without_replacing_handlers() -> None:
    code = """
import logging
import structlog
from app.logging_config import configure_logging

root = logging.getLogger()
uvicorn = logging.getLogger("uvicorn")
root_handlers = root.handlers[:]
uvicorn_handlers = uvicorn.handlers[:]
configure_logging()
configure_logging()
assert root.handlers == root_handlers
assert uvicorn.handlers == uvicorn_handlers
structlog.get_logger("app.test").info("test_event", device_id="example")
"""
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )

    lines = result.stderr.splitlines()
    assert len(lines) == 1
    event = json.loads(lines[0])
    assert event.keys() == {"event", "level", "timestamp", "device_id"}
    assert event["event"] == "test_event"
    assert event["level"] == "info"
    assert event["device_id"] == "example"
    assert datetime.fromisoformat(event["timestamp"]).utcoffset().total_seconds() == 0
