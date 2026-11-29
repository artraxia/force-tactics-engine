"""Correcoes pontuais nas strips de inimigos (strips 64 px e strips_hd 128 px).

  keep_main: apaga pedacos soltos (mantem so a maior mancha conectada do quadro)
  rescale:   iguala a altura do quadro a mediana dos quadros 1-4 (apoiado no chao, centralizado)
Quadros numerados a partir de 1 (1 = parado ... 12 = derrota).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FIXES = {
    "goblin_shaman": {"keep_main": [10], "rescale": [11]},
    "giant_spider": {"keep_main": [8, 9]},
    "bog_lizard": {"keep_main": [3, 4]},
    "swamp_witch": {"keep_main": [9]},
    "kobold": {"keep_main": [9]},
    "orc_warlord": {"keep_main": [10]},
    "bandit": {"keep_main": [9]},
    "giant_frog": {"rescale": [4, 10]},
}


def _height(frame: pygame.Surface) -> int:
    r = frame.get_bounding_rect(1)
    return r.h


def fix(sid: str, folder: str) -> None:
    path = ROOT / "assets/sprites" / folder / f"{sid}.png"
    strip = pygame.image.load(str(path)).convert_alpha()
    h = strip.get_height()
    frames = [strip.subsurface((i * h, 0, h, h)).copy() for i in range(strip.get_width() // h)]
    cfg = FIXES[sid]
    for q in cfg.get("keep_main", []):
        f = frames[q - 1]
        comps = pygame.mask.from_surface(f, 1).connected_components()
        main = max(comps, key=lambda c: c.count())
        out = pygame.Surface((h, h), pygame.SRCALPHA)
        main.to_surface(out, setsurface=f, unsetcolor=(0, 0, 0, 0))
        frames[q - 1] = out
    ref = sorted(_height(f) for f in frames[:4])[len(frames[:4]) // 2]
    for q in cfg.get("rescale", []):
        f = frames[q - 1]
        r = f.get_bounding_rect(1)
        k = ref / r.h
        part = pygame.transform.scale(f.subsurface(r), (max(1, round(r.w * k)), max(1, round(r.h * k))))
        out = pygame.Surface((h, h), pygame.SRCALPHA)
        rect = part.get_rect(midbottom=(r.centerx, r.bottom))
        rect.clamp_ip(out.get_rect())
        out.blit(part, rect)
        frames[q - 1] = out
    new = pygame.Surface(strip.get_size(), pygame.SRCALPHA)
    for i, f in enumerate(frames):
        new.blit(f, (i * h, 0))
    pygame.image.save(new, str(path))
    print(path.relative_to(ROOT), cfg)


if __name__ == "__main__":
    pygame.init()
    pygame.display.set_mode((1, 1))
    for sid in sys.argv[1:] or FIXES:
        for folder in ("strips", "strips_hd"):
            fix(sid, folder)
