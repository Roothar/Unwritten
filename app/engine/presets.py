"""Balance numbers from docs/RULES.md. Content never carries these."""

ATTRIBUTES = ("MGT", "AGI", "FOC", "CUN", "PRE", "RES")
ATTRIBUTE_BASE = 5
ATTRIBUTE_MIN = 3
ATTRIBUTE_MAX = 8
ATTRIBUTE_TOTAL = 36
SKILL_POINTS = 6
SKILL_START_MAX = 3
SKILL_ATTRIBUTE = {
    "etiquette": "PRE",
    "persuasion": "PRE",
    "intimidation": "PRE",
    "deception": "CUN",
    "tactics": "CUN",
    "perception": "FOC",
    "lore_medicine": "FOC",
    "stealth": "AGI",
    "bladework": "FOC",
    "ranged": "AGI",
}

SCORE_LIMIT = 100  # honor, reputation and approval run from -100 to 100
RENOWNED_HONOR = 50
OATHBREAKER_HONOR = -21
RENOWNED_ETIQUETTE_BONUS = 2
TRUSTED_APPROVAL = 30
TRUSTED_BONUS = 1
FLAG_BONUS = 2
DUEL_FLEE_HONOR = -25

XP_PER_LEVEL = 100  # going up from level L costs XP_PER_LEVEL * L
MAX_LEVEL = 10
