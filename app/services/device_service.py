from threading import Lock
from typing import Literal
from uuid import UUID

import structlog

from app.events import create_offline_alert
from app.models import DeviceResponse, DeviceSummary
from app.repositories.contracts import DeviceRepository

logger = structlog.get_logger(__name__)
DEFAULT_PAGE_SIZE = 10


class DeviceError(Exception):
    def __init__(self, message: str, *, device_id: UUID | None = None) -> None:
        super().__init__(message)
        self.device_id = device_id


class DeviceAlreadyExistsError(DeviceError):
    pass


class DeviceNotFoundError(DeviceError):
    pass


class DeviceService:
    def __init__(self, repository: DeviceRepository) -> None:
        self._repository = repository
        self._lock = Lock()

    def register(self, device: DeviceResponse) -> DeviceResponse:
        with self._lock:
            if self._repository.get_device(device.device_id) is not None:
                raise DeviceAlreadyExistsError(
                    f"Device {device.device_id} already exists", device_id=device.device_id
                )
            registered = self._repository.add_device(device)
            logger.info("device_registered", device_id=str(registered.device_id))
            return registered

    def list(
        self,
        *,
        status: Literal["online", "offline"] | None = None,
        device_type: Literal["router", "switch", "server"] | None = None,
        search: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> list[DeviceResponse]:
        term = search.casefold() if search is not None else None
        devices = [
            device
            for device in self._repository.list_devices()
            if (status is None or device.status == status)
            and (device_type is None or device.device_type == device_type)
            and (
                term is None
                or term in device.name.casefold()
                or term in device.ip_address.casefold()
            )
        ]
        devices.sort(key=lambda device: device.device_id)
        if offset is not None and limit is None:
            limit = DEFAULT_PAGE_SIZE
        start = offset or 0
        return devices[start : None if limit is None else start + limit]

    def get_device_summary(self) -> DeviceSummary:
        devices = self._repository.list_devices()
        counts = {"online": 0, "offline": 0}
        device_types: set[str] = set()
        for device in devices:
            counts[device.status] += 1
            device_types.add(device.device_type)
        return DeviceSummary(
            total_devices=len(devices),
            online_count=counts["online"],
            offline_count=counts["offline"],
            device_types=sorted(device_types),
        )

    def get_device(self, device_id: UUID) -> DeviceResponse:
        device = self._repository.get_device(device_id)
        if device is None:
            raise DeviceNotFoundError(
                f"Device {device_id} was not found", device_id=device_id
            )
        return device

    def get(self, device_id: UUID) -> DeviceResponse:
        return self.get_device(device_id)

    def update_status(
        self, device_id: UUID, status: Literal["online", "offline"]
    ) -> DeviceResponse:
        with self._lock:
            current = self.get(device_id)
            updated = self._repository.update_status(device_id, status)
            if updated is None:
                raise DeviceNotFoundError(
                    f"Device {device_id} was not found", device_id=device_id
                )
            offline_transition = current.status == "online" and updated.status == "offline"
            if offline_transition:
                create_offline_alert(self._repository, device_id)
            if current.status != updated.status:
                logger.info("device_status_changed", device_id=str(device_id))
            if offline_transition:
                logger.info("offline_alert_created", device_id=str(device_id))
            return updated

    def delete(self, device_id: UUID) -> DeviceResponse:
        with self._lock:
            device = self._repository.delete_device(device_id)
            if device is None:
                raise DeviceNotFoundError(
                    f"Device {device_id} was not found", device_id=device_id
                )
            return device
