import json
import re
from pathlib import Path

import pytest

from app.engine.validator import validate_pack
from app.tools.validate_pack import main

DOC = (Path(__file__).parent.parent / "docs" / "CONTENT_FORMAT.md").read_text(encoding="utf-8")
EXAMPLES = [json.loads(block) for block in re.findall(r"```json\n(.*?)```", DOC, re.DOTALL)]


def example(key: str) -> dict:
    return next(block for block in EXAMPLES if key in block)


# Scenes the documentation example points at without spelling them out.
STUB_SCENES = (
    "courtyard_arrival", "frost_gate_ultimatum", "courtyard_arrival_duel_won",
    "capture_cell_01", "frost_gate_disgrace",
)


def stub(scene_id: str) -> dict:
    ending = {"next": "@epilogue", "set_flags": {"main_frost_gate_holder": "beatrice"}}
    return {
        "id": scene_id,
        "location": "Frost Gate",
        "segments": [{"speaker": "narrator", "display_text": "Snow covers the road while the watch changes above you."}],
        "choices": [{"id": "c_end", "label": "Go on.", "effects": ending}],
    }


@pytest.fixture
def pack(tmp_path):
    """A world pack built from the documentation examples."""
    files = {
        "manifest.json": example("format"),
        "world_bible.json": example("factions"),
        "voice_cast.json": example("roles"),
        "entities.json": example("npcs"),
        "story.json": example("start_scene"),
        "act_0/scenes/01.json": example("scenes"),
        "act_0/encounters.json": example("encounters"),
        "epilogues.json": example("slides"),
    }
    files["story.json"] = {**files["story.json"], "start_scene": "frost_gate_checkpoint_01"}
    files["act_0/scenes/02.json"] = {"scenes": [stub(scene_id) for scene_id in STUB_SCENES]}
    root = tmp_path / "frost_gate_01"
    for name, data in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
    return root


def edit(root: Path, name: str, change) -> None:
    data = json.loads((root / name).read_text(encoding="utf-8"))
    change(data)
    (root / name).write_text(json.dumps(data), encoding="utf-8")


def found(root: Path) -> list[tuple[str, str]]:
    return [(issue.code, issue.path) for issue in validate_pack(root).issues]


def test_documentation_examples_are_valid(pack):
    report = validate_pack(pack)
    # The example declares flags that only its omitted scenes would read.
    assert {issue.code for issue in report.issues} <= {"W201"}, report.render()
    assert (report.pack_id, report.version) == ("frost_gate_01", "0.1.0")


def test_report_points_at_scene_and_choice(pack):
    edit(pack, "act_0/scenes/01.json", lambda d: d["scenes"][0]["choices"][0]["check"].update(dc=12))
    report = validate_pack(pack)
    assert found(pack) == [("E104", "act_0/scenes/01.json > frost_gate_checkpoint_01 > c_etiquette > check.dc")]
    assert report.render().startswith("UNWRITTEN VALIDATION REPORT: frost_gate_01 0.1.0\n1 error, 0 warnings")


def test_unknown_and_missing_fields(pack):
    def change(data):
        data["sumary"] = data.pop("summary")

    edit(pack, "world_bible.json", change)
    assert sorted(found(pack)) == [("E102", "world_bible.json > summary"), ("E103", "world_bible.json > sumary")]


@pytest.mark.parametrize(
    "change",
    [
        lambda c: c.pop("effects"),
        lambda c: c["effects"].update(next="arrival"),
        lambda c: c["effects"].pop("on_combat_lose"),
        lambda c: c.update(label=None),
        lambda c: c["effects"].update(honor_delta=40),
        lambda c: c["effects"].update(honor_delta="10"),
        lambda c: c["effects"].update(give_items=[]),
    ],
)
def test_broken_choice_is_rejected(pack, change):
    edit(pack, "act_0/scenes/01.json", lambda d: change(d["scenes"][0]["choices"][1]))
    codes = [code for code, _ in found(pack)]
    assert len(codes) == 1 and codes[0] in {"E102", "E104"}, codes


def test_item_type_decides_allowed_fields(pack):
    edit(pack, "entities.json", lambda d: d["items"][2].update(base="katana"))
    assert found(pack) == [("E103", "entities.json > ash_travel_seal > base")]


def test_world_needs_both_narrators(pack):
    edit(pack, "voice_cast.json", lambda d: d["roles"].pop("narrator_alt"))
    assert found(pack) == [("E104", "voice_cast.json")]


@pytest.mark.parametrize("text", ['{"a": 1,}', '{"a": 1, "a": 2}', '{"a": NaN}', "[" * 100_000])
def test_invalid_json(pack, text):
    (pack / "story.json").write_text(text, encoding="utf-8")
    assert found(pack) == [("E101", "story.json")]


def test_unexpected_files_and_images(pack):
    (pack / "images" / "portraits").mkdir(parents=True)
    (pack / "images" / "style_reference.png").write_bytes(b"png")
    (pack / "images" / "portraits" / "elena.png").write_bytes(b"png")
    (pack / "act_0" / "scene.json").write_text("{}", encoding="utf-8")
    assert found(pack) == [("E106", "act_0/scene.json")]


def test_links_are_rejected(pack, tmp_path):
    outside = tmp_path / "secret.json"
    outside.write_text("{}", encoding="utf-8")
    (pack / "story.json").unlink()
    (pack / "story.json").symlink_to(outside)
    assert found(pack) == [("E106", "story.json")]


def test_partial_pack_only_warns_about_missing_files(pack, capsys):
    (pack / "story.json").unlink()
    assert found(pack) == [("E105", "story.json")]
    assert main(["--partial", str(pack)]) == 0
    assert "W105 story.json" in capsys.readouterr().out
    assert main([str(pack)]) == 1
