from typing import Literal
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, Query, status

from app.auth import get_current_user, require_admin
from app.db.database import Session, get_session
from app.models import (
    AlertResponse,
    DeviceCreate,
    DeviceResponse,
    DeviceSummary,
    HealthResponse,
    ProbeResponse,
    StatusUpdate,
)
from app.repositories.contracts import DeviceRepository
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import DeviceService
from app.services.probe import simulate_device_probe

router = APIRouter()
logger = structlog.get_logger(__name__)


def get_device_repository(
    session: Session = Depends(get_session, scope="function"),
) -> DeviceRepository:
    return SQLAlchemyDeviceRepository(session)


def get_device_service(
    repository: DeviceRepository = Depends(get_device_repository, scope="function"),
) -> DeviceService:
    return DeviceService(repository)


@router.post(
    "/devices",
    response_model=DeviceResponse,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"description": "Device ID already exists"}},
    dependencies=[Depends(require_admin)],
)
def create_device(
    payload: DeviceCreate,
    service: DeviceService = Depends(get_device_service, scope="function"),
) -> DeviceResponse:
    device = DeviceResponse(**payload.model_dump())
    logger.info("device_registration_requested", device_id=str(device.device_id))
    return service.register(device)


@router.get("/devices", response_model=list[DeviceResponse], dependencies=[Depends(get_current_user)])
def list_devices(
    service: DeviceService = Depends(get_device_service, scope="function"),
    status: Literal["online", "offline"] | None = None,
    device_type: Literal["router", "switch", "server"] | None = None,
    search: str | None = None,
    limit: int | None = Query(default=None, ge=1, le=100),
    offset: int | None = Query(default=None, ge=0),
) -> list[DeviceResponse]:
    return service.list(
        status=status, device_type=device_type, search=search, limit=limit, offset=offset
    )


@router.get("/devices/summary", response_model=DeviceSummary, dependencies=[Depends(get_current_user)])
def get_device_summary(
    service: DeviceService = Depends(get_device_service, scope="function"),
) -> DeviceSummary:
    return service.get_device_summary()


@router.get(
    "/devices/{device_id}",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found"}},
    dependencies=[Depends(get_current_user)],
)
def get_device(
    device_id: UUID,
    service: DeviceService = Depends(get_device_service, scope="function"),
) -> DeviceResponse:
    return service.get(device_id)


@router.get(
    "/devices/{device_id}/probe",
    response_model=ProbeResponse,
    responses={404: {"description": "Device not found"}},
    dependencies=[Depends(get_current_user)],
)
async def probe_device(
    device_id: UUID,
    service: DeviceService = Depends(get_device_service, scope="function"),
) -> dict[str, str | bool]:
    service.get_device(device_id)
    return await simulate_device_probe(str(device_id))


@router.patch(
    "/devices/{device_id}/status",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found"}},
    dependencies=[Depends(require_admin)],
)
def update_device(
    device_id: UUID,
    payload: StatusUpdate,
    service: DeviceService = Depends(get_device_service, scope="function"),
) -> DeviceResponse:
    return service.update_status(device_id, payload.status)


@router.get("/alerts", response_model=list[AlertResponse], tags=["alerts"], dependencies=[Depends(get_current_user)])
def list_alerts(
    repository: DeviceRepository = Depends(get_device_repository, scope="function"),
) -> list[AlertResponse]:
    return repository.list_alerts()


@router.get("/health", response_model=HealthResponse, tags=["health"])
def health() -> HealthResponse:
    return HealthResponse(status="ok")
