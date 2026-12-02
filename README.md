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

## Test alerts in Swagger

Open `http://127.0.0.1:8000/docs` and use **Try it out**:

1. Register a device with `POST /devices`, leaving its status as `online`.
2. Copy the `device_id` from the response. Use it with
   `PATCH /devices/{device_id}/status` and body `{"status": "offline"}`.
3. Send the same PATCH again, then call `GET /alerts`. Only one alert should
   have been created for that transition.

Data is in memory and resets when the server restarts or reloads.

## Future storage

The service receives its repository through its constructor. A later database
repository can implement the same operations and be supplied in the app
factory. The service, event, and route repository type annotations would need
a shared interface (such as a `Protocol`), but the service's business rules
can stay unchanged. A database implementation should also enforce uniqueness
and status transitions safely across concurrent processes.
