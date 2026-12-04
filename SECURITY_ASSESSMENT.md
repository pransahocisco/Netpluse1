# NetPulse security assessment: Hands-on 9

The following table records the initial assessment before authentication was
implemented; see the verified controls and limitations below.

| Area | Classification | Evidence and limitations |
| --- | --- | --- |
| Authentication | **Confirmed issue** | Device, alert and analytics routes have no authentication dependency. No login or token handling exists. |
| Authorization | **Confirmed issue** | Device registration and status updates are callable without a role or identity check; viewers cannot be distinguished from administrators. |
| Input validation | **Already protected; further review** | Pydantic validates device types, statuses, IPv4 addresses and nonblank names; list pagination is bounded. Review length limits and future authentication validation. |
| SQL queries | **Already protected; further review** | SQLAlchemy expressions and ORM operations bind values instead of constructing SQL from input. Review any future raw SQL and migrations. |
| XSS | **Already protected; further review** | React renders device and alert strings as text; the inspected components do not use unsafe HTML injection. Continue reviewing new rendering paths. |
| Error handling | **Already protected; further review** | The generic exception handler returns a fixed message; domain errors and validation have explicit responses. Review future login validation and sensitive-data exposure. |
| Secrets | **Requires review** | `.env` and the local database are ignored by Git. There is currently no JWT secret or credential flow; future secrets require safe local generation and deployment management. |
| Logging | **Already protected; further review** | Structured logging redacts known sensitive field names and does not log request bodies in the inspected middleware. Verify future auth events, validation errors and nested data do not expose secrets. |
| CORS and browser security | **Requires review** | No CORS middleware or explicit security-header policy is configured. Browser same-origin restrictions are not authentication; configure only required origins and headers. |

Baseline on this workspace: 89 backend tests passed (one Starlette/httpx
deprecation warning); the frontend production build succeeded. The database
contained 21 devices and 4 alerts before adding the independent users table.
The simulated probe is read-only. HTTPS, production configuration and the
deployment environment have not been assessed.

## Controls added and verified

- Argon2 password verification includes dummy work for unknown usernames;
  malformed stored hashes fail authentication. Login failures return generic 401s.
- HS256 JWTs require subject, issued-at and expiry; tokens expire after 30
  minutes. Every protected request looks up the current active user and role.
- Authenticated admins and viewers can read devices, alerts, analytics and the
  simulated probe. Only admins can register devices or change status. Health,
  login and local docs remain public. Invalid tokens return 401 with a Bearer
  challenge; insufficient permissions return 403.
- Login validation responses omit submitted input; the API does not expose
  password hashes. Request logging does not log request bodies or tokens.
- Explicit local CORS origins, required methods/headers, nosniff, DENY and
  strict-origin-when-cross-origin are covered by isolated tests. React renders
  text normally and keeps session data in memory only.
- Local `.env`, databases and backups are ignored. A local initialization command
  creates a random signing secret without hardcoding one; existing keys are
  preserved. SQLAlchemy uses parameterized expressions.

Tests exercise login, expired/tampered tokens, role changes, inactive/deleted
users, admin writes, viewer denial, validation, headers and seed idempotency
against temporary databases. Browser role checks require locally configured
demo accounts. This is a local HTTP learning project, not production security:
HTTPS, deployment secret management, MFA, token revocation, refresh tokens,
password reset and production rate limiting remain necessary or unavailable.
