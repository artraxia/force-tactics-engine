"""Tecnicas de arma (data/spells.json): golpes que gastam MP e so existem com a arma certa equipada.

Campos do Spell usados aqui:
  weapon        tipos de arma exigidos ("dagger", "sword", "bow", "crossbow"...); sem a arma a tecnica nao aparece
  weapon_range  o alcance e o da arma equipada (arcos ate 5 casas, bestas 2) em vez do alcance do nivel
  crit_pct      critico garantido com +crit_pct% de dano (Punhalada Traicoeira: +30%)
  stealth_crit_pct  com furtividade (Bomba de Fumaca) o bonus vira este (+60%); nao soma com o critico da fumaca
  stun          turnos que o alvo perde (Corte Relampago, Tiro Focado: 2); chefes perdem no maximo BOSS_STUN
  dmg_pct       % do dano da tecnica (dano "moderado")
  terrain       so com o conjurador sobre estes terrenos (Jato d'Agua e Escudo d'Agua do tritao: agua)
  crit_chance   chance (%) de critico por golpe; hits = golpes por uso (Golpe Duplo); stun_on_crit = so atordoa no critico
  range_bonus   casas a mais no alcance da arma (Tiro Focado do arqueiro: +2)
Como toda tecnica marcial (stat attack), nunca erra.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

BOSS_STUN = 1


def weapon_ok(unit, spell) -> bool:
    """A arma exigida pode estar em qualquer mao (ladina com espada e adaga: Punhalada e Corte Relampago)."""
    if not spell.weapon:
        return True
    ch = unit.character
    hands = (ch.weapon, getattr(ch, "offhand", None))
    return any(w is not None and w.type in spell.weapon for w in hands)


def shield_ok(unit, spell) -> bool:
    """Tecnicas de escudo: precisa de um escudo na mao secundaria."""
    if not spell.shield:
        return True
    acc = unit.character.equipment.get("offhand")
    return acc is not None and acc.kind == "shield"


def terrain_ok(unit, spell, battle_map) -> bool:
    """Tecnicas presas a um terreno (tritao na agua). Sem mapa (fora da batalha) nao filtra."""
    if not spell.terrain or battle_map is None:
        return True
    return battle_map.terrain_at(unit.pos).id in spell.terrain


def usable_spells(unit, catalog, known: dict[str, int], battle_map=None) -> dict[str, int]:
    """Magias/tecnicas que a unidade pode usar agora: com a arma certa e, se exigido, no terreno certo."""
    return {sid: lv for sid, lv in known.items()
            if weapon_ok(unit, catalog.get_spell(sid)) and shield_ok(unit, catalog.get_spell(sid))
            and terrain_ok(unit, catalog.get_spell(sid), battle_map)}


def spell_range(unit, spell, level) -> tuple[int, int]:
    if spell is not None and spell.weapon_range and unit.character.weapon is not None:
        w = unit.character.weapon
        return w.min_range, w.max_range + spell.range_bonus
    return level.min_range, level.max_range


def expected_factor(spell) -> float:
    """Dano esperado por uso / dano de um golpe: soma os golpes e a media do critico sorteado (IA e previa)."""
    if spell is None:
        return 1.0
    from core.combat import formulas
    crit = spell.crit_chance / 100 * (formulas.CRIT_MULTIPLIER - 1)
    return spell.hits * (1 + crit)


def crit_multiplier(unit, spell) -> float:
    """Multiplicador do critico garantido (1.0 se a tecnica nao tem critico)."""
    if spell is None or not spell.crit_pct:
        return 1.0
    from core.combat import formulas
    from core.combat.stealth import is_hidden
    bonus = spell.stealth_crit_pct if (spell.stealth_crit_pct and is_hidden(unit)) else spell.crit_pct
    base = formulas.CRIT_MULTIPLIER
    try:
        from core.combat.weapon_fx import fx
        base = fx(unit, "crit_mult") or base           # armas com critico especial
    except Exception:
        pass
    return base * (1 + bonus / 100)


@lru_cache(maxsize=1)
def _boss_names() -> frozenset[str]:
    """Nomes dos chefes (objetivo "derrotar X" das fases), no original e traduzidos.
    Pelo nome, nao pela classe: o Tenente Orc e chefe, os orcs comuns nao."""
    from core.i18n import tr
    out = set()
    for f in (Path(__file__).resolve().parents[2] / "data" / "battles").glob("*.json"):
        boss = (json.loads(f.read_text(encoding="utf-8")).get("objective") or {}).get("boss")
        if boss:
            out |= {boss, tr(boss)}
    return frozenset(out)


def is_boss(unit) -> bool:
    name = unit.character.name           # Novo Jogo+: chefe elite ganha sufixo ("Grash Furioso")
    return any(name == b or name.startswith(b + " ") for b in _boss_names())


def stun_turns(spell, target) -> int:
    if spell is None or not spell.stun:
        return 0
    return min(spell.stun, BOSS_STUN) if is_boss(target) else spell.stun
