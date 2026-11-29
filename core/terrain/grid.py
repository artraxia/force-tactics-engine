"""Grid do mapa de batalha: qual terreno existe em cada casa."""
from __future__ import annotations

from collections.abc import Iterator

from core.terrain.terrain import MovementType, TerrainRegistry, TerrainType

Pos = tuple[int, int]  # (x, y) em casas

# 4 direcoes, sem diagonal (como no SF2)
DIRECTIONS: tuple[Pos, ...] = ((0, -1), (1, 0), (0, 1), (-1, 0))


class BattleMap:
    def __init__(self, terrain_ids: list[list[str]], registry: TerrainRegistry):
        if not terrain_ids or not terrain_ids[0]:
            raise ValueError("Mapa vazio")
        width = len(terrain_ids[0])
        if any(len(row) != width for row in terrain_ids):
            raise ValueError("Todas as linhas do mapa devem ter a mesma largura")
        for row in terrain_ids:
            for tid in row:
                registry.get(tid)  # valida cedo
        self._tiles = terrain_ids
        self.registry = registry
        self.width = width
        self.height = len(terrain_ids)

    @classmethod
    def from_strings(cls, rows: list[str], legend: dict[str, str],
                     registry: TerrainRegistry) -> BattleMap:
        """Atalho para testes: cada caractere vira um terreno via `legend`."""
        return cls([[legend[c] for c in row] for row in rows], registry)

    def in_bounds(self, pos: Pos) -> bool:
        x, y = pos
        return 0 <= x < self.width and 0 <= y < self.height

    def terrain_at(self, pos: Pos) -> TerrainType:
        x, y = pos
        return self.registry.get(self._tiles[y][x])

    def move_cost(self, pos: Pos, movement: MovementType) -> int | None:
        return self.terrain_at(pos).move_cost(movement)

    def neighbors(self, pos: Pos) -> Iterator[Pos]:
        x, y = pos
        for dx, dy in DIRECTIONS:
            n = (x + dx, y + dy)
            if self.in_bounds(n):
                yield n
