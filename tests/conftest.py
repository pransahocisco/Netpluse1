from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from app.db.database import Base
from app.db import models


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
