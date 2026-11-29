import random
from pathlib import Path

import pytest

from core.characters import MAX_UPGRADE, GameCatalog, create_character
from core.town import (
    Inventory, ItemRef, buy, buy_price, can_afford, can_buy, leader_discount, reforge, reforge_cost, sell,
    upgrade, upgrade_cost,
)

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def catalog() -> GameCatalog:
    return GameCatalog.from_dir(ROOT / "data")


# ---------- equipamento por partes do corpo ----------
def test_equip_slots_by_kind(catalog):
    ch = create_character(catalog, "A", "warrior", rng=random.Random(1))
    rings = [catalog.get_accessory(r) for r in ("power_ring", "shield_ring", "speed_ring", "luck_ring", "mind_ring")]
    for r in rings[:4]:
        assert ch.equip_accessory(r) is None
    assert set(ch.equipment) == {"ring_l1", "ring_l2", "ring_r1", "ring_r2"}
    # quinto anel vai para o primeiro slot de anel e devolve o que saiu
    assert ch.equip_accessory(rings[4]) is rings[0]
    with pytest.raises(ValueError):
        ch.equip_accessory(catalog.get_accessory("bandana"), "ring_l1")
    ch.equip_accessory(catalog.get_accessory("bandana"))
    assert ch.equipment["head"].id == "bandana"
    assert ch.effective_attributes["DES"] == ch.attributes["DES"] + 5 + 2


def test_equipment_roundtrip_and_legacy_accessory(catalog):
    ch = create_character(catalog, "A", "priest", rng=random.Random(1), equipment=["leader_emblem", "topaz_earring"])
    d = ch.to_dict()
    assert d["equipment"] == {"necklace": "leader_emblem", "earring_l": "topaz_earring"}
    back = ch.__class__.from_dict(d, catalog)
    assert back.equipment == ch.equipment
    legacy = dict(d, equipment={}, accessory="power_ring", weapon="wooden_staff")
    old = ch.__class__.from_dict(legacy, catalog)
    assert old.equipment["ring_l1"].id == "power_ring" and old.weapon.id == "wooden_staff"


def test_weapon_bonus_counts_and_negative_bonus_clamps(catalog):
    ch = create_character(catalog, "A", "warrior", rng=random.Random(1), weapon="solar_blade")
    assert ch.effective_attributes["FOR"] == ch.attributes["FOR"] + 3
    ch.attributes["DES"] = 0
    ch.equip_accessory(catalog.get_accessory("chain_shirt"))   # DES -1
    assert ch.effective_attributes["DES"] == 0


# ---------- aprimoramento ----------
def test_upgrade_stats_and_serialization(catalog):
    sword = catalog.get_weapon("long_sword")
    s3 = sword.upgraded(3)
    assert (s3.attack, s3.hit, s3.upgrade) == (sword.attack + 6, sword.hit + 2, 3)
    assert s3.display_name == "Espada Longa +3" and s3.base is sword
    staff3 = catalog.get_weapon("oak_staff", 3)
    assert (staff3.attack, staff3.magic) == (3 + 3, 4 + 3)
    with pytest.raises(ValueError):
        sword.upgraded(MAX_UPGRADE + 1)
    ch = create_character(catalog, "A", "warrior", rng=random.Random(1), weapon="long_sword", upgrade=2)
    assert ch.__class__.from_dict(ch.to_dict(), catalog).weapon.upgrade == 2


def test_forge_costs_by_tier(catalog):
    assert upgrade_cost(catalog.get_weapon("short_sword")).materials == {"iron_ore": 1}
    assert upgrade_cost(catalog.get_weapon("long_sword", 2)).materials == {"steel_bar": 1}
    assert upgrade_cost(catalog.get_weapon("steel_sword", 2)).materials == {"mithril": 1}
    assert upgrade_cost(catalog.get_weapon("solar_blade", 3)).materials == {"legend_shard": 1}
    assert upgrade_cost(catalog.get_weapon("oak_staff")).materials == {"iron_ore": 1, "mana_crystal": 1}
    assert upgrade_cost(catalog.get_weapon("long_sword")).gold == 300 // 4
    assert upgrade_cost(catalog.get_weapon("solar_blade")).gold == 500
    assert upgrade_cost(catalog.get_weapon("long_sword", MAX_UPGRADE)) is None


def test_forge_upgrade_and_reforge(catalog):
    inv = Inventory(gold=10_000, materials={"steel_bar": 10, "mithril": 10, "soul_stone": 1})
    w = catalog.get_weapon("steel_sword")
    assert reforge_cost(w, catalog) is None
    for _ in range(MAX_UPGRADE):
        w = upgrade(inv, w)
    assert w.upgrade == MAX_UPGRADE and inv.materials == {"steel_bar": 7, "mithril": 4, "soul_stone": 1}
    with pytest.raises(ValueError):
        upgrade(inv, w)
    cost = reforge_cost(w, catalog)
    assert cost.materials == {"soul_stone": 1} and can_afford(inv, cost) is None
    legend = reforge(inv, w, catalog)
    assert legend.id == "solar_blade" and legend.upgrade == 0 and "soul_stone" not in inv.materials


def test_forge_refuses_without_materials(catalog):
    inv = Inventory(gold=10_000)
    with pytest.raises(ValueError, match="Materiais"):
        upgrade(inv, catalog.get_weapon("short_sword"))
    inv.materials["iron_ore"] = 1
    inv.gold = 0
    with pytest.raises(ValueError, match="Ouro"):
        upgrade(inv, catalog.get_weapon("short_sword"))


# ---------- loja e inventario ----------
def test_shop_discount_buy_sell(catalog):
    leader = create_character(catalog, "L", "priest", rng=random.Random(1), equipment=["leader_emblem"])
    disc = leader_discount([leader])
    assert disc == leader.stats.shop_discount_pct > 0
    inv = Inventory(gold=1000)
    ref = ItemRef("weapon", "long_sword")
    price = buy_price(ref, catalog, disc)
    assert price == 300 * (100 - disc) // 100
    assert buy(inv, ref, catalog, disc) == price and inv.items == [ref] and inv.gold == 1000 - price
    assert sell(inv, 0, catalog) == 150 and not inv.items
    inv.gold = 10
    assert can_buy(inv, ref, catalog, 0) == "Ouro insuficiente"


def test_inventory_materials_and_roundtrip(catalog):
    inv = Inventory(gold=5)
    inv.add(ItemRef("material", "iron_ore"))
    inv.add(ItemRef("material", "iron_ore"))
    inv.add(ItemRef("weapon", "long_sword", 2))
    assert inv.materials == {"iron_ore": 2} and inv.items[0].name(catalog) == "Espada Longa +2"
    assert inv.items[0].price(catalog) == 300 + 150
    back = Inventory.from_dict(inv.to_dict())
    assert back == inv
