"""Furtividade (Bomba de Fumaca do ladino/assassino).

Enquanto a unidade estiver furtiva (buff "stealth"):
  - o time adversario nao consegue mira-la: ataques, magias de alvo unico, contra-ataques e ataques sincronos
    a ignoram (magias de AREA ainda a atingem);
  - ganha movimento extra (campo "mov" do buff) e bonus de critico (pct do buff, pode passar do teto normal);
  - ao atacar (golpe, tecnica ou magia de dano), revela-se: o golpe da emboscada ja sai com o bonus.
"""
from __future__ import annotations

from core.combat.unit import BattleUnit

STAT = "stealth"


def _buff(unit: BattleUnit) -> dict | None:
    return next((b for b in unit.buffs if b["stat"] == STAT), None)


def is_hidden(unit: BattleUnit) -> bool:
    return unit.is_alive and _buff(unit) is not None


def hidden_from(target: BattleUnit, viewer: BattleUnit) -> bool:
    """`viewer` (do time adversario) nao enxerga `target` para mirar nele."""
    return target.is_enemy_of(viewer) and is_hidden(target)


def crit_bonus(unit: BattleUnit) -> int:
    b = _buff(unit)
    return b["pct"] if b else 0


def mov_bonus(unit: BattleUnit) -> int:
    b = _buff(unit)
    return b.get("mov", 0) if b else 0


def reveal(unit: BattleUnit) -> bool:
    """Sai da furtividade (atacou). Devolve True se estava furtiva."""
    b = _buff(unit)
    if b:
        unit.buffs.remove(b)
    return b is not None
