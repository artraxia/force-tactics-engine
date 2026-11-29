"""Recorta poses de uma sheet de referencia (JPG com quadriculado pintado) e gera PNGs transparentes.

    python tools/cut_sheet.py sheet.jpg out_dir [--tol 9]

Como o fundo e detectado:
  1. A grade do quadriculado (periodo e fase) e medida pelas transicoes de tom nas bordas da imagem.
  2. Cada quadrado da grade recebe o tom mediano dos seus pixels cinza-neutros; o quadrado e "fundo" se esse
     tom bate com um dos dois tons do quadriculado (tolera variacao lenta de brilho ao longo da imagem).
  3. Um pixel e fundo se e cinza-neutro e esta a < tol do tom do seu quadrado (roupas cinza-escuras ficam
     fora porque diferem do tom do quadrado em mais que tol), ou se esta numa linha da grade com tom
     intermediario (transicao JPEG entre quadrados).
  4. Inundacao a partir das bordas (protege espadas/metal cinza fechados pelo contorno do sprite) e uma
     abertura morfologica que apaga vazamentos finos (linhas de 1-2 px que entraram pela grade).
Saida: out_dir/pose_NN.png e out_dir/preview.png (poses numeradas, fundo verde).
"""
from __future__ import annotations

import sys
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def _lines(profile: np.ndarray) -> list[int]:
    """Posicoes onde o tom muda bruscamente (linhas da grade) num perfil 1D."""
    d = np.abs(np.diff(profile))
    pos = [i + 1 for i in range(len(d)) if d[i] > 25]
    out: list[int] = []
    for p in pos:                       # agrupa posicoes vizinhas (transicao de 2 px)
        if out and p - out[-1] <= 2:
            continue
        out.append(p)
    return out


def grid_lines(profile: np.ndarray, length: int) -> np.ndarray:
    """Posicoes das linhas da grade ao longo de um eixo: as detectadas na borda, com os buracos
    (onde um sprite encosta na borda) preenchidos pelo periodo local. A grade pode ser irregular
    (sheets reamostradas alternam 11/12/13 px), por isso nao se ajusta um periodo global."""
    pts = _lines(profile)
    diffs = np.diff(pts) if len(pts) >= 3 else np.array([])
    good = diffs[(diffs > 6) & (diffs < 20)]
    if len(good) < 3:
        return np.arange(0, length, 11.5)
    period = float(np.median(good))
    out = [float(pts[0])]
    for a, b in zip(pts, pts[1:]):
        gap = b - a
        if gap < 6:
            continue
        n = max(1, int(round(gap / period)))
        for i in range(1, n + 1):
            out.append(a + gap * i / n)
    # estende ate as bordas
    while out[0] - period > 0:
        out.insert(0, out[0] - period)
    while out[-1] + period < length:
        out.append(out[-1] + period)
    return np.array(out)


def cell_index(lines: np.ndarray, length: int) -> np.ndarray:
    """Indice da celula de cada coordenada 0..length-1 e distancia a linha mais proxima."""
    coords = np.arange(length)
    idx = np.searchsorted(lines, coords, side="right")
    near_prev = np.abs(coords - lines[np.clip(idx - 1, 0, len(lines) - 1)])
    near_next = np.abs(coords - lines[np.clip(idx, 0, len(lines) - 1)])
    return idx, np.minimum(near_prev, near_next)


