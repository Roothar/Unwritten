"""Seeded randomness (docs/RULES.md section 2). The only source of dice in the engine."""
import hashlib
import secrets

SEED_BITS = 64


def new_seed() -> int:
    """Seed for a new game. Unsigned 64-bit, so it does not fit a SQLite INTEGER."""
    return secrets.randbits(SEED_BITS)


def roll(seed: int, key: str, sides: int) -> int:
    """Return a number from 1 to `sides`, fully determined by seed and key."""
    if sides < 1:
        raise ValueError("sides must be at least 1")
    digest = hashlib.sha256(f"{seed}:{key}".encode()).digest()
    return int.from_bytes(digest[:8], "big") % sides + 1


def check_key(scene_id: str, choice_id: str, visit: int) -> str:
    return f"check:{scene_id}:{choice_id}:{visit}"


def combat_key(encounter_id: str, attempt: int, n: int) -> str:
    return f"combat:{encounter_id}:{attempt}:{n}"
