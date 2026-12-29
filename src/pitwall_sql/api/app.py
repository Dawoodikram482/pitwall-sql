"""FastAPI application factory: ``GET /health`` and ``POST /ask``."""

from __future__ import annotations

import hmac
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from pitwall_sql import __version__
from pitwall_sql.adapters import writers as writer_adapters
from pitwall_sql.adapters.clock import SystemClock
from pitwall_sql.adapters.database import ReadOnlyDatabase
from pitwall_sql.domain.ask import AskAnswer, AskFailure, AskRequest
from pitwall_sql.domain.health import HealthStatus
from pitwall_sql.services.ask import AskService, InvalidQuestionError, NoAnswerError
from pitwall_sql.services.health import HealthService
from pitwall_sql.settings import Settings

log = logging.getLogger("pitwall_sql.ask")


def build_ask_service(settings: Settings) -> AskService:
    """The backend chain and the read-only database the settings describe."""
    database = ReadOnlyDatabase(
        settings.database_url,
        timeout_ms=settings.statement_timeout_ms,
        max_rows=settings.max_rows,
        require_read_only_login=settings.require_read_only_login,
    )
    return AskService(writer_adapters.build(settings), database)


def create_app(
    health_service: HealthService | None = None,
    ask_service: AskService | None = None,
    settings: Settings | None = None,
) -> FastAPI:
    """Build the FastAPI app.

    Args:
        health_service: Service behind ``GET /health``. Tests pass one with a fake clock;
            by default it uses the system clock and the package version.
        ask_service: Service behind ``POST /ask``; built from ``settings`` when omitted.
        settings: Read from the environment when omitted.
    """
    settings = settings or Settings.from_env()
    health = health_service or HealthService(SystemClock(), __version__)
    ask = ask_service or build_ask_service(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        log.info("ask backends, in order: %s", ", ".join(ask.backends) or "none")
        yield

    app = FastAPI(title="pitwall-sql", version=__version__, lifespan=lifespan)

    def authorised(authorization: Annotated[str | None, Header()] = None) -> None:
        if not settings.api_token:
            return
        expected = f"Bearer {settings.api_token}"
        if authorization is None or not hmac.compare_digest(authorization, expected):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing or wrong bearer token")

    @app.get("/health", tags=["ops"])
    def health_check() -> HealthStatus:
        """Report that the service is up, with its version and uptime."""
        return health.check()

    @app.post(
        "/ask",
        tags=["ask"],
        response_model=AskAnswer,
        dependencies=[Depends(authorised)],
        responses={
            400: {"description": "The question cannot be sent to a model"},
            401: {"description": "Missing or wrong bearer token"},
            422: {"model": AskFailure, "description": "No backend wrote a safe query that ran"},
            503: {"model": AskFailure, "description": "No backend, or the database, can be reached"},
        },
    )
    async def ask_question(request: AskRequest) -> AskAnswer | JSONResponse:
        """Answer a question about the Pit Wall data with one read-only SQL query."""
        try:
            answer = await run_in_threadpool(ask.ask, request.question)
        except InvalidQuestionError as error:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error
        except NoAnswerError as error:
            code = status.HTTP_503_SERVICE_UNAVAILABLE if error.unavailable else 422
            log.info(
                "no answer: %s (%s)", error, ", ".join(f"{a.backend}={a.outcome}" for a in error.attempts)
            )
            failure = AskFailure(detail=str(error), attempts=error.attempts)
            return JSONResponse(failure.model_dump(mode="json"), status_code=code)
        log.info(
            "answered by %s in %.0f ms (%s)",
            answer.backend,
            answer.latency_ms,
            ", ".join(f"{a.backend}={a.outcome}" for a in answer.attempts),
        )
        return answer

    return app
