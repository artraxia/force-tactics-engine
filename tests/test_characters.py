import json
import random
from pathlib import Path

import pytest

from core.characters import (
    Attribute, Character, GameCatalog, can_promote, create_character, gain_xp,
    level_up, load_roster, movement_points, promote, roll_growth,
)
from core.characters.derived import HP_PER_CON
from core.terrain import MovementType

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def catalog() -> GameCatalog:
    return GameCatalog.from_dir(ROOT / "data")


def rng(seed=1):
    return random.Random(seed)


# ---------- catalogo ----------
def test_catalog_loads_and_promotions_are_valid(catalog):
    assert {"warrior", "knight", "mage", "goblin"} <= set(catalog.classes)
    for c in catalog.classes.values():
        assert set(c.base_attributes) == set(Attribute)
        if c.promotes_to:
            promoted = catalog.get_class(c.promotes_to)
            assert promoted.promotion_bonus is not None
            assert c.weapon_types <= promoted.weapon_types


def test_knight_is_cavalry(catalog):
    assert catalog.get_class("knight").movement is MovementType.CAVALRY


# ---------- criacao e derivados ----------
def test_level_1_character_uses_class_base(catalog):
    ch = create_character(catalog, "Aldo", "warrior", rng=rng())
    cls = catalog.get_class("warrior")
    assert ch.attributes == cls.base_attributes
    assert ch.attributes is not cls.base_attributes  # copia, nao referencia
    assert ch.stats.max_hp == cls.base_hp + HP_PER_CON * cls.base_attributes[Attribute.CONSTITUTION]
    assert ch.hp == ch.stats.max_hp


def test_attack_includes_weapon(catalog):
    ch = create_character(catalog, "Aldo", "warrior", rng=rng(), weapon="long_sword")
    assert ch.stats.attack == ch.attributes[Attribute.STRENGTH] + 9


def test_non_magic_class_has_no_mp(catalog):
    assert create_character(catalog, "Aldo", "warrior", rng=rng()).stats.max_mp == 0
    assert create_character(catalog, "Elias", "mage", rng=rng()).stats.max_mp > 0


def test_movement_grows_with_dex_and_con_up_to_class_cap(catalog):
    knight = catalog.get_class("knight")
    attrs = dict(knight.base_attributes)
    assert movement_points(knight, attrs) == knight.base_mov
    attrs[Attribute.DEXTERITY], attrs[Attribute.CONSTITUTION] = 20, 20
    assert movement_points(knight, attrs) == knight.base_mov + 1
    attrs[Attribute.DEXTERITY], attrs[Attribute.CONSTITUTION] = 200, 200
    assert movement_points(knight, attrs) == knight.base_mov + knight.mov_bonus_cap


