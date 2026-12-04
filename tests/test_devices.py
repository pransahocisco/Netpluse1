import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
from functools import partial
import json
import logging
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import Response
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy import select
from sqlalchemy.orm import Session
from structlog.contextvars import bind_contextvars, get_contextvars

from app.db.models import AlertRow, DeviceRow
from app.main import request_id_middleware
from app.logging_config import configure_logging
from app.models import DeviceCreate, DeviceResponse, StatusUpdate
import app.routes.devices as device_routes
from app.routes.devices import get_device_service
from app.services.device_service import DeviceAlreadyExistsError


@pytest.fixture
def app(isolated_app: Callable[[Engine], FastAPI], sqlite_engine: Engine) -> FastAPI:
    return isolated_app(sqlite_engine)


def test_device_lifecycle(app: FastAPI) -> None:
    client = TestClient(app)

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


@pytest.fixture
def query_devices(sqlite_engine: Engine) -> list[DeviceResponse]:
    devices = [
        DeviceResponse(
            device_id=UUID(int=number),
            name=f"Edge Router {number}" if number % 2 else f"Access Switch {number}",
            device_type="router" if number % 2 else "switch",
            ip_address=f"192.0.2.{number}",
            status="offline" if number % 3 == 0 else "online",
        )
        for number in range(1, 16)
    ]
    with Session(sqlite_engine) as session:
        session.add_all(
            DeviceRow(**device.model_dump()) for device in reversed(devices)
        )
        session.commit()
    return devices


@pytest.mark.parametrize(
    ("params", "expected_ids"),
    [
        ({}, list(range(1, 16))),
        ({"status": "offline"}, [3, 6, 9, 12, 15]),
        ({"device_type": "switch"}, [2, 4, 6, 8, 10, 12, 14]),
        ({"search": "rOuTeR"}, [1, 3, 5, 7, 9, 11, 13, 15]),
        ({"search": "192.0.2.1"}, [1, 10, 11, 12, 13, 14, 15]),
        ({"status": "offline", "device_type": "router", "search": "EDGE"}, [3, 9, 15]),
        (
            {"status": "offline", "device_type": "router", "limit": 1, "offset": 1},
            [9],
        ),
        ({"limit": 2, "offset": 3}, [4, 5]),
        ({"limit": 2}, [1, 2]),
        ({"offset": 2}, list(range(3, 13))),
        ({"offset": 0}, list(range(1, 11))),
        ({"offset": 99}, []),
        ({"limit": 100}, list(range(1, 16))),
        ({"search": "no matches"}, []),
    ],
)
def test_list_devices_filters_and_paginates_in_uuid_order(
    app: FastAPI,
    query_devices: list[DeviceResponse],
    params: dict[str, str | int],
    expected_ids: list[int],
) -> None:
    response = TestClient(app).get(
        "/devices", params=params, headers={"X-Request-ID": "lab-trace-501"}
    )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "lab-trace-501"
    assert response.json() == [
        device.model_dump(mode="json")
        for device in query_devices
        if device.device_id.int in expected_ids
    ]


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
        {"status": "unknown"},
        {"device_type": "unknown"},
    ],
)
def test_list_devices_rejects_invalid_query(
    app: FastAPI, params: dict[str, str | int]
) -> None:
    response = TestClient(app).get("/devices", params=params)

    assert response.status_code == 422
    assert "X-Request-ID" in response.headers


