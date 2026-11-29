"""LEGADO: tileset provisorio 32x32 (PNG + .tsx) e mapas .tmx desenhados por codigo.

Os desenhos dos mapas (MAPS) continuam sendo a fonte de verdade, mas quem gera os .tmx agora e
tools/build_maps.py (tileset definitivo em assets/tilesets/terrain.png, feito por tools/build_tileset.py).
Rodar este script SOBRESCREVE maps/terrain.tsx e os .tmx com o placeholder — so faca isso de proposito.

    python tools/generate_placeholder_assets.py --force
"""
from __future__ import annotations

import os
import random
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TILE = 32

# ordem = id do tile no tileset
TILES = ["plain", "forest", "mountain", "shallow_water", "deep_water", "road", "village"]

LEGEND = {".": "plain", "F": "forest", "M": "mountain", "w": "shallow_water",
          "W": "deep_water", "=": "road", "V": "village"}

TEST_MAP = [
    "MMMMMMFFF.....FFMMMM",
    "MMMFF.....ww.....FMM",
    "MMF......wWWw.....FM",
    "MF...FF..wWWw..F...M",
    "F...FFF..wWw...FF...",
    "....FF....w.....F...",
    "====================",
    "....V.....w....V....",
    "..........ww........",
    "...FF.....wW.....FF.",
    "..FFF....wWW....FFF.",
    ".MM.....wWW......F..",
    "MMM.....wW....MM....",
    "MMMF...ww.....MMM...",
    "MMMMFF.w.....MMMMMMM",
]


FORT_MAP = [
    "MMMMMMMMMMFFFFF.....MMMMMMMMMM",
    "MMMMMFF........FF...MMM....MMM",
    "MMMF.....ww.....F...M...V...MM",
    "MMF.....wWWw........=====...MM",
    "MF.....wWWWw....FF..=...=...MM",
    "F......wWWw....FFF..=.V.=...FM",
    "F.......ww......F...=====....M",
    "..FF.....w..............=.....",
    ".FFF.....w.......MM.....=..FF.",
    "..F......w......MMMM....=..FFF",
    "........ww......MMM.....=...F.",
    "........w...............=.....",
    "...FF...w.......FF......=.....",
    "..FFF..ww......FFF......=..MM.",
    "..FF...w........F.......=.MMMM",
    "=========================..MMM",
    ".....V.ww.......FF........MMMM",
    "......ww.......FFF.........MMM",
    "MM...ww.........F..........MMM",
    "MMM..w.....FF............MMMMM",
    "MMMM.w....FFFF.........MMMMMMM",
    "MMMMMwMMMMMMMMMFFFF....MMMMMMM",
]

MAPS = {"test_battle": TEST_MAP, "goblin_fort": FORT_MAP}


def _speckle(surf, rng, color, n, size=1):
    for _ in range(n):
        pygame.draw.rect(surf, color, (rng.randrange(TILE), rng.randrange(TILE), size, size))


