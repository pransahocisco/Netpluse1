import logging

import structlog
from structlog.typing import EventDict, ProcessorReturnValue, WrappedLogger

_json_renderer = structlog.processors.JSONRenderer()
_sensitive_fields = frozenset({"password", "token", "api_key", "authorization", "secret"})


def _redact_sensitive_fields(
    logger: WrappedLogger, method_name: str, event_dict: EventDict
) -> EventDict:
    for key in event_dict:
        if key.lower() in _sensitive_fields:
            event_dict[key] = "***"
    return event_dict


def _render_json(
    logger: WrappedLogger, method_name: str, event_dict: EventDict
) -> ProcessorReturnValue:
    if method_name == "exception":
        # Prevent stdlib logging from appending the unsanitized exception traceback.
        event_dict.pop("exc_info", None)
        return (_json_renderer(logger, method_name, event_dict),), {"exc_info": False}
    return _json_renderer(logger, method_name, event_dict)


def configure_logging() -> None:
    logger = logging.getLogger("app")
    if logger.level == logging.NOTSET:
        logger.setLevel(logging.INFO)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
    logger.propagate = False

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.stdlib.filter_by_level,
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _redact_sensitive_fields,
            _render_json,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=False,
    )
