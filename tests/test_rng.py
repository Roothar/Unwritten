import pytest

from app.engine import rng

KNOWN = [61, 22, 82, 29, 64]


def test_same_seed_and_key_give_same_roll():
    assert rng.roll(123, "check:a:b:1", 20) == rng.roll(123, "check:a:b:1", 20)


def test_known_values_stay_stable():
    """Saves depend on these numbers; changing them breaks replay."""
    assert [rng.roll(1, f"combat:enc:1:{n}", 100) for n in range(5)] == KNOWN


def test_rolls_cover_the_whole_range():
    assert {rng.roll(7, str(n), 6) for n in range(200)} == {1, 2, 3, 4, 5, 6}


def test_invalid_sides():
    with pytest.raises(ValueError):
        rng.roll(1, "x", 0)


def test_keys_match_rules():
    assert rng.check_key("gate", "c_duel", 2) == "check:gate:c_duel:2"
    assert rng.combat_key("enc", 1, 3) == "combat:enc:1:3"


def test_new_seed_is_64_bit():
    assert 0 <= rng.new_seed() < 2**64
