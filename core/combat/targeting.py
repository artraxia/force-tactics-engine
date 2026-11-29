"""Alcance de armas/magias e areas de efeito (distancia de Manhattan, como no SF2)."""
from __future__ import annotations

from collections.abc import Iterable

from core.characters import SpellLevel
from core.combat.unit import BattleUnit
from core.terrain import BattleMap, Pos


def distance(a: Pos, b: Pos) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def cells_in_range(battle_map: BattleMap, origin: Pos, min_r: int, max_r: int) -> list[Pos]:
    ox, oy = origin
    cells = []
    for dy in range(-max_r, max_r + 1):
        for dx in range(-max_r, max_r + 1):
            p = (ox + dx, oy + dy)
            if min_r <= abs(dx) + abs(dy) <= max_r and battle_map.in_bounds(p):
                cells.append(p)
    return cells


def weapon_range(unit: BattleUnit) -> tuple[int, int]:
    """Alcance de ataque. Com 2 armas (ex.: bardo com arco curto + adaga) vale a uniao dos alcances."""
    ch = unit.character
    w = ch.weapon
    lo, hi = (w.min_range, w.max_range) if w else (1, 1)
    off = getattr(ch, "offhand", None)
    if w is not None and off is not None:
        lo, hi = min(lo, off.min_range), max(hi, off.max_range)
    return lo, hi


def weapon_at(unit: BattleUnit, dist: int):
    """Arma que a unidade usa para golpear a `dist` casas: a principal se alcanca, senao a da outra mao."""
    ch = unit.character
    w, off = ch.weapon, getattr(ch, "offhand", None)
    if w is not None and w.min_range <= dist <= w.max_range:
        return w
    if off is not None and off.min_range <= dist <= off.max_range:
        return off
    return w


def in_weapon_range(attacker: BattleUnit, target_pos: Pos, from_pos: Pos | None = None) -> bool:
    lo, hi = weapon_range(attacker)
    return lo <= distance(from_pos or attacker.pos, target_pos) <= hi


def alive(units: Iterable[BattleUnit]) -> list[BattleUnit]:
    return [u for u in units if u.is_alive]


def attack_targets(attacker: BattleUnit, units: Iterable[BattleUnit],
                   from_pos: Pos | None = None) -> list[BattleUnit]:
    from core.combat.stealth import hidden_from
    return [u for u in alive(units)
            if u.is_enemy_of(attacker) and in_weapon_range(attacker, u.pos, from_pos) and not hidden_from(u, attacker)]


def spell_area(battle_map: BattleMap, center: Pos, spell_level: SpellLevel) -> list[Pos]:
    return cells_in_range(battle_map, center, 0, spell_level.area)


def spell_affected_units(caster: BattleUnit, target_kind: str, cells: Iterable[Pos],
                         units: Iterable[BattleUnit]) -> list[BattleUnit]:
    cells = set(cells)
    want_enemy = target_kind == "enemy"
    return [u for u in alive(units) if u.pos in cells and u.is_enemy_of(caster) == want_enemy]


def cap_targets(units: list[BattleUnit], center, limit: int) -> list[BattleUnit]:
    """No maximo `limit` alvos (0 = todos), os mais perto do centro da area primeiro."""
    if not limit or len(units) <= limit:
        return units
    return sorted(units, key=lambda u: (distance(u.pos, center), u.pos[1], u.pos[0]))[:limit]


def adjacent_allies(unit: BattleUnit, units: Iterable[BattleUnit]) -> list[BattleUnit]:
    return [u for u in alive(units)
            if u is not unit and u.team == unit.team and distance(u.pos, unit.pos) == 1]
