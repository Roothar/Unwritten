from pathlib import Path

from app.engine.validator import validate_pack

from test_validator import edit, pack  # noqa: F401  (fixture)


def codes(root: Path) -> set[str]:
    return {issue.code for issue in validate_pack(root).issues}


def first_choice(data):
    return data["scenes"][0]["choices"][0]


def test_unknown_scene_and_item(pack):  # noqa: F811
    edit(pack, "act_0/scenes/01.json", lambda d: first_choice(d)["on_success"].update(next="nowhere_01"))
    edit(pack, "story.json", lambda d: d["player"]["items"].append("ghost_item"))
    assert {"E204", "E202"} <= codes(pack)


def test_duel_needs_honor(pack):  # noqa: F811
    edit(pack, "act_0/scenes/01.json", lambda d: d["scenes"][0]["choices"][1].pop("conditions"))
    assert "E501" in codes(pack)


def test_unreachable_scene_and_dead_end(pack):  # noqa: F811
    def add(data):
        loop = {"id": "c_stay", "label": "Stay.", "effects": {"next": "island_01"}}
        data["scenes"].append({**data["scenes"][0], "id": "island_01", "choices": [loop]})

    edit(pack, "act_0/scenes/01.json", add)
    assert "E301" in codes(pack)


def test_reward_loop(pack):  # noqa: F811
    def loop(data):
        data["scenes"][0]["choices"][3]["effects"] = {"next": data["scenes"][0]["id"], "xp": 25}

    edit(pack, "act_0/scenes/01.json", loop)
    assert "E306" in codes(pack)


def test_overlapping_spawn(pack):  # noqa: F811
    edit(pack, "act_0/encounters.json", lambda d: d["encounters"][0]["enemies"][0].update(x=1, y=2))
    assert "E402" in codes(pack)
