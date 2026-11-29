"""Engine 2: atributos, classes, evolucao e equipamento dos personagens."""
from core.characters.attributes import ATTRIBUTE_NAMES, Attribute, Attributes
from core.characters.catalog import (
    EQUIP_SLOTS, KIND_LABEL, MAX_UPGRADE, SLOT_KIND, SLOT_LABEL, Accessory, CharacterClass, Consumable,
    GameCatalog, Material, Spell, SpellLevel, TerrainAffinity, Weapon,
)
from core.characters.character import MAX_ITEMS, XP_PER_LEVEL, Character
from core.characters.derived import DerivedStats, compute_derived, movement_points
from core.characters.factory import create_character, load_roster
from core.characters.progression import (
    LevelUpResult, can_promote, gain_xp, level_up, promote, roll_growth,
)
from core.characters.spells import known_spells

__all__ = [
    "ATTRIBUTE_NAMES", "Attribute", "Attributes", "Accessory", "CharacterClass", "GameCatalog",
    "Weapon", "Material", "TerrainAffinity", "EQUIP_SLOTS", "SLOT_KIND", "SLOT_LABEL", "KIND_LABEL", "MAX_UPGRADE", "XP_PER_LEVEL", "Character", "DerivedStats", "compute_derived", "movement_points",
    "create_character", "load_roster", "LevelUpResult", "can_promote", "gain_xp", "level_up",
    "promote", "roll_growth", "Spell", "SpellLevel", "known_spells", "Consumable", "MAX_ITEMS",
]