def draw_tile(kind: str, rng: random.Random) -> pygame.Surface:
    s = pygame.Surface((TILE, TILE))
    grass = (86, 160, 72)
    if kind == "plain":
        s.fill(grass)
        _speckle(s, rng, (70, 138, 58), 30, 2)
        _speckle(s, rng, (120, 190, 96), 12, 1)
    elif kind == "forest":
        s.fill((60, 120, 52))
        for cx, cy in ((9, 10), (23, 9), (16, 22), (6, 25), (26, 24)):
            pygame.draw.rect(s, (92, 64, 36), (cx - 1, cy + 3, 3, 5))
            pygame.draw.circle(s, (28, 84, 36), (cx, cy), 6)
            pygame.draw.circle(s, (46, 110, 48), (cx - 2, cy - 2), 3)
    elif kind == "mountain":
        s.fill((120, 150, 90))
        pygame.draw.polygon(s, (110, 96, 84), [(2, 30), (16, 4), (30, 30)])
        pygame.draw.polygon(s, (140, 126, 112), [(16, 4), (30, 30), (18, 30)])
        pygame.draw.polygon(s, (236, 236, 240), [(16, 4), (12, 12), (20, 12)])
    elif kind == "shallow_water":
        s.fill((80, 150, 210))
        for y in (8, 18, 27):
            pygame.draw.line(s, (150, 200, 240), (4 + y % 7, y), (14 + y % 7, y), 1)
    elif kind == "deep_water":
        s.fill((34, 70, 150))
        for y in (7, 17, 26):
            pygame.draw.line(s, (70, 110, 190), (8 + y % 5, y), (20 + y % 5, y), 1)
    elif kind == "road":
        s.fill(grass)
        pygame.draw.rect(s, (196, 170, 120), (0, 8, TILE, 16))
        _speckle(s, rng, (170, 146, 100), 20, 2)
    elif kind == "village":
        s.fill(grass)
        pygame.draw.rect(s, (220, 200, 160), (7, 14, 18, 14))
        pygame.draw.polygon(s, (170, 60, 50), [(4, 15), (16, 4), (28, 15)])
        pygame.draw.rect(s, (110, 70, 40), (14, 20, 5, 8))
    return s


def write_tileset_png(path: Path) -> None:
    rng = random.Random(42)
    sheet = pygame.Surface((TILE * len(TILES), TILE))
    for i, kind in enumerate(TILES):
        sheet.blit(draw_tile(kind, rng), (i * TILE, 0))
    pygame.image.save(sheet, str(path))


def write_tsx(path: Path, image_rel: str) -> None:
    tiles_xml = "\n".join(
        f'  <tile id="{i}">\n   <properties>\n    <property name="terrain" value="{t}"/>\n'
        f"   </properties>\n  </tile>"
        for i, t in enumerate(TILES)
    )
    path.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<tileset version="1.10" name="terrain" tilewidth="{TILE}" tileheight="{TILE}" '
        f'tilecount="{len(TILES)}" columns="{len(TILES)}">\n'
        f' <image source="{image_rel}" width="{TILE * len(TILES)}" height="{TILE}"/>\n'
        f"{tiles_xml}\n</tileset>\n",
        encoding="utf-8",
    )


def write_tmx(path: Path, tsx_rel: str, rows: list[str]) -> None:
    assert all(len(r) == len(rows[0]) for r in rows), f"{path.name}: linhas com larguras diferentes"
    w, h = len(rows[0]), len(rows)
    gid = {t: i + 1 for i, t in enumerate(TILES)}
    csv = ",\n".join(",".join(str(gid[LEGEND[c]]) for c in row) for row in rows)
    path.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<map version="1.10" orientation="orthogonal" renderorder="right-down" '
        f'width="{w}" height="{h}" tilewidth="{TILE}" tileheight="{TILE}" infinite="0" '
        f'nextlayerid="2" nextobjectid="1">\n'
        f' <tileset firstgid="1" source="{tsx_rel}"/>\n'
        f' <layer id="1" name="ground" width="{w}" height="{h}">\n'
        f'  <data encoding="csv">\n{csv}\n</data>\n </layer>\n</map>\n',
        encoding="utf-8",
    )


def main() -> None:
    import sys
    if "--force" not in sys.argv:
        raise SystemExit("Legado: use tools/build_maps.py. Para sobrescrever com o placeholder, passe --force.")
    pygame.init()
    png = ROOT / "assets/tilesets/terrain_placeholder.png"
    tsx = ROOT / "maps/terrain.tsx"
    write_tileset_png(png)
    write_tsx(tsx, os.path.relpath(png, tsx.parent))
    print(f"Gerado:\n  {png}\n  {tsx}")
    for name, rows in MAPS.items():
        tmx = ROOT / f"maps/{name}.tmx"
        write_tmx(tmx, os.path.relpath(tsx, tmx.parent), rows)
        print(f"  {tmx}  ({len(rows[0])}x{len(rows)})")


if __name__ == "__main__":
    main()
