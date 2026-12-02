from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.models import AlertResponse, DeviceCreate, DeviceResponse, HealthResponse, StatusUpdate
from app.repositories.device_repository import InMemoryDeviceRepository
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)

router = APIRouter()


def get_device_service(request: Request) -> DeviceService:
    return request.app.state.device_service


def get_device_repository(request: Request) -> InMemoryDeviceRepository:
    return request.app.state.device_repository


@router.post(
    "/devices",
    response_model=DeviceResponse,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"description": "Device ID already exists"}},
)
def create_device(
    payload: DeviceCreate,
    service: DeviceService = Depends(get_device_service),
) -> DeviceResponse:
    device = DeviceResponse(**payload.model_dump())
    try:
        return service.register(device)
    except DeviceAlreadyExistsError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get("/devices", response_model=list[DeviceResponse])
def list_devices(
    service: DeviceService = Depends(get_device_service),
) -> list[DeviceResponse]:
    return service.list()


@router.get(
    "/devices/{device_id}",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found"}},
)
def get_device(
    device_id: UUID,
    service: DeviceService = Depends(get_device_service),
) -> DeviceResponse:
    try:
        return service.get(device_id)
    except DeviceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.patch(
    "/devices/{device_id}/status",
    response_model=DeviceResponse,
    responses={404: {"description": "Device not found"}},
)
def update_device(
    device_id: UUID,
    payload: StatusUpdate,
    service: DeviceService = Depends(get_device_service),
) -> DeviceResponse:
    try:
        return service.update_status(device_id, payload.status)
    except DeviceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/alerts", response_model=list[AlertResponse], tags=["alerts"])
def list_alerts(
    repository: InMemoryDeviceRepository = Depends(get_device_repository),
) -> list[AlertResponse]:
    return repository.list_alerts()


@router.get("/health", response_model=HealthResponse, tags=["health"])
def health() -> HealthResponse:
    return HealthResponse(status="ok")
