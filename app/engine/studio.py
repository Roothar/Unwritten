"""Campaign Studio: what a language model is asked for and what is accepted back.

The model writes pack files. Every answer goes through the same validator as an
imported pack, and the dialogue pass may change words only. No story lives here.
"""
import json
import re
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.engine import presets, schemas, validator

STAGES = ("world", "graph", "dialogue", "done")
SCENES_PER_BATCH = 4
WORLD_PARTS = ("world_bible.json", "voice_cast.json", "entities.json")
STORY_PARTS = ("story.json", "epilogues.json")
ACT_PATH = re.compile(r"^act_[0-2]/(scenes/[a-z0-9_]{1,40}|encounters)\.json$")

Line = Annotated[str, Field(min_length=1, max_length=2000)]


class Brief(BaseModel):
    """The form the player fills in."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: Literal["world", "storyline"] = "world"
    world_id: schemas.Id | None = None
    title: Annotated[str, Field(min_length=1, max_length=60)]
    setting: Annotated[str, Field(max_length=2000)] = ""
    tone: Annotated[str, Field(max_length=500)] = ""
    conflict: Line
    notes: Annotated[str, Field(max_length=4000)] = ""
    acts: Annotated[int, Field(ge=1, le=3)] = 1
    scenes_per_act: Annotated[int, Field(ge=5, le=20)] = 10
    factions: Annotated[int, Field(ge=3, le=4)] = 3
    companions: Annotated[int, Field(ge=0, le=2)] = 2
    difficulty: Literal["easy", "normal", "hard"] = "normal"


class AnswerError(ValueError):
    """The model's answer cannot be used. The message goes back to the model."""


def first_stage(brief: Brief) -> str:
    """A storyline takes its world as it is, so it starts with the story graph."""
    return "graph" if brief.kind == "storyline" else "world"


# --- reading answers ---

def _clean(value: Any) -> Any:
    """Models like to write null and [] for "nothing"; the format leaves such fields out."""
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items() if v is not None and v != []}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return value


