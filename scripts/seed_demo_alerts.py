import argparse
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import database
from app.db.models import AlertRow, DeviceRow

DEMO_MESSAGES = (
    "[NETPULSE-H07-DEMO:v1:1] DEMO synthetic offline alert, first event.",
    "[NETPULSE-H07-DEMO:v1:2] DEMO synthetic offline alert, repeated event.",
    "[NETPULSE-H07-DEMO:v1:3] DEMO synthetic connectivity alert.",
    "[NETPULSE-H07-DEMO:v1:4] DEMO synthetic device-health alert.",
)


def backup_database(source: Path, directory: Path) -> Path:
    if not source.is_file():
        raise FileNotFoundError(f"Existing SQLite database not found: {source}")
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = directory / f"netpulse-before-h07-{datetime.now(timezone.utc):%Y%m%dT%H%M%S%fZ}.db"
    target.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)) as original:
        with closing(sqlite3.connect(target)) as copied:
            original.backup(copied)
            if copied.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError(f"Backup integrity check failed: {target}")
    return target


def seed_demo_alerts(session: Session) -> tuple[int, int, list[int]]:
    devices = list(session.scalars(select(DeviceRow).order_by(DeviceRow.device_id)))
    if not devices:
        raise RuntimeError("No existing devices; register or seed devices before adding demo alerts.")
    natural_alert_devices = set(session.scalars(
        select(AlertRow.device_id).where(AlertRow.message.not_in(DEMO_MESSAGES))
    ))
    devices.sort(key=lambda device: (device.device_id in natural_alert_devices, device.device_id))
    existing = list(session.scalars(select(AlertRow).where(AlertRow.message.in_(DEMO_MESSAGES))))
    existing_by_message = {alert.message: alert for alert in existing}
    if len(existing_by_message) != len(existing):
        raise RuntimeError("Duplicate reserved demo markers found; review before seeding.")
    device_ids = {device.device_id for device in devices}
    if any(alert.device_id not in device_ids for alert in existing):
        raise RuntimeError("A demo alert references a missing device; review before seeding.")
    targets = (devices[0], devices[0], devices[1 % len(devices)], devices[2 % len(devices)])
    first = existing_by_message.get(DEMO_MESSAGES[0]) or existing_by_message.get(DEMO_MESSAGES[1])
    repeated_device_id = first.device_id if first is not None else devices[0].device_id
    inserted = skipped = 0
    now = datetime.now(timezone.utc)
    for number, (message, target) in enumerate(zip(DEMO_MESSAGES, targets, strict=True)):
        if message in existing_by_message:
            skipped += 1
            continue
        session.add(AlertRow(
            device_id=repeated_device_id if number < 2 else target.device_id,
            message=message,
            timestamp=now - timedelta(seconds=len(DEMO_MESSAGES) - number),
        ))
        inserted += 1
    session.flush()
    ids = list(session.scalars(
        select(AlertRow.id).where(AlertRow.message.in_(DEMO_MESSAGES)).order_by(AlertRow.id)
    ))
    return inserted, skipped, ids


def cleanup_demo_alerts(session: Session) -> list[int]:
    ids = list(session.scalars(
        select(AlertRow.id).where(AlertRow.message.in_(DEMO_MESSAGES)).order_by(AlertRow.id)
    ))
    session.execute(delete(AlertRow).where(AlertRow.message.in_(DEMO_MESSAGES)))
    return ids


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Back up SQLite and seed or remove only reserved Hands-on 7 DEMO alerts.")
    parser.add_argument("--cleanup", action="store_true", help="Remove only the four exact reserved demo messages.")
    parser.add_argument("--backup-dir", type=Path, default=Path("backups/hands-on-7"))
    args = parser.parse_args(argv)
    path = database.engine.url.database
    if path is None or path == ":memory:":
        raise RuntimeError("This command requires an existing SQLite file.")
    backup = backup_database(Path(path), args.backup_dir)
    print(f"Backup: {backup}")
    with contextmanager(database.get_session)() as session:
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        if args.cleanup:
            ids = cleanup_demo_alerts(session)
        else:
            inserted, skipped, ids = seed_demo_alerts(session)
    if args.cleanup:
        print(f"Removed: {len(ids)}; demo alert IDs: {ids}")
    else:
        print(f"Inserted: {inserted}; skipped: {skipped}; demo alert IDs: {ids}")


if __name__ == "__main__":
    main()
