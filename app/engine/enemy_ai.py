"""Deterministic enemy behaviour (docs/RULES.md section 9). It never rolls dice.

Each step takes the first rule that applies and performs one action; a turn ends
when no rule applies.
"""
from app.engine import combat_engine as combat
from app.engine import presets

MAX_STEPS = 12


def take_turn(battle: dict, seed: int) -> None:
    """Play the whole turn of the active unit."""
    u = combat.active(battle)
    for _ in range(MAX_STEPS):
        if battle["over"] or combat.active(battle) is not u or not _step(battle, seed, u):
            break
    if not battle["over"] and combat.active(battle) is u:
        combat.end_turn(battle)


def _step(battle: dict, seed: int, u: dict) -> bool:
    if battle["over"] or not combat.alive(u):
        return False
    rules = {"swordsman": _swordsman, "spearman": _spearman, "marksman": _marksman, "shinobi": _shinobi}
    return rules[u["ai"]](battle, seed, u)


def _priority(u: dict):
    """Ties: the closer target, then the lower HP, then the id."""
    return lambda foe: (combat.distance(combat.pos(u), combat.pos(foe)), foe["hp"], foe["id"])


def _targets(battle: dict, u: dict, kind: str) -> list[dict]:
    return sorted((f for f in combat.foes(battle, u) if combat.can_target(battle, u, f, kind)), key=_priority(u))


def _walk_distances(battle: dict, goals: list[tuple[int, int]]) -> dict[tuple[int, int], int]:
    """Steps to the nearest goal tile, around cover and units."""
    steps = dict.fromkeys(goals, 0)
    frontier = list(goals)
    while frontier:
        found = []
        for x, y in frontier:
            for dx, dy in combat.NEIGHBOURS:
                tile = (x + dx, y + dy)
                if tile not in steps and combat.passable(battle, tile):
                    steps[tile] = steps[(x, y)] + 1
                    found.append(tile)
        frontier = found
    return steps


def _approach(battle: dict, seed: int, u: dict, goals: list[tuple[int, int]]) -> bool:
    """Get as far towards a goal tile as the AP allow."""
    steps = _walk_distances(battle, goals)
    here = steps.get(combat.pos(u), 10 ** 6)
    options = sorted(
        (steps[tile], cost, tile) for tile, (cost, _) in combat.reachable(battle, u).items()
        if tile in steps and steps[tile] < here
    )
    if not options:
        return False
    combat.perform(battle, seed, "move", tile=options[0][2])
    return True


def _tiles(battle: dict) -> list[tuple[int, int]]:
    return [(x, y) for x in range(battle["width"]) for y in range(battle["height"])]


def _strike_tiles(battle: dict, u: dict, foe: dict) -> list[tuple[int, int]]:
    return [t for t in _tiles(battle)
            if combat.passable(battle, t) and combat.melee_reaches(battle, u["melee"], t, combat.pos(foe))]


def _close_in(battle: dict, seed: int, u: dict, targets: list[dict]) -> bool:
    """Move to a flanking tile if one is in reach, otherwise towards the first target."""
    reach = combat.reachable(battle, u)
    flanks = sorted(
        (cost, foe["id"], tile) for foe in targets for tile, (cost, _) in reach.items()
        if combat.flanking(battle, u, foe, tile) and u["ap"] - cost >= presets.AP_COST["quick"]
    )
    if flanks:
        combat.perform(battle, seed, "move", tile=flanks[0][2])
        return True
    return any(_approach(battle, seed, u, _strike_tiles(battle, u, foe)) for foe in targets)


def _swordsman(battle: dict, seed: int, u: dict) -> bool:
    in_reach = _targets(battle, u, "quick")
    staggered = [f for f in in_reach if f["execution"]]
    switch = 0 if u["stance"] == "high" else presets.AP_COST["stance"]
    if staggered and (not switch or not u["switched"]) and u["ap"] >= switch + presets.AP_COST["heavy"]:
        if switch:
            combat.perform(battle, seed, "stance", stance="high")
        else:
            combat.perform(battle, seed, "heavy", target=staggered[0]["id"])
        return True
    if u["hp"] * 100 < u["max_hp"] * 40 and u["stance"] != "guard" and not u["switched"] and u["ap"] >= 1:
        combat.perform(battle, seed, "stance", stance="guard")
        return True
    if in_reach:
        if u["ap"] >= presets.AP_COST["quick"]:
            combat.perform(battle, seed, "quick", target=in_reach[0]["id"])
            return True
        return False
    return _close_in(battle, seed, u, sorted(combat.foes(battle, u), key=_priority(u)))


