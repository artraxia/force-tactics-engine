"""Bonus temporarios de batalha (bardos).

- Cancao (magia kind "buff"): o aliado escolhido ganha +X% num atributo de batalha por N turnos DELE.
  Recastar renova a duracao; nao acumula com outra cancao do mesmo atributo (vale a maior).
- Aura da cancao (song_aura na classe): aliados a ate R casas de um bardo vivo ganham +%DEF e +%AGI.
  Nao acumula entre bardos (vale a maior); o proprio bardo nao recebe a propria aura.

Atributos: "attack", "defense", "agility" (agilidade: ataque duplo, contra-ataque e esquiva).
Um buff pode ter "mov" (casas a mais de movimento) e pct negativo (Furia Berserker: -20% de defesa).
"focus" (Foco Total): o proximo ataque fisico recebido e esquivado e respondido com contra-ataque.
"reflect" (Escudo Refletor): cada golpe fisico recebido devolve pct% do dano ao atacante (nao mata).
"""
from __future__ import annotations

from collections.abc import Iterable

from core.combat.unit import BattleUnit

STATS = ("attack", "defense", "agility")


def add_buff(unit: BattleUnit, stat: str, pct: int, turns: int, **extra) -> None:
    """Aplica (ou renova) um bonus. Mesmo atributo: fica o maior % e a maior duracao.
    extra: campos adicionais (ex.: mov da furtividade), tambem ficam com o maior valor."""
    if stat not in STATS and stat not in ("poison", "immune", "ward", "stun", "stealth", "bleed", "focus", "flight", "reflect", "chant"):
        raise ValueError(f"atributo de buff desconhecido: {stat!r}")
    for b in unit.buffs:
        if b["stat"] == stat:
            b["pct"] = max(b["pct"], pct)
            b["turns"] = max(b["turns"], turns)
            for k, v in extra.items():
                b[k] = max(b.get(k, 0), v)
            return
    unit.buffs.append({"stat": stat, "pct": pct, "turns": turns, **extra})


def tick(unit: BattleUnit) -> list[str]:
    """Inicio do turno da unidade: conta um turno; devolve os atributos cujo bonus acabou."""
    ended = []
    for b in list(unit.buffs):
        b["turns"] -= 1
        if b["turns"] < 0:
            unit.buffs.remove(b)
            ended.append(b["stat"])
    return ended


def buff_pct(unit: BattleUnit, stat: str) -> int:
    return max((b["pct"] for b in unit.buffs if b["stat"] == stat), default=0)


def buff_mov(unit: BattleUnit) -> int:
    """Casas de movimento a mais vindas de buffs (fumaca, Danca do Bardo): vale a maior."""
    return max((b.get("mov", 0) for b in unit.buffs), default=0)


def song_aura_pct(unit: BattleUnit, units: Iterable[BattleUnit] | None, stat: str) -> int:
    """Maior aura de cancao de um bardo aliado a ate R casas (defense/agility)."""
    if units is None or stat not in ("defense", "agility"):
        return 0
    best = 0
    for u in units:
        aura = u.character.char_class.song_aura
        if aura and u is not unit and u.is_alive and u.team == unit.team:
            radius, def_pct, agi_pct = aura
            if abs(u.pos[0] - unit.pos[0]) + abs(u.pos[1] - unit.pos[1]) <= radius:
                best = max(best, def_pct if stat == "defense" else agi_pct)
    return best


def total_pct(unit: BattleUnit, units: Iterable[BattleUnit] | None, stat: str) -> int:
    return buff_pct(unit, stat) + song_aura_pct(unit, units, stat)


def scaled(value: float, unit: BattleUnit, units: Iterable[BattleUnit] | None, stat: str) -> float:
    pct = total_pct(unit, units, stat)
    return value * (100 + pct) / 100 if pct else value
