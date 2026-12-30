"""Loading a validated pack from disk."""
import hashlib
from dataclasses import dataclass
from pathlib import Path

from app.engine import schemas
from app.engine.validator import SCENE_PATH, ENCOUNTER_PATH, validate_pack


@dataclass(frozen=True)
class Pack:
    manifest: schemas.Manifest
    world: schemas.WorldBible
    voices: schemas.VoiceCast
    entities: schemas.Entities
    story: schemas.Story
    scenes: dict[str, schemas.Scene]
    encounters: dict[str, schemas.Encounter]
    epilogues: schemas.Epilogues
    hash: str

    @property
    def id(self) -> str:
        return self.manifest.id

    @property
    def version(self) -> str:
        return self.manifest.version


def _read(model, path: Path):
    return model.model_validate_json(path.read_text(encoding="utf-8"))


def load_pack(root: Path) -> Pack:
    """Read a world pack. Raises ValueError with the report if it does not validate."""
    report = validate_pack(root)
    if report.errors:
        raise ValueError(report.render())
    manifest = _read(schemas.Manifest, root / "manifest.json")
    if manifest.kind != "world":
        raise ValueError("storyline packs cannot be played yet")

    digest = hashlib.sha256()
    scenes: dict[str, schemas.Scene] = {}
    encounters: dict[str, schemas.Encounter] = {}
    for path in sorted(root.rglob("*.json")):
        name = path.relative_to(root).as_posix()
        digest.update(name.encode() + b"\0" + path.read_bytes() + b"\0")
        if SCENE_PATH.match(name):
            scenes.update({scene.id: scene for scene in _read(schemas.SceneFile, path).scenes})
        elif ENCOUNTER_PATH.match(name):
            encounters.update({item.id: item for item in _read(schemas.EncounterFile, path).encounters})

    return Pack(
        manifest=manifest,
        world=_read(schemas.WorldBible, root / "world_bible.json"),
        voices=_read(schemas.WorldVoiceCast, root / "voice_cast.json"),
        entities=_read(schemas.Entities, root / "entities.json"),
        story=_read(schemas.Story, root / "story.json"),
        scenes=scenes,
        encounters=encounters,
        epilogues=_read(schemas.Epilogues, root / "epilogues.json"),
        hash=digest.hexdigest(),
    )
