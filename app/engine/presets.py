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
SKILL_POINTS_PER_LEVEL = 2
ATTRIBUTE_POINT_EVERY = 2  # one attribute point on every even level
SKILL_MAX = 6
ATTRIBUTE_GROWN_MAX = 10

# --- combat (docs/RULES.md sections 5-9) ---

AP_PER_TURN = 4
AP_CARRY = 1
AP_COST = {"quick": 2, "heavy": 3, "shot": 2, "reload": 2, "stance": 1, "item": 1, "brace": 1}
STAGGER_AP_PENALTY = 2
STEADIED_TURNS = 2
BRACE_POISE = 5
BRACE_DEFENSE = 10
PARRY_POISE = 2
FLANK_POISE = 2
SMOKE_ROUNDS = 2
HEAL_AMOUNT = 10
AFTER_BATTLE_HP_PERCENT = 50
THROW_RANGE = 3
VENOM_HITS = 3
VENOM_DC = 13
VENOM_DAMAGE = 3
VENOM_TURNS = 2
FIRECRACKER_POISE = 6
ENEMY_SMOKE_BOMBS = 1  # carried by each shinobi
DUEL_CHEAT_HONOR = -20
THROWN = ("smoke_bomb", "firecracker")

# min damage, max damage, poise, to-hit, range
WEAPONS = {
    "katana": (6, 9, 3, 0, 1),
    "dagger": (4, 6, 2, 10, 1),
    "spear": (5, 8, 3, 0, 2),
    "longbow": (5, 8, 1, 0, 8),
    "musket": (9, 14, 5, 0, 6),
}
RANGED_WEAPONS = ("longbow", "musket")
RELOAD_WEAPONS = ("musket",)

# damage reduction, poise bonus, AP for the first tile
ARMOR = {"cloth": (0, 0, 1), "leather": (1, 1, 1), "lamellar": (2, 2, 1), "heavy_plate": (4, 4, 2)}

# HP, poise, armour, weapon skill
RANKS = {"minion": (14, 10, 0, 0), "soldier": (20, 12, 0, 0), "elite": (28, 14, 1, 1), "boss": (40, 17, 2, 2)}

# The player has no equipment screen yet, so these are what an empty slot holds.
DEFAULT_WEAPON = "katana"
DEFAULT_BOW = "longbow"
DEFAULT_ARMOR = "leather"

# Voices in the Kokoro v1.0 voice file, the only engine this server runs.
KOKORO_VOICES = (
    "af_alloy", "af_aoede", "af_bella", "af_heart", "af_jessica", "af_kore", "af_nicole", "af_nova",
    "af_river", "af_sarah", "af_sky", "am_adam", "am_echo", "am_eric", "am_fenrir", "am_liam",
    "am_michael", "am_onyx", "am_puck", "am_santa", "bf_alice", "bf_emma", "bf_isabella", "bf_lily",
    "bm_daniel", "bm_fable", "bm_george", "bm_lewis",
)
NARRATOR_VOICE = "bm_george"
