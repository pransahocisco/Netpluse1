import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import ENV_FILE
from app.db.database import Base, engine
from app.db.models import UserRow
from app.security import hash_password

DEMO_USERS = (("admin", "admin", "DEMO_ADMIN_PASSWORD"), ("viewer", "viewer", "DEMO_VIEWER_PASSWORD"))


def seed_users(session: Session, passwords: dict[str, str]) -> tuple[int, int]:
    for _, _, env_name in DEMO_USERS:
        if len(passwords.get(env_name, "")) < 12:
            raise ValueError(f"{env_name} must be set to at least 12 characters in {ENV_FILE}.")
    created = existing = 0
    for username, role, env_name in DEMO_USERS:
        if session.scalar(select(UserRow.id).where(UserRow.username == username)) is not None:
            existing += 1
            continue
        session.add(UserRow(username=username, role=role, hashed_password=hash_password(passwords[env_name])))
        created += 1
    session.flush()
    return created, existing


def main() -> None:
    Base.metadata.create_all(bind=engine)
    passwords = {name: os.environ.get(name, "") for _, _, name in DEMO_USERS}
    try:
        with Session(engine) as session, session.begin():
            created, existing = seed_users(session, passwords)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    print(f"Created: {created}; existing: {existing} (existing users unchanged).")


if __name__ == "__main__":
    main()
