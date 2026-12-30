"""Tactical combat (docs/RULES.md sections 5-9).

A battle is a plain JSON-serialisable dict. All dice come from `rng` with a running
roll counter, so the seed and the player's actions replay a whole fight.
"""
import heapq

from app.engine import presets, rng

Tile = tuple[int, int]
NEIGHBOURS = ((1, 0), (-1, 0), (0, 1), (0, -1))
CONCEALING = ("tall_grass", "smoke")


class ActionError(ValueError):
    """The action is not allowed now."""


# --- setting up ---

def unit(uid: str, side: str, name: str, tile: Tile, attributes: dict[str, int], *,
         hp: int, max_hp: int, max_poise: int, armor: int = 0, first_step: int = 1,
         melee: str | None = None, melee_tier: int = 0, ranged: str | None = None, ranged_tier: int = 0,
         bladework: int = 0, shooting: int = 0, tactics: int = 0, ai: str | None = None,
         key: bool = False, smoke_bombs: int = 0) -> dict:
    return {
        "id": uid, "side": side, "name": name, "x": tile[0], "y": tile[1], "attributes": attributes,
        "hp": min(hp, max_hp), "max_hp": max_hp, "poise": max_poise, "max_poise": max_poise,
        "armor": armor, "first_step": first_step,
        "melee": melee, "melee_tier": melee_tier, "ranged": ranged, "ranged_tier": ranged_tier,
        "bladework": bladework, "shooting": shooting, "tactics": tactics, "ai": ai,
        "stance": "flow", "ap": 0, "reaction": True, "loaded": True,
        # stagger: 0 none, 1 waiting for its next turn, 2 in the weakened turn
        "stagger": 0, "execution": False, "steadied": 0,
        "braced": False, "switched": False, "used_item": False, "hidden_attack": False,
        "free_step": False, "moved_first": False, "retreated": False,
        "key": key, "smoke_bombs": smoke_bombs, "venom": 0, "poisoned": 0,
    }


def new_battle(encounter_id: str, attempt: int, width: int, height: int,
               terrain: dict[Tile, str], units: list[dict], seed: int, mode: str = "battle") -> dict:
    battle = {
        "encounter": encounter_id, "attempt": attempt, "mode": mode, "width": width, "height": height,
        "terrain": [[x, y, kind] for (x, y), kind in terrain.items()],
        "units": units, "order": [], "current": 0, "round": 1, "n": 0, "log": [], "over": None,
        "smoke": [],  # thrown smoke: [x, y, first round without it]
    }
    scores = {
        u["id"]: u["attributes"]["AGI"] + u["tactics"] + _roll(battle, seed, 6) for u in units
    }
    battle["order"] = [u["id"] for u in sorted(
        units, key=lambda u: (-scores[u["id"]], -u["attributes"]["AGI"], u["side"] != "hero", u["id"]))]
    _begin_turn(battle)
    return battle


# --- reading the board ---

def _roll(battle: dict, seed: int, sides: int) -> int:
    battle["n"] += 1
    return rng.roll(seed, rng.combat_key(battle["encounter"], battle["attempt"], battle["n"]), sides)


def find(battle: dict, uid: str) -> dict:
    return next(u for u in battle["units"] if u["id"] == uid)


def active(battle: dict) -> dict:
    return find(battle, battle["order"][battle["current"]])


def alive(u: dict) -> bool:
    return u["hp"] > 0


def pos(u: dict) -> Tile:
    return u["x"], u["y"]


def foes(battle: dict, u: dict) -> list[dict]:
    return [o for o in battle["units"] if alive(o) and o["side"] != u["side"]]


def distance(a: Tile, b: Tile) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def terrain_at(battle: dict, tile: Tile) -> str | None:
    return next((kind for x, y, kind in battle["terrain"] if (x, y) == tile), None)


def concealed(battle: dict, tile: Tile) -> bool:
    return terrain_at(battle, tile) in CONCEALING or any((x, y) == tile for x, y, _ in battle.get("smoke", []))


def occupant(battle: dict, tile: Tile) -> dict | None:
    return next((u for u in battle["units"] if alive(u) and pos(u) == tile), None)


def inside(battle: dict, tile: Tile) -> bool:
    return 0 <= tile[0] < battle["width"] and 0 <= tile[1] < battle["height"]