def test_api_emits_structured_registration_and_missing_device_events(
    caplog: pytest.LogCaptureFixture, app: FastAPI,
) -> None:
    configure_logging()
    app_logger = logging.getLogger("app")
    app_logger.addHandler(caplog.handler)
    missing_id = uuid4()
    try:
        with caplog.at_level(logging.INFO, logger="app"):
            with TestClient(app) as client:
                created = client.post(
                    "/devices",
                    headers={"X-Request-ID": "lab-trace-101"},
                    json={
                        "name": "Private device name",
                        "device_type": "router",
                        "ip_address": "192.168.1.1",
                    },
                )
                missing = client.get(
                    f"/devices/{missing_id}", headers={"X-Request-ID": "unsafe/value"}
                )
    finally:
        app_logger.removeHandler(caplog.handler)

    assert created.status_code == 201
    assert missing.status_code == 404
    events = [json.loads(record.getMessage()) for record in caplog.records]
    business_events = [event for event in events if event["event"] != "request_completed"]
    assert [event["event"] for event in business_events] == [
        "device_registration_requested",
        "device_registered",
        "device_request_failed",
    ]
    assert all(
        event["device_id"] == created.json()["device_id"]
        and event["level"] == "info"
        and event["request_id"] == created.headers["X-Request-ID"] == "lab-trace-101"
        for event in business_events[:2]
    )
    warning = business_events[2]
    assert set(warning) == {"event", "level", "timestamp", "device_id", "request_id", "error_type"}
    assert warning["level"] == "warning"
    assert warning["error_type"] == "DeviceNotFoundError"
    assert warning["device_id"] == str(missing_id)
    assert warning["request_id"] == missing.headers["X-Request-ID"]
    assert UUID(hex=warning["request_id"]).hex == warning["request_id"]
    assert "unsafe/value" not in caplog.text
    assert business_events[0]["request_id"] != warning["request_id"]
    completed = [event for event in events if event["event"] == "request_completed"]
    assert len(completed) == 2
    assert completed[0]["status_code"] == 201
    assert completed[0]["method"] == "POST"
    assert completed[0]["path"] == "/devices"
    assert completed[0]["request_id"] == "lab-trace-101"
    assert completed[0]["duration_ms"] >= 0


def test_status_and_alert_events_share_request_id_without_duplicates(
    caplog: pytest.LogCaptureFixture, app: FastAPI,
) -> None:
    configure_logging()
    app_logger = logging.getLogger("app")
    app_logger.addHandler(caplog.handler)
    try:
        with caplog.at_level(logging.INFO, logger="app"):
            with TestClient(app) as client:
                created = client.post(
                    "/devices",
                    json={
                        "name": "RTR-201",
                        "device_type": "router",
                        "ip_address": "192.168.1.1",
                        "status": "online",
                    },
                )
                device_id = created.json()["device_id"]
                changed = client.patch(
                    f"/devices/{device_id}/status",
                    json={"status": "offline"},
                    headers={"X-Request-ID": "lab-trace-201"},
                )
                repeated = client.patch(
                    f"/devices/{device_id}/status",
                    json={"status": "offline"},
                    headers={"X-Request-ID": "repeat-trace"},
                )
                alerts = client.get("/alerts").json()
                restored = client.patch(
                    f"/devices/{device_id}/status",
                    json={"status": "online"},
                    headers={"X-Request-ID": "restore-trace"},
                )
    finally:
        app_logger.removeHandler(caplog.handler)

    assert created.status_code == 201
    assert changed.status_code == repeated.status_code == restored.status_code == 200
    assert len(alerts) == 1
    assert alerts[0]["device_id"] == device_id
    events = [json.loads(record.getMessage()) for record in caplog.records]
    business_events = [event for event in events if event["event"] != "request_completed"]
    changed_events = [event for event in business_events if event["request_id"] == "lab-trace-201"]
    assert [event["event"] for event in changed_events] == [
        "device_status_changed",
        "offline_alert_created",
    ]
    assert all(event["device_id"] == device_id for event in changed_events)
    assert not any(event["request_id"] == "repeat-trace" for event in business_events)
    assert [event["event"] for event in business_events if event["request_id"] == "restore-trace"] == [
        "device_status_changed"
    ]


