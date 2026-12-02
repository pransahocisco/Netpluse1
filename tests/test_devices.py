from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from app.main import create_app
from app.models import DeviceCreate, StatusUpdate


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
