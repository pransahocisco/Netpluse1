import pytest
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.db.models import UserRow
from app.security import verify_password
from scripts.seed_users import seed_users


def test_seed_idempotency_and_preserves_existing_user(sqlite_engine: Engine) -> None:
    passwords = {"DEMO_ADMIN_PASSWORD": "admin-password-123", "DEMO_VIEWER_PASSWORD": "viewer-password-123"}
    with Session(sqlite_engine) as session:
        assert seed_users(session, passwords) == (2, 0)
        session.commit()
        admin = session.scalar(select(UserRow).where(UserRow.username == "admin"))
        assert admin is not None
        original_hash = admin.hashed_password
        assert verify_password(passwords["DEMO_ADMIN_PASSWORD"], original_hash)
        admin.is_active = False
        session.commit()
        passwords["DEMO_ADMIN_PASSWORD"] = "new-password-123"
        assert seed_users(session, passwords) == (0, 2)
        session.commit()
        assert admin.hashed_password == original_hash
        assert not admin.is_active
        assert [(user.username, user.role) for user in session.scalars(select(UserRow).order_by(UserRow.id))] == [
            ("admin", "admin"), ("viewer", "viewer")
        ]


def test_seed_rejects_missing_or_short_password_before_writing(sqlite_engine: Engine) -> None:
    with Session(sqlite_engine) as session:
        with pytest.raises(ValueError):
            seed_users(session, {"DEMO_ADMIN_PASSWORD": "long-enough-password", "DEMO_VIEWER_PASSWORD": "short"})
        assert session.scalars(select(UserRow)).all() == []
