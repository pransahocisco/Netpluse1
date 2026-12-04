from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
import re
import time
import traceback
from uuid import uuid4

import structlog
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from structlog.contextvars import bind_contextvars, clear_contextvars

from app.db import models
from app.config import CORS_ORIGINS, jwt_secret_key
from app.db.database import Base, engine
from app.logging_config import configure_logging
from app.routes.analytics import router as analytics_router
from app.routes.auth import router as auth_router
from app.routes.devices import router as devices_router
from app.services.device_service import DeviceAlreadyExistsError, DeviceError, DeviceNotFoundError

logger = structlog.get_logger(__name__)


def log_device_error(exc: DeviceError) -> None:
    fields = {"error_type": type(exc).__name__}
    if exc.device_id is not None:
        fields["device_id"] = str(exc.device_id)
    logger.warning("device_request_failed", **fields)


async def request_id_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    clear_contextvars()
    started = time.perf_counter()
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    try:
        supplied_id = request.headers.get("X-Request-ID", "")
        request_id = (
            supplied_id
            if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", supplied_id)
            else uuid4().hex
        )
        request.state.request_id = request_id
        bind_contextvars(request_id=request_id)
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    except Exception as exc:
        frames = [
            {
                "file": Path(frame.f_code.co_filename).name,
                "line": line,
                "function": frame.f_code.co_name,
            }
            for frame, line in traceback.walk_tb(exc.__traceback__)
        ]
        logger.exception("request_failed", error_type=type(exc).__name__, stack_trace=frames)
        raise
    finally:
        try:
            route = request.scope.get("route")
            logger.info(
                "request_completed",
                method=request.method,
                path=getattr(route, "path", request.scope["path"]),
                status_code=status_code,
                duration_ms=(time.perf_counter() - started) * 1000,
            )
        finally:
            clear_contextvars()


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging()
        jwt_secret_key()
        Base.metadata.create_all(bind=engine)
        yield

    app = FastAPI(title="Device API", lifespan=lifespan)
    app.middleware("http")(request_id_middleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(CORS_ORIGINS),
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {"loc": error["loc"], "msg": error["msg"], "type": error["type"]}
            for error in exc.errors()
        ]
        return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content={"detail": errors})

    # Starlette generates unhandled-error responses outside the HTTP middleware.
    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> PlainTextResponse:
        return PlainTextResponse(
            "Internal Server Error",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            headers={
                "X-Request-ID": request.state.request_id,
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "strict-origin-when-cross-origin",
            },
        )

    @app.exception_handler(DeviceAlreadyExistsError)
    async def device_already_exists_handler(
        request: Request, exc: DeviceAlreadyExistsError
    ) -> JSONResponse:
        log_device_error(exc)
        return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": str(exc)})

    @app.exception_handler(DeviceNotFoundError)
    async def device_not_found_handler(
        request: Request, exc: DeviceNotFoundError
    ) -> JSONResponse:
        log_device_error(exc)
        return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(exc)})

    app.include_router(devices_router)
    app.include_router(analytics_router)
    app.include_router(auth_router)
    return app


app = create_app()
