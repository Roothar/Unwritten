"""Pydantic contracts for pack files (docs/CONTENT_FORMAT.md).

Only rules that can be checked inside one file live here. References between
files and the story graph belong to the validator.
"""
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

FORMAT_VERSION = "1.0"

Id = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,47}$")]
Text = Annotated[str, Field(min_length=1)]
Version = Annotated[str, Field(pattern=r"^\d+\.\d+\.\d+$")]
# A transition target: a scene id, the epilogue or the start of an act.
Target = Annotated[str, Field(pattern=r"^([a-z][a-z0-9_]{0,47}|@epilogue|@act:[a-z][a-z0-9_]{0,47})$")]

Attribute = Literal["MGT", "AGI", "FOC", "CUN", "PRE", "RES"]
Skill = Literal[
    "etiquette", "persuasion", "intimidation", "deception", "perception",
    "stealth", "lore_medicine", "tactics", "bladework", "ranged",
]
Archetype = Literal["swordsman", "spearman", "marksman", "shinobi"]
Rank = Literal["minion", "soldier", "elite", "boss"]
WeaponBase = Literal["katana", "dagger", "spear", "longbow", "musket"]
ArmorBase = Literal["cloth", "leather", "lamellar", "heavy_plate"]
ConsumableBase = Literal["healing_poultice", "smoke_bomb", "blade_venom", "firecracker"]
Terrain = Literal["half_cover", "full_cover", "tall_grass", "smoke"]

HonorDelta = Annotated[int, Field(ge=-25, le=25)]
RepDelta = Annotated[int, Field(ge=-20, le=20)]
SilverDelta = Annotated[int, Field(ge=-100, le=100)]
FlagValue = bool | str
NARRATOR_VOICES = ("narrator_main", "narrator_alt")
RESERVED_IDS = ("narrator", "player")


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    @model_validator(mode="before")
    @classmethod
    def no_nulls_or_empty_lists(cls, data: Any) -> Any:
        if isinstance(data, dict):
            for name, value in data.items():
                if value is None and name != "requires":
                    raise ValueError(f'"{name}" is null. Leave the field out instead')
                if value == []:
                    raise ValueError(f'"{name}" is an empty list. Leave the field out instead')
        return data


def _unique(values: list[str], what: str) -> None:
    seen: set[str] = set()
    for value in values:
        if value in seen:
            raise ValueError(f'duplicate {what} "{value}"')
        seen.add(value)


# --- manifest.json ---

class Requires(Model):
    id: Id
    version: Version


class Manifest(Model):
    format: Literal["unwritten-pack"]
    format_version: Annotated[str, Field(pattern=r"^\d+\.\d+$")]
    kind: Literal["world", "storyline"]
    id: Id
    version: Version
    title: Text
    description: Text
    language: Literal["en"]
    author: Text
    requires: Requires | None = None

    @model_validator(mode="after")
    def check_kind(self) -> Self:
        if self.format_version != FORMAT_VERSION:
            raise ValueError(f'format_version "{self.format_version}" is not supported, use "{FORMAT_VERSION}"')
        if (self.kind == "storyline") != (self.requires is not None):
            raise ValueError('"requires" must name a world for a storyline and be null for a world')
        return self


# --- world_bible.json ---

class Faction(Model):
    id: Id
    name: Text
    description: Text


class WorldBible(Model):
    name: Text
    summary: Text
    tone: list[Text]
    factions: list[Faction]
    facts: list[Text]
    pronunciation_overrides: dict[Text, Text] = {}


# --- voice_cast.json ---

class VoiceRole(Model):
    provider: Literal["kokoro", "piper", "edge"]
    voice_id: Text
    speed: Annotated[float, Field(ge=0.85, le=1.15)]


class VoiceCast(Model):
    roles: dict[Id, VoiceRole]


class WorldVoiceCast(VoiceCast):
    """A world needs both narrators; a storyline only adds roles."""

    @model_validator(mode="after")
    def check_roles(self) -> Self:
        for role in NARRATOR_VOICES:
            if role not in self.roles:
                raise ValueError(f'role "{role}" is required')
        if len(set(self.roles) - set(NARRATOR_VOICES)) > 5:
            raise ValueError("at most 5 roles besides the two narrators")
        return self


# --- entities.json ---

class Npc(Model):
    id: Id
    name: Text
    description: Text
    voice_role: Id
    voice_speed: Annotated[float, Field(ge=0.85, le=1.15)] | None = None
    faction: Id | None = None
    key: bool = False


class Equipment(Model):
    main_weapon: Id | None = None
    offhand_or_ranged: Id | None = None
    armor: Id | None = None
    talisman: Id | None = None
    consumables: Annotated[list[Id], Field(max_length=4)] = []


