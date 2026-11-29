"""SP (pontos de tecnica): o recurso das classes de combate que nao usam MP.

- A classe declara "sp" em data/classes.json (base do maximo). SP maximo = sp + nivel do personagem.
- Toda batalha comeca com START_SP. Cada golpe fisico que acerta (ataque, golpe duplo ou contra-ataque) rende
  GAIN_PCT% do dano causado (minimo 1); golpe critico rende CRIT_BONUS vezes isso. Tecnicas nao geram SP.
- As tecnicas custam o mesmo campo "mp" de data/spells.json; para essas classes ele e lido como SP.
O SP fica na BattleUnit (nao no personagem), salvo no quicksave da batalha.
"""
from __future__ import annotations

START_SP = 5          # toda batalha comeca com este SP (nenhuma tecnica sai no 1o turno)
GAIN_PCT = 30
CRIT_BONUS = 1.5      # critico: o dano ja e 1.5x e o SP ainda ganha +50% (2.25x um golpe normal)


def uses_sp(unit) -> bool:
    return unit.character.char_class.uses_sp


def max_sp(unit) -> int:
    ch = unit.character
    return ch.char_class.sp + ch.level if ch.char_class.uses_sp else 0


def current(unit) -> int:
    """Recurso disponivel para tecnicas/magias: SP para quem usa SP, MP para os demais."""
    return unit.sp if uses_sp(unit) else unit.character.mp


def label(unit) -> str:
    return "SP" if uses_sp(unit) else "MP"


def can_pay(unit, cost: int) -> bool:
    return cost <= current(unit)


def pay(unit, cost: int) -> bool:
    if not uses_sp(unit):
        return unit.character.spend_mp(cost)
    if cost > unit.sp:
        return False
    unit.sp -= cost
    return True


def start(unit) -> None:
    """Inicio da batalha: SP inicial (sem passar do maximo)."""
    if uses_sp(unit) and unit.sp == 0:
        unit.sp = min(START_SP, max_sp(unit))


def gain(unit, damage: int, crit: bool = False) -> int:
    """Golpe que acertou: devolve o SP ganho."""
    if not uses_sp(unit) or damage <= 0 or not unit.is_alive:
        return 0
    before = unit.sp
    unit.sp = min(max_sp(unit), unit.sp + max(1, round(damage * GAIN_PCT / 100 * (CRIT_BONUS if crit else 1))))
    return unit.sp - before
