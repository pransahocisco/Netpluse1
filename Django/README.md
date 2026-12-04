# NetPulse: Django network inventory

This independent Django project uses its own `db.sqlite3` in this folder. It does not use the earlier NetPulse application or database. It is intended for local development and learning, not production: `DEBUG` is enabled and the fallback secret key is public.

## Setup

From this Django folder, check Python and create a virtual environment:

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py check
```

On Linux/macOS, use `python3 -m venv .venv` and `source .venv/bin/activate` instead. If PowerShell blocks activation, follow your organization's policy for enabling local scripts, or run `.\.venv\Scripts\python.exe` directly in place of `python`.

The local database, virtual environment and `.env` files are ignored by Git. Never commit credentials. For any deployment, configure a private `DJANGO_SECRET_KEY` environment variable and review Django's deployment checklist; the local settings are not production-ready.

## Admin and migrations

Create your own admin account **interactively**; do not share its password:

```text
python manage.py createsuperuser
python manage.py runserver 127.0.0.1:8085
```

Visit <http://127.0.0.1:8085/admin/> and sign in to add, change, search and filter Devices. The dashboard's Add Device button opens the same admin add page after login. Stop the server with Ctrl+C. If 8085 is unavailable, choose another free local port.

After changing models, create and review migrations, then apply them:

```text
python manage.py makemigrations
python manage.py migrate
python manage.py makemigrations --check --dry-run
python manage.py showmigrations devices
python manage.py test
```

## Dashboard and seed data

- <http://127.0.0.1:8085/>: live totals for devices, online, offline and distinct locations.
- <http://127.0.0.1:8085/devices/>: inventory with search, type and status filters.
- <http://127.0.0.1:8085/admin/>: Django Admin CRUD.

The database starts empty. To add the 15 example devices, run:

```text
python manage.py seed_devices
python manage.py seed_devices
```

On a fresh database the first run creates 15 devices and the second creates 0. Expected dashboard totals are **15 total, 11 online, 4 offline, 5 locations**, with 5 devices of each type. The command uses `get_or_create` by device ID and never overwrites existing records; an existing matching ID is counted as existing, even if its values differ. Learner records remain untouched, so actual totals and distributions may differ.

## ORM and MTV

Open `python manage.py shell` and try:

```python
from devices.models import Device
Device.objects.all()
Device.objects.count()
Device.objects.filter(status="Online")
Device.objects.filter(device_type="Router")
Device.objects.filter(location="Chennai")
Device.objects.filter(device_name__icontains="monitoring")
```

The Django ORM translates these queries into SQL executed against this project's SQLite database. `all()` builds a queryset, `count()` counts matching rows, and `filter()` adds SQL conditions; `icontains` is a case-insensitive substring search.

Django follows the MTV flow: browser request → URL → view → model/ORM → SQLite → template → browser response. The views derive the counts and inventory directly from the database, and GET filters do not modify records.

## Evidence checklist

- Sign in to Django Admin and capture Devices with its Add and Change controls.
- On a fresh database after seeding, capture the dashboard with 15 / 11 / 4 / 5 totals.
- Capture inventory search and status/type filter results, and show that Add Device opens the admin add form after login.
- Capture both seed command outputs and a passing `python manage.py test` run.

Automated tests use a separate temporary test database and do not modify learner records.