class Companion(Model):
    id: Id
    name: Text
    description: Text
    voice_role: Id
    traits: Annotated[list[Text], Field(min_length=2, max_length=2)]
    attributes: dict[Attribute, Annotated[int, Field(ge=3, le=8)]]
    skills: dict[Skill, Annotated[int, Field(ge=0, le=3)]]
    trusted_bonus: Skill
    equipment: Equipment

    @model_validator(mode="after")
    def check_points(self) -> Self:
        if len(self.attributes) != 6:
            raise ValueError("attributes must list all of MGT, AGI, FOC, CUN, PRE, RES")
        if (total := sum(self.attributes.values())) != 36:
            raise ValueError(f"attributes sum to {total}, expected 36")
        if (total := sum(self.skills.values())) != 6:
            raise ValueError(f"skills sum to {total}, expected 6")
        return self


class Enemy(Model):
    id: Id
    name: Text
    archetype: Archetype
    rank: Rank
    weapon: WeaponBase
    npc: Id | None = None


class ItemModel(Model):
    id: Id
    name: Text
    description: Text
    value: Annotated[int, Field(ge=0, le=500)] | None = None


class Weapon(ItemModel):
    type: Literal["weapon"]
    base: WeaponBase
    tier: Annotated[int, Field(ge=0, le=3)] = 0


class Armor(ItemModel):
    type: Literal["armor"]
    base: ArmorBase


class Consumable(ItemModel):
    type: Literal["consumable"]
    base: ConsumableBase


class Talisman(ItemModel):
    type: Literal["talisman"]
    bonus_skill: Skill


class PlainItem(ItemModel):
    type: Literal["key", "document"]


Item = Annotated[Weapon | Armor | Consumable | Talisman | PlainItem, Field(discriminator="type")]


class Entities(Model):
    npcs: list[Npc] = []
    companions: list[Companion] = []
    enemies: list[Enemy] = []
    items: list[Item] = []

    @model_validator(mode="after")
    def check_ids(self) -> Self:
        speakers = [entry.id for entry in [*self.npcs, *self.companions]]
        _unique(speakers, "character id")
        for reserved in RESERVED_IDS:
            if reserved in speakers:
                raise ValueError(f'"{reserved}" is a reserved id')
        _unique([entry.id for entry in self.enemies], "enemy id")
        _unique([entry.id for entry in self.items], "item id")
        return self


# --- story.json ---

class Player(Model):
    silver: Annotated[int, Field(ge=0)]
    items: list[Id] = []
    companions: Annotated[list[Id], Field(max_length=2)] = []


class BoolFlag(Model):
    type: Literal["bool"]


class EnumFlag(Model):
    type: Literal["enum"]
    values: Annotated[list[Id], Field(min_length=1)]


class Act(Model):
    id: Id
    title: Text
    summary: Text
    entry_scene: Id | None = None


class Story(Model):
    start_scene: Id
    player: Player
    flags: dict[Id, Annotated[BoolFlag | EnumFlag, Field(discriminator="type")]]
    acts: Annotated[list[Act], Field(min_length=1)]

    @model_validator(mode="after")
    def check_acts(self) -> Self:
        _unique([act.id for act in self.acts], "act id")
        for act in self.acts[1:]:
            if act.entry_scene is None:
                raise ValueError(f'act "{act.id}" needs entry_scene')
        return self


# --- act_*/scenes/*.json ---

class Conditions(Model):
    flags: dict[Id, FlagValue] | None = None
    has_item: Id | None = None
    min_silver: Annotated[int, Field(ge=0)] | None = None
    min_honor: int | None = None
    max_honor: int | None = None
    min_rep: dict[Id, int] | None = None
    max_rep: dict[Id, int] | None = None
    min_approval: dict[Id, int] | None = None
    max_approval: dict[Id, int] | None = None
    in_party: Id | None = None
    min_skill: dict[Skill, int] | None = None
    any_of: list["Conditions"] | None = None


class Effects(Model):
    """State changes without a transition (scene on_enter)."""

    set_flags: dict[Id, FlagValue] = {}
    honor_delta: HonorDelta = 0
    rep_delta: dict[Id, RepDelta] = {}
    approval_delta: dict[Id, RepDelta] = {}
    silver_delta: SilverDelta = 0
    xp: Literal[25, 60, 120] | None = None
    give_items: list[Id] = []
    take_items: list[Id] = []
    add_companion: Id | None = None
    remove_companion: Id | None = None


class Outcome(Effects):
    """Result of a choice: effects plus exactly one transition."""

    next: Target | None = None
    start_combat: Id | None = None
    on_combat_win: Target | None = None
    on_combat_lose: Target | None = None
    on_combat_flee: Target | None = None

    @model_validator(mode="after")
    def check_transition(self) -> Self:
        if (self.next is None) == (self.start_combat is None):
            raise ValueError('needs exactly one transition: "next" or "start_combat"')
        if self.start_combat is not None:
            if self.on_combat_win is None or self.on_combat_lose is None:
                raise ValueError('"start_combat" needs on_combat_win and on_combat_lose')
        elif any((self.on_combat_win, self.on_combat_lose, self.on_combat_flee)):
            raise ValueError("on_combat_* is only allowed with start_combat")
        return self


