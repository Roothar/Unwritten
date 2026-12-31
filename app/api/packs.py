"""HTTP actions for campaign packs. The work is in app/services/pack_service.py."""
import tempfile
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from app.config import Settings
from app.engine import state_manager
from app.services import pack_service

# A browser cannot send this type to another site without permission, so a web
# page elsewhere cannot push a pack into a server on the home network.
UPLOAD_TYPE = "application/octet-stream"


def router(settings: Settings) -> APIRouter:
    api = APIRouter(prefix="/api/library")

    def entry(pack_id: str, version: str) -> pack_service.Found:
        found = pack_service.find(settings).get((pack_id, version))
        if found is None:
            raise HTTPException(404, "No such pack.")
        return found

    async def receive(request: Request, action) -> dict:
        """Save the uploaded archive to a temporary file and hand it to `action`."""
        if request.headers.get("content-type") != UPLOAD_TYPE:
            raise HTTPException(415, f"Send the pack as {UPLOAD_TYPE}.")
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".upload-", dir=settings.data_dir) as temporary:
            archive = Path(temporary) / "pack.zip"
            size = 0
            with archive.open("wb") as output:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > pack_service.MAX_ARCHIVE_BYTES:
                        raise HTTPException(413, "The pack is larger than 200 MB.")
                    output.write(chunk)
            try:
                return await run_in_threadpool(action, settings, archive)
            except pack_service.PackError as error:
                detail = {"message": str(error), "report": error.report}
                raise HTTPException(400, detail) from error

    @api.get("")
    def library() -> list[dict]:
        saves = state_manager.list_saves(settings.db_path)
        rows = [
            {
                "id": pack_id, "version": version, "title": found.pack.manifest.title,
                "bundled": found.bundled, "kind": found.pack.manifest.kind,
                "saves": sum(s["pack_id"] == pack_id and s["pack_version"] == version for s in saves),
            }
            for (pack_id, version), found in pack_service.find(settings).items()
        ]
        return sorted(rows, key=lambda r: (r["title"], pack_service.version_key(r["version"])))

    @api.post("/check")
    async def check(request: Request) -> dict:
        return await receive(request, pack_service.inspect)

    @api.post("/import")
    async def install(request: Request) -> dict:
        return await receive(request, pack_service.install)

    @api.get("/{pack_id}/{version}/export")
    def export(pack_id: str, version: str) -> FileResponse:
        found = entry(pack_id, version)
        handle = tempfile.NamedTemporaryFile(prefix="export-", suffix=pack_service.SUFFIX, delete=False)
        handle.close()
        target = Path(handle.name)
        pack_service.export(found.folder, target)
        return FileResponse(
            target, media_type="application/zip",
            filename=f"{pack_id}-{version}{pack_service.SUFFIX}",
            background=BackgroundTask(target.unlink, missing_ok=True),
        )

    @api.delete("/{pack_id}/{version}")
    def delete(pack_id: str, version: str) -> dict[str, bool]:
        try:
            pack_service.remove(settings, entry(pack_id, version))
        except pack_service.PackError as error:
            raise HTTPException(400, str(error)) from error
        return {"removed": True}

    return api
