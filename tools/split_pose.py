"""Divide um PNG com N figuras lado a lado (recorte que as juntou) em N arquivos.

    python tools/split_pose.py pose.png N out_prefix

Corta nas N-1 colunas mais vazias, separadas por pelo menos 1/(2N) da largura.
"""
from __future__ import annotations

import sys

import numpy as np
from PIL import Image


def main() -> None:
    import os
    if os.environ.get("FT_HD") == "1":     # conversao HD: os recortes ja existem, nada a refazer
        return
    path, n, prefix = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    im = Image.open(path).convert("RGBA")
    a = np.array(im)[..., 3] > 0
    cols = a.sum(0).astype(float)
    w = len(cols)
    min_dist = w // (2 * n)
    order = np.argsort(cols)
    cuts: list[int] = []
    for x in order:
        x = int(x)
        if x < min_dist or x > w - min_dist:
            continue
        if all(abs(x - c) >= min_dist for c in cuts):
            cuts.append(x)
        if len(cuts) == n - 1:
            break
    bounds = [0] + sorted(cuts) + [w]
    k = 0
    for x0, x1 in zip(bounds, bounds[1:]):
        part = a[:, x0:x1]
        ys, xs = np.where(part.any(1))[0], np.where(part.any(0))[0]
        if len(ys) == 0:
            continue
        im.crop((x0 + xs.min(), ys.min(), x0 + xs.max() + 1, ys.max() + 1)).save(f"{prefix}{k}.png")
        k += 1
    print(f"{path}: {k} partes (cortes em {sorted(cuts)})")


if __name__ == "__main__":
    main()
