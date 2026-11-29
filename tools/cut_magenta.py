"""Recorta poses de uma sheet com fundo magenta solido (#FF00FF) - JPG ou PNG.

    python tools/cut_magenta.py sheet.jpg out_dir

Fundo = pixels magenta (R e B altos, G baixo; tolerante ao JPEG) conectados as bordas. Gera pose_NN.png
(ordenadas por linha/coluna) e preview.png numerado. Nao depende de tom de cinza nem de grade.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cut_sheet import components, dilate  # noqa: E402


def magenta_mask(rgb: np.ndarray) -> np.ndarray:
    r, g, b = (rgb[..., i].astype(int) for i in range(3))
    return (r > 150) & (b > 150) & (g < 130) & (r - g > 60) & (b - g > 60)


GAP_FILL = 0   # colunas com ate este numero de pixels contam como vazias (--gap-fill N)


def split_by_gaps(fg: np.ndarray, x0: int, y0: int, x1: int, y1: int, min_gap: int = 3,
                  min_px: int = 300) -> list[tuple[int, int, int, int]]:
    """Separa poses que o agrupamento juntou mas que tem colunas (quase) vazias entre si."""
    sub = fg[y0:y1 + 1, x0:x1 + 1]
    cols = sub.sum(axis=0) > GAP_FILL
    runs, start = [], None
    for x, filled in enumerate(cols):
        if filled and start is None:
            start = x
        if not filled and start is not None:
            runs.append((start, x - 1)); start = None
    if start is not None:
        runs.append((start, len(cols) - 1))
    merged = [list(runs[0])] if runs else []
    for a, b in runs[1:]:
        if a - merged[-1][1] - 1 < min_gap:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    out = []
    for a, b in merged:
        part = sub[:, a:b + 1]
        if part.sum() < min_px:
            continue
        ys = np.where(part.any(axis=1))[0]
        out.append((x0 + a, y0 + ys.min(), x0 + b, y0 + ys.max()))
    return out


def main() -> None:
    import os
    if os.environ.get("FT_HD") == "1":     # conversao HD: os recortes ja existem, nada a refazer
        return
    global GAP_FILL
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    if "--gap-fill" in sys.argv:
        GAP_FILL = int(sys.argv[sys.argv.index("--gap-fill") + 1])
    out.mkdir(parents=True, exist_ok=True)
    rgb = np.array(Image.open(src).convert("RGB"))
    # magenta nunca aparece no personagem: remove todo pixel magenta, inclusive regioes fechadas
    # (entre pernas, dentro de arcos de golpe), e depois pixels de transicao JPEG rosados colados ao fundo
    key = magenta_mask(rgb)
    r, g, b = (rgb[..., i].astype(int) for i in range(3))
    pinkish = (r > 120) & (b > 120) & (g < r - 30) & (g < b - 30)
    bg = key | (dilate(key) & pinkish)
    alpha = np.where(bg, 0, 255).astype(np.uint8)
    rgba = np.dstack([rgb, alpha])
    boxes = []
    for (x0, y0, x1, y1) in components(~bg, min_px=300):
        boxes += split_by_gaps(~bg, x0, y0, x1, y1)
    boxes.sort(key=lambda bx: (bx[1] // 200, bx[0]))
    poses = []
    for i, (x0, y0, x1, y1) in enumerate(boxes):
        crop = Image.fromarray(rgba[y0:y1 + 1, x0:x1 + 1])
        crop.save(out / f"pose_{i:02d}.png")
        poses.append(crop)
    pad = 8
    prev = Image.new("RGBA", (sum(p.width for p in poses) + pad * (len(poses) + 1),
                              max(p.height for p in poses) + 2 * pad), (40, 120, 40, 255))
    draw = ImageDraw.Draw(prev)
    x = pad
    for i, p in enumerate(poses):
        prev.paste(p, (x, pad), p)
        draw.text((x + 2, 2), str(i), fill=(255, 255, 0, 255))
        x += p.width + pad
    prev.save(out / "preview.png")
    print(f"{len(poses)} poses -> {out}")


if __name__ == "__main__":
    main()
