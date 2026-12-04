from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from app.db import database
import app.main as main
from app.main import create_app
from app.models import DeviceCreate, StatusUpdate
from app.routes.devices import get_device_service
from app.services.device_service import DeviceAlreadyExistsError


@pytest.fixture(autouse=True)
def use_temporary_database(
    sqlite_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=sqlite_engine))
    monkeypatch.setattr(main, "engine", sqlite_engine)


def test_device_lifecycle() -> None:
    client = TestClient(create_app())

    created = client.post(
        "/devices",
        json={
            "name": "Edge Router",
            "device_type": "router",
            "ip_address": "192.168.1.1",
        },
    )
    assert created.status_code == 201
    device = created.json()
    device_id = device["device_id"]
    assert device["status"] == "online"
    assert device["device_type"] == "router"
    assert device["ip_address"] == "192.168.1.1"

    fetched = client.get(f"/devices/{device_id}")
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "Edge Router"

    updated = client.patch(f"/devices/{device_id}/status", json={"status": "offline"})
    assert updated.status_code == 200
    assert updated.json()["status"] == "offline"

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}


def test_device_summary() -> None:
    client = TestClient(create_app())

    empty = client.get("/devices/summary")
    assert empty.status_code == 200
    assert empty.json() == {
        "total_devices": 0,
        "online_count": 0,
        "offline_count": 0,
        "device_types": [],
    }

    for device_type, status in (
        ("switch", "online"),
        ("router", "offline"),
        ("switch", "offline"),
        ("server", "online"),
    ):
        response = client.post(
            "/devices",
            json={
                "name": device_type,
                "device_type": device_type,
                "ip_address": "192.168.1.1",
                "status": status,
            },
        )
        assert response.status_code == 201

    summary = client.get("/devices/summary")
    assert summary.status_code == 200
    assert summary.json() == {
        "total_devices": 4,
        "online_count": 2,
        "offline_count": 2,
        "device_types": ["router", "server", "switch"],
    }


def test_missing_device_returns_not_found_for_get_and_status_update() -> None:
    client = TestClient(create_app())
    device_id = uuid4()
    expected_detail = f"Device {device_id} was not found"

    fetched = client.get(f"/devices/{device_id}")
    updated = client.patch(f"/devices/{device_id}/status", json={"status": "offline"})

    assert fetched.status_code == updated.status_code == 404
    assert fetched.json() == updated.json() == {"detail": expected_detail}


def test_probe_is_simulated_and_does_not_change_device_or_alerts() -> None:
    client = TestClient(create_app())
    created = client.post(
        "/devices",
        json={
            "name": "Router",
            "device_type": "router",
            "ip_address": "192.168.1.1",
            "status": "offline",
        },
    )
    assert created.status_code == 201
    device = created.json()

    response = client.get(f"/devices/{device['device_id']}/probe")

    assert response.status_code == 200
    assert response.json() == {
        "device_id": device["device_id"],
        "reachable": True,
        "simulated": True,
    }
    assert client.get(f"/devices/{device['device_id']}").json() == device
    assert client.get("/alerts").json() == []


def test_probe_missing_device_returns_not_found() -> None:
    client = TestClient(create_app())
    device_id = uuid4()

    response = client.get(f"/devices/{device_id}/probe")

    assert response.status_code == 404
    assert response.json() == {"detail": f"Device {device_id} was not found"}


def test_duplicate_registration_returns_conflict() -> None:
    app = create_app()

    def reject_duplicate() -> None:
        raise DeviceAlreadyExistsError("Device already exists")

    app.dependency_overrides[get_device_service] = reject_duplicate
    client = TestClient(app)
    response = client.post(
        "/devices",
        json={"name": "Router", "device_type": "router", "ip_address": "192.168.1.1"},
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "Device already exists"}


def test_create_rejects_empty_name() -> None:
    client = TestClient(create_app())

    response = client.post(
        "/devices",
        json={"name": "", "device_type": "router", "ip_address": "192.168.1.1"},
    )

    assert response.status_code == 422


def test_create_rejects_non_ipv4_address() -> None:
    client = TestClient(create_app())

    response = client.post(
        "/devices",
        json={"name": "Server", "device_type": "server", "ip_address": "2001:db8::1"},
    )

    assert response.status_code == 422


def test_offline_transition_creates_one_utc_alert() -> None:
    client = TestClient(create_app())
    payload = {
        "name": "Router",
        "device_type": "router",
        "ip_address": "192.168.1.1",
    }

    offline = client.post("/devices", json={**payload, "status": "offline"}).json()
    assert client.patch(
        f"/devices/{offline['device_id']}/status", json={"status": "offline"}
    ).status_code == 200
    assert client.get("/alerts").json() == []

    device = client.post("/devices", json=payload).json()
    for _ in range(2):
        response = client.patch(
            f"/devices/{device['device_id']}/status", json={"status": "offline"}
        )
        assert response.status_code == 200

    alerts = client.get("/alerts").json()
    assert len(alerts) == 1
    assert alerts[0]["device_id"] == device["device_id"]
    assert "offline" in alerts[0]["message"]
    assert datetime.fromisoformat(alerts[0]["timestamp"]).utcoffset() == timedelta(0)


def test_openapi_documents_request_examples_and_error_responses() -> None:
    client = TestClient(create_app())
    response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()

    schemas = schema["components"]["schemas"]
    DeviceCreate.model_validate(schemas["DeviceCreate"]["examples"][0])
    StatusUpdate.model_validate(schemas["StatusUpdate"]["examples"][0])

    paths = schema["paths"]
    assert "201" in paths["/devices"]["post"]["responses"]
    assert "409" in paths["/devices"]["post"]["responses"]
    assert "200" in paths["/devices/{device_id}"]["get"]["responses"]
    assert "404" in paths["/devices/{device_id}"]["get"]["responses"]
    assert "200" in paths["/devices/{device_id}/status"]["patch"]["responses"]
    assert "404" in paths["/devices/{device_id}/status"]["patch"]["responses"]