class Check(Model):
    skill: Skill
    dc: Literal[10, 13, 16, 19]
    attr: Attribute | None = None
    bonus_flag: Id | None = None


class Cost(Model):
    silver: Annotated[int, Field(ge=1)] | None = None
    items: list[Id] = []


class Choice(Model):
    id: Id
    label: Text
    conditions: Conditions | None = None
    cost: Cost | None = None
    once: bool = False
    locked_hint: Text | None = None
    check: Check | None = None
    on_success: Outcome | None = None
    on_fail: Outcome | None = None
    effects: Outcome | None = None

    @model_validator(mode="after")
    def check_shape(self) -> Self:
        if self.check is None:
            if self.effects is None or self.on_success or self.on_fail:
                raise ValueError('a choice without "check" needs "effects" only')
        elif self.effects or self.on_success is None or self.on_fail is None:
            raise ValueError('a choice with "check" needs "on_success" and "on_fail", not "effects"')
        return self


class Segment(Model):
    speaker: Id
    display_text: Text
    tts_text: Text | None = None
    conditions: Conditions | None = None


class Banter(Model):
    companion: Id
    display_text: Text
    tts_text: Text | None = None
    conditions: Conditions | None = None


class Scene(Model):
    id: Id
    location: Text
    background: Id | None = None
    rest: bool = False
    on_enter: Effects | None = None
    segments: Annotated[list[Segment], Field(min_length=1)]
    banter: list[Banter] = []
    choices: Annotated[list[Choice], Field(min_length=1, max_length=5)]

    @model_validator(mode="after")
    def check_choice_ids(self) -> Self:
        _unique([choice.id for choice in self.choices], "choice id")
        return self


class SceneFile(Model):
    scenes: Annotated[list[Scene], Field(min_length=1)]

    @model_validator(mode="after")
    def check_scene_ids(self) -> Self:
        _unique([scene.id for scene in self.scenes], "scene id")
        return self


# --- act_*/encounters.json ---

class Position(Model):
    x: Annotated[int, Field(ge=0)]
    y: Annotated[int, Field(ge=0)]


class TerrainTile(Position):
    type: Terrain


class EnemySpawn(Position):
    enemy: Id


class Rewards(Model):
    xp: Literal[25, 60, 120] | None = None
    items: list[Id] = []


class Encounter(Model):
    id: Id
    mode: Literal["battle", "duel"]
    width: int
    height: int
    background: Id | None = None
    intro: Text
    victory: Text
    defeat: Text
    terrain: list[TerrainTile] = []
    player_spawn: list[Position]
    enemies: list[EnemySpawn]
    rewards: Rewards | None = None

    @model_validator(mode="after")
    def check_mode(self) -> Self:
        size = (self.width, self.height)
        if self.mode == "duel":
            if size != (6, 4):
                raise ValueError("a duel arena is 6x4")
            if len(self.player_spawn) != 1 or len(self.enemies) != 1:
                raise ValueError("a duel has 1 player_spawn and 1 enemy")
            if self.terrain:
                raise ValueError("a duel has no terrain")
        else:
            if size not in ((8, 8), (10, 8)):
                raise ValueError("a battle board is 8x8 or 10x8")
            if len(self.player_spawn) != 3 or not 1 <= len(self.enemies) <= 6:
                raise ValueError("a battle has 3 player_spawn positions and 1 to 6 enemies")
        return self


class EncounterFile(Model):
    encounters: Annotated[list[Encounter], Field(min_length=1)]

    @model_validator(mode="after")
    def check_ids(self) -> Self:
        _unique([encounter.id for encounter in self.encounters], "encounter id")
        return self


# --- epilogues.json ---

class Variant(Model):
    conditions: Conditions | None = None
    display_text: Text
    tts_text: Text | None = None


class Slide(Model):
    id: Id
    background: Id | None = None
    variants: Annotated[list[Variant], Field(min_length=1)]

    @model_validator(mode="after")
    def check_fallback(self) -> Self:
        if self.variants[-1].conditions is not None:
            raise ValueError("the last variant must have no conditions")
        return self


class Epilogues(Model):
    slides: Annotated[list[Slide], Field(min_length=1)]

    @model_validator(mode="after")
    def check_ids(self) -> Self:
        _unique([slide.id for slide in self.slides], "slide id")
        return self


# File name (or pattern) to the model that describes it.
FILE_MODELS: dict[str, type[Model]] = {
    "manifest.json": Manifest,
    "world_bible.json": WorldBible,
    "voice_cast.json": VoiceCast,
    "entities.json": Entities,
    "story.json": Story,
    "epilogues.json": Epilogues,
    "act_N/scenes/<name>.json": SceneFile,
    "act_N/encounters.json": EncounterFile,
}


def json_schemas() -> dict[str, dict]:
    """JSON Schema of every pack file, for models and for other apps that build packs."""
    return {name: model.model_json_schema() for name, model in FILE_MODELS.items()}
