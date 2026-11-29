"""XP ganho em combate (estilo SF2: proporcional ao dano, bonus por abate, ajustado por nivel)."""
from __future__ import annotations

from core.characters import Character

PROMOTED_LEVEL_OFFSET = 20   # Nv 1 promovido ~ Nv 21 nao promovido
DAMAGE_XP = 40               # XP por causar dano igual ao HP maximo do alvo
KILL_XP = 50
HEAL_XP = 10                 # por alvo curado
MISS_XP = 1
MAX_XP_PER_ACTION = 100
LEVEL_DIFF_FACTOR = 0.1      # +-10% por nivel de diferenca
MIN_FACTOR, MAX_FACTOR = 0.1, 2.0
XP_SCALE = 1.0               # multiplicador da batalha em andamento (encontros aleatorios rendem menos)


class scaled:
    """`with scaled(0.6): ...` aplica o multiplicador de XP as acoes resolvidas dentro do bloco."""
    def __init__(self, factor: float):
        self.factor = factor

    def __enter__(self):
        global XP_SCALE
        self._old, XP_SCALE = XP_SCALE, self.factor

    def __exit__(self, *exc):
        global XP_SCALE
        XP_SCALE = self._old
        return False


def effective_level(ch: Character) -> int:
    return ch.level + PROMOTED_LEVEL_OFFSET * len(ch.class_history)


def level_factor(actor: Character, target: Character) -> float:
    diff = effective_level(target) - effective_level(actor)
    return max(MIN_FACTOR, min(MAX_FACTOR, 1 + diff * LEVEL_DIFF_FACTOR))


def damage_xp(actor: Character, target: Character, damage: int, killed: bool) -> int:
    f = level_factor(actor, target)
    xp = DAMAGE_XP * damage / max(1, target.stats.max_hp) * f
    if killed:
        xp += KILL_XP * f
    return max(1, round(xp))


def heal_xp(healed: int) -> int:
    return HEAL_XP if healed > 0 else MISS_XP
