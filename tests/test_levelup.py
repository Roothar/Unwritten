from pathlib import Path

import pytest

from app.engine import game
from app.engine.packs import load_pack

ATTRIBUTES = dict.fromkeys(("MGT", "AGI", "FOC", "CUN", "PRE", "RES"), 6)
SKILLS = {"etiquette": 2, "persuasion": 2, "perception": 2}


@pytest.fixture(scope="module")
def frost():
    return load_pack(Path(__file__).parent.parent / "content" / "campaigns" / "frost_gate_01")


def test_points_come_with_levels_and_are_spent_once(frost):
    state = game.new_game(frost, 1, "A", dict(ATTRIBUTES), dict(SKILLS))
    with pytest.raises(game.ActionError):
        game.train(frost, state, 1, "skill", "stealth")
    state["player"]["level"] = 2
    assert game.points(state) == {"skill": 2, "attribute": 1}
    game.train(frost, state, 1, "skill", "stealth")
    game.train(frost, state, 1, "attribute", "RES")
    assert state["player"]["skills"]["stealth"] == 1 and state["player"]["attributes"]["RES"] == 7
    with pytest.raises(game.ActionError):
        game.train(frost, state, 1, "attribute", "RES")
    assert game.view(frost, state)["status"]["level_up"]["skill"]["points"] == 1
    assert state["turn"] == 2


def test_limits(frost):
    state = game.new_game(frost, 1, "A", dict(ATTRIBUTES), dict(SKILLS))
    state["player"]["level"] = 3
    state["player"]["skills"]["etiquette"] = 6
    for kind, name in (("skill", "etiquette"), ("skill", "flying"), ("luck", "RES")):
        with pytest.raises(game.ActionError):
            game.train(frost, state, 1, kind, name)
    options = game.view(frost, state)["status"]["level_up"]["skill"]["options"]
    assert "etiquette" not in [o["id"] for o in options]
