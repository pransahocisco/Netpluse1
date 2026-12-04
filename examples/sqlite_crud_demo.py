from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.db.database import Base
from app.db.models import DeviceRow


def main() -> None:
    with TemporaryDirectory(prefix="netpulse-crud-") as directory:
        engine = create_engine(f"sqlite:///{Path(directory) / 'crud-demo.db'}")
        try:
            Base.metadata.create_all(bind=engine)
            session_factory = sessionmaker(bind=engine)
            device_id = uuid4()

            with session_factory() as session:
                device = DeviceRow(
                    device_id=device_id,
                    name="CRUD Demo Router",
                    device_type="router",
                    ip_address="192.168.1.10",
                    status="online",
                )
                session.add(device)
                session.commit()
                print("Create: session.add() stores a new device.")

                device = session.scalar(
                    select(DeviceRow).where(DeviceRow.device_id == device_id)
                )
                if device is None:
                    raise RuntimeError("Demo device was not created")
                print(f"Read: select() retrieves {device.name}.")

                device.status = "offline"
                session.commit()
                print(f"Update: changed the device status to {device.status}.")

                session.delete(device)
                session.commit()
                print("Delete: session.delete() removes the sample device.")
        finally:
            engine.dispose()


if __name__ == "__main__":
    main()
