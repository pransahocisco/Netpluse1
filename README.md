# Device API

A small FastAPI service for managing devices in the local SQLite database
`netpulse.db`.

## Hands-on 9: local authentication

See [SECURITY_ASSESSMENT.md](SECURITY_ASSESSMENT.md) for the assessment and
limitations. On startup, `Base.metadata.create_all()` adds the independent
`users` table without replacing devices or alerts. It does not migrate existing
columns; use migrations for later schema changes. The existing database was
backed up under ignored `backups/` before this change. SQLite stores timestamps
without timezone information, so user response timestamps are restored to UTC.

From the project root, install requirements and initialize a private local
signing key (the command preserves an existing key and other `.env` entries):

```bash
python -m pip install -r requirements.txt
python -m scripts.init_secret
```

In the ignored `.env` file, privately set `DEMO_ADMIN_PASSWORD` and
`DEMO_VIEWER_PASSWORD` to different passwords of at least 12 characters.
Do not share or commit passwords, hashes, JWTs or the signing key. Then run:

```bash
python -m scripts.seed_users
python -m scripts.seed_users
python -m pytest -q
```

The script creates missing `admin` and `viewer` users and skips existing
usernames without modifying roles, passwords or active flags. It prints counts,
not secrets. Existing accounts with those names may therefore require separate
administrator attention. Tests use isolated SQLite databases.

`POST /auth/login` is public and returns a short-lived access token;
`GET /auth/me` returns a safe profile. `/health` and local API docs are public.
Devices, alerts, analytics and the simulated read-only probe require a valid
Bearer token. Only admins may `POST /devices` or `PATCH /devices/{id}/status`;
viewers receive 403, while missing or invalid credentials receive 401.
The backend checks the user's current active flag and role for every request.
Swagger's **Authorize** control accepts an access token; never include it in
screenshots or shared command history.

Passwords are stored as salted Argon2 hashes, which are one-way verifiers.
JWT signing uses a separate random secret to verify token integrity; signed
tokens are not encrypted. Tokens expire after 30 minutes. React keeps the token
and profile in memory only, so logout or refresh requires signing in again.
There is no refresh token, token revocation, MFA, password reset or production
rate limiting. Local HTTP is not secure transport; use HTTPS, deployment secret
management and a production security review before deployment.

For evidence, capture the login screen and, after signing in separately as
each user, the admin controls and viewer read-only dashboard. Confirm logout
and refresh require login. Never capture passwords, JWTs, signing keys or
password hashes. The local `evidence/hands-on-9/` folder contains a login
screenshot, test/build output, a live 401 and an explicitly isolated
401/403/seed demonstration. Live role screenshots and live seed results
require demo passwords and accounts to be configured first.

## Before you begin

Install dependencies and start the development server from the project root:

```bash
python -m pip install -r requirements.txt
python -m scripts.init_secret
python -m uvicorn app.main:app --reload --port 8001
```

Open `http://127.0.0.1:8001/docs` to use the API. Run tests with
`python -m pytest -q`. API tests override the database session with temporary
SQLite databases and do not use `netpulse.db`.

In PowerShell, check the response's request ID without changing data:

```powershell
$r = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8001/health' -Headers @{'X-Request-ID' = 'lab-trace-health'}
$r.Headers["X-Request-ID"]
```

Use `/docs` for normal request bodies.

## React dashboard

Keep FastAPI running at `http://127.0.0.1:8001`. In another terminal:

```bash
cd frontend
npm install
npm run build
npm run dev
```

Open the local Vite URL shown in the terminal, usually
`http://127.0.0.1:5173/`. Sign in with an account created above. The
development proxy forwards `/auth`, `/devices`, and `/analytics` to
FastAPI. The dashboard fetches the complete JSON device list on
load, calculates total/online/offline cards, and displays the inventory with
loading, empty, and error states. Refreshing fetches the persisted records
again. `npm run lint` checks the frontend.

Use **Search devices** to search names or IP addresses with the backend's
case-insensitive substring matching. **Filter by status** and **Filter by device
type** combine with the search in `GET /devices` query parameters, for example
`/devices?search=branch&status=offline&device_type=router`. Empty controls omit
their parameters; **Clear Filters** restores the full inventory. Filtering is
performed by FastAPI, and superseded requests are cancelled. The summary cards
always use the unfiltered inventory, even when the table has no matches.
Registration refreshes both the full totals and the current filtered results.
No pagination controls or pagination parameters are added.

