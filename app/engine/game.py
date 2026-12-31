"""Playing a pack: a JSON-serialisable state and the actions that change it."""
from app.engine import battles, combat_engine, presets, rng, schemas
from app.engine.packs import Pack

EPILOGUE = "@epilogue"
NARRATOR_ROLE = "narrator_main"
COMBAT_RESULTS = ("win", "lose", "flee")


class ActionError(ValueError):
    """The action is not allowed in the current state."""


def _clamp(value: int) -> int:
    return max(-presets.SCORE_LIMIT, min(presets.SCORE_LIMIT, value))


# --- new game ---

def new_game(pack: Pack, seed: int, name: str, attributes: dict[str, int], skills: dict[str, int]) -> dict:
    name = name.strip()
    if not 1 <= len(name) <= 30:
        raise ActionError("The name needs 1 to 30 characters.")
    if set(attributes) != set(presets.ATTRIBUTES) or sum(attributes.values()) != presets.ATTRIBUTE_TOTAL:
        raise ActionError("Spend exactly 6 attribute points.")
    if not all(presets.ATTRIBUTE_MIN <= v <= presets.ATTRIBUTE_MAX for v in attributes.values()):
        raise ActionError("Each attribute must be between 3 and 8.")
    skills = {key: value for key, value in skills.items() if value}
    if not set(skills) <= set(presets.SKILL_ATTRIBUTE) or sum(skills.values()) != presets.SKILL_POINTS:
        raise ActionError("Spend exactly 6 skill points.")
    if not all(1 <= v <= presets.SKILL_START_MAX for v in skills.values()):
        raise ActionError("A skill starts at 3 at most.")

    story = pack.story
    state = {
        "turn": 0,
        "player": {"name": name, "attributes": attributes, "skills": skills, "xp": 0, "level": 1},
        "scene": story.start_scene,
        "visits": {},
        "flags": {},
        "honor": 0,
        "silver": story.player.silver,
        "items": list(story.player.items),
        "party": list(story.player.companions),
        "rep": {},
        "approval": {},
        "used": [],
        "combat": None,
        "hp": {},
        "attempts": {},
        "last": [],
    }
    _enter(pack, state, story.start_scene, seed)
    return state


# --- conditions and effects ---

def met(state: dict, cond: schemas.Conditions | None) -> bool:
    if cond is None:
        return True
    for flag, value in (cond.flags or {}).items():
        current = state["flags"].get(flag, False if isinstance(value, bool) else None)
        if current != value:
            return False
    if cond.has_item and cond.has_item not in state["items"]:
        return False
    if cond.min_silver is not None and state["silver"] < cond.min_silver:
        return False
    if cond.min_honor is not None and state["honor"] < cond.min_honor:
        return False
    if cond.max_honor is not None and state["honor"] > cond.max_honor:
        return False
    for table, key, low in (
        (cond.min_rep, "rep", True), (cond.max_rep, "rep", False),
        (cond.min_approval, "approval", True), (cond.max_approval, "approval", False),
    ):
        for name, limit in (table or {}).items():
            score = state[key].get(name, 0)
            if (score < limit) if low else (score > limit):
                return False
    if cond.in_party and cond.in_party not in state["party"]:
        return False
    for skill, level in (cond.min_skill or {}).items():
        if state["player"]["skills"].get(skill, 0) < level:
            return False
    if cond.any_of and not any(met(state, inner) for inner in cond.any_of):
        return False
    return True


def _gain_xp(state: dict, amount: int) -> None:
    player = state["player"]
    player["xp"] += amount
    while player["level"] < presets.MAX_LEVEL:
        need = sum(presets.XP_PER_LEVEL * level for level in range(1, player["level"] + 1))
        if player["xp"] < need:
            break
        player["level"] += 1


def _apply(state: dict, change: schemas.Effects) -> None:
    state["flags"].update(change.set_flags)
    state["honor"] = _clamp(state["honor"] + change.honor_delta)
    state["silver"] = max(0, state["silver"] + change.silver_delta)
    for key, deltas in (("rep", change.rep_delta), ("approval", change.approval_delta)):
        for name, delta in deltas.items():
            state[key][name] = _clamp(state[key].get(name, 0) + delta)
    for item in change.take_items:
        if item in state["items"]:
            state["items"].remove(item)
    state["items"] += change.give_items
    if change.remove_companion in state["party"]:
        state["party"].remove(change.remove_companion)
    if change.add_companion and change.add_companion not in state["party"] and len(state["party"]) < 2:
        state["party"].append(change.add_companion)
    if change.xp:
        _gain_xp(state, change.xp)


