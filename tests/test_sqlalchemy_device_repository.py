from collections.abc import Iterator
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.db import database
from app.db.models import AlertRow, DeviceRow
from app.models import AlertResponse, DeviceResponse
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)


@pytest.fixture
def repository(
    sqlite_engine: Engine,
) -> Iterator[tuple[SQLAlchemyDeviceRepository, Session]]:
    with Session(sqlite_engine) as session:
        yield SQLAlchemyDeviceRepository(session), session


def make_device() -> DeviceResponse:
    return DeviceResponse(
        name="Edge Router",
        device_type="router",
        ip_address="192.168.1.1",
    )


def test_device_repository_crud_and_missing_rows(
    repository: tuple[SQLAlchemyDeviceRepository, Session],
) -> None:
    device_repository, session = repository
    device = make_device()

    assert device_repository.get_device(device.device_id) is None
    assert device_repository.delete_device(device.device_id) is None
    assert device_repository.update_status(device.device_id, "offline") is None

    assert device_repository.add_device(device) == device
    assert device_repository.get_device(device.device_id) == device
    assert device_repository.list_devices() == [device]

    updated = device_repository.update_status(device.device_id, "offline")
    assert updated is not None
    assert updated.status == "offline"
    session.flush()
    assert device_repository.get_device(device.device_id) == updated

    assert device_repository.delete_device(device.device_id) == updated
    session.flush()
    assert device_repository.get_device(device.device_id) is None


def test_alert_repository_preserves_fields_and_utc_timestamp(
    repository: tuple[SQLAlchemyDeviceRepository, Session],
) -> None:
    device_repository, session = repository
    alert = AlertResponse(
        device_id=uuid4(),
        message="Device went offline",
        timestamp=datetime(2026, 12, 4, 3, 0, tzinfo=timezone.utc),
    )

    assert device_repository.save_alert(alert) == alert
    session.flush()

    assert device_repository.list_alerts() == [alert]


def test_service_duplicate_missing_and_summary_with_sqlalchemy_repository(
    repository: tuple[SQLAlchemyDeviceRepository, Session],
) -> None:
    device_repository, _ = repository
    service = DeviceService(device_repository)
    device = make_device()
    service.register(device)

    with pytest.raises(DeviceAlreadyExistsError):
        service.register(device)
    with pytest.raises(DeviceNotFoundError):
        service.get(uuid4())
    with pytest.raises(DeviceNotFoundError):
        service.update_status(uuid4(), "offline")
    with pytest.raises(DeviceNotFoundError):
        service.delete(uuid4())

    service.register(
        DeviceResponse(
            name="Branch Switch",
            device_type="switch",
            ip_address="192.168.1.2",
            status="offline",
        )
    )
    assert service.get_device_summary().model_dump() == {
        "total_devices": 2,
        "online_count": 1,
        "offline_count": 1,
        "device_types": ["router", "switch"],
    }


def test_status_transition_persists_one_alert_across_sessions(
    repository: tuple[SQLAlchemyDeviceRepository, Session],
) -> None:
    device_repository, session = repository
    service = DeviceService(device_repository)
    device = service.register(make_device())

    service.update_status(device.device_id, "offline")
    service.update_status(device.device_id, "offline")
    session.commit()

    with Session(session.get_bind()) as next_session:
        next_repository = SQLAlchemyDeviceRepository(next_session)
        persisted_device = next_repository.get_device(device.device_id)

        assert persisted_device is not None
        assert persisted_device.status == "offline"
        alerts = next_repository.list_alerts()

    assert len(alerts) == 1
    assert alerts[0].device_id == device.device_id


def test_status_and_alert_changes_roll_back_together_on_failure(
    sqlite_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    test_sessionmaker = sessionmaker(bind=sqlite_engine)
    monkeypatch.setattr(database, "SessionLocal", test_sessionmaker)

    device = make_device()
    with test_sessionmaker.begin() as session:
        SQLAlchemyDeviceRepository(session).add_device(device)

    dependency = database.get_session()
    session = next(dependency)
    repository = SQLAlchemyDeviceRepository(session)
    service = DeviceService(repository)
    save_alert = repository.save_alert

    def fail_after_alert_is_staged(alert: AlertResponse) -> AlertResponse:
        save_alert(alert)
        raise RuntimeError("fail after alert is staged")

    monkeypatch.setattr(repository, "save_alert", fail_after_alert_is_staged)

    try:
        with pytest.raises(RuntimeError, match="fail after alert is staged") as error:
            service.update_status(device.device_id, "offline")

        updated = repository.get_device(device.device_id)
        assert updated is not None
        assert updated.status == "offline"
        assert len(repository.list_alerts()) == 1

        with pytest.raises(RuntimeError, match="fail after alert is staged"):
            dependency.throw(error.value)

        with test_sessionmaker() as verification_session:
            persisted_device = verification_session.scalar(
                select(DeviceRow).where(DeviceRow.device_id == device.device_id)
            )
            persisted_alerts = verification_session.scalars(select(AlertRow)).all()

        assert persisted_device is not None
        assert persisted_device.status == "online"
        assert persisted_alerts == []
    finally:
        dependency.close()
