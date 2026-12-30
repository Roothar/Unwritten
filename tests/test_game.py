import random
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.engine import game, schemas
from app.engine.packs import load_pack
from app.main import create_app

PACKS = Path(__file__).parent.parent / "content" / "campaigns"
ATTRIBUTES = dict.fromkeys(("MGT", "AGI", "FOC", "CUN", "PRE", "RES"), 6)
SKILLS = {"etiquette": 2, "persuasion": 2, "perception": 2}


@pytest.fixture(scope="module")
def frost():
    return load_pack(PACKS / "frost_gate_01")


def test_check_math():
    assert game.chance(2 + 3, 13) == 65
    assert game.chance(-10, 19) == 5 and game.chance(20, 10) == 95
    assert game.passes(20, -10, 19) and not game.passes(1, 30, 10)


def test_conditions(frost):
    state = game.new_game(frost, 1, "A", ATTRIBUTES, SKILLS)
    assert game.met(state, schemas.Conditions(min_honor=0, in_party="elena"))
    assert not game.met(state, schemas.Conditions(flags={"bg_envoy": True}))
    assert game.met(state, schemas.Conditions(any_of=[{"min_honor": 50}, {"min_silver": 1}]))


def test_character_points_are_checked(frost):
    with pytest.raises(game.ActionError):
        game.new_game(frost, 1, "A", ATTRIBUTES | {"MGT": 8}, SKILLS)
    with pytest.raises(game.ActionError):
        game.new_game(frost, 1, "A", ATTRIBUTES, {"etiquette": 6})


def test_random_playthroughs_reach_the_epilogue(frost):
    """No dead ends and no crashes, whatever the player picks."""
    for seed in range(400):
        pick = random.Random(seed)
        state = game.new_game(frost, seed, "A", ATTRIBUTES, SKILLS)
        for _ in range(500):
            shown = game.view(frost, state)
            if state["scene"] == game.EPILOGUE and not state["combat"]:
                assert len(shown["epilogue"]) == len(frost.epilogues.slides)
                break
            if state["combat"]:
                # Fights are covered in test_combat.py; here any result may follow.
                results = [r for r in game.COMBAT_RESULTS if state["combat"][r]]
                game.resolve_combat(frost, state, seed, pick.choice(results))
            else:
                open_ = [c["id"] for c in shown["choices"] if c["available"]]
                assert open_, state["scene"]
                game.choose(frost, state, seed, pick.choice(open_))
        else:
            pytest.fail(f"seed {seed} never finished")


def test_play_and_reload_over_http(tmp_path):
    with TestClient(create_app(Settings(data_dir=tmp_path))) as client:
        assert [p["id"] for p in client.get("/api/packs").json()] == ["frost_gate_01"]
        body = {"pack_id": "frost_gate_01", "name": "Envoy", "attributes": ATTRIBUTES, "skills": SKILLS}
        first = client.post("/api/games", json=body).json()
        url = f"/api/games/{first['id']}"
        action = {"turn": 0, "choice_id": first["choices"][0]["id"]}
        second = client.post(f"{url}/choose", json=action).json()
        assert second["turn"] == 1
        assert client.post(f"{url}/choose", json=action).status_code == 409
        assert client.get(url).json() == second
        assert client.get("/api/saves").json()[0]["id"] == first["id"]
