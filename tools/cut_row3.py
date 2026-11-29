"""Recorta uma folha magenta de 1 linha com 3 poses (arremesso): cada mancha vai para o terco que contem o seu
centro. python tools/cut_row3.py folha.png pasta"""
import sys
from collections import deque
from pathlib import Path
import numpy as np
from PIL import Image
im = np.array(Image.open(sys.argv[1]).convert("RGB")).astype(int); out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
r, g, b = im[..., 0], im[..., 1], im[..., 2]
fg = ~((r > 150) & (b > 150) & (g < 130) & (r - g > 60) & (b - g > 60))
H, W = fg.shape; lab = np.zeros((H, W), np.int32); n = 0; info = []
for y0, x0 in zip(*np.nonzero(fg)):
    if lab[y0, x0]:
        continue
    n += 1; lab[y0, x0] = n; q = deque([(y0, x0)]); xs = [x0]; c = 0
    while q:
        y, x = q.popleft(); c += 1
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            yy, xx = y + dy, x + dx
            if 0 <= yy < H and 0 <= xx < W and fg[yy, xx] and not lab[yy, xx]:
                lab[yy, xx] = n; q.append((yy, xx)); xs.append(xx)
    info.append((c, (min(xs) + max(xs)) / 2))
cells = {}
for k, (c, cx) in enumerate(info, 1):
    if c >= 40:
        cells.setdefault(min(2, int(cx * 3 // W)), []).append(k)
for i in range(3):
    m = np.isin(lab, cells.get(i, [])); ys, xs = np.nonzero(m)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    Image.fromarray(np.dstack([im[y0:y1, x0:x1].astype(np.uint8), (m[y0:y1, x0:x1] * 255).astype(np.uint8)]), "RGBA").save(out / f"pose_{i:02d}.png")
print(out, "3 poses")
