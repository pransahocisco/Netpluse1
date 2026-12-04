from datetime import datetime
from pathlib import Path
import sqlite3
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.db import database
from app.db.models import AlertRow, DeviceRow
from app.repositories.sqlalchemy_analytics_repository import SQLAlchemyAnalyticsRepository
from scripts.seed_demo_alerts import DEMO_MESSAGES, cleanup_demo_alerts, main, seed_demo_alerts
import scripts.seed_demo_alerts as demo_script


def add_devices(session: Session) -> None:
    session.add_all([
        DeviceRow(device_id=UUID(int=number), name=f"Device {number}", device_type="router",
                  ip_address=f"192.0.2.{number}", status="online")
        for number in range(1, 5)
    ])
    session.commit()


def test_seed_repeat_cleanup_and_reseed_preserve_unrelated_rows(sqlite_engine: Engine) -> None:
    with Session(sqlite_engine) as session:
        add_devices(session)
        session.add(AlertRow(device_id=UUID(int=4), message="Existing alert", timestamp=datetime(2026, 1, 1)))
        session.add(AlertRow(device_id=UUID(int=4), message="[NETPULSE-H07-DEMO:v1:unrelated] Keep this", timestamp=datetime(2026, 1, 2)))
        session.commit()
        original_alerts = [(row.id, row.message) for row in session.scalars(select(AlertRow))]
        inserted, skipped, ids = seed_demo_alerts(session)
        session.commit()
        assert (inserted, skipped, len(ids)) == (4, 0, 4)
        first = [(row.id, row.device_id, row.message, row.timestamp) for row in session.scalars(select(AlertRow).order_by(AlertRow.id))]
        assert seed_demo_alerts(session) == (0, 4, ids)
        session.commit()
        assert [(row.id, row.device_id, row.message, row.timestamp) for row in session.scalars(select(AlertRow).order_by(AlertRow.id))] == first
        report = SQLAlchemyAnalyticsRepository(session).get_device_analytics()
        assert report.total_alerts == 6
        assert {row.device_id: row.alert_count for row in report.repeated_alert_devices} == {UUID(int=1): 2, UUID(int=4): 2}
        assert {row.device_id for row in report.latest_alerts} == {UUID(int=number) for number in range(1, 5)}
        assert cleanup_demo_alerts(session) == ids
        session.commit()
        assert [(row.id, row.message) for row in session.scalars(select(AlertRow))] == original_alerts
        assert cleanup_demo_alerts(session) == []
        assert seed_demo_alerts(session)[:2] == (4, 0)
        session.commit()
        assert [(row.device_id, row.status) for row in session.scalars(select(DeviceRow).order_by(DeviceRow.device_id))] == [
            (UUID(int=number), "online") for number in range(1, 5)
        ]


def test_empty_seed_refuses_to_write(sqlite_engine: Engine) -> None:
    with Session(sqlite_engine) as session:
        with pytest.raises(RuntimeError, match="No existing devices"):
            seed_demo_alerts(session)
        assert list(session.scalars(select(AlertRow))) == []


def test_cli_backs_up_before_seed_and_cleanup(
    sqlite_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(database, "engine", sqlite_engine)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=sqlite_engine))
    with Session(sqlite_engine) as session:
        add_devices(session)
    directory = tmp_path / "backups"
    main(["--backup-dir", str(directory)])
    assert "Inserted: 4; skipped: 0" in capsys.readouterr().out
    backups = list(directory.glob("*.db"))
    assert len(backups) == 1
    with sqlite3.connect(backups[0]) as backup:
        assert backup.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == 0
        assert backup.execute("SELECT COUNT(*) FROM devices").fetchone()[0] == 4
        assert backup.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert backups[0].stat().st_mode & 0o777 == 0o600
    main(["--cleanup", "--backup-dir", str(directory)])
    assert "Removed: 4;" in capsys.readouterr().out
    assert len(list(directory.glob("*.db"))) == 2
    with Session(sqlite_engine) as session:
        assert list(session.scalars(select(AlertRow).where(AlertRow.message.in_(DEMO_MESSAGES)))) == []
        assert len(list(session.scalars(select(DeviceRow)))) == 4


def test_backup_failure_prevents_writes(
    sqlite_engine: Engine, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(database, "engine", sqlite_engine)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=sqlite_engine))
    with Session(sqlite_engine) as session:
        add_devices(session)

    def failed_backup(source: Path, directory: Path) -> Path:
        raise OSError("Backup storage unavailable")

    monkeypatch.setattr(demo_script, "backup_database", failed_backup)
    with pytest.raises(OSError, match="Backup storage unavailable"):
        main([])
    with Session(sqlite_engine) as session:
        assert list(session.scalars(select(AlertRow))) == []
