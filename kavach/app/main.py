"""Entry point: `uvicorn app.main:app --reload` from inside kavach/.

This file only wires routers together. Endpoints live in app/routers,
business logic in app/services, data shapes in app/schemas.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import __version__
from app.routers import health, v1
from app.services import background


@asynccontextmanager
async def lifespan(app: FastAPI):
    # The job worker runs inside this process, on its own thread (ADR 0001:
    # one deployable). It starts with the server and stops with it.
    background.worker.start()
    try:
        yield
    finally:
        background.worker.stop()


def create_app() -> FastAPI:
    app = FastAPI(title="KAVACH API", version=__version__, lifespan=lifespan)
    app.include_router(health.router)  # /health, unversioned
    app.include_router(v1.router, prefix="/v1")  # versioned business endpoints
    return app


app = create_app()