Admins can select **Add Device** to open the registration form. Enter a non-blank name,
choose router/switch/server, and supply a valid IPv4 address (no leading zeros).
The form submits JSON to the existing `POST /devices`; the backend generates the
ID and defaults the initial status to online. While submitting, controls are
disabled. Success closes the form and reloads the inventory and summary cards.
Validation, conflict, and network errors keep the entered values available for
correction. If a connection fails after submission, check the inventory before
retrying: the server may already have saved the device.

For static production hosting, configure the web server to forward `/auth`,
`/devices` and `/analytics` to FastAPI as well; Vite's development proxy does
not ship in the build.

## Hands-on 7: read-only SQLite analytics

The existing React dashboard adds Device Analytics stacked bars and Alert
Analytics totals, repeated-alert devices and latest-alert cards. Values come
from `/analytics/devices` through the Vite proxy; table filters never scope the
analytics. Loading, empty and retryable error states are independent of the
inventory, and successful registration refreshes analytics too. Production
hosting must proxy `/analytics` to FastAPI as well as `/devices`.

`GET /analytics/devices` returns full-inventory `total_devices`, `online_count`,
`offline_count`, grouped `devices_by_type`, `total_alerts`, `alerts_per_device`,
`repeated_alert_device_count`, `repeated_alert_devices`, and `latest_alerts`.
The existing device/alert endpoints and request tracing are unchanged.

The actual tables are `devices(device_id, name, device_type, ip_address, status)`
and `alerts(id, device_id, message, timestamp)`. UUIDs are stored as 32-character
hex strings. There is no declared foreign key or ORM relationship: explicit
joins associate `alerts.device_id` with `devices.device_id`.

- `COUNT` and conditional counts aggregate device totals; `GROUP BY device_type`
  computes online/offline counts per type.
- A `LEFT OUTER JOIN` and `COUNT(alerts.id)` retain devices with zero alerts.
- An `INNER JOIN`, `GROUP BY`, and `HAVING COUNT(alerts.id) > 1` find repeaters.
- A correlated `NOT EXISTS` subquery selects one latest alert per device.
  `AND`/`OR` compare timestamps and break ties with the higher alert ID;
  results sort by timestamp descending, then ID descending.
- Total alerts include historical orphans; device-specific lists include only
  alerts matching an existing device. SQLite's naive stored UTC timestamps are
  restored to UTC in analytics JSON. Empty databases return zero counts and lists.

Inspect the exact repository queries without changing data:

```bash
python -m scripts.explain_analytics
```

The current small lab uses scans, temporary grouping/sorting B-trees and the
existing device primary-key index; SQLite may build an automatic covering index
for the outer join. No persistent index is added for only a few alert rows.
Revisit `(device_id, timestamp, id)` with measured workloads as alerts grow.

### Repeatable demo alerts and backup

Run from the project root using the existing environment:

```bash
python -m scripts.seed_demo_alerts
python -m scripts.seed_demo_alerts
python -m scripts.seed_demo_alerts --cleanup
```

Each CLI invocation first makes an integrity-checked SQLite backup under
`backups/hands-on-7/` using SQLite's backup API, then acquires a write lock.
The first seed inserts four clearly marked synthetic alerts against existing
devices (two on the same device); the second skips the same four markers.
Existing non-demo alerts are preserved. No device status or other device field
is changed: an alert is historical data, not the current health state.
The seed prefers devices without non-demo alerts when possible. Device UUIDs
and reported alert IDs depend on the existing data; reference counts are not
hardcoded.

Cleanup deletes only rows whose messages exactly match the four reserved
`[NETPULSE-H07-DEMO:v1:1]` through `:4]` messages defined in
`scripts/seed_demo_alerts.py`, not arbitrary `DEMO` text or matching prefixes.
It is safe to repeat and makes a backup before deleting. Seed/cleanup use the
existing session commit/rollback lifecycle. Backups and live SQLite files must
not be committed or included in the source ZIP. Keep the backup path printed
by the command; a full restore should be reviewed with the server stopped,
since restoring a backup would also overwrite any later legitimate writes.

### Git checkpoint and source archive

After reviewing `git diff`, running `python -m pytest -q`, `git diff --check`
and the frontend build, PowerShell users can run:

