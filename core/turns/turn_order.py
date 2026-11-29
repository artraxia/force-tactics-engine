"""Ordem de turnos estilo SF2: a cada rodada, cada unidade viva age uma vez,
em ordem de iniciativa = Agilidade x fator aleatorio."""
from __future__ import annotations

import random
from collections.abc import Iterable

from core.combat import BattleUnit

INITIATIVE_SPREAD = 0.15   # agilidade x [0.85, 1.15]


def roll_initiative(unit: BattleUnit, rng: random.Random) -> float:
    agi = unit.character.stats.agility
    return agi * rng.uniform(1 - INITIATIVE_SPREAD, 1 + INITIATIVE_SPREAD) + rng.random() * 0.01


def round_order(units: Iterable[BattleUnit], rng: random.Random) -> list[BattleUnit]:
    alive = [u for u in units if u.is_alive]
    initiative = {u: roll_initiative(u, rng) for u in alive}
    return sorted(alive, key=lambda u: initiative[u], reverse=True)
