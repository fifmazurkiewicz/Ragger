import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel
from qdrant_client import AsyncQdrantClient

from ragger.config import Settings
from ragger.qdrant import QdrantIndex


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    client = AsyncQdrantClient(
        url=str(Settings().qdrant_url), timeout=2, check_compatibility=False
    )
    index = QdrantIndex(client)
    app.state.index = index
    app.state.index_ready = False
    try:
        try:
            await index.provision()
            app.state.index_ready = True
        except Exception:
            # Technical code only: SDK exceptions may contain private URLs/payloads.
            logging.getLogger(__name__).warning("index_unavailable")
        yield
    finally:
        await client.close()


app = FastAPI(title="Ragger", lifespan=lifespan)


class Health(BaseModel):
    status: Literal["ok"] = "ok"


@app.get("/health", tags=["health"])
def health() -> Health:
    """Process liveness only; external providers are not checked."""
    return Health()
