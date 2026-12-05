"""FastAPI application entrypoint for NepoLink."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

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

    # Serve built React SPA when packaged for single-container deployment (e.g., Cloud Run).
    static_dir = Path(__file__).resolve().parent.parent / "static"
    index_html = static_dir / "index.html"
    if index_html.is_file():
        assets_dir = static_dir / "assets"
        if assets_dir.is_dir():
            application.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

        @application.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str) -> FileResponse:
            if full_path.startswith("api/") or full_path == "api":
                raise HTTPException(status_code=404, detail="Not found")
            candidate = (static_dir / full_path).resolve()
            if (
                full_path
                and candidate.is_file()
                and static_dir.resolve() in candidate.parents
            ):
                return FileResponse(candidate)
            return FileResponse(index_html)

    return application


app = create_app()
