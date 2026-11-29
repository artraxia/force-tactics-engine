"""Recorta uma folha magenta de 2 linhas x 6 em 12 poses usando divisas definidas a mao: cada mancha conectada
vai inteira para a celula que contem o seu centro (arma solta ou rastro do golpe ficam com o dono).

    python tools/cut_bounds.py folha.png pasta_saida y_divisa "x1,x2,x3,x4,x5" "x1,x2,x3,x4,x5"
"""
import sys
from collections import deque
from pathlib import Path
import numpy as np
from PIL import Image

sheet, out, ysplit = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3])
xb = [[int(v) for v in sys.argv[4].split(",")], [int(v) for v in sys.argv[5].split(",")]]
im = np.array(Image.open(sheet).convert("RGB")).astype(int)
r, g, b = im[..., 0], im[..., 1], im[..., 2]
fg = ~((r > 150) & (b > 150) & (g < 130) & (r - g > 60) & (b - g > 60))
H, W = fg.shape
lab = np.zeros((H, W), np.int32); n = 0; info = []
for y0, x0 in zip(*np.nonzero(fg)):
    if lab[y0, x0]:
        continue
    n += 1; lab[y0, x0] = n; q = deque([(y0, x0)]); ys = [y0]; xs = [x0]
    while q:
        y, x = q.popleft()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            yy, xx = y + dy, x + dx
            if 0 <= yy < H and 0 <= xx < W and fg[yy, xx] and not lab[yy, xx]:
                lab[yy, xx] = n; q.append((yy, xx)); ys.append(yy); xs.append(xx)
    info.append((len(ys), (min(ys) + max(ys)) / 2, (min(xs) + max(xs)) / 2))
cells = {}
for k, (size, cy, cx) in enumerate(info, 1):
    if size < 30:
        continue
    row = 0 if cy < ysplit else 1
    col = sum(cx >= v for v in xb[row])
    cells.setdefault(row * 6 + col, []).append(k)
out.mkdir(parents=True, exist_ok=True)
for i in range(12):
    m = np.isin(lab, cells.get(i, []))
    ys, xs = np.nonzero(m)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    rgba = np.dstack([im[y0:y1, x0:x1].astype(np.uint8), (m[y0:y1, x0:x1] * 255).astype(np.uint8)])
    Image.fromarray(rgba, "RGBA").save(out / f"pose_{i:02d}.png")
print(out, "12 poses")
