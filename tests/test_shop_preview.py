"""A previa da loja desenha todo consumivel sem travar (Fenix, antidoto, tonicos nao tem atributo)."""
import os
import random
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

from tests import content

ROOT = Path(__file__).resolve().parent.parent


def test_every_consumable_and_shop_item_previews():
    from core.characters import GameCatalog
    from core.events import load_battle_definition, new_campaign
    from presentation.sprites import SpriteBank
    from presentation.town_scene import TownScene
    pygame.init()
    pygame.display.set_mode((1, 1))
    data = ROOT / "data"
    catalog = GameCatalog.from_dir(data)
    state = new_campaign(data, catalog, random.Random(1))
    state.set_party([c.name for c in state.everyone[:6]])
    defn = load_battle_definition(data, content.BATTLES[0])
    town = TownScene(state, defn, catalog, SpriteBank(ROOT / "assets/sprites"), (640, 604))
    screen = pygame.Surface((640, 604))
    box = pygame.Rect(10, 10, 300, 400)

    class Ref:
        def __init__(self, kind, id_):
            self.kind, self.id = kind, id_
    for cid in catalog.consumables:
        assert town._draw_shop_preview(screen, box, Ref("consumable", cid))
