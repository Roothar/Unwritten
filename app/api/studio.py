"""HTTP actions of Campaign Studio. The work is in app/services/studio_service.py."""
import tempfile
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from app.config import Settings
from app.engine import schemas, studio, validator
from app.services.llm_service import LLM
from app.services.studio_service import Busy, Missing, Studio, StudioError


# Every POST takes a JSON body: a web page elsewhere cannot send one without permission.
class Empty(BaseModel):
    pass


class Answer(BaseModel):
    text: Annotated[str, Field(min_length=1, max_length=2_000_000)]


class FileText(BaseModel):
    name: str
    text: Annotated[str, Field(max_length=validator.MAX_JSON_BYTES)]


def router(settings: Settings) -> APIRouter:
    api = APIRouter(prefix="/api/studio")
    llm = LLM(settings.llm_base_url, settings.llm_model, settings.llm_api_key, settings.llm_timeout)
    workshop = Studio(settings, llm)

    def do(action, *values):
        try:
            return action(*values)
        except Missing as error:
            raise HTTPException(404, str(error)) from error
        except Busy as error:
            raise HTTPException(409, str(error)) from error
        except StudioError as error:
            raise HTTPException(400, str(error)) from error

    @api.get("")
    def overview() -> dict:
        return {"model_server": llm.configured, "model": llm.model,
                "worlds": workshop.worlds(), "drafts": workshop.drafts()}

    @api.get("/schema")
    def pack_schema() -> dict:
        """The pack contract for other apps that build campaigns."""
        return schemas.json_schemas()

    @api.post("/drafts")
    def create(brief: studio.Brief) -> dict:
        return do(workshop.view, do(workshop.create, brief))

    @api.get("/drafts/{draft_id}")
    def view(draft_id: str) -> dict:
        return do(workshop.view, draft_id)

    @api.delete("/drafts/{draft_id}")
    def delete(draft_id: str) -> dict:
        do(workshop.delete, draft_id)
        return {}

    @api.get("/drafts/{draft_id}/prompt")
    def prompt(draft_id: str) -> dict:
        system, user = do(workshop.prompt, draft_id)
        return {"text": f"{system}\n\n{user}"}

    @api.post("/drafts/{draft_id}/answer")
    def answer(draft_id: str, request: Answer) -> dict:
        do(workshop.apply, draft_id, request.text)
        return do(workshop.view, draft_id)

    @api.post("/drafts/{draft_id}/generate")
    def generate(draft_id: str, request: Empty) -> dict:
        do(workshop.start, draft_id)
        return do(workshop.view, draft_id)

    @api.get("/drafts/{draft_id}/file")
    def read_file(draft_id: str, name: str) -> dict:
        return {"text": do(workshop.read_file, draft_id, name)}

    @api.post("/drafts/{draft_id}/file")
    def write_file(draft_id: str, request: FileText) -> dict:
        do(workshop.write_file, draft_id, request.name, request.text)
        return do(workshop.view, draft_id)

    @api.post("/drafts/{draft_id}/install")
    def install(draft_id: str, request: Empty) -> dict:
        return do(workshop.install, draft_id)

    @api.get("/drafts/{draft_id}/export")
    def export(draft_id: str) -> FileResponse:
        folder = tempfile.TemporaryDirectory(prefix="unwritten-export-")
        target = Path(folder.name) / "pack.zip"
        try:
            name = do(workshop.export, draft_id, target)
        except HTTPException:
            folder.cleanup()
            raise
        return FileResponse(target, media_type="application/zip", filename=name,
                            background=BackgroundTask(folder.cleanup))

    return api
