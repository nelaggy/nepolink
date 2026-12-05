"""FastAPI application entrypoint for NepoLink."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import CORS_ORIGINS


def create_app() -> FastAPI:
    """Create and configure the NepoLink FastAPI application."""
    application = FastAPI(
        title="NepoLink API",
        version="0.1.0",
        description="There are no scores here. We would never.",
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/health")
    def health() -> dict[str, str]:
        """Return service health status."""
        return {"status": "ok"}

    return application


app = create_app()
