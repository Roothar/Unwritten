"""Joins a campaign to the combat engine: builds the board from the pack and the
saved party, runs the enemies' turns and reports what the player may do."""
from app.engine import combat_engine as combat
from app.engine import enemy_ai, presets
from app.engine.packs import Pack

PLAYER = "player"
HEALING = "healing_poultice"


def max_hp(resolve: int, level: int) -> int:
    return 20 + 2 * resolve + 3 * (level - 1)


def _hero(pack: Pack, state: dict, uid: str, tile: tuple[int, int], duel: bool) -> dict:
    items = {item.id: item for item in pack.entities.items}
    level = state["player"]["level"]
    if uid == PLAYER:
        name = state["player"]["name"]
        attributes, skills = state["player"]["attributes"], state["player"]["skills"]
        carried = [items[i] for i in state["items"]]
        weapons = [i for i in carried if i.type == "weapon"]
        main = next((w for w in weapons if w.base not in presets.RANGED_WEAPONS), None)
        bow = next((w for w in weapons if w.base in presets.RANGED_WEAPONS), None)
        armor = next((i for i in carried if i.type == "armor"), None)
        default_bow = presets.DEFAULT_BOW if skills.get("ranged") else None
    else:
        companion = next(c for c in pack.entities.companions if c.id == uid)
        name = companion.name
        attributes, skills = companion.attributes, companion.skills
        kit = companion.equipment
        main = items.get(kit.main_weapon)
        bow = items.get(kit.offhand_or_ranged)
        bow = bow if bow is not None and bow.type == "weapon" and bow.base in presets.RANGED_WEAPONS else None
        armor = items.get(kit.armor)
        default_bow = None
    reduction, poise, first_step = presets.ARMOR[armor.base if armor else presets.DEFAULT_ARMOR]
    full = max_hp(attributes["RES"], level)
    # Shooting in a duel is cheating; that arrives together with the other tricks.
    ranged = None if duel else (bow.base if bow else default_bow)
    return combat.unit(
        uid, "hero", name, tile, dict(attributes),
        hp=state.get("hp", {}).get(uid, full), max_hp=full,
        max_poise=8 + attributes["RES"] + poise, armor=reduction, first_step=first_step,
        melee=main.base if main else presets.DEFAULT_WEAPON, melee_tier=main.tier if main else 0,
        ranged=ranged, ranged_tier=bow.tier if bow else 0,
        bladework=skills.get("bladework", 0), shooting=skills.get("ranged", 0), tactics=skills.get("tactics", 0),
    )


def _enemy(entry, uid: str, name: str, tile: tuple[int, int]) -> dict:
    hp, poise, armor, skill = presets.RANKS[entry.rank]
    ranged = entry.weapon in presets.RANGED_WEAPONS
    return combat.unit(
        uid, "enemy", name, tile, dict.fromkeys(presets.ATTRIBUTES, presets.ATTRIBUTE_BASE),
        hp=hp, max_hp=hp, max_poise=poise, armor=armor,
        melee=None if ranged else entry.weapon, ranged=entry.weapon if ranged else None,
        bladework=skill, shooting=skill, ai=entry.archetype,
    )


def start(pack: Pack, state: dict, seed: int) -> None:
    """Set up the board for the waiting fight. Does nothing if it is already there,
    so saves made before combat existed get a board when they are opened."""
    pending = state["combat"]
    if "battle" in pending:
        return
    encounter = pack.encounters[pending["encounter"]]
    attempts = state.setdefault("attempts", {})
    attempts[encounter.id] = attempts.get(encounter.id, 0) + 1
    duel = encounter.mode == "duel"
    party = [PLAYER] if duel else [PLAYER, *state["party"]]
    units = [_hero(pack, state, uid, (spot.x, spot.y), duel)
             for uid, spot in zip(party, encounter.player_spawn)]
    enemies = {enemy.id: enemy for enemy in pack.entities.enemies}
    total = [spawn.enemy for spawn in encounter.enemies]
    for number, spawn in enumerate(encounter.enemies):
        entry = enemies[spawn.enemy]
        name = entry.name
        if total.count(spawn.enemy) > 1:
            name = f"{name} {total[:number + 1].count(spawn.enemy)}"
        units.append(_enemy(entry, f"foe{number}", name, (spawn.x, spawn.y)))
    terrain = {(t.x, t.y): t.type for t in encounter.terrain}
    pending["battle"] = combat.new_battle(
        encounter.id, attempts[encounter.id], encounter.width, encounter.height, terrain, units, seed,
        encounter.mode)
    run_enemies(pending["battle"], seed)


