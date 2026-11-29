"""Posiciona os baus de cada mapa-mundi (data/world/chapterN.json -> "chests").

Regras: casa alcancavel a pe a partir da primeira parada, fora da estrada e das cidades, a 2+ casas da estrada
(o jogador tem que se desviar para buscar), preferindo mata/dunas; os baus ficam espalhados (maior distancia
minima entre eles). Semente fixa por capitulo: rodar de novo da o mesmo resultado.

    python tools/place_chests.py            # todos, 5 baus por capitulo
    python tools/place_chests.py 6          # 6 por capitulo
"""
from __future__ import annotations

import json
import random
import sys
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.events import WorldMap  # noqa: E402
from core.events.encounter import ROUGH, SAFE, walkable  # noqa: E402
from core.terrain import TerrainRegistry, load_battle_map  # noqa: E402


def reachable(terrain, start) -> set:
    seen, todo = {start}, deque([start])
    while todo:
        x, y = todo.popleft()
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if (nx, ny) not in seen and terrain.in_bounds((nx, ny)) and walkable(terrain.terrain_at((nx, ny)).id):
                seen.add((nx, ny))
                todo.append((nx, ny))
    return seen


def place(path: Path, count: int, registry) -> list[dict]:
    world = WorldMap.load(path, ROOT)
    terrain = load_battle_map(world.map_path, registry)
    cells = reachable(terrain, world.stops[0].pos)
    roads = {c for c in cells if terrain.terrain_at(c).id == "road"}
    places = {tuple(p["pos"]) for p in world.places.values()}

    def road_dist(c) -> int:
        return min(abs(c[0] - r[0]) + abs(c[1] - r[1]) for r in roads)

    cands = [c for c in cells if c not in roads and c not in places and terrain.terrain_at(c).id not in SAFE
             and road_dist(c) >= 2]
    rng = random.Random(path.stem)
    rng.shuffle(cands)
    cands.sort(key=lambda c: terrain.terrain_at(c).id not in ROUGH)      # mata/dunas primeiro (sort estavel)
    chosen = [cands[0]]
    while len(chosen) < count and len(chosen) < len(cands):
        best = max((c for c in cands if c not in chosen),
                   key=lambda c: (min(abs(c[0] - o[0]) + abs(c[1] - o[1]) for o in chosen),
                                  terrain.terrain_at(c).id in ROUGH))
        chosen.append(best)
    chosen.sort(key=lambda c: (c[1], c[0]))
    n = path.stem.replace("chapter", "")
    return [{"id": f"c{n}_bau{i + 1}", "pos": list(c)} for i, c in enumerate(chosen)]


def main() -> None:
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    registry = TerrainRegistry.from_json(ROOT / "data/terrains.json")
    for path in sorted((ROOT / "data/world").glob("chapter*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        data["chests"] = place(path, count, registry)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(path.stem, [c["pos"] for c in data["chests"]])


if __name__ == "__main__":
    main()
