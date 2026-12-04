from datetime import datetime
import json
import logging
from typing import Literal
from uuid import uuid4

import pytest

from app.models import DeviceResponse
from app.logging_config import configure_logging
from app.repositories.device_repository import InMemoryDeviceRepository
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)


@pytest.fixture
def setup_service() -> tuple[InMemoryDeviceRepository, DeviceService]:
    repository = InMemoryDeviceRepository()
    return repository, DeviceService(repository)


def make_device(status: Literal["online", "offline"] = "online") -> DeviceResponse:
    return DeviceResponse(
        name="Edge Router",
        device_type="router",
        ip_address="192.168.1.1",
        status=status,
    )


def test_register_device(
    setup_service: tuple[InMemoryDeviceRepository, DeviceService],
) -> None:
    repository, service = setup_service
    device = make_device()

    assert service.register(device) == device
    assert service.get(device.device_id) == device
    assert service.list() == [device]
    assert repository.get_device(device.device_id) == device


def test_registration_logs_only_event_and_device_id(
    setup_service: tuple[InMemoryDeviceRepository, DeviceService],
    caplog: pytest.LogCaptureFixture,
) -> None:
    _, service = setup_service
    device = make_device()
    configure_logging()
    app_logger = logging.getLogger("app")
    app_logger.addHandler(caplog.handler)
    try:
        with caplog.at_level(logging.INFO, logger="app.services.device_service"):
            service.register(device)
            with pytest.raises(DeviceAlreadyExistsError):
                service.register(device)
    finally:
        app_logger.removeHandler(caplog.handler)

    assert len(caplog.records) == 1
    event = json.loads(caplog.records[0].getMessage())
    assert event.keys() == {"event", "level", "timestamp", "device_id"}
    assert event["event"] == "device_registered"
    assert event["level"] == "info"
    assert event["device_id"] == str(device.device_id)
    assert datetime.fromisoformat(event["timestamp"]).utcoffset().total_seconds() == 0


def test_empty_device_summary(
    setup_service: tuple[InMemoryDeviceRepository, DeviceService],
) -> None:
    _, service = setup_service

    assert service.get_device_summary().model_dump() == {
        "total_devices": 0,
        "online_count": 0,
        "offline_count": 0,
        "device_types": [],
    }


def test_populated_device_summary_counts_and_sorts_unique_types(
    setup_service: tuple[InMemoryDeviceRepository, DeviceService],
) -> None:
    _, service = setup_service
    devices: list[tuple[Literal["router", "switch", "server"], Literal["online", "offline"]]] = [
        ("switch", "offline"),
        ("router", "online"),
        ("server", "online"),
        ("switch", "offline"),
    ]
    for device_type, status in devices:
        service.register(
            DeviceResponse(
                name=device_type,
                device_type=device_type,
                ip_address="192.168.1.1",
                status=status,
            )
        )

    assert service.get_device_summary().model_dump() == {
        "total_devices": 4,
        "online_count": 2,
        "offline_count": 2,
        "device_types": ["router", "server", "switch"],
    }


def test_register_rejects_duplicate_device_id(
    setup_service: tuple[InMemoryDeviceRepository, DeviceService],
) -> None:
    _, service = setup_service
    device = make_device()
    service.register(device)

    with pytest.raises(DeviceAlreadyExistsError) as error:
        service.register(device)
    assert error.value.device_id == device.device_id


def test_get_and_update_status_raise_for_missing_device(
    setup_service: tuple[InMemoryDeviceRepository, DeviceService],
) -> None:
    _, service = setup_service
    missing_id = uuid4()

    with pytest.raises(DeviceNotFoundError) as error:
        service.get(missing_id)
    assert error.value.device_id == missing_id
    with pytest.raises(DeviceNotFoundError):
        service.update_status(missing_id, "offline")


def test_initial_offline_registration_creates_no_alert(
    setup_service: tuple[InMemoryDeviceRepository, DeviceService],
) -> None:
    repository, service = setup_service
    service.register(make_device(status="offline"))
    assert repository.list_alerts() == []


def test_offline_transition_creates_one_alert_and_repeated_update_creates_no_more(
    setup_service: tuple[InMemoryDeviceRepository, DeviceService],
) -> None:
    repository, service = setup_service
    device = service.register(make_device())

    assert service.update_status(device.device_id, "offline").status == "offline"
    alerts = repository.list_alerts()
    assert len(alerts) == 1
    assert alerts[0].device_id == device.device_id

    service.update_status(device.device_id, "offline")
    assert repository.list_alerts() == alerts
