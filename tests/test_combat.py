from pathlib import Path

import pytest

from app.engine import battles, enemy_ai, game, presets
from app.engine import combat_engine as combat
from app.engine.packs import load_pack
from tests import sim

PACKS = Path(__file__).parent.parent / "content" / "campaigns"
EVEN = dict.fromkeys(presets.ATTRIBUTES, 5)


def make(uid, side, tile, **options):
    options.setdefault("melee", "katana")
    return combat.unit(uid, side, uid, tile, dict(EVEN), hp=20, max_hp=20, max_poise=13, **options)


def board(*units, terrain=None, seed=1, width=8, height=8):
    battle = combat.new_battle("test", 1, width, height, terrain or {}, list(units), seed)
    battle["order"] = [u["id"] for u in units]  # fixed turn order for the test
    battle["current"] = 0
    for u in units:
        u["ap"] = presets.AP_PER_TURN
    return battle


def test_hit_chance_follows_stance_flank_and_cover():
    hero, foe = make("a", "hero", (2, 2)), make("b", "enemy", (3, 2))
    battle = board(hero, foe)
    assert combat.odds(battle, hero, foe, "quick") == (70, 5)
    assert combat.odds(battle, hero, foe, "heavy") == (60, 5)
    foe["stance"] = "high"
    assert combat.odds(battle, hero, foe, "quick")[0] == 85
    foe["stance"], foe["braced"] = "guard", True
    assert combat.odds(battle, hero, foe, "quick")[0] == 40

    ally = make("c", "hero", (4, 2))
    foe = make("b", "enemy", (3, 2))
    assert combat.odds(board(hero, foe, ally), hero, foe, "quick") == (80, 15)

    archer, target = make("a", "hero", (0, 0), ranged="longbow"), make("b", "enemy", (4, 0))
    assert combat.odds(board(archer, target, terrain={(4, 0): "half_cover"}), archer, target, "shot")[0] == 45


def test_full_cover_blocks_shots_and_walking():
    archer, target = make("a", "hero", (0, 0), ranged="longbow"), make("b", "enemy", (4, 0))
    battle = board(archer, target, terrain={(2, 0): "full_cover"})
    assert not combat.can_target(battle, archer, target, "shot")
    assert (2, 0) not in combat.reachable(battle, archer)


def test_spear_reaches_two_in_a_line_and_controls_that_ground():
    hero, spear = make("a", "hero", (0, 0)), make("b", "enemy", (4, 0), melee="spear")
    battle = board(hero, spear)
    assert combat.melee_reaches(battle, "spear", (4, 0), (2, 0))
    assert not combat.melee_reaches(battle, "spear", (4, 0), (3, 1))
    assert combat.reachable(battle, hero)[(2, 0)][0] == 3  # the second tile costs 2 AP


def test_move_attack_and_flow_step():
    hero, foe = make("a", "hero", (0, 0)), make("b", "enemy", (2, 0))
    battle = board(hero, foe)
    combat.perform(battle, 1, "move", tile=(1, 0))
    combat.perform(battle, 1, "quick", target="b")
    assert hero["ap"] == 1 and hero["free_step"]
    assert combat.reachable(battle, hero)[(1, 1)][0] == 0
    with pytest.raises(combat.ActionError):
        combat.perform(battle, 1, "quick", target="b")


def test_leaving_reach_draws_a_strike_unless_in_flow():
    for stance, strikes in (("guard", True), ("flow", False)):
        hero, foe = make("a", "hero", (1, 0)), make("b", "enemy", (2, 0))
        battle = board(hero, foe)
        hero["stance"] = stance
        combat.perform(battle, 1, "move", tile=(0, 0))
        assert foe["reaction"] is not strikes


def test_stagger_costs_ap_then_grants_poise_immunity():
    hero, foe = make("a", "hero", (0, 0)), make("b", "enemy", (1, 0))
    battle = board(hero, foe)
    combat._lose_poise(battle, foe, 99)
    assert foe["execution"] and foe["stagger"] == 1
    combat.perform(battle, 1, "end")
    assert foe["ap"] == 2 + presets.AP_CARRY and foe["stagger"] == 2
    combat.perform(battle, 1, "end")
    assert foe["poise"] == 13 and foe["steadied"] == 2
    combat._lose_poise(battle, foe, 99)
    assert foe["poise"] == 13


@pytest.mark.parametrize("encounter", sorted(sim.PACK.encounters))
def test_every_encounter_finishes_and_replays(encounter):
    for seed in range(5):
        first = sim.fight(encounter, seed)
        assert first[0] in ("win", "lose")
        assert sim.fight(encounter, seed) == first


def test_shinobi_and_minion_work():
    hero = make("a", "hero", (0, 0))
    foe = make("b", "enemy", (5, 0), melee="dagger", ai="shinobi")
    battle = board(foe, hero)
    enemy_ai.take_turn(battle, 1)
    assert combat.distance(combat.pos(foe), combat.pos(hero)) == 1


def test_a_won_fight_moves_the_story_on_and_keeps_wounds():
    pack = load_pack(PACKS / "frost_gate_01")
    state = game.new_game(pack, 1, "A", dict.fromkeys(presets.ATTRIBUTES, 6), {"bladework": 3, "perception": 3})
    state["combat"] = {"encounter": "enc_warehouse_skirmish", "win": game.EPILOGUE, "lose": game.EPILOGUE,
                       "flee": None}
    battles.start(pack, state, 1)
    battle = state["combat"]["battle"]
    for u in battle["units"]:
        if u["side"] == "enemy":
            u["hp"] = 0
    battle["units"][0]["hp"] = 1
    battle["over"] = "win"
    game.fight(pack, state, 1, "end")
    assert state["combat"] is None and state["scene"] == game.EPILOGUE
    assert state["hp"]["player"] == 16  # back up to half of 32


def test_fight_over_http(tmp_path):
    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.engine import state_manager
    from app.main import create_app

    settings = Settings(data_dir=tmp_path)
    with TestClient(create_app(settings)) as client:
        body = {"pack_id": "frost_gate_01", "name": "A", "skills": {"bladework": 3, "perception": 3},
                "attributes": dict.fromkeys(presets.ATTRIBUTES, 6)}
        first = client.post("/api/games", json=body).json()
        url = f"/api/games/{first['id']}"
        # A save made before combat existed: a fight is waiting and there is no board yet.
        save = state_manager.load_save(settings.db_path, first["id"])
        old = save["state"] | {"combat": {"encounter": "enc_rowan_duel", "win": "@epilogue",
                                          "lose": "@epilogue", "flee": "@epilogue"}}
        del old["hp"], old["attempts"]
        assert state_manager.update_save(settings.db_path, first["id"], 0, old)

        shown = client.get(url).json()
        assert shown["combat"]["width"] == 6 and shown["combat"]["can_flee"]
        assert client.get(url).json() == shown  # opening twice gives the same board
        after = client.post(f"{url}/combat", json={"turn": shown["turn"], "type": "end"})
        assert after.status_code == 200
        turn = after.json()["turn"]
        assert client.post(f"{url}/combat", json={"turn": turn, "type": "move", "x": 99, "y": 0}).status_code == 400
        done = client.post(f"{url}/combat", json={"turn": turn, "type": "flee"}).json()
        assert done["combat"] is None and done["status"]["honor"] == -25
