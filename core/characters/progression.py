"""Experiencia, level up e promocao de classe.

Todas as funcoes aleatorias recebem um `random.Random` explicito para que
os resultados sejam reproduziveis (testes, replays).
"""
from __future__ import annotations

from core.i18n import tr

import random
from dataclasses import dataclass

from core.characters.attributes import Attribute, Attributes
from core.characters.catalog import GameCatalog
from core.characters.character import XP_PER_LEVEL, Character


@dataclass(frozen=True, slots=True)
class LevelUpResult:
    new_level: int
    gains: Attributes
    hp_gain: int   # ganho de HP maximo total (pool + CON)
    mp_gain: int
    mov_before: int
    mov_after: int

    def summary(self) -> str:
        parts = [f"{a.value}+{v}" for a, v in self.gains.items() if v]
        if self.hp_gain:
            parts.append(tr('HP+{hp_gain}', hp_gain=self.hp_gain))
        if self.mp_gain:
            parts.append(tr('MP+{mp_gain}', mp_gain=self.mp_gain))
        if self.mov_after > self.mov_before:
            parts.append(tr('MOV+{v}', v=self.mov_after - self.mov_before))
        return " ".join(parts) or tr('nenhum ganho')


def roll_growth(rate: int, rng: random.Random) -> int:
    """rate em %: 70 -> 70% de chance de +1; 150 -> +1 garantido e 50% de +1 extra."""
    guaranteed, chance = divmod(max(0, rate), 100)
    return guaranteed + (1 if rng.randrange(100) < chance else 0)


def can_level_up(ch: Character) -> bool:
    return ch.level < ch.char_class.max_level


def level_up(ch: Character, rng: random.Random) -> LevelUpResult:
    if not can_level_up(ch):
        raise ValueError(f"{ch.name} ja esta no nivel maximo ({ch.char_class.max_level})")
    cls = ch.char_class
    before = ch.stats

    gains = {a: roll_growth(cls.growth[a], rng) for a in Attribute}
    for a, v in gains.items():
        ch.attributes[a] += v
    ch.hp_base += rng.randint(*cls.hp_growth)
    ch.mp_base += rng.randint(*cls.mp_growth)
    ch.level += 1

    after = ch.stats
    hp_gain, mp_gain = after.max_hp - before.max_hp, after.max_mp - before.max_mp
    ch.hp += hp_gain
    ch.mp += mp_gain
    return LevelUpResult(ch.level, gains, hp_gain, mp_gain, before.mov, after.mov)


def gain_xp(ch: Character, amount: int, rng: random.Random) -> list[LevelUpResult]:
    """Adiciona XP; cada 100 XP = 1 level. Retorna os level ups ocorridos."""
    results: list[LevelUpResult] = []
    if not can_level_up(ch):
        return results
    ch.xp += max(0, amount)
    while ch.xp >= XP_PER_LEVEL and can_level_up(ch):
        ch.xp -= XP_PER_LEVEL
        results.append(level_up(ch, rng))
    if not can_level_up(ch):
        ch.xp = 0
    return results


def can_promote(ch: Character) -> bool:
    cls = ch.char_class
    return cls.promotes_to is not None and ch.level >= cls.promotion_level


def promote(ch: Character, catalog: GameCatalog) -> None:
    """Muda para a classe promovida: level volta a 1, atributos sao mantidos + bonus."""
    if not can_promote(ch):
        raise ValueError(f"{ch.name} nao pode ser promovido agora")
    new_cls = catalog.get_class(ch.char_class.promotes_to)
    ch.class_history.append(ch.char_class.id)
    ch.char_class = new_cls
    for a, v in (new_cls.promotion_bonus or {}).items():
        ch.attributes[a] += v
    ch.hp_base += new_cls.promotion_bonus_hp
    ch.mp_base += new_cls.promotion_bonus_mp
    ch.level = 1
    ch.xp = 0
    ch.full_restore()
