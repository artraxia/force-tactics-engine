"""Refaz o quadro "respirando" (2o quadro parado) a partir do quadro parado: mesma pose, cabeca e tronco 1 px
mais baixos. Usado quando a pose 2 gerada saiu diferente (arma sumindo, outra pose) e o personagem "pisca".

    python tools/fix_breathing.py warrior priest assassin

Altera assets/sprites/<classe>.png (os 2 times) e assets/sprites/strips/<classe>.png (quadro 1).
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


def breathe(frame: Image.Image) -> Image.Image:
    w, h = frame.size
    bbox = frame.getbbox()
    cut = bbox[1] + int((bbox[3] - bbox[1]) * 0.55)
    out = frame.copy()
    upper = frame.crop((0, 0, w, cut))
    out.paste((0, 0, 0, 0), (0, 0, w, cut + 1))
    out.alpha_composite(upper, (0, 1))
    return out


def fix(cls: str) -> None:
    import os
    if os.environ.get("FT_HD") == "1":
        q = ROOT / "assets/sprites/strips_hd" / f"{cls}.png"
        if q.exists():
            st = Image.open(q).convert("RGBA"); f = st.height
            f0 = st.crop((0, 0, f, f)); st.paste((0, 0, 0, 0), (f, 0, 2 * f, f)); st.alpha_composite(breathe(f0), (f, 0)); st.save(q)
        return
    p = ROOT / "assets/sprites" / f"{cls}.png"
    sh = Image.open(p).convert("RGBA")
    s = sh.width // 2
    for row in range(sh.height // s):
        f0 = sh.crop((0, row * s, s, row * s + s))
        sh.paste((0, 0, 0, 0), (s, row * s, 2 * s, row * s + s))
        sh.alpha_composite(breathe(f0), (s, row * s))
    sh.save(p)
    q = ROOT / "assets/sprites/strips" / f"{cls}.png"
    if q.exists():
        st = Image.open(q).convert("RGBA")
        f = st.height
        f0 = st.crop((0, 0, f, f))
        st.paste((0, 0, 0, 0), (f, 0, 2 * f, f))
        st.alpha_composite(breathe(f0), (f, 0))
        st.save(q)
    print(cls, "ok")


if __name__ == "__main__":
    for c in sys.argv[1:]:
        fix(c)
