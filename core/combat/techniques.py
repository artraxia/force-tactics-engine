"""Tecnicas de arma (data/spells.json): golpes que gastam MP e so existem com a arma certa equipada.

Campos do Spell usados aqui:
  weapon        tipos de arma exigidos ("dagger", "sword", "bow", "crossbow"...); sem a arma a tecnica nao aparece
  weapon_range  o alcance e o da arma equipada (arcos ate 5 casas, bestas 2) em vez do alcance do nivel
  crit_pct      critico garantido com +crit_pct% de dano (Punhalada Traicoeira: +30%)
  stealth_crit_pct  com furtividade (Bomba de Fumaca) o bonus vira este (+60%); nao soma com o critico da fumaca
  stun          turnos que o alvo perde (Corte Relampago, Tiro Focado: 2); chefes perdem no maximo BOSS_STUN
  dmg_pct       % do dano da tecnica (dano "moderado")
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


def usable_spells(unit, catalog, known: dict[str, int]) -> dict[str, int]:
    """Magias/tecnicas que a unidade pode usar agora (filtra as tecnicas cuja arma nao esta equipada)."""
    return {sid: lv for sid, lv in known.items() if weapon_ok(unit, catalog.get_spell(sid))}


def spell_range(unit, spell, level) -> tuple[int, int]:
    if spell is not None and spell.weapon_range and unit.character.weapon is not None:
        w = unit.character.weapon
        return w.min_range, w.max_range
    return level.min_range, level.max_range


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