def test_domain_errors_and_completed_requests_are_safe(
    caplog: pytest.LogCaptureFixture, app: FastAPI,
) -> None:
    configure_logging()
    app_logger = logging.getLogger("app")
    app_logger.addHandler(caplog.handler)
    missing_id = uuid4()
    duplicate_id = uuid4()

    def reject_duplicate() -> None:
        raise DeviceAlreadyExistsError("Device already exists", device_id=duplicate_id)

    try:
        with caplog.at_level(logging.INFO, logger="app"):
            with TestClient(app) as client:
                missing = client.request(
                    "GET",
                    f"/devices/{missing_id}?token=query-secret",
                    headers={"X-Request-ID": "lab-trace-301"},
                    content="body-secret",
                )
                app.dependency_overrides[get_device_service] = reject_duplicate
                duplicate = client.post(
                    "/devices?token=query-secret",
                    headers={"X-Request-ID": "conflict-trace"},
                    json={
                        "name": "body-secret",
                        "device_type": "router",
                        "ip_address": "192.168.1.1",
                    },
                )
                unmatched = client.get(
                    "/not-a-route?token=query-secret", headers={"X-Request-ID": "unmatched"}
                )
    finally:
        app_logger.removeHandler(caplog.handler)

    assert missing.status_code == unmatched.status_code == 404
    assert missing.json() == {"detail": f"Device {missing_id} was not found"}
    assert duplicate.status_code == 409
    assert duplicate.json() == {"detail": "Device already exists"}
    events = [json.loads(record.getMessage()) for record in caplog.records]
    for request_id, device_id, error_type, code, method, path in (
        ("lab-trace-301", missing_id, "DeviceNotFoundError", 404, "GET", "/devices/{device_id}"),
        ("conflict-trace", duplicate_id, "DeviceAlreadyExistsError", 409, "POST", "/devices"),
    ):
        request_events = [event for event in events if event["request_id"] == request_id]
        assert [event["event"] for event in request_events] == [
            "device_request_failed",
            "request_completed",
        ]
        warning, completed = request_events
        assert warning["level"] == "warning"
        assert warning["error_type"] == error_type
        assert warning["device_id"] == str(device_id)
        assert completed["method"] == method
        assert completed["path"] == path
        assert completed["status_code"] == code
        assert isinstance(completed["duration_ms"], (int, float))
        assert completed["duration_ms"] >= 0
    unmatched_events = [event for event in events if event["request_id"] == "unmatched"]
    assert len(unmatched_events) == 1
    assert unmatched_events[0]["path"] == "/not-a-route"
    assert unmatched_events[0]["status_code"] == 404
    assert "query-secret" not in caplog.text
    assert "body-secret" not in caplog.text


@pytest.mark.parametrize("supplied_id", ["lab-trace-101", "a" * 64])
def test_safe_request_id_is_returned(supplied_id: str, app: FastAPI) -> None:
    client = TestClient(app)

    response = client.get("/health", headers={"X-Request-ID": supplied_id})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == supplied_id


@pytest.mark.parametrize("supplied_id", [None, "", "a" * 65, "unsafe/value", "has space"])
def test_missing_or_invalid_request_id_is_replaced(supplied_id: str | None, app: FastAPI) -> None:
    client = TestClient(app)
    headers = {"X-Request-ID": supplied_id} if supplied_id is not None else {}

    response = client.get("/health", headers=headers)

    request_id = response.headers["X-Request-ID"]
    assert response.status_code == 200
    assert UUID(hex=request_id).hex == request_id
    assert request_id != supplied_id


@pytest.mark.parametrize("supplied_id", [None, "valid-trace", "invalid/trace"])
def test_request_id_is_present_in_rendered_json_log(
    supplied_id: str | None, app: FastAPI, caplog: pytest.LogCaptureFixture
) -> None:
    configure_logging()
    app_logger = logging.getLogger("app")
    app_logger.addHandler(caplog.handler)
    headers = {"X-Request-ID": supplied_id} if supplied_id is not None else {}
    try:
        with caplog.at_level(logging.INFO, logger="app"):
            response = TestClient(app).get("/health", headers=headers)
    finally:
        app_logger.removeHandler(caplog.handler)

    assert response.status_code == 200
    request_id = response.headers["X-Request-ID"]
    if supplied_id == "valid-trace":
        assert request_id == supplied_id
    else:
        assert UUID(hex=request_id).hex == request_id
        assert request_id != supplied_id
    assert len(caplog.records) == 1
    event = json.loads(caplog.records[0].getMessage())
    assert event["event"] == "request_completed"
    assert event["level"] == "info"
    assert datetime.fromisoformat(event["timestamp"]).utcoffset() == timedelta(0)
    assert event["request_id"] == request_id