def background(rgb: np.ndarray, tol: int = 9) -> np.ndarray:
    r, g, b = (rgb[..., i].astype(int) for i in range(3))
    lum = (r + g + b) // 3
    neutral = (np.abs(r - g) < 18) & (np.abs(g - b) < 18) & (np.abs(r - b) < 18)
    h, w = lum.shape

    border = np.concatenate([lum[:6].ravel(), lum[-6:].ravel(), lum[:, :6].ravel(), lum[:, -6:].ravel()])
    hist = np.bincount(border, minlength=256)
    t1 = int(hist.argmax())
    far = hist.copy()
    far[max(0, t1 - 25):t1 + 25] = 0
    t2 = int(far.argmax())
    lo, hi = sorted((t1, t2))

    # usa a faixa de borda com mais linhas detectadas (uma delas pode ter sprite encostado)
    xlines = max((grid_lines(lum[a:a + 4].mean(0), w) for a in (0, 4, h - 4, h - 8)), key=len)
    ylines = max((grid_lines(lum[:, a:a + 4].mean(1), h) for a in (0, 4, w - 4, w - 8)), key=len)
    print(f"  tons {lo}/{hi}  grade {len(xlines)}x{len(ylines)} linhas")
    xi, gx = cell_index(xlines, w)
    yi, gy = cell_index(ylines, h)
    cell_x, cell_y = np.meshgrid(xi - xi.min(), yi - yi.min())
    ncx, ncy = cell_x.max() + 1, cell_y.max() + 1
    cell_id = cell_y * ncx + cell_x

    # tom mediano de cada quadrado (so pixels neutros)
    cell_tone = np.full(ncx * ncy, -1, dtype=int)
    flat_id = cell_id.ravel()
    flat_lum = lum.ravel()
    flat_neutral = neutral.ravel()
    order = np.argsort(flat_id, kind="stable")
    ids_sorted = flat_id[order]
    bounds = np.searchsorted(ids_sorted, np.arange(ncx * ncy + 1))
    for c in range(ncx * ncy):
        idx = order[bounds[c]:bounds[c + 1]]
        vals = flat_lum[idx][flat_neutral[idx]]
        if len(vals) >= 0.3 * len(idx) and len(vals):
            med = int(np.median(vals))
            if min(abs(med - lo), abs(med - hi)) <= 15:
                cell_tone[c] = med
    tone_map = cell_tone[cell_id]
    bg_cell = tone_map >= 0

    near = bg_cell & neutral & (np.abs(lum - tone_map) <= tol)
    # linhas da grade (ate 1 px de distancia) com tom intermediario
    on_line = (gx <= 1.5)[None, :] | (gy <= 1.5)[:, None]
    between = on_line & neutral & (lum > lo - tol) & (lum < hi + tol)
    cand = near | between

    bg = flood(cand)
    # abertura: apaga vazamentos de 1-2 px
    er = erode(bg)
    bg = dilate(er) & bg
    # a abertura deixa um halo de 1-2 px de cinza colado no contorno: recupera-o (so pixels candidatos)
    for _ in range(2):
        bg = bg | (dilate(bg) & cand)
    # manchas de primeiro plano muito pequenas (quadrados residuais do fundo) viram fundo
    for x0, y0, x1, y1, px in components(~bg, min_px=0, with_px=True):
        if px < 300:
            sub = ~bg[y0:y1 + 1, x0:x1 + 1]
            bg[y0:y1 + 1, x0:x1 + 1] |= sub
    return bg


def flood(cand: np.ndarray) -> np.ndarray:
    h, w = cand.shape
    seen = np.zeros_like(cand)
    q = deque()
    for x in range(w):
        for y in (0, h - 1):
            if cand[y, x] and not seen[y, x]:
                q.append((y, x)); seen[y, x] = True
    for y in range(h):
        for x in (0, w - 1):
            if cand[y, x] and not seen[y, x]:
                q.append((y, x)); seen[y, x] = True
    while q:
        y, x = q.popleft()
        for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if 0 <= ny < h and 0 <= nx < w and cand[ny, nx] and not seen[ny, nx]:
                seen[ny, nx] = True
                q.append((ny, nx))
    return seen


def erode(m: np.ndarray) -> np.ndarray:
    p = np.pad(m, 1, constant_values=True)
    return p[1:-1, 1:-1] & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]


def dilate(m: np.ndarray) -> np.ndarray:
    p = np.pad(m, 1)
    return p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]


def components(fg: np.ndarray, min_px: int = 400, with_px: bool = False) -> list:
    """Caixas (x0,y0,x1,y1) das manchas de primeiro plano, unindo as que estao a < 6 px.
    Com with_px, devolve (x0,y0,x1,y1,n_pixels) sem unir caixas."""
    h, w = fg.shape
    label = np.zeros((h, w), dtype=np.int32)
    boxes = []
    n = 0
    for y in range(h):
        for x in range(w):
            if fg[y, x] and not label[y, x]:
                n += 1
                q = deque([(y, x)]); label[y, x] = n
                x0 = x1 = x; y0 = y1 = y; cnt = 0
                while q:
                    cy, cx = q.popleft(); cnt += 1
                    x0, x1, y0, y1 = min(x0, cx), max(x1, cx), min(y0, cy), max(y1, cy)
                    for ny in range(cy - 2, cy + 3):
                        for nx in range(cx - 2, cx + 3):
                            if 0 <= ny < h and 0 <= nx < w and fg[ny, nx] and not label[ny, nx]:
                                label[ny, nx] = n; q.append((ny, nx))
                if cnt >= min_px:
                    boxes.append([x0, y0, x1, y1] + ([cnt] if with_px else []))
    if with_px:
        return [tuple(b) for b in boxes]
    merged = True
    while merged:
        merged = False
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                a, b = boxes[i], boxes[j]
                if a[0] <= b[2] + 6 and b[0] <= a[2] + 6 and a[1] <= b[3] + 6 and b[1] <= a[3] + 6:
                    boxes[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                    del boxes[j]; merged = True; break
            if merged:
                break
    boxes.sort(key=lambda bx: (bx[1] // 200, bx[0]))
    return [tuple(b) for b in boxes]


def main() -> None:
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    tol = int(sys.argv[sys.argv.index("--tol") + 1]) if "--tol" in sys.argv else 9
    out.mkdir(parents=True, exist_ok=True)
    rgb = np.array(Image.open(src).convert("RGB"))
    bg = background(rgb, tol)
    alpha = np.where(bg, 0, 255).astype(np.uint8)
    rgba = np.dstack([rgb, alpha])
    fg = ~bg
    # tira ruido solto do fundo (manchas < min_px nao viram pose)
    boxes = components(fg)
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
