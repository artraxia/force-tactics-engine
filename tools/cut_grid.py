"""Recorta uma sheet magenta pela GRADE (linhas x colunas), para quando as poses se encostam (foices, clavas).

    python tools/cut_grid.py sheet.png out_dir [--rows 2] [--cols 6] [--min-part 6]

--min-part P: descarta pedacos soltos menores que P% da maior mancha da celula (sobras de armas vizinhas).

Cada celula vira pose_NN.png (ordem de leitura). Dentro da celula ficam as manchas cujo centro esta nela
(pedacos de armas vizinhas que invadem a borda sao descartados); a franja magenta da borda vira contorno.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cut_magenta import magenta_mask  # noqa: E402
from cut_sheet import components, dilate  # noqa: E402

OUTLINE = (26, 26, 36)


def main() -> None:
    import os
    if os.environ.get("FT_HD") == "1":     # conversao HD: os recortes ja existem, nada a refazer
        return
    args = sys.argv[1:]
    opt = lambda n, d: int(args[args.index(n) + 1]) if n in args else d  # noqa: E731
    src, out = Path(args[0]), Path(args[1])
    rows, cols = opt("--rows", 2), opt("--cols", 6)
    min_part = opt("--min-part", 0) / 100
    a = np.array(Image.open(src).convert("RGBA"))
    bg = magenta_mask(a[..., :3])
    h, w = bg.shape
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("pose_*.png"):
        old.unlink()
    comps = components(~bg, min_px=30, with_px=True)
    fg = ~bg

    def cell_of(comp):
        """Celula com mais pixels da mancha (arma comprida que invade a vizinha nao muda o dono)."""
        x0, y0, x1, y1, _ = comp
        best, best_n = None, -1
        for rr in range(rows):
            for cc in range(cols):
                ax0, ax1 = max(x0, cc * w // cols), min(x1 + 1, (cc + 1) * w // cols)
                ay0, ay1 = max(y0, rr * h // rows), min(y1 + 1, (rr + 1) * h // rows)
                if ax0 < ax1 and ay0 < ay1:
                    k = int(fg[ay0:ay1, ax0:ax1].sum())
                    if k > best_n:
                        best, best_n = (rr, cc), k
        return best

    owner = {comp: cell_of(comp) for comp in comps}
    n = 0
    for r in range(rows):
        for c in range(cols):
            cx0, cx1 = c * w // cols, (c + 1) * w // cols
            cy0, cy1 = r * h // rows, (r + 1) * h // rows
            keep = np.zeros_like(bg)
            for comp in comps:
                if owner[comp] == (r, c):
                    x0, y0, x1, y1, _ = comp
                    keep[y0:y1 + 1, x0:x1 + 1] = True
            keep &= ~bg
            # a celula corta o que passar da borda dela
            cell = np.zeros_like(bg); cell[cy0:cy1, cx0:cx1] = True
            keep &= cell
            if not keep.any():           # figura grudada na vizinha (arma encostando): usa o que esta na celula
                keep = fg & cell
            if not keep.any():
                print(f"celula {r},{c} vazia"); continue
            # pontas de armas vizinhas cortadas pela borda: pedacos pequenos encostados na borda da celula
            parts = components(keep, min_px=1, with_px=True)
            biggest = max(p[4] for p in parts)
            for x0, y0, x1, y1, npx in parts:
                touches = x0 <= cx0 or x1 >= cx1 - 1 or y0 <= cy0 or y1 >= cy1 - 1
                if (touches and npx < 0.25 * biggest) or npx < min_part * biggest:
                    keep[y0:y1 + 1, x0:x1 + 1] = False
            ys, xs = np.where(keep)
            crop = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1].copy()
            k = keep[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
            crop[~k, 3] = 0
            rr, gg, bb = (crop[..., i].astype(int) for i in range(3))
            fringe = k & dilate(dilate(~k)) & (rr > gg + 40) & (bb > gg + 40) & (abs(rr - bb) < 50)
            crop[fringe, :3] = OUTLINE
            Image.fromarray(crop).save(out / f"pose_{n:02d}.png")
            n += 1
    print(f"{n} poses -> {out}")


if __name__ == "__main__":
    main()
