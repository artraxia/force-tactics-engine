"""Afinidade de terreno: bonus de uma classe perto de certos terrenos (ex.: tritao na agua).

Ativa quando a unidade esta sobre um terreno afim ou a ate `radius` casas (Manhattan) de um.
"""
from __future__ import annotations

from core.characters import TerrainAffinity
from core.combat.unit import BattleUnit
from core.terrain import BattleMap


def affinity_active(unit: BattleUnit, battle_map: BattleMap) -> TerrainAffinity | None:
    """A afinidade da classe se ela estiver ativa na posicao atual; senao None."""
    aff = unit.character.char_class.affinity
    if aff is None:
        return None
    x0, y0 = unit.pos
    r = aff.radius
    for dx in range(-r, r + 1):
        for dy in range(-r, r + 1):
            if abs(dx) + abs(dy) > r:
                continue
            pos = (x0 + dx, y0 + dy)
            if battle_map.in_bounds(pos) and battle_map.terrain_at(pos).id in aff.terrains:
                return aff
    return None


def attack_multiplier(unit: BattleUnit, battle_map: BattleMap) -> float:
    aff = affinity_active(unit, battle_map)
    return 1 + aff.attack_pct / 100 if aff else 1.0


def move_points(unit: BattleUnit, battle_map: BattleMap) -> int:
    aff = affinity_active(unit, battle_map)
    base = unit.move_points
    return base + max(1, round(base * aff.mov_pct / 100)) if aff and aff.mov_pct else base


def magic_multiplier(unit: BattleUnit, battle_map: BattleMap) -> float:
    aff = affinity_active(unit, battle_map)
    return 1 + aff.magic_pct / 100 if aff else 1.0


def hazard_pct(unit: BattleUnit, battle_map: BattleMap) -> int:
    """% de HP perdido no inicio do turno por estar em terreno perigoso (lava, brejo).
    Imunes: tipos de movimento listados no terreno e classes com afinidade por aquele terreno."""
    t = battle_map.terrain_at(unit.pos)
    if not t.damage_pct or unit.movement in t.damage_immune:
        return 0
    aff = unit.character.char_class.affinity
    if aff and t.id in aff.terrains:
        return 0
    return t.damage_pct


def hazard_damage(unit: BattleUnit, battle_map: BattleMap) -> int:
    """Dano que o terreno causaria agora (nunca derruba: deixa ao menos 1 HP)."""
    import math
    from core.combat.weapon_fx import fx
    pct = hazard_pct(unit, battle_map)
    from core.combat.buffs import buff_pct
    if not pct or fx(unit, "lava_immune") or buff_pct(unit, "ward"):
        return 0
    return max(0, min(math.ceil(unit.character.stats.max_hp * pct / 100), unit.character.hp - 1))


def regen_pct(unit: BattleUnit, battle_map: BattleMap) -> int:
    """% de HP regenerado no inicio do turno: o maior entre o terreno e a afinidade."""
    terrain = battle_map.terrain_at(unit.pos).hp_regen_pct
    aff = affinity_active(unit, battle_map)
    return max(terrain, aff.hp_regen_pct if aff else 0)
