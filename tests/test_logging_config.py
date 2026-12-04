import json
import subprocess
import sys


def test_json_logs_redact_exact_sensitive_fields() -> None:
    code = """
import structlog
from structlog.contextvars import bind_contextvars
from app.logging_config import configure_logging

configure_logging()
bind_contextvars(AuThOrIzAtIoN="fake-authorization")
structlog.get_logger("app.test").bind(Secret="fake-secret").info(
    "redaction_demo",
    token="DEMO-DO-NOT-USE",
    PASSWORD="fake-password",
    Api_Key="fake-api-key",
    device_id="RTR-TEST",
    token_count=3,
    secret_suffix="safe",
)
"""
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )

    assert "DEMO-DO-NOT-USE" not in result.stdout + result.stderr
    assert result.stdout == ""
    lines = result.stderr.splitlines()
    assert len(lines) == 1
    event = json.loads(lines[0])
    assert event["event"] == "redaction_demo"
    assert event["device_id"] == "RTR-TEST"
    assert event["token_count"] == 3
    assert event["secret_suffix"] == "safe"
    for key in ("token", "PASSWORD", "Api_Key", "AuThOrIzAtIoN", "Secret"):
        assert event[key] == "***"
