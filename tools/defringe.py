"""Remove a franja magenta (mistura do fundo #FF00FF com o contorno) das poses recortadas.

    python tools/defringe.py <pasta_ou_png> [...]

Pixels opacos com tom magenta (R e B altos em relacao a G, R ~ B) viram a cor do contorno #1A1A24;
roxos de verdade (B bem maior que R, ex.: orbe do druida) sao preservados. Sobrescreve os PNGs.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image

OUTLINE = (26, 26, 36)


def defringe(path: Path) -> int:
    a = np.array(Image.open(path).convert("RGBA")).astype(int)
    r, g, b, al = a[..., 0], a[..., 1], a[..., 2], a[..., 3]
    mask = (al > 0) & (r > g + 40) & (b > g + 40) & (abs(r - b) < 50)
    a[mask, :3] = OUTLINE
    Image.fromarray(a.astype(np.uint8)).save(path)
    return int(mask.sum())


def main() -> None:
    import os
    if os.environ.get("FT_HD") == "1":     # conversao HD: os recortes ja existem, nada a refazer
        return
    for arg in sys.argv[1:]:
        p = Path(arg)
        files = sorted(p.glob("pose_*.png")) if p.is_dir() else [p]
        print(p, sum(defringe(f) for f in files), "pixels")


if __name__ == "__main__":
    main()
