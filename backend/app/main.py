"""Oculatch FastAPI Application Entrypoint."""

from __future__ import annotations

import json
import time
import uuid
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import Response

from app.config import Settings, get_settings
from app.db import init_db
from app.errors import (
    OculatchError,
    PrivacyViolationError,
    build_error_response,
    http_exception_handler,
    oculatch_error_handler,
    unhandled_exception_handler,
    validation_error_handler,
)
from app.logging_config import configure_logging
from app.routers import (
    adaptation,
    calibration,
    evaluation,
    exports,
    health,
    language,
    lexicon,
    protocols,
    reliability,
    replay,
    sync,
)
from app.services.privacy_guard import inspect_raw_payload


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the Oculatch FastAPI application instance."""
    cfg = settings or get_settings()
    logger = configure_logging(cfg.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        init_db(cfg.db_path)
        logger.info("Oculatch backend initialized.")
        yield

    app = FastAPI(
        title="Oculatch Backend API",
        version=cfg.app_version,
        description=(
            "Oculatch — Interruption-safe single-gesture AAC backend providing anonymous evaluation, "
            "statistical calibration separability, 3-detector fault-injection replay, reliability monitoring, "
            "offline outbox synchronization, bilingual English/Tamil phrases, and verifiable exports."
        ),
        lifespan=lifespan,
    )
    app.state.settings = cfg

    # CORS configured strictly for agreed frontend origins
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-Oculatch-Admin-Key", "X-Request-ID"],
    )

    @app.middleware("http")
    async def privacy_and_observability_middleware(request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-ID") or f"req_{uuid.uuid4().hex[:12]}"
        request.state.request_id = request_id
        start = time.perf_counter()

        # Active Privacy Firewall on all incoming JSON payloads before route execution
        if request.method in ("POST", "PATCH", "PUT"):
            content_type = request.headers.get("content-type", "")
            if "application/json" in content_type.lower():
                raw_body = await request.body()
                if raw_body:
                    try:
                        parsed = json.loads(raw_body.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        parsed = None
                    if parsed is not None:
                        try:
                            inspect_raw_payload(parsed)
                        except PrivacyViolationError as exc:
                            duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
                            logger.warning(
                                "Request blocked by privacy firewall",
                                extra={
                                    "request_id": request_id,
                                    "method": request.method,
                                    "path": request.url.path,
                                    "status_code": exc.status_code,
                                    "duration_ms": duration_ms,
                                    "error_code": exc.code,
                                },
                            )
                            resp = build_error_response(
                                request, exc.code, exc.message, exc.status_code, exc.details
                            )
                            resp.headers["X-Request-ID"] = request_id
                            return resp

        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "HTTP request completed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response

    # Uniform exception handlers
    app.add_exception_handler(OculatchError, oculatch_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)

    # Register all modular routers
    app.include_router(health.router)
    app.include_router(language.router)
    app.include_router(lexicon.router)
    app.include_router(calibration.router)
    app.include_router(protocols.router)
    app.include_router(evaluation.router)
    app.include_router(sync.router)
    app.include_router(reliability.router)
    app.include_router(adaptation.router)
    app.include_router(replay.router)
    app.include_router(exports.router)

    return app


app = create_app()
