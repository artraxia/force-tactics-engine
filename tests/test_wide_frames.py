"""Folha de tecnicas com quadros largos (Mestre Dragao): golpes largos cabem inteiros, sem cortar a cauda."""
import os
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def test_wide_tech_frames_slice_and_nothing_touches_the_sides():
    from presentation.sprites import TECH, SpriteBank
    pygame.init()
    pygame.display.set_mode((1, 1))
    bank = SpriteBank(ROOT / "assets/sprites")
    if not (ROOT / "assets/sprites/strips_hd/dragon_master__tech.png").exists():
        return                                         # demo sem o Mestre Dragao
    for i in range(12):
        img = bank.pose("dragon_master", "ally", TECH + i, False, 2)
        assert img.get_width() == img.get_height() * 3 // 2
        r = img.get_bounding_rect()
        assert r.left > 0 and r.right < img.get_width()            # nada encostado nas laterais
    assert bank.pose("monk", "ally", TECH + 7, False, 2).get_size() == (128, 128)   # folhas quadradas seguem iguais
