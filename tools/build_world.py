"""Gera o mapa-mundi de cada capitulo: relevo desenhado aqui + estradas da rota (data/world/chapterN.json) + casas nas cidades.

    python tools/build_world.py            # todos
    python tools/build_world.py chapter2   # so um
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from build_maps import write_tmx  # noqa: E402
from core.events.world import WorldMap  # noqa: E402

# 20x15 (cabe inteiro na tela).
WORLDS: dict[str, dict] = {
    # Capitulo 1: rio a oeste (x=4-5), lago no centro, serras ao norte e no sudeste.
    "chapter1": {"out": "world_c1", "theme": "grassland", "base": [
        "MMMMwwFFF...MMMMMMMM",
        "MM.Mww.FF..MMMMM.MMM",
        "MM..ww......MMM...MM",
        "F...ww..FF.....M..MM",
        "....ww.FFF.www...M.M",
        "F...ww.FF..wWww....M",
        "....ww.F...wWww.....",
        "F...ww.FF..www....F.",
        "....ww............FF",
        "F...ww.........F...F",
        "....ww..FF.........F",
        "F...ww.FFF..........",
        "....ww.........M.MMF",
        "F...ww...FF..MMM.MMF",
        "FF..ww..FFF..MMMMMMF",
    ]},
    # Capitulo 2: floresta de Velmor; rio no meio (x=10, Ponte de Troncos), lago sombrio a nordeste,
    # coracao da floresta no alto a oeste do rio.
    "chapter2": {"out": "world_c2", "theme": "dense_forest", "base": [
        "FFFFF.....wFFFFFMMMM",
        "FFF.......wF...FFMMM",
        "FF...FF...w..wwwFFMM",
        "F....FF...w.wwWww.FM",
        "F..FFF....w..www..FF",
        "FF.FF.....w.......FF",
        "F.........w....FF..F",
        "FF..FF....w...FFF..F",
        "F...FFF...w....F...F",
        "F....F....w........F",
        "FF........w...FF...F",
        "F...FF....w..FFF...F",
        "F..FFF....w...F....F",
        "....F.....w........F",
        "FF........w...FFFFFF",
    ]},
    # Capitulo 3: pantano de Morvane; canais de agua, lagoa podre a leste, trono de lodo no nordeste.
    "chapter3": {"out": "world_c3", "theme": "swamp", "base": [
        "FFFF....F..ww....FFF",
        "FF.....FF..wW...F..F",
        "F...ww.....ww.......",
        "F..wWw..F...w...ww.F",
        "...ww..FF.......wW..",
        "F.......F...F...ww.F",
        "....M.......FF.....F",
        "...MM..ww...F......F",
        "F......wWw.......F.F",
        "FF.....ww...wwww...F",
        "F...........wWWw....",
        "F..F....F...wwww...F",
        "...FF..........F...F",
        "....F.....M........F",
        "FF......FFF....FFFFF",
    ]},
    # Capitulo 4: deserto de Ashkar; dunas e mesas, oasis a oeste, tumba do Farao no nordeste.
    "chapter4": {"out": "world_c4", "theme": "desert", "base": [
        "MMMMM.....MMM...MMMM",
        "MM.......MMM.......M",
        "M....MM.........MM.M",
        "...MMM.....MM......M",
        "...........MMM.....M",
        "..FF...MM......MM...",
        ".FwwF..MM......MMM..",
        ".FwwF.........MM....",
        "..FF....MMM.........",
        "........MMM.....MM..",
        "MM..............MMM.",
        "M.....MM............",
        "......MMM...MM......",
        "...........MMM....MM",
        "MMM...MMM.......MMMM",
    ]},
    # Capitulo 5: vulcao Pyrr; campos de cinza, rios de lava, cratera do dragao no nordeste.
    "chapter5": {"out": "world_c5", "theme": "volcanic", "base": [
        "MMMMM.....MMM.wwwMMM",
        "MM.......MMM..wWw..M",
        "M....MM........w...M",
        "M..MMM...ww........M",
        "........wWw..MM.....",
        "..FF.....w...MMM....",
        ".FFF.........MM..ww.",
        "..F..MM.........wWw.",
        "....MMM...ww.....w..",
        ".........wWw........",
        "MM........w.....MM..",
        "M.....FF........MMM.",
        "......FFF...MM......",
        "...........MMM....MM",
        "MMM...MMM.......MMMM",
    ]},
}


def build(chapter: str) -> None:
    spec = WORLDS[chapter]
    world = WorldMap.load(ROOT / f"data/world/{chapter}.json", ROOT)
    grid = [list(r) for r in spec["base"]]
    assert all(len(r) == 20 for r in grid) and len(grid) == 15, chapter
    for x, y in world.road_cells():
        grid[y][x] = "="
    for place in world.places.values():
        if place.get("town"):
            px, py = place["pos"]
            n = 0
            for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1), (-1, 0), (1, 0), (0, -1), (0, 1)):
                x, y = px + dx, py + dy
                if 0 <= x < 20 and 0 <= y < 15 and grid[y][x] in ".F" and n < 4:
                    grid[y][x] = "V"
                    n += 1
    rows = ["".join(r) for r in grid]
    print("\n".join(rows))
    write_tmx(spec["out"], spec["theme"], rows)


def main() -> None:
    for chapter in sys.argv[1:] or list(WORLDS):
        build(chapter)


if __name__ == "__main__":
    main()
