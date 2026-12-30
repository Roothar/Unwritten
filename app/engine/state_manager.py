"""SQLite storage. No SQL lives outside this module."""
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
