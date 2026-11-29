"""Reduz as ilustracoes das lojas (assets/concept/shops/*.png, 21:9) para a faixa do painel da cidade.

    python tools/build_shop_banners.py

Saida: assets/shops/<nome>.png com BANNER_W x BANNER_H (largura do painel direito da cidade);
o corte vertical tira um pouco do teto e do chao (CROP_TOP define quanto do excesso sai de cima).
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
BANNER_W, BANNER_H = 404, 140
CROP_TOP = 0.35
NAMES = ("loja_armas", "loja_armaduras", "loja_itens", "ferreiro")


def build(name: str) -> Path | None:
    src = ROOT / "assets/concept/shops" / f"{name}.png"
    if not src.exists():
        return None
    im = Image.open(src).convert("RGB")
    h = round(im.height * BANNER_W / im.width)
    im = im.resize((BANNER_W, h), Image.LANCZOS)
    top = round((h - BANNER_H) * CROP_TOP)
    out = ROOT / "assets/shops" / f"{name}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    im.crop((0, top, BANNER_W, top + BANNER_H)).save(out)
    return out


def main() -> None:
    for n in NAMES:
        p = build(n)
        print(p.relative_to(ROOT) if p else f"{n}: sem ilustracao ainda")


if __name__ == "__main__":
    main()