def _enter(pack: Pack, state: dict, target: str, seed: int) -> None:
    if target.startswith("@act:"):
        target = next(act.entry_scene for act in pack.story.acts if act.id == target[5:])
    state["scene"] = target
    if target == EPILOGUE:
        return
    scene = pack.scenes[target]
    if scene.rest:
        state["hp"] = {}
    visits = state["visits"].get(target, 0) + 1
    state["visits"][target] = visits
    if visits == 1 and scene.on_enter:
        _apply(state, scene.on_enter)


# --- checks ---

def check_bonus(pack: Pack, state: dict, check: schemas.Check) -> int:
    """Everything added to the d20."""
    attribute = check.attr or presets.SKILL_ATTRIBUTE[check.skill]
    total = state["player"]["attributes"][attribute] - presets.ATTRIBUTE_BASE
    total += state["player"]["skills"].get(check.skill, 0)
    if any(
        companion.id in state["party"] and companion.trusted_bonus == check.skill
        and state["approval"].get(companion.id, 0) >= presets.TRUSTED_APPROVAL
        for companion in pack.entities.companions
    ):
        total += presets.TRUSTED_BONUS
    if check.skill == "etiquette" and state["honor"] >= presets.RENOWNED_HONOR:
        total += presets.RENOWNED_ETIQUETTE_BONUS
    if check.bonus_flag and state["flags"].get(check.bonus_flag):
        total += presets.FLAG_BONUS
    return total


def chance(bonus: int, dc: int) -> int:
    return max(5, min(95, (21 + bonus - dc) * 5))


def passes(die: int, bonus: int, dc: int) -> bool:
    return die == 20 or (die != 1 and die + bonus >= dc)


# --- actions ---

def _affordable(state: dict, cost: schemas.Cost | None) -> bool:
    if cost is None:
        return True
    return state["silver"] >= (cost.silver or 0) and all(
        state["items"].count(item) >= cost.items.count(item) for item in cost.items
    )


def _choices(pack: Pack, state: dict) -> list[tuple[schemas.Choice, bool]]:
    """Visible choices of the current scene, each with whether it can be taken."""
    result = []
    for choice in pack.scenes[state["scene"]].choices:
        if choice.once and f"{state['scene']}/{choice.id}" in state["used"]:
            continue
        open_ = met(state, choice.conditions) and _affordable(state, choice.cost)
        # A choice the player cannot pay for is shown locked; other hidden ones need a hint.
        if open_ or choice.locked_hint or met(state, choice.conditions):
            result.append((choice, open_))
    return result


def choose(pack: Pack, state: dict, seed: int, choice_id: str) -> None:
    if state["combat"] or state["scene"] == EPILOGUE:
        raise ActionError("There is no choice to make now.")
    choice = next((c for c, open_ in _choices(pack, state) if c.id == choice_id and open_), None)
    if choice is None:
        raise ActionError("That choice is not available.")
    scene_id = state["scene"]
    state["turn"] += 1
    state["last"] = []

    outcome = choice.effects
    if choice.check:
        bonus = check_bonus(pack, state, choice.check)
        key = rng.check_key(scene_id, choice.id, state["visits"][scene_id])
        die = rng.roll(seed, key, 20)
        success = passes(die, bonus, choice.check.dc)
        outcome = choice.on_success if success else choice.on_fail
        state["last"].append({
            "type": "check", "skill": choice.check.skill, "die": die,
            "bonus": bonus, "dc": choice.check.dc, "success": success,
        })
    if choice.cost:
        state["silver"] -= choice.cost.silver or 0
        for item in choice.cost.items:
            state["items"].remove(item)
    if choice.once:
        state["used"].append(f"{scene_id}/{choice.id}")
    _apply(state, outcome)

    if outcome.start_combat:
        state["combat"] = {
            "encounter": outcome.start_combat,
            "win": outcome.on_combat_win,
            "lose": outcome.on_combat_lose,
            "flee": outcome.on_combat_flee,
        }
        battles.start(pack, state, seed)
    else:
        _enter(pack, state, outcome.next, seed)