```powershell
.\04_Git_Checkpoint_and_ZIP_Commands.ps1 -CreateCheckpoint
```

This creates the reviewed commit and annotated tag `netpulse-hands-on-07`, then
exports `NetPulse_HandsOn07_Source.zip` using `git archive`. Without
`-CreateCheckpoint`, it only re-exports the existing tag. The source selection
includes the application, frontend manifests/source, scripts, examples and tests;
it excludes SQLite, backups, secrets, dependencies, build output and evidence PDFs.
The ZIP is a local deliverable, not a tracked build artifact. On Linux, use the
equivalent `git commit`, `git tag -a`, and `git archive` commands with the same
source paths listed in the PowerShell script.

## Device registration contract

`POST /devices` requires `name` (a non-blank string), `device_type` (`router`,
`switch`, or `server`), and `ip_address` (a valid IPv4 address). `status` is
optional: `online` by default, or `offline`. For example:

```json
{"name":"Registration check","device_type":"router","ip_address":"192.0.2.61"}
```

Success returns HTTP 201 and the complete device, including a server-generated
UUID `device_id` and its status, after committing the request transaction.
Invalid or missing fields return HTTP 422 with field-specific `detail` errors.
Responses include `X-Request-ID` for correlation with application logs.

The existing duplicate rule is UUID identity: attempting to register an
already stored `device_id` raises HTTP 409 with a useful `detail` message.
Because POST generates a fresh UUID, submitting the same name/IP again is
currently allowed; neither name nor IP is unique. The seed script's name/IP
skip rule does not impose API uniqueness. A stricter rule requires a separate
business decision and must preserve existing records.

React uses the Vite `/devices` proxy for POST as well as GET. CORS explicitly
allows the localhost and 127.0.0.1 frontend origins on port 5173. In Swagger,
authorize as an admin before using **Try it out** on POST,
then GET the new device or list devices again to verify persistence.

## Structured logs and request tracing

At startup, application loggers default to INFO. Registration emits
`device_registration_requested` and `device_registered`; a status transition
emits `device_status_changed` and, for online-to-offline transitions,
`offline_alert_created`. These success events occur before the request
transaction commits and may be followed by a rollback. Domain errors emit one
`device_request_failed` WARNING, and each request emits `request_completed`
with its method, route template (or path), status and duration in milliseconds.
Unexpected exceptions emit `request_failed` with the exception type and
sanitized stack frames, without exception messages or local variables.
Application events are JSON; query strings and request bodies are not logged.
Top-level fields named `password`, `token`, `api_key`, `authorization`, or
`secret` are redacted case-insensitively. This is a last-resort safety net, not
a substitute for avoiding logs of whole bodies, personal data, and nested
sensitive structures; those are not automatically redacted.
Uvicorn's startup and access logs remain plain text. Unexpected exceptions are
re-raised, so server-level error logs may still contain exception messages;
configure those logs appropriately for sensitive deployments.
HTTP responses include `X-Request-ID`, which also appears in application events
for that request. Clients may supply 1-64 ASCII letters, digits, underscores, or
hyphens; invalid or missing IDs are replaced with a generated ID.

`request_id` correlates events from one HTTP request; `device_id` identifies
the device across requests. A request completion event has the route template,
not necessarily a `device_id`, so use `request_id` to join it to business
events. For example (values are illustrative):

```json
{"event":"device_status_changed","level":"info","timestamp":"2026-01-01T00:00:00Z","request_id":"lab-trace-401","device_id":"00000000-0000-4000-8000-000000000001"}
{"event":"offline_alert_created","level":"info","timestamp":"2026-01-01T00:00:00Z","request_id":"lab-trace-401","device_id":"00000000-0000-4000-8000-000000000001"}
{"event":"request_completed","level":"info","timestamp":"2026-01-01T00:00:00Z","request_id":"lab-trace-401","method":"PATCH","path":"/devices/{device_id}/status","status_code":200,"duration_ms":5.0}
```

INFO records normal business events and completed requests. WARNING records
handled domain errors; ERROR records unexpected exceptions. Log only
purpose-specific, non-sensitive fields; do not put secrets or personal data
in event names, request IDs, URL paths, or exception messages.

FastAPI generates `/openapi.json` from the routes, response declarations, and
Pydantic model schemas. Swagger UI at `/docs` uses that schema to display the
API and its examples.

## Device filters and demo seed

