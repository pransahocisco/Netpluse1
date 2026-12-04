from datetime import timezone

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.db.models import UserRow
from app.schemas import LoginRequest, TokenResponse, UserResponse


def test_username_unique_and_role_constrained(sqlite_engine: Engine) -> None:
    with Session(sqlite_engine) as session:
        session.add(UserRow(username="operator", hashed_password="hash", role="admin"))
        session.commit()
        session.add(UserRow(username="operator", hashed_password="hash", role="viewer"))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
        session.add(UserRow(username="other", hashed_password="hash", role="owner"))
        with pytest.raises(IntegrityError):
            session.commit()


def test_user_response_excludes_hash_and_restores_utc(sqlite_engine: Engine) -> None:
    with Session(sqlite_engine) as session:
        user = UserRow(username="operator", hashed_password="private-hash", role="viewer")
        session.add(user)
        session.commit()
        session.refresh(user)
        response = UserResponse.model_validate(user)
        assert response.is_active is True
        assert response.created_at.utcoffset() == timezone.utc.utcoffset(None)
        assert "hashed_password" not in response.model_dump()
        assert "private-hash" not in response.model_dump_json()


def test_login_secret_and_token_schema() -> None:
    request = LoginRequest(username="operator", password="private-password")
    assert "private-password" not in repr(request)
    assert TokenResponse(access_token="example").token_type == "bearer"
    with pytest.raises(ValidationError):
        LoginRequest(username="", password="private-password")
