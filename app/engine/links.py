"""Cross-file references, the story graph and boards (E2xx-E5xx).

Runs only on a complete world pack whose files all passed the schema checks.
"""
from collections import deque
from collections.abc import Iterator
from pathlib import Path

from app.engine import schemas

EPILOGUE = "@epilogue"
BLOCKING = "full_cover"


def check_links(docs: dict[str, object]) -> list[tuple[str, str, str]]:
    """`docs` maps file name to parsed model. Returns (code, path, message)."""
    issues: list[tuple[str, str, str]] = []

    def add(code: str, path: str, message: str) -> None:
        issues.append((code, path, message))

    world: schemas.WorldBible = docs["world_bible.json"]
    voices: schemas.VoiceCast = docs["voice_cast.json"]
    entities: schemas.Entities = docs["entities.json"]
    story: schemas.Story = docs["story.json"]
    epilogues: schemas.Epilogues = docs["epilogues.json"]

    scenes: dict[str, tuple[str, schemas.Scene]] = {}
    encounters: dict[str, tuple[str, schemas.Encounter]] = {}
    for name, doc in sorted(docs.items()):
        if isinstance(doc, schemas.SceneFile):
            table, entries = scenes, doc.scenes
        elif isinstance(doc, schemas.EncounterFile):
            table, entries = encounters, doc.encounters
        else:
            continue
        for entry in entries:
            if entry.id in table:
                add("E201", f"{name} > {entry.id}", f'Id "{entry.id}" is already used in {table[entry.id][0]}.')
            table[entry.id] = (name, entry)

    factions = {faction.id for faction in world.factions}
    npcs = {npc.id for npc in entities.npcs}
    companions = {companion.id for companion in entities.companions}
    items = {item.id for item in entities.items}
    by_id = {item.id: item for item in entities.items}
    enemies = {enemy.id for enemy in entities.enemies}
    acts = {act.id: act for act in story.acts}

    def need(known, value: str, what: str, path: str, code: str = "E202") -> None:
        if value not in known:
            add(code, path, f'Unknown {what} "{value}".')

    set_flags: set[str] = set()
    read_flags: set[str] = set()
    gained = set(story.player.items)

    def flag(name: str, value: object, path: str) -> None:
        definition = story.flags.get(name)
        if definition is None:
            add("E203", path, f'Flag "{name}" is not declared in story.json.')
        elif isinstance(definition, schemas.BoolFlag):
            if not isinstance(value, bool):
                add("E203", path, f'Flag "{name}" is a bool flag.')
        elif value not in definition.values:
            add("E203", path, f'"{value}" is not a value of flag "{name}".')

    def conditions(cond: schemas.Conditions | None, path: str) -> None:
        if cond is None:
            return
        for name, value in (cond.flags or {}).items():
            flag(name, value, path)
            read_flags.add(name)
        if cond.has_item:
            need(items, cond.has_item, "item", path)
        if cond.in_party:
            need(companions, cond.in_party, "companion", path)
        for table in (cond.min_rep, cond.max_rep):
            for name in table or {}:
                need(factions, name, "faction", path)
        for table in (cond.min_approval, cond.max_approval):
            for name in table or {}:
                need(companions, name, "companion", path)
        for inner in cond.any_of or []:
            conditions(inner, path)

    def effects(change: schemas.Effects | None, path: str) -> None:
        if change is None:
            return
        for name, value in change.set_flags.items():
            flag(name, value, path)
            set_flags.add(name)
        for name in change.rep_delta:
            need(factions, name, "faction", path)
        for name in change.approval_delta:
            need(companions, name, "companion", path)
        for name in [*change.give_items, *change.take_items]:
            need(items, name, "item", path)
        gained.update(change.give_items)
        for name in (change.add_companion, change.remove_companion):
            if name:
                need(companions, name, "companion", path)

    def target(value: str, path: str) -> str | None:
        if value == EPILOGUE:
            return EPILOGUE
        if value.startswith("@act:"):
            act = acts.get(value[5:])
            if act is None or act.entry_scene is None:
                add("E204", path, f'"{value}" needs an act with that id and an entry_scene.')
                return None
            value = act.entry_scene
        if value not in scenes:
            add("E204", path, f'Unknown scene "{value}".')
            return None
        return value

    # --- entities and story ---
    for character in [*entities.npcs, *entities.companions]:
        need(voices.roles, character.voice_role, "voice role", f"entities.json > {character.id}")
    for npc in entities.npcs:
        if npc.faction:
            need(factions, npc.faction, "faction", f"entities.json > {npc.id}")
    for enemy in entities.enemies:
        if enemy.npc:
            need(npcs, enemy.npc, "npc", f"entities.json > {enemy.id}")
    for companion in entities.companions:
        for slot, value in companion.equipment:
            for item in value if isinstance(value, list) else [value] if value else []:
                path = f"entities.json > {companion.id} > equipment.{slot}"
                need(items, item, "item", path)
                if item in by_id and not _fits(slot, by_id[item]):
                    add("E202", path, f'"{item}" cannot be equipped in this slot.')
    for item in story.player.items:
        need(items, item, "item", "story.json > player.items")
    for name in story.player.companions:
        need(companions, name, "companion", "story.json > player.companions")

    # --- encounters ---
    for encounter_id, (name, encounter) in encounters.items():
        path = f"{name} > {encounter_id}"
        for spawn in encounter.enemies:
            need(enemies, spawn.enemy, "enemy", path)
        for item in (encounter.rewards.items if encounter.rewards else []):
            need(items, item, "item", path)
            gained.add(item)
        issues.extend(_board(encounter, path))

    # --- scenes ---
    graph: dict[str, set[str]] = {scene_id: set() for scene_id in scenes}
    gains: list[tuple[str, str, str]] = []  # (scene, target, path) of repeatable rewards
    for scene_id, (name, scene) in scenes.items():
        base = f"{name} > {scene_id}"
        effects(scene.on_enter, f"{base} > on_enter")
        for index, segment in enumerate(scene.segments):
            path = f"{base} > segments[{index}]"
            if segment.speaker not in {"narrator", "player"} | npcs | companions:
                add("E205", path, f'Unknown speaker "{segment.speaker}".')
            conditions(segment.conditions, path)
            words = len(segment.display_text.split())
            if not 8 <= words <= 60:
                add("W101", path, f"{words} words. Expected 8 to 60.")
        for index, banter in enumerate(scene.banter):
            need(companions, banter.companion, "companion", f"{base} > banter[{index}]")
            conditions(banter.conditions, f"{base} > banter[{index}]")

        if all(choice.conditions or choice.cost or choice.once for choice in scene.choices):
            add("E303", base, "No choice is always available.")

        for choice in scene.choices:
            path = f"{base} > {choice.id}"
            conditions(choice.conditions, path)
            if choice.cost:
                for item in choice.cost.items:
                    need(items, item, "item", path)
            if choice.check and choice.check.bonus_flag:
                flag(choice.check.bonus_flag, True, path)
                read_flags.add(choice.check.bonus_flag)
            for key in ("effects", "on_success", "on_fail"):
                outcome: schemas.Outcome | None = getattr(choice, key)
                if outcome is None:
                    continue
                where = f"{path} > {key}"
                effects(outcome, where)
                targets = []
                if outcome.start_combat is None:
                    targets.append(("next", outcome.next))
                else:
                    if outcome.start_combat not in encounters:
                        add("E206", where, f'Unknown encounter "{outcome.start_combat}".')
                    else:
                        duel = encounters[outcome.start_combat][1].mode == "duel"
                        if duel and not (choice.conditions and (choice.conditions.min_honor or 0) >= 10):
                            add("E501", path, "A duel needs conditions.min_honor of at least 10.")
                        if not duel and outcome.on_combat_flee:
                            add("E206", where, "on_combat_flee is only for duels.")
                    targets += [
                        (field, getattr(outcome, field))
                        for field in ("on_combat_win", "on_combat_lose", "on_combat_flee")
                        if getattr(outcome, field)
                    ]
                pays = bool(outcome.xp) or outcome.silver_delta > 0 or any(v > 0 for v in outcome.rep_delta.values())
                for field, value in targets:
                    found = target(value, f"{where}.{field}")
                    if found is None:
                        continue
                    graph[scene_id].add(found)
                    if pays and not choice.once and not choice.cost and found != EPILOGUE:
                        gains.append((scene_id, found, where))

    for slide in epilogues.slides:
        for index, variant in enumerate(slide.variants):
            conditions(variant.conditions, f"epilogues.json > {slide.id} > variants[{index}]")

    # --- graph ---
    start = target(story.start_scene, "story.json > start_scene")
    reachable = _reach(graph, start) if start else set()
    back: dict[str, set[str]] = {}
    for source, targets_of in graph.items():
        for item in targets_of:
            back.setdefault(item, set()).add(source)
    finishing = _reach(back, EPILOGUE)
    for scene_id, (name, _) in scenes.items():
        if start and scene_id not in reachable:
            add("E301", f"{name} > {scene_id}", "This scene cannot be reached from the start.")
        elif scene_id not in finishing:
            add("E302", f"{name} > {scene_id}", "There is no way from this scene to the epilogue.")
    for source, found, where in gains:
        if source in _reach(graph, found):
            add("E306", where, "This reward can be collected again and again in a loop. Add once: true.")

    for path, cond in _all_conditions(scenes, epilogues):
        for name, value in (cond.flags or {}).items():
            if name in story.flags and name not in set_flags and value is not False:
                add("E304", path, f'Flag "{name}" is required here but nothing ever sets it.')
        if cond.has_item in items and cond.has_item not in gained:
            add("E304", path, f'Item "{cond.has_item}" is required here but cannot be obtained.')
    for name in sorted(set_flags & set(story.flags) - read_flags):
        add("W201", f"story.json > flags.{name}", "Set by a scene but never used.")
    return issues


