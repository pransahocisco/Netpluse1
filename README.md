# Device API

A small FastAPI service for managing devices in the local SQLite database
`netpulse.db`.

Start the development server from the project root:

```bash
python -m uvicorn app.main:app --reload
```

Run tests with `pytest`.

FastAPI generates `/openapi.json` from the routes, response declarations, and
Pydantic model schemas. Swagger UI at `/docs` uses that schema to display the
API and its examples.

`GET /devices/summary` returns device totals, online and offline counts, and
the sorted distinct device types.

`GET /devices/{device_id}/probe` simulates a successful probe; it does not
contact the device or change its status or alerts.

Compare sequential and concurrent simulated probes from the project root:

```bash
python -m examples.async_probe_demo
```

The HTTP API demonstrates Create with `POST /devices`, Read with `GET /devices`
and `GET /devices/{device_id}`, and Update with
`PATCH /devices/{device_id}/status`. There is no public Delete endpoint. To see
Delete in isolation, run the CRUD demo:

```bash
python -m examples.sqlite_crud_demo
```

The demo creates and deletes a sample device in a temporary SQLite database; it
does not touch `netpulse.db`.

## Test alerts in Swagger

Open `http://127.0.0.1:8000/docs` and use **Try it out**:

1. Register a device with `POST /devices`, leaving its status as `online`.
2. Copy the `device_id` from the response. Use it with
   `PATCH /devices/{device_id}/status` and body `{"status": "offline"}`.
3. Send the same PATCH again, then call `GET /alerts`. Only one alert should
   have been created for that transition.

Devices and alerts persist in `netpulse.db` across server restarts. The probe
endpoint remains simulated and does not change device status or alerts.

The SQLAlchemy repository implements the shared `DeviceRepository` protocol,
so the service's business rules are independent of database operations.

Uvicorn is the ASGI server, and FastAPI is the ASGI application it runs. ASGI
supports asynchronous endpoints such as the simulated probe. This small lab's
async probe handler performs a synchronous SQLAlchemy lookup, which briefly
blocks the event loop; production code should move that lookup to a synchronous
`def` route/dependency or use an async SQLAlchemy stack. The older WSGI
interface is synchronous and does not provide ASGI's native async request
handling.

## Troubleshooting

- **`ModuleNotFoundError: sqlalchemy`**: Activate the project environment and
  run `python -m pip install "SQLAlchemy>=2,<3"`.
- **`no such table: devices`**: Import ORM models before
  `Base.metadata.create_all()` and check that the app and tests point to their
  intended SQLite files.
- **SQLite objects created in a thread**: Use
  `connect_args={"check_same_thread": False}` for this sync FastAPI + SQLite
  exercise and use a request-scoped session.
- **Database is empty after restart**: Check the SQLite URL and current working
  directory; do not create a new temporary database on every app startup.
- **Duplicate alert or partially saved status**: Keep status and alert in one
  transaction, commit once, and roll back on failure.
- **Existing tests unexpectedly fail**: Check dependency overrides and ensure
  database tests use isolated temporary SQLite files.
