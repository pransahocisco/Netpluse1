# Device API

A small in-memory FastAPI service for managing devices.

Start the development server from the project root:

```bash
uvicorn app.main:app --reload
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

## Test alerts in Swagger

Open `http://127.0.0.1:8000/docs` and use **Try it out**:

1. Register a device with `POST /devices`, leaving its status as `online`.
2. Copy the `device_id` from the response. Use it with
   `PATCH /devices/{device_id}/status` and body `{"status": "offline"}`.
3. Send the same PATCH again, then call `GET /alerts`. Only one alert should
   have been created for that transition.

Devices and alerts are stored only in memory. Restarting or reloading the
server clears both lists; register devices again after a restart.

## Future storage

The service receives its repository through its constructor. A later database
repository can implement the same operations and be supplied in the app
factory. The service, event, and route repository annotations use the shared
`DeviceRepository` protocol, so the service's business rules can stay
unchanged. A database implementation should also enforce uniqueness and
status transitions safely across concurrent processes.
