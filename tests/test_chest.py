"""Bau: itens guardados (nao equipados) em um lugar so, os mais novos primeiro, comparados ao equipado."""
import os
import random
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

from tests import content

ROOT = Path(__file__).resolve().parent.parent


def _town():
    from core.characters import GameCatalog
    from core.events import load_battle_definition, new_campaign
    from core.town import ItemRef
    from presentation.sprites import SpriteBank
    from presentation.town_scene import Mode, TownScene
    pygame.init()
    pygame.display.set_mode((1, 1))
    data = ROOT / "data"
    catalog = GameCatalog.from_dir(data)
    state = new_campaign(data, catalog, random.Random(1))
    state.set_party([c.name for c in state.everyone[:6]])
    state.inventory.items = []
    best = max(catalog.weapons.values(), key=lambda w: w.attack if w.type == "sword" else -1)
    state.inventory.add(ItemRef("consumable", "herb"))          # mais antigo
    state.inventory.add(ItemRef("weapon", "wooden_staff") if "wooden_staff" in catalog.weapons
                        else ItemRef("consumable", "antidote"))
    state.inventory.add(ItemRef("weapon", best.id))            # mais novo
    defn = load_battle_definition(data, content.BATTLES[0])
    town = TownScene(state, defn, catalog, SpriteBank(ROOT / "assets/sprites"), (640, 604))
    return town, Mode, best


def test_chest_lists_newest_first_and_highlights_upgrades():
    town, Mode, best = _town()
    assert any(k == "chest" for _, k in town.main_items)
    town.mode = Mode.CHEST
    rows = town.rows()
    assert [r[3].id for r in rows][0] == best.id and rows[-1][3].id == "herb"     # mais novo primeiro
    assert rows[0][2] and rows[0][1].startswith("+")                              # melhora alguem: destaque
    town.chest_filter = 1                                                         # so armas
    assert all(r[3].kind == "weapon" for r in town.rows())
    screen = pygame.Surface((640, 604))
    town.chest_filter = 0
    town.draw(screen)


def test_chest_confirm_opens_equip_panel_and_swap_returns_to_chest():
    town, Mode, best = _town()
    town.mode = Mode.CHEST
    town.sub_index = 0
    town._confirm_row()
    assert town.buy_equip is not None
    before = len(town.inv.items)
    town.buy_equip._equip()
    assert len(town.inv.items) in (before - 1, before)        # saiu do bau; o trocado (se havia) voltou
    assert not any(r.id == best.id and r.upgrade == 0 for r in town.inv.items[:before - 1])


def test_status_menu_in_town_cycles_heroes_and_closes():
    town, Mode, _ = _town()
    i = [k for _, k in town.main_items].index("status")
    town.index = i
    town._confirm_main()
    assert town.status is not None
    first = town.status.index
    town.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT, mod=0, unicode=""))
    assert town.status.index == (first + 1) % len(town.status.chars)
    town.draw(pygame.Surface((640, 604)))
    town.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_x, mod=0, unicode="x"))
    assert town.status is None


def test_buy_panel_lets_dual_wielder_choose_the_hand():
    from core.characters import create_character
    from core.town import Inventory, ItemRef
    from presentation.buy_equip import BuyEquipPanel
    from presentation.sprites import SpriteBank
    town, Mode, _ = _town()
    cat = town.catalog
    nina = create_character(cat, "Nina", "rogue", 8, random.Random(1), weapon="dagger")
    inv = Inventory()
    ref = ItemRef("weapon", "steel_dagger")
    inv.add(ref)
    panel = BuyEquipPanel([nina], [], inv, cat, SpriteBank(ROOT / "assets/sprites"), (640, 604), ref)
    assert len(panel.hands[0]) == 2                                   # principal ou 2a mao
    panel.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN, mod=0, unicode=""))
    panel.draw(pygame.Surface((640, 604)))
    panel.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_z, mod=0, unicode="z"))
    assert nina.weapon.id == "dagger" and nina.offhand is not None and nina.offhand.id == "steel_dagger"
