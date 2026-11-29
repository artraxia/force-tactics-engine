"""Monta assets/sprites/<classe>.png (64x64, 2 quadros x 2 times) a partir de poses recortadas.

    python tools/build_sprite.py <classe> <pose_parado.png> [<pose_2.png>] [--size 64] [--width 0.75]

--width: fracao da largura do quadro que o corpo pode ocupar (padrao 0.75 = 1.5 tile em 64 px;
use 1.0 para poses largas como o tritao, que senao ficam pequenas).
--raw: os PNGs ja sao quadros prontos de size x size (ex.: frames_64x64 do pacote v5); usa como vieram.

Sem a segunda pose, o 2o quadro e a mesma pose "respirando" (cabeca/tronco 1 px mais baixos).

As poses sao reduzidas (mantendo proporcao) para caber em size x size, ancoradas no pe (centro-baixo).
Linha 0 = aliado (original), linha 1 = inimigo (tons puxados para o vermelho, como no SF2).
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


def fit(pose: Image.Image, size: int, width: float = 0.75) -> Image.Image:
    """Cabe em size x size, mas o corpo nao passa de `width` da largura (padrao 1.5 tile em 64px)."""
    bbox = pose.getbbox()
    pose = pose.crop(bbox)
    max_w = int(size * width)
    scale = min(max_w / pose.width, (size - 2) / pose.height)
    w, h = max(1, round(pose.width * scale)), max(1, round(pose.height * scale))
    small = pose.resize((w, h), Image.LANCZOS)
    # realca a nitidez do pixel art: alpha binario
    px = small.load()
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            px[x, y] = (r, g, b, 255 if a > 110 else 0)
    frame = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    frame.paste(small, ((size - w) // 2, size - 1 - h), small)
    return frame


def raw(pose: Image.Image, size: int) -> Image.Image:
    """Quadro ja pronto: so garante o tamanho (centraliza horizontalmente, ancora no pe)."""
    if pose.size == (size, size):
        return pose
    frame = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    bbox = pose.getbbox()
    pose = pose.crop(bbox)
    frame.paste(pose, ((size - pose.width) // 2, size - 1 - pose.height), pose)
    return frame


def enemy_tint(frame: Image.Image) -> Image.Image:
    out = frame.copy()
    px = out.load()
    for y in range(out.height):
        for x in range(out.width):
            r, g, b, a = px[x, y]
            if a:
                px[x, y] = (min(255, int(r * 1.15 + 20)), int(g * 0.8), int(b * 0.8), a)
    return out


def breathe(frame: Image.Image) -> Image.Image:
    """2o quadro de idle: a metade de cima desce 1 px (respiracao), pes ficam no lugar."""
    bbox = frame.getbbox()
    if not bbox:
        return frame
    top, bottom = bbox[1], bbox[3]
    mid = top + (bottom - top) * 55 // 100
    out = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    upper = frame.crop((0, top, frame.width, mid))
    out.paste(upper.resize((frame.width, max(1, mid - top - 1)), Image.NEAREST), (0, top + 1), None)
    lower = frame.crop((0, mid, frame.width, frame.height))
    out.paste(lower, (0, mid), lower)
    return out


def main() -> None:
    import os
    if os.environ.get("FT_HD") == "1":     # conversao HD: so a tela lateral muda; o mapa fica como esta
        return
    argv = sys.argv[1:]
    opts: dict[str, str] = {}
    args: list[str] = []
    i = 0
    while i < len(argv):
        if argv[i] == "--raw":
            opts["--raw"] = "1"
            i += 1
        elif argv[i].startswith("--"):
            opts[argv[i]] = argv[i + 1]
            i += 2
        else:
            args.append(argv[i])
            i += 1
    cls, poses = args[0], [Path(a) for a in args[1:]]
    size = int(opts.get("--size", 64))
    width = float(opts.get("--width", 0.75))
    if "--raw" in opts:
        frames = [raw(Image.open(p).convert("RGBA"), size) for p in poses]
    else:
        frames = [fit(Image.open(p).convert("RGBA"), size, width) for p in poses]
    if len(frames) == 1:
        frames.append(breathe(frames[0]))
    sheet = Image.new("RGBA", (size * 2, size * 2), (0, 0, 0, 0))
    for i, f in enumerate(frames):
        sheet.paste(f, (i * size, 0))
        sheet.paste(enemy_tint(f), (i * size, size))
    out = ROOT / "assets/sprites" / f"{cls}.png"
    sheet.save(out)
    print(f"{out} ({sheet.size})")


if __name__ == "__main__":
    main()
