"""Remove sobras de poses vizinhas (pedacos de arco/arma soltos) dos quadros das tiras prontas.

    python tools/clean_strips.py [--hd] classe [...]

Em cada quadro fica a maior mancha (o personagem) e as manchas proximas dela (arma, efeito colado);
pedacos isolados encostados na borda esquerda/direita do quadro, ou longe do corpo, sao apagados.
"""
from __future__ import annotations

import sys
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


def _labels(m):
    h, w = m.shape
    lab = np.zeros((h, w), int); n = 0; sizes = {}
    for y, x in zip(*np.where(m)):
        if lab[y, x]:
            continue
        n += 1; q = deque([(y, x)]); lab[y, x] = n; c = 0
        while q:
            cy, cx = q.popleft(); c += 1
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    yy, xx = cy + dy, cx + dx
                    if 0 <= yy < h and 0 <= xx < w and m[yy, xx] and not lab[yy, xx]:
                        lab[yy, xx] = n; q.append((yy, xx))
        sizes[n] = c
    return lab, sizes


def clean_frame(f: np.ndarray) -> np.ndarray:
    m = f[..., 3] > 0
    if not m.any():
        return f
    lab, sizes = _labels(m)
    main = max(sizes, key=sizes.get)
    size = f.shape[0]
    gap = max(2, size // 32)
    keep = lab == main
    for _ in range(gap):                     # vizinhanca do corpo
        p = np.pad(keep, 1)
        keep = keep | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
    out = f.copy()
    for k, n in sizes.items():
        if k == main:
            continue
        part = lab == k
        ys, xs = np.where(part)
        touches_side = xs.min() == 0 or xs.max() == size - 1
        near = (part & keep).any()
        big = n >= sizes[main] * 0.4
        if (touches_side and not near) or (not near and not big):
            out[part] = 0
    return out


def main() -> None:
    args = sys.argv[1:]
    hd = "--hd" in args
    names = [a for a in args if not a.startswith("--")]
    d = ROOT / "assets/sprites" / ("strips_hd" if hd else "strips")
    for n in names:
        p = d / f"{n}.png"
        if not p.exists():
            continue
        a = np.array(Image.open(p).convert("RGBA"))
        s = a.shape[0]
        for i in range(a.shape[1] // s):
            a[:, i * s:(i + 1) * s] = clean_frame(a[:, i * s:(i + 1) * s])
        Image.fromarray(a).save(p)
    print(len(names), "tiras limpas", "(hd)" if hd else "")


if __name__ == "__main__":
    main()
