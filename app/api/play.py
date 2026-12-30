"""HTTP actions for playing. All rules live in app/engine."""
import logging
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app import __version__
from app.config import Settings
from app.engine import battles, game, rng, state_manager
from app.engine.packs import Pack, load_pack
from app.services.tts_service import Narrator, Unavailable, spoken_text

log = logging.getLogger(__name__)

# For cast roles that ask for an engine this server does not run (Piper).
FALLBACK_VOICE = "bm_daniel"


class NewGame(BaseModel):
    pack_id: str
    name: str
    attributes: dict[str, int]
    skills: dict[str, int]


class Choose(BaseModel):
    turn: int
    choice_id: str


class Combat(BaseModel):
    turn: int
    type: str
    target: str | None = None
    x: int | None = None
    y: int | None = None
    stance: str | None = None
    item: str | None = None


def _version_key(pack: Pack) -> tuple[int, ...]:
    return tuple(int(part) for part in pack.version.split("."))


def find_packs(settings: Settings) -> dict[tuple[str, str], Pack]:
    """Packs shipped with the image plus those installed under DATA_DIR."""
    installed = settings.data_dir / "content" / "campaigns"
    folders: list[Path] = []
    for root in (settings.bundled_packs, installed):
        if root.is_dir():
            for manifest in [*root.glob("*/manifest.json"), *root.glob("*/*/manifest.json")]:
                folders.append(manifest.parent)
    packs = {}
    for folder in folders:
        try:
            pack = load_pack(folder)
        except (ValueError, OSError) as error:
            log.warning("Skipping pack %s:\n%s", folder, error)
            continue
        packs[(pack.id, pack.version)] = pack
    return packs


def router(settings: Settings) -> APIRouter:
    api = APIRouter(prefix="/api")
    narrator = Narrator(settings.tts_model_dir, settings.data_dir / "audio_cache", settings.audio_format)

    def answer(save_id: int, pack: Pack, state: dict) -> dict:
        return {"id": save_id, **game.view(pack, state)}

    def open_save(save_id: int) -> tuple[dict, Pack]:
        save = state_manager.load_save(settings.db_path, save_id)
        if save is None:
            raise HTTPException(404, "No such save.")
        pack = find_packs(settings).get((save["pack_id"], save["pack_version"]))
        if pack is None:
            raise HTTPException(409, "The campaign for this save is not installed.")
        state = save["state"]
        if state["scene"] != game.EPILOGUE and state["scene"] not in pack.scenes:
            raise HTTPException(409, "The campaign changed and this save no longer fits it.")
        if state["combat"]:
            battles.start(pack, state, save["rng_seed"])  # saves from before combat existed
        return save, pack

    def act(save_id: int, turn: int, action, *values, **options) -> dict:
        save, pack = open_save(save_id)
        state = save["state"]
        if state["turn"] != turn:
            raise HTTPException(409, "This page is out of date. Reload it.")
        try:
            action(pack, state, save["rng_seed"], *values, **options)
        except game.ActionError as error:
            raise HTTPException(400, str(error)) from error
        if not state_manager.update_save(settings.db_path, save_id, turn, state):
            raise HTTPException(409, "This page is out of date. Reload it.")
        return answer(save_id, pack, state)

    @api.get("/packs")
    def packs() -> list[dict]:
        newest = {}
        for pack in sorted(find_packs(settings).values(), key=_version_key):
            newest[pack.id] = {
                "id": pack.id, "version": pack.version,
                "title": pack.manifest.title, "description": pack.manifest.description,
            }
        return list(newest.values())

    @api.get("/saves")
    def saves() -> list[dict]:
        return state_manager.list_saves(settings.db_path)

    @api.post("/games")
    def start(request: NewGame) -> dict:
        matching = [p for p in find_packs(settings).values() if p.id == request.pack_id]
        if not matching:
            raise HTTPException(404, "No such campaign.")
        pack = max(matching, key=_version_key)
        seed = rng.new_seed()
        try:
            state = game.new_game(pack, seed, request.name, request.attributes, request.skills)
        except game.ActionError as error:
            raise HTTPException(400, str(error)) from error
        save_id = state_manager.create_save(
            settings.db_path, state["player"]["name"], __version__,
            pack.id, pack.version, pack.hash, seed, state,
        )
        return answer(save_id, pack, state)

    @api.get("/games/{save_id}")
    def load(save_id: int) -> dict:
        save, pack = open_save(save_id)
        return answer(save_id, pack, save["state"])

    @api.get("/games/{save_id}/audio/{line}")
    def audio(save_id: int, line: int, turn: int) -> FileResponse:
        """One narrated line of the current state. Only the game's own text can be asked for."""
        save, pack = open_save(save_id)
        if save["state"]["turn"] != turn:
            raise HTTPException(409, "This page is out of date. Reload it.")
        lines = game.narration(pack, save["state"])
        if not 0 <= line < len(lines):
            raise HTTPException(404, "No such line.")
        spoken, role_id, speed = lines[line]
        role = pack.voices.roles.get(role_id) or pack.voices.roles["narrator_main"]
        voice = role.voice_id if role.provider == "kokoro" else FALLBACK_VOICE
        text = spoken_text(spoken, pack.world.pronunciation_overrides)
        try:
            path = narrator.speak(pack.id, voice, speed or role.speed, text)
        except Unavailable as error:
            raise HTTPException(503, str(error)) from error
        return FileResponse(path, media_type=narrator.media_type, headers={"Cache-Control": "no-cache"})

    @api.get("/narrator")
    def narrator_status() -> dict[str, bool]:
        return {"available": narrator.available}

    @api.post("/games/{save_id}/choose")
    def choose(save_id: int, request: Choose) -> dict:
        return act(save_id, request.turn, game.choose, request.choice_id)

    @api.post("/games/{save_id}/combat")
    def combat(save_id: int, request: Combat) -> dict:
        tile = None if request.x is None or request.y is None else (request.x, request.y)
        return act(save_id, request.turn, game.fight, request.type,
                   target=request.target, tile=tile, stance=request.stance,
                   item=request.item)

    return api
