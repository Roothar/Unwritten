import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.engine import game, studio
from app.main import create_app
from app.services import llm_service, pack_service

FROST = Path(__file__).parent.parent / "content" / "campaigns" / "frost_gate_01"
ATTRIBUTES = dict.fromkeys(("MGT", "AGI", "FOC", "CUN", "PRE", "RES"), 6)
SKILLS = {"etiquette": 2, "persuasion": 2, "perception": 2}

WORLD = {
    "world_bible.json": {
        "name": "Test Vale", "summary": "A valley.", "tone": ["quiet"], "facts": ["It rains."],
        "factions": [{"id": "wardens", "name": "Wardens", "description": "They keep the road."}],
    },
    "voice_cast.json": {"roles": {
        "narrator_main": {"provider": "kokoro", "voice_id": "bm_george", "speed": 1.0},
        "narrator_alt": {"provider": "kokoro", "voice_id": "bm_daniel", "speed": 1.0},
    }},
    "entities.json": {"npcs": [{"id": "warden", "name": "The Warden", "description": "Tired.",
                                "voice_role": "narrator_alt", "faction": "wardens"}]},
}
SCENE = {
    "id": "gate", "location": "Gate",
    "segments": [{"speaker": "narrator", "display_text": "You reach the gate of the valley and stop there."}],
    "choices": [{"id": "walk", "label": "Walk in.", "effects": {"next": "@epilogue", "honor_delta": 5}}],
}
GRAPH = {
    "story.json": {"start_scene": "gate", "player": {"silver": 5}, "flags": {},
                   "acts": [{"id": "act_0", "title": "One", "summary": "Arrive."}]},
    "epilogues.json": {"slides": [{"id": "end", "variants": [{"display_text": "The valley keeps its road."}]}]},
    "act_0/scenes/01_gate.json": {"scenes": [SCENE]},
}


def files(content: dict) -> str:
    return "Here you go:\n```json\n" + json.dumps({"files": content}) + "\n```"


def words(**changes) -> str:
    scene = SCENE | {"segments": [
        {"speaker": "warden", "display_text": "\"The road is open, traveller, but not for long today.\""}
    ]} | changes
    return json.dumps({"scenes": [scene]})


@pytest.fixture
def settings(tmp_path):
    return Settings(data_dir=tmp_path / "data")


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as client:
        yield client


def create(client, **brief) -> str:
    body = {"title": "Test Vale", "conflict": "Who holds the road?"} | brief
    response = client.post("/api/studio/drafts", json=body)
    assert response.status_code == 200, response.text
    return response.json()["id"]


def paste(client, draft, text) -> dict:
    response = client.post(f"/api/studio/drafts/{draft}/answer", json={"text": text})
    assert response.status_code == 200, response.text
    return response.json()


def test_a_world_from_form_to_game_by_copy_and_paste(client, settings):
    draft = create(client)
    url = f"/api/studio/drafts/{draft}"
    assert "STEP 1 of 3" in client.get(f"{url}/prompt").json()["text"]
    assert client.post(f"{url}/install", json={}).status_code == 400

    bad = WORLD | {"voice_cast.json": {"roles": {**WORLD["voice_cast.json"]["roles"],
                   "old": {"provider": "kokoro", "voice_id": "nobody", "speed": 1.0}}}}
    view = paste(client, draft, files(bad))
    assert view["stage"] == "world" and "voice_cast.json > old" in view["problem"]
    assert "not accepted" in client.get(f"{url}/prompt").json()["text"]
    assert paste(client, draft, files(WORLD))["stage"] == "graph"

    broken = GRAPH | {"act_0/scenes/01_gate.json": {"scenes": [
        SCENE | {"choices": [{"id": "walk", "label": "Walk.", "effects": {"next": "nowhere"}}]}]}}
    assert "nowhere" in paste(client, draft, files(broken))["problem"]
    view = paste(client, draft, files(GRAPH))
    assert view["stage"] == "dialogue" and view["installable"] and not view["problem"]

    cheating = [dict(SCENE["choices"][0], effects={"next": "@epilogue", "honor_delta": 25})]
    view = paste(client, draft, words(choices=cheating))
    assert "may change" in view["problem"] and view["scenes_written"] == 0
    view = paste(client, draft, words())
    assert view["stage"] == "done" and view["scenes_written"] == 1

    assert client.post(f"{url}/install", json={}).json()["version"] == "0.1.0"
    pack = pack_service.find_packs(settings)[("test_vale", "0.1.0")]
    assert pack.scenes["gate"].segments[0].speaker == "warden"
    assert client.get(f"{url}/export").status_code == 200

    # A change after installing goes in as a new version.
    edited = client.get(f"{url}/file", params={"name": "story.json"}).json()["text"].replace('"silver": 5', '"silver": 9')
    assert client.post(f"{url}/file", json={"name": "story.json", "text": edited}).json()["errors"] == 0
    assert client.post(f"{url}/install", json={}).json()["version"] == "0.1.1"
    assert client.delete(url).status_code == 200 and client.get(url).status_code == 404