def read_answer(text: str) -> dict:
    """The JSON object in an answer, with or without a code fence or chatter around it."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise AnswerError("The answer contains no JSON object.")
    try:
        data = json.loads(text[start:end + 1])
    except (ValueError, RecursionError) as error:
        raise AnswerError(f"The answer is not valid JSON (was it cut off?): {error}.") from error
    if not isinstance(data, dict):
        raise AnswerError("The answer must be one JSON object.")
    return _clean(data)


def allowed_file(name: str, stage: str, kind: str) -> bool:
    if stage == "world":
        return name in WORLD_PARTS
    if name in STORY_PARTS or ACT_PATH.match(name):
        return True
    # The graph may need a fix or an addition in the files written before it.
    return name in WORLD_PARTS and (kind == "world" or name != "world_bible.json")


def answer_files(text: str, stage: str, kind: str) -> dict[str, dict]:
    files = read_answer(text).get("files")
    if not isinstance(files, dict) or not files:
        raise AnswerError('The answer must be {"files": {"<file name>": <content>, ...}}.')
    for name, content in files.items():
        if not allowed_file(name, stage, kind):
            raise AnswerError(f'The file "{name}" is not expected in this step.')
        if not isinstance(content, dict):
            raise AnswerError(f'The content of "{name}" must be a JSON object.')
    return files


def _structure(scene: schemas.Scene) -> dict:
    """Everything about a scene except the words the player reads."""
    data = scene.model_dump(exclude={"segments", "banter", "location"})
    for choice in data["choices"]:
        del choice["label"], choice["locked_hint"]
    return data


def answer_scenes(text: str, originals: dict[str, dict]) -> dict[str, dict]:
    """Rewritten scenes for one dialogue batch, checked to differ only in wording."""
    scenes = read_answer(text).get("scenes")
    if not isinstance(scenes, list):
        raise AnswerError('The answer must be {"scenes": [<scene>, ...]}.')
    result = {}
    for data in scenes:
        try:
            scene = schemas.Scene.model_validate_json(json.dumps(data))
        except ValidationError as error:
            first = error.errors()[0]
            where = ".".join(str(part) for part in first["loc"])
            name = data.get("id") if isinstance(data, dict) else None
            raise AnswerError(f"Scene {name}, {where}: {first['msg']}.") from error
        if scene.id not in originals:
            raise AnswerError(f'Scene "{scene.id}" was not asked for.')
        if _structure(scene) != _structure(schemas.Scene.model_validate_json(json.dumps(originals[scene.id]))):
            raise AnswerError(
                f'Scene "{scene.id}": only location, segments, banter, label and locked_hint may change. '
                "Ids, conditions, checks, costs, effects and transitions must stay exactly as they were."
            )
        result[scene.id] = data
    if missing := sorted(set(originals) - set(result)):
        raise AnswerError(f"These scenes are missing from the answer: {', '.join(missing)}.")
    return result


# --- checking ---

def voice_issues(folder: Path) -> list[validator.Issue]:
    """Generated casts must use voices this server has."""
    path = folder / "voice_cast.json"
    if not path.is_file():
        return []
    cast, _ = validator.validate_file(path, path.name, schemas.VoiceCast)
    if cast is None:
        return []  # the schema error is already in the report
    return [
        validator.Issue("E104", f"voice_cast.json > {name}",
                        f'Use provider "kokoro" and one of: {", ".join(presets.KOKORO_VOICES)}.')
        for name, role in cast.roles.items()
        if role.provider != "kokoro" or role.voice_id not in presets.KOKORO_VOICES
    ]


def check(folder: Path, stage: str, kind: str, world: Path | None) -> validator.Report:
    """The validator report for a draft at a given stage."""
    partial = stage == "world"
    report = validator.validate_pack(folder, partial=partial, world=world)
    if partial:
        # Files of later steps are not missing yet.
        report.issues = [issue for issue in report.issues if issue.code != "W105"]
        report.issues += [
            validator.Issue(validator.E_MISSING_FILE, name, "Required file is missing.")
            for name in WORLD_PARTS if not (folder / name).is_file()
        ]
    report.issues += voice_issues(folder)
    return report


# --- prompts ---

RULES = """You write content files for Unwritten, a self-hosted text cRPG with voiced narration and grid combat.
The author's notes may be in Polish. Write ALL game text in English.

Answer with one JSON object and nothing else.

Content rules the validator enforces:
- Ids match ^[a-z][a-z0-9_]{0,47}$. Use only ids you define or are given. "narrator" and "player" are reserved.
- Leave a field out instead of writing null or an empty list. Never invent a field.
- Numbers for balance are not yours: choose weapon, armor, rank, dc and xp only from the allowed values.
- One segment has one speaker: "narrator", "player", an npc id or a companion id. Spoken lines are in quotation marks.
  A segment has 8 to 60 words. Leave tts_text out unless the voice must say something else.
- A choice has either "effects", or "check" with "on_success" and "on_fail". Each outcome has exactly one transition:
  "next" (a scene id, "@epilogue" or "@act:<act id>"), or "start_combat" with "on_combat_win" and "on_combat_lose".
- Every scene has at least one choice with no conditions, no cost and no "once".
- Every scene is reachable from start_scene and has a way to "@epilogue".
- A repeatable loop must not give xp, silver or reputation again and again: add "once": true.
- Every flag is declared in story.json. A required flag or item must be obtainable somewhere.
- A duel is 6x4, one player_spawn, one enemy, no terrain; a choice starting one needs conditions.min_honor 10 or more
  and may use on_combat_flee. A battle is 8x8 or 10x8 with exactly 3 player_spawn positions and 1 to 6 enemies.
  Positions are inside the board, never share a tile, never start on full_cover, and stay connected.
- Companions: attributes (each 3 to 8) sum to 36, skills (each at most 3) sum to 6, exactly 2 traits.
  Equipment holds ids of items: main_weapon a melee weapon, offhand_or_ranged a weapon, armor an armor.
- world_bible factions are used by rep_delta, min_rep and npc.faction. The last epilogue variant has no conditions.
- Voices: provider "kokoro", roles "narrator_main" (voice_id "%s") and "narrator_alt" are required,
  at most 5 more roles. voice_id is one of: %s.
