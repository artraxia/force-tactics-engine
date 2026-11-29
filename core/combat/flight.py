"""Combate aereo: quem voa e dificil de acertar do chao; arcos e bestas sao a resposta.

- Unidade no ar (classe voadora; chefes so depois de usar a tecnica Voar): quem ataca do chao com golpe
  corpo a corpo (ou arma de arremesso) tem AIR_EVADE pontos a menos de acerto, contra-ataques inclusive.
- Arcos e bestas ganham ANTI_AIR pontos de acerto contra quem esta no ar.
- Entre duas unidades no ar nada muda. Magias e tecnicas nao erram, entao nao sao afetadas.
- Chefes voadores (Dragao Vermelho) comecam no chao: o buff "flight" (tecnica Voar) os coloca no ar.
"""
from __future__ import annotations

from core.terrain import MovementType

AIR_EVADE = 15
ANTI_AIR = 10
RANGED = ("bow", "crossbow")


def airborne(unit) -> bool:
    if any(b["stat"] == "flight" for b in getattr(unit, "buffs", ())):
        return True
    if unit.movement != MovementType.FLYING:
        return False
    from core.combat.techniques import is_boss
    return not is_boss(unit)


def hit_modifier(att, dfn) -> int:
    """Pontos somados a chance de acerto de `att` contra `dfn`."""
    if not airborne(dfn) or airborne(att):
        return 0
    from core.combat.targeting import weapon_at
    dist = abs(att.pos[0] - dfn.pos[0]) + abs(att.pos[1] - dfn.pos[1])
    w = weapon_at(att, dist)
    return ANTI_AIR if w is not None and w.type in RANGED else -AIR_EVADE