def points(state: dict) -> dict[str, int]:
    """Level-up points not spent yet. Worked out from the level, so old saves get theirs too."""
    levels = state["player"]["level"] - 1
    spent = state.get("trained", {})
    return {
        "skill": levels * presets.SKILL_POINTS_PER_LEVEL - sum(spent.get("skill", {}).values()),
        "attribute": state["player"]["level"] // presets.ATTRIBUTE_POINT_EVERY - sum(spent.get("attribute", {}).values()),
    }


def _trainable(state: dict, kind: str, name: str) -> bool:
    player = state["player"]
    if kind == "skill":
        return name in presets.SKILL_ATTRIBUTE and player["skills"].get(name, 0) < presets.SKILL_MAX
    return name in presets.ATTRIBUTES and player["attributes"][name] < presets.ATTRIBUTE_GROWN_MAX


def train(pack: Pack, state: dict, seed: int, kind: str, name: str) -> None:
    """Spend one level-up point on a skill or an attribute."""
    if state["combat"]:
        raise ActionError("You cannot train in the middle of a fight.")
    if kind not in ("skill", "attribute") or points(state)[kind] < 1:
        raise ActionError("You have no point for that.")
    if not _trainable(state, kind, name):
        raise ActionError("That cannot be raised any further.")
    values = state["player"]["skills" if kind == "skill" else "attributes"]
    values[name] = values.get(name, 0) + 1
    spent = state.setdefault("trained", {}).setdefault(kind, {})
    spent[name] = spent.get(name, 0) + 1
    state["turn"] += 1


def _level_up(state: dict) -> dict:
    """What the player may raise now; empty when there is nothing to spend."""
    left = points(state)
    return {
        kind: {"points": left[kind], "options": [
            {"id": name, "value": values.get(name, 0)}
            for name in names if _trainable(state, kind, name)
        ]}
        for kind, names, values in (
            ("skill", presets.SKILL_ATTRIBUTE, state["player"]["skills"]),
            ("attribute", presets.ATTRIBUTES, state["player"]["attributes"]),
        ) if left[kind] > 0
    }


def resolve_combat(pack: Pack, state: dict, seed: int, result: str) -> None:
    combat = state["combat"]
    if not combat or result not in COMBAT_RESULTS or not combat[result]:
        raise ActionError("That is not possible now.")
    encounter = pack.encounters[combat["encounter"]]
    state["turn"] += 1
    state["combat"] = None
    state["last"] = []
    if result == "win":
        state["last"].append({"type": "text", "text": encounter.victory})
        if encounter.rewards:
            state["items"] += encounter.rewards.items
            _gain_xp(state, encounter.rewards.xp or 0)
    elif result == "lose":
        state["last"].append({"type": "text", "text": encounter.defeat})
    elif encounter.mode == "duel":
        state["honor"] = _clamp(state["honor"] + presets.DUEL_FLEE_HONOR)
    _enter(pack, state, combat[result], seed)


def fight(pack: Pack, state: dict, seed: int, kind: str, **options) -> None:
    """One action in the running battle; ends it when one side is down."""
    if not state["combat"]:
        raise ActionError("There is no fight now.")
    if kind == "flee":
        resolve_combat(pack, state, seed, "flee")
        return
    battles.start(pack, state, seed)
    # The enemies can win before the player's first turn; then any action just closes the fight.
    if not state["combat"]["battle"]["over"]:
        try:
            battles.act(pack, state, seed, kind, **options)
        except combat_engine.ActionError as error:
            raise ActionError(str(error)) from error
    state["turn"] += 1
    battle = state["combat"]["battle"]
    state["last"] = []
    if battle["over"]:
        closing = [{"type": "text", "text": line, "read": False} for line in battle["log"][-3:]]
        battles.keep_wounds(state)
        resolve_combat(pack, state, seed, battle["over"])
        state["last"] = closing + state["last"]


# --- what the player sees ---

