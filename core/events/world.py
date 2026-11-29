"""Mapa-mundi do capitulo: lugares (batalhas e cidades), rota e caminho percorrido pelo lider.

data/world/<capitulo>.json:
  places: {id: {"pos": [x, y], "town": nome?}}   -- id de batalha ("battle_04") ou de cidade
  route:  [{"to": id, "via": [[x, y], ...]?}]     -- paradas em ordem; a estrada liga as paradas em linhas retas
                                                     (primeiro na horizontal, depois na vertical)
  chests: [{"id": id, "pos": [x, y]}]              -- baus (exploracao livre, core/events/encounter.py)
Cada cidade da rota pertence a batalha seguinte (a loja da cidade e a da definicao da batalha).
"""
from __future__ import annotations

from core.i18n import tr

import json
from dataclasses import dataclass, field
from pathlib import Path

Pos = tuple[int, int]


@dataclass(frozen=True)
class Stop:
    place: str            # id do lugar
    pos: Pos
    battle_id: str        # batalha desta parada (a propria, ou a seguinte se for cidade)
    town: str | None      # nome da cidade (None = batalha)
    path: tuple[Pos, ...]  # casas percorridas desde a parada anterior (inclui as duas pontas)

    @property
    def is_town(self) -> bool:
        return self.town is not None


def _walk(points: list[Pos]) -> list[Pos]:
    """Casa a casa entre pontos consecutivos: horizontal primeiro, depois vertical."""
    out = [points[0]]
    for tx, ty in points[1:]:
        x, y = out[-1]
        while x != tx:
            x += 1 if tx > x else -1
            out.append((x, y))
        while y != ty:
            y += 1 if ty > y else -1
            out.append((x, y))
    return out


@dataclass
class WorldMap:
    name: str
    map_path: Path
    places: dict[str, dict]
    stops: list[Stop] = field(default_factory=list)
    chests: list[dict] = field(default_factory=list)

    @classmethod
    def load(cls, path: Path, root: Path) -> "WorldMap":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        places = data["places"]
        stops: list[Stop] = []
        pending_towns: list[int] = []
        for leg in data["route"]:
            pid = leg["to"]
            pos = tuple(places[pid]["pos"])
            prev = [stops[-1].pos] if stops else []
            path = tuple(_walk(prev + [tuple(p) for p in leg.get("via", [])] + [pos]))
            town = places[pid].get("town")
            stops.append(Stop(pid, pos, "" if town else pid, tr(town) if town else None, path))
            if town:
                pending_towns.append(len(stops) - 1)
            else:
                for i in pending_towns:            # cidade -> batalha seguinte
                    s = stops[i]
                    stops[i] = Stop(s.place, s.pos, pid, s.town, s.path)
                pending_towns = []
        return cls(tr(data["name"]), root / data["map"], places, stops, list(data.get("chests", [])))

    def index_of(self, battle_id: str, at_town: bool) -> int:
        """Parada da batalha (ou da cidade que a antecede). Sem cidade, cai na propria batalha."""
        for i, s in enumerate(self.stops):
            if s.battle_id == battle_id and s.is_town == at_town:
                return i
        if at_town:
            return self.index_of(battle_id, False)
        raise KeyError(battle_id)

    def has_town(self, battle_id: str) -> bool:
        return any(s.battle_id == battle_id and s.is_town for s in self.stops)

    def road_cells(self) -> set[Pos]:
        return {p for s in self.stops for p in s.path}

    def battle_index(self, battle_id: str) -> int | None:
        """Parada da propria batalha (nao da cidade antes dela)."""
        return next((i for i, s in enumerate(self.stops) if s.battle_id == battle_id and not s.is_town), None)

    def revealed(self, battle_id: str) -> list[tuple[int, Stop]]:
        """Paradas ja liberadas (ate a batalha atual), uma por lugar (a ultima ocorrencia)."""
        last = self.battle_index(battle_id)
        if last is None:
            last = len(self.stops) - 1
        seen: dict[str, int] = {}
        for i, s in enumerate(self.stops[: last + 1]):
            seen[s.place] = i
        return [(i, self.stops[i]) for i in sorted(seen.values())]

    def start_pos(self, battle_id: str) -> Pos:
        """Onde o lider aparece ao chegar no capitulo (ou num save antigo): na parada antes da batalha atual."""
        i = self.battle_index(battle_id)
        if i is None:
            return self.stops[-1].pos
        return self.stops[max(0, i - 1)].pos
