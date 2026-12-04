from collections.abc import Callable
from datetime import datetime, timezone
from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.db.models import AlertRow, DeviceRow


def test_empty_analytics(isolated_app: Callable[[Engine], FastAPI], sqlite_engine: Engine) -> None:
    with TestClient(isolated_app(sqlite_engine)) as client:
        response = client.get("/analytics/devices", headers={"X-Request-ID": "analytics-empty"})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "analytics-empty"
    assert response.json() == {
        "total_devices": 0, "online_count": 0, "offline_count": 0,
        "devices_by_type": [], "total_alerts": 0, "alerts_per_device": [],
        "repeated_alert_device_count": 0, "repeated_alert_devices": [], "latest_alerts": [],
    }


def test_analytics_grouping_joins_latest_ties_and_read_only(
    isolated_app: Callable[[Engine], FastAPI], sqlite_engine: Engine,
) -> None:
    with Session(sqlite_engine) as session:
        session.add_all([
            DeviceRow(
                device_id=UUID(int=number), name=f"Device {number}", ip_address=f"192.0.2.{number}",
                device_type=("router", "switch", "server")[(number - 1) // 2],
                status="online" if number in (1, 3, 4) else "offline",
            )
            for number in range(1, 7)
        ])
        session.add_all([
            AlertRow(id=1, device_id=UUID(int=1), message="Older", timestamp=datetime(2026, 1, 1)),
            AlertRow(id=2, device_id=UUID(int=1), message="Latest tie", timestamp=datetime(2026, 1, 2)),
            AlertRow(id=3, device_id=UUID(int=1), message="Tie winner", timestamp=datetime(2026, 1, 2)),
            AlertRow(id=4, device_id=UUID(int=5), message="Server alert", timestamp=datetime(2026, 1, 3)),
        ])
        session.commit()
    with TestClient(isolated_app(sqlite_engine)) as client:
        response = client.get("/analytics/devices", headers={"X-Request-ID": "analytics-grouped"})
        assert client.get("/analytics/devices").json() == response.json()
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "analytics-grouped"
    data = response.json()
    assert (data["total_devices"], data["online_count"], data["offline_count"], data["total_alerts"]) == (6, 3, 3, 4)
    assert data["devices_by_type"] == [
        {"device_type": "router", "total_devices": 2, "online_count": 1, "offline_count": 1},
        {"device_type": "server", "total_devices": 2, "online_count": 0, "offline_count": 2},
        {"device_type": "switch", "total_devices": 2, "online_count": 2, "offline_count": 0},
    ]
    assert [row["alert_count"] for row in data["alerts_per_device"]] == [3, 0, 0, 0, 1, 0]
    assert data["repeated_alert_device_count"] == 1
    assert data["repeated_alert_devices"] == [
        {"device_id": str(UUID(int=1)), "device_name": "Device 1", "alert_count": 3},
    ]
    assert [row["alert_id"] for row in data["latest_alerts"]] == [4, 3]
    assert [row["device_name"] for row in data["latest_alerts"]] == ["Device 5", "Device 1"]
    assert data["latest_alerts"][1]["message"] == "Tie winner"
    assert all(datetime.fromisoformat(row["timestamp"]).utcoffset() == timezone.utc.utcoffset(None) for row in data["latest_alerts"])
    with Session(sqlite_engine) as session:
        assert len(session.scalars(select(DeviceRow)).all()) == 6
        assert [(row.id, row.message) for row in session.scalars(select(AlertRow).order_by(AlertRow.id))] == [
            (1, "Older"), (2, "Latest tie"), (3, "Tie winner"), (4, "Server alert"),
        ]


def test_devices_without_alerts_and_orphan_alerts(
    isolated_app: Callable[[Engine], FastAPI], sqlite_engine: Engine,
) -> None:
    with Session(sqlite_engine) as session:
        session.add(DeviceRow(
            device_id=UUID(int=1), name="No alerts", device_type="router",
            ip_address="192.0.2.1", status="online",
        ))
        session.add(AlertRow(
            device_id=UUID(int=999), message="Historical orphan", timestamp=datetime(2026, 1, 1),
        ))
        session.commit()
    with TestClient(isolated_app(sqlite_engine)) as client:
        data = client.get("/analytics/devices").json()
    assert data["total_alerts"] == 1
    assert data["alerts_per_device"] == [
        {"device_id": str(UUID(int=1)), "device_name": "No alerts", "alert_count": 0},
    ]
    assert data["repeated_alert_devices"] == data["latest_alerts"] == []
