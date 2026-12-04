from collections import Counter

import pytest
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.db import database
from app.db.models import AlertRow, DeviceRow
from app.models import DeviceResponse
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.services.device_service import DeviceService
from scripts.seed_devices import DEMO_DEVICES, main


@pytest.fixture(autouse=True)
def use_test_sessions(sqlite_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=sqlite_engine))


def test_seed_persists_dataset_and_skips_all_on_repeat(
    sqlite_engine: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    main()
    assert capsys.readouterr().out == "Inserted: 15; skipped: 0\n"
    with Session(sqlite_engine) as session:
        repository = SQLAlchemyDeviceRepository(session)
        before = {device.device_id: device for device in repository.list_devices()}
        assert {
            (device.name, device.device_type, device.ip_address, device.status)
            for device in before.values()
        } == set(DEMO_DEVICES)
        assert Counter(device.status for device in before.values()) == {
            "online": 11,
            "offline": 4,
        }
        assert repository.list_alerts() == []

    main()

    assert capsys.readouterr().out == "Inserted: 0; skipped: 15\n"
    with Session(sqlite_engine) as session:
        repository = SQLAlchemyDeviceRepository(session)
        assert {device.device_id: device for device in repository.list_devices()} == before
        assert repository.list_alerts() == []


def test_seed_preserves_existing_devices_statuses_and_alerts(
    sqlite_engine: Engine, capsys: pytest.CaptureFixture[str]
) -> None:
    with Session(sqlite_engine) as session:
        repository = SQLAlchemyDeviceRepository(session)
        service = DeviceService(repository)
        existing = [
            service.register(
                DeviceResponse(
                    name="Cisco-Core-Router-01",
                    device_type="router",
                    ip_address="192.0.2.100",
                    status="offline",
                )
            ),
            service.register(
                DeviceResponse(
                    name="Existing switch",
                    device_type="switch",
                    ip_address="192.168.60.12",
                    status="online",
                )
            ),
            service.register(
                DeviceResponse(
                    name="Unrelated server",
                    device_type="server",
                    ip_address="192.0.2.101",
                    status="offline",
                )
            ),
        ]
        service.update_status(existing[1].device_id, "offline")
        existing[1] = service.get(existing[1].device_id)
        session.commit()
        original_alerts = repository.list_alerts()

    main()

    assert capsys.readouterr().out == "Inserted: 13; skipped: 2\n"
    with Session(sqlite_engine) as session:
        repository = SQLAlchemyDeviceRepository(session)
        assert len(repository.list_devices()) == 16
        for device in existing:
            assert repository.get_device(device.device_id) == device
        assert repository.list_alerts() == original_alerts


def test_seed_rolls_back_partial_inserts_on_failure(
    sqlite_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    register = DeviceService.register

    def fail_second_registration(
        service: DeviceService, device: DeviceResponse
    ) -> DeviceResponse:
        if device.name == "Branch-Router-02":
            raise RuntimeError("simulated seed failure")
        return register(service, device)

    monkeypatch.setattr(DeviceService, "register", fail_second_registration)

    with pytest.raises(RuntimeError, match="simulated seed failure"):
        main()

    assert capsys.readouterr().out == ""
    with Session(sqlite_engine) as session:
        assert session.scalars(select(DeviceRow)).all() == []
        assert session.scalars(select(AlertRow)).all() == []
