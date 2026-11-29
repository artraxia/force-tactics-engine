"""Formulas de combate. Todas as constantes de balanceamento ficam aqui.

As funcoes `*_forecast` sao deterministicas (servem para a UI mostrar a
previsao); o sorteio acontece em `resolver.py`.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from core.characters import Attribute, SpellLevel
from core.combat.targeting import adjacent_allies, distance, in_weapon_range
from core.combat.unit import BattleUnit
from core.terrain import BattleMap

# --- acerto ---
BASE_HIT = 80
HIT_DIFF_FACTOR = 0.5         # cada ponto de (acerto - esquiva) vale 0.5%
MIN_HIT, MAX_HIT = 5, 99
# --- dano ---
DEF_FACTOR = 0.75             # quanto da defesa e subtraida do ataque
DAMAGE_VARIANCE = 0.10        # +-10%
CRIT_MULTIPLIER = 1.5
CRIT_LUCK_DIVISOR = 4         # SOR do defensor / 4 reduz o critico
MAX_CRIT = 50
# --- ataque duplo / contra-ataque (por diferenca de agilidade) ---
DOUBLE_PER_AGI = 2
MAX_DOUBLE = 25
COUNTER_BASE = 20
COUNTER_PER_AGI = 2
MIN_COUNTER, MAX_COUNTER = 5, 50
# --- carisma: aura de lideranca ---
AURA_HIT_PER_POINT = 5        # +5% de acerto por ponto de aura
AURA_DEF_PER_POINT = 2        # +2 de defesa por ponto de aura
# --- magia ---
LANCE_IMPACT_MULT = 1.15        # lanca colada no alvo: impacto (+15% de dano)
LANCE_PIERCE_DEF = 0.5          # lanca a 2 casas: perfuracao (so metade da defesa conta)
MAGIC_POWER_FACTOR = 0.5
MAGIC_RESIST_DIVISOR = 4      # INT do alvo / 4 reduz dano magico


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def aura_bonus(unit: BattleUnit, units: Iterable[BattleUnit]) -> int:
    """Maior aura de lideranca entre os aliados adjacentes (nao acumula)."""
    return max((a.character.stats.leadership_aura for a in adjacent_allies(unit, units)), default=0)


def land_effect(battle_map: BattleMap, unit: BattleUnit) -> int:
    return battle_map.terrain_at(unit.pos).land_effect


def apply_land_effect(damage: float, land_effect_pct: int) -> float:
    return damage * (100 - land_effect_pct) / 100


@dataclass(frozen=True, slots=True)
class StrikeForecast:
    hit_pct: int
    damage: int      # dano esperado (sem variacao, sem critico)
    crit_pct: int
    style: str = ""  # lanca: "Impacto" (colado) ou "Perfuracao" (a 2 casas)


@dataclass(frozen=True, slots=True)
class AttackForecast:
    attack: StrikeForecast
    double_pct: int
    counter: StrikeForecast | None   # None = defensor nao alcanca o atacante
    counter_pct: int
    hesitation_pct: int
    defender_land_effect: int
    attacker_land_effect: int


def strike_forecast(att: BattleUnit, dfn: BattleUnit, battle_map: BattleMap,
                    units: Iterable[BattleUnit]) -> StrikeForecast:
    units = list(units)
    a, d = att.character.stats, dfn.character.stats
    att_aura, dfn_aura = aura_bonus(att, units), aura_bonus(dfn, units)

    from core.combat import buffs                         # import local: evita ciclo
    from core.combat.weapon_fx import fx as _fx
    evasion = buffs.scaled(d.evasion + _fx(dfn, "evasion"), dfn, units, "agility")
    hit = BASE_HIT + (a.hit + att_aura * AURA_HIT_PER_POINT - evasion) * HIT_DIFF_FACTOR
    from core.combat.flight import hit_modifier
    hit += hit_modifier(att, dfn)                          # alvo no ar: dificil do chao, facil para arcos
    defense = buffs.scaled(d.defense, dfn, units, "defense") + dfn_aura * AURA_DEF_PER_POINT
    from core.combat.affinity import attack_multiplier   # import local: evita ciclo
    from core.combat import weapon_fx
    style = lance_style(att, dfn)
    if style == "Perfuracao":
        lp = weapon_fx.fx(att, "lance_pierce")
        defense *= (1 - lp / 100) if lp else LANCE_PIERCE_DEF
    pierce = weapon_fx.fx(att, "pierce")
    if pierce:
        defense *= max(0.0, 1 - pierce / 100)
    attack = a.attack + a.magic_power * weapon_fx.fx(att, "arcane") / 100
    attack = buffs.scaled(attack, att, units, "attack")
    raw = max(1.0, attack * attack_multiplier(att, battle_map) - defense * DEF_FACTOR)
    raw *= weapon_fx.strike_multiplier(att, dfn, battle_map)
    if style == "Impacto":
        raw *= LANCE_IMPACT_MULT
    damage = max(1, round(apply_land_effect(raw, land_effect(battle_map, dfn))))
    luck = dfn.character.effective_attributes[Attribute.LUCK]
    from core.combat.stealth import crit_bonus as stealth_crit
    desperate = low_hp_crit_bonus(att) + stealth_crit(att)       # ferido (necromante) / furtivo (ladino)
    crit = a.crit + _fx(att, "crit") - luck // CRIT_LUCK_DIVISOR + desperate

    return StrikeForecast(
        hit_pct=int(clamp(hit, MIN_HIT, MAX_HIT)),
        damage=damage,
        crit_pct=int(clamp(crit, 0, MAX_CRIT + desperate)),
        style=style,
    )


def low_hp_crit_bonus(unit: BattleUnit) -> int:
    """Necromante ferido: abaixo de X% de HP o critico sobe (no limiar: +min; com 1 HP: +max, proporcional)."""
    rule = unit.character.char_class.low_hp_crit
    if not rule:
        return 0
    below, lo, hi = rule
    ch = unit.character
    limit = ch.stats.max_hp * below / 100          # HP no limiar
    if ch.hp > limit or ch.hp <= 0:
        return 0
    span = max(1e-9, limit - 1)                     # do limiar (+min) ate 1 HP (+max)
    return round(lo + (hi - lo) * min(1.0, (limit - ch.hp) / span))


def lance_style(att: BattleUnit, dfn: BattleUnit) -> str:
    """Lancas sao versateis: colado no alvo (inclusive na diagonal) = Impacto; a 2 casas = Perfuracao.
    O alcance 1-2 (Manhattan) ja inclui as diagonais vizinhas. Outras armas: ""."""
    w = att.character.weapon
    if w is None or w.type != "lance":
        return ""
    close = max(abs(att.pos[0] - dfn.pos[0]), abs(att.pos[1] - dfn.pos[1])) <= 1
    return "Impacto" if close else "Perfuracao"


def _agility(unit: BattleUnit, units) -> float:
    from core.combat import buffs
    return buffs.scaled(unit.character.stats.agility, unit, units, "agility")


def double_attack_pct(att: BattleUnit, dfn: BattleUnit, units: Iterable[BattleUnit] | None = None) -> int:
    units = list(units) if units is not None else None
    from core.combat.weapon_fx import fx
    bonus = fx(att, "double")
    diff = _agility(att, units) - _agility(dfn, units)
    return int(clamp(diff * DOUBLE_PER_AGI + bonus, 0, MAX_DOUBLE + bonus))


def counter_pct(att: BattleUnit, dfn: BattleUnit, units: Iterable[BattleUnit] | None = None) -> int:
    units = list(units) if units is not None else None
    from core.combat.weapon_fx import fx
    bonus = fx(dfn, "counter")
    diff = _agility(dfn, units) - _agility(att, units)
    return int(clamp(COUNTER_BASE + diff * COUNTER_PER_AGI + bonus, MIN_COUNTER, MAX_COUNTER + bonus))


def can_counter(att: BattleUnit, dfn: BattleUnit) -> bool:
    from core.combat.stealth import is_hidden          # emboscada: quem nao ve o atacante nao revida
    return dfn.is_alive and in_weapon_range(dfn, att.pos) and not is_hidden(att)


def attack_forecast(att: BattleUnit, dfn: BattleUnit, battle_map: BattleMap,
                    units: Iterable[BattleUnit]) -> AttackForecast:
    units = list(units)
    countering = can_counter(att, dfn)
    return AttackForecast(
        attack=strike_forecast(att, dfn, battle_map, units),
        double_pct=double_attack_pct(att, dfn, units),
        counter=strike_forecast(dfn, att, battle_map, units) if countering else None,
        counter_pct=counter_pct(att, dfn, units) if countering else 0,
        hesitation_pct=dfn.character.stats.hesitation_pct,
        defender_land_effect=land_effect(battle_map, dfn),
        attacker_land_effect=land_effect(battle_map, att),
    )


def spell_damage(caster: BattleUnit, target: BattleUnit, level: SpellLevel,
                 battle_map: BattleMap, spell_id: str = "", spell=None) -> int:
    """`spell` (opcional): tecnicas de arma aplicam dmg_pct e o critico garantido (core/combat/techniques.py)."""
    from core.combat.weapon_fx import holy_bonus, spell_multiplier
    tech = 1.0
    if spell is not None:
        from core.combat.techniques import crit_multiplier
        tech = spell.dmg_pct / 100 * crit_multiplier(caster, spell)
    return max(1, round(_spell_damage(caster, target, level, battle_map)
                        * spell_multiplier(caster, spell_id, "damage", level.stat) * holy_bonus(spell_id, target) * tech))


def _spell_damage(caster: BattleUnit, target: BattleUnit, level: SpellLevel, battle_map: BattleMap) -> int:
    if level.stat == "attack":   # tecnica marcial: golpe fisico reforcado que nao erra
        from core.combat.affinity import attack_multiplier   # import local: evita ciclo
        a, d = caster.character.stats, target.character.stats
        raw = max(1.0, a.attack * attack_multiplier(caster, battle_map) + level.power - d.defense * DEF_FACTOR)
        return max(1, round(apply_land_effect(raw, land_effect(battle_map, target))))
    from core.combat.affinity import magic_multiplier   # import local: evita ciclo
    resist = target.character.effective_attributes[Attribute.INTELLIGENCE] // MAGIC_RESIST_DIVISOR
    raw = max(1.0, (level.power + caster.character.stats.magic_power * MAGIC_POWER_FACTOR) * magic_multiplier(caster, battle_map)
              - resist)
    return max(1, round(apply_land_effect(raw, land_effect(battle_map, target))))


def spell_heal(caster: BattleUnit, level: SpellLevel) -> int:
    from core.combat.weapon_fx import spell_multiplier
    return round((level.power + caster.character.stats.magic_power * MAGIC_POWER_FACTOR)
                 * spell_multiplier(caster, "", "heal", level.stat))


def within_spell_range(caster: BattleUnit, target_pos, level: SpellLevel) -> bool:
    return level.min_range <= distance(caster.pos, target_pos) <= level.max_range
