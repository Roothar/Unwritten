import io
import json
import random
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.engine import game
from app.main import create_app
from app.services import pack_service

SOURCE = Path(__file__).parent.parent / "content" / "campaigns" / "frost_gate_01"
UPLOAD = {"Content-Type": "application/octet-stream"}
ATTRIBUTES = dict.fromkeys(("MGT", "AGI", "FOC", "CUN", "PRE", "RES"), 6)
SKILLS = {"etiquette": 2, "persuasion": 2, "perception": 2}


def archive(prefix="", change=None, extra=None) -> bytes:
    """The Prologue zipped; `change` edits the manifest, `extra` adds raw entries."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as out:
        for path in sorted(SOURCE.rglob("*")):
            if not path.is_file():
                continue
            name = path.relative_to(SOURCE).as_posix()
            data = path.read_bytes()
            if name == "manifest.json" and change:
                manifest = json.loads(data)
                change(manifest)
                data = json.dumps(manifest)
            out.writestr(prefix + name, data)
        for name, data in (extra or {}).items():
            out.writestr(name, data)
    return buffer.getvalue()


@pytest.fixture
def settings(tmp_path):
    """A server with no campaign of its own, so everything comes from import."""
    return Settings(data_dir=tmp_path / "data", bundled_packs=tmp_path / "none")


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as client:
        yield client


def send(client, data, path="import"):
    return client.post(f"/api/library/{path}", content=data, headers=UPLOAD)


def leftovers(settings):
    return [p for p in settings.data_dir.rglob("*") if p.name.startswith((".import-", ".upload-"))]


def test_check_shows_a_summary_and_installs_nothing(client, settings):
    summary = send(client, archive(), "check").json()
    assert summary["status"] == "new" and summary["title"] == "The Frost Gate"
    assert summary["images_missing"] == summary["images_wanted"] > 0
    assert summary["warnings"] and "W201" in summary["report"]
    assert client.get("/api/library").json() == []
    assert not leftovers(settings)


def test_import_export_and_remove(client, settings):
    assert send(client, archive(prefix="frost_gate_01/")).status_code == 200  # a zipped folder
    assert [p["id"] for p in client.get("/api/packs").json()] == ["frost_gate_01"]
    assert send(client, archive()).json()["status"] == "installed"

    exported = client.get("/api/library/frost_gate_01/0.1.0/export")
    assert 'filename="frost_gate_01-0.1.0.unwritten"' in exported.headers["content-disposition"]
    assert send(client, exported.content, "check").json()["status"] == "installed"

    changed = archive(change=lambda m: m.update(title="Other"))
    refused = send(client, changed)
    assert refused.status_code == 400 and "Raise the version" in refused.json()["detail"]["message"]
    assert send(client, archive(change=lambda m: m.update(version="0.2.0"))).status_code == 200
    assert client.get("/api/packs").json()[0]["version"] == "0.2.0"

    assert client.delete("/api/library/frost_gate_01/0.2.0").status_code == 200
    assert client.delete("/api/library/frost_gate_01/0.1.0").status_code == 200
    assert client.get("/api/library").json() == []
    assert not leftovers(settings)


def test_built_in_campaign_stays(tmp_path):
    with TestClient(create_app(Settings(data_dir=tmp_path))) as client:
        assert client.get("/api/library").json()[0]["bundled"]
        assert client.delete("/api/library/frost_gate_01/0.1.0").status_code == 400
        assert send(client, archive()).json()["status"] == "installed"


@pytest.mark.parametrize(("data", "expected"), [
    (b"not a zip", "not a ZIP"),
    (archive(extra={"../evil.json": "{}"}), "Unsafe path"),
    (archive(extra={"/evil.json": "{}"}), "Unsafe path"),
    (archive(extra={"run.py": "print()"}), "Only JSON and image"),
    (archive(extra={"act_0/.hidden.json": "{}"}), "Hidden files"),
    (archive(extra={"notes.json": "{}"}), "did not pass"),
    (archive(change=lambda m: m.update(format_version="2.0")), "did not pass"),
    (archive(change=lambda m: m.update(id="../up")), "did not pass"),
])
def test_bad_archives_leave_no_trace(client, settings, data, expected):
    response = send(client, data)
    assert response.status_code == 400 and expected in response.json()["detail"]["message"]
    assert client.get("/api/library").json() == []
    assert not leftovers(settings) and not list(settings.data_dir.rglob("*.json"))


def test_links_and_size_limits(client, monkeypatch):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as out:
        link = zipfile.ZipInfo("images/x.png")
        link.external_attr = 0o120777 << 16
        out.writestr(link, "/etc/passwd")
    assert "Links" in send(client, buffer.getvalue()).json()["detail"]["message"]
    monkeypatch.setattr(pack_service, "MAX_UNPACKED_BYTES", 1000)
    assert "when unpacked" in send(client, archive()).json()["detail"]["message"]
    monkeypatch.setattr(pack_service, "MAX_ARCHIVE_BYTES", 1000)
    assert send(client, archive()).status_code == 413


def test_upload_type_is_required(client):
    assert client.post("/api/library/import", content=archive()).status_code == 415


def test_imported_prologue_reaches_every_ending(client, settings):
    """Stage 4: played from the installed copy, all three finales lead to the epilogue."""
    assert send(client, archive()).status_code == 200
    body = {"pack_id": "frost_gate_01", "name": "Envoy", "attributes": ATTRIBUTES, "skills": SKILLS}
    assert client.post("/api/games", json=body).status_code == 200
    pack = pack_service.find_packs(settings)[("frost_gate_01", "0.1.0")]
    endings = set()
    for seed in range(400):
        pick = random.Random(seed)
        state = game.new_game(pack, seed, "A", ATTRIBUTES, SKILLS)
        for _ in range(500):
            if state["scene"] == game.EPILOGUE and not state["combat"]:
                endings.add(state["flags"]["main_frost_gate_holder"])
                break
            if state["combat"]:
                results = [r for r in game.COMBAT_RESULTS if state["combat"][r]]
                game.resolve_combat(pack, state, seed, pick.choice(results))
            else:
                options = [c["id"] for c in game.view(pack, state)["choices"] if c["available"]]
                game.choose(pack, state, seed, pick.choice(options))
    assert endings == set(pack.story.flags["main_frost_gate_holder"].values)
