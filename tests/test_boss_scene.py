import json
import os
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame
import pytest

from core.characters import GameCatalog
from core.events.campaign import _spawn_hero
from presentation.boss_scene import BOSS_FX, BossVictoryScene
from presentation.sprites import SpriteBank

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("boss", sorted(BOSS_FX))
def test_boss_scene_plays_to_the_end(boss):
    pygame.init()
    pygame.display.set_mode((1, 1))
    cat = GameCatalog.from_dir(ROOT / "data")
    roster = json.loads((ROOT / "data/roster.json").read_text())["heroes"]
    heroes = [_spawn_hero(h, cat) for h in roster[:7]]
    sc = BossVictoryScene((640, 604), SpriteBank(ROOT / "assets/sprites"), boss, cat.get_class(boss).name, heroes)
    assert 8 <= sc.total <= 10
    screen = pygame.Surface((640, 604))
    while sc.request is None:
        sc.update(1 / 15)
        sc.draw(screen)
    assert sc.request == "boss_done"
