"""FastAPI entrypoint."""
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api import packs, play, studio
from app.config import Settings, load_settings
from app.engine import schemas, state_manager

STATIC_DIR = Path(__file__).parent / "static"


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        for directory in settings.data_subdirs:
            directory.mkdir(parents=True, exist_ok=True)
        state_manager.migrate(settings.db_path)
        yield

    app = FastAPI(title="Unwritten", version=__version__, lifespan=lifespan)

    @app.get("/api/health")
    def health() -> dict[str, str | int]:
        return {
            "status": "ok",
            "version": __version__,
            "pack_format": schemas.FORMAT_VERSION,
            "db_schema": state_manager.schema_version(settings.db_path),
        }

    app.include_router(play.router(settings))
    app.include_router(packs.router(settings))
    app.include_router(studio.router(settings))
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
    return app


app = create_app()
