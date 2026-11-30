"""Evolucao da reserva: quem nao foi escalado tambem cresce, para continuar utilizavel mais adiante.

No fim de cada vitoria (fase ou encontro):
  1. cada heroi fora da batalha ganha RESERVE_SHARE da media de XP que os escalados ganharam;
  2. piso: ninguem fica mais de FLOOR_GAP niveis (efetivos) abaixo do escalado mais fraco; quem estiver
     abaixo sobe ate o piso (subidas normais, com os ganhos de atributo da classe). Sem promover, o piso
     para no nivel de promocao: a promocao continua sendo escolha do jogador na Igreja.
Niveis efetivos contam a promocao (Nv 1 promovido ~ Nv 21), como no resto do jogo.
"""
from __future__ import annotations

import random

from core.characters.progression import XP_PER_LEVEL, can_level_up, gain_xp, level_up
from core.combat.experience import effective_level

RESERVE_SHARE = 0.5
FLOOR_GAP = 2


def _earned(ch, start: tuple[int, int]) -> int:
    lv0, xp0 = start
    return max(0, (ch.level - lv0) * XP_PER_LEVEL + ch.xp - xp0)


def train_reserve(everyone, battle, rng: random.Random | None = None) -> dict[str, int]:
    """Aplica a evolucao da reserva. Devolve {nome: niveis ganhos} (so para testes/registro)."""
    rng = rng or random.Random()
    start = getattr(battle, "xp_start", None) or {}
    fielded = [u.character for u in battle.units if u.team == "ally" and u.character.name in start]
    if not fielded:
        return {}
    names = {ch.name for ch in fielded}
    bench = [ch for ch in everyone if ch.name not in names]
    avg = sum(_earned(ch, start[ch.name]) for ch in fielded) / len(fielded)
    share = round(avg * RESERVE_SHARE)
    floor = min(effective_level(ch) for ch in fielded) - FLOOR_GAP
    gained: dict[str, int] = {}
    for ch in bench:
        before = ch.level
        if share:
            gain_xp(ch, share, rng)
        cap = ch.char_class.promotion_level if ch.char_class.promotes_to else None
        while effective_level(ch) < floor and can_level_up(ch) and (cap is None or ch.level < cap):
            level_up(ch, rng)
        if ch.level > before:
            gained[ch.name] = ch.level - before
    return gained