def run_enemies(battle: dict, seed: int) -> None:
    """Play turns until it is a living hero's turn or the fight ends."""
    while not battle["over"] and combat.active(battle)["side"] == "enemy":
        enemy_ai.take_turn(battle, seed)


def _healing_items(pack: Pack, state: dict) -> list[str]:
    healing = {i.id for i in pack.entities.items if i.type == "consumable" and i.base == HEALING}
    return [i for i in state["items"] if i in healing]


def act(pack: Pack, state: dict, seed: int, kind: str, **options) -> None:
    battle = state["combat"]["battle"]
    if kind == "item" and not _healing_items(pack, state):
        raise combat.ActionError("You have no healing poultice.")
    combat.perform(battle, seed, kind, **options)
    if kind == "item":
        state["items"].remove(_healing_items(pack, state)[0])
    run_enemies(battle, seed)


def keep_wounds(state: dict) -> None:
    """Carry HP out of the fight; everyone recovers to at least half."""
    wounds = state.setdefault("hp", {})
    for u in state["combat"]["battle"]["units"]:
        if u["side"] == "hero":
            floor = -(-u["max_hp"] * presets.AFTER_BATTLE_HP_PERCENT // 100)
            wounds[u["id"]] = max(u["hp"], floor)


def view(pack: Pack, state: dict) -> dict:
    """The board and everything the active hero may do, with the odds."""
    battle = state["combat"]["battle"]
    hero = combat.active(battle)
    targets = {}
    for kind in ("quick", "heavy", "shot"):
        loaded = kind != "shot" or hero["loaded"]
        affordable = hero["ap"] >= presets.AP_COST[kind] and loaded
        targets[kind] = [
            {"id": foe["id"], "hit": hit, "crit": crit}
            for foe in combat.foes(battle, hero)
            if affordable and combat.can_target(battle, hero, foe, kind)
            for hit, crit in [combat.odds(battle, hero, foe, kind)]
        ]
    patients = [
        u["id"] for u in battle["units"]
        if u["side"] == "hero" and combat.alive(u) and u["hp"] < u["max_hp"]
        and combat.distance(combat.pos(u), combat.pos(hero)) <= 1
    ]
    shown = ("id", "side", "name", "x", "y", "hp", "max_hp", "poise", "max_poise", "stance", "steadied")
    return {
        "width": battle["width"], "height": battle["height"], "round": battle["round"],
        "terrain": [{"x": x, "y": y, "type": kind} for x, y, kind in battle["terrain"]],
        "units": [{key: u[key] for key in shown} | {"staggered": bool(u["stagger"]), "braced": u["braced"],
                                                    "ranged": u["ranged"], "melee": u["melee"]}
                  for u in battle["units"] if combat.alive(u)],
        "active": hero["id"], "ap": hero["ap"], "log": battle["log"][-12:],
        "moves": [{"x": x, "y": y, "cost": cost} for (x, y), (cost, _) in combat.reachable(battle, hero).items()],
        "targets": targets,
        "stances": [] if hero["switched"] or hero["ap"] < presets.AP_COST["stance"]
        else [s for s in ("high", "guard", "flow") if s != hero["stance"]],
        "can_brace": not hero["braced"] and hero["ap"] >= presets.AP_COST["brace"],
        "can_reload": hero["ranged"] in presets.RELOAD_WEAPONS and not hero["loaded"]
        and hero["ap"] >= presets.AP_COST["reload"],
        "poultices": len(_healing_items(pack, state)),
        "patients": [] if not _healing_items(pack, state) or hero["used_item"] or hero["ap"] < presets.AP_COST["item"] else patients,
        "costs": presets.AP_COST,
    }