`GET /devices` accepts optional `status` (`online` or `offline`), `device_type`
(`router`, `switch`, or `server`), `search`, `limit`, and `offset`. Filters
combine with AND; search is a case-insensitive substring match on name or IP
address. Results remain a JSON list, sorted by `device_id` before pagination.
Without limit and offset, all matches are returned. Supplying offset alone
(including `offset=0`) uses `DEFAULT_PAGE_SIZE = 10`, configured in
`app/services/device_service.py`. Limits must be 1-100 and offsets nonnegative;
invalid values return 422.

For example: `/devices?status=offline&device_type=router&search=branch&limit=5&offset=0`.
Request IDs and structured logging work as before.

To insert the 15 Hands-on 5 demo devices into the existing SQLite database,
run from the project root after the app has initialized its tables:

```bash
python -m scripts.seed_devices
```

The script uses the existing `get_session()` commit/rollback lifecycle and
generates UUIDs through the existing device model. It skips any row whose
name or IP already exists, reports inserted/skipped counts after commit, and
never updates or deletes existing records. Repeated runs therefore preserve
existing statuses and alerts, even if a demo device has since changed. Status
is supported on creation, so initially offline seed devices do not generate
transition alerts.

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

Open `http://127.0.0.1:8001/docs`, authenticate as admin, and use **Try it out**:

1. Register a device with `POST /devices`, leaving its status as `online`.
2. Copy the `device_id` from the response. Use it with
   `PATCH /devices/{device_id}/status` and body `{"status": "offline"}`.
3. Send the same PATCH again, then call `GET /alerts`. Only one alert should
   have been created for that transition.

To correlate the transition in the response and server logs, use the new
device's ID in a curl request:

```bash
curl -i -X PATCH 'http://127.0.0.1:8001/devices/DEVICE_ID/status' \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H 'Content-Type: application/json' \
  -H 'X-Request-ID: lab-trace-401' \
  -d '{"status":"offline"}'
```

The response includes `X-Request-ID: lab-trace-401`; search the JSON logs for
that value to find the status change, alert creation, and request completion.
Use a distinct request ID for each request. Repeating the offline update does
not create another alert.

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

## Hands-on 4 completion checklist

Existing APIs, SQLite persistence, summary, probe, and domain errors are
preserved.

- [x] Logging levels and structlog JSON events are configured at startup;
  repeated configuration does not add duplicate handlers.
- [x] Each HTTP request uses one validated or generated `X-Request-ID` in
  application logs and response headers.
- [x] Route and service events share `request_id` through context variables,
  without passing IDs manually.
- [x] Request completion logs include status and duration; handled domain
  failures are traceable.
- [x] Configured top-level sensitive keys are masked. Application logs exclude
  request bodies; tests use fake secrets only. Redaction remains a last-resort
  safety net, not protection for nested structures or sensitive messages.
- [x] Tests use isolated SQLite databases, and all existing and new tests pass.
- [x] The offline-alert workflow can be investigated using one request ID;
  repeating an offline update creates no duplicate alert.

Next capstone: Continue hardening NetPulse without replacing its architecture
or losing persistent data.

## Troubleshooting

- **No JSON output**: Check that structlog is configured at application startup,
  `_render_json` (which invokes `JSONRenderer`) is the last processor, and the
  application logger level is INFO. Uvicorn logs remain plain text.
- **Missing request ID**: Middleware must call `clear_contextvars()` and
  `bind_contextvars()` before `call_next`; the processor chain must include
  `merge_contextvars`.
- **Duplicate log lines**: Remove extra logging handlers and avoid printing the
  same event through both standard logging and structlog.
- **Request ID differs between layers**: Generate or accept the ID once in
  middleware, bind it to the request context, and reuse it in routes and
  services rather than generating new IDs there.
- **Tests change `netpulse.db`**: Override the same `get_session` dependency
  used by the routes. TestClient tests must use a temporary SQLite database,
  never the live database; clear overrides during teardown.
- **Unexpected secret appears**: Remove request-body logging and check that
  redaction runs before JSON rendering. It masks only explicitly configured
  top-level keys, not nested values or secrets in messages.
- **PowerShell command fails**: Use the `Invoke-WebRequest` example in
  [Before you begin](#before-you-begin) and read
  `$r.Headers["X-Request-ID"]`. Use `/docs` for normal request bodies.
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
