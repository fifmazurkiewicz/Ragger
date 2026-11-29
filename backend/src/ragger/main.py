from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="Ragger")


class Health(BaseModel):
    status: Literal["ok"] = "ok"


@app.get("/health", tags=["health"])
def health() -> Health:
    """Process liveness only; external providers are not checked."""
    return Health()
