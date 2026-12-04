from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.config import JWT_ALGORITHM, jwt_secret_key
from app.db.models import UserRow
from app.security import create_access_token, hash_password, verify_password


@pytest.fixture
def auth_client(isolated_app: Callable[[Engine], FastAPI], sqlite_engine: Engine) -> TestClient:
    app = isolated_app(sqlite_engine)
    del app.dependency_overrides[get_current_user]
    with Session(sqlite_engine) as session:
        session.add_all([
            UserRow(username="admin", hashed_password=hash_password("test-admin-password"), role="admin"),
            UserRow(username="viewer", hashed_password=hash_password("test-viewer-password"), role="viewer"),
            UserRow(username="inactive", hashed_password=hash_password("test-inactive-password"),
                    role="viewer", is_active=False),
            UserRow(username="broken", hashed_password="invalid-argon-hash", role="viewer"),
        ])
        session.commit()
    return TestClient(app)


def login(client: TestClient, username: str, password: str) -> str:
    response = client.post("/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200
    return response.json()["access_token"]


def test_login_profile_and_invalid_credentials(auth_client: TestClient) -> None:
    token = login(auth_client, "admin", "test-admin-password")
    response = auth_client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["role"] == "admin"
    assert set(response.json()) == {"id", "username", "role", "is_active", "created_at"}
    for username, password in [
        ("admin", "wrong"), ("missing", "wrong"), ("inactive", "test-inactive-password"),
        ("broken", "wrong"),
    ]:
        response = auth_client.post("/auth/login", json={"username": username, "password": password})
        assert response.status_code == 401
        assert response.json() == {"detail": "Invalid credentials or token"}
        assert response.headers["WWW-Authenticate"] == "Bearer"
    assert not verify_password("wrong", "invalid-argon-hash")


def test_missing_expired_tampered_and_incomplete_tokens(auth_client: TestClient) -> None:
    now = datetime.now(timezone.utc)
    expired = jwt.encode({"sub": "1", "iat": now - timedelta(minutes=60),
                          "exp": now - timedelta(minutes=1)}, jwt_secret_key(), algorithm=JWT_ALGORITHM)
    missing_claim = jwt.encode({"sub": "1", "exp": now + timedelta(minutes=5)},
                               jwt_secret_key(), algorithm=JWT_ALGORITHM)
    bad_subject = jwt.encode({"sub": "9" * 50, "iat": now, "exp": now + timedelta(minutes=5)},
                             jwt_secret_key(), algorithm=JWT_ALGORITHM)
    tokens = [None, "bad.token.value", expired, missing_claim, bad_subject,
              create_access_token(1) + "tampered"]
    for token in tokens:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        response = auth_client.get("/devices", headers=headers)
        assert response.status_code == 401
        assert response.headers["WWW-Authenticate"] == "Bearer"
    assert auth_client.get("/health").status_code == 200
    assert auth_client.get("/docs").status_code == 200


def test_current_user_role_inactive_and_deleted(auth_client: TestClient, sqlite_engine: Engine) -> None:
    token = login(auth_client, "admin", "test-admin-password")
    headers = {"Authorization": f"Bearer {token}"}
    with Session(sqlite_engine) as session:
        user = session.get(UserRow, 1)
        assert user is not None
        user.role = "viewer"
        session.commit()
    assert auth_client.post("/devices", headers=headers, json={}).status_code == 403
    with Session(sqlite_engine) as session:
        user = session.get(UserRow, 1)
        assert user is not None
        user.is_active = False
        session.commit()
    assert auth_client.get("/auth/me", headers=headers).status_code == 401
    with Session(sqlite_engine) as session:
        user = session.get(UserRow, 1)
        assert user is not None
        session.delete(user)
        session.commit()
    assert auth_client.get("/auth/me", headers=headers).status_code == 401


def test_role_route_matrix(auth_client: TestClient) -> None:
    admin = {"Authorization": f"Bearer {login(auth_client, 'admin', 'test-admin-password')}"}
    viewer = {"Authorization": f"Bearer {login(auth_client, 'viewer', 'test-viewer-password')}"}
    payload = {"name": "isolated router", "device_type": "router", "ip_address": "192.0.2.1"}
    assert auth_client.post("/devices", json=payload).status_code == 401
    assert auth_client.post("/devices", headers=viewer, json=payload).status_code == 403
    created = auth_client.post("/devices", headers=admin, json=payload)
    assert created.status_code == 201
    device_id = created.json()["device_id"]
    for path in ("/devices", "/devices/summary", f"/devices/{device_id}",
                 f"/devices/{device_id}/probe", "/alerts", "/analytics/devices"):
        assert auth_client.get(path).status_code == 401
        assert auth_client.get(path, headers=viewer).status_code == 200
    assert auth_client.patch(f"/devices/{device_id}/status", headers=viewer, json={"status": "offline"}).status_code == 403
    assert auth_client.patch(f"/devices/{device_id}/status", headers=admin, json={"status": "offline"}).status_code == 200
    assert auth_client.get(f"/devices/{uuid4()}", headers=admin).status_code == 404


def test_validation_redaction_security_headers_and_cors(auth_client: TestClient) -> None:
    password = "sensitive-test-password"
    response = auth_client.post("/auth/login", json={"password": password})
    assert response.status_code == 422
    assert password not in response.text
    admin = {"Authorization": f"Bearer {login(auth_client, 'admin', 'test-admin-password')}"}
    response = auth_client.post("/devices", headers=admin, json={
        "name": "x" * 101, "device_type": "router", "ip_address": "192.0.2.1",
    })
    assert response.status_code == 422
    for origin in ("http://localhost:5173", "http://127.0.0.1:5173"):
        response = auth_client.options("/devices", headers={
            "Origin": origin, "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        })
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == origin
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-frame-options"] == "DENY"
        assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    response = auth_client.options("/devices", headers={
        "Origin": "http://untrusted.example", "Access-Control-Request-Method": "POST",
    })
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers
