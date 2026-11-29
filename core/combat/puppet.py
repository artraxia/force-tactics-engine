"""Pacto dos Ossos (necromante): o inimigo morto pelo golpe se ergue como marionete do conjurador.

- A marionete muda para o time do necromante com PUPPET_HP do HP maximo e age pela IA (ataca os antigos
  aliados) por `turns` turnos dela.
- No turno seguinte (o 4o com turns=3) ela desaba e explode: inimigos do necromante colados nela (ate 1 casa)
  ficam atordoados por EXPLOSION_STUN turno. Se for morta antes disso, explode do mesmo jeito.
- Chefes nunca viram marionete (matar o chefe ja encerra a batalha).
O estado fica num buff "puppet" (pct = turnos que ainda age, "team" = time de origem), salvo com a batalha.
"""
from __future__ import annotations

PUPPET_HP = 0.5
EXPLOSION_STUN = 1
EXPLOSION_RADIUS = 1


def puppet_buff(unit) -> dict | None:
    return next((b for b in getattr(unit, "buffs", ()) if b["stat"] == "puppet"), None)


def is_puppet(unit) -> bool:
    return puppet_buff(unit) is not None


def raise_puppet(target, caster, turns: int) -> bool:
    """Ergue `target` (recem-morto) como marionete de `caster`. Devolve False se nao pode (chefe)."""
    from core.combat.techniques import is_boss
    if target.is_alive or is_boss(target) or is_puppet(target):
        return False
    ch = target.character
    ch.hp = max(1, round(ch.stats.max_hp * PUPPET_HP))
    target.buffs[:] = [b for b in target.buffs if b["stat"] not in ("stun", "stealth")]
    target.buffs.append({"stat": "puppet", "pct": turns, "turns": 999, "team": target.team})
    target.team = caster.team
    return True


def explode(puppet, units) -> list:
    """A marionete desaba (se ainda estiver de pe) e atordoa os inimigos do conjurador colados nela.
    Devolve as unidades atordoadas. Ela volta ao time de origem (corpo de inimigo, nao ressuscitavel pelo grupo)."""
    from core.combat.buffs import add_buff
    b = puppet_buff(puppet)
    if b is None:
        return []
    origin = b["team"]
    puppet.buffs.remove(b)
    if puppet.is_alive:
        puppet.character.hp = 0
    puppet.team = origin
    stunned = []
    for u in units:
        if u is puppet or not u.is_alive or u.team != origin:
            continue
        if abs(u.pos[0] - puppet.pos[0]) + abs(u.pos[1] - puppet.pos[1]) <= EXPLOSION_RADIUS:
            add_buff(u, "stun", EXPLOSION_STUN, EXPLOSION_STUN)
            stunned.append(u)
    return stunned
