from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse

from ragger.api.ingest import router as ingest_router
from ragger.api.ingest import (
    starlette_http_exception_handler,
    validation_exception_handler,
)
from ragger.app_state import build_state
from ragger.logging_safety import install_log_redaction


class Health(BaseModel):
    status: Literal["ok"] = "ok"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    state = build_state()
    restore_logging = install_log_redaction(state.settings)
    state.worker.start()
    app.state.ragger = state
    try:
        yield
    finally:
        restore_logging()
        await state.worker.stop()
        state.store.close()


def create_app() -> FastAPI:
    application = FastAPI(title="Ragger", lifespan=lifespan)
    application.include_router(ingest_router)
    application.add_exception_handler(
        RequestValidationError,
        validation_exception_handler,  # type: ignore[arg-type]
    )
    application.add_exception_handler(HTTPException, _http_exception_handler)  # type: ignore[arg-type]
    application.add_exception_handler(
        StarletteHTTPException,
        starlette_http_exception_handler,  # type: ignore[arg-type]
    )
    return application


def _http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    if isinstance(exc.detail, dict):
        return JSONResponse(status_code=exc.status_code, content=exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": "error", "detail": str(exc.detail)},
    )


app = create_app()


@app.get("/health", tags=["health"])
def health() -> Health:
    """Process liveness only; external providers are not checked."""
    return Health()
