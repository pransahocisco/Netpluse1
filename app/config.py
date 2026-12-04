import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"
load_dotenv(ENV_FILE)

JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_MINUTES = 30
CORS_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")


def jwt_secret_key() -> str:
    key = os.environ.get("JWT_SECRET_KEY", "")
    if len(key.encode("utf-8")) < 32:
        raise RuntimeError(
            "JWT_SECRET_KEY must contain at least 32 bytes. "
            "Run python -m scripts.init_secret for local development."
        )
    return key
