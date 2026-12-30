"""Balance check on the real board. Heroes follow a plain policy: finish the weakest
foe they can reach, otherwise move like a swordsman.

    python -m tests.sim [runs]
"""
import sys
from pathlib import Path

from app.engine import battles, combat_engine, enemy_ai
from app.engine.packs import load_pack

PACK = load_pack(Path(__file__).parent.parent / "content" / "campaigns" / "frost_gate_01")


def hero_turn(battle: dict, seed: int) -> None:
    hero = combat_engine.active(battle)
    hero["ai"] = "swordsman"
    for _ in range(12):
        if battle["over"] or combat_engine.active(battle) is not hero:
            return
        targets = sorted(
            (f for f in combat_engine.foes(battle, hero) if combat_engine.can_target(battle, hero, f, "quick")),
            key=lambda f: f["hp"])
        if targets and hero["ap"] >= 3 and targets[0]["execution"]:
            combat_engine.perform(battle, seed, "heavy", target=targets[0]["id"])
        elif targets and hero["ap"] >= 2:
            combat_engine.perform(battle, seed, "quick", target=targets[0]["id"])
        elif targets or not enemy_ai._step(battle, seed, hero):
            break
    if not battle["over"] and combat_engine.active(battle) is hero:
        combat_engine.end_turn(battle)


def fight(encounter_id: str, seed: int, party=("elena", "tobias"), level=1, items=()) -> tuple[str, int]:
    """Return the result ("win", "lose" or "draw") and the number of rounds."""
    state = {
        "player": {"name": "Envoy", "level": level, "skills": {"bladework": 2},
                   "attributes": {"MGT": 6, "AGI": 6, "FOC": 6, "CUN": 6, "PRE": 6, "RES": 6}},
        "party": list(party), "items": list(items), "combat": {"encounter": encounter_id},
    }
    battles.start(PACK, state, seed)
    battle = state["combat"]["battle"]
    while not battle["over"] and battle["round"] <= 40:
        hero_turn(battle, seed)
        battles.run_enemies(battle, seed)
    return battle["over"] or "draw", battle["round"]


def main() -> None:
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 500
    for encounter_id in PACK.encounters:
        results = [fight(encounter_id, seed) for seed in range(runs)]
        share = {r: sum(x == r for x, _ in results) * 100 // runs for r in ("win", "lose", "draw")}
        print(f"{encounter_id:25} {share} rounds {sum(n for _, n in results) / runs:.1f}")


if __name__ == "__main__":
    main()
