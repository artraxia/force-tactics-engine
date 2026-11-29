"""Engine 3: combate fisico, magias, aura de lideranca e experiencia."""
from core.combat.formulas import (
    AttackForecast, StrikeForecast, attack_forecast, aura_bonus, spell_damage, spell_heal,
    within_spell_range,
)
from core.combat.resolver import (
    ITEM_RANGE, AttackOutcome, ItemOutcome, SpellEffect, SpellOutcome, Strike, item_targets,
    resolve_attack, resolve_item, resolve_spell,
)
from core.combat.targeting import (
    attack_targets, cells_in_range, distance, in_weapon_range, spell_affected_units, spell_area,
    weapon_range,
)
from core.combat.unit import BattleUnit

__all__ = [
    "AttackForecast", "StrikeForecast", "attack_forecast", "aura_bonus", "spell_damage",
    "spell_heal", "within_spell_range", "AttackOutcome", "SpellEffect", "SpellOutcome", "Strike",
    "resolve_attack", "resolve_spell", "attack_targets", "cells_in_range", "distance",
    "spell_affected_units", "spell_area", "weapon_range", "in_weapon_range", "BattleUnit",
    "ITEM_RANGE", "ItemOutcome", "item_targets", "resolve_item",
]
from core.combat.affinity import affinity_active, attack_multiplier, move_points as affinity_move_points, regen_pct  # noqa: E402,F401
