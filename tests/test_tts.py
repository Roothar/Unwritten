from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.engine import presets
from app.main import create_app
from app.services.tts_service import Narrator, spoken_text


def test_pronunciation_changes_whole_words_only():
    assert spoken_text("Ash and ashes, Ash.", {"Ash": "Esh"}) == "Esh and ashes, Esh."


def test_a_line_is_synthesised_once(tmp_path, monkeypatch):
    narrator = Narrator(tmp_path, tmp_path / "cache")
    made = []
    monkeypatch.setattr(narrator, "_synthesise", lambda *args: made.append(args) or (None, 1))
    monkeypatch.setattr(narrator, "_write", lambda target, *audio: (
        target.parent.mkdir(parents=True), target.write_bytes(b"x")))
    first = narrator.speak("pack", "bm_george", 0.98, "Snow.")
    assert narrator.speak("pack", "bm_george", 0.98, "Snow.") == first and len(made) == 1
    assert narrator.path("pack", "bm_george", 1.0, "Snow.") != first


def test_audio_is_only_for_lines_of_the_game(tmp_path, monkeypatch):
    def speak(self, campaign, voice, speed, text):
        path = Path(tmp_path) / "line.ogg"
        path.write_bytes(text.encode())
        return path

    monkeypatch.setattr(Narrator, "speak", speak)
    with TestClient(create_app(Settings(data_dir=tmp_path, tts_model_dir=tmp_path))) as client:
        assert client.get("/api/narrator").json() == {"available": False}
        body = {"pack_id": "frost_gate_01", "name": "A", "skills": {"bladework": 3, "perception": 3},
                "attributes": dict.fromkeys(presets.ATTRIBUTES, 6)}
        game = client.post("/api/games", json=body).json()
        url = f"/api/games/{game['id']}/audio"
        assert game["narration"] == len(game["segments"])
        assert client.get(f"{url}/0?turn=0").content == game["segments"][0]["text"].encode()
        assert client.get(f"{url}/{game['narration']}?turn=0").status_code == 404
        assert client.get(f"{url}/0?turn=5").status_code == 409
