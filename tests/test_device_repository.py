from uuid import uuid4

from app.models import AlertResponse, DeviceResponse
from app.repositories.device_repository import InMemoryDeviceRepository


def make_device() -> DeviceResponse:
    return DeviceResponse(
        name="Edge Router",
        device_type="router",
        ip_address="192.168.1.1",
    )


def test_repository_stores_devices_per_instance_and_returns_copies() -> None:
    repository = InMemoryDeviceRepository()
    device = make_device()

    stored = repository.add_device(device)
    device.name = "Changed input"
    stored.name = "Changed return"

    result = repository.get_device(device.device_id)
    assert result is not None
    assert result.name == "Edge Router"
    result.name = "Changed lookup"
    assert repository.list_devices()[0].name == "Edge Router"

    assert InMemoryDeviceRepository().list_devices() == []


def test_repository_stores_and_returns_alert_copies() -> None:
    repository = InMemoryDeviceRepository()
    alert = AlertResponse(device_id=uuid4(), message="Device is offline")

    saved = repository.save_alert(alert)
    saved.message = "Changed return"
    listed = repository.list_alerts()
    assert listed[0].message == "Device is offline"
    listed[0].message = "Changed list"
    assert repository.list_alerts()[0].message == "Device is offline"