def test_request_context_is_cleared_on_exception() -> None:
    async def exercise_middleware() -> None:
        request = Request(
            {"type": "http", "method": "GET", "path": "/", "headers": []}
        )
        bind_contextvars(previous="must be cleared")

        async def fail(request: Request) -> Response:
            assert set(get_contextvars()) == {"request_id"}
            raise RuntimeError("request failed")

        with pytest.raises(RuntimeError, match="request failed"):
            await request_id_middleware(request, fail)
        assert get_contextvars() == {}

    asyncio.run(exercise_middleware())


def test_unhandled_error_response_includes_request_id(
    caplog: pytest.LogCaptureFixture, app: FastAPI,
) -> None:
    configure_logging()

    @app.get("/test-error")
    async def test_error() -> None:
        raise RuntimeError("password=secret-db-url")

    app_logger = logging.getLogger("app")
    app_logger.addHandler(caplog.handler)
    try:
        with caplog.at_level(logging.INFO, logger="app"):
            client = TestClient(app, raise_server_exceptions=False)
            response = client.get("/test-error", headers={"X-Request-ID": "error-trace"})
    finally:
        app_logger.removeHandler(caplog.handler)

    assert response.status_code == 500
    assert response.text == "Internal Server Error"
    assert response.headers["X-Request-ID"] == "error-trace"
    events = [json.loads(record.getMessage()) for record in caplog.records]
    assert [event["event"] for event in events] == ["request_failed", "request_completed"]
    assert events[0]["level"] == "error"
    assert events[0]["error_type"] == "RuntimeError"
    assert events[0]["request_id"] == "error-trace"
    assert any(frame["function"] == "test_error" for frame in events[0]["stack_trace"])
    assert all(not record.exc_info for record in caplog.records)
    assert events[1]["status_code"] == 500
    assert events[1]["path"] == "/test-error"
    assert events[1]["request_id"] == "error-trace"
    assert "secret-db-url" not in caplog.text
    with pytest.raises(RuntimeError, match="password=secret-db-url"):
        TestClient(app).get("/test-error")


def test_validation_error_response_includes_request_id(app: FastAPI) -> None:
    client = TestClient(app)

    response = client.post(
        "/devices", json={}, headers={"X-Request-ID": "validation-trace"}
    )

    assert response.status_code == 422
    assert response.headers["X-Request-ID"] == "validation-trace"


def test_device_summary(app: FastAPI) -> None:
    client = TestClient(app)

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


def test_missing_device_returns_not_found_for_get_and_status_update(app: FastAPI) -> None:
    client = TestClient(app)
    device_id = uuid4()
    expected_detail = f"Device {device_id} was not found"

    fetched = client.get(f"/devices/{device_id}")
    updated = client.patch(f"/devices/{device_id}/status", json={"status": "offline"})

    assert fetched.status_code == updated.status_code == 404
    assert fetched.json() == updated.json() == {"detail": expected_detail}


def test_probe_is_simulated_and_does_not_change_device_or_alerts(app: FastAPI) -> None:
    client = TestClient(app)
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


def test_probe_missing_device_returns_not_found(app: FastAPI) -> None:
    client = TestClient(app)
    device_id = uuid4()

    response = client.get(f"/devices/{device_id}/probe")

    assert response.status_code == 404
    assert response.json() == {"detail": f"Device {device_id} was not found"}


