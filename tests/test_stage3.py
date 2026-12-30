import pytest

from app.engine import battles, game, presets
from app.engine import combat_engine as combat
from app.engine.packs import load_pack
from tests.test_combat import PACKS, board, make


def test_smoke_hides_stacks_with_cover_and_drifts_away():
    archer, target = make("a", "hero", (0, 0), ranged="longbow"), make("b", "enemy", (3, 0))
    battle = board(archer, target, terrain={(3, 0): "half_cover"})
    plain = combat.odds(battle, archer, target, "shot")[0]
    combat.perform(battle, 1, "item", item="smoke_bomb", tile=(3, 0))
    assert combat.odds(battle, archer, target, "shot")[0] == plain - 20  # -40 together, not -20
    with pytest.raises(combat.ActionError):
        combat.perform(battle, 1, "item", item="smoke_bomb", tile=(3, 0))
    for _ in range(2 * presets.SMOKE_ROUNDS):
        combat.perform(battle, 1, "end")
    assert battle["smoke"] == []


def test_firecracker_breaks_poise_in_its_square_only_within_range():
    hero = make("a", "hero", (0, 0))
    near, far = make("b", "enemy", (3, 1)), make("c", "enemy", (7, 7))
    battle = board(hero, near, far)
    with pytest.raises(combat.ActionError):
        combat.perform(battle, 1, "item", item="firecracker", tile=(7, 7))
    combat.perform(battle, 1, "item", item="firecracker", tile=(3, 0))
    assert (near["poise"], far["poise"]) == (13 - presets.FIRECRACKER_POISE, 13)


def test_poison_hurts_at_the_start_of_a_turn_and_can_end_the_fight():
    hero, foe = make("a", "hero", (0, 0)), make("b", "enemy", (1, 0))
    battle = board(hero, foe)
    foe["poisoned"], foe["hp"] = presets.VENOM_TURNS, presets.VENOM_DAMAGE
    combat.perform(battle, 1, "end")
    assert foe["hp"] == 0 and battle["over"] == "win"


def test_venom_is_used_up_by_hits():
    hero, foe = make("a", "hero", (0, 0)), make("b", "enemy", (1, 0))
    battle = board(hero, foe)
    combat.perform(battle, 1, "item", item="blade_venom")
    assert hero["venom"] == presets.VENOM_HITS
    for seed in range(20):
        hero["ap"] = presets.AP_PER_TURN
        foe["hp"] = foe["max_hp"]
        combat.perform(battle, seed, "quick", target="b")
    assert hero["venom"] == 0


def _duel(skills):
    pack = load_pack(PACKS / "frost_gate_01")
    state = game.new_game(pack, 3, "A", dict.fromkeys(presets.ATTRIBUTES, 6), skills)
    state["combat"] = {"encounter": "enc_rowan_duel", "win": "@epilogue", "lose": "@epilogue", "flee": "@epilogue"}
    battles.start(pack, state, 3)
    return pack, state


def test_an_arrow_in_a_duel_costs_honour_once():
    pack, state = _duel({"ranged": 3, "bladework": 3})
    hero = combat.active(state["combat"]["battle"])
    assert hero["ranged"] == "longbow"
    assert battles.view(pack, state)["shot_cheats"]
    game.fight(pack, state, 3, "shot", target="foe0")
    assert state["honor"] == presets.DUEL_CHEAT_HONOR and state["flags"]["duel_cheated"]
    carried = state["items"].count("smoke_bomb")
    if state["combat"]:
        hero = combat.active(state["combat"]["battle"])
        game.fight(pack, state, 3, "item", item="smoke_bomb", tile=(hero["x"], hero["y"]))
        assert state["honor"] == presets.DUEL_CHEAT_HONOR and state["items"].count("smoke_bomb") == carried - 1


def test_the_cast_reads_its_own_lines_and_a_fight_reads_only_key_moments():
    pack = load_pack(PACKS / "frost_gate_01")
    state = game.new_game(pack, 3, "A", dict.fromkeys(presets.ATTRIBUTES, 6), {"bladework": 3, "perception": 3})
    roles = set()
    for scene_id, scene in pack.scenes.items():
        state["scene"] = scene_id
        roles |= {role for _, role, _ in game.narration(pack, state)}
    assert {"narrator_main", "companion_elena", "lord_cedric"} <= roles

    pack, state = _duel({"bladework": 3, "perception": 3})
    state["last"] = []
    assert [role for _, role, _ in game.narration(pack, state)] == ["narrator_main"]
    game.fight(pack, state, 3, "brace")
    if state["combat"]:
        assert pack.encounters["enc_rowan_duel"].intro not in [text for text, _, _ in game.narration(pack, state)]
