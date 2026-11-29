"""Recorta folhas de icones 4x4 (fundo magenta) em assets/icons/<item_id>.png.

    python tools/cut_icons.py                 # todas as folhas de assets/concept/icons/
    python tools/cut_icons.py icons_3         # so uma

A ordem dos itens de cada folha esta em assets/concept/prompts/icons/order.json (leitura: esquerda->direita,
cima->baixo). Cada mancha de primeiro plano vai para a celula da grade onde fica o seu centro; a franja
magenta vira contorno; o icone e centrado num quadrado transparente e reduzido para ICON px.
Gera tambem assets/concept/icons/<folha>_preview.png com os icones na ordem e o id de cada um.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from cut_magenta import magenta_mask  # noqa: E402
from cut_sheet import components, dilate  # noqa: E402

ICON = 52
GRID = 4
OUTLINE = (26, 26, 36)


def cut(sheet: str, order: list[str]) -> list[tuple[str, Image.Image]]:
    im = Image.open(ROOT / "assets/concept/icons" / f"{sheet}.png").convert("RGBA")
    a = np.array(im)
    fg = ~magenta_mask(a[..., :3])
    h, w = fg.shape
    cells: dict[int, list] = {}
    for x0, y0, x1, y1, n in components(fg, min_px=60, with_px=True):
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        idx = int(cy * GRID / h) * GRID + int(cx * GRID / w)
        cells.setdefault(idx, []).append((x0, y0, x1, y1, n))
    out = []
    for i, item in enumerate(order):
        parts = cells.get(i)
        if not parts:
            print(f"  {sheet}: celula {i + 1} ({item}) vazia!")
            continue
        x0 = min(p[0] for p in parts); y0 = min(p[1] for p in parts)
        x1 = max(p[2] for p in parts); y1 = max(p[3] for p in parts)
        crop = a[y0:y1 + 1, x0:x1 + 1].copy()
        bg = magenta_mask(crop[..., :3])
        crop[bg, 3] = 0
        r, g, b = (crop[..., k].astype(int) for k in range(3))
        near_bg = dilate(dilate(bg))      # so a borda encostada no fundo (roxos de verdade no meio ficam)
        fringe = (~bg) & near_bg & (r > g + 40) & (b > g + 40) & (abs(r - b) < 50)   # mistura com o fundo -> contorno
        crop[fringe, :3] = OUTLINE
        icon = Image.fromarray(crop)
        side = max(icon.size)
        sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        sq.alpha_composite(icon, ((side - icon.width) // 2, (side - icon.height) // 2))
        out.append((item, sq.resize((ICON, ICON), Image.LANCZOS)))
    extra = sorted(k for k in cells if k >= len(order))
    if extra:
        print(f"  {sheet}: manchas fora das celulas esperadas: {[k + 1 for k in extra]}")
    return out


def main() -> None:
    order = json.loads((ROOT / "assets/concept/prompts/icons/order.json").read_text())
    names = sys.argv[1:] or [n for n in order if (ROOT / "assets/concept/icons" / f"{n}.png").exists()]
    (ROOT / "assets/icons").mkdir(parents=True, exist_ok=True)
    for sheet in names:
        icons = cut(sheet, order[sheet])
        prev = Image.new("RGBA", (GRID * 120, ((len(icons) + GRID - 1) // GRID) * 100), (34, 40, 62, 255))
        d = ImageDraw.Draw(prev)
        for i, (item, img) in enumerate(icons):
            img.save(ROOT / "assets/icons" / f"{item}.png")
            x, y = (i % GRID) * 120, (i // GRID) * 100
            prev.alpha_composite(img.resize((ICON, ICON)), (x + 34, y + 8))
            d.text((x + 4, y + 70), item[:19], fill=(220, 220, 230))
        prev.save(ROOT / "assets/concept/icons" / f"{sheet}_preview.png")
        print(f"{sheet}: {len(icons)}/{len(order[sheet])} icones")


if __name__ == "__main__":
    main()