def _fits(slot: str, item) -> bool:
    """The combat engine reads the slot's numbers from the item's type."""
    ranged = ("longbow", "musket")
    if slot == "main_weapon":
        return item.type == "weapon" and item.base not in ranged
    if slot == "offhand_or_ranged":
        return item.type == "weapon"
    if slot == "armor":
        return item.type == "armor"
    if slot == "consumables":
        return item.type == "consumable"
    return item.type == "talisman"


def _all_conditions(scenes, epilogues) -> Iterator[tuple[str, schemas.Conditions]]:
    def walk(path: str, cond: schemas.Conditions | None):
        if cond is None:
            return
        yield path, cond
        for inner in cond.any_of or []:
            yield from walk(path, inner)

    for scene_id, (name, scene) in scenes.items():
        for choice in scene.choices:
            yield from walk(f"{name} > {scene_id} > {choice.id}", choice.conditions)
    for slide in epilogues.slides:
        for index, variant in enumerate(slide.variants):
            yield from walk(f"epilogues.json > {slide.id} > variants[{index}]", variant.conditions)


def _reach(graph: dict[str, set[str]], start: str) -> set[str]:
    seen, queue = {start}, deque([start])
    while queue:
        for item in graph.get(queue.popleft(), ()):
            if item not in seen:
                seen.add(item)
                queue.append(item)
    return seen