def _spearman(battle: dict, seed: int, u: dict) -> bool:
    if u["stance"] != "guard" and not u["switched"] and u["ap"] >= presets.AP_COST["stance"]:
        combat.perform(battle, seed, "stance", stance="guard")
        return True
    in_reach = _targets(battle, u, "quick")
    can_strike = u["ap"] >= presets.AP_COST["quick"]
    far = [f for f in in_reach if combat.distance(combat.pos(u), combat.pos(f)) == 2]
    if far and can_strike:
        combat.perform(battle, seed, "quick", target=far[0]["id"])
        return True
    near = [f for f in in_reach if combat.distance(combat.pos(u), combat.pos(f)) == 1]
    if near and not u["retreated"]:
        u["retreated"] = True
        away = sorted(
            (cost, tile) for tile, (cost, path) in combat.reachable(battle, u).items()
            if len(path) == 1 and combat.distance(tile, combat.pos(near[0])) == 2
            and combat.melee_reaches(battle, "spear", tile, combat.pos(near[0]))
            and u["ap"] - cost >= presets.AP_COST["quick"]
        )
        if away:
            combat.perform(battle, seed, "move", tile=away[0][1])
            return True
    if near and can_strike:
        combat.perform(battle, seed, "quick", target=near[0]["id"])
        return True
    if not in_reach:
        for foe in sorted(combat.foes(battle, u), key=_priority(u)):
            goals = _strike_tiles(battle, u, foe)
            # Prefer the spear's full length, then the narrowest spot.
            long = [t for t in goals if combat.distance(t, combat.pos(foe)) == 2]
            narrow = sorted(long or goals, key=lambda t: sum(
                combat.passable(battle, (t[0] + dx, t[1] + dy)) for dx, dy in combat.NEIGHBOURS))
            if _approach(battle, seed, u, narrow):
                return True
            if combat.pos(u) in goals:
                break
    if not u["braced"] and u["ap"] >= presets.AP_COST["brace"]:
        combat.perform(battle, seed, "brace")
        return True
    return False


def _best_shot(battle: dict, u: dict) -> dict | None:
    targets = _targets(battle, u, "shot")
    return max(targets, key=lambda f: combat.odds(battle, u, f, "shot")[0], default=None)


def _marksman(battle: dict, seed: int, u: dict) -> bool:
    foes = sorted(combat.foes(battle, u), key=_priority(u))
    nearest = lambda tile: min(combat.distance(tile, combat.pos(f)) for f in foes)
    reach = combat.reachable(battle, u)
    if nearest(combat.pos(u)) < 3 and not u["retreated"]:
        u["retreated"] = True
        # Keep enough AP for the shot, so a chased archer cannot run for ever.
        away = sorted((-nearest(tile), cost, tile) for tile, (cost, _) in reach.items()
                      if u["ap"] - cost >= presets.AP_COST["shot"])
        if away and -away[0][0] > nearest(combat.pos(u)):
            combat.perform(battle, seed, "move", tile=away[0][2])
            return True
    if not u["loaded"] and nearest(combat.pos(u)) > 3 and u["ap"] >= presets.AP_COST["reload"]:
        combat.perform(battle, seed, "reload")
        return True
    sees = lambda tile: any(combat.can_target(battle, u, f, "shot", tile) for f in foes)
    if combat.terrain_at(battle, combat.pos(u)) != "half_cover":
        cover = sorted(
            (cost, tile) for tile, (cost, _) in reach.items()
            if combat.terrain_at(battle, tile) == "half_cover" and sees(tile) and nearest(tile) >= 3
            and u["ap"] - cost >= (presets.AP_COST["shot"] if u["loaded"] else 0)
        )
        if cover:
            combat.perform(battle, seed, "move", tile=cover[0][1])
            return True
    target = _best_shot(battle, u)
    if target:
        if u["loaded"] or u["ranged"] not in presets.RELOAD_WEAPONS:
            if u["ap"] >= presets.AP_COST["shot"]:
                combat.perform(battle, seed, "shot", target=target["id"])
                return True
        elif u["ap"] >= presets.AP_COST["reload"]:
            combat.perform(battle, seed, "reload")
            return True
        return False
    return _approach(battle, seed, u, [t for t in _tiles(battle) if combat.passable(battle, t) and sees(t)])


def _shinobi(battle: dict, seed: int, u: dict) -> bool:
    shot_at = any(f["ranged"] and combat.can_target(battle, f, u, "shot") for f in combat.foes(battle, u))
    if (u.get("smoke_bombs") and shot_at and not u["used_item"] and u["ap"] >= presets.AP_COST["item"]
            and not combat.concealed(battle, combat.pos(u))):
        u["smoke_bombs"] -= 1
        combat.perform(battle, seed, "item", item="smoke_bomb", tile=combat.pos(u))
        return True
    targets = sorted(combat.foes(battle, u), key=lambda f: (f["ranged"] is None, f["armor"], _priority(u)(f)))
    in_reach = [f for f in targets if combat.can_target(battle, u, f, "quick")]
    if in_reach:
        if u["ap"] >= presets.AP_COST["quick"]:
            combat.perform(battle, seed, "quick", target=in_reach[0]["id"])
            return True
        return False
    return _close_in(battle, seed, u, targets)
