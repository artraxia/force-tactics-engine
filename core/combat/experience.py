"""XP ganho em combate (estilo SF2: proporcional ao dano, bonus por abate, ajustado por nivel)."""
from __future__ import annotations

from core.characters import Character

PROMOTED_LEVEL_OFFSET = 20   # Nv 1 promovido ~ Nv 21 nao promovido
DAMAGE_XP = 40               # XP por causar dano igual ao HP maximo do alvo
KILL_XP = 50                 # bonus de abate: repartido entre quem causou dano (ver kill_xp)
FINISHER_SHARE = 0.25        # parte do bonus de abate reservada a quem deu o golpe final
HEAL_XP = 10                 # por alvo curado (itens e sincronos)
HEAL_BASE, HEAL_RATE = 5, 30  # magias de cura: 5 + 30 x (HP curado / HP maximo do aliado)
REVIVE_XP = 30               # ressuscitar: 30 + a parte da cura sobre o HP com que o aliado volta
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


def heal_xp(healed: int, max_hp: int | None = None) -> int:
    """Sem max_hp (itens, sincronos): valor fixo. Com max_hp (magias de cura): proporcional ao HP curado."""
    if healed <= 0:
        return MISS_XP
    if max_hp is None:
        return HEAL_XP
    return round(HEAL_BASE + HEAL_RATE * min(1.0, healed / max(1, max_hp)))


def revive_xp(hp: int, max_hp: int) -> int:
    return REVIVE_XP + round(HEAL_RATE * min(1.0, hp / max(1, max_hp)))


def record(attacker, target, dealt: int) -> None:
    """Anota o dano que `attacker` causou em `target` (base da divisao do bonus de abate)."""
    if dealt > 0 and attacker is not target:
        target.damage_by[attacker] = target.damage_by.get(attacker, 0) + dealt


def kill_xp(target, finisher=None) -> dict:
    """Bonus de abate de `target`: FINISHER_SHARE para quem deu o golpe final e o resto repartido entre todos que
    causaram dano, na proporcao do dano (cada parte ajustada pela diferenca de nivel). Sem golpe final (sangramento,
    marionete, terreno), tudo e repartido pelo dano. Credita uma unica vez por queda."""
    if target.kill_credited:
        return {}
    target.kill_credited = True
    ledger = {u: d for u, d in target.damage_by.items() if u.is_alive and u.team != target.team}
    total = sum(ledger.values())
    pool_shared = KILL_XP * (1 - FINISHER_SHARE) if finisher is not None else KILL_XP
    out: dict = {}
    if finisher is not None:
        out[finisher] = KILL_XP * FINISHER_SHARE * level_factor(finisher.character, target.character)
        if not total:
            pool_shared, ledger, total = 0, {}, 0
            out[finisher] = KILL_XP * level_factor(finisher.character, target.character)
    for u, d in ledger.items():
        out[u] = out.get(u, 0) + pool_shared * d / total * level_factor(u.character, target.character)
    return {u: max(1, round(x)) for u, x in out.items()}


def merge(xp: dict, extra: dict) -> None:
    for u, x in extra.items():
        xp[u] = xp.get(u, 0) + x
