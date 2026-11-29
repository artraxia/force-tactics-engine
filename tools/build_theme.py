"""Monta assets/tilesets/<tema>.png (8x8 = 32 slots + 16 de liquido + 16 transicoes) e maps/<tema>.tsx.

    python tools/build_theme.py <tema> [sheet_principal.png] [sheet_liquido.png]

Padrao: assets/concept/sheets_themes/<tema>.png e <tema>_liquid.png (grassland usa tileset_agua.png do v6).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_water import deep_transition, match_grass  # noqa: E402
from cut_magenta import magenta_mask  # noqa: E402
from cut_sheet import components  # noqa: E402
from themes import SLOT_NAMES, THEMES  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TILE, COLS = 32, 8
LIQUID_NAMES = ["lake_nw", "lake_n", "lake_ne", "lake_w", "lake_c", "lake_e", "lake_sw", "lake_s", "lake_se",
                "inner_nw", "inner_ne", "inner_sw", "inner_se", "deep_c", "deep_foam", "shallow_sandbar"] + \
               [f"deep_t{m}" for m in range(16)]


def cells(path: Path, expected: int, min_side: int = 100) -> list[Image.Image]:
    """Celulas da sheet em ordem de leitura. Celulas nao quadradas sao recortadas no quadrado central."""
    rgb = np.array(Image.open(path).convert("RGB"))
    boxes = [b for b in components(~magenta_mask(rgb), min_px=2000) if b[2] - b[0] > min_side and b[3] - b[1] > min_side]
    if len(boxes) != expected:
        raise SystemExit(f"{path.name}: esperava {expected} celulas, achei {len(boxes)}")
    band = 120 if expected == 32 else 150
    boxes.sort(key=lambda b: ((b[1] + b[3]) // 2 // band, b[0]))
    img = Image.fromarray(rgb)
    out = []
    for x0, y0, x1, y1 in boxes:
        x0, y0, x1, y1 = x0 + 4, y0 + 4, x1 - 3, y1 - 3
        w, h = x1 - x0, y1 - y0
        if w > h * 1.15:            # celula larga: quadrado central
            cx = (x0 + x1) // 2
            x0, x1 = cx - h // 2, cx + h // 2
        elif h > w * 1.15:
            cy = (y0 + y1) // 2
            y0, y1 = cy - w // 2, cy + w // 2
        out.append(img.crop((x0, y0, x1, y1)).resize((TILE, TILE), Image.LANCZOS))
    return out


def slot_terrains(theme: dict) -> list[str]:
    g, f, r = theme["ground"], theme["forest"], theme["rock"]
    return ([g] * 5 + ["road"] * 3 + [f] * 3 + [g, g] + [r] * 3 + [t for _, t in theme["decor"]] +
            ["village", "village", "village", g, "road", "road", "road", g])


def main() -> None:
    name = sys.argv[1]
    theme = THEMES[name]
    main_sheet = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / f"assets/concept/sheets_themes/{name}.png"
    liq_default = ROOT / ("assets/concept/sheets_v6/tileset_agua.png" if name == "grassland" else f"assets/concept/sheets_themes/{name}_liquid.png")
    liq_sq = ROOT / f"assets/concept/sheets_themes/{name}_liquid_sq.png"
    if len(sys.argv) <= 3 and name != "grassland" and liq_sq.exists():
        liq_default = liq_sq
    liq_sheet = Path(sys.argv[3]) if len(sys.argv) > 3 else liq_default

    main_tiles = cells(main_sheet, 32)
    # variacoes de chao (b, c, detalhes) com a mesma cor media do chao base: sem efeito de colcha de retalhos
    base_mean = np.array(main_tiles[0]).reshape(-1, 3).mean(axis=0)
    for i in (1, 2, 3, 4):
        arr = np.array(main_tiles[i]).astype(float)
        shift = base_mean - arr.reshape(-1, 3).mean(axis=0)
        main_tiles[i] = Image.fromarray((arr + shift * 0.8).clip(0, 255).astype(np.uint8))
    liq = cells(liq_sheet, 16, min_side=150)
    # ordem na sheet: padrao = lago 3x3 nas colunas 1-3 das linhas 1-3; a coluna 4 e a linha 4 variam por geracao.
    # theme["liquid_order"] = dict(inner=idx, deep=idx, foam=idx, island=idx) corrige quando o Gemini troca.
    order = dict(inner=3, inner_corner="nw", deep=13, foam=14, island=15)
    order.update(theme.get("liquid_order", {}))
    ground = main_tiles[0]
    lake = [match_grass(liq[i], ground) for i in (0, 1, 2, 4, 5, 6, 8, 9, 10)]
    given = match_grass(liq[order["inner"]], ground)
    # normaliza o canto dado para NW (espelhando), depois deriva NE, SW, SE
    corner = order["inner_corner"]
    inner = given
    if "e" in corner:
        inner = ImageOps.mirror(inner)
    if "s" in corner:
        inner = ImageOps.flip(inner)
    inners = [inner, ImageOps.mirror(inner), ImageOps.flip(inner), ImageOps.flip(ImageOps.mirror(inner))]
    dark = theme.get("liquid_darken", 1.0)
    if dark != 1.0:
        def darken(im):
            a = np.array(im).astype(float)
            g = np.array(ground).astype(float).reshape(-1, 3).mean(axis=0)
            # escurece so o que nao e chao (distancia da media do chao > 70)
            is_ground = np.abs(a - g).sum(axis=2) < 70
            out = a * dark
            out[is_ground] = a[is_ground]
            return Image.fromarray(out.clip(0, 255).astype(np.uint8))
        lake = [darken(t) for t in lake]
        inners = [darken(t) for t in inners]
        liq = [darken(t) for t in liq]
    shallow_c = lake[4]
    sh = np.array(shallow_c).astype(float)
    deep_src = np.array(liq[order["deep"]]).astype(float)
    deep_arr = (sh * 0.45 + deep_src.mean(axis=(0, 1)) * 0.55).clip(0, 255).astype(np.uint8)
    deep_c = Image.fromarray(deep_arr)
    deep_foam = Image.fromarray(((np.array(liq[order["foam"]]).astype(float) * 0.5 + deep_arr * 0.5)).astype(np.uint8))
    liquid = lake + inners + [deep_c, deep_foam, match_grass(liq[order["island"]], ground)] + \
        [deep_transition(deep_c, shallow_c, m) for m in range(16)]

    tiles = main_tiles + liquid
    names = SLOT_NAMES + LIQUID_NAMES
    terrains = slot_terrains(theme) + [theme["shallow"]] * 13 + [theme["deep"], theme["deep"], theme["shallow"]] + [theme["deep"]] * 16
    rows = (len(tiles) + COLS - 1) // COLS
    sheet = Image.new("RGB", (TILE * COLS, TILE * rows))
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % COLS) * TILE, (i // COLS) * TILE))
    out = ROOT / f"assets/tilesets/{name}.png"
    sheet.save(out)
    tsx = ['<?xml version="1.0" encoding="UTF-8"?>',
           f'<tileset version="1.10" name="{name}" tilewidth="{TILE}" tileheight="{TILE}" tilecount="{len(tiles)}" columns="{COLS}">',
           f' <image source="../assets/tilesets/{name}.png" width="{sheet.width}" height="{sheet.height}"/>']
    for i, (n, t) in enumerate(zip(names, terrains)):
        tsx += [f'  <tile id="{i}">', '   <properties>', f'    <property name="terrain" value="{t}"/>',
                f'    <property name="kind" value="{n}"/>', '   </properties>', '  </tile>']
    tsx.append('</tileset>')
    (ROOT / f"maps/{name}.tsx").write_text("\n".join(tsx) + "\n", encoding="utf-8")
    print(f"{out} ({sheet.size}, {len(tiles)} tiles) + maps/{name}.tsx")


if __name__ == "__main__":
    main()