def passable(battle: dict, tile: Tile) -> bool:
    return inside(battle, tile) and terrain_at(battle, tile) != "full_cover" and not occupant(battle, tile)


def _line(a: Tile, b: Tile) -> list[Tile]:
    """Bresenham tiles strictly between two tiles."""
    (x, y), (x1, y1) = a, b
    dx, dy = abs(x1 - x), -abs(y1 - y)
    sx, sy = (1 if x < x1 else -1), (1 if y < y1 else -1)
    error = dx + dy
    tiles = []
    while (x, y) != (x1, y1):
        double = 2 * error
        if double >= dy:
            error += dy
            x += sx
        if double <= dx:
            error += dx
            y += sy
        if (x, y) != (x1, y1):
            tiles.append((x, y))
    return tiles


def line_of_sight(battle: dict, a: Tile, b: Tile) -> bool:
    return any(all(terrain_at(battle, t) != "full_cover" for t in _line(*ends)) for ends in ((a, b), (b, a)))


def melee_reaches(battle: dict, weapon: str | None, origin: Tile, target: Tile) -> bool:
    if weapon is None:
        return False
    gap = distance(origin, target)
    if gap == 1:
        return True
    if weapon != "spear" or gap != 2 or (origin[0] != target[0] and origin[1] != target[1]):
        return False
    middle = ((origin[0] + target[0]) // 2, (origin[1] + target[1]) // 2)
    return terrain_at(battle, middle) != "full_cover"


def can_target(battle: dict, attacker: dict, target: dict, kind: str, origin: Tile | None = None) -> bool:
    origin = origin or pos(attacker)
    if kind == "shot":
        weapon = attacker["ranged"]
        return (weapon is not None and distance(origin, pos(target)) <= presets.WEAPONS[weapon][4]
                and line_of_sight(battle, origin, pos(target)))
    return melee_reaches(battle, attacker["melee"], origin, pos(target))


def flanking(battle: dict, attacker: dict, target: dict, origin: Tile | None = None) -> bool:
    """An ally stands on the far side of the target."""
    origin = origin or pos(attacker)
    if distance(origin, pos(target)) != 1:
        return False
    opposite = (2 * target["x"] - origin[0], 2 * target["y"] - origin[1])
    other = occupant(battle, opposite)
    return other is not None and other is not attacker and other["side"] == attacker["side"]


def _mod(u: dict, attribute: str) -> int:
    return u["attributes"][attribute] - presets.ATTRIBUTE_BASE


def odds(battle: dict, attacker: dict, target: dict, kind: str) -> tuple[int, int]:
    """Chance to hit and to crit, in percent. `kind` is quick, heavy or shot."""
    ranged = kind == "shot"
    weapon = attacker["ranged" if ranged else "melee"]
    attribute, skill = ("AGI", "shooting") if ranged else ("FOC", "bladework")
    hit = 65 + 3 * _mod(attacker, attribute) + 3 * attacker[skill] + presets.WEAPONS[weapon][3]
    hit += {"quick": 5, "heavy": -5, "shot": 0}[kind]
    hit -= 3 * _mod(target, "AGI")
    crit = 5 + 3 * _mod(attacker, "FOC")
    if target["stance"] == "high":
        hit += 15
    if target["stance"] == "guard" and not ranged:
        hit -= 20
    if target["braced"]:
        hit -= presets.BRACE_DEFENSE
    if not ranged and flanking(battle, attacker, target):
        hit += 10
        crit += 10
    if concealed(battle, pos(attacker)) and not attacker["hidden_attack"]:
        hit += 10
        crit += 10
    gap = distance(pos(attacker), pos(target))
    if ranged:
        covered = terrain_at(battle, pos(target)) == "half_cover"
        hidden = concealed(battle, pos(target))
        hit -= 40 if covered and hidden else 20 if covered else 30 if hidden else 0
        if any(distance(pos(attacker), pos(foe)) == 1 for foe in foes(battle, attacker)):
            hit -= 20
    hit -= 5 * max(0, gap - 4)
    return max(10, min(95, hit)), max(0, min(40, crit))


# --- hurting ---

def _log(battle: dict, text: str) -> None:
    battle["log"] = [*battle["log"], text][-40:]


def _sound(battle: dict, name: str) -> None:
    battle.setdefault("sounds", []).append(name)


def _call(battle: dict, text: str) -> None:
    """A moment the narrator reads aloud; ordinary blows stay in the log."""
    battle.setdefault("callouts", []).append(text)


def _lose_poise(battle: dict, u: dict, amount: int) -> None:
    if u["steadied"] or u["stagger"] or not alive(u):
        return
    u["poise"] = max(0, u["poise"] - amount)
    if u["poise"] == 0:
        u["stagger"] = 1
        u["execution"] = True
        _log(battle, f"{u['name']} is staggered.")
        _sound(battle, "stagger")
        if u.get("key"):
            _call(battle, f"{u['name']}'s guard breaks.")


def _strike(battle: dict, seed: int, attacker: dict, target: dict, kind: str, reaction: str | None = None) -> None:
    """One attack. `reaction` is None, "opportunity" or "counter"."""
    ranged = kind == "shot"
    weapon = attacker["ranged" if ranged else "melee"]
    low, high, poise, _, _ = presets.WEAPONS[weapon]
    tier = attacker["ranged_tier" if ranged else "melee_tier"]
    hit, crit = odds(battle, attacker, target, kind)
    flank = not ranged and flanking(battle, attacker, target)
    if concealed(battle, pos(attacker)):
        attacker["hidden_attack"] = True
    verb = {"quick": "strikes", "heavy": "strikes heavily at", "shot": "shoots at"}[kind]
    if reaction:
        verb = {"opportunity": "lashes out at", "counter": "counters"}[reaction]

    if ranged:
        _sound(battle, "shot")
    if _roll(battle, seed, 100) > hit:
        _sound(battle, "miss")
        _log(battle, f"{attacker['name']} {verb} {target['name']} and misses.")
        if not ranged and target["stance"] == "guard" and reaction != "counter":
            _lose_poise(battle, attacker, presets.PARRY_POISE)
            if (target["reaction"] and not target["stagger"] and alive(attacker)
                    and melee_reaches(battle, target["melee"], pos(target), pos(attacker))):
                target["reaction"] = False
                _strike(battle, seed, target, attacker, "quick", "counter")
        return

    critical = _roll(battle, seed, 100) <= crit
    base = low + tier + _roll(battle, seed, high - low + 1) - 1
    percent = 100 + (50 if critical else 0) + (60 if kind == "heavy" else 0)
    if not ranged:
        base += _mod(attacker, "MGT")
        percent += {"high": 40, "guard": -25, "flow": 0}[attacker["stance"]]
        if target["execution"]:
            percent += 50
            target["execution"] = False
    if reaction == "counter":
        percent -= 50
    damage = max(1, base * percent // 100 - target["armor"])
    target["hp"] = max(0, target["hp"] - damage)
    _sound(battle, "crit" if critical else "hit")
    if critical:
        _call(battle, f"A telling blow. {attacker['name']} wounds {target['name']}.")
    if not ranged and attacker.get("venom"):
        attacker["venom"] -= 1
        if alive(target) and _roll(battle, seed, 20) + _mod(target, "RES") < presets.VENOM_DC:
            target["poisoned"] = presets.VENOM_TURNS
            _log(battle, f"{target['name']} is poisoned.")
    note = " Critical!" if critical else ""
    _log(battle, f"{attacker['name']} {verb} {target['name']}: {damage} damage.{note}")
    if not alive(target):
        _fall(battle, target)
    elif reaction != "counter":
        if not ranged:
            poise = max(1, poise + _mod(attacker, "MGT"))
            if kind == "heavy":
                poise *= 2
            if attacker["stance"] == "high":
                poise = poise * 125 // 100
            if flank:
                poise += presets.FLANK_POISE
        _lose_poise(battle, target, poise)


def _fall(battle: dict, u: dict) -> None:
    _log(battle, f"{u['name']} falls.")
    _sound(battle, "fall")
    if u.get("key"):
        _call(battle, f"{u['name']} falls.")


def _check_over(battle: dict) -> None:
    heroes = [u for u in battle["units"] if u["side"] == "hero"]
    if not alive(heroes[0]):  # the player is always the first hero
        battle["over"] = "lose"
    elif not any(alive(u) for u in battle["units"] if u["side"] == "enemy"):
        battle["over"] = "win"


# --- moving ---

def _step_cost(battle: dict, u: dict, tile: Tile, first: bool) -> int:
    cost = u["first_step"] if first else 1
    for foe in foes(battle, u):
        if foe["melee"] == "spear" and melee_reaches(battle, "spear", pos(foe), tile):
            return max(cost, 2)
    return cost


def reachable(battle: dict, u: dict, budget: int | None = None) -> dict[Tile, tuple[int, list[Tile]]]:
    """Tiles the unit can walk to, with the AP cost and the path."""
    budget = u["ap"] if budget is None else budget
    start = pos(u)
    best = {start: (0, [])}
    queue = [(0, start)]
    while queue:
        spent, tile = heapq.heappop(queue)
        if spent > best[tile][0]:
            continue
        path = best[tile][1]
        for dx, dy in NEIGHBOURS:
            step = (tile[0] + dx, tile[1] + dy)
            if not passable(battle, step):
                continue
            first = not path and not u["moved_first"]
            cost = _step_cost(battle, u, step, first)
            if u["free_step"] and not path:
                cost = 0
            total = spent + cost
            if total <= budget and (step not in best or total < best[step][0]):
                best[step] = (total, [*path, step])
                heapq.heappush(queue, (total, step))
    del best[start]
    return best


def _walk(battle: dict, seed: int, u: dict, path: list[Tile]) -> None:
    """Move tile by tile; leaving a melee enemy's reach lets it strike."""
    for step in path:
        cost = 0 if u["free_step"] else _step_cost(battle, u, step, not u["moved_first"])
        watchers = [] if u["stance"] == "flow" else [
            foe for foe in foes(battle, u)
            if foe["reaction"] and not foe["stagger"]
            and melee_reaches(battle, foe["melee"], pos(foe), pos(u))
            and not melee_reaches(battle, foe["melee"], pos(foe), step)
        ]
        for foe in watchers:
            foe["reaction"] = False
            _strike(battle, seed, foe, u, "quick", "opportunity")
            if not alive(u):
                return
        u["ap"] -= cost
        u["free_step"] = False
        u["moved_first"] = True
        u["x"], u["y"] = step


# --- turns ---

def _begin_turn(battle: dict) -> None:
    u = active(battle)
    u["ap"] = presets.AP_PER_TURN + min(presets.AP_CARRY, u["ap"])
    u["reaction"] = True
    for key in ("braced", "switched", "used_item", "hidden_attack", "free_step", "moved_first", "retreated"):
        u[key] = False
    if u["stagger"] == 1:
        u["stagger"] = 2
        u["ap"] -= presets.STAGGER_AP_PENALTY
    else:
        u["poise"] = min(u["max_poise"], u["poise"] + 1)
    if u.get("poisoned"):
        u["poisoned"] -= 1
        u["hp"] = max(0, u["hp"] - presets.VENOM_DAMAGE)
        _log(battle, f"{u['name']} suffers from poison: {presets.VENOM_DAMAGE} damage.")
        if not alive(u):
            _fall(battle, u)
            _check_over(battle)


def end_turn(battle: dict) -> None:
    u = active(battle)
    if u["stagger"] == 2:
        u["stagger"] = 0
        u["execution"] = False
        u["poise"] = u["max_poise"]
        u["steadied"] = presets.STEADIED_TURNS
    elif u["steadied"]:
        u["steadied"] -= 1
    while True:
        battle["current"] += 1
        if battle["current"] == len(battle["order"]):
            battle["current"] = 0
            battle["round"] += 1
            battle["smoke"] = [s for s in battle.get("smoke", []) if battle["round"] < s[2]]
            if battle["round"] == presets.SMOKE_ROUNDS + 1:
                battle["terrain"] = [t for t in battle["terrain"] if t[2] != "smoke"]
        if alive(active(battle)):
            break
    _begin_turn(battle)
    if not battle["over"] and not alive(active(battle)):  # poison can kill at the start of a turn
        end_turn(battle)


def _spend(u: dict, kind: str) -> None:
    cost = presets.AP_COST[kind]
    if u["ap"] < cost:
        raise ActionError("Not enough action points.")
    u["ap"] -= cost


def throw_tiles(battle: dict, u: dict) -> list[Tile]:
    return [(x, y) for x in range(battle["width"]) for y in range(battle["height"])
            if distance(pos(u), (x, y)) <= presets.THROW_RANGE and terrain_at(battle, (x, y)) != "full_cover"
            and line_of_sight(battle, pos(u), (x, y))]


def _blast(battle: dict, centre: Tile) -> list[Tile]:
    tiles = [(centre[0] + dx, centre[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
    return [t for t in tiles if inside(battle, t) and terrain_at(battle, t) != "full_cover"]


def _use_item(battle: dict, u: dict, item: str, target: str | None, tile: Tile | None) -> None:
    if u["used_item"]:
        raise ActionError("One item per turn.")
    if item == "healing_poultice":
        patient = next((o for o in battle["units"] if o["id"] == target), None)
        if (patient is None or not alive(patient) or patient["side"] != u["side"]
                or patient["hp"] >= patient["max_hp"] or distance(pos(u), pos(patient)) > 1):
            raise ActionError("Nobody there can use it.")
        _spend(u, "item")
        healed = min(presets.HEAL_AMOUNT, patient["max_hp"] - patient["hp"])
        patient["hp"] += healed
        _log(battle, f"{u['name']} treats {patient['name']}: {healed} HP.")
        _sound(battle, "heal")
    elif item == "blade_venom":
        if u["melee"] is None or u.get("venom"):
            raise ActionError("The blade cannot take more venom.")
        _spend(u, "item")
        u["venom"] = presets.VENOM_HITS
        _log(battle, f"{u['name']} coats the blade in venom.")
    elif item in presets.THROWN:
        if tile not in throw_tiles(battle, u):
            raise ActionError("You cannot throw it there.")
        _spend(u, "item")
        area = _blast(battle, tile)
        if item == "smoke_bomb":
            until = battle["round"] + presets.SMOKE_ROUNDS
            kept = [s for s in battle.get("smoke", []) if (s[0], s[1]) not in area]
            battle["smoke"] = [*kept, *([x, y, until] for x, y in area)]
            _log(battle, f"{u['name']} throws a smoke bomb.")
            _sound(battle, "smoke")
        else:
            _log(battle, f"{u['name']} throws a firecracker.")
            _sound(battle, "bang")
            for spot in area:
                caught = occupant(battle, spot)
                if caught:
                    _lose_poise(battle, caught, presets.FIRECRACKER_POISE)
    else:
        raise ActionError("Unknown item.")
    u["used_item"] = True


def perform(battle: dict, seed: int, kind: str, *, target: str | None = None,
            tile: Tile | None = None, stance: str | None = None, item: str = "healing_poultice") -> None:
    """One action of the unit whose turn it is."""
    if battle["over"]:
        raise ActionError("The fight is over.")
    u = active(battle)
    if kind == "end":
        end_turn(battle)
        return
    if kind == "move":
        route = reachable(battle, u).get(tile)
        if route is None:
            raise ActionError("That tile is out of reach.")
        _walk(battle, seed, u, route[1])
    elif kind in ("quick", "heavy", "shot"):
        victim = next((o for o in foes(battle, u) if o["id"] == target), None)
        if victim is None or not can_target(battle, u, victim, kind):
            raise ActionError("That target is out of reach.")
        reloads = kind == "shot" and u["ranged"] in presets.RELOAD_WEAPONS
        if reloads and not u["loaded"]:
            raise ActionError("Reload first.")
        _spend(u, kind)
        _strike(battle, seed, u, victim, kind)
        if reloads:
            u["loaded"] = False
        if u["stance"] == "flow":
            u["free_step"] = True
    elif kind == "stance":
        if stance not in ("high", "guard", "flow") or stance == u["stance"] or u["switched"]:
            raise ActionError("You cannot change stance now.")
        _spend(u, kind)
        u["stance"], u["switched"] = stance, True
        _log(battle, f"{u['name']} takes the {stance.title()} stance.")
    elif kind == "brace":
        if u["braced"]:
            raise ActionError("Already braced.")
        _spend(u, kind)
        u["braced"] = True
        u["poise"] = min(u["max_poise"], u["poise"] + presets.BRACE_POISE)
        _log(battle, f"{u['name']} braces.")
    elif kind == "reload":
        if u["ranged"] not in presets.RELOAD_WEAPONS or u["loaded"]:
            raise ActionError("Nothing to reload.")
        _spend(u, kind)
        u["loaded"] = True
        _log(battle, f"{u['name']} reloads.")
    elif kind == "item":  # the caller takes the item from the inventory
        _use_item(battle, u, item, target, tile)
    else:
        raise ActionError("Unknown action.")
    _check_over(battle)
    if not battle["over"] and not alive(u):
        end_turn(battle)
