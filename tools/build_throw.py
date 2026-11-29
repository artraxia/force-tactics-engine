"""Monta a tira de arremesso (3 quadros) de uma variante: assets/sprites/strips[_hd]/<id>__throw.png.

    python tools/build_throw.py <id> <pose1.png> <pose2.png> <pose3.png>

Escala e posicao casam com a tira normal da variante (strips/<id>.png e strips_hd/<id>.png): a pose final
(mao vazia, sem lanca erguida) fica com a mesma altura da pose parada e as patas no mesmo lugar (centro das
colunas opacas no terco de baixo). O que passar da borda do quadro e cortado.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
# ajuste fino por variante (folha com proporcao diferente das irmas; alados: asas abertas enganam a medida)
FACTOR = {"knight__spear__heavy__empty": 1.3, "sky_lord": 0.8, "winged_warrior": 0.8}


def _legs_x(img: Image.Image) -> float:
    a = np.asarray(img)[..., 3] > 0
    h = a.shape[0]
    cols = np.nonzero(a[int(h * 0.7):].any(0))[0]
    return float(cols.mean()) if len(cols) else img.width / 2


def _body_h(img: Image.Image) -> int:
    """Altura do corpo sem a lanca: do pe ate a primeira linha "larga" (a haste fina nao conta)."""
    a = np.asarray(img)[..., 3] > 0
    rows = np.nonzero(a.any(1))[0]
    h = rows[-1] - rows[0] + 1
    wide = np.nonzero(a.sum(1) >= max(3, 0.07 * h))[0]
    return int(rows[-1] - wide[0] + 1)


def _band_w(img: Image.Image) -> int:
    """Largura do corpo do cavalo (faixa de 55% a 80% da altura): mede centauros sem depender da lanca."""
    a = np.asarray(img)[..., 3] > 0
    h = a.shape[0]
    cols = np.nonzero(a[int(h * 0.55):int(h * 0.8)].any(0))[0]
    return int(cols[-1] - cols[0] + 1)


def build(cid: str, paths: list[str], hd: bool) -> Path:
    d = ROOT / "assets/sprites" / ("strips_hd" if hd else "strips")
    strip = Image.open(d / f"{cid}.png").convert("RGBA")
    size = strip.height
    idle = strip.crop((0, 0, size, size))
    ib = idle.getbbox()
    idle_h = _body_h(idle)
    idle_legs = _legs_x(idle.crop(ib)) + ib[0]
    poses = [Image.open(p).convert("RGBA") for p in paths]
    poses = [p.crop(p.getbbox()) for p in poses]
    if cid.startswith(("knight", "paladin")):        # centauro: casa o comprimento do corpo de cavalo
        scale = _band_w(idle.crop(ib)) / _band_w(poses[-1])
    else:
        scale = idle_h / _body_h(poses[-1])
    scale *= FACTOR.get(cid, 1.0)
    out = Image.new("RGBA", (size * len(poses), size), (0, 0, 0, 0))
    for i, p in enumerate(poses):
        w, h = max(1, round(p.width * scale)), max(1, round(p.height * scale))
        small = p.resize((w, h), Image.LANCZOS)
        arr = np.asarray(small).copy()
        arr[..., 3] = np.where(arr[..., 3] > 110, 255, 0)
        small = Image.fromarray(arr)
        x = round(idle_legs - _legs_x(small))
        y = ib[3] - h
        frame = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        frame.paste(small, (x, y), small)
        out.paste(frame, (i * size, 0))
    dst = d / f"{cid}__throw.png"
    out.save(dst)
    return dst


if __name__ == "__main__":
    cid, *paths = sys.argv[1:]
    for hd in (False, True):
        print(build(cid, paths, hd))