def _board(encounter: schemas.Encounter, path: str) -> list[tuple[str, str, str]]:
    issues = []
    size = (encounter.width, encounter.height)
    terrain = {(tile.x, tile.y): tile.type for tile in encounter.terrain}
    people = [(p.x, p.y) for p in [*encounter.player_spawn, *encounter.enemies]]
    for x, y in [*terrain, *people]:
        if x >= size[0] or y >= size[1]:
            issues.append(("E401", path, f"({x},{y}) is outside the {size[0]}x{size[1]} board."))
    if len(terrain) != len(encounter.terrain) or len(set(people)) != len(people):
        issues.append(("E402", path, "Two entries share one tile."))
    for spot in people:
        if terrain.get(spot) == BLOCKING:
            issues.append(("E403", path, f"({spot[0]},{spot[1]}) starts on full cover."))
    if issues:
        return issues
    free = {
        (x, y): {(x + dx, y + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                 if 0 <= x + dx < size[0] and 0 <= y + dy < size[1] and terrain.get((x + dx, y + dy)) != BLOCKING}
        for x in range(size[0]) for y in range(size[1])
    }
    seen = _reach(free, people[0])
    if any(spot not in seen for spot in people):
        issues.append(("E404", path, "Full cover leaves no path between fighters."))
    return issues
