import os
import random
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from core.characters import GameCatalog, create_character
from core.town import Inventory, ItemRef
from presentation.buy_equip import BuyEquipPanel
from presentation.sprites import SpriteBank

ROOT = Path(__file__).resolve().parent.parent
CAT = GameCatalog.from_dir(ROOT / "data")


def key(k):
    return pygame.event.Event(pygame.KEYDOWN, key=k)


def test_buy_then_equip_on_best_candidate_and_switch():
    pygame.init(); pygame.display.set_mode((1, 1))
    warrior = create_character(CAT, "Aldo", "warrior", 5, random.Random(1), weapon="short_sword")
    mage = create_character(CAT, "Elias", "mage", 5, random.Random(1), weapon="wooden_staff")
    gladiator = create_character(CAT, "Gil", "warrior", 5, random.Random(1), weapon="short_sword")
    sword = next(w for w in CAT.weapons.values() if w.type == "sword" and w.attack > CAT.get_weapon("short_sword").attack and w.price)
    inv = Inventory(gold=0)
    ref = ItemRef("weapon", sword.id)
    inv.add(ref)
    panel = BuyEquipPanel([warrior, mage], [gladiator], inv, CAT, SpriteBank(ROOT / "assets/sprites"), (960, 604), ref)
    names = [panel.view.party[i].name for i, _ in panel.cands]
    assert names == ["Aldo", "Gil"]                     # o mago nao usa espada
    assert panel.current().name == "Aldo"                # empate: grupo em campo antes da reserva
    screen = pygame.Surface((960, 604)); panel.draw(screen)
    panel.handle_event(key(pygame.K_RIGHT))
    assert panel.current().name == "Gil"
    panel.handle_event(key(pygame.K_z))
    assert panel.done and gladiator.weapon.id == sword.id
    assert [r.id for r in inv.items] == ["short_sword"]  # a espada antiga voltou ao inventario


def test_cancel_keeps_item_in_inventory():
    pygame.init(); pygame.display.set_mode((1, 1))
    warrior = create_character(CAT, "Aldo", "warrior", 5, random.Random(1), weapon="short_sword")
    inv = Inventory(gold=0)
    ref = ItemRef("weapon", "short_sword")
    inv.add(ref)
    panel = BuyEquipPanel([warrior], [], inv, CAT, SpriteBank(ROOT / "assets/sprites"), (960, 604), ref)
    panel.handle_event(key(pygame.K_x))
    assert panel.done and len(inv.items) == 1 and warrior.weapon.id == "short_sword"
