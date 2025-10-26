"""FastAPI surface for Harman AI Supreme core."""
from __future__ import annotations

from fastapi import FastAPI

from server.app.main import app as server_app

api = FastAPI(title="Harman AI Supreme Core")
api.mount("/backend", server_app)


@api.get("/healthz", tags=["system"])
def healthcheck() -> dict[str, str]:
    return {"status": "ok"}


__all__ = ["api"]
