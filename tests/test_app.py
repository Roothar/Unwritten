from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_startup_prepares_data_and_serves_ui(tmp_path):
    with TestClient(create_app(Settings(data_dir=tmp_path))) as client:
        health = client.get("/api/health").json()
        assert health["status"] == "ok" and health["db_schema"] == 1
        assert "Unwritten" in client.get("/").text
    assert (tmp_path / "audio_cache").is_dir()
