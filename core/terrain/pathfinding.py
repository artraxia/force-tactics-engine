"""Alcance de movimento (Dijkstra) e reconstrucao de caminho.

Regras estilo SF2:
- custo de entrar numa casa depende do terreno e do tipo de movimento;
- casas com inimigos bloqueiam a passagem;
- casas com aliados podem ser atravessadas, mas nao sao destino valido.
"""
from __future__ import annotations

import heapq
from collections.abc import Collection
from dataclasses import dataclass

from core.terrain.grid import BattleMap, Pos
from core.terrain.terrain import MovementType


@dataclass(frozen=True, slots=True)
class MoveRange:
    origin: Pos
    costs: dict[Pos, int]          # todas as casas alcancadas (inclui atravessaveis)
    came_from: dict[Pos, Pos]
    destinations: frozenset[Pos]   # casas onde a unidade pode parar

    def can_reach(self, pos: Pos) -> bool:
        return pos in self.destinations

    def path_to(self, target: Pos) -> list[Pos]:
        """Caminho da origem ate `target` (inclusive). Vazio se inalcancavel."""
        if target not in self.costs:
            return []
        path = [target]
        while path[-1] != self.origin:
            path.append(self.came_from[path[-1]])
        path.reverse()
        return path


def compute_move_range(
    battle_map: BattleMap,
    origin: Pos,
    move_points: int,
    movement: MovementType,
    blocked: Collection[Pos] = (),
    occupied_by_allies: Collection[Pos] = (),
) -> MoveRange:
    blocked = set(blocked)
    allies = set(occupied_by_allies)
    costs: dict[Pos, int] = {origin: 0}
    came_from: dict[Pos, Pos] = {}
    frontier: list[tuple[int, Pos]] = [(0, origin)]

    while frontier:
        spent, pos = heapq.heappop(frontier)
        if spent > costs[pos]:
            continue
        for nxt in battle_map.neighbors(pos):
            if nxt in blocked:
                continue
            step = battle_map.move_cost(nxt, movement)
            if step is None:
                continue
            total = spent + step
            if total > move_points or total >= costs.get(nxt, total + 1):
                continue
            costs[nxt] = total
            came_from[nxt] = pos
            heapq.heappush(frontier, (total, nxt))

    destinations = frozenset(p for p in costs if p not in allies or p == origin)
    return MoveRange(origin, costs, came_from, destinations)
