"""Anexa o conjunto de transicao de agua (sheet magenta 4x4) ao tileset: ids 32..47.

    python tools/build_water.py assets/concept/sheets_v6/tileset_agua.png

Usa da sheet: o lago 3x3 (9 tiles), o canto interno NW (os outros 3 sao espelhados dele, para ficarem
consistentes), agua funda x2 e rasa com banco de areia. Reescreve assets/tilesets/terrain.png e maps/terrain.tsx.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_tileset import COLS, NAMES, TILE, TILE_TERRAIN  # noqa: E402
from cut_magenta import magenta_mask  # noqa: E402
from cut_sheet import components  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
WATER_NAMES = ["lake_nw", "lake_n", "lake_ne", "lake_w", "lake_c", "lake_e", "lake_sw", "lake_s", "lake_se",
               "inner_nw", "inner_ne", "inner_sw", "inner_se", "deep_c", "deep_foam", "shallow_sandbar"] + \
              [f"deep_t{m}" for m in range(16)]   # transicao funda->rasa; bits: 1 N, 2 E, 4 S, 8 W = vizinho raso
WATER_TERRAIN = ["shallow_water"] * 13 + ["deep_water", "deep_water", "shallow_water"] + ["deep_water"] * 16


def match_grass(tile: Image.Image, grass: Image.Image, tol: int = 70) -> Image.Image:
    """Troca o "chao" do tile (pixels proximos da cor media do tile de chao base) pelos pixels do tile base,
    para a borda do lago nao virar um quadrado de outro tom. Funciona para grama, areia, lama, cinza..."""
    t = np.array(tile).astype(int)
    g = np.array(grass).astype(int)
    mean = g.reshape(-1, 3).mean(axis=0)
    dist = np.abs(t - mean).sum(axis=2)
    # agua/lava/areia-da-margem ficam longe da media do chao; so o chao propriamente dito e trocado
    is_ground = dist < tol
    out = t.copy()
    out[is_ground] = g[is_ground]
    return Image.fromarray(out.astype(np.uint8))


def deep_transition(deep: Image.Image, shallow: Image.Image, mask: int, band: int = 9) -> Image.Image:
    """Tile fundo com borda suave para a agua rasa nos lados do `mask` (1 N, 2 E, 4 S, 8 W)."""
    d = np.array(deep).astype(float)
    sh = np.array(shallow).astype(float)
    yy, xx = np.mgrid[0:TILE, 0:TILE]
    alpha = np.zeros((TILE, TILE))
    if mask & 1:
        alpha = np.maximum(alpha, np.clip(1 - yy / band, 0, 1))
    if mask & 4:
        alpha = np.maximum(alpha, np.clip(1 - (TILE - 1 - yy) / band, 0, 1))
    if mask & 8:
        alpha = np.maximum(alpha, np.clip(1 - xx / band, 0, 1))
    if mask & 2:
        alpha = np.maximum(alpha, np.clip(1 - (TILE - 1 - xx) / band, 0, 1))
    # dithering ordenado (Bayer 4x4): cada pixel e raso OU fundo, sem tons intermediarios - look classico
    bayer = np.array([[0, 2], [3, 1]]) / 4.0 + 0.125        # 2x2: xadrez em 3 densidades
    thresh = np.tile(bayer, (TILE // 2, TILE // 2))
    use_shallow = alpha > thresh
    out = np.where(use_shallow[..., None], sh, d)
    return Image.fromarray(out.astype(np.uint8))


def main() -> None:
    src = Path(sys.argv[1])
    rgb = np.array(Image.open(src).convert("RGB"))
    boxes = [b for b in components(~magenta_mask(rgb), min_px=2000) if b[2] - b[0] > 150 and b[3] - b[1] > 150]
    boxes.sort(key=lambda b: ((b[1] + b[3]) // 2 // 150, b[0]))
    if len(boxes) != 16:
        raise SystemExit(f"esperava 16 celulas, achei {len(boxes)}")
    img = Image.fromarray(rgb)

    def cell(i):
        x0, y0, x1, y1 = boxes[i]
        return img.crop((x0 + 4, y0 + 4, x1 - 3, y1 - 3)).resize((TILE, TILE), Image.LANCZOS)

    # ordem na sheet: linha1: nw n ne inner_nw | linha2: w c e inner_ne | linha3: sw s se (ruim) | linha4: (ruim) deep deep_foam sandbar
    base = Image.open(ROOT / "assets/tilesets/terrain.png").convert("RGB")
    grass = base.crop((0, 0, TILE, TILE))
    lake = [match_grass(cell(i), grass) for i in (0, 1, 2, 4, 5, 6, 8, 9, 10)]
    inner_nw = match_grass(cell(3), grass)
    inners = [inner_nw, ImageOps.mirror(inner_nw), ImageOps.flip(inner_nw), ImageOps.flip(ImageOps.mirror(inner_nw))]
    extras = [cell(13), cell(14), cell(15)]
    shallow_c = lake[4]
    # agua funda = textura da rasa escurecida/azulada (mantem as ondulacoes; contraste suave com a rasa)
    sh = np.array(shallow_c).astype(float)
    deep_tint = np.array([36, 70, 160], dtype=float)
    deep_arr = (sh * 0.45 + deep_tint * 0.55).clip(0, 255).astype(np.uint8)
    deep_c = Image.fromarray(deep_arr)
    extras[0] = deep_c
    extras[1] = Image.fromarray(((np.array(cell(14)).astype(float) * 0.5 + deep_arr * 0.5)).astype(np.uint8))
    tiles = lake + inners + extras + [deep_transition(deep_c, shallow_c, m) for m in range(16)]

    rows = (len(NAMES) + len(tiles) + COLS - 1) // COLS
    sheet = Image.new("RGB", (TILE * COLS, TILE * rows))
    sheet.paste(base.crop((0, 0, TILE * COLS, TILE * (len(NAMES) // COLS))), (0, 0))
    for k, t in enumerate(tiles):
        i = len(NAMES) + k
        sheet.paste(t, ((i % COLS) * TILE, (i // COLS) * TILE))
    sheet.save(ROOT / "assets/tilesets/terrain.png")

    names = NAMES + WATER_NAMES
    terrains = list(TILE_TERRAIN) + WATER_TERRAIN
    tsx = ['<?xml version="1.0" encoding="UTF-8"?>',
           f'<tileset version="1.10" name="terrain" tilewidth="{TILE}" tileheight="{TILE}" tilecount="{len(names)}" columns="{COLS}">',
           f' <image source="../assets/tilesets/terrain.png" width="{sheet.width}" height="{sheet.height}"/>']
    for i, (name, terrain) in enumerate(zip(names, terrains)):
        tsx += [f'  <tile id="{i}">', '   <properties>', f'    <property name="terrain" value="{terrain}"/>',
                f'    <property name="kind" value="{name}"/>', '   </properties>', '  </tile>']
    tsx.append('</tileset>')
    (ROOT / "maps/terrain.tsx").write_text("\n".join(tsx) + "\n", encoding="utf-8")
    print(f"tileset {sheet.size}, {len(names)} tiles")


if __name__ == "__main__":
    main()
