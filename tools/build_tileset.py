"""Monta assets/tilesets/terrain.png (8x4 tiles de 32 px) + maps/terrain.tsx a partir da sheet magenta do Gemini.

    python tools/build_tileset.py assets/concept/sheets_v6/tileset_terreno.png

Cada celula (separada por magenta) vira um tile 32x32. A ordem (linha, coluna) segue o prompt
assets/concept/prompts/Tileset_Terreno.txt; TILE_TERRAIN diz o terreno de jogo de cada id.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cut_magenta import magenta_mask  # noqa: E402
from cut_sheet import components  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TILE = 32
COLS = 8

# id -> terreno de jogo (propriedade `terrain` no .tsx)
TILE_TERRAIN = (
    ["plain"] * 5 + ["road"] * 3 +                       # 0-4 grama, 5 estrada H, 6 V, 7 cruzamento
    ["forest"] * 3 + ["plain", "plain"] + ["mountain"] * 3 +   # 8-10 floresta, 11 arvore, 12 arbusto, 13-15 montanha
    ["shallow_water"] * 2 + ["deep_water"] * 2 + ["shallow_water"] * 4 +   # 16-17 rasa, 18-19 funda, 20-23 margens N S O L
    ["village", "village", "village", "plain", "road", "road", "road", "plain"]   # 24-25 casas, 26 poco, 27 cerca, 28-29 pontes, 30 placa, 31 trigo
)
NAMES = ["grass_a", "grass_b", "grass_c", "grass_flowers", "grass_pebbles", "road_h", "road_v", "road_cross",
         "forest_a", "forest_b", "forest_c", "tree", "bush", "mountain_a", "mountain_b", "mountain_snow",
         "shallow_a", "shallow_b", "deep_a", "deep_b", "shore_n", "shore_s", "shore_w", "shore_e",
         "house_red", "house_blue", "well", "fence", "bridge_h", "bridge_v", "signpost", "wheat"]


def main() -> None:
    src = Path(sys.argv[1])
    rgb = np.array(Image.open(src).convert("RGB"))
    bg = magenta_mask(rgb)
    boxes = components(~bg, min_px=2000)
    if len(boxes) != len(NAMES):
        raise SystemExit(f"esperava {len(NAMES)} celulas, achei {len(boxes)}")
    # ordena por linha (centro y agrupado) e coluna
    boxes.sort(key=lambda b: ((b[1] + b[3]) // 2 // 120, b[0]))
    sheet = Image.new("RGB", (TILE * COLS, TILE * (len(NAMES) // COLS)))
    img = Image.fromarray(rgb)
    for i, (x0, y0, x1, y1) in enumerate(boxes):
        # recorta 4 px para dentro (evita franja magenta) e reduz
        cell = img.crop((x0 + 4, y0 + 4, x1 - 3, y1 - 3)).resize((TILE, TILE), Image.LANCZOS)
        sheet.paste(cell, ((i % COLS) * TILE, (i // COLS) * TILE))
    out = ROOT / "assets/tilesets/terrain.png"
    sheet.save(out)
    tsx = ['<?xml version="1.0" encoding="UTF-8"?>',
           f'<tileset version="1.10" name="terrain" tilewidth="{TILE}" tileheight="{TILE}" tilecount="{len(NAMES)}" columns="{COLS}">',
           f' <image source="../assets/tilesets/terrain.png" width="{sheet.width}" height="{sheet.height}"/>']
    for i, (name, terrain) in enumerate(zip(NAMES, TILE_TERRAIN)):
        tsx += [f'  <tile id="{i}">', '   <properties>', f'    <property name="terrain" value="{terrain}"/>',
                f'    <property name="kind" value="{name}"/>', '   </properties>', '  </tile>']
    tsx.append('</tileset>')
    (ROOT / "maps/terrain.tsx").write_text("\n".join(tsx) + "\n", encoding="utf-8")
    print(f"{out} ({sheet.size}) + maps/terrain.tsx")


if __name__ == "__main__":
    main()
