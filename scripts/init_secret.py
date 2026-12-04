import os
import secrets

from dotenv import dotenv_values

from app.config import ENV_FILE


def main() -> None:
    existing = os.environ.get("JWT_SECRET_KEY") or dotenv_values(ENV_FILE).get("JWT_SECRET_KEY")
    if existing:
        if len(existing.encode("utf-8")) < 32:
            raise SystemExit("Existing JWT_SECRET_KEY is too short; configure a strong key.")
        print("JWT signing key already configured; unchanged.")
        return
    fd = os.open(ENV_FILE, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as file:
        file.write(f"\nJWT_SECRET_KEY={secrets.token_urlsafe(48)}\n")
    print("Created a local JWT signing key in .env.")


if __name__ == "__main__":
    main()
