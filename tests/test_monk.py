import random
from pathlib import Path

import pytest

from core.characters import GameCatalog, create_character, known_spells, promote
from core.combat import BattleUnit, resolve_spell, spell_damage
from core.combat.formulas import strike_forecast
from core.terrain import BattleMap, TerrainRegistry

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


@pytest.fixture(scope="module")
def catalog():
    return GameCatalog.from_dir(DATA)


@pytest.fixture(scope="module")
def plain():
    reg = TerrainRegistry.from_json(DATA / "terrains.json")
    return BattleMap([["plain"] * 5 for _ in range(3)], reg)


def monk(catalog, level=3):
    ch = create_character(catalog, "Denis", "monk", level, random.Random(1))
    ch.weapon = catalog.get_weapon("leather_wraps")
    return BattleUnit(ch, (1, 1), "ally")


def test_monk_class_and_techniques(catalog):
    m = monk(catalog, 1)
    assert m.character.char_class.name == "Monge"
    assert set(known_spells(m.character, catalog)) == {"seiken"}
    m15 = monk(catalog, 15)
    assert set(known_spells(m15.character, catalog)) == {"seiken", "ibuki", "mawashi_geri", "kiai", "solid_mind", "shadow"}
    assert catalog.get_spell("kiai").style == "ki" and catalog.get_spell("seiken").level(1).stat == "attack"


def test_seiken_scales_with_attack_and_beats_plain_punch(catalog, plain):
    m = monk(catalog)
    goblin = BattleUnit(create_character(catalog, "G", "goblin", 3, random.Random(2)), (2, 1), "enemy")
    punch = strike_forecast(m, goblin, plain, [m, goblin]).damage
    seiken = spell_damage(m, goblin, catalog.get_spell("seiken").level(1), plain)
    assert seiken > punch
    stronger = monk(catalog)
    stronger.character.weapon = catalog.get_weapon("steel_gauntlets")
    assert spell_damage(stronger, goblin, catalog.get_spell("seiken").level(1), plain) > seiken


def test_ibuki_heals_self(catalog, plain):
    m = monk(catalog, 5)
    m.character.take_damage(8)
    before = m.character.hp
    out = resolve_spell(m, "ibuki", 1, m.pos, plain, [m], catalog, random.Random(1))
    assert out.kind == "heal" and m.character.hp > before


def test_promotion_and_legendary_weapon(catalog):
    ch = create_character(catalog, "Denis", "monk", 20, random.Random(1))
    promote(ch, catalog)
    assert ch.char_class.id == "dragon_master"
    assert catalog.get_weapon("steel_gauntlets").reforge_to == "dragon_claws"


def test_old_save_gets_new_heroes(catalog):
    from core.events import add_new_heroes, new_campaign
    state = new_campaign(DATA, catalog, random.Random(1))
    state.reserve = [c for c in state.reserve if c.name != "Denis"]          # save de antes do monge
    assert add_new_heroes(state, DATA, catalog) == ["Denis"]
    assert add_new_heroes(state, DATA, catalog) == []
