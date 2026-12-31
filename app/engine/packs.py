"""Loading a validated pack from disk."""
import hashlib
from dataclasses import dataclass
from pathlib import Path

from app.engine import schemas
from app.engine.validator import ENCOUNTER_PATH, SCENE_PATH, merge_world, read_docs, validate_pack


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


def load_pack(root: Path, world: Path | None = None) -> Pack:
    """Read a pack; a storyline also needs the folder of its world.

    Raises ValueError with the report if it does not validate.
    """
    report = validate_pack(root, world=world)
    if report.errors:
        raise ValueError(report.render())
    docs = read_docs(root)
    manifest: schemas.Manifest = docs["manifest.json"]
    folders = [root]
    if manifest.kind == "storyline":
        if world is None:
            raise ValueError("a storyline needs its world pack")
        docs, _ = merge_world(read_docs(world), docs)
        folders.append(world)

    digest = hashlib.sha256()
    for folder in folders:
        for path in sorted(folder.rglob("*.json")):
            digest.update(path.relative_to(folder).as_posix().encode() + b"\0" + path.read_bytes() + b"\0")

    scenes: dict[str, schemas.Scene] = {}
    encounters: dict[str, schemas.Encounter] = {}
    for name, doc in docs.items():
        if SCENE_PATH.match(name):
            scenes.update({scene.id: scene for scene in doc.scenes})
        elif ENCOUNTER_PATH.match(name):
            encounters.update({item.id: item for item in doc.encounters})

    return Pack(
        manifest=manifest,
        world=docs["world_bible.json"],
        voices=docs["voice_cast.json"],
        entities=docs["entities.json"],
        story=docs["story.json"],
        scenes=scenes,
        encounters=encounters,
        epilogues=docs["epilogues.json"],
        hash=digest.hexdigest(),
    )
