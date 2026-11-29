"""Ressurreicao (clerigos): aliados caidos ficam no mapa por REVIVE_ROUNDS rodadas e podem ser reerguidos.

Alcance pelo nivel efetivo do clerigo (nivel + 20 por promocao): 2 casas no Nv 10, +1 a cada 2 niveis,
ate 20 casas (Nv 12 = 3, 14 = 4, ... 46 = 20).
"""
from __future__ import annotations

from core.characters import Character

REVIVE_ROUNDS = 6
REVIVE_BASE_LEVEL = 10
REVIVE_MIN_RANGE, REVIVE_MAX_RANGE = 2, 20
PROMOTION_LEVEL = 20


def effective_level(ch: Character) -> int:
    return ch.level + PROMOTION_LEVEL * len(ch.class_history)


def revive_range(ch: Character) -> int:
    lv = effective_level(ch)
    return max(REVIVE_MIN_RANGE, min(REVIVE_MAX_RANGE, REVIVE_MIN_RANGE + (lv - REVIVE_BASE_LEVEL) // 2))
