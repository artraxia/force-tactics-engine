"""Remove a franja magenta escura que sobrou do recorte (fundo #FF00FF) em sprites ja montados.

    python tools/fix_magenta.py <id> [<id> ...]      # ex.: warrior__sword__heavy zombie
    python tools/fix_magenta.py --dry <id> ...       # so conta

Pega pixels opacos com R e B altos e G baixo (G menor que metade de R e de B, |R-B| < 40): mistura do magenta com o
contorno. Eles viram a cor de contorno #1A1A24. Roxo "de verdade" (mantos, magia) costuma ter G proporcional ou B bem
maior que R, mas confira a folha antes/depois (previews/validacao_sprites/) em sprites com roxo no desenho.
Mexe em assets/sprites/<id>.png, strips/<id>.png e strips_hd/<id>.png.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent / "assets" / "sprites"
OUTLINE = (26, 26, 36)


def mask_of(a: np.ndarray) -> np.ndarray:
    r, g, b, al = (a[..., i].astype(int) for i in range(4))
    return (al > 0) & (r - g > 15) & (b - g > 15) & (abs(r - b) < 40) & (g * 2 < np.minimum(r, b))


def fix(sprite_id: str, dry: bool = False) -> dict[str, int]:
    out = {}
    for sub in ("", "strips", "strips_hd"):
        p = ROOT / sub / f"{sprite_id}.png"
        if not p.exists():
            continue
        a = np.array(Image.open(p).convert("RGBA"))
        m = mask_of(a)
        out[sub or "base"] = int(m.sum())
        if not dry and m.any():
            a[m, :3] = OUTLINE
            Image.fromarray(a).save(p)
    return out


def main() -> None:
    dry = "--dry" in sys.argv
    for sid in [a for a in sys.argv[1:] if not a.startswith("--")]:
        print(sid, fix(sid, dry))


if __name__ == "__main__":
    main()