def test_duplicate_registration_returns_conflict(
    app: FastAPI, sqlite_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    device_id = uuid4()
    monkeypatch.setattr(
        device_routes, "DeviceResponse", partial(DeviceResponse, device_id=device_id)
    )
    payload = {"name": "Router", "device_type": "router", "ip_address": "192.0.2.61"}
    with TestClient(app) as client:
        created = client.post("/devices", json=payload)
        duplicate = client.post(
            "/devices", json=payload, headers={"X-Request-ID": "registration-conflict"}
        )

    assert created.status_code == 201
    assert duplicate.status_code == 409
    assert duplicate.json() == {"detail": f"Device {device_id} already exists"}
    assert duplicate.headers["X-Request-ID"] == "registration-conflict"
    with Session(sqlite_engine) as session:
        devices = session.scalars(select(DeviceRow)).all()
        assert len(devices) == 1
        assert devices[0].device_id == device_id


def test_registration_with_same_fields_keeps_existing_uuid_identity_rule(
    app: FastAPI, sqlite_engine: Engine
) -> None:
    payload = {"name": "Router", "device_type": "router", "ip_address": "192.0.2.61"}
    with TestClient(app) as client:
        first = client.post("/devices", json=payload)
        second = client.post("/devices", json=payload)

    assert first.status_code == second.status_code == 201
    assert first.json()["device_id"] != second.json()["device_id"]
    with Session(sqlite_engine) as session:
        assert len(session.scalars(select(DeviceRow)).all()) == 2


@pytest.mark.parametrize("name", ["", "   ", "\t\n"])
def test_create_rejects_blank_name(app: FastAPI, name: str) -> None:
    client = TestClient(app)

    response = client.post(
        "/devices",
        json={"name": name, "device_type": "router", "ip_address": "192.168.1.1"},
    )

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "name"]


@pytest.mark.parametrize("ip_address", ["2001:db8::1", "not-an-ip", "999.1.1.1"])
def test_create_rejects_non_ipv4_address(app: FastAPI, ip_address: str) -> None:
    client = TestClient(app)

    response = client.post(
        "/devices",
        json={"name": "Server", "device_type": "server", "ip_address": ip_address},
    )

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "ip_address"]


@pytest.mark.parametrize("field", ["name", "device_type", "ip_address"])
def test_registration_requires_name_type_and_ip(app: FastAPI, field: str) -> None:
    payload = {"name": "Router", "device_type": "router", "ip_address": "192.0.2.61"}
    del payload[field]

    response = TestClient(app).post("/devices", json=payload)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]
    assert response.json()["detail"][0]["type"] == "missing"


@pytest.mark.parametrize(
    ("field", "value"), [("device_type", "firewall"), ("status", "unknown")]
)
def test_registration_rejects_invalid_type_and_status(
    app: FastAPI, field: str, value: str
) -> None:
    payload = {"name": "Router", "device_type": "router", "ip_address": "192.0.2.61"}
    payload[field] = value

    response = TestClient(app).post("/devices", json=payload)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]


@pytest.mark.parametrize("initial_status", [None, "offline"])
def test_registration_persists_across_app_instances(
    app: FastAPI,
    sqlite_engine: Engine,
    isolated_app: Callable[[Engine], FastAPI],
    initial_status: str | None,
) -> None:
    payload = {"name": "Registration check", "device_type": "router", "ip_address": "192.0.2.61"}
    if initial_status is not None:
        payload["status"] = initial_status
    with TestClient(app) as client:
        created = client.post(
            "/devices", json=payload, headers={"X-Request-ID": "registration-created"}
        )

    assert created.status_code == 201
    assert created.headers["X-Request-ID"] == "registration-created"
    device = created.json()
    device_id = UUID(device["device_id"])
    assert device["status"] == (initial_status or "online")
    with Session(sqlite_engine) as session:
        row = session.get(DeviceRow, device_id)
        assert row is not None
        assert row.name == payload["name"]
        assert row.device_type == payload["device_type"]
        assert row.ip_address == payload["ip_address"]
        assert row.status == device["status"]

    with TestClient(isolated_app(sqlite_engine)) as restarted_client:
        assert restarted_client.get(f"/devices/{device_id}").json() == device
        assert restarted_client.get("/devices").json() == [device]
        assert restarted_client.get("/alerts").json() == []


def test_offline_transition_creates_one_utc_alert(app: FastAPI, sqlite_engine: Engine) -> None:
    client = TestClient(app)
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
    with Session(sqlite_engine) as session:
        persisted_alerts = session.scalars(select(AlertRow)).all()
        persisted_device = session.get(DeviceRow, UUID(device["device_id"]))
        assert len(persisted_alerts) == 1
        assert str(persisted_alerts[0].device_id) == device["device_id"]
        assert persisted_device is not None
        assert persisted_device.status == "offline"


def test_openapi_documents_request_examples_and_error_responses(app: FastAPI) -> None:
    client = TestClient(app)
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
