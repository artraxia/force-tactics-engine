"""Ponto de entrada: python main.py [--slot nome] [--cidade]

--slot: save (padrao slot1; outro nome = save separado, ex.: teste_cap2). --cidade: abre direto na cidade do save (teste).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402

from presentation.battle_scene import PANEL_H, VIEW_H, VIEW_W  # noqa: E402
from presentation.game import Game  # noqa: E402

ROOT = Path(__file__).resolve().parent
TILE = 32


def main() -> None:
    pygame.init()
    pygame.display.set_caption("Force Tactics")
    slot = sys.argv[sys.argv.index("--slot") + 1] if "--slot" in sys.argv[:-1] else "slot1"
    Game(ROOT, canvas_size=(VIEW_W * TILE, VIEW_H * TILE + PANEL_H), slot=slot,
         start_in_town="--cidade" in sys.argv).run()
    pygame.quit()


if __name__ == "__main__":
    main()
