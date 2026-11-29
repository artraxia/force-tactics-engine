"""Tipos de terreno e tipos de movimento, carregados de data/terrains.json."""
from __future__ import annotations

from core.i18n import tr

import json
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path


class MovementType(str, Enum):
    INFANTRY = "infantry"
    CAVALRY = "cavalry"
    FLYING = "flying"
    AQUATIC = "aquatic"


@dataclass(frozen=True, slots=True)
class TerrainType:
    id: str
    name: str
    land_effect: int  # % de reducao de dano recebido
    costs: dict[MovementType, int | None] = field(default_factory=dict)
    hp_regen_pct: int = 0
    damage_pct: int = 0                                   # % do HP maximo perdido no inicio do turno (lava, brejo)
    damage_immune: frozenset = frozenset()                # tipos de movimento imunes a esse dano

    def move_cost(self, movement: MovementType) -> int | None:
        """Custo para entrar neste terreno; None = intransitavel."""
        return self.costs.get(movement)

    def is_passable(self, movement: MovementType) -> bool:
        return self.move_cost(movement) is not None


class TerrainRegistry:
    """Catalogo de todos os terrenos conhecidos pelo jogo."""

    def __init__(self, terrains: dict[str, TerrainType]):
        self._terrains = terrains

    @classmethod
    def from_json(cls, path: str | Path) -> TerrainRegistry:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        terrains: dict[str, TerrainType] = {}
        for tid, spec in raw["terrains"].items():
            costs = {MovementType(mt): cost for mt, cost in spec["cost"].items()}
            terrains[tid] = TerrainType(
                id=tid,
                name=tr(spec["name"]),
                land_effect=spec["land_effect"],
                costs=costs,
                hp_regen_pct=spec.get("hp_regen_pct", 0),
                damage_pct=spec.get("damage_pct", 0),
                damage_immune=frozenset(MovementType(m) for m in spec.get("damage_immune", [])),
            )
        return cls(terrains)

    def get(self, terrain_id: str) -> TerrainType:
        try:
            return self._terrains[terrain_id]
        except KeyError:
            raise KeyError(f"Terreno desconhecido: {terrain_id!r}") from None

    def __contains__(self, terrain_id: str) -> bool:
        return terrain_id in self._terrains

    def ids(self) -> list[str]:
        return list(self._terrains)
