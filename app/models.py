import ipaddress
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DeviceCreate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "name": "Branch router",
                    "device_type": "router",
                    "ip_address": "192.168.10.1",
                    "status": "online",
                }
            ]
        }
    )

    name: str = Field(
        min_length=1, max_length=100,
        description="Device name containing at least one non-whitespace character."
    )
    device_type: Literal["router", "switch", "server"]
    ip_address: str
    status: Literal["online", "offline"] = "online"

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("name must contain at least one non-whitespace character")
        return value

    @field_validator("ip_address")
    @classmethod
    def validate_ipv4(cls, value: str) -> str:
        try:
            ipaddress.IPv4Address(value)
        except ipaddress.AddressValueError as exc:
            raise ValueError("ip_address must be a valid IPv4 address") from exc
        return value


class DeviceResponse(BaseModel):
    device_id: UUID = Field(default_factory=uuid4)
    name: str
    device_type: Literal["router", "switch", "server"]
    ip_address: str
    status: Literal["online", "offline"] = "online"


class DeviceSummary(BaseModel):
    total_devices: int
    online_count: int
    offline_count: int
    device_types: list[str]


class ProbeResponse(BaseModel):
    device_id: str
    reachable: bool
    simulated: bool


class StatusUpdate(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"status": "offline"}]})

    status: Literal["online", "offline"]


class AlertResponse(BaseModel):
    device_id: UUID
    message: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class HealthResponse(BaseModel):
    status: Literal["ok"]


class DeviceTypeAnalytics(BaseModel):
    device_type: Literal["router", "switch", "server"]
    total_devices: int
    online_count: int
    offline_count: int


class DeviceAlertCount(BaseModel):
    device_id: UUID
    device_name: str
    alert_count: int


class LatestDeviceAlert(BaseModel):
    alert_id: int
    device_id: UUID
    device_name: str
    message: str
    timestamp: datetime

    @field_validator("timestamp")
    @classmethod
    def restore_sqlite_utc(cls, value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


class DeviceAnalytics(BaseModel):
    total_devices: int
    online_count: int
    offline_count: int
    devices_by_type: list[DeviceTypeAnalytics]
    total_alerts: int
    alerts_per_device: list[DeviceAlertCount]
    repeated_alert_device_count: int
    repeated_alert_devices: list[DeviceAlertCount]
    latest_alerts: list[LatestDeviceAlert]
