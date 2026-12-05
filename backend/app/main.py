"""FastAPI application entrypoint for NepoLink."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import CORS_ORIGINS, SEED
from app.routers import accounts, feed, honeypot, inspector, jobs, messages, profiles
from app.state import WorldState


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Ensure deterministic WorldState is initialized on application startup."""
    if getattr(application.state, "world_state", None) is None:
        application.state.world_state = WorldState(seed=SEED)
    yield


def create_app() -> FastAPI:
    """Create and configure the NepoLink FastAPI application."""
    application = FastAPI(
        title="NepoLink API",
        version="0.1.0",
        description="There are no scores here. We would never.",
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Eagerly initialize WorldState so non-lifespan callers also see a ready world.
    application.state.world_state = WorldState(seed=SEED)

    @application.get("/health")
    def health() -> dict[str, str]:
        """Return service health status."""
        return {"status": "ok"}

    application.include_router(accounts.router)
    application.include_router(feed.router)
    application.include_router(profiles.router)
    application.include_router(jobs.router)
    application.include_router(honeypot.router)
    application.include_router(inspector.router)
    application.include_router(messages.router)

    return application


app = create_app()
