"""SQLite storage. No SQL lives outside this module."""
import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

# Append new scripts; never edit a shipped one. PRAGMA user_version counts applied scripts.
MIGRATIONS: tuple[str, ...] = (
    """
    CREATE TABLE saves (
        id             INTEGER PRIMARY KEY,
        name           TEXT NOT NULL,
        created_at     TEXT NOT NULL DEFAULT (datetime('now')),
        updated_at     TEXT NOT NULL DEFAULT (datetime('now')),
        engine_version TEXT NOT NULL,
        pack_id        TEXT NOT NULL,
        pack_version   TEXT NOT NULL,
        pack_hash      TEXT NOT NULL,
        rng_seed       TEXT NOT NULL,
        state_json     TEXT NOT NULL
    );
    """,
)


@contextmanager
def connect(db_path: Path) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        with conn:
            yield conn
    finally:
        conn.close()


def schema_version(db_path: Path) -> int:
    with connect(db_path) as conn:
        return conn.execute("PRAGMA user_version").fetchone()[0]


def migrate(db_path: Path) -> int:
    """Create or upgrade the database and return its schema version."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with connect(db_path) as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        current = conn.execute("PRAGMA user_version").fetchone()[0]
        if current > len(MIGRATIONS):
            raise RuntimeError(f"database schema {current} is newer than this server supports")
        for number, script in enumerate(MIGRATIONS[current:], start=current + 1):
            conn.executescript(f"BEGIN;\n{script}\nPRAGMA user_version = {number};\nCOMMIT;")
    return len(MIGRATIONS)


def create_save(db_path: Path, name: str, engine_version: str, pack_id: str, pack_version: str,
                pack_hash: str, rng_seed: int, state: dict) -> int:
    with connect(db_path) as conn:
        return conn.execute(
            "INSERT INTO saves (name, engine_version, pack_id, pack_version, pack_hash, rng_seed, state_json)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (name, engine_version, pack_id, pack_version, pack_hash, str(rng_seed), json.dumps(state)),
        ).lastrowid


def load_save(db_path: Path, save_id: int) -> dict | None:
    with connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM saves WHERE id = ?", (save_id,)).fetchone()
    if row is None:
        return None
    save = dict(row)
    save["rng_seed"] = int(save["rng_seed"])
    save["state"] = json.loads(save.pop("state_json"))
    return save


def update_save(db_path: Path, save_id: int, previous_turn: int, state: dict) -> bool:
    """Store a new state only if the save is still at `previous_turn`."""
    with connect(db_path) as conn:
        done = conn.execute(
            "UPDATE saves SET state_json = ?, updated_at = datetime('now')"
            " WHERE id = ? AND json_extract(state_json, '$.turn') = ?",
            (json.dumps(state), save_id, previous_turn),
        )
        return done.rowcount == 1


def list_saves(db_path: Path) -> list[dict]:
    with connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT id, name, pack_id, pack_version, updated_at FROM saves ORDER BY updated_at DESC, id DESC"
        ).fetchall()
    return [dict(row) for row in rows]
