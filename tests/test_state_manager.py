import pytest

from app.engine import state_manager


def test_migrate_creates_database_in_wal_mode(tmp_path):
    db = tmp_path / "saves" / "game.db"
    assert state_manager.migrate(db) == 1
    assert state_manager.schema_version(db) == 1
    with state_manager.connect(db) as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_migrate_twice_keeps_data(tmp_path):
    db = tmp_path / "game.db"
    state_manager.migrate(db)
    with state_manager.connect(db) as conn:
        conn.execute(
            "INSERT INTO saves (name, engine_version, pack_id, pack_version, pack_hash, rng_seed, state_json)"
            " VALUES ('a', '0.1.0', 'p', '0.1.0', 'h', ?, '{}')",
            (str(2**64 - 1),),
        )
    state_manager.migrate(db)
    with state_manager.connect(db) as conn:
        assert conn.execute("SELECT rng_seed FROM saves").fetchone()[0] == str(2**64 - 1)


def test_newer_database_is_refused(tmp_path):
    db = tmp_path / "game.db"
    state_manager.migrate(db)
    with state_manager.connect(db) as conn:
        conn.execute("PRAGMA user_version = 99")
    with pytest.raises(RuntimeError):
        state_manager.migrate(db)