""" % (presets.NARRATOR_VOICE, ", ".join(presets.KOKORO_VOICES))

DIFFICULTY = {
    "easy": "fights of about 3 minions or soldiers",
    "normal": "fights of about 1 elite and 2 soldiers",
    "hard": "fights of about 1 elite, 2 soldiers and a marksman",
}


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def schema_text(names: list[str]) -> str:
    return "\n".join(f"JSON Schema of {name}:\n{_json(schemas.FILE_MODELS[name].model_json_schema())}" for name in names)


def _brief_text(brief: Brief) -> str:
    lines = [
        f"Title: {brief.title}",
        f"Setting and climate: {brief.setting or 'your choice, matching the world'}",
        f"Tone: {brief.tone or 'restrained and concrete'}",
        f"Main conflict: {brief.conflict}",
        f"Acts: {brief.acts}, about {brief.scenes_per_act} scenes each (folders act_0, act_1, ...)",
        f"Difficulty: {brief.difficulty} ({DIFFICULTY[brief.difficulty]})",
    ]
    if brief.kind == "world":
        lines.append(f"Factions: {brief.factions}. Companions: {brief.companions}.")
    else:
        lines.append(f"New companions allowed: {brief.companions}. The player may have at most 2.")
    if brief.notes:
        lines.append(f"Author's notes: {brief.notes}")
    return "\n".join(lines)


def _files_text(title: str, files: dict[str, dict]) -> str:
    return title + "\n" + "\n".join(f"--- {name}\n{_json(content)}" for name, content in files.items())


def prompt(brief: Brief, stage: str, files: dict[str, dict], world: dict[str, dict],
           batch: dict[str, dict], problems: str) -> tuple[str, str]:
    """(system, user) for the next request. Each one stands alone, so it can be pasted into any chat."""
    parts = [_brief_text(brief)]
    if world:
        parts.append(_files_text(
            "The new story takes place in this existing world. Use its ids, never redefine them:", world))

    if stage == "world":
        names = list(WORLD_PARTS)
        parts.append(
            "STEP 1 of 3: the world. Write world_bible.json, voice_cast.json and entities.json "
            "(characters, companions, enemies, items the story will need)."
        )
    elif stage == "graph":
        names = ["story.json", "epilogues.json", "act_N/scenes/<name>.json", "act_N/encounters.json"]
        if brief.kind == "storyline":
            names += ["entities.json", "voice_cast.json"]
        parts.append(
            "STEP 2 of 3: the story graph. Write story.json, epilogues.json, the scene files (at most 6 scenes "
            "each, act_N/scenes/NN_name.json) and act_N/encounters.json if there are fights. "
            "Give at least 2 or 3 different ways to the end (talk, stealth, fight); none may depend on winning "
            "one specific roll. In this step each scene has one short narrator segment that says what happens; "
            "the full dialogue comes later. Choices, checks, effects and transitions are final now. "
            "Acts after the first need entry_scene."
        )
        if brief.kind == "storyline":
            parts.append("entities.json and voice_cast.json are optional and hold only NEW entries, not the world's.")
    else:
        names = ["act_N/scenes/<name>.json"]
        parts.append(
            "STEP 3 of 3: the words. Rewrite the scenes below with full narration and dialogue (several segments, "
            "8 to 60 words each), better choice labels and, where a companion has something to say, banter. "
            "Do NOT change ids, conditions, checks, costs, effects or transitions."
        )

    if files:
        parts.append(_files_text("Files written so far:", files))
    if stage == "dialogue":
        parts.append("Scenes to rewrite:\n" + _json({"scenes": list(batch.values())}))
        parts.append('Answer with {"scenes": [...]} holding exactly these scenes.')
    else:
        parts.append(
            'Answer with {"files": {"<file name>": <content>, ...}}. '
            "Send each file whole. When fixing errors you may send only the files you change; "
            "send {} as the content of a file to delete it."
        )
    if problems:
        parts.append(f"Your previous answer was not accepted. Fix this:\n{problems}")
    return f"{RULES}\n{schema_text(names)}", "\n\n".join(parts)