def _segments(pack: Pack, state: dict) -> list[tuple[str, str, str]]:
    """Speaker id, screen text and narrator text of every line of the current scene."""
    scene = pack.scenes[state["scene"]]
    lines = [(s.speaker, s) for s in scene.segments if met(state, s.conditions)]
    lines += [(b.companion, b) for b in scene.banter
              if b.companion in state["party"] and met(state, b.conditions)]
    return [(who, line.display_text, line.tts_text or line.display_text) for who, line in lines]


def _slides(pack: Pack, state: dict) -> list[schemas.Variant]:
    return [next(v for v in slide.variants if met(state, v.conditions)) for slide in pack.epilogues.slides]


def _voice(pack: Pack, speaker: str) -> tuple[str, float | None]:
    """Voice role of a speaker and the speed override; the narrator reads for everyone else."""
    for character in [*pack.entities.npcs, *pack.entities.companions]:
        if character.id == speaker:
            return character.voice_role, getattr(character, "voice_speed", None)
    return NARRATOR_ROLE, None


def narration(pack: Pack, state: dict) -> list[tuple[str, str, float | None]]:
    """What is read aloud for this state, in the order it is shown: text, voice role, speed."""
    def narrated(text: str) -> tuple[str, str, None]:
        return text, NARRATOR_ROLE, None

    lines = [narrated(e["text"]) for e in state["last"] if e["type"] == "text" and e.get("read", True)]
    if state["combat"]:
        # The fight is introduced once; after that only the key moments are read.
        called = state["combat"].get("battle", {}).get("callouts")
        if called is None:
            lines.append(narrated(pack.encounters[state["combat"]["encounter"]].intro))
        else:
            lines += [narrated(text) for text in called]
    elif state["scene"] == EPILOGUE:
        lines += [narrated(v.tts_text or v.display_text) for v in _slides(pack, state)]
    else:
        lines += [(spoken, *_voice(pack, who)) for who, _, spoken in _segments(pack, state)]
    return lines


def view(pack: Pack, state: dict) -> dict:
    speakers = {c.id: c.name for c in [*pack.entities.npcs, *pack.entities.companions]}
    speakers |= {"narrator": "", "player": state["player"]["name"]}
    items = {item.id: item.name for item in pack.entities.items}
    factions = {faction.id: faction.name for faction in pack.world.factions}
    result = {
        "turn": state["turn"],
        "title": pack.manifest.title,
        "last": state["last"],
        "location": None,
        "segments": [],
        "choices": [],
        "combat": None,
        "epilogue": [],
        "status": {
            "name": state["player"]["name"],
            "level_up": {} if state["combat"] else _level_up(state),
            "level": state["player"]["level"],
            "xp": state["player"]["xp"],
            "honor": state["honor"],
            "silver": state["silver"],
            "items": [items[i] for i in state["items"]],
            "party": [
                {"name": speakers[c], "approval": state["approval"].get(c, 0)} for c in state["party"]
            ],
            "reputation": [{"name": factions[f], "value": v} for f, v in state["rep"].items()],
        },
    }
    if state["combat"]:
        encounter = pack.encounters[state["combat"]["encounter"]]
        result["location"] = "Duel" if encounter.mode == "duel" else "Battle"
        result["combat"] = {
            "intro": encounter.intro,
            "can_flee": bool(state["combat"]["flee"]),
            **battles.view(pack, state),
        }
    elif state["scene"] == EPILOGUE:
        result["location"] = "Epilogue"
        result["epilogue"] = [variant.display_text for variant in _slides(pack, state)]
    else:
        scene = pack.scenes[state["scene"]]
        result["location"] = scene.location
        result["segments"] = [
            {"speaker": speakers[who], "text": text} for who, text, _ in _segments(pack, state)
        ]
        for choice, open_ in _choices(pack, state):
            entry = {"id": choice.id, "label": choice.label, "available": open_}
            if not open_:
                entry["hint"] = choice.locked_hint
            if choice.check:
                entry["skill"] = choice.check.skill
                entry["chance"] = chance(check_bonus(pack, state, choice.check), choice.check.dc)
            if choice.cost:
                entry["cost"] = [f"{choice.cost.silver} silver"] if choice.cost.silver else []
                entry["cost"] += [items[i] for i in choice.cost.items]
            result["choices"].append(entry)
    result["narration"] = len(narration(pack, state))
    return result