def test_only_expected_files_are_written(client, settings):
    draft = create(client)
    for name in ("manifest.json", "../../escape.json", "act_0/scenes/a.json"):
        assert "not expected" in paste(client, draft, files({name: {}}))["problem"]
    assert "no JSON" in paste(client, draft, "sorry")["problem"]
    assert not list(settings.data_dir.rglob("escape.json"))
    assert client.get(f"/api/studio/drafts/{draft}/file", params={"name": "../draft.json"}).status_code == 404
    assert client.get("/api/studio/drafts/..%2F..").status_code == 404
    assert client.post("/api/studio/drafts", content=b"title=x", headers={"Content-Type": "text/plain"}).status_code == 422


def test_a_retry_can_take_a_file_back(client):
    draft = create(client)
    paste(client, draft, files(WORLD))
    doubled = GRAPH | {"act_0/scenes/02_again.json": GRAPH["act_0/scenes/01_gate.json"]}
    assert "already used" in paste(client, draft, files(doubled))["problem"]
    assert paste(client, draft, files({"act_0/scenes/02_again.json": {}}))["stage"] == "dialogue"


def test_a_storyline_in_the_frost_gate_world(client, settings):
    draft = create(client, kind="storyline", world_id="frost_gate_01", title="Second Road")
    url = f"/api/studio/drafts/{draft}"
    request = client.get(f"{url}/prompt").json()["text"]
    assert "STEP 2 of 3" in request and "lord_cedric" in request

    clash = GRAPH | {"entities.json": {"npcs": [dict(WORLD["entities.json"]["npcs"][0], id="lord_cedric",
                                                    faction="house_halden")]}}
    assert "already has a character" in paste(client, draft, files(clash))["problem"]
    client.post(f"{url}/file", json={"name": "entities.json", "text": "{}"})
    assert client.get(url).json()["stage"] == "dialogue"
    paste(client, draft, words(segments=[{"speaker": "lord_cedric", "display_text": "\"You again. The gate has not forgotten you.\""}]))
    assert client.post(f"{url}/install", json={}).status_code == 200

    pack = pack_service.find_packs(settings)[("second_road", "0.1.0")]
    assert pack.world.name and "elena" in {c.id for c in pack.entities.companions}
    state = game.new_game(pack, 1, "A", ATTRIBUTES, SKILLS)
    assert game.view(pack, state)["segments"][0]["speaker"] == "Lord Cedric Halden"
    assert [r for r in client.get("/api/library").json() if r["id"] == "second_road"][0]["kind"] == "storyline"


def test_storyline_import_needs_its_world(tmp_path):
    source = Settings(data_dir=tmp_path / "a")
    with TestClient(create_app(source)) as client:
        draft = create(client, kind="storyline", world_id="frost_gate_01", title="Second Road")
        paste(client, draft, files(GRAPH))
        exported = client.get(f"/api/studio/drafts/{draft}/export").content
    upload = {"Content-Type": "application/octet-stream"}
    bare = Settings(data_dir=tmp_path / "b", bundled_packs=tmp_path / "none")
    with TestClient(create_app(bare)) as client:
        refused = client.post("/api/library/import", content=exported, headers=upload)
        assert refused.status_code == 400 and "Import the world first" in refused.json()["detail"]["message"]
        world = tmp_path / "world.zip"
        pack_service.export(FROST, world)
        client.post("/api/library/import", content=world.read_bytes(), headers=upload)
        assert client.post("/api/library/import", content=exported, headers=upload).status_code == 200
        kept = client.delete("/api/library/frost_gate_01/0.1.0")
        assert kept.status_code == 400 and "Second Road" in kept.json()["detail"]
        assert client.delete("/api/library/second_road/0.1.0").status_code == 200
        assert client.delete("/api/library/frost_gate_01/0.1.0").status_code == 200


def wait(client, draft) -> dict:
    for _ in range(200):
        view = client.get(f"/api/studio/drafts/{draft}").json()
        if not view["running"]:
            return view
        time.sleep(0.02)
    raise AssertionError("still writing")


def test_model_server_writes_and_repairs(tmp_path, monkeypatch):
    answers = [files(WORLD), "not json", files(GRAPH), words()]
    asked = []

    def complete(self, system, user):
        asked.append(user)
        return answers.pop(0)

    monkeypatch.setattr(llm_service.LLM, "complete", complete)
    with TestClient(create_app(Settings(data_dir=tmp_path, llm_base_url="http://model:1234/v1"))) as client:
        draft = create(client)
        client.post(f"/api/studio/drafts/{draft}/generate", json={})
        view = wait(client, draft)
    assert view["stage"] == "done" and not answers
    assert "no JSON" in asked[2]


def test_model_server_gives_up_after_three_bad_answers(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(llm_service.LLM, "complete", lambda *a: calls.append(1) or "nothing")
    with TestClient(create_app(Settings(data_dir=tmp_path, llm_base_url="http://model:1234/v1"))) as client:
        draft = create(client)
        client.post(f"/api/studio/drafts/{draft}/generate", json={})
        view = wait(client, draft)
    assert len(calls) == 3 and view["stage"] == "world" and view["problem"]


def test_no_model_server_means_copy_and_paste(client):
    draft = create(client)
    assert client.get("/api/studio").json()["model_server"] is False
    assert client.post(f"/api/studio/drafts/{draft}/generate", json={}).status_code == 400
    assert "world_bible.json" in client.get("/api/studio/schema").json()


def test_answers_drop_nulls_and_empty_lists():
    assert studio.read_answer('x {"a": null, "b": [], "c": [{"d": null}]} y') == {"c": [{}]}