def test_charisma_derived(catalog):
    ch = create_character(catalog, "Fiora", "priest", rng=rng(), accessory="leader_emblem")
    cha = ch.effective_attributes[Attribute.CHARISMA]
    assert cha == ch.attributes[Attribute.CHARISMA] + 8
    assert ch.stats.leadership_aura == cha // 10
    assert ch.stats.shop_discount_pct == min(25, cha // 4)


def test_accessory_changes_effective_not_base(catalog):
    ch = create_character(catalog, "Aldo", "warrior", rng=rng())
    base_str = ch.attributes[Attribute.STRENGTH]
    ch.equip_accessory(catalog.get_accessory("power_ring"))
    assert ch.attributes[Attribute.STRENGTH] == base_str
    assert ch.effective_attributes[Attribute.STRENGTH] == base_str + 5


def test_vigor_amulet_raises_max_hp_and_unequip_clamps(catalog):
    ch = create_character(catalog, "Aldo", "warrior", rng=rng())
    base_max = ch.stats.max_hp
    ch.equip_accessory(catalog.get_accessory("vigor_amulet"))
    assert ch.stats.max_hp == base_max + 4 * HP_PER_CON
    ch.full_restore()
    ch.equip_accessory(None, "necklace")
    assert ch.hp == base_max


def test_cannot_equip_wrong_weapon_type(catalog):
    mage = create_character(catalog, "Elias", "mage", rng=rng())
    with pytest.raises(ValueError):
        mage.equip_weapon(catalog.get_weapon("long_sword"))


# ---------- HP/MP ----------
def test_damage_and_heal_are_clamped(catalog):
    ch = create_character(catalog, "Aldo", "warrior", rng=rng())
    max_hp = ch.stats.max_hp
    assert ch.take_damage(999) == max_hp and not ch.is_alive
    assert ch.heal(5) == 5
    assert ch.heal(999) == max_hp - 5 and ch.hp == max_hp


def test_spend_mp(catalog):
    mage = create_character(catalog, "Elias", "mage", rng=rng())
    assert mage.spend_mp(3)
    assert not mage.spend_mp(999)


# ---------- crescimento ----------
def test_roll_growth_bounds():
    r = rng()
    assert all(roll_growth(0, r) == 0 for _ in range(200))
    assert all(roll_growth(100, r) == 1 for _ in range(200))
    results = {roll_growth(150, r) for _ in range(200)}
    assert results == {1, 2}


def test_growth_is_deterministic_with_seed(catalog):
    a = create_character(catalog, "A", "knight", level=15, rng=rng(42))
    b = create_character(catalog, "B", "knight", level=15, rng=rng(42))
    assert a.attributes == b.attributes and a.hp_base == b.hp_base


def test_growth_follows_class_rates_on_average(catalog):
    totals = {a: 0 for a in Attribute}
    r = rng(7)
    n = 200
    for _ in range(n):
        ch = create_character(catalog, "X", "knight", rng=r)
        level_up(ch, r)
        for a in Attribute:
            totals[a] += ch.attributes[a] - catalog.get_class("knight").base_attributes[a]
    knight = catalog.get_class("knight")
    for a in Attribute:
        assert abs(totals[a] / n * 100 - knight.growth[a]) < 12


def test_xp_overflow_gives_multiple_levels(catalog):
    ch = create_character(catalog, "Aldo", "warrior", rng=rng())
    results = gain_xp(ch, 250, rng())
    assert [r.new_level for r in results] == [2, 3]
    assert ch.level == 3 and ch.xp == 50


def test_level_up_keeps_hp_ratio_when_full(catalog):
    ch = create_character(catalog, "Aldo", "warrior", rng=rng())
    gain_xp(ch, 100, rng())
    assert ch.hp == ch.stats.max_hp


def test_max_level_stops_xp(catalog):
    ch = create_character(catalog, "G", "goblin", level=40, rng=rng())
    assert gain_xp(ch, 500, rng()) == []
    assert ch.level == 40 and ch.xp == 0
    with pytest.raises(ValueError):
        level_up(ch, rng())


# ---------- promocao ----------
def test_promotion_requires_level(catalog):
    ch = create_character(catalog, "Aldo", "warrior", level=19, rng=rng())
    assert not can_promote(ch)
    with pytest.raises(ValueError):
        promote(ch, catalog)


def test_promotion_keeps_stats_adds_bonus_and_resets_level(catalog):
    ch = create_character(catalog, "Aldo", "warrior", level=20, rng=rng())
    before = dict(ch.attributes)
    promote(ch, catalog)
    assert ch.char_class.id == "gladiator" and ch.level == 1 and ch.is_promoted
    assert ch.class_history == ["warrior"]
    assert ch.attributes[Attribute.STRENGTH] == before[Attribute.STRENGTH] + 3
    assert ch.attributes[Attribute.INTELLIGENCE] == before[Attribute.INTELLIGENCE]
    assert ch.hp == ch.stats.max_hp
    assert not can_promote(ch)  # classe promovida nao promove de novo


def test_monster_cannot_promote(catalog):
    assert not can_promote(create_character(catalog, "G", "goblin", level=30, rng=rng()))


# ---------- save/load ----------
def test_serialization_roundtrip(catalog):
    ch = create_character(catalog, "Fiora", "priest", level=5, rng=rng(),
                          weapon="wooden_staff", accessory="leader_emblem")
    ch.take_damage(3)
    ch.spend_mp(2)
    clone = Character.from_dict(ch.to_dict(), catalog)
    assert clone.to_dict() == ch.to_dict()
    assert clone.stats == ch.stats


def test_load_roster(catalog, tmp_path):
    roster = tmp_path / "units.json"
    roster.write_text(json.dumps({"units": [
        {"name": "Claudius", "class": "knight", "level": 3, "weapon": "bronze_lance", "team": "ally", "pos": [0, 0]},
        {"name": "Goblin", "class": "goblin", "weapon": "hand_axe", "items": ["herb"], "team": "enemy", "pos": [1, 0]},
    ]}))
    entries = load_roster(roster, catalog, rng())
    by_name = {e["name"]: e for e in entries}
    assert by_name["Claudius"]["character"].movement is MovementType.CAVALRY
    assert by_name["Goblin"]["team"] == "enemy"
    assert by_name["Goblin"]["character"].items == ["herb"]
