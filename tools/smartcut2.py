"""Grade inteligente + dono por mancha: divisas na coluna mais vazia perto da nominal; cada mancha conectada
vai inteira para a celula onde tem mais pixels (ponta de arco/virote que invade a vizinha volta ao dono).
Manchas grandes divididas entre duas celulas (poses encostadas) sao cortadas na divisa."""
import sys
from collections import deque
from pathlib import Path
import numpy as np
from PIL import Image
sheet, out = sys.argv[1], Path(sys.argv[2])
rows = int(sys.argv[3]) if len(sys.argv) > 3 else 2
cols = int(sys.argv[4]) if len(sys.argv) > 4 else 6
im = Image.open(sheet).convert("RGB"); a = np.asarray(im).astype(int)
r, g, b = a[..., 0], a[..., 1], a[..., 2]
fg = ~((r > 150) & (b > 150) & (g < 110) & (abs(r - b) < 90))
H, W = fg.shape
rowsum = fg.sum(1)
if rows == 1:
    ybounds = [0, H]
else:
    c = H // 2; yb = c - H // 8 + int(np.argmin(rowsum[c - H // 8:c + H // 8]))
    ybounds = [0, yb, H]
cellmap = np.zeros((H, W), dtype=np.int32)
for ri in range(rows):
    y0, y1 = ybounds[ri], ybounds[ri + 1]
    colsum = fg[y0:y1].sum(0)
    xb = [0]
    for k in range(1, cols):
        cc = W * k // cols; lo, hi = cc - W // (2 * cols + 2), cc + W // (2 * cols + 2)
        seg = colsum[lo:hi]; best = np.flatnonzero(seg == seg.min())
        xb.append(lo + int(best[len(best) // 2]))
    xb.append(W)
    for ci in range(cols):
        cellmap[y0:y1, xb[ci]:xb[ci + 1]] = ri * cols + ci
owner = cellmap.copy()
fgl = fg.tolist(); lab = [[0] * W for _ in range(H)]
comps = []
for y in range(H):
    for x in range(W):
        if fgl[y][x] and not lab[y][x]:
            lab[y][x] = 1; q = deque([(y, x)]); pts = []
            while q:
                cy, cx = q.popleft(); pts.append((cy, cx))
                for ny, nx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                    if 0 <= ny < H and 0 <= nx < W and fgl[ny][nx] and not lab[ny][nx]:
                        lab[ny][nx] = 1; q.append((ny, nx))
            ys = np.array([p[0] for p in pts]); xs = np.array([p[1] for p in pts])
            comps.append((ys, xs))
# corpo principal de cada celula = maior mancha cuja maioria esta nela
main = {}
for ys, xs in comps:
    cells, counts = np.unique(cellmap[ys, xs], return_counts=True)
    k = cells[np.argmax(counts)]
    if k not in main or len(ys) > len(main[k][0]):
        main[k] = (ys, xs)
boxes = {k: (ys.min(), ys.max(), xs.min(), xs.max(), len(ys)) for k, (ys, xs) in main.items()}
for ys, xs in comps:
    cells, counts = np.unique(cellmap[ys, xs], return_counts=True)
    order = np.argsort(-counts)
    if len(cells) > 1 and counts[order[1]] > 1500 and counts[order[1]] > 0.2 * counts[order[0]]:
        continue                                   # poses encostadas: fica a divisa
    if any(ys is m[0] for m in main.values()):
        owner[ys, xs] = cells[order[0]]; continue
    # pedaco solto (ponta de arma, efeito): vai para o corpo principal com o pixel mais proximo
    cy, cx = ys[:: max(1, len(ys) // 200)], xs[:: max(1, len(xs) // 200)]
    def dist(k):
        b = boxes[k]
        if max(0, b[0] - ys.max(), ys.min() - b[1]) + max(0, b[2] - xs.max(), xs.min() - b[3]) > 400:
            return 1e9
        my, mx = main[k]; step = max(1, len(my) // 3000)
        my, mx = my[::step], mx[::step]
        return float(np.min((my[None, :] - cy[:, None]) ** 2 + (mx[None, :] - cx[:, None]) ** 2))
    best = min(boxes, key=dist)
    owner[ys, xs] = best
out.mkdir(parents=True, exist_ok=True)
rgba = np.asarray(im.convert("RGBA")).copy()
offs = {}
for k in range(rows * cols):
    m = fg & (owner == k)
    ys, xs = np.nonzero(m)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    cell = rgba[y0:y1, x0:x1].copy(); cell[..., 3] = np.where(m[y0:y1, x0:x1], 255, 0)
    Image.fromarray(cell.astype("uint8")).save(out / f"pose_{k:02d}.png")
    offs[k] = [int(x0), int(y0)]
import json; json.dump(offs, open(out / "offsets.json", "w"))
print(rows * cols, "poses ->", out)
